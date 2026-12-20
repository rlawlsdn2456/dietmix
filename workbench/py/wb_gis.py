"""Raster and point-pattern analysis for the GIS tab (runs in Pyodide; no GDAL needed).

Rasters are kept in memory (RASTERS) on a regular latitude/longitude grid (WGS84, rows north to south).
Inputs in other coordinate systems (Web Mercator terrain tiles, Korean TM grids from NGII, UTM ...) are
resampled to that grid when loaded. Display images are resampled to Web Mercator rows so that they sit
exactly on Leaflet maps and in the layout composer.

Methods follow the published descriptions:
  hillshade, slope and aspect: Horn (1981) / Burrough & McDonnell (1998), as in GDAL and QGIS;
  TPI: Weiss (2001); TRI: Riley et al. (1999);
  walking time: Tobler's hiking function (Tobler 1993) on an 8-neighbour graph, Dijkstra shortest paths;
  viewshed: line of sight on the DEM with earth curvature and refraction (k = 0.13);
  point patterns: Clark & Evans (1954), Ripley's K/L (Ripley 1976) with Monte Carlo envelopes,
  Getis–Ord Gi* (Getis & Ord 1992; Ord & Getis 1995), standard deviational ellipse;
  kernel density: Gaussian kernel.
"""

from __future__ import annotations

import base64
import html
import re
import io
import math
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import ndimage, stats

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.path import Path

from wb_common import MUTED, PALETTE, colors_for, fig_out, holm, table, tr

R_EARTH = 6378137.0
RASTERS: Dict[str, dict] = {}
MAX_CELLS = 2_500_000


# ----------------------------------------------------------------------------- grid helpers
def merc_y(lat):
    lat = np.clip(lat, -85.05112878, 85.05112878)
    return R_EARTH * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


def inv_merc_y(y):
    return np.degrees(2 * np.arctan(np.exp(np.asarray(y) / R_EARTH)) - np.pi / 2)


def merc_x(lon):
    return R_EARTH * np.radians(lon)


def inv_merc_x(x):
    return np.degrees(np.asarray(x) / R_EARTH)


def grid_info(r):
    nr, nc = r["z"].shape
    dlat = (r["north"] - r["south"]) / nr
    dlon = (r["east"] - r["west"]) / nc
    return nr, nc, dlat, dlon


def centers(r):
    nr, nc, dlat, dlon = grid_info(r)
    lat = r["north"] - (np.arange(nr) + 0.5) * dlat
    lon = r["west"] + (np.arange(nc) + 0.5) * dlon
    return lat, lon


def sample(r, lat, lon, order=1):
    """Values of raster r at points (bilinear by default); NaN outside the grid."""
    nr, nc, dlat, dlon = grid_info(r)
    rows = (r["north"] - np.asarray(lat, float)) / dlat - 0.5
    cols = (np.asarray(lon, float) - r["west"]) / dlon - 0.5
    out = ndimage.map_coordinates(r["z"], [np.atleast_1d(rows), np.atleast_1d(cols)], order=order, mode="constant", cval=np.nan, prefilter=False)
    inside = (rows >= -0.5) & (rows <= nr - 0.5) & (cols >= -0.5) & (cols <= nc - 0.5)
    if order == 1:  # nearest value at the outer half cell
        near = ndimage.map_coordinates(r["z"], [np.clip(np.round(rows), 0, nr - 1), np.clip(np.round(cols), 0, nc - 1)], order=0, prefilter=False)
        out = np.where(np.isnan(out) & inside, near, out)
    return np.where(inside, out, np.nan)


def cell_size_m(r):
    """Cell sizes in metres: dx per row (shape nr×1) and dy (scalar)."""
    lat, _ = centers(r)
    _, _, dlat, dlon = grid_info(r)
    dx = np.radians(dlon) * R_EARTH * np.cos(np.radians(lat))[:, None]
    dy = np.radians(dlat) * R_EARTH
    return dx, dy


def cell_area_km2(r):
    dx, dy = cell_size_m(r)
    return (dx * dy / 1e6) * np.ones((1, r["z"].shape[1]))


def local_km(lat, lon, lat0, lon0):
    x = np.radians(np.asarray(lon) - lon0) * 6371.0 * math.cos(math.radians(lat0))
    y = np.radians(np.asarray(lat) - lat0) * 6371.0
    return x, y


def add_raster(key, z, south, west, north, east, name, unit="", kind="value", group="", cmap="viridis", vmin=None, vmax=None):
    z = np.asarray(z, dtype=np.float32)
    RASTERS[key] = {"z": z, "south": float(south), "west": float(west), "north": float(north), "east": float(east),
                    "name": name, "unit": unit, "kind": kind, "group": group, "cmap": cmap, "vmin": vmin, "vmax": vmax}
    return RASTERS[key]


def raster_info(key):
    r = RASTERS[key]
    z = r["z"]
    fin = np.isfinite(z)
    nr, nc, dlat, dlon = grid_info(r)
    return {"key": key, "name": r["name"], "unit": r["unit"], "kind": r["kind"], "group": r["group"], "nrows": nr, "ncols": nc,
            "bounds": [[r["south"], r["west"]], [r["north"], r["east"]]], "cell_deg": [dlat, dlon],
            "cell_m": float(np.radians(dlat) * R_EARTH), "min": float(np.nanmin(z)) if fin.any() else None,
            "max": float(np.nanmax(z)) if fin.any() else None, "valid": int(fin.sum())}


# ----------------------------------------------------------------------------- loading and reprojection
def _transformer(epsg):
    if epsg in (3857, 900913):
        return lambda x, y: (inv_merc_x(x), inv_merc_y(y)), lambda lon, lat: (merc_x(lon), merc_y(lat))
    import pyproj
    fwd = pyproj.Transformer.from_crs(int(epsg), 4326, always_xy=True)
    inv = pyproj.Transformer.from_crs(4326, int(epsg), always_xy=True)
    return (lambda x, y: fwd.transform(x, y)), (lambda lon, lat: inv.transform(lon, lat))


def load_grid(z, epsg, x_left, y_top, dx, dy, nodata=None, name="DEM", unit="m", kind="dem", group="", key=None, mask_sea=False):
    """Load a grid (rows from the top) in any EPSG; resample to a regular lat/lon grid."""
    z = np.asarray(z, dtype=np.float32).copy()
    if nodata is not None and np.isfinite(nodata):
        z[z == np.float32(nodata)] = np.nan
    z[np.abs(z) > 1e20] = np.nan
    nr, nc = z.shape
    epsg = int(epsg or 4326)
    if epsg == 4326:
        out, s, w, n, e = z, y_top - nr * dy, x_left, y_top, x_left + nc * dx
    else:
        to_ll, from_ll = _transformer(epsg)
        # outline of the source grid in lon/lat
        t = np.linspace(0, 1, 41)
        xs = np.concatenate([x_left + t * nc * dx, np.full(41, x_left + nc * dx), x_left + t * nc * dx, np.full(41, x_left)])
        ys = np.concatenate([np.full(41, y_top), y_top - t * nr * dy, np.full(41, y_top - nr * dy), y_top - t * nr * dy])
        lo, la = to_ll(xs, ys)
        lo, la = np.asarray(lo), np.asarray(la)
        w, e, s, n = float(lo.min()), float(lo.max()), float(la.min()), float(la.max())
        # target resolution close to the source cell size
        lat0 = (s + n) / 2
        res_lat = dy / 110574.0 if epsg != 3857 else dy * math.cos(math.radians(lat0)) / 110574.0
        res_lon = res_lat / max(math.cos(math.radians(lat0)), 0.2)
        ncols, nrows = max(2, int(round((e - w) / res_lon))), max(2, int(round((n - s) / res_lat)))
        scale = math.sqrt(MAX_CELLS / (ncols * nrows)) if ncols * nrows > MAX_CELLS else 1.0
        ncols, nrows = max(2, int(ncols * scale)), max(2, int(nrows * scale))
        lat = n - (np.arange(nrows) + 0.5) * (n - s) / nrows
        lon = w + (np.arange(ncols) + 0.5) * (e - w) / ncols
        LON, LAT = np.meshgrid(lon, lat)
        X, Y = from_ll(LON.ravel(), LAT.ravel())
        cols = (np.asarray(X) - x_left) / dx - 0.5
        rows = (y_top - np.asarray(Y)) / dy - 0.5
        out = ndimage.map_coordinates(z, [rows, cols], order=1, mode="constant", cval=np.nan, prefilter=False).reshape(nrows, ncols)
    if mask_sea:
        out = sea_mask(out)
    key = key or f"r{len(RASTERS) + 1}"
    cmap = "terrain" if kind == "dem" else "viridis"
    add_raster(key, out, s, w, n, e, name, unit, kind, group, cmap)
    return key


def sea_mask(z):
    """NaN for sea: cells at or below 0 m that form large areas connected to the grid edge.
    Low-lying land (deltas, reclaimed fields) with small patches at 0 m is kept."""
    low = np.isfinite(z) & (z <= 0)
    lab, nlab = ndimage.label(low, structure=np.ones((3, 3)))
    if nlab == 0:
        return z
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    sizes = ndimage.sum(low, lab, index=np.arange(1, nlab + 1))
    sea = np.zeros(nlab + 1, bool)
    for k in edge:
        if k > 0 and sizes[k - 1] >= 0.002 * z.size:
            sea[k] = True
    out = z.copy()
    out[sea[lab]] = np.nan
    out[low & ~sea[lab]] = np.maximum(out[low & ~sea[lab]], 0.0)
    return out


def parse_asc(text):
    head, i = {}, 0
    lines = text.splitlines()
    while i < len(lines) and lines[i].split() and lines[i].split()[0].lower() in ("ncols", "nrows", "xllcorner", "yllcorner", "xllcenter", "yllcenter", "cellsize", "nodata_value", "dx", "dy"):
        k, v = lines[i].split()[:2]
        head[k.lower()] = float(v)
        i += 1
    nc, nr = int(head["ncols"]), int(head["nrows"])
    data = np.array(" ".join(lines[i:]).split(), dtype=np.float32)[: nr * nc].reshape(nr, nc)
    cs = head.get("cellsize", head.get("dx"))
    dy = head.get("cellsize", head.get("dy"))
    xll = head.get("xllcorner", head.get("xllcenter", 0) - (cs / 2 if "xllcenter" in head else 0))
    yll = head.get("yllcorner", head.get("yllcenter", 0) - (dy / 2 if "yllcenter" in head else 0))
    return data, xll, yll + nr * dy, cs, dy, head.get("nodata_value")


# ----------------------------------------------------------------------------- display
def get_cmap(cmap):
    """A colormap from a matplotlib name ('terrain', 'viridis_r' …) or an own gradient: a list of colours from low to high."""
    if isinstance(cmap, (list, tuple)):
        cols = [c for c in cmap if c]
        if len(cols) < 2:
            raise ValueError("an own gradient needs at least two colours")
        return matplotlib.colors.LinearSegmentedColormap.from_list("custom", cols)
    if cmap not in matplotlib.colormaps:
        raise ValueError(f"unknown colour map '{cmap}' (use a matplotlib name such as terrain, gist_earth, viridis, or a list of colours)")
    return matplotlib.colormaps[cmap]


def render_png(key, cmap=None, vmin=None, vmax=None, max_px=1400, alpha_low=None, classes=None, opacity_by_value=False):
    """PNG (base64) of a raster resampled to Web Mercator rows, with its colour scale."""
    r = RASTERS[key]
    z = r["z"]
    nr, nc = z.shape
    cmap = cmap or r.get("cmap") or "viridis"
    fin = np.isfinite(z)
    if vmin is None:
        vmin = r.get("vmin") if r.get("vmin") is not None else (float(np.nanpercentile(z, 2)) if fin.any() else 0)
    if vmax is None:
        vmax = r.get("vmax") if r.get("vmax") is not None else (float(np.nanpercentile(z, 98)) if fin.any() else 1)
    if vmax <= vmin:
        vmax = vmin + 1
    step = max(1, int(math.ceil(max(nr, nc) / max_px)))
    zz = z[::step, ::step]
    hr, wc = zz.shape
    # resample rows from linear latitude to linear Mercator y
    y_top, y_bot = merc_y(r["north"]), merc_y(r["south"])
    ys = y_top - (np.arange(hr) + 0.5) * (y_top - y_bot) / hr
    lat_rows = inv_merc_y(ys)
    src_rows = (r["north"] - lat_rows) / ((r["north"] - r["south"]) / hr) - 0.5
    rr, cc = np.meshgrid(src_rows, np.arange(wc), indexing="ij")
    zm = ndimage.map_coordinates(zz, [rr, cc], order=0, mode="nearest", prefilter=False)
    if classes:  # list of [value, hex colour]
        rgba = np.zeros(zm.shape + (4,), float)
        for v, col in classes:
            m = np.isclose(zm, v)
            rgba[m] = matplotlib.colors.to_rgba(col)
    else:
        cm = get_cmap(cmap)
        norm = (zm - vmin) / (vmax - vmin)
        rgba = cm(np.clip(norm, 0, 1))
        if opacity_by_value:
            rgba[..., 3] = np.clip(norm * 1.4, 0, 1)
        if alpha_low is not None:
            rgba[..., 3] = np.where(zm <= alpha_low, 0, rgba[..., 3])
    rgba[~np.isfinite(zm)] = 0
    buf = io.BytesIO()
    plt.imsave(buf, rgba, format="png")
    return {"png": base64.b64encode(buf.getvalue()).decode("ascii"), "bounds": [[r["south"], r["west"]], [r["north"], r["east"]]],
            "legend": {"type": "classes" if classes else "ramp", "cmap": cmap, "vmin": float(vmin), "vmax": float(vmax), "unit": r["unit"],
                       "classes": classes, "stops": [matplotlib.colors.to_hex(get_cmap(cmap)(x)) for x in np.linspace(0, 1, 9)] if not classes else None}}


def layer_out(key, **kw):
    r = RASTERS[key]
    d = render_png(key, **kw)
    d.update({"key": key, "name": r["name"], "kind": "raster", "rkind": r["kind"], "group": r["group"]})
    return d


# ----------------------------------------------------------------------------- terrain
def _pad(z):
    return np.pad(z, 1, mode="edge")


def horn(r):
    z = r["z"].astype(float)
    fin = np.isfinite(z)
    if not fin.all() and fin.any():  # fill gaps with the nearest valid value so edges keep a gradient
        idx = ndimage.distance_transform_edt(~fin, return_distances=False, return_indices=True)
        z = z[tuple(idx)]
    zp = _pad(z)
    a, b, c = zp[:-2, :-2], zp[:-2, 1:-1], zp[:-2, 2:]
    d, f = zp[1:-1, :-2], zp[1:-1, 2:]
    g, h, i = zp[2:, :-2], zp[2:, 1:-1], zp[2:, 2:]
    dx, dy = cell_size_m(r)
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * dx)   # east
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * dy)   # south
    return dzdx, dzdy


def slope_aspect(r, zfactor=1.0):
    dzdx, dzdy = horn(r)
    dzdx, dzdy = dzdx * zfactor, dzdy * zfactor
    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    # aspect: compass direction the slope faces (downhill), 0 = north, clockwise
    aspect = np.degrees(np.arctan2(-dzdx, dzdy)) % 360.0
    aspect = np.where(np.hypot(dzdx, dzdy) < 1e-9, np.nan, aspect)
    nan = ~np.isfinite(r["z"])
    slope[nan] = np.nan
    aspect[nan] = np.nan
    return slope, aspect


def hillshade(r, azimuth=315.0, altitude=45.0, zfactor=1.0, multi=False):
    dzdx, dzdy = horn(r)
    dzdx, dzdy = dzdx * zfactor, dzdy * zfactor
    slope = np.arctan(np.hypot(dzdx, dzdy))
    aspect = np.arctan2(-dzdx, dzdy)  # downhill direction, from north clockwise

    def one(az, alt):
        zen = np.radians(90 - alt)
        return np.cos(zen) * np.cos(slope) + np.sin(zen) * np.sin(slope) * np.cos(np.radians(az) - aspect)
    hs = (np.mean([one(a, altitude) * w for a, w in ((225, 0.5), (270, 0.5), (315, 1.0), (360, 0.5))], axis=0) / 0.625) if multi else one(azimuth, altitude)
    hs = np.clip(hs, 0, 1) * 255
    hs[~np.isfinite(r["z"])] = np.nan
    return hs


def tpi(r, radius_m=300.0):
    z = r["z"].astype(float)
    _, dy = cell_size_m(r)
    rad = max(1, int(round(radius_m / dy)))
    yy, xx = np.mgrid[-rad:rad + 1, -rad:rad + 1]
    ker = ((xx ** 2 + yy ** 2) <= rad ** 2).astype(float)
    ker[rad, rad] = 0
    fin = np.isfinite(z)
    s = ndimage.convolve(np.where(fin, z, 0), ker, mode="nearest")
    n = ndimage.convolve(fin.astype(float), ker, mode="nearest")
    out = z - s / np.maximum(n, 1)
    out[~fin] = np.nan
    return out


def tri(r):
    z = r["z"].astype(float)
    zp = _pad(z)
    acc = np.zeros_like(z)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if di == 0 and dj == 0:
                continue
            nb = zp[1 + di:1 + di + z.shape[0], 1 + dj:1 + dj + z.shape[1]]
            acc += np.where(np.isfinite(nb), (nb - z) ** 2, 0)
    out = np.sqrt(acc)
    out[~np.isfinite(z)] = np.nan
    return out


def contours(r, interval, base=0.0, max_vertices=250_000, skip_zero=True):
    import contourpy
    z = r["z"].astype(float)
    lat, lon = centers(r)
    step = 1
    while (z.shape[0] // step) * (z.shape[1] // step) > 1_500_000:
        step += 1
    zz, la, lo = z[::step, ::step], lat[::step], lon[::step]
    # light smoothing (sigma ≈ 0.8 cell) only for tracing, so noise on flat ground does not make tiny rings
    fin = np.isfinite(zz)
    if fin.any():
        w = ndimage.gaussian_filter(fin.astype(float), 0.8)
        zz = np.where(fin, ndimage.gaussian_filter(np.where(fin, zz, 0.0), 0.8) / np.maximum(w, 1e-6), np.nan)
    zmin, zmax = np.nanmin(zz), np.nanmax(zz)
    levels = np.arange(math.ceil((zmin - base) / interval) * interval + base, zmax + 1e-9, interval)
    if skip_zero:  # the 0 m line duplicates the coastline and is noisy on deltas and reclaimed land
        levels = levels[levels > 0]
    gen = contourpy.contour_generator(lo, la[::-1], np.ma.masked_invalid(zz[::-1]))
    feats, nverts = [], 0
    for lev in levels:
        for line in gen.lines(lev):
            if len(line) < 3:
                continue
            nverts += len(line)
            feats.append({"type": "Feature", "properties": {"elev": float(round(lev, 3)), "index": bool(abs((lev - base) / interval) % 5 < 1e-6)},
                          "geometry": {"type": "LineString", "coordinates": np.round(line, 6).tolist()}})
    while nverts > max_vertices:  # thin vertices to keep files and maps light
        nverts = 0
        for f in feats:
            c = f["geometry"]["coordinates"]
            f["geometry"]["coordinates"] = c[::2] + ([c[-1]] if len(c) % 2 == 0 else [])
            nverts += len(f["geometry"]["coordinates"])
    return {"type": "FeatureCollection", "features": feats}, levels


def crop(r, south, west, north, east, max_side=None):
    nr, nc, dlat, dlon = grid_info(r)
    i0 = max(0, int(math.floor((r["north"] - north) / dlat)))
    i1 = min(nr, int(math.ceil((r["north"] - south) / dlat)))
    j0 = max(0, int(math.floor((west - r["west"]) / dlon)))
    j1 = min(nc, int(math.ceil((east - r["west"]) / dlon)))
    z = r["z"][i0:i1, j0:j1]
    step = 1
    if max_side:
        step = max(1, int(math.ceil(max(z.shape) / max_side)))
        if step > 1:
            h, w = (z.shape[0] // step) * step, (z.shape[1] // step) * step
            zz = z[:h, :w].reshape(h // step, step, w // step, step)
            with np.errstate(all="ignore"):
                z = np.nanmean(np.nanmean(zz, axis=3), axis=1)
            i1, j1 = i0 + h, j0 + w
    return {"z": z.astype(np.float32), "north": r["north"] - i0 * dlat, "south": r["north"] - i1 * dlat,
            "west": r["west"] + j0 * dlon, "east": r["west"] + j1 * dlon, "name": r["name"], "unit": r["unit"]}


# ----------------------------------------------------------------------------- walking time (Tobler)
def tobler_minutes(r, sites, max_minutes=240.0):
    """Walking time (minutes) from each site over the DEM (Tobler 1993), 8-neighbour graph, Dijkstra."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    z = r["z"].astype(float)
    nr, nc = z.shape
    dx, dy = cell_size_m(r)
    idx = np.arange(nr * nc).reshape(nr, nc)
    fin = np.isfinite(z)
    rows, cols, wts = [], [], []
    for di, dj in ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)):
        a = (slice(max(0, -di), nr - max(0, di)), slice(max(0, -dj), nc - max(0, dj)))
        b = (slice(max(0, di), nr - max(0, -di)), slice(max(0, dj), nc - max(0, -dj)))
        dxa = dx[a[0]] if dx.ndim == 2 else dx
        dist = np.sqrt((dj * dxa) ** 2 + (di * dy) ** 2) * np.ones((1, z[a].shape[1]))
        dz = z[b] - z[a]
        speed = 6.0 * np.exp(-3.5 * np.abs(dz / dist + 0.05))      # km/h
        minutes = (dist / 1000.0) / speed * 60.0
        ok = fin[a] & fin[b]
        rows.append(idx[a][ok])
        cols.append(idx[b][ok])
        wts.append(minutes[ok])
    G = coo_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(nr * nc, nr * nc)).tocsr()
    srcs = []
    for lat, lon in sites:
        i = int((r["north"] - lat) / ((r["north"] - r["south"]) / nr))
        j = int((lon - r["west"]) / ((r["east"] - r["west"]) / nc))
        if 0 <= i < nr and 0 <= j < nc and fin[i, j]:
            srcs.append(idx[i, j])
        else:
            srcs.append(None)
    ok = [s for s in srcs if s is not None]
    if not ok:
        return None, srcs, None
    D = dijkstra(G, directed=True, indices=ok, limit=max_minutes)
    per_site = D.reshape(len(ok), nr, nc)
    union = per_site.min(axis=0)
    union[~np.isfinite(union)] = np.nan
    return union.astype(np.float32), srcs, per_site


# ----------------------------------------------------------------------------- viewshed
def viewshed(r, lat, lon, observer_h=1.6, target_h=0.0, radius_km=10.0, k=0.13):
    z = r["z"].astype(float)
    nr, nc, dlat, dlon = grid_info(r)
    i0 = (r["north"] - lat) / dlat - 0.5
    j0 = (lon - r["west"]) / dlon - 0.5
    z0 = float(sample(r, [lat], [lon])[0])
    if not np.isfinite(z0):
        raise ValueError("observer outside the DEM")
    dxr, dy = cell_size_m(r)
    dx = float(dxr[int(np.clip(round(i0), 0, nr - 1)), 0])
    ii, jj = np.mgrid[0:nr, 0:nc]
    dist = np.hypot((jj - j0) * dx, (ii - i0) * dy)
    curv = dist ** 2 / (2 * R_EARTH) * (1 - k)
    zt = z - curv + target_h
    eye = z0 + observer_h
    vis = np.zeros_like(z, dtype=np.float32)
    inr = (dist <= radius_km * 1000) & np.isfinite(z)
    tgt = np.argwhere(inr)
    chunk = 4000
    for s in range(0, len(tgt), chunk):
        t = tgt[s:s + chunk]
        ti, tj = t[:, 0].astype(float), t[:, 1].astype(float)
        nsteps = int(max(2, np.ceil(np.max(np.hypot(ti - i0, tj - j0)))))
        fr = np.linspace(0, 1, nsteps + 1)[1:-1]  # samples between observer and target
        si = i0 + (ti[:, None] - i0) * fr[None, :]
        sj = j0 + (tj[:, None] - j0) * fr[None, :]
        zs = ndimage.map_coordinates(z, [si.ravel(), sj.ravel()], order=1, mode="nearest", prefilter=False).reshape(si.shape)
        ds = np.hypot((sj - j0) * dx, (si - i0) * dy)
        zs = zs - ds ** 2 / (2 * R_EARTH) * (1 - k)
        with np.errstate(all="ignore"):
            ang_s = np.nanmax(np.where(ds > 0, (zs - eye) / ds, -np.inf), axis=1) if fr.size else np.full(len(t), -np.inf)
            dt = dist[t[:, 0], t[:, 1]]
            ang_t = np.where(dt > 0, (zt[t[:, 0], t[:, 1]] - eye) / np.maximum(dt, 1e-9), np.inf)
        vis[t[:, 0], t[:, 1]] = (ang_t >= ang_s).astype(np.float32)
    vis[~inr] = np.nan
    return vis


# ----------------------------------------------------------------------------- point patterns
def hull_path(x, y, buffer=0.0):
    from scipy.spatial import ConvexHull
    pts = np.column_stack([x, y])
    h = ConvexHull(pts)
    poly = pts[h.vertices]
    if buffer > 0:
        c = poly.mean(axis=0)
        v = poly - c
        nv = np.linalg.norm(v, axis=1, keepdims=True)
        poly = c + v * (1 + buffer / np.maximum(nv, 1e-9))
    return Path(np.vstack([poly, poly[:1]])), float(abs(_area(poly)))


def _area(poly):
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def csr_points(n, path, rng, bbox):
    out = np.empty((0, 2))
    x0, x1, y0, y1 = bbox
    while len(out) < n:
        c = np.column_stack([rng.uniform(x0, x1, 4 * n), rng.uniform(y0, y1, 4 * n)])
        out = np.vstack([out, c[path.contains_points(c)]])
    return out[:n]


def nearest_dist(xy):
    from scipy.spatial import cKDTree
    d, _ = cKDTree(xy).query(xy, k=2)
    return d[:, 1]


def ripley_L(xy, area, radii):
    from scipy.spatial.distance import pdist
    d = pdist(xy)
    n = len(xy)
    K = np.array([area * 2 * np.sum(d <= r) / (n * (n - 1)) for r in radii])
    return np.sqrt(K / np.pi)


def gi_star(xy, v, band):
    from scipy.spatial.distance import cdist
    D = cdist(xy, xy)
    W = (D <= band).astype(float)
    n = len(v)
    xbar, s = v.mean(), math.sqrt(max((v ** 2).mean() - v.mean() ** 2, 1e-30))
    sw = W.sum(1)
    sw2 = (W ** 2).sum(1)
    num = W @ v - xbar * sw
    den = s * np.sqrt(np.maximum((n * sw2 - sw ** 2) / (n - 1), 1e-30))
    z = num / den
    p = 2 * stats.norm.sf(np.abs(z))
    return z, p, sw - 1


def sde(x, y, w=None):
    w = np.ones_like(x) if w is None else w
    mx, my = np.average(x, weights=w), np.average(y, weights=w)
    C = np.cov(np.vstack([x - mx, y - my]), aweights=w)
    vals, vecs = np.linalg.eigh(C)
    order = vals.argsort()[::-1]
    vals, vecs = vals[order], vecs[:, order]
    return mx, my, np.sqrt(np.maximum(vals, 0)), vecs


# ----------------------------------------------------------------------------- figures
def fig_ripley(radii, L, lo, hi, lang):
    fig, ax = plt.subplots(figsize=(5.8, 4.0))
    ax.fill_between(radii, lo - radii, hi - radii, color="#bdbab0", alpha=0.6, lw=0, label=tr(lang, "무작위(CSR) 95% 포락선", "CSR 95% envelope"))
    ax.plot(radii, L - radii, color="#e34948", lw=1.8, label=tr(lang, "관측 L(r) − r", "observed L(r) − r"))
    ax.axhline(0, color="#807e77", lw=0.8)
    ax.set_xlabel(tr(lang, "거리 r (km)", "distance r (km)"))
    ax.set_ylabel("L(r) − r (km)")
    ax.legend(fontsize=8)
    ax.set_title(tr(lang, "위: 군집 · 아래: 분산 (포락선 밖이면 유의)", "above: clustering · below: dispersion (outside the envelope = significant)"), fontsize=8.5, color=MUTED, loc="left")
    fig.tight_layout()
    return fig


def fig_site_vs_bg(names, site_vals, bg_vals, lang):
    k = len(names)
    ncol = min(k, 3)
    nrow = math.ceil(k / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.4 * ncol + 0.4, 3.0 * nrow + 0.4), squeeze=False)
    for i, nm in enumerate(names):
        ax = axes[i // ncol][i % ncol]
        b, s = bg_vals[i], site_vals[i]
        parts = ax.violinplot([b[np.isfinite(b)], s[np.isfinite(s)]], showextrema=False, widths=0.8)
        for pc, c in zip(parts["bodies"], ("#bdbab0", "#eb6834")):
            pc.set_facecolor(c)
            pc.set_alpha(0.6)
        ax.boxplot([b[np.isfinite(b)], s[np.isfinite(s)]], widths=0.18, showfliers=False, medianprops={"color": "#1a1b1d"})
        ax.set_xticks([1, 2])
        ax.set_xticklabels([tr(lang, "배경", "background"), tr(lang, "유적", "sites")])
        ax.set_title(nm, fontsize=9.5)
        ax.grid(axis="x", visible=False)
    for j in range(k, nrow * ncol):
        axes[j // ncol][j % ncol].set_visible(False)
    fig.tight_layout()
    return fig


def fig_rose(site_asp, bg_asp, lang):
    fig = plt.figure(figsize=(4.6, 4.6))
    ax = fig.add_subplot(111, projection="polar")
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    bins = np.linspace(0, 360, 9) - 22.5
    def share(a):
        a = (np.asarray(a)[np.isfinite(a)] + 22.5) % 360
        h, _ = np.histogram(a, bins=np.linspace(0, 360, 9))
        return h / max(h.sum(), 1)
    th = np.radians(np.arange(0, 360, 45))
    ax.bar(th, share(bg_asp), width=np.radians(40), color="#bdbab0", alpha=0.7, label=tr(lang, "배경", "background"))
    ax.bar(th, share(site_asp), width=np.radians(22), color="#eb6834", alpha=0.9, label=tr(lang, "유적", "sites"))
    ax.set_xticks(th)
    ax.set_xticklabels(["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
    ax.legend(loc="lower left", bbox_to_anchor=(-0.15, -0.12), fontsize=8)
    fig.tight_layout()
    return fig


# ----------------------------------------------------------------------------- operations called from the page
def _pts(payload):
    pts = payload.get("points") or []
    lat = np.array([p["lat"] for p in pts], float)
    lon = np.array([p["lon"] for p in pts], float)
    return pts, lat, lon


def op_info(payload, lang):
    return {"rasters": [raster_info(k) for k in RASTERS]}


def op_terrain(payload, lang):
    key = payload["dem"]
    r = RASTERS[key]
    prods = payload.get("products") or ["hillshade"]
    layers, notes = [], []
    g = r["group"]
    if "hillshade" in prods:
        k = f"{key}_hs"
        add_raster(k, hillshade(r, float(payload.get("azimuth", 315)), float(payload.get("altitude", 45)), float(payload.get("zfactor", 1)), bool(payload.get("multi"))),
                   r["south"], r["west"], r["north"], r["east"], tr(lang, "음영기복", "Hillshade"), "", "hillshade", g, "gray", 0, 255)
        layers.append(layer_out(k))
    if "elevation" in prods:
        layers.append(layer_out(key, cmap="terrain"))
    need_sa = any(p in prods for p in ("slope", "aspect"))
    if need_sa:
        s, a = slope_aspect(r, float(payload.get("zfactor", 1)))
        if "slope" in prods:
            add_raster(f"{key}_slope", s, r["south"], r["west"], r["north"], r["east"], tr(lang, "경사도", "Slope"), "°", "slope", g, "YlOrRd", 0, float(np.nanpercentile(s, 99)))
            layers.append(layer_out(f"{key}_slope"))
        if "aspect" in prods:
            add_raster(f"{key}_aspect", a, r["south"], r["west"], r["north"], r["east"], tr(lang, "사면 향", "Aspect"), "°", "aspect", g, "twilight", 0, 360)
            layers.append(layer_out(f"{key}_aspect"))
    if "tpi" in prods:
        t = tpi(r, float(payload.get("tpi_radius", 300)))
        lim = float(np.nanpercentile(np.abs(t), 98)) or 1
        add_raster(f"{key}_tpi", t, r["south"], r["west"], r["north"], r["east"], tr(lang, f"TPI (반경 {payload.get('tpi_radius', 300)} m)", f"TPI (radius {payload.get('tpi_radius', 300)} m)"), "m", "tpi", g, "RdBu_r", -lim, lim)
        layers.append(layer_out(f"{key}_tpi"))
    if "tri" in prods:
        t = tri(r)
        add_raster(f"{key}_tri", t, r["south"], r["west"], r["north"], r["east"], "TRI", "m", "tri", g, "magma", 0, float(np.nanpercentile(t, 99)))
        layers.append(layer_out(f"{key}_tri"))
    vector = []
    if "contours" in prods:
        interval = payload.get("interval")
        if not interval:  # about 15-25 levels over the relief
            rng_ = float(np.nanmax(r["z"]) - np.nanmin(r["z"]))
            interval = next((v for v in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500) if rng_ / v <= 25), 1000)
        interval = float(interval)
        gj, levels = contours(r, interval, float(payload.get("base", 0)))
        payload["interval"] = int(interval) if interval == int(interval) else interval
        vector.append({"kind": "vector", "name": tr(lang, f"등고선 ({payload['interval']} m)", f"Contours ({payload['interval']} m)"),
                       "geom": "line", "role": "contours", "geojson": gj, "key": f"{key}_contours"})
        notes.append(tr(lang, f"등고선 {len(levels)}개 수준, 선 {len(gj['features'])}개", f"{len(levels)} contour levels, {len(gj['features'])} lines"))
    info = raster_info(key)
    rows = [[tr(lang, "격자", "grid"), f"{info['ncols']} × {info['nrows']}"], [tr(lang, "셀 크기", "cell size"), f"≈ {info['cell_m']:.1f} m"],
            [tr(lang, "고도 범위", "elevation range"), f"{info['min']:.1f} – {info['max']:.1f} m" if info["min"] is not None else "–"]]
    tables = {"dem": table(tr(lang, "DEM 정보", "DEM information"), pd.DataFrame(rows, columns=[tr(lang, "항목", "item"), tr(lang, "값", "value")]))}
    summary = {"methods": tr(lang, "DEM에서 Horn(1981) 방법으로 경사·향·음영기복을 계산하고(GDAL·QGIS와 같은 방식), TPI는 원형 이웃 평균과의 차(Weiss 2001), TRI는 8방향 고도차의 제곱합의 제곱근(Riley et al. 1999)으로 구하였다. 등고선은 contourpy로 추출하였다.",
                                 "Slope, aspect and hillshade were computed from the DEM with Horn's (1981) method as in GDAL and QGIS; TPI as the difference from the circular neighbourhood mean (Weiss 2001); TRI after Riley et al. (1999). Contours were traced with contourpy."),
               "findings": [f"{k}: {v}" for k, v in rows]}
    return {"layers": layers + vector, "tables": tables, "figures": {}, "notes": notes, "summary": summary}


def op_extract(payload, lang):
    pts, lat, lon = _pts(payload)
    keys = payload.get("keys") or list(RASTERS)
    out = {}
    for k in keys:
        if k in RASTERS:
            out[RASTERS[k]["name"]] = [None if not np.isfinite(v) else round(float(v), 4) for v in sample(RASTERS[k], lat, lon)]
    return {"columns": out}


def op_catchment(payload, lang):
    r0 = RASTERS[payload["dem"]]
    pts, lat, lon = _pts(payload)
    if not len(pts):
        raise ValueError(tr(lang, "유적 지점이 없습니다.", "No site points."))
    thr = sorted(float(x) for x in payload.get("thresholds", [30, 60, 120]))
    win = float(payload.get("window_km", 15))
    s, n = lat.min() - win / 110.574, lat.max() + win / 110.574
    w = lon.min() - win / (111.32 * math.cos(math.radians(lat.mean())))
    e = lon.max() + win / (111.32 * math.cos(math.radians(lat.mean())))
    r = crop(r0, s, w, n, e, max_side=int(payload.get("max_side", 420)))
    t_min, srcs, per = tobler_minutes(r, list(zip(lat, lon)), max_minutes=max(thr) * 1.05)
    if t_min is None:
        raise ValueError(tr(lang, "유적이 DEM 범위 밖이거나 바다 위에 있습니다.", "Sites lie outside the DEM or on the sea."))
    key = f"{payload['dem']}_walk"
    add_raster(key, np.where(t_min <= max(thr), t_min, np.nan), r["south"], r["west"], r["north"], r["east"], tr(lang, "보행 시간", "Walking time"), "min", "time", r0["group"], "viridis_r", 0, max(thr))
    layer = layer_out(key)
    gr = {"z": t_min, "south": r["south"], "west": r["west"], "north": r["north"], "east": r["east"]}
    import contourpy
    la, lo = centers(gr)
    gen = contourpy.contour_generator(lo, la[::-1], np.ma.masked_invalid(t_min[::-1]))
    feats = []
    for tv in thr:
        for line in gen.lines(tv):
            if len(line) >= 3:
                feats.append({"type": "Feature", "properties": {"minutes": tv}, "geometry": {"type": "LineString", "coordinates": np.round(line, 6).tolist()}})
    area = cell_area_km2(gr)
    rows = []
    ok_i = [i for i, s_ in enumerate(srcs) if s_ is not None]
    names = [str(p.get("name") or p.get("id") or i + 1) for i, p in enumerate(pts)]
    for k_, i in enumerate(ok_i):
        tt = per[k_]
        rows.append([names[i]] + [float(np.nansum(np.where(tt <= tv, area, 0))) for tv in thr])
    skipped = [names[i] for i, s_ in enumerate(srcs) if s_ is None]
    tables = {"catch": table(tr(lang, "보행 시간 권역 면적 (km²)", "Walking-time catchment areas (km²)"),
                             pd.DataFrame(rows, columns=[tr(lang, "유적", "site")] + [tr(lang, f"{int(tv)}분 이내", f"within {int(tv)} min") for tv in thr]),
                             tr(lang, "Tobler 보행 함수: 속도(km/h) = 6·exp(−3.5·|경사 + 0.05|). 오르막·내리막을 구분한 비등방 비용이며 하천·식생은 고려하지 않았습니다.",
                                "Tobler's hiking function: speed (km/h) = 6·exp(−3.5·|slope + 0.05|), direction-dependent; rivers and vegetation are not considered."))}
    notes = [tr(lang, f"DEM 밖이거나 바다 위라 제외한 유적: {', '.join(skipped)}", f"Sites outside the DEM or on the sea: {', '.join(skipped)}")] if skipped else []
    summary = {"methods": tr(lang, f"유적별 보행 시간 권역은 DEM(셀 약 {raster_info(payload['dem'])['cell_m'] * (r0['z'].shape[0] / max(1, r['z'].shape[0])):.0f} m로 재표본)에서 Tobler(1993) 보행 함수로 8방향 이웃 사이 이동 시간을 구하고 Dijkstra 최단경로로 누적하였다.",
                                 f"Walking-time catchments were computed on the DEM with Tobler's (1993) hiking function between 8 neighbours and accumulated with Dijkstra's shortest paths."),
               "findings": [tr(lang, f"{r_[0]}: " + ", ".join(f"{int(tv)}분 {v:.1f} km²" for tv, v in zip(thr, r_[1:])), f"{r_[0]}: " + ", ".join(f"{int(tv)} min {v:.1f} km²" for tv, v in zip(thr, r_[1:]))) for r_ in rows[:15]]}
    return {"layers": [layer, {"kind": "vector", "name": tr(lang, "보행 시간 등시선", "Walking-time isochrones"), "geom": "line", "role": "isochrones",
                               "geojson": {"type": "FeatureCollection", "features": feats}, "key": key + "_iso"}],
            "tables": tables, "figures": {}, "notes": notes, "summary": summary}


def op_watershed(payload, lang):
    """Upstream basins of site points and a stream network from a filled DEM (priority-flood, D8)."""
    from wb_sdmprep import fill_depressions, d8_accumulation, NB
    r0 = RASTERS[payload["dem"]]
    pts, lat, lon = _pts(payload)
    if not len(pts):
        raise ValueError(tr(lang, "유적 지점이 없습니다.", "No site points."))
    win = float(payload.get("window_km", 20))
    s, n = lat.min() - win / 110.574, lat.max() + win / 110.574
    w = lon.min() - win / (111.32 * math.cos(math.radians(lat.mean())))
    e = lon.max() + win / (111.32 * math.cos(math.radians(lat.mean())))
    r = crop(r0, s, w, n, e, max_side=int(payload.get("max_side", 500)))
    z = sea_mask(r["z"].astype(float))
    filled = fill_depressions(z)
    dx, dy = cell_size_m(r)
    acc, dirn = d8_accumulation(filled, dx, dy)
    area = cell_area_km2(r)
    acc_km2 = acc * float(np.nanmean(area))
    nr, nc = z.shape
    la, lo = centers(r)
    names = [str(p.get("name") or p.get("id") or i + 1) for i, p in enumerate(pts)]
    snap_m = float(payload.get("snap_m", 300))
    pour, rows, skipped = {}, [], []
    for i, (a, b) in enumerate(zip(lat, lon)):
        ii, jj = int(np.argmin(np.abs(la - a))), int(np.argmin(np.abs(lo - b)))
        if not (la.min() - 1e-9 <= a <= la.max() + 1e-9 and lo.min() - 1e-9 <= b <= lo.max() + 1e-9) or not np.isfinite(z[ii, jj]):
            skipped.append(names[i]); continue
        ri = max(1, int(round(snap_m / dy))); rj = max(1, int(round(snap_m / float(dx[ii, 0]))))
        a0, a1, b0, b1 = max(0, ii - ri), min(nr, ii + ri + 1), max(0, jj - rj), min(nc, jj + rj + 1)
        ai, bj = np.mgrid[a0:a1, b0:b1]
        near = np.hypot((ai - ii) * dy, (bj - jj) * dx[ii, 0]) <= max(snap_m, 0.5 * dy)
        k = np.nanargmax(np.where(np.isfinite(z[a0:a1, b0:b1]) & near, acc[a0:a1, b0:b1], -1))
        pi, pj = a0 + k // (b1 - b0), b0 + k % (b1 - b0)
        pour.setdefault((pi, pj), len(pour) + 1)
        rows.append([names[i], pour[(pi, pj)], float(np.hypot((pi - ii) * dy, (pj - jj) * dx[ii, 0])), float(z[pi, pj]), float(acc_km2[pi, pj])])
    if not rows:
        raise ValueError(tr(lang, "유적이 DEM 범위 밖이거나 바다 위에 있습니다.", "Sites lie outside the DEM or on the sea."))
    # label = nearest pour point downstream: visit cells from low to high so each cell's receiver is labelled first
    lab = np.zeros(nr * nc, int)
    for (pi, pj), k in pour.items():
        lab[pi * nc + pj] = k
    di = np.array([d[0] for d in NB]); dj = np.array([d[1] for d in NB])
    fd = dirn.ravel()
    for c in np.argsort(np.where(np.isfinite(filled), filled, np.inf), axis=None):
        if lab[c] or fd[c] < 0 or not np.isfinite(filled.flat[c]):
            continue
        i, j = divmod(int(c), nc)
        a, b = i + di[fd[c]], j + dj[fd[c]]
        if 0 <= a < nr and 0 <= b < nc:
            lab[c] = lab[a * nc + b]
    lab = lab.reshape(nr, nc).astype(float)
    sub = {k: float(np.sum(np.where(lab == k, area, 0))) for k in pour.values()}
    relief = {k: float(np.nanmax(np.where(lab == k, z, np.nan)) - z[pi, pj]) for (pi, pj), k in pour.items()}
    for row in rows:
        row += [sub[row[1]], relief[row[1]]]
    lab[lab == 0] = np.nan
    thr = float(payload.get("stream_km2", 1.0))
    key = f"{payload['dem']}_basin"
    add_raster(key, lab, r["south"], r["west"], r["north"], r["east"], tr(lang, "유역 (유적 하류점별)", "Basins (per site outlet)"), "", "categorical", r0["group"], "tab20", 1, max(pour.values()))
    pal = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"]
    layers = [layer_out(key, classes=[[k, pal[(k - 1) % len(pal)]] for k in sorted(pour.values())])]
    skey = f"{payload['dem']}_stream"
    add_raster(skey, np.where(acc_km2 >= thr, np.log10(acc_km2), np.nan), r["south"], r["west"], r["north"], r["east"],
               tr(lang, "하천 (상류 면적 log10 km²)", "Streams (log10 upstream km²)"), "log10 km²", "value", r0["group"], "Blues", math.log10(thr), float(np.log10(np.nanmax(acc_km2))))
    layers.append(layer_out(skey))
    import contourpy
    feats = []
    for (pi, pj), k in pour.items():
        g2 = contourpy.contour_generator(lo, la[::-1], (lab[::-1] == k).astype(float))
        for line in g2.lines(0.5):
            if len(line) >= 4:
                feats.append({"type": "Feature", "properties": {"name": ", ".join(rw[0] for rw in rows if rw[1] == k), "basin": k},
                              "geometry": {"type": "LineString", "coordinates": np.round(line, 6).tolist()}})
    layers.append({"kind": "vector", "name": tr(lang, "유역 경계", "Basin outlines"), "geom": "line", "geojson": {"type": "FeatureCollection", "features": feats}, "key": key + "_line"})
    cols = [tr(lang, "유적", "site"), tr(lang, "유역 번호", "basin"), tr(lang, "하류점 이동 (m)", "snap (m)"), tr(lang, "하류점 고도 (m)", "outlet elev. (m)"),
            tr(lang, "전체 상류 면적 (km²)", "total upstream (km²)"), tr(lang, "소유역 면적 (km²)", "own sub-basin (km²)"), tr(lang, "유역 기복 (m)", "relief (m)")]
    df = pd.DataFrame(rows, columns=cols).round(2)
    note = tr(lang, f"우묵한 곳을 Priority-flood(Barnes et al. 2014)로 메우고 D8 흐름방향과 누적 셀(O'Callaghan & Mark 1984)로 계산했습니다. 유적은 반경 {snap_m:.0f} m 안의 누적값 최대 셀(하천)로 옮겨 하류점으로 삼았습니다. 상류에 다른 유적이 있으면 '소유역'은 그 유적 아래쪽만, '전체 상류 면적'은 위쪽 전부입니다. 하천은 상류 면적 {thr:g} km² 이상인 셀입니다.",
                f"Depressions filled by priority-flood (Barnes et al. 2014); D8 directions and contributing cells (O'Callaghan & Mark 1984). Each site was moved to the highest-accumulation cell within {snap_m:.0f} m. With another site upstream, the own sub-basin stops there; total upstream area includes it. Streams: upstream area ≥ {thr:g} km².")
    notes = [tr(lang, f"DEM 밖이거나 바다 위라 제외한 유적: {', '.join(skipped)}", f"Sites outside the DEM or on the sea: {', '.join(skipped)}")] if skipped else []
    summary = {"methods": tr(lang, f"유역은 DEM(셀 약 {float(dy):.0f} m)에서 우묵지를 Priority-flood로 메운 뒤 D8 흐름방향으로 유적 하류점의 상류 범위를 구하였다(Barnes et al. 2014; O'Callaghan & Mark 1984).",
                                 f"Basins were delineated on the DEM (cell ≈ {float(dy):.0f} m) after priority-flood filling, tracing D8 flow upstream of each site outlet (Barnes et al. 2014; O'Callaghan & Mark 1984)."),
               "findings": [tr(lang, f"{rw[0]}: 상류 {rw[4]:.1f} km², 기복 {rw[6]:.0f} m", f"{rw[0]}: upstream {rw[4]:.1f} km², relief {rw[6]:.0f} m") for rw in rows[:15]]}
    return {"layers": layers, "tables": {"basin": table(tr(lang, "유적별 유역", "Basins per site"), df, note)}, "figures": {}, "notes": notes, "summary": summary}


def op_viewshed(payload, lang):
    r0 = RASTERS[payload["dem"]]
    pts, lat, lon = _pts(payload)
    if not len(pts):
        raise ValueError(tr(lang, "관측 지점이 없습니다.", "No observer points."))
    rad = float(payload.get("radius_km", 10))
    oh, th = float(payload.get("observer_h", 1.6)), float(payload.get("target_h", 0))
    single = len(lat) == 1
    s, n = lat.min() - rad / 110.574, lat.max() + rad / 110.574
    dl = rad / (111.32 * math.cos(math.radians(lat.mean())))
    base = crop(r0, s, lon.min() - dl, n, lon.max() + dl, max_side=int(payload.get("max_side", 281 if single else 341)))
    area = cell_area_km2(base)
    combined = np.zeros_like(base["z"], dtype=np.float32)
    rows = []
    for i, (la_, lo_) in enumerate(zip(lat, lon)):
        v = viewshed(base, la_, lo_, oh, th, rad)
        vis_km2 = float(np.nansum(np.where(v == 1, area, 0)))
        tot = float(np.nansum(np.where(np.isfinite(v), area, 0)))
        rows.append([str(pts[i].get("name") or pts[i].get("id") or i + 1), vis_km2, 100 * vis_km2 / tot if tot else None])
        combined += np.nan_to_num(v)
    combined[~np.isfinite(base["z"])] = np.nan
    combined[combined == 0] = np.nan
    key = f"{payload['dem']}_view"
    add_raster(key, combined, base["south"], base["west"], base["north"], base["east"],
               tr(lang, "가시권" if single else "누적 가시권(보이는 지점 수)", "Viewshed" if single else "Cumulative viewshed (points visible)"), "", "viewshed", r0["group"],
               "autumn" if single else "autumn_r", 1, max(1, len(lat)))
    tables = {"view": table(tr(lang, "가시권 면적", "Visible area"), pd.DataFrame(rows, columns=[tr(lang, "관측 지점", "observer"), tr(lang, "보이는 면적 (km²)", "visible area (km²)"), tr(lang, "반경 내 비율 (%)", "% of radius")]),
                            tr(lang, f"관측자 높이 {oh} m, 대상 높이 {th} m, 반경 {rad} km, 지구 곡률·굴절(k = 0.13) 보정. 식생·건물은 고려하지 않은 맨땅(bare-earth) 가시권입니다.",
                               f"Observer height {oh} m, target height {th} m, radius {rad} km, earth curvature and refraction (k = 0.13). Bare-earth viewshed (no vegetation or buildings)."))}
    summary = {"methods": tr(lang, f"가시권은 DEM(셀 약 {abs(base['north'] - base['south']) / base['z'].shape[0] * 110574:.0f} m)에서 관측 지점과 각 셀 사이의 시선을 따라 지형이 시선을 가리는지 계산하였다(관측자 {oh} m, 반경 {rad} km, 곡률·굴절 보정)." + ("" if single else " 여러 지점의 가시권을 합쳐 셀마다 보이는 지점 수(누적 가시권)를 구하였다."),
                                 f"Viewsheds were computed on the DEM (cells about {abs(base['north'] - base['south']) / base['z'].shape[0] * 110574:.0f} m) by line-of-sight tests between the observer and each cell (observer {oh} m, radius {rad} km, curvature and refraction corrected)." + ("" if single else " Viewsheds of all points were summed (cumulative viewshed).")),
               "findings": [tr(lang, f"{r_[0]}: 보이는 면적 {r_[1]:.1f} km² (반경 내 {r_[2]:.0f}%)", f"{r_[0]}: visible {r_[1]:.1f} km² ({r_[2]:.0f}% of the radius)") for r_ in rows[:15]]}
    return {"layers": [layer_out(key)], "tables": tables, "figures": {}, "notes": [], "summary": summary}


def _region(payload, lat, lon, lat0, lon0):
    """Study region in local km: convex hull (+ buffer), bounding box, or the DEM extent."""
    x, y = local_km(lat, lon, lat0, lon0)
    mode = payload.get("region", "hull")
    if mode == "dem" and payload.get("dem") in RASTERS:
        r = RASTERS[payload["dem"]]
        xs, ys = local_km(np.array([r["south"], r["south"], r["north"], r["north"]]), np.array([r["west"], r["east"], r["east"], r["west"]]), lat0, lon0)
        poly = np.column_stack([xs, ys])
        return Path(np.vstack([poly, poly[:1]])), float(abs(_area(poly))), tr(LANG_[0], "DEM 범위", "DEM extent")
    if mode == "bbox":
        pad = 0.05 * max(np.ptp(x), np.ptp(y), 1)
        poly = np.array([[x.min() - pad, y.min() - pad], [x.max() + pad, y.min() - pad], [x.max() + pad, y.max() + pad], [x.min() - pad, y.max() + pad]])
        return Path(np.vstack([poly, poly[:1]])), float(abs(_area(poly))), tr(LANG_[0], "외접 사각형", "bounding box")
    p, a = hull_path(x, y, buffer=float(payload.get("buffer_km", 2)))
    return p, a, tr(LANG_[0], f"볼록껍질 + {payload.get('buffer_km', 2)} km", f"convex hull + {payload.get('buffer_km', 2)} km")


LANG_ = ["ko"]


def op_pattern(payload, lang):
    LANG_[0] = lang
    pts, lat, lon = _pts(payload)
    n = len(pts)
    if n < 5:
        raise ValueError(tr(lang, "점이 5개 이상 필요합니다.", "At least 5 points are needed."))
    rng = np.random.default_rng(int(payload.get("seed", 1)))
    lat0, lon0 = float(lat.mean()), float(lon.mean())
    x, y = local_km(lat, lon, lat0, lon0)
    xy = np.column_stack([x, y])
    path, area, region_name = _region(payload, lat, lon, lat0, lon0)
    verts = path.vertices
    bbox = (verts[:, 0].min(), verts[:, 0].max(), verts[:, 1].min(), verts[:, 1].max())
    nsim = int(payload.get("nsim", 199))
    d_obs = nearest_dist(xy)
    obs = d_obs.mean()
    exp = 0.5 / math.sqrt(n / area)
    se = 0.26136 / math.sqrt(n * n / area)
    R = obs / exp
    z = (obs - exp) / se
    p = 2 * stats.norm.sf(abs(z))
    sim_nn = np.array([nearest_dist(csr_points(n, path, rng, bbox)).mean() for _ in range(nsim)])
    p_mc = (np.sum(np.abs(sim_nn - sim_nn.mean()) >= abs(obs - sim_nn.mean())) + 1) / (nsim + 1)
    pattern = tr(lang, "군집" if R < 1 else "분산", "clustered" if R < 1 else "dispersed") if p_mc < 0.05 else tr(lang, "무작위와 구별되지 않음", "not different from random")
    rows = [[n, area, obs, exp, R, z, p, p_mc, pattern]]
    tables = {"nni": table(tr(lang, "최근린 분석 (Clark–Evans)", "Nearest-neighbour analysis (Clark–Evans)"),
                           pd.DataFrame(rows, columns=["n", tr(lang, "영역 면적 (km²)", "area (km²)"), tr(lang, "관측 평균 최근린 거리 (km)", "observed mean NN (km)"),
                                                       tr(lang, "기대 거리 (km)", "expected (km)"), "R", "z", "p", tr(lang, f"몬테카를로 p ({nsim}회)", f"Monte Carlo p ({nsim})"), tr(lang, "판정", "pattern")]),
                           tr(lang, f"분석 영역: {region_name}. R < 1이면 군집, R > 1이면 분산. 경계 효과가 있으므로 같은 영역 안 무작위 배치(CSR) 모의실험의 p를 함께 보세요.",
                              f"Study region: {region_name}. R < 1 clustered, R > 1 dispersed. Because of edge effects, also read the Monte Carlo p from random (CSR) points in the same region."))}
    rmax = float(payload.get("rmax_km") or min(np.ptp(verts[:, 0]), np.ptp(verts[:, 1])) / 4)
    radii = np.linspace(rmax / 40, rmax, 40)
    L = ripley_L(xy, area, radii)
    sims = np.array([ripley_L(csr_points(n, path, rng, bbox), area, radii) for _ in range(nsim)])
    lo, hi = np.percentile(sims, 2.5, axis=0), np.percentile(sims, 97.5, axis=0)
    above = radii[L > hi]
    below = radii[L < lo]
    figures = {"ripley": fig_out("gis_ripley", tr(lang, "Ripley L 함수와 무작위 포락선", "Ripley's L function with CSR envelope"), fig_ripley(radii, L, lo, hi, lang))}
    # standard deviational ellipse (all points and by group)
    feats, srows = [], []
    groups = payload.get("group_values")
    gset = [(tr(lang, "전체", "all"), np.ones(n, bool))]
    if groups:
        g = np.array([str(v) for v in groups])
        gset += [(lv, g == lv) for lv in pd.unique(g) if (g == lv).sum() >= 3]
    cols = colors_for([nm for nm, _ in gset])
    for nm, m in gset:
        mx, my, ax_, vecs = sde(x[m], y[m])
        t = np.linspace(0, 2 * np.pi, 73)
        e = (np.column_stack([np.cos(t) * ax_[0], np.sin(t) * ax_[1]]) @ vecs.T) + [mx, my]
        elat = lat0 + np.degrees(e[:, 1] / 6371.0)
        elon = lon0 + np.degrees(e[:, 0] / (6371.0 * math.cos(math.radians(lat0))))
        clat, clon = lat0 + math.degrees(my / 6371.0), lon0 + math.degrees(mx / (6371.0 * math.cos(math.radians(lat0))))
        rot = (math.degrees(math.atan2(vecs[0, 0], vecs[1, 0])) + 360) % 180
        feats.append({"type": "Feature", "properties": {"group": nm, "color": cols[nm]}, "geometry": {"type": "Polygon", "coordinates": [np.round(np.column_stack([elon, elat]), 6).tolist()]}})
        feats.append({"type": "Feature", "properties": {"group": nm, "color": cols[nm], "centre": True}, "geometry": {"type": "Point", "coordinates": [round(clon, 6), round(clat, 6)]}})
        srows.append([nm, int(m.sum()), clat, clon, float(ax_[0]), float(ax_[1]), rot, float(math.pi * ax_[0] * ax_[1])])
    tables["sde"] = table(tr(lang, "평균 중심과 표준편차 타원 (1σ)", "Mean centre and standard deviational ellipse (1σ)"),
                          pd.DataFrame(srows, columns=[tr(lang, "집단", "group"), "n", tr(lang, "중심 위도", "centre lat"), tr(lang, "중심 경도", "centre lon"),
                                                       tr(lang, "장축 (km)", "major (km)"), tr(lang, "단축 (km)", "minor (km)"), tr(lang, "장축 방향 (°)", "orientation (°)"), tr(lang, "면적 (km²)", "area (km²)")]),
                          tr(lang, "집단(예: 시대)별 타원을 비교하면 분포 중심과 방향의 이동을 볼 수 있습니다.", "Comparing ellipses by group (e.g. period) shows shifts in centre and orientation."))
    find = [tr(lang, f"최근린지수 R = {R:.2f} (z = {z:.2f}, p = {p:.3f}; 몬테카를로 p = {p_mc:.3f}) — {pattern}.", f"Nearest-neighbour index R = {R:.2f} (z = {z:.2f}, p = {p:.3f}; Monte Carlo p = {p_mc:.3f}) — {pattern}.")]
    if len(above):
        find.append(tr(lang, f"Ripley L: {above.min():.2f}–{above.max():.2f} km 거리에서 무작위보다 군집.", f"Ripley's L: clustering at {above.min():.2f}–{above.max():.2f} km."))
    if len(below):
        find.append(tr(lang, f"Ripley L: {below.min():.2f}–{below.max():.2f} km 거리에서 무작위보다 분산.", f"Ripley's L: dispersion at {below.min():.2f}–{below.max():.2f} km."))
    if not len(above) and not len(below):
        find.append(tr(lang, "Ripley L: 모든 거리에서 무작위 포락선 안.", "Ripley's L: inside the CSR envelope at all distances."))
    summary = {"methods": tr(lang, f"점 분포는 {region_name} 영역에서 Clark–Evans 최근린지수와 Ripley의 L 함수로 분석하고, 같은 영역 안 완전무작위(CSR) 배치 {nsim}회 모의실험으로 유의성을 평가하였다. 분포의 중심과 방향은 평균 중심과 1σ 표준편차 타원으로 요약하였다. 거리는 자료 중심 기준 등거리 투영(km)에서 계산하였다.",
                                 f"Point patterns in the {region_name} were analysed with the Clark–Evans nearest-neighbour index and Ripley's L function, with {nsim} simulations of complete spatial randomness in the same region. Centre and orientation were summarised by the mean centre and 1σ standard deviational ellipse. Distances were computed in a local equidistant projection (km)."),
               "findings": find}
    return {"layers": [{"kind": "vector", "name": tr(lang, "표준편차 타원", "Standard deviational ellipses"), "geom": "polygon", "role": "sde",
                        "geojson": {"type": "FeatureCollection", "features": feats}, "key": "sde"}],
            "tables": tables, "figures": figures, "notes": [], "summary": summary}


def op_kde(payload, lang):
    pts, lat, lon = _pts(payload)
    if len(pts) < 2:
        raise ValueError(tr(lang, "점이 2개 이상 필요합니다.", "At least 2 points are needed."))
    w = np.array(payload.get("weights") or [1.0] * len(pts), float)
    w = np.where(np.isfinite(w), w, 0)
    lat0, lon0 = float(lat.mean()), float(lon.mean())
    x, y = local_km(lat, lon, lat0, lon0)
    h = payload.get("bandwidth_km")
    if not h:
        sd = math.sqrt((np.var(x, ddof=1) + np.var(y, ddof=1)) / 2)
        h = max(sd * len(x) ** (-1 / 6), 0.05)
    h = float(h)
    pad = 3 * h
    if payload.get("dem") in RASTERS and payload.get("use_dem_extent"):
        r = RASTERS[payload["dem"]]
        s, n, wst, e = r["south"], r["north"], r["west"], r["east"]
    else:
        s, n = lat.min() - pad / 110.574, lat.max() + pad / 110.574
        dl = pad / (111.32 * math.cos(math.radians(lat0)))
        wst, e = lon.min() - dl, lon.max() + dl
    ncols = int(payload.get("ncols", 220))
    nrows = max(2, int(ncols * (n - s) / ((e - wst) * math.cos(math.radians(lat0)))))
    glat = n - (np.arange(nrows) + 0.5) * (n - s) / nrows
    glon = wst + (np.arange(ncols) + 0.5) * (e - wst) / ncols
    gx, gy = local_km(*np.meshgrid(glat, glon, indexing="ij"), lat0, lon0)
    dens = np.zeros((nrows, ncols))
    for xi, yi, wi in zip(x, y, w):
        dens += wi * np.exp(-((gx - xi) ** 2 + (gy - yi) ** 2) / (2 * h * h))
    dens /= (2 * np.pi * h * h)
    key = "kde"
    add_raster(key, dens, s, wst, n, e, tr(lang, f"커널밀도 (h = {h:.2f} km)", f"Kernel density (h = {h:.2f} km)"), tr(lang, "점/km²", "points/km²"), "kde", "", "magma_r", 0, float(dens.max()))
    lay = layer_out(key, opacity_by_value=True)
    summary = {"methods": tr(lang, f"커널밀도는 가우스 커널(대역폭 h = {h:.2f} km{'; 자동: Scott 규칙' if not payload.get('bandwidth_km') else ''})로 계산하였다" + (" (가중치 열 사용)." if payload.get("weights") else "."),
                                 f"Kernel density was computed with a Gaussian kernel (bandwidth h = {h:.2f} km{'; automatic, Scott rule' if not payload.get('bandwidth_km') else ''})" + (" using weights." if payload.get("weights") else ".")),
               "findings": [tr(lang, f"최대 밀도 {dens.max():.3g} 점/km²", f"Peak density {dens.max():.3g} points/km²")]}
    return {"layers": [lay], "tables": {}, "figures": {}, "notes": [], "summary": summary}


def op_hotspot(payload, lang):
    pts, lat, lon = _pts(payload)
    v = np.array(payload.get("values") or [], float)
    ok = np.isfinite(v) & np.isfinite(lat) & np.isfinite(lon)
    if ok.sum() < 8:
        raise ValueError(tr(lang, "값이 있는 점이 8개 이상 필요합니다.", "At least 8 points with values are needed."))
    lat, lon, v = lat[ok], lon[ok], v[ok]
    names = [str(p.get("name") or p.get("id") or i + 1) for i, p in enumerate(pts)]
    names = [nm for nm, o in zip(names, ok) if o]
    lat0, lon0 = float(lat.mean()), float(lon.mean())
    x, y = local_km(lat, lon, lat0, lon0)
    xy = np.column_stack([x, y])
    band = payload.get("band_km")
    if not band:
        band = float(np.max(nearest_dist(xy))) * 1.01  # every point has at least one neighbour
    band = float(band)
    z, p, nn = gi_star(xy, v, band)
    padj = np.array(holm(list(p))) if payload.get("adjust") == "holm" else p
    def cls(zz, pp):
        if pp < 0.01:
            return 3 if zz > 0 else -3
        if pp < 0.05:
            return 2 if zz > 0 else -2
        if pp < 0.10:
            return 1 if zz > 0 else -1
        return 0
    c = np.array([cls(a, b) for a, b in zip(z, padj)])
    labels = {3: tr(lang, "핫스폿 99%", "hot spot 99%"), 2: tr(lang, "핫스폿 95%", "hot spot 95%"), 1: tr(lang, "핫스폿 90%", "hot spot 90%"), 0: tr(lang, "유의하지 않음", "not significant"),
              -1: tr(lang, "콜드스폿 90%", "cold spot 90%"), -2: tr(lang, "콜드스폿 95%", "cold spot 95%"), -3: tr(lang, "콜드스폿 99%", "cold spot 99%")}
    colors = {3: "#b2182b", 2: "#ef8a62", 1: "#fddbc7", 0: "#d9d9d9", -1: "#d1e5f0", -2: "#67a9cf", -3: "#2166ac"}
    feats = [{"type": "Feature", "properties": {"name": nm, "value": float(vv), "gi_z": float(zz), "p": float(pp), "class": labels[cc], "color": colors[cc]},
              "geometry": {"type": "Point", "coordinates": [float(lo_), float(la_)]}} for nm, la_, lo_, vv, zz, pp, cc in zip(names, lat, lon, v, z, padj, c)]
    rows = [[nm, float(vv), float(zz), float(pp), int(k), labels[cc]] for nm, vv, zz, pp, k, cc in zip(names, v, z, padj, nn, c)]
    label = payload.get("label") or "value"
    tables = {"gi": table(tr(lang, f"Getis–Ord Gi* 핫스폿 ({label}, 거리 {band:.2f} km)", f"Getis–Ord Gi* hot spots ({label}, distance {band:.2f} km)"),
                          pd.DataFrame(rows, columns=[tr(lang, "지점", "point"), label, "Gi* z", "p" if payload.get("adjust") != "holm" else tr(lang, "Holm 보정 p", "Holm p"), tr(lang, "이웃 수", "neighbours"), tr(lang, "분류", "class")]),
                          tr(lang, "Gi* z가 크고 양수면 높은 값이 모여 있는 곳(핫스폿), 음수면 낮은 값이 모여 있는 곳(콜드스폿)입니다. 거리 대역을 바꾸면 결과가 달라지므로 근거(예: 보행 1시간 거리)를 정해 쓰세요.",
                             "Large positive Gi* z marks clusters of high values (hot spots), negative z clusters of low values (cold spots). Results depend on the distance band; choose it on a stated basis (e.g. one hour's walk)."))}
    nh, nc_ = int((c > 0).sum()), int((c < 0).sum())
    summary = {"methods": tr(lang, f"{label} 값의 국지적 공간 군집은 Getis–Ord Gi* 통계량(거리 {band:.2f} km 이내 이진 가중치, 자기 자신 포함)으로 분석하였다" + (" (Holm 보정)." if payload.get("adjust") == "holm" else "."),
                                 f"Local clustering of {label} was analysed with the Getis–Ord Gi* statistic (binary weights within {band:.2f} km, including self)" + (" with Holm correction." if payload.get("adjust") == "holm" else ".")),
               "findings": [tr(lang, f"핫스폿 {nh}곳, 콜드스폿 {nc_}곳 (p < 0.10 기준).", f"{nh} hot spots and {nc_} cold spots (p < 0.10).")]}
    legend = [[labels[k], colors[k]] for k in (3, 2, 1, 0, -1, -2, -3)]
    return {"layers": [{"kind": "vector", "name": tr(lang, f"Gi* 핫스폿 ({label})", f"Gi* hot spots ({label})"), "geom": "point", "role": "hotspot",
                        "geojson": {"type": "FeatureCollection", "features": feats}, "key": "gi", "legend": legend}],
            "tables": tables, "figures": {}, "notes": [], "summary": summary}


def op_site_location(payload, lang):
    pts, lat, lon = _pts(payload)
    keys = [k for k in payload.get("keys") or [] if k in RASTERS]
    if not keys:
        raise ValueError(tr(lang, "비교할 래스터를 고르세요(예: DEM, 경사도).", "Choose rasters to compare (e.g. DEM, slope)."))
    rng = np.random.default_rng(int(payload.get("seed", 1)))
    ref = RASTERS[keys[0]]
    nbg = int(payload.get("n_bg", 2000))
    # background: random valid cells of the first raster, optionally within the site hull + buffer
    lat_c, lon_c = centers(ref)
    LAT, LON = np.meshgrid(lat_c, lon_c, indexing="ij")
    valid = np.isfinite(ref["z"])
    for k in keys[1:]:
        valid &= np.isfinite(sample(RASTERS[k], LAT.ravel(), LON.ravel()).reshape(LAT.shape))
    region_note = tr(lang, "래스터 전체", "whole raster")
    if payload.get("region") == "hull" and len(pts) >= 3:
        lat0, lon0 = float(lat.mean()), float(lon.mean())
        x, y = local_km(lat, lon, lat0, lon0)
        path, _ = hull_path(x, y, buffer=float(payload.get("buffer_km", 5)))
        gx, gy = local_km(LAT, LON, lat0, lon0)
        valid &= path.contains_points(np.column_stack([gx.ravel(), gy.ravel()])).reshape(LAT.shape)
        region_note = tr(lang, f"유적 볼록껍질 + {payload.get('buffer_km', 5)} km", f"site hull + {payload.get('buffer_km', 5)} km")
    cand = np.argwhere(valid)
    if not len(cand):
        raise ValueError(tr(lang, "배경 표본을 뽑을 셀이 없습니다.", "No cells available for background samples."))
    pick = cand[rng.choice(len(cand), size=min(nbg, len(cand)), replace=False)]
    _, _, dlat, dlon = grid_info(ref)
    blat = ref["north"] - (pick[:, 0] + rng.uniform(0, 1, len(pick))) * dlat
    blon = ref["west"] + (pick[:, 1] + rng.uniform(0, 1, len(pick))) * dlon
    rows, names, sv, bv = [], [], [], []
    figures = {}
    for k in keys:
        r = RASTERS[k]
        s_ = sample(r, lat, lon)
        b_ = sample(r, blat, blon)
        s_, b_ = s_[np.isfinite(s_)], b_[np.isfinite(b_)]
        if len(s_) < 3:
            continue
        if r["kind"] == "aspect":
            ss = ((s_ + 22.5) % 360 // 45).astype(int)
            bb = ((b_ + 22.5) % 360 // 45).astype(int)
            obs = np.bincount(ss, minlength=8)
            expp = np.bincount(bb, minlength=8) / len(bb)
            chi = stats.chisquare(obs, expp * obs.sum()) if (expp > 0).all() else None
            C, S = np.mean(np.cos(np.radians(s_))), np.mean(np.sin(np.radians(s_)))
            Rbar = math.hypot(C, S)
            mean_dir = (math.degrees(math.atan2(S, C)) + 360) % 360
            zr = len(s_) * Rbar ** 2
            p_ray = math.exp(math.sqrt(1 + 4 * len(s_) + 4 * (len(s_) ** 2 - (len(s_) * Rbar) ** 2)) - (1 + 2 * len(s_)))
            rows.append([r["name"], len(s_), f"{mean_dir:.0f}° (R̄ = {Rbar:.2f})", "", tr(lang, "χ² (8방위)", "χ² (8 sectors)"),
                         float(chi.statistic) if chi else None, float(chi.pvalue) if chi else None, "Rayleigh", float(min(1, p_ray)), None])
            figures[f"rose_{k}"] = fig_out(f"gis_rose_{k}", tr(lang, f"{r['name']}: 유적과 배경의 방위 분포", f"{r['name']}: sites vs background"), fig_rose(s_, b_, lang))
            continue
        ks = stats.ks_2samp(s_, b_)
        mw = stats.mannwhitneyu(s_, b_, alternative="two-sided")
        rbis = 2 * mw.statistic / (len(s_) * len(b_)) - 1
        rows.append([r["name"], len(s_), float(np.median(s_)), float(np.median(b_)), "KS", float(ks.statistic), float(ks.pvalue), "Mann–Whitney", float(mw.pvalue), float(rbis)])
        names.append(f"{r['name']}{' (' + r['unit'] + ')' if r['unit'] else ''}")
        sv.append(s_)
        bv.append(b_)
    if names:
        figures["sitebg"] = fig_out("gis_sitebg", tr(lang, "유적 입지와 배경 비교", "Site locations vs background"), fig_site_vs_bg(names, sv, bv, lang))
    tables = {"siteloc": table(tr(lang, f"유적 입지 대 배경 ({len(pick)}개 무작위 지점, {region_note})", f"Sites vs background ({len(pick)} random points, {region_note})"),
                               pd.DataFrame(rows, columns=[tr(lang, "변수", "variable"), tr(lang, "유적 n", "sites n"), tr(lang, "유적 중앙값", "site median"), tr(lang, "배경 중앙값", "background median"),
                                                           tr(lang, "검정 1", "test 1"), tr(lang, "통계량", "statistic"), "p", tr(lang, "검정 2", "test 2"), "p ", tr(lang, "효과 (순위이연 r)", "effect (rank-biserial r)")]),
                               tr(lang, "p < 0.05이면 유적이 그 환경 조건을 무작위보다 선호하거나 피한 것입니다. 순위이연 r > 0이면 유적 값이 배경보다 큼. 향(aspect)은 8방위 χ²와 Rayleigh 검정을 씁니다.",
                                  "p < 0.05 means sites prefer or avoid that condition relative to random locations. Rank-biserial r > 0 means site values are higher than background. Aspect uses an 8-sector χ² and the Rayleigh test."))}
    find = []
    for r_ in rows:
        if r_[4] == "KS":
            sig = r_[6] < 0.05
            find.append(tr(lang, f"{r_[0]}: 유적 중앙값 {r_[2]:.1f}, 배경 {r_[3]:.1f} — {'유의한 차이' if sig else '차이 없음'} (KS p = {r_[6]:.3f}, r = {r_[9]:.2f}).",
                           f"{r_[0]}: site median {r_[2]:.1f}, background {r_[3]:.1f} — {'significant difference' if sig else 'no difference'} (KS p = {r_[6]:.3f}, r = {r_[9]:.2f})."))
        else:
            find.append(tr(lang, f"{r_[0]}: 평균 방향 {r_[2]}, 배경 대비 χ² p = {r_[6]:.3f}, Rayleigh p = {r_[8]:.3f}.", f"{r_[0]}: mean direction {r_[2]}, χ² vs background p = {r_[6]:.3f}, Rayleigh p = {r_[8]:.3f}."))
    summary = {"methods": tr(lang, f"유적 입지는 {region_note} 안 무작위 배경 지점 {len(pick)}개와 비교하였다. 연속 변수는 Kolmogorov–Smirnov 검정과 Mann–Whitney U 검정(효과크기 순위이연 r), 향은 8방위 χ² 검정과 Rayleigh 검정으로 평가하였다.",
                                 f"Site locations were compared with {len(pick)} random background points within the {region_note}: continuous variables by the Kolmogorov–Smirnov and Mann–Whitney U tests (rank-biserial r), aspect by an 8-sector χ² and the Rayleigh test."),
               "findings": find}
    return {"layers": [], "tables": tables, "figures": figures, "notes": [], "summary": summary}


def op_render(payload, lang):
    """Restyle a raster. The style is kept with the raster, so exports (GeoTIFF + QGIS style, PNG, R script) use it."""
    key = payload["key"]
    r = RASTERS[key]
    for k in ("cmap", "vmin", "vmax"):          # a key that is present but null resets to automatic
        if k in payload:
            r[k] = payload[k]
    get_cmap(r.get("cmap") or "viridis")        # fail here, with a clear message, on an unknown name
    return {"layer": layer_out(key)}


# ----------------------------------------------------------------------------- export for QGIS and R
CRS_LABEL = {4326: "WGS 84 (EPSG:4326)", 5179: "Korea 2000 / Unified CS, UTM-K (EPSG:5179)", 5186: "Korea 2000 / Central Belt 2010 (EPSG:5186)",
             5187: "Korea 2000 / East Belt 2010 (EPSG:5187)", 5174: "Korean 1985 / Modified Central Belt (EPSG:5174)", 32652: "WGS 84 / UTM zone 52N (EPSG:32652)"}


def warp(r, epsg, method="bilinear", max_cells=4_000_000):
    """The lat/lon raster r on a north-up grid in EPSG `epsg` -> (z, x_left, y_top, dx, dy). Cell size ≈ the source cell
    in metres (enlarged if the grid would exceed max_cells). Bilinear for continuous values, nearest for classes."""
    nr, nc, dlat, dlon = grid_info(r)
    if int(epsg) == 4326:
        return r["z"], r["west"], r["north"], dlon, dlat
    import pyproj
    fwd = pyproj.Transformer.from_crs(4326, int(epsg), always_xy=True)
    inv = pyproj.Transformer.from_crs(int(epsg), 4326, always_xy=True)
    t = np.linspace(0, 1, 61)
    lon = np.concatenate([r["west"] + t * (r["east"] - r["west"])] * 2 + [np.full(61, r["west"]), np.full(61, r["east"])])
    lat = np.concatenate([np.full(61, r["south"]), np.full(61, r["north"])] + [r["south"] + t * (r["north"] - r["south"])] * 2)
    x, y = fwd.transform(lon, lat)
    xmin, xmax, ymin, ymax = float(np.min(x)), float(np.max(x)), float(np.min(y)), float(np.max(y))
    dx_m, dy_m = cell_size_m(r)
    res = float(min(np.nanmean(dx_m), dy_m))
    if (xmax - xmin) * (ymax - ymin) / res ** 2 > max_cells:
        res = math.sqrt((xmax - xmin) * (ymax - ymin) / max_cells)
    nx, ny = max(1, int(math.ceil((xmax - xmin) / res))), max(1, int(math.ceil((ymax - ymin) / res)))
    xs = xmin + (np.arange(nx) + 0.5) * res
    out = np.empty((ny, nx), np.float32)
    order = 0 if method == "near" else 1
    for i0 in range(0, ny, 256):                # row blocks keep memory small in the browser
        ys = ymax - (np.arange(i0, min(ny, i0 + 256)) + 0.5) * res
        X, Y = np.meshgrid(xs, ys)
        lo, la = inv.transform(X.ravel(), Y.ravel())
        out[i0:i0 + len(ys)] = sample(r, la, lo, order).reshape(len(ys), nx)
    return out, xmin, ymax, res, res


def tiff_bytes(z, x_left, y_top, dx, dy, epsg=4326, nodata=-9999.0):
    """Float32 GeoTIFF with GeoKeys for a geographic (4326) or projected (metre) EPSG system and GDAL_NODATA."""
    from PIL import Image, TiffImagePlugin
    z = np.where(np.isfinite(z), z, nodata).astype(np.float32)
    im = Image.fromarray(z, mode="F")
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[33550] = (float(dx), float(dy), 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, float(x_left), float(y_top), 0.0)
    ifd.tagtype[33922] = 12
    if int(epsg) == 4326:
        ifd[34735] = (1, 1, 0, 4, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4326, 2054, 0, 1, 9102)
    else:   # ModelTypeProjected, RasterPixelIsArea, ProjectedCSType, metres
        ifd[34735] = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, int(epsg), 3076, 0, 1, 9001)
    ifd.tagtype[34735] = 3
    ifd[42113] = str(int(nodata))
    ifd.tagtype[42113] = 2
    buf = io.BytesIO()
    im.save(buf, format="TIFF", tiffinfo=ifd)
    return buf.getvalue()


def _wkt(epsg):
    if int(epsg) == 4326:
        return 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],AUTHORITY["EPSG","4326"]]'
    import pyproj
    return pyproj.CRS.from_epsg(int(epsg)).to_wkt()


def style_of(r):
    """(colormap, vmin, vmax) of a raster as shown on the map."""
    z = r["z"]
    fin = np.isfinite(z)
    vmin = r.get("vmin") if r.get("vmin") is not None else (float(np.nanpercentile(z, 2)) if fin.any() else 0.0)
    vmax = r.get("vmax") if r.get("vmax") is not None else (float(np.nanpercentile(z, 98)) if fin.any() else 1.0)
    return get_cmap(r.get("cmap") or "viridis"), float(vmin), float(vmax) if vmax > vmin else float(vmin) + 1


def qml_text(r, n=11):
    """QGIS layer style (singleband pseudocolor, interpolated) with the raster's current colours and range."""
    cm, lo, hi = style_of(r)
    items = "\n".join(f'          <item alpha="255" value="{v:.6g}" label="{v:.4g}" color="{matplotlib.colors.to_hex(cm(i / (n - 1)))}"/>'
                      for i, v in enumerate(np.linspace(lo, hi, n)))
    return f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.44" styleCategories="Symbology">
  <pipe>
    <rasterrenderer type="singlebandpseudocolor" band="1" opacity="1" alphaBand="-1" nodataColor="" classificationMin="{lo:.6g}" classificationMax="{hi:.6g}">
      <rastershader>
        <colorrampshader colorRampType="INTERPOLATED" classificationMode="1" clip="0" minimumValue="{lo:.6g}" maximumValue="{hi:.6g}">
{items}
        </colorrampshader>
      </rastershader>
    </rasterrenderer>
  </pipe>
</qgis>
"""


def color_table(r, n=11):
    """QGIS 'Load color map from file' text (also readable as a list of value, R, G, B, A)."""
    cm, lo, hi = style_of(r)
    rows = []
    for i, v in enumerate(np.linspace(lo, hi, n)):
        c = [int(round(255 * x)) for x in cm(i / (n - 1))[:3]]
        rows.append(f"{v:.6g},{c[0]},{c[1]},{c[2]},255,{v:.4g}")
    return "# QGIS Generated Color Map Export File\nINTERPOLATION:INTERPOLATED\n" + "\n".join(rows) + "\n"


def r_script(r, base, epsg, n=9):
    cm, lo, hi = style_of(r)
    cols = ", ".join(f'"{matplotlib.colors.to_hex(cm(i / (n - 1)))}"' for i in range(n))
    unit = f" ({r['unit']})" if r.get("unit") else ""
    return f"""# {r['name']}{unit} — exported from the Archaeo-science Workbench
# GeoTIFF in EPSG:{int(epsg)}; NoData = -9999. Same colours and range as on the workbench map.
library(terra)
r <- rast("{base}.tif")
pal <- colorRampPalette(c({cols}))(256)
plot(r, col = pal, range = c({lo:.6g}, {hi:.6g}), main = "{r['name']}{unit}")

# ggplot2 version
# library(ggplot2); library(tidyterra)
# ggplot() + geom_spatraster(data = r) +
#   scale_fill_gradientn(colours = pal, limits = c({lo:.6g}, {hi:.6g}), na.value = NA) + theme_minimal()
"""


def op_export(payload, lang):
    """One raster for QGIS and R: GeoTIFF (EPSG of choice), .qml style, colour table, styled PNG with world file and
    .aux.xml (opens in place in QGIS), R script. Returns base64 / text per file."""
    key = payload["key"]
    r = RASTERS[key]
    epsg = int(payload.get("epsg") or 4326)
    method = payload.get("method") or ("near" if r.get("kind") == "categorical" else "bilinear")
    base = re.sub(r"[^\w.-]+", "_", payload.get("base") or r["name"]).strip("_") or "raster"
    if epsg != 4326:
        base += f"_EPSG{epsg}"
    z, xl, yt, dx, dy = warp(r, epsg, method)
    files = {f"{base}.tif": {"b64": base64.b64encode(tiff_bytes(z, xl, yt, dx, dy, epsg)).decode("ascii")},
             f"{base}.qml": {"text": qml_text(r)}, f"{base}_colormap.txt": {"text": color_table(r)},
             f"{base}.R": {"text": r_script(r, base, epsg)}}
    if payload.get("png", True):
        cm, lo, hi = style_of(r)
        rgba = cm(np.clip((np.nan_to_num(z, nan=lo) - lo) / (hi - lo), 0, 1))
        rgba[~np.isfinite(z)] = 0
        buf = io.BytesIO()
        plt.imsave(buf, rgba, format="png")
        files[f"{base}_styled.png"] = {"b64": base64.b64encode(buf.getvalue()).decode("ascii")}
        files[f"{base}_styled.pgw"] = {"text": f"{dx:.10g}\n0\n0\n{-dy:.10g}\n{xl + dx / 2:.10g}\n{yt - dy / 2:.10g}\n"}
        files[f"{base}_styled.png.aux.xml"] = {"text": f"<PAMDataset>\n  <SRS>{html.escape(_wkt(epsg))}</SRS>\n</PAMDataset>\n"}
    nr, nc = z.shape
    return {"files": files, "base": base, "crs": CRS_LABEL.get(epsg, f"EPSG:{epsg}"), "shape": [nr, nc], "cell": dx,
            "note": tr(lang, f"{CRS_LABEL.get(epsg, epsg)}, {nc} × {nr} 칸, 칸 크기 {dx:.4g}{' 도' if epsg == 4326 else ' m'}, 재표본 {method}.",
                       f"{CRS_LABEL.get(epsg, epsg)}, {nc} × {nr} cells, cell {dx:.4g}{' deg' if epsg == 4326 else ' m'}, resampling {method}.")}


def op_asc(payload, lang):
    from wb_isoscape import PRJ_WGS84, to_ascii_grid
    r = RASTERS[payload["key"]]
    nr, nc, dlat, dlon = grid_info(r)
    if abs(dlat - dlon) / max(dlat, dlon) > 1e-6:  # ASCII grids need square cells: resample columns
        ncols = int(round((r["east"] - r["west"]) / dlat))
        cols = (np.arange(ncols) + 0.5) * dlat / dlon - 0.5
        rr, cc = np.meshgrid(np.arange(nr), cols, indexing="ij")
        z = ndimage.map_coordinates(r["z"], [rr, cc], order=0, mode="nearest", prefilter=False)
    else:
        z = r["z"]
    return {"asc": to_ascii_grid(np.asarray(z, float), r["west"], r["south"], dlat), "prj": PRJ_WGS84, "name": r["name"]}


def op_load(payload, lang, bufs):
    fmt = payload.get("format")
    name = payload.get("name") or "DEM"
    kind = payload.get("kind") or "dem"
    unit = payload.get("unit", "m" if kind == "dem" else "")
    if fmt == "asc":
        z, xl, yt, dx, dy, nod = parse_asc(payload["text"])
        key = load_grid(z, payload.get("epsg", 4326), xl, yt, dx, dy, nod, name, unit, kind, payload.get("group", ""), payload.get("key"), bool(payload.get("mask_sea")))
    else:
        z = np.asarray(bufs["z"].to_py() if hasattr(bufs["z"], "to_py") else bufs["z"], dtype=np.float32).reshape(int(payload["nrows"]), int(payload["ncols"]))
        key = load_grid(z, payload.get("epsg", 4326), float(payload["x_left"]), float(payload["y_top"]), float(payload["dx"]), float(payload["dy"]),
                        payload.get("nodata"), name, unit, kind, payload.get("group", ""), payload.get("key"), bool(payload.get("mask_sea")))
    r = RASTERS[key]
    style = {}
    if kind == "dem":
        style = {"cmap": "terrain"}
    return {"info": raster_info(key), "layer": layer_out(key, **style)}


def op_import_grid(payload, lang):
    """A grid already on a lat/lon raster (e.g. an isoscape surface) -> raster store."""
    g = payload["grid"]
    z = np.array([np.nan if v is None else v for v in g["pred"]], float).reshape(int(g["nrows"]), int(g["ncols"]))
    (s, w), (n, e) = g["bounds"]
    key = payload.get("key") or "iso_import"
    add_raster(key, z, s, w, n, e, payload.get("name") or "isoscape", payload.get("unit", ""), "value", payload.get("group", ""), payload.get("cmap", "viridis"))
    return {"info": raster_info(key), "layer": layer_out(key)}


def op_remove(payload, lang):
    for k in payload.get("keys") or []:
        RASTERS.pop(k, None)
    return {"ok": True}


def run(op: str, payload: dict, bufs=None) -> dict:
    lang = payload.get("lang", "ko")
    LANG_[0] = lang
    if op == "load":
        return op_load(payload, lang, bufs or {})
    fn = {"info": op_info, "terrain": op_terrain, "extract": op_extract, "catchment": op_catchment, "watershed": op_watershed, "viewshed": op_viewshed,
          "pattern": op_pattern, "kde": op_kde, "hotspot": op_hotspot, "siteloc": op_site_location, "render": op_render, "export": op_export,
          "asc": op_asc, "import_grid": op_import_grid, "remove": op_remove}.get(op)
    if op in ("sdm",):
        import wb_sdm
        return wb_sdm.run(payload, lang)
    if op.startswith("sdm_") or op == "geotiff":
        import wb_sdmprep
        return wb_sdmprep.run(op, payload, lang, bufs)
    if op in ("spd",):
        import wb_spd
        return wb_spd.run(payload, lang)
    if fn is None:
        raise ValueError(f"unknown GIS operation: {op}")
    return fn(payload, lang)
