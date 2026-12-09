/* Archaeo-Science Workbench: tabs, data loading, analysis forms, Python worker calls,
 * result rendering (tables, figures, map) and downloads. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const CMAPS = {"viridis":["#440154","#481a6c","#472f7d","#414487","#39568c","#31688e","#2a788e","#23888e","#1f988b","#22a884","#35b779","#54c568","#7ad151","#a5db36","#d2e21b","#fde725"],"cividis":["#00224e","#002e6c","#1e3a6f","#35456c","#47516c","#575d6d","#666970","#757575","#848279","#948e77","#a59c74","#b7a96e","#c8b866","#dbc75a","#eed649","#fee838"],"magma":["#000004","#0b0924","#20114b","#3b0f70","#57157e","#721f81","#8c2981","#a8327d","#c43c75","#de4968","#f1605d","#fa7f5e","#fe9f6d","#febf84","#fddea0","#fcfdbf"],"RdYlBu_r":["#313695","#3e60aa","#5588be","#74add1","#99cae1","#bde2ee","#e0f3f8","#f5fbd2","#fff5af","#fee090","#fdbf71","#fa9857","#f46d43","#e14430","#c62027","#a50026"],"Spectral_r":["#5e4fa2","#4175b4","#439bb5","#66c2a5","#94d4a4","#bfe5a0","#e6f598","#f7fcb2","#fff5ae","#fee08b","#fdbf6f","#fa9857","#f46d43","#df4e4b","#c32a4b","#9e0142"],"YlGnBu":["#ffffd9","#f5fbc4","#eaf7b1","#d6efb3","#bde5b5","#97d6b9","#73c8bd","#52bcc2","#37acc3","#2498c1","#1f80b8","#2165ab","#234da0","#253795","#172978","#081d58"],"magma_r":["#fcfdbf","#fddea0","#febf84","#fe9f6d","#fa7f5e","#f1605d","#de4968","#c43c75","#a8327d","#8c2981","#721f81","#57157e","#3b0f70","#20114b","#0b0924","#000004"]};
  const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } } };

  function toast(msg) { const el = $("#toast"); el.textContent = msg; el.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), 3800); }
  function download(name, data, type) {
    const blob = data instanceof Blob ? data : new Blob([data], { type: type || "application/octet-stream" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  const b64ToBlob = (b64, type) => { const bin = atob(b64); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return new Blob([u], { type }); };
  function fmt(v) {
    if (v === null || v === undefined || v === "") return "–";
    if (typeof v !== "number") return esc(v);
    if (Number.isInteger(v)) return String(v);
    const a = Math.abs(v);
    if (a !== 0 && a < 0.001) return v.toExponential(2);
    return a >= 100 ? v.toFixed(1) : v.toFixed(3);
  }

  // ------------------------------------------------------------------ Python worker
  const PY = {
    worker: null, seq: 0, wait: {}, state: "idle", ready: null,
    init() {
      if (this.ready) return this.ready;
      this.set("loading", 2);
      this.worker = new Worker("js/pyworker.js");
      this.worker.onmessage = (e) => {
        const m = e.data;
        if (m.type === "progress") { this.set(m.step === "ready" ? "ready" : "loading", m.pct); return; }
        const w = this.wait[m.id]; if (!w) return; delete this.wait[m.id];
        m.ok ? w.resolve(m.result) : w.reject(new Error(m.error || "Python error"));
      };
      this.worker.onerror = (e) => { this.set("error"); Object.values(this.wait).forEach((w) => w.reject(new Error(e.message))); this.wait = {}; };
      this.ready = this.call("init", "", { base: new URL(".", location.href).href }).then((v) => { this.set("ready"); this.version = v; return v; })
        .catch((e) => { this.set("error"); this.ready = null; throw e; });
      return this.ready;
    },
    call(name, payload, extra) {
      return new Promise((resolve, reject) => {
        const id = ++this.seq; this.wait[id] = { resolve, reject };
        this.worker.postMessage(Object.assign({ id, name, payload: typeof payload === "string" ? payload : JSON.stringify(payload) }, extra || {}));
      });
    },
    async run(name, payload) { await this.init(); return this.call(name, payload); },
    set(state, pct) {
      this.state = state; const chip = $("#engine"); chip.dataset.state = state;
      const key = { idle: "engine_idle", loading: "engine_loading", ready: "engine_ready", error: "engine_error" }[state];
      $("#engine-text").textContent = t(key) + (state === "loading" && pct ? ` ${pct}%` : "");
      $("#engine-text").dataset.i18n = key;
    },
  };

  // ------------------------------------------------------------------ data loading
  function parseWorkbook(buf, name) {
    const wb = XLSX.read(buf, { type: "array" });
    const sheets = {};
    for (const n of wb.SheetNames) {
      const rows = XLSX.utils.sheet_to_json(wb.Sheets[n], { defval: "", raw: true });
      if (rows.length) sheets[n] = rows;
    }
    return { name, sheets, order: Object.keys(sheets) };
  }
  function numericCols(rows) {
    if (!rows.length) return [];
    return Object.keys(rows[0]).filter((c) => {
      let num = 0, tot = 0;
      for (const r of rows) { const v = r[c]; if (v === "" || v === null || v === undefined) continue; tot++; if (typeof v === "number" || (String(v).trim() !== "" && Number.isFinite(Number(String(v).replace(",", ""))))) num++; }
      return tot > 0 && num / tot >= 0.8;
    });
  }
  const categoricalCols = (rows, nums) => (rows.length ? Object.keys(rows[0]).filter((c) => !nums.includes(c) && new Set(rows.map((r) => String(r[c]).trim()).filter(Boolean)).size <= Math.max(30, rows.length / 3)) : []);

  class Loader {
    constructor(el, opts) {
      this.el = el; this.opts = opts; this.data = null; this.sheet = null; this.onchange = () => {};
      el.innerHTML = `
        <label class="drop"><input type="file" accept=".xlsx,.xls,.csv,.tsv,.txt"><span data-i18n="load_file"></span></label>
        <div class="btnrow"><button type="button" class="btn tiny" data-act="ex" data-i18n="load_example"></button>
        <button type="button" class="btn tiny" data-act="exdl" data-i18n="get_example"></button></div>
        <div class="meta" data-role="meta"></div><div data-role="sheet"></div><div class="preview" data-role="preview"></div>`;
      applyI18n(el);
      const drop = $(".drop", el), input = $("input", el);
      input.addEventListener("change", () => input.files[0] && this.readFile(input.files[0]));
      drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
      drop.addEventListener("dragleave", () => drop.classList.remove("over"));
      drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); e.dataTransfer.files[0] && this.readFile(e.dataTransfer.files[0]); });
      $('[data-act="ex"]', el).addEventListener("click", () => this.loadUrl(opts.example));
      $('[data-act="exdl"]', el).addEventListener("click", () => { const a = document.createElement("a"); a.href = opts.example; a.download = opts.example.split("/").pop(); a.click(); });
    }
    async readFile(file) { this.set(parseWorkbook(await file.arrayBuffer(), file.name)); }
    async loadUrl(url, label) {
      const r = await fetch(url); if (!r.ok) { toast(`${url}: HTTP ${r.status}`); return; }
      this.set(parseWorkbook(await r.arrayBuffer(), label || url.split("/").pop()));
    }
    set(data) {
      if (!data.order.length) { toast(t("no_data")); return; }
      this.data = data;
      const prefer = data.order.find((n) => /데이터|data|시료|sample/i.test(n)) || data.order[0];
      const sh = $('[data-role="sheet"]', this.el);
      sh.innerHTML = data.order.length > 1 ? `<div class="form"><label data-i18n="sheet"></label><select>${data.order.map((n) => `<option ${n === prefer ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></div>` : "";
      applyI18n(sh);
      const sel = $("select", sh); if (sel) sel.addEventListener("change", () => this.pick(sel.value));
      this.pick(prefer);
    }
    pick(name) {
      this.sheet = name; const rows = this.rows();
      $('[data-role="meta"]', this.el).innerHTML = `<b>${esc(this.data.name)}</b> · ${esc(name)} · ${t("rows_cols", { r: rows.length, c: rows.length ? Object.keys(rows[0]).length : 0 })}`;
      const cols = rows.length ? Object.keys(rows[0]) : [];
      $('[data-role="preview"]', this.el).innerHTML = rows.length ? `<details><summary class="small" data-i18n="preview"></summary><div class="tw"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.slice(0, 5).map((r) => `<tr>${cols.map((c) => `<td>${esc(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>` : "";
      applyI18n($('[data-role="preview"]', this.el));
      this.onchange(rows);
    }
    rows() { return this.data ? this.data.sheets[this.sheet] || [] : []; }
  }

  // ------------------------------------------------------------------ results rendering
  function renderResults(box, res, prefix) {
    const parts = [];
    if (res.notes && res.notes.length) parts.push(`<div class="notes"><b data-i18n="notes"></b><ul>${res.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>`);
    const figs = Object.entries(res.figures || {});
    for (const [k, f] of figs) {
      parts.push(`<div class="fig" data-fig="${prefix}_${k === "map" ? "map" : k}"><h3>${esc(f.title)}</h3><div class="svgbox">${f.svg}</div>
        <div class="btnrow"><button type="button" class="btn tiny" data-dl="svg" data-i18n="dl_svg"></button><button type="button" class="btn tiny" data-dl="png" data-i18n="dl_png"></button><button type="button" class="btn tiny" data-dl="pdf" data-i18n="dl_pdf"></button></div></div>`);
    }
    const tabs = Object.entries(res.tables || {});
    if (tabs.length) parts.push(`<div class="btnrow"><button type="button" class="btn" data-xlsx="1" data-i18n="dl_all_xlsx"></button></div>`);
    for (const [k, tb] of tabs) {
      const sigCols = tb.columns.map((c, i) => (/^(p|보정 p|Adjusted p|permutation p|순열 p)/i.test(c) ? i : -1)).filter((i) => i >= 0);
      parts.push(`<details class="tbl" ${["desc", "tests", "summary", "compare", "significance"].includes(k) ? "open" : ""}><summary>${esc(tb.title)}</summary>
        ${tb.note ? `<p class="note">${esc(tb.note)}</p>` : ""}
        <div class="tw"><table><thead><tr>${tb.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>
        ${tb.rows.map((r) => `<tr>${r.map((v, i) => `<td class="${typeof v === "number" ? "num" : ""} ${sigCols.includes(i) && typeof v === "number" && v < 0.05 ? "sig" : ""}">${i in r && sigCols.includes(i) && typeof v === "number" && v < 0.001 ? "&lt;0.001" : fmt(v)}</td>`).join("")}</tr>`).join("")}
        </tbody></table></div><div class="btnrow"><button type="button" class="btn tiny" data-csv="${k}" data-i18n="dl_csv"></button></div></details>`);
    }
    box.innerHTML = parts.join("");
    applyI18n(box);
    // figure downloads
    $$(".fig", box).forEach((el) => {
      const key = el.dataset.fig === `${prefix}_map` ? `${prefix}_map` : el.dataset.fig;
      const figKey = { stats_xy: "stats_xy", stats_box: "stats_box", stats_corr: "stats_corr", stats_pca: "stats_pca", iso_map: "iso_map", iso_se: "iso_se", iso_variogram: "iso_vg", iso_cv: "iso_cv" }[key] || key;
      $$("[data-dl]", el).forEach((b) => b.addEventListener("click", async () => {
        const fmtx = b.dataset.dl;
        if (fmtx === "svg") { download(`${figKey}.svg`, $("svg", el).outerHTML, "image/svg+xml"); return; }
        b.disabled = true;
        try { const r = await PY.run("export_figure", { key: figKey, fmt: fmtx, dpi: 300 }); download(`${figKey}.${fmtx}`, b64ToBlob(r.b64, fmtx === "pdf" ? "application/pdf" : "image/png")); }
        catch (e) { toast(e.message); } finally { b.disabled = false; }
      }));
    });
    $$("[data-csv]", box).forEach((b) => b.addEventListener("click", () => {
      const tb = res.tables[b.dataset.csv];
      const csv = [tb.columns].concat(tb.rows).map((r) => r.map((v) => { const s = v === null ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }).join(",")).join("\n");
      download(`${prefix}_${b.dataset.csv}.csv`, "﻿" + csv, "text/csv");
    }));
    const xb = $("[data-xlsx]", box);
    if (xb) xb.addEventListener("click", () => {
      const wb = XLSX.utils.book_new(); const used = new Set();
      for (const [k, tb] of Object.entries(res.tables)) {
        let name = (tb.title || k).replace(/[\][:*?/\\]/g, " ").slice(0, 28); let i = 2; while (used.has(name)) name = name.slice(0, 25) + " " + i++; used.add(name);
        XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([tb.columns].concat(tb.rows)), name);
      }
      XLSX.writeFile(wb, `${prefix}_results.xlsx`);
    });
  }
  function showError(box, e) { box.innerHTML = `<div class="error">${esc(e.message || e)}</div>`; }

  // ------------------------------------------------------------------ form helpers
  const opt = (v, label, sel) => `<option value="${esc(v)}" ${sel ? "selected" : ""}>${esc(label ?? v)}</option>`;
  const ISO_RE = /^(d|δ)\s*(13c|15n|18o|34s|2h|d|44ca|66zn)|87\s*sr|sr\s*87|c:n|c\/n/i;

  // ------------------------------------------------------------------ statistics tab
  const stats = { loader: null, last: null };
  function buildStatsForm(rows) {
    const nums = numericCols(rows), cats = categoricalCols(rows, nums);
    const isoNums = nums.filter((c) => ISO_RE.test(c.replace(/\s/g, "")) && !/c:n|c\/n/i.test(c));
    const defVars = (isoNums.length ? isoNums : nums).slice(0, 5);
    const groupDef = cats.find((c) => /시기|period|유적|site|집단|group|지역|region|종|species/i.test(c)) || "";
    const xs = defVars.find((c) => /13c/i.test(c)) || defVars[0] || "", ys = defVars.find((c) => /15n/i.test(c)) || defVars[1] || "";
    $("#stats-options").innerHTML = `
      <label data-i18n="variables"></label><div class="checks">${nums.map((c) => `<label><input type="checkbox" name="var" value="${esc(c)}" ${defVars.includes(c) ? "checked" : ""}>${esc(c)}</label>`).join("") || `<span class="muted small" data-i18n="no_data"></span>`}</div>
      <label data-i18n="group"></label><select id="st-group">${opt("", t("none"))}${cats.map((c) => opt(c, c, c === groupDef)).join("")}</select>
      <label data-i18n="xy_plot"></label><div class="row2"><select id="st-x">${nums.map((c) => opt(c, c, c === xs)).join("")}</select><select id="st-y">${nums.map((c) => opt(c, c, c === ys)).join("")}</select></div>
      <div class="row2"><div><label data-i18n="corr_method"></label><select id="st-corr">${opt("pearson", "Pearson")}${opt("spearman", "Spearman")}</select></div>
      <div><label data-i18n="alpha"></label><select id="st-alpha">${opt("0.05", "0.05", true)}${opt("0.01", "0.01")}${opt("0.1", "0.10")}</select></div></div>
      <label class="inline"><input type="checkbox" id="st-pca" checked><span data-i18n="do_pca"></span></label>
      <label class="inline"><input type="checkbox" id="st-ell"><span data-i18n="do_ellipse"></span></label>`;
    applyI18n($("#stats-options"));
  }
  async function runStats() {
    const rows = stats.loader.rows(); const box = $("#stats-results");
    if (!rows.length) { toast(t("err_need_data")); return; }
    const vars = $$('#stats-options input[name="var"]:checked').map((i) => i.value);
    if (!vars.length) { toast(t("err_need_vars")); return; }
    const opts = { vars, group: $("#st-group").value || null, xy: [$("#st-x").value, $("#st-y").value], corr: $("#st-corr").value,
      alpha: Number($("#st-alpha").value), pca: $("#st-pca").checked, ellipse: $("#st-ell").checked, lang: LANG.cur };
    const btn = $("#stats-run"); btn.disabled = true; btn.textContent = t("running");
    const t0 = performance.now();
    try {
      const res = await PY.run("stats", { records: rows, opts });
      stats.last = res; renderResults(box, res, "stats");
      toast(t("done_in", { s: ((performance.now() - t0) / 1000).toFixed(1) }));
    } catch (e) { showError(box, e); } finally { btn.disabled = false; btn.textContent = t("run"); }
  }

  // ------------------------------------------------------------------ isoscape tab
  const iso = { loader: null, last: null, map: null, layers: {}, overlay: null, pts: null, legend: null, basemap: null };
  async function basemapJson() {
    if (iso.basemap) return iso.basemap;
    try { const r = await fetch("../scripts/dietmix/data/basemap_neasia.json"); iso.basemap = r.ok ? await r.json() : null; } catch (e) { iso.basemap = null; }
    return iso.basemap;
  }
  function buildIsoForm(rows) {
    const nums = numericCols(rows), cats = categoricalCols(rows, nums);
    const latC = nums.find((c) => /^(위도|lat|latitude|y)$/i.test(c.trim())) || nums.find((c) => /위도|lat/i.test(c)) || "";
    const lonC = nums.find((c) => /^(경도|lon|lng|long|longitude|x)$/i.test(c.trim())) || nums.find((c) => /경도|lon/i.test(c)) || "";
    const valC = nums.find((c) => c !== latC && c !== lonC && ISO_RE.test(c.replace(/\s/g, ""))) || nums.find((c) => c !== latC && c !== lonC) || "";
    $("#iso-options").innerHTML = `
      <div class="row2"><div><label data-i18n="lat"></label><select id="is-lat">${nums.map((c) => opt(c, c, c === latC)).join("")}</select></div>
      <div><label data-i18n="lon"></label><select id="is-lon">${nums.map((c) => opt(c, c, c === lonC)).join("")}</select></div></div>
      <label data-i18n="value"></label><select id="is-val">${nums.map((c) => opt(c, c, c === valC)).join("")}</select>
      <label data-i18n="subset"></label><div class="row2"><select id="is-scol">${opt("", t("none"))}${cats.map((c) => opt(c)).join("")}</select><select id="is-sval"></select></div>
      <label data-i18n="method"></label><select id="is-method">${opt("ok", t("m_ok"), true)}${opt("uk", t("m_uk"))}${opt("idw", t("m_idw"))}</select>
      <div class="row2"><div><label data-i18n="vg_model"></label><select id="is-model">${opt("auto", t("auto"), true)}${opt("spherical", "spherical")}${opt("exponential", "exponential")}${opt("gaussian", "gaussian")}</select></div>
      <div><label data-i18n="idw_power"></label><input type="number" id="is-pow" value="2" min="0.5" max="5" step="0.5"></div></div>
      <details class="more"><summary data-i18n="manual_vg"></summary><div class="row3">
        <div><label data-i18n="nugget"></label><input type="number" id="is-nug" step="any"></div><div><label data-i18n="sill"></label><input type="number" id="is-sill" step="any"></div><div><label data-i18n="range_km"></label><input type="number" id="is-range" step="any"></div></div></details>
      <div class="row2"><div><label data-i18n="mask"></label><select id="is-mask">${opt("hull", t("mask_hull"), true)}${opt("land", t("mask_land"))}${opt("none", t("mask_none"))}</select></div>
      <div><label data-i18n="buffer"></label><input type="number" id="is-buf" value="50" min="0" step="10"></div></div>
      <div class="row3"><div><label data-i18n="grid_res"></label><select id="is-res">${opt("60", "60")}${opt("120", "120", true)}${opt("200", "200")}</select></div>
      <div><label data-i18n="perms"></label><select id="is-perm">${opt("199", "199")}${opt("499", "499", true)}${opt("999", "999")}</select></div>
      <div><label data-i18n="cmap"></label><select id="is-cmap">${Object.keys(CMAPS).filter((k) => k !== "magma_r").map((k) => opt(k, k, k === "viridis")).join("")}</select></div></div>`;
    applyI18n($("#iso-options"));
    const scol = $("#is-scol"), sval = $("#is-sval");
    const fillVals = () => { const c = scol.value; sval.innerHTML = c ? [...new Set(rows.map((r) => String(r[c]).trim()).filter(Boolean))].map((v) => opt(v)).join("") : ""; sval.disabled = !c; };
    scol.addEventListener("change", fillVals); fillVals();
  }
  function isoOpts() {
    const num = (id) => { const v = $(id).value; return v === "" ? null : Number(v); };
    return { lat: $("#is-lat").value, lon: $("#is-lon").value, value: $("#is-val").value, method: $("#is-method").value, model: $("#is-model").value,
      idw_power: num("#is-pow") || 2, nugget: num("#is-nug"), sill: num("#is-sill"), range_km: num("#is-range"), mask: $("#is-mask").value,
      buffer_km: num("#is-buf") ?? 50, ncols: Number($("#is-res").value), perms: Number($("#is-perm").value), cmap: $("#is-cmap").value, lang: LANG.cur };
  }
  async function runIso() {
    let rows = iso.loader.rows(); const box = $("#iso-results");
    if (!rows.length) { toast(t("err_need_data")); return; }
    const sc = $("#is-scol").value; if (sc) { const sv = $("#is-sval").value; rows = rows.filter((r) => String(r[sc]).trim() === sv); }
    const opts = isoOpts();
    const bm = await basemapJson(); if (bm) opts.basemap = bm;
    const btn = $("#iso-run"); btn.disabled = true; btn.textContent = t("running");
    const t0 = performance.now();
    try {
      const res = await PY.run("isoscape", { records: rows, opts });
      iso.last = res; iso.cmap = opts.cmap; iso.valueCol = opts.value; iso.method = opts.method; renderResults(box, res, "iso"); drawIsoMap(res);
      toast(t("done_in", { s: ((performance.now() - t0) / 1000).toFixed(1) }));
    } catch (e) { showError(box, e); } finally { btn.disabled = false; btn.textContent = t("run"); }
  }
  function lutColor(cm, f) { const s = CMAPS[cm] || CMAPS.viridis; const x = Math.min(1, Math.max(0, f)) * (s.length - 1); const i = Math.min(s.length - 2, Math.floor(x)); const a = hex(s[i]), b = hex(s[i + 1]), w = x - i; return [0, 1, 2].map((k) => Math.round(a[k] + (b[k] - a[k]) * w)); }
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  function ensureMap() {
    if (iso.map) return iso.map;
    const map = L.map("map", { zoomControl: true, attributionControl: true }).setView([36.3, 127.8], 6);
    const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© OpenStreetMap contributors" });
    const topo = L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", { maxZoom: 17, attribution: "© OpenStreetMap contributors, SRTM · © OpenTopoMap (CC-BY-SA)" });
    const bases = { "OpenStreetMap": osm, "OpenTopoMap": topo };
    const key = store.get("wb.vworld");
    if (key) {
      bases["VWorld 기본"] = L.tileLayer(`https://api.vworld.kr/req/wmts/1.0.0/${encodeURIComponent(key)}/Base/{z}/{y}/{x}.png`, { maxZoom: 19, attribution: "© VWorld (국토교통부)" });
      bases["VWorld 영상"] = L.tileLayer(`https://api.vworld.kr/req/wmts/1.0.0/${encodeURIComponent(key)}/Satellite/{z}/{y}/{x}.jpeg`, { maxZoom: 19, attribution: "© VWorld (국토교통부)" });
    }
    osm.addTo(map);
    iso.layerCtl = L.control.layers(bases, {}, { collapsed: true }).addTo(map);
    L.control.scale({ imperial: false }).addTo(map);
    iso.map = map;
    $("#map-controls").innerHTML = `<label><span data-i18n="show"></span> <select id="mp-show">${opt("pred", t("show_pred"))}${opt("se", t("show_se"))}</select></label>
      <label><span data-i18n="opacity"></span> <input type="range" id="mp-op" min="0.1" max="1" step="0.05" value="0.75"></label>
      <label><input type="checkbox" id="mp-pts" checked> <span data-i18n="show_points"></span></label>
      <details class="more" style="margin:0"><summary class="small" data-i18n="vworld_key"></summary><p class="small muted" data-i18n="vworld_hint"></p><input type="text" id="mp-key" value="${esc(key || "")}" style="width:220px"> <button type="button" class="btn tiny" id="mp-keysave">OK</button></details>`;
    applyI18n($("#map-controls"));
    $("#mp-show").addEventListener("change", () => iso.last && drawIsoMap(iso.last));
    $("#mp-op").addEventListener("input", (e) => iso.overlay && iso.overlay.setOpacity(Number(e.target.value)));
    $("#mp-pts").addEventListener("change", (e) => { if (!iso.pts) return; e.target.checked ? iso.pts.addTo(map) : iso.pts.remove(); });
    $("#mp-keysave").addEventListener("click", () => { store.set("wb.vworld", $("#mp-key").value.trim()); toast("VWorld: reload the page to apply / 새로고침하면 적용됩니다"); });
    return map;
  }
  function drawIsoMap(res) {
    const map = ensureMap(); const g = res.data.grid; const which = ($("#mp-show") && $("#mp-show").value === "se" && g.se) ? "se" : "pred";
    const vals = g[which]; const cm = which === "se" ? "magma_r" : (iso.cmap || "viridis");
    let lo = Infinity, hi = -Infinity; for (const v of vals) if (v !== null) { if (v < lo) lo = v; if (v > hi) hi = v; }
    const cv = document.createElement("canvas"); cv.width = g.ncols; cv.height = g.nrows;
    const ctx = cv.getContext("2d"); const img = ctx.createImageData(g.ncols, g.nrows);
    vals.forEach((v, i) => { if (v === null) return; const c = lutColor(cm, (v - lo) / (hi - lo || 1)); img.data.set([c[0], c[1], c[2], 255], i * 4); });
    ctx.putImageData(img, 0, 0);
    if (iso.overlay) iso.overlay.remove();
    iso.overlay = L.imageOverlay(cv.toDataURL(), g.bounds, { opacity: Number(($("#mp-op") || {}).value || 0.75), interactive: false }).addTo(map);
    iso.overlay.getElement && iso.overlay.getElement() && (iso.overlay.getElement().style.imageRendering = "pixelated");
    if (iso.pts) iso.pts.remove();
    const label = res.data.label;
    iso.pts = L.layerGroup(res.data.points.map((p) => L.circleMarker([p.lat, p.lon], { radius: 5, weight: 1, color: "#1a1b1d", fillColor: `rgb(${lutColor(iso.cmap || "viridis", (p.v - g.vmin) / (g.vmax - g.vmin || 1)).join(",")})`, fillOpacity: 1 })
      .bindPopup(`<b>${esc(label)}</b>: ${p.v.toFixed(3)}<br>${LANG.cur === "en" ? "LOO residual" : "LOO 잔차"}: ${p.res.toFixed(3)}<br>${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}<br><a href="https://earth.google.com/web/@${p.lat},${p.lon},300a,20000d,35y,0h,0t,0r" target="_blank" rel="noopener">${t("open_earth")}</a>`)));
    if (!$("#mp-pts") || $("#mp-pts").checked) iso.pts.addTo(map);
    if (iso.legend) iso.legend.remove();
    iso.legend = L.control({ position: "bottomright" });
    iso.legend.onAdd = () => { const d = L.DomUtil.create("div", "legend"); const st = CMAPS[cm]; d.innerHTML = `<b>${esc(which === "se" ? t("show_se") : label)}</b><div class="bar" style="background:linear-gradient(90deg,${st.join(",")})"></div><div class="ends"><span>${lo.toFixed(2)}</span><span>${hi.toFixed(2)}</span></div>`; return d; };
    iso.legend.addTo(map);
    map.fitBounds(g.bounds, { padding: [10, 10] });
    setTimeout(() => map.invalidateSize(), 50);
    // downloads
    const base = ((iso.valueCol || "isoscape") + "_" + (iso.method || "")).replace(/[^\w.-]+/g, "_").replace(/_+$/, "");
    const dl = $("#map-downloads");
    dl.innerHTML = `<button class="btn tiny" data-d="asc" data-i18n="dl_asc"></button>${res.data.asc_se ? `<button class="btn tiny" data-d="ascse" data-i18n="dl_asc_se"></button>` : ""}<button class="btn tiny" data-d="prj" data-i18n="dl_prj"></button><button class="btn tiny" data-d="pts" data-i18n="dl_points"></button><button class="btn tiny" data-d="kml" data-i18n="dl_kml"></button><button class="btn tiny" data-d="gj" data-i18n="dl_geojson"></button>`;
    applyI18n(dl);
    const pts = res.data.points;
    const act = {
      asc: () => download(`${base}_pred.asc`, res.data.asc, "text/plain"),
      ascse: () => download(`${base}_se.asc`, res.data.asc_se, "text/plain"),
      prj: () => download(`${base}_pred.prj`, res.data.prj, "text/plain"),
      pts: () => download(`${base}_points.csv`, "﻿lat,lon,value,loo_residual\n" + pts.map((p) => [p.lat, p.lon, p.v, p.res].join(",")).join("\n"), "text/csv"),
      kml: () => download(`${base}_points.kml`, toKml(pts, label), "application/vnd.google-earth.kml+xml"),
      gj: () => download(`${base}_points.geojson`, JSON.stringify({ type: "FeatureCollection", features: pts.map((p) => ({ type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] }, properties: { value: p.v, loo_residual: p.res } })) }), "application/geo+json"),
    };
    $$("[data-d]", dl).forEach((b) => b.addEventListener("click", act[b.dataset.d]));
  }
  function toKml(pts, label) {
    const x = (s) => String(s).replace(/[<&>]/g, (c) => ({ "<": "&lt;", "&": "&amp;", ">": "&gt;" }[c]));
    return `<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>${x(label)}</name>\n` +
      pts.map((p, i) => `<Placemark><name>${i + 1}: ${p.v.toFixed(2)}</name><description>${x(label)} = ${p.v}; LOO residual = ${p.res.toFixed(3)}</description><Point><coordinates>${p.lon},${p.lat},0</coordinates></Point></Placemark>`).join("\n") +
      `\n</Document></kml>\n`;
  }

  // ------------------------------------------------------------------ registry
  async function loadRegistry() {
    const box = $("#registry-list");
    try {
      const r = await fetch("registry/index.json"); const reg = await r.json();
      box.innerHTML = reg.datasets.map((d) => `<div class="card reg"><h3>${esc(d.title[LANG.cur] || d.title.ko)} ${d.synthetic ? `<span class="badge" data-i18n="synthetic"></span>` : ""}</h3>
        <p>${esc(d.description[LANG.cur] || d.description.ko)}</p>
        <div class="kv"><b data-i18n="type"></b>: ${esc(d.module)} · <b data-i18n="n_samples"></b>: ${d.n} · <b data-i18n="region"></b>: ${esc(d.region)} · <b data-i18n="period"></b>: ${esc(d.period)}</div>
        <div class="kv"><b data-i18n="source"></b>: ${esc(d.source)}</div><div class="kv"><b data-i18n="license"></b>: ${esc(d.license)}</div>
        <div class="btnrow"><button class="btn tiny primary" data-use="${esc(d.id)}" data-i18n="use_in"></button><a class="btn tiny" href="${esc(d.file)}" download data-i18n="get_example"></a></div></div>`).join("");
      applyI18n(box);
      $$("[data-use]", box).forEach((b) => b.addEventListener("click", async () => {
        const d = reg.datasets.find((x) => x.id === b.dataset.use);
        const target = d.module === "isoscape" ? "iso" : "stats";
        location.hash = target; await (target === "iso" ? iso.loader : stats.loader).loadUrl(d.file, d.title[LANG.cur] || d.title.ko);
      }));
    } catch (e) { box.innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
  }

  // ------------------------------------------------------------------ tabs, language, boot
  function showTab(name) {
    if (!$(`#tab-${name}`)) name = "home";
    $$(".tab").forEach((s) => { s.hidden = s.id !== `tab-${name}`; });
    $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === name)));
    if (name === "stats" || name === "iso") PY.init().catch((e) => toast(e.message));
    if (name === "iso") { ensureMap(); setTimeout(() => iso.map.invalidateSize(), 60); }
    if (name === "registry" && !loadRegistry.done) { loadRegistry.done = true; loadRegistry(); }
    window.scrollTo({ top: 0 });
  }
  function setLang(l) {
    LANG.cur = l; store.set("wb.lang", l);
    $$(".seg button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === l)));
    applyI18n();
    if (stats.loader && stats.loader.rows().length) buildStatsForm(stats.loader.rows());
    if (iso.loader && iso.loader.rows().length) buildIsoForm(iso.loader.rows());
    if (loadRegistry.done) loadRegistry();
    PY.set(PY.state);
    toast(t("lang_note"));
  }
  function boot() {
    $$(".seg button").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
    $$(".tabs button").forEach((b) => b.addEventListener("click", () => { location.hash = b.dataset.tab; }));
    window.addEventListener("hashchange", () => showTab(location.hash.slice(1)));
    stats.loader = new Loader($("#stats-loader"), { example: "examples/stats_example.xlsx" });
    stats.loader.onchange = buildStatsForm;
    iso.loader = new Loader($("#iso-loader"), { example: "examples/isoscape_example.xlsx" });
    iso.loader.onchange = buildIsoForm;
    $("#stats-run").addEventListener("click", runStats);
    $("#iso-run").addEventListener("click", runIso);
    $$(".seg button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === LANG.cur)));
    applyI18n();
    showTab(location.hash.slice(1) || "home");
  }
  document.addEventListener("DOMContentLoaded", boot);
  window.WB = { PY, stats, iso };
})();
