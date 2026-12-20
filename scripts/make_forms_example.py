#!/usr/bin/env python3
"""Synthetic data forms S00 and T01–T13 for testing the form import (every value is simulated; nothing is a real site).

    python scripts/make_forms_example.py [out_dir]     -> CSV files (UTF-8 with BOM) and forms_SYNTHETIC.zip
"""
import csv
import io
import math
import os
import sys
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "workbench", "examples", "forms_SYNTHETIC")
rng = np.random.default_rng(20)
VS = lambda x: round(1.03092 * x + 30.92, 2)
SYN = "SYNTHETIC"

sites = [("SYA", "가상유적 A (김해 일대)", "김해시", "가야 전기", 1900, 1650, 128.8810, 35.2330, "패총"),
         ("SYB", "가상유적 B (함안 일대)", "함안군", "가야 후기", 1650, 1400, 128.4060, 35.2720, "주거지"),
         ("SYC", "가상유적 C (창원 일대)", "창원시", "원삼국 후기", 2100, 1900, 128.6500, 35.1600, "패총")]
T01 = [["site_code", "site_name", "sigungu", "period", "date_from_BP", "date_to_BP", "lon", "lat", "coord_source", "coord_unc_m", "elev_m", "site_type", "report_ref", "notes", "CE_from", "coord_check"]]
for c, n, g, p, a, b, lo, la, ty in sites:
    T01.append([c, n, g, p, a, b, lo, la, "추정", 250, round(rng.uniform(5, 40), 1), ty, "", SYN, 1950 - a, "OK"])

T02 = [["specimen_id", "site_code", "context", "taxon", "taxon_ko", "element", "jaw", "side", "wear_stage", "age_class", "sampling", "crown_height_mm", "paired_id", "photo_id", "storage", "notes"]]
taxa = [("Bos taurus", "소"), ("Sus scrofa", "돼지"), ("Cervus nippon", "꽃사슴")]
specs = []
for c, *_ in sites:
    for k in range(1, 4):
        tx = taxa[(k - 1) % 3]
        sid = f"{c}-E-{k:03d}"
        specs.append((sid, c, tx))
        T02.append([sid, c, f"패각층 {k}", tx[0], tx[1], "M2", "mand", "L", "c", "성체", "enamel_seq", round(rng.uniform(38, 52), 1), f"{c}-D-{k:03d}" if k == 1 else "", f"P-{sid}", "", SYN])
    T02.append([f"{c}-D-001", c, "패각층 1", taxa[0][0], taxa[0][1], "M1", "mand", "L", "c", "성체", "dentine_seq", "", f"{c}-E-001", "", "", SYN])

T03 = [["sample_id", "specimen_id", "seq_no", "dist_ERJ_mm", "band_width_mm", "mass_mg", "d13C_VPDB", "d13C_sd", "d18O_VPDB", "d18O_sd", "lab", "run_id", "std_used", "qc_flag", "qc_note", "d18O_VSMOW"]]
T12 = [["specimen_id", "isotope", "n_points", "M_mean", "A_amp", "X_period_mm", "x0_mm", "R2", "RMSE", "A_corrected", "fit_ok", "crown_height_mm", "x0_ratio"]]
crown = {r[0]: r[11] for r in T02[1:]}
for sid, c, tx in specs:
    top, X, x0 = crown[sid], rng.uniform(32, 40), rng.uniform(5, 30)
    dists = np.linspace(top - 2, 2, 12)
    M = -6.0 + (0.6 if c == "SYB" else 0)
    for j, dd in enumerate(dists):
        o = M + 1.6 * math.cos(2 * math.pi * (dd - x0) / X) + rng.normal(0, 0.15)
        T03.append([f"{sid}-{j + 1:02d}", sid, j + 1, round(dd, 1), 1.0, round(rng.uniform(1.5, 3), 2), round(-12 + rng.normal(0, 0.4), 2), 0.05, round(o, 2), 0.06,
                    "가상 실험실", "RUN-01", "IAEA-603; NBS18", "pass", "", VS(round(o, 2))])
    T12.append([sid, "d18O", 12, round(M, 2), 1.6, round(X, 1), round(x0, 1), 0.92, 0.17, "", "Y", top, round(x0 / X, 2)])

T04 = [["sample_id", "specimen_id", "inc_no", "inc_from_mm", "inc_to_mm", "method", "est_age_from_yr", "est_age_to_yr", "age_ref", "d13C_VPDB", "d15N_AIR", "d34S_VCDT", "C_pct", "N_pct", "S_pct", "yield_pct",
        "lab", "run_id", "qc_flag", "CN_atomic", "CS_atomic", "NS_atomic", "QC_auto"]]
for c, *_ in sites:
    for j in range(8):
        C, N, S = round(rng.uniform(41, 44), 1), round(rng.uniform(14.8, 15.8), 1), round(rng.uniform(0.18, 0.24), 2)
        cn, cs, ns = round(C / N * 14.007 / 12.011, 2), round(C / S * 32.06 / 12.011), round(N / S * 32.06 / 14.007)
        T04.append([f"{c}-D-001-{j + 1:02d}", f"{c}-D-001", j + 1, j, j + 1, "Beaumont M1", round(j * 0.25, 2), round((j + 1) * 0.25, 2), "가상 형성표",
                    round(-21 + 0.2 * j + rng.normal(0, .2), 2), round(9 - 0.4 * j + rng.normal(0, .2), 2), round(8 + rng.normal(0, .5), 1), C, N, S, round(rng.uniform(3, 9), 1),
                    "가상 실험실", "RUN-02", "pass", cn, cs, ns, "OK" if 2.9 <= cn <= 3.6 else "확인"])

T05 = [["sample_id", "material", "taxon_or_part", "collect_date", "lon", "lat", "coord_unc_m", "elev_m", "geology_code", "dist_coast_km", "Sr8786", "Sr_2se", "Sr_ppm", "d18O_VSMOW", "d34S_VCDT",
        "use_for", "lab", "qc_flag", "notes", "coord_check"]]
for k in range(60):
    lo, la = rng.uniform(128.2, 129.1), rng.uniform(35.0, 35.5)
    T05.append([f"REF-Sr-{k + 1:03d}", "plant", "잎", "2025-05-20", round(lo, 5), round(la, 5), 30, "", "", "", round(0.7085 + 0.0035 * (lo - 128.2) / 0.9 + rng.normal(0, 0.0002), 5), 0.00001, "",
                "", "", "validation" if k % 6 == 0 else "isoscape", "가상 실험실", "pass", SYN, "OK"])
for k in range(20):
    lo, la = rng.uniform(128.2, 129.1), rng.uniform(35.0, 35.5)
    T05.append([f"REF-O-{k + 1:03d}", "water", "하천수", "2025-06-10", round(lo, 5), round(la, 5), 30, "", "", "", "", "", "", round(-7.2 - 0.9 * (la - 35.0) + rng.normal(0, 0.2), 2), "",
                "isoscape", "가상 실험실", "pass", SYN, "OK"])

T06 = [["station_id", "station_name", "type", "lon", "lat", "elev_m", "date_from", "date_to", "aggregation", "n_samples", "precip_mm", "d18O_VSMOW", "d2H_VSMOW", "source", "source_id", "notes", "d_excess"]]
cyc = [1.2, 1.5, 1.6, 1.4, 1.2, 0.2, -1.0, -2.2, -2.0, -1.0, -0.4, 0.4]
amt = [25, 35, 60, 90, 110, 170, 300, 280, 160, 60, 40, 20]
for k in range(8):
    lo, la, el = rng.uniform(128.2, 129.1), rng.uniform(35.0, 35.5), rng.uniform(5, 400)
    base = -7.0 - 0.8 * (la - 35.0) - 0.002 * el
    vals = []
    for m in range(12):
        o = round(base + cyc[m] + rng.normal(0, 0.3), 2)
        h = round(8 * o + 10 + rng.normal(0, 1), 1)
        a = round(amt[m] * rng.uniform(0.8, 1.2), 1)
        vals.append((o, a))
        last = 31 if m + 1 in (1, 3, 5, 7, 8, 10, 12) else 30 if m + 1 != 2 else 28
        T06.append([f"SYN-P{k + 1:02d}", f"가상 관측소 {k + 1}", "precip", round(lo, 5), round(la, 5), round(el), f"2019-{m + 1:02d}-01", f"2019-{m + 1:02d}-{last}", "monthly", 1, a, o, h, SYN, "SRC01", "", round(h - 8 * o, 1)])
    w = round(sum(o * a for o, a in vals) / sum(a for _, a in vals), 2)
    h = round(8 * w + 10, 1)
    T06.append([f"SYN-P{k + 1:02d}", f"가상 관측소 {k + 1}", "precip", round(lo, 5), round(la, 5), round(el), "2019-01-01", "2019-12-31", "annual_wmean", 12, round(sum(a for _, a in vals), 1), w,
                h, SYN, "SRC01", "", round(h - 8 * w, 1)])
for k in range(15):
    lo, la = rng.uniform(128.2, 129.1), rng.uniform(35.0, 35.5)
    o = round(-7.6 - 0.8 * (la - 35.0) + rng.normal(0, 0.2), 2)
    h = round(8 * o + 11, 1)
    T06.append([f"SYN-G{k + 1:02d}", f"가상 관정 {k + 1}", "ground", round(lo, 5), round(la, 5), round(rng.uniform(5, 200)), "2020-04-01", "2020-04-01", "single", 1, "", o, h, SYN, "SRC01", "", round(h - 8 * o, 1)])

T07 = [["specimen_id", "isotope", "measured", "measured_scale", "analytical_sd", "summary", "conv_eq", "converted_value", "conv_sd", "include", "notes"]]
for sid, c, tx in specs:
    lo = {s[0]: s[6] for s in sites}[c]
    sr = round(0.7085 + 0.0035 * (lo - 128.2) / 0.9 + rng.normal(0, 0.0003), 5)
    T07.append([sid, "Sr8786", sr, "ratio", 0.00001, "법랑질 전체(bulk)", "none", sr, 0.0003, "Y", SYN])
    o = round(np.mean([r[8] for r in T03[1:] if r[1] == sid]), 2)
    T07.append([sid, "d18O", o, "VPDB", 0.06, "순차 평균", "미정", "", "", "N", "종별 변환식 결정 전"])

T08 = [["slice_id", "time_bp", "from_bp", "to_bp", "dataset", "model", "variable", "unit", "scale_offset", "delta_type", "baseline", "file_name", "source_id", "CE"],
       ["S1700", 1700, 1900, 1400, "CHELSA-TraCE21k", "", "tas", "°C", "x 0.1 − 273.15", "additive", "CHELSA 1981–2010", "SYNTHETIC_tas_-17.tif", "SRC02", 250],
       ["S1700", 1700, 1900, 1400, "CHELSA-TraCE21k", "", "pr", "mm", "x 0.1", "ratio", "CHELSA 1981–2010", "SYNTHETIC_pr_-17.tif", "SRC02", 250]]

T09 = [["occ_id", "species", "lon", "lat", "coord_unc_m", "year", "basis", "source", "dataset_doi", "license", "keep", "drop_reason", "thin_group", "unc_check"]]
for k in range(40):
    lo, la = rng.uniform(128.2, 129.1), rng.uniform(35.05, 35.5)
    unc = int(rng.choice([30, 100, 250, 2000])) if k % 10 == 0 else int(rng.choice([30, 100, 250]))
    yr = int(rng.integers(1990, 2025))
    keep = "N" if unc > 1000 else "Y"
    T09.append([f"OCC-{k + 1:04d}", "Sus scrofa", round(lo, 5), round(la, 5), unc, yr, "HUMAN_OBSERVATION", "GBIF", "10.0000/SYNTHETIC", "CC BY", keep, "불확도 > 1 km" if keep == "N" else "", "",
                "OK" if unc <= 1000 else "1 km 초과"])

T10 = [["layer_id", "variable", "description", "source_id", "unit", "layer_type", "orig_res", "orig_crs", "target_res_m", "resample", "nodata", "time", "file_name", "r_max_with", "keep"],
       ["L01", "elev", "고도", "SRC03", "m", "continuous", "30 m", "EPSG:4326", 30, "bilinear", -9999, "현재", "SYNTHETIC_elev_5179.tif", "", "Y"],
       ["L02", "bio1", "연평균기온", "SRC02", "°C", "continuous", "1 km", "EPSG:4326", 1000, "bilinear", -9999, "현재", "SYNTHETIC_bio1_5179.tif", "", "Y"],
       ["L03", "geology", "지질", "SRC03", "코드", "categorical", "1:250,000", "EPSG:5186", 1000, "near", -9999, "현재", "SYNTHETIC_geol_5179.tif", "", "Y"]]
T11 = [["run_id", "site_code", "dem_file", "dem_res_m", "algorithm", "walk_coeff", "lambda", "barrier", "coast_scenario", "time_limit_h", "output_file", "area_km2", "time_limit_s"],
       ["RUN01", "SYA", "SYNTHETIC_dem_5179.tif (DSM)", 30, "r.walk", "0.72,6.0,1.9998,-1.9998", 1, "바다", "현재", 2, "SYNTHETIC_SYA_2h.tif", "", 7200],
       ["RUN02", "SYA", "SYNTHETIC_dem_5179.tif (DSM)", 30, "r.walk", "0.72,6.0,1.9998,-1.9998", 1, "바다", "현재", 4, "SYNTHETIC_SYA_4h.tif", "", 14400]]
T13 = [["layer_id", "recipe", "file_name", "meaning", "normalization", "weight_A", "weight_B", "weight_C", "notes"],
       ["I1", "R4", "SYNTHETIC_assign.tif", "할당 확률", "sum1", 0.5, 0.34, 0.6, ""],
       ["I2", "R6", "SYNTHETIC_sdm.tif", "서식 적합도", "minmax", 0.3, 0.33, 0.2, ""],
       ["I3", "R7", "SYNTHETIC_catch.tif", "4시간 집수역", "minmax", 0.2, 0.33, 0.2, ""]]
S00 = [["source_id", "name", "url", "version", "download_date", "license", "citation_doi", "format", "crs", "resolution", "scale_offset", "files", "terms_notes"],
       ["SRC01", "가상 물 동위원소 자료", "https://example.org/synthetic", "SYNTHETIC", "2026-12-20", "미상", "", "CSV", "EPSG:4326", "", "", "T06", "가상 자료"],
       ["SRC02", "CHELSA-TraCE21k (예시 항목)", "https://chelsa-climate.org", "1.0", "2026-12-20", "CC BY", "10.5194/cp-19-439-2023", "GeoTIFF", "EPSG:4326", "30 arcsec", "x 0.1", "*_-17.tif", "가상 파일 이름"],
       ["SRC03", "가상 DEM·지질", "https://example.org/synthetic", "SYNTHETIC", "2026-12-20", "미상", "", "GeoTIFF", "EPSG:5186", "30 m", "", "SYNTHETIC_*.tif", "가상 자료"]]

FORMS = {"S00_자료원기록": S00, "T01_유적지점": T01, "T02_시료대장": T02, "T03_법랑질순차": T03, "T04_상아질순차": T04, "T05_기준시료": T05, "T06_물동위원소": T06,
         "T07_할당대상": T07, "T08_고기후단면": T08, "T09_출현점": T09, "T10_환경층목록": T10, "T11_이동비용실행": T11, "T12_치아곡선적합": T12, "T13_통합가중치": T13}

os.makedirs(OUT, exist_ok=True)
zbuf = io.BytesIO()
with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
    for name, rows in FORMS.items():
        s = io.StringIO()
        csv.writer(s, lineterminator="\n").writerows(rows)
        data = ("\ufeff" + s.getvalue()).encode("utf-8")
        with open(os.path.join(OUT, f"{name}_SYNTHETIC.csv"), "wb") as f:
            f.write(data)
        z.writestr(f"{name}_SYNTHETIC.csv", data)
with open(os.path.join(OUT, "..", "forms_SYNTHETIC.zip"), "wb") as f:
    f.write(zbuf.getvalue())
print(len(FORMS), "forms ->", os.path.abspath(OUT))
