"""JSON-in / JSON-out entry point the browser worker calls (keeps the JS side free of Python objects)."""

import json
import math
import traceback

import wb_common

VERSION = "0.11.0"


def _san(o):
    """NaN/inf -> None so the browser's JSON.parse accepts the result."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _san(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_san(v) for v in o]
    return wb_common.clean(o)


def call(name: str, payload: str, bufs=None) -> str:
    try:
        args = json.loads(payload) if payload else {}
        if name == "stats":
            import wb_stats
            wb_common.close_all("stats_")
            out = wb_stats.run(args["records"], args.get("opts", {}))
        elif name == "niche_plot":
            import wb_stats
            out = wb_stats.niche_restyle(args.get("style") or {}, args.get("lang", "ko"))
        elif name == "profile":
            import wb_profile
            out = wb_profile.profile(args["records"], args.get("opts", {}))
        elif name == "isoscape":
            import wb_isoscape
            wb_common.close_all("iso_")
            out = wb_isoscape.run(args["records"], args.get("opts", {}))
            out["data"]["prj"] = wb_isoscape.PRJ_WGS84
        elif name == "gis":
            import wb_gis
            out = wb_gis.run(args.get("op", ""), args, bufs)
        elif name == "forms":
            import wb_forms
            out = wb_forms.run(args, args.get("lang", "ko"))
        elif name == "recipe":
            import wb_recipes
            wb_common.close_all("rc_")
            out = wb_recipes.run(args.get("op", ""), args, args.get("lang", "ko"))
        elif name == "isorix":
            import wb_isorix
            if args.get("op") != "presets":
                wb_common.close_all("isx_")
            out = wb_isorix.run(args.get("op", ""), args, args.get("lang", "ko"))
        elif name == "code":
            import wb_recipes
            out = wb_recipes.run_code(args, args.get("lang", "ko"))
        elif name == "citations":
            import wb_cite
            out = wb_cite.catalogue(args.get("lang", "ko"))
        elif name == "export_figure":
            out = {"b64": wb_common.export_figure(args["key"], args.get("fmt", "png"), int(args.get("dpi", 300)))}
        elif name == "version":
            import numpy, scipy, pandas, matplotlib
            out = {"workbench": VERSION, "numpy": numpy.__version__, "scipy": scipy.__version__,
                   "pandas": pandas.__version__, "matplotlib": matplotlib.__version__}
        else:
            raise ValueError(f"unknown call: {name}")
        if name in ("stats", "isoscape", "gis", "recipe", "isorix"):
            import wb_cite
            out = wb_cite.attach(name, args, out)
        return json.dumps({"ok": True, "result": _san(out)}, allow_nan=False, default=str)
    except Exception as exc:  # reported to the page
        return json.dumps({"ok": False, "error": str(exc), "trace": traceback.format_exc()[-2000:]})
