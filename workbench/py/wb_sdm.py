"""Citation requirement: results of the MaxEnt option must cite Phillips, Anderson & Schapire (2006), Phillips & Dudik (2008)
and Phillips et al. (2017). This module re-implements the Maxent model and contains no Maxent code (see wb_cite.py).

Species / site distribution models (SDM) for presence and background data.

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
    """MaxEnt feature classes; columns listed in `cat` are categorical and become indicator features."""

    def __init__(self, kinds="lqh", n_hinge=10, cat=()):
        self.kinds, self.n_hinge, self.cat = kinds, n_hinge, list(cat)

    def fit(self, Xb):
        p = Xb.shape[1]
        self.num = [j for j in range(p) if j not in self.cat]
        N = Xb[:, self.num] if self.num else np.zeros((len(Xb), 0))
        self.lo = np.nanpercentile(N, 0.5, axis=0) if N.shape[1] else np.zeros(0)
        self.hi = np.nanpercentile(N, 99.5, axis=0) if N.shape[1] else np.zeros(0)
        self.hi = np.where(self.hi > self.lo, self.hi, self.lo + 1)
        self.knots = [np.linspace(0, 1, self.n_hinge + 2)[1:-1] for _ in self.num]
        self.levels = {j: np.unique(Xb[:, j][np.isfinite(Xb[:, j])]) for j in self.cat}
        return self

    def transform(self, X):
        cols, names = [], []
        if self.num:
            S = np.clip((X[:, self.num] - self.lo) / (self.hi - self.lo), -0.5, 1.5)
            p = S.shape[1]
            if "l" in self.kinds:
                cols.append(S)
                names += [f"L{j}" for j in self.num]
            if "q" in self.kinds:
                cols.append(S ** 2)
                names += [f"Q{j}" for j in self.num]
            if "p" in self.kinds and p > 1:
                cols.append(np.column_stack([S[:, a] * S[:, b] for a in range(p) for b in range(a + 1, p)]))
                names += [f"P{a}{b}" for a in range(p) for b in range(a + 1, p)]
            if "h" in self.kinds:
                for i, j in enumerate(self.num):
                    k = self.knots[i]
                    cols.append(np.maximum(0, S[:, [i]] - k[None, :]) / (1 - k[None, :]))
                    cols.append(np.maximum(0, k[None, :] - S[:, [i]]) / k[None, :])
                    names += [f"H{j}+{v:.2f}" for v in k] + [f"H{j}-{v:.2f}" for v in k]
        for j in self.cat:
            for lv in self.levels[j]:
                cols.append((X[:, [j]] == lv).astype(float))
                names.append(f"C{j}={lv:g}")
        self.names = names
        return np.column_stack(cols) if cols else np.zeros((len(X), 0))


def l1_logistic(**kw):
    """L1 logistic regression for scikit-learn before and after `penalty` was replaced by `l1_ratio` (1.8+)."""
    import sklearn
    from sklearn.linear_model import LogisticRegression
    major, minor = (int(x) for x in sklearn.__version__.split(".")[:2])
    if (major, minor) < (1, 8):
        return LogisticRegression(penalty="l1", **kw)
    return LogisticRegression(l1_ratio=1.0, **kw)


class Maxent:
    def __init__(self, kinds="lqh", beta=1.0, bg_weight=100.0, cat=()):
        self.kinds, self.beta, self.bgw, self.cat = kinds, beta, bg_weight, cat

    def fit(self, Xp, Xb):
        self.f = Features(self.kinds, cat=self.cat).fit(Xb)
        Fp, Fb = self.f.transform(Xp), self.f.transform(Xb)
        npres = len(Fp)
        # maxnet-style regularisation: lambda_j = beta * class multiplier * sd_j(presences) / sqrt(n),
        # applied through column scaling so that a single liblinear C = 1 gives a per-feature L1 penalty
        mult = np.array([0.5 if nm.startswith("H") else 0.5 if nm.startswith("C") else 1.0 for nm in self.f.names])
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
    def __init__(self, cat=()):
        self.cat = cat

    def fit(self, Xp, Xb):
        from sklearn.linear_model import LogisticRegression
        self.f = Features("lq", cat=self.cat).fit(Xb)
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


def make(model, opts, cat=()):
    if model == "glm":
        return GLM(cat)
    if model == "rf":
        return RF()
    return Maxent(opts.get("features", "lqh"), float(opts.get("beta", 1.0)), cat=cat)


def auc(pp, pb):
    from sklearn.metrics import roc_auc_score
    pp, pb = pp[np.isfinite(pp)], pb[np.isfinite(pb)]
    if len(pp) < 2 or len(pb) < 2:
        return float("nan")
    return float(roc_auc_score(np.r_[np.ones(len(pp)), np.zeros(len(pb))], np.r_[pp, pb]))


def auto_features(n):
    """Feature classes by number of presences (MaxEnt defaults; Phillips & Dudík 2008)."""
    return "l" if n < 10 else "lq" if n < 15 else "lqh" if n < 80 else "lqph"


def boyce(pp, pall, n_win=101, width=0.1):
    """Continuous Boyce index (Hirzel et al. 2006): Spearman rho of predicted/expected ratio over moving windows."""
    pp, pall = pp[np.isfinite(pp)], pall[np.isfinite(pall)]
    if len(pp) < 3 or len(pall) < 10:
        return float("nan")
    lo, hi = float(np.min(pall)), float(np.max(pall))
    w = (hi - lo) * width
    mids, pe = [], []
    for a in np.linspace(lo, hi - w, n_win):
        fp, fe = np.mean((pp >= a) & (pp <= a + w)), np.mean((pall >= a) & (pall <= a + w))
        if fe > 0:
            mids.append(a + w / 2)
            pe.append(fp / fe)
    if len(pe) < 3 or np.ptp(pe) == 0:
        return float("nan")
    from scipy.stats import spearmanr
    return float(spearmanr(mids, pe)[0])


def mess(Xref, X):
    """Multivariate environmental similarity surface (Elith et al. 2010): min over variables; < 0 = outside the training range."""
    out = np.full(len(X), np.inf)
    for j in range(Xref.shape[1]):
        ref = np.sort(Xref[:, j][np.isfinite(Xref[:, j])])
        if not len(ref):
            continue
        mn, mx = ref[0], ref[-1]
        rng_ = (mx - mn) or 1.0
        p = X[:, j]
        f = 100.0 * np.searchsorted(ref, p, side="left") / len(ref)
        s = np.where(f == 0, (p - mn) / rng_ * 100, np.where(f <= 50, 2 * f, np.where(f < 100, 2 * (100 - f), (mx - p) / rng_ * 100)))
        out = np.minimum(out, np.where(np.isfinite(p), s, np.inf))
    return np.where(np.isfinite(out), out, np.nan)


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
            cols.append(G.sample(r, LAT.ravel(), LON.ravel(), order=0 if r["kind"] == "categorical" else 1))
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
        x, y, rug, labels = curves[i]
        if labels is not None:  # categorical variable: one bar per class
            ax.bar(range(len(y)), y, color="#2a78d6", alpha=0.85)
            ax.set_xticks(range(len(y)))
            ax.set_xticklabels(labels, rotation=35, ha="right", fontsize=7.5)
            ax.grid(axis="x", visible=False)
        else:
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


def fig_map(pred, ref, plat, plon, thr, lang, label):
    fig, ax = plt.subplots(figsize=(6.6, 5.4))
    ext = [ref["west"], ref["east"], ref["south"], ref["north"]]
    lat0 = (ref["south"] + ref["north"]) / 2
    im = ax.imshow(pred, extent=ext, cmap="YlGnBu", vmin=0, vmax=1, interpolation="nearest", aspect=1 / math.cos(math.radians(lat0)))
    lat, lon = G.centers(ref)
    ax.contour(lon, lat, np.where(np.isfinite(pred), pred, 0), levels=[thr], colors="#e34948", linewidths=0.9)
    ax.scatter(plon, plat, s=12, c="#1a1b1d", edgecolors="white", linewidths=0.5, zorder=5, label=tr(lang, "출현 지점", "presences"))
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label(tr(lang, "적합도 (cloglog / 확률)", "suitability"))
    ax.set_xlabel(tr(lang, "경도 (°E)", "longitude (°E)"))
    ax.set_ylabel(tr(lang, "위도 (°N)", "latitude (°N)"))
    ax.legend(loc="lower left", fontsize=8)
    ax.set_title(tr(lang, f"{label} · 빨간 선: 기준값 {thr:.2f}", f"{label} · red line: threshold {thr:.2f}"), fontsize=9, color=MUTED, loc="left")
    ax.grid(False)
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
    names = [G.RASTERS[k]["name"] + (f" [{G.RASTERS[k]['group']}]" if payload.get("show_groups") and G.RASTERS[k]["group"] else "") for k in keys]
    cat = [j for j, k in enumerate(keys) if G.RASTERS[k]["kind"] == "categorical"]
    cats = {j: G.RASTERS[keys[j]].get("cats") or [] for j in cat}
    label = payload.get("label") or ""
    ref, Xg, valid = stack(keys, payload.get("grid") if payload.get("grid") in G.RASTERS else None)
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
    payload = dict(payload)
    if payload.get("features") == "auto":
        payload["features"] = auto_features(len(Xp))
    vcells = np.flatnonzero(valid)
    bg_note = tr(lang, "격자 전체", "whole grid")
    if payload.get("bg_mode") == "buffer":
        from scipy.spatial import cKDTree
        lat0, lon0 = float(np.mean(plat)), float(np.mean(plon))
        cl = ref["north"] - (vcells // nc + 0.5) * dlat
        co = ref["west"] + (vcells % nc + 0.5) * dlon
        d, _ = cKDTree(np.column_stack(G.local_km(plat, plon, lat0, lon0))).query(np.column_stack(G.local_km(cl, co, lat0, lon0)))
        bk = float(payload.get("bg_buffer_km", 10))
        vcells = vcells[d <= bk]
        bg_note = tr(lang, f"출현 지점 반경 {bk:g} km", f"within {bk:g} km of presences")
        if len(vcells) < 50:
            raise ValueError(tr(lang, "배경 영역이 너무 좁습니다. 반경을 늘리세요.", "The background area is too small; enlarge the radius."))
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
    def cv(opts):
        tests, trains, om10 = [], [], []
        oof = np.full(len(Xp), np.nan)
        for f in range(k):
            if (fp == f).sum() < 1 or (fp != f).sum() < 3:
                continue
            m = make(model_key, opts, cat).fit(Xp[fp != f], Xb[fb != f])
            oof[fp == f] = m.predict(Xp[fp == f])
            ptr = m.predict(Xp[fp != f])
            tests.append(auc(oof[fp == f], m.predict(Xb[fb == f])))
            trains.append(auc(ptr, m.predict(Xb[fb != f])))
            om10.append(float(np.mean(oof[fp == f] < np.nanpercentile(ptr, 10))))   # 10% training-presence omission on the test fold
        return tests, trains, om10, oof
    tests, trains, om10, oof = cv(payload)
    tune_rows = []
    if payload.get("tune") and model_key == "maxent":
        n = len(Xp)
        fsets = [f for f in ("l", "lq", "lqh", "lqph") if not (n < 15 and "h" in f) and not (n < 80 and "p" in f)]
        for fs in fsets:
            for b in (0.5, 1, 2, 3, 4):
                t_, tr_, o_, _ = cv(dict(payload, features=fs, beta=b))
                tune_rows.append([fs, b, float(np.nanmean(t_)) if t_ else None, (float(np.nanmean(tr_)) - float(np.nanmean(t_))) if t_ else None, float(np.mean(o_)) if o_ else None])
    model = make(model_key, payload, cat).fit(Xp, Xb)
    pp, pb = model.predict(Xp), model.predict(Xb)
    auc_full = auc(pp, pb)
    p_eval = oof if np.isfinite(oof).sum() >= 3 else pp
    rule = payload.get("threshold", "p10")
    if rule == "mtp":
        thr10, thr_name = float(np.nanmin(p_eval)), tr(lang, "최소 출현값 (교차검증)", "minimum presence (cross-validated)")
    elif rule == "maxsss":
        cand = np.unique(np.quantile(np.r_[pp, pb], np.linspace(0.01, 0.99, 197)))
        sss = [(np.mean(pp >= t) + np.mean(pb < t), t) for t in cand]
        thr10, thr_name = float(max(sss)[1]), tr(lang, "민감도+특이도 최대 (배경 기준)", "max sensitivity + specificity (background)")
    elif rule == "fixed":
        thr10, thr_name = float(payload.get("threshold_value", 0.5)), tr(lang, "고정값", "fixed value")
    else:
        thr10, thr_name = float(np.nanpercentile(p_eval, 10)), tr(lang, "10% 누락 (교차검증)", "10% omission (cross-validated)")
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
        if j in cat:
            xs = np.unique(Xb[:, j][np.isfinite(Xb[:, j])])
        else:
            lo_, hi_ = np.nanpercentile(Xb[:, j], [1, 99])
            xs = np.linspace(lo_, hi_, 120)
        Xc = np.tile(med, (len(xs), 1))
        for c in cat:  # categorical variables at their most common background value
            vals, cnt = np.unique(Xb[:, c][np.isfinite(Xb[:, c])], return_counts=True)
            Xc[:, c] = vals[np.argmax(cnt)]
        Xc[:, j] = xs
        curves.append((xs, model.predict(Xc), Xp[:, j], [cats[j][int(v)] if int(v) < len(cats[j]) else str(v) for v in xs] if j in cat else None))
    # prediction map
    pred = np.full(nr * nc, np.nan)
    pred[valid] = model.predict(Xg[valid])
    pred = pred.reshape(nr, nc)
    group = G.RASTERS[keys[0]]["group"]
    pkey = "sdm_pred"
    G.add_raster(pkey, pred, ref["south"], ref["west"], ref["north"], ref["east"],
                 tr(lang, f"{model_name} 적합도{(' (' + group + ')') if group else ''}", f"{model_name} suitability{(' (' + group + ')') if group else ''}"), "", "sdm", group, "YlGnBu", 0, 1)
    layers = [G.layer_out(pkey)]
    bkey = "sdm_binary"
    G.add_raster(bkey, np.where(np.isfinite(pred), (pred >= thr10).astype(float), np.nan), ref["south"], ref["west"], ref["north"], ref["east"],
                 tr(lang, f"{model_name} 적합 지역 (기준 {thr10:.2f})", f"{model_name} suitable area (threshold {thr10:.2f})"), "", "sdmbin", group, "Greens", 0, 1)
    blay = G.layer_out(bkey, classes=[[0, "#ece9e0"], [1, "#2a8a4a"]])
    blay["legend"]["classes"] = [[tr(lang, "부적합", "unsuitable"), "#ece9e0"], [tr(lang, "적합", "suitable"), "#2a8a4a"]]
    layers.append(blay)
    area_cell = G.cell_area_km2(ref)
    area_above = float(np.nansum(np.where(pred >= thr10, area_cell, 0)))
    area_all = float(np.nansum(np.where(np.isfinite(pred), area_cell, 0)))
    # projection to other periods: rasters in another group with the same names
    proj_rows = []
    for g in payload.get("project_groups") or []:
        # variables without a group (terrain, geology ...) are static and reused; the others need a layer of the same name in group g
        by_name = {G.RASTERS[x]["name"]: x for x in G.RASTERS if G.RASTERS[x]["group"] == g}
        pk, miss = [], []
        for k in keys:
            if not G.RASTERS[k]["group"]:
                pk.append(by_name.get(G.RASTERS[k]["name"], k))
            elif G.RASTERS[k]["name"] in by_name:
                pk.append(by_name[G.RASTERS[k]["name"]])
            else:
                miss.append(G.RASTERS[k]["name"])
        if miss:
            proj_rows.append([g, tr(lang, f"변수 없음: {', '.join(miss)}", f"missing: {', '.join(miss)}"), None, None])
            continue
        if all(G.RASTERS[k]["group"] != g for k in pk):
            proj_rows.append([g, tr(lang, "이 시기에 바뀌는 변수가 없음", "no variable differs in this period"), None, None])
            continue
        r2, X2, v2 = stack(pk, payload.get("grid") if payload.get("grid") in G.RASTERS else None)
        p2 = np.full(X2.shape[0], np.nan)
        p2[v2] = model.predict(X2[v2])
        p2 = p2.reshape(r2["z"].shape)
        key2 = f"sdm_pred_{g}"
        G.add_raster(key2, p2, r2["south"], r2["west"], r2["north"], r2["east"], tr(lang, f"{model_name} 적합도 ({g} 투영)", f"{model_name} suitability (projected to {g})"), "", "sdm", g, "YlGnBu", 0, 1)
        layers.append(G.layer_out(key2))
        G.add_raster(key2 + "_bin", np.where(np.isfinite(p2), (p2 >= thr10).astype(float), np.nan), r2["south"], r2["west"], r2["north"], r2["east"],
                     tr(lang, f"적합 지역 ({g} 투영)", f"suitable area (projected to {g})"), "", "sdmbin", g, "Greens", 0, 1)
        bl2 = G.layer_out(key2 + "_bin", classes=[[0, "#ece9e0"], [1, "#2a8a4a"]])
        bl2["legend"]["classes"] = [[tr(lang, "부적합", "unsuitable"), "#ece9e0"], [tr(lang, "적합", "suitable"), "#2a8a4a"]]
        layers.append(bl2)
        a2 = G.cell_area_km2(r2)
        above2 = float(np.nansum(np.where(p2 >= thr10, a2, 0)))
        # novel conditions: outside the training range of any variable (simple MESS-like check)
        lo_b, hi_b = np.nanmin(Xb, axis=0), np.nanmax(Xb, axis=0)
        numj_ = [j for j in range(Xb.shape[1]) if j not in cat]
        novel = None
        if v2.any() and numj_:
            ms = np.full(X2.shape[0], np.nan)
            ms[v2] = mess(Xb[:, numj_], X2[v2][:, numj_])
            novel = float(np.nanmean(ms[v2] < 0)) * 100
            G.add_raster(key2 + "_mess", ms.reshape(r2["z"].shape), r2["south"], r2["west"], r2["north"], r2["east"],
                         tr(lang, f"MESS ({g}; < 0 = 학습 범위 밖)", f"MESS ({g}; < 0 = outside training range)"), "", "mess", g, "RdBu", -50, 50)
            layers.append(G.layer_out(key2 + "_mess"))
        proj_rows.append([g, tr(lang, "투영함", "projected"), above2, novel])
    figures = {
        "map": fig_out("gis_sdm_map", tr(lang, f"{model_name} 적합도 지도{(' — ' + label) if label else ''}", f"{model_name} suitability map{(' — ' + label) if label else ''}"),
                       fig_map(pred, ref, plat, plon, thr10, lang, label or model_name)),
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
            [tr(lang, f"기준값: {thr_name}", f"threshold: {thr_name}"), thr10],
            [tr(lang, "기준값에서 출현 지점 적중률 (교차검증)", "presences above threshold (cross-validated)"), float(np.nanmean(p_eval >= thr10))],
            [tr(lang, "교차검증 10% 누락률 (OR10, 기대값 0.10)", "cross-validated 10% omission rate (OR10, expected 0.10)"), float(np.mean(om10)) if om10 else None],
            [tr(lang, "연속 Boyce 지수 (CBI, 교차검증 예측)", "continuous Boyce index (CBI, cross-validated)"), boyce(p_eval, pred[np.isfinite(pred)])],
            [tr(lang, "배경 영역", "background area"), bg_note],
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
                                   tr(lang, "학습 범위 밖 조건은 MESS(Elith et al. 2010) < 0인 칸의 비율입니다. MESS 지도에서 음수인 곳의 투영은 외삽이므로 신뢰도가 낮습니다.", "Novel conditions are the share of cells with MESS (Elith et al. 2010) < 0; projections there are extrapolations and less reliable."))
    if tune_rows:
        tables["sdm_tune"] = table(tr(lang, "MaxEnt 조율: 특성 × 정칙화 β (같은 교차검증 분할)", "MaxEnt tuning: features × regularisation β (same folds)"),
                                   pd.DataFrame(tune_rows, columns=[tr(lang, "특성", "features"), "β", tr(lang, "검증 AUC", "test AUC"), tr(lang, "AUC 차이 (학습−검증)", "AUC diff (train − test)"), "OR10"]).sort_values(["OR10", tr(lang, "검증 AUC", "test AUC")], ascending=[True, False]),
                                   tr(lang, "ENMeval(Muscarella et al. 2014; Kass et al. 2021)처럼 OR10이 낮고(0.10에 가까움) 검증 AUC가 높으며 AUC 차이가 작은 조합을 고릅니다. AICc는 계산하지 않습니다.",
                                      "As in ENMeval (Muscarella et al. 2014; Kass et al. 2021), prefer a low OR10 (near 0.10), high test AUC and a small AUC difference. AICc is not computed."))
    # covariate summary and multicollinearity (numeric variables, on the background)
    crow = []
    for j, nm in enumerate(names):
        if j in cat:
            def top(v):
                v = v[np.isfinite(v)].astype(int)
                if not len(v):
                    return "–"
                c = np.bincount(v)
                return f"{cats[j][int(c.argmax())] if int(c.argmax()) < len(cats[j]) else c.argmax()} ({100 * c.max() / len(v):.0f}%)"
            crow.append([nm, tr(lang, "범주", "categorical"), top(Xp[:, j]), top(Xb[:, j]), None, None])
        else:
            crow.append([nm, tr(lang, "연속", "continuous"), float(np.nanmean(Xp[:, j])), float(np.nanmean(Xb[:, j])), float(np.nanmin(Xb[:, j])), float(np.nanmax(Xb[:, j]))])
    tables["sdm_vars"] = table(tr(lang, "환경 변수: 출현 지점과 배경 비교", "Environmental variables: presences vs background"),
                               pd.DataFrame(crow, columns=[tr(lang, "변수", "variable"), tr(lang, "종류", "type"), tr(lang, "출현 평균 (범주: 최빈)", "presence mean (mode)"),
                                                           tr(lang, "배경 평균 (범주: 최빈)", "background mean (mode)"), tr(lang, "배경 최소", "background min"), tr(lang, "배경 최대", "background max")]))
    numj = [j for j in range(len(names)) if j not in cat]
    coll = []
    if len(numj) >= 2:
        C = np.corrcoef(Xb[:, numj].T)
        try:
            vif = np.diag(np.linalg.inv(C))
        except np.linalg.LinAlgError:
            vif = np.full(len(numj), np.inf)
        for a in range(len(numj)):
            for b in range(a + 1, len(numj)):
                if abs(C[a, b]) >= 0.7:
                    coll.append([names[numj[a]], names[numj[b]], float(C[a, b])])
        tables["sdm_vif"] = table(tr(lang, "다중공선성: 분산팽창계수 (VIF)", "Multicollinearity: variance inflation factors (VIF)"),
                                  pd.DataFrame({tr(lang, "변수", "variable"): [names[j] for j in numj], "VIF": vif}),
                                  tr(lang, "VIF > 10이거나 |r| ≥ 0.7인 변수 쌍은 하나만 남기는 것이 좋습니다(MaxEnt는 정칙화로 비교적 견디지만 해석이 어려워집니다).",
                                     "Keep one variable of any pair with |r| ≥ 0.7 or VIF > 10 (MaxEnt tolerates collinearity through regularisation, but interpretation suffers)."))
        if coll:
            tables["sdm_corr"] = table(tr(lang, "강한 상관 (|r| ≥ 0.7) 변수 쌍", "Strongly correlated pairs (|r| ≥ 0.7)"), pd.DataFrame(coll, columns=[tr(lang, "변수 1", "variable 1"), tr(lang, "변수 2", "variable 2"), "r"]))
    # download files: points with values and predictions, response curves
    hdr = ["type", "lat", "lon"] + names + ["prediction"]
    lines = [",".join(f'"{h}"' for h in hdr)]
    for typ, la, lo, X, pv in (("presence", plat, plon, Xp, pp), ("background", blat, blon, Xb, pb)):
        for i in range(len(X)):
            lines.append(",".join([typ, f"{la[i]:.6f}", f"{lo[i]:.6f}"] + ["" if not np.isfinite(v) else f"{v:.6g}" for v in X[i]] + [f"{pv[i]:.6g}"]))
    rc = ["variable,value,suitability"] + [f'"{names[j]}",{(curves[j][3][i] if curves[j][3] is not None else f"{x:.6g}")},{y:.6g}' for j in range(len(names)) for i, (x, y) in enumerate(zip(curves[j][0], curves[j][1]))]
    files = {"sdm_points_values.csv": "\ufeff" + "\n".join(lines), "sdm_response_curves.csv": "\ufeff" + "\n".join(rc)}
    notes = []
    if coll:
        notes.append(tr(lang, f"강하게 상관된 변수 쌍 {len(coll)}개가 있습니다 (표 참조).", f"{len(coll)} strongly correlated variable pairs (see table)."))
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
                             f" 성능은 {len(tests)}겹 {'공간 블록' if cvmode == 'block' else '무작위'} 교차검증 AUC로, 변수 기여는 순열 중요도로 평가하였다. 이진 지도 기준값 규칙은 '{thr_name}'(값 {thr10:.3f})이며, 배경은 {bg_note}에서 뽑았다.",
                             f"A distribution model was fitted to {len(Xp)} presences (one per cell) and {nbg} random background points with {len(names)} variables ({', '.join(names)}). " + meth +
                             f" Performance was assessed by {len(tests)}-fold {'spatial-block' if cvmode == 'block' else 'random'} cross-validated AUC and variable contributions by permutation importance. The binary threshold rule is '{thr_name}' (value {thr10:.3f}); background points were drawn from the {bg_note}."),
               "findings": [tr(lang, f"교차검증 AUC = {cv_mean:.3f} ± {cv_sd:.3f} (학습 AUC {auc_full:.3f}).", f"Cross-validated AUC = {cv_mean:.3f} ± {cv_sd:.3f} (training AUC {auc_full:.3f})."),
                            tr(lang, f"가장 중요한 변수: {top} ({max(imp_pct):.0f}%).", f"Most important variable: {top} ({max(imp_pct):.0f}%)."),
                            tr(lang, f"기준값({thr10:.2f}) 이상 적합 면적: {area_above:.0f} km² / {area_all:.0f} km².", f"Area above the threshold ({thr10:.2f}): {area_above:.0f} of {area_all:.0f} km².")] +
                           [tr(lang, f"{r_[0]} 투영: 기준값 이상 {r_[2]:.0f} km², 학습 범위 밖 조건 {r_[3]:.0f}%.", f"Projection to {r_[0]}: {r_[2]:.0f} km² above threshold, {r_[3]:.0f}% novel conditions.") for r_ in proj_rows if r_[2] is not None]}
    return {"layers": layers, "tables": tables, "figures": figures, "notes": notes, "summary": summary, "files": files, "threshold": thr10}
