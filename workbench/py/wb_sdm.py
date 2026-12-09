"""Species / site distribution models (SDM) for presence and background data.

MaxEnt is fitted as an infinitely weighted logistic regression (Fithian & Hastie 2013; Renner & Warton 2013),
the formulation also used by maxnet (Phillips et al. 2017) and elapid (Anderson 2023):
  features: linear, quadratic, product and hinge transforms of the covariates, scaled with the background range;
  L1 (lasso) regularisation whose strength is set by the regularisation multiplier β;
  presences weight 1, background weight 100;
  output: cloglog transform 1 − exp(−exp(H)·raw), raw = exp(η) normalised over the background, H its entropy.
GLM: logistic regression on linear and quadratic terms (L2). Random forest: balanced random forest (Breiman 2001).
Evaluation: k-fold AUC (random or spatial blocks), permutation importance, response curves.
Projection: the fitted model is applied to another set of rasters with the same variable names
(for example PaleoClim layers for the Mid-Holocene or LGM).
"""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
import pandas as pd

import matplotlib.pyplot as plt

from wb_common import MUTED, PALETTE, fig_out, table, tr
import wb_gis as G


# ----------------------------------------------------------------------------- features
class Features:
    def __init__(self, kinds="lqh", n_hinge=10):
        self.kinds, self.n_hinge = kinds, n_hinge

    def fit(self, Xb):
        self.lo = np.nanpercentile(Xb, 0.5, axis=0)
        self.hi = np.nanpercentile(Xb, 99.5, axis=0)
        self.hi = np.where(self.hi > self.lo, self.hi, self.lo + 1)
        self.knots = [np.linspace(0, 1, self.n_hinge + 2)[1:-1] for _ in range(Xb.shape[1])]
        return self

    def transform(self, X):
        S = np.clip((X - self.lo) / (self.hi - self.lo), -0.5, 1.5)
        cols, names = [], []
        p = S.shape[1]
        if "l" in self.kinds:
            cols.append(S)
            names += [f"L{j}" for j in range(p)]
        if "q" in self.kinds:
            cols.append(S ** 2)
            names += [f"Q{j}" for j in range(p)]
        if "p" in self.kinds and p > 1:
            pr = [S[:, a] * S[:, b] for a in range(p) for b in range(a + 1, p)]
            cols.append(np.column_stack(pr))
            names += [f"P{a}{b}" for a in range(p) for b in range(a + 1, p)]
        if "h" in self.kinds:
            for j in range(p):
                k = self.knots[j]
                cols.append(np.maximum(0, S[:, [j]] - k[None, :]) / (1 - k[None, :]))
                cols.append(np.maximum(0, k[None, :] - S[:, [j]]) / k[None, :])
                names += [f"H{j}+{v:.2f}" for v in k] + [f"H{j}-{v:.2f}" for v in k]
        self.names = names
        return np.column_stack(cols)


def l1_logistic(**kw):
    """L1 logistic regression for scikit-learn before and after `penalty` was replaced by `l1_ratio` (1.8+)."""
    from sklearn.linear_model import LogisticRegression
    import inspect
    if "penalty" in inspect.signature(LogisticRegression).parameters:
        return LogisticRegression(penalty="l1", **kw)
    return LogisticRegression(l1_ratio=1.0, **kw)


class Maxent:
    def __init__(self, kinds="lqh", beta=1.0, bg_weight=100.0):
        self.kinds, self.beta, self.bgw = kinds, beta, bg_weight

    def fit(self, Xp, Xb):
        from sklearn.linear_model import LogisticRegression
        self.f = Features(self.kinds).fit(Xb)
        Fp, Fb = self.f.transform(Xp), self.f.transform(Xb)
        npres = len(Fp)
        # maxnet-style regularisation: lambda_j = beta * class multiplier * sd_j(presences) / sqrt(n),
        # applied through column scaling so that a single liblinear C = 1 gives a per-feature L1 penalty
        mult = np.array([0.5 if nm.startswith("H") else 1.0 for nm in self.f.names])
        sd = np.maximum(np.std(Fp, axis=0), 0.01 + np.zeros(Fp.shape[1]))
        lam = self.beta * mult * sd / math.sqrt(npres)
        self.scale = 1.0 / (npres * lam)
        X = np.vstack([Fp, Fb]) * self.scale
        y = np.r_[np.ones(npres), np.zeros(len(Fb))]
        w = np.r_[np.ones(npres), np.full(len(Fb), self.bgw)]
        self.m = l1_logistic(C=1.0, solver="liblinear", max_iter=5000, tol=1e-6)
        self.m.fit(X, y, sample_weight=w)
        eta_b = self.m.decision_function(Fb * self.scale)
        self.shift = eta_b.max()
        raw_b = np.exp(eta_b - self.shift)
        self.norm = raw_b.sum()
        rb = raw_b / self.norm
        self.H = float(-np.sum(rb * np.log(np.maximum(rb, 1e-300))))
        self.nb = len(Fb)
        return self

    def predict(self, X):
        raw = np.exp(self.m.decision_function(self.f.transform(X) * self.scale) - self.shift) / self.norm
        return 1 - np.exp(-np.exp(self.H) * raw)

    def n_features(self):
        return int(np.sum(np.abs(self.m.coef_) > 1e-10))


class GLM:
    def fit(self, Xp, Xb):
        from sklearn.linear_model import LogisticRegression
        self.f = Features("lq").fit(Xb)
        X = np.vstack([self.f.transform(Xp), self.f.transform(Xb)])
        y = np.r_[np.ones(len(Xp)), np.zeros(len(Xb))]
        self.m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000)
        self.m.fit(X, y)
        return self

    def predict(self, X):
        return self.m.predict_proba(self.f.transform(X))[:, 1]

    def n_features(self):
        return int(self.m.coef_.size)


class RF:
    def fit(self, Xp, Xb):
        from sklearn.ensemble import RandomForestClassifier
        X = np.vstack([Xp, Xb])
        y = np.r_[np.ones(len(Xp)), np.zeros(len(Xb))]
        self.m = RandomForestClassifier(n_estimators=200, min_samples_leaf=5, class_weight="balanced_subsample", random_state=1, n_jobs=1)
        self.m.fit(X, y)
        return self

    def predict(self, X):
        return self.m.predict_proba(X)[:, 1]

    def n_features(self):
        return int(self.m.n_features_in_)


def make(model, opts):
    if model == "glm":
        return GLM()
    if model == "rf":
        return RF()
    return Maxent(opts.get("features", "lqh"), float(opts.get("beta", 1.0)))


def auc(pp, pb):
    from sklearn.metrics import roc_auc_score
    pp, pb = pp[np.isfinite(pp)], pb[np.isfinite(pb)]
    if len(pp) < 2 or len(pb) < 2:
        return float("nan")
    return float(roc_auc_score(np.r_[np.ones(len(pp)), np.zeros(len(pb))], np.r_[pp, pb]))


# ----------------------------------------------------------------------------- data
def stack(keys, ref_key=None):
    """Covariate matrix on the grid of the first raster; other rasters are sampled at its cell centres."""
    ref = G.RASTERS[ref_key or keys[0]]
    lat, lon = G.centers(ref)
    LAT, LON = np.meshgrid(lat, lon, indexing="ij")
    cols = []
    for k in keys:
        r = G.RASTERS[k]
        if r["z"].shape == ref["z"].shape and all(abs(r[b] - ref[b]) < 1e-9 for b in ("south", "west", "north", "east")):
            cols.append(r["z"].ravel().astype(float))
        else:
            cols.append(G.sample(r, LAT.ravel(), LON.ravel()))
    X = np.column_stack(cols)
    valid = np.all(np.isfinite(X), axis=1)
    return ref, X, valid


def fig_response(names, curves, lang, model_name):
    k = len(names)
    ncol = min(k, 4)
    nrow = math.ceil(k / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(2.9 * ncol + 0.4, 2.5 * nrow + 0.4), squeeze=False)
    for i, nm in enumerate(names):
        ax = axes[i // ncol][i % ncol]
        x, y, rug = curves[i]
        ax.plot(x, y, color="#2a78d6", lw=1.8)
        ax.plot(rug, np.zeros_like(rug) - 0.03, "|", color="#eb6834", ms=6, alpha=0.6)
        ax.set_ylim(-0.06, 1.02)
        ax.set_title(nm, fontsize=9)
        if i % ncol == 0:
            ax.set_ylabel(tr(lang, "적합도", "suitability"))
    for j in range(k, nrow * ncol):
        axes[j // ncol][j % ncol].set_visible(False)
    fig.suptitle(tr(lang, f"반응곡선 ({model_name}; 다른 변수는 배경 중앙값) · 주황 눈금: 출현 지점 값", f"Response curves ({model_name}; other variables at background median) · orange ticks: presences"),
                 fontsize=9, color=MUTED, x=0.01, ha="left")
    fig.tight_layout()
    return fig


def fig_importance(names, imp, lang):
    fig, ax = plt.subplots(figsize=(5.6, 0.36 * len(names) + 1.2))
    o = np.argsort(imp)
    ax.barh(np.array(names)[o], np.array(imp)[o], color="#2a78d6")
    ax.set_xlabel(tr(lang, "순열 중요도 (AUC 감소, %)", "permutation importance (AUC loss, %)"))
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return fig


def fig_roc(pp, pb, lang):
    from sklearn.metrics import roc_curve
    y = np.r_[np.ones(len(pp)), np.zeros(len(pb))]
    fpr, tpr, _ = roc_curve(y, np.r_[pp, pb])
    fig, ax = plt.subplots(figsize=(4.2, 4.0))
    ax.plot(fpr, tpr, color="#e34948", lw=1.8, label=f"AUC = {auc(pp, pb):.3f}")
    ax.plot([0, 1], [0, 1], color="#807e77", lw=0.8, ls="--")
    ax.set_xlabel(tr(lang, "배경 중 예측 비율 (1 − 특이도)", "fraction of background predicted (1 − specificity)"))
    ax.set_ylabel(tr(lang, "출현 지점 적중률 (민감도)", "presences predicted (sensitivity)"))
    ax.legend(loc="lower right")
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- main
def run(payload: dict, lang: str) -> dict:
    keys = [k for k in payload.get("keys") or [] if k in G.RASTERS]
    if len(keys) < 1:
        raise ValueError(tr(lang, "환경 변수(래스터)를 하나 이상 고르세요.", "Choose at least one environmental raster."))
    pts = payload.get("points") or []
    lat = np.array([p["lat"] for p in pts], float)
    lon = np.array([p["lon"] for p in pts], float)
    model_key = payload.get("model", "maxent")
    model_name = {"maxent": "MaxEnt", "glm": "GLM", "rf": "Random forest"}.get(model_key, model_key)
    rng = np.random.default_rng(int(payload.get("seed", 1)))
    names = [G.RASTERS[k]["name"] for k in keys]
    ref, Xg, valid = stack(keys)
    nr, nc = ref["z"].shape
    # presences: one per cell (duplicates in the same cell removed)
    _, _, dlat, dlon = G.grid_info(ref)
    ri = np.floor((ref["north"] - lat) / dlat).astype(int)
    ci = np.floor((lon - ref["west"]) / dlon).astype(int)
    inside = (ri >= 0) & (ri < nr) & (ci >= 0) & (ci < nc)
    cell = np.where(inside, ri * nc + ci, -1)
    keep = inside & np.r_[[True] * len(cell)]
    keep &= np.array([valid[c] if c >= 0 else False for c in cell])
    uniq, first = np.unique(cell[keep], return_index=True)
    pidx = np.where(keep)[0][first]
    n_dup = int(keep.sum() - len(pidx))
    n_out = int((~keep).sum())
    if len(pidx) < 5:
        raise ValueError(tr(lang, f"환경 자료가 있는 출현 지점이 {len(pidx)}개뿐입니다. 5개 이상 필요합니다.", f"Only {len(pidx)} presences have environmental data; at least 5 are needed."))
    Xp = Xg[uniq]
    plat, plon = lat[pidx], lon[pidx]
    vcells = np.flatnonzero(valid)
    nbg = int(min(payload.get("n_bg", 10000), len(vcells)))
    bcells = rng.choice(vcells, size=nbg, replace=False)
    Xb = Xg[bcells]
    blat = ref["north"] - (bcells // nc + 0.5) * dlat
    blon = ref["west"] + (bcells % nc + 0.5) * dlon

    # cross-validation folds
    k = int(payload.get("folds", 5))
    cvmode = payload.get("cv", "random")
    if cvmode == "block":
        nb = max(2, int(round(math.sqrt(k * 2))))
        def block(la, lo):
            bi = np.clip(((la - ref["south"]) / (ref["north"] - ref["south"]) * nb).astype(int), 0, nb - 1)
            bj = np.clip(((lo - ref["west"]) / (ref["east"] - ref["west"]) * nb).astype(int), 0, nb - 1)
            return (bi * nb + bj) % k
        fp, fb = block(plat, plon), block(blat, blon)
    else:
        fp, fb = rng.integers(0, k, len(Xp)), rng.integers(0, k, len(Xb))
    tests, trains = [], []
    oof = np.full(len(Xp), np.nan)
    for f in range(k):
        if (fp == f).sum() < 1 or (fp != f).sum() < 3:
            continue
        m = make(model_key, payload).fit(Xp[fp != f], Xb[fb != f])
        oof[fp == f] = m.predict(Xp[fp == f])
        tests.append(auc(oof[fp == f], m.predict(Xb[fb == f])))
        trains.append(auc(m.predict(Xp[fp != f]), m.predict(Xb[fb != f])))
    model = make(model_key, payload).fit(Xp, Xb)
    pp, pb = model.predict(Xp), model.predict(Xb)
    auc_full = auc(pp, pb)
    thr10 = float(np.nanpercentile(oof, 10)) if np.isfinite(oof).sum() >= 3 else float(np.percentile(pp, 10))
    # permutation importance
    imp = []
    for j in range(Xp.shape[1]):
        drops = []
        for _ in range(3):
            Xp2, Xb2 = Xp.copy(), Xb.copy()
            allv = np.r_[Xp2[:, j], Xb2[:, j]]
            rng.shuffle(allv)
            Xp2[:, j], Xb2[:, j] = allv[:len(Xp2)], allv[len(Xp2):]
            drops.append(max(0.0, auc_full - auc(model.predict(Xp2), model.predict(Xb2))))
        imp.append(float(np.mean(drops)))
    tot = sum(imp) or 1.0
    imp_pct = [100 * v / tot for v in imp]
    # response curves
    med = np.nanmedian(Xb, axis=0)
    curves = []
    for j in range(Xp.shape[1]):
        lo_, hi_ = np.nanpercentile(Xb[:, j], [1, 99])
        xs = np.linspace(lo_, hi_, 120)
        Xc = np.tile(med, (120, 1))
        Xc[:, j] = xs
        curves.append((xs, model.predict(Xc), Xp[:, j]))
    # prediction map
    pred = np.full(nr * nc, np.nan)
    pred[valid] = model.predict(Xg[valid])
    pred = pred.reshape(nr, nc)
    group = G.RASTERS[keys[0]]["group"]
    pkey = "sdm_pred"
    G.add_raster(pkey, pred, ref["south"], ref["west"], ref["north"], ref["east"],
                 tr(lang, f"{model_name} 적합도{(' (' + group + ')') if group else ''}", f"{model_name} suitability{(' (' + group + ')') if group else ''}"), "", "sdm", group, "YlGnBu", 0, 1)
    layers = [G.layer_out(pkey)]
    area_cell = G.cell_area_km2(ref)
    area_above = float(np.nansum(np.where(pred >= thr10, area_cell, 0)))
    area_all = float(np.nansum(np.where(np.isfinite(pred), area_cell, 0)))
    # projection to other periods: rasters in another group with the same names
    proj_rows = []
    for g in payload.get("project_groups") or []:
        by_name = {G.RASTERS[x]["name"]: x for x in G.RASTERS if G.RASTERS[x]["group"] == g}
        miss = [nm for nm in names if nm not in by_name]
        if miss:
            proj_rows.append([g, tr(lang, f"변수 없음: {', '.join(miss)}", f"missing: {', '.join(miss)}"), None, None])
            continue
        pk = [by_name[nm] for nm in names]
        r2, X2, v2 = stack(pk)
        p2 = np.full(X2.shape[0], np.nan)
        p2[v2] = model.predict(X2[v2])
        p2 = p2.reshape(r2["z"].shape)
        key2 = f"sdm_pred_{g}"
        G.add_raster(key2, p2, r2["south"], r2["west"], r2["north"], r2["east"], tr(lang, f"{model_name} 적합도 ({g} 투영)", f"{model_name} suitability (projected to {g})"), "", "sdm", g, "YlGnBu", 0, 1)
        layers.append(G.layer_out(key2))
        a2 = G.cell_area_km2(r2)
        above2 = float(np.nansum(np.where(p2 >= thr10, a2, 0)))
        # novel conditions: outside the training range of any variable (simple MESS-like check)
        lo_b, hi_b = np.nanmin(Xb, axis=0), np.nanmax(Xb, axis=0)
        novel = float(np.mean(np.any((X2[v2] < lo_b) | (X2[v2] > hi_b), axis=1))) * 100 if v2.any() else None
        proj_rows.append([g, tr(lang, "투영함", "projected"), above2, novel])
    figures = {
        "resp": fig_out("gis_sdm_resp", tr(lang, "반응곡선", "Response curves"), fig_response(names, curves, lang, model_name)),
        "imp": fig_out("gis_sdm_imp", tr(lang, "변수 중요도", "Variable importance"), fig_importance(names, imp_pct, lang)),
        "roc": fig_out("gis_sdm_roc", tr(lang, "ROC 곡선 (출현 지점 대 배경)", "ROC curve (presences vs background)"), fig_roc(pp, pb, lang)),
    }
    cv_mean = float(np.nanmean(tests)) if tests else float("nan")
    cv_sd = float(np.nanstd(tests)) if tests else float("nan")
    tables = {
        "sdm_eval": table(tr(lang, f"{model_name} 모형 평가", f"{model_name} model evaluation"), pd.DataFrame([
            [tr(lang, "출현 지점 (셀 중복 제거)", "presences (one per cell)"), len(Xp)], [tr(lang, "배경 지점", "background points"), nbg],
            [tr(lang, "학습 AUC (전체 자료)", "training AUC (all data)"), auc_full],
            [tr(lang, f"교차검증 AUC ({len(tests)}겹, {'공간 블록' if cvmode == 'block' else '무작위'})", f"cross-validated AUC ({len(tests)} folds, {'spatial blocks' if cvmode == 'block' else 'random'})"), f"{cv_mean:.3f} ± {cv_sd:.3f}" if tests else "–"],
            [tr(lang, "학습-검증 AUC 차이 (과적합 지표)", "training − test AUC (overfitting)"), (float(np.nanmean(trains)) - cv_mean) if tests else None],
            [tr(lang, "10% 누락 기준값 (교차검증 예측)", "10th-percentile presence threshold (cross-validated)"), thr10],
            [tr(lang, "기준값 이상 면적 (km²)", "area above threshold (km²)"), area_above], [tr(lang, "전체 면적 (km²)", "total area (km²)"), area_all],
            [tr(lang, "사용한 특성 수", "features used"), model.n_features()]], columns=[tr(lang, "항목", "item"), tr(lang, "값", "value")]),
            tr(lang, "AUC 0.5는 무작위, 0.7 이상 쓸 만함, 0.9 이상 매우 좋음. 배경과 비교한 AUC이므로 '출현/부재' AUC보다 낮게 나오는 것이 정상입니다. 공간 블록 교차검증이 공간 자기상관을 고려한 더 엄격한 평가입니다.",
               "AUC 0.5 is random, ≥ 0.7 useful, ≥ 0.9 very good. This AUC compares presences with background, so it is lower than a presence–absence AUC. Spatial-block cross-validation is stricter because it allows for spatial autocorrelation.")),
        "sdm_imp": table(tr(lang, "변수 중요도 (순열)", "Variable importance (permutation)"),
                         pd.DataFrame({tr(lang, "변수", "variable"): names, tr(lang, "중요도 (%)", "importance (%)"): imp_pct}).sort_values(tr(lang, "중요도 (%)", "importance (%)"), ascending=False)),
    }
    if proj_rows:
        tables["sdm_proj"] = table(tr(lang, "다른 시기·자료로 투영", "Projection to other periods or layers"),
                                   pd.DataFrame(proj_rows, columns=[tr(lang, "레이어 묶음", "layer group"), tr(lang, "상태", "status"), tr(lang, "기준값 이상 면적 (km²)", "area above threshold (km²)"), tr(lang, "학습 범위 밖 조건 (%)", "novel conditions (%)")]),
                                   tr(lang, "학습 범위 밖 조건(외삽)이 많은 곳의 투영은 신뢰도가 낮습니다.", "Projections where conditions lie outside the training range (extrapolation) are less reliable."))
    notes = []
    if n_dup:
        notes.append(tr(lang, f"같은 셀에 있는 출현 지점 {n_dup}개는 하나로 합쳤습니다.", f"{n_dup} presences in the same cell were merged."))
    if n_out:
        notes.append(tr(lang, f"환경 자료가 없는 곳(범위 밖·바다)의 지점 {n_out}개는 제외했습니다.", f"{n_out} points without environmental data were excluded."))
    if len(Xp) < 15:
        notes.append(tr(lang, "출현 지점이 15개 미만이면 모형이 불안정합니다. 선형·이차 특성만 쓰고 β를 크게(2–4) 하세요.", "With fewer than 15 presences the model is unstable; use linear and quadratic features and a larger β (2–4)."))
    top = names[int(np.argmax(imp_pct))]
    meth = {"maxent": tr(lang, f"MaxEnt는 출현-배경 자료에 대한 가중 로지스틱 회귀(배경 가중치 100, L1 정칙화; Fithian & Hastie 2013; Phillips et al. 2017)로 적합하였다. 특성은 {payload.get('features', 'lqh')}(l 선형, q 이차, p 곱, h 힌지), 정칙화 배수 β = {payload.get('beta', 1.0)}이며, 출력은 cloglog 적합도(0–1)이다.",
                                 f"MaxEnt was fitted as a weighted logistic regression on presence–background data (background weight 100, L1 regularisation; Fithian & Hastie 2013; Phillips et al. 2017) with features {payload.get('features', 'lqh')} (l linear, q quadratic, p product, h hinge), regularisation multiplier β = {payload.get('beta', 1.0)} and cloglog output (0–1)."),
            "glm": tr(lang, "GLM은 선형·이차항 로지스틱 회귀(클래스 균형 가중)로 적합하였다.", "The GLM was a logistic regression with linear and quadratic terms (balanced class weights)."),
            "rf": tr(lang, "랜덤포레스트는 나무 200그루, 잎 최소 5, 부트스트랩 표본마다 클래스 균형을 맞춰 적합하였다(Breiman 2001).", "The random forest had 200 trees, minimum leaf size 5 and class-balanced bootstrap samples (Breiman 2001).")}[model_key]
    summary = {"methods": tr(lang, f"출현 지점 {len(Xp)}곳(셀당 하나)과 무작위 배경 {nbg}곳으로 환경 변수 {len(names)}개({', '.join(names)})의 분포 모형을 만들었다. " + meth +
                             f" 성능은 {len(tests)}겹 {'공간 블록' if cvmode == 'block' else '무작위'} 교차검증 AUC로, 변수 기여는 순열 중요도로 평가하였다. 이진 지도 기준값은 교차검증 예측에서 출현 지점의 10%가 빠지는 값이다.",
                             f"A distribution model was fitted to {len(Xp)} presences (one per cell) and {nbg} random background points with {len(names)} variables ({', '.join(names)}). " + meth +
                             f" Performance was assessed by {len(tests)}-fold {'spatial-block' if cvmode == 'block' else 'random'} cross-validated AUC and variable contributions by permutation importance. The binary threshold is the 10th percentile of cross-validated presence predictions."),
               "findings": [tr(lang, f"교차검증 AUC = {cv_mean:.3f} ± {cv_sd:.3f} (학습 AUC {auc_full:.3f}).", f"Cross-validated AUC = {cv_mean:.3f} ± {cv_sd:.3f} (training AUC {auc_full:.3f})."),
                            tr(lang, f"가장 중요한 변수: {top} ({max(imp_pct):.0f}%).", f"Most important variable: {top} ({max(imp_pct):.0f}%)."),
                            tr(lang, f"기준값({thr10:.2f}) 이상 적합 면적: {area_above:.0f} km² / {area_all:.0f} km².", f"Area above the threshold ({thr10:.2f}): {area_above:.0f} of {area_all:.0f} km².")] +
                           [tr(lang, f"{r_[0]} 투영: 기준값 이상 {r_[2]:.0f} km², 학습 범위 밖 조건 {r_[3]:.0f}%.", f"Projection to {r_[0]}: {r_[2]:.0f} km² above threshold, {r_[3]:.0f}% novel conditions.") for r_ in proj_rows if r_[2] is not None]}
    return {"layers": layers, "tables": tables, "figures": figures, "notes": notes, "summary": summary}
