"""Snapshot of the Korea Heritage Service list API (국가유산청 국가유산 검색 OpenAPI) for the workbench.

The browser cannot call the API directly (no CORS), so a weekly GitHub Action writes
workbench/data/khs_heritage.json and the GIS tab reads it from the same site.
Usage: python scripts/fetch_khs.py [out.json]
"""
import json
import os
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date

API = "https://www.khs.go.kr/cha/SearchKindOpenapiList.do"
COLS = ["name", "hanja", "kind", "sido", "sigungu", "lat", "lon", "kdcd", "ctcd", "asno", "cancelled"]


def page(i, n=1000):
    for k in range(4):
        try:
            with urllib.request.urlopen(f"{API}?pageUnit={n}&pageIndex={i}", timeout=60) as r:
                return ET.fromstring(r.read())
        except Exception:
            if k == 3:
                raise
            time.sleep(5 * (k + 1))


def parse(root):
    g = lambda it, t: (it.findtext(t) or "").strip()
    rows = []
    for it in root.iter("item"):
        lat, lon = float(g(it, "latitude") or 0), float(g(it, "longitude") or 0)
        if not (32 < lat < 44 and 123 < lon < 132):  # 0/0 or outside Korea: no usable point
            continue
        rows.append([g(it, "ccbaMnm1"), g(it, "ccbaMnm2"), g(it, "ccmaName"), g(it, "ccbaCtcdNm"), g(it, "ccsiName"),
                     round(lat, 6), round(lon, 6), g(it, "ccbaKdcd"), g(it, "ccbaCtcd"), g(it, "ccbaAsno"), g(it, "ccbaCncl") == "Y"])
    return rows


def main(out="workbench/data/khs_heritage.json"):
    first = page(1)
    total = int(first.findtext("totalCnt") or 0)
    rows, i, root = parse(first), 1, first
    while i * 1000 < total:
        i += 1
        rows += parse(page(i))
    assert total > 1000 and rows, "unexpected API response"
    rows.sort(key=lambda r: (r[7], r[8], r[9]))
    try:
        if json.load(open(out, encoding="utf8"))["rows"] == rows:
            print(out, "unchanged"); return
    except (OSError, ValueError, KeyError):
        pass
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf8") as f:
        json.dump({"source": "국가유산청 국가유산 검색 OpenAPI (khs.go.kr)", "api": API, "updated": date.today().isoformat(),
                   "total_api": total, "cols": COLS, "rows": rows}, f, ensure_ascii=False, separators=(",", ":"))
    print(out, len(rows), "of", total)


if __name__ == "__main__":
    main(*sys.argv[1:])
