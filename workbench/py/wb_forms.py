"""Data forms S00 and T01–T13 (isotope–spatial project forms: field specification, code lists, QC rules): read, check, convert.

    load(tables)            {file or sheet name: rows (list of lists)} -> {form code: DataFrame}
    validate(forms)         -> DataFrame of problems, one row per cell or rule (error / warning)
    to_chronoscape(forms)   -> {sheet name: rows} for a ChronoScape project (individuals, baselines, sequences,
                               monthly water isotopes, groundwater, settings)
    to_workbench(forms)     -> GIS site table, isoscape baseline table, SDM workbook (presences + settings)
    run(payload, lang)      the workbench call: all of the above as one result

Rules follow the form specification: the field names are fixed and English; blanks are missing values ("NA", "-" are not);
computed columns are recomputed and, when a file carries them, compared; bad values are flagged, never removed.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from wb_common import table, tr

# ----------------------------------------------------------------------------- code lists (appendix B)
CODES = {
    "period": ["원삼국 후기", "가야 전기", "가야 후기", "삼국 통일 이후", "미상"],
    "coord_source": ["GPS", "보고서도면", "유적중심", "지번", "추정"],
    "site_type": ["패총", "주거지", "고분", "생산유적", "저습지", "기타"],
    "side": ["L", "R", "?"],
    "sampling": ["enamel_seq", "dentine_seq", "enamel_bulk", "bone_collagen", "Sr_enamel"],
    "qc_flag": ["pass", "check", "fail"],
    "material": ["plant", "soil_leach", "snail", "water", "modern_tooth", "rodent", "rock"],
    "use_for": ["isoscape", "validation", "both"],
    "water_type": ["precip", "river", "stream", "spring", "ground", "tap"],
    "aggregation": ["single", "monthly", "annual_wmean", "annual_mean"],
    "isotope": ["Sr8786", "d18O", "d13C", "d15N", "d34S"],
    "yn": ["Y", "N"],
    "dataset": ["CHELSA-TraCE21k", "PaleoClim", "PMIP4", "WorldClim2.1", "CHELSA2.1"],
    "delta_type": ["additive", "ratio", "none"],
    "basis": ["HUMAN_OBSERVATION", "PRESERVED_SPECIMEN", "MACHINE_OBSERVATION", "ARCHAEOLOGICAL"],
    "license": ["CC0", "CC BY", "CC BY-NC", "기관 이용조건", "미상"],
    "resample": ["bilinear", "near", "average", "mode"],
    "layer_type": ["continuous", "categorical"],
    "algorithm": ["r.walk", "Tobler-terra", "r.cost"],
    "normalization": ["sum1", "minmax", "none"],
    "dentine_method": ["Beaumont M1", "Beaumont M2", "Czermak", "기타"],
    "measured_scale": ["VPDB", "VSMOW", "ratio"],
}

# ----------------------------------------------------------------------------- fields (appendix A)
# (field, kind, requirement, rule)   kind: str int float date list calc; requirement: 필수 권장 선택 자동
# rule: (lo, hi) for numbers (None = open), a code-list name for lists, a regex for strings
R = "필수"
P = "권장"
O = "선택"
A = "자동"
LON, LAT = (124, 132), (33, 39)
SPEC = {
    "S00": ("자료원기록", "source_id", [
        ("source_id", "str", R, None), ("name", "str", R, None), ("url", "str", R, r"^https?://"), ("version", "str", R, None),
        ("download_date", "date", R, None), ("license", "list", R, "license"), ("citation_doi", "str", P, None), ("format", "str", R, None),
        ("crs", "str", R, None), ("resolution", "str", P, None), ("scale_offset", "str", P, None), ("files", "str", R, None), ("terms_notes", "str", O, None)]),
    "T01": ("유적지점", "site_code", [
        ("site_code", "str", R, r"^[A-Z]{3,4}$"), ("site_name", "str", R, None), ("sigungu", "str", P, None), ("period", "list", R, "period"),
        ("date_from_BP", "int", P, None), ("date_to_BP", "int", P, None), ("lon", "float", R, LON), ("lat", "float", R, LAT),
        ("coord_source", "list", R, "coord_source"), ("coord_unc_m", "int", R, (1, None)), ("elev_m", "float", O, None),
        ("site_type", "list", P, "site_type"), ("report_ref", "str", P, None), ("notes", "str", O, None),
        ("CE_from", "calc", A, None), ("coord_check", "calc", A, None)]),
    "T02": ("시료대장", "specimen_id", [
        ("specimen_id", "str", R, r"^[A-Z]{3,4}-[EDB]-\d+$"), ("site_code", "str", R, None), ("context", "str", P, None), ("taxon", "str", R, None),
        ("taxon_ko", "str", P, None), ("element", "str", R, None), ("jaw", "str", P, r"^(max|mand)$"), ("side", "list", P, "side"),
        ("wear_stage", "str", P, None), ("age_class", "str", P, None), ("sampling", "list", R, "sampling"), ("crown_height_mm", "float", P, (0, None)),
        ("paired_id", "str", O, None), ("photo_id", "str", P, None), ("storage", "str", O, None), ("notes", "str", O, None)]),
    "T03": ("법랑질순차", "sample_id", [
        ("sample_id", "str", R, None), ("specimen_id", "str", R, None), ("seq_no", "int", R, (1, None)), ("dist_ERJ_mm", "float", R, (0, None)),
        ("band_width_mm", "float", P, (0, None)), ("mass_mg", "float", P, (0, None)), ("d13C_VPDB", "float", R, (-16, 2)), ("d13C_sd", "float", P, (0, None)),
        ("d18O_VPDB", "float", R, (-12, 2)), ("d18O_sd", "float", P, (0, None)), ("lab", "str", R, None), ("run_id", "str", R, None),
        ("std_used", "str", P, None), ("qc_flag", "list", R, "qc_flag"), ("qc_note", "str", O, None), ("d18O_VSMOW", "calc", A, None)]),
    "T04": ("상아질순차", "sample_id", [
        ("sample_id", "str", R, None), ("specimen_id", "str", R, None), ("inc_no", "int", R, (1, None)), ("inc_from_mm", "float", R, (0, None)),
        ("inc_to_mm", "float", R, (0, None)), ("method", "list", R, "dentine_method"), ("est_age_from_yr", "float", P, (0, None)),
        ("est_age_to_yr", "float", P, (0, None)), ("age_ref", "str", P, None), ("d13C_VPDB", "float", R, (-25, -8)), ("d15N_AIR", "float", R, (0, 20)),
        ("d34S_VCDT", "float", O, (-10, 25)), ("C_pct", "float", R, (0, 100)), ("N_pct", "float", R, (0, 100)), ("S_pct", "float", O, (0, 100)),
        ("yield_pct", "float", R, (0, 100)), ("lab", "str", R, None), ("run_id", "str", R, None), ("qc_flag", "list", R, "qc_flag"),
        ("CN_atomic", "calc", A, None), ("CS_atomic", "calc", A, None), ("NS_atomic", "calc", A, None), ("QC_auto", "calc", A, None)]),
    "T05": ("기준시료", "sample_id", [
        ("sample_id", "str", R, None), ("material", "list", R, "material"), ("taxon_or_part", "str", P, None), ("collect_date", "date", R, None),
        ("lon", "float", R, LON), ("lat", "float", R, LAT), ("coord_unc_m", "int", R, (0, None)), ("elev_m", "float", O, None),
        ("geology_code", "str", O, None), ("dist_coast_km", "float", O, (0, None)), ("Sr8786", "float", P, (0.70, 0.73)), ("Sr_2se", "float", P, (0, None)),
        ("Sr_ppm", "float", O, (0, None)), ("d18O_VSMOW", "float", O, None), ("d34S_VCDT", "float", O, None), ("use_for", "list", R, "use_for"),
        ("lab", "str", P, None), ("qc_flag", "list", R, "qc_flag"), ("notes", "str", O, None), ("coord_check", "calc", A, None)]),
    "T06": ("물동위원소", "station_id", [
        ("station_id", "str", R, None), ("station_name", "str", P, None), ("type", "list", R, "water_type"), ("lon", "float", R, LON), ("lat", "float", R, LAT),
        ("elev_m", "float", R, None), ("date_from", "date", R, None), ("date_to", "date", R, None), ("aggregation", "list", R, "aggregation"),
        ("n_samples", "int", P, (1, None)), ("precip_mm", "float", O, (0, None)), ("d18O_VSMOW", "float", R, (-15, 0)), ("d2H_VSMOW", "float", P, (-110, 0)),
        ("source", "str", R, None), ("source_id", "str", P, None), ("notes", "str", O, None), ("d_excess", "calc", A, None)]),
    "T07": ("할당대상", "specimen_id", [
        ("specimen_id", "str", R, None), ("isotope", "list", R, "isotope"), ("measured", "float", R, None), ("measured_scale", "list", R, "measured_scale"),
        ("analytical_sd", "float", P, (0, None)), ("summary", "str", R, None), ("conv_eq", "str", R, None), ("converted_value", "float", R, None),
        ("conv_sd", "float", R, (0, None)), ("include", "list", R, "yn"), ("notes", "str", O, None)]),
    "T08": ("고기후단면", "slice_id", [
        ("slice_id", "str", R, None), ("time_bp", "int", R, None), ("from_bp", "int", P, None), ("to_bp", "int", P, None), ("dataset", "list", R, "dataset"),
        ("model", "str", O, None), ("variable", "str", R, r"^(tas|tasmax|tasmin|pr)$"), ("unit", "str", R, None), ("scale_offset", "str", P, None),
        ("delta_type", "list", R, "delta_type"), ("baseline", "str", R, None), ("file_name", "str", R, None), ("source_id", "str", P, None), ("CE", "calc", A, None)]),
    "T09": ("출현점", "occ_id", [
        ("occ_id", "str", R, None), ("species", "str", R, None), ("lon", "float", R, LON), ("lat", "float", R, LAT), ("coord_unc_m", "int", P, (0, None)),
        ("year", "int", R, (1000, 2100)), ("basis", "list", R, "basis"), ("source", "str", R, None), ("dataset_doi", "str", R, None), ("license", "list", R, "license"),
        ("keep", "list", R, "yn"), ("drop_reason", "str", O, None), ("thin_group", "str", O, None), ("unc_check", "calc", A, None)]),
    "T10": ("환경층목록", "layer_id", [
        ("layer_id", "str", R, None), ("variable", "str", R, None), ("description", "str", P, None), ("source_id", "str", R, None), ("unit", "str", R, None),
        ("layer_type", "list", R, "layer_type"), ("orig_res", "str", P, None), ("orig_crs", "str", P, None), ("target_res_m", "int", R, (1, None)),
        ("resample", "list", R, "resample"), ("nodata", "float", R, None), ("time", "str", R, None), ("file_name", "str", R, None), ("r_max_with", "str", O, None),
        ("keep", "list", R, "yn")]),
    "T11": ("이동비용실행", "run_id", [
        ("run_id", "str", R, None), ("site_code", "str", R, None), ("dem_file", "str", R, None), ("dem_res_m", "int", R, (1, None)), ("algorithm", "list", R, "algorithm"),
        ("walk_coeff", "str", R, None), ("lambda", "float", R, None), ("barrier", "str", P, None), ("coast_scenario", "str", P, None),
        ("time_limit_h", "float", R, (0, None)), ("output_file", "str", R, None), ("area_km2", "float", P, (0, None)), ("time_limit_s", "calc", A, None)]),
    "T12": ("치아곡선적합", "specimen_id", [
        ("specimen_id", "str", R, None), ("isotope", "list", R, "isotope"), ("n_points", "int", R, (1, None)), ("M_mean", "float", R, None), ("A_amp", "float", R, (0, None)),
        ("X_period_mm", "float", R, (0, None)), ("x0_mm", "float", R, None), ("R2", "float", P, (0, 1)), ("RMSE", "float", P, (0, None)), ("A_corrected", "float", O, (0, None)),
        ("fit_ok", "list", R, "yn"), ("crown_height_mm", "float", P, (0, None)), ("x0_ratio", "calc", A, None)]),
    "T13": ("통합가중치", "layer_id", [
        ("layer_id", "str", R, None), ("recipe", "str", R, r"^R[2-8]$"), ("file_name", "str", R, None), ("meaning", "str", R, None),
        ("normalization", "list", R, "normalization"), ("weight_A", "float", R, (0, 1)), ("weight_B", "float", P, (0, 1)), ("weight_C", "float", P, (0, 1)), ("notes", "str", O, None)]),
}
UNIQUE = {"S00": ["source_id"], "T01": ["site_code"], "T02": ["specimen_id"], "T03": ["sample_id"], "T04": ["sample_id"], "T05": ["sample_id"],
          "T07": ["specimen_id", "isotope"], "T08": ["slice_id", "variable", "dataset", "model"], "T09": ["occ_id"], "T10": ["layer_id"], "T11": ["run_id"],
          "T12": ["specimen_id", "isotope"], "T13": ["layer_id"]}
FKEYS = [("T02", "site_code", "T01", "site_code", "error"), ("T03", "specimen_id", "T02", "specimen_id", "error"), ("T04", "specimen_id", "T02", "specimen_id", "error"),
         ("T07", "specimen_id", "T02", "specimen_id", "error"), ("T12", "specimen_id", "T02", "specimen_id", "error"), ("T11", "site_code", "T01", "site_code", "error"),
         ("T06", "source_id", "S00", "source_id", "warning"), ("T08", "source_id", "S00", "source_id", "warning"), ("T10", "source_id", "S00", "source_id", "error")]
# The form workbook v1.0 carries one grey example row per sheet ("delete before entering data"). Rows equal to it in
# every input field (fingerprint below) or marked "예시 행" are left out and reported, so a forgotten example never
# becomes data; row 2 is not dropped blindly, because after deleting the example the real data start there.
TEMPLATE_EXAMPLES = {"S00": "f78d9cabc3230df1", "T01": "440a7350c740f410", "T02": "3a4df37a08b346c9", "T03": "14f08ccff48f2fad", "T04": "d829aa946833fd26",
                     "T05": "6713560c5e771a33", "T06": "a4191da5d0853a32", "T07": "c500710f90186a7e", "T08": "df843463e14312df", "T09": "3afa469fe18ca7d3",
                     "T10": "1eb5da7cd768aa6f", "T11": "12d7927454bdcc11", "T12": "86c0d286fa5cb9d8", "T13": "3a27b8ebb6c83b63"}
NA_TOKENS = {"na", "n/a", "nan", "-", "--", "null", "#n/a"}      # "none" is a real value (T07 conv_eq for Sr)
VSMOW = lambda vpdb: 1.03092 * vpdb + 30.92        # Brand et al. 2014 (IUPAC)


# ----------------------------------------------------------------------------- reading
def identify(name: str, header: List[str]) -> Optional[str]:
    """Form code from a file or sheet name (S00, T01 … T13 at the start or after a separator), else from the header."""
    m = re.search(r"(?:^|[^A-Za-z0-9])(S00|T0[1-9]|T1[0-3])(?=$|[^0-9])", str(name), re.I)
    if m:
        return m.group(1).upper()
    cols = {str(c).strip() for c in header}
    best, score = None, 0.0
    for code, (_, _, fields) in SPEC.items():
        req = [f[0] for f in fields if f[2] == R]
        s = sum(f in cols for f in req) / len(req)
        if s > score:
            best, score = code, s
    return best if score >= 0.6 else None


def _norm(v) -> str:
    if blank(v):
        return ""
    x = num(v)
    return f"{x:.10g}" if x == x else str(v).strip()


def is_example(code: str, row: dict) -> bool:
    import hashlib
    if any("예시 행" in str(v) for v in row.values() if not blank(v)):
        return True
    key = "|".join(_norm(row.get(f[0], "")) for f in SPEC[code][2] if f[1] != "calc")
    return hashlib.sha1(key.encode()).hexdigest()[:16] == TEMPLATE_EXAMPLES.get(code)


def _frame(code: str, rows: List[list]) -> pd.DataFrame:
    """Rows of one sheet -> DataFrame; the header is the first row (of the first 6) that holds the form's key field."""
    key = SPEC[code][1]
    h = next((i for i, r in enumerate(rows[:6]) if key in [str(c).strip() for c in r]), 0)
    head = [str(c).strip() for c in rows[h]]
    body = [list(r) + [""] * (len(head) - len(r)) for r in rows[h + 1:]]
    df = pd.DataFrame([r[:len(head)] for r in body], columns=head, dtype=object)
    df = df.loc[:, [c for c in df.columns if c]]
    df.index = [h + 2 + i for i in range(len(df))]          # spreadsheet row numbers (1 = header … when the header is row 1)
    calc = {f[0] for f in SPEC[code][2] if f[1] == "calc"}
    inputs = [c for c in df.columns if c not in calc]       # template rows hold formulas in computed columns only: still empty
    keep = df[inputs].apply(lambda r: any(not blank(v) and str(v).strip() not in ("None", "nan") for v in r.values), axis=1) if len(df) and inputs else pd.Series(False, index=df.index)
    df = df[keep]
    if code == "T13":                                       # the template's check row "가중치 합 …" under the weights
        df = df[~col(df, "layer_id").astype(str).str.contains("합") | ~col(df, "recipe").map(blank)]
    ex = df.apply(lambda r: is_example(code, r.to_dict()), axis=1) if len(df) else pd.Series([], dtype=bool)
    dropped = [int(i) for i in df.index[ex.values]] if len(df) else []
    df = df[~ex] if len(df) else df
    df.attrs["examples"] = dropped
    return df


def load(tables: Dict[str, List[list]]) -> Dict[str, pd.DataFrame]:
    """{file or sheet name: rows} -> {form code: DataFrame}. Sheets that are not forms (field dictionary, code lists …) are skipped."""
    out = {}
    for name, rows in tables.items():
        rows = [list(r) for r in rows if r is not None]
        if not rows:
            continue
        head = next((r for r in rows[:6] if any(str(c).strip() in {f[0] for s in SPEC.values() for f in s[2]} for c in r)), rows[0])
        code = identify(name, [str(c).strip() for c in head])
        if code is None or re.search(r"필드|사전|코드|QC|dictionary|codes", str(name), re.I) and not re.search(r"(S00|T\d\d)", str(name)):
            continue
        df = _frame(code, rows)
        if code in out:
            ex = out[code].attrs.get("examples", []) + df.attrs.get("examples", [])
            out[code] = pd.concat([out[code], df])
            out[code].attrs["examples"] = ex
        else:
            out[code] = df
    return out


def dictionary_drift(tables: Dict[str, List[list]]) -> List[list]:
    """When the workbook carries its field dictionary sheet (양식, 필드, 형식, 필수 …), compare it with SPEC, so a newer
    form version that renamed, added or re-typed a field is reported instead of silently misread."""
    kind = {"문자": "str", "정수": "int", "실수": "float", "날짜": "date", "계산": "calc"}
    out = []
    for name, rows in tables.items():
        if not rows or [str(c).strip() for c in rows[0][:3]] != ["양식", "시트", "필드"]:
            continue
        head = [str(c).strip() for c in rows[0]]
        recs = [dict(zip(head, r)) for r in rows[1:] if r and not blank(r[0])]
        for code in dict.fromkeys(str(r["양식"]).strip() for r in recs):
            if code not in SPEC:
                out.append([code, "", "", "", "", "", "warning", f"필드사전에 모르는 양식 {code}가 있습니다."])
                continue
            spec = {f[0]: f for f in SPEC[code][2]}
            have = [str(r["필드"]).strip() for r in recs if str(r["양식"]).strip() == code]
            for f in have:
                if f not in spec:
                    out.append([code, SPEC[code][0], "", "", f, "", "warning", "필드사전에는 있지만 이 프로그램의 규격에 없는 열입니다(양식 판이 바뀌었는지 확인)."])
            for f in spec:
                if f not in have:
                    out.append([code, SPEC[code][0], "", "", f, "", "warning", "이 프로그램의 규격에는 있지만 필드사전에 없는 열입니다."])
            for r in recs:
                f = spec.get(str(r["필드"]).strip()) if str(r["양식"]).strip() == code else None
                if not f:
                    continue
                k = str(r.get("형식", "")).strip()
                k2 = "list" if k.startswith("목록") else kind.get(k, k)
                if k2 != f[1] and not (f[1] == "list" and k2 == "str"):
                    out.append([code, SPEC[code][0], "", "", f[0], k, "warning", f"형식이 다릅니다(필드사전 {k}, 규격 {f[1]})."])
                if str(r.get("필수", "")).strip() not in ("", f[2]):
                    out.append([code, SPEC[code][0], "", "", f[0], r.get("필수"), "warning", f"필수 여부가 다릅니다(필드사전 {r.get('필수')}, 규격 {f[2]})."])
    return out


def read_paths(paths: List[str]) -> Dict[str, List[list]]:
    """Files on disk (CSV, XLSX, or ZIP of them) -> tables for load(). Used by the desktop program."""
    import io
    import os
    import zipfile

    def from_bytes(name, data, out):
        low = name.lower()
        if low.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in z.namelist():
                    if not n.endswith("/") and not os.path.basename(n).startswith((".", "~$")):
                        from_bytes(os.path.basename(n), z.read(n), out)
        elif low.endswith((".xlsx", ".xlsm", ".xls")):
            for sh, df in pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object).items():
                out[f"{os.path.splitext(name)[0]}:{sh}"] = df.where(df.notna(), "").values.tolist()
        elif low.endswith((".csv", ".txt")):
            text = data.decode("utf-8-sig", errors="replace")
            import csv
            out[name] = [r for r in csv.reader(io.StringIO(text))]
    out: Dict[str, List[list]] = {}
    for p in paths:
        if os.path.isdir(p):
            for n in sorted(os.listdir(p)):
                if not n.startswith((".", "~$")) and os.path.isfile(os.path.join(p, n)):
                    with open(os.path.join(p, n), "rb") as f:
                        from_bytes(n, f.read(), out)
        else:
            with open(p, "rb") as f:
                from_bytes(os.path.basename(p), f.read(), out)
    return out


# ----------------------------------------------------------------------------- values
def blank(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() == ""


def num(v) -> float:
    if blank(v):
        return math.nan
    try:
        return float(str(v).strip().replace(",", ""))
    except ValueError:
        return math.nan


def to_date(v) -> Optional[date]:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 20000 < float(v) < 80000:      # Excel serial day
        return date(1899, 12, 30) + timedelta(days=int(float(v)))
    s = str(v).strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def col(df: pd.DataFrame, c: str) -> pd.Series:
    return df[c] if c in df.columns else pd.Series([""] * len(df), index=df.index, dtype=object)


def ncol(df: pd.DataFrame, c: str) -> pd.Series:
    return col(df, c).map(num).astype(float)


def computed(code: str, df: pd.DataFrame) -> Dict[str, pd.Series]:
    """The form's computed columns, recomputed with the spreadsheet formulas of appendix A."""
    out = {}
    rnd = lambda s, k: s.round(k)
    if code in ("T01", "T05"):
        lo, la = ncol(df, "lon"), ncol(df, "lat")
        out["coord_check"] = pd.Series(np.where(lo.isna(), "", np.where((lo >= 124) & (lo <= 132) & (la >= 33) & (la <= 39), "OK", "범위 밖")), index=df.index)
    if code == "T01":
        out["CE_from"] = 1950 - ncol(df, "date_from_BP")
    if code == "T03":
        out["d18O_VSMOW"] = rnd(VSMOW(ncol(df, "d18O_VPDB")), 2)
    if code == "T04":
        c, n, s, y = ncol(df, "C_pct"), ncol(df, "N_pct"), ncol(df, "S_pct"), ncol(df, "yield_pct")
        cn = rnd(c / n * 14.007 / 12.011, 2)
        out["CN_atomic"], out["CS_atomic"], out["NS_atomic"] = cn, rnd(c / s * 32.06 / 12.011, 0), rnd(n / s * 32.06 / 14.007, 0)
        out["QC_auto"] = pd.Series(np.where(cn.isna(), "", np.where((cn >= 2.9) & (cn <= 3.6) & (y >= 1), "OK", "확인")), index=df.index)
    if code == "T06":
        out["d_excess"] = rnd(ncol(df, "d2H_VSMOW") - 8 * ncol(df, "d18O_VSMOW"), 1)
    if code == "T08":
        out["CE"] = 1950 - ncol(df, "time_bp")
    if code == "T09":
        u = ncol(df, "coord_unc_m")
        out["unc_check"] = pd.Series(np.where(u.isna(), "확인", np.where(u <= 1000, "OK", "1 km 초과")), index=df.index)
    if code == "T11":
        out["time_limit_s"] = ncol(df, "time_limit_h") * 3600
    if code == "T12":
        out["x0_ratio"] = rnd(ncol(df, "x0_mm") / ncol(df, "X_period_mm"), 2)
    return out


# ----------------------------------------------------------------------------- checking
def validate(forms: Dict[str, pd.DataFrame], lang: str = "ko", tables: Optional[Dict[str, List[list]]] = None) -> pd.DataFrame:
    probs = list(dictionary_drift(tables)) if tables else []

    def add(code, row, field, value, level, msg_ko, msg_en=None):
        rid = ""
        df = forms.get(code)
        if df is not None and row in df.index and SPEC[code][1] in df.columns:
            rid = str(df.at[row, SPEC[code][1]])
        probs.append([code, SPEC[code][0], row, rid, field, "" if blank(value) else str(value), level, msg_ko if lang != "en" else (msg_en or msg_ko)])

    for code, df in forms.items():
        name, key, fields = SPEC[code]
        names = [f[0] for f in fields]
        for f, kind, req, rule in fields:
            if kind == "calc":
                continue
            if f not in df.columns:
                if req == R:
                    add(code, "", f, "", "error", f"필수 열 {f}이(가) 없습니다.", f"required column {f} is missing")
                elif req == P:
                    add(code, "", f, "", "warning", f"권장 열 {f}이(가) 없습니다.", f"recommended column {f} is missing")
                continue
            for i, v in df[f].items():
                if not blank(v) and str(v).strip().lower() in NA_TOKENS:
                    add(code, i, f, v, "error", "결측은 빈칸으로 둡니다(‘NA’, ‘-’ 금지).", "leave missing values blank (no 'NA' or '-')")
                    continue
                if blank(v):
                    if code == "T07" and f in ("converted_value", "conv_sd") and str(col(df, "conv_eq")[i]).strip() in ("", "미정") and str(col(df, "include")[i]).strip() != "Y":
                        continue        # conversion not decided yet (species equations): allowed while the row stays out of assignment
                    if req == R:
                        add(code, i, f, v, "error", "필수 값이 비었습니다.", "required value is empty")
                    elif req == P and f not in ("notes",):
                        pass        # recommended cells: counted below, not listed one by one
                    continue
                if kind in ("int", "float"):
                    x = num(v)
                    if math.isnan(x):
                        add(code, i, f, v, "error", "숫자가 아닙니다.", "not a number")
                        continue
                    if kind == "int" and abs(x - round(x)) > 1e-9:
                        add(code, i, f, v, "error", "정수여야 합니다.", "must be an integer")
                    if isinstance(rule, tuple):
                        lo, hi = rule
                        if (lo is not None and x < lo) or (hi is not None and x > hi):
                            add(code, i, f, v, "error", f"범위 밖입니다 ({'' if lo is None else lo}–{'' if hi is None else hi}).", f"out of range ({lo}–{hi})")
                elif kind == "date":
                    if to_date(v) is None:
                        add(code, i, f, v, "error", "날짜는 YYYY-MM-DD로 적습니다.", "dates are YYYY-MM-DD")
                elif kind == "list":
                    if str(v).strip() not in CODES[rule]:
                        add(code, i, f, v, "error", f"코드표({rule})에 없는 값입니다: {', '.join(CODES[rule])}", f"not in the code list {rule}: {', '.join(CODES[rule])}")
                elif kind == "str" and isinstance(rule, str):
                    if not re.search(rule, str(v).strip()):
                        add(code, i, f, v, "error", f"형식이 맞지 않습니다 ({rule}).", f"wrong format ({rule})")
        for f in df.columns:
            if f not in names:
                add(code, "", f, "", "warning", "규격에 없는 열입니다(열 이름은 바꾸지 않습니다).", "column not in the form (column names are fixed)")
        if df.attrs.get("examples"):
            add(code, ", ".join(map(str, df.attrs["examples"])), "", "", "info", "견본의 예시 행(가상 값)이라 빼고 읽었습니다. 양식에서도 지우세요.", "the template's example row (made-up values) was left out; delete it in the file")
        miss_rec = [f for f, kind, req, _ in fields if req == P and f in df.columns and df[f].map(blank).any()]
        if miss_rec:
            add(code, "", ", ".join(miss_rec), "", "info", "권장 값이 빈 행이 있습니다.", "some recommended cells are empty")
        # computed columns present in the file must equal the recomputed ones
        for f, s in computed(code, df).items():
            if f in df.columns:
                for i in df.index:
                    a, b = df.at[i, f], s.at[i]
                    if blank(a):
                        continue
                    if isinstance(b, str):
                        bad = str(a).strip() != b
                    else:
                        bad = not (math.isnan(b) and math.isnan(num(a))) and not abs(num(a) - b) <= 0.011 + 1e-9 * abs(b)
                    if bad:
                        add(code, i, f, a, "error", f"계산열 값이 다시 계산한 값({b})과 다릅니다.", f"computed column differs from the recomputed value ({b})")
        # unique keys
        u = [c for c in UNIQUE.get(code, []) if c in df.columns]
        if u:
            dup = df[df.duplicated(u, keep=False) & ~df[u].map(blank).all(axis=1)]
            for i in dup.index:
                add(code, i, "+".join(u), " / ".join(str(dup.at[i, c]) for c in u), "error", "열쇠 값이 중복됩니다.", "duplicate key")
    # foreign keys
    for a, fa, b, fb, level in FKEYS:
        if a in forms and fa in forms[a].columns:
            if b not in forms:
                if level == "error":
                    add(a, "", fa, "", "warning", f"{b} 양식이 없어 {fa}를 확인하지 못했습니다.", f"{b} is missing: {fa} not checked")
                continue
            have = set(col(forms[b], fb).astype(str).str.strip())
            for i, v in forms[a][fa].items():
                if not blank(v) and str(v).strip() not in have:
                    add(a, i, fa, v, level, f"{b}.{fb}에 없는 값입니다.", f"not found in {b}.{fb}")
    rule_checks(forms, add)
    cols = ["양식", "이름", "행", "열쇠", "열", "값", "수준", "내용"] if lang != "en" else ["form", "name", "row", "key", "field", "value", "level", "message"]
    return pd.DataFrame(probs, columns=cols)


def rule_checks(forms, add):
    """Rules between columns and rows (appendix A editing rules, appendix C QC)."""
    f = forms.get
    if f("T01") is not None:
        d = f("T01")
        a, b = ncol(d, "date_from_BP"), ncol(d, "date_to_BP")
        for i in d.index[(a < b).fillna(False)]:
            add("T01", i, "date_from_BP", d.at[i, "date_from_BP"], "error", "date_from_BP(오래된 쪽)는 date_to_BP 이상이어야 합니다.", "date_from_BP must be ≥ date_to_BP")
    if f("T02") is not None:
        d = f("T02")
        for i in d.index:
            sid, site = str(col(d, "specimen_id")[i]).strip(), str(col(d, "site_code")[i]).strip()
            if sid and site and not sid.startswith(site + "-"):
                add("T02", i, "specimen_id", sid, "warning", f"번호 앞부분이 site_code({site})와 다릅니다.", f"prefix differs from site_code ({site})")
    for code, letter in (("T03", "E"), ("T04", "D")):
        d = f(code)
        if d is None:
            continue
        for i in d.index:
            s, sp = str(col(d, "sample_id")[i]).strip(), str(col(d, "specimen_id")[i]).strip()
            if s and sp and not s.startswith(sp + "-"):
                add(code, i, "sample_id", s, "warning", "sample_id는 specimen_id-순번 형식입니다.", "sample_id should be specimen_id-number")
            if re.match(r"^[A-Z]{3,4}-[EDB]-", sp) and sp.split("-")[1] != letter:
                add(code, i, "specimen_id", sp, "warning", f"{SPEC[code][0]}에는 재료 기호 {letter} 개체를 씁니다.", f"{code} expects material letter {letter}")
    if f("T03") is not None:
        d = f("T03")
        for sp, g in d.groupby(col(d, "specimen_id").astype(str)):
            dist, seq = ncol(g, "dist_ERJ_mm"), ncol(g, "seq_no")
            o = seq.sort_values().index
            if len(o) > 2 and (np.diff(dist[o].values) > 0).any():
                add("T03", o[0], "dist_ERJ_mm", sp, "warning", "seq_no가 커질수록(교합면 → ERJ) dist_ERJ_mm가 작아져야 합니다.", "dist_ERJ_mm should fall as seq_no rises (occlusal → ERJ)")
            if len(g) < 8:
                add("T03", o[0], "seq_no", sp, "info", f"시료 {len(g)}점: R8 코사인 적합에는 8점 이상이 필요합니다.", f"{len(g)} samples: R8 needs ≥ 8")
    if f("T04") is not None:
        d = f("T04")
        c = computed("T04", d)
        for i in d.index[(ncol(d, "inc_to_mm") <= ncol(d, "inc_from_mm")).fillna(False)]:
            add("T04", i, "inc_to_mm", d.at[i, "inc_to_mm"], "error", "inc_to_mm는 inc_from_mm보다 커야 합니다.", "inc_to_mm must exceed inc_from_mm")
        for i in d.index:
            if c["QC_auto"][i] == "확인" and str(col(d, "qc_flag")[i]).strip() == "pass":
                add("T04", i, "CN_atomic", c["CN_atomic"][i], "warning", "C:N 2.9–3.6 또는 수율 ≥ 1 %를 벗어났는데 qc_flag가 pass입니다(DeNiro 1985; van Klinken 1999).", "C:N or yield outside QC but qc_flag is pass")
            cs, ns = c["CS_atomic"][i], c["NS_atomic"][i]
            if not math.isnan(cs) and not (300 <= cs <= 900 and 100 <= ns <= 300):
                add("T04", i, "S_pct", f"C:S {cs:.0f}, N:S {ns:.0f}", "warning", "C:S 300–900, N:S 100–300(포유류, Nehlich & Richards 2009) 밖입니다.", "C:S or N:S outside the mammal range")
    if f("T05") is not None:
        d = f("T05")
        se, flag = ncol(d, "Sr_2se"), col(d, "qc_flag").astype(str).str.strip()
        for i in d.index[((se > 0.00002) & (flag == "pass")).fillna(False)]:
            add("T05", i, "Sr_2se", d.at[i, "Sr_2se"], "warning", "2SE가 0.00002를 넘는데 qc_flag가 pass입니다.", "2SE above 0.00002 with qc_flag pass")
        unc = ncol(d, "coord_unc_m")
        for i in d.index[(unc > 500).fillna(False)]:
            add("T05", i, "coord_unc_m", d.at[i, "coord_unc_m"], "warning", "isoscape 학습 좌표 불확도는 ≤ 100 m 권장, 1 km 격자에서 ≤ 500 m 허용입니다.", "training points: ≤ 100 m recommended, ≤ 500 m allowed")
        use = col(d, "use_for").astype(str).str.strip().isin(["isoscape", "both"])
        for iso in ("Sr8786", "d18O_VSMOW", "d34S_VCDT"):
            mats = set(col(d, "material")[use & ncol(d, iso).notna()].astype(str))
            if len(mats) > 1:
                add("T05", "", iso, ", ".join(sorted(mats)), "warning", "isoscape 학습에 재료가 섞였습니다. 지도는 재료 하나(또는 보정한 묶음)로 만듭니다.", "mixed materials for one isoscape")
    if f("T06") is not None:
        d = f("T06")
        dx = computed("T06", d)["d_excess"]
        for i in d.index[(dx < 0).fillna(False)]:
            add("T06", i, "d_excess", dx[i], "warning", "d-excess가 0 미만입니다(증발 영향 의심).", "d-excess below 0 (evaporation?)")
        for i in d.index:
            a, b = to_date(col(d, "date_from")[i]), to_date(col(d, "date_to")[i])
            if a and b and b < a:
                add("T06", i, "date_to", col(d, "date_to")[i], "error", "date_to가 date_from보다 이릅니다.", "date_to is before date_from")
    if f("T07") is not None:
        d = f("T07")
        for i in d.index:
            eq, iso, inc = str(col(d, "conv_eq")[i]).strip(), str(col(d, "isotope")[i]).strip(), str(col(d, "include")[i]).strip()
            if eq in ("", "미정") and inc == "Y":
                add("T07", i, "conv_eq", eq, "warning", "변환식이 미정인데 include = Y입니다. 할당에서 뺍니다(종별 식 결정 전).", "conversion undecided but include = Y: left out of assignment")
            if iso == "Sr8786" and eq not in ("none", ""):
                add("T07", i, "conv_eq", eq, "warning", "Sr은 변환 없이 씁니다(conv_eq = none).", "Sr needs no conversion (conv_eq = none)")
    if f("T09") is not None:
        d = f("T09")
        keep = col(d, "keep").astype(str).str.strip() == "Y"
        for i in d.index[(keep & (ncol(d, "coord_unc_m") > 1000)).fillna(False)]:
            add("T09", i, "coord_unc_m", d.at[i, "coord_unc_m"], "warning", "불확도 > 1,000 m인데 keep = Y입니다.", "uncertainty > 1000 m but keep = Y")
        for i in d.index[(keep & (ncol(d, "year") < 1970)).fillna(False)]:
            add("T09", i, "year", d.at[i, "year"], "warning", "1970년 이전 기록인데 keep = Y입니다.", "before 1970 but keep = Y")
        k = d[keep]
        cell = (np.floor(ncol(k, "lon") / 0.01).astype("Int64").astype(str) + "_" + np.floor(ncol(k, "lat") / 0.01).astype("Int64").astype(str) + "_" + col(k, "species").astype(str))
        for i in k.index[cell.duplicated(keep="first").values]:
            add("T09", i, "lon/lat", f"{k.at[i, 'lon']}, {k.at[i, 'lat']}", "warning", "같은 종의 다른 기록과 같은 약 1 km 칸입니다(셀당 1점).", "same ~1 km cell as another record of the species")
    if f("T12") is not None:
        d = f("T12")
        for i in d.index[((ncol(d, "n_points") < 8) & (col(d, "fit_ok").astype(str).str.strip() == "Y")).fillna(False)]:
            add("T12", i, "n_points", d.at[i, "n_points"], "warning", "점이 8개 미만인데 fit_ok = Y입니다.", "fewer than 8 points but fit_ok = Y")
    if f("T13") is not None:
        d = f("T13")
        for w in ("weight_A", "weight_B", "weight_C"):
            s = ncol(d, w)
            if s.notna().any() and abs(float(s.sum()) - 1) > 0.001:
                add("T13", "", w, f"{float(s.sum()):.3f}", "error", "가중치 열의 합이 1이 아닙니다.", "weights do not sum to 1")


# ----------------------------------------------------------------------------- conversion
ISO_COL = {"Sr8786": "87Sr/86Sr", "d18O": "d18O", "d34S": "d34S", "d13C": "d13C", "d15N": "d15N"}
BASE = [("Sr8786", "87Sr/86Sr", "기준_Sr"), ("d18O_VSMOW", "d18O", "기준_O"), ("d34S_VCDT", "d34S", "기준_S")]


def ok_rows(df):
    """Rows whose qc_flag is not fail (forms flag bad values instead of deleting them)."""
    return df[col(df, "qc_flag").astype(str).str.strip() != "fail"] if "qc_flag" in df.columns else df


def specimens(forms) -> pd.DataFrame:
    """One row per specimen with its site's coordinates and dates (T02 + T01), plus T07 values to assign."""
    t1, t2 = forms.get("T01"), forms.get("T02")
    if t1 is None:
        return pd.DataFrame()
    sites = t1.set_index(col(t1, "site_code").astype(str).str.strip())
    rows = []
    src = t2 if t2 is not None else pd.DataFrame({"site_code": sites.index, "specimen_id": sites.index})
    for _, r in src.iterrows():
        sc = str(r.get("site_code", "")).strip()
        if sc not in sites.index:
            continue
        s = sites.loc[sc]
        if isinstance(s, pd.DataFrame):
            s = s.iloc[0]
        a, b = num(s.get("date_from_BP")), num(s.get("date_to_BP"))
        rows.append({"ID": str(r.get("specimen_id", sc)).strip(), "유적": sc, "유적명": s.get("site_name", ""), "위도": num(s.get("lat")), "경도": num(s.get("lon")),
                     "좌표불확도m": num(s.get("coord_unc_m")), "연대(calBP)": (a + b) / 2 if not (math.isnan(a) or math.isnan(b)) else (a if not math.isnan(a) else b),
                     "시기": s.get("period", ""), "유형": s.get("site_type", ""), "종": (r.get("taxon_ko") or r.get("taxon") or "") if t2 is not None else "",
                     "학명": r.get("taxon", "") if t2 is not None else "", "부위": r.get("element", "") if t2 is not None else "",
                     "연령": r.get("age_class", "") if t2 is not None else "", "분석": r.get("sampling", "") if t2 is not None else ""})
    df = pd.DataFrame(rows)
    t7 = forms.get("T07")
    if t7 is not None and len(df):
        use = t7[(col(t7, "include").astype(str).str.strip() == "Y") & ~col(t7, "conv_eq").astype(str).str.strip().isin(["", "미정"])]
        for _, r in use.iterrows():
            c = ISO_COL.get(str(r.get("isotope", "")).strip())
            if c:
                df.loc[df["ID"] == str(r.get("specimen_id", "")).strip(), c] = num(r.get("converted_value"))
    return df


def to_chronoscape(forms: Dict[str, pd.DataFrame], synthetic: bool = False, lang: str = "ko"):
    """Forms -> ChronoScape sheets {name: DataFrame} and notes. Values stay as the forms give them; only units with a
    rule in the forms are converted (T03 δ18O VPDB → VSMOW; positions to formation order)."""
    notes, sheets, settings = [], {}, []
    ind = specimens(forms)
    if not len(ind):
        raise ValueError(tr(lang, "T01(유적지점)이 없거나 비어 있어 개체 시트를 만들 수 없습니다.", "T01 (sites) is missing or empty."))
    sheets["개체"] = ind
    t5 = forms.get("T05")
    iso_rows = []
    t7 = forms.get("T07")
    sd_of = {}
    if t7 is not None:
        for iso, g in t7.groupby(col(t7, "isotope").astype(str).str.strip()):
            v = g["conv_sd"].map(num) if "conv_sd" in g else pd.Series(dtype=float)
            if v.notna().any():
                sd_of[ISO_COL.get(iso, iso)] = float(v.median())
    for f, name, sheet in BASE:
        if t5 is None or f not in t5.columns:
            continue
        d = ok_rows(t5)
        d = d[col(d, "use_for").astype(str).str.strip().isin(["isoscape", "both"]) & ncol(d, f).notna()]
        if len(d) < 5:
            continue
        sheets[sheet] = pd.DataFrame({"지점명": col(d, "sample_id").values, "위도": ncol(d, "lat").values, "경도": ncol(d, "lon").values, "시료": col(d, "material").values,
                                      name: ncol(d, f).values, "출처": "T05"})
        if name in ind.columns:             # a baseline is only useful for an isotope the individuals have
            iso_rows.append([name, sheet, name, f"{sd_of[name]:g}" if name in sd_of else "", 1, 0])
        else:
            notes.append(tr(lang, f"{sheet}: 개체에 {name} 값(T07 include = Y)이 없어 기준면만 넣고 할당에는 쓰지 않습니다.", f"{sheet}: no {name} values to assign (T07 include = Y); baseline kept only."))
    # oxygen baseline from annual precipitation (T06) when T05 has none
    t6 = forms.get("T06")
    if t6 is not None and "기준_O" not in sheets:
        a = t6[(col(t6, "type").astype(str).str.strip() == "precip") & col(t6, "aggregation").astype(str).str.strip().isin(["annual_wmean", "annual_mean"])]
        if len(a) >= 5:
            sheets["기준_O"] = pd.DataFrame({"지점명": col(a, "station_id").values, "위도": ncol(a, "lat").values, "경도": ncol(a, "lon").values,
                                             "시료": "precip " + col(a, "aggregation").astype(str).values, "d18O": ncol(a, "d18O_VSMOW").values, "출처": "T06"})
            if "d18O" in ind.columns:
                iso_rows.append(["d18O", "기준_O", "d18O", f"{sd_of['d18O']:g}" if "d18O" in sd_of else "", 1, 0])
            notes.append(tr(lang, "δ18O 기준면은 T06 강수 연평균으로 만들었습니다(T05에 물 δ18O가 없음).", "The δ18O baseline is T06 annual precipitation (no water δ18O in T05)."))
    for name in ISO_COL.values():
        if name in ind.columns and name not in [r[0] for r in iso_rows]:
            iso_rows.append([name, "", "", "", "", ""])
    # sequential enamel (T03): formation order = crown height − distance from ERJ (or max distance − distance)
    t3 = forms.get("T03")
    if t3 is not None and len(t3):
        d = ok_rows(t3).copy()
        crown = {}
        if forms.get("T02") is not None:
            t2 = forms["T02"]
            crown = dict(zip(col(t2, "specimen_id").astype(str).str.strip(), ncol(t2, "crown_height_mm")))
        rows = []
        for sp, g in d.groupby(col(d, "specimen_id").astype(str).str.strip()):
            dist = ncol(g, "dist_ERJ_mm")
            top = crown.get(sp, math.nan)
            top = top if not math.isnan(top) and top >= dist.max() else float(dist.max())
            for i in g.index:
                rows.append({"ID": sp, "시료번호": g.at[i, "sample_id"], "위치(mm)": round(top - dist[i], 3), "dist_ERJ_mm": dist[i],
                             "d13C": num(g.at[i, "d13C_VPDB"]), "d18O_탄산염VSMOW": round(VSMOW(num(g.at[i, "d18O_VPDB"])), 2), "d18O_VPDB": num(g.at[i, "d18O_VPDB"])})
        sheets["법랑질_순차"] = pd.DataFrame(rows).sort_values(["ID", "위치(mm)"])
        for n in ("d13C", "d18O_탄산염VSMOW"):
            iso_rows.append([n, "", "", "", "", ""])
        notes.append(tr(lang, "T03: 위치(mm) = 치관 높이(T02 crown_height_mm, 없으면 가장 먼 dist_ERJ) − dist_ERJ_mm, 즉 교합면(먼저 형성)이 0입니다. "
                              "δ18O는 VSMOW 탄산염 값(Brand et al. 2014)으로 넣었고, 음용수 변환은 하지 않았습니다(종별 변환식 미정). "
                              "그래서 순차 산소로 위치를 짚는 분석은 꺼 두었습니다. 변환식을 정하면 설정 ‘산소변환’에 ‘d18O_탄산염VSMOW | 기울기 | 절편 | 종’을 넣으세요.",
                              "T03: position = crown height − dist_ERJ (occlusal = 0). δ18O entered as carbonate VSMOW (Brand et al. 2014) without a drinking-water conversion (species equations undecided)."))
    # monthly precipitation isotopes and groundwater (T06)
    monthly = False
    if t6 is not None:
        m = t6[(col(t6, "type").astype(str).str.strip() == "precip") & (col(t6, "aggregation").astype(str).str.strip() == "monthly")]
        if len(m):
            sheets["월별강수동위원소"] = pd.DataFrame({"지점": col(m, "station_id").values, "지점명": col(m, "station_name").values, "위도": ncol(m, "lat").values,
                                                    "경도": ncol(m, "lon").values, "고도": ncol(m, "elev_m").values, "일시": [str(to_date(v) or v)[:7] for v in col(m, "date_from")],
                                                    "강수d18O": ncol(m, "d18O_VSMOW").values, "강수량": ncol(m, "precip_mm").values})
            settings.append(["월별환경", "월별강수동위원소 | 강수d18O, 강수량 | 일시", "T06 precip · monthly"])
            monthly = True
        gw = t6[col(t6, "type").astype(str).str.strip() == "ground"]
        if len(gw) >= 3:
            sheets["지하수"] = pd.DataFrame({"관정": col(gw, "station_id").values, "위도": ncol(gw, "lat").values, "경도": ncol(gw, "lon").values, "d18O": ncol(gw, "d18O_VSMOW").values})
            settings.append(["지하수산소", "지하수 | d18O", "T06 ground"])
    # slices from the periods of T01, oldest first
    t1 = forms["T01"]
    per = []
    for p in CODES["period"]:
        g = t1[col(t1, "period").astype(str).str.strip() == p]
        if len(g) and p != "미상":
            a, b = ncol(g, "date_from_BP").max(), ncol(g, "date_to_BP").min()
            per.append([p, a, b])
    do = ["분포", "기원지", "이동", "식이", "기후"] + (["순차"] if "법랑질_순차" in sheets else [])
    head = [["제목", "양식(T01–T13)에서 가져온 프로젝트", ""], ["가상자료", "예" if synthetic else "아니오", ""],
            ["개체시트", "개체", "T02 + T01 (+ T07 include = Y)"], ["ID열", "ID", ""], ["시간열", "연대(calBP)", "T01 date_from_BP·date_to_BP의 가운데"],
            ["시기열", "시기", ""], ["집단열", "종", ""], ["범위", "자동", ""], ["완충km", 25, ""], ["해상도m", 1000, "isoscape·기후 1 km (양식 규격 §3)"],
            ["DEM", "지형타일", ""], ["지형변수", "고도, 경사, 하천거리, 해안거리", ""], ["내보내기좌표계", "EPSG:5179", "양식 규격의 고정 기준"]]
    for p, a, b in per:
        head.append(["시간구간", f"{p} | {a:g} | {b:g}" if not (math.isnan(a) or math.isnan(b)) else p, "T01 period"])
    for r in iso_rows:
        head.append(["동위원소", " | ".join(str(x) for x in r).rstrip(" |"), "개체열 | 기준시트 | 기준열 | 추가 표준편차(T07 conv_sd 중앙값) | 기울기 | 절편"])
    head.append(["분석", ", ".join(do), "월별 생애주기는 종별 산소 변환식이 정해진 뒤 ‘월별’을 더하세요" if monthly else ""])
    if "법랑질_순차" in sheets:
        head += [["순차시트", "법랑질_순차", "T03"], ["순차ID열", "ID", ""], ["순차위치열", "위치(mm)", "교합면 = 0, 형성 순서"], ["순차계절보정", "없음", "산소가 음용수 값이 아니므로 위치 추정에 쓰지 않음"]]
    sheets["설정"] = pd.DataFrame(head + settings, columns=["항목", "값", "설명"])
    return sheets, notes


def sdm_features(n: int) -> str:
    """Feature classes by number of presences (R6; Maxent defaults, Phillips & Dudík 2008). 'All' = lqph here (no threshold features)."""
    return "l" if n < 10 else "lq" if n < 15 else "lqh" if n < 80 else "lqph"


def to_workbench(forms, lang="ko"):
    """GIS site table (specimens at their sites, plus sites without specimens), isoscape baselines, SDM workbook."""
    out = {}
    ind = specimens(forms)
    t3 = forms.get("T03")
    if len(ind) and t3 is not None and len(t3):
        d = ok_rows(t3)
        g = d.groupby(col(d, "specimen_id").astype(str).str.strip())
        ind["d13C_법랑질평균"] = ind["ID"].map(g.apply(lambda x: ncol(x, "d13C_VPDB").mean()))
        ind["d18O_법랑질평균VSMOW"] = ind["ID"].map(g.apply(lambda x: round(VSMOW(ncol(x, "d18O_VPDB").mean()), 2)))
    if len(ind):
        ind = ind.dropna(axis=1, how="all")
        out["gis"] = {"cols": list(ind.columns), "rows": ind.astype(object).where(ind.notna(), "").values.tolist()}
    t5 = forms.get("T05")
    if t5 is not None and len(t5):
        keep = [c for c in ("sample_id", "material", "taxon_or_part", "lat", "lon", "elev_m", "Sr8786", "Sr_2se", "d18O_VSMOW", "d34S_VCDT", "use_for", "qc_flag") if c in t5.columns]
        d = ok_rows(t5)
        d = d[col(d, "use_for").astype(str).str.strip().isin(["isoscape", "both"])][keep].rename(columns={"sample_id": "지점명", "lat": "위도", "lon": "경도", "elev_m": "고도", "material": "시료"})
        out["iso"] = {"cols": list(d.columns), "rows": d.astype(object).where(d.notna(), "").values.tolist()}
    t9 = forms.get("T09")
    if t9 is not None and len(t9):
        k = t9[col(t9, "keep").astype(str).str.strip() == "Y"]
        sp = col(k, "species").astype(str).value_counts()
        target = sp.index[0] if len(sp) else ""
        pres = k[["occ_id", "species", "lat", "lon"] + [c for c in ("coord_unc_m", "year", "basis", "source", "dataset_doi") if c in k.columns]].rename(columns={"lat": "위도", "lon": "경도", "species": "종"})
        n = int(sp.iloc[0]) if len(sp) else 0
        settings = [["항목", "값", "설명"], ["분석대상", target, "T09 keep = Y에서 가장 많은 종"], ["출현시트", "출현지점", "T09 keep = Y"],
                    ["거르기열", "종" if len(sp) > 1 else "", ""], ["거르기값", target if len(sp) > 1 else "", ""],
                    ["모형", "MaxEnt", ""], ["특성", sdm_features(n), f"출현점 {n}개 → R6 규칙 (<10 l, 10–14 lq, 15–79 lqh, ≥80 전부)"],
                    ["베타", 1, "RM 0.5–4를 바꿔 비교하세요"], ["배경수", 10000, "R6"], ["교차검증방식", "공간블록", "R6 블록 CV"], ["기준값", "10%누락", ""]]
        out["sdm"] = {"출현지점": [list(pres.columns)] + pres.astype(object).where(pres.notna(), "").values.tolist(), "설정": settings}
    return out


# ----------------------------------------------------------------------------- workbench call
def run(payload: dict, lang: str = "ko") -> dict:
    forms = load(payload.get("tables") or {})
    if not forms:
        raise ValueError(tr(lang, "양식(S00, T01–T13)을 찾지 못했습니다. 파일·시트 이름이 S00, T01 … 로 시작하거나 머리글이 양식의 영문 열 이름이어야 합니다.",
                            "No forms (S00, T01–T13) found: file or sheet names should start with S00, T01 …, or headers should be the form's English field names."))
    probs = validate(forms, lang, payload.get("tables"))
    lvl = probs.iloc[:, 6] if len(probs) else pd.Series(dtype=str)
    counts = pd.DataFrame([[c, SPEC[c][0], len(forms[c]), int(((probs.iloc[:, 0] == c) & (lvl == "error")).sum()) if len(probs) else 0,
                            int(((probs.iloc[:, 0] == c) & (lvl == "warning")).sum()) if len(probs) else 0] for c in sorted(forms)],
                          columns=[tr(lang, "양식", "form"), tr(lang, "이름", "name"), tr(lang, "행", "rows"), tr(lang, "오류", "errors"), tr(lang, "경고", "warnings")])
    synthetic = bool(payload.get("synthetic")) or any(re.search(r"SYNTHETIC|가상", str(n), re.I) for n in (payload.get("tables") or {}))
    out = {"tables": {"forms_counts": table(tr(lang, "양식별 행 수와 문제 수", "Rows and problems per form"), counts),
                      "forms_problems": table(tr(lang, "양식 점검 결과 (행 = 엑셀 행 번호)", "Form check (row = spreadsheet row)"), probs,
                                              tr(lang, "오류(error)는 고쳐야 할 것, 경고(warning)는 확인할 것, 정보(info)는 참고. 값은 지우지 않고 qc_flag로 표시하는 것이 규칙입니다.",
                                                 "Errors must be fixed, warnings checked. Bad values are flagged with qc_flag, not deleted."))},
           "figures": {}, "synthetic": synthetic}
    n_err = int((lvl == "error").sum()) if len(probs) else 0
    n_warn = int((lvl == "warning").sum()) if len(probs) else 0
    findings = [tr(lang, f"양식 {len(forms)}개({', '.join(sorted(forms))}), 오류 {n_err}건, 경고 {n_warn}건.", f"{len(forms)} forms ({', '.join(sorted(forms))}), {n_err} errors, {n_warn} warnings.")]
    try:
        cs, cnotes = to_chronoscape(forms, synthetic, lang)
        out["chronoscape"] = {n: [list(map(str, d.columns))] + d.astype(object).where(d.notna(), "").values.tolist() for n, d in cs.items()}
        findings += cnotes
    except ValueError as exc:
        findings.append(str(exc))
    out.update(to_workbench(forms, lang))
    if "gis" in out:
        findings.append(tr(lang, f"공간 탭 표: 개체 {len(out['gis']['rows'])}행 (T02 + T01 좌표).", f"GIS table: {len(out['gis']['rows'])} rows (T02 at T01 sites)."))
    if "iso" in out:
        findings.append(tr(lang, f"아이소스케이프 탭 표: 기준시료 {len(out['iso']['rows'])}행 (T05).", f"Isoscape table: {len(out['iso']['rows'])} baseline rows (T05)."))
    if "sdm" in out:
        findings.append(tr(lang, f"SDM 작업대: 출현점 {len(out['sdm']['출현지점']) - 1}개 (T09 keep = Y).", f"SDM workbench: {len(out['sdm']['출현지점']) - 1} presences (T09 keep = Y)."))
    out["summary"] = {"methods": tr(lang, "양식 규격의 필드 규격·코드표·QC 기준으로 각 양식의 필수 열, 형식·범위, 코드값, 열쇠 중복과 참조, 계산열, 열 사이 규칙을 점검했다. "
                                          "δ18O VSMOW 환산은 Brand et al. (2014)의 식(1.03092 × VPDB + 30.92)을 썼다.",
                                          "Each form was checked against the field specification, code lists and QC rules: required columns, types and ranges, codes, keys, computed columns and cross-column rules."),
                      "findings": findings}
    return out
