#!/usr/bin/env python3
"""Write workbench/docs/references.md from workbench/py/wb_cite.py (the single source of the reference list)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "workbench", "py"))
import wb_cite  # noqa: E402


def render() -> str:
    ko, en = wb_cite.catalogue("ko"), wb_cite.catalogue("en")
    out = ["# 참고문헌 · References", "",
           f"워크벤치 {wb_cite.VERSION}이 쓰는 모형·프로그램·방법·자료의 문헌입니다. 이 파일은 `workbench/py/wb_cite.py`에서 자동으로 만듭니다(`python scripts/make_references.py`).", "",
           "## 인용 안내 · Citation notices", ""]
    for a, b in zip(ko["notices"], en["notices"]):
        out += [f"- {a}", f"  - {b}"]
    for gk, ge in zip(ko["groups"], en["groups"]):
        out += ["", f"## {gk['title']} · {ge['title']}", ""]
        out += [f"- {r}" for r in gk["refs"]]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    path = os.path.join(ROOT, "workbench", "docs", "references.md")
    open(path, "w", encoding="utf8").write(render())
    print(path)
