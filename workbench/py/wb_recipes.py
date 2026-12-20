"""Recipes that complete the isotope–spatial workflow (R1–R9): local spatial statistics, covariate isoscapes with spatial
block cross-validation, geographic assignment, palaeoclimate deltas, sea-level scenarios, sequential-tooth cosine fits,
integration of result layers, and a raster calculator.

All rasters live in wb_gis.RASTERS (lat/lon grids); results come back in the workbench result format
({tables, figures, summary, layers}). Methods follow the cited papers; they are re-implementations, not the R packages.
"""
from __future__ import annotations

import math
import re
from typing import Dict, List

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import ndimage, stats

import wb_gis as G
import wb_isoscape as I
from wb_common import PALETTE, fig_out, table, tr


# ----------------------------------------------------------------------------- helpers
def _points(payload, field=None):
    pts = payload.get("points") or []
    lat = np.array([float(p["lat"]) for p in pts], float)
    lon = np.array([float(p["lon"]) for p in pts], float)
    ids = [str(p.get("id", i + 1)) for i, p in enumerate(pts)]
    v = np.array([_num(p.get("vals", {}).get(field)) for p in pts], float) if field else None
    return lat, lon, ids, v


def _num(x):
    return float(str(x).replace(",", "")) if _isnum(x) else np.nan


def _isnum(x):
    try:
        return x is not None and str(x).strip() != "" and math.isfinite(float(str(x).replace(",", "")))
    except ValueError:
        return False


def _xy(lat, lon):
    lat0, lon0 = float(np.mean(lat)), float(np.mean(lon))
    x, y = G.local_km(lat, lon, lat0, lon0)
    return np.column_stack([x, y]), (lat0, lon0)


def fdr(p):
    """Benjamini–Hochberg adjusted p values."""
    p = np.asarray(p, float)
    n = len(p)
    o = np.argsort(p)
    q = p[o] * n / (np.arange(n) + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[o] = np.minimum(q, 1)
    return out


def _cov_matrix(keys, lat, lon):
    """Covariates at points; categorical rasters become indicator columns (first level dropped)."""
    cols, names = [], []
    for k in keys:
        r = G.RASTERS[k]
        if r["kind"] == "categorical":
            v = G.sample(r, lat, lon, order=0)
            levels = sorted({int(x) for x in v[np.isfinite(v)]})
            for lv in levels[1:]:
                cols.append((v == lv).astype(float) + np.where(np.isfinite(v), 0, np.nan))
                cats = r.get("cats") or []
                names.append(f"{r['name']}={cats[lv] if lv < len(cats) else lv}")
        else:
            cols.append(G.sample(r, lat, lon))
            names.append(r["name"])
    return (np.column_stack(cols) if cols else np.zeros((len(lat), 0))), names


def _grid_cov(keys, ref):
    lat, lon = G.centers(ref)
    LAT, LON = np.meshgrid(lat, lon, indexing="ij")
    X, names = _cov_matrix(keys, LAT.ravel(), LON.ravel())
    return LAT, LON, X, names


def _on_grid(key, ref, order=1):
    """Raster `key` sampled on the grid of raster `ref`."""
    r = G.RASTERS[key]
    if r["z"].shape == ref["z"].shape and all(abs(r[b] - ref[b]) < 1e-9 for b in ("south", "west", "north", "east")):
        return np.asarray(r["z"], float)
    lat, lon = G.centers(ref)
    LAT, LON = np.meshgrid(lat, lon, indexing="ij")
    return G.sample(r, LAT.ravel(), LON.ravel(), order=0 if r["kind"] == "categorical" else order).reshape(ref["z"].shape)


def _add(key, z, ref, name, unit="", kind="value", cmap="viridis", vmin=None, vmax=None, group=""):
    G.add_raster(key, z, ref["south"], ref["west"], ref["north"], ref["east"], name, unit, kind, group, cmap, vmin, vmax)
    return G.layer_out(key)


def _cell_of(ref, lat, lon):
    nr, nc, dlat, dlon = G.grid_info(ref)
    i, j = int((ref["north"] - lat) / dlat), int((lon - ref["west"]) / dlon)
    return (i, j) if 0 <= i < nr and 0 <= j < nc else None


# ----------------------------------------------------------------------------- R1: local spatial statistics
def op_lisa(payload, lang):
    field = payload.get("field")
    lat, lon, ids, v = _points(payload, field)
    ok = np.isfinite(v) & np.isfinite(lat) & np.isfinite(lon)
    lat, lon, v, ids = lat[ok], lon[ok], v[ok], [i for i, o in zip(ids, ok) if o]
    n = len(v)
    if n < 8:
        raise ValueError(tr(lang, f"값이 있는 점이 {n}개뿐입니다(8개 이상).", f"Only {n} points with values (≥ 8 needed)."))
    note = []
    resid_of = tr(lang, "원값", "raw values")
    keys = [k for k in payload.get("cov_keys") or [] if k in G.RASTERS]
    target = v.copy()
    coef_rows = []
    if keys:     # residuals of a regression on the covariates: the structure the covariates do not explain
        X, names = _cov_matrix(keys, lat, lon)
        good = np.all(np.isfinite(X), axis=1)
        A = np.column_stack([np.ones(good.sum()), X[good]])
        beta, *_ = np.linalg.lstsq(A, v[good], rcond=None)
        target = np.full(n, np.nan)
        target[good] = v[good] - A @ beta
        lat, lon, ids, target = lat[good], lon[good], [i for i, g in zip(ids, good) if g], target[good]
        n = len(target)
        resid_of = tr(lang, f"공변량({', '.join(names)}) 회귀 잔차", f"residuals of a regression on {', '.join(names)}")
        coef_rows = [[nm, float(b)] for nm, b in zip([tr(lang, "절편", "intercept")] + names, beta)]
    k = int(payload.get("k", 6))
    perms = int(payload.get("perms", 999))
    alpha = float(payload.get("alpha", 0.05))
    rng = np.random.default_rng(int(payload.get("seed", 1)))
    xy, _ = _xy(lat, lon)
    W = I.knn_weights(xy, k)                                      # row-standardised, symmetrised k nearest neighbours
    Ig, zg, pg = I.morans_i(target, W, perms, rng)
    z = (target - target.mean()) / target.std()
    lag = W @ z
    Ii = z * lag
    # conditional permutation: the value of i stays, its neighbours are drawn from the other points
    nb = [np.flatnonzero(W[i]) for i in range(n)]
    pI = np.empty(n)
    for i in range(n):
        others = np.delete(np.arange(n), i)
        draws = rng.choice(others, size=(perms, len(nb[i])), replace=True)
        sims = z[i] * (z[draws] * W[i, nb[i]]).sum(1)
        ge = np.sum(sims >= Ii[i])
        pI[i] = (min(ge, perms - ge) + 1) / (perms + 1)
    qI = fdr(pI)
    # Getis–Ord Gi* with binary weights including the point itself
    B = (W > 0).astype(float)
    np.fill_diagonal(B, 1.0)
    xbar, s = target.mean(), target.std()
    wsum, w2 = B.sum(1), (B ** 2).sum(1)
    gi = (B @ target - xbar * wsum) / (s * np.sqrt((n * w2 - wsum ** 2) / (n - 1)))
    pg_i = 2 * stats.norm.sf(np.abs(gi))
    qg = fdr(pg_i)
    clus = np.where(qI >= alpha, "NS", np.where(z > 0, np.where(lag > 0, "HH", "HL"), np.where(lag > 0, "LH", "LL")))
    col = {"HH": "#d7301f", "LL": "#2171b5", "HL": "#fc9272", "LH": "#9ecae1", "NS": "#d9d9d9"}
    hot = np.where(qg >= alpha, tr(lang, "유의하지 않음", "not significant"), np.where(gi > 0, tr(lang, "핫스팟", "hot spot"), tr(lang, "콜드스팟", "cold spot")))
    df = pd.DataFrame({"ID": ids, tr(lang, "위도", "lat"): lat, tr(lang, "경도", "lon"): lon, tr(lang, "분석값", "value analysed"): target,
                       "Ii": Ii, "p (Ii)": pI, "p FDR (Ii)": qI, tr(lang, "LISA 군집", "LISA cluster"): clus, "Gi* z": gi, "p FDR (Gi*)": qg, "Gi*": hot})
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(lo), float(la)]},
              "properties": {"ID": i, "cluster": c, "Ii": round(float(a), 3), "p_fdr": round(float(q), 4), "Gi_z": round(float(g), 2), "color": col[c]}}
             for i, la, lo, c, a, q, g in zip(ids, lat, lon, clus, Ii, qI, gi)]
    counts = pd.Series(clus).value_counts().to_dict()
    tables = {"lisa_global": table(tr(lang, "R1 전역 Moran's I", "R1 global Moran's I"), pd.DataFrame([
        [tr(lang, "분석 대상", "analysed"), resid_of], [tr(lang, "점 수", "points"), n], [tr(lang, "이웃", "neighbours"), f"k = {k} (k-최근접, 행 표준화)"],
        ["Moran's I", Ig], [tr(lang, "순열 z", "permutation z"), zg], [tr(lang, f"순열 p ({perms}회)", f"permutation p ({perms})"), pg],
        [tr(lang, "LISA 군집 수 (FDR < α)", "LISA clusters (FDR < α)"), ", ".join(f"{a} {b}" for a, b in counts.items())]],
        columns=[tr(lang, "항목", "item"), tr(lang, "값", "value")]),
        tr(lang, "국지 Moran(LISA)은 조건부 순열, Gi*는 정규 근사 p에 Benjamini–Hochberg FDR을 적용했습니다. 점 30개 미만이면 순열 검정의 힘이 약합니다.",
           "LISA uses conditional permutation, Gi* a normal approximation; both FDR-adjusted (Benjamini–Hochberg). Fewer than 30 points give weak tests.")),
        "lisa_points": table(tr(lang, "R1 국지 지표 (점별)", "R1 local indicators per point"), df)}
    if coef_rows:
        tables["lisa_reg"] = table(tr(lang, "잔차를 만든 회귀 계수", "Regression used for the residuals"), pd.DataFrame(coef_rows, columns=[tr(lang, "항", "term"), tr(lang, "계수", "coefficient")]))
    fig, ax = plt.subplots(figsize=(5.4, 4.2))
    for c in ("NS", "LL", "LH", "HL", "HH"):
        m = clus == c
        ax.scatter(z[m], lag[m], s=22, color=col[c], edgecolor="#333", lw=0.3, label=f"{c} ({m.sum()})")
    ax.axhline(0, color="#999", lw=0.7)
    ax.axvline(0, color="#999", lw=0.7)
    xs = np.linspace(z.min(), z.max(), 10)
    ax.plot(xs, Ig * xs, color="#1a1b1d", lw=1)
    ax.set_xlabel(tr(lang, "표준화 값", "standardised value"))
    ax.set_ylabel(tr(lang, "이웃 평균(공간 지연)", "spatial lag"))
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    layer = {"key": "lisa_pts", "name": tr(lang, f"R1 LISA 군집 ({field})", f"R1 LISA clusters ({field})"), "kind": "vector", "role": "hotspot",
             "geojson": {"type": "FeatureCollection", "features": feats}, "legend": [[c, col[c]] for c in ("HH", "LL", "HL", "LH", "NS")]}
    return {"tables": tables, "figures": {"lisa": fig_out("rc_lisa", tr(lang, "Moran 산점도와 LISA 군집", "Moran scatterplot and LISA clusters"), fig)}, "layers": [layer],
            "summary": {"methods": tr(lang, f"{resid_of}에 k = {k} 최근접 이웃 가중치로 전역 Moran's I({perms}회 순열), 국지 Moran's I(조건부 순열, Anselin 1995), Getis–Ord Gi*(Getis & Ord 1992)를 계산하고 Benjamini–Hochberg FDR로 다중비교를 보정했다.",
                                      f"Global Moran's I ({perms} permutations), local Moran's I (conditional permutation; Anselin 1995) and Getis–Ord Gi* (Getis & Ord 1992) on {resid_of} with k = {k} nearest-neighbour weights; Benjamini–Hochberg FDR."),
                        "findings": [tr(lang, f"Moran's I = {Ig:.3f} (순열 p = {pg:.3f}). " + ("공간 자기상관이 유의합니다: R2에서 크리깅 계열을 쓸 근거가 됩니다." if pg < 0.05 else "유의한 공간 자기상관이 없습니다: R2에서는 회귀(OLS·RF)만으로 충분할 수 있습니다."),
                                        f"Moran's I = {Ig:.3f} (permutation p = {pg:.3f}).")]}}


# ----------------------------------------------------------------------------- R2: covariate isoscapes, block CV
def _fit_predict(method, xy, v, Xp, xyg, Xg, n_trees=500, seed=1):
    """Train on (xy, v, Xp) and predict at (xyg, Xg) -> (mean, sd, info)."""
    if method == "idw":
        pred = I.IDW(xy, v, 2.0, min(12, len(v))).predict(xyg)[0]
        return pred, np.full(len(pred), np.nan), {}
    if method == "ok":
        vg = _variogram(xy, v)
        if vg is None:
            pred = I.IDW(xy, v, 2.0, min(12, len(v))).predict(xyg)[0]
            return pred, np.full(len(pred), np.nan), {"variogram": None}
        p, var = I.Kriging(xy, v, vg).predict(xyg)
        return np.asarray(p), np.sqrt(np.maximum(var, 0)), {"variogram": vg}
    if method == "rk":
        A = np.column_stack([np.ones(len(v)), Xp])
        beta, *_ = np.linalg.lstsq(A, v, rcond=None)
        res = v - A @ beta
        dof = max(1, len(v) - A.shape[1])
        s2 = float(res @ res) / dof
        cov_b = s2 * np.linalg.pinv(A.T @ A)
        Ag = np.column_stack([np.ones(len(Xg)), Xg])
        reg = Ag @ beta
        se_reg = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", Ag, cov_b, Ag), 0))
        vg = _variogram(xy, res)
        if vg is None:      # no spatial structure left in the residuals: regression only
            return reg, np.sqrt(se_reg ** 2 + s2), {"beta": beta, "variogram": None}
        kp, kv = I.Kriging(xy, res, vg).predict(xyg)
        return reg + np.asarray(kp), np.sqrt(se_reg ** 2 + np.maximum(kv, 0)), {"beta": beta, "variogram": vg, "res": res}
    if method == "rf":
        from sklearn.ensemble import RandomForestRegressor
        F, Fg = np.column_stack([Xp, xy]), np.column_stack([Xg, xyg])
        m = RandomForestRegressor(n_estimators=n_trees, min_samples_leaf=5, random_state=seed, n_jobs=1).fit(F, v)
        per_tree = np.array([t.predict(Fg) for t in m.estimators_])
        return per_tree.mean(0), per_tree.std(0), {"importance": m.feature_importances_}
    raise ValueError(method)


def _variogram(xy, v):
    if len(v) < 10 or np.var(v) <= 0:
        return None
    D = I.pairwise(xy)
    maxd = float(D.max())
    h, gm, cnt, _ = I.empirical_variogram(D, v, 10, 0.5 * maxd)
    fits = [f for f in (I.fit_variogram(h, gm, cnt, m, maxd, float(np.var(v, ddof=1))) for m in ("spherical", "exponential")) if f]
    return min(fits, key=lambda f: f["wsse"]) if fits else None


def block_folds(xy, size_km, k, seed=1):
    """Spatial blocks of size_km assigned to k folds at random (blockCV-style 'random' selection)."""
    bx = np.floor((xy[:, 0] - xy[:, 0].min()) / size_km).astype(int)
    by = np.floor((xy[:, 1] - xy[:, 1].min()) / size_km).astype(int)
    blocks = bx * 100000 + by
    ub = np.unique(blocks)
    rng = np.random.default_rng(seed)
    fold_of = dict(zip(ub, rng.permutation(np.arange(len(ub)) % k)))
    return np.array([fold_of[b] for b in blocks])


def op_isoscape_cov(payload, lang):
    field = payload.get("field")
    method = payload.get("method", "rk")
    lat, lon, ids, v = _points(payload, field)
    keys = [k for k in payload.get("cov_keys") or [] if k in G.RASTERS]
    if method in ("rk", "rf") and not keys:
        raise ValueError(tr(lang, "회귀크리깅·랜덤포레스트에는 공변량 래스터가 하나 이상 필요합니다.", "Regression kriging and random forest need at least one covariate raster."))
    ref_key = payload.get("grid") if payload.get("grid") in G.RASTERS else (keys[0] if keys else G.RASTERS and next(iter(G.RASTERS)))
    if not ref_key:
        raise ValueError(tr(lang, "격자로 쓸 래스터(DEM 등)를 먼저 불러오세요.", "Load a raster (e.g. a DEM) to define the grid."))
    ref = G.RASTERS[ref_key]
    Xp, cnames = _cov_matrix(keys, lat, lon)
    ok = np.isfinite(v) & np.isfinite(lat) & np.isfinite(lon) & np.all(np.isfinite(Xp), axis=1)
    lat, lon, v, Xp = lat[ok], lon[ok], v[ok], Xp[ok]
    if len(v) < 10:
        raise ValueError(tr(lang, f"쓸 수 있는 점이 {len(v)}개뿐입니다(10개 이상).", f"Only {len(v)} usable points (≥ 10)."))
    xy, (lat0, lon0) = _xy(lat, lon)
    LAT, LON, Xg, _ = _grid_cov(keys, ref)
    gx, gy = G.local_km(LAT.ravel(), LON.ravel(), lat0, lon0)
    xyg = np.column_stack([gx, gy])
    land = np.isfinite(np.asarray(ref["z"], float)).ravel() & (np.all(np.isfinite(Xg), axis=1) if Xg.shape[1] else True)
    mean, sd, info = np.full(len(xyg), np.nan), np.full(len(xyg), np.nan), {}
    m_, s_, info = _fit_predict(method, xy, v, Xp, xyg[land], Xg[land] if Xg.shape[1] else Xg, int(payload.get("n_trees", 500)), int(payload.get("seed", 1)))
    mean[land], sd[land] = m_, s_
    shape = ref["z"].shape
    # spatial block cross-validation for the chosen method and the simple baselines
    size = float(payload.get("block_km") or (info.get("variogram") or {}).get("range") or 15.0)
    k = int(payload.get("folds", 5))
    folds = block_folds(xy, size, k, int(payload.get("seed", 1)))
    cv_rows = []
    for meth in dict.fromkeys([method, "idw", "ok"] + (["rk"] if keys and method != "rk" else [])):
        pred = np.full(len(v), np.nan)
        for f in range(k):
            te, trn = folds == f, folds != f
            if te.sum() == 0 or trn.sum() < 8:
                continue
            try:
                pred[te] = _fit_predict(meth, xy[trn], v[trn], Xp[trn], xy[te], Xp[te], 200, 1)[0]
            except Exception:
                pass
        e = pred - v
        okp = np.isfinite(e)
        cv_rows.append([{"idw": "IDW", "ok": tr(lang, "정규크리깅", "ordinary kriging"), "rk": tr(lang, "회귀크리깅", "regression kriging"), "rf": tr(lang, "랜덤포레스트", "random forest")}[meth],
                        int(okp.sum()), float(np.sqrt(np.mean(e[okp] ** 2))) if okp.any() else None, float(np.mean(np.abs(e[okp]))) if okp.any() else None,
                        float(np.mean(e[okp])) if okp.any() else None])
    name_m = {"idw": "IDW", "ok": "OK", "rk": "RK", "rf": "RF"}[method]
    mkey, skey = f"iso_{name_m}_{field}"[:60], f"iso_{name_m}_{field}_sd"[:60]
    lay = [_add(mkey, mean.reshape(shape), ref, f"R2 {field} ({name_m})", "", "isoscape", "viridis"),
           _add(skey, sd.reshape(shape), ref, f"R2 {field} SD ({name_m})", "", "isoscape_sd", "magma")]
    G.RASTERS[mkey]["sd_key"] = skey
    rmse = cv_rows[0][2]
    tables = {"iso_cv": table(tr(lang, f"R2 공간 블록 교차검증 (블록 {size:.1f} km, {k}겹)", f"R2 spatial block cross-validation ({size:.1f} km blocks, {k} folds)"),
                              pd.DataFrame(cv_rows, columns=[tr(lang, "방법", "method"), tr(lang, "검증 점", "test points"), "RMSE", "MAE", tr(lang, "편향", "bias")]),
                              tr(lang, "블록 크기는 변이도 range 이상이어야 이웃 점이 학습에 남지 않습니다. 무작위 교차검증보다 RMSE가 크게 나오는 것이 정상입니다.",
                                 "Blocks should be at least the variogram range, so neighbours of a test point are not in training; RMSE is larger than with random CV."))}
    if "beta" in info:
        tables["iso_beta"] = table(tr(lang, "회귀 계수 (회귀크리깅의 추세)", "Regression coefficients (trend)"),
                                   pd.DataFrame({tr(lang, "항", "term"): [tr(lang, "절편", "intercept")] + cnames, tr(lang, "계수", "coefficient"): info["beta"]}))
    if "importance" in info:
        tables["iso_imp"] = table(tr(lang, "랜덤포레스트 변수 중요도", "Random forest importance"),
                                  pd.DataFrame({tr(lang, "변수", "variable"): cnames + ["x (km)", "y (km)"], tr(lang, "중요도", "importance"): info["importance"]}).sort_values(tr(lang, "중요도", "importance"), ascending=False))
    findings = [tr(lang, f"{field}: 점 {len(v)}개, {name_m}. 공간 블록 교차검증 RMSE = {rmse:.4g}.", f"{field}: {len(v)} points, {name_m}; block-CV RMSE = {rmse:.4g}.")]
    diff = payload.get("discriminate")
    if _isnum(diff) and rmse is not None:
        d = float(diff)
        findings.append(tr(lang, f"판별하려는 차이 {d:g}가 블록 CV RMSE {rmse:.4g}보다 {'작아 두 지역을 확실히 가르기 어렵습니다(경고).' if d <= rmse else '커서 구분할 여지가 있습니다.'}",
                           f"The difference to discriminate ({d:g}) is {'not larger than' if d <= rmse else 'larger than'} the block-CV RMSE ({rmse:.4g})."))
    figures = {}
    vg = info.get("variogram")
    if vg is not None:
        target = info.get("res", v)
        D = I.pairwise(xy)
        h, gm, cnt, _ = I.empirical_variogram(D, target, 10, 0.5 * float(D.max()))
        fig = I.fig_variogram(h, gm, cnt, None, [vg], vg, 0.5 * float(D.max()), "km", lang)
        figures["vg"] = fig_out("rc_vg", tr(lang, "변이도 (잔차)" if method == "rk" else "변이도", "Variogram (residuals)" if method == "rk" else "Variogram"), fig)
    meth_txt = {"idw": tr(lang, "역거리가중(IDW)", "inverse distance weighting"), "ok": tr(lang, "정규크리깅", "ordinary kriging"),
                "rk": tr(lang, f"회귀크리깅(공변량 {', '.join(cnames)}의 OLS 추세 + 잔차 정규크리깅, SD = √(회귀 SE² + 크리깅 분산))", f"regression kriging (OLS trend on {', '.join(cnames)} + ordinary kriging of residuals)"),
                "rf": tr(lang, f"랜덤포레스트(공변량 {', '.join(cnames)} + 좌표, 나무 {int(payload.get('n_trees', 500))}그루; SD는 나무별 예측의 표준편차로, 분위회귀숲(QRF) 구간이 아님)", "random forest (SD = spread of tree predictions, not a quantile regression forest)")}[method]
    return {"tables": tables, "figures": figures, "layers": lay,
            "summary": {"methods": tr(lang, f"{field} 기준시료 {len(v)}점으로 {meth_txt}을 적용하고, 공간 블록 교차검증({size:.1f} km 블록, {k}겹)으로 IDW·정규크리깅과 비교했다.",
                                      f"{len(v)} baseline samples of {field}: {meth_txt}; spatial block cross-validation ({size:.1f} km, {k} folds) against IDW and ordinary kriging."), "findings": findings}}


# ----------------------------------------------------------------------------- R4: geographic assignment
def posterior(pairs, values, ref, sd_ind, prior=None):
    """Normal likelihood per isotope with the isoscape mean/sd and an individual sd, multiplied, normalised to sum 1."""
    ll = np.zeros(ref["z"].shape)
    used = 0
    for (mk, sk), x, s_i in zip(pairs, values, sd_ind):
        if not _isnum(x):
            continue
        mu = _on_grid(mk, ref)
        sd = _on_grid(sk, ref) if sk in G.RASTERS else np.zeros_like(mu)
        var = np.nan_to_num(sd) ** 2 + float(s_i) ** 2
        var = np.maximum(var, 1e-18)
        ll += -0.5 * (float(x) - mu) ** 2 / var - 0.5 * np.log(var)
        used += 1
    if not used:
        return None
    ll = np.where(np.isfinite(ll), ll, -np.inf)
    p = np.exp(ll - np.max(ll[np.isfinite(ll)]))
    if prior is not None:
        p = p * np.where(np.isfinite(prior), np.maximum(prior, 0), 0)
    p = np.where(np.isfinite(ll), p, 0.0)
    s = p.sum()
    return p / s if s > 0 else None


def top_area(p, area, frac):
    """Cells that hold the highest posterior density until `frac` of the total area is reached (assignR 'area')."""
    dens = p / area
    o = np.argsort(dens.ravel())[::-1]
    cum = np.cumsum(area.ravel()[o])
    tot = float(area.ravel()[p.ravel() > 0].sum() if (p > 0).any() else area.sum())
    m = np.zeros(p.size, bool)
    m[o[: int(np.searchsorted(cum, frac * tot)) + 1]] = True
    return m.reshape(p.shape)


def op_assign(payload, lang):
    pairs_in = payload.get("pairs") or []
    pairs = [(q["mean"], q.get("sd") or G.RASTERS.get(q["mean"], {}).get("sd_key", "")) for q in pairs_in if q.get("mean") in G.RASTERS]
    if not pairs:
        raise ValueError(tr(lang, "isoscape 평균 래스터(R2 결과 등)를 하나 이상 고르세요.", "Choose at least one isoscape mean raster (e.g. from R2)."))
    fields = [q["field"] for q in pairs_in if q.get("mean") in G.RASTERS]
    sd_ind = [float(q.get("sd_ind") or 0) for q in pairs_in if q.get("mean") in G.RASTERS]
    qa_fields = [q.get("qa_field") or q["field"] for q in pairs_in if q.get("mean") in G.RASTERS]
    ref = G.RASTERS[pairs[0][0]]
    area = G.cell_area_km2(ref) * np.ones(ref["z"].shape)
    prior = _on_grid(payload["prior"], ref) if payload.get("prior") in G.RASTERS else None
    frac = float(payload.get("top", 0.1))
    lat, lon, ids, _ = _points(payload)
    pts = payload.get("points") or []
    rows, layers = [], []
    LATc, LONc = np.meshgrid(*G.centers(ref), indexing="ij")
    for k_, (p0, la, lo, i_) in enumerate(zip(pts, lat, lon, ids)):
        vals = [(p0.get("vals") or {}).get(f) for f in fields]
        p = posterior(pairs, vals, ref, sd_ind, prior)
        if p is None:
            continue
        m = top_area(p, area, frac)
        cell = _cell_of(ref, la, lo) if np.isfinite(la) and np.isfinite(lo) else None
        best = np.unravel_index(int(np.argmax(p / area)), p.shape)
        rows.append([i_, ", ".join(f for f, v in zip(fields, vals) if _isnum(v)), float(area[m].sum()),
                     (tr(lang, "예", "yes") if m[cell] else tr(lang, "아니오", "no")) if cell else "", float(LATc[best]), float(LONc[best])])
        if k_ < 12:     # map layers for the first individuals; all are in the table
            layers.append(_add(f"post_{k_}", np.where(np.isfinite(ref["z"]), p, np.nan), ref, tr(lang, f"R4 사후확률 {i_} (합 = 1)", f"R4 posterior {i_} (sum = 1)"), "", "posterior", "YlOrRd"))
            G.RASTERS[f"post_{k_}"]["vmin"] = 0
            layers.append(_add(f"post_{k_}_top", np.where(m, 1.0, np.where(np.isfinite(ref["z"]), 0.0, np.nan)), ref, tr(lang, f"R4 상위 {frac:.0%} 영역 {i_}", f"R4 top {frac:.0%} area {i_}"), "", "posterior_top", "Reds", 0, 1))
    tables = {"assign": table(tr(lang, f"R4 지리 할당 (상위 {frac:.0%} 면적)", f"R4 assignment (top {frac:.0%} area)"),
                              pd.DataFrame(rows, columns=["ID", tr(lang, "쓴 동위원소", "isotopes"), tr(lang, f"상위 {frac:.0%} 영역 km²", f"top {frac:.0%} area km²"),
                                                          tr(lang, "출토지가 영역 안", "find inside area"), tr(lang, "가장 높은 밀도 위도", "max density lat"), tr(lang, "가장 높은 밀도 경도", "max density lon")]),
                              tr(lang, "결과는 ‘값이 맞는 영역의 확률면’입니다. 출신지를 단정하지 말고 영역으로 쓰십시오. 같은 값을 갖는 먼 지역이 있으면 함께 보고합니다.",
                                 "Results are probability surfaces of where the values fit, not origins; report areas, including distant equivalent regions."))}
    figures = {}
    qa = payload.get("qa_points") or []
    if qa:
        acc_rows, fr_needed = [], []
        for q in qa:
            vals = [(q.get("vals") or {}).get(f) for f in qa_fields]
            p = posterior(pairs, vals, ref, sd_ind, prior)
            cell = _cell_of(ref, float(q["lat"]), float(q["lon"]))
            if p is None or cell is None:
                continue
            dens = p / area
            fr_needed.append(float(area[dens >= dens[cell]].sum() / area[p > 0].sum()))
        fr_needed = np.array(fr_needed)
        if len(fr_needed):
            ts = np.round(np.arange(0.05, 1.0, 0.05), 2)
            acc = [float(np.mean(fr_needed <= t)) for t in ts]
            tables["assign_qa"] = table(tr(lang, f"R4 검증: 출신을 아는 시료 {len(fr_needed)}개 다시 할당", f"R4 validation: {len(fr_needed)} known-origin samples reassigned"),
                                        pd.DataFrame({tr(lang, "영역 크기(전체 면적 비율)", "area share"): ts, tr(lang, "정확도(참 위치가 영역 안)", "accuracy"): acc}),
                                        tr(lang, "정확도가 대각선(영역 비율)보다 높을수록 판별력이 있습니다. assignR의 QA와 같은 생각이지만 같은 코드는 아닙니다.",
                                           "Accuracy above the diagonal means discrimination; same idea as assignR's QA, not its code."))
            fig, ax = plt.subplots(figsize=(4.4, 4.0))
            ax.plot(ts, acc, "-o", ms=3, color=PALETTE[0])
            ax.plot([0, 1], [0, 1], "--", color="#999", lw=0.8)
            ax.set_xlabel(tr(lang, "영역 크기 (면적 비율)", "area share"))
            ax.set_ylabel(tr(lang, "정확도", "accuracy"))
            fig.tight_layout()
            figures["qa"] = fig_out("rc_qa", tr(lang, "할당 검증 곡선", "Assignment validation curve"), fig)
    return {"tables": tables, "figures": figures, "layers": layers,
            "summary": {"methods": tr(lang, f"셀마다 정규 우도 N(x | μ, σ_isoscape² + σ_개체²)를 계산해 동위원소({', '.join(fields)})별로 곱하고 합이 1이 되게 나누었다(Wunder 2010; Ma et al. 2020의 구조){'; 사전확률 래스터를 곱했다' if prior is not None else ''}. 상위 {frac:.0%} 면적 영역을 구했다.",
                                      f"Normal likelihood per cell with isoscape and individual SD, multiplied over isotopes ({', '.join(fields)}), normalised to sum 1 (Wunder 2010; Ma et al. 2020 structure); top {frac:.0%} area."),
                        "findings": [tr(lang, f"개체 {len(rows)}건을 할당했습니다(지도는 처음 12건).", f"{len(rows)} individuals assigned (maps for the first 12).")]}}


# ----------------------------------------------------------------------------- R5: delta method
def op_delta(payload, lang):
    obs, now = payload.get("obs"), payload.get("now")
    pasts = [k for k in payload.get("past") or [] if k in G.RASTERS]
    if obs not in G.RASTERS or now not in G.RASTERS or not pasts:
        raise ValueError(tr(lang, "현재 관측, 모델 현재, 모델 과거(하나 이상) 래스터를 고르세요.", "Choose the observed, model-present and model-past rasters."))
    mode = payload.get("mode", "additive")
    ref = G.RASTERS[obs]
    o, n = np.asarray(ref["z"], float), _on_grid(now, ref)
    outs = []
    for pk in pasts:
        pz = _on_grid(pk, ref)
        if mode == "ratio":
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = np.where(n > 0, pz / n, np.nan)
            outs.append(o * ratio)
        else:
            outs.append(o + (pz - n))
    label = payload.get("label") or tr(lang, "과거", "past")
    layers = []
    rows = []
    if len(outs) == 1:
        layers.append(_add("delta_" + label, outs[0], ref, f"{ref['name']} ({label})", ref["unit"], "value", ref.get("cmap") or "viridis", group=label))
        rows.append([G.RASTERS[pasts[0]]["name"], float(np.nanmean(outs[0])), float(np.nanmean(outs[0] - o))])
    else:
        st = np.array(outs)
        layers.append(_add("delta_" + label, np.nanmean(st, 0), ref, f"{ref['name']} ({label}, {len(outs)}단면 평균)", ref["unit"], "value", ref.get("cmap") or "viridis", group=label))
        layers.append(_add("delta_" + label + "_sd", np.nanstd(st, 0), ref, f"{ref['name']} ({label}, 단면 간 SD)", ref["unit"], "value", "magma"))
        for pk, z in zip(pasts, outs):
            rows.append([G.RASTERS[pk]["name"], float(np.nanmean(z)), float(np.nanmean(z - o))])
    return {"tables": {"delta": table(tr(lang, f"R5 델타법 ({'비율' if mode == 'ratio' else '차이'})", f"R5 delta method ({mode})"),
                                      pd.DataFrame(rows, columns=[tr(lang, "과거 단면", "past slice"), tr(lang, "격자 평균", "grid mean"), tr(lang, "현재와의 차이 평균", "mean change")]),
                                      tr(lang, "기온은 차이(더하기), 강수는 비율(곱하기)로 적용합니다. 묶음 이름(시기)을 붙였으므로 SDM 투영에 쓸 수 있습니다. 모델 격자보다 세밀한 정보가 생기는 것은 아닙니다.",
                                         "Temperature: additive; precipitation: ratio. The group name lets SDM project to it. No information finer than the model grid is created."))},
            "figures": {}, "layers": layers,
            "summary": {"methods": tr(lang, f"델타법: 과거 = 현재 관측 {'×' if mode == 'ratio' else '+'} (모델 과거 {'/' if mode == 'ratio' else '−'} 모델 현재), 단면 {len(outs)}개.", f"Delta method ({mode}), {len(outs)} slices."),
                        "findings": [tr(lang, f"‘{label}’ 묶음으로 저장했습니다.", f"Saved as group '{label}'.")]}}


# ----------------------------------------------------------------------------- R7: sea-level scenarios
def op_sealevel(payload, lang):
    dem = payload.get("dem")
    if dem not in G.RASTERS:
        raise ValueError(tr(lang, "DEM을 고르세요.", "Choose a DEM."))
    r = G.RASTERS[dem]
    z = np.asarray(r["z"], float)
    area = G.cell_area_km2(r) * np.ones(z.shape)
    dx, dy = G.cell_size_m(r)
    layers, rows = [], []
    for lvl in [float(x) for x in payload.get("levels") or [2.0, 2.6]]:
        sea = ~np.isfinite(z) | (z <= lvl)
        lab = f"+{lvl:g} m"
        layers.append(_add(f"dem_sl_{lvl:g}", np.where(sea, np.nan, z), r, tr(lang, f"DEM (해수면 {lab})", f"DEM (sea level {lab})"), "m", "dem", "terrain", group=lab))
        dist = ndimage.distance_transform_edt(~sea, sampling=(dy / 1000, float(np.nanmean(dx)) / 1000))
        layers.append(_add(f"coast_sl_{lvl:g}", np.where(sea, np.nan, dist), r, tr(lang, f"해안 거리 (해수면 {lab})", f"distance to coast ({lab})"), "km", "value", "Blues_r", group=lab))
        rows.append([lab, float(area[np.isfinite(z) & (z <= lvl)].sum())])
    return {"tables": {"sealevel": table(tr(lang, "R7 해안선 시나리오", "R7 coastline scenarios"), pd.DataFrame(rows, columns=[tr(lang, "해수면", "sea level"), tr(lang, "잠기는 육지 km²", "land submerged km²")]),
                                         tr(lang, "DEM 고도 이하를 바다로 본 단순 범람면입니다. 매립지·제방은 DEM에서 높게 나오므로 따로 그려 빼야 합니다. 결론이 시나리오에 따라 뒤집히면 해안 거리 공변량을 그 질문에 쓰지 마십시오.",
                                            "A simple bathtub flood. Reclaimed land and embankments appear high in the DEM and must be handled separately."))},
            "figures": {}, "layers": layers, "summary": {"methods": tr(lang, "DEM에서 지정 고도 이하를 바다로 바꾼 해안선 시나리오와 그 해안 거리 래스터를 만들었다.", "Coastline scenarios from DEM thresholds and distance to coast."), "findings": []}}


# ----------------------------------------------------------------------------- R8: cosine fit of sequential teeth
def cosfit(x, y):
    """δ = M + A·cos(2π(x − x0)/X) by least squares over a grid of periods X (then refined); returns dict or None."""
    from scipy.optimize import curve_fit
    x, y = np.asarray(x, float), np.asarray(y, float)
    span = float(np.ptp(x))
    if len(x) < 4 or span <= 0:
        return None
    best = None
    for X in np.linspace(span * 0.4, span * 3.0, 80):
        A_ = np.column_stack([np.ones(len(x)), np.cos(2 * np.pi * x / X), np.sin(2 * np.pi * x / X)])
        c, *_ = np.linalg.lstsq(A_, y, rcond=None)
        sse = float(((A_ @ c - y) ** 2).sum())
        if best is None or sse < best[0]:
            best = (sse, X, c)
    _, X, c = best
    A, x0 = math.hypot(c[1], c[2]), math.atan2(c[2], c[1]) * X / (2 * np.pi)
    f = lambda xx, M, A, x0, X: M + A * np.cos(2 * np.pi * (xx - x0) / X)
    try:
        (M, A, x0, X), _ = curve_fit(f, x, y, p0=[c[0], A, x0, X], maxfev=20000)
    except Exception:
        M = c[0]
    if A < 0:
        A, x0 = -A, x0 + X / 2
    x0 = x0 % X
    pred = f(x, M, A, x0, X)
    ss = float(((y - y.mean()) ** 2).sum())
    return {"M": float(M), "A": float(A), "X": float(X), "x0": float(x0), "R2": 1 - float(((y - pred) ** 2).sum()) / ss if ss > 0 else float("nan"),
            "RMSE": float(np.sqrt(np.mean((y - pred) ** 2))), "n": len(x), "span": span}


def op_cosfit(payload, lang):
    rows = payload.get("rows") or []
    iso = payload.get("isotope") or "d18O"
    crown = payload.get("crown") or {}
    df = pd.DataFrame(rows)
    if not len(df):
        raise ValueError(tr(lang, "순차 자료가 없습니다 (개체, 위치, 값).", "No sequential data (specimen, position, value)."))
    df["x"], df["v"] = pd.to_numeric(df["x"], errors="coerce"), pd.to_numeric(df["v"], errors="coerce")
    df = df.dropna(subset=["x", "v"])
    out, fits = [], {}
    for sid, g in df.groupby(df["id"].astype(str), sort=False):
        r = cosfit(g["x"].values, g["v"].values)
        if r is None:
            continue
        ok = r["n"] >= 8 and r["span"] >= r["X"] * 0.9
        fits[sid] = (g, r, ok)
        ch = crown.get(sid)
        out.append([sid, iso, r["n"], round(r["M"], 3), round(r["A"], 3), round(r["X"], 2), round(r["x0"], 2), round(r["R2"], 3), round(r["RMSE"], 3), "", "Y" if ok else "N",
                    ch if _isnum(ch) else "", round(r["x0"] / r["X"], 2)])
    cols = ["specimen_id", "isotope", "n_points", "M_mean", "A_amp", "X_period_mm", "x0_mm", "R2", "RMSE", "A_corrected", "fit_ok", "crown_height_mm", "x0_ratio"]
    ids = list(fits)[:12]
    figures = {}
    if ids:
        nc = min(3, len(ids))
        nr_ = int(math.ceil(len(ids) / nc))
        fig, axes = plt.subplots(nr_, nc, figsize=(3.8 * nc, 2.6 * nr_), squeeze=False)
        for ax in axes.ravel()[len(ids):]:
            ax.axis("off")
        for ax, sid in zip(axes.ravel(), ids):
            g, r, ok = fits[sid]
            xs = np.linspace(g["x"].min(), g["x"].max(), 200)
            ax.plot(g["x"], g["v"], "o", ms=3.5, color="#1a1b1d")
            ax.plot(xs, r["M"] + r["A"] * np.cos(2 * np.pi * (xs - r["x0"]) / r["X"]), color=PALETTE[0] if ok else "#c0392b", lw=1.4)
            ax.set_title(f"{sid}: A {r['A']:.2f}, X {r['X']:.1f}, x0/X {r['x0'] / r['X']:.2f}{'' if ok else ' (fit_ok = N)'}", fontsize=7.5, loc="left")
            ax.tick_params(labelsize=7)
        fig.tight_layout()
        figures["cos"] = fig_out("rc_cos", tr(lang, "R8 순차 치아 코사인 적합", "R8 cosine fits"), fig)
    layers = []
    if payload.get("band_key") in G.RASTERS and _isnum(payload.get("band_value")):
        r = G.RASTERS[payload["band_key"]]
        tol = float(payload.get("band_tol") or 0.25)
        z = np.asarray(r["z"], float)
        layers.append(_add("r8_band", np.where(np.isfinite(z), (np.abs(z - float(payload["band_value"])) <= tol).astype(float), np.nan), r,
                           tr(lang, f"R8 띠: |{r['name']} − {float(payload['band_value']):g}| ≤ {tol:g}", f"R8 band |{r['name']} − value| ≤ {tol:g}"), "", "band", "Purples", 0, 1))
    return {"tables": {"t12": table(tr(lang, "R8 코사인 적합 결과 (T12 양식)", "R8 cosine fits (form T12)"), pd.DataFrame(out, columns=cols),
                                    tr(lang, "모형 δ = M + A·cos(2π(x − x0)/X), x는 입력 위치(dist_ERJ_mm 등). 점 8개 미만이거나 한 주기를 다 덮지 않으면 fit_ok = N이고 진폭을 해석하지 않습니다. 감쇠 보정 진폭은 비워 둡니다(Passey & Cerling 2002 순·역모형 필요).",
                                       "δ = M + A·cos(2π(x − x0)/X). fit_ok = N with fewer than 8 points or less than one cycle; damping correction not applied."))},
            "figures": figures, "layers": layers,
            "summary": {"methods": tr(lang, "개체마다 코사인 모형을 주기 격자 탐색 후 비선형 최소제곱(scipy curve_fit, R의 nls와 같은 모형)으로 맞췄다.", "Cosine model fitted per specimen by grid search then non-linear least squares."),
                        "findings": [tr(lang, f"개체 {len(out)}건 적합, fit_ok = Y {sum(r[10] == 'Y' for r in out)}건.", f"{len(out)} fitted, {sum(r[10] == 'Y' for r in out)} with fit_ok = Y.")]}}


# ----------------------------------------------------------------------------- R9: integration
def op_combine(payload, lang):
    post = payload.get("post")
    if post not in G.RASTERS:
        raise ValueError(tr(lang, "할당 확률면(R4)을 고르세요.", "Choose an assignment posterior (R4)."))
    ref = G.RASTERS[post]
    p = np.nan_to_num(np.asarray(ref["z"], float))
    p = p / p.sum() if p.sum() > 0 else p
    hab = _on_grid(payload["hab"], ref) if payload.get("hab") in G.RASTERS else None
    if hab is not None:
        lo, hi = np.nanmin(hab), np.nanmax(hab)
        hab = np.nan_to_num((hab - lo) / (hi - lo if hi > lo else 1))
    tkey = payload.get("time") if payload.get("time") in G.RASTERS else None
    tmin = _on_grid(tkey, ref) if tkey else None
    hours = [float(h) for h in payload.get("hours") or [2, 4]]
    bases = [float(b) for b in payload.get("bases") or [0.3, 0.5, 0.7]]
    area = G.cell_area_km2(ref) * np.ones(p.shape)
    frac = float(payload.get("top", 0.1))
    layers, rows, tops = [], [], []
    for lab, b in zip("ABC", bases):
        c = p * (b + (1 - b) * hab) if hab is not None else p.copy()
        c = c / c.sum() if c.sum() > 0 else c
        m = top_area(c, area, frac)
        tops.append(m)
        row = [lab, b]
        for h in hours:
            row.append(float(c[np.isfinite(tmin) & (tmin <= h * 60)].sum()) if tmin is not None else None)
        rows.append(row)
        layers.append(_add(f"comb_{lab}", np.where(np.isfinite(ref["z"]), c, np.nan), ref, tr(lang, f"R9 통합 {lab}: 사후확률 × ({b:g} + {1 - b:g}·적합도)", f"R9 combined {lab}"), "", "posterior", "YlOrRd"))
    jac = []
    for i in range(len(tops)):
        for j in range(i + 1, len(tops)):
            a, b_ = tops[i], tops[j]
            jac.append([f"{'ABC'[i]}–{'ABC'[j]}", float((a & b_).sum() / max(1, (a | b_).sum()))])
    cols = [tr(lang, "안", "scheme"), tr(lang, "바닥값 c", "floor c")] + [tr(lang, f"{h:g}시간권 안 확률", f"prob. within {h:g} h") for h in hours]
    tables = {"combine": table(tr(lang, "R9 통합 결과 (가중치 3안)", "R9 integration (three schemes)"), pd.DataFrame(rows, columns=cols),
                               tr(lang, "결합식: 사후확률 × (c + (1 − c) × 서식적합도[0–1]), 합이 1이 되게 다시 나눔. c는 ‘적합도가 0이어도 완전히 배제하지 않는다’는 가정입니다.",
                                  "posterior × (c + (1 − c) × suitability), renormalised; c keeps unsuitable cells possible.")),
              "combine_overlap": table(tr(lang, f"상위 {frac:.0%} 영역의 겹침 (Jaccard)", f"Overlap of top {frac:.0%} areas (Jaccard)"), pd.DataFrame(jac, columns=[tr(lang, "비교", "pair"), "Jaccard"]),
                                       tr(lang, "1에 가까울수록 가중치를 바꿔도 결론(상위 영역)이 같습니다. 0.5 아래면 결론이 가중치에 달려 있다고 보고하십시오.",
                                          "Near 1: the conclusion does not depend on the weights."))}
    return {"tables": tables, "figures": {}, "layers": layers,
            "summary": {"methods": tr(lang, f"할당 확률면에 서식적합도를 바닥값 c = {', '.join(f'{b:g}' for b in bases)}의 세 안으로 곱하고, 도보 시간권 안의 확률 합과 상위 영역의 겹침으로 민감도를 보았다.",
                                      "Posterior × suitability under three floors; probability within walking time and overlap of top areas as sensitivity."),
                        "findings": [tr(lang, "가중치 안끼리 상위 영역 겹침: " + ", ".join(f"{a} {b:.2f}" for a, b in jac), "Overlap: " + ", ".join(f"{a} {b:.2f}" for a, b in jac))]}}


# ----------------------------------------------------------------------------- raster calculator
SAFE = {n: getattr(np, n) for n in ("abs", "sqrt", "exp", "log", "log10", "sin", "cos", "tan", "arctan", "minimum", "maximum", "where", "clip", "isfinite", "nan", "pi", "nanmean", "nanstd", "nanmax", "nanmin", "nansum")}


def op_calc(payload, lang):
    """Expression over rasters r1, r2 … (all on the grid of r1), e.g. abs(r1 - (-4.7)) <= 0.25 or r1 * (0.3 + 0.7 * r2)."""
    keys = [k for k in payload.get("keys") or [] if k in G.RASTERS]
    expr = str(payload.get("expr") or "").strip()
    if not keys or not expr:
        raise ValueError(tr(lang, "래스터와 식을 넣으세요 (r1, r2 …).", "Choose rasters and an expression (r1, r2 …)."))
    if "__" in expr or "import" in expr or "lambda" in expr:
        raise ValueError(tr(lang, "식에는 r1, r2 … 와 수학 함수만 씁니다.", "Use only r1, r2 … and maths functions."))
    ref = G.RASTERS[keys[0]]
    ns = dict(SAFE)
    for i, k in enumerate(keys):
        ns[f"r{i + 1}"] = _on_grid(k, ref)
    with np.errstate(all="ignore"):
        # the expression is typed by the user and runs in their own browser (the same trust as the Python editor);
        # builtins are removed and dunder/import/lambda refused only to catch mistakes early
        z = np.asarray(eval(expr, {"__builtins__": {}}, ns), float)
    if z.shape != ref["z"].shape:
        z = np.broadcast_to(z, ref["z"].shape).astype(float)
    z = np.where(np.isfinite(np.asarray(ref["z"], float)), z, np.nan)
    name = payload.get("name") or expr[:40]
    lay = _add("calc_" + str(abs(hash(expr)) % 10 ** 6), z, ref, name, "", "value", payload.get("cmap") or "viridis", group=payload.get("group") or "")
    return {"tables": {"calc": table(tr(lang, "래스터 계산", "Raster calculation"), pd.DataFrame([[expr, ", ".join(f"r{i + 1} = {G.RASTERS[k]['name']}" for i, k in enumerate(keys)), float(np.nanmin(z)), float(np.nanmax(z))]],
                                                                                         columns=[tr(lang, "식", "expression"), tr(lang, "래스터", "rasters"), "min", "max"]))},
            "figures": {}, "layers": [lay], "summary": {"methods": "", "findings": []}}


# ----------------------------------------------------------------------------- code editor (Python)
def run_code(payload, lang):
    """Runs the user's own Python in this browser's Pyodide worker with the workbench data in scope."""
    import contextlib, io, traceback
    T = {n: pd.DataFrame(t.get("rows") or [], columns=t.get("cols") or None) for n, t in (payload.get("tables") or {}).items()}
    tables, layers = {}, []

    def show(df, title=None):
        tables[f"code_t{len(tables)}"] = table(str(title or f"table {len(tables) + 1}"), pd.DataFrame(df).reset_index() if not isinstance(df, pd.DataFrame) or df.index.name else pd.DataFrame(df))

    def add_raster(z, like, name="code result", unit="", cmap="viridis", kind="value"):
        ref = G.RASTERS[like]
        layers.append(_add(f"code_{len(layers)}_{abs(hash(name)) % 10**6}", np.asarray(z, float), ref, str(name), unit, kind, cmap))
        return layers[-1]["key"]

    def grid(key):
        """(values, lat centres, lon centres) of a raster."""
        r = G.RASTERS[key]
        return np.asarray(r["z"], float), *G.centers(r)

    def pts(df, lat=None, lon=None, id=None):
        """Table rows -> recipe points [{lat, lon, id, vals}] (latitude/longitude columns found by name when not given)."""
        cols = [str(c) for c in df.columns]
        f = lambda pat: next((c for c in cols if re.search(pat, c, re.I)), None)
        lat, lon = lat or f(r"^(위도|lat|latitude)$") or f("위도|lat"), lon or f(r"^(경도|lon|lng|longitude)$") or f("경도|lon|lng")
        out = []
        for i, r in enumerate(df.to_dict("records")):
            if _isnum(r.get(lat)) and _isnum(r.get(lon)):
                out.append({"lat": _num(r[lat]), "lon": _num(r[lon]), "id": str(r.get(id) if id else i + 1), "vals": r})
        return out

    def recipe(op, **kw):
        """Run a workbench recipe (lisa, isoscape_cov, assign, delta, sealevel, cosfit, combine, calc); its tables and layers join the output."""
        res = OPS[op](kw, lang)
        tables.update({f"{op}_{k}": v for k, v in (res.get("tables") or {}).items()})
        layers.extend(res.get("layers") or [])
        return res

    plt.close("all")
    ns = {"np": np, "pd": pd, "plt": plt, "stats": stats, "ndimage": ndimage, "G": G, "RASTERS": G.RASTERS, "T": T,
          "show": show, "add_raster": add_raster, "grid": grid, "sample": G.sample, "pts": pts, "recipe": recipe}
    buf, ok = io.StringIO(), True
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            exec(compile(str(payload.get("code") or ""), "<editor>", "exec"), ns)
        except Exception:
            ok = False
            traceback.print_exc(limit=-3)
    figures = {f"f{i}": fig_out(f"code_fig_{i}", f"Figure {i + 1}", plt.figure(n)) for i, n in enumerate(plt.get_fignums())}
    return {"stdout": buf.getvalue()[-50000:], "ok": ok, "tables": tables, "figures": figures, "layers": layers,
            "summary": {"findings": [tr(lang, "실행했습니다." if ok else "오류가 났습니다 (출력 참조).", "Done." if ok else "Error (see output).")]}}


OPS = {"lisa": op_lisa, "isoscape_cov": op_isoscape_cov, "assign": op_assign, "delta": op_delta, "sealevel": op_sealevel, "cosfit": op_cosfit, "combine": op_combine, "calc": op_calc}


def run(op: str, payload: dict, lang: str = "ko") -> dict:
    return OPS[op](payload, lang)
