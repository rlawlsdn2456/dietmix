"""IsoriX-style isoscapes, calibration and assignment for archaeological isotope data.

Follows the workflow and outputs of the R package IsoriX (Courtiol & Rousset 2017; Courtiol et al. 2019):
prepsources -> isofit (mean model: fixed effects + Matérn spatial random effect + uncorrelated effect; residual dispersion
model) -> isoscape (mean, mean_predVar, mean_residVar, mean_respVar, disp, disp_predVar) -> calibfit ("wild", "lab", "desk",
"desk_inverse") -> calibscape -> isofind (per-sample p-value maps, Fisher's method for the group).
It is a numpy/scipy re-implementation (spaMM does not run in the browser): ML for the mean model, the dispersion model as a
Gaussian model of bias-corrected log sample variances, conditional AIC from the trace of the hat matrix. The R script that
the tab exports runs the real package on the same data.
"""
from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import optimize, special, stats
from scipy.linalg import cho_factor, cho_solve

import wb_gis as G
from wb_common import PALETTE, fig_out, table, tr

STATE = {"fit": None, "calib": None}
TERMS = ["elev", "lat_abs", "lat_2", "long", "long_2"]
TERM_KO = {"elev": "고도", "lat_abs": "|위도|", "lat_2": "위도²", "long": "경도", "long_2": "경도²"}

# Published calibrations, written as sample = a + b·source (IsoriX "desk"). Source = drinking water δ18O (‰ VSMOW).
# resid_var is an example value (≈ ±1‰ 1SD on the water scale, the order of error Pollard et al. 2011 warn about): replace it.
_C = 1.03092, 30.92                     # VPDB -> VSMOW (Brand et al. 2014)
PRESETS = {
    "phos_daux": {"ko": "인산염 δ¹⁸O(VSMOW) ← 음용수 (Daux et al. 2008, 사람)", "en": "phosphate δ18O (VSMOW) <- water (Daux et al. 2008, humans)",
                  "intercept": 33.72 / 1.54, "slope": 1 / 1.54, "resid_var": (1 / 1.54) ** 2},
    "carb_smow": {"ko": "탄산염 δ¹⁸O(VSMOW) ← 음용수 (Chenery et al. 2012)", "en": "carbonate δ18O (VSMOW) <- water (Chenery et al. 2012)",
                  "intercept": 48.634 / 1.590, "slope": 1 / 1.590, "resid_var": (1 / 1.590) ** 2},
    "carb_vpdb": {"ko": "탄산염 δ¹⁸O(VPDB) ← 음용수 (Chenery 2012 + Brand 2014 변환)", "en": "carbonate δ18O (VPDB) <- water (Chenery 2012 + Brand 2014)",
                  "intercept": (48.634 / 1.590 - _C[1]) / _C[0], "slope": 1 / (1.590 * _C[0]), "resid_var": (1 / (1.590 * _C[0])) ** 2},
    "same": {"ko": "같은 척도 (Sr 비 · 물 대 물: 절편 0, 기울기 1)", "en": "same scale (Sr ratio, water to water: 0 + 1x)",
             "intercept": 0.0, "slope": 1.0, "resid_var": 0.0},
}


# ----------------------------------------------------------------------------- input
def _f(x):
    try:
        v = float(str(x).replace(",", "").strip())
        return v if math.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


def _frame(t):
    cols = [str(c) for c in (t or {}).get("cols") or []]
    return pd.DataFrame([list(r) + [""] * (len(cols) - len(r)) for r in (t or {}).get("rows") or []], columns=cols)


def _col(df, pat, need=None, lang="ko"):
    for c in df.columns:
        if re.fullmatch(pat, c.strip(), re.I):
            return c
    for c in df.columns:
        if re.search(pat, c, re.I):
            return c
    if need:
        raise ValueError(tr(lang, f"'{need}' 열을 찾지 못했습니다.", f"Column '{need}' not found."))
    return None


LAT, LON = r"위도|lat|latitude", r"경도|lon|lng|long|longitude"


def prepsources(t, lang, months=None):
    """Raw measurements (or per-location means with n and variance) -> one row per location (IsoriX prepsources)."""
    df = _frame(t)
    if df.empty:
        raise ValueError(tr(lang, "원천(기준) 자료 표가 비어 있습니다.", "The source table is empty."))
    cid = _col(df, r"지점|source_?id|station|id|유적|site")
    cla, clo = _col(df, LAT, "위도", lang), _col(df, LON, "경도", lang)
    cel = _col(df, r"고도|elev|elevation|alt")
    cmo = _col(df, r"월|month")
    cn, cvar = _col(df, r"^(n|개수|n_source_value)$"), _col(df, r"^(분산|var|var_source_value)$")
    cval = _col(df, r"^(값|source_value|mean_source_value|value|평균)$") or next(
        (c for c in df.columns if c not in {cid, cla, clo, cel, cmo, cn, cvar} and df[c].map(_f).notna().mean() > 0.8), None)
    if cval is None:
        raise ValueError(tr(lang, "동위원소 값 열(값)을 찾지 못했습니다.", "No value column found."))
    d = pd.DataFrame({"lat": df[cla].map(_f), "lon": df[clo].map(_f), "v": df[cval].map(_f),
                      "elev": df[cel].map(_f) if cel else np.nan, "n": df[cn].map(_f) if cn else 1.0, "var": df[cvar].map(_f) if cvar else np.nan})
    d["id"] = df[cid].astype(str) if cid else d["lat"].round(4).astype(str) + "," + d["lon"].round(4).astype(str)
    if cmo and months:
        d = d[df[cmo].map(_f).isin([float(m) for m in months])]
    d = d[np.isfinite(d.lat) & np.isfinite(d.lon) & np.isfinite(d.v)]
    rows = []
    for k, g in d.groupby("id", sort=False):
        if len(g) == 1 and cn:               # already aggregated
            r = g.iloc[0]
            rows.append([k, r.lat, r.lon, r.elev, max(1.0, r.n if np.isfinite(r.n) else 1.0), r.v, r["var"]])
        else:
            rows.append([k, g.lat.mean(), g.lon.mean(), g.elev.mean(), float(len(g)), g.v.mean(), g.v.var(ddof=1) if len(g) > 1 else np.nan])
    out = pd.DataFrame(rows, columns=["source_ID", "lat", "long", "elev", "n_source_value", "mean_source_value", "var_source_value"])
    if len(out) < 5:
        raise ValueError(tr(lang, f"위치가 {len(out)}곳뿐입니다(5곳 이상 필요, 10곳 이상 권장).", f"Only {len(out)} locations (need ≥ 5, ≥ 10 recommended)."))
    return out, cval


# ----------------------------------------------------------------------------- geostatistics
def gc_km(la1, lo1, la2, lo2):
    """Great-circle distances (km), matrix len(la1) × len(la2) (IsoriX dist_method = 'Earth')."""
    a1, b1, a2, b2 = (np.radians(np.asarray(x, float)) for x in (la1, lo1, la2, lo2))
    s = np.sin((a1[:, None] - a2[None, :]) / 2) ** 2 + np.cos(a1)[:, None] * np.cos(a2)[None, :] * np.sin((b1[:, None] - b2[None, :]) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(s, 0, 1)))


def matern(d, rho, nu):
    """Matérn correlation with inverse scale rho (1/km) and smoothness nu (spaMM's parameterisation)."""
    x = np.asarray(d, float) * rho
    out = np.ones_like(x)
    m = x > 1e-10
    if abs(nu - 0.5) < 1e-9:
        out[m] = np.exp(-x[m])
    else:
        with np.errstate(over="ignore", invalid="ignore", under="ignore"):
            v = (2 ** (1 - nu) / special.gamma(nu)) * x[m] ** nu * special.kv(nu, x[m])
        out[m] = np.nan_to_num(v, nan=0.0, posinf=1.0)
    return out


def eff_range(rho, nu):
    """Distance (km) at which the Matérn correlation drops to 0.05."""
    try:
        return float(optimize.brentq(lambda d: matern(np.array([d]), rho, nu)[0] - 0.05, 1e-6, 1e5))
    except ValueError:
        return float("nan")


class Design:
    """Fixed-effect columns, standardised with the source statistics (the model span is unchanged)."""

    def __init__(self, terms, lat, lon, elev):
        self.terms = list(terms)
        raw = self._raw(lat, lon, elev)
        self.mu, self.sd = raw.mean(0), raw.std(0)
        self.sd[self.sd == 0] = 1.0

    def _raw(self, lat, lon, elev):
        cols = {"elev": np.asarray(elev, float) / 1000.0, "lat_abs": np.abs(lat), "lat_2": np.asarray(lat) ** 2, "long": np.asarray(lon, float), "long_2": np.asarray(lon) ** 2}
        return np.column_stack([cols[t] for t in self.terms]) if self.terms else np.zeros((len(lat), 0))

    def __call__(self, lat, lon, elev):
        raw = (self._raw(lat, lon, elev) - self.mu) / self.sd
        return np.column_stack([np.ones(len(lat)), raw])

    def coef_raw(self, beta, cov):
        """Coefficients and SEs on the original scale (elevation per 1000 m)."""
        A = np.eye(len(beta))
        for j in range(1, len(beta)):
            A[j, j] = 1 / self.sd[j - 1]
            A[0, j] = -self.mu[j - 1] / self.sd[j - 1]
        b = A @ beta
        return b, np.sqrt(np.maximum(np.diag(A @ cov @ A.T), 0))


class GP:
    """y = Xβ + u + e with u ~ λ·Matérn(ρ, ν) and e ~ N(0, diag(a·s + b)); ML for (λ, ρ, s, ν), β by GLS."""

    def __init__(self, X, y, D, a, b, nu=None, spatial=True):
        self.X, self.y, self.D, self.a, self.b = X, y, D, np.asarray(a, float), np.asarray(b, float)
        self.nu_fixed, self.spatial = nu, spatial

    def _V(self, th):
        lam, rho, s, nu = th
        V = np.diag(self.a * s + self.b)
        if self.spatial:
            V = V + lam * matern(self.D, rho, nu)
        return V

    def nll(self, th):
        n = len(self.y)
        try:
            L = cho_factor(self._V(th) + 1e-10 * np.eye(n), lower=True)
        except np.linalg.LinAlgError:
            return 1e12
        Vi_X = cho_solve(L, self.X)
        XtViX = self.X.T @ Vi_X
        try:
            beta = np.linalg.solve(XtViX, Vi_X.T @ self.y)
        except np.linalg.LinAlgError:
            return 1e12
        r = self.y - self.X @ beta
        return 0.5 * (n * math.log(2 * math.pi) + 2 * np.log(np.diag(L[0])).sum() + r @ cho_solve(L, r))

    def _th(self, p):
        nu = self.nu_fixed if self.nu_fixed else float(np.exp(p[3]))
        return (float(np.exp(p[0])), float(np.exp(p[1])), float(np.exp(p[2])), nu)

    def fit(self):
        y, D = self.y, self.D
        v = float(np.var(y)) or 1.0
        dmax = float(D.max()) or 1.0
        starts = [[math.log(v / 2), math.log(3 / dmax), math.log(v / 2), math.log(0.5)], [math.log(v), math.log(10 / dmax), math.log(v / 10), math.log(1.5)]]
        nfree = 4 if self.nu_fixed is None else 3
        if not self.spatial:
            starts, nfree = [[0, 0, math.log(v), 0]], None
        best = None
        bnd = [(math.log(v * 1e-6), math.log(v * 100)), (math.log(0.01 / dmax), math.log(200 / dmax)), (math.log(v * 1e-8), math.log(v * 100)), (math.log(0.2), math.log(4.0))]
        for s0 in starts:
            if nfree is None:
                f = lambda q: self.nll(self._th([0, 0, q[0], 0]))
                r = optimize.minimize(f, [s0[2]], method="L-BFGS-B", bounds=[bnd[2]])
                p = [0, 0, r.x[0], 0]
            else:
                f = lambda q: self.nll(self._th(list(q) + ([0] if nfree == 3 else [])))
                r = optimize.minimize(f, s0[:nfree], method="L-BFGS-B", bounds=bnd[:nfree])
                p = list(r.x) + ([0] if nfree == 3 else [])
            if best is None or r.fun < best[0]:
                best = (r.fun, p)
        self.theta = self._th(best[1])
        if not self.spatial:
            self.theta = (0.0, 1.0, self.theta[2], 0.5)
        self.loglik = -float(best[0])
        self.n_par = (nfree or 1) + self.X.shape[1]
        self._finish()
        return self

    def _finish(self):
        lam, rho, s, nu = self.theta
        V = self._V(self.theta) + 1e-10 * np.eye(len(self.y))
        self.L = cho_factor(V, lower=True)
        Vi_X = cho_solve(self.L, self.X)
        self.XtViX_inv = np.linalg.inv(self.X.T @ Vi_X)
        self.beta = self.XtViX_inv @ (Vi_X.T @ self.y)
        self.alpha = cho_solve(self.L, self.y - self.X @ self.beta)
        self.Vi_X = Vi_X

    def cov_new(self, d, extra=0.0):
        lam, rho, s, nu = self.theta
        return lam * matern(d, rho, nu) if self.spatial else np.zeros_like(d)

    def predict(self, Xg, Dg, c0, chunk=4000):
        """Mean and prediction variance (universal kriging) at new points; Dg: distances new × sources."""
        mean, var = np.empty(len(Xg)), np.empty(len(Xg))
        for i in range(0, len(Xg), chunk):
            K = self.cov_new(Dg[i:i + chunk])
            A = cho_solve(self.L, K.T)
            U = Xg[i:i + chunk] - (self.X.T @ A).T
            mean[i:i + chunk] = Xg[i:i + chunk] @ self.beta + K @ self.alpha
            var[i:i + chunk] = c0 - np.einsum("ij,ji->i", K, A) + np.einsum("ij,jk,ik->i", U, self.XtViX_inv, U)
        return mean, np.maximum(var, 0)

    def pred_cov(self, Xg, Dgg, Dg, c0_diag):
        """Full prediction covariance among a few new points (for the 'wild' calibration)."""
        K = self.cov_new(Dg)
        A = cho_solve(self.L, K.T)
        U = Xg - (self.X.T @ A).T
        C = self.cov_new(Dgg) + np.diag(c0_diag - np.diag(self.cov_new(Dgg)))
        return C - K @ A + U @ self.XtViX_inv @ U.T

    def cond(self, omega):
        """Conditional (BLUP) fitted values and the hat-matrix trace for cAIC."""
        lam, rho, s, nu = self.theta
        n = len(self.y)
        Gm = (lam * matern(self.D, rho, nu) if self.spatial else np.zeros((n, n))) + omega * np.eye(n)
        Vi = cho_solve(self.L, np.eye(n))
        P = self.X @ self.XtViX_inv @ self.Vi_X.T
        H = P + Gm @ Vi @ (np.eye(n) - P)
        return self.X @ self.beta + Gm @ self.alpha, float(np.trace(H))


# ----------------------------------------------------------------------------- isofit + isoscape
def _grid(dem_key, src, lang, max_side=220, margin=0.1):
    if dem_key not in G.RASTERS:
        raise ValueError(tr(lang, "구조 래스터(DEM)를 먼저 고르거나 받으세요.", "Choose or download a structural raster (DEM) first."))
    r = G.RASTERS[dem_key]
    la, lo = src["lat"].to_numpy(), src["long"].to_numpy()
    dla, dlo = max(0.2, (la.max() - la.min()) * margin), max(0.2, (lo.max() - lo.min()) * margin)
    c = G.crop(r, max(r["south"], la.min() - dla), max(r["west"], lo.min() - dlo), min(r["north"], la.max() + dla), min(r["east"], lo.max() + dlo), max_side)
    if c["z"].size == 0:
        raise ValueError(tr(lang, "DEM이 원천 지점 범위를 덮지 않습니다.", "The DEM does not cover the sources."))
    return c


def _disp_fit(src, D, spatial):
    """Residual dispersion model: bias-corrected log sample variance ~ N(log φ, trigamma((n-1)/2)) with a Matérn effect."""
    n, s2 = src["n_source_value"].to_numpy(), src["var_source_value"].to_numpy()
    ok = (n >= 2) & np.isfinite(s2) & (s2 > 0)
    if ok.sum() < 3:
        return None
    k = (n[ok] - 1) / 2
    y = np.log(s2[ok]) - (special.digamma(k) - np.log(k))
    X = np.ones((ok.sum(), 1))
    gp = GP(X, y, D[np.ix_(ok, ok)], np.ones(ok.sum()), special.polygamma(1, k), nu=0.5, spatial=spatial and ok.sum() >= 10).fit()
    gp.ok = ok
    return gp


def op_fit(p, lang):
    src, vcol = prepsources(p.get("sources"), lang, p.get("months"))
    terms = [t for t in p.get("fix", ["elev", "lat_abs"]) if t in TERMS]
    ref = _grid(p.get("dem"), src, lang, int(p.get("max_side", 220)))
    LATg, LONg = np.meshgrid(*G.centers(ref), indexing="ij")
    Zg = np.asarray(ref["z"], float)
    land = np.isfinite(Zg)
    elev = src["elev"].to_numpy(float)
    miss = ~np.isfinite(elev)
    if miss.any():
        elev[miss] = G.sample(ref, src["lat"].to_numpy()[miss], src["long"].to_numpy()[miss])
    if "elev" in terms and not np.isfinite(elev).all():
        raise ValueError(tr(lang, "고도가 없는 지점이 DEM 밖에 있습니다. 고도 열을 채우거나 '고도' 효과를 끄세요.", "Some sources lack elevation and fall outside the DEM."))
    src["elev"] = elev
    la, lo, z, n = (src[c].to_numpy(float) for c in ("lat", "long", "mean_source_value", "n_source_value"))
    D = gc_km(la, lo, la, lo)
    spatial = len(z) >= int(p.get("min_spatial", 8))
    nu = None if p.get("nu", "est") == "est" else float(p["nu"])
    disp = _disp_fit(src, D, spatial) if p.get("disp", True) else None
    if disp is not None:     # φ at every source from the dispersion model (BLUP), known in the mean model
        Dsd = D[:, disp.ok]
        lphi, _ = disp.predict(np.ones((len(z), 1)), Dsd, disp.theta[0] + disp.theta[2])
        phi_src = np.exp(lphi)
        a, b = np.ones(len(z)), phi_src / n
    else:
        a, b = 1 / n, np.zeros(len(z))

    def fit_terms(tt):
        des = Design(tt, la, lo, elev)
        gp = GP(des(la, lo, elev), z, D, a, b, nu=nu, spatial=spatial).fit()
        omega = gp.theta[2] if disp is not None else 0.0
        fitted, edf = gp.cond(omega)
        rvar = b if disp is not None else gp.theta[2] / n
        cll = float(np.sum(stats.norm.logpdf(z, fitted, np.sqrt(np.maximum(rvar, 1e-12)))))
        k_disp = (len(disp.beta) + 3) if disp is not None else 1
        return des, gp, fitted, edf, -2 * cll + 2 * edf + 2 * k_disp

    des, gp, fitted, edf, caic = fit_terms(terms)
    comp = []
    if p.get("compare", True):
        cands = [terms, [], ["elev"], ["elev", "lat_abs"], ["elev", "lat_abs", "lat_2", "long", "long_2"]]
        seen = set()
        for tt in cands:
            key = tuple(sorted(tt))
            if key in seen or ("elev" in tt and not np.isfinite(elev).all()):
                continue
            seen.add(key)
            d_, g_, _, e_, c_ = (des, gp, fitted, edf, caic) if list(tt) == list(terms) else fit_terms(tt)
            comp.append([" + ".join(TERM_KO[t] if lang == "ko" else t for t in tt) or tr(lang, "(절편만)", "(intercept only)"), c_, -2 * g_.loglik + 2 * g_.n_par, e_,
                         tr(lang, "◀ 선택", "◀ chosen") if list(tt) == list(terms) else ""])
        best = min(c[1] for c in comp)
        for c in comp:
            c.insert(2, c[1] - best)
    # spatial block cross-validation with the fitted covariance parameters (no refit)
    lam, rho, s, nuv = gp.theta
    from wb_recipes import block_folds
    xy = np.column_stack(G.local_km(la, lo, float(la.mean()), float(lo.mean())))
    er = eff_range(rho, nuv) if spatial else float("nan")
    bsize = float(p.get("block_km") or (er if np.isfinite(er) and er > 0 else 50.0))
    folds = block_folds(xy, max(1.0, min(bsize, max(np.ptp(xy[:, 0]), np.ptp(xy[:, 1])) / 3)), 5, 1)
    cv = np.full(len(z), np.nan)
    X = gp.X
    for f in range(5):
        te, trn = folds == f, folds != f
        if te.sum() == 0 or trn.sum() < X.shape[1] + 2:
            continue
        sub = GP(X[trn], z[trn], D[np.ix_(trn, trn)], a[trn], b[trn], nu=nuv, spatial=spatial)
        sub.theta = gp.theta
        sub._finish()
        cv[te] = sub.predict(X[te], D[np.ix_(te, trn)], 0)[0]
    okc = np.isfinite(cv)
    cv_rmse = float(np.sqrt(np.mean((cv[okc] - z[okc]) ** 2))) if okc.any() else float("nan")
    # isoscape on the structural raster
    cells = np.flatnonzero(land.ravel())
    lg, og, eg = LATg.ravel()[cells], LONg.ravel()[cells], Zg.ravel()[cells]
    eg = np.where(np.isfinite(eg), np.maximum(eg, 0), 0)
    Dg = gc_km(lg, og, la, lo)
    omega = s if disp is not None else 0.0
    mean_c, pvar_c = gp.predict(des(lg, og, eg), Dg, lam * (1 if spatial else 0) + omega)
    if disp is not None:
        lphi_c, dpv_c = disp.predict(np.ones((len(cells), 1)), Dg[:, disp.ok], disp.theta[0] * (1 if disp.spatial else 0) + disp.theta[2])
        rvar_c = np.exp(lphi_c)
    else:
        rvar_c, lphi_c, dpv_c = np.full(len(cells), s), None, None

    def full(v):
        out = np.full(Zg.size, np.nan)
        out[cells] = v
        return out.reshape(Zg.shape)

    maps = {"mean": full(mean_c), "mean_predVar": full(pvar_c), "mean_residVar": full(rvar_c), "mean_respVar": full(pvar_c + rvar_c)}
    if disp is not None:
        maps["disp"], maps["disp_predVar"] = full(np.exp(lphi_c)), full(dpv_c)
    label = p.get("label") or vcol
    STATE["fit"] = {"src": src, "des": des, "gp": gp, "disp": disp, "ref": ref, "maps": maps, "omega": omega, "spatial": spatial,
                    "label": label, "cv_rmse": cv_rmse}
    STATE["calib"] = None
    layers = []
    names = {"mean": tr(lang, "평균", "mean"), "mean_predVar": tr(lang, "예측분산", "prediction variance"), "mean_residVar": tr(lang, "잔차분산", "residual variance"),
             "mean_respVar": tr(lang, "반응분산", "response variance"), "disp": tr(lang, "잔차분산 모형(disp)", "dispersion"), "disp_predVar": tr(lang, "disp 예측분산(log 척도)", "disp prediction variance (log)")}
    for k, m in maps.items():
        G.add_raster(f"isx_{k}", m, ref["south"], ref["west"], ref["north"], ref["east"], f"IsoriX {label} {names[k]}", "‰" if k == "mean" else "", "isoscape", "IsoriX",
                     "viridis" if k == "mean" else "magma")
        layers.append(G.layer_out(f"isx_{k}"))
    # tables
    b_raw, se_raw = des.coef_raw(gp.beta, gp.XtViX_inv)
    tnames = [tr(lang, "절편", "intercept")] + [tr(lang, TERM_KO[t] + (" (1000 m당)" if t == "elev" else ""), t + (" (per 1000 m)" if t == "elev" else "")) for t in terms]
    tables = {
        "isx_src": table(tr(lang, f"prepsources: 위치별 집계 ({len(src)}곳)", f"prepsources: per-location aggregation ({len(src)} locations)"),
                         src.rename(columns={"source_ID": tr(lang, "지점", "source_ID"), "lat": tr(lang, "위도", "lat"), "long": tr(lang, "경도", "long"), "elev": tr(lang, "고도 (m)", "elev (m)"),
                                             "n_source_value": "n", "mean_source_value": tr(lang, "평균", "mean"), "var_source_value": tr(lang, "분산", "variance")}),
                         tr(lang, "IsoriX처럼 위치마다 평균·분산·측정 수로 줄였습니다. n이 1인 위치는 분산 모형에서 빠집니다.", "One row per location as in IsoriX; locations with n = 1 do not enter the dispersion model.")),
        "isx_fix": table(tr(lang, "isofit: 평균 모형의 고정효과", "isofit: mean model fixed effects"),
                         pd.DataFrame({tr(lang, "항", "term"): tnames, tr(lang, "추정값", "estimate"): b_raw, "SE": se_raw, "t": b_raw / np.where(se_raw > 0, se_raw, np.nan)})),
    }
    vrows = [[tr(lang, "공간 효과 분산 λ (Matérn)", "spatial variance λ (Matérn)"), lam if spatial else None],
             [tr(lang, "역척도 ρ (1/km)", "inverse scale ρ (1/km)"), rho if spatial else None],
             [tr(lang, "매끄러움 ν", "smoothness ν"), nuv if spatial else None],
             [tr(lang, "상관 0.05 거리 (km)", "distance at correlation 0.05 (km)"), er],
             [tr(lang, "비공간(위치) 효과 분산 ω" if disp is not None else "잔차분산 φ (분산 모형 없음, 측정 1회 기준)", "uncorrelated variance ω" if disp is not None else "residual variance φ (no dispersion model)"), s],
             [tr(lang, "로그우도 (ML)", "log-likelihood (ML)"), gp.loglik], [tr(lang, "유효 자유도 tr(H)", "effective df tr(H)"), edf], ["cAIC", caic],
             [tr(lang, "공간 블록 교차검증 RMSE (모수 고정)", "spatial block CV RMSE (fixed parameters)"), cv_rmse]]
    if disp is not None:
        vrows += [[tr(lang, "분산 모형: log φ 절편", "dispersion: log φ intercept"), float(disp.beta[0])],
                  [tr(lang, "분산 모형: 공간 효과 분산", "dispersion: spatial variance"), disp.theta[0] if disp.spatial else None],
                  [tr(lang, "분산 모형에 쓴 위치 수", "locations in dispersion model"), int(disp.ok.sum())]]
    tables["isx_var"] = table(tr(lang, "isofit: 분산 성분과 적합도", "isofit: variance components and fit"), pd.DataFrame(vrows, columns=[tr(lang, "항목", "item"), tr(lang, "값", "value")]),
                              tr(lang, "cAIC는 조건부 우도와 hat 행렬의 대각합으로 계산한 근사치입니다(spaMM 값과 소수점까지 같지는 않음). 같은 자료로 만든 모형끼리만 비교하십시오.",
                                 "cAIC is approximated from the conditional likelihood and the trace of the hat matrix (not identical to spaMM). Compare models on the same data only."))
    if comp:
        tables["isx_aic"] = table(tr(lang, "모형 비교 (cAIC, 낮을수록 예측력이 좋음)", "Model comparison (cAIC; lower = better prediction)"),
                                  pd.DataFrame(comp, columns=[tr(lang, "고정효과", "fixed effects"), "cAIC", "ΔcAIC", tr(lang, "주변 AIC", "marginal AIC"), "tr(H)", tr(lang, "선택한 모형", "chosen")]),
                                  tr(lang, "ΔcAIC < 2인 모형들은 예측력이 비슷합니다. 고고학 자료는 지점이 적으므로 단순한 모형을 우선하십시오.", "Models within ΔcAIC < 2 predict similarly; prefer the simpler one with few sources."))
    rng_land = np.nanpercentile(maps["mean"], [5, 95])
    findings = [tr(lang, f"{label}: 위치 {len(src)}곳으로 평균·분산 모형을 적합했습니다. 격자 {Zg.shape[1]}×{Zg.shape[0]} 셀의 isoscape를 GIS 탭 레이어 'IsoriX'에 넣었습니다.",
                   f"{label}: {len(src)} locations; isoscape on a {Zg.shape[1]}×{Zg.shape[0]} grid added to the GIS tab (group 'IsoriX')."),
                tr(lang, f"육지 셀 평균값의 5–95% 범위 {rng_land[0]:.2f}–{rng_land[1]:.2f}, 공간 블록 CV RMSE {cv_rmse:.2f}.", f"5–95% range of the mean {rng_land[0]:.2f}–{rng_land[1]:.2f}; block-CV RMSE {cv_rmse:.2f}."),
                tr(lang, "isoscape는 현대 기준자료로 학습한 것입니다. 과거 기후·해수면 차이로 절대값이 달랐을 수 있음을 논의에 적으십시오.", "The isoscape is trained on modern baseline data; discuss past climate offsets.")]
    if np.isfinite(cv_rmse) and (rng_land[1] - rng_land[0]) < 2 * cv_rmse:
        findings.append(tr(lang, f"경고: 지역 간 값 차이({rng_land[1] - rng_land[0]:.2f})가 블록 CV RMSE의 2배보다 작아 산지 구분력이 낮습니다.",
                           f"Warning: the spatial contrast ({rng_land[1] - rng_land[0]:.2f}) is below twice the block-CV RMSE: weak discrimination."))
    figures = {"isx_maps": fig_out("isx_maps", tr(lang, "isoscape: 평균 · 예측분산 · 잔차분산 · 반응분산", "isoscape: mean, prediction, residual and response variance"), _fig_maps(maps, ref, src, label, lang)),
               "isx_diag": fig_out("isx_diag", tr(lang, "isofit 진단: 공간 상관과 관측 대 적합", "isofit diagnostics"), _fig_diag(gp, z, fitted, cv, spatial, lang))}
    meth = tr(lang, f"IsoriX(Courtiol & Rousset 2017; Courtiol et al. 2019)의 구조를 따라, 위치별 평균 {label}을 고정효과({', '.join(TERM_KO[t] for t in terms) or '절편만'}) + Matérn 공간 효과(대권거리, ν {'추정' if nu is None else f'= {nu}'}) + {'비공간 위치 효과' if disp is not None else '측정 수로 나눈 잔차분산'}의 선형혼합모형으로 ML 적합했다"
                  + (f"; 위치 내 분산은 log 분산의 감마 편향을 보정한 공간 모형(분산 모형)으로 적합해 평균 모형의 잔차분산으로 썼다" if disp is not None else "")
                  + ". 구조 래스터(DEM)의 셀마다 평균, 예측분산(보편 크리깅 분산), 잔차분산, 반응분산(= 예측분산 + 잔차분산)을 계산했다. 브라우저용 numpy/scipy 재구현이다.",
                  f"Following IsoriX, location means of {label} were fitted by ML with fixed effects ({', '.join(terms) or 'intercept'}), a Matérn spatial effect (great-circle distance) and "
                  + ("an uncorrelated effect, with residual variances from a spatial dispersion model of bias-corrected log variances" if disp is not None else "a residual variance divided by n")
                  + "; mean, prediction, residual and response variances were computed on the structural raster. numpy/scipy re-implementation.")
    return {"tables": tables, "figures": figures, "layers": layers, "summary": {"methods": meth, "findings": findings},
            "data": {"n": len(src), "cv_rmse": cv_rmse, "range": [float(rng_land[0]), float(rng_land[1])]}}


# ----------------------------------------------------------------------------- calibration
def invert_desk(c, d, se_c, se_d, s2_inv, N, sign):
    """Pivot a published lm(source ~ sample) to lm(sample ~ source) from its summary statistics (IsoriX 'desk_inverse')."""
    Syy = s2_inv / se_d ** 2
    Sxy = d * Syy
    ybar = sign * math.sqrt(max(0.0, (se_c ** 2 / s2_inv - 1 / N) * Syy))
    xbar = c + d * ybar
    Sxx = s2_inv * (N - 2) + d * Sxy
    b = Sxy / Sxx
    a = ybar - b * xbar
    s2 = (Syy - b * Sxy) / (N - 2)
    cov = s2 * np.array([[1 / N + xbar ** 2 / Sxx, -xbar / Sxx], [-xbar / Sxx, 1 / Sxx]])
    return a, b, cov, s2


def _src_at(lat, lon, elev, F):
    """Isoscape mean and prediction covariance at points."""
    gp, des, src = F["gp"], F["des"], F["src"]
    la, lo = src["lat"].to_numpy(float), src["long"].to_numpy(float)
    e = np.where(np.isfinite(elev), elev, G.sample(F["ref"], lat, lon))
    e = np.where(np.isfinite(e), np.maximum(e, 0), 0)
    Xg, Dg = des(lat, lon, e), gc_km(lat, lon, la, lo)
    c0 = (gp.theta[0] if F["spatial"] else 0) + F["omega"]
    m, v = gp.predict(Xg, Dg, c0)
    C = gp.pred_cov(Xg, gc_km(lat, lon, lat, lon), Dg, np.full(len(lat), c0))
    return m, v, C


def op_calib(p, lang):
    F = STATE["fit"]
    if F is None:
        raise ValueError(tr(lang, "먼저 ① isoscape를 만드세요.", "Build the isoscape (step 1) first."))
    method = p.get("method", "wild")
    pts = None
    if method in ("wild", "lab"):
        df = _frame(p.get("calib"))
        cy = _col(df, r"시료값|sample_?value|값|value", "시료값", lang)
        y = df[cy].map(_f).to_numpy()
    if method == "wild":
        cla, clo = _col(df, LAT, "위도", lang), _col(df, LON, "경도", lang)
        csite, cel = _col(df, r"유적|site_?id|site|지점"), _col(df, r"고도|elev")
        lat, lon = df[cla].map(_f).to_numpy(), df[clo].map(_f).to_numpy()
        ok = np.isfinite(y) & np.isfinite(lat) & np.isfinite(lon)
        site = (df[csite].astype(str) if csite else df[cla].astype(str) + "," + df[clo].astype(str)).to_numpy()[ok]
        y, lat, lon = y[ok], lat[ok], lon[ok]
        elev = df[cel].map(_f).to_numpy()[ok] if cel else np.full(len(y), np.nan)
        us, idx = np.unique(site, return_inverse=True)
        if len(us) < 3:
            raise ValueError(tr(lang, "보정 유적이 3곳 이상 필요합니다.", "Need calibration samples from ≥ 3 sites."))
        first = np.array([np.flatnonzero(idx == k)[0] for k in range(len(us))])
        m, v, C = _src_at(lat[first], lon[first], elev[first], F)
        Z = np.eye(len(us))[idx]
        xs = m[idx]

        def nll(q):
            a, b, lphi = q
            S = b * b * (Z @ C @ Z.T) + math.exp(lphi) * np.eye(len(y))
            try:
                L = cho_factor(S + 1e-10 * np.eye(len(y)), lower=True)
            except np.linalg.LinAlgError:
                return 1e12
            r = y - a - b * xs
            return float(np.log(np.diag(L[0])).sum() + 0.5 * r @ cho_solve(L, r))

        b0, a0 = np.polyfit(xs, y, 1)
        res = optimize.minimize(nll, [a0, b0, math.log(max(np.var(y - a0 - b0 * xs), 1e-4))], method="Nelder-Mead", options={"xatol": 1e-7, "fatol": 1e-9, "maxiter": 4000})
        a, b, lphi = res.x
        h = 1e-4
        Hm = np.zeros((2, 2))
        for i in range(2):
            for j in range(2):
                e1, e2 = np.eye(3)[i] * h, np.eye(3)[j] * h
                Hm[i, j] = (nll(res.x + e1 + e2) - nll(res.x + e1 - e2) - nll(res.x - e1 + e2) + nll(res.x - e1 - e2)) / (4 * h * h)
        cov, phi = np.linalg.inv(Hm), math.exp(lphi)
        pts = (xs, y, np.sqrt(v[idx]))
    elif method == "lab":
        cx = _col(df, r"원천값|source_?value|물|water", "원천값", lang)
        x = df[cx].map(_f).to_numpy()
        ok = np.isfinite(x) & np.isfinite(y)
        x, y = x[ok], y[ok]
        if len(y) < 3:
            raise ValueError(tr(lang, "짝 자료가 3쌍 이상 필요합니다.", "Need ≥ 3 paired values."))
        A = np.column_stack([np.ones(len(x)), x])
        (a, b), *_ = np.linalg.lstsq(A, y, rcond=None)
        phi = float(np.sum((y - a - b * x) ** 2) / (len(y) - 2))
        cov = phi * np.linalg.inv(A.T @ A)
        pts = (x, y, None)
    elif method == "desk":
        pr = PRESETS.get(p.get("preset"), {})
        a, b = _f(p.get("intercept")), _f(p.get("slope"))
        a, b = (pr.get("intercept", np.nan) if not np.isfinite(a) else a), (pr.get("slope", np.nan) if not np.isfinite(b) else b)
        sa, sb, phi = (_f(p.get(k)) for k in ("intercept_se", "slope_se", "resid_var"))
        sa, sb = (0.0 if not np.isfinite(sa) else sa), (0.0 if not np.isfinite(sb) else sb)
        phi = pr.get("resid_var", 0.0) if not np.isfinite(phi) else phi
        cov = np.diag([sa ** 2, sb ** 2])
    elif method == "desk_inverse":
        vals = [_f(p.get(k)) for k in ("intercept", "slope", "intercept_se", "slope_se", "resid_var", "N")]
        if not all(np.isfinite(vals)) or vals[5] < 4:
            raise ValueError(tr(lang, "desk_inverse에는 절편·기울기·두 SE·잔차분산·N이 모두 필요합니다.", "desk_inverse needs intercept, slope, both SEs, residual variance and N."))
        a, b, cov, phi = invert_desk(*vals[:5], vals[5], 1 if _f(p.get("sign_mean_Y", 1)) >= 0 else -1)
    else:
        raise ValueError(method)
    if not np.isfinite(a) or not np.isfinite(b) or b == 0:
        raise ValueError(tr(lang, "절편·기울기가 올바르지 않습니다.", "Invalid intercept or slope."))
    STATE["calib"] = {"method": method, "a": float(a), "b": float(b), "cov": np.asarray(cov, float), "phi": float(phi)}
    ref, maps = F["ref"], F["maps"]
    cs = a + b * maps["mean"]
    G.add_raster("isx_calibscape", cs, ref["south"], ref["west"], ref["north"], ref["east"], tr(lang, "IsoriX calibscape (시료 척도 평균)", "IsoriX calibscape (sample scale)"), "‰", "isoscape", "IsoriX", "viridis")
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    mname = {"wild": tr(lang, "wild (야생·정주 생물, isoscape 예측값 사용)", "wild"), "lab": tr(lang, "lab (짝지은 시료·원천 값)", "lab"),
             "desk": tr(lang, "desk (발표된 식 sample ~ source)", "desk"), "desk_inverse": tr(lang, "desk_inverse (발표된 식 source ~ sample을 뒤집음)", "desk_inverse")}[method]
    tab = pd.DataFrame([[tr(lang, "절편", "intercept"), a, se[0]], [tr(lang, "기울기", "slope"), b, se[1]], [tr(lang, "잔차분산 φ", "residual variance φ"), phi, None]],
                       columns=[tr(lang, "모수", "parameter"), tr(lang, "추정값", "estimate"), "SE"])
    figs = {"isx_cal": fig_out("isx_cal", tr(lang, "calibfit: 보정선과 95% 신뢰대", "calibfit: calibration line with 95% CI"), _fig_calib(a, b, cov, pts, F["maps"]["mean"], lang)),
            "isx_cs": fig_out("isx_cs", tr(lang, "calibscape: 시료 척도로 바꾼 평균 isoscape", "calibscape: mean isoscape on the sample scale"), _fig_one(cs, ref, tr(lang, "시료 척도 예상값", "expected sample value"), "viridis", lang))}
    findings = [tr(lang, f"보정식: 시료 = {a:.3f} + {b:.4f} × 원천 (φ = {phi:.3g}).", f"Calibration: sample = {a:.3f} + {b:.4f} × source (φ = {phi:.3g}).")]
    if method in ("desk", "desk_inverse"):
        findings.append(tr(lang, "desk 계열은 IsoriX 설명서가 '최후의 수단'이라 부르는 방법입니다. 발표된 식은 RMA가 아닌 최소제곱 회귀여야 하며, 빠진 SE·잔차분산은 0으로 가정되어 예측 영역이 좁게 나옵니다.",
                           "The desk methods are a last resort (IsoriX manual): the published fit must be least squares, not RMA; missing SEs or residual variance are taken as 0 and narrow the regions."))
    return {"tables": {"isx_calib": table(tr(lang, f"calibfit: {mname}", f"calibfit: {mname}"), tab)}, "figures": figs, "layers": [G.layer_out("isx_calibscape")],
            "summary": {"methods": tr(lang, f"보정법 {method}: 시료값 = a + b·원천값. "
                                            + ("보정 시료 위치의 isoscape 예측값과 그 예측 공분산을 b²배 한 무작위효과로 넣은 선형혼합모형을 ML로 적합했다(IsoriX 'wild'). " if method == "wild" else "")
                                            + "calibscape는 평균 isoscape에 보정식을 적용한 것으로, 분산은 바꾸지 않는다(IsoriX와 같음).",
                                            f"Calibration method {method}: sample = a + b·source; calibscape applies it to the mean isoscape only (as in IsoriX)."), "findings": findings}}


# ----------------------------------------------------------------------------- assignment
def op_find(p, lang):
    F, Cb = STATE["fit"], STATE["calib"]
    if F is None:
        raise ValueError(tr(lang, "먼저 ① isoscape를 만드세요.", "Build the isoscape (step 1) first."))
    if Cb is None:
        raise ValueError(tr(lang, "먼저 ② 보정을 실행하세요(같은 척도면 '같은 척도' desk).", "Run the calibration (step 2) first."))
    df = _frame(p.get("assign"))
    cy = _col(df, r"시료값|sample_?value|값|value", "시료값", lang)
    cid, cg = _col(df, r"시료|sample_?id|id|개체"), _col(df, r"집단|group|무덤|유구")
    cla, clo = _col(df, r"출토.*위도|find.*lat|^위도$|^lat"), _col(df, r"출토.*경도|find.*lon|^경도$|^lon")
    y = df[cy].map(_f).to_numpy()
    ok = np.isfinite(y)
    if not ok.any():
        raise ValueError(tr(lang, "할당할 시료값이 없습니다.", "No sample values to assign."))
    ids = (df[cid].astype(str) if cid else pd.Series([f"S{i + 1}" for i in range(len(df))])).to_numpy()
    grp = (df[cg].astype(str) if cg else pd.Series([tr(lang, "전체", "all")] * len(df))).to_numpy()
    flat = df[cla].map(_f).to_numpy() if cla else np.full(len(df), np.nan)
    flon = df[clo].map(_f).to_numpy() if clo else np.full(len(df), np.nan)
    cut = float(p.get("cutoff", 0.05))
    ref, maps = F["ref"], F["maps"]
    mu, pv_ = maps["mean"], maps["mean_predVar"]
    extra = maps["mean_residVar"] if p.get("add_residvar") else 0
    land = np.isfinite(mu)
    area = G.cell_area_km2(ref) * np.ones(mu.shape)
    a, b, cov, phi = Cb["a"], Cb["b"], Cb["cov"], Cb["phi"]
    rows, layers, pvs, gpv = [], [], {}, {}
    from wb_recipes import _cell_of
    for i in np.flatnonzero(ok):
        xh = (y[i] - a) / b
        g = np.array([1.0, xh])
        vcal = (phi + g @ cov @ g) / b ** 2
        var = pv_ + vcal + extra
        pv = np.where(land, 2 * stats.norm.sf(np.abs(xh - mu) / np.sqrt(np.maximum(var, 1e-12))), np.nan)
        pvs[ids[i]] = pv
        gpv.setdefault(grp[i], []).append(pv)
        reg = land & (pv > cut)
        cell = _cell_of(ref, flat[i], flon[i]) if np.isfinite(flat[i]) and np.isfinite(flon[i]) else None
        best = np.unravel_index(int(np.nanargmax(pv)), pv.shape)
        LATc, LONc = G.centers(ref)
        rows.append([ids[i], grp[i], y[i], xh, math.sqrt(vcal), float(area[reg].sum()), float(reg.sum() / max(1, land.sum())),
                     ("" if cell is None else (tr(lang, "예", "yes") if reg[cell] else tr(lang, "아니오", "no"))), float(LATc[best[0]]), float(LONc[best[1]])])
    for k, (sid, pv) in enumerate(pvs.items()):
        if k < 12:
            G.add_raster(f"isx_pv_{k}", pv, ref["south"], ref["west"], ref["north"], ref["east"], tr(lang, f"IsoriX p값 {sid}", f"IsoriX p-value {sid}"), "", "posterior", "IsoriX", "YlOrRd", 0, 1)
            layers.append(G.layer_out(f"isx_pv_{k}"))
    grows, gmaps = [], {}
    for gname, lst in gpv.items():
        X2 = -2 * np.sum([np.log(np.clip(q, 1e-300, 1)) for q in lst], axis=0)
        gp_ = np.where(land, stats.chi2.sf(X2, 2 * len(lst)), np.nan)
        gmaps[gname] = gp_
        reg = land & (gp_ > cut)
        grows.append([gname, len(lst), float(area[reg].sum()), float(reg.sum() / max(1, land.sum()))])
        k = len(gmaps) - 1
        G.add_raster(f"isx_grp_{k}", gp_, ref["south"], ref["west"], ref["north"], ref["east"], tr(lang, f"IsoriX 집단 p값 {gname} (Fisher)", f"IsoriX group p-value {gname} (Fisher)"), "", "posterior", "IsoriX", "YlOrRd", 0, 1)
        layers.append(G.layer_out(f"isx_grp_{k}"))
    cols = [tr(lang, "시료", "sample"), tr(lang, "집단", "group"), tr(lang, "시료값", "sample value"), tr(lang, "원천 척도 추정값", "source-scale estimate"), tr(lang, "보정 SD", "calibration SD"),
            tr(lang, f"예측 영역 km² (p > {cut:g})", f"region km² (p > {cut:g})"), tr(lang, "육지 대비 비율", "share of land"), tr(lang, "출토지가 영역 안", "find site inside"),
            tr(lang, "p 최대 위도", "max-p lat"), tr(lang, "p 최대 경도", "max-p lon")]
    note = tr(lang, "p값이 작은(유의한) 곳은 '그 시료가 오지 않았을 근거가 있는 곳'입니다. p > 기준값인 영역은 '값이 맞아 배제되지 않는 곳'일 뿐 출신지를 뜻하지 않습니다. 같은 값을 갖는 먼 지역도 함께 보고하십시오.",
              "Small (significant) p-values are evidence that the sample did NOT come from there; the region with p > cutoff only lists locations not excluded, not an origin.")
    tables = {"isx_find": table(tr(lang, "isofind: 개체별 할당", "isofind: per-sample assignment"), pd.DataFrame(rows, columns=cols), note),
              "isx_group": table(tr(lang, "isofind: 집단 할당 (Fisher 결합)", "isofind: group assignment (Fisher)"),
                                 pd.DataFrame(grows, columns=[tr(lang, "집단", "group"), "n", tr(lang, f"예측 영역 km² (p > {cut:g})", f"region km² (p > {cut:g})"), tr(lang, "육지 대비 비율", "share of land")]),
                                 tr(lang, "Fisher 결합은 집단 전체가 같은 곳에서 왔다는 가정 아래의 검정입니다. 이동성이 섞인 집단에는 쓰지 마십시오.", "Fisher's method assumes all samples share one origin; do not use it for mixed groups."))}
    figs = {"isx_pv": fig_out("isx_pv", tr(lang, f"isofind: 개체별 p값 지도 (회색 = p ≤ {cut:g}, 배제)", f"isofind: p-value maps (grey = p ≤ {cut:g})"), _fig_pv(pvs, ref, cut, flat, flon, ids, lang)),
            "isx_grp": fig_out("isx_grp", tr(lang, "isofind: 집단 p값 지도 (Fisher)", "isofind: group p-value map (Fisher)"), _fig_pv(gmaps, ref, cut, None, None, None, lang))}
    findings = [tr(lang, f"시료 {len(rows)}개를 할당했습니다(지도 레이어는 처음 12개와 집단 {len(gmaps)}개).", f"{len(rows)} samples assigned (layers for the first 12 and {len(gmaps)} groups)."),
                tr(lang, "결과 문장은 '○○ 지역과 값이 부합한다(p > 0.05 영역)'처럼 쓰고, '출신지는 ○○'라고 단정하지 마십시오.", "Write 'consistent with region X (p > 0.05)', never 'originated in X'.")]
    if not p.get("add_residvar"):
        findings.append(tr(lang, "검정통계량의 분산 = isoscape 예측분산 + 보정 분산 (IsoriX와 같은 구성; 보정 공분산은 무시 neglect_covPredCalib = TRUE).",
                           "Test variance = isoscape prediction variance + calibration variance (as IsoriX, neglect_covPredCalib = TRUE)."))
    return {"tables": tables, "figures": figs, "layers": layers,
            "summary": {"methods": tr(lang, f"각 시료값을 보정식으로 원천 척도로 바꾼 뒤(x̂ = (y − a)/b), 셀마다 검정통계량 x̂ − isoscape 평균을 정규분포(분산 = 예측분산 + 보정분산)로 검정한 양측 p값 지도를 만들고, 집단은 Fisher 방법(−2Σln p ~ χ²₂ₖ)으로 결합했다(IsoriX isofind). p > {cut:g}인 영역을 예측 영역으로 보고했다.",
                                      f"Each sample was converted to the source scale and tested per cell (two-sided normal test of x̂ − isoscape mean); groups combined by Fisher's method (IsoriX isofind); region = p > {cut:g}."),
                        "findings": findings}}


# ----------------------------------------------------------------------------- example (SYNTHETIC)
def _truth(lat, lon, elev):
    return -6.0 - 0.9 * (lat - 36.0) - 2.2 * elev / 1000.0 + 0.5 * np.sin(1.7 * (lon - 126.0))


def op_example(p, lang):
    """SYNTHETIC GNIP-like monthly δ18O for the Korean peninsula, wild calibration fauna and individuals to assign."""
    rng = np.random.default_rng(7)
    lat, lon = rng.uniform(34.6, 38.2, 36), rng.uniform(126.3, 129.3, 36)
    elev = np.round(np.clip(rng.gamma(2.0, 140.0, 36), 2, 1200))
    mu = _truth(lat, lon, elev)
    rows = []
    for i in range(36):
        sd = math.exp(0.35 + 0.25 * (lat[i] - 36))
        for m in range(1, 13):
            rows.append([f"SYN_ST{i + 1:02d}", round(lat[i], 4), round(lon[i], 4), elev[i], m, round(mu[i] + 1.2 * math.cos((m - 1) / 12 * 2 * math.pi) + rng.normal(0, sd), 2)])
    sites = [(35.25, 128.85), (36.55, 127.25), (37.45, 126.95), (35.85, 129.2), (34.95, 126.75), (37.8, 128.6), (36.1, 128.1), (35.5, 127.6)]
    crow = []
    for k, (a_, o_) in enumerate(sites):
        e = 80.0 + 60 * k
        for j in range(4):
            crow.append([f"SYN_유적{k + 1}", a_, o_, e, round(21.9 + 0.649 * _truth(a_, o_, e) + rng.normal(0, 0.45), 2)])
    arow = []
    for j in range(10):
        a_, o_, e = ((35.3, 128.8, 50) if j < 6 else (37.6, 127.0, 60))
        arow.append([f"SYN_개체{j + 1}", round(21.9 + 0.649 * _truth(a_, o_, e) + rng.normal(0, 0.4), 2), 35.23, 128.89, "SYN_A호분" if j < 6 else "SYN_B호분"])
    return {"sources": {"cols": ["지점", "위도", "경도", "고도", "월", "값"], "rows": rows},
            "calib": {"cols": ["유적", "위도", "경도", "고도", "시료값"], "rows": crow},
            "assign": {"cols": ["시료", "시료값", "출토 위도", "출토 경도", "집단"], "rows": arow},
            "note": tr(lang, "SYNTHETIC: 가상 강수 δ¹⁸O(‰ VSMOW, 월별 36개 관측소), 가상 동물 법랑질 인산염 δ¹⁸O(wild 보정), 가상 개체 10명. 실제 자료가 아닙니다.",
                       "SYNTHETIC data: invented precipitation δ18O, fauna phosphate δ18O and 10 individuals; not real.")}


# ----------------------------------------------------------------------------- figures
def _ext(ref):
    return [ref["west"], ref["east"], ref["south"], ref["north"]]


def _axmap(ax, z, ref, cmap, title, lang, vmin=None, vmax=None):
    im = ax.imshow(z, extent=_ext(ref), origin="upper", cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest")
    ax.set_aspect(1 / math.cos(math.radians((ref["south"] + ref["north"]) / 2)))
    ax.set_title(title, fontsize=9, loc="left")
    ax.tick_params(labelsize=7)
    ax.grid(False)
    ax.set_facecolor("#e6edf2")
    return im


def _fig_maps(maps, ref, src, label, lang):
    keys = ["mean", "mean_predVar", "mean_residVar", "mean_respVar"]
    ttl = {"mean": tr(lang, f"평균 {label}", f"mean {label}"), "mean_predVar": tr(lang, "예측분산 (모형 불확실성)", "prediction variance"),
           "mean_residVar": tr(lang, "잔차분산 (위치 내 변동)", "residual variance"), "mean_respVar": tr(lang, "반응분산 (새 관측 1회의 분산)", "response variance")}
    fig, axs = plt.subplots(2, 2, figsize=(8.6, 8.0))
    for ax, k in zip(axs.ravel(), keys):
        im = _axmap(ax, maps[k], ref, "viridis" if k == "mean" else "magma", ttl[k], lang)
        ax.scatter(src["long"], src["lat"], s=8, c="white", edgecolors="#1a1b1d", linewidths=0.5)
        fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    fig.tight_layout()
    return fig


def _fig_one(z, ref, lab, cmap, lang):
    fig, ax = plt.subplots(figsize=(5.4, 5.0))
    im = _axmap(ax, z, ref, cmap, "", lang)
    fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02, label=lab)
    fig.tight_layout()
    return fig


def _fig_diag(gp, z, fitted, cv, spatial, lang):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(8.4, 3.6))
    lam, rho, s, nu = gp.theta
    d = np.linspace(0, float(gp.D.max()), 200)
    if spatial:
        a1.plot(d, matern(d, rho, nu), color=PALETTE[0])
        a1.axhline(0.05, ls="--", lw=0.8, color="#999")
    a1.set_xlabel(tr(lang, "거리 (km)", "distance (km)"))
    a1.set_ylabel(tr(lang, "공간 상관 (Matérn)", "spatial correlation"))
    a1.set_ylim(0, 1.02)
    a2.scatter(z, fitted, s=14, color=PALETTE[0], label=tr(lang, "적합값 (BLUP)", "fitted (BLUP)"))
    okc = np.isfinite(cv)
    a2.scatter(z[okc], cv[okc], s=14, facecolors="none", edgecolors=PALETTE[1], label=tr(lang, "블록 CV 예측", "block-CV prediction"))
    lo, hi = float(np.nanmin(z)), float(np.nanmax(z))
    a2.plot([lo, hi], [lo, hi], ls="--", lw=0.8, color="#999")
    a2.set_xlabel(tr(lang, "관측 평균", "observed mean"))
    a2.set_ylabel(tr(lang, "예측", "predicted"))
    a2.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    return fig


def _fig_calib(a, b, cov, pts, mean_map, lang):
    fig, ax = plt.subplots(figsize=(5.0, 4.2))
    if pts is not None:
        x, y, sx = pts
        ax.errorbar(x, y, xerr=sx, fmt="o", ms=4, color=PALETTE[0], ecolor="#bbb", lw=0.8)
        lo, hi = float(np.min(x)), float(np.max(x))
    else:
        lo, hi = float(np.nanmin(mean_map)), float(np.nanmax(mean_map))
    xx = np.linspace(lo - 0.1 * (hi - lo + 1), hi + 0.1 * (hi - lo + 1), 100)
    Xm = np.column_stack([np.ones_like(xx), xx])
    se = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", Xm, cov, Xm), 0))
    ax.plot(xx, a + b * xx, color=PALETTE[1])
    ax.fill_between(xx, a + b * xx - 1.96 * se, a + b * xx + 1.96 * se, color=PALETTE[1], alpha=0.2, lw=0)
    ax.set_xlabel(tr(lang, "원천 값 (isoscape)", "source value"))
    ax.set_ylabel(tr(lang, "시료 값", "sample value"))
    fig.tight_layout()
    return fig


def _fig_pv(pvs, ref, cut, flat, flon, ids, lang):
    items = list(pvs.items())[:12]
    n = max(1, len(items))
    nc = min(4, n)
    nr = int(math.ceil(n / nc))
    fig, axs = plt.subplots(nr, nc, figsize=(2.6 * nc + 0.6, 2.6 * nr + 0.3), squeeze=False)
    im = None
    for k, ax in enumerate(axs.ravel()):
        if k >= len(items):
            ax.axis("off")
            continue
        name, pv = items[k]
        im = _axmap(ax, np.where(pv > cut, pv, np.nan), ref, "YlOrRd", str(name), lang, 0, 1)
        ax.imshow(np.where(np.isfinite(pv) & (pv <= cut), 1.0, np.nan), extent=_ext(ref), origin="upper", cmap="Greys", vmin=0, vmax=2, alpha=0.6)
        if flat is not None and ids is not None:
            j = list(ids).index(name) if name in list(ids) else None
            if j is not None and np.isfinite(flat[j]):
                ax.plot(flon[j], flat[j], marker="*", ms=8, color="#1a1b1d")
    if im is not None:
        fig.colorbar(im, ax=axs.ravel().tolist(), fraction=0.03, pad=0.02, label="p")
    return fig


OPS = {"fit": op_fit, "calib": op_calib, "find": op_find, "example": op_example}


def run(op, payload, lang="ko"):
    if op == "presets":
        return {k: {"label": v[lang if lang in ("ko", "en") else "ko"], "intercept": v["intercept"], "slope": v["slope"], "resid_var": v["resid_var"]} for k, v in PRESETS.items()}
    if op not in OPS:
        raise ValueError(f"unknown IsoriX op: {op}")
    return OPS[op](payload, lang)
