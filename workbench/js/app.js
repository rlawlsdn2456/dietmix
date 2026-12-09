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
      parts.push(`<div class="fig" data-fig="${esc(f.key || prefix + "_" + k)}"><h3>${esc(f.title)}</h3><div class="svgbox">${f.svg}</div>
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
      const figKey = el.dataset.fig;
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
  const stats = { loader: null, last: null, prof: null, rows: [] };
  const chk = (id, on, label, badge) => `<label class="inline"><input type="checkbox" id="${id}" ${on ? "checked" : ""}><span>${esc(label)}</span>${badge ? `<span class="badge rec">${esc(t("rec_badge"))}</span>` : ""}</label>`;
  const sel = (id, items, cur, blank) => `<select id="${id}">${blank ? opt("", blank, !cur) : ""}${items.map(([v, l]) => opt(v, l, v === cur)).join("")}</select>`;

  async function profileStats(sampleType) {
    const rows = stats.loader.rows(); stats.rows = rows;
    if (!rows.length) return;
    $("#stats-options").innerHTML = `<p class="muted small">${esc(t("profiling"))}</p>`;
    $("#stats-rec").innerHTML = "";
    try {
      const P = await PY.run("profile", { records: rows, opts: { sheet: stats.loader.sheet || "", sample_type: sampleType || null, lang: LANG.cur } });
      stats.prof = P; buildStatsForm(P, null);
    } catch (e) { $("#stats-options").innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }

  function renderRec(P) {
    const icon = { rec: "✓", info: "ℹ", warn: "!" };
    $("#stats-rec").innerHTML = `<div class="reccard"><h3>${esc(t("rec_title"))}</h3><p class="small muted">${esc(t("rec_lead"))}</p><ul>${P.recommendations.map((r) =>
      `<li class="rec-${r.level}"><b><span class="ic">${icon[r.level] || "•"}</span>${esc(r.title)}</b><br><span class="small">${esc(r.why)}</span></li>`).join("")}</ul>
      <button type="button" class="btn tiny" id="rec-reset">${esc(t("rec_apply"))}</button></div>`;
    $("#rec-reset").addEventListener("click", () => buildStatsForm(P, null));
  }

  function buildStatsForm(P, S) {
    const pr = S || Object.assign({ sample_type: P.sample_type, mapping: P.mapping, filters: P.filters }, P.preset);
    const recKeys = new Set(P.recommendations.filter((r) => r.level === "rec").map((r) => r.key));
    const cols = P.columns.map((c) => c.name), nums = P.columns.filter((c) => c.kind === "num").map((c) => c.name);
    const colInfo = Object.fromEntries(P.columns.map((c) => [c.name, c]));
    const roleOf = (k) => P.roles.find((r) => r.key === k);
    const mapped = P.roles.filter((r) => pr.mapping[r.key]);
    const catRoles = mapped.filter((r) => { const c = colInfo[pr.mapping[r.key]]; return c && c.n_unique >= 2 && c.n_unique <= 40; });
    const numRoles = mapped.filter((r) => colInfo[pr.mapping[r.key]] && colInfo[pr.mapping[r.key]].kind === "num");
    const roleItems = (list) => list.map((r) => [r.key, `${r.label} (${pr.mapping[r.key]})`]);
    const isoNums = nums.filter((c) => colInfo[c].isotope);
    const filters = (pr.filters || []).concat([{ col: "", values: [] }]).slice(0, 3);
    const tw = pr.twoway || [], ch = pr.chi || [], qc = pr.qc || { col: P.qc_col || "", min: 2.9, max: 3.6 };
    const off = pr.offset || [], lm = pr.lmwl || [];
    const special = ["human", "animal"].includes(pr.sample_type) || pr.offset || pr.lmwl || pr.c3c4 || pr.qc;
    $("#stats-options").innerHTML = `
      <label>${esc(t("sample_type"))} <span class="muted small">(${esc(t("detected"))}: ${esc((P.sample_types.find((x) => x.key === P.detected_type) || {}).label || "")})</span></label>
      ${sel("st-type", P.sample_types.map((x) => [x.key, x.label]), pr.sample_type)}
      <details class="more" open><summary>${esc(t("roles_title"))}</summary><p class="small muted">${esc(t("roles_hint"))}</p>
        <div class="roles">${P.roles.map((r) => `<label>${esc(r.label)}</label>${sel("st-role-" + r.key, cols.map((c) => [c, c]), pr.mapping[r.key] || "", t("none"))}`).join("")}</div></details>
      <details class="more" ${(pr.filters || []).length ? "open" : ""}><summary>${esc(t("filters"))}${recKeys.has("filter") ? ` <span class="badge rec">${esc(t("rec_badge"))}</span>` : ""}</summary>
        ${filters.map((f, i) => `<div class="flt" data-i="${i}">${sel("st-fcol-" + i, cols.filter((c) => colInfo[c].n_unique <= 60).map((c) => [c, c]), f.col, t("none"))}
          <div class="checks" id="st-fval-${i}">${f.col ? (colInfo[f.col].levels || []).map((v) => `<label><input type="checkbox" value="${esc(v)}" ${f.values.includes(v) ? "checked" : ""}>${esc(v)}</label>`).join("") : ""}</div></div>`).join("")}</details>
      <label>${esc(t("variables"))}</label><div class="checks">${nums.map((c) => `<label><input type="checkbox" name="var" value="${esc(c)}" ${pr.vars.includes(c) ? "checked" : ""}>${esc(c)}</label>`).join("")}</div>
      <h3 class="sub">${esc(t("analyses"))}</h3>
      ${chk("st-desc", pr.desc !== false, t("a_desc"))}
      ${chk("st-compare", pr.compare !== false && catRoles.length, t("a_compare"), recKeys.has("compare"))}
      <div class="indent"><span class="small muted">${esc(t("factors"))}</span><div class="checks">${catRoles.map((r) => `<label><input type="checkbox" name="factor" value="${r.key}" ${(pr.factors || []).includes(r.key) ? "checked" : ""}>${esc(r.label)}</label>`).join("") || `<span class="small muted">–</span>`}</div>
        ${chk("st-posthoc", pr.posthoc !== false, t("a_posthoc"))}</div>
      ${chk("st-tw", !!pr.twoway, t("a_twoway"), recKeys.has("twoway"))}
      <div class="indent row2">${sel("st-tw-a", roleItems(catRoles), tw[0])}${sel("st-tw-b", roleItems(catRoles), tw[1] || (catRoles[1] || {}).key)}</div>
      ${chk("st-chi", !!pr.chi, t("a_chi"), recKeys.has("chi"))}
      <div class="indent row2">${sel("st-chi-a", roleItems(catRoles), ch[0])}${sel("st-chi-b", roleItems(catRoles), ch[1] || (catRoles[1] || {}).key)}</div>
      ${chk("st-reg", !!pr.regress, t("a_regress"), recKeys.has("regress"))}
      <div class="indent">${sel("st-reg-x", roleItems(numRoles).concat(nums.filter((c) => !isoNums.includes(c) && !numRoles.some((r) => pr.mapping[r.key] === c)).map((c) => [c, c])), pr.regress)}</div>
      ${chk("st-corr", pr.corr !== false, t("a_corr"), recKeys.has("corr"))}
      <div class="indent">${sel("st-corr-m", [["pearson", "Pearson"], ["spearman", "Spearman"]], pr.corr_method || "pearson")}</div>
      ${chk("st-pca", !!pr.pca, t("a_pca"), recKeys.has("pca"))}
      ${chk("st-niche", !!pr.niche, t("a_niche"), recKeys.has("niche"))}
      ${chk("st-out", pr.outliers !== false, t("a_outliers"))}
      <label>${esc(t("a_xy"))}</label><div class="row2">${sel("st-x", nums.map((c) => [c, c]), (pr.xy || [])[0])}${sel("st-y", nums.map((c) => [c, c]), (pr.xy || [])[1] || nums[1])}</div>
      ${chk("st-ell", pr.ellipse !== false, t("do_ellipse"))}
      <label>${esc(t("color_by"))}</label>${sel("st-color", roleItems(catRoles), pr.color_by || "", t("none"))}
      <details class="more" ${special ? "open" : ""}><summary>${esc(t("more_analyses"))}</summary>
        ${chk("st-qc", !!pr.qc, t("a_qc"), recKeys.has("qc"))}
        <div class="indent row3">${sel("st-qc-col", nums.map((c) => [c, c]), qc.col, t("none"))}<input type="number" id="st-qc-min" step="0.1" value="${qc.min}"><input type="number" id="st-qc-max" step="0.1" value="${qc.max}"></div>
        ${chk("st-off", !!pr.offset, t("a_offset"), recKeys.has("offset"))}
        <div class="indent row2">${sel("st-off-a", nums.map((c) => [c, c]), off[0] || "", t("choose"))}${sel("st-off-b", nums.map((c) => [c, c]), off[1] || "", t("choose"))}</div>
        ${chk("st-lmwl", !!pr.lmwl, t("a_lmwl"), recKeys.has("lmwl"))}
        <div class="indent row2">${sel("st-lmwl-o", nums.map((c) => [c, c]), lm[0] || "", t("choose"))}${sel("st-lmwl-h", nums.map((c) => [c, c]), lm[1] || "", t("choose"))}</div>
        ${chk("st-c34", !!pr.c3c4, t("a_c3c4"), recKeys.has("c3c4"))}
        <div class="indent">${sel("st-c34-col", nums.map((c) => [c, c]), pr.c3c4 || "", t("choose"))}</div></details>
      <label>${esc(t("alpha"))}</label>${sel("st-alpha", [["0.05", "0.05"], ["0.01", "0.01"], ["0.1", "0.10"]], String(pr.alpha || "0.05"))}`;
    const root = $("#stats-options");
    $("#st-type").addEventListener("change", (e) => profileStats(e.target.value));
    $$('[id^="st-role-"]', root).forEach((s) => s.addEventListener("change", () => buildStatsForm(P, statsState())));
    $$('[id^="st-fcol-"]', root).forEach((s) => s.addEventListener("change", () => buildStatsForm(P, statsState())));
    renderRec(P);
  }

  function statsState() {
    const P = stats.prof, v = (id) => { const e = $("#" + id); return e ? e.value : ""; }, on = (id) => { const e = $("#" + id); return !!(e && e.checked); };
    const mapping = {};
    P.roles.forEach((r) => { mapping[r.key] = v("st-role-" + r.key) || null; });
    const filters = [0, 1, 2].map((i) => ({ col: v("st-fcol-" + i), values: $$(`#st-fval-${i} input:checked`).map((x) => x.value) })).filter((f) => f.col);
    return {
      sample_type: v("st-type"), mapping, filters,
      vars: $$('#stats-options input[name="var"]:checked').map((i) => i.value),
      desc: on("st-desc"), compare: on("st-compare"), factors: $$('#stats-options input[name="factor"]:checked').map((i) => i.value), posthoc: on("st-posthoc"),
      twoway: on("st-tw") && v("st-tw-a") && v("st-tw-b") ? [v("st-tw-a"), v("st-tw-b")] : null,
      chi: on("st-chi") && v("st-chi-a") && v("st-chi-b") ? [v("st-chi-a"), v("st-chi-b")] : null,
      regress: on("st-reg") ? v("st-reg-x") || null : null,
      corr: on("st-corr"), corr_method: v("st-corr-m"), pca: on("st-pca"), niche: on("st-niche"), outliers: on("st-out"),
      xy: [v("st-x"), v("st-y")], ellipse: on("st-ell"), color_by: v("st-color") || null,
      qc: on("st-qc") && v("st-qc-col") ? { col: v("st-qc-col"), min: Number(v("st-qc-min")), max: Number(v("st-qc-max")) } : null,
      offset: on("st-off") && v("st-off-a") && v("st-off-b") ? [v("st-off-a"), v("st-off-b")] : null,
      lmwl: on("st-lmwl") && v("st-lmwl-o") && v("st-lmwl-h") ? [v("st-lmwl-o"), v("st-lmwl-h")] : null,
      c3c4: on("st-c34") ? v("st-c34-col") || null : null, alpha: Number(v("st-alpha") || 0.05),
    };
  }

  async function runStats() {
    const rows = stats.loader.rows(); const box = $("#stats-out");
    if (!rows.length || !stats.prof) { toast(t("err_need_data")); return; }
    const S = statsState();
    if (!S.vars.length) { toast(t("err_need_vars")); return; }
    const opts = Object.assign({}, S, { roles: S.mapping, id_col: stats.prof.id_col, lang: LANG.cur });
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
  const ISO_KEYS = ["auto", "d18O_water", "d18O_carb", "d18O_phos", "d13C_coll", "d13C_carb", "d15N_coll", "d34S_coll", "d2H_water", "sr", "other"];
  function guessIso(c) {
    const s = String(c || "").toLowerCase().replace(/\s/g, "");
    if (/87sr|sr87/.test(s)) return "sr";
    const carb = /carb|탄산|apatite|enamel|법랑|인회석|vpdb/.test(s), phos = /phos|인산/.test(s);
    if (/18o/.test(s)) return carb ? "d18O_carb" : phos ? "d18O_phos" : "d18O_water";
    if (/13c/.test(s)) return /carb|탄산|apatite|enamel|법랑|인회석/.test(s) ? "d13C_carb" : "d13C_coll";
    if (/15n/.test(s)) return "d15N_coll";
    if (/34s/.test(s)) return "d34S_coll";
    if (/2h|^dd|^δd/.test(s)) return "d2H_water";
    return "other";
  }
  function buildIsoForm(rows, colsIn) {
    const cols = colsIn || (rows.length ? Object.keys(rows[0]) : []);
    const filled = (c) => rows.some((r) => String(r[c] ?? "").trim() !== "");
    const nums = numericCols(rows).concat(cols.filter((c) => !filled(c) && ISO_RE.test(c.replace(/\s/g, ""))));
    const cats = categoricalCols(rows, nums);
    const latC = cols.find((c) => /^(위도|lat|latitude|y)$/i.test(c.trim())) || cols.find((c) => /위도|lat/i.test(c)) || "";
    const lonC = cols.find((c) => /^(경도|lon|lng|long|longitude|x)$/i.test(c.trim())) || cols.find((c) => /경도|lon/i.test(c)) || "";
    const gpsC = cols.find((c) => /gps|좌표|coord/i.test(c)) || "";
    const mode = latC && lonC ? "two" : gpsC ? "gps" : "two";
    const valC = nums.find((c) => c !== latC && c !== lonC && ISO_RE.test(c.replace(/\s/g, ""))) || nums.find((c) => c !== latC && c !== lonC) || "";
    $("#iso-options").innerHTML = `
      <label data-i18n="coord_mode"></label><select id="is-cmode">${opt("two", t("coord_two"), mode === "two")}${opt("gps", t("coord_gps"), mode === "gps")}</select>
      <div id="is-two" class="row2"><div><label data-i18n="lat"></label><select id="is-lat">${cols.map((c) => opt(c, c, c === latC)).join("")}</select></div>
      <div><label data-i18n="lon"></label><select id="is-lon">${cols.map((c) => opt(c, c, c === lonC)).join("")}</select></div></div>
      <div id="is-gpsbox"><label data-i18n="gps_col"></label><select id="is-gps">${cols.map((c) => opt(c, c, c === gpsC)).join("")}</select></div>
      <p class="small muted" data-i18n="gps_hint"></p>
      <label data-i18n="value"></label><select id="is-val">${nums.map((c) => opt(c, c, c === valC)).join("")}</select>
      <div class="row2"><div><label data-i18n="iso_isotope"></label><select id="is-iso">${ISO_KEYS.map((k) => opt(k, t("iso_" + k), k === "auto")).join("")}</select></div>
      <div id="is-convbox"><label data-i18n="iso_convert"></label><select id="is-conv"></select></div></div>
      <p class="small muted" id="is-isonote"></p>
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
    const cm = () => { const g = $("#is-cmode").value === "gps"; $("#is-two").hidden = g; $("#is-gpsbox").hidden = !g; };
    $("#is-cmode").addEventListener("change", cm); cm();
    const isoUpd = () => {
      const k = $("#is-iso").value === "auto" ? guessIso($("#is-val").value) : $("#is-iso").value;
      const conv = k === "d18O_carb" ? ["", "carb_vsmow", "carb_dw"] : k === "d18O_phos" ? ["", "phos_dw"] : [""];
      $("#is-conv").innerHTML = conv.map((c) => opt(c, t(c ? "conv_" + c : "conv_none"))).join("");
      $("#is-convbox").hidden = conv.length < 2;
      $("#is-isonote").textContent = $("#is-iso").value === "auto" ? `→ ${t("iso_" + k)}` : "";
    };
    $("#is-iso").addEventListener("change", isoUpd); $("#is-val").addEventListener("change", isoUpd); isoUpd();
  }
  function isoOpts() {
    const num = (id) => { const v = $(id).value; return v === "" ? null : Number(v); };
    const gps = $("#is-cmode").value === "gps";
    return { lat: gps ? null : $("#is-lat").value, lon: gps ? null : $("#is-lon").value, gps: gps ? $("#is-gps").value : null,
      value: $("#is-val").value, isotope: $("#is-iso").value, convert: $("#is-conv").value || null, method: $("#is-method").value, model: $("#is-model").value,
      idw_power: num("#is-pow") || 2, nugget: num("#is-nug"), sill: num("#is-sill"), range_km: num("#is-range"), mask: $("#is-mask").value,
      buffer_km: num("#is-buf") ?? 50, ncols: Number($("#is-res").value), perms: Number($("#is-perm").value), cmap: $("#is-cmap").value, lang: LANG.cur };
  }
  async function runIso() {
    let rows = iso.ed.records(); const box = $("#iso-results");
    if (!rows.length) { toast(t("err_need_data")); return; }
    const sc = $("#is-scol").value; if (sc) { const sv = $("#is-sval").value; rows = rows.filter((r) => String(r[sc]).trim() === sv); }
    const opts = isoOpts();
    const btn = $("#iso-run"); btn.disabled = true; btn.textContent = t("running");
    const t0 = performance.now();
    try {
      const bm = await basemapJson(); if (bm) opts.basemap = bm;
      const res = await PY.run("isoscape", { records: rows, opts });
      iso.last = res; iso.cmap = opts.cmap; iso.valueCol = opts.value; iso.method = opts.method; renderResults(box, res, "iso"); drawIsoMap(res);
      toast(t("done_in", { s: ((performance.now() - t0) / 1000).toFixed(1) }));
    } catch (e) { showError(box, e); } finally { btn.disabled = false; btn.textContent = t("run"); }
  }
  // ------------------------------------------------------------------ data table editor and location picking
  const ED_TEMPLATE = ["지점ID", "유적", "위도", "경도", "시료유형", "d13C_콜라겐", "d15N_콜라겐", "d13C_탄산염", "d18O_탄산염_VPDB", "87Sr/86Sr", "d18O", "비고"];
  const { parseCoord, parseLocation, fmtDeg } = window.WBEditor;
  const llOK = (a, b) => (Number.isFinite(a) && Number.isFinite(b) && Math.abs(a) <= 90 && Math.abs(b) <= 180 ? { lat: a, lon: b } : null);

  function setupEditor() {
    const card = $("#iso-editor-card");
    card.innerHTML = `
      <div class="edhead"><h3 data-i18n="ed_title"></h3><span class="small muted" id="ed-count"></span></div>
      <p class="small muted" data-i18n="ed_lead"></p>
      <div class="btnrow edtools">
        <button type="button" class="btn tiny" id="ed-addrow" data-i18n="ed_add_row"></button>
        <button type="button" class="btn tiny" id="ed-addcol" data-i18n="ed_add_col"></button>
        <button type="button" class="btn tiny primary" id="ed-pick" aria-pressed="false" data-i18n="ed_pick"></button>
        <button type="button" class="btn tiny" id="ed-new" data-i18n="ed_new"></button>
        <button type="button" class="btn tiny" id="ed-xlsx" data-i18n="ed_xlsx"></button>
        <button type="button" class="btn tiny" id="ed-csv" data-i18n="ed_csv"></button>
        <button type="button" class="btn tiny" id="ed-restore" hidden><span data-i18n="ed_restore"></span> <span id="ed-restore-n"></span></button>
      </div>
      <div class="edloc">
        <form class="inline2" id="ed-paste-f"><input id="ed-paste" data-i18n-ph="ed_paste_ph" autocomplete="off"><button type="submit" class="btn tiny" data-i18n="ed_add"></button></form>
        <form class="inline2" id="ed-q-f"><input id="ed-q" data-i18n-ph="ed_search_ph" autocomplete="off"><button type="submit" class="btn tiny" data-i18n="ed_search"></button></form>
        <div id="ed-results" class="edres"></div>
        <p class="small muted"><span data-i18n="ed_gmaps_hint"></span> <a href="https://www.google.com/maps" target="_blank" rel="noopener" id="ed-gmaps" data-i18n="ed_gmaps"></a> · <span data-i18n="ed_drag"></span></p>
      </div>
      <div class="edwrap" id="ed-table"></div>`;
    applyI18n(card);
    iso.ed = new WBEditor.TableEditor($("#ed-table"), { t, storageKey: "wb.iso.table", onchange: onEdChange, onselect: onEdSelect });
    const saved = iso.ed.saved();
    iso.ed.setData(ED_TEMPLATE, [], "init");
    if (saved && saved.rows.some((r) => r.some((v) => String(v).trim() !== ""))) {
      const b = $("#ed-restore"); b.hidden = false;
      $("#ed-restore-n").textContent = `(${saved.rows.length})`; applyI18n(b);
      b.addEventListener("click", () => { iso.ed.setData(saved.cols, saved.rows); b.hidden = true; toast(t("ed_restored")); });
    }
    $("#ed-addrow").addEventListener("click", () => { iso.ed.addRow(null, true); const inp = $(`#ed-table tr[data-r="${iso.ed.rows.length - 1}"] input`); if (inp) inp.focus(); });
    $("#ed-addcol").addEventListener("click", () => { const n = prompt(t("ed_col_name")); if (n) iso.ed.addCol(n); });
    $("#ed-new").addEventListener("click", () => { if (iso.ed.nonEmptyCount() && !confirm(t("ed_confirm_new"))) return; iso.ed.setData(ED_TEMPLATE, []); });
    $("#ed-pick").addEventListener("click", () => setPicking(!iso.picking));
    $("#ed-xlsx").addEventListener("click", () => {
      const aoa = [iso.ed.cols].concat(iso.ed.rows.map((r) => r.map((v) => (/^\s*[-+]?(\d+\.?\d*|\.\d+)\s*$/.test(v) ? Number(v) : v))));
      const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(aoa), "데이터"); XLSX.writeFile(wb, "isoscape_data.xlsx");
    });
    $("#ed-csv").addEventListener("click", () => {
      const q = (v) => (/[",\n]/.test(v) ? `"${String(v).replace(/"/g, '""')}"` : v);
      download("isoscape_data.csv", "﻿" + [iso.ed.cols].concat(iso.ed.rows).map((r) => r.map(q).join(",")).join("\n"), "text/csv");
    });
    $("#ed-paste-f").addEventListener("submit", (e) => {
      e.preventDefault();
      const ll = parseLocation($("#ed-paste").value);
      if (ll && ll.short) { toast(t("ed_short")); return; }
      if (!ll) { toast(t("ed_bad")); return; }
      addLocation(ll.lat, ll.lon); $("#ed-paste").value = "";
      if (iso.map) iso.map.setView([ll.lat, ll.lon], Math.max(iso.map.getZoom(), 12));
    });
    $("#ed-q-f").addEventListener("submit", (e) => { e.preventDefault(); searchPlace($("#ed-q").value); });
    $("#ed-gmaps").addEventListener("click", (e) => {
      if (!iso.map) return;
      e.preventDefault(); const c = iso.map.getCenter();
      window.open(`https://www.google.com/maps/@${c.lat.toFixed(5)},${c.lng.toFixed(5)},${iso.map.getZoom()}z`, "_blank", "noopener");
    });
  }

  function setPicking(on) {
    iso.picking = on; const b = $("#ed-pick");
    b.setAttribute("aria-pressed", String(on)); b.dataset.i18n = on ? "ed_picking" : "ed_pick"; b.textContent = t(b.dataset.i18n);
    if (iso.map) iso.map.getContainer().classList.toggle("picking", on);
    if (on && iso.map) iso.map.getContainer().scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function coordSpec(create) {
    const cols = iso.ed.cols, has = (c) => c && cols.includes(c);
    if ($("#is-cmode")) {
      if ($("#is-cmode").value === "gps" && has($("#is-gps").value)) return { gps: $("#is-gps").value };
      if ($("#is-cmode").value === "two" && has($("#is-lat").value) && has($("#is-lon").value) && $("#is-lat").value !== $("#is-lon").value) return { lat: $("#is-lat").value, lon: $("#is-lon").value };
    }
    const lat = cols.find((c) => /^(위도|lat|latitude)$/i.test(c.trim())) || cols.find((c) => /위도|lat/i.test(c));
    const lon = cols.find((c) => /^(경도|lon|lng|longitude)$/i.test(c.trim())) || cols.find((c) => /경도|lon/i.test(c));
    if (lat && lon) return { lat, lon };
    const gps = cols.find((c) => /gps|좌표|coord/i.test(c));
    if (gps) return { gps };
    if (!create) return null;
    iso.ed.ensureCol("위도"); iso.ed.ensureCol("경도");
    return { lat: "위도", lon: "경도" };
  }
  function rowLL(i, spec) {
    spec = spec || coordSpec();
    if (!spec) return null;
    if (spec.gps) { const ll = parseLocation(iso.ed.get(i, spec.gps)); return ll && !ll.short ? ll : null; }
    return llOK(parseCoord(iso.ed.get(i, spec.lat)), parseCoord(iso.ed.get(i, spec.lon)));
  }
  function writeLL(i, lat, lon) {
    const spec = coordSpec(true);
    if (spec.gps) iso.ed.setCell(i, spec.gps, `${fmtDeg(lat)}, ${fmtDeg(lon)}`);
    else { iso.ed.setCell(i, spec.lat, fmtDeg(lat), true); iso.ed.setCell(i, spec.lon, fmtDeg(lon)); }
  }
  const nameCol = () => iso.ed.cols.find((c) => /유적|site|지점명|장소|place|name/i.test(c) && !/id$|번호/i.test(c));
  const idCol = () => iso.ed.cols.find((c) => /(^|[^a-z])id$|번호|지점id/i.test(c));
  function rowLabel(i) {
    const n = nameCol(), d = idCol();
    return [d && iso.ed.get(i, d), n && iso.ed.get(i, n)].filter(Boolean).join(" · ") || `#${i + 1}`;
  }
  function addLocation(lat, lon, name) {
    const spec = coordSpec(true);
    let i = iso.ed.sel;
    if (!(i >= 0 && i < iso.ed.rows.length && !rowLL(i, spec))) i = iso.ed.addRow(null, true);
    writeLL(i, lat, lon);
    const d = idCol(); if (d && !iso.ed.get(i, d)) iso.ed.setCell(i, d, `S${String(i + 1).padStart(3, "0")}`, true);
    const n = nameCol(); if (name && n && !iso.ed.get(i, n)) iso.ed.setCell(i, n, name, true);
    iso.ed.select(i, true);
    toast(`${t("ed_added")} #${i + 1}: ${fmtDeg(lat)}, ${fmtDeg(lon)}`);
  }

  function edIcon(sel) { return L.divIcon({ className: "edpin" + (sel ? " sel" : ""), iconSize: [14, 14], iconAnchor: [7, 7] }); }
  function drawEdPoints() {
    if (!iso.map || !iso.edLayer || !iso.ed) return;
    iso.edLayer.clearLayers(); iso.edMarkers = {};
    const spec = coordSpec();
    if (!spec) return;
    iso.ed.rows.forEach((_, i) => {
      const ll = rowLL(i, spec); if (!ll) return;
      const m = L.marker([ll.lat, ll.lon], { draggable: true, icon: edIcon(i === iso.ed.sel), keyboard: false, title: rowLabel(i) });
      m.on("dragend", (ev) => { const p = ev.target.getLatLng(); writeLL(i, p.lat, p.lng); iso.ed.select(i, true); });
      m.on("click", () => {
        iso.ed.select(i, true);
        const p = m.getLatLng();
        m.bindPopup(`<b>${esc(rowLabel(i))}</b><br>${fmtDeg(p.lat)}, ${fmtDeg(p.lng)}<br><a href="https://www.google.com/maps/search/?api=1&query=${p.lat},${p.lng}" target="_blank" rel="noopener">${esc(t("ed_gmaps_pt"))}</a> · <a href="https://earth.google.com/web/@${p.lat},${p.lng},300a,20000d,35y,0h,0t,0r" target="_blank" rel="noopener">${esc(t("open_earth"))}</a>`).openPopup();
      });
      m.addTo(iso.edLayer); iso.edMarkers[i] = m;
    });
  }
  function onEdSelect(i) {
    if (!iso.edMarkers) return;
    if (iso.edPrevSel !== undefined && iso.edMarkers[iso.edPrevSel]) iso.edMarkers[iso.edPrevSel].setIcon(edIcon(false));
    if (iso.edMarkers[i]) iso.edMarkers[i].setIcon(edIcon(true));
    iso.edPrevSel = i;
  }
  function edSignature(recs) {
    const nums = numericCols(recs), cats = categoricalCols(recs, nums);
    return JSON.stringify([iso.ed.cols, nums, cats.map((c) => [c, [...new Set(recs.map((r) => String(r[c]).trim()))].slice(0, 80)])]);
  }
  function rebuildIsoForm() {
    const keep = $$("#iso-options select, #iso-options input").map((e) => [e.id, e.type === "checkbox" ? e.checked : e.value]);
    const recs = iso.ed.records();
    buildIsoForm(recs, iso.ed.cols);
    iso.sig = edSignature(recs);
    for (const [id, v] of keep) {
      const e = document.getElementById(id); if (!e) continue;
      if (e.type === "checkbox") e.checked = v;
      else if (e.tagName === "SELECT") { if ([...e.options].some((o) => o.value === v)) { e.value = v; e.dispatchEvent(new Event("change")); } }
      else e.value = v;
    }
  }
  function onEdChange(kind) {
    $("#ed-count").textContent = t("ed_rows", { n: iso.ed.nonEmptyCount() });
    if (kind === "structure" || kind === "init" || !$("#iso-options select")) rebuildIsoForm();
    else if (edSignature(iso.ed.records()) !== iso.sig) rebuildIsoForm();
    drawEdPoints();
  }

  async function searchPlace(q) {
    q = String(q || "").trim(); if (!q) return;
    const box = $("#ed-results"); box.innerHTML = `<p class="small muted">…</p>`;
    try {
      const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=8&accept-language=${LANG.cur === "en" ? "en,ko" : "ko,en"}&q=${encodeURIComponent(q)}`;
      const r = await fetch(url, { headers: { Accept: "application/json" } });
      const res = r.ok ? await r.json() : [];
      if (!res.length) { box.innerHTML = `<p class="small muted">${esc(t("ed_none_found"))}</p>`; return; }
      box.innerHTML = `<ul>${res.map((x, k) => `<li><span>${esc(x.display_name)}</span> <button type="button" class="btn tiny" data-k="${k}" data-a="add">${esc(t("ed_add"))}</button> <button type="button" class="btn tiny" data-k="${k}" data-a="go">${esc(t("ed_move"))}</button></li>`).join("")}</ul><p class="small muted">${esc(t("ed_credit"))} · © OpenStreetMap contributors</p>`;
      $$("button", box).forEach((b) => b.addEventListener("click", () => {
        const x = res[+b.dataset.k], lat = +x.lat, lon = +x.lon;
        if (b.dataset.a === "add") addLocation(lat, lon, (x.name || x.display_name.split(",")[0]).trim());
        if (iso.map) iso.map.setView([lat, lon], Math.max(iso.map.getZoom(), 13));
      }));
    } catch (e) { box.innerHTML = `<p class="small muted">${esc(e.message)}</p>`; }
  }

  function lutColor(cm, f) { const s = CMAPS[cm] || CMAPS.viridis; const x = Math.min(1, Math.max(0, f)) * (s.length - 1); const i = Math.min(s.length - 2, Math.floor(x)); const a = hex(s[i]), b = hex(s[i + 1]), w = x - i; return [0, 1, 2].map((k) => Math.round(a[k] + (b[k] - a[k]) * w)); }
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  function ensureMap() {
    if (iso.map) return iso.map;
    const map = L.map("map", { zoomControl: true, attributionControl: true }).setView([36.3, 127.8], 6);
    const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© OpenStreetMap contributors" });
    const topo = L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", { maxZoom: 17, attribution: "© OpenStreetMap contributors, SRTM · © OpenTopoMap (CC-BY-SA)" });
    const sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 19, attribution: "Tiles © Esri — Esri, Maxar, Earthstar Geographics, GIS User Community" });
    const bases = { "OpenStreetMap": osm, "OpenTopoMap": topo, [LANG.cur === "en" ? "Satellite (Esri)" : "위성 영상(Esri)"]: sat };
    const key = store.get("wb.vworld");
    if (key) {
      bases["VWorld 기본"] = L.tileLayer(`https://api.vworld.kr/req/wmts/1.0.0/${encodeURIComponent(key)}/Base/{z}/{y}/{x}.png`, { maxZoom: 19, attribution: "© VWorld (국토교통부)" });
      bases["VWorld 영상"] = L.tileLayer(`https://api.vworld.kr/req/wmts/1.0.0/${encodeURIComponent(key)}/Satellite/{z}/{y}/{x}.jpeg`, { maxZoom: 19, attribution: "© VWorld (국토교통부)" });
    }
    osm.addTo(map);
    iso.layerCtl = L.control.layers(bases, {}, { collapsed: true }).addTo(map);
    L.control.scale({ imperial: false }).addTo(map);
    iso.map = map;
    iso.edLayer = L.layerGroup().addTo(map);
    iso.layerCtl.addOverlay(iso.edLayer, t("ed_points"));
    map.on("click", (e) => { if (iso.picking) addLocation(e.latlng.lat, e.latlng.lng); });
    setTimeout(drawEdPoints, 0);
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
    const label = res.data.label, dec = res.data.decimals ?? 3;
    iso.pts = L.layerGroup(res.data.points.map((p) => L.circleMarker([p.lat, p.lon], { radius: 5, weight: 1, color: "#1a1b1d", fillColor: `rgb(${lutColor(iso.cmap || "viridis", (p.v - g.vmin) / (g.vmax - g.vmin || 1)).join(",")})`, fillOpacity: 1 })
      .bindPopup(`<b>${esc(label)}</b>: ${p.v.toFixed(dec)}<br>${LANG.cur === "en" ? "LOO residual" : "LOO 잔차"}: ${p.res.toFixed(dec + 1)}<br>${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}<br><a href="https://earth.google.com/web/@${p.lat},${p.lon},300a,20000d,35y,0h,0t,0r" target="_blank" rel="noopener">${t("open_earth")}</a>`)));
    if (!$("#mp-pts") || $("#mp-pts").checked) iso.pts.addTo(map);
    if (iso.legend) iso.legend.remove();
    iso.legend = L.control({ position: "bottomright" });
    iso.legend.onAdd = () => { const d = L.DomUtil.create("div", "legend"); const st = CMAPS[cm]; d.innerHTML = `<b>${esc(which === "se" ? t("show_se") : label)}</b><div class="bar" style="background:linear-gradient(90deg,${st.join(",")})"></div><div class="ends"><span>${lo.toFixed(dec)}</span><span>${hi.toFixed(dec)}</span></div>`; return d; };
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
    if (stats.prof && stats.loader.rows().length) { const S = statsState(); PY.run("profile", { records: stats.loader.rows(), opts: { sheet: stats.loader.sheet || "", sample_type: S.sample_type, lang: l } }).then((P) => { stats.prof = P; buildStatsForm(P, S); }).catch(() => {}); }
    if (iso.ed) { iso.ed.render(); rebuildIsoForm(); setPicking(!!iso.picking); $("#ed-count").textContent = t("ed_rows", { n: iso.ed.nonEmptyCount() }); }
    if (loadRegistry.done) loadRegistry();
    PY.set(PY.state);
    toast(t("lang_note"));
  }
  function boot() {
    $$(".seg button").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
    $$(".tabs button").forEach((b) => b.addEventListener("click", () => { location.hash = b.dataset.tab; }));
    window.addEventListener("hashchange", () => showTab(location.hash.slice(1)));
    stats.loader = new Loader($("#stats-loader"), { example: "examples/stats_example.xlsx" });
    stats.loader.onchange = () => profileStats(null);
    iso.loader = new Loader($("#iso-loader"), { example: "examples/isoscape_example.xlsx" });
    setupEditor();
    iso.loader.onchange = (rows) => { const cols = []; rows.forEach((r) => Object.keys(r).forEach((c) => { if (!cols.includes(c)) cols.push(c); })); iso.ed.setData(cols, rows); };
    $("#stats-run").addEventListener("click", runStats);
    $("#iso-run").addEventListener("click", runIso);
    $$(".seg button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === LANG.cur)));
    applyI18n();
    showTab(location.hash.slice(1) || "home");
  }
  document.addEventListener("DOMContentLoaded", boot);
  window.WB = { PY, stats, iso };
})();
