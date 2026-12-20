/* MaxEnt / SDM workbench inside the GIS tab.
 * - its own workbook: a presence sheet, any number of environmental / palaeoenvironmental sheets and a settings sheet,
 *   edited in the browser like Excel (sheet tabs, paste, map picking);
 * - an analysis grid matched to a DEM (terrain tiles fetched for the extent, or a DEM already loaded);
 * - covariates: terrain and DEM hydrology, sheet points (IDW, kriging, nearest category, one layer per period),
 *   vector files (GeoJSON, zipped shapefile, KML), OpenStreetMap rivers and water bodies, climate and palaeoclimate
 *   rasters (GeoTIFF / ASCII / zipped WorldClim, PaleoClim, CHELSA bundles, or a cloud-optimised GeoTIFF URL);
 * - MaxEnt, GLM or random forest with the settings of the form or of the settings sheet ("자동실행 = 예" runs everything);
 * - results on the map and as GeoTIFF / ASCII / CSV downloads. Python: py/wb_sdmprep.py and py/wb_sdm.py. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const W = () => window.WB;
  const GA = () => window.WBGIS.api;
  const GG = () => window.WBGIS.G;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const opt = (v, l, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(l ?? v)}</option>`;
  const toast = (m) => W().toast(m);
  const status = (m) => GA().status(m);
  const val = (id) => { const e = document.getElementById(id); return e ? e.value : ""; };
  const num = (id, d) => { const v = parseFloat(val(id)); return Number.isFinite(v) ? v : d; };
  const on = (id) => { const e = document.getElementById(id); return !!(e && e.checked); };
  const checked = (sel) => $$(sel).filter((x) => x.checked).map((x) => x.value);
  const safe = (s) => String(s).replace(/[^\p{L}\p{N}_.-]+/gu, "_").replace(/^_+|_+$/g, "") || "layer";
  const PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#00a0b0"];
  const EXAMPLE = "examples/sdm_example.xlsx";
  const S = { inited: false, mode: "gis", book: null, active: null, ed: null, stack: [], gridInfo: null, picking: false, lastRun: null, vector: null, tifs: {}, useSel: new Map() };

  // ------------------------------------------------------------------ sheet roles and templates
  const isSettings = (n) => /^(설정|settings?)$/i.test(String(n).trim());
  const isNotes = (n) => /^(설명|readme|안내|notes?)$/i.test(String(n).trim());
  const PRES_COLS = ["지점명", "위도", "경도", "대상", "시대", "비고"];
  const ENV_COLS = ["지점명", "위도", "경도", "값", "시기", "비고"];
  function emptyBook() {
    return { name: LL("새 SDM 작업", "new SDM workbook"), order: [LL("출현지점", "presences"), LL("환경자료", "environment")],
      sheets: { [LL("출현지점", "presences")]: { cols: PRES_COLS.slice(), rows: [] }, [LL("환경자료", "environment")]: { cols: ENV_COLS.slice(), rows: [] } }, settings: [] };
  }
  const dataSheets = () => S.book.order.filter((n) => !isSettings(n) && !isNotes(n));
  function presSheet() {
    const want = settingVal("pres_sheet");
    if (want && S.book.sheets[want]) return want;
    return dataSheets().find((n) => /출현|presence|유적|site|occurr/i.test(n)) || dataSheets()[0];
  }
  const envSheets = () => dataSheets().filter((n) => n !== presSheet());

  // ------------------------------------------------------------------ coordinates
  function coordCols(cols) {
    const lat = cols.find((c) => /^(위도|lat|latitude|y)$/i.test(c.trim())) || cols.find((c) => /위도|lat/i.test(c));
    const lon = cols.find((c) => /^(경도|lon|lng|longitude|x)$/i.test(c.trim())) || cols.find((c) => /경도|lon/i.test(c));
    if (lat && lon) return { lat, lon };
    const gps = cols.find((c) => /gps|좌표|coord/i.test(c));
    return gps ? { gps } : null;
  }
  function sheetPoints(name) {
    const sh = S.book && S.book.sheets[name]; if (!sh) return [];
    const cc = coordCols(sh.cols); if (!cc) return [];
    return sh.rows.map((r, i) => {
      const rec = Object.fromEntries(sh.cols.map((c, j) => [c, r[j]]));
      let ll = null;
      if (cc.gps) { const p = WBEditor.parseLocation(rec[cc.gps]); ll = p && !p.short ? p : null; }
      else { const a = WBEditor.parseCoord(rec[cc.lat]), b = WBEditor.parseCoord(rec[cc.lon]); ll = Number.isFinite(a) && Number.isFinite(b) && Math.abs(a) <= 90 && Math.abs(b) <= 180 ? { lat: a, lon: b } : null; }
      return ll ? { lat: ll.lat, lon: ll.lon, rec, row: i } : null;
    }).filter(Boolean);
  }
  const coordSet = (cols) => { const c = coordCols(cols) || {}; return new Set([c.lat, c.lon, c.gps].filter(Boolean)); };
  function isNumCol(sh, c) {
    const j = sh.cols.indexOf(c); let n = 0, t = 0;
    for (const r of sh.rows) { const v = String(r[j] ?? "").trim(); if (!v) continue; t++; if (Number.isFinite(Number(v.replace(",", "")))) n++; }
    return t > 0 && n / t >= 0.8;
  }
  const PERIOD_RE = /^(시기|시대|period|epoch|time slice|time)$/i;
  const NAME_RE = /지점명|유적|site|name|장소|번호|id$|비고|note|memo|출처|source|ref/i;

  // ------------------------------------------------------------------ settings sheet
  const KEYS = {
    "분석대상": "label", label: "label", target: "label", "대상이름": "label",
    "출현시트": "pres_sheet", presencesheet: "pres_sheet", "거르기열": "fcol", filterfield: "fcol", "거르기값": "fval", filtervalue: "fval",
    "범위": "extent", extent: "extent", "완충km": "buffer_km", bufferkm: "buffer_km", "남": "south", south: "south", "서": "west", west: "west", "북": "north", north: "north", "동": "east", east: "east",
    "해상도m": "res_m", resolutionm: "res_m", "dem": "dem_src", "dem원본": "dem_src",
    "지형변수": "terrain", terrainvariables: "terrain", "하천집수km2": "stream_km2", streamkm2: "stream_km2", "tpi반경m": "tpi_radius", tpiradiusm: "tpi_radius",
    "osm수계": "osm", osmwater: "osm", "시트변수": "sheetvar", sheetvariable: "sheetvar", "사용변수": "use_vars", variables: "use_vars",
    "모형": "model", model: "model", "특성": "features", features: "features", "베타": "beta", "β": "beta", beta: "beta", "배경수": "n_bg", background: "n_bg",
    "배경영역": "bg_mode", backgroundarea: "bg_mode", "배경반경km": "bg_buffer_km", backgroundradiuskm: "bg_buffer_km",
    "교차검증겹": "folds", folds: "folds", "교차검증방식": "cv", cv: "cv", "기준값": "threshold", threshold: "threshold", "기준값고정": "threshold_value", thresholdvalue: "threshold_value",
    "학습시기": "train_group", traininggroup: "train_group", "투영시기": "project_groups", projectto: "project_groups", "난수씨앗": "seed", seed: "seed", "자동실행": "auto", autorun: "auto",
  };
  const normKey = (k) => String(k || "").toLowerCase().replace(/[\s_()\[\]·/.-]+/g, "");
  const yes = (v) => /^(예|네|yes|y|true|1|o|ㅇ|사용|on)$/i.test(String(v ?? "").trim());
  function parseSettings(rows) {
    const out = [];
    for (const r of rows || []) {
      const vals = Array.isArray(r) ? r : Object.values(r);
      const k = KEYS[normKey(vals[0])]; if (!k) continue;
      out.push([k, String(vals[1] ?? "").trim()]);
    }
    return out;
  }
  function settingVal(k) { const s = S.book && S.book.settings ? S.book.settings.filter((x) => x[0] === k) : []; return s.length ? s[s.length - 1][1] : ""; }
  const settingAll = (k) => (S.book && S.book.settings ? S.book.settings.filter((x) => x[0] === k).map((x) => x[1]) : []);
  const MAPV = {
    model: { maxent: "maxent", "맥센트": "maxent", glm: "glm", "랜덤포레스트": "rf", rf: "rf", randomforest: "rf" },
    bg_mode: { "격자전체": "grid", grid: "grid", wholegrid: "grid", "출현반경": "buffer", buffer: "buffer" },
    cv: { "공간블록": "block", block: "block", spatialblocks: "block", "무작위": "random", random: "random" },
    threshold: { "10%누락": "p10", p10: "p10", "최소출현": "mtp", mtp: "mtp", "민감도특이도최대": "maxsss", maxsss: "maxsss", "고정": "fixed", "고정값": "fixed", fixed: "fixed" },
    extent: { "출현지점": "pres", presences: "pres", "지도화면": "view", view: "view", "좌표": "bbox", bbox: "bbox" },
    dem_src: { "지형타일": "tiles", tiles: "tiles", terraintiles: "tiles", "불러온dem": "loaded", loaded: "loaded" },
  };
  const TERRAIN = [["elev", "고도", "elevation"], ["slope", "경사", "slope"], ["north", "북향성", "northness"], ["east", "동향성", "eastness"], ["tpi", "TPI", "TPI"], ["tri", "TRI", "TRI"],
    ["stream", "하천거리", "distance to streams"], ["twi", "TWI", "TWI"], ["coast", "해안거리", "distance to the sea"]];
  const TERRAIN_ALIAS = { "고도": "elev", elevation: "elev", elev: "elev", "경사": "slope", slope: "slope", "북향성": "north", northness: "north", "동향성": "east", eastness: "east", tpi: "tpi", tri: "tri",
    "하천거리": "stream", "하천": "stream", streams: "stream", stream: "stream", twi: "twi", "습윤지수": "twi", "해안거리": "coast", "바다거리": "coast", coast: "coast" };
  function applySettings() {
    const set = (id, v) => { const e = document.getElementById(id); if (e && v !== "" && v !== undefined) e.value = v; };
    const mv = (k, v) => (MAPV[k] ? MAPV[k][normKey(v)] || "" : v);
    set("sd-label", settingVal("label"));
    set("sd-pfcol", settingVal("fcol")); set("sd-pfval", settingVal("fval"));
    const ps = settingVal("pres_sheet"); if (ps) set("sd-psrc", "sheet:" + ps);
    set("sd-ext", mv("extent", settingVal("extent"))); set("sd-buf", settingVal("buffer_km")); set("sd-res", settingVal("res_m")); set("sd-dem", mv("dem_src", settingVal("dem_src")));
    ["south", "west", "north", "east"].forEach((k) => set("sd-" + k, settingVal(k)));
    const tv = settingVal("terrain");
    if (tv) { const want = new Set(tv.split(/[,，;]+/).map((x) => TERRAIN_ALIAS[normKey(x)]).filter(Boolean)); $$('input[name="sd-tv"]').forEach((c) => { c.checked = want.has(c.value); }); }
    set("sd-skm2", settingVal("stream_km2")); set("sd-tpir", settingVal("tpi_radius"));
    const osm = settingVal("osm"); if (osm && $("#sd-osm-auto")) $("#sd-osm-auto").checked = yes(osm);
    set("sd-model", mv("model", settingVal("model")));
    const f = settingVal("features"); if (f) $$('input[name="sd-feat"]').forEach((c) => { c.checked = f.toLowerCase().includes(c.value); });
    set("sd-beta", settingVal("beta")); set("sd-nbg", settingVal("n_bg")); set("sd-bgmode", mv("bg_mode", settingVal("bg_mode"))); set("sd-bgkm", settingVal("bg_buffer_km"));
    set("sd-folds", settingVal("folds")); set("sd-cv", mv("cv", settingVal("cv"))); set("sd-thr", mv("threshold", settingVal("threshold"))); set("sd-thrv", settingVal("threshold_value"));
    set("sd-seed", settingVal("seed"));
    syncConditional();
  }
  function settingsRows() {
    const tv = checked('input[name="sd-tv"]').map((v) => (TERRAIN.find((x) => x[0] === v) || [v, v])[1]).join(", ");
    const pick = (id) => { const e = document.getElementById(id); return e && e.selectedOptions && e.selectedOptions[0] ? e.selectedOptions[0].textContent : ""; };
    const rows = [["항목", "값", "설명"],
      ["분석대상", val("sd-label"), "결과 제목에 쓰는 이름 (예: 청동기 취락, 멧돼지 출토지)"],
      ["출현시트", val("sd-psrc").startsWith("sheet:") ? val("sd-psrc").slice(6) : "", "출현(presence) 지점이 있는 시트 이름"],
      ["거르기열", val("sd-pfcol"), "출현 지점을 거를 열 (선택)"], ["거르기값", val("sd-pfval"), "그 열의 값"],
      ["범위", { pres: "출현지점", view: "지도화면", bbox: "좌표" }[val("sd-ext")], "출현지점 / 지도화면 / 좌표"], ["완충km", val("sd-buf"), "출현 지점 범위 바깥 여유 (km)"],
      ["남", val("sd-south"), "범위=좌표일 때"], ["서", val("sd-west"), ""], ["북", val("sd-north"), ""], ["동", val("sd-east"), ""],
      ["해상도m", val("sd-res"), "분석 격자 크기 (m)"], ["DEM", val("sd-dem") === "tiles" ? "지형타일" : "불러온DEM", "지형타일 (자동으로 받음) / 불러온DEM"],
      ["지형변수", tv, "고도, 경사, 북향성, 동향성, TPI, TRI, 하천거리, TWI, 해안거리"], ["하천집수km2", val("sd-skm2"), "DEM 유로로 볼 최소 집수면적"], ["TPI반경m", val("sd-tpir"), ""],
      ["OSM수계", on("sd-osm-auto") ? "예" : "아니오", "OpenStreetMap 하천·수역까지 거리 (인터넷 필요)"]];
    for (const sv of S.sheetVars || []) rows.push(["시트변수", sv, "시트 | 열 | 방법(IDW/크리깅/범주) | 시기열"]);
    const use = S.stack.filter((r) => $$(`input[name="sd-use"]`).some((c) => c.checked && c.value === r.key)).map((r) => r.name + (r.group ? ` [${r.group}]` : ""));
    rows.push(["사용변수", use.join(", "), "비우면 학습 시기의 모든 변수"]);
    rows.push(["모형", pick("sd-model"), "MaxEnt / GLM / 랜덤포레스트"], ["특성", checked('input[name="sd-feat"]').includes("auto") ? "auto" : checked('input[name="sd-feat"]').join(""), "l 선형, q 이차, p 곱, h 힌지, auto 지점 수에 맞춤"], ["베타", val("sd-beta"), "정칙화 배수"],
      ["배경수", val("sd-nbg"), ""], ["배경영역", val("sd-bgmode") === "buffer" ? "출현반경" : "격자전체", "격자전체 / 출현반경"], ["배경반경km", val("sd-bgkm"), ""],
      ["교차검증겹", val("sd-folds"), ""], ["교차검증방식", val("sd-cv") === "block" ? "공간블록" : "무작위", ""],
      ["기준값", { p10: "10%누락", mtp: "최소출현", maxsss: "민감도특이도최대", fixed: "고정" }[val("sd-thr")], "10%누락 / 최소출현 / 민감도특이도최대 / 고정"], ["기준값고정", val("sd-thrv"), ""],
      ["학습시기", val("sd-train"), "시기별 변수의 학습 시기 (예: 현재)"], ["투영시기", checked('input[name="sd-proj"]').join(", "), "예: MH, LGM"], ["난수씨앗", val("sd-seed"), ""], ["자동실행", "아니오", "예로 두면 불러올 때 바로 실행"]);
    return rows;
  }

  // ------------------------------------------------------------------ workbook and sheet editor
  function bookFromParsed(p) {
    const book = { name: p.name, order: [], sheets: {}, settings: [] };
    for (const n of p.order) {
      const rows = p.sheets[n];
      if (isSettings(n)) { book.settings = parseSettings(rows.map((r) => Object.values(r)).concat([])); const head = Object.keys(rows[0] || {}); if (KEYS[normKey(head[0])]) book.settings.unshift(...parseSettings([head])); continue; }
      const cols = []; rows.forEach((r) => Object.keys(r).forEach((c) => { if (!cols.includes(c)) cols.push(c); }));
      book.order.push(n); book.sheets[n] = { cols, rows: rows.map((r) => cols.map((c) => (r[c] === null || r[c] === undefined ? "" : String(r[c])))) };
    }
    return book;
  }
  function saveActive() { if (S.ed && S.active && S.book.sheets[S.active]) S.book.sheets[S.active] = { cols: S.ed.cols.slice(), rows: S.ed.rows.map((r) => r.slice()) }; }
  function setBook(book) {
    S.book = book; S.active = null;
    S.sheetVars = settingAll("sheetvar");
    renderTabs(); showSheet(presSheet() || book.order[0]);
    renderPanels(); applySettings(); drawSheetPoints(); zoomTo();
    $("#sd-meta").innerHTML = `<b>${esc(book.name)}</b> · ${book.order.map(esc).join(", ")}${book.settings.length ? ` · ${LL("설정", "settings")} ${book.settings.length}` : ""}`;
  }
  function renderTabs() {
    const box = $("#sd-tabs"); if (!box) return;
    box.innerHTML = S.book.order.map((n) => `<button type="button" class="sheettab${n === S.active ? " on" : ""}" data-sheet="${esc(n)}" title="${esc(n)}">${esc(n)}${n === presSheet() ? ` <span class="badge">${LL("출현", "presence")}</span>` : isNotes(n) ? "" : ` <span class="badge env">${LL("환경", "env")}</span>`}</button>`).join("") +
      `<button type="button" class="sheettab add" data-act="add" title="${LL("환경 자료 시트 추가", "add an environmental sheet")}">+ ${LL("시트", "sheet")}</button>`;
    $$("button", box).forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.act === "add") {
        const n = prompt(LL("새 시트 이름 (예: 환경_토양, 고환경_꽃가루)", "New sheet name (e.g. env_soil, palaeo_pollen)"), LL("환경_", "env_") + (S.book.order.length + 1)); if (!n) return;
        if (S.book.sheets[n]) { toast(LL("같은 이름의 시트가 있습니다.", "A sheet with that name exists.")); return; }
        saveActive(); S.book.order.push(n); S.book.sheets[n] = { cols: ENV_COLS.slice(), rows: [] }; renderTabs(); showSheet(n); renderPanels(); return;
      }
      saveActive(); showSheet(b.dataset.sheet);
    }));
  }
  function showSheet(n) {
    if (!n) return;
    S.active = n; const sh = S.book.sheets[n] || { cols: ENV_COLS.slice(), rows: [] };
    S.ed.setData(sh.cols, sh.rows, "init");
    renderTabs(); updateCount();
  }
  function updateCount() { const c = $("#sd-count"); if (c && S.ed) c.textContent = `${S.active || ""} · ${S.ed.nonEmptyCount()} ${LL("행", "rows")} · ${sheetPoints(S.active).length} ${LL("지점", "points")}`; }
  let drawTimer = null;
  function onEdit(kind) {
    if (!S.active) return;
    saveActive(); updateCount();
    clearTimeout(drawTimer); drawTimer = setTimeout(() => { drawSheetPoints(); persist(); if (kind === "structure") renderPanels(); }, 250);
  }
  function persist() { try { localStorage.setItem("wb.sdm.book", JSON.stringify({ name: S.book.name, order: S.book.order, sheets: S.book.sheets, settings: S.book.settings })); } catch (e) { /* storage full or blocked */ } }
  function restored() { try { const b = JSON.parse(localStorage.getItem("wb.sdm.book") || "null"); return b && b.order && b.sheets ? b : null; } catch (e) { return null; } }

  function drawSheetPoints() {
    if (!S.book || !GG().map) return;
    const api = GA();
    const keep = new Set();
    dataSheets().forEach((n, k) => {
      const pts = sheetPoints(n); const key = "sdm:" + n; keep.add(key);
      const pres = n === presSheet();
      const color = pres ? "#1a1b1d" : PAL[k % PAL.length];
      const old = GG().layers.find((l) => l.key === key);
      if (!pts.length) { if (old) api.removeLayer(old.id, true); return; }
      api.addLayer({ key, name: `${pres ? LL("출현", "Presences") : LL("환경 지점", "Env. points")}: ${n}`, type: "vector", role: "sdmpts", geom: "point", color,
        legendItems: [[n, color]], opacity: 1, visible: old ? old.visible : true,
        geojson: { type: "FeatureCollection", features: pts.map((p) => ({ type: "Feature", properties: Object.assign({ color }, Object.fromEntries(Object.entries(p.rec).filter(([, v]) => String(v).trim() !== ""))), geometry: { type: "Point", coordinates: [p.lon, p.lat] } })) } }, true);
    });
    GG().layers.filter((l) => String(l.key || "").startsWith("sdm:") && !keep.has(l.key)).forEach((l) => api.removeLayer(l.id, true));
    api.renderLayerPanel();
  }
  function zoomTo() {
    const pts = dataSheets().flatMap((n) => sheetPoints(n)); if (!pts.length || !GG().map) return;
    GG().map.fitBounds(L.latLngBounds(pts.map((p) => [p.lat, p.lon])).pad(0.15), { maxZoom: 13 });
  }
  function setPicking(v) {
    S.picking = v; const b = $("#sd-pick"); if (!b) return;
    b.setAttribute("aria-pressed", String(v));
    b.textContent = v ? LL("찍는 중 — 지도를 누르세요 (끝내려면 다시)", "Picking — click the map (click again to stop)") : LL("지도에서 찍어 이 시트에 추가", "Pick on map into this sheet");
    if (GG().map) GG().map.getContainer().classList.toggle("picking", v);
  }
  function addPoint(lat, lon) {
    const cc = coordCols(S.ed.cols) || (S.ed.ensureCol("위도"), S.ed.ensureCol("경도"), { lat: "위도", lon: "경도" });
    const i = S.ed.addRow(null, true), f = WBEditor.fmtDeg;
    if (cc.gps) S.ed.setCell(i, cc.gps, `${f(lat)}, ${f(lon)}`); else { S.ed.setCell(i, cc.lat, f(lat), true); S.ed.setCell(i, cc.lon, f(lon)); }
    toast(`${S.active} #${i + 1}: ${f(lat)}, ${f(lon)}`);
  }

  function setupEditorCard() {
    const card = $("#sdm-editor-card");
    card.innerHTML = `<div class="edhead"><h3>${LL("SDM 자료 시트", "SDM data sheets")}</h3><span class="small muted" id="sd-count"></span></div>
      <p class="small muted">${LL("출현 지점(유적·동식물·인골 출토지 등) 시트와, 환경·고환경 자료 시트(토양·물·식물의 동위원소, 지질, 꽃가루·기온 복원값 등 위치가 있는 측정값)를 따로 넣습니다. 탭을 눌러 시트를 바꾸고, 엑셀처럼 고치거나 붙여넣고, 지도에서 찍어 지점을 더하세요. ‘설정’ 시트의 값은 왼쪽 단계 패널에 들어갑니다.",
        "Keep presences (sites, animal, plant or human finds) and environmental or palaeoenvironmental measurements (isotopes of soil, water or plants, geology, pollen or temperature reconstructions …) in separate sheets. Switch sheets with the tabs, edit or paste as in Excel and pick points on the map. Values of the 'settings' sheet fill the step panels on the left.")}</p>
      <div class="sheettabs" id="sd-tabs"></div>
      <div class="btnrow edtools"><button type="button" class="btn tiny" id="sd-addrow">${LL("+ 행", "+ row")}</button><button type="button" class="btn tiny" id="sd-addcol">${LL("+ 열", "+ column")}</button>
        <button type="button" class="btn tiny primary" id="sd-pick" aria-pressed="false"></button>
        <button type="button" class="btn tiny" id="sd-setpres">${LL("이 시트를 출현 자료로", "Use as presences")}</button>
        <button type="button" class="btn tiny" id="sd-rename">${LL("시트 이름 바꾸기", "Rename sheet")}</button><button type="button" class="btn tiny" id="sd-delsheet">${LL("시트 지우기", "Delete sheet")}</button>
        <button type="button" class="btn tiny" id="sd-restore" hidden>${LL("지난 작업 불러오기", "Restore last work")}</button></div>
      <div class="edwrap" id="sd-table"></div>`;
    S.ed = new WBEditor.TableEditor($("#sd-table"), { t: window.t, onchange: onEdit, onselect: () => {},
      suggest: (c) => (PERIOD_RE.test(c) ? ["현재", "LH", "MH", "EH", "LGM"] : /대상|유형|type/i.test(c) ? ["유적", "취락", "패총", "고분", "동물", "식물", "인골"] : /지질|geology/i.test(c) ? ["화강암", "편마암", "퇴적암", "화산암", "충적층"] : []) });
    setPicking(false);
    $("#sd-addrow").addEventListener("click", () => S.ed.addRow(null, true));
    $("#sd-addcol").addEventListener("click", () => { const n = prompt(LL("새 열 이름 (예: 87Sr/86Sr, d18O_물, 지질, 연평균기온)", "New column (e.g. 87Sr/86Sr, d18O_water, geology, MAT)")); if (n) S.ed.addCol(n); });
    $("#sd-pick").addEventListener("click", () => setPicking(!S.picking));
    $("#sd-setpres").addEventListener("click", () => { S.book.settings = (S.book.settings || []).filter((x) => x[0] !== "pres_sheet").concat([["pres_sheet", S.active]]); renderTabs(); renderPanels(); drawSheetPoints(); });
    $("#sd-rename").addEventListener("click", () => {
      const n = prompt(LL("새 이름", "New name"), S.active); if (!n || n === S.active || S.book.sheets[n]) return;
      saveActive(); S.book.sheets[n] = S.book.sheets[S.active]; delete S.book.sheets[S.active]; S.book.order[S.book.order.indexOf(S.active)] = n;
      S.book.settings = (S.book.settings || []).map((x) => (x[0] === "pres_sheet" && x[1] === S.active ? [x[0], n] : x)); S.active = n; renderTabs(); renderPanels(); drawSheetPoints();
    });
    $("#sd-delsheet").addEventListener("click", () => {
      if (S.book.order.length < 2 || !confirm(LL(`'${S.active}' 시트를 지울까요?`, `Delete sheet '${S.active}'?`))) return;
      delete S.book.sheets[S.active]; S.book.order.splice(S.book.order.indexOf(S.active), 1); S.active = null; renderTabs(); showSheet(S.book.order[0]); renderPanels(); drawSheetPoints();
    });
    const saved = restored();
    if (saved && Object.values(saved.sheets).some((s) => s.rows.length)) {
      const b = $("#sd-restore"); b.hidden = false;
      b.addEventListener("click", () => { setBook(saved); b.hidden = true; });
    }
  }

  // ------------------------------------------------------------------ step panels
  function sec(id, title, body, open) { return `<details class="acc" id="${id}" ${open ? "open" : ""}><summary>${title}</summary><div class="form">${body}</div></details>`; }
  const help = (ko, en) => `<p class="small muted">${LL(ko, en)}</p>`;
  function renderPanels() {
    const box = $("#sdm-panels"); if (!box || !S.book) return;
    const keep = $$("#sdm-panels select, #sdm-panels input").filter((e) => e.type !== "file").map((e) => [e.id, e.type === "checkbox" ? e.checked : e.value, e.name, e.value]);
    const openIds = $$("#sdm-panels details[open]").map((d) => d.id);
    const ps = presSheet();
    const envs = envSheets();
    const groups = [...new Set(S.stack.map((r) => r.group || ""))];
    const pgroups = groups.filter((g) => g);
    box.innerHTML = `
      <div class="sdmload">
        <label class="drop"><input type="file" id="sd-book" accept=".xlsx,.xls"><span>${LL("SDM 엑셀 올리기 (출현·환경·설정 시트)", "Upload an SDM workbook (presences, environment, settings)")}</span></label>
        <div class="btnrow"><button type="button" class="btn tiny primary" id="sd-ex">${LL("예제 불러오기 → 자동 실행", "Load the example → run automatically")}</button>
          <button type="button" class="btn tiny" id="sd-exdl">${LL("예제 엑셀 받기", "Download the example")}</button>
          <button type="button" class="btn tiny" id="sd-save">${LL("작업을 엑셀로 저장 (설정 포함)", "Save work as Excel (with settings)")}</button>
          <button type="button" class="btn tiny" id="sd-new">${LL("새 빈 작업", "New empty work")}</button></div>
        <div class="meta small" id="sd-meta"></div>
      </div>` +
      sec("sp-grid", LL("① 분석 범위와 DEM 격자", "① Extent and DEM grid"), `
        ${help("모든 환경 변수를 같은 격자에 맞춥니다. 범위를 정하면 그 지역 DEM(AWS 지형 타일, SRTM 기반)을 받아 해상도에 맞춘 분석 격자를 만듭니다. 이미 불러온 DEM(국토지리정보원 수치지형도 GeoTIFF 등)을 쓸 수도 있습니다.",
          "All covariates share one grid. The DEM for the extent (AWS terrain tiles, SRTM-based) is downloaded and resampled to the resolution; a DEM already loaded (e.g. an NGII GeoTIFF) can be used instead.")}
        <div class="row2"><div><label>${LL("범위", "Extent")}</label><select id="sd-ext">${opt("pres", LL("출현 지점 + 완충", "presences + buffer"), true)}${opt("view", LL("지금 지도 화면", "current map view"))}${opt("bbox", LL("좌표로 지정", "coordinates"))}</select></div>
          <div><label>${LL("완충 (km)", "Buffer (km)")}</label><input type="number" id="sd-buf" value="8" min="0" step="1"></div></div>
        <div class="row4 cond" data-when="sd-ext=bbox"><input type="number" id="sd-south" placeholder="${LL("남", "S")}" step="0.01"><input type="number" id="sd-west" placeholder="${LL("서", "W")}" step="0.01"><input type="number" id="sd-north" placeholder="${LL("북", "N")}" step="0.01"><input type="number" id="sd-east" placeholder="${LL("동", "E")}" step="0.01"></div>
        <div class="row2"><div><label>${LL("해상도 (m)", "Resolution (m)")}</label><input type="number" id="sd-res" value="200" min="30" step="10"></div>
          <div><label>DEM</label><select id="sd-dem">${opt("tiles", LL("지형 타일 자동 받기", "download terrain tiles"), true)}${opt("loaded", LL("불러온 DEM 쓰기 (일반 GIS ①)", "use a loaded DEM (GIS ①)"))}</select></div></div>
        <button type="button" class="btn primary" id="sd-grid">${LL("격자 만들기", "Make the grid")}</button>
        <p class="small muted" id="sd-gridinfo">${S.gridInfo ? gridText() : ""}</p>`, !S.gridInfo) +
      sec("sp-cov", LL("② 환경 변수 만들기", "② Build environmental variables"), `
        <b class="small">${LL("지형·수문 (DEM에서)", "Terrain and hydrology (from the DEM)")}</b>
        <div class="checks">${TERRAIN.map(([v, ko, en]) => `<label><input type="checkbox" name="sd-tv" value="${v}" ${["elev", "slope", "north", "tpi", "stream"].includes(v) ? "checked" : ""}>${LL(ko, en)}</label>`).join("")}</div>
        <div class="row2"><div><label>${LL("하천 집수면적 (km²)", "Stream area (km²)")}</label><input type="number" id="sd-skm2" value="1" step="0.5" min="0.05"></div><div><label>${LL("TPI 반경 (m)", "TPI radius (m)")}</label><input type="number" id="sd-tpir" value="500" step="100"></div></div>
        <button type="button" class="btn" id="sd-terr">${LL("지형 변수 만들기", "Make terrain variables")}</button>
        <hr><b class="small">${LL("시트 자료 → 지도 (보간)", "Sheet data → maps (interpolation)")}</b>
        ${help("환경·고환경 시트의 측정값(예: 생물이용 87Sr/86Sr, 물·토양 δ18O, 꽃가루 복원 기온)은 IDW 또는 크리깅으로, 글자 값(예: 지질, 토양형)은 가장 가까운 지점 값으로 격자를 채웁니다. 시기 열이 있으면 시기마다 따로 만듭니다(예: 현재, MH).",
          "Numeric measurements of environmental sheets (bioavailable 87Sr/86Sr, water or soil δ18O, pollen-based temperature …) are interpolated by IDW or kriging; text values (geology, soil type) by the nearest point. With a period column one layer is made per period (e.g. present, MH).")}
        <div class="row2"><div><label>${LL("시트", "Sheet")}</label><select id="sd-ss">${envs.map((n) => opt(n, n)).join("") || opt("", "–")}</select></div><div><label>${LL("방법", "Method")}</label><select id="sd-smeth">${opt("auto", LL("자동 (숫자 IDW · 글자 범주)", "auto (numbers IDW · text categories)"), true)}${opt("idw", "IDW")}${opt("kriging", LL("정규 크리깅", "ordinary kriging"))}${opt("category", LL("범주 (최근린)", "category (nearest)"))}</select></div></div>
        <label>${LL("변수로 쓸 열", "Columns to map")}</label><div class="checks" id="sd-scols"></div>
        <div class="row3"><div><label>${LL("시기 열", "Period column")}</label><select id="sd-sper"></select></div><div><label>${LL("IDW 거듭제곱", "IDW power")}</label><input type="number" id="sd-spow" value="2" step="0.5"></div><div><label>${LL("범주 최대거리 km", "Category max km")}</label><input type="number" id="sd-smax" placeholder="${LL("제한 없음", "none")}"></div></div>
        <button type="button" class="btn" id="sd-sheet">${LL("시트 변수 만들기", "Make sheet variables")}</button>
        <hr><b class="small">${LL("수계·수역: OpenStreetMap", "Rivers and water: OpenStreetMap")}</b>
        ${help("격자 범위의 하천·운하·호수·저수지·해안선을 Overpass API로 받아 거리 지도를 만듭니다(현재 수계이므로 옛 유로와 다를 수 있음).", "Rivers, canals, lakes, reservoirs and the coastline in the grid are fetched from the Overpass API and turned into distance maps (present-day water; past channels may differ).")}
        <div class="btnrow"><button type="button" class="btn" id="sd-osm">${LL("OSM 수계 받기", "Get OSM water")}</button><label class="inline small"><input type="checkbox" id="sd-osm-auto">${LL("자동 실행에 포함", "include in the automatic run")}</label></div>
        <hr><b class="small">${LL("기후·고기후 래스터: PaleoClim · WorldClim · CHELSA", "Climate and palaeoclimate rasters: PaleoClim · WorldClim · CHELSA")}</b>
        ${help("GeoTIFF·ASCII 파일이나 내려받은 ZIP 묶음(bio1–bio19)을 그대로 올리면 분석 범위만 잘라 격자에 맞춥니다. 시기(예: 현재, MH, LGM)를 적으면 그 시기 묶음이 되고, 같은 변수 이름이면 모형을 그 시기로 투영합니다. 파일 이름의 bio 번호와 PaleoClim 시기 코드(LH, MH, EH, YDS, BA, HS1, LGM, LIG …)는 자동으로 읽습니다.",
          "Upload GeoTIFF / ASCII files or a downloaded ZIP bundle (bio1–bio19) as they are: only the extent is read and resampled to the grid. A period (present, MH, LGM …) makes a group, and variables of the same name let the model be projected to it. bio numbers and PaleoClim period codes (LH, MH, EH, YDS, BA, HS1, LGM, LIG …) are read from file names.")}
        <input type="file" id="sd-cfile" accept=".tif,.tiff,.asc,.zip" multiple>
        <div class="row3"><div><label>${LL("시기 (묶음)", "Period (group)")}</label><input id="sd-cgroup" placeholder="${LL("자동 / 현재 / MH", "auto / present / MH")}"></div><div><label>${LL("변수 거르기", "Variables")}</label><input id="sd-cvars" placeholder="bio1, bio12"></div><div><label>${LL("값 배율", "Scale")}</label><input type="number" id="sd-cscale" value="1" step="0.1"></div></div>
        <label class="inline small"><input type="checkbox" id="sd-ccat">${LL("범주형 래스터 (토지피복·지질 코드)", "categorical raster (land cover, geology codes)")}</label>
        <details class="more"><summary>${LL("인터넷 주소로 바로 읽기 (COG, 실험적)", "Read from a URL (COG, experimental)")}</summary>
          <label>${LL("주소 ({n}은 변수 번호)", "URL ({n} = variable number)")}</label><input id="sd-curl" value="https://os.zhdk.cloud.switch.ch/chelsav2/GLOBAL/climatologies/1981-2010/bio/CHELSA_bio{n}_1981-2010_V.2.1.tif">
          <div class="row2"><div><label>${LL("변수 번호", "Numbers")}</label><input id="sd-curln" value="1, 12"></div><div><label>${LL("시기", "Period")}</label><input id="sd-curlg" placeholder="${LL("예: 현재", "e.g. present")}"></div></div>
          <button type="button" class="btn tiny" id="sd-curl-go">${LL("읽기", "Read")}</button>
          <p class="small muted">${LL("자료 서버가 브라우저 접근(CORS)과 부분 읽기를 허용해야 합니다. 안 되면 파일을 내려받아 위에서 올리세요.", "The server must allow browser access (CORS) and range requests; otherwise download the file and upload it above.")}</p></details>
        <details class="more"><summary>${LL("공개 자료원과 받는 법", "Open data sources and how to get them")}</summary><ul class="small srclist">
          <li><b>PaleoClim</b> (Brown et al. 2018) — <a href="http://www.paleoclim.org" target="_blank" rel="noopener">paleoclim.org</a>: ${LL("현재(1979–2013), LH, MH, EH, YDS, BA, HS1, LGM, LIG 등 시기별 bio1–bio19 (2.5′·5′·10′). 시기마다 ZIP을 받아 올리세요. 기온 변수는 °C×10으로 저장된 판이 있어 ‘값 배율 0.1’을 쓰세요.", "bio1–bio19 for the present, LH, MH, EH, YDS, BA, HS1, LGM, LIG … at 2.5′, 5′, 10′. Download one ZIP per period. Some temperature layers are stored as °C×10: use scale 0.1.")}</li>
          <li><b>WorldClim 2.1</b> — <a href="https://www.worldclim.org/data/worldclim21.html" target="_blank" rel="noopener">worldclim.org</a>: ${LL("현생 기후 bio1–bio19, 월별 기온·강수 (30″–10′)", "present-day bio1–bio19, monthly temperature and precipitation (30″–10′)")}</li>
          <li><b>CHELSA</b> — <a href="https://chelsa-climate.org" target="_blank" rel="noopener">chelsa-climate.org</a>: ${LL("현재 30″ 기후와 CHELSA-TraCE21k(2만 1천 년 전부터 100년 간격 고기후)", "present 30″ climate and CHELSA-TraCE21k (palaeoclimate in 100-year steps for 21 ka)")}</li>
          <li><b>${LL("국토지리정보원·환경부", "NGII · Ministry of Environment (Korea)")}</b>: ${LL("수치지형도 DEM, 토지피복도, 수치지질도(한국지질자원연구원)는 GeoTIFF로 바꿔 올리거나, 지질도 SHP를 ZIP으로 아래 ‘벡터’에 올리세요.", "DEMs, land-cover and geological maps (KIGAM): upload as GeoTIFF, or a zipped geology shapefile under 'vectors' below.")}</li></ul></details>
        <hr><b class="small">${LL("벡터: 지질도·토양도·하천·해안선 (GeoJSON, SHP ZIP, KML)", "Vectors: geology, soil, rivers, coastline (GeoJSON, zipped SHP, KML)")}</b>
        <input type="file" id="sd-vfile" accept=".geojson,.json,.zip,.kml">
        <div class="row3"><div><label>${LL("만들 변수", "Make")}</label><select id="sd-vmode">${opt("category", LL("다각형 범주 (속성)", "polygon classes (attribute)"), true)}${opt("distance", LL("거리 (km)", "distance (km)"))}</select></div><div><label>${LL("속성", "Attribute")}</label><select id="sd-vfield">${S.vector ? S.vector.fields.map((f) => opt(f, f)).join("") : opt("", "–")}</select></div><div><label>${LL("이름", "Name")}</label><input id="sd-vname" placeholder="${LL("예: 지질", "e.g. geology")}"></div></div>
        <button type="button" class="btn" id="sd-vgo" ${S.vector ? "" : "disabled"}>${LL("벡터 변수 만들기", "Make vector variable")}</button><span class="small muted" id="sd-vinfo">${S.vector ? esc(S.vector.info) : ""}</span>
        <hr><b class="small">${LL("이미 불러온 래스터를 격자에 맞추기", "Resample rasters already loaded")}</b>
        <div class="checks" id="sd-rr"></div><button type="button" class="btn tiny" id="sd-rgo">${LL("격자에 맞추기", "Resample to the grid")}</button>`, !!S.gridInfo && !S.stack.length) +
      sec("sp-stack", LL("③ 변수 목록 (모형에 쓸 것 고르기)", "③ Variables (choose for the model)"), `
        <div class="row2"><div><label>${LL("학습 시기", "Training period")}</label><select id="sd-train">${opt("", LL("(시기 없음 / 공통)", "(none / static)"))}${pgroups.map((g) => opt(g, g)).join("")}</select></div><div><label>&nbsp;</label><button type="button" class="btn tiny" id="sd-alltif">${LL("모든 변수 GeoTIFF (ZIP)", "All variables as GeoTIFF (ZIP)")}</button></div></div>
        <div class="tw"><table class="stacktbl" id="sd-stack"></table></div>
        <p class="small muted">${LL("시기가 없는 변수(지형·지질 등)는 모든 시기에 공통으로 쓰입니다. 같은 이름의 변수가 다른 시기 묶음에 있으면 ⑤에서 그 시기로 투영할 수 있습니다.", "Variables without a period (terrain, geology …) are static and used for every period. A variable of the same name in another period group lets you project the model to it in ⑤.")}</p>`, S.stack.length > 0 && !S.lastRun) +
      sec("sp-pres", LL("④ 출현 자료 (종·유적·문화)", "④ Presences (species, sites, cultures)"), `
        ${help("특정 종(동물·식물·사람), 특정 문화나 시대의 유적처럼 분석할 대상을 고릅니다. 열과 값으로 걸러 한 대상만 쓸 수 있습니다.", "Choose what to model: a species (animal, plant, human), or sites of one culture or period; filter by a column and value to model one target.")}
        <label>${LL("출현 자료", "Presences from")}</label><select id="sd-psrc">${dataSheets().map((n) => opt("sheet:" + n, `${LL("SDM 시트", "SDM sheet")}: ${n}`, n === ps)).join("")}${opt("table", LL("일반 GIS의 유적·자료 표", "the GIS site table"))}</select>
        <div class="row2"><div><label>${LL("거르기 열", "Filter column")}</label><select id="sd-pfcol">${opt("", "–")}${presCols().map((c) => opt(c, c)).join("")}</select></div><div><label>${LL("값 (쉼표로 여럿)", "Value(s), comma-separated")}</label><input id="sd-pfval" list="sd-pfvals"><datalist id="sd-pfvals"></datalist></div></div>
        <label>${LL("분석 대상 이름 (결과 제목)", "Target name (for titles)")}</label><input id="sd-label" placeholder="${LL("예: 청동기 취락, 멧돼지, 벼", "e.g. Bronze Age settlements, wild boar, rice")}">
        <p class="small" id="sd-pinfo"></p>`) +
      sec("sp-model", LL("⑤ 모형 설정", "⑤ Model settings"), `
        <div class="row2"><div><label>${LL("모형", "Model")}</label><select id="sd-model">${opt("maxent", "MaxEnt", true)}${opt("glm", "GLM")}${opt("rf", LL("랜덤포레스트", "Random forest"))}</select></div><div class="cond" data-when="sd-model=maxent"><label>${LL("정칙화 β", "Regularisation β")}</label><input type="number" id="sd-beta" value="1" step="0.5" min="0.1"></div></div>
        <div class="checks cond" data-when="sd-model=maxent">${[["l", LL("선형", "linear"), 1], ["q", LL("이차", "quadratic"), 1], ["p", LL("곱", "product")], ["h", LL("힌지", "hinge"), 1], ["auto", LL("자동 (지점 수: <10 l, <15 lq, <80 lqh, 그 이상 lqph)", "auto (by n: <10 l, <15 lq, <80 lqh, else lqph)")]].map(([v, l, c]) => `<label><input type="checkbox" name="sd-feat" value="${v}" ${c ? "checked" : ""}>${l}</label>`).join("")}
          <label><input type="checkbox" id="sd-tune">${LL("특성 × β 조율표 (ENMeval 방식, 오래 걸림)", "features × β tuning table (ENMeval-style; slow)")}</label></div>
        <div class="row2"><div><label>${LL("배경 지점 수", "Background points")}</label><input type="number" id="sd-nbg" value="10000" step="1000"></div><div><label>${LL("배경 영역", "Background area")}</label><select id="sd-bgmode">${opt("grid", LL("격자 전체", "whole grid"), true)}${opt("buffer", LL("출현 지점 반경 안", "within a radius of presences"))}</select></div></div>
        <div class="cond" data-when="sd-bgmode=buffer"><label>${LL("배경 반경 (km)", "Background radius (km)")}</label><input type="number" id="sd-bgkm" value="10" step="1"></div>
        <div class="row3"><div><label>${LL("교차검증 겹", "Folds")}</label><input type="number" id="sd-folds" value="5" min="2" max="10"></div><div><label>${LL("방식", "Mode")}</label><select id="sd-cv">${opt("block", LL("공간 블록", "spatial blocks"), true)}${opt("random", LL("무작위", "random"))}</select></div><div><label>${LL("난수 씨앗", "Seed")}</label><input type="number" id="sd-seed" value="1"></div></div>
        <div class="row2"><div><label>${LL("이진 지도 기준값", "Binary threshold")}</label><select id="sd-thr">${opt("p10", LL("10% 누락 (교차검증)", "10% omission (CV)"), true)}${opt("mtp", LL("최소 출현값", "minimum presence"))}${opt("maxsss", LL("민감도+특이도 최대", "max sens. + spec."))}${opt("fixed", LL("고정값", "fixed value"))}</select></div><div class="cond" data-when="sd-thr=fixed"><label>${LL("고정값", "Value")}</label><input type="number" id="sd-thrv" value="0.5" step="0.05" min="0" max="1"></div></div>
        <label>${LL("다른 시기로 투영", "Project to other periods")}</label><div class="checks" id="sd-projbox">${pgroups.map((g) => `<label><input type="checkbox" name="sd-proj" value="${esc(g)}">${esc(g)}</label>`).join("") || `<span class="small muted">${LL("시기별 변수가 없습니다", "no period groups")}</span>`}</div>`) +
      sec("sp-run", LL("⑥ 실행과 결과 파일", "⑥ Run and result files"), `
        <div class="btnrow"><button type="button" class="btn primary" id="sd-run">${LL("모형 실행", "Run the model")}</button><button type="button" class="btn" id="sd-auto">${LL("①~⑥ 한 번에 실행", "Run ① to ⑥ at once")}</button></div>
        <div id="sd-dl">${dlHTML()}</div>`, !!S.lastRun);
    for (const [id, v, name, value] of keep) {
      if (name && !id) { const e = $$(`#sdm-panels input[name="${name}"]`).find((x) => x.value === value); if (e) e.checked = v; continue; }
      const e = document.getElementById(id); if (!e) continue;
      if (e.type === "checkbox") e.checked = v; else if ([...(e.options || [])].some((o) => o.value === v) || e.tagName !== "SELECT") e.value = v;
    }
    openIds.forEach((id) => { const d = document.getElementById(id); if (d) d.open = true; });
    wire(); fillSheetCols(); renderStack(); fillRasterList(); syncConditional(); presInfo();
  }
  function presCols() {
    const src = val("sd-psrc") || "sheet:" + presSheet();
    if (src === "table") return GG().ed ? GG().ed.cols : [];
    const sh = S.book.sheets[src.slice(6)]; return sh ? sh.cols.filter((c) => !coordSet(sh.cols).has(c)) : [];
  }
  function syncConditional() {
    $$("#sdm-panels .cond").forEach((e) => { const [id, v] = e.dataset.when.split("="); e.hidden = val(id) !== v; });
  }
  function gridText() {
    const g = S.gridInfo; if (!g) return "";
    return `${LL("격자", "grid")} ${g.ncols} × ${g.nrows} (${LL("셀", "cell")} ≈ ${Math.round(g.cell_m)} m) · ${g.bounds[0][0].toFixed(3)}–${g.bounds[1][0].toFixed(3)}°N, ${g.bounds[0][1].toFixed(3)}–${g.bounds[1][1].toFixed(3)}°E · ${LL("고도", "elevation")} ${Math.round(g.min)}–${Math.round(g.max)} m`;
  }
  function fillSheetCols() {
    const n = val("sd-ss"), sh = S.book.sheets[n], box = $("#sd-scols"), per = $("#sd-sper"); if (!box) return;
    if (!sh) { box.innerHTML = `<span class="small muted">${LL("환경 자료 시트가 없습니다. 오른쪽 표에서 ‘+ 시트’로 만드세요.", "No environmental sheet: add one with '+ sheet' in the table.")}</span>`; if (per) per.innerHTML = opt("", "–"); return; }
    const cs = coordSet(sh.cols);
    const pc = sh.cols.find((c) => PERIOD_RE.test(c.trim())) || "";
    const cand = sh.cols.filter((c) => !cs.has(c) && c !== pc && !NAME_RE.test(c));
    box.innerHTML = cand.map((c) => `<label><input type="checkbox" name="sd-sc" value="${esc(c)}" checked>${esc(c)} <span class="muted">(${isNumCol(sh, c) ? LL("숫자", "number") : LL("글자", "text")})</span></label>`).join("") || `<span class="small muted">–</span>`;
    per.innerHTML = opt("", LL("(없음)", "(none)")) + sh.cols.filter((c) => !cs.has(c)).map((c) => opt(c, c, c === pc)).join("");
  }
  function fillRasterList() {
    const box = $("#sd-rr"); if (!box) return;
    const rs = Object.values(GG().rasters).filter((r) => !String(r.key).startsWith("cov_") && !["grid_dem", "sdm_dem"].includes(r.key) && !/^sdm_/.test(r.key) && !["hillshade", "time", "viewshed", "kde", "sdm", "sdmbin", "streams"].includes(r.kind));
    box.innerHTML = rs.map((r) => `<label><input type="checkbox" name="sd-rrk" value="${esc(r.key)}">${esc(r.name)}${r.group ? ` <span class="muted">(${esc(r.group)})</span>` : ""}</label>`).join("") || `<span class="small muted">${LL("일반 GIS ①에서 불러온 래스터가 없습니다", "no rasters loaded in GIS ①")}</span>`;
  }
  function defaultUse(r) { const tg = val("sd-train"); return r.kind !== "streams" && (!r.group || r.group === tg); }
  function renderStack() {
    const tb = $("#sd-stack"); if (!tb) return;
    if (!S.stack.length) { tb.innerHTML = `<tr><td class="small muted">${LL("아직 변수가 없습니다. ①에서 격자를 만들고 ②에서 변수를 만드세요.", "No variables yet: make the grid (①) and variables (②).")}</td></tr>`; return; }
    const wanted = settingAll("use_vars").join(",").split(/[,，;]+/).map((x) => x.trim()).filter(Boolean);
    const fmtv = (v) => (v === null || v === undefined ? "–" : Math.abs(v) >= 1000 ? Math.round(v) : +(+v).toPrecision(4));
    tb.innerHTML = `<thead><tr><th>${LL("사용", "use")}</th><th>${LL("변수", "variable")}</th><th>${LL("시기", "period")}</th><th>${LL("범위", "range")}</th><th>${LL("자료원", "source")}</th><th></th></tr></thead><tbody>` +
      S.stack.map((r) => {
        const nm = r.name + (r.group ? ` [${r.group}]` : "");
        const use = S.useSel.has(r.key) ? S.useSel.get(r.key) : wanted.length ? wanted.some((w) => w === nm || w === r.name) && (!r.group || r.group === val("sd-train") || wanted.includes(nm)) : defaultUse(r);
        return `<tr data-key="${esc(r.key)}"><td><input type="checkbox" name="sd-use" value="${esc(r.key)}" ${use ? "checked" : ""}></td><td>${esc(r.name)}${r.unit ? ` <span class="muted">(${esc(r.unit)})</span>` : ""}</td><td>${esc(r.group || "–")}</td>
          <td class="small">${r.kind === "categorical" ? esc((r.cats || []).slice(0, 4).join(", ") + ((r.cats || []).length > 4 ? " …" : "")) : `${fmtv(r.min)} – ${fmtv(r.max)}`}${r.valid < 99 ? ` <span class="muted">(${Math.round(r.valid)}%)</span>` : ""}</td>
          <td class="small muted">${esc(r.source || "")}</td><td class="nowrap"><button type="button" class="x" data-act="view" title="${LL("지도에 보기", "show on map")}">◐</button><button type="button" class="x" data-act="tif" title="GeoTIFF">⤓</button>${r.key === "grid_dem" ? "" : `<button type="button" class="x" data-act="rm" title="${LL("지우기", "remove")}">×</button>`}</td></tr>`;
      }).join("") + "</tbody>";
    tb.onchange = (e) => { if (e.target.name === "sd-use") S.useSel.set(e.target.value, e.target.checked); };
    $$("tr[data-key]", tb).forEach((tr) => tr.addEventListener("click", async (e) => {
      const a = e.target.dataset.act; if (!a) return; const key = tr.dataset.key;
      if (a === "view") { GG().layers.forEach((l) => { if (l.type === "raster" && String(l.rkey).startsWith("cov_") || l.rkey === "grid_dem") { l.visible = l.rkey === key; GA().drawLayer(l); } }); GA().restack(); GA().renderLayerPanel(); }
      if (a === "tif") { try { await downloadTifs([key]); } catch (err) { toast(err.message); } }
      if (a === "rm") {
        const res = await GA().gisCall("sdm_remove", { keys: [key] }); S.stack = res.stack;
        const l = GG().layers.find((x) => x.rkey === key); if (l) GA().removeLayer(l.id, true); delete GG().rasters[key]; GA().renderLayerPanel(); renderPanels();
      }
    }));
  }
  function presInfo() {
    const e = $("#sd-pinfo"); if (!e) return;
    const pts = presences(true);
    e.textContent = `${LL("출현 지점", "presences")}: ${pts.length}`;
    const dl = $("#sd-pfvals"), c = val("sd-pfcol");
    if (dl) { const all = presences(true, true); dl.innerHTML = c ? [...new Set(all.map((p) => String(p.rec[c] ?? "").trim()).filter(Boolean))].slice(0, 50).map((v) => opt(v, v)).join("") : ""; }
  }
  function presences(quiet, nofilter) {
    const src = val("sd-psrc") || "sheet:" + presSheet();
    let pts = src === "table" ? (window.WBGIS.pointRows() || []) : sheetPoints(src.slice(6));
    const c = val("sd-pfcol"), v = val("sd-pfval").trim();
    if (!nofilter && c && v) { const want = new Set(v.split(/[,，]/).map((x) => x.trim()).filter(Boolean)); pts = pts.filter((p) => want.has(String(p.rec[c] ?? "").trim())); }
    if (!quiet && pts.length < 5) throw new Error(LL(`출현 지점이 ${pts.length}개뿐입니다 (5개 이상 필요).`, `Only ${pts.length} presences (at least 5 needed).`));
    return pts;
  }
  function dlHTML() {
    const r = S.lastRun; if (!r) return `<p class="small muted">${LL("실행하면 적합도·이진 지도 GeoTIFF(EPSG:4326, QGIS·ArcGIS용), ASCII 격자, 지점별 환경값·예측값 CSV, 반응곡선 CSV를 받을 수 있습니다.", "After a run: suitability and binary GeoTIFFs (EPSG:4326 for QGIS / ArcGIS), ASCII grids, CSV of points with covariates and predictions, response curves.")}</p>`;
    return `<b class="small">${LL("결과 파일", "Result files")}</b><div class="btnrow">${r.maps.map((m) => `<button type="button" class="btn tiny" data-tif="${esc(m.key)}" title="${esc(fileBase(m.key))}.tif">${esc(m.name)} (.tif)</button>`).join("")}</div>
      <div class="btnrow">${r.maps.map((m) => `<button type="button" class="btn tiny" data-asc="${esc(m.key)}">${esc(m.name)} (.asc)</button>`).join("")}</div>
      <div class="btnrow">${Object.keys(r.files || {}).map((f) => `<button type="button" class="btn tiny" data-csv="${esc(f)}">${esc(f)}</button>`).join("")}<button type="button" class="btn tiny" data-zip="1">${LL("모두 ZIP (보고서 포함)", "everything as ZIP (with report)")}</button></div>`;
  }

  // ------------------------------------------------------------------ helpers for Python calls
  async function call(op, payload, buffers) { return GA().gisCall(op, payload, buffers); }
  function addCovLayers(res, showLast) {
    const lays = res.layers || [];
    lays.forEach((lay, i) => {
      if (lay.kind === "raster") {
        GG().rasters[lay.key] = Object.assign(GG().rasters[lay.key] || {}, { key: lay.key, name: lay.name, kind: lay.rkind, group: lay.group || "", bounds: lay.bounds });
        GA().addRasterLayer(lay, !!showLast && i === lays.length - 1);
      } else GA().addVectorLayer(lay);
    });
    if (res.stack) S.stack = res.stack;
    GA().refreshRasterLists(); GA().renderLayerPanel();
  }
  function noteAll(res) { (res.notes || []).forEach((n) => logLine(n)); }
  function logLine(m) { const e = $("#sd-log"); if (e) { e.hidden = false; e.insertAdjacentHTML("beforeend", `<li>${esc(m)}</li>`); } status(m); }
  async function busyRun(btn, fn) {
    if (btn) { btn.disabled = true; btn.dataset.label = btn.dataset.label || btn.textContent; btn.textContent = LL("계산 중…", "Running…"); }
    try { return await fn(); } catch (e) { toast(e.message); status(e.message); throw e; } finally { if (btn) { btn.disabled = false; btn.textContent = btn.dataset.label; } }
  }
  const needGrid = () => { if (!S.gridInfo) throw new Error(LL("먼저 ① 격자를 만드세요.", "Make the grid (①) first.")); };

  // ------------------------------------------------------------------ ① grid
  async function makeGrid() {
    window.WBGIS.initMap();
    const res_m = num("sd-res", 200), ext = val("sd-ext");
    let b;
    if (ext === "view") b = GG().map.getBounds();
    else if (ext === "bbox") {
      const s = num("sd-south"), w = num("sd-west"), n = num("sd-north"), e = num("sd-east");
      if (![s, w, n, e].every(Number.isFinite) || s >= n || w >= e) throw new Error(LL("남·서·북·동 좌표를 바르게 넣으세요.", "Enter valid S, W, N, E."));
      b = L.latLngBounds([s, w], [n, e]);
    } else {
      const pts = presences(true); if (pts.length < 2) throw new Error(LL("출현 지점이 2개 이상 있어야 범위를 정할 수 있습니다.", "At least two presences are needed for the extent."));
      const km = num("sd-buf", 8), lat0 = pts.reduce((a, p) => a + p.lat, 0) / pts.length;
      const dla = km / 110.574, dlo = km / (111.32 * Math.cos(lat0 * Math.PI / 180));
      b = L.latLngBounds([Math.min(...pts.map((p) => p.lat)) - dla, Math.min(...pts.map((p) => p.lon)) - dlo], [Math.max(...pts.map((p) => p.lat)) + dla, Math.max(...pts.map((p) => p.lon)) + dlo]);
    }
    let dem;
    if (val("sd-dem") === "loaded") {
      dem = GG().dem; if (!dem) throw new Error(LL("불러온 DEM이 없습니다. 일반 GIS ①에서 DEM을 불러오거나 ‘지형 타일’을 고르세요.", "No DEM loaded: load one in GIS ① or choose terrain tiles."));
    } else {
      const lat = b.getCenter().lat;
      const z = Math.ceil(Math.log2((156543.03 * Math.cos(lat * Math.PI / 180)) / Math.max(15, res_m / 2)));
      status(LL("지형 타일 받는 중…", "Downloading terrain tiles…"));
      const out = await GA().terrainTiles(b.pad(0.02), z, { key: "sdm_dem", name: LL("SDM DEM (지형 타일)", "SDM DEM (terrain tiles)"), maxTiles: 64 });
      GG().rasters[out.info.key] = Object.assign({}, out.info);
      dem = out.info.key;
    }
    const out = await call("sdm_grid", { dem, bounds: [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()], res_m });
    S.gridInfo = out.info;
    // the grid replaces earlier covariates (they belong to another extent)
    const old = S.stack.filter((r) => r.key !== "grid_dem").map((r) => r.key);
    if (old.length) { await call("sdm_remove", { keys: old }); old.forEach((k) => { const l = GG().layers.find((x) => x.rkey === k); if (l) GA().removeLayer(l.id, true); delete GG().rasters[k]; }); }
    GG().rasters[out.info.key] = Object.assign({}, out.info, { kind: "dem" });
    GA().addRasterLayer(out.layer, true);
    S.stack = []; S.lastRun = null; S.useSel.clear();
    GG().map.fitBounds(out.info.bounds);
    GA().refreshRasterLists(); GA().renderLayerPanel();
    logLine(`${LL("격자", "Grid")}: ${gridText()}`);
  }
  // ------------------------------------------------------------------ ② covariates
  async function terrainVars() {
    needGrid();
    const vars = checked('input[name="sd-tv"]'); if (!vars.length) throw new Error(LL("지형 변수를 고르세요.", "Choose terrain variables."));
    const res = await call("sdm_terrain", { vars, stream_km2: num("sd-skm2", 1), tpi_radius: num("sd-tpir", 500) });
    addCovLayers(res, false);
    const st = GG().layers.find((l) => l.rkey === "dem_streams"); if (st) { st.visible = true; st.opacity = 1; GA().drawLayer(st); GA().restack(); }
    noteAll(res);
  }
  function sheetSpec(n, cols, method, percol) { return [n, cols.join(", "), { idw: "IDW", kriging: "크리깅", category: "범주", auto: "자동" }[method] || method, percol || ""].join(" | "); }
  async function sheetVars(n, cols, method, percol, opts = {}) {
    needGrid();
    const sh = S.book.sheets[n]; if (!sh) throw new Error(LL(`시트 없음: ${n}`, `no sheet: ${n}`));
    const pts = sheetPoints(n); if (!pts.length) throw new Error(LL(`${n}: 좌표가 있는 행이 없습니다.`, `${n}: no rows with coordinates.`));
    const groups = percol ? [...new Set(pts.map((p) => String(p.rec[percol] ?? "").trim()).filter(Boolean))] : [""];
    for (const c of cols) {
      if (!sh.cols.includes(c)) { logLine(LL(`${n}: 열 없음 ${c}`, `${n}: no column ${c}`)); continue; }
      const m = method === "auto" ? (isNumCol(sh, c) ? (pts.length >= 25 ? "kriging" : "idw") : "category") : method;
      for (const g of groups) {
        const sub = pts.filter((p) => !g || String(p.rec[percol] ?? "").trim() === g).map((p) => ({ lat: p.lat, lon: p.lon, v: p.rec[c] }));
        const res = await call("sdm_points", { points: sub, name: c, method: m, group: g, power: opts.power || num("sd-spow", 2), max_km: opts.max_km || num("sd-smax", null), unit: "" });
        addCovLayers(res, false); noteAll(res);
      }
    }
    const spec = sheetSpec(n, cols, method, percol);
    S.sheetVars = (S.sheetVars || []).filter((x) => x.split("|")[0].trim() !== n || x.split("|")[1].trim() !== cols.join(", ")).concat([spec]);
  }
  async function osmWater() {
    needGrid();
    const [[s, w], [n, e]] = S.gridInfo.bounds;
    const bb = `${s.toFixed(5)},${w.toFixed(5)},${n.toFixed(5)},${e.toFixed(5)}`;
    const q = `[out:json][timeout:90];(way["waterway"~"^(river|stream|canal|brook)$"](${bb});way["natural"="water"](${bb});relation["natural"="water"](${bb});way["natural"="coastline"](${bb}););out geom;`;
    status(LL("OpenStreetMap 수계 받는 중 (Overpass)…", "Fetching OpenStreetMap water (Overpass)…"));
    let data = null, err = null;
    for (const url of ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]) {
      try { const r = await fetch(url, { method: "POST", body: "data=" + encodeURIComponent(q), headers: { "Content-Type": "application/x-www-form-urlencoded" } }); if (!r.ok) throw new Error(`Overpass HTTP ${r.status}`); data = await r.json(); break; } catch (x) { err = x; }
    }
    if (!data) throw new Error(LL(`OSM 수계를 받지 못했습니다: ${err && err.message}`, `Could not fetch OSM water: ${err && err.message}`));
    const res = await call("sdm_osm", { overpass: data });
    addCovLayers(res, false); noteAll(res);
    GG().map.attributionControl.addAttribution("Water: © OpenStreetMap contributors (ODbL)");
  }
  // climate / palaeoclimate rasters
  const PERIODS = ["LH", "MH", "EH", "YDS", "BA", "HS1", "LGM", "LIG", "MIS19", "mPWP", "M2"];
  function varName(file) {
    const b = file.split("/").pop().replace(/\.[^.]+$/, "");
    const m = b.match(/bio[_-]?0*(\d{1,2})(?!\d)/i); if (m) return "bio" + (+m[1]);
    const t = b.match(/(tmin|tmax|tavg|prec|srad|wind|vapr)[_-]?0*(\d{1,2})(?!\d)/i); if (t) return t[1].toLowerCase() + (+t[2]);
    return b;
  }
  function periodOf(name) {
    for (const p of PERIODS) if (new RegExp(`(^|[^A-Za-z])${p}([^A-Za-z]|$)`, "i").test(name)) return p.toUpperCase() === "MPWP" ? "mPWP" : p.toUpperCase();
    if (/chelsa|wc2|worldclim|present|current|cur_|1981-2010|1970-2000/i.test(name)) return LL("현재", "present");
    return "";
  }
  async function readTiffWindow(tiff, label) {
    const img = await tiff.getImage();
    const [xmin, ymin, xmax, ymax] = img.getBoundingBox();
    const gk = img.getGeoKeys() || {};
    const epsg = +(gk.ProjectedCSTypeGeoKey || gk.GeographicTypeGeoKey || 4326);
    const Wd = img.getWidth(), H = img.getHeight(), rx = (xmax - xmin) / Wd, ry = (ymax - ymin) / H;
    const nod = img.getGDALNoData();
    if (epsg === 4326) {
      const [[s, w], [n, e]] = S.gridInfo.bounds;
      const c0 = Math.max(0, Math.floor((w - xmin) / rx) - 2), c1 = Math.min(Wd, Math.ceil((e - xmin) / rx) + 2);
      const r0 = Math.max(0, Math.floor((ymax - n) / ry) - 2), r1 = Math.min(H, Math.ceil((ymax - s) / ry) + 2);
      if (c1 - c0 < 1 || r1 - r0 < 1) throw new Error(LL(`${label}: 분석 범위 밖의 파일입니다.`, `${label}: the file is outside the extent.`));
      let w2 = c1 - c0, h2 = r1 - r0; const sc = Math.min(1, Math.sqrt(4e6 / (w2 * h2)));
      const opts = { window: [c0, r0, c1, r1], samples: [0] }; if (sc < 1) { w2 = Math.max(2, Math.round(w2 * sc)); h2 = Math.max(2, Math.round(h2 * sc)); Object.assign(opts, { width: w2, height: h2, resampleMethod: "bilinear" }); }
      const band = (await img.readRasters(opts))[0];
      return { arr: Float32Array.from(band), meta: { nrows: h2, ncols: w2, epsg: 4326, x_left: xmin + c0 * rx, y_top: ymax - r0 * ry, dx: (c1 - c0) * rx / w2, dy: (r1 - r0) * ry / h2, nodata: nod } };
    }
    if (![3857].includes(epsg)) await W().PY.ensure(["pyproj"]);
    const sc = Math.min(1, Math.sqrt(4e6 / (Wd * H))), w2 = Math.max(2, Math.round(Wd * sc)), h2 = Math.max(2, Math.round(H * sc));
    const band = (await img.readRasters(sc < 1 ? { width: w2, height: h2, resampleMethod: "bilinear", samples: [0] } : { samples: [0] }))[0];
    return { arr: Float32Array.from(band), meta: { nrows: h2, ncols: w2, epsg, x_left: xmin, y_top: ymax, dx: (xmax - xmin) / w2, dy: (ymax - ymin) / h2, nodata: nod } };
  }
  async function addClimate(entryName, getBuffer, groupIn, source) {
    const name = varName(entryName), group = groupIn !== undefined && groupIn !== "" ? groupIn : periodOf(entryName);
    const base = { name, group, scale: num("sd-cscale", 1), categorical: on("sd-ccat"), source: source || entryName.split("/").pop(), unit: /^bio(1|2|3|4|5|6|7|8|9|10|11)$/.test(name) ? (name === "bio3" ? "%" : name === "bio4" ? "" : "°C") : /^bio1[2-9]$/.test(name) ? "mm" : "" };
    if (/\.asc$/i.test(entryName)) {
      const text = new TextDecoder().decode(await getBuffer());
      return call("sdm_array", Object.assign({ format: "asc", text, epsg: 4326 }, base));
    }
    const GT = await GA().loadGeoTIFF();
    const tiff = await GT.fromArrayBuffer(await getBuffer());
    const { arr, meta } = await readTiffWindow(tiff, entryName);
    return call("sdm_array", Object.assign({ format: "array" }, meta, base), { z: arr });
  }
  async function climateFiles(files) {
    needGrid();
    const want = val("sd-cvars").split(/[,，\s]+/).map((x) => x.trim().toLowerCase()).filter(Boolean);
    const group = val("sd-cgroup").trim();
    const okVar = (n) => !want.length || want.includes(varName(n).toLowerCase());
    for (const f of files) {
      if (/\.zip$/i.test(f.name)) {
        const JSZip = await WBReport.loadJSZip();
        const z = await JSZip.loadAsync(await f.arrayBuffer());
        const entries = Object.values(z.files).filter((e) => !e.dir && /\.(tif|tiff|asc)$/i.test(e.name) && !/__MACOSX/.test(e.name) && okVar(e.name));
        if (!entries.length) { logLine(LL(`${f.name}: 맞는 래스터가 없습니다.`, `${f.name}: no matching rasters.`)); continue; }
        let k = 0;
        for (const e of entries) {
          status(`${f.name}: ${++k}/${entries.length} ${e.name}`);
          const res = await addClimate(e.name, () => e.async("arraybuffer"), group || periodOf(f.name) || periodOf(e.name), `${f.name}/${e.name.split("/").pop()}`);
          addCovLayers(res, false); noteAll(res);
        }
      } else {
        if (!okVar(f.name)) continue;
        const res = await addClimate(f.name, () => f.arrayBuffer(), group, f.name);
        addCovLayers(res, false); noteAll(res);
      }
    }
  }
  async function climateUrl() {
    needGrid();
    const tpl = val("sd-curl").trim(), nums = val("sd-curln").split(/[,，\s]+/).filter(Boolean), group = val("sd-curlg").trim();
    const GT = await GA().loadGeoTIFF();
    for (const n of nums.length ? nums : [""]) {
      const url = tpl.replace("{n}", n);
      status(url);
      const tiff = await GT.fromUrl(url, { allowFullFile: false });
      const { arr, meta } = await readTiffWindow(tiff, url);
      const res = await call("sdm_array", Object.assign({ format: "array" }, meta, { name: varName(url), group: group || periodOf(url), scale: num("sd-cscale", 1), source: url.split("/").slice(2, 3)[0] }), { z: arr });
      addCovLayers(res, false); noteAll(res);
    }
  }
  // vectors
  let shpLib = null;
  function loadShp() {
    if (window.shp) return Promise.resolve(window.shp);
    return shpLib || (shpLib = new Promise((res, rej) => { const s = document.createElement("script"); s.src = "https://cdn.jsdelivr.net/npm/shpjs@4.0.4/dist/shp.min.js"; s.onload = () => res(window.shp); s.onerror = () => { shpLib = null; rej(new Error("shpjs could not be loaded")); }; document.head.appendChild(s); }));
  }
  function kmlToGeoJSON(text) {
    const doc = new DOMParser().parseFromString(text, "application/xml");
    const pc = (s) => s.trim().split(/\s+/).map((t) => t.split(",").map(Number).slice(0, 2)).filter((x) => x.length === 2 && x.every(Number.isFinite));
    const feats = [];
    for (const pm of doc.getElementsByTagName("Placemark")) {
      const props = { name: (pm.getElementsByTagName("name")[0] || {}).textContent || "" };
      for (const d of pm.getElementsByTagName("Data")) props[d.getAttribute("name")] = (d.getElementsByTagName("value")[0] || {}).textContent || "";
      for (const d of pm.getElementsByTagName("SimpleData")) props[d.getAttribute("name")] = d.textContent;
      for (const g of pm.getElementsByTagName("Point")) feats.push({ type: "Feature", properties: props, geometry: { type: "Point", coordinates: pc(g.textContent)[0] } });
      for (const g of pm.getElementsByTagName("LineString")) feats.push({ type: "Feature", properties: props, geometry: { type: "LineString", coordinates: pc(g.getElementsByTagName("coordinates")[0].textContent) } });
      for (const g of pm.getElementsByTagName("Polygon")) {
        const outer = g.getElementsByTagName("outerBoundaryIs")[0], inners = [...g.getElementsByTagName("innerBoundaryIs")];
        const ring = (el) => pc(el.getElementsByTagName("coordinates")[0].textContent);
        if (outer) feats.push({ type: "Feature", properties: props, geometry: { type: "Polygon", coordinates: [ring(outer)].concat(inners.map(ring)) } });
      }
    }
    return { type: "FeatureCollection", features: feats };
  }
  async function readVector(file) {
    let gj;
    if (/\.zip$/i.test(file.name)) { const shp = await loadShp(); gj = await shp(await file.arrayBuffer()); if (Array.isArray(gj)) gj = { type: "FeatureCollection", features: gj.flatMap((x) => x.features) }; }
    else if (/\.kml$/i.test(file.name)) gj = kmlToGeoJSON(await file.text());
    else gj = JSON.parse(await file.text());
    if (gj.type === "Feature") gj = { type: "FeatureCollection", features: [gj] };
    if (!gj.features || !gj.features.length) throw new Error(LL("지물이 없습니다.", "No features."));
    const fields = [...new Set(gj.features.slice(0, 200).flatMap((f) => Object.keys(f.properties || {})))];
    const types = [...new Set(gj.features.map((f) => (f.geometry || {}).type))];
    S.vector = { name: file.name.replace(/\.[^.]+$/, ""), gj, fields, info: `${file.name}: ${gj.features.length} ${LL("지물", "features")} (${types.join(", ")})` };
    GA().addVectorLayer({ key: "sdmvec_" + safe(S.vector.name), name: S.vector.name, geojson: gj, geom: "mixed" });
    renderPanels();
    const f = fields.find((x) => /지질|geol|rock|암|litho|토양|soil|class|type|코드|code|name/i.test(x)); if (f) $("#sd-vfield").value = f;
    if (!val("sd-vname")) $("#sd-vname").value = S.vector.name;
    if (types.every((t) => /Line|Point/.test(t))) $("#sd-vmode").value = "distance";
    const d = $("#sp-cov"); if (d) d.open = true;
  }
  async function vectorVar() {
    needGrid(); if (!S.vector) throw new Error(LL("벡터 파일을 먼저 올리세요.", "Upload a vector file first."));
    const res = await call("sdm_vector", { geojson: S.vector.gj, mode: val("sd-vmode"), field: val("sd-vfield"), name: val("sd-vname") || S.vector.name, group: "" });
    addCovLayers(res, true); noteAll(res);
  }
  async function resampleLoaded() {
    needGrid(); const keys = checked('input[name="sd-rrk"]'); if (!keys.length) throw new Error(LL("래스터를 고르세요.", "Choose rasters."));
    const res = await call("sdm_resample", { keys }); addCovLayers(res, false); noteAll(res);
  }

  // ------------------------------------------------------------------ ⑤⑥ model and downloads
  async function runModel() {
    needGrid();
    const keys = checked('input[name="sd-use"]'); if (!keys.length) throw new Error(LL("③에서 모형에 쓸 변수를 고르세요.", "Choose variables for the model in ③."));
    const pts = presences(false);
    status(LL("scikit-learn 불러오는 중 (처음 한 번)…", "Loading scikit-learn (first time only)…"));
    await W().PY.ensure(["scikit-learn"]);
    const model = val("sd-model"), label = val("sd-label").trim();
    status(LL("모형 계산 중…", "Fitting the model…"));
    const payload = { points: pts.map((p) => ({ lat: p.lat, lon: p.lon })), keys, grid: "grid_dem", model, label, features: checked('input[name="sd-feat"]').includes("auto") ? "auto" : checked('input[name="sd-feat"]').join("") || "lq", tune: !!(document.getElementById("sd-tune") || {}).checked, beta: num("sd-beta", 1),
      n_bg: num("sd-nbg", 10000), bg_mode: val("sd-bgmode"), bg_buffer_km: num("sd-bgkm", 10), folds: num("sd-folds", 5), cv: val("sd-cv"), threshold: val("sd-thr"), threshold_value: num("sd-thrv", 0.5),
      project_groups: checked('input[name="sd-proj"]'), seed: num("sd-seed", 1), show_groups: true };
    const res = await call("sdm", payload);
    // map layers: suitability visible, binary and projections hidden
    (res.layers || []).forEach((lay, i) => { if (lay.kind === "raster") { GG().rasters[lay.key] = { key: lay.key, name: lay.name, kind: lay.rkind, group: lay.group || "" }; GA().addRasterLayer(lay, i === 0); } else GA().addVectorLayer(lay); });
    const presKey = "sdm:" + (val("sd-psrc").startsWith("sheet:") ? val("sd-psrc").slice(6) : "");
    GG().layers.forEach((l) => {
      const cov = l.type === "raster" && (String(l.rkey).startsWith("cov_") || ["grid_dem", "dem_streams", "sdm_dem"].includes(l.rkey));
      const envPts = String(l.key || "").startsWith("sdm:") && l.key !== presKey;
      if ((cov || envPts) && l.visible) { l.visible = false; GA().drawLayer(l); }
    });
    GA().restack(); GA().renderLayerPanel();
    const maps = (res.layers || []).filter((l) => l.kind === "raster").map((l) => ({ key: l.key, name: l.name }));
    S.lastRun = { res, maps, files: res.files || {}, label, model };
    status(LL("GeoTIFF 만드는 중…", "Writing GeoTIFFs…"));
    const tifs = await call("geotiff", { keys: maps.map((m) => m.key) });
    S.tifs = tifs.files || {};
    status("");
    const mname = { maxent: "MaxEnt", glm: "GLM", rf: LL("랜덤포레스트", "Random forest") }[model];
    const settings = [[LL("분석 대상", "Target"), label || "–"], [LL("출현 지점", "Presences"), `${pts.length}${val("sd-pfcol") && val("sd-pfval") ? ` (${val("sd-pfcol")} = ${val("sd-pfval")})` : ""}`],
      [LL("변수", "Variables"), keys.map((k) => { const r = S.stack.find((x) => x.key === k); return r ? r.name + (r.group ? ` [${r.group}]` : "") : k; }).join(", ")],
      [LL("격자", "Grid"), gridText()], [LL("모형", "Model"), mname + (model === "maxent" ? ` (${payload.features}, β = ${payload.beta})` : "")],
      [LL("배경", "Background"), `${payload.n_bg}, ${payload.bg_mode === "buffer" ? `${payload.bg_buffer_km} km` : LL("격자 전체", "whole grid")}`],
      [LL("교차검증", "Cross-validation"), `${payload.folds} × ${payload.cv}`], [LL("기준값", "Threshold"), payload.threshold + (payload.threshold === "fixed" ? ` ${payload.threshold_value}` : "")],
      [LL("투영", "Projection"), payload.project_groups.join(", ") || "–"]];
    const extra = () => ({
      dataAoa: [S.book.sheets[presSheet()] ? S.book.sheets[presSheet()].cols : []].concat(S.book.sheets[presSheet()] ? S.book.sheets[presSheet()].rows : []),
      extraFiles: [].concat(
        maps.filter((m) => S.tifs[m.key]).map((m) => ({ name: `maps/${fileBase(m.key)}.tif`, data: b64bytes(S.tifs[m.key].b64) })),
        Object.entries(S.lastRun.files).map(([n, d]) => ({ name: `tables/${n}`, data: d })),
        [{ name: "sdm_settings.csv", data: "﻿" + settingsRows().map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n") }]),
    });
    GA().showResult("sdm6", `${mname} ${LL("분포 모형", "distribution model")}${label ? " — " + label : ""}`, res, settings, extra);
    renderPanels();
    const d = $("#sp-run"); if (d) d.open = true;
    S.resultExtra = extra;
  }
  /* ASCII file names for result maps (safer in GIS software and download dialogs) */
  function fileBase(key) {
    const per = (g) => (/^[A-Za-z0-9_.-]+$/.test(g) ? g : g === "현재" ? "present" : "period" + (1 + Object.keys(S.lastRun ? S.lastRun.maps : {}).length));
    let m = key.match(/^sdm_pred_(.+)_bin$/); if (m) return "sdm_binary_" + per(m[1]);
    m = key.match(/^sdm_pred_(.+)$/); if (m) return "sdm_suitability_" + per(m[1]);
    return { sdm_pred: "sdm_suitability", sdm_binary: "sdm_binary" }[key] || safe(key);
  }
  const b64bytes = (b64) => { const bin = atob(b64); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; };
  async function downloadTifs(keys) {
    const out = await call("geotiff", { keys });
    const files = Object.entries(out.files || {});
    if (files.length === 1) { const [, f] = files[0]; W().download(`${safe(f.name)}.tif`, new Blob([b64bytes(f.b64)], { type: "image/tiff" })); return; }
    const JSZip = await WBReport.loadJSZip(); const z = new JSZip();
    files.forEach(([, f]) => z.file(`${safe(f.name)}.tif`, b64bytes(f.b64)));
    W().download("sdm_variables_geotiff.zip", await z.generateAsync({ type: "blob" }));
  }
  async function onDl(e) {
    const t = e.target; const r = S.lastRun; if (!r) return;
    try {
      if (t.dataset.tif) { const f = S.tifs[t.dataset.tif]; if (f) W().download(`${fileBase(t.dataset.tif)}.tif`, new Blob([b64bytes(f.b64)], { type: "image/tiff" })); }
      if (t.dataset.asc) { const a = await call("asc", { key: t.dataset.asc }); const b = fileBase(t.dataset.asc); W().download(`${b}.asc`, a.asc, "text/plain"); W().download(`${b}.prj`, a.prj, "text/plain"); }
      if (t.dataset.csv) W().download(t.dataset.csv, r.files[t.dataset.csv], "text/csv");
      if (t.dataset.zip) { const b = document.querySelector('#gr-sdm6 [data-rep="zip"]'); if (b) b.click(); }
    } catch (err) { toast(err.message); }
  }

  // ------------------------------------------------------------------ automatic run from the settings sheet
  async function autoRun(btn) {
    const log = $("#sd-log"); if (log) { log.innerHTML = ""; log.hidden = false; }
    const step = async (label, fn, optional) => {
      logLine("▶ " + label);
      try { await fn(); } catch (e) { if (!optional) throw e; logLine(`${LL("건너뜀", "skipped")}: ${label} — ${e.message}`); }
    };
    await busyRun(btn, async () => {
      await W().PY.init();
      await step(LL("① 격자", "① grid"), makeGrid);
      await step(LL("② 지형 변수", "② terrain variables"), terrainVars);
      const specs = (S.sheetVars && S.sheetVars.length ? S.sheetVars : envSheets().map((n) => sheetSpec(n, autoCols(n), "auto", (S.book.sheets[n].cols.find((c) => PERIOD_RE.test(c.trim())) || ""))))
        .map((s) => s.split("|").map((x) => x.trim()));
      for (const [n, cols, meth, per] of specs) {
        const m = { "idw": "idw", "크리깅": "kriging", "kriging": "kriging", "범주": "category", "category": "category", "자동": "auto", "auto": "auto" }[String(meth || "auto").toLowerCase()] || "auto";
        await step(`② ${n}: ${cols}`, () => sheetVars(n, String(cols).split(/[,，]+/).map((x) => x.trim()).filter(Boolean), m, per || ""), true);
      }
      if (on("sd-osm-auto")) await step(LL("② OSM 수계", "② OSM water"), osmWater, true);
      renderPanels(); applySettings();
      const train = settingVal("train_group"); if (train && $("#sd-train")) { $("#sd-train").value = train; S.useSel.clear(); renderStack(); }
      const pg = settingAll("project_groups").join(",").split(/[,，]+/).map((x) => x.trim()).filter(Boolean);
      $$('input[name="sd-proj"]').forEach((c) => { c.checked = pg.includes(c.value); });
      await step(LL("⑥ 모형", "⑥ model"), runModel);
      logLine(LL("완료", "done"));
    });
  }
  function autoCols(n) {
    const sh = S.book.sheets[n]; const cs = coordSet(sh.cols);
    return sh.cols.filter((c) => !cs.has(c) && !PERIOD_RE.test(c.trim()) && !NAME_RE.test(c));
  }

  // ------------------------------------------------------------------ wiring
  function wire() {
    const click = (id, fn) => { const b = document.getElementById(id); if (b) b.addEventListener("click", () => busyRun(b, () => fn(b)).then(() => renderPanels()).catch(() => {})); };
    $("#sd-book").addEventListener("change", async (e) => { const f = e.target.files[0]; e.target.value = ""; if (!f) return; await loadBook(f.name, await f.arrayBuffer()); });
    $("#sd-ex").addEventListener("click", async () => { const r = await fetch(EXAMPLE); if (!r.ok) { toast(`${EXAMPLE}: HTTP ${r.status}`); return; } await loadBook(EXAMPLE.split("/").pop(), await r.arrayBuffer(), true); });
    $("#sd-exdl").addEventListener("click", () => { const a = document.createElement("a"); a.href = EXAMPLE; a.download = EXAMPLE.split("/").pop(); a.click(); });
    $("#sd-save").addEventListener("click", saveBook);
    $("#sd-new").addEventListener("click", () => { if (!confirm(LL("지금 SDM 시트를 비울까요?", "Clear the SDM sheets?"))) return; setBook(emptyBook()); });
    click("sd-grid", makeGrid); click("sd-terr", terrainVars);
    click("sd-sheet", () => sheetVars(val("sd-ss"), checked('input[name="sd-sc"]'), val("sd-smeth"), val("sd-sper")));
    click("sd-osm", osmWater); click("sd-vgo", vectorVar); click("sd-rgo", resampleLoaded); click("sd-curl-go", climateUrl);
    click("sd-run", runModel);
    $("#sd-auto").addEventListener("click", (e) => autoRun(e.target).then(() => renderPanels()).catch(() => {}));
    $("#sd-alltif").addEventListener("click", () => downloadTifs(S.stack.map((r) => r.key)).catch((e) => toast(e.message)));
    $("#sd-cfile").addEventListener("change", (e) => { const fs = [...e.target.files]; e.target.value = ""; busyRun(null, () => climateFiles(fs)).then(() => { renderPanels(); status(""); }).catch(() => {}); });
    $("#sd-vfile").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) readVector(f).catch((x) => toast(x.message)); });
    $("#sd-ss").addEventListener("change", fillSheetCols);
    $("#sd-psrc").addEventListener("change", () => { const c = $("#sd-pfcol"); c.innerHTML = opt("", "–") + presCols().map((x) => opt(x, x)).join(""); presInfo(); });
    $("#sd-pfcol").addEventListener("change", presInfo); $("#sd-pfval").addEventListener("input", presInfo);
    $("#sd-train").addEventListener("change", () => { S.useSel.clear(); renderStack(); });
    $("#sdm-panels").addEventListener("change", (e) => { if (e.target.tagName === "SELECT") syncConditional(); });
    $("#sd-dl").addEventListener("click", onDl);
  }
  async function loadBook(name, buf, forceAuto) {
    try {
      const book = bookFromParsed(W().parseWorkbook(buf, name));
      if (!book.order.length) throw new Error(LL("시트가 비어 있습니다.", "The workbook is empty."));
      S.useSel.clear(); S.lastRun = null;
      setBook(book); persist();
      if (forceAuto || yes(settingVal("auto"))) {
        toast(LL("설정 시트대로 자동 실행합니다.", "Running automatically with the settings sheet."));
        await autoRun($("#sd-auto"));
        renderPanels();
      }
    } catch (e) { toast(e.message); }
  }
  function saveBook() {
    saveActive();
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(settingsRows()), "설정");
    for (const n of S.book.order) { const sh = S.book.sheets[n]; XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([sh.cols].concat(sh.rows.map((r) => r.map((v) => (v !== "" && Number.isFinite(Number(v)) ? Number(v) : v))))), n.slice(0, 31)); }
    XLSX.writeFile(wb, "sdm_work.xlsx");
  }

  // ------------------------------------------------------------------ mode switch inside the GIS tab
  function setMode(m) {
    S.mode = m;
    $$("#gis-mode button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === m)));
    ["#gis-loader", "#gis-panels", "#recipe-panels", "#gis-editor-card"].forEach((s) => { const e = $(s); if (e) e.hidden = m === "sdm"; });
    ["#sdm-panels", "#sdm-editor-card", "#sdm-logbox"].forEach((s) => { const e = $(s); if (e) e.hidden = m !== "sdm"; });
    if (m === "sdm") {
      if (!S.inited) {
        S.inited = true; GA().init(); window.WBGIS.initMap();
        setupEditorCard(); setBook(emptyBook());
        GG().clickHook = (ll) => { if (S.mode === "sdm" && S.picking) { addPoint(ll.lat, ll.lng); return true; } return false; };
      }
      setTimeout(() => GG().map && GG().map.invalidateSize(), 60);
    }
  }
  function renderModeBar() {
    const bar = $("#gis-mode"); if (!bar) return;
    bar.innerHTML = `<button type="button" data-mode="gis" aria-pressed="${S.mode === "gis"}">${LL("공간·환경 분석", "Spatial analyses")}</button><button type="button" data-mode="sdm" aria-pressed="${S.mode === "sdm"}">${LL("MaxEnt·SDM 작업대", "MaxEnt · SDM workbench")}</button>`;
    $$("button", bar).forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
    const lb = $("#sdm-logbox"); if (lb) lb.innerHTML = `<ul class="small sdlog" id="sd-log" hidden></ul>`;
  }
  document.addEventListener("DOMContentLoaded", () => {
    renderModeBar();
    const prev = W().onTab.gis;
    W().onTab.gis = () => { if (prev) prev(); if (W().wantSdm) { W().wantSdm = false; setMode("sdm"); } };
    W().onLang.push(() => {
      renderModeBar();
      if (!S.inited) return;
      saveActive(); const keepActive = S.active;
      setupEditorCard(); renderTabs(); showSheet(keepActive); renderPanels(); drawSheetPoints();
    });
    if (location.hash === "#sdm") { W().wantSdm = true; W().onTab.gis(); }
  });
  window.WBSDM = { S, setMode, loadBook, autoRun, settingsRows };
})();
