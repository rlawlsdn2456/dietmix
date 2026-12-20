"""Descriptive statistics, group comparisons, correlation and PCA for isotope / environmental data.

run(records, opts) with opts:
    vars      list of numeric columns (required)
    group     grouping column or None
    alpha     significance level (0.05)
    corr      "pearson" | "spearman"
    pca       True/False
    xy        [x, y] columns for the bivariate plot (defaults to the first two vars)
    ellipse   draw 95% data ellipses on the bivariate plot
    lang      "ko" | "en"
"""

from __future__ import annotations

import itertools
import math
from typing import Dict, List

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse

from wb_common import (INK2, L, MUTED, PALETTE, colors_for, fig_out, holm, numeric, pretty_var, set_lang, table, to_frame, tr)


# ----------------------------------------------------------------------------- descriptive
def describe(x: np.ndarray) -> Dict[str, float]:
    x = x[np.isfinite(x)]
    n = len(x)
    out = {"n": n}
    if n == 0:
        return out
    mean = float(np.mean(x))
    sd = float(np.std(x, ddof=1)) if n > 1 else float("nan")
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    out.update(mean=mean, sd=sd, se=sd / math.sqrt(n) if n > 1 else float("nan"), median=float(med),
               q1=float(q1), q3=float(q3), iqr=float(q3 - q1), min=float(np.min(x)), max=float(np.max(x)),
               cv=abs(sd / mean) * 100 if n > 1 and mean != 0 else float("nan"),
               skew=float(stats.skew(x, bias=False)) if n > 2 else float("nan"),
               kurt=float(stats.kurtosis(x, bias=False)) if n > 3 else float("nan"))
    if 3 <= n <= 5000 and np.ptp(x) > 0:
        w, p = stats.shapiro(x)
        out.update(shapiro_w=float(w), shapiro_p=float(p))
    else:
        out.update(shapiro_w=float("nan"), shapiro_p=float("nan"))
    return out


DESC_KEYS = ["n", "mean", "sd", "se", "median", "q1", "q3", "iqr", "min", "max", "cv", "skew", "kurt", "shapiro_w", "shapiro_p"]


# ----------------------------------------------------------------------------- group tests
def welch_df(a, b):
    va, vb = np.var(a, ddof=1) / len(a), np.var(b, ddof=1) / len(b)
    return (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))


def hedges_g(a, b):
    na, nb = len(a), len(b)
    sp = math.sqrt(((na - 1) * np.var(a, ddof=1) + (nb - 1) * np.var(b, ddof=1)) / (na + nb - 2))
    d = (np.mean(a) - np.mean(b)) / sp if sp > 0 else float("nan")
    return d * (1 - 3 / (4 * (na + nb) - 9))


def welch_anova(groups: List[np.ndarray]):
    """Welch's one-way ANOVA for unequal variances: F, df1, df2, p."""
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([np.mean(g) for g in groups])
    v = np.array([np.var(g, ddof=1) for g in groups])
    w = n / v
    if not np.all(np.isfinite(w)):
        return float("nan"), float(k - 1), float("nan"), float("nan")
    mw = np.sum(w * m) / np.sum(w)
    a = np.sum(w * (m - mw) ** 2) / (k - 1)
    lam = np.sum((1 - w / np.sum(w)) ** 2 / (n - 1))
    b = 1 + 2 * (k - 2) / (k ** 2 - 1) * lam
    f = a / b
    df2 = (k ** 2 - 1) / (3 * lam)
    return float(f), float(k - 1), float(df2), float(stats.f.sf(f, k - 1, df2))


def games_howell(groups: Dict[str, np.ndarray]):
    labs = list(groups)
    k = len(labs)
    rows = []
    for a, b in itertools.combinations(labs, 2):
        x, y = groups[a], groups[b]
        va, vb = np.var(x, ddof=1) / len(x), np.var(y, ddof=1) / len(y)
        diff = float(np.mean(x) - np.mean(y))
        se = math.sqrt((va + vb) / 2)
        df = (va + vb) ** 2 / (va ** 2 / (len(x) - 1) + vb ** 2 / (len(y) - 1))
        q = abs(diff) / se if se > 0 else float("nan")
        p = float(stats.studentized_range.sf(q, k, df)) if np.isfinite(q) else float("nan")
        rows.append((a, b, diff, q, df, p))
    return rows


def dunn_holm(groups: Dict[str, np.ndarray]):
    labs = list(groups)
    allx = np.concatenate([groups[g] for g in labs])
    ranks = stats.rankdata(allx)
    N = len(allx)
    _, counts = np.unique(allx, return_counts=True)
    tie = np.sum(counts ** 3 - counts) / (12 * (N - 1))
    mean_rank, pos = {}, 0
    for g in labs:
        n = len(groups[g])
        mean_rank[g] = float(np.mean(ranks[pos:pos + n]))
        pos += n
    rows, ps = [], []
    for a, b in itertools.combinations(labs, 2):
        se = math.sqrt((N * (N + 1) / 12 - tie) * (1 / len(groups[a]) + 1 / len(groups[b])))
        z = (mean_rank[a] - mean_rank[b]) / se if se > 0 else float("nan")
        p = float(2 * stats.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
        rows.append([a, b, mean_rank[a] - mean_rank[b], z, p])
        ps.append(p)
    for r, pa in zip(rows, holm(ps)):
        r.append(pa)
    return rows


def compare_groups(groups: Dict[str, np.ndarray], alpha: float, lang: str):
    """Tests for one variable.

    Returns (rows, recommendation text, normality met, Levene p); each row is
    [test, statistic, df, p, effect name, effect value, recommended?]."""
    labs = list(groups)
    vals = [groups[g] for g in labs]
    k = len(vals)
    rows = []
    normal = all((len(v) >= 30) or (3 <= len(v) and np.ptp(v) > 0 and stats.shapiro(v)[1] >= alpha) for v in vals)
    lev_p = float(stats.levene(*vals, center="median")[1]) if all(len(v) >= 2 for v in vals) else float("nan")
    equal_var = not (np.isfinite(lev_p) and lev_p < alpha)
    rows.append([tr(lang, "Levene 등분산", "Levene (equal variances)"), float(stats.levene(*vals, center="median")[0]), None, lev_p, None, None, False])
    if k == 2:
        a, b = vals
        g = hedges_g(a, b)
        t2, p2 = stats.ttest_ind(a, b, equal_var=True)
        rows.append([tr(lang, "Student t (등분산)", "Student t (equal var.)"), float(t2), len(a) + len(b) - 2, float(p2), "Hedges g", g, normal and equal_var])
        t, p = stats.ttest_ind(a, b, equal_var=False)
        rows.append(["Welch t", float(t), welch_df(a, b), float(p), "Hedges g", g, normal and not equal_var])
        u, pu = stats.mannwhitneyu(a, b, alternative="two-sided")
        rows.append(["Mann–Whitney U", float(u), None, float(pu), tr(lang, "순위이연 r", "rank-biserial r"),
                     float(2 * u / (len(a) * len(b)) - 1), not normal])
        rec = ("Student t" if equal_var else "Welch t") if normal else "Mann–Whitney U"
    else:
        f, p = stats.f_oneway(*vals)
        allx = np.concatenate(vals)
        sst = np.sum((allx - allx.mean()) ** 2)
        ssb = sum(len(v) * (v.mean() - allx.mean()) ** 2 for v in vals)
        rows.append([tr(lang, "일원분산분석(ANOVA)", "One-way ANOVA"), float(f), f"{k - 1}, {len(allx) - k}", float(p), "η²",
                     float(ssb / sst) if sst > 0 else None, normal and equal_var])
        fw, d1, d2, pw = welch_anova(vals)
        rows.append(["Welch ANOVA", fw, f"{d1:.0f}, {d2:.1f}", pw, None, None, normal and not equal_var])
        h, ph = stats.kruskal(*vals)
        rows.append(["Kruskal–Wallis H", float(h), k - 1, float(ph), "ε²", float((h - k + 1) / (len(allx) - k)), not normal])
        rec = ((tr(lang, "일원분산분석", "ANOVA") if equal_var else "Welch ANOVA") + " + Games–Howell") if normal else "Kruskal–Wallis + Dunn (Holm)"
    return rows, rec, normal, lev_p


# ----------------------------------------------------------------------------- figures
def _ellipse(ax, x, y, color, level=0.95):
    if len(x) < 3:
        return
    cov = np.cov(x, y)
    if not np.all(np.isfinite(cov)) or np.linalg.det(cov) <= 0:
        return
    vals, vecs = np.linalg.eigh(cov)
    order = vals.argsort()[::-1]
    vals, vecs = vals[order], vecs[:, order]
    ang = math.degrees(math.atan2(vecs[1, 0], vecs[0, 0]))
    s = math.sqrt(stats.chi2.ppf(level, 2))
    ax.add_patch(Ellipse((np.mean(x), np.mean(y)), 2 * s * math.sqrt(vals[0]), 2 * s * math.sqrt(vals[1]), angle=ang,
                         fill=False, color=color, lw=1.1, ls=(0, (4, 2))))


def fig_xy(df, x, y, group, ellipse, lang, group_label=None):
    fig, ax = plt.subplots(figsize=(6.2, 4.8))
    sub = df[[x, y] + ([group] if group else [])].dropna()
    levels = list(pd.unique(sub[group])) if group else [None]
    cols = colors_for(levels)
    for lv in levels:
        s = sub if lv is None else sub[sub[group] == lv]
        c = cols[lv]
        ax.scatter(s[x], s[y], s=20, color=c, alpha=0.55, lw=0, label=None if lv is None else f"{lv} (n={len(s)})")
        if len(s) >= 2:
            ax.errorbar(s[x].mean(), s[y].mean(), xerr=s[x].std(), yerr=s[y].std(), fmt="o", ms=7, color=c,
                        mec="white", mew=1.2, elinewidth=1.6, capsize=3, zorder=5)
        if ellipse:
            _ellipse(ax, s[x].values, s[y].values, c)
    ax.set_xlabel(pretty_var(x))
    ax.set_ylabel(pretty_var(y))
    if group:
        ax.legend(loc="best", fontsize=8, title=group_label)
    ax.set_title(tr(lang, "점: 개별 시료 · 큰 점과 막대: 집단 평균 ± 1SD", "dots: samples · large dots and bars: group mean ± 1 SD")
                 + (tr(lang, " · 점선: 95% 자료 타원", " · dashed: 95% data ellipse") if ellipse else ""),
                 fontsize=8.5, color=MUTED, loc="left")
    fig.tight_layout()
    return fig


def fig_box(df, vars_, group, lang, group_label=None):
    nv = len(vars_)
    ncol = min(nv, 3)
    nrow = math.ceil(nv / ncol)
    levels = list(pd.unique(df[group].dropna())) if group else [None]
    cols = colors_for(levels)
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.4 * ncol + 0.4, 3.1 * nrow + 0.3), squeeze=False)
    rng = np.random.default_rng(0)
    for i, v in enumerate(vars_):
        ax = axes[i // ncol][i % ncol]
        data, labels = [], []
        for lv in levels:
            s = df[v] if lv is None else df.loc[df[group] == lv, v]
            s = s.dropna().values
            data.append(s)
            labels.append(L(lang, "all") if lv is None else str(lv))
        bp = ax.boxplot(data, widths=0.55, patch_artist=True, showfliers=False,
                        medianprops={"color": "#1a1b1d", "lw": 1.4}, whiskerprops={"color": INK2}, capprops={"color": INK2})
        for patch, lv in zip(bp["boxes"], levels):
            patch.set(facecolor=cols[lv], alpha=0.22, edgecolor=cols[lv])
        for j, (s, lv) in enumerate(zip(data, levels)):
            ax.scatter(j + 1 + rng.uniform(-0.16, 0.16, len(s)), s, s=10, color=cols[lv], alpha=0.75, lw=0)
        ax.set_xticks(range(1, len(labels) + 1))
        ax.set_xticklabels(labels, rotation=30 if len(labels) > 3 else 0, ha="right" if len(labels) > 3 else "center")
        ax.set_ylabel(pretty_var(v))
        if group_label:
            ax.set_xlabel(group_label)
        ax.grid(axis="x", visible=False)
    for j in range(nv, nrow * ncol):
        axes[j // ncol][j % ncol].set_visible(False)
    fig.tight_layout()
    return fig


def fig_corr(R, P, names, alpha, lang):
    k = len(names)
    fig, ax = plt.subplots(figsize=(1.0 * k + 2.2, 0.9 * k + 1.6))
    im = ax.imshow(R, cmap="RdBu_r", vmin=-1, vmax=1)
    for i in range(k):
        for j in range(k):
            if i == j:
                continue
            star = "*" if np.isfinite(P[i, j]) and P[i, j] < alpha else ""
            ax.text(j, i, f"{R[i, j]:.2f}{star}", ha="center", va="center", fontsize=8.5,
                    color="white" if abs(R[i, j]) > 0.6 else "#1a1b1d")
    lab = [pretty_var(n) for n in names]
    ax.set_xticks(range(k))
    ax.set_yticks(range(k))
    ax.set_xticklabels(lab, rotation=35, ha="right")
    ax.set_yticklabels(lab)
    ax.grid(False)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="r")
    ax.set_title(tr(lang, f"* Holm 보정 p < {alpha}", f"* Holm-adjusted p < {alpha}"), fontsize=8.5, color=MUTED, loc="left")
    fig.tight_layout()
    return fig


def fig_pca(scores, loadings, eig_pct, names, groups, lang):
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(10, 4.4), gridspec_kw={"width_ratios": [1.6, 1]})
    levels = list(pd.unique(groups)) if groups is not None else [None]
    cols = colors_for(levels)
    for lv in levels:
        m = np.ones(len(scores), bool) if lv is None else (groups == lv)
        ax.scatter(scores[m, 0], scores[m, 1], s=18, color=cols[lv], alpha=0.7, lw=0,
                   label=None if lv is None else f"{lv} (n={int(m.sum())})")
        if lv is not None:
            _ellipse(ax, scores[m, 0], scores[m, 1], cols[lv])
    span = np.abs(scores[:, :2]).max()
    lmax = np.abs(loadings[:, :2]).max() or 1
    f = 0.85 * span / lmax
    for i, n in enumerate(names):
        ax.annotate("", xy=(loadings[i, 0] * f, loadings[i, 1] * f), xytext=(0, 0),
                    arrowprops={"arrowstyle": "->", "color": "#1a1b1d", "lw": 1.1})
        ax.text(loadings[i, 0] * f * 1.08, loadings[i, 1] * f * 1.08, pretty_var(n), fontsize=8.5, color="#1a1b1d")
    ax.axhline(0, color="#c4c1b7", lw=0.8)
    ax.axvline(0, color="#c4c1b7", lw=0.8)
    ax.set_xlabel(f"PC1 ({eig_pct[0]:.1f}%)")
    ax.set_ylabel(f"PC2 ({eig_pct[1]:.1f}%)")
    if groups is not None:
        ax.legend(fontsize=8, loc="best")
    ax.set_title(tr(lang, "PCA 바이플롯 (표준화 변수, 점선: 집단 95% 타원)", "PCA biplot (standardised variables, dashed: 95% group ellipses)"),
                 fontsize=9, color=MUTED, loc="left")
    pcs = np.arange(1, len(eig_pct) + 1)
    ax2.bar(pcs, eig_pct, color="#2a78d6", alpha=0.75)
    ax2.plot(pcs, np.cumsum(eig_pct), "o-", color="#eb6834", lw=1.4, ms=4)
    ax2.set_xticks(pcs)
    ax2.set_xlabel(L(lang, "component"))
    ax2.set_ylabel(tr(lang, "설명분산 (%) · 선: 누적", "variance explained (%) · line: cumulative"))
    ax2.set_ylim(0, 105)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- further analyses
def _ols(X, y):
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ beta
    return beta, float(r @ r)


def _dummies(codes: np.ndarray, k: int) -> np.ndarray:
    return np.column_stack([(codes == j).astype(float) for j in range(1, k)]) if k > 1 else np.zeros((len(codes), 0))


def two_way_anova(y: np.ndarray, a: np.ndarray, b: np.ndarray):
    """Type II two-way ANOVA with interaction (treatment coding). Returns rows [source, SS, df, F, p, partial η²] and error df."""
    ca, la = pd.factorize(a)
    cb, lb = pd.factorize(b)
    n, ka, kb = len(y), len(la), len(lb)
    one = np.ones((n, 1))
    A, B = _dummies(ca, ka), _dummies(cb, kb)
    AB = np.column_stack([A[:, i] * B[:, j] for i in range(A.shape[1]) for j in range(B.shape[1])]) if A.shape[1] and B.shape[1] else np.zeros((n, 0))
    full = np.column_stack([one, A, B, AB])
    rank_full = np.linalg.matrix_rank(full)
    _, rss_full = _ols(full, y)
    _, rss_a = _ols(np.column_stack([one, A]), y)
    _, rss_b = _ols(np.column_stack([one, B]), y)
    _, rss_ab = _ols(np.column_stack([one, A, B]), y)
    df_err = n - rank_full
    mse = rss_full / df_err if df_err > 0 else float("nan")
    df_a = np.linalg.matrix_rank(np.column_stack([one, A, B])) - np.linalg.matrix_rank(np.column_stack([one, B]))
    df_b = np.linalg.matrix_rank(np.column_stack([one, A, B])) - np.linalg.matrix_rank(np.column_stack([one, A]))
    df_ab = rank_full - np.linalg.matrix_rank(np.column_stack([one, A, B]))
    rows = []
    for name, ss, d in (("A", rss_b - rss_ab, df_a), ("B", rss_a - rss_ab, df_b), ("A×B", rss_ab - rss_full, df_ab)):
        if d <= 0:
            rows.append([name, ss, d, None, None, None])
            continue
        f = (ss / d) / mse if mse > 0 else float("nan")
        rows.append([name, float(ss), int(d), float(f), float(stats.f.sf(f, d, df_err)), float(ss / (ss + rss_full)) if ss + rss_full > 0 else None])
    rows.append(["error", float(rss_full), int(df_err), None, None, None])
    return rows, df_err


def chi_square(a: pd.Series, b: pd.Series):
    ct = pd.crosstab(a, b)
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        return ct, None
    chi2, p, dof, exp = stats.chi2_contingency(ct.values, correction=False)
    n = ct.values.sum()
    v = math.sqrt(chi2 / (n * (min(ct.shape) - 1))) if n > 0 else float("nan")
    fisher = float(stats.fisher_exact(ct.values)[1]) if ct.shape == (2, 2) else None
    return ct, {"chi2": float(chi2), "df": int(dof), "p": float(p), "V": v, "fisher": fisher,
                "low_expected": float((exp < 5).mean())}


def standard_ellipse(x, y):
    """SEA, SEAc (Jackson et al. 2011) and the covariance used to draw the SEAc."""
    n = len(x)
    cov = np.cov(x, y)
    ev = np.linalg.eigvalsh(cov)
    if n < 3 or ev.min() <= 0:
        return None
    sea = math.pi * math.sqrt(ev[0] * ev[1])
    return {"n": n, "sea": sea, "seac": sea * (n - 1) / (n - 2), "cov_c": cov * (n - 1) / (n - 2), "mean": (float(np.mean(x)), float(np.mean(y)))}


def _inside_ellipse(px, py, e):
    inv = np.linalg.inv(e["cov_c"])
    dx, dy = px - e["mean"][0], py - e["mean"][1]
    return inv[0, 0] * dx * dx + 2 * inv[0, 1] * dx * dy + inv[1, 1] * dy * dy <= 1.0


def hull_area(x, y):
    from scipy.spatial import ConvexHull
    pts = np.column_stack([x, y])
    if len(np.unique(pts, axis=0)) < 3:
        return float("nan")
    try:
        return float(ConvexHull(pts).volume)
    except Exception:
        return float("nan")


def ellipse_overlap(e1, e2, res=500):
    """Overlap area of two SEAc ellipses by grid integration."""
    def box(e):
        r = np.sqrt(np.diag(e["cov_c"])) * 1.05
        return e["mean"][0] - r[0], e["mean"][0] + r[0], e["mean"][1] - r[1], e["mean"][1] + r[1]
    b1, b2 = box(e1), box(e2)
    x0, x1, y0, y1 = max(b1[0], b2[0]), min(b1[1], b2[1]), max(b1[2], b2[2]), min(b1[3], b2[3])
    if x0 >= x1 or y0 >= y1:
        return 0.0
    gx, gy = np.meshgrid(np.linspace(x0, x1, res), np.linspace(y0, y1, res))
    m = _inside_ellipse(gx, gy, e1) & _inside_ellipse(gx, gy, e2)
    return float(m.mean() * (x1 - x0) * (y1 - y0))


def sea_b(x, y, draws=4000, seed=1):
    """Bayesian standard ellipse areas: Sigma | data ~ inverse-Wishart(n − 1, S) (Jeffreys prior; conjugate draws, not SIBER's JAGS MCMC)."""
    n = len(x)
    if n < 4:
        return None
    S = np.cov(x, y) * (n - 1)
    sig = stats.invwishart(df=n - 1, scale=S).rvs(size=draws, random_state=np.random.default_rng(seed))
    return math.pi * np.sqrt(np.linalg.det(sig))


def layman(x, y):
    """Layman et al. (2007) metrics on the points given (x = δ13C, y = δ15N)."""
    from scipy.spatial import cKDTree
    pts = np.column_stack([x, y])
    cd = np.hypot(*(pts - pts.mean(axis=0)).T)
    nnd = cKDTree(pts).query(pts, k=2)[0][:, 1] if len(pts) > 1 else np.array([np.nan])
    return [float(np.ptp(y)), float(np.ptp(x)), hull_area(x, y), float(cd.mean()), float(nnd.mean()), float(nnd.std(ddof=1)) if len(nnd) > 1 else float("nan")]


NICHE = {}   # data of the last niche analysis, kept so the figure can be restyled without rerunning


def fig_niche(df, x, y, gcol, ells, lang, group_label=None, style=None):
    st = style or {}
    levels = list(ells)
    cols = dict(colors_for(levels), **{k: v for k, v in (st.get("colors") or {}).items() if k in ells and v})
    lvl = float(st.get("level") or 0.0)            # 0 = standard ellipse (SEAc, about 40 %), else a prediction level such as 0.95
    k = math.sqrt(stats.chi2.ppf(lvl, 2)) if 0 < lvl < 1 else 1.0
    fig, ax = plt.subplots(figsize=(float(st.get("width") or 6.4), float(st.get("height") or 5.0)))
    t = np.linspace(0, 2 * math.pi, 200)
    for lv in levels:
        s = df[df[gcol] == lv][[x, y]].dropna()
        c = cols[lv]
        if st.get("points", True):
            ax.scatter(s[x], s[y], s=float(st.get("size") or 16), color=c, alpha=float(st.get("alpha") or 0.5), lw=0)
        e = ells[lv]
        vals, vecs = np.linalg.eigh(e["cov_c"])
        pts = (np.column_stack([np.cos(t), np.sin(t)]) * np.sqrt(vals) * k) @ vecs.T + np.array(e["mean"])
        ax.plot(pts[:, 0], pts[:, 1], color=c, lw=float(st.get("lw") or 1.8), label=f"{lv} (n={e['n']}, SEAc={e['seac']:.2f})")
        if st.get("hull", True) and len(s) >= 3:
            from scipy.spatial import ConvexHull
            try:
                h = ConvexHull(s.values)
                hp = s.values[np.r_[h.vertices, h.vertices[0]]]
                ax.plot(hp[:, 0], hp[:, 1], color=c, lw=0.8, ls=(0, (2, 2)), alpha=0.7)
            except Exception:
                pass
    ax.set_xlabel(st.get("xlabel") or pretty_var(x))
    ax.set_ylabel(st.get("ylabel") or pretty_var(y))
    lim = lambda a, b: (float(a) if a not in (None, "") else None, float(b) if b not in (None, "") else None)  # noqa: E731
    ax.set_xlim(*lim(st.get("xmin"), st.get("xmax")))
    ax.set_ylim(*lim(st.get("ymin"), st.get("ymax")))
    if st.get("legend", "best") != "none":
        ax.legend(fontsize=8, loc=st.get("legend", "best"), title=group_label)
    what = tr(lang, "표준타원(SEAc, 약 40% 자료)", "standard ellipse (SEAc, ~40% of data)") if k == 1.0 else tr(lang, f"{lvl:.0%} 예측 타원", f"{lvl:.0%} prediction ellipse")
    ax.set_title(st.get("title") or tr(lang, f"실선: {what}" + (" · 점선: 볼록껍질(TA)" if st.get("hull", True) else ""), f"solid: {what}" + (" · dotted: convex hull (TA)" if st.get("hull", True) else "")),
                 fontsize=8.5 if not st.get("title") else 10, color=MUTED if not st.get("title") else INK2, loc="left")
    fig.tight_layout()
    return fig


def niche_restyle(style, lang="ko"):
    """Redraw the last niche figure with the user's style (colours, ellipse level, axes, labels)."""
    if not NICHE:
        raise ValueError(tr(lang, "먼저 니치 분석을 실행하세요.", "Run the niche analysis first."))
    f = fig_out("stats_niche", NICHE["title"], fig_niche(NICHE["df"], NICHE["x"], NICHE["y"], NICHE["g"], NICHE["ells"], lang, NICHE["label"], style))
    return {"svg": f["svg"], "key": "stats_niche"}


def fig_interaction(df, v, a, b, lang, la=None, lb=None):
    fig, ax = plt.subplots(figsize=(6.0, 4.2))
    lev_a = list(pd.unique(df[a].dropna()))
    lev_b = list(pd.unique(df[b].dropna()))
    cols = colors_for(lev_b)
    xs = np.arange(len(lev_a))
    for j, lv in enumerate(lev_b):
        m, e = [], []
        for la_ in lev_a:
            s = df.loc[(df[a] == la_) & (df[b] == lv), v].dropna()
            m.append(s.mean() if len(s) else np.nan)
            e.append(s.std(ddof=1) / math.sqrt(len(s)) if len(s) > 1 else np.nan)
        off = (j - (len(lev_b) - 1) / 2) * 0.06
        ax.errorbar(xs + off, m, yerr=e, fmt="o-", color=cols[lv], lw=1.5, ms=5, capsize=3, label=str(lv))
    ax.set_xticks(xs)
    ax.set_xticklabels([str(x) for x in lev_a], rotation=25 if len(lev_a) > 4 else 0, ha="right" if len(lev_a) > 4 else "center")
    ax.set_xlabel(la or a)
    ax.set_ylabel(pretty_var(v))
    ax.legend(fontsize=8, title=lb or b)
    ax.set_title(tr(lang, "평균 ± 표준오차. 선이 평행하지 않으면 상호작용이 있을 수 있습니다.", "mean ± SE; non-parallel lines suggest an interaction"),
                 fontsize=8.5, color=MUTED, loc="left")
    fig.tight_layout()
    return fig


def fig_regress(df, vars_, xcol, gcol, lang, xlabel=None):
    nv = len(vars_)
    ncol = min(nv, 3)
    nrow = math.ceil(nv / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.6 * ncol + 0.4, 3.2 * nrow + 0.3), squeeze=False)
    levels = list(pd.unique(df[gcol].dropna())) if gcol else [None]
    cols = colors_for(levels)
    for i, v in enumerate(vars_):
        ax = axes[i // ncol][i % ncol]
        s = df[[xcol, v] + ([gcol] if gcol else [])].dropna(subset=[xcol, v])
        for lv in levels:
            ss = s if lv is None else s[s[gcol] == lv]
            ax.scatter(ss[xcol], ss[v], s=14, color=cols[lv], alpha=0.7, lw=0, label=None if lv is None else str(lv))
        if len(s) >= 3:
            X = np.column_stack([np.ones(len(s)), s[xcol].values])
            beta, rss = _ols(X, s[v].values)
            xx = np.linspace(s[xcol].min(), s[xcol].max(), 100)
            n = len(s)
            mse = rss / (n - 2) if n > 2 else np.nan
            xm = s[xcol].mean()
            sxx = np.sum((s[xcol] - xm) ** 2)
            se = np.sqrt(mse * (1 / n + (xx - xm) ** 2 / sxx)) if sxx > 0 else np.zeros_like(xx)
            tq = stats.t.ppf(0.975, n - 2) if n > 2 else np.nan
            yy = beta[0] + beta[1] * xx
            ax.plot(xx, yy, color="#1a1b1d", lw=1.3)
            ax.fill_between(xx, yy - tq * se, yy + tq * se, color="#1a1b1d", alpha=0.1, lw=0)
        ax.set_xlabel(xlabel or xcol)
        ax.set_ylabel(pretty_var(v))
        if i == 0 and gcol:
            ax.legend(fontsize=7)
    for j in range(nv, nrow * ncol):
        axes[j // ncol][j % ncol].set_visible(False)
    fig.tight_layout()
    return fig


def fig_lmwl(o, h, lang):
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    ax.scatter(o, h, s=18, color="#2a78d6", alpha=0.75, lw=0)
    xx = np.linspace(min(o.min(), -20), max(o.max(), 0), 50)
    ax.plot(xx, 8 * xx + 10, color="#807e77", lw=1, ls="--", label="GMWL δ²H = 8·δ¹⁸O + 10")
    b = np.polyfit(o, h, 1)
    xr = np.linspace(o.min(), o.max(), 50)
    ax.plot(xr, np.polyval(b, xr), color="#eb6834", lw=1.6, label=f"LMWL δ²H = {b[0]:.2f}·δ¹⁸O {'+' if b[1] >= 0 else '−'} {abs(b[1]):.1f}")
    ax.set_xlim(o.min() - 1, o.max() + 1)
    ax.set_ylim(h.min() - 8, h.max() + 8)
    ax.set_xlabel("δ¹⁸O (‰ VSMOW)")
    ax.set_ylabel("δ²H (‰ VSMOW)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- main
def _clean_cat(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().replace({"": None, "nan": None, "None": None, "NaN": None})


def run(records: List[dict], opts: dict) -> dict:
    lang = opts.get("lang", "ko")
    set_lang(lang)
    T = lambda ko, en: tr(lang, ko, en)  # noqa: E731
    alpha = float(opts.get("alpha", 0.05))
    df = to_frame(records)
    notes: List[str] = []
    tables, figures = {}, {}
    stype = opts.get("sample_type") or "other"
    roles = {k: v for k, v in (opts.get("roles") or {}).items() if v and v in df.columns}

    def rlabel(r):
        try:
            from wb_profile import role_label
            return role_label(stype, r, lang) if r in (opts.get("roles") or {}) else r
        except Exception:
            return r

    # ---------------------------------------------------------- filters and quality control
    for f in opts.get("filters") or []:
        c, vals = f.get("col"), [str(v) for v in f.get("values") or []]
        if c in df.columns and vals:
            before = len(df)
            df = df[df[c].astype(str).str.strip().isin(vals)]
            notes.append(T(f"행 필터 {c} ∈ {{{', '.join(vals)}}}: {before} → {len(df)}행", f"Row filter {c} ∈ {{{', '.join(vals)}}}: {before} → {len(df)} rows"))
    qc = opts.get("qc")
    qc_info, n_bad, lo, hi = False, 0, None, None
    if qc and qc.get("col") in df.columns:
        cn = numeric(df[qc["col"]])
        lo, hi = float(qc.get("min", 2.9)), float(qc.get("max", 3.6))
        bad = (cn < lo) | (cn > hi)
        if bad.any():
            idc = opts.get("id_col") if opts.get("id_col") in df.columns else None
            ex = df[bad]
            tables["qc"] = table(T(f"품질 기준({qc['col']} {lo}–{hi})으로 제외한 시료", f"Samples excluded by quality criterion ({qc['col']} {lo}–{hi})"),
                                 ex[[c for c in [idc, qc["col"]] + [v for v in opts.get("vars", []) if v in df.columns] if c]].reset_index(drop=True),
                                 T("콜라겐 C:N 2.9–3.6을 벗어나면 오염·속성변질 가능성이 있습니다(DeNiro 1985).", "Collagen with C:N outside 2.9–3.6 may be contaminated or altered (DeNiro 1985)."))
        qc_info, n_bad = True, int(bad.sum())
        notes.append(T(f"C:N 기준 {lo}–{hi}: {int(bad.sum())}점 제외, {int((~bad).sum())}점 사용 (C:N 결측 {int(cn.isna().sum())}점 포함)",
                       f"C:N {lo}–{hi}: {int(bad.sum())} excluded, {int((~bad).sum())} kept (including {int(cn.isna().sum())} without C:N)"))
        df = df[~bad]

    vars_ = [v for v in opts.get("vars", []) if v in df.columns]
    for v in vars_:
        df[v] = numeric(df[v])
    # derived variables
    off = opts.get("offset")
    if off and all(c in df.columns for c in off):
        name = T("Δ13C 탄산염−콜라겐", "Δ13C carbonate−collagen")
        df[name] = numeric(df[off[0]]) - numeric(df[off[1]])
        vars_.append(name)
        notes.append(T(f"{name} = {pretty_var(off[0])} − {pretty_var(off[1])}. 대략 4–5‰보다 작으면 단백질과 에너지원이 비슷하고, 크면 C₄·해양 단백질과 C₃ 에너지원 등 서로 다른 원천을 시사합니다(Kellner & Schoeninger 2007).",
                       f"{name} = {pretty_var(off[0])} − {pretty_var(off[1])}. Small spacings suggest protein and energy from similar sources; large ones suggest different sources (Kellner & Schoeninger 2007)."))
    lm = opts.get("lmwl")
    if lm and all(c in df.columns for c in lm):
        o, h = numeric(df[lm[0]]), numeric(df[lm[1]])
        df["d-excess"] = h - 8 * o
        vars_.append("d-excess")
    if not vars_:
        raise ValueError(T("분석할 숫자 변수를 하나 이상 고르세요.", "Choose at least one numeric variable."))

    # factors: role keys mapped to columns, or a plain column (backwards compatible "group")
    factors = []
    for r in opts.get("factors") or []:
        if r in roles:
            factors.append((rlabel(r), roles[r]))
        elif r in df.columns:
            factors.append((r, r))
    if opts.get("group") and opts["group"] in df.columns and not factors:
        factors.append((opts["group"], opts["group"]))
    for _, c in factors:
        df[c] = _clean_cat(df[c])
    cb = opts.get("color_by")
    color = (rlabel(cb), roles[cb]) if cb in roles else (factors[0] if factors else (None, None))
    if color[1]:
        df[color[1]] = _clean_cat(df[color[1]])

    # ---------------------------------------------------------- descriptive
    if opts.get("desc", True):
        rows = []
        for v in vars_:
            rows.append([pretty_var(v), "–", L(lang, "all")] + [describe(df[v].values.astype(float)).get(k) for k in DESC_KEYS])
            for flab, fc in factors:
                for g in pd.unique(df[fc].dropna()):
                    d = describe(df.loc[df[fc] == g, v].values.astype(float))
                    rows.append([pretty_var(v), flab, str(g)] + [d.get(k) for k in DESC_KEYS])
        tables["desc"] = table(T("기술통계", "Descriptive statistics"),
                               pd.DataFrame(rows, columns=[L(lang, "variable"), T("요인", "Factor"), L(lang, "group")] + [L(lang, k) for k in DESC_KEYS]),
                               T("Shapiro p < α이면 정규분포 가정이 맞지 않을 수 있습니다(n ≥ 30이면 평균 비교는 대체로 견고).",
                                 "Shapiro p < α suggests non-normality (with n ≥ 30, mean comparisons are usually robust)."))

    # ---------------------------------------------------------- group comparisons
    if factors and opts.get("compare", True):
        test_rows, ph_par, ph_np = [], [], []
        for flab, fc in factors:
            for v in vars_:
                grp = {str(g): df.loc[df[fc] == g, v].dropna().values.astype(float) for g in pd.unique(df[fc].dropna())}
                small = [g for g, x in grp.items() if len(x) < 3]
                grp = {g: x for g, x in grp.items() if len(x) >= 3}
                if small:
                    notes.append(T(f"{flab} · {pretty_var(v)}: 시료 3점 미만 집단 제외 — {', '.join(small)}",
                                   f"{flab} · {pretty_var(v)}: groups with fewer than 3 samples excluded — {', '.join(small)}"))
                if len(grp) < 2:
                    continue
                rows_v, rec, normal, lev_p = compare_groups(grp, alpha, lang)
                for r in rows_v:
                    p = r[3]
                    test_rows.append([flab, pretty_var(v), r[0], r[1], r[2], p,
                                      L(lang, "yes") if p is not None and np.isfinite(p) and p < alpha else L(lang, "no"),
                                      r[4], r[5], "✓" if r[6] else ""])
                if len(grp) >= 3 and opts.get("posthoc", True):
                    for a, b, diff, q, dfv, p in games_howell(grp):
                        ph_par.append([flab, pretty_var(v), f"{a} – {b}", diff, q, dfv, p, L(lang, "yes") if p < alpha else L(lang, "no")])
                    for a, b, dr, z, p, pa in dunn_holm(grp):
                        ph_np.append([flab, pretty_var(v), f"{a} – {b}", dr, z, p, pa, L(lang, "yes") if pa < alpha else L(lang, "no")])
                notes.append(T(f"{flab} · {pretty_var(v)}: 권장 검정 = {rec} (정규성 {'충족' if normal else '미충족'}, Levene p = {lev_p:.3f})",
                               f"{flab} · {pretty_var(v)}: recommended = {rec} (normality {'met' if normal else 'not met'}, Levene p = {lev_p:.3f})"))
        if test_rows:
            tables["tests"] = table(T("집단 비교 검정", "Group comparison tests"),
                                    pd.DataFrame(test_rows, columns=[T("요인", "Factor"), L(lang, "variable"), L(lang, "test"), L(lang, "statistic"), L(lang, "df"),
                                                                     L(lang, "p"), f"{L(lang, 'sig')} {alpha}", L(lang, "effect"),
                                                                     L(lang, "effect_value"), L(lang, "recommend")]),
                                    T("모수·비모수 검정을 함께 보여 줍니다. '권장'(✓)은 정규성(Shapiro)과 등분산(Levene) 결과에 따른 선택입니다. 여러 요인을 따로 검정했으므로 해석할 때 다중비교를 감안하세요.",
                                      "Parametric and non-parametric tests together; ✓ follows the normality (Shapiro) and equal-variance (Levene) checks. Several factors were tested separately, so allow for multiple comparisons."))
        if ph_par:
            tables["posthoc_gh"] = table(T("사후검정: Games–Howell (모수)", "Post hoc: Games–Howell (parametric)"),
                                         pd.DataFrame(ph_par, columns=[T("요인", "Factor"), L(lang, "variable"), L(lang, "pair"), L(lang, "diff"), "q", L(lang, "df"), L(lang, "p"), f"{L(lang, 'sig')} {alpha}"]))
            tables["posthoc_dunn"] = table(T("사후검정: Dunn (비모수, Holm 보정)", "Post hoc: Dunn (non-parametric, Holm)"),
                                           pd.DataFrame(ph_np, columns=[T("요인", "Factor"), L(lang, "variable"), L(lang, "pair"), T("평균순위 차이", "Mean rank difference"), "z", L(lang, "p"), L(lang, "p_adj"), f"{L(lang, 'sig')} {alpha}"]))

    # ---------------------------------------------------------- two-way ANOVA
    tw = opts.get("twoway")
    if tw and len(tw) == 2 and all(r in roles for r in tw) and roles[tw[0]] != roles[tw[1]]:
        (la_, ca), (lb_, cb_) = (rlabel(tw[0]), roles[tw[0]]), (rlabel(tw[1]), roles[tw[1]])
        df[ca], df[cb_] = _clean_cat(df[ca]), _clean_cat(df[cb_])
        rows = []
        for v in vars_:
            s = df[[v, ca, cb_]].dropna()
            if len(s) < 6 or s[ca].nunique() < 2 or s[cb_].nunique() < 2:
                continue
            res, dferr = two_way_anova(s[v].values.astype(float), s[ca].values, s[cb_].values)
            names = {"A": la_, "B": lb_, "A×B": f"{la_} × {lb_}", "error": T("오차", "Error")}
            for r in res:
                rows.append([pretty_var(v), names[r[0]], r[1], r[2], r[3], r[4], r[5]])
        if rows:
            tables["twoway"] = table(T(f"이원분산분석: {la_} × {lb_} (Type II)", f"Two-way ANOVA: {la_} × {lb_} (Type II)"),
                                     pd.DataFrame(rows, columns=[L(lang, "variable"), T("요인", "Source"), T("제곱합", "SS"), L(lang, "df"), "F", L(lang, "p"), T("부분 η²", "partial η²")]),
                                     T("A×B가 유의하면 한 요인의 효과가 다른 요인의 수준에 따라 다릅니다(그림의 선이 평행하지 않음). 정규성·등분산 가정이 크게 어긋나면 집단별 비모수 비교로 확인하세요.",
                                       "A significant A×B means one factor's effect depends on the other (non-parallel lines). If normality or equal variances fail badly, confirm with non-parametric comparisons."))
            figures["interaction"] = fig_out("stats_interaction", T(f"상호작용 그림: {la_} × {lb_}", f"Interaction plot: {la_} × {lb_}"),
                                             fig_interaction(df, vars_[0], ca, cb_, lang, la_, lb_))

    # ---------------------------------------------------------- chi-square
    ch = opts.get("chi")
    if ch and len(ch) == 2 and all(r in roles for r in ch):
        a_l, a_c, b_l, b_c = rlabel(ch[0]), roles[ch[0]], rlabel(ch[1]), roles[ch[1]]
        s = df[[a_c, b_c]].apply(_clean_cat).dropna()
        ct, res = chi_square(s[a_c], s[b_c])
        ctab = ct.reset_index().rename(columns={a_c: f"{a_l} \\ {b_l}"})
        ctab.columns = [str(c) for c in ctab.columns]
        note = ""
        if res:
            note = T(f"χ² = {res['chi2']:.2f}, 자유도 {res['df']}, p = {res['p']:.4f}, Cramér's V = {res['V']:.2f}",
                     f"χ² = {res['chi2']:.2f}, df {res['df']}, p = {res['p']:.4f}, Cramér's V = {res['V']:.2f}")
            if res["fisher"] is not None:
                note += T(f"; Fisher 정확검정 p = {res['fisher']:.4f}", f"; Fisher's exact p = {res['fisher']:.4f}")
            if res["low_expected"] > 0.2:
                note += T(" — 기대빈도 5 미만 칸이 20%를 넘어 카이제곱 근사가 부정확할 수 있습니다(2×2면 Fisher 결과를 쓰세요).",
                          " — over 20% of cells have expected counts below 5, so the chi-square approximation may be poor (use Fisher for 2×2).")
            tables["chi_res"] = table(T(f"교차표 검정: {a_l} × {b_l}", f"Cross-tabulation test: {a_l} × {b_l}"),
                                      pd.DataFrame([[res["chi2"], res["df"], res["p"], res["fisher"], res["V"], len(s)]],
                                                   columns=["χ²", L(lang, "df"), L(lang, "p"), T("Fisher p", "Fisher p"), "Cramér's V", "n"]), note)
        tables["chi_tab"] = table(T(f"교차표: {a_l} × {b_l}", f"Contingency table: {a_l} × {b_l}"), ctab, note)

    # ---------------------------------------------------------- regression on a continuous condition
    rg = opts.get("regress")
    xcol = roles.get(rg) if rg in roles else (rg if rg in df.columns else None)
    if xcol:
        xl = rlabel(rg) if rg in roles else rg
        df[xcol] = numeric(df[xcol])
        rows = []
        for v in vars_:
            s = df[[xcol, v]].dropna()
            if len(s) < 4:
                continue
            lr = stats.linregress(s[xcol], s[v])
            rho, prho = stats.spearmanr(s[xcol], s[v])
            rows.append([pretty_var(v), len(s), lr.slope, lr.stderr, lr.intercept, lr.rvalue ** 2, lr.pvalue, float(rho), float(prho)])
        if rows:
            padj = holm([r[6] for r in rows])
            for r, pa in zip(rows, padj):
                r.insert(7, pa)
            tables["regress"] = table(T(f"{xl}에 따른 변화 (단순회귀·Spearman)", f"Change with {xl} (linear regression, Spearman)"),
                                      pd.DataFrame(rows, columns=[L(lang, "variable"), "n", T("기울기", "Slope"), T("기울기 SE", "Slope SE"), T("절편", "Intercept"), "R²", L(lang, "p"), L(lang, "p_adj"), "Spearman ρ", "Spearman p"]),
                                      T(f"기울기는 {xl} 1 단위당 변화입니다. 연대가 BP이면 값이 클수록 오래된 것이므로 기울기 부호를 반대로 읽으세요. 관계가 직선이 아닐 수 있으면 Spearman 결과를 함께 보세요.",
                                        f"The slope is the change per unit of {xl}. With dates in BP, larger is older, so read the sign accordingly. If the relation may not be linear, use the Spearman result."))
            figures["regress"] = fig_out("stats_regress", T(f"{xl}에 따른 변화", f"Change with {xl}"),
                                         fig_regress(df, vars_, xcol, color[1], lang, xl))

    # ---------------------------------------------------------- correlation
    if opts.get("corr", True) and len(vars_) >= 2:
        method = opts.get("corr_method") or opts.get("corr_m") or (opts.get("corr") if isinstance(opts.get("corr"), str) else "pearson")
        method = "spearman" if method == "spearman" else "pearson"
        k = len(vars_)
        R = np.eye(k)
        P = np.full((k, k), np.nan)
        rows, pidx = [], []
        for i, j in itertools.combinations(range(k), 2):
            s = df[[vars_[i], vars_[j]]].dropna()
            if len(s) >= 3:
                r, p = (stats.spearmanr if method == "spearman" else stats.pearsonr)(s.iloc[:, 0], s.iloc[:, 1])
                r, p = float(r), float(p)
            else:
                r, p = float("nan"), float("nan")
            R[i, j] = R[j, i] = r
            rows.append([pretty_var(vars_[i]), pretty_var(vars_[j]), len(s), r, p])
            pidx.append((i, j))
        padj = holm([r[4] for r in rows])
        for r, pa, (i, j) in zip(rows, padj, pidx):
            r.append(pa)
            P[i, j] = P[j, i] = pa
        tables["corr"] = table(T(f"상관분석 ({'Spearman' if method == 'spearman' else 'Pearson'})", f"Correlation ({method.title()})"),
                               pd.DataFrame(rows, columns=[T("변수 1", "Variable 1"), T("변수 2", "Variable 2"), "n", L(lang, "r"), L(lang, "p"), L(lang, "p_adj")]))
        figures["corr"] = fig_out("stats_corr", T("상관 행렬", "Correlation matrix"), fig_corr(R, P, vars_, alpha, lang))

    # ---------------------------------------------------------- PCA
    gcol = color[1]
    if opts.get("pca", False) and len(vars_) >= 2:
        sub = df[vars_ + ([gcol] if gcol else [])].dropna(subset=vars_)
        X = sub[vars_].values.astype(float)
        sd = X.std(axis=0, ddof=1) if len(sub) >= 3 else np.zeros(len(vars_))
        keep = sd > 0
        if len(sub) >= 3 and keep.sum() >= 2:
            names = [v for v, kp in zip(vars_, keep) if kp]
            Z = (X[:, keep] - X[:, keep].mean(0)) / sd[keep]
            U, S, Vt = np.linalg.svd(Z, full_matrices=False)
            eig = S ** 2 / (len(Z) - 1)
            pct = eig / eig.sum() * 100
            scores = U * S
            load = Vt.T * np.sqrt(eig)
            for c in range(load.shape[1]):
                if load[np.argmax(np.abs(load[:, c])), c] < 0:
                    load[:, c] *= -1
                    scores[:, c] *= -1
            tables["pca_eigen"] = table(T("PCA 고윳값", "PCA eigenvalues"),
                                        pd.DataFrame({L(lang, "component"): [f"PC{i + 1}" for i in range(len(eig))], L(lang, "eigen"): eig,
                                                      L(lang, "var_pct"): pct, L(lang, "cum_pct"): np.cumsum(pct)}),
                                        T(f"표준화한 {len(names)}개 변수, 결측 없는 시료 {len(Z)}점. 고윳값 > 1(Kaiser 기준)인 주성분을 주로 해석합니다.",
                                          f"{len(names)} standardised variables, {len(Z)} complete samples. Components with eigenvalue > 1 (Kaiser) are usually interpreted."))
            tables["pca_load"] = table(T("PCA 적재량 (변수–주성분 상관)", "PCA loadings (variable–component correlations)"),
                                       pd.DataFrame(load, columns=[f"PC{i + 1}" for i in range(load.shape[1])]).assign(**{L(lang, "variable"): [pretty_var(n) for n in names]})
                                       [[L(lang, "variable")] + [f"PC{i + 1}" for i in range(load.shape[1])]])
            sc = pd.DataFrame(scores[:, :min(4, scores.shape[1])], columns=[f"PC{i + 1}" for i in range(min(4, scores.shape[1]))])
            if gcol:
                sc.insert(0, color[0], sub[gcol].values)
            tables["pca_scores"] = table(T("PCA 점수", "PCA scores"), sc)
            figures["pca"] = fig_out("stats_pca", T("PCA 바이플롯과 스크리 그림", "PCA biplot and scree plot"),
                                     fig_pca(scores, load, pct, names, sub[gcol].values if gcol else None, lang))
        else:
            notes.append(T("PCA: 모든 변수가 있는 시료가 3개 미만이거나 변수가 상수입니다.", "PCA: fewer than 3 complete samples or constant variables."))

    # ---------------------------------------------------------- isotopic niche (SEAc)
    xy = [v for v in (opts.get("xy") or vars_[:2]) if v in vars_]
    niche_style = None
    if opts.get("niche") and len(xy) == 2 and gcol:
        ells = {}
        rows = []
        for g in pd.unique(df[gcol].dropna()):
            s = df.loc[df[gcol] == g, xy].dropna()
            e = standard_ellipse(s[xy[0]].values, s[xy[1]].values) if len(s) >= 3 else None
            if e:
                ells[str(g)] = e
                rows.append([str(g), e["n"], e["sea"], e["seac"], hull_area(s[xy[0]].values, s[xy[1]].values), e["mean"][0], e["mean"][1]])
        if rows:
            tables["niche"] = table(T(f"동위원소 니치 면적 ({color[0]}별)", f"Isotopic niche areas (by {color[0]})"),
                                    pd.DataFrame(rows, columns=[L(lang, "group"), "n", "SEA (‰²)", "SEAc (‰²)", "TA (‰²)",
                                                                T("평균 ", "mean ") + pretty_var(xy[0]), T("평균 ", "mean ") + pretty_var(xy[1])]),
                                    T("SEAc는 표본 크기를 보정한 표준타원 면적으로 집단 사이 비교에 씁니다. TA(볼록껍질)는 표본 수에 민감합니다. n < 10이면 해석에 주의하세요(Jackson et al. 2011).",
                                      "SEAc is the small-sample corrected standard ellipse area used for comparisons. TA (convex hull) depends strongly on sample size. Interpret with care when n < 10 (Jackson et al. 2011)."))
            df_tmp = df.copy()
            df_tmp[gcol] = df_tmp[gcol].astype(str)
            df_tmp.loc[df[gcol].isna(), gcol] = None
            ntitle = T("동위원소 니치 (표준타원 SEAc)", "Isotopic niche (standard ellipses, SEAc)")
            NICHE.clear()
            NICHE.update(df=df_tmp, x=xy[0], y=xy[1], g=gcol, ells=ells, label=color[0], title=ntitle)
            figures["niche"] = fig_out("stats_niche", ntitle, fig_niche(df_tmp, xy[0], xy[1], gcol, ells, lang, color[0]))
            niche_style = {"groups": list(ells), "colors": colors_for(list(ells)), "xlabel": pretty_var(xy[0]), "ylabel": pretty_var(xy[1])}
            # Layman metrics and Bayesian SEA (SEA_B) per group
            lrows, post = [], {}
            for g in ells:
                s = df_tmp.loc[df_tmp[gcol] == g, xy].dropna()
                lrows.append([g, len(s)] + layman(s[xy[0]].values, s[xy[1]].values))
                b = sea_b(s[xy[0]].values, s[xy[1]].values)
                if b is not None:
                    post[g] = b
            tables["niche_layman"] = table(T("Layman 지표", "Layman metrics"), pd.DataFrame(lrows, columns=[L(lang, "group"), "n", f"NR ({pretty_var(xy[1])} " + T("범위)", "range)"),
                                           f"CR ({pretty_var(xy[0])} " + T("범위)", "range)"), "TA (‰²)", "CD", "NND", "SDNND"]),
                                           T("Layman et al.(2007) 지표를 집단 안의 개체 값으로 계산했습니다(원 논문은 군집 안 종 평균). NR은 Y축, CR은 X축 범위입니다. TA·NR·CR은 표본 수가 많을수록 커지므로 n이 다른 집단 비교에는 SEAc·SEA_B를 쓰십시오.",
                                             "Layman et al. (2007) metrics on the individuals of each group (the original uses species means in a community). NR is the Y range, CR the X range. TA, NR and CR grow with n; compare groups of different size with SEAc or SEA_B."))
            if post:
                brows = [[g, len(df_tmp.loc[df_tmp[gcol] == g, xy].dropna()), float(np.median(b)), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5)), ells[g]["seac"]] for g, b in post.items()]
                tables["niche_seab"] = table(T("베이지안 표준타원 면적 SEA_B (‰²)", "Bayesian standard ellipse area SEA_B (‰²)"),
                                             pd.DataFrame(brows, columns=[L(lang, "group"), "n", T("중앙값", "median"), "2.5%", "97.5%", "SEAc"]),
                                             T("공분산의 사후분포(역위샤트, Jeffreys 사전분포)에서 4000번 뽑은 면적입니다. SIBER(Jackson et al. 2011)와 같은 생각이지만 JAGS MCMC가 아닌 켤레 사후분포로 계산해 값이 조금 다를 수 있습니다.",
                                               "4000 draws from the posterior of the covariance (inverse-Wishart, Jeffreys prior). Same idea as SIBER (Jackson et al. 2011) but from the conjugate posterior, not JAGS MCMC, so values may differ slightly."))
                if len(post) >= 2:
                    prow = [[a, b, float(np.mean(post[a] < post[b]))] for a, b in itertools.permutations(post, 2)]
                    tables["niche_seab_p"] = table(T("SEA_B 비교: P(A < B)", "SEA_B comparison: P(A < B)"),
                                                   pd.DataFrame(prow, columns=[T("집단 A", "Group A"), T("집단 B", "Group B"), "P(SEA_B A < SEA_B B)"]),
                                                   T("0.95 이상(또는 0.05 이하)이면 니치 폭 차이가 뚜렷하다고 봅니다.", "Values ≥ 0.95 (or ≤ 0.05) indicate a clear difference in niche width."))
                fig, ax = plt.subplots(figsize=(max(3.6, 1.1 * len(post) + 2), 4.2))
                gl = list(post)
                bp = ax.boxplot([post[g] for g in gl], whis=(2.5, 97.5), showfliers=False, patch_artist=True)
                for patch, g in zip(bp["boxes"], gl):
                    patch.set_facecolor(niche_style["colors"][g])
                    patch.set_alpha(0.55)
                ax.plot(range(1, len(gl) + 1), [ells[g]["seac"] for g in gl], "x", color="#1a1b1d", ms=7, label="SEAc")
                ax.set_xticks(range(1, len(gl) + 1), gl, rotation=30 if len(gl) > 4 else 0)
                ax.set_ylabel("SEA_B (‰²)")
                ax.legend(fontsize=8)
                ax.set_title(T("상자: 50%, 수염: 95% 신용구간", "box: 50 %, whiskers: 95 % credible interval"), fontsize=8.5, color=MUTED, loc="left")
                fig.tight_layout()
                figures["niche_seab"] = fig_out("stats_niche_seab", T("베이지안 표준타원 면적 (SEA_B)", "Bayesian standard ellipse areas (SEA_B)"), fig)
            if len(ells) >= 2:
                orow = []
                for a, b in itertools.combinations(ells, 2):
                    ov = ellipse_overlap(ells[a], ells[b])
                    orow.append([a, b, ov, ov / ells[a]["seac"] * 100, ov / ells[b]["seac"] * 100])
                tables["niche_overlap"] = table(T("SEAc 중첩", "SEAc overlap"),
                                                pd.DataFrame(orow, columns=[T("집단 A", "Group A"), T("집단 B", "Group B"), T("중첩 면적 (‰²)", "Overlap (‰²)"),
                                                                            T("A 대비 %", "% of A"), T("B 대비 %", "% of B")]),
                                                T("중첩이 클수록 두 집단의 동위원소 니치(식단·서식 환경)가 비슷합니다.", "Larger overlap means more similar isotopic niches (diet or habitat)."))

    # ---------------------------------------------------------- outliers
    if opts.get("outliers", True):
        idc = opts.get("id_col") if opts.get("id_col") in df.columns else None
        rows = []
        for v in vars_:
            x = df[v]
            q1, q3 = x.quantile(0.25), x.quantile(0.75)
            iqr = q3 - q1
            z = (x - x.mean()) / x.std(ddof=1) if x.std(ddof=1) > 0 else x * 0
            m = (x < q1 - 1.5 * iqr) | (x > q3 + 1.5 * iqr)
            for i in df.index[m.fillna(False)]:
                rows.append([pretty_var(v), str(df.at[i, idc]) if idc else int(i) + 1, float(x[i]), float(z[i]),
                             T("3 IQR 밖", "beyond 3 IQR") if (x[i] < q1 - 3 * iqr or x[i] > q3 + 3 * iqr) else T("1.5 IQR 밖", "beyond 1.5 IQR"),
                             str(df.at[i, gcol]) if gcol else ""])
        tables["outliers"] = table(T("이상치 점검 (Tukey 울타리)", "Outlier check (Tukey fences)"),
                                   pd.DataFrame(rows, columns=[L(lang, "variable"), T("시료", "Sample"), T("값", "Value"), "z", T("판정", "Flag"), color[0] or L(lang, "group")]),
                                   T("통계적 이상치는 측정 오류일 수도, 이주민·특이 식단 같은 고고학적으로 중요한 개체일 수도 있습니다. 자동으로 빼지 말고 개별 검토하세요."
                                     if rows else "1.5 IQR을 벗어난 값이 없습니다.",
                                     "Statistical outliers may be errors or archaeologically important individuals (migrants, unusual diets). Review them; do not drop automatically."
                                     if rows else "No values beyond 1.5 IQR."))

    # ---------------------------------------------------------- water and plants
    if lm and all(c in df.columns for c in lm):
        s = pd.DataFrame({"o": numeric(df[lm[0]]), "h": numeric(df[lm[1]])}).dropna()
        if len(s) >= 3:
            lr = stats.linregress(s.o, s.h)
            dx = s.h - 8 * s.o
            tables["lmwl"] = table(T("지역 천수선(LMWL)", "Local meteoric water line (LMWL)"),
                                   pd.DataFrame([[len(s), lr.slope, lr.stderr, lr.intercept, lr.rvalue ** 2, float(dx.mean()), float(dx.std(ddof=1))]],
                                                columns=["n", T("기울기", "Slope"), T("기울기 SE", "Slope SE"), T("절편", "Intercept"), "R²", T("d-excess 평균", "mean d-excess"), T("d-excess SD", "SD d-excess")]),
                                   T("기울기가 8보다 작고 d-excess가 10보다 낮으면 증발 영향을 받은 물일 가능성이 있습니다(Craig 1961; Dansgaard 1964).",
                                     "A slope below 8 and d-excess below 10 suggest evaporation (Craig 1961; Dansgaard 1964)."))
            figures["lmwl"] = fig_out("stats_lmwl", T("δ²H–δ¹⁸O와 천수선", "δ²H–δ¹⁸O and meteoric water lines"), fig_lmwl(s.o.values, s.h.values, lang))
    c34 = opts.get("c3c4")
    if c34 and c34 in df.columns:
        x = numeric(df[c34])
        cls = np.where(x < -20, "C₃", np.where(x > -16, "C₄", T("중간(CAM·혼합)", "intermediate (CAM or mixed)")))
        cls = pd.Series(cls, index=df.index).where(x.notna())
        sp = roles.get("species")
        if sp:
            tab = pd.crosstab(_clean_cat(df[sp]), cls).reset_index()
            tab.columns = [str(c) for c in tab.columns]
        else:
            tab = cls.value_counts().rename_axis(T("구분", "Class")).reset_index(name="n")
        tables["c3c4"] = table(T(f"C₃·C₄ 구분 ({pretty_var(c34)})", f"C₃ / C₄ classes ({pretty_var(c34)})"), tab,
                               T("기준: C₃ < −20‰, C₄ > −16‰ (현생 식물은 산업화 이후 대기 변화(Suess 효과)로 약 1.5–2‰ 낮으니 고고 시료와 비교할 때 보정하세요).",
                                 "Thresholds: C₃ < −20‰, C₄ > −16‰ (modern plants are about 1.5–2‰ lower because of the Suess effect; correct before comparing with archaeological samples)."))

    # ---------------------------------------------------------- figures
    if len(xy) == 2:
        figures["xy"] = fig_out("stats_xy", f"{pretty_var(xy[0])} – {pretty_var(xy[1])}",
                                fig_xy(df, xy[0], xy[1], gcol, bool(opts.get("ellipse")), lang, color[0]))
    if factors:
        for i, (flab, fc) in enumerate(factors):
            figures[f"box_{i}"] = fig_out(f"stats_box_{i}", T(f"상자그림: {flab}별", f"Box plots by {flab}"), fig_box(df, vars_, fc, lang, flab))
    else:
        figures["box"] = fig_out("stats_box", T("상자그림과 개별 시료", "Box plots with samples"), fig_box(df, vars_, None, lang))
    import wb_report
    try:
        from wb_profile import SAMPLE_TYPES
        stype_label = SAMPLE_TYPES.get(stype, ("", ""))[1 if lang == "en" else 0]
    except Exception:
        stype_label = ""
    ctx = {"n": int(len(df)), "stype_label": stype_label, "alpha": alpha,
           "filters": [f"{f.get('col')} ∈ {{{', '.join(map(str, f.get('values') or []))}}}" for f in (opts.get("filters") or []) if f.get("col") and f.get("values")],
           "qc": (lo, hi, n_bad) if qc_info else None, "factors": [fl for fl, _ in factors] if "tests" in tables else [],
           "twoway": [rlabel(r) for r in tw] if "twoway" in tables else None, "chi": [rlabel(r) for r in ch] if "chi_tab" in tables else None,
           "regress": (rlabel(rg) if rg in roles else rg) if "regress" in tables else None,
           "corr_method": "Spearman" if (opts.get("corr_method") == "spearman") else "Pearson"}
    return {"tables": tables, "figures": figures, "notes": notes, "n": int(len(df)), "niche_style": niche_style, "summary": wb_report.stats_summary(tables, ctx, lang)}
