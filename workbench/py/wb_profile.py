"""Data profiling for the statistics tab: sample type, condition columns (roles) and recommended analyses.

profile(records, opts) with opts:
    sample_type   None (detect) or one of SAMPLE_TYPES
    sheet         sheet name (helps detection)
    lang          "ko" | "en"
Returns {columns, sample_type, detected_type, type_counts, sample_types, roles, mapping, vars, qc_col,
         filters, preset, recommendations}.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats

from wb_common import iso_info, numeric, pretty_var, set_lang, to_frame, tr

SAMPLE_TYPES = {
    "human": ("인골·치아", "Human bone and teeth"),
    "animal": ("동물뼈·치아", "Animal bone and teeth"),
    "plant": ("식물(곡물·종자·잎)", "Plants (grain, seeds, leaves)"),
    "water": ("물(강수·하천·지하수)", "Water (precipitation, river, groundwater)"),
    "organic": ("유기물(토양·퇴적물·잔존물)", "Organic matter (soil, sediment, residue)"),
    "other": ("기타", "Other"),
}
TYPE_WORDS = {  # order matters: the first match wins ("유기물" before "물", "동물" before "물")
    "human": r"인골|사람|인간|human|homo|individual|burial|피장자",
    "organic": r"토양|soil|퇴적|sediment|유기물|organic|잔존물|residue|토기|pottery|탄화물|charcoal",
    "animal": r"동물|animal|fauna|짐승|가축|돼지|사슴|멧돼지|고라니|노루|cattle|pig|deer|dog|horse|sheep|goat|fish|어류|조류|^소$|^말$|^개$",
    "plant": r"식물|plant|곡물|grain|종자|seed|쌀|벼|기장|콩|팥|밀|보리|도토리|rice|millet|wheat|barley|bean|acorn|leaf|잎|^조$",
    "water": r"물|water|강수|precip|하천|river|지하수|groundwater|샘|spring|호수|lake|빗물",
}
# role key -> (ko, en, kind, name pattern). kind: cat (categories), num (number), any.
ROLES = {
    "site": ("유적", "Site", "cat", r"유적|^site|site.?name|출토지|유적명|sitename"),
    "region": ("지역", "Region", "cat", r"지역|region|area|province|권역|지방"),
    "date": ("절대연대", "Absolute date", "num", r"연대|14c|^bp$|_bp|bp_|cal.?bp|radiocarbon|ams|date|calbc|cal.?ad|^ad$|^bc$"),
    "period": ("시대", "Period", "cat", r"시대|시기|period|phase|epoch|age.?period"),
    "culture": ("문화", "Culture", "cat", r"문화|culture|tradition|문화권|토기양식"),
    "sex": ("성별", "Sex", "cat", r"성별|^성$|^sex|gender"),
    "age": ("연령", "Age", "any", r"연령|나이|^age$|age.?class|age.?group|연령대|사망연령|^age_|age\(|age \("),
    "health": ("기타(질병·병리)", "Other (pathology, health)", "cat", r"질병|병리|병변|patholog|disease|lesion|health|cribra|porotic|hypoplasia|법랑질형성|스트레스|외상|trauma|status_health"),
    "species": ("종", "Species", "cat", r"^종$|종명|species|taxon|taxa|동물종|축종|분류군|^종\(|작물"),
    "subspecies": ("세부·아종", "Subspecies, breed or detail", "cat", r"아종|세부|subspecies|variety|품종|breed|^속$|세분"),
    "status": ("가축·야생", "Domestic or wild", "cat", r"가축|야생|domestic|wild|사육|관리"),
    "element": ("부위·조직", "Element or tissue", "cat", r"부위|element|part|bone|tissue|조직|분석부위|skeletal"),
    "charred": ("탄화 여부", "Charred", "cat", r"탄화|charr|carboni|burn"),
    "pathway": ("광합성 경로(C3/C4)", "Photosynthetic pathway (C3/C4)", "cat", r"c3.?c4|광합성|pathway|^c3$|^c4$|경로"),
    "water_type": ("수원", "Water source", "cat", r"수원|water.?type|water.?source|채수원|수체|source.?type"),
    "season": ("채수 시기(월·계절)", "Sampling month or season", "any", r"계절|season|month|^월$|채수.?시기|채수일|sampling"),
    "altitude": ("고도(m)", "Altitude (m)", "num", r"고도|altitude|elev|해발"),
    "material": ("시료 종류", "Material", "cat", r"시료유형|시료.?종류|material|sample.?type|재질|^유형$|^type$|시료구분"),
    "layer": ("층위·맥락", "Layer or context", "cat", r"층위|layer|context|^층|^unit$|구덩이|유구"),
    "depth": ("깊이(cm)", "Depth (cm)", "num", r"깊이|depth"),
    "group1": ("집단 1", "Group 1", "cat", r"집단|group|구분|category|class"),
    "group2": ("집단 2", "Group 2", "cat", r"집단2|group2|구분2|subgroup|하위"),
}
ROLE_LABEL_OVERRIDE = {("plant", "species"): ("분류군(작물·종)", "Taxon (crop, species)"),
                       ("plant", "element"): ("부위(종자·과피·잎)", "Part (seed, hull, leaf)")}
ROLES_BY_TYPE = {
    "human": ["site", "region", "date", "period", "culture", "sex", "age", "health", "element"],
    "animal": ["species", "subspecies", "sex", "age", "status", "element", "site", "region", "period", "date"],
    "plant": ["species", "element", "charred", "pathway", "site", "region", "period", "date"],
    "water": ["water_type", "region", "season", "altitude", "site"],
    "organic": ["material", "site", "layer", "depth", "period", "date"],
    "other": ["group1", "group2", "site", "region", "period", "date"],
}
# Comparison factors in order of usual interest for each sample type
FACTOR_PRIORITY = {
    "human": ["period", "region", "site", "sex", "age", "culture", "health"],
    "animal": ["species", "subspecies", "status", "period", "site", "sex", "age", "region"],
    "plant": ["species", "pathway", "charred", "period", "site", "region"],
    "water": ["water_type", "season", "region", "site"],
    "organic": ["material", "layer", "site", "period"],
    "other": ["group1", "group2", "period", "region", "site"],
}
QC_PAT = r"^\s*c\s*[:/]\s*n|c/n|atomic.?c.?n|cn.?ratio|^cn$"
ID_PAT = r"^(시료)?id$|시료id|시료번호|sample.?id|lab.?(code|no|id)|^no\.?$|^번호$|개체번호|^id"


def _is_num(s: pd.Series) -> float:
    v = s.dropna()
    v = v[v.astype(str).str.strip() != ""]
    if not len(v):
        return 0.0
    return float(numeric(v).notna().mean())


def describe_columns(df: pd.DataFrame) -> List[dict]:
    out = []
    for c in df.columns:
        s = df[c]
        nonblank = s[s.astype(str).str.strip().replace({"nan": "", "None": ""}) != ""]
        frac = _is_num(s)
        kind = "num" if frac >= 0.8 else "cat"
        levels = list(pd.unique(nonblank.astype(str).str.strip()))
        info = iso_info(c)
        out.append({"name": c, "kind": kind, "n": int(len(nonblank)), "n_unique": len(levels),
                    "levels": levels[:60] if kind == "cat" or len(levels) <= 12 else [],
                    "isotope": bool(info), "material": (info or {}).get("material"),
                    "element": (info or {}).get("element")})
    return out


def detect_type(df: pd.DataFrame, cols: List[dict], sheet: str = "") -> (str, Dict[str, int]):
    """Guess the sample type from a material/type column, the species column, the sheet name and the variables."""
    counts = {k: 0 for k in TYPE_WORDS}
    mat = next((c["name"] for c in cols if c["kind"] == "cat" and re.search(ROLES["material"][3], c["name"], re.I)), None)
    if mat:
        for v in df[mat].astype(str).str.strip():
            for k, pat in TYPE_WORDS.items():
                if re.search(pat, v, re.I):
                    counts[k] += 1
                    break
    if sheet:
        for k, pat in TYPE_WORDS.items():
            if re.search(pat, sheet, re.I):
                counts[k] += max(1, len(df) // 2)
                break
    if not any(counts.values()):
        names = " ".join(c["name"] for c in cols)
        elements = {c["element"] for c in cols if c["isotope"]}
        if re.search(ROLES["sex"][3], names, re.I) and not re.search(ROLES["species"][3], names, re.I):
            counts["human"] += 1
        elif re.search(ROLES["species"][3], names, re.I):
            counts["animal"] += 1
        elif "H" in elements and "O" in elements:
            counts["water"] += 1
        elif re.search(ROLES["depth"][3] + "|" + ROLES["layer"][3], names, re.I):
            counts["organic"] += 1
    best = max(counts, key=counts.get)
    return (best if counts[best] > 0 else "other"), {k: v for k, v in counts.items() if v}


def role_label(stype: str, role: str, lang: str) -> str:
    ko, en = ROLE_LABEL_OVERRIDE.get((stype, role), ROLES[role][:2])
    return en if lang == "en" else ko


def map_roles(cols: List[dict], stype: str) -> Dict[str, Optional[str]]:
    used, mapping = set(), {}
    skip = {c["name"] for c in cols if c["isotope"] or re.search(QC_PAT, c["name"], re.I) or re.search(ID_PAT, c["name"], re.I)}
    roles = ROLES_BY_TYPE[stype]
    # dates first so "연대" is not taken by age; age before period so "age class" is not a period
    order = sorted(roles, key=lambda r: {"date": 0, "age": 1}.get(r, 2))
    for r in order:
        kind, pat = ROLES[r][2], ROLES[r][3]
        hit = None
        for c in cols:
            if c["name"] in used or c["name"] in skip:
                continue
            if not re.search(pat, c["name"], re.I):
                continue
            if kind == "num" and c["kind"] != "num":
                continue
            if kind == "cat" and c["kind"] == "num" and c["n_unique"] > 12:
                continue
            hit = c["name"]
            break
        mapping[r] = hit
        if hit:
            used.add(hit)
    return mapping


TWOWAY_PAIRS = {
    "human": [("period", "sex"), ("period", "region"), ("site", "sex"), ("region", "sex"), ("period", "age"), ("period", "site")],
    "animal": [("species", "period"), ("species", "site"), ("species", "region"), ("status", "period"), ("species", "sex")],
    "plant": [("species", "period"), ("species", "site"), ("species", "charred"), ("pathway", "period")],
    "water": [("water_type", "season"), ("region", "season"), ("water_type", "region")],
    "organic": [("layer", "material"), ("site", "layer"), ("material", "site")],
    "other": [("group1", "group2"), ("group1", "period"), ("group1", "site")],
}
CHI_PAIRS = [("sex", "health"), ("age", "health"), ("period", "health"), ("culture", "health"), ("species", "element"),
             ("species", "sex"), ("species", "age"), ("period", "sex"), ("layer", "material")]


def _crossed(df, a, b, min_cell=2) -> bool:
    """True when the two factors are crossed (not nested), with most cells holding at least `min_cell` samples."""
    s = df[[a, b]].astype(str).apply(lambda c: c.str.strip())
    s = s[~s.isin(["", "nan", "None"]).any(axis=1)]
    if s.empty or s[a].nunique() < 2 or s[b].nunique() < 2:
        return False
    if (s.groupby(a)[b].nunique() < 2).any() or (s.groupby(b)[a].nunique() < 2).any():
        return False
    cells = s.groupby([a, b]).size()
    full = s[a].nunique() * s[b].nunique()
    return (cells >= min_cell).sum() / full >= 0.75


def _group_sizes(df, col):
    s = df[col].astype(str).str.strip()
    s = s[~s.isin(["", "nan", "None"])]
    return s.value_counts()


def profile(records: List[dict], opts: dict) -> dict:
    lang = opts.get("lang", "ko")
    set_lang(lang)
    T = lambda ko, en: tr(lang, ko, en)  # noqa: E731
    df = to_frame(records)
    if df.empty:
        raise ValueError(T("자료가 비어 있습니다.", "The data are empty."))
    cols = describe_columns(df)
    byname = {c["name"]: c for c in cols}
    detected, type_counts = detect_type(df, cols, opts.get("sheet", ""))
    stype = opts.get("sample_type") or detected
    if stype not in SAMPLE_TYPES:
        stype = "other"
    mapping = map_roles(cols, stype)
    iso_cols = [c["name"] for c in cols if c["isotope"] and c["kind"] == "num"]
    qc_col = next((c["name"] for c in cols if c["kind"] == "num" and re.search(QC_PAT, c["name"], re.I)), None)
    id_col = next((c["name"] for c in cols if re.search(ID_PAT, c["name"], re.I)), None)
    vars_ = iso_cols or [c["name"] for c in cols if c["kind"] == "num" and c["name"] not in mapping.values()][:4]
    recs: List[dict] = []

    def rec(level, title, why, key=None):
        recs.append({"level": level, "title": title, "why": why, "key": key})

    # ------------------------------------------------------------------ sample type and filter
    filters = []
    mat_col = next((c["name"] for c in cols if c["kind"] == "cat" and re.search(ROLES["material"][3], c["name"], re.I)), None)
    if mat_col and stype in TYPE_WORDS:
        sizes = _group_sizes(df, mat_col)
        match = [v for v in sizes.index if re.search(TYPE_WORDS[stype], v, re.I)]
        if match and len(match) < len(sizes):
            filters.append({"col": mat_col, "values": match})
            other = ", ".join(f"{v} {sizes[v]}" for v in sizes.index if v not in match)
            rec("rec", T(f"'{mat_col}' 열로 {SAMPLE_TYPES[stype][0]}만 골라 분석", f"Analyse only {SAMPLE_TYPES[stype][1].lower()} using '{mat_col}'"),
                T(f"시료 성격이 섞여 있습니다(그 밖에: {other}). 인골·동물·식물은 동위원소 의미가 달라 따로 분석해야 합니다. 행 필터에 넣어 두었습니다.",
                  f"Sample types are mixed (others: {other}). Humans, animals and plants must be analysed separately; a row filter was added."), "filter")
    if len(type_counts) > 1 and not filters:
        rec("warn", T("시료 성격이 섞여 있을 수 있습니다", "Sample types may be mixed"),
            T("시료 종류를 나타내는 열로 행 필터를 걸어 한 종류씩 분석하세요.", "Filter rows by the material column and analyse one type at a time."))

    sub = df
    for f in filters:
        sub = sub[sub[f["col"]].astype(str).str.strip().isin(f["values"])]
    n = len(sub)

    # ------------------------------------------------------------------ quality control
    qc = None
    if qc_col and stype in ("human", "animal"):
        cn = numeric(sub[qc_col])
        bad = int(((cn < 2.9) | (cn > 3.6)).sum())
        qc = {"col": qc_col, "min": 2.9, "max": 3.6}
        rec("rec", T("콜라겐 품질 기준 C:N 2.9–3.6 적용", "Apply the collagen quality criterion C:N 2.9–3.6"),
            T(f"'{qc_col}' 열이 있습니다. 기준을 벗어난 {bad}점은 오염·속성변질 가능성이 있어 제외합니다(DeNiro 1985).",
              f"'{qc_col}' is present; {bad} samples outside the range may be contaminated or diagenetically altered and are excluded (DeNiro 1985)."), "qc")
    elif stype in ("human", "animal") and any(byname[v]["element"] in ("C", "N") and byname[v]["material"] != "carbonate" for v in vars_):
        rec("warn", T("C:N 열이 없습니다", "No C:N column"),
            T("콜라겐 자료는 C:N(원자비)로 품질을 확인한 뒤 보고하는 것이 원칙입니다.", "Collagen data should be screened by atomic C:N before reporting."))

    # ------------------------------------------------------------------ group comparisons
    factors = []
    small_note = []
    for r in FACTOR_PRIORITY[stype]:
        col = mapping.get(r)
        if not col or byname[col]["kind"] == "num" and byname[col]["n_unique"] > 12:
            continue
        sizes = _group_sizes(sub, col)
        ok = sizes[sizes >= 3]
        if len(ok) >= 2:
            factors.append(r)
            if (sizes < 3).any():
                small_note.append(f"{role_label(stype, r, lang)}: " + ", ".join(f"{k}({v})" for k, v in sizes[sizes < 3].items()))
    factors = factors[:3]
    v0 = vars_[0] if vars_ else None
    for r in factors:
        col = mapping[r]
        sizes = _group_sizes(sub, col)
        sizes = sizes[sizes >= 3]
        k = len(sizes)
        normal = True
        if v0:
            for lv in sizes.index:
                x = numeric(sub.loc[sub[col].astype(str).str.strip() == lv, v0]).dropna().values
                if 3 <= len(x) < 30 and np.ptp(x) > 0 and stats.shapiro(x)[1] < 0.05:
                    normal = False
        minn = int(sizes.min())
        if k == 2:
            test = ("Welch t" if normal and minn >= 5 else "Mann–Whitney U")
        else:
            test = ("Welch ANOVA + Games–Howell" if normal and minn >= 5 else "Kruskal–Wallis + Dunn (Holm)")
        why = T(f"{k}개 집단(가장 작은 집단 n = {minn}). ", f"{k} groups (smallest n = {minn}). ")
        if not normal:
            why += T("정규성이 맞지 않는 집단이 있어 비모수 검정을 권장합니다.", "Some groups are not normal, so a non-parametric test is recommended.")
        elif minn < 5:
            why += T("표본이 작아 비모수 검정을 권장합니다.", "Groups are small, so a non-parametric test is recommended.")
        else:
            why += T("정규성이 대체로 맞아 등분산을 가정하지 않는 Welch 검정을 권장합니다.", "Data look normal; Welch's test (no equal-variance assumption) is recommended.")
        rec("rec", T(f"{role_label(stype, r, lang)}별 비교: {test}", f"Compare by {role_label(stype, r, lang).lower()}: {test}"), why, "compare")
    if small_note:
        rec("info", T("시료 3점 미만 집단은 검정에서 빠집니다", "Groups with fewer than 3 samples are left out of tests"), "; ".join(small_note))

    # two-way ANOVA: a crossed (not nested) pair with enough samples per cell
    twoway = None
    valid = {r for r in FACTOR_PRIORITY[stype] if mapping.get(r) and byname[mapping[r]]["kind"] == "cat" and 2 <= byname[mapping[r]]["n_unique"] <= 12}
    for a, b in TWOWAY_PAIRS[stype]:
        if a in valid and b in valid and _crossed(sub, mapping[a], mapping[b]):
            twoway = [a, b]
            rec("rec", T(f"이원분산분석: {role_label(stype, a, lang)} × {role_label(stype, b, lang)}",
                         f"Two-way ANOVA: {role_label(stype, a, lang)} × {role_label(stype, b, lang)}"),
                T(f"두 조건의 효과와 상호작용(예: {role_label(stype, a, lang)}에 따라 {role_label(stype, b, lang)} 차이가 달라지는지)을 함께 봅니다. 칸마다 시료 수가 달라 Type II 제곱합을 씁니다.",
                  f"Tests both conditions and their interaction (whether the {role_label(stype, b, lang).lower()} difference changes with {role_label(stype, a, lang).lower()}), with Type II sums of squares for unequal cells."), "twoway")
            break

    # chi-square between categorical conditions (skip pairs where one fixes the other)
    chi = None
    cat_roles = [r for r in ROLES_BY_TYPE[stype] if mapping.get(r) and byname[mapping[r]]["kind"] == "cat" and 2 <= byname[mapping[r]]["n_unique"] <= 12]
    for a, b in CHI_PAIRS:
        if a in cat_roles and b in cat_roles and _crossed(sub, mapping[a], mapping[b], min_cell=1):
            chi = [a, b]
            rec("rec", T(f"교차표 검정: {role_label(stype, a, lang)} × {role_label(stype, b, lang)}",
                         f"Cross-tabulation: {role_label(stype, a, lang)} × {role_label(stype, b, lang)}"),
                T(f"두 범주형 조건의 연관(예: {role_label(stype, a, lang)}에 따른 {role_label(stype, b, lang)} 빈도)을 카이제곱·Fisher 정확검정과 Cramér's V로 봅니다.",
                  f"Association of two categorical conditions ({role_label(stype, b, lang).lower()} by {role_label(stype, a, lang).lower()}) with chi-square or Fisher's exact test and Cramér's V."), "chi")
            break

    # continuous covariate
    regress = None
    for r in ("date", "age", "depth", "altitude"):
        col = mapping.get(r)
        if col and byname[col]["kind"] == "num" and numeric(sub[col]).notna().sum() >= 8:
            regress = r
            rec("rec", T(f"{role_label(stype, r, lang)}에 따른 변화: 회귀·Spearman", f"Change with {role_label(stype, r, lang).lower()}: regression and Spearman"),
                T(f"'{col}'이(가) 숫자입니다. 동위원소 값이 {role_label(stype, r, lang)}에 따라 변하는지 기울기와 순위상관으로 확인합니다.",
                  f"'{col}' is numeric; checks whether isotope values change with it (slope and rank correlation)."), "regress")
            break

    # derived variables
    offset = None
    carbC = [v for v in vars_ if byname[v]["element"] == "C" and byname[v]["material"] == "carbonate"]
    collC = [v for v in vars_ if byname[v]["element"] == "C" and byname[v]["material"] in ("collagen", None)]
    if carbC and collC:
        offset = [carbC[0], collC[0]]
        rec("rec", T("Δ¹³C(탄산염 − 콜라겐) 간격 계산", "Compute Δ¹³C (carbonate − collagen)"),
            T("탄산염은 전체 식단, 콜라겐은 단백질을 주로 반영하므로 두 값의 간격으로 단백질과 에너지원의 차이(예: C₄ 탄수화물, 해양 단백질)를 볼 수 있습니다(Kellner & Schoeninger 2007).",
              "Carbonate reflects the whole diet and collagen mainly protein, so their spacing separates protein and energy sources (Kellner & Schoeninger 2007)."), "offset")
    lmwl = None
    o_ = [v for v in vars_ if byname[v]["element"] == "O"]
    h_ = [v for v in vars_ if byname[v]["element"] == "H"]
    if stype == "water" and o_ and h_:
        lmwl = [o_[0], h_[0]]
        rec("rec", T("지역 천수선(LMWL)과 d-excess", "Local meteoric water line (LMWL) and d-excess"),
            T("δ²H–δ¹⁸O 회귀를 전 지구 천수선(δ²H = 8·δ¹⁸O + 10)과 비교하고, 증발 영향을 d-excess로 봅니다.",
              "Compares the δ²H–δ¹⁸O regression with the global meteoric water line (δ²H = 8·δ¹⁸O + 10) and checks evaporation with d-excess."), "lmwl")
    c3c4 = None
    if stype == "plant" and collC + carbC:
        c3c4 = (collC + carbC)[0]
        rec("rec", T("C₃·C₄ 식물 구분", "Classify C₃ and C₄ plants"),
            T("δ¹³C로 C₃(< −20‰)와 C₄(> −16‰)를 나눕니다. 탄화 시료는 탄화에 따른 변화(δ¹³C 약 +0.1‰, δ¹⁵N 약 +0.3‰)를 감안하세요(Nitsch et al. 2015).",
              "Separates C₃ (< −20‰) and C₄ (> −16‰) by δ¹³C. For charred samples allow for charring offsets (δ¹³C ≈ +0.1‰, δ¹⁵N ≈ +0.3‰; Nitsch et al. 2015)."), "c3c4")

    # bivariate / multivariate
    niche = False
    cn_pair = [v for v in vars_ if byname[v]["element"] == "C" and byname[v]["material"] != "carbonate"][:1] + \
              [v for v in vars_ if byname[v]["element"] == "N"][:1]
    xy = cn_pair if len(cn_pair) == 2 else vars_[:2]
    if len(xy) == 2 and factors and stype in ("human", "animal"):
        niche = True
        rec("rec", T("동위원소 니치 면적(SEAc)과 중첩", "Isotopic niche area (SEAc) and overlap"),
            T(f"{pretty_var(xy[0])}–{pretty_var(xy[1])} 평면에서 집단별 표준타원 면적(SEAc, 소표본 보정)과 볼록껍질 면적(TA), 집단 사이 중첩을 계산합니다(Jackson et al. 2011).",
              f"Standard ellipse areas (SEAc, small-sample corrected), convex hull areas (TA) and overlaps between groups in the {pretty_var(xy[0])}–{pretty_var(xy[1])} plane (Jackson et al. 2011)."), "niche")
    corr = len(vars_) >= 2
    if corr:
        rec("rec", T("동위원소 사이 상관", "Correlation between isotopes"),
            T("상관계수를 Holm 보정 p와 함께 냅니다. 정규성이 의심되면 Spearman을 고르세요.", "Correlations with Holm-adjusted p; choose Spearman if normality is doubtful."), "corr")
    pca = len(vars_) >= 3
    if pca:
        rec("rec", T("주성분분석(PCA)", "Principal component analysis (PCA)"),
            T(f"변수가 {len(vars_)}개라 여러 동위원소를 한 평면에 요약하는 PCA가 유용합니다.", f"With {len(vars_)} variables, PCA summarises them in one plane."), "pca")
    elif len(vars_) == 2:
        rec("info", T("PCA는 생략을 권장", "PCA not recommended"),
            T("변수가 2개뿐이면 산점도가 PCA와 같은 정보를 더 직접적으로 보여 줍니다.", "With only two variables the scatter plot shows the same information more directly."))
    if n < 10:
        rec("warn", T("시료 수가 적습니다", "Few samples"), T(f"n = {n}. 기술통계와 개별 값 그림 위주로 보고하세요.", f"n = {n}. Report descriptive statistics and individual values."))
    names = " ".join(df.columns)
    if re.search(r"위도|경도|lat|lon|gps|좌표", names, re.I):
        rec("info", T("좌표가 있습니다 → 아이소스케이프 탭", "Coordinates found → Isoscape tab"),
            T("같은 파일을 아이소스케이프 탭에 넣으면 지도와 공간 보간을 할 수 있습니다.", "Load the same file in the Isoscape tab to map and interpolate it."))

    color_by = factors[0] if factors else None
    preset = {"vars": vars_, "factors": factors, "twoway": twoway, "chi": chi, "regress": regress, "corr": corr,
              "corr_method": "pearson", "pca": pca, "niche": niche, "xy": xy, "color_by": color_by, "ellipse": True,
              "outliers": True, "qc": qc, "offset": offset, "lmwl": lmwl, "c3c4": c3c4, "desc": True, "compare": bool(factors)}
    return {"columns": cols, "sample_type": stype, "detected_type": detected, "type_counts": type_counts,
            "sample_types": [{"key": k, "label": v[1 if lang == "en" else 0]} for k, v in SAMPLE_TYPES.items()],
            "roles": [{"key": r, "label": role_label(stype, r, lang), "kind": ROLES[r][2]} for r in ROLES_BY_TYPE[stype]],
            "mapping": mapping, "vars": vars_, "qc_col": qc_col, "id_col": id_col, "filters": filters,
            "preset": preset, "recommendations": recs, "n": int(len(df)), "n_after_filter": int(n)}
