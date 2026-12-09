"""Environmental covariates for SDM / MaxEnt on one analysis grid.

All covariates are built on, or resampled to, the analysis grid (a regular lat/lon grid derived from the DEM),
so that every cell has the same set of variables:
  terrain: elevation, slope, northness (cos aspect), eastness (sin aspect), TPI, TRI, topographic wetness index;
  water: streams from the DEM (priority-flood depression filling, Barnes et al. 2014; D8 flow directions,
         O'Callaghan & Mark 1984; contributing area threshold) and distance to streams; distance to the sea;
         distance to rivers and water bodies from OpenStreetMap or from uploaded lines and polygons;
  sheets: point measurements (e.g. bioavailable Sr, soil or water isotopes, palaeoclimate reconstructions)
          interpolated by inverse distance weighting or ordinary kriging, categorical points (e.g. geology)
          by nearest neighbour; one layer per period when a period column is given;
  vectors: polygons (e.g. a geological map) rasterised to categories, lines and points to distances;
  files: any raster (WorldClim, CHELSA, PaleoClim, NGII ...) resampled to the grid.
Rasters can be written as GeoTIFF (EPSG:4326) for QGIS / ArcGIS.
"""

from __future__ import annotations

import base64
import heapq
import io
import math
from typing import Dict, List

import numpy as np
import pandas as pd
from scipy import ndimage

from wb_common import table, tr
import wb_gis as G

GRID: Dict[str, object] = {"key": None}
PAL = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac"]


# ----------------------------------------------------------------------------- grid
def make_grid(dem_key, south, west, north, east, res_m, lang="ko", key="grid_dem"):
    """Analysis grid: the DEM resampled (block mean / bilinear) to `res_m` over the extent."""
    r = G.RASTERS[dem_key]
    lat0 = (south + north) / 2
    dlat = res_m / 110574.0
    dlon = res_m / (111320.0 * math.cos(math.radians(lat0)))
    nr, nc = max(4, int(round((north - south) / dlat))), max(4, int(round((east - west) / dlon)))
    while nr * nc > 400_000:  # keep hydrology and models fast in the browser
        res_m *= 1.25
        dlat, dlon = res_m / 110574.0, res_m / (111320.0 * math.cos(math.radians(lat0)))
        nr, nc = max(4, int(round((north - south) / dlat))), max(4, int(round((east - west) / dlon)))
    north2, east2 = south + nr * dlat, west + nc * dlon
    lat = north2 - (np.arange(nr) + 0.5) * dlat
    lon = west + (np.arange(nc) + 0.5) * dlon
    # block mean when the DEM is finer than the grid, bilinear otherwise
    _, _, sdlat, _ = G.grid_info(r)
    k = max(1, int(round(dlat / sdlat)))
    src = r
    if k > 1:
        z = r["z"].astype(float)
        fin = np.isfinite(z)
        num = ndimage.uniform_filter(np.where(fin, z, 0.0), size=k, mode="nearest")
        den = ndimage.uniform_filter(fin.astype(float), size=k, mode="nearest")
        src = dict(r, z=np.where(den > 0.5, num / np.maximum(den, 1e-9), np.nan))
    LAT, LON = np.meshgrid(lat, lon, indexing="ij")
    z = G.sample(src, LAT.ravel(), LON.ravel()).reshape(nr, nc)
    G.add_raster(key, z, south, west, north2, east2, tr(lang, "고도", "Elevation"), "m", "dem", "", "terrain")
    GRID["key"] = key
    return key, res_m


def grid():
    k = GRID.get("key")
    if not k or k not in G.RASTERS:
        raise ValueError("Make the analysis grid first.")
    return G.RASTERS[k]


def like(z, name, unit, kind, group="", cmap="viridis", vmin=None, vmax=None, key=None, cats=None, source=""):
    g = grid()
    key = key or f"cov_{name}_{group}".replace(" ", "_")
    G.add_raster(key, z, g["south"], g["west"], g["north"], g["east"], name, unit, kind, group, cmap, vmin, vmax)
    G.RASTERS[key]["covariate"] = True
    G.RASTERS[key]["source"] = source
    if cats is not None:
        G.RASTERS[key]["cats"] = cats
    return key


def grid_lonlat():
    g = grid()
    lat, lon = G.centers(g)
    return np.meshgrid(lat, lon, indexing="ij")


def local_xy(LAT, LON, lat0, lon0):
    return G.local_km(LAT, LON, lat0, lon0)


# ----------------------------------------------------------------------------- hydrology
NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def fill_depressions(z):
    """Priority-flood with a small epsilon so that every land cell drains (Barnes et al. 2014)."""
    nr, nc = z.shape
    nan = ~np.isfinite(z)
    filled = np.where(nan, np.nan, z).astype(float)
    closed = nan.copy()
    heap = []
    edge = np.zeros_like(nan)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    seeds = (edge | (ndimage.binary_dilation(nan, structure=np.ones((3, 3))) & ~nan)) & ~nan
    for i, j in np.argwhere(seeds):
        heapq.heappush(heap, (filled[i, j], int(i), int(j)))
        closed[i, j] = True
    eps = 1e-4
    while heap:
        e, i, j = heapq.heappop(heap)
        for di, dj in NB:
            a, b = i + di, j + dj
            if 0 <= a < nr and 0 <= b < nc and not closed[a, b]:
                closed[a, b] = True
                if filled[a, b] <= e:
                    filled[a, b] = e + eps
                heapq.heappush(heap, (filled[a, b], a, b))
    return filled


def d8_accumulation(z, dx, dy):
    """D8 flow directions and contributing cells on a filled DEM."""
    nr, nc = z.shape
    best = np.zeros((nr, nc))
    dirn = np.full((nr, nc), -1, int)
    zp = np.pad(z, 1, constant_values=np.nan)
    for k, (di, dj) in enumerate(NB):
        nb = zp[1 + di:1 + di + nr, 1 + dj:1 + dj + nc]
        dist = np.sqrt((dj * dx) ** 2 + (di * dy) ** 2) * np.ones((1, nc))
        drop = (z - nb) / dist
        drop = np.where(np.isfinite(drop), drop, -np.inf)
        m = drop > best
        best = np.where(m, drop, best)
        dirn = np.where(m, k, dirn)
    acc = np.where(np.isfinite(z), 1.0, 0.0)
    order = np.argsort(np.where(np.isfinite(z), z, -np.inf), axis=None)[::-1]
    di_ = np.array([d[0] for d in NB])
    dj_ = np.array([d[1] for d in NB])
    flat_dir = dirn.ravel()
    accf = acc.ravel()
    for c in order:
        k = flat_dir[c]
        if k < 0:
            continue
        i, j = divmod(int(c), nc)
        a, b = i + di_[k], j + dj_[k]
        if 0 <= a < nr and 0 <= b < nc:
            accf[a * nc + b] += accf[c]
    return accf.reshape(nr, nc), dirn


def distance_km(mask, dx_km, dy_km):
    """Distance (km) from every cell to the nearest True cell of `mask`."""
    if not mask.any():
        return np.full(mask.shape, np.nan)
    return ndimage.distance_transform_edt(~mask, sampling=(dy_km, dx_km))


# ----------------------------------------------------------------------------- operations
def op_grid(payload, lang):
    dem = payload["dem"]
    s, w, n, e = payload["bounds"]
    key, res = make_grid(dem, s, w, n, e, float(payload.get("res_m", 200)), lang)
    info = G.raster_info(key)
    return {"info": info, "res_m": res, "layer": G.layer_out(key, cmap="terrain")}


def op_terrain_covs(payload, lang):
    g = grid()
    want = set(payload.get("vars") or ["elev", "slope", "north", "east", "tpi", "stream"])
    out, rows = [], []
    if "elev" in want:
        G.RASTERS[GRID["key"]]["covariate"] = True
        G.RASTERS[GRID["key"]]["source"] = "DEM"
        out.append(GRID["key"])
    s, a = G.slope_aspect(g)
    if "slope" in want:
        out.append(like(s, tr(lang, "경사", "Slope"), "°", "slope", cmap="YlOrRd", source="DEM"))
    if "north" in want:
        out.append(like(np.cos(np.radians(a)), tr(lang, "북향성 cos(향)", "Northness cos(aspect)"), "", "value", cmap="RdBu", vmin=-1, vmax=1, source="DEM"))
    if "east" in want:
        out.append(like(np.sin(np.radians(a)), tr(lang, "동향성 sin(향)", "Eastness sin(aspect)"), "", "value", cmap="RdBu", vmin=-1, vmax=1, source="DEM"))
    if "tpi" in want:
        t = G.tpi(g, float(payload.get("tpi_radius", 500)))
        lim = float(np.nanpercentile(np.abs(t), 98)) or 1
        out.append(like(t, "TPI", "m", "tpi", cmap="RdBu_r", vmin=-lim, vmax=lim, source="DEM"))
    if "tri" in want:
        out.append(like(G.tri(g), "TRI", "m", "tri", cmap="magma", source="DEM"))
    dx, dy = G.cell_size_m(g)
    dx_km, dy_km = float(np.nanmean(dx)) / 1000, dy / 1000
    notes = []
    if want & {"stream", "twi"}:
        z = g["z"].astype(float)
        filled = fill_depressions(z)
        acc, _ = d8_accumulation(filled, dx, dy)
        area_km2 = acc * (dx * dy) / 1e6
        thr = float(payload.get("stream_km2", 1.0))
        streams = (area_km2 >= thr) & np.isfinite(z)
        if "stream" in want:
            d = distance_km(streams, dx_km, dy_km)
            d[~np.isfinite(z)] = np.nan
            out.append(like(d, tr(lang, "하천까지 거리 (DEM 유로)", "Distance to streams (DEM)"), "km", "value", cmap="Blues_r", source=f"DEM D8, {thr} km²"))
            # stream lines as a raster layer for display
            sk = like(np.where(streams, 1.0, np.nan), tr(lang, f"DEM 유로 (집수 ≥ {thr} km²)", f"DEM streams (area ≥ {thr} km²)"), "", "streams", cmap="Blues", vmin=0, vmax=1, key="dem_streams")
            G.RASTERS[sk]["covariate"] = False
            notes.append(tr(lang, f"하천: 집수면적 {thr} km² 이상인 셀 {int(streams.sum())}개", f"streams: {int(streams.sum())} cells with contributing area ≥ {thr} km²"))
        if "twi" in want:
            a_spec = acc * dx * dy / dx  # contributing area per unit contour width (m)
            twi = np.log(a_spec / np.tan(np.maximum(np.radians(s), 0.001)))
            twi[~np.isfinite(z)] = np.nan
            out.append(like(twi, tr(lang, "지형습윤지수 TWI", "Topographic wetness index"), "", "value", cmap="GnBu", source="DEM D8"))
    if "coast" in want:
        sea = ~np.isfinite(g["z"])
        if sea.any():
            d = distance_km(sea, dx_km, dy_km)
            d[sea] = np.nan
            out.append(like(d, tr(lang, "바다까지 거리", "Distance to the sea"), "km", "value", cmap="Blues_r", source="DEM sea mask"))
        else:
            notes.append(tr(lang, "격자 안에 바다가 없어 해안 거리는 만들지 않았습니다.", "No sea in the grid: no distance to the coast."))
    layers = [G.layer_out(k) for k in out]
    if "dem_streams" in G.RASTERS and want & {"stream"}:
        layers.append(G.layer_out("dem_streams"))
    return {"layers": layers, "keys": out, "notes": notes, "stack": stack_table(lang)}


def op_points(payload, lang):
    """Sheet points -> covariate rasters (numeric: IDW or kriging; categorical: nearest neighbour)."""
    pts = payload.get("points") or []
    name = payload.get("name") or "var"
    method = payload.get("method", "idw")
    group = payload.get("group", "") or ""
    LAT, LON = grid_lonlat()
    g = grid()
    lat = np.array([p["lat"] for p in pts], float)
    lon = np.array([p["lon"] for p in pts], float)
    vals = [p.get("v") for p in pts]
    lat0, lon0 = float(np.nanmean(LAT)), float(np.nanmean(LON))
    gx, gy = local_xy(LAT.ravel(), LON.ravel(), lat0, lon0)
    px, py = local_xy(lat, lon, lat0, lon0)
    from scipy.spatial import cKDTree
    note = ""
    if method == "category":
        labs = [str(v).strip() for v in vals]
        ok = [i for i, v in enumerate(labs) if v and v.lower() not in ("nan", "none")]
        cats = sorted(set(labs[i] for i in ok))
        code = np.array([cats.index(labs[i]) for i in ok], float)
        tree = cKDTree(np.column_stack([px[ok], py[ok]]))
        d, idx = tree.query(np.column_stack([gx, gy]))
        z = code[idx].reshape(LAT.shape)
        maxd = payload.get("max_km")
        if maxd:
            z = np.where(d.reshape(LAT.shape) <= float(maxd), z, np.nan)
        z[~np.isfinite(g["z"])] = np.nan
        key = like(z, name, "", "categorical", group, "tab10", 0, max(9, len(cats) - 1), cats=cats, source=tr(lang, "시트 지점 (최근린)", "sheet points (nearest)"))
        note = tr(lang, f"{name}: 범주 {len(cats)}개 ({', '.join(cats[:8])})", f"{name}: {len(cats)} categories ({', '.join(cats[:8])})")
        lay = G.layer_out(key, classes=[[i, PAL[i % len(PAL)]] for i in range(len(cats))])
        lay["legend"]["classes"] = [[c, PAL[i % len(PAL)]] for i, c in enumerate(cats)]
        return {"layers": [lay], "keys": [key], "notes": [note], "stack": stack_table(lang)}
    v = np.array([float(x) if x not in (None, "") else np.nan for x in vals], float)
    ok = np.isfinite(v) & np.isfinite(lat) & np.isfinite(lon)
    px, py, v = px[ok], py[ok], v[ok]
    if len(v) < 3:
        raise ValueError(tr(lang, f"{name}: 값이 있는 지점이 3개 이상 필요합니다.", f"{name}: at least 3 points with values are needed."))
    xy = np.column_stack([px, py])
    G_xy = np.column_stack([gx, gy])
    if method == "kriging" and len(v) >= 8:
        import wb_isoscape as I
        D = I.pairwise(xy)
        maxd = float(D.max())
        h, gm, cnt, _ = I.empirical_variogram(D, v, 10, 0.6 * maxd)
        fits = [f for f in (I.fit_variogram(h, gm, cnt, m, maxd, float(np.var(v, ddof=1))) for m in ("spherical", "exponential")) if f]
        vg = min(fits, key=lambda f: f["wsse"]) if fits else None
        if vg is None:
            method = "idw"
        else:
            pred, _ = I.Kriging(xy, v, vg).predict(G_xy)
            note = tr(lang, f"{name}: 정규 크리깅 ({vg['model']}, 범위 {vg['range']:.0f} km), 지점 {len(v)}개", f"{name}: ordinary kriging ({vg['model']}, range {vg['range']:.0f} km), {len(v)} points")
    if method != "kriging" or not note:
        tree = cKDTree(xy)
        k = min(12, len(v))
        d, idx = tree.query(G_xy, k=k)
        d = np.maximum(d, 1e-6)
        w = 1.0 / d ** float(payload.get("power", 2))
        pred = np.sum(w * v[idx], axis=1) / np.sum(w, axis=1)
        note = tr(lang, f"{name}: IDW (거듭제곱 {payload.get('power', 2)}, 이웃 {k}), 지점 {len(v)}개", f"{name}: IDW (power {payload.get('power', 2)}, {k} neighbours), {len(v)} points")
    z = pred.reshape(LAT.shape)
    z[~np.isfinite(g["z"])] = np.nan
    key = like(z, name, payload.get("unit", ""), "value", group, payload.get("cmap", "viridis"), source=tr(lang, "시트 지점 보간", "sheet points interpolated"))
    return {"layers": [G.layer_out(key)], "keys": [key], "notes": [note], "stack": stack_table(lang)}


def _rings(geom):
    t, c = geom.get("type"), geom.get("coordinates")
    if t == "Polygon":
        return [c]
    if t == "MultiPolygon":
        return c
    return []


def _lines(geom):
    t, c = geom.get("type"), geom.get("coordinates")
    if t == "LineString":
        return [c]
    if t == "MultiLineString":
        return c
    if t == "Polygon":
        return c
    if t == "MultiPolygon":
        return [r for p in c for r in p]
    if t == "Point":
        return [[c]]
    if t == "MultiPoint":
        return [[p] for p in c]
    return []


def densify(coords, step_km, lat0):
    out = []
    for a, b in zip(coords[:-1], coords[1:]):
        dx = (b[0] - a[0]) * 111.32 * math.cos(math.radians(lat0))
        dy = (b[1] - a[1]) * 110.574
        n = max(1, int(math.hypot(dx, dy) / step_km))
        t = np.linspace(0, 1, n, endpoint=False)
        out.append(np.column_stack([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]))
    out.append(np.array([coords[-1]], float))
    return np.vstack(out)


def op_vector(payload, lang):
    """GeoJSON -> categorical raster (polygons with an attribute) or distance raster (any geometry)."""
    from matplotlib.path import Path
    gj = payload["geojson"]
    feats = gj.get("features", []) if gj.get("type") == "FeatureCollection" else [gj]
    mode = payload.get("mode", "category")
    name = payload.get("name") or "vector"
    group = payload.get("group", "") or ""
    LAT, LON = grid_lonlat()
    g = grid()
    if mode == "category":
        field = payload.get("field")
        cats, z = [], np.full(LAT.shape, np.nan)
        pts = np.column_stack([LON.ravel(), LAT.ravel()])
        for f in feats:
            lab = str((f.get("properties") or {}).get(field, "")).strip() or "–"
            for poly in _rings(f.get("geometry") or {}):
                ring = np.asarray(poly[0], float)[:, :2]
                lo, la = ring[:, 0], ring[:, 1]
                box = (LON >= lo.min()) & (LON <= lo.max()) & (LAT >= la.min()) & (LAT <= la.max())
                if not box.any():
                    continue
                inside = Path(ring).contains_points(pts[box.ravel()])
                for hole in poly[1:]:
                    inside &= ~Path(np.asarray(hole, float)[:, :2]).contains_points(pts[box.ravel()])
                if lab not in cats:
                    cats.append(lab)
                zz = z.ravel()
                sel = np.flatnonzero(box.ravel())[inside]
                zz[sel] = cats.index(lab)
                z = zz.reshape(LAT.shape)
        z[~np.isfinite(g["z"])] = np.nan
        if not cats:
            raise ValueError(tr(lang, "격자 안에 다각형이 없습니다.", "No polygons inside the grid."))
        key = like(z, name, "", "categorical", group, "tab10", 0, max(9, len(cats) - 1), cats=cats, source=tr(lang, f"벡터 다각형 ({field})", f"vector polygons ({field})"))
        lay = G.layer_out(key, classes=[[i, PAL[i % len(PAL)]] for i in range(len(cats))])
        lay["legend"]["classes"] = [[c, PAL[i % len(PAL)]] for i, c in enumerate(cats)]
        cover = float(np.isfinite(z).sum() / max(1, np.isfinite(g["z"]).sum()) * 100)
        return {"layers": [lay], "keys": [key], "notes": [tr(lang, f"{name}: 범주 {len(cats)}개, 육지 격자의 {cover:.0f}%를 덮음", f"{name}: {len(cats)} categories covering {cover:.0f}% of land cells")], "stack": stack_table(lang)}
    # distance to features
    lat0 = float(np.nanmean(LAT))
    _, dy = G.cell_size_m(g)
    step = max(0.02, dy / 1000 / 2)
    parts = [densify(np.asarray(l, float)[:, :2], step, lat0) for f in feats for l in _lines(f.get("geometry") or {}) if len(l)]
    if not parts:
        raise ValueError(tr(lang, "선·면·점이 없습니다.", "No features."))
    P = np.vstack(parts)
    from scipy.spatial import cKDTree
    lon0 = float(np.nanmean(LON))
    px, py = local_xy(P[:, 1], P[:, 0], lat0, lon0)
    gx, gy = local_xy(LAT.ravel(), LON.ravel(), lat0, lon0)
    d, _ = cKDTree(np.column_stack([px, py])).query(np.column_stack([gx, gy]))
    z = d.reshape(LAT.shape)
    z[~np.isfinite(g["z"])] = np.nan
    key = like(z, name, "km", "value", group, "Blues_r", source=payload.get("source") or tr(lang, "벡터까지 거리", "distance to vector features"))
    return {"layers": [G.layer_out(key)], "keys": [key], "notes": [tr(lang, f"{name}: 지물 {len(feats)}개까지의 거리", f"{name}: distance to {len(feats)} features")], "stack": stack_table(lang)}


def op_osm_water(payload, lang):
    """Overpass JSON (rivers, streams, canals, lakes, coastline) -> distance rasters."""
    els = (payload.get("overpass") or {}).get("elements", [])
    rivers, waters = [], []
    for e in els:
        tags = e.get("tags") or {}
        geoms = []
        if e.get("type") == "way" and e.get("geometry"):
            geoms.append([[p["lon"], p["lat"]] for p in e["geometry"]])
        if e.get("type") == "relation":
            for m in e.get("members") or []:
                if m.get("geometry"):
                    geoms.append([[p["lon"], p["lat"]] for p in m["geometry"]])
        kind = "river" if tags.get("waterway") in ("river", "stream", "canal", "brook") else "water"
        for gm in geoms:
            if len(gm) >= 2:
                (rivers if kind == "river" else waters).append({"type": "Feature", "properties": tags, "geometry": {"type": "LineString", "coordinates": gm}})
    out, layers, notes = [], [], []
    for feats, nm, src in ((rivers, tr(lang, "하천까지 거리 (OSM)", "Distance to rivers (OSM)"), "OpenStreetMap waterways"),
                           (waters, tr(lang, "수역까지 거리 (OSM: 호수·저수지·해안)", "Distance to water bodies (OSM)"), "OpenStreetMap water / coastline")):
        if feats:
            r = op_vector({"geojson": {"type": "FeatureCollection", "features": feats}, "mode": "distance", "name": nm, "source": src}, lang)
            out += r["keys"]
            layers += r["layers"]
            notes.append(tr(lang, f"{nm}: 선 {len(feats)}개", f"{nm}: {len(feats)} lines"))
    if not out:
        raise ValueError(tr(lang, "OSM에서 하천·수역을 찾지 못했습니다.", "No rivers or water bodies were found in OSM."))
    vec = {"kind": "vector", "name": tr(lang, "OSM 하천·수역", "OSM rivers and water"), "geom": "line", "role": "water", "key": "osm_water",
           "geojson": {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"color": "#2a78d6"}, "geometry": f["geometry"]} for f in rivers + waters]}}
    notes.append(tr(lang, "현재 하천 위치이므로 과거 유로와 다를 수 있습니다.", "These are present-day rivers; past channels may differ."))
    return {"layers": layers + [vec], "keys": out, "notes": notes, "stack": stack_table(lang)}


def op_resample(payload, lang):
    """Existing rasters (uploaded climate, isoscapes ...) -> copies on the analysis grid."""
    LAT, LON = grid_lonlat()
    g = grid()
    keys = []
    for k in payload.get("keys") or []:
        r = G.RASTERS[k]
        z = G.sample(r, LAT.ravel(), LON.ravel(), order=0 if r["kind"] == "categorical" else 1).reshape(LAT.shape)
        z[~np.isfinite(g["z"])] = np.nan
        keys.append(like(z, r["name"], r["unit"], r["kind"] if r["kind"] not in ("dem",) else "value", r["group"], r.get("cmap") or "viridis",
                         key=f"cov_{k}", cats=r.get("cats"), source=tr(lang, "래스터 파일", "raster file")))
    return {"layers": [G.layer_out(k) for k in keys], "keys": keys, "notes": [], "stack": stack_table(lang)}


def op_array(payload, lang, bufs):
    """A raster array (a climate or palaeoclimate file read in the browser) straight onto the analysis grid."""
    LAT, LON = grid_lonlat()
    g = grid()
    tmp = "_sdm_tmp"
    G.op_load(dict(payload, key=tmp, format=payload.get("format", "array"), kind="value", mask_sea=False), lang, bufs or {})
    r = G.RASTERS.pop(tmp)
    name, group, unit = payload.get("name") or "var", payload.get("group", "") or "", payload.get("unit", "")
    scale = float(payload.get("scale", 1) or 1)
    if payload.get("categorical"):
        z = G.sample(r, LAT.ravel(), LON.ravel(), order=0).reshape(LAT.shape)
        vals = np.unique(z[np.isfinite(z)])
        cats = [str(int(v)) if float(v).is_integer() else f"{v:g}" for v in vals]
        z = np.where(np.isfinite(z), np.searchsorted(vals, z), np.nan)
        z[~np.isfinite(g["z"])] = np.nan
        key = like(z, name, "", "categorical", group, "tab10", 0, max(9, len(cats) - 1), cats=cats, source=payload.get("source") or tr(lang, "래스터 파일", "raster file"))
        lay = G.layer_out(key, classes=[[i, PAL[i % len(PAL)]] for i in range(len(cats))])
        lay["legend"]["classes"] = [[c, PAL[i % len(PAL)]] for i, c in enumerate(cats)]
        return {"layers": [lay], "keys": [key], "notes": [], "stack": stack_table(lang)}
    z = G.sample(r, LAT.ravel(), LON.ravel()).reshape(LAT.shape) * scale
    z[~np.isfinite(g["z"])] = np.nan
    cover = float(np.isfinite(z).sum() / max(1, np.isfinite(g["z"]).sum()) * 100)
    if cover < 1:
        raise ValueError(tr(lang, f"{name}: 파일이 분석 범위를 덮지 않습니다.", f"{name}: the file does not cover the analysis extent."))
    key = like(z, name, unit, "value", group, payload.get("cmap", "viridis"), source=payload.get("source") or tr(lang, "래스터 파일", "raster file"))
    notes = [] if cover > 95 else [tr(lang, f"{name}: 육지 격자의 {cover:.0f}%만 덮습니다.", f"{name}: covers only {cover:.0f}% of land cells.")]
    return {"layers": [G.layer_out(key)], "keys": [key], "notes": notes, "stack": stack_table(lang)}


def stack_table(lang):
    rows = []
    for k, r in G.RASTERS.items():
        if not r.get("covariate"):
            continue
        z = r["z"]
        fin = np.isfinite(z)
        rows.append({"key": k, "name": r["name"], "group": r["group"], "kind": r["kind"], "unit": r["unit"], "source": r.get("source", ""),
                     "min": float(np.nanmin(z)) if fin.any() else None, "max": float(np.nanmax(z)) if fin.any() else None,
                     "valid": float(fin.mean() * 100), "cats": r.get("cats")})
    return rows


def op_remove(payload, lang):
    for k in payload.get("keys") or []:
        if k in G.RASTERS and k != GRID.get("key"):
            G.RASTERS.pop(k)
        elif k in G.RASTERS:
            G.RASTERS[k]["covariate"] = False
    return {"stack": stack_table(lang)}


# ----------------------------------------------------------------------------- GeoTIFF
def geotiff_bytes(key, nodata=-9999.0):
    """Float32 GeoTIFF in EPSG:4326 (ModelPixelScale, ModelTiepoint, GeoKeys, GDAL_NODATA)."""
    from PIL import Image, TiffImagePlugin
    r = G.RASTERS[key]
    nr, nc, dlat, dlon = G.grid_info(r)
    z = np.where(np.isfinite(r["z"]), r["z"], nodata).astype(np.float32)
    im = Image.fromarray(z, mode="F")
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[33550] = (float(dlon), float(dlat), 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, float(r["west"]), float(r["north"]), 0.0)
    ifd.tagtype[33922] = 12
    ifd[34735] = (1, 1, 0, 4, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4326, 2054, 0, 1, 9102)
    ifd.tagtype[34735] = 3
    ifd[42113] = str(int(nodata))
    ifd.tagtype[42113] = 2
    buf = io.BytesIO()
    im.save(buf, format="TIFF", tiffinfo=ifd)
    return buf.getvalue()


def op_geotiff(payload, lang):
    out = {}
    for k in payload.get("keys") or []:
        if k in G.RASTERS:
            out[k] = {"name": G.RASTERS[k]["name"], "b64": base64.b64encode(geotiff_bytes(k)).decode("ascii")}
    return {"files": out}


def run(op, payload, lang, bufs=None):
    if op == "sdm_array":
        return op_array(payload, lang, bufs)
    fn = {"sdm_grid": op_grid, "sdm_terrain": op_terrain_covs, "sdm_points": op_points, "sdm_vector": op_vector,
          "sdm_osm": op_osm_water, "sdm_resample": op_resample, "sdm_stack": lambda p, l: {"stack": stack_table(l)},
          "sdm_remove": op_remove, "geotiff": op_geotiff}[op]
    return fn(payload, lang)
