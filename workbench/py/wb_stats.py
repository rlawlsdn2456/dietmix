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

from wb_common import (INK2, L, MUTED, colors_for, fig_out, holm, numeric, pretty_var, table, to_frame, tr)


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


def fig_xy(df, x, y, group, ellipse, lang):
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
        ax.legend(loc="best", fontsize=8)
    ax.set_title(tr(lang, "점: 개별 시료 · 큰 점과 막대: 집단 평균 ± 1SD", "dots: samples · large dots and bars: group mean ± 1 SD")
                 + (tr(lang, " · 점선: 95% 자료 타원", " · dashed: 95% data ellipse") if ellipse else ""),
                 fontsize=8.5, color=MUTED, loc="left")
    fig.tight_layout()
    return fig


def fig_box(df, vars_, group, lang):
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


# ----------------------------------------------------------------------------- main
def run(records: List[dict], opts: dict) -> dict:
    lang = opts.get("lang", "ko")
    alpha = float(opts.get("alpha", 0.05))
    df = to_frame(records)
    vars_ = [v for v in opts.get("vars", []) if v in df.columns]
    if not vars_:
        raise ValueError(tr(lang, "분석할 숫자 변수를 하나 이상 고르세요.", "Choose at least one numeric variable."))
    group = opts.get("group") or None
    if group and group not in df.columns:
        group = None
    for v in vars_:
        df[v] = numeric(df[v])
    if group:
        df[group] = df[group].astype(str).str.strip().replace({"": None, "nan": None, "None": None})
    notes: List[str] = []
    tables, figures = {}, {}

    # descriptive
    rows = []
    for v in vars_:
        levels = [(L(lang, "all"), df[v].values)]
        if group:
            levels += [(str(g), df.loc[df[group] == g, v].values) for g in pd.unique(df[group].dropna())]
        for lv, x in levels:
            d = describe(np.asarray(x, float))
            rows.append([pretty_var(v), lv] + [d.get(k) for k in DESC_KEYS])
    tables["desc"] = table(tr(lang, "기술통계", "Descriptive statistics"),
                           pd.DataFrame(rows, columns=[L(lang, "variable"), L(lang, "group")] + [L(lang, k) for k in DESC_KEYS]),
                           tr(lang, "Shapiro p < α이면 정규분포 가정이 맞지 않을 수 있습니다(n ≥ 30이면 중심극한정리로 평균 비교는 대체로 견고).",
                              "Shapiro p < α suggests non-normality (with n ≥ 30, mean comparisons are usually robust)."))

    # group comparisons
    if group:
        test_rows, ph_par, ph_np = [], [], []
        for v in vars_:
            grp = {str(g): df.loc[df[group] == g, v].dropna().values.astype(float) for g in pd.unique(df[group].dropna())}
            small = [g for g, x in grp.items() if len(x) < 2]
            if small:
                notes.append(tr(lang, f"{pretty_var(v)}: 시료가 2개 미만인 집단 제외 — {', '.join(small)}",
                                f"{pretty_var(v)}: groups with fewer than 2 samples excluded — {', '.join(small)}"))
            grp = {g: x for g, x in grp.items() if len(x) >= 2}
            if len(grp) < 2:
                continue
            rows_v, rec, normal, lev_p = compare_groups(grp, alpha, lang)
            for r in rows_v:
                p = r[3]
                test_rows.append([pretty_var(v), r[0], r[1], r[2], p,
                                  L(lang, "yes") if p is not None and np.isfinite(p) and p < alpha else L(lang, "no"),
                                  r[4], r[5], "✓" if r[6] else ""])
            if len(grp) >= 3:
                for a, b, diff, q, dfv, p in games_howell(grp):
                    ph_par.append([pretty_var(v), f"{a} – {b}", diff, q, dfv, p, L(lang, "yes") if p < alpha else L(lang, "no")])
                for a, b, dr, z, p, pa in dunn_holm(grp):
                    ph_np.append([pretty_var(v), f"{a} – {b}", dr, z, p, pa, L(lang, "yes") if pa < alpha else L(lang, "no")])
            notes.append(tr(lang, f"{pretty_var(v)}: 권장 검정 = {rec} (정규성 {'충족' if normal else '미충족'}, Levene p = {lev_p:.3f})",
                            f"{pretty_var(v)}: recommended = {rec} (normality {'met' if normal else 'not met'}, Levene p = {lev_p:.3f})"))
        if test_rows:
            tables["tests"] = table(tr(lang, "집단 비교 검정", "Group comparison tests"),
                                    pd.DataFrame(test_rows, columns=[L(lang, "variable"), L(lang, "test"), L(lang, "statistic"), L(lang, "df"),
                                                                     L(lang, "p"), f"{L(lang, 'sig')} {alpha}", L(lang, "effect"),
                                                                     L(lang, "effect_value"), L(lang, "recommend")]),
                                    tr(lang, "모수·비모수 검정을 함께 보여 줍니다. '권장'은 정규성(Shapiro)과 등분산(Levene) 결과에 따른 선택입니다.",
                                       "Parametric and non-parametric tests are shown together; 'recommended' follows the normality (Shapiro) and equal-variance (Levene) checks."))
        if ph_par:
            tables["posthoc_gh"] = table(tr(lang, "사후검정: Games–Howell (모수)", "Post hoc: Games–Howell (parametric)"),
                                         pd.DataFrame(ph_par, columns=[L(lang, "variable"), L(lang, "pair"), L(lang, "diff"), "q", L(lang, "df"), L(lang, "p"), f"{L(lang, 'sig')} {alpha}"]))
            tables["posthoc_dunn"] = table(tr(lang, "사후검정: Dunn (비모수, Holm 보정)", "Post hoc: Dunn (non-parametric, Holm)"),
                                           pd.DataFrame(ph_np, columns=[L(lang, "variable"), L(lang, "pair"), tr(lang, "평균순위 차이", "Mean rank difference"), "z", L(lang, "p"), L(lang, "p_adj"), f"{L(lang, 'sig')} {alpha}"]))

    # correlation
    if len(vars_) >= 2:
        method = opts.get("corr", "pearson")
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
        tables["corr"] = table(tr(lang, f"상관분석 ({'Spearman' if method == 'spearman' else 'Pearson'})", f"Correlation ({method.title()})"),
                               pd.DataFrame(rows, columns=[tr(lang, "변수 1", "Variable 1"), tr(lang, "변수 2", "Variable 2"), "n", L(lang, "r"), L(lang, "p"), L(lang, "p_adj")]))
        figures["corr"] = fig_out("stats_corr", tr(lang, "상관 행렬", "Correlation matrix"), fig_corr(R, P, vars_, alpha, lang))

    # PCA
    if opts.get("pca", True) and len(vars_) >= 2:
        sub = df[vars_ + ([group] if group else [])].dropna(subset=vars_)
        if len(sub) >= 3:
            X = sub[vars_].values.astype(float)
            sd = X.std(axis=0, ddof=1)
            keep = sd > 0
            if keep.sum() >= 2:
                names = [v for v, kp in zip(vars_, keep) if kp]
                Z = (X[:, keep] - X[:, keep].mean(0)) / sd[keep]
                U, S, Vt = np.linalg.svd(Z, full_matrices=False)
                eig = S ** 2 / (len(Z) - 1)
                pct = eig / eig.sum() * 100
                scores = U * S
                load = Vt.T * np.sqrt(eig)
                # sign convention: largest loading of each PC positive
                for c in range(load.shape[1]):
                    if load[np.argmax(np.abs(load[:, c])), c] < 0:
                        load[:, c] *= -1
                        scores[:, c] *= -1
                tables["pca_eigen"] = table(tr(lang, "PCA 고윳값", "PCA eigenvalues"),
                                            pd.DataFrame({L(lang, "component"): [f"PC{i + 1}" for i in range(len(eig))], L(lang, "eigen"): eig,
                                                          L(lang, "var_pct"): pct, L(lang, "cum_pct"): np.cumsum(pct)}),
                                            tr(lang, f"표준화한 {len(names)}개 변수, 결측 없는 시료 {len(Z)}점. 고윳값 > 1(Kaiser 기준)인 주성분을 주로 해석합니다.",
                                               f"{len(names)} standardised variables, {len(Z)} complete samples. Components with eigenvalue > 1 (Kaiser) are usually interpreted."))
                tables["pca_load"] = table(tr(lang, "PCA 적재량 (변수–주성분 상관)", "PCA loadings (variable–component correlations)"),
                                           pd.DataFrame(load, columns=[f"PC{i + 1}" for i in range(load.shape[1])]).assign(**{L(lang, "variable"): [pretty_var(n) for n in names]})
                                           [[L(lang, "variable")] + [f"PC{i + 1}" for i in range(load.shape[1])]])
                sc = pd.DataFrame(scores[:, :min(4, scores.shape[1])], columns=[f"PC{i + 1}" for i in range(min(4, scores.shape[1]))])
                if group:
                    sc.insert(0, L(lang, "group"), sub[group].values)
                tables["pca_scores"] = table(tr(lang, "PCA 점수", "PCA scores"), sc)
                figures["pca"] = fig_out("stats_pca", tr(lang, "PCA 바이플롯과 스크리 그림", "PCA biplot and scree plot"),
                                         fig_pca(scores, load, pct, names, sub[group].values if group else None, lang))
        else:
            notes.append(tr(lang, "PCA: 모든 변수가 있는 시료가 3개 미만입니다.", "PCA: fewer than 3 samples have all variables."))

    # figures
    xy = [v for v in (opts.get("xy") or vars_[:2]) if v in vars_]
    if len(xy) == 2:
        figures["xy"] = fig_out("stats_xy", f"{pretty_var(xy[0])} – {pretty_var(xy[1])}", fig_xy(df, xy[0], xy[1], group, bool(opts.get("ellipse")), lang))
    figures["box"] = fig_out("stats_box", tr(lang, "상자그림과 개별 시료", "Box plots with samples"), fig_box(df, vars_, group, lang))
    return {"tables": tables, "figures": figures, "notes": notes}
