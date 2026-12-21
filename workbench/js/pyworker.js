/* Web Worker: loads Pyodide + numpy/scipy/pandas/matplotlib and the workbench Python modules,
 * then answers {id, name, payload} messages with {id, ok, result | error}. Runs off the main
 * thread so the page stays responsive during kriging or permutation tests. */
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
const MODULES = ["wb_common.py", "wb_stats.py", "wb_profile.py", "wb_report.py", "wb_cite.py", "wb_isoscape.py", "wb_gis.py", "wb_sdm.py", "wb_sdmprep.py", "wb_spd.py", "wb_forms.py", "wb_recipes.py", "wb_isorix.py", "wb_api.py"];
let py = null;
let ready = null;

function post(type, data) { self.postMessage(Object.assign({ type }, data)); }

async function boot(base) {
  post("progress", { step: "pyodide", pct: 5 });
  importScripts(PYODIDE + "pyodide.js");
  py = await loadPyodide({ indexURL: PYODIDE });
  post("progress", { step: "packages", pct: 30 });
  await py.loadPackage(["numpy", "scipy", "pandas", "matplotlib"], { messageCallback: () => {} });
  post("progress", { step: "modules", pct: 85 });
  py.FS.mkdirTree("/home/pyodide/wb");
  const files = MODULES.map((m) => ["py/" + m, "/home/pyodide/wb/" + m]).concat([["fonts/NanumGothic-Regular.ttf", "/home/pyodide/wb/NanumGothic-Regular.ttf"]]);
  for (const [src, dst] of files) {
    const r = await fetch(new URL(src, base));
    if (!r.ok) throw new Error(`${src}: HTTP ${r.status}`);
    py.FS.writeFile(dst, new Uint8Array(await r.arrayBuffer()));
  }
  await py.runPythonAsync(`
import sys
sys.path.insert(0, "/home/pyodide/wb")
import wb_common, wb_api
wb_common.setup_matplotlib("/home/pyodide/wb/NanumGothic-Regular.ttf")
`);
  post("progress", { step: "ready", pct: 100 });
}

const loaded = new Set();
self.onmessage = async (e) => {
  const { id, name, payload, base, buffers } = e.data;
  try {
    if (name === "init") {
      ready = ready || boot(base);
      await ready;
      const v = JSON.parse(py.globals.get("wb_api").call("version", ""));
      post("reply", { id, ok: true, result: v.result });
      return;
    }
    await ready;
    if (name === "__load") {  // extra Pyodide packages on demand (scikit-learn, pyproj ...)
      const want = JSON.parse(payload).packages.filter((p) => !loaded.has(p));
      if (want.length) { await py.loadPackage(want, { messageCallback: () => {} }); want.forEach((p) => loaded.add(p)); }
      post("reply", { id, ok: true, result: { loaded: [...loaded] } });
      return;
    }
    const api = py.globals.get("wb_api");
    let bufs = null;
    if (buffers) bufs = py.toPy(buffers, { depth: 1 });
    const out = JSON.parse(api.call(name, payload || "", bufs));
    if (bufs && bufs.destroy) bufs.destroy();
    api.destroy && api.destroy();
    post("reply", Object.assign({ id }, out));
  } catch (err) {
    post("reply", { id, ok: false, error: String(err && err.message || err) });
  }
};
