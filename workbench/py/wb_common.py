"""Shared helpers for the workbench analysis modules (run in Pyodide and in CPython tests).

Every analysis function takes ``records`` (a list of row dicts, as SheetJS produces) and an
``opts`` dict, and returns a JSON-serialisable dict::

    {"tables": {key: {"title", "columns", "rows", "note"}},
     "figures": {key: {"title", "svg"}},
     "notes": [str], "data": {...}}

Figures are kept in ``FIGURES`` so they can be exported again as PNG/PDF at print resolution.
"""

from __future__ import annotations

import base64
import io
import math
import os
from typing import Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

FIGURES: Dict[str, "plt.Figure"] = {}

# Categorical palette (validated for colour-vision deficiency and contrast on white).
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948",
           "#5c5b57", "#00a0b0"]
INK, INK2, MUTED, GRID = "#1a1b1d", "#4f4e4a", "#807e77", "#e2e0d9"

_FONT_READY = False


def setup_matplotlib(font_path: Optional[str] = None) -> str:
    """Register a Korean-capable font (NanumGothic in the browser) and the house style."""
    global _FONT_READY
    family = "DejaVu Sans"
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [font_path] if font_path else []
    candidates += [os.path.join(here, "NanumGothic-Regular.ttf"), os.path.join(here, "..", "fonts", "NanumGothic-Regular.ttf"),
                   "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"]
    for p in candidates:
        if p and os.path.exists(p):
            font_manager.fontManager.addfont(p)
            family = font_manager.FontProperties(fname=p).get_name()
            break
    else:
        names = {f.name for f in font_manager.fontManager.ttflist}
        for n in ("NanumGothic", "Noto Sans CJK KR", "Noto Sans KR", "Malgun Gothic", "AppleGothic"):
            if n in names:
                family = n
                break
    plt.rcParams.update({
        "font.family": [family, "DejaVu Sans"], "axes.unicode_minus": False, "svg.fonttype": "none",
        "pdf.fonttype": 42, "font.size": 9.5, "axes.titlesize": 10.5, "axes.labelsize": 9.5,
        "axes.edgecolor": "#c4c1b7", "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.7, "axes.axisbelow": True, "figure.dpi": 100, "savefig.bbox": "tight",
        "legend.frameon": False, "legend.fontsize": 8.5,
    })
    _FONT_READY = True
    return family


# ----------------------------------------------------------------------------- labels
LABELS = {
    "ko": {
        "n": "n", "mean": "평균", "sd": "표준편차", "se": "표준오차", "median": "중앙값", "q1": "1사분위",
        "q3": "3사분위", "iqr": "IQR", "min": "최솟값", "max": "최댓값", "cv": "변동계수(%)", "skew": "왜도",
        "kurt": "첨도", "shapiro_w": "Shapiro W", "shapiro_p": "Shapiro p", "variable": "변수", "group": "집단",
        "all": "전체", "test": "검정", "statistic": "통계량", "df": "자유도", "p": "p", "effect": "효과크기",
        "effect_value": "효과크기 값", "sig": "유의(α)", "yes": "예", "no": "아니오", "pair": "비교",
        "diff": "평균 차이", "p_adj": "보정 p", "method": "방법", "r": "r", "component": "주성분",
        "eigen": "고윳값", "var_pct": "설명분산(%)", "cum_pct": "누적(%)", "recommend": "권장",
        "level": "수준", "note": "비고",
    },
    "en": {
        "n": "n", "mean": "Mean", "sd": "SD", "se": "SE", "median": "Median", "q1": "Q1", "q3": "Q3",
        "iqr": "IQR", "min": "Min", "max": "Max", "cv": "CV (%)", "skew": "Skewness", "kurt": "Kurtosis",
        "shapiro_w": "Shapiro W", "shapiro_p": "Shapiro p", "variable": "Variable", "group": "Group",
        "all": "All", "test": "Test", "statistic": "Statistic", "df": "df", "p": "p", "effect": "Effect size",
        "effect_value": "Effect value", "sig": "Significant (α)", "yes": "yes", "no": "no", "pair": "Pair",
        "diff": "Mean difference", "p_adj": "Adjusted p", "method": "Method", "r": "r", "component": "Component",
        "eigen": "Eigenvalue", "var_pct": "Variance (%)", "cum_pct": "Cumulative (%)", "recommend": "Recommended",
        "level": "Level", "note": "Note",
    },
}


def L(lang: str, key: str) -> str:
    return LABELS.get(lang, LABELS["ko"]).get(key, key)


def tr(lang: str, ko: str, en: str) -> str:
    return en if lang == "en" else ko


def pretty_var(name: str) -> str:
    """Typeset isotope column names (d13C -> δ¹³C) for axis labels."""
    sup = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
    low = name.strip()
    for el in ("C", "N", "O", "S", "H", "Sr", "Ca", "Zn", "Mg"):
        for pre in ("d", "δ", "D"):
            if low.lower().startswith(pre.lower()) and low[len(pre):].rstrip("‰ ()").rstrip().endswith(el):
                mass = low[len(pre):].rstrip("‰ ()").rstrip()[:-len(el)]
                if mass.isdigit():
                    return f"δ{mass.translate(sup)}{el} (‰)"
    if low.replace(" ", "").lower() in ("87sr/86sr", "87sr86sr", "sr87/sr86"):
        return "⁸⁷Sr/⁸⁶Sr"
    return name


# ----------------------------------------------------------------------------- data
def to_frame(records: List[dict]) -> pd.DataFrame:
    df = pd.DataFrame(records or [])
    df.columns = [str(c).strip() for c in df.columns]
    return df


def numeric(series: pd.Series) -> pd.Series:
    if series.dtype.kind in "if":
        return series.astype(float)
    s = series.astype(str).str.strip().str.replace(",", "", regex=False).replace({"": None, "nan": None, "NaN": None, "-": None})
    return pd.to_numeric(s, errors="coerce")


def clean(v):
    """JSON-safe scalar."""
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if not math.isfinite(f) else f
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    return v


def table(title: str, df: pd.DataFrame, note: str = "") -> dict:
    return {"title": title, "columns": [str(c) for c in df.columns],
            "rows": [[clean(v) for v in row] for row in df.itertuples(index=False, name=None)], "note": note}


def fig_out(key: str, title: str, fig) -> dict:
    FIGURES[key] = fig
    buf = io.StringIO()
    fig.savefig(buf, format="svg")
    svg = buf.getvalue()
    i = svg.find("<svg")
    return {"title": title, "svg": svg[i:] if i >= 0 else svg}


def export_figure(key: str, fmt: str = "png", dpi: int = 300) -> str:
    """Base64 of a stored figure (png at `dpi`, pdf or svg)."""
    fig = FIGURES[key]
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=dpi)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def close_all(prefix: str = ""):
    """Close stored figures whose key starts with `prefix` (all figures when empty)."""
    for k in [k for k in FIGURES if k.startswith(prefix)]:
        plt.close(FIGURES.pop(k))


def colors_for(levels: Iterable) -> Dict:
    return {lv: PALETTE[i % len(PALETTE)] for i, lv in enumerate(levels)}


def fmt_p(p: Optional[float]) -> str:
    if p is None or not np.isfinite(p):
        return "–"
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def holm(pvals: List[float]) -> List[float]:
    p = np.asarray(pvals, dtype=float)
    m = np.isfinite(p)
    out = np.full_like(p, np.nan)
    idx = np.where(m)[0]
    if not len(idx):
        return out.tolist()
    order = idx[np.argsort(p[idx])]
    k = len(order)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (k - rank) * p[i]))
        out[i] = running
    return out.tolist()
