"""Checks for the workbench analysis modules (workbench/py), which run in Pyodide in the browser."""

import json
import math
import os
import sys
import unittest

import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "workbench", "py"))

import wb_common  # noqa: E402
import wb_isoscape as iso  # noqa: E402
import wb_stats  # noqa: E402

wb_common.setup_matplotlib()


def field(n=60, seed=2):
    rng = np.random.default_rng(seed)
    lat = rng.uniform(34.5, 38.3, n)
    lon = rng.uniform(126.2, 129.3, n)
    x, y = iso.project(lon, lat, lon.mean(), lat.mean())
    xy = np.c_[x, y]
    C = np.exp(-3 * iso.pairwise(xy) / 120)
    v = -7.5 - 0.6 * (lat - 36) + np.linalg.cholesky(C + 1e-8 * np.eye(n)) @ rng.normal(size=n) + rng.normal(0, 0.15, n)
    return lat, lon, xy, v


class StatsTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1)
        self.a, self.b, self.c = rng.normal(0, 1, 20), rng.normal(0.8, 2, 15), rng.normal(-0.5, 1.5, 18)

    def test_welch_anova_with_two_groups_equals_welch_t_squared(self):
        f, d1, d2, p = wb_stats.welch_anova([self.a, self.b])
        t, pt = stats.ttest_ind(self.a, self.b, equal_var=False)
        self.assertAlmostEqual(f, t ** 2, places=8)
        self.assertAlmostEqual(d2, wb_stats.welch_df(self.a, self.b), places=8)
        self.assertAlmostEqual(p, pt, places=8)

    def test_games_howell_with_two_groups_equals_welch_t(self):
        (_, _, _, _, _, p), = wb_stats.games_howell({"a": self.a, "b": self.b})
        self.assertAlmostEqual(p, stats.ttest_ind(self.a, self.b, equal_var=False)[1], places=5)

    def test_dunn_is_antisymmetric_and_holm_is_monotone(self):
        rows = wb_stats.dunn_holm({"a": self.a, "b": self.b, "c": self.c})
        self.assertEqual(len(rows), 3)
        for _, _, dr, z, p, pa in rows:
            self.assertGreaterEqual(pa, p - 1e-12)
            self.assertAlmostEqual(p, 2 * stats.norm.sf(abs(z)))
        self.assertEqual(wb_common.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])

    def test_describe_matches_numpy(self):
        d = wb_stats.describe(self.a)
        self.assertEqual(d["n"], 20)
        self.assertAlmostEqual(d["sd"], np.std(self.a, ddof=1))
        self.assertAlmostEqual(d["shapiro_p"], stats.shapiro(self.a)[1])

    def test_run_produces_tables_figures_and_json(self):
        recs = [{"g": g, "d13C": v, "d15N": w, "x": "" if i == 0 else v * 0.3}
                for g, arr in (("A", self.a), ("B", self.b), ("C", self.c)) for i, (v, w) in enumerate(zip(arr, arr[::-1] + 5))]
        r = wb_stats.run(recs, {"vars": ["d13C", "d15N", "x"], "group": "g", "lang": "en", "ellipse": True})
        for key in ("desc", "tests", "posthoc_gh", "posthoc_dunn", "corr", "pca_eigen", "pca_load"):
            self.assertIn(key, r["tables"])
        for key in ("xy", "box", "corr", "pca"):
            self.assertTrue(r["figures"][key]["svg"].startswith("<svg"))
        ev = [row[3] for row in r["tables"]["pca_eigen"]["rows"]]
        self.assertAlmostEqual(ev[-1], 100.0, places=6)
        json.dumps(r)
        self.assertEqual(sum(1 for row in r["tables"]["tests"]["rows"] if row[0].startswith("δ¹³C") and row[-1] == "✓"), 1)
        png = wb_common.export_figure("stats_xy", "png", 150)
        self.assertGreater(len(png), 1000)


class IsoscapeTests(unittest.TestCase):
    def test_closed_form_loocv_matches_refitting(self):
        _, _, xy, v = field(40)
        vg = {"model": "exponential", "nugget": 0.02, "psill": 1.0, "range": 120}
        for drift in (False, True):
            p, var = iso.Kriging(xy, v, vg, drift=drift).loocv()
            for i in (0, 7, 23):
                m = np.arange(len(v)) != i
                bp, bv = iso.Kriging(xy[m], v[m], vg, drift=drift).predict(xy[i][None, :])
                self.assertAlmostEqual(p[i], bp[0], places=8)
                self.assertAlmostEqual(var[i], bv[0], places=8)

    def test_kriging_is_exact_at_data_and_local_equals_global(self):
        _, _, xy, v = field(30)
        vg = {"model": "spherical", "nugget": 0.0, "psill": 1.0, "range": 150}
        p, var = iso.Kriging(xy, v, vg).predict(xy)
        np.testing.assert_allclose(p, v, atol=1e-8)
        np.testing.assert_allclose(var, 0, atol=1e-8)
        g = iso.Kriging(xy, v, vg).loocv()[0]
        loc = iso.Kriging(xy, v, vg, neighbors=len(v) - 1).loocv()[0]
        np.testing.assert_allclose(g, loc, atol=1e-8)

    def test_idw_exact_and_weighted_mean(self):
        xy = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0]])
        z = np.array([1.0, 2.0, 3.0])
        m = iso.IDW(xy, z, 2.0)
        self.assertAlmostEqual(m.predict(xy[:1])[0][0], 1.0)
        w = 1 / np.array([5.0, 5.0, math.hypot(5, 10)]) ** 2
        self.assertAlmostEqual(m.predict(np.array([[5.0, 0.0]]))[0][0], np.sum(w * z) / w.sum())

    def test_morans_i_matches_formula_and_detects_structure(self):
        _, _, xy, v = field(60)
        W = iso.knn_weights(xy, 6)
        I, z, p = iso.morans_i(v, W, 199, np.random.default_rng(0))
        zc = v - v.mean()
        self.assertAlmostEqual(I, len(v) / W.sum() * (zc @ W @ zc) / (zc @ zc))
        self.assertLess(p, 0.05)
        Ir, _, pr = iso.morans_i(np.random.default_rng(5).normal(size=60), W, 199, np.random.default_rng(0))
        self.assertGreater(pr, 0.01)

    def test_variogram_fit_recovers_structure(self):
        rng = np.random.default_rng(4)
        xy = rng.uniform(0, 600, (150, 2))
        C = 1.0 * np.exp(-3 * iso.pairwise(xy) / 150)
        z = np.linalg.cholesky(C + 1e-8 * np.eye(150)) @ rng.normal(size=150)
        h, g, n, _ = iso.empirical_variogram(iso.pairwise(xy), z, 12, 400)
        fit = iso.fit_variogram(h, g, n, "exponential", 848, float(np.var(z, ddof=1)))
        self.assertLess(fit["nugget"], 0.4)
        self.assertTrue(60 < fit["range"] < 450, fit)

    def test_run_end_to_end_and_ascii_grid(self):
        lat, lon, _, v = field(50)
        recs = [{"lat": a, "lon": b, "d18O": c} for a, b, c in zip(lat, lon, v)]
        recs.append({"lat": lat[0], "lon": lon[0], "d18O": v[0] + 0.2})  # duplicate location
        recs.append({"lat": "", "lon": 127, "d18O": -7})
        for method in ("ok", "uk", "idw"):
            r = iso.run(recs, {"lat": "lat", "lon": "lon", "value": "d18O", "method": method, "perms": 49, "ncols": 40, "lang": "en"})
            json.dumps(r)
            g = r["data"]["grid"]
            self.assertEqual(len(g["pred"]), g["nrows"] * g["ncols"])
            self.assertIn("compare", r["tables"])
            self.assertEqual(len(r["notes"]) >= 2, True)
        lines = r["data"]["asc"].splitlines()
        self.assertTrue(lines[0].startswith("ncols 40"))
        self.assertEqual(len(lines), 6 + g["nrows"])
        self.assertEqual(len(lines[6].split()), 40)


if __name__ == "__main__":
    unittest.main()
