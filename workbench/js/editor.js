/* Spreadsheet-like data editor and coordinate helpers for the workbench.
 *  - TableEditor: editable table (add/delete rows and columns, rename columns, paste blocks copied from Excel,
 *    keyboard moves, row selection, autosave of the draft in this browser).
 *  - parseCoord / parseLocation: decimal degrees, degrees-minutes-seconds, "lat, lon" pairs and
 *    Google Maps / OpenStreetMap links -> {lat, lon}.
 */
(function () {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NUM = /[-+]?\d+(?:\.\d+)?/g;

  function parseCoord(v) {
    if (typeof v === "number") return v;
    let s = String(v ?? "").trim();
    if (!s) return NaN;
    if (/^[-+]?\d+,\d+$/.test(s)) s = s.replace(",", ".");
    const n = (s.match(NUM) || []).map(Number);
    if (!n.length) return NaN;
    const d = Math.abs(n[0]) + (n.length > 1 ? n[1] / 60 : 0) + (n.length > 2 ? n[2] / 3600 : 0);
    const neg = n[0] < 0 || /남위|서경/.test(s) || /[0-9"″'′°\s][SW]\s*$/i.test(s) || /^[SW]/i.test(s);
    return neg ? -d : d;
  }

  const okLL = (a, b) => (Number.isFinite(a) && Number.isFinite(b) && Math.abs(a) <= 90 && Math.abs(b) <= 180 ? { lat: a, lon: b } : null);
  const F = "(-?\\d+(?:\\.\\d+)?)";

  /** Text, coordinates or a map link -> {lat, lon}; {short: true} for a short link that cannot be read; null otherwise. */
  function parseLocation(text) {
    const s = String(text ?? "").trim();
    if (!s) return null;
    let m;
    if ((m = s.match(new RegExp("!3d" + F + "!4d" + F)))) return okLL(+m[1], +m[2]);              // Google Maps place pin
    if ((m = s.match(new RegExp("[?&](?:q|query|ll|destination|center|sll)=" + F + "(?:,|%2C)\\s*(?:\\+|%20)?" + F, "i")))) return okLL(+m[1], +m[2]);
    if ((m = s.match(new RegExp("[?&]mlat=" + F + "&mlon=" + F)))) return okLL(+m[1], +m[2]);       // OpenStreetMap marker
    if ((m = s.match(new RegExp("#map=\\d+(?:\\.\\d+)?/" + F + "/" + F)))) return okLL(+m[1], +m[2]); // OpenStreetMap view
    if ((m = s.match(new RegExp("@" + F + "," + F)))) return okLL(+m[1], +m[2]);                   // Google Maps view centre
    if (/^https?:\/\//i.test(s) || /goo\.gl|maps\.app/i.test(s)) return /goo\.gl|maps\.app/i.test(s) ? { short: true } : null;
    let parts = null;
    if (/[°º'′"″]|[NSEW]\s*$|북위|남위|동경|서경/i.test(s)) {
      const k = s.match(/^(.*?[0-9"″'′°\s][NS])(?=[\s,;]|$)/i);
      if (k) parts = [k[1], s.slice(k[1].length)];
      else if (/동경|서경/.test(s)) { const i = s.search(/동경|서경/); parts = [s.slice(0, i), s.slice(i)]; }
    }
    if (!parts) {
      const n = s.match(NUM) || [];
      if (n.length === 2) parts = n;
      else if (n.length === 4 || n.length === 6) { const h = n.length / 2; parts = [n.slice(0, h).join(" "), n.slice(h).join(" ")]; }
      else return null;
    }
    return okLL(parseCoord(parts[0]), parseCoord(String(parts[1]).replace(/^[\s,;]+/, "")));
  }

  const fmtDeg = (x) => String(+x.toFixed(6));
  const isNumText = (s) => /^\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*$/.test(s);

  class TableEditor {
    /** opts: { onchange(kind), onselect(row), storageKey, t(key) } */
    constructor(el, opts) {
      this.el = el; this.opts = opts || {}; this.cols = []; this.rows = []; this.sel = -1; this._timer = null;
      this.uid = "ed" + Math.random().toString(36).slice(2, 8);
      el.addEventListener("change", (e) => { const s = e.target.closest("select[data-tool]"); if (s && this.opts.onColTool) this.opts.onColTool(+s.dataset.tool, s.value); });
      el.addEventListener("input", (e) => this._onInput(e));
      el.addEventListener("focusin", (e) => { const r = e.target.closest && e.target.closest("tr[data-r]"); if (r) this.select(+r.dataset.r, false); });
      el.addEventListener("paste", (e) => this._onPaste(e));
      el.addEventListener("keydown", (e) => this._onKey(e));
      el.addEventListener("click", (e) => this._onClick(e));
    }
    t(k) { return this.opts.t ? this.opts.t(k) : k; }

    setData(cols, rows, kind) {
      this.cols = cols.map(String);
      this.rows = rows.map((r) => this.cols.map((c, j) => { const v = Array.isArray(r) ? r[j] : r[c]; return v === null || v === undefined ? "" : String(v); }));
      this.sel = -1; this.render(); this._changed(kind || "structure");
    }
    records() {
      return this.rows.filter((r) => r.some((v) => String(v).trim() !== "")).map((r) => {
        const o = {};
        this.cols.forEach((c, j) => { const v = String(r[j] ?? "").trim(); o[c] = v === "" ? "" : isNumText(v) ? Number(v) : v; });
        return o;
      });
    }
    nonEmptyCount() { return this.rows.filter((r) => r.some((v) => String(v).trim() !== "")).length; }
    colIndex(name) { return this.cols.indexOf(name); }
    ensureCol(name) {
      let j = this.colIndex(name);
      if (j < 0) { this.cols.push(name); this.rows.forEach((r) => r.push("")); j = this.cols.length - 1; this.render(); this._changed("structure"); }
      return j;
    }
    addRow(values, select = true) {
      const r = this.cols.map((c) => (values && values[c] !== undefined ? String(values[c]) : ""));
      this.rows.push(r); this.render();
      if (select) this.select(this.rows.length - 1, true);
      this._changed("values"); return this.rows.length - 1;
    }
    setCell(i, col, v, silent) {
      const j = typeof col === "number" ? col : this.colIndex(col);
      if (i < 0 || j < 0) return;
      this.rows[i][j] = v === null || v === undefined ? "" : String(v);
      const inp = this.el.querySelector(`tr[data-r="${i}"] input[data-c="${j}"]`);
      if (inp) inp.value = this.rows[i][j];
      if (!silent) this._changed("values");
    }
    get(i, col) { const j = typeof col === "number" ? col : this.colIndex(col); return i >= 0 && j >= 0 && this.rows[i] ? this.rows[i][j] : ""; }
    deleteRow(i) { this.rows.splice(i, 1); if (this.sel >= this.rows.length) this.sel = this.rows.length - 1; this.render(); this._changed("values"); }
    addCol(name) {
      name = String(name || "").trim(); if (!name) return;
      if (this.cols.includes(name)) return;
      this.cols.push(name); this.rows.forEach((r) => r.push("")); this.render(); this._changed("structure");
    }
    deleteCol(j) { this.cols.splice(j, 1); this.rows.forEach((r) => r.splice(j, 1)); this.render(); this._changed("structure"); }
    renameCol(j, name) {
      name = String(name || "").trim(); if (!name || this.cols.includes(name)) return;
      this.cols[j] = name; this.render(); this._changed("structure");
    }
    select(i, scroll) {
      this.sel = i;
      this.el.querySelectorAll("tr.sel").forEach((tr) => tr.classList.remove("sel"));
      const tr = this.el.querySelector(`tr[data-r="${i}"]`);
      if (tr) { tr.classList.add("sel"); if (scroll) tr.scrollIntoView({ block: "nearest" }); }
      if (this.opts.onselect) this.opts.onselect(i);
    }
    _toolsRow() {
      if (!this.opts.colTools) return "";
      return `<tr class="tools"><th class="rn"></th>${this.cols.map((c, j) => `<th>${this.opts.colTools(j, c)}</th>`).join("")}<th></th></tr>`;
    }
    refreshColTools() {
      const tr = this.el.querySelector("tr.tools");
      if (!tr || !this.opts.colTools) return;
      const tmp = document.createElement("tbody"); tmp.innerHTML = this._toolsRow();
      tr.replaceWith(tmp.firstElementChild);
    }
    _datalists() {
      if (!this.opts.suggest) return "";
      return this.cols.map((c, j) => {
        const seen = new Set(), list = [];
        for (const v of this.opts.suggest(c) || []) if (!seen.has(v)) { seen.add(v); list.push(v); }
        for (const r of this.rows) { const v = String(r[j] ?? "").trim(); if (v && !seen.has(v) && !/^[-+.\d\s,]+$/.test(v) && seen.size < 40) { seen.add(v); list.push(v); } }
        return list.length ? `<datalist id="${this.uid}-${j}">${list.map((v) => `<option value="${esc(v)}">`).join("")}</datalist>` : "";
      }).join("");
    }
    setColumn(name, values) {
      let j = this.colIndex(name);
      if (j < 0) { this.cols.push(name); this.rows.forEach((r) => r.push("")); j = this.cols.length - 1; }
      values.forEach((v, i) => { if (this.rows[i]) this.rows[i][j] = v === null || v === undefined ? "" : String(v); });
      this.render(); this._changed("structure");
    }
    render() {
      const dl = this._datalists();
      const head = `<tr><th class="rn">#</th>${this.cols.map((c, j) => `<th><span class="cn" data-ren="${j}" title="${esc(this.t("ed_rename"))}">${esc(c)}</span><button type="button" class="x" data-delcol="${j}" title="${esc(this.t("ed_del_col"))}" aria-label="${esc(this.t("ed_del_col"))}">×</button></th>`).join("")}<th></th></tr>${this._toolsRow()}`;
      const hasDl = new Set(); dl.replace(/id="[^"]+-(\d+)"/g, (_, j) => hasDl.add(+j));
      const body = this.rows.map((r, i) => `<tr data-r="${i}" class="${i === this.sel ? "sel" : ""}"><td class="rn">${i + 1}</td>${r.map((v, j) => `<td><input data-c="${j}" value="${esc(v)}"${hasDl.has(j) ? ` list="${this.uid}-${j}"` : ""} aria-label="${esc(this.cols[j])} ${i + 1}"></td>`).join("")}<td><button type="button" class="x" data-delrow="${i}" title="${esc(this.t("ed_del_row"))}" aria-label="${esc(this.t("ed_del_row"))}">×</button></td></tr>`).join("");
      this.el.innerHTML = `${dl}<table class="ed"><thead>${head}</thead><tbody>${body || `<tr><td class="rn"></td><td colspan="${Math.max(1, this.cols.length)}" class="muted small">${esc(this.t("ed_empty"))}</td></tr>`}</tbody></table>`;
    }
    _changed(kind) {
      clearTimeout(this._timer);
      const fire = () => {
        if (this.opts.storageKey && kind !== "init") { try { localStorage.setItem(this.opts.storageKey, JSON.stringify({ cols: this.cols, rows: this.rows, at: Date.now() })); } catch (e) { /* storage unavailable */ } }
        if (this.opts.onchange) this.opts.onchange(kind);
      };
      if (kind === "structure") fire(); else this._timer = setTimeout(fire, 350);
    }
    saved() { try { const s = JSON.parse(localStorage.getItem(this.opts.storageKey) || "null"); return s && s.cols && s.rows ? s : null; } catch (e) { return null; } }
    _onInput(e) {
      const inp = e.target; if (!inp.matches("input[data-c]")) return;
      const i = +inp.closest("tr").dataset.r, j = +inp.dataset.c;
      this.rows[i][j] = inp.value; this._changed("values");
    }
    _onPaste(e) {
      const inp = e.target; if (!inp.matches("input[data-c]")) return;
      const text = (e.clipboardData || window.clipboardData).getData("text");
      if (!/[\t\n]/.test(text)) return;
      e.preventDefault();
      const grid = text.replace(/\r/g, "").replace(/\n$/, "").split("\n").map((l) => l.split("\t"));
      const i0 = +inp.closest("tr").dataset.r, j0 = +inp.dataset.c;
      const width = Math.max(...grid.map((g) => g.length));
      while (this.cols.length < j0 + width) { const n = `열${this.cols.length + 1}`; this.cols.push(n); this.rows.forEach((r) => r.push("")); }
      grid.forEach((g, di) => {
        while (this.rows.length <= i0 + di) this.rows.push(this.cols.map(() => ""));
        g.forEach((v, dj) => { this.rows[i0 + di][j0 + dj] = v.trim(); });
      });
      this.render(); this.select(Math.min(this.rows.length - 1, i0 + grid.length - 1), true); this._changed("structure");
    }
    _onKey(e) {
      const inp = e.target; if (!inp.matches("input[data-c]")) return;
      const i = +inp.closest("tr").dataset.r, j = +inp.dataset.c;
      let ni = i, nj = j;
      if (e.key === "Enter" || (e.key === "ArrowDown" && !e.altKey)) { ni = i + 1; if (ni >= this.rows.length && e.key === "Enter") { this.addRow(null, false); } }
      else if (e.key === "ArrowUp") ni = i - 1;
      else return;
      e.preventDefault();
      const next = this.el.querySelector(`tr[data-r="${ni}"] input[data-c="${nj}"]`);
      if (next) { next.focus(); next.select(); }
    }
    _onClick(e) {
      const b = e.target.closest("button, span.cn"); if (!b) return;
      if (b.dataset.delrow !== undefined) this.deleteRow(+b.dataset.delrow);
      else if (b.dataset.delcol !== undefined) { if (confirm(this.t("ed_del_col_q").replace("{c}", this.cols[+b.dataset.delcol]))) this.deleteCol(+b.dataset.delcol); }
      else if (b.dataset.ren !== undefined) { const j = +b.dataset.ren; const n = prompt(this.t("ed_rename"), this.cols[j]); if (n !== null) this.renameCol(j, n); }
    }
  }

  window.WBEditor = { TableEditor, parseCoord, parseLocation, fmtDeg };
})();
