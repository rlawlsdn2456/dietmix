#!/usr/bin/env python3
"""RustGIS process plugin: analyses of the Archaeo-Science Workbench as RustGIS tools (experimental).

Speaks the RustGIS plugin protocol: one JSON request line on stdin, JSON lines on stdout
(`{"progress": ...}`, `{"log": ...}`, then `{"ok": ...}` or `{"error": ...}`).
The analysis code is the workbench's own Python (workbench/py), unchanged.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for cand in (os.path.join(HERE, "py"), os.path.join(HERE, "..", "..", "workbench", "py")):
    if os.path.isdir(cand):
        sys.path.insert(0, cand)
        PY = cand
        break
OUT = sys.stdout
sys.stdout = sys.stderr  # libraries that print must not break the protocol


def send(obj):
    OUT.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    OUT.flush()


def points(fc):
    out = []
    for f in (fc or {}).get("features", []):
        g = f.get("geometry") or {}
        if g.get("type") == "Point":
            lon, lat = g["coordinates"][:2]
            out.append({"lat": float(lat), "lon": float(lon), "name": str((f.get("properties") or {}).get("name", "")), "props": f.get("properties") or {}})
    return out


def table_fc(t):
    return {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": None, "properties": {str(c): (None if v != v else v) if isinstance(v, float) else v for c, v in zip(t["columns"], r)}} for r in t["rows"]]}


def result(res, cite_keys, extra_messages=()):
    import wb_cite
    msgs = []
    s = res.get("summary") or {}
    if s.get("methods"):
        msgs.append("Methods: " + s["methods"])
    msgs += ["Result: " + f for f in s.get("findings", [])]
    msgs += list(res.get("notes") or []) + list(extra_messages)
    c = wb_cite.build(cite_keys[0], cite_keys[1], "en")
    msgs += ["Cite: " + n for n in c["notices"][:-1]] + ["Reference: " + r for r in c["refs"][:8]]
    out = {"messages": msgs[:200]}
    tabs = [{"name": t.get("title", k)[:60], "geojson": table_fc(t)} for k, t in (res.get("tables") or {}).items()]
    lays = [{"name": l["name"][:60], "geojson": l["geojson"]} for l in (res.get("layers") or []) if l.get("kind") == "vector"]
    if tabs:
        out["tables"] = tabs
    if lays:
        out["layers"] = lays
    return out


def layer_of(req, param):
    name = (req.get("params") or {}).get(param)
    layers = req.get("layers") or {}
    return layers.get(name) or (next(iter(layers.values())) if len(layers) == 1 else None)


def tool_pattern(req):
    import wb_common, wb_gis as G
    wb_common.setup_matplotlib()
    p = req.get("params") or {}
    pts = points(layer_of(req, "input"))
    if len(pts) < 5:
        raise ValueError("At least 5 points are needed.")
    res = G.run("pattern", {"points": pts, "region": "hull", "buffer_km": float(p.get("buffer_km", 2)), "nsim": int(p.get("nsim", 199)), "lang": "en"})
    return result(res, (G_KEYS("pattern"), []))


def G_KEYS(op):
    import wb_cite
    return wb_cite.GIS_KEYS[op]


def tool_spd(req):
    import wb_common, wb_spd
    wb_common.setup_matplotlib()
    p = req.get("params") or {}
    fc = layer_of(req, "input")
    dates = []
    for f in (fc or {}).get("features", []):
        pr = f.get("properties") or {}
        try:
            dates.append({"c14": float(pr[p["c14"]]), "err": float(pr[p["err"]]), "site": str(pr.get(p.get("site") or "", "site")), "curve": "intcal20"})
        except (KeyError, TypeError, ValueError):
            continue
    if len(dates) < 3:
        raise ValueError("At least 3 dates with age and error are needed.")
    curve = None
    for cand in (os.path.join(HERE, "data", "intcal20.14c"), os.path.join(HERE, "..", "..", "scripts", "dietmix", "data", "intcal20.14c")):
        if os.path.exists(cand):
            curve = open(cand).read()
    if curve is None:
        raise ValueError("intcal20.14c was not found in the plugin's data folder.")
    send({"progress": f"calibrating {len(dates)} dates"})
    res = wb_spd.run({"dates": dates, "curves": {"intcal20": curve}, "model": p.get("model", "exponential"), "nsim": int(p.get("nsim", 200)), "bin_h": 100, "runm": 50, "normalise": True}, "en")
    return result(res, (G_KEYS("spd"), ["calib"]))


def tool_maxent(req):
    import numpy as np
    import wb_common, wb_gis as G, wb_sdm, wb_sdmprep as P
    wb_common.setup_matplotlib()
    p = req.get("params") or {}
    pts = points(layer_of(req, "presences"))
    folder = p["layers"]
    cats = {x.strip().lower() for x in str(p.get("categorical") or "").split(",") if x.strip()}
    keys = []
    for fn in sorted(os.listdir(folder)):
        if not fn.lower().endswith(".asc"):
            continue
        name = os.path.splitext(fn)[0]
        send({"progress": f"reading {fn}"})
        z, xl, yt, dx, dy, nod = G.parse_asc(open(os.path.join(folder, fn)).read())
        kind = "categorical" if name.lower() in cats else "value"
        key = G.load_grid(z, 4326, xl, yt, dx, dy, nod, name, "", kind, "", "env_" + name, False)
        if kind == "categorical":
            vals = np.unique(G.RASTERS[key]["z"][np.isfinite(G.RASTERS[key]["z"])])
            G.RASTERS[key]["cats"] = [str(int(v)) for v in vals]
            G.RASTERS[key]["z"] = np.where(np.isfinite(G.RASTERS[key]["z"]), np.searchsorted(vals, G.RASTERS[key]["z"]), np.nan)
        keys.append(key)
    if not keys:
        raise ValueError("No .asc grids in the folder.")
    send({"progress": f"fitting MaxEnt: {len(pts)} presences, {len(keys)} variables"})
    res = wb_sdm.run({"points": pts, "keys": keys, "model": "maxent", "features": str(p.get("features") or "lqh"), "beta": float(p.get("beta", 1)),
                      "threshold": p.get("threshold", "p10"), "n_bg": 10000, "folds": 5, "cv": "block", "lang": "en"}, "en")
    out_path = p["output"]
    with open(out_path, "wb") as f:
        f.write(P.geotiff_bytes("sdm_pred"))
    import wb_cite
    c = wb_cite.for_gis("sdm", {"model": "maxent", "cv": "block", "threshold": p.get("threshold", "p10"), "keys": []}, res, "en")
    r = result(res, (c["keys"], ["maxent"]), [f"Suitability GeoTIFF (EPSG:4326, cloglog 0–1) written to {out_path}. Add it with Add Data."])
    return r


def command_cite(req):
    import wb_cite
    c = wb_cite.catalogue("en")
    text = "\n".join(c["notices"]) + "\n\n" + "\n\n".join(g["title"] + "\n" + "\n".join("- " + r for r in g["refs"]) for g in c["groups"])
    return {"report": text}


def main():
    line = sys.stdin.readline()
    try:
        req = json.loads(line)
        fn = {("tool", "point-pattern"): tool_pattern, ("tool", "spd"): tool_spd, ("tool", "maxent"): tool_maxent, ("command", "cite"): command_cite}.get((req.get("kind"), req.get("id")))
        if fn is None:
            raise ValueError(f"unknown {req.get('kind')} '{req.get('id')}'")
        send({"ok": fn(req)})
    except Exception as exc:  # reported to RustGIS
        send({"error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main()
