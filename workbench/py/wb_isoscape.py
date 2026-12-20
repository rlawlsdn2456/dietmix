"""Isoscapes: spatial interpolation of isotope values with significance and validation.

run(records, opts) with opts:
    lat, lon, value          column names
    method                   "ok" (ordinary kriging) | "uk" (universal kriging, linear drift) | "idw"
    model                    "auto" | "spherical" | "exponential" | "gaussian"
    nugget, sill, range_km   optional manual variogram parameters (sill = nugget + partial sill)
    nlags, maxlag_frac       empirical variogram lags (12) and maximum lag as a fraction of the largest distance (0.5)
    idw_power, neighbors     IDW power (2) and the number of neighbours (all points when 0)
    ncols, pad               grid columns (120) and padding around the points (0.08 of the extent)
    mask                     "hull" (convex hull + buffer) | "land" (basemap coast) | "none"
    buffer_km                buffer around the hull (50)
    perms                    permutations for Moran's I and the variogram envelope (499)
    basemap                  optional GeoJSON FeatureCollection (lon/lat) for coastlines and the land mask
    lang                     "ko" | "en"

Distances are computed in kilometres on a local azimuthal-equidistant approximation around the
centroid (x = R·Δλ·cos φ0, y = R·Δφ), accurate to a few per cent over regional (< ~1500 km) extents.
"""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import optimize, stats
from scipy.spatial import ConvexHull, cKDTree

import matplotlib.pyplot as plt
from matplotlib.path import Path

from wb_common import (INK2, MUTED, fig_out, iso_info, numeric, pretty_var, set_lang, table, to_frame, tr)

R_EARTH = 6371.0088
MODELS = ("spherical", "exponential", "gaussian")


# ----------------------------------------------------------------------------- isotopes and coordinates
# Which isotope / material the value column holds. Sets the label, unit, decimals and interpretation notes.
ISOTOPES = {
    "d18O_water": {"ko": "δ¹⁸O 물(강수·지하수)", "en": "δ¹⁸O water (precipitation, groundwater)", "unit": "‰ VSMOW", "dec": 2},
    "d18O_carb": {"ko": "δ¹⁸O 탄산염(법랑질·뼈 인회석)", "en": "δ¹⁸O carbonate (enamel, bone apatite)", "unit": "‰ VPDB", "dec": 2},
    "d18O_phos": {"ko": "δ¹⁸O 인산염(법랑질·뼈)", "en": "δ¹⁸O phosphate (enamel, bone)", "unit": "‰ VSMOW", "dec": 2},
    "d13C_coll": {"ko": "δ¹³C 콜라겐", "en": "δ¹³C collagen", "unit": "‰ VPDB", "dec": 2},
    "d13C_carb": {"ko": "δ¹³C 탄산염(법랑질·뼈 인회석)", "en": "δ¹³C carbonate (enamel, bone apatite)", "unit": "‰ VPDB", "dec": 2},
    "d15N_coll": {"ko": "δ¹⁵N 콜라겐", "en": "δ¹⁵N collagen", "unit": "‰ AIR", "dec": 2},
    "d34S_coll": {"ko": "δ³⁴S 콜라겐", "en": "δ³⁴S collagen", "unit": "‰ VCDT", "dec": 2},
    "d2H_water": {"ko": "δ²H 물", "en": "δ²H water", "unit": "‰ VSMOW", "dec": 1},
    "sr": {"ko": "⁸⁷Sr/⁸⁶Sr", "en": "⁸⁷Sr/⁸⁶Sr", "unit": "", "dec": 5},
}
ISO_NOTES = {
    "d13C_coll": ("콜라겐 δ¹³C는 주로 단백질 섭취원을 반영합니다. 지역 기저값 지도로 쓰려면 같은 종(예: 초식동물)·같은 조직만 넣으세요. 탄산염 δ¹³C와 섞지 마세요.",
                  "Collagen δ¹³C mainly reflects dietary protein. For a baseline map use one species (e.g. herbivores) and one tissue, and do not mix with carbonate δ¹³C."),
    "d13C_carb": ("탄산염(인회석) δ¹³C는 탄수화물·지방을 포함한 전체 식단을 반영하며 콜라겐 δ¹³C보다 대체로 높습니다. 법랑질과 뼈 인회석을 섞지 말고, 뼈 인회석은 속성변질 여부를 확인하세요.",
                  "Carbonate (apatite) δ¹³C reflects the whole diet and is usually higher than collagen δ¹³C. Do not mix enamel and bone apatite, and check bone apatite for diagenesis."),
    "d15N_coll": ("δ¹⁵N은 영양단계마다 약 3–5‰ 높아지므로 사람·육식동물·초식동물을 섞으면 공간 차이가 아니라 식단 차이가 지도에 나타납니다. 같은 종·같은 영양단계만 보간하세요.",
                  "δ¹⁵N rises by about 3–5‰ per trophic level; mixing humans, carnivores and herbivores maps diet, not place. Interpolate one species or trophic level only."),
    "d18O_carb": ("탄산염 δ¹⁸O(VPDB)는 음용수 δ¹⁸O로 변환해 강수 아이소스케이프와 비교할 수 있지만, 변환식의 예측오차가 ±1‰ 이상이라는 점을 함께 보고하세요(Pollard et al. 2011).",
                  "Carbonate δ¹⁸O (VPDB) can be converted to drinking water to compare with precipitation isoscapes; report the conversion error of ±1‰ or more (Pollard et al. 2011)."),
    "d18O_phos": ("인산염 δ¹⁸O는 음용수로 변환할 수 있습니다(Daux et al. 2008). 변환식의 오차를 함께 보고하세요.",
                  "Phosphate δ¹⁸O can be converted to drinking water (Daux et al. 2008); report the conversion error."),
    "sr": ("⁸⁷Sr/⁸⁶Sr 기저 지도는 생물이 이용 가능한 Sr(식물·토양 침출액·소형 동물)로 만드는 것이 좋습니다. 지질도와 함께 해석하세요.",
           "Build ⁸⁷Sr/⁸⁶Sr baselines from bioavailable Sr (plants, soil leachates, small animals) and read them with the geological map."),
}
# Conversions: (label key, function, citation)
CONVERSIONS = {
    "carb_vsmow": ("δ¹⁸O 탄산염 (‰ VSMOW)", "δ¹⁸O carbonate (‰ VSMOW)", lambda x: 1.03092 * x + 30.92,
                   "VPDB→VSMOW: δ = 1.03092 × δ(VPDB) + 30.92 (Brand et al. 2014, IUPAC)"),
    "carb_dw": ("추정 음용수 δ¹⁸O (‰ VSMOW)", "estimated drinking-water δ¹⁸O (‰ VSMOW)", lambda x: 1.590 * (1.03092 * x + 30.92) - 48.634,
                "δ¹⁸O(dw) = 1.590 × δ¹⁸O(carbonate, VSMOW) − 48.634 (Chenery et al. 2012); VPDB→VSMOW (Brand et al. 2014)"),
    "phos_dw": ("추정 음용수 δ¹⁸O (‰ VSMOW)", "estimated drinking-water δ¹⁸O (‰ VSMOW)", lambda x: 1.54 * x - 33.72,
                "δ¹⁸O(dw) = 1.54 × δ¹⁸O(phosphate) − 33.72 (Daux et al. 2008)"),
}


def guess_isotope(col: str) -> str:
    info = iso_info(col) or {}
    el, mass, mat = info.get("element"), info.get("mass"), info.get("material")
    if info.get("ratio"):
        return "sr"
    if el == "O":
        return {"carbonate": "d18O_carb", "phosphate": "d18O_phos"}.get(mat, "d18O_water")
    if el == "C":
        return "d13C_carb" if mat == "carbonate" else "d13C_coll"
    if el == "N":
        return "d15N_coll"
    if el == "S":
        return "d34S_coll"
    if el == "H":
        return "d2H_water"
    return "other"


_HEMI_NEG = ("S", "W", "남위", "서경")
_DMS_NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")


def parse_coord(v) -> float:
    """One coordinate: 35.2287, '35°13'43.3\"N', '35 13 43.3', '북위 35도 13분 43초', '128:53:21.8E'."""
    if v is None:
        return float("nan")
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    s = str(v).strip()
    if re.fullmatch(r"[-+]?\d+,\d+", s):  # decimal comma: 35,2287
        s = s.replace(",", ".")
    if not s:
        return float("nan")
    nums = [float(x) for x in _DMS_NUM.findall(s)]
    if not nums:
        return float("nan")
    d = abs(nums[0]) + (nums[1] / 60 if len(nums) > 1 else 0) + (nums[2] / 3600 if len(nums) > 2 else 0)
    up = s.upper()
    neg = nums[0] < 0 or any(h in s for h in ("남위", "서경")) or bool(re.search(r"[0-9\"″'′°\s]([SW])\s*$", up)) or up.startswith(("S", "W"))
    return -d if neg else d


def parse_gps(v):
    """'lat, lon' as copied from Google Maps, or a DMS pair such as 35°13'43.3"N 128°53'21.8"E. Returns (lat, lon)."""
    if v is None:
        return float("nan"), float("nan")
    s = str(v).strip()
    if not s:
        return float("nan"), float("nan")
    parts = None
    if re.search(r"[°º'′\"″]|[NSEW]\s*$|북위|동경", s, re.I):
        k = re.search(r"(?<=[0-9\"″'′°\s])[NS](?=[\s,;]|$)", s, re.I)
        if k:
            parts = [s[:k.end()], s[k.end():]]
        elif "동경" in s or "서경" in s:
            i = s.find("동경") if "동경" in s else s.find("서경")
            parts = [s[:i], s[i:]]
    if parts is None:
        nums = _DMS_NUM.findall(s)
        if len(nums) == 2:
            parts = nums
        elif len(nums) in (4, 6):
            h = len(nums) // 2
            parts = [" ".join(nums[:h]), " ".join(nums[h:])]
        elif re.search(r"[;,]", s):
            parts = re.split(r"[;,]", s, maxsplit=1)
        else:
            return float("nan"), float("nan")
    lat, lon = parse_coord(parts[0]), parse_coord(parts[1].strip(" ,;"))
    return lat, lon


# ----------------------------------------------------------------------------- geometry
def project(lon, lat, lon0, lat0):
    x = R_EARTH * np.radians(np.asarray(lon) - lon0) * math.cos(math.radians(lat0))
    y = R_EARTH * np.radians(np.asarray(lat) - lat0)
    return x, y


def pairwise(xy: np.ndarray) -> np.ndarray:
    d = xy[:, None, :] - xy[None, :, :]
    return np.sqrt((d ** 2).sum(-1))


# ----------------------------------------------------------------------------- variogram
def variogram_model(name: str, h, nugget, psill, rng):
    h = np.asarray(h, float)
    rng = max(rng, 1e-9)
    if name == "spherical":
        r = np.where(h < rng, 1.5 * h / rng - 0.5 * (h / rng) ** 3, 1.0)
    elif name == "exponential":
        r = 1 - np.exp(-3 * h / rng)  # practical range
    elif name == "gaussian":
        r = 1 - np.exp(-3 * (h / rng) ** 2)
    else:
        raise ValueError(name)
    g = nugget + psill * r
    return np.where(h > 0, g, 0.0)


def empirical_variogram(D, z, nlags, maxlag):
    iu = np.triu_indices(len(z), 1)
    d = D[iu]
    sq = 0.5 * (z[:, None] - z[None, :])[iu] ** 2
    edges = np.linspace(0, maxlag, nlags + 1)
    idx = np.digitize(d, edges) - 1
    ok = (idx >= 0) & (idx < nlags)
    cnt = np.bincount(idx[ok], minlength=nlags).astype(float)
    gam = np.bincount(idx[ok], weights=sq[ok], minlength=nlags)
    hmean = np.bincount(idx[ok], weights=d[ok], minlength=nlags)
    with np.errstate(invalid="ignore", divide="ignore"):
        gam, hmean = gam / cnt, hmean / cnt
    return hmean, gam, cnt, (idx, ok, iu)


def fit_variogram(h, g, n, model, maxd, var_z):
    m = (n > 0) & np.isfinite(g)
    h, g, n = h[m], g[m], n[m]
    if len(h) < 3:
        return None

    def wsse(p):
        nug, ps, r = p
        mod = variogram_model(model, h, nug, ps, r)
        return np.sum(n / np.maximum(mod, 1e-12) ** 2 * (g - mod) ** 2)

    gmax = max(np.max(g), var_z)
    best = None
    for r0 in (0.25 * maxd, 0.5 * maxd, maxd):
        for f in (0.0, 0.2):
            x0 = [f * gmax, (1 - f) * gmax, r0]
            res = optimize.minimize(wsse, x0, method="L-BFGS-B",
                                    bounds=[(0, gmax), (1e-9 * gmax, 3 * gmax), (maxd * 0.01, maxd * 3)])
            if best is None or res.fun < best.fun:
                best = res
    nug, ps, r = best.x
    return {"model": model, "nugget": float(nug), "psill": float(ps), "range": float(r), "wsse": float(best.fun)}


# ----------------------------------------------------------------------------- spatial autocorrelation
def morans_i(z, W, perms, rng):
    z = np.asarray(z, float) - np.mean(z)
    s0 = W.sum()
    n = len(z)
    denom = (z @ z)
    if denom <= 0 or s0 <= 0:
        return float("nan"), float("nan"), float("nan")
    I = n / s0 * (z @ W @ z) / denom
    ei = -1.0 / (n - 1)
    sims = np.empty(perms)
    for k in range(perms):
        zp = rng.permutation(z)
        sims[k] = n / s0 * (zp @ W @ zp) / denom
    p = (np.sum(np.abs(sims - ei) >= abs(I - ei)) + 1) / (perms + 1)
    z_score = (I - sims.mean()) / sims.std(ddof=1) if sims.std(ddof=1) > 0 else float("nan")
    return float(I), float(z_score), float(p)


def knn_weights(xy, k):
    tree = cKDTree(xy)
    k = min(k, len(xy) - 1)
    _, idx = tree.query(xy, k=k + 1)
    W = np.zeros((len(xy), len(xy)))
    for i, row in enumerate(idx):
        for j in row[1:]:
            W[i, j] = 1.0
    W = np.maximum(W, W.T)
    return W / W.sum(1, keepdims=True)


# ----------------------------------------------------------------------------- interpolators
class Kriging:
    """Ordinary / universal kriging (covariance form) with a fitted or given variogram."""

    def __init__(self, xy, z, vg, drift=False, neighbors=None):
        self.xy, self.z, self.vg, self.drift = xy, z, vg, drift
        self.sill = vg["nugget"] + vg["psill"]
        self.n = len(z)
        self.neighbors = neighbors if neighbors and neighbors < self.n else None
        self.tree = cKDTree(xy)
        if self.neighbors is None:
            self.A = self._matrix(np.arange(self.n))
            self.Ainv = np.linalg.pinv(self.A)

    def cov(self, h):
        return self.sill - variogram_model(self.vg["model"], h, self.vg["nugget"], self.vg["psill"], self.vg["range"])

    def _F(self, xy):
        cols = [np.ones(len(xy))]
        if self.drift:
            cols += [xy[:, 0], xy[:, 1]]
        return np.column_stack(cols)

    def _matrix(self, idx):
        xy = self.xy[idx]
        C = self.cov(pairwise(xy))
        np.fill_diagonal(C, self.sill)
        F = self._F(xy)
        m = F.shape[1]
        return np.block([[C, F], [F.T, np.zeros((m, m))]])

    def _rhs(self, xy_d, xy0):
        d = np.sqrt(((xy_d[:, None, :] - xy0[None, :, :]) ** 2).sum(-1))
        c = self.cov(d)
        c[d == 0] = self.sill
        return np.vstack([c, self._F(xy0).T])

    def predict(self, xy0, chunk=1500):
        pred = np.empty(len(xy0))
        var = np.empty(len(xy0))
        for a in range(0, len(xy0), chunk):
            b = xy0[a:a + chunk]
            if self.neighbors is None:
                B = self._rhs(self.xy, b)
                W = self.Ainv @ B
                pred[a:a + chunk] = self.z @ W[:self.n]
                var[a:a + chunk] = self.sill - np.sum(W * B, axis=0)
            else:
                _, nb = self.tree.query(b, k=self.neighbors)
                for i, (pt, idx) in enumerate(zip(b, nb)):
                    A = self._matrix(idx)
                    rhs = self._rhs(self.xy[idx], pt[None, :])[:, 0]
                    w = np.linalg.lstsq(A, rhs, rcond=None)[0]
                    pred[a + i] = self.z[idx] @ w[:len(idx)]
                    var[a + i] = self.sill - w @ rhs
        return pred, np.maximum(var, 0)

    def loocv(self):
        """Leave-one-out predictions and kriging variances (Dubrule 1983 closed form for global kriging)."""
        if self.neighbors is None:
            zaug = np.concatenate([self.z, np.zeros(self.A.shape[0] - self.n)])
            diag = np.diag(self.Ainv)[:self.n]
            e = (self.Ainv @ zaug)[:self.n] / diag
            return self.z - e, 1.0 / diag
        pred, var = np.empty(self.n), np.empty(self.n)
        for i in range(self.n):
            _, nb = self.tree.query(self.xy[i], k=min(self.neighbors + 1, self.n))
            idx = np.array([j for j in np.atleast_1d(nb) if j != i])
            A = self._matrix(idx)
            rhs = self._rhs(self.xy[idx], self.xy[i][None, :])[:, 0]
            w = np.linalg.lstsq(A, rhs, rcond=None)[0]
            pred[i] = self.z[idx] @ w[:len(idx)]
            var[i] = self.sill - w @ rhs
        return pred, np.maximum(var, 1e-12)


class IDW:
    def __init__(self, xy, z, power=2.0, neighbors=None):
        self.xy, self.z, self.p = xy, z, power
        self.k = neighbors if neighbors and neighbors < len(z) else len(z)
        self.tree = cKDTree(xy)

    def _est(self, d, vals):
        exact = d < 1e-9
        w = 1.0 / np.maximum(d, 1e-9) ** self.p
        out = np.sum(w * vals, axis=1) / np.sum(w, axis=1)
        for i in np.where(exact.any(axis=1))[0]:  # a grid node on a data point takes that value
            out[i] = vals[i][exact[i]].mean()
        return out

    def predict(self, xy0, chunk=4000):
        out = np.empty(len(xy0))
        for a in range(0, len(xy0), chunk):
            d, idx = self.tree.query(xy0[a:a + chunk], k=self.k)
            d, idx = np.atleast_2d(d), np.atleast_2d(idx)
            out[a:a + chunk] = self._est(d, self.z[idx])
        return out, None

    def loocv(self):
        k = min(self.k + 1, len(self.z))
        d, idx = self.tree.query(self.xy, k=k)
        d, idx = d[:, 1:], idx[:, 1:]
        return self._est(d, self.z[idx]), None


def cv_metrics(z, pred, var=None):
    e = z - pred
    out = {"me": float(np.mean(e)), "mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))),
           "r2": float(1 - np.sum(e ** 2) / np.sum((z - z.mean()) ** 2)), "r": float(np.corrcoef(z, pred)[0, 1])}
    if var is not None:
        se = np.sqrt(var)
        out["mse_std"] = float(np.mean(e / se))
        out["rmsse"] = float(np.sqrt(np.mean((e / se) ** 2)))
    return out


# ----------------------------------------------------------------------------- masks
def basemap_rings(basemap):
    """Outer rings (lon, lat) from a GeoJSON FeatureCollection or the dietmix basemap
    ({"countries": [{"name", "ko", "rings": [[[lon, lat], ...], ...]}]})."""
    out = []
    if not basemap:
        return out
    for c in basemap.get("countries", []):
        rings = c.get("rings", [])
        if isinstance(rings, str):
            import json
            rings = json.loads(rings)
        out += [np.asarray(r, float) for r in rings if len(r) >= 3]
    for feat in basemap.get("features", []):
        geom = feat.get("geometry") or {}
        polys = geom.get("coordinates", [])
        if geom.get("type") == "Polygon":
            polys = [polys]
        out += [np.asarray(poly[0], float) for poly in polys if poly and len(poly[0]) >= 3]
    return out


def land_mask(lon, lat, basemap):
    rings = basemap_rings(basemap)
    if not rings:
        return None
    inside = np.zeros(len(lon), bool)
    pts = np.column_stack([lon, lat])
    for ring in rings:
        bb = (pts[:, 0] >= ring[:, 0].min()) & (pts[:, 0] <= ring[:, 0].max()) & (pts[:, 1] >= ring[:, 1].min()) & (pts[:, 1] <= ring[:, 1].max())
        if bb.any():
            inside[bb] |= Path(ring).contains_points(pts[bb])
    return inside


def basemap_lines(basemap):
    return basemap_rings(basemap)


# ----------------------------------------------------------------------------- figures
def fig_variogram(h, g, cnt, env, fits, chosen, maxlag, unit, lang):
    fig, ax = plt.subplots(figsize=(6.2, 4.2))
    m = cnt > 0
    if env is not None:
        ax.fill_between(h[m], env[0][m], env[1][m], color="#c4c1b7", alpha=0.45, lw=0,
                        label=tr(lang, "무작위 배치 95% 구간(순열)", "95% envelope under random arrangement"))
    sizes = 12 + 60 * cnt[m] / max(cnt[m].max(), 1)
    ax.scatter(h[m], g[m], s=sizes, color="#1a1b1d", zorder=5, label=tr(lang, "경험 변이도(점 크기 = 쌍 수)", "empirical (size = pairs)"))
    hh = np.linspace(0, maxlag, 200)
    for f in fits:
        style = {"lw": 2.2} if f["model"] == chosen else {"lw": 1.0, "ls": (0, (4, 3)), "alpha": 0.8}
        ax.plot(hh, variogram_model(f["model"], hh, f["nugget"], f["psill"], f["range"]), label=f["model"], **style)
    ax.set_xlabel(tr(lang, "거리 (km)", "distance (km)"))
    ax.set_ylabel(tr(lang, f"반변동 γ(h) ({unit}²)", f"semivariance γ(h) ({unit}²)"))
    ax.set_xlim(0, maxlag)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=7.5, loc="lower right")
    fig.tight_layout()
    return fig


def fig_cv(z, pred, label, lang):
    fig, ax = plt.subplots(figsize=(4.6, 4.4))
    lo, hi = min(z.min(), pred.min()), max(z.max(), pred.max())
    pad = (hi - lo) * 0.05
    ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color="#807e77", lw=1, ls=(0, (4, 3)))
    ax.scatter(z, pred, s=18, color="#2a78d6", alpha=0.8, lw=0)
    ax.set_xlabel(tr(lang, f"관측값 {label}", f"observed {label}"))
    ax.set_ylabel(tr(lang, f"교차검증 예측값 {label}", f"cross-validated prediction {label}"))
    ax.set_xlim(lo - pad, hi + pad)
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_aspect("equal")
    fig.tight_layout()
    return fig


def _scalebar(ax, lon0, lat0, lon1, lat1):
    span_km = R_EARTH * math.radians(lon1 - lon0) * math.cos(math.radians((lat0 + lat1) / 2))
    nice = [10, 20, 50, 100, 200, 250, 500, 1000, 2000]
    km = min(nice, key=lambda v: abs(v - span_km / 5))
    dlon = math.degrees(km / (R_EARTH * math.cos(math.radians(lat0 + (lat1 - lat0) * 0.06))))
    x0 = lon0 + (lon1 - lon0) * 0.05
    y0 = lat0 + (lat1 - lat0) * 0.06
    ax.plot([x0, x0 + dlon], [y0, y0], color="#1a1b1d", lw=3, solid_capstyle="butt", zorder=8)
    ax.text(x0 + dlon / 2, y0 + (lat1 - lat0) * 0.02, f"{km} km", ha="center", va="bottom", fontsize=8, zorder=8)
    xa = lon1 - (lon1 - lon0) * 0.06
    ya = lat1 - (lat1 - lat0) * 0.16
    ax.annotate("N", xy=(xa, ya + (lat1 - lat0) * 0.09), xytext=(xa, ya), ha="center", fontsize=9, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": "#1a1b1d", "lw": 1.4}, zorder=8)


def fig_map(glon, glat, grid, lon, lat, z, lines, title, cbar_label, cmap, lang, contours=True):
    lon0, lon1, lat0, lat1 = glon.min(), glon.max(), glat.min(), glat.max()
    aspect = 1 / math.cos(math.radians((lat0 + lat1) / 2))
    w = 6.6
    h = min(9.0, max(3.5, w * (lat1 - lat0) / (lon1 - lon0) * aspect))
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_facecolor("#e6edf2")
    for ring in lines:
        ax.fill(ring[:, 0], ring[:, 1], color="#f1efe8", lw=0, zorder=0)
    im = ax.pcolormesh(glon, glat, grid, cmap=cmap, shading="auto", zorder=1)
    if contours and np.isfinite(grid).sum() > 10:
        cs = ax.contour(glon, glat, grid, levels=7, colors="#1a1b1d", linewidths=0.5, alpha=0.6, zorder=2)
        ax.clabel(cs, fontsize=6.5, fmt="%.1f")
    for ring in lines:
        ax.plot(ring[:, 0], ring[:, 1], color="#807e77", lw=0.6, zorder=3)
    if lon is not None and z is not None:
        ax.scatter(lon, lat, c=z, cmap=cmap, vmin=np.nanmin(grid), vmax=np.nanmax(grid), s=22, edgecolor="#1a1b1d", lw=0.6, zorder=4)
    elif lon is not None:
        ax.scatter(lon, lat, s=12, color="#1a1b1d", lw=0, zorder=4)
    ax.set_xlim(lon0, lon1)
    ax.set_ylim(lat0, lat1)
    ax.set_aspect(aspect)
    ax.set_xlabel(tr(lang, "경도 (°E)", "longitude (°E)"))
    ax.set_ylabel(tr(lang, "위도 (°N)", "latitude (°N)"))
    ax.grid(False)
    _scalebar(ax, lon0, lat0, lon1, lat1)
    fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02, label=cbar_label)
    ax.set_title(title, fontsize=10, loc="left")
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- main
def run(records: List[dict], opts: dict) -> dict:
    lang = opts.get("lang", "ko")
    set_lang(lang)
    df = to_frame(records)
    vcol = opts.get("value")
    if not vcol or vcol not in df.columns:
        raise ValueError(tr(lang, "값(동위원소) 열을 고르세요.", "Choose the value (isotope) column."))
    notes = []
    gps = opts.get("gps")
    if gps:
        if gps not in df.columns:
            raise ValueError(tr(lang, "GPS 열을 고르세요.", "Choose the GPS column."))
        ll = [parse_gps(v) for v in df[gps].values]
        lat = np.array([a for a, _ in ll], float)
        lon = np.array([b for _, b in ll], float)
    else:
        for k in ("lat", "lon"):
            if not opts.get(k) or opts.get(k) not in df.columns:
                raise ValueError(tr(lang, f"'{k}' 열을 고르세요.", f"Choose the '{k}' column."))
        lat = np.array([parse_coord(v) for v in df[opts["lat"]].values], float)
        lon = np.array([parse_coord(v) for v in df[opts["lon"]].values], float)
    fin = np.isfinite(lat) & np.isfinite(lon)
    if fin.sum() and np.mean(np.abs(lat[fin]) > 90) > 0.5 and np.all(np.abs(lon[fin]) <= 90):
        lat, lon = lon, lat
        notes.append(tr(lang, "위도와 경도가 바뀌어 있는 것 같아 서로 바꿨습니다.", "Latitude and longitude looked swapped and were exchanged."))
    val = numeric(df[vcol]).values

    # isotope / material and optional conversion
    iso_key = opts.get("isotope") or "auto"
    if iso_key == "auto":
        iso_key = guess_isotope(vcol)
    meta = ISOTOPES.get(iso_key)
    if meta:
        label = meta["en" if lang == "en" else "ko"] + (f" ({meta['unit']})" if meta["unit"] else "")
        unit, dec = (meta["unit"].split(" ")[0] if meta["unit"] else ""), meta["dec"]
    else:
        label, dec = pretty_var(vcol), 3
        unit = "‰" if "‰" in label else ""
    conv = opts.get("convert") or ""
    conv_cite = None
    if conv in CONVERSIONS:
        ko_l, en_l, fn, cite = CONVERSIONS[conv]
        val = fn(val)
        label = en_l if lang == "en" else ko_l
        conv_cite = cite
        notes.append(tr(lang, f"변환: {cite}", f"Converted: {cite}"))
    if iso_key in ISO_NOTES:
        notes.append(ISO_NOTES[iso_key][1 if lang == "en" else 0])

    ok = np.isfinite(lat) & np.isfinite(lon) & np.isfinite(val) & (np.abs(lat) <= 90) & (np.abs(lon) <= 180)
    if (~ok).sum():
        notes.append(tr(lang, f"좌표나 값이 없는 {int((~ok).sum())}행 제외", f"{int((~ok).sum())} rows without coordinates or value excluded"))
    pts = pd.DataFrame({"lat": lat[ok], "lon": lon[ok], "v": val[ok]})
    dup = pts.duplicated(["lat", "lon"], keep=False).sum()
    pts = pts.groupby(["lat", "lon"], as_index=False)["v"].mean()
    if dup:
        notes.append(tr(lang, f"같은 좌표의 시료 {int(dup)}점은 평균해 한 점으로 썼습니다(크리깅 행렬이 특이해지지 않도록).",
                        f"{int(dup)} samples sharing coordinates were averaged into one point (avoids a singular kriging matrix)."))
    n = len(pts)
    if n < 5:
        raise ValueError(tr(lang, "좌표가 다른 지점이 5개 이상 필요합니다.", "At least 5 distinct locations are needed."))
    lat0, lon0 = float(pts.lat.mean()), float(pts.lon.mean())
    x, y = project(pts.lon.values, pts.lat.values, lon0, lat0)
    xy = np.column_stack([x, y])
    z = pts.v.values.astype(float)
    D = pairwise(xy)
    maxd = float(D.max())
    rng = np.random.default_rng(int(opts.get("seed", 1)))
    perms = int(opts.get("perms", 499))
    tables, figures = {}, {}

    # trend
    X = np.column_stack([np.ones(n), x, y])
    beta, *_ = np.linalg.lstsq(X, z, rcond=None)
    resid = z - X @ beta
    ss_res, ss_tot = np.sum(resid ** 2), np.sum((z - z.mean()) ** 2)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    ftr = (r2 / 2) / ((1 - r2) / (n - 3)) if n > 3 and r2 < 1 else float("nan")
    p_tr = float(stats.f.sf(ftr, 2, n - 3)) if np.isfinite(ftr) else float("nan")
    # coefficients per 100 km north/east
    tables["trend"] = table(tr(lang, "공간 추세(선형): 값 ~ 동서 + 남북", "Spatial trend (linear): value ~ east + north"),
                            pd.DataFrame([[n, r2, ftr, p_tr, beta[1] * 100, beta[2] * 100]],
                                         columns=["n", "R²", "F", "p", tr(lang, "동쪽 100 km당 변화", "change per 100 km east"),
                                                  tr(lang, "북쪽 100 km당 변화", "change per 100 km north")]),
                            tr(lang, "p < 0.05이면 넓은 범위의 경향(예: 위도·내륙 효과)이 있으므로 보편 크리깅(UK)을 검토하세요.",
                               "p < 0.05 indicates a broad gradient (e.g. latitude or continentality); consider universal kriging (UK)."))

    # spatial autocorrelation of raw values
    W = knn_weights(xy, int(opts.get("moran_k", 6)))
    I, zI, pI = morans_i(z, W, perms, rng)

    # variogram (on values for OK/IDW, on trend residuals for UK)
    method = opts.get("method", "ok")
    target = resid if method == "uk" else z
    nlags = int(opts.get("nlags", 12))
    maxlag = float(opts.get("maxlag_frac", 0.5)) * maxd
    h, g, cnt, (bin_idx, bin_ok, iu) = empirical_variogram(D, target, nlags, maxlag)
    env = None
    if perms > 0:
        sims = np.empty((min(perms, 199), nlags))
        for k in range(sims.shape[0]):
            zp = rng.permutation(target)
            sq = 0.5 * (zp[:, None] - zp[None, :])[iu] ** 2
            s = np.bincount(bin_idx[bin_ok], weights=sq[bin_ok], minlength=nlags)
            with np.errstate(invalid="ignore", divide="ignore"):
                sims[k] = s / cnt
        env = (np.nanpercentile(sims, 2.5, axis=0), np.nanpercentile(sims, 97.5, axis=0))
    var_t = float(np.var(target, ddof=1))
    fits = [f for f in (fit_variogram(h, g, cnt, m, maxd, var_t) for m in MODELS) if f]
    manual = all(opts.get(k) not in (None, "") for k in ("nugget", "sill", "range_km"))
    chosen = opts.get("model", "auto")
    vg_rows = []
    cv_rows = []
    best_vg = None
    for f in fits:
        kr = Kriging(xy, z, f, drift=(method == "uk"), neighbors=int(opts.get("neighbors") or 0) or None)
        p_, v_ = kr.loocv()
        cm = cv_metrics(z, p_, v_)
        f["cv"] = cm
        vg_rows.append([f["model"], f["nugget"], f["nugget"] + f["psill"], f["range"],
                        f["nugget"] / (f["nugget"] + f["psill"]) if f["nugget"] + f["psill"] > 0 else None, f["wsse"], cm["rmse"], cm["rmsse"]])
    if manual:
        best_vg = {"model": chosen if chosen in MODELS else "spherical", "nugget": float(opts["nugget"]),
                   "psill": max(float(opts["sill"]) - float(opts["nugget"]), 1e-9), "range": float(opts["range_km"])}
    elif chosen in MODELS:
        best_vg = next((f for f in fits if f["model"] == chosen), None)
    elif fits:
        best_vg = min(fits, key=lambda f: f["cv"]["rmse"])
    if best_vg is not None and method != "idw" and not manual and best_vg["range"] >= 0.95 * maxd * 3:
        notes.append(tr(lang, "변이도가 분석 범위 안에서 문턱값(sill)에 도달하지 않습니다. 넓은 범위의 추세(위도·고도·내륙 효과 등)가 있을 수 있으니 보편 크리깅(UK) 결과와 비교하세요.",
                        "The variogram does not level off within the study area, which points to a broad trend (latitude, altitude, continentality). Compare with universal kriging (UK)."))
    if vg_rows:
        tables["variogram"] = table(tr(lang, "변이도 모형 적합", "Variogram model fits"),
                                    pd.DataFrame(vg_rows, columns=[tr(lang, "모형", "model"), tr(lang, "너깃", "nugget"), tr(lang, "문턱값(sill)", "sill"),
                                                                   tr(lang, "범위(km)", "range (km)"), tr(lang, "너깃/문턱값", "nugget/sill"), "WSSE",
                                                                   tr(lang, "LOOCV RMSE", "LOOCV RMSE"), "RMSSE"]),
                                    tr(lang, "가중최소제곱(Cressie) 적합. 너깃/문턱값이 작을수록(<0.25) 공간 의존성이 강합니다. 자동 선택은 교차검증 RMSE가 가장 작은 모형입니다. RMSSE ≈ 1이면 크리깅 오차 추정이 적절합니다.",
                                       "Weighted least squares (Cressie). A small nugget/sill ratio (< 0.25) means strong spatial dependence. 'auto' picks the lowest cross-validated RMSE. RMSSE ≈ 1 means the kriging error is well calibrated."))
    short = cnt > 0
    below = 0
    if env is not None:
        first = np.where(short)[0][:3]
        below = int(np.sum(g[first] < env[0][first]))
    sig_rows = [[tr(lang, "Moran's I (원값, k-최근접 6)", "Moran's I (values, 6 nearest)"), I, -1 / (n - 1), zI, pI]]

    # interpolation
    neighbors = int(opts.get("neighbors") or 0) or (32 if n > 500 else None)
    if method == "idw":
        model = IDW(xy, z, float(opts.get("idw_power", 2)), neighbors)
    else:
        if best_vg is None:
            raise ValueError(tr(lang, "변이도를 적합할 수 없습니다(지점이 너무 적거나 값이 모두 같음). IDW를 쓰세요.",
                                "The variogram could not be fitted (too few points or constant values). Use IDW."))
        model = Kriging(xy, z, best_vg, drift=(method == "uk"), neighbors=neighbors)
    cv_pred, cv_var = model.loocv()
    cvm = cv_metrics(z, cv_pred, cv_var)
    res_cv = z - cv_pred
    Ir, zr, pr = morans_i(res_cv, W, perms, rng)
    sig_rows.append([tr(lang, "Moran's I (교차검증 잔차)", "Moran's I (cross-validation residuals)"), Ir, -1 / (n - 1), zr, pr])
    tables["significance"] = table(tr(lang, "공간 자기상관 유의성", "Significance of spatial autocorrelation"),
                                   pd.DataFrame(sig_rows, columns=[tr(lang, "검정", "test"), "I", "E[I]", "z", tr(lang, f"순열 p ({perms}회)", f"permutation p ({perms})")]),
                                   tr(lang, f"원값의 p < 0.05이면 가까운 지점끼리 값이 비슷하다는(보간할 근거가 있는) 뜻입니다. 잔차의 Moran's I가 유의하지 않으면 모형이 공간 구조를 충분히 설명한 것입니다. 변이도 첫 세 구간 중 {below}개가 무작위 배치 95% 구간보다 낮습니다.",
                                      f"p < 0.05 on the values means nearby points are similar (there is a basis for interpolation). A non-significant I on the residuals means the model captured the spatial structure. {below} of the first three variogram lags lie below the 95% envelope for random arrangement."))

    # comparison with alternatives
    comp = []
    alts = [("IDW (p=2)", IDW(xy, z, 2.0, neighbors))]
    if best_vg is not None:
        alts += [(tr(lang, "정규 크리깅(OK)", "Ordinary kriging (OK)"), Kriging(xy, z, best_vg, False, neighbors))]
        uk_fit = fit_variogram(*empirical_variogram(D, resid, nlags, maxlag)[:3], best_vg["model"], maxd, float(np.var(resid, ddof=1)))
        if uk_fit:
            alts += [(tr(lang, "보편 크리깅(UK, 선형 추세)", "Universal kriging (UK, linear drift)"), Kriging(xy, z, uk_fit, True, neighbors))]
    for name, mdl in alts:
        p_, v_ = mdl.loocv()
        m_ = cv_metrics(z, p_, v_)
        comp.append([name, m_["me"], m_["mae"], m_["rmse"], m_["r2"], m_.get("rmsse")])
    tables["compare"] = table(tr(lang, "보간 방법 비교 (일개체 제외 교차검증)", "Method comparison (leave-one-out cross-validation)"),
                              pd.DataFrame(comp, columns=[tr(lang, "방법", "method"), tr(lang, "평균오차", "ME"), "MAE", "RMSE", "R²", "RMSSE"]),
                              tr(lang, "RMSE가 작고 R²가 클수록 좋습니다. 평균오차(ME) ≈ 0이면 치우침이 없습니다.",
                                 "Lower RMSE and higher R² are better; ME ≈ 0 means no bias."))

    # grid
    ncols = int(opts.get("ncols", 120))
    pad = float(opts.get("pad", 0.08))
    lo0, lo1 = pts.lon.min(), pts.lon.max()
    la0, la1 = pts.lat.min(), pts.lat.max()
    dx, dy = max(lo1 - lo0, 0.05), max(la1 - la0, 0.05)
    lo0, lo1, la0, la1 = lo0 - pad * dx, lo1 + pad * dx, la0 - pad * dy, la1 + pad * dy
    cell = (lo1 - lo0) / ncols
    nrows = max(2, int(math.ceil((la1 - la0) / cell)))
    glon = lo0 + cell * (np.arange(ncols) + 0.5)
    glat = la1 - cell * (np.arange(nrows) + 0.5)
    GL, GA = np.meshgrid(glon, glat)
    gx, gy = project(GL.ravel(), GA.ravel(), lon0, lat0)
    g_xy = np.column_stack([gx, gy])
    mask_mode = opts.get("mask", "hull")
    keep = np.ones(len(g_xy), bool)
    if mask_mode == "hull" and n >= 3:
        try:
            hull = Path(xy[ConvexHull(xy).vertices])
            inside = hull.contains_points(g_xy)
        except Exception:
            inside = np.zeros(len(g_xy), bool)
        dmin, _ = cKDTree(xy).query(g_xy)
        keep = inside | (dmin <= float(opts.get("buffer_km", 50)))
    elif mask_mode == "land":
        lm = land_mask(GL.ravel(), GA.ravel(), opts.get("basemap"))
        if lm is not None and lm.any():
            keep = lm
        elif lm is not None:
            notes.append(tr(lang, "격자가 기본 지도의 육지와 겹치지 않아 육지 마스크를 적용하지 않았습니다.", "The grid does not overlap land on the basemap; the land mask was not applied."))
        else:
            notes.append(tr(lang, "기본 지도가 없어 육지 마스크를 적용하지 못했습니다.", "No basemap: the land mask was not applied."))
    pred = np.full(len(g_xy), np.nan)
    se = np.full(len(g_xy), np.nan)
    p_, v_ = model.predict(g_xy[keep])
    pred[keep] = p_
    if v_ is not None:
        se[keep] = np.sqrt(v_)
    pred = pred.reshape(nrows, ncols)
    se = se.reshape(nrows, ncols)

    method_name = {"ok": tr(lang, "정규 크리깅", "ordinary kriging"), "uk": tr(lang, "보편 크리깅", "universal kriging"), "idw": "IDW"}[method]
    tables["summary"] = table(tr(lang, "아이소스케이프 요약", "Isoscape summary"), pd.DataFrame([
        [tr(lang, "지점 수", "locations"), n], [tr(lang, "방법", "method"), method_name],
        [tr(lang, "변이도 모형", "variogram model"), (best_vg or {}).get("model", "–") if method != "idw" else "–"],
        [tr(lang, "범위(km)", "range (km)"), (best_vg or {}).get("range") if method != "idw" else None],
        [tr(lang, "교차검증 RMSE", "cross-validated RMSE"), cvm["rmse"]], [tr(lang, "교차검증 R²", "cross-validated R²"), cvm["r2"]],
        [tr(lang, "교차검증 RMSSE", "cross-validated RMSSE"), cvm.get("rmsse")],
        [tr(lang, "Moran's I p (원값)", "Moran's I p (values)"), pI], [tr(lang, "격자", "grid"), f"{ncols} × {nrows}, {cell:.4f}°"],
    ], columns=[tr(lang, "항목", "item"), tr(lang, "값", "value")]))
    tables["points"] = table(tr(lang, "지점별 교차검증", "Cross-validation by location"),
                             pd.DataFrame({tr(lang, "위도", "lat"): pts.lat, tr(lang, "경도", "lon"): pts.lon, tr(lang, "관측", "observed"): z,
                                           tr(lang, "예측(LOO)", "predicted (LOO)"): cv_pred, tr(lang, "잔차", "residual"): res_cv,
                                           tr(lang, "표준화 잔차", "standardised residual"): res_cv / np.sqrt(cv_var) if cv_var is not None else np.nan}))

    lines = basemap_lines(opts.get("basemap"))
    cmap = opts.get("cmap", "viridis")
    figures["map"] = fig_out("iso_map", tr(lang, f"{label} 아이소스케이프 ({method_name})", f"{label} isoscape ({method_name})"),
                             fig_map(glon, glat, pred, pts.lon.values, pts.lat.values, z, lines,
                                     tr(lang, f"{label} 예측 ({method_name}, n = {n})", f"{label} prediction ({method_name}, n = {n})"), label, cmap, lang))
    if method != "idw":
        figures["se"] = fig_out("iso_se", tr(lang, "크리깅 표준오차", "Kriging standard error"),
                                fig_map(glon, glat, se, pts.lon.values, pts.lat.values, None, lines,
                                        tr(lang, "크리깅 표준오차(불확실성) — 지점에서 멀수록 큼", "Kriging standard error — grows away from the data"),
                                        tr(lang, f"표준오차 {unit}", f"SE {unit}"), "magma_r", lang, contours=False))
    if fits:
        figures["variogram"] = fig_out("iso_vg", tr(lang, "변이도", "Variogram"),
                                       fig_variogram(h, g, cnt, env, fits, (best_vg or {}).get("model"), maxlag, unit or "", lang))
    figures["cv"] = fig_out("iso_cv", tr(lang, "교차검증: 관측 대 예측", "Cross-validation: observed vs predicted"), fig_cv(z, cv_pred, label, lang))

    asc = to_ascii_grid(pred, lo0, la1 - nrows * cell, cell)
    asc_se = to_ascii_grid(se, lo0, la1 - nrows * cell, cell) if method != "idw" else None
    import wb_report
    best_alt = min(comp, key=lambda r: r[3] if r[3] is not None and np.isfinite(r[3]) else np.inf)[0] if comp else None
    summary = wb_report.iso_summary({
        "n": n, "label": label, "method": method, "method_name": method_name, "conversion": conv_cite, "idw_power": opts.get("idw_power", 2),
        "perms": perms, "grid": f"{ncols} × {nrows}, {cell:.4f}°", "mask": {"hull": tr(lang, f"자료 범위(볼록껍질) + {opts.get('buffer_km', 50)} km", f"data hull + {opts.get('buffer_km', 50)} km"),
                                                                  "land": tr(lang, "육지", "land"), "none": tr(lang, "없음", "none")}.get(mask_mode, mask_mode),
        "moran_i": I, "moran_p": pI, "trend_r2": r2, "trend_p": p_tr, "vg": best_vg if method != "idw" else None, "cv": cvm, "best_alt": best_alt,
        "range_km": (float(np.nanmin(pred)), float(np.nanmax(pred)))}, lang)
    return {"tables": tables, "figures": figures, "notes": notes, "summary": summary,
            "data": {"grid": {"bounds": [[float(la1 - nrows * cell), float(lo0)], [float(la1), float(lo1)]],
                              "nrows": nrows, "ncols": ncols, "pred": _fl(pred), "se": _fl(se) if method != "idw" else None,
                              "vmin": float(np.nanmin(pred)), "vmax": float(np.nanmax(pred))},
                     "points": [{"lat": float(a), "lon": float(b), "v": float(c), "res": float(d)} for a, b, c, d in zip(pts.lat, pts.lon, z, res_cv)],
                     "asc": asc, "asc_se": asc_se, "label": label, "decimals": dec, "isotope": iso_key}}


def _fl(a):
    return [None if not np.isfinite(v) else round(float(v), 5) for v in np.asarray(a).ravel()]


def to_ascii_grid(arr, xll, yll, cell, nodata=-9999.0) -> str:
    """Esri ASCII grid (opens in QGIS; pair with a .prj for EPSG:4326)."""
    nrows, ncols = arr.shape
    head = f"ncols {ncols}\nnrows {nrows}\nxllcorner {xll:.8f}\nyllcorner {yll:.8f}\ncellsize {cell:.8f}\nNODATA_value {nodata:g}\n"
    body = "\n".join(" ".join(f"{v:.5f}" if np.isfinite(v) else f"{nodata:g}" for v in row) for row in arr)
    return head + body + "\n"


PRJ_WGS84 = ('GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],'
             'UNIT["degree",0.0174532925199433]]')
