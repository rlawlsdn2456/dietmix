"""Checks for the workbench analysis modules (workbench/py), which run in Pyodide in the browser."""

import json
import math
import os
import sys
import unittest

import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "workbench", "py"))

import wb_common  # noqa: E402
import wb_isoscape as iso  # noqa: E402
import wb_isoscape  # noqa: E402
import wb_profile  # noqa: E402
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
        r = wb_stats.run(recs, {"vars": ["d13C", "d15N", "x"], "group": "g", "lang": "en", "ellipse": True, "pca": True})
        for key in ("desc", "tests", "posthoc_gh", "posthoc_dunn", "corr", "pca_eigen", "pca_load"):
            self.assertIn(key, r["tables"])
        for key in ("xy", "box_0", "corr", "pca"):
            self.assertTrue(r["figures"][key]["svg"].startswith("<svg"))
        ev = [row[3] for row in r["tables"]["pca_eigen"]["rows"]]
        self.assertAlmostEqual(ev[-1], 100.0, places=6)
        json.dumps(r)
        self.assertEqual(sum(1 for row in r["tables"]["tests"]["rows"] if row[1].startswith("δ¹³C") and row[-1] == "✓"), 1)
        png = wb_common.export_figure("stats_xy", "png", 150)
        self.assertGreater(len(png), 1000)


class ExtendedStatsTests(unittest.TestCase):
    def test_two_way_anova_balanced_matches_textbook_sums_of_squares(self):
        rng = np.random.default_rng(3)
        a = np.repeat(["a1", "a2", "a3"], 8)
        b = np.tile(np.repeat(["b1", "b2"], 4), 3)
        y = rng.normal(0, 1, 24) + (a == "a2") * 1.5 + (b == "b2") * 0.8
        rows, dferr = wb_stats.two_way_anova(y, a, b)
        df = pd.DataFrame({"y": y, "a": a, "b": b})
        gm = y.mean()
        ss_a = sum(len(g) * (g.mean() - gm) ** 2 for _, g in df.groupby("a")["y"])
        ss_b = sum(len(g) * (g.mean() - gm) ** 2 for _, g in df.groupby("b")["y"])
        ss_cells = sum(len(g) * (g.mean() - gm) ** 2 for _, g in df.groupby(["a", "b"])["y"])
        ss_err = sum(((g - g.mean()) ** 2).sum() for _, g in df.groupby(["a", "b"])["y"])
        self.assertAlmostEqual(rows[0][1], ss_a, places=8)
        self.assertAlmostEqual(rows[1][1], ss_b, places=8)
        self.assertAlmostEqual(rows[2][1], ss_cells - ss_a - ss_b, places=8)
        self.assertAlmostEqual(rows[3][1], ss_err, places=8)
        self.assertEqual((rows[0][2], rows[1][2], rows[2][2], dferr), (2, 1, 2, 18))

    def test_standard_ellipse_area_and_overlap(self):
        rng = np.random.default_rng(1)
        x, y = rng.multivariate_normal([0, 0], [[2.0, 0.6], [0.6, 1.0]], 400).T
        e = wb_stats.standard_ellipse(x, y)
        cov = np.cov(x, y)
        self.assertAlmostEqual(e["sea"], math.pi * math.sqrt(np.linalg.det(cov)), places=8)
        self.assertAlmostEqual(e["seac"], e["sea"] * 399 / 398, places=8)
        self.assertAlmostEqual(wb_stats.ellipse_overlap(e, e, 800) / e["seac"], 1.0, delta=0.01)
        far = dict(e, mean=(e["mean"][0] + 100, e["mean"][1]))
        self.assertEqual(wb_stats.ellipse_overlap(e, far), 0.0)

    def test_chi_square_and_fisher(self):
        a = pd.Series(["M"] * 20 + ["F"] * 20)
        b = pd.Series(["yes"] * 15 + ["no"] * 5 + ["yes"] * 6 + ["no"] * 14)
        ct, res = wb_stats.chi_square(a, b)
        self.assertAlmostEqual(res["p"], stats.chi2_contingency(ct.values, correction=False)[1])
        self.assertAlmostEqual(res["fisher"], stats.fisher_exact(ct.values)[1])
        self.assertTrue(0 < res["V"] < 1)

    def test_profile_and_full_run_on_example_sheets(self):
        root = os.path.join(os.path.dirname(__file__), "..", "workbench", "examples", "stats_example.xlsx")
        book = pd.read_excel(root, sheet_name=None)
        expect = {"인골(모의)": "human", "동물(모의)": "animal", "식물(모의)": "plant", "물(모의)": "water", "유기물(모의)": "organic"}
        for sheet, stype in expect.items():
            recs = json.loads(book[sheet].to_json(orient="records", force_ascii=False))
            prof = wb_profile.profile(recs, {"sheet": sheet, "lang": "ko"})
            self.assertEqual(prof["sample_type"], stype, sheet)
            self.assertTrue(prof["recommendations"])
            p = prof["preset"]
            opts = dict(p, roles=prof["mapping"], sample_type=stype, filters=prof["filters"], id_col=prof["id_col"], lang="ko")
            r = wb_stats.run(recs, opts)
            json.dumps(r)
            self.assertIn("desc", r["tables"])
            if stype == "human":
                self.assertEqual(prof["mapping"]["sex"], "성별")
                self.assertEqual(prof["mapping"]["date"], "14C연대(BP)")
                for k in ("tests", "twoway", "chi_res", "regress", "niche", "qc"):
                    self.assertIn(k, r["tables"], k)
            if stype == "animal":
                self.assertEqual(prof["mapping"]["species"], "종")
                self.assertEqual(prof["mapping"]["subspecies"], "세부·아종")
            if stype == "water":
                self.assertIn("lmwl", r["tables"])
            if stype == "plant":
                self.assertIn("c3c4", r["tables"])
            sm = r["summary"]
            self.assertTrue(sm["methods"].startswith("분석 자료는"))
            self.assertTrue(sm["findings"])
            if stype == "human":
                self.assertTrue(any("시대별 차이" in f for f in sm["findings"]))
                self.assertIn("이원분산분석", sm["methods"])


class IsoscapeTests(unittest.TestCase):
    def test_gps_parsing(self):
        self.assertAlmostEqual(wb_isoscape.parse_coord("35°13'43.3\"N"), 35 + 13 / 60 + 43.3 / 3600)
        self.assertAlmostEqual(wb_isoscape.parse_coord("70°W"), -70)
        self.assertAlmostEqual(wb_isoscape.parse_coord("북위 35도 13분 43.3초"), 35 + 13 / 60 + 43.3 / 3600)
        for s in ("35.2287, 128.8894", "35°13'43.3\"N 128°53'21.8\"E", "35 13 43.3 128 53 21.8"):
            la, lo = wb_isoscape.parse_gps(s)
            self.assertAlmostEqual(la, 35.2287, places=3)
            self.assertAlmostEqual(lo, 128.8894, places=3)

    def test_isoscape_gps_column_isotope_and_conversion(self):
        root = os.path.join(os.path.dirname(__file__), "..", "workbench", "examples", "isoscape_example.xlsx")
        book = pd.read_excel(root, sheet_name=None)
        carb = json.loads(book["법랑질_탄산염(모의)"].to_json(orient="records", force_ascii=False))
        r = wb_isoscape.run(carb, {"gps": "GPS", "value": "d18O_탄산염_VPDB", "isotope": "auto", "convert": "carb_dw",
                                   "method": "ok", "perms": 49, "ncols": 40, "lang": "ko"})
        self.assertEqual(r["data"]["isotope"], "d18O_carb")
        self.assertIn("Chenery", r["summary"]["methods"])
        self.assertTrue(any("Moran" in f for f in r["summary"]["findings"]))
        self.assertIn("음용수", r["data"]["label"])
        x = np.array([p["v"] for p in r["data"]["points"]])
        self.assertTrue(np.all((x > -20) & (x < 0)))
        coll = json.loads(book["콜라겐(모의)"].to_json(orient="records", force_ascii=False))
        r2 = wb_isoscape.run(coll, {"lat": "위도", "lon": "경도", "value": "d15N_콜라겐", "method": "idw", "perms": 0, "ncols": 40, "lang": "en"})
        self.assertEqual(r2["data"]["isotope"], "d15N_coll")
        self.assertTrue(any("trophic" in n for n in r2["notes"]))
        water = json.loads(book["물_강수(모의)"].to_json(orient="records", force_ascii=False))
        r3 = wb_isoscape.run(water, {"lat": "위도(도분초)", "lon": "경도(도분초)", "value": "d18O", "method": "uk", "perms": 49, "ncols": 40})
        self.assertEqual(r3["data"]["isotope"], "d18O_water")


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


class SDMPrepTests(unittest.TestCase):
    """Analysis grid, DEM hydrology, sheet interpolation, vector rasterising, GeoTIFF and categorical MaxEnt."""

    @classmethod
    def setUpClass(cls):
        import wb_gis
        import wb_sdmprep
        cls.G, cls.P = wb_gis, wb_sdmprep
        # a valley sloping to the east: z = 0.5 * |y| + 0.2 * x (m), cell ~ 100 m
        n = 120
        yy, xx = np.meshgrid(np.linspace(-60, 60, n), np.linspace(0, 1, n), indexing="ij")
        z = (np.abs(yy) * 2.0 + (1 - xx) * 40.0).astype(np.float32)
        wb_gis.add_raster("valley", z, 35.0, 128.0, 35.108, 128.132, "valley", "m", "dem")
        wb_sdmprep.make_grid("valley", 35.0, 128.0, 35.108, 128.132, 200.0, "en")

    def test_grid_and_streams_follow_the_valley(self):
        g = self.P.grid()
        self.assertTrue(40 <= g["z"].shape[0] <= 70)
        out = self.G.run("sdm_terrain", {"vars": ["elev", "slope", "stream", "twi"], "stream_km2": 0.5, "lang": "en"})
        streams = self.G.RASTERS["dem_streams"]["z"]
        rows = np.where(np.isfinite(streams))[0]
        mid = g["z"].shape[0] / 2
        self.assertLess(abs(np.median(rows) - mid), 3)  # the channel is the valley floor
        d = [k for k in out["keys"] if self.G.RASTERS[k]["name"].startswith("Distance to streams")][0]
        dz = self.G.RASTERS[d]["z"]
        self.assertLess(float(np.nanmean(dz[int(mid)])), 0.3)
        self.assertGreater(float(np.nanmean(dz[0])), 2.0)
        twi = [k for k in out["keys"] if "wetness" in self.G.RASTERS[k]["name"]][0]
        self.assertGreater(float(np.nanmean(self.G.RASTERS[twi]["z"][int(mid)])), float(np.nanmean(self.G.RASTERS[twi]["z"][2])))

    def test_fill_depressions_drains_a_pit(self):
        z = np.full((9, 9), 10.0)
        z[4, 4] = 1.0
        z[0, :] = 5.0
        f = self.P.fill_depressions(z)
        self.assertGreater(f[4, 4], 9.99)

    def test_sheet_points_idw_kriging_and_categories(self):
        LAT, LON = self.P.grid_lonlat()
        rng = np.random.default_rng(1)
        idx = rng.choice(LAT.size, 40, replace=False)
        pts = [{"lat": float(LAT.ravel()[i]), "lon": float(LON.ravel()[i]), "v": 0.709 + 0.01 * (float(LON.ravel()[i]) - 128.0)} for i in idx]
        for m in ("idw", "kriging"):
            out = self.G.run("sdm_points", {"points": pts, "name": "Sr_" + m, "method": m, "lang": "en"})
            z = self.G.RASTERS[out["keys"][0]]["z"]
            self.assertLess(float(np.nanmean(z[:, :5])), float(np.nanmean(z[:, -5:])))
        cats = [{"lat": p["lat"], "lon": p["lon"], "v": "granite" if p["lon"] < 128.066 else "alluvium"} for p in pts]
        out = self.G.run("sdm_points", {"points": cats, "name": "geology", "method": "category", "lang": "en"})
        r = self.G.RASTERS[out["keys"][0]]
        self.assertEqual(r["kind"], "categorical")
        self.assertEqual(sorted(r["cats"]), ["alluvium", "granite"])
        self.assertEqual(r["cats"][int(r["z"][5, 2])], "granite")

    def test_vector_polygons_and_distance(self):
        poly = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"rock": "A"}, "geometry": {"type": "Polygon", "coordinates": [[[128.0, 35.0], [128.066, 35.0], [128.066, 35.108], [128.0, 35.108], [128.0, 35.0]]]}},
            {"type": "Feature", "properties": {"rock": "B"}, "geometry": {"type": "Polygon", "coordinates": [[[128.066, 35.0], [128.2, 35.0], [128.2, 35.108], [128.066, 35.108], [128.066, 35.0]]]}}]}
        out = self.G.run("sdm_vector", {"geojson": poly, "mode": "category", "field": "rock", "name": "rock", "lang": "en"})
        r = self.G.RASTERS[out["keys"][0]]
        self.assertEqual(r["cats"][int(r["z"][10, 3])], "A")
        self.assertEqual(r["cats"][int(r["z"][10, -3])], "B")
        line = {"type": "Feature", "properties": {}, "geometry": {"type": "LineString", "coordinates": [[128.0, 35.054], [128.132, 35.054]]}}
        out = self.G.run("sdm_vector", {"geojson": line, "mode": "distance", "name": "river", "lang": "en"})
        z = self.G.RASTERS[out["keys"][0]]["z"]
        self.assertAlmostEqual(float(np.nanmax(z)), 6.0, delta=0.4)  # half the 12 km north-south extent

    def test_geotiff_round_trip(self):
        from PIL import Image
        import io
        import base64
        out = self.G.run("geotiff", {"keys": [self.P.GRID["key"]], "lang": "en"})
        b = base64.b64decode(out["files"][self.P.GRID["key"]]["b64"])
        im = Image.open(io.BytesIO(b))
        g = self.P.grid()
        self.assertEqual(im.size, (g["z"].shape[1], g["z"].shape[0]))
        tie = im.tag_v2[33922]
        self.assertAlmostEqual(tie[3], g["west"], places=9)
        self.assertAlmostEqual(tie[4], g["north"], places=9)
        a = np.array(im)
        np.testing.assert_allclose(a[np.isfinite(g["z"])], g["z"][np.isfinite(g["z"])].astype(np.float32))

    @unittest.skipUnless(__import__("importlib").util.find_spec("sklearn"), "scikit-learn not installed")
    def test_categorical_maxent_thresholds_and_projection(self):
        import wb_sdm
        G = self.G
        g = self.P.grid()
        LAT, LON = self.P.grid_lonlat()
        nr, nc = g["z"].shape
        cat = (LON > 128.066).astype(float)
        G.add_raster("cov_soil_", cat, g["south"], g["west"], g["north"], g["east"], "soil", "", "categorical")
        G.RASTERS["cov_soil_"]["cats"] = ["poor", "good"]
        t_now = 10 + 0.0 * LAT + 5 * (LAT - 35.0) / 0.108
        G.add_raster("cov_T_now", t_now, g["south"], g["west"], g["north"], g["east"], "T", "C", "value", "now")
        G.add_raster("cov_T_mh", t_now + 1.0, g["south"], g["west"], g["north"], g["east"], "T", "C", "value", "MH")
        rng = np.random.default_rng(3)
        p = np.where(cat == 1, 1.0, 0.08) * np.exp(-((t_now - 12.5) / 1.0) ** 2)
        cells = rng.choice(p.size, 90, p=p.ravel() / p.sum())
        pts = [{"lat": float(LAT.ravel()[c]), "lon": float(LON.ravel()[c])} for c in cells]
        keys = ["cov_soil_", "cov_T_now", self.P.GRID["key"]]
        thr = {}
        for rule in ("p10", "mtp", "maxsss", "fixed"):
            out = wb_sdm.run({"points": pts, "keys": keys, "grid": self.P.GRID["key"], "model": "maxent", "features": "lqh", "n_bg": 3000, "folds": 3,
                              "threshold": rule, "threshold_value": 0.4, "project_groups": ["MH"], "label": "test", "lang": "en"}, "en")
            thr[rule] = out["threshold"]
        self.assertAlmostEqual(thr["fixed"], 0.4)
        self.assertLessEqual(thr["mtp"], thr["p10"])
        resp = {r_: v for r_, v in zip([row[0] for row in out["tables"]["sdm_vars"]["rows"]], [row[2] for row in out["tables"]["sdm_vars"]["rows"]])}
        self.assertIn("good", str(resp["soil"]))
        self.assertIn("sdm_pred_MH", G.RASTERS)
        self.assertIn("sdm_points_values.csv", out["files"])
        self.assertIn("map", out["figures"])
        # warmer MH: the optimum (12.5) moves to lower latitudes
        lat_now = np.nansum(G.RASTERS["sdm_pred"]["z"] * LAT) / np.nansum(G.RASTERS["sdm_pred"]["z"])
        lat_mh = np.nansum(G.RASTERS["sdm_pred_MH"]["z"] * LAT) / np.nansum(G.RASTERS["sdm_pred_MH"]["z"])
        self.assertLess(lat_mh, lat_now)




class GISTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import wb_gis
        cls.G = wb_gis

    def plane(self, key="plane"):
        z = np.tile(np.linspace(200, 0, 120), (100, 1)).astype(np.float32)  # falls to the east
        return self.G.add_raster(key, z, 35.0, 128.0, 35.1, 128.12, "plane", "m", "dem")

    def test_slope_aspect_and_hillshade(self):
        r = self.plane()
        s, a = self.G.slope_aspect(r)
        self.assertAlmostEqual(float(np.nanmedian(a)), 90.0, places=3)
        dx = math.radians(0.12 / 120) * self.G.R_EARTH * math.cos(math.radians(35.05))
        self.assertAlmostEqual(float(np.nanmedian(s)), math.degrees(math.atan((200 / 119) / dx)), places=2)
        hs = self.G.hillshade(r, azimuth=90, altitude=45)
        hs2 = self.G.hillshade(r, azimuth=270, altitude=45)
        self.assertGreater(np.nanmean(hs), np.nanmean(hs2))  # lit from the east, facing east
        self.assertTrue(np.nanmax(hs) <= 255 and np.nanmin(hs) >= 0)

    def test_mercator_grid_is_resampled_to_latlon(self):
        R = self.G.R_EARTH
        x0, y1 = self.G.merc_x(128.0), self.G.merc_y(35.2)
        y0 = self.G.merc_y(35.0)
        nr, nc = 200, 150
        d = (y1 - y0) / nr
        rows_y = y1 - (np.arange(nr) + 0.5) * d
        z = np.repeat(self.G.inv_merc_y(rows_y)[:, None], nc, axis=1)  # value = latitude
        key = self.G.load_grid(z, 3857, x0, y1, d, d, name="lat", kind="value", key="mlat")
        r = self.G.RASTERS[key]
        v = self.G.sample(r, [35.05, 35.15], [128.1, 128.1])
        np.testing.assert_allclose(v, [35.05, 35.15], atol=2e-4)

    @unittest.skipUnless(__import__("importlib").util.find_spec("pyproj"), "pyproj not installed")
    def test_korean_tm_grid_is_resampled(self):
        import pyproj
        tr = pyproj.Transformer.from_crs(4326, 5186, always_xy=True)
        x0, y0 = tr.transform(128.5, 35.3)
        xs = x0 + np.arange(100) * 100.0
        ys = y0 - np.arange(80) * 100.0
        X, Y = np.meshgrid(xs, ys)
        z = (X - x0) / 1000.0  # km east of the corner
        key = self.G.load_grid(z, 5186, x0 - 50, y0 + 50, 100.0, 100.0, name="east", kind="value", key="tm")
        lon, lat = pyproj.Transformer.from_crs(5186, 4326, always_xy=True).transform(x0 + 4000, y0 - 3000)
        self.assertAlmostEqual(float(self.G.sample(self.G.RASTERS[key], [lat], [lon])[0]), 4.0, delta=0.06)

    def test_heritage_snapshot_parser(self):
        import xml.etree.ElementTree as ET
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import fetch_khs
        x = ("<result><totalCnt>2</totalCnt><item><ccmaName><![CDATA[사적]]></ccmaName><ccbaMnm1><![CDATA[김해 봉황동 유적]]></ccbaMnm1>"
             "<ccbaCtcdNm>경남</ccbaCtcdNm><ccbaKdcd>13</ccbaKdcd><ccbaCncl>N</ccbaCncl><longitude>128.8741748</longitude><latitude>35.23235145</latitude></item>"
             "<item><ccbaMnm1>no point</ccbaMnm1><longitude>0</longitude><latitude>0</latitude></item></result>")
        rows = fetch_khs.parse(ET.fromstring(x))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:3], ["김해 봉황동 유적", "", "사적"])
        self.assertEqual(rows[0][5:7], [35.232351, 128.874175])
        self.assertFalse(rows[0][-1])

    def test_watershed_nested_sites(self):
        rr, cc = np.mgrid[0:101, 0:120]
        z = (100 - 0.5 * cc + 2.0 * np.abs(rr - 50)).astype(np.float32)  # a valley along row 50 draining east
        r = self.G.add_raster("valley", z, 35.0, 128.0, 35.1, 128.12, "valley", "m", "dem")
        la, lo = self.G.centers(r)
        pts = [{"name": "up", "lat": float(la[50]), "lon": float(lo[40])}, {"name": "down", "lat": float(la[52]), "lon": float(lo[100])}]
        res = self.G.run("watershed", {"dem": "valley", "points": pts, "window_km": 50, "snap_m": 300, "stream_km2": 0.5})
        rows = {row[0]: row for row in res["tables"]["basin"]["rows"]}
        self.assertGreater(rows["down"][4], 2 * rows["up"][4])                       # total upstream grows downstream
        self.assertAlmostEqual(rows["down"][5] + rows["up"][5], rows["down"][4], delta=0.05 * rows["down"][4])  # sub-basins partition it
        self.assertEqual(len(res["layers"]), 3)

    def test_tobler_flat_speed_and_viewshed_wall(self):
        z = np.zeros((61, 61), np.float32) + 10
        r = self.G.add_raster("flat", z, 35.0, 128.0, 35.06, 128.07, "flat", "m", "dem")
        t, srcs, per = self.G.tobler_minutes(r, [(35.03, 128.035)], max_minutes=600)
        lat, lon = self.G.centers(r)
        j = int(np.argmin(np.abs(lon - 128.065)))
        dist_km = math.radians(lon[j] - lon[30]) * 6378.137 * math.cos(math.radians(lat[30]))
        self.assertAlmostEqual(float(t[30, j]), dist_km / (6 * math.exp(-0.175)) * 60, delta=0.5)
        zw = z.copy()
        zw[:, 40] = 200  # a wall east of the observer
        rw = self.G.add_raster("wall", zw, 35.0, 128.0, 35.06, 128.07, "wall", "m", "dem")
        v = self.G.viewshed(rw, float(lat[30]), float(lon[30]), 1.6, 0.0, 10.0)
        self.assertEqual(v[30, 35], 1.0)
        self.assertEqual(v[30, 50], 0.0)

    def test_point_patterns_and_hotspots(self):
        g = np.array([(35 + i * 0.01, 128 + j * 0.01) for i in range(7) for j in range(7)])
        pts = [{"lat": a, "lon": b} for a, b in g]
        out = self.G.run("pattern", {"points": pts, "region": "bbox", "nsim": 39, "lang": "en"})
        R = out["tables"]["nni"]["rows"][0][4]
        self.assertGreater(R, 1.3)  # a regular grid is dispersed
        vals = [10.0 if (a > 35.04 and b > 128.04) else 0.0 for a, b in g]
        h = self.G.run("hotspot", {"points": pts, "values": vals, "band_km": 1.6, "lang": "en"})
        classes = [r[-1] for r in h["tables"]["gi"]["rows"]]
        self.assertTrue(any("hot" in c for c in classes))

    def test_contours_on_cone(self):
        lat = np.linspace(35.1, 35.0, 101)
        lon = np.linspace(128.0, 128.1, 101)
        LA, LO = np.meshgrid(lat, lon, indexing="ij")
        z = 500 - 3000 * np.hypot(LA - 35.05, LO - 128.05)
        r = self.G.add_raster("cone", z, 35.0, 128.0, 35.1, 128.1, "cone", "m", "dem")
        gj, levels = self.G.contours(r, 100)
        elevs = sorted({f["properties"]["elev"] for f in gj["features"]})
        self.assertEqual(elevs[-1], 400.0)
        self.assertGreaterEqual(len(gj["features"]), 4)

    @unittest.skipUnless(__import__("importlib").util.find_spec("sklearn"), "scikit-learn not installed")
    def test_maxent_recovers_preference(self):
        import wb_sdm
        rng = np.random.default_rng(0)
        n = 120
        x = np.tile(np.linspace(0, 100, n), (n, 1)).astype(np.float32)
        y = np.tile(np.linspace(0, 1, n)[:, None], (1, n)).astype(np.float32)
        self.G.add_raster("envx", x, 35.0, 128.0, 35.2, 128.2, "x", "", "value")
        self.G.add_raster("envy", y, 35.0, 128.0, 35.2, 128.2, "y", "", "value")
        lat, lon = self.G.centers(self.G.RASTERS["envx"])
        p = np.exp(-((x - 70) / 10) ** 2)
        cells = rng.choice(p.size, 80, p=p.ravel() / p.sum())
        pts = [{"lat": float(lat[c // n]), "lon": float(lon[c % n])} for c in cells]
        out = wb_sdm.run({"points": pts, "keys": ["envx", "envy"], "model": "maxent", "n_bg": 4000, "folds": 4, "lang": "en"}, "en")
        rows = dict((r[0], r[1]) for r in out["tables"]["sdm_eval"]["rows"])
        self.assertGreater(rows["training AUC (all data)"], 0.8)
        imp = dict((r[0], r[1]) for r in out["tables"]["sdm_imp"]["rows"])
        self.assertGreater(imp["x"], imp["y"])

    def test_radiocarbon_calibration_and_spd(self):
        import wb_spd
        text = open(os.path.join(ROOT, "scripts", "dietmix", "data", "intcal20.14c")).read()
        wb_spd.load_curve("intcal20", text)
        out = wb_spd.run({"dates": [{"c14": 3000, "err": 30, "site": "A"}, {"c14": 3010, "err": 30, "site": "A"}, {"c14": 2500, "err": 25, "site": "B"}],
                          "model": "none", "bin_h": 100}, "en")
        r95 = out["tables"]["dates"]["rows"][0][7]
        first = r95.split(";")[0]
        older, younger = map(int, first.split("–"))
        self.assertTrue(3320 <= older <= 3340, r95)   # OxCal/IntCal20: 1381–1129 BC
        self.assertTrue(3060 <= int(r95.split(";")[-1].split("–")[1]) <= 3085, r95)
        self.assertIn("2 bins", out["summary"]["findings"][0])


class RasterExportTests(unittest.TestCase):
    """Raster colours and the QGIS / R export (GeoTIFF in another CRS, .qml, colour table, styled PNG, R script)."""

    def test_style_and_export_in_utm_k(self):
        import base64, io
        import wb_gis as G
        from PIL import Image
        yy, xx = np.meshgrid(np.linspace(1, 0, 60), np.linspace(0, 1, 80), indexing="ij")
        G.add_raster("ex", 100 + 500 * xx, 35.0, 128.0, 35.3, 128.4, "test dem", "m", "dem", "", "terrain")
        lay = G.op_render({"key": "ex", "cmap": ["#000000", "#ffffff"], "vmin": 0, "vmax": 1000}, "en")["layer"]
        self.assertEqual(lay["legend"]["stops"][0], "#000000")
        self.assertEqual((lay["legend"]["vmin"], lay["legend"]["vmax"]), (0.0, 1000.0))
        with self.assertRaises(ValueError):
            G.op_render({"key": "ex", "cmap": "no-such-map"}, "en")
        G.RASTERS["ex"]["cmap"] = ["#000000", "#ffffff"]
        try:
            import pyproj  # noqa: F401
            epsg = 5179
        except ImportError:
            epsg = 4326
        res = G.op_export({"key": "ex", "epsg": epsg}, "en")
        f = res["files"]
        base = res["base"]
        self.assertTrue({f"{base}.tif", f"{base}.qml", f"{base}_colormap.txt", f"{base}.R", f"{base}_styled.png", f"{base}_styled.pgw", f"{base}_styled.png.aux.xml"} <= set(f))
        im = Image.open(io.BytesIO(base64.b64decode(f[f"{base}.tif"]["b64"])))
        self.assertIn(epsg, im.tag_v2[34735])                          # the GeoKey carries the EPSG code
        z = np.array(im, float)
        self.assertAlmostEqual(float(np.max(z[z > -9999])), 600, delta=15)
        self.assertIn('value="1000"', f[f"{base}.qml"]["text"])
        self.assertIn("#ffffff", f[f"{base}.qml"]["text"])
        self.assertIn("range = c(0, 1000)", f[f"{base}.R"]["text"])
        if epsg == 5179:
            sx, sy = im.tag_v2[33550][:2]
            self.assertGreater(sx, 100)                                 # metres, not degrees
            self.assertAlmostEqual(sx, sy)


class RecipeTests(unittest.TestCase):
    """Cookbook recipes R1–R9 (wb_recipes) and the SDM additions, on a synthetic landscape with a known answer."""

    @classmethod
    def setUpClass(cls):
        import wb_gis as G
        cls.G = G
        yy, xx = np.meshgrid(np.linspace(1, 0, 80), np.linspace(0, 1, 100), indexing="ij")
        cls.box = (35.0, 128.2, 35.5, 128.9)
        G.add_raster("t_dem", 20 + 600 * np.exp(-((xx - .3) ** 2 + (yy - .6) ** 2) / .03), *cls.box, "DEM", "m", "dem")
        G.add_raster("t_geo", (xx > 0.55).astype(float), *cls.box, "geology", "", "categorical")
        rng = np.random.default_rng(3)
        cls.truth = staticmethod(lambda la, lo: 0.709 + 0.002 * ((lo - 128.2) / 0.7 > 0.55))
        cls.pts = [{"lat": la, "lon": lo, "id": str(i), "vals": {"Sr": cls.truth(la, lo) + rng.normal(0, 2e-4)}}
                   for i, (la, lo) in enumerate(zip(35 + .5 * rng.random(80), 128.2 + .7 * rng.random(80)))]

    def test_fdr_matches_bh(self):
        import wb_recipes as R
        p = np.array([0.01, 0.04, 0.03, 0.2])
        np.testing.assert_allclose(R.fdr(p), [0.04, 0.16 / 3, 0.16 / 3, 0.2])   # = R p.adjust(p, "BH")

    def test_lisa_isoscape_assign(self):
        import wb_recipes as R
        r1 = R.run("lisa", {"points": self.pts, "field": "Sr", "perms": 99}, "en")
        self.assertIn("lisa_global", r1["tables"])
        r2 = R.run("isoscape_cov", {"points": self.pts, "field": "Sr", "method": "rk", "cov_keys": ["t_geo"], "grid": "t_dem", "block_km": 15}, "en")
        rmse = {row[0]: row[2] for row in r2["tables"]["iso_cv"]["rows"]}
        self.assertLess(rmse["regression kriging"], rmse["IDW"])          # the geology covariate carries the signal
        mk = r2["layers"][0]["key"]
        west = {"lat": 35.25, "lon": 128.3, "id": "w", "vals": {"Sr": self.truth(35.25, 128.3)}}
        r4 = R.run("assign", {"pairs": [{"mean": mk, "field": "Sr", "sd_ind": 3e-4}], "points": [west], "top": 0.6}, "en")   # west zone ≈ 55 % of the area
        self.assertEqual(r4["tables"]["assign"]["rows"][0][3], "yes")

    def test_cosfit_recovers_parameters(self):
        import wb_recipes as R
        x = np.linspace(40, 2, 14)
        rows = [{"id": "A", "x": v, "v": -6 + 1.5 * np.cos(2 * np.pi * (v - 10) / 30)} for v in x]
        row = R.run("cosfit", {"rows": rows}, "en")["tables"]["t12"]["rows"][0]
        self.assertAlmostEqual(row[4], 1.5, places=2)
        self.assertAlmostEqual(row[5], 30, places=1)
        self.assertEqual(row[10], "Y")

    def test_calc_refuses_dunder(self):
        import wb_recipes as R
        with self.assertRaises(ValueError):
            R.run("calc", {"keys": ["t_dem"], "expr": "().__class__"}, "en")
        out = R.run("calc", {"keys": ["t_dem"], "expr": "r1 > 100"}, "en")
        self.assertEqual(out["tables"]["calc"]["rows"][0][3], 1.0)

    def test_code_runner(self):
        import wb_recipes as R
        res = R.run_code({"code": "print(T['t'].shape)\nshow(T['t'], 'x')\n1/0", "tables": {"t": {"cols": ["a"], "rows": [[1], [2]]}}}, "en")
        self.assertIn("(2, 1)", res["stdout"])
        self.assertIn("ZeroDivisionError", res["stdout"])
        self.assertFalse(res["ok"])
        self.assertEqual(len(res["tables"]), 1)

    def test_sdm_helpers(self):
        import wb_sdm as S
        self.assertEqual([S.auto_features(n) for n in (5, 12, 50, 100)], ["l", "lq", "lqh", "lqph"])
        ref = np.linspace(0, 10, 101)[:, None]
        m = S.mess(ref, np.array([[5.0], [12.0]]))
        self.assertGreater(m[0], 0)
        self.assertLess(m[1], 0)                                          # outside the training range
        rng = np.random.default_rng(0)
        allp = rng.random(5000)
        self.assertGreater(S.boyce(rng.beta(5, 1, 200), allp), 0.8)       # presences concentrated at high values


class NicheTests(unittest.TestCase):
    def test_sea_b_and_layman(self):
        rng = np.random.default_rng(4)
        x, y = rng.normal(-20, 0.5, 40), rng.normal(9, 0.8, 40)
        b = wb_stats.sea_b(x, y)
        seac = wb_stats.standard_ellipse(x, y)["seac"]
        self.assertLess(abs(np.median(b) - seac) / seac, 0.15)          # posterior centred near SEAc
        nr, cr, ta, cd, nnd, sd = wb_stats.layman(np.array([0, 2, 0, 2.0]), np.array([0, 0, 3, 3.0]))
        self.assertEqual((nr, cr, ta), (3.0, 2.0, 6.0))
        self.assertAlmostEqual(cd, math.hypot(1, 1.5))
        self.assertAlmostEqual(nnd, 2.0)


class FormTests(unittest.TestCase):
    """Data forms S00/T01–T13: the synthetic set passes; broken copies are caught; conversion to the tabs and ChronoScape."""

    @classmethod
    def setUpClass(cls):
        import wb_forms
        cls.F = wb_forms
        cls.tables = wb_forms.read_paths([os.path.join(ROOT, "workbench", "examples", "forms_SYNTHETIC.zip")])

    def forms(self, edit=None):
        import copy
        t = copy.deepcopy(self.tables)
        if edit:
            edit(t)
        return self.F.load(t)

    def problems(self, edit):
        p = self.F.validate(self.forms(edit), "en")
        return p[p["level"].isin(["error", "warning"])]

    @staticmethod
    def set_cell(t, form, field, row, value):
        name = next(n for n in t if n.startswith(form))
        j = t[name][0].index(field)
        t[name][row][j] = value

    def test_synthetic_forms_pass(self):
        f = self.forms()
        self.assertEqual(sorted(f), ["S00"] + [f"T{i:02d}" for i in range(1, 14)])
        p = self.F.validate(f, "en")
        self.assertEqual(int((p["level"] == "error").sum()), 0, p[p["level"] == "error"].to_string())
        self.assertEqual(int((p["level"] == "warning").sum()), 0)

    def test_broken_forms_are_caught(self):
        cases = [
            (lambda t: self.set_cell(t, "T01", "period", 1, "가야"), "T01", "period", "code list"),
            (lambda t: self.set_cell(t, "T02", "site_code", 1, "ZZZ"), "T02", "site_code", "not found in T01"),
            (lambda t: self.set_cell(t, "T05", "Sr8786", 1, "NA"), "T05", "Sr8786", "blank"),
            (lambda t: self.set_cell(t, "T03", "d18O_VSMOW", 1, "99"), "T03", "d18O_VSMOW", "recomputed"),
            (lambda t: self.set_cell(t, "T13", "weight_A", 1, "0.9"), "T13", "weight_A", "sum to 1"),
            (lambda t: self.set_cell(t, "T09", "occ_id", 2, "OCC-0001"), "T09", "occ_id", "duplicate"),
            (lambda t: self.set_cell(t, "T05", "lat", 1, "40.2"), "T05", "lat", "out of range"),
            (lambda t: self.set_cell(t, "S00", "download_date", 1, "20/12/2026"), "S00", "download_date", "YYYY-MM-DD"),
            (lambda t: self.set_cell(t, "T04", "C_pct", 1, "60"), "T04", "CN_atomic", "C:N"),
            (lambda t: (self.set_cell(t, "T07", "include", 2, "Y")), "T07", "conv_eq", "undecided"),
        ]
        for edit, form, field, text in cases:
            p = self.problems(edit)
            hit = p[(p["form"] == form) & (p["field"].str.contains(field.split("+")[0])) & (p["message"].str.contains(text))]
            self.assertTrue(len(hit), f"{form}.{field}: expected '{text}'\n{p.to_string()}")

    def test_missing_required_column_and_header_identification(self):
        def drop(t):
            name = next(n for n in t if n.startswith("T01"))
            j = t[name][0].index("lat")
            t[name] = [r[:j] + r[j + 1:] for r in t[name]]
        p = self.problems(drop)
        self.assertTrue(((p["form"] == "T01") & (p["field"] == "lat") & p["message"].str.contains("required column")).any())
        t = {"my_sites.csv": next(v for k, v in self.tables.items() if k.startswith("T01"))}   # no form code in the name
        self.assertEqual(list(self.F.load(t)), ["T01"])

    def test_template_rows_and_field_dictionary(self):
        """The form workbook's example row, formula-only rows and the T13 sum row are not data; its field dictionary is compared."""
        import copy
        t = copy.deepcopy(self.tables)
        t9 = next(n for n in t if n.startswith("T09"))
        h = t[t9][0]
        example = list(t[t9][1]); example[h.index("occ_id")] = "GBIF-EXAMPLE"; example[h.index("drop_reason")] = "예시 행: 가상 값"
        t[t9].insert(1, example)                                                     # marked example row
        t[t9].append([""] * (len(h) - 1) + ["확인"])                                 # a template row: only the formula column has a value
        t13 = next(n for n in t if n.startswith("T13"))
        t[t13].append(["가중치 합(각 안이 1이어야 함)", "", "", "", "", 1, 1, 1, ""])  # the check row under the weights
        t["forms:필드사전"] = [["양식", "시트", "필드", "형식", "단위", "필수", "규칙", "설명"], ["T05", "기준시료", "Sr87_86", "실수", "", "권장", "", ""]]
        f = self.F.load(t)
        self.assertEqual(len(f["T09"]), 40)
        self.assertEqual(len(f["T13"]), 3)
        p = self.F.validate(f, "en", t)
        self.assertFalse((p["level"] == "error").any(), p[p["level"] == "error"].to_string())
        self.assertTrue(((p["form"] == "T09") & (p["level"] == "info") & p["message"].str.contains("example")).any())
        self.assertTrue(((p["form"] == "T05") & (p["field"] == "Sr87_86")).any())          # dictionary drift is reported

    def test_conversion(self):
        f = self.forms()
        cs, notes = self.F.to_chronoscape(f, True)
        self.assertEqual(len(cs["개체"]), 12)
        self.assertIn("87Sr/86Sr", cs["개체"].columns)
        self.assertNotIn("d18O", cs["개체"].columns)                        # T07 d18O rows are undecided (include = N)
        self.assertEqual(len(cs["기준_Sr"]), 50)                             # validation rows stay out of the isoscape
        seq = cs["법랑질_순차"]
        first = seq[seq["ID"] == "SYA-E-001"].sort_values("위치(mm)")
        self.assertTrue((np.diff(first["dist_ERJ_mm"].values) < 0).all())    # formation order runs from the occlusal end
        self.assertAlmostEqual(first["d18O_탄산염VSMOW"].iloc[0], round(1.03092 * first["d18O_VPDB"].iloc[0] + 30.92, 2))
        st = dict((r[0], r[1]) for r in cs["설정"].values.tolist() if r[0] in ("내보내기좌표계", "가상자료"))
        self.assertEqual(st, {"내보내기좌표계": "EPSG:5179", "가상자료": "예"})
        wb = self.F.to_workbench(f)
        self.assertEqual(len(wb["iso"]["rows"]), 70)
        self.assertEqual(dict((r[0], r[1]) for r in wb["sdm"]["설정"][1:])["특성"], "lqh")
        self.assertEqual([self.F.sdm_features(n) for n in (5, 12, 40, 120)], ["l", "lq", "lqh", "lqph"])
        res = self.F.run({"tables": self.tables, "lang": "en"}, "en")
        import json
        json.dumps(res)                                                       # the worker sends it as JSON


class CitationTests(unittest.TestCase):
    def test_every_key_resolves_and_reference_file_is_current(self):
        import wb_cite
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import make_references
        for keys in list(wb_cite.GIS_KEYS.values()) + [[k for k, _, _ in wb_cite.MIXSIAR], wb_cite.CORE]:
            for k in keys:
                self.assertIn(k, wb_cite.REFS)
        cat = wb_cite.catalogue("en")
        self.assertEqual(sum(len(g["refs"]) for g in cat["groups"]), len(set(r for g in cat["groups"] for r in g["refs"])))
        self.assertEqual(open(os.path.join(ROOT, "workbench", "docs", "references.md"), encoding="utf8").read(), make_references.render())

    def test_results_carry_the_required_citations(self):
        import wb_cite
        c = wb_cite.for_gis("sdm", {"model": "maxent", "cv": "block", "threshold": "maxsss", "project_groups": ["MH"], "keys": []}, {}, "en")
        text = " ".join(c["refs"])
        for must in ("Phillips SJ, Anderson RP, Schapire RE (2006)", "Phillips SJ, Dudík M (2008)", "Opening the black box", "Fithian", "Roberts", "Liu C"):
            self.assertIn(must, text)
        self.assertIn("maxent.jar", c["notices"][0])
        self.assertNotIn("Phillips SJ, Anderson RP, Schapire RE (2006)", " ".join(wb_cite.for_gis("sdm", {"model": "rf", "keys": []}, {}, "en")["refs"]))
        spd = wb_cite.for_gis("spd", {}, {}, "ko")
        self.assertIn("IntCal20", " ".join(spd["refs"]))
        out = wb_cite.attach("gis", {"op": "pattern", "lang": "en"}, {"tables": {"x": 1}})
        self.assertIn("Clark PJ", " ".join(out["citations"]["refs"]))
        self.assertIn("Archaeo-Science Workbench", out["citations"]["software"])

    def test_mixsiar_references_follow_the_model_options(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from dietmix import report
        from types import SimpleNamespace as NS
        base = report.mixsiar_references([NS(ok=True, spec=NS(error="process", factors=[], continuous=None))])
        self.assertTrue(any("zenodo.1209993" in r for r in base))
        self.assertTrue(any("Moore JW" in r for r in base))
        self.assertFalse(any("Semmens BX, Ward EJ, Moore JW, Darimont" in r for r in base))
        self.assertFalse(any("e9672" in r for r in base))
        full = report.mixsiar_references([NS(ok=True, spec=NS(error="resid*process", factors=[NS(random=True)], continuous=NS(name="age")))])
        for must in ("e9672", "e6187", "Francis TB"):
            self.assertTrue(any(must in r for r in full), must)


if __name__ == "__main__":
    unittest.main()


class IsoriXTests(unittest.TestCase):
    """IsoriX tab: regression pivot, the full synthetic workflow and p-value behaviour."""

    def test_desk_inverse_pivot_matches_forward_fit(self):
        import wb_isorix as X
        rng = np.random.default_rng(3)
        x = rng.normal(-7, 1.5, 40)                      # source (water)
        y = 21.9 + 0.65 * x + rng.normal(0, 0.4, 40)     # sample (phosphate)
        A = np.c_[np.ones(40), y]
        (c, d), *_ = np.linalg.lstsq(A, x, rcond=None)   # published inverse fit: source ~ sample
        s2 = float(np.sum((x - c - d * y) ** 2) / 38)
        se = np.sqrt(np.diag(s2 * np.linalg.inv(A.T @ A)))
        a, b, cov, phi = X.invert_desk(c, d, se[0], se[1], s2, 40, np.sign(y.mean()))
        B = np.c_[np.ones(40), x]
        (a0, b0), *_ = np.linalg.lstsq(B, y, rcond=None)
        s0 = float(np.sum((y - a0 - b0 * x) ** 2) / 38)
        self.assertAlmostEqual(a, a0, 8)
        self.assertAlmostEqual(b, b0, 8)
        self.assertAlmostEqual(phi, s0, 8)
        np.testing.assert_allclose(cov, s0 * np.linalg.inv(B.T @ B), rtol=1e-6)

    def test_synthetic_workflow(self):
        import wb_gis as G
        import wb_isorix as X
        la, lo = np.linspace(38.6, 34.2, 90), np.linspace(125.9, 129.6, 80)
        LA, LO = np.meshgrid(la, lo, indexing="ij")
        G.add_raster("isx_test_dem", np.clip(300 + 400 * np.sin(LA * 2) * np.cos(LO * 1.5), 0, None), 34.2, 125.9, 38.6, 129.6, "DEM", "m", "dem")
        ex = X.op_example({}, "ko")
        fit = X.op_fit({"sources": ex["sources"], "dem": "isx_test_dem", "fix": ["elev", "lat_abs"], "max_side": 80}, "ko")
        self.assertEqual(fit["data"]["n"], 36)
        self.assertIn("isx_aic", fit["tables"])
        maps = X.STATE["fit"]["maps"]
        self.assertTrue(np.allclose(maps["mean_respVar"], maps["mean_predVar"] + maps["mean_residVar"], equal_nan=True))
        self.assertGreater(np.nanmax(maps["mean_predVar"]), np.nanmin(maps["mean_predVar"]))
        cal = X.op_calib({"method": "wild", "calib": ex["calib"]}, "ko")
        C = X.STATE["calib"]
        self.assertLess(abs(C["b"] - 0.649), 0.25)      # synthetic truth: sample = 21.9 + 0.649 · water
        self.assertIn("isx_calib", cal["tables"])
        res = X.op_find({"assign": ex["assign"]}, "ko")
        rows = res["tables"]["isx_find"]["rows"]
        self.assertEqual(len(rows), 10)
        inside = sum(r[7] == "예" for r in rows[:6])    # the first six were made at the find site
        self.assertGreaterEqual(inside, 5)
        self.assertEqual(len(res["tables"]["isx_group"]["rows"]), 2)
        # a value far outside the isoscape is excluded nearly everywhere
        far = X.op_find({"assign": {"cols": ["시료", "시료값"], "rows": [["far", 40.0]]}}, "ko")
        self.assertLess(far["tables"]["isx_find"]["rows"][0][6], 0.01)
