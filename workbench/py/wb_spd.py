"""Radiocarbon calibration and summed probability distributions (SPD), after the rcarbon approach
(Crema & Bevan 2021; Shennan et al. 2013; Timpson et al. 2014).

  calibration: normal likelihood of the 14C age given the curve mean and the combined error, on a 1-year grid
               (IntCal20 or Marine20 with ΔR);
  HPD ranges: 68.3% and 95.4% highest posterior density intervals;
  binning: dates of the same site whose median calibrated ages lie within h years (complete linkage)
           share one unit of weight;
  SPD: sum of (optionally normalised) calibrated densities × bin weights, optional running mean;
  null-model test: exponential, uniform or linear growth fitted to the SPD; n bins are simulated from the
           fitted model, back-calibrated (with observed errors), calibrated and summed; a 95% envelope and
           a global p value from the summed excursions;
  permutation test: group labels shuffled across bins to test whether group SPDs differ from the pooled SPD.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

import matplotlib.pyplot as plt

from wb_common import MUTED, PALETTE, colors_for, fig_out, table, tr

CURVES: Dict[str, dict] = {}


def load_curve(name, text):
    rows = [l.split(",") for l in text.splitlines() if l and l[0].isdigit()]
    a = np.array([[float(x) for x in r[:3]] for r in rows])
    a = a[np.argsort(a[:, 0])]
    cal = np.arange(0, int(a[-1, 0]) + 1)
    CURVES[name] = {"cal": cal, "mu": np.interp(cal, a[:, 0], a[:, 1]), "sig": np.interp(cal, a[:, 0], a[:, 2])}
    return CURVES[name]


def calibrate(c14, err, curve, cal=None, delta_r=0.0, dr_err=0.0, normalise=True):
    """Calibrated densities (rows = dates) on the calendar grid `cal` (years BP)."""
    c = CURVES[curve]
    cal = c["cal"] if cal is None else cal
    mu = np.interp(cal, c["cal"], c["mu"])[None, :] + np.asarray(delta_r, float).reshape(-1, 1)
    s2 = np.interp(cal, c["cal"], c["sig"])[None, :] ** 2 + np.asarray(err, float).reshape(-1, 1) ** 2 + np.asarray(dr_err, float).reshape(-1, 1) ** 2
    d = np.exp(-0.5 * (np.asarray(c14, float).reshape(-1, 1) - mu) ** 2 / s2) / np.sqrt(2 * np.pi * s2)
    if normalise:
        d = d / np.maximum(d.sum(axis=1, keepdims=True), 1e-300)
    return d


def hpd(cal, dens, level):
    o = np.argsort(dens)[::-1]
    cum = np.cumsum(dens[o]) / dens.sum()
    keep = np.zeros(len(dens), bool)
    keep[o[: np.searchsorted(cum, level) + 1]] = True
    runs, start = [], None
    for i, k in enumerate(keep):
        if k and start is None:
            start = i
        if (not k or i == len(keep) - 1) and start is not None:
            end = i if k else i - 1
            runs.append((int(cal[end]), int(cal[start])))  # (older BP, younger BP)
            start = None
    return sorted(runs, key=lambda r: -r[1])


def bp_to_bcad(bp):
    y = 1950 - bp
    return f"AD {y}" if y > 0 else f"BC {1 - y}"


def bins_for(sites, medians, h):
    from scipy.cluster.hierarchy import fcluster, linkage
    labels = np.empty(len(sites), dtype=object)
    for s in pd.unique(sites):
        idx = np.where(sites == s)[0]
        if len(idx) == 1 or h <= 0:
            for j, i in enumerate(idx):
                labels[i] = f"{s}_{j if h <= 0 else 0}"
            continue
        Z = linkage(medians[idx].reshape(-1, 1), method="complete")
        cl = fcluster(Z, t=h, criterion="distance")
        for i, c in zip(idx, cl):
            labels[i] = f"{s}_{c}"
    return labels


def running_mean(x, w):
    if w <= 1:
        return x
    k = np.ones(int(w)) / int(w)
    return np.convolve(x, k, mode="same")


def spd_from(dens, weights):
    return (dens * weights[:, None]).sum(axis=0)


# ----------------------------------------------------------------------------- figures
def fig_spd(cal, obs, env, lang, title, dates_med=None, booms=None):
    fig, ax = plt.subplots(figsize=(8.0, 3.8))
    x = cal
    if env is not None:
        lo, hi, mean = env
        ax.fill_between(x, lo, hi, color="#bdbab0", alpha=0.6, lw=0, label=tr(lang, "귀무모형 95% 포락선", "null-model 95% envelope"))
        ax.plot(x, mean, color="#807e77", lw=0.8, ls="--")
        ax.fill_between(x, hi, obs, where=obs > hi, color="#e34948", alpha=0.45, lw=0, label=tr(lang, "기대보다 많음", "above expectation"))
        ax.fill_between(x, lo, obs, where=obs < lo, color="#2166ac", alpha=0.45, lw=0, label=tr(lang, "기대보다 적음", "below expectation"))
    ax.plot(x, obs, color="#1a1b1d", lw=1.3, label="SPD")
    if dates_med is not None:
        ax.plot(dates_med, np.full(len(dates_med), -0.03 * obs.max()), "|", color="#eb6834", ms=7, alpha=0.7)
    ax.set_xlim(x.max(), x.min())
    ax.set_xlabel("cal BP")
    ax.set_ylabel(tr(lang, "합산 확률", "summed probability"))
    ax2 = ax.secondary_xaxis("top", functions=(lambda b: 1950 - b, lambda a: 1950 - a))
    ax2.set_xlabel("BC (−) / AD")
    ax.legend(fontsize=7.5, loc="upper left")
    ax.set_title(title, fontsize=9, color=MUTED, loc="left")
    fig.tight_layout()
    return fig


def fig_groups(cal, curves, envs, lang):
    k = len(curves)
    fig, axes = plt.subplots(k, 1, figsize=(8.0, 1.9 * k + 0.6), sharex=True, squeeze=False)
    cols = colors_for(list(curves))
    for i, (g, y) in enumerate(curves.items()):
        ax = axes[i][0]
        if envs and g in envs:
            lo, hi = envs[g]
            ax.fill_between(cal, lo, hi, color="#bdbab0", alpha=0.6, lw=0)
            ax.fill_between(cal, hi, y, where=y > hi, color="#e34948", alpha=0.45, lw=0)
            ax.fill_between(cal, lo, y, where=y < lo, color="#2166ac", alpha=0.45, lw=0)
        ax.plot(cal, y, color=cols[g], lw=1.4)
        ax.set_ylabel(str(g), rotation=0, ha="right", va="center", fontsize=9)
        ax.set_yticks([])
    axes[-1][0].set_xlim(cal.max(), cal.min())
    axes[-1][0].set_xlabel("cal BP")
    fig.suptitle(tr(lang, "집단별 SPD (회색: 집단 표지를 섞은 순열 95% 포락선)", "SPD by group (grey: 95% envelope from permuted group labels)"), fontsize=9, color=MUTED, x=0.01, ha="left")
    fig.tight_layout()
    return fig


def fig_dates(cal, dens, labels, lang, maxn=40):
    n = min(len(labels), maxn)
    fig, ax = plt.subplots(figsize=(7.2, 0.26 * n + 1.0))
    for i in range(n):
        d = dens[i] / dens[i].max()
        ax.fill_between(cal, i, i + 0.85 * d, color="#2a78d6", alpha=0.7, lw=0)
    ax.set_yticks(np.arange(n) + 0.3)
    ax.set_yticklabels(labels[:n], fontsize=7)
    m = dens[:n].sum(0) > 1e-6 * dens[:n].sum(0).max()
    ax.set_xlim(cal[m].max() + 50, cal[m].min() - 50)
    ax.set_xlabel("cal BP")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- main
def run(payload: dict, lang: str) -> dict:
    for nm, text in (payload.get("curves") or {}).items():
        if nm not in CURVES and text:
            load_curve(nm, text)
    recs = payload.get("dates") or []
    df = pd.DataFrame(recs)
    if df.empty:
        raise ValueError(tr(lang, "연대 자료가 없습니다.", "No dates."))
    need = {"c14", "err"}
    if not need.issubset(df.columns):
        raise ValueError(tr(lang, "14C 연대와 오차 열을 고르세요.", "Choose the 14C age and error columns."))
    df["c14"] = pd.to_numeric(df["c14"], errors="coerce")
    df["err"] = pd.to_numeric(df["err"], errors="coerce")
    df = df[np.isfinite(df.c14) & np.isfinite(df.err) & (df.err > 0)].reset_index(drop=True)
    if len(df) < 2:
        raise ValueError(tr(lang, "유효한 연대가 2개 이상 필요합니다.", "At least 2 valid dates are needed."))
    for c, v in (("site", "site"), ("lab", ""), ("group", ""), ("curve", "intcal20"), ("delta_r", 0.0), ("dr_err", 0.0)):
        if c not in df.columns:
            df[c] = v
    df["site"] = df["site"].astype(str).replace({"": "site", "nan": "site"})
    df["curve"] = df["curve"].astype(str).str.lower().map(lambda s: "marine20" if "marine" in s else "intcal20")
    df["delta_r"] = pd.to_numeric(df["delta_r"], errors="coerce").fillna(0.0)
    df["dr_err"] = pd.to_numeric(df["dr_err"], errors="coerce").fillna(0.0)
    norm = bool(payload.get("normalise", True))
    cal = CURVES["intcal20"]["cal"]
    dens = np.zeros((len(df), len(cal)))
    for cv in ("intcal20", "marine20"):
        m = (df.curve == cv).values
        if m.any():
            if cv not in CURVES:
                raise ValueError(f"curve {cv} not loaded")
            dens[m] = calibrate(df.c14[m], df.err[m], cv, cal, df.delta_r[m].values, df.dr_err[m].values, True)
    med = np.array([cal[np.searchsorted(np.cumsum(d) / d.sum(), 0.5)] for d in dens])
    # individual dates
    rows = []
    for i, r in df.iterrows():
        h1, h2 = hpd(cal, dens[i], 0.683), hpd(cal, dens[i], 0.954)
        fmt = lambda rr: "; ".join(f"{a}–{b}" for b, a in [(x[1], x[0]) for x in rr])
        fmt_ad = lambda rr: "; ".join(f"{bp_to_bcad(x[0])}–{bp_to_bcad(x[1])}" for x in rr)
        rows.append([r.get("lab") or i + 1, r["site"], int(r.c14), int(r.err), "Marine20" if r.curve == "marine20" else "IntCal20", int(med[i]),
                     fmt(h1), fmt(h2), fmt_ad(h2)])
    tables = {"dates": table(tr(lang, "개별 연대 보정 결과", "Calibrated dates"),
                             pd.DataFrame(rows, columns=[tr(lang, "시료(Lab)", "lab code"), tr(lang, "유적", "site"), "14C BP", "±", tr(lang, "보정곡선", "curve"),
                                                         tr(lang, "중앙값 (cal BP)", "median (cal BP)"), "68.3% (cal BP)", "95.4% (cal BP)", "95.4% (BC/AD)"]),
                             tr(lang, "IntCal20(Reimer et al. 2020) 또는 Marine20(Heaton et al. 2020, ΔR 적용)으로 보정. 범위는 최고사후밀도(HPD) 구간입니다.",
                                "Calibrated with IntCal20 (Reimer et al. 2020) or Marine20 (Heaton et al. 2020, with ΔR). Ranges are highest posterior density intervals."))}
    # time window
    tmax = int(payload.get("start_bp") or min(cal.max(), np.percentile(med, 99) + 100))
    tmin = int(payload.get("end_bp") or max(0, np.percentile(med, 1) - 100))
    win = (cal >= tmin) & (cal <= tmax)
    calw = cal[win]
    # bins
    h = float(payload.get("bin_h", 100))
    labels = bins_for(df.site.values, med.astype(float), h)
    counts = pd.Series(labels).value_counts()
    weights = np.array([1.0 / counts[l] for l in labels])
    if not norm:  # unnormalised densities keep the shape of the curve
        for cv in ("intcal20", "marine20"):
            m = (df.curve == cv).values
            if m.any():
                dens[m] = calibrate(df.c14[m], df.err[m], cv, cal, df.delta_r[m].values, df.dr_err[m].values, False) * 1.0
    rm = int(payload.get("runm", 0) or 0)
    spd = running_mean(spd_from(dens[:, win], weights), rm)
    nb = len(counts)
    figures = {}
    notes = []
    find = [tr(lang, f"연대 {len(df)}건, 유적 {df.site.nunique()}곳, 묶음(bin) {nb}개 (h = {h:.0f}년).", f"{len(df)} dates, {df.site.nunique()} sites, {nb} bins (h = {h:.0f} years).")]
    env = None
    model = payload.get("model", "exponential")
    nsim = int(payload.get("nsim", 200))
    if model != "none" and nb >= 5:
        rng = np.random.default_rng(int(payload.get("seed", 1)))
        t = calw.astype(float)
        y = spd.copy()
        if model == "exponential":
            pos = y > 0
            b = np.polyfit(t[pos], np.log(y[pos]), 1, w=np.sqrt(y[pos]))
            fit = np.exp(np.polyval(b, t))
            rate = (math.exp(-b[0] * 100) - 1) * 100  # % per century towards the present
            find.append(tr(lang, f"지수 귀무모형 성장률: 100년당 {rate:.2f}%.", f"Exponential null model growth: {rate:.2f}% per century."))
        elif model == "linear":
            b = np.polyfit(t, y, 1)
            fit = np.maximum(np.polyval(b, t), 1e-12)
        else:
            fit = np.full_like(t, y.mean())
        fit = fit / fit.sum() * y.sum()
        p_model = fit / fit.sum()
        errs = df.err.values
        cint = CURVES["intcal20"]
        calp = cal[(cal >= max(0, tmin - 1500)) & (cal <= tmax + 1500)]  # padded grid keeps normalisation near the edges
        padwin = (calp >= tmin) & (calp <= tmax)
        sims = np.zeros((nsim, len(calw)))
        for s in range(nsim):
            cal_s = rng.choice(calw, size=nb, p=p_model)
            mu = np.interp(cal_s, cint["cal"], cint["mu"])
            sg = np.interp(cal_s, cint["cal"], cint["sig"])
            e_s = rng.choice(errs, size=nb)
            c14_s = np.round(rng.normal(mu, np.sqrt(sg ** 2)))
            d_s = calibrate(c14_s, e_s, "intcal20", calp, normalise=norm)[:, padwin]
            ss = running_mean(d_s.sum(axis=0), rm)
            sims[s] = ss / max(ss.sum(), 1e-300) * spd.sum()
        lo, hi = np.percentile(sims, 2.5, axis=0), np.percentile(sims, 97.5, axis=0)
        mean = sims.mean(axis=0)
        sd = sims.std(axis=0) + 1e-300
        def excursion(v):
            z = (v - mean) / sd
            zl, zh = (lo - mean) / sd, (hi - mean) / sd
            return np.sum(np.where(z > zh, z - zh, 0)) + np.sum(np.where(z < zl, zl - z, 0))
        stat = excursion(spd)
        p_glob = (np.sum([excursion(sv) >= stat for sv in sims]) + 1) / (nsim + 1)
        env = (lo, hi, mean)
        # periods outside the envelope
        per = []
        state = np.where(spd > hi, 1, np.where(spd < lo, -1, 0))
        i = 0
        while i < len(state):
            if state[i] != 0:
                j = i
                while j + 1 < len(state) and state[j + 1] == state[i]:
                    j += 1
                if j - i >= 10:
                    per.append([tr(lang, "많음(번성)", "above (boom)") if state[i] > 0 else tr(lang, "적음(쇠퇴)", "below (bust)"), int(calw[j]), int(calw[i]), bp_to_bcad(int(calw[j])), bp_to_bcad(int(calw[i]))])
                i = j + 1
            else:
                i += 1
        per.sort(key=lambda r: -r[2])
        tables["spd_test"] = table(tr(lang, f"귀무모형 검정 ({model}, {nsim}회 모의실험): 전체 p = {p_glob:.3f}", f"Null-model test ({model}, {nsim} simulations): global p = {p_glob:.3f}"),
                                   pd.DataFrame(per, columns=[tr(lang, "벗어남", "deviation"), tr(lang, "시작 (cal BP)", "from (cal BP)"), tr(lang, "끝 (cal BP)", "to (cal BP)"), "from (BC/AD)", "to (BC/AD)"])
                                   if per else pd.DataFrame([[tr(lang, "포락선을 10년 이상 벗어난 구간 없음", "no excursion longer than 10 years"), None, None, None, None]],
                                                            columns=[tr(lang, "벗어남", "deviation"), tr(lang, "시작 (cal BP)", "from (cal BP)"), tr(lang, "끝 (cal BP)", "to (cal BP)"), "from (BC/AD)", "to (BC/AD)"]),
                                   tr(lang, "전체 p < 0.05이면 SPD가 귀무모형(예: 일정한 지수 성장)으로 설명되지 않습니다. 개별 구간의 번성·쇠퇴는 전체 검정이 유의할 때만 해석하세요.",
                                      "A global p < 0.05 means the SPD departs from the null model (e.g. steady exponential growth). Interpret individual booms and busts only when the global test is significant."))
        find.append(tr(lang, f"귀무모형({model}) 검정: 전체 p = {p_glob:.3f}" + (f"; 벗어난 구간 {len(per)}곳 (가장 이른 것 {per[0][1]}–{per[0][2]} cal BP, {per[0][0]})." if per else "."),
                       f"Null-model ({model}) test: global p = {p_glob:.3f}" + (f"; {len(per)} excursions (earliest {per[0][1]}–{per[0][2]} cal BP, {per[0][0]})." if per else ".")))
    elif nb < 5:
        notes.append(tr(lang, "묶음이 5개 미만이라 귀무모형 검정을 하지 않았습니다.", "Fewer than 5 bins: no null-model test."))
    figures["spd"] = fig_out("gis_spd", tr(lang, "합산 확률 분포 (SPD)", "Summed probability distribution (SPD)"),
                             fig_spd(calw, spd, env, lang, tr(lang, f"n = {len(df)} 연대 / {nb} 묶음, {'정규화' if norm else '비정규화'}" + (f", 이동평균 {rm}년" if rm > 1 else ""),
                                                                f"n = {len(df)} dates / {nb} bins, {'normalised' if norm else 'unnormalised'}" + (f", running mean {rm} yr" if rm > 1 else "")), med))
    figures["dates"] = fig_out("gis_spd_dates", tr(lang, "개별 보정 연대", "Calibrated dates"),
                               fig_dates(cal, dens / np.maximum(dens.max(axis=1, keepdims=True), 1e-300), [f"{r[0]} ({r[1]})" for r in rows], lang))
    # groups
    groups = df.group.astype(str).replace({"nan": "", "None": ""})
    if (groups != "").any() and groups[groups != ""].nunique() >= 2:
        rng = np.random.default_rng(2)
        bins_df = pd.DataFrame({"bin": labels, "group": groups}).drop_duplicates("bin")
        glabs = bins_df.group.values
        gu = [g for g in pd.unique(glabs) if g]
        dens_w = dens[:, win] * weights[:, None]
        bin_index = {b: i for i, b in enumerate(bins_df.bin)}
        B = np.zeros((len(bins_df), win.sum()))
        for i, l in enumerate(labels):
            B[bin_index[l]] += dens_w[i]
        def gspd(lab):
            out = {}
            for g in gu:
                s = B[lab == g].sum(0)
                out[g] = s / max(s.sum(), 1e-300)
            return out
        obs_g = gspd(glabs)
        nperm = int(payload.get("nperm", 200))
        perms = {g: [] for g in gu}
        for _ in range(nperm):
            pl = rng.permutation(glabs)
            for g, v in gspd(pl).items():
                perms[g].append(v)
        envs, prow = {}, []
        for g in gu:
            P = np.array(perms[g])
            lo, hi = np.percentile(P, 2.5, axis=0), np.percentile(P, 97.5, axis=0)
            envs[g] = (lo, hi)
            mean, sd = P.mean(0), P.std(0) + 1e-300
            def exc(v):
                z = (v - mean) / sd
                return np.sum(np.where(z > (hi - mean) / sd, z - (hi - mean) / sd, 0)) + np.sum(np.where(z < (lo - mean) / sd, (lo - mean) / sd - z, 0))
            st = exc(obs_g[g])
            pg = (np.sum([exc(v) >= st for v in P]) + 1) / (nperm + 1)
            prow.append([g, int((glabs == g).sum()), pg])
        tables["spd_perm"] = table(tr(lang, f"집단 비교 순열 검정 ({nperm}회)", f"Permutation test between groups ({nperm} permutations)"),
                                   pd.DataFrame(prow, columns=[tr(lang, "집단", "group"), tr(lang, "묶음 수", "bins"), tr(lang, "전체 p", "global p")]),
                                   tr(lang, "p < 0.05이면 그 집단의 시간 분포가 전체(집단 표지를 섞은 경우)와 다릅니다.", "p < 0.05 means the group's time distribution differs from the pooled one."))
        figures["groups"] = fig_out("gis_spd_groups", tr(lang, "집단별 SPD 비교", "SPD by group"), fig_groups(calw, obs_g, envs, lang))
        find += [tr(lang, f"{g}: 순열 검정 p = {pg:.3f}{' (전체와 다름)' if pg < 0.05 else ''}.", f"{g}: permutation p = {pg:.3f}{' (differs from pooled)' if pg < 0.05 else ''}.") for g, _, pg in prow]
    summary = {"methods": tr(lang, f"방사성탄소연대 {len(df)}건을 IntCal20(Reimer et al. 2020)" + (" 및 Marine20(Heaton et al. 2020; ΔR 적용)" if (df.curve == "marine20").any() else "") +
                             f"으로 보정하고, 같은 유적에서 중앙값이 {h:.0f}년 이내인 연대를 한 묶음으로 하여(complete linkage) 묶음 가중치를 준 합산 확률 분포(SPD)를 {tmax}–{tmin} cal BP 구간에서 계산하였다" +
                             (f"(이동평균 {rm}년)" if rm > 1 else "") + ". " + (f"SPD는 {model} 귀무모형에서 {nb}개 묶음을 {nsim}회 모의 생성·역보정·재보정한 결과의 95% 포락선과 비교하였다(Shennan et al. 2013; Timpson et al. 2014; rcarbon 방식)." if env is not None else ""),
                             f"{len(df)} radiocarbon dates were calibrated with IntCal20 (Reimer et al. 2020)" + (" and Marine20 (Heaton et al. 2020; with ΔR)" if (df.curve == "marine20").any() else "") +
                             f". Dates from the same site with medians within {h:.0f} years were binned (complete linkage) and a bin-weighted summed probability distribution (SPD) was computed for {tmax}–{tmin} cal BP" +
                             (f" (running mean {rm} yr)" if rm > 1 else "") + ". " + (f"The SPD was compared with a 95% envelope from {nsim} simulations of {nb} bins under a {model} null model, back-calibrated and recalibrated (Shennan et al. 2013; Timpson et al. 2014; as in rcarbon)." if env is not None else "")),
               "findings": find}
    return {"layers": [], "tables": tables, "figures": figures, "notes": notes, "summary": summary}
