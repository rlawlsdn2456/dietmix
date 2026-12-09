"""Plain-language summaries of workbench results: a methods paragraph and a list of findings (Korean or English).

The sentences are built from the result tables, so they always match what is shown on screen.
Wording avoids Korean particles that depend on the preceding word (은/는, 이/가) by using "항목: 내용" forms.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

VERSION_LINE = {"ko": "모든 계산은 웹 브라우저 안에서 Python(NumPy, SciPy, pandas; Pyodide)으로 수행하였다(고고 자연과학 워크벤치).",
                "en": "All computations were run in the web browser with Python (NumPy, SciPy, pandas; Pyodide) in the Archaeo-Science Workbench."}


def T(lang, ko, en):
    return en if lang == "en" else ko


def fp(p) -> str:
    if p is None or (isinstance(p, float) and not math.isfinite(p)):
        return "p = –"
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def f2(x, d=2) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    return f"{x:.{d}f}"


def _rows(tables, key):
    t = tables.get(key)
    return t["rows"] if t else []


# ----------------------------------------------------------------------------- statistics
def stats_summary(tables: Dict, ctx: Dict, lang: str) -> Dict:
    a = ctx.get("alpha", 0.05)
    M: List[str] = []
    F: List[str] = []
    # ---------------- methods
    M.append(T(lang, f"분석 자료는 {ctx.get('stype_label', '')} {ctx.get('n', 0)}점이다.", f"The data comprise {ctx.get('n', 0)} samples ({ctx.get('stype_label', '')})."))
    if ctx.get("filters"):
        M.append(T(lang, f"행 필터: {'; '.join(ctx['filters'])}.", f"Row filters: {'; '.join(ctx['filters'])}."))
    if ctx.get("qc"):
        lo, hi, bad = ctx["qc"]
        M.append(T(lang, f"콜라겐 품질은 원자 C:N {lo}–{hi} 기준(DeNiro 1985)으로 확인하여 기준 밖 {bad}점을 제외하였다.",
                   f"Collagen quality was screened with atomic C:N {lo}–{hi} (DeNiro 1985); {bad} samples outside the range were excluded."))
    M.append(T(lang, "변수마다 기술통계를 구하고 Shapiro–Wilk 검정으로 정규성을 확인하였다.", "Descriptive statistics were computed and normality was checked with the Shapiro–Wilk test."))
    if ctx.get("factors"):
        M.append(T(lang, f"집단 비교({', '.join(ctx['factors'])})는 Levene 등분산 검정 후 정규성·등분산 여부에 따라 Student 또는 Welch t 검정이나 Mann–Whitney U 검정(2집단), "
                         "일원분산분석·Welch 분산분석이나 Kruskal–Wallis 검정(3집단 이상)을 적용하였고, 효과크기로 Hedges g, 순위이연 r, η², ε²를 보고하였다. "
                         "사후검정은 Games–Howell 검정과 Holm 보정 Dunn 검정을 사용하였다.",
                   f"Groups ({', '.join(ctx['factors'])}) were compared after Levene's test, using Student's or Welch's t test or the Mann–Whitney U test for two groups "
                   "and one-way ANOVA, Welch's ANOVA or the Kruskal–Wallis test for three or more, with Hedges' g, rank-biserial r, η² and ε² as effect sizes. "
                   "Post hoc comparisons used the Games–Howell test and Dunn's test with Holm correction."))
    if ctx.get("twoway"):
        M.append(T(lang, f"{ctx['twoway'][0]}·{ctx['twoway'][1]}의 주효과와 상호작용은 이원분산분석(Type II 제곱합)으로 검토하였다.",
                   f"Main effects and the interaction of {ctx['twoway'][0]} and {ctx['twoway'][1]} were tested by two-way ANOVA (Type II sums of squares)."))
    if ctx.get("chi"):
        M.append(T(lang, f"{ctx['chi'][0]}·{ctx['chi'][1]}의 연관은 카이제곱 검정(2×2는 Fisher 정확검정 병행)과 Cramér's V로 평가하였다.",
                   f"The association of {ctx['chi'][0]} and {ctx['chi'][1]} was assessed by the chi-square test (Fisher's exact test for 2×2 tables) and Cramér's V."))
    if ctx.get("regress"):
        M.append(T(lang, f"{ctx['regress']}에 따른 변화는 단순선형회귀와 Spearman 순위상관으로 검토하였다(Holm 보정).",
                   f"Change with {ctx['regress']} was examined by linear regression and Spearman rank correlation (Holm-adjusted)."))
    if "corr" in tables:
        M.append(T(lang, f"변수 사이 상관은 {ctx.get('corr_method', 'Pearson')} 상관계수와 Holm 보정 p값으로 평가하였다.",
                   f"Correlations were assessed with {ctx.get('corr_method', 'Pearson')} coefficients and Holm-adjusted p values."))
    if "pca_eigen" in tables:
        M.append(T(lang, "표준화한 변수로 주성분분석(PCA)을 실시하였다.", "Principal component analysis was run on standardised variables."))
    if "niche" in tables:
        M.append(T(lang, "동위원소 니치는 소표본 보정 표준타원 면적(SEAc)과 볼록껍질 면적(TA)으로 계산하고 SEAc 중첩을 구하였다(Jackson et al. 2011).",
                   "Isotopic niches were described by small-sample corrected standard ellipse areas (SEAc), convex hull areas (TA) and SEAc overlap (Jackson et al. 2011)."))
    if "lmwl" in tables:
        M.append(T(lang, "δ²H–δ¹⁸O 회귀로 지역 천수선을 구하고 d-excess(δ²H − 8·δ¹⁸O)를 계산하였다.", "A local meteoric water line was fitted by δ²H–δ¹⁸O regression and d-excess (δ²H − 8·δ¹⁸O) was computed."))
    if "outliers" in tables:
        M.append(T(lang, "이상치는 Tukey 울타리(1.5·IQR)로 표시하였으나 자동으로 제외하지 않았다.", "Outliers were flagged with Tukey fences (1.5 × IQR) but not removed."))
    M.append(T(lang, f"유의수준은 α = {a}로 하였다.", f"The significance level was α = {a}."))
    M.append(VERSION_LINE["en" if lang == "en" else "ko"])

    # ---------------- findings
    if ctx.get("qc") and ctx["qc"][2]:
        F.append(T(lang, f"품질 기준: C:N 기준 밖 {ctx['qc'][2]}점 제외.", f"Quality: {ctx['qc'][2]} samples outside the C:N range were excluded."))
    gh = _rows(tables, "posthoc_gh")
    dn = _rows(tables, "posthoc_dunn")
    for r in _rows(tables, "tests"):
        if r[-1] != "✓":
            continue
        factor, var, test, stat, df, p, _sig, ename, evalue = r[:9]
        sig = p is not None and p < a
        eff = f", {ename} = {f2(evalue)}" if ename and evalue is not None else ""
        dfs = f", df = {df if isinstance(df, str) else f2(df, 1) if isinstance(df, float) and not float(df).is_integer() else int(df)}" if df not in (None, "") else ""
        s = T(lang, f"{var} — {factor}별 차이: {'유의함' if sig else '유의하지 않음'} ({test}, 통계량 = {f2(stat)}{dfs}, {fp(p)}{eff}).",
              f"{var} — difference by {factor}: {'significant' if sig else 'not significant'} ({test}, statistic = {f2(stat)}{dfs}, {fp(p)}{eff}).")
        if sig:
            nonpar = any(k in test for k in ("Kruskal", "Mann"))
            pool = dn if nonpar else gh
            pairs = [x[2] for x in pool if x[0] == factor and x[1] == var and x[6] is not None and x[6] < a]  # Dunn: Holm p; G–H: p
            if pairs:
                s += T(lang, f" 사후검정에서 유의한 쌍({'Dunn–Holm' if nonpar else 'Games–Howell'}): {', '.join(pairs[:8])}{' 등' if len(pairs) > 8 else ''}.",
                       f" Significant pairs ({'Dunn–Holm' if nonpar else 'Games–Howell'}): {', '.join(pairs[:8])}{' and more' if len(pairs) > 8 else ''}.")
        F.append(s)
    tw = _rows(tables, "twoway")
    if tw:
        byvar: Dict[str, list] = {}
        for r in tw:
            byvar.setdefault(r[0], []).append(r)
        for var, rs in byvar.items():
            err = rs[-1]  # error row
            parts = []
            for r in rs[:-1]:
                if r[5] is None:
                    continue
                parts.append(f"{r[1]} F({r[3]}, {err[3]}) = {f2(r[4])}, {fp(r[5])}{' *' if r[5] < a else ''}")
            F.append(T(lang, f"{var} — 이원분산분석: " + "; ".join(parts) + " (* 유의).", f"{var} — two-way ANOVA: " + "; ".join(parts) + " (* significant)."))
    ch = _rows(tables, "chi_res")
    if ch and ctx.get("chi"):
        chi2, dfv, p, fisher, v, n = ch[0]
        F.append(T(lang, f"{ctx['chi'][0]} × {ctx['chi'][1]} 연관: {'유의함' if p < a else '유의하지 않음'} (χ²({dfv}) = {f2(chi2)}, {fp(p)}"
                         f"{', Fisher ' + fp(fisher) if fisher is not None else ''}, Cramér's V = {f2(v)}, n = {n}).",
                   f"{ctx['chi'][0]} × {ctx['chi'][1]}: {'significant' if p < a else 'no significant'} association (χ²({dfv}) = {f2(chi2)}, {fp(p)}"
                   f"{', Fisher ' + fp(fisher) if fisher is not None else ''}, Cramér's V = {f2(v)}, n = {n})."))
    for r in _rows(tables, "regress"):
        var, n, slope, se, icpt, r2, p, padj, rho, prho = r
        sig = padj is not None and padj < a
        trend = T(lang, "증가" if slope > 0 else "감소", "increase" if slope > 0 else "decrease")
        F.append(T(lang, f"{var} — {ctx.get('regress', '')}에 따른 변화: {('유의한 ' + trend) if sig else '유의한 변화 없음'} (기울기 = {slope:.3g}/단위, R² = {f2(r2)}, Holm {fp(padj)}; Spearman ρ = {f2(rho)}, n = {n}).",
                   f"{var} — change with {ctx.get('regress', '')}: {('significant ' + trend) if sig else 'no significant change'} (slope = {slope:.3g} per unit, R² = {f2(r2)}, Holm {fp(padj)}; Spearman ρ = {f2(rho)}, n = {n})."))
    sigc = [r for r in _rows(tables, "corr") if r[5] is not None and r[5] < a]
    if "corr" in tables:
        if sigc:
            F.append(T(lang, "유의한 상관: " + "; ".join(f"{r[0]} – {r[1]} r = {f2(r[3])} (Holm {fp(r[5])})" for r in sigc[:8]) + ".",
                       "Significant correlations: " + "; ".join(f"{r[0]} – {r[1]} r = {f2(r[3])} (Holm {fp(r[5])})" for r in sigc[:8]) + "."))
        else:
            F.append(T(lang, "변수 사이에 유의한 상관은 없었다.", "No significant correlations between variables."))
    pe = _rows(tables, "pca_eigen")
    if len(pe) >= 2:
        F.append(T(lang, f"PCA: PC1과 PC2가 전체 분산의 {f2(pe[0][2], 1)}%와 {f2(pe[1][2], 1)}%(누적 {f2(pe[1][3], 1)}%)를 설명.",
                   f"PCA: PC1 and PC2 explain {f2(pe[0][2], 1)}% and {f2(pe[1][2], 1)}% of the variance (cumulative {f2(pe[1][3], 1)}%)."))
    ni = _rows(tables, "niche")
    if ni:
        big = max(ni, key=lambda r: r[3] or 0)
        small = min(ni, key=lambda r: r[3] or 0)
        s = T(lang, f"동위원소 니치(SEAc): 가장 넓은 집단 {big[0]} {f2(big[3])}‰², 가장 좁은 집단 {small[0]} {f2(small[3])}‰².",
              f"Isotopic niche (SEAc): widest {big[0]} {f2(big[3])}‰², narrowest {small[0]} {f2(small[3])}‰².")
        ov = _rows(tables, "niche_overlap")
        if ov:
            top = max(ov, key=lambda r: min(r[3] or 0, r[4] or 0))
            s += T(lang, f" 가장 많이 겹치는 쌍: {top[0]}–{top[1]} ({f2(top[3], 0)}% / {f2(top[4], 0)}%).", f" Largest overlap: {top[0]}–{top[1]} ({f2(top[3], 0)}% / {f2(top[4], 0)}%).")
        F.append(s)
    lm = _rows(tables, "lmwl")
    if lm:
        n, slope, se, icpt, r2, dm, dsd = lm[0]
        F.append(T(lang, f"지역 천수선: δ²H = {f2(slope)}·δ¹⁸O {'+' if icpt >= 0 else '−'} {f2(abs(icpt), 1)} (R² = {f2(r2)}, n = {n}); d-excess 평균 {f2(dm, 1)}‰.",
                   f"Local meteoric water line: δ²H = {f2(slope)}·δ¹⁸O {'+' if icpt >= 0 else '−'} {f2(abs(icpt), 1)} (R² = {f2(r2)}, n = {n}); mean d-excess {f2(dm, 1)}‰."))
    out = _rows(tables, "outliers")
    if "outliers" in tables:
        F.append(T(lang, f"이상치 후보(1.5·IQR 밖): {len(out)}건 — 개별 검토 필요.", f"Outlier candidates (beyond 1.5 × IQR): {len(out)} — review individually.") if out
                 else T(lang, "1.5·IQR을 벗어난 이상치 후보 없음.", "No outlier candidates beyond 1.5 × IQR."))
    return {"methods": " ".join(M), "findings": F}


# ----------------------------------------------------------------------------- isoscape
def iso_summary(ctx: Dict, lang: str) -> Dict:
    a = 0.05
    vg = ctx.get("vg") or {}
    cv = ctx.get("cv") or {}
    M = [T(lang, f"{ctx['n']}개 지점의 {ctx['label']} 값을 {ctx['method_name']}으로 보간하였다.", f"{ctx['label']} at {ctx['n']} locations was interpolated by {ctx['method_name']}.")]
    if ctx.get("conversion"):
        M.append(T(lang, f"값은 다음 식으로 변환하였다: {ctx['conversion']}.", f"Values were converted: {ctx['conversion']}."))
    M.append(T(lang, "위경도(WGS84)는 자료 중심을 기준으로 한 등거리 투영(km)으로 바꿔 계산하였다.", "Latitude and longitude (WGS84) were projected to a local equidistant plane in km."))
    if ctx["method"] != "idw":
        M.append(T(lang, "경험 변이도에 구형·지수·가우스 모형을 Cressie 가중최소제곱으로 적합하고, 일개체제외 교차검증 RMSE가 가장 작은 모형을 골랐다"
                         + (" (보편 크리깅은 위경도 선형 추세의 잔차로 변이도를 구함)." if ctx["method"] == "uk" else "."),
                   "Spherical, exponential and Gaussian models were fitted to the empirical variogram by Cressie's weighted least squares and chosen by leave-one-out RMSE"
                   + (" (for universal kriging the variogram was computed on residuals from a linear trend in latitude and longitude)." if ctx["method"] == "uk" else ".")))
    else:
        M.append(T(lang, f"역거리 가중(거듭제곱 {ctx.get('idw_power', 2)})을 사용하였다.", f"Inverse distance weighting with power {ctx.get('idw_power', 2)} was used."))
    M.append(T(lang, f"공간 자기상관은 6-최근접 이웃 가중치의 Moran's I와 {ctx.get('perms', 0)}회 순열검정으로, 보간 성능은 일개체제외 교차검증(ME, MAE, RMSE, R², RMSSE)으로 평가하였다.",
               f"Spatial autocorrelation was tested with Moran's I (6 nearest neighbours, {ctx.get('perms', 0)} permutations) and accuracy by leave-one-out cross-validation (ME, MAE, RMSE, R², RMSSE)."))
    M.append(T(lang, f"예측 격자: {ctx.get('grid', '')}, 마스크: {ctx.get('mask', '')}.", f"Prediction grid: {ctx.get('grid', '')}; mask: {ctx.get('mask', '')}."))
    M.append(VERSION_LINE["en" if lang == "en" else "ko"])
    F = []
    pI = ctx.get("moran_p")
    F.append(T(lang, f"공간 자기상관: Moran's I = {f2(ctx.get('moran_i'), 3)}, 순열 {fp(pI)} — {'가까운 지점끼리 값이 비슷함(보간 근거 있음)' if pI is not None and pI < a else '유의하지 않음(보간 결과 해석에 주의)'}.",
               f"Spatial autocorrelation: Moran's I = {f2(ctx.get('moran_i'), 3)}, permutation {fp(pI)} — {'nearby values are similar (interpolation is supported)' if pI is not None and pI < a else 'not significant (interpret the surface with caution)'}."))
    if ctx.get("trend_p") is not None:
        F.append(T(lang, f"넓은 범위 추세(위경도 선형): R² = {f2(ctx.get('trend_r2'))}, {fp(ctx['trend_p'])}{' — 보편 크리깅 검토 권장' if ctx['trend_p'] < a and ctx['method'] != 'uk' else ''}.",
                   f"Broad trend (linear in latitude and longitude): R² = {f2(ctx.get('trend_r2'))}, {fp(ctx['trend_p'])}{' — consider universal kriging' if ctx['trend_p'] < a and ctx['method'] != 'uk' else ''}."))
    if vg and ctx["method"] != "idw":
        F.append(T(lang, f"변이도: {vg.get('model')} 모형, 너깃 {f2(vg.get('nugget'), 3)}, 문턱값 {f2(vg.get('nugget', 0) + vg.get('psill', 0) if 'psill' in vg else vg.get('sill'), 3)}, 실효 범위 {f2(vg.get('range'), 0)} km.",
                   f"Variogram: {vg.get('model')} model, nugget {f2(vg.get('nugget'), 3)}, sill {f2(vg.get('nugget', 0) + vg.get('psill', 0) if 'psill' in vg else vg.get('sill'), 3)}, practical range {f2(vg.get('range'), 0)} km."))
    F.append(T(lang, f"교차검증: RMSE = {f2(cv.get('rmse'), 3)}, R² = {f2(cv.get('r2'))}" + (f", RMSSE = {f2(cv.get('rmsse'))}" if cv.get("rmsse") is not None else "") + ".",
               f"Cross-validation: RMSE = {f2(cv.get('rmse'), 3)}, R² = {f2(cv.get('r2'))}" + (f", RMSSE = {f2(cv.get('rmsse'))}" if cv.get("rmsse") is not None else "") + "."))
    if ctx.get("best_alt"):
        F.append(T(lang, f"방법 비교: 교차검증 RMSE가 가장 작은 방법은 {ctx['best_alt']}.", f"Method comparison: the lowest cross-validated RMSE was {ctx['best_alt']}."))
    if ctx.get("range_km"):
        F.append(T(lang, f"예측값 범위: {f2(ctx['range_km'][0])} – {f2(ctx['range_km'][1])}.", f"Predicted range: {f2(ctx['range_km'][0])} – {f2(ctx['range_km'][1])}."))
    return {"methods": " ".join(M), "findings": F}
