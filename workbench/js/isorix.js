/* IsoriX tab: isoscape (isofit/isoscape), calibration (calibfit/calibscape) and assignment (isofind) for archaeological
 * isotope data, after the R package IsoriX. Three sheets (sources, calibration, samples to assign) in one editor;
 * Python: py/wb_isorix.py. Layers go to the GIS tab (group "IsoriX"); an R script with the same data runs the real package. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const W = () => window.WB;
  const GB = () => window.WBGIS;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const val = (id) => { const e = document.getElementById(id); return e ? e.value : ""; };
  const on = (id) => { const e = document.getElementById(id); return !!(e && e.checked); };
  const KEY = "wb.isorix.sheets";
  const SHEETS = { src: ["지점", "위도", "경도", "고도", "월", "값"], cal: ["유적", "위도", "경도", "고도", "시료값"], asg: ["시료", "시료값", "출토 위도", "출토 경도", "집단"] };
  const S = { inited: false, cur: "src", sheets: null, ed: null, presets: null };
  const SHEET_NAME = () => ({ src: LL("① 원천(기준) 자료", "① sources"), cal: LL("② 보정 시료", "② calibration"), asg: LL("③ 할당할 시료", "③ samples to assign") });

  function load() {
    try { const s = JSON.parse(localStorage.getItem(KEY) || "null"); if (s && s.src) return s; } catch (e) { /* private mode */ }
    return { src: { cols: SHEETS.src, rows: [] }, cal: { cols: SHEETS.cal, rows: [] }, asg: { cols: SHEETS.asg, rows: [] } };
  }
  function save() {
    if (S.ed) S.sheets[S.cur] = { cols: S.ed.cols.slice(), rows: S.ed.rows.filter((r) => r.some((v) => String(v).trim())) };
    try { localStorage.setItem(KEY, JSON.stringify(S.sheets)); } catch (e) { /* quota or private mode */ }
  }
  function show(k) {
    save(); S.cur = k;
    S.ed.setData(S.sheets[k].cols, S.sheets[k].rows);
    document.querySelectorAll("#isx-sheets button").forEach((b) => b.classList.toggle("primary", b.dataset.sheet === k));
    $("#isx-hint").textContent = {
      src: LL("물·강수·식물·소형동물 등 '원천' 측정값. 위치마다 여러 번 잰 값(월별 등)을 그대로 넣으면 위치별 평균·분산으로 묶습니다. 이미 묶은 자료는 n·분산 열을 두세요. 고도가 비면 DEM에서 읽습니다.",
        "Source measurements (water, plants, small fauna). Repeated values per location are aggregated; pre-aggregated data need n and variance columns. Missing elevations are read from the DEM."),
      cal: LL("wild: 정주 동물 등 출처를 아는 시료(유적·위도·경도·시료값). lab: 같은 행에 원천값 열을 함께 두세요. desk 방법은 표가 필요 없습니다.",
        "wild: known-origin sedentary samples (site, lat, lon, sample value). lab: add a source-value column. Desk methods need no table."),
      asg: LL("할당할 개체의 시료값. 출토 위도·경도가 있으면 출토지가 예측 영역 안인지 표에 적습니다. 집단 열은 Fisher 결합의 단위입니다.",
        "Samples to assign. Find-site coordinates mark whether the find site lies inside the region; the group column defines Fisher combinations."),
    }[k];
  }

  function rasterOptions() {
    const R = (GB() && GB().G.rasters) || {};
    const ks = Object.keys(R).filter((k) => !/^isx_(?!dem)/.test(k));
    ks.sort((a, b) => (R[b].kind === "dem") - (R[a].kind === "dem"));
    $("#isx-dem").innerHTML = ks.length ? ks.map((k) => `<option value="${esc(k)}">${esc(R[k].name || k)}</option>`).join("") : `<option value="">${esc(LL("(없음: 아래 버튼으로 받으세요)", "(none: download below)"))}</option>`;
    if (ks.includes("isx_dem_src")) $("#isx-dem").value = "isx_dem_src";
  }

  function build() {
    const root = $("#tab-isorix");
    const term = (k, ko, en, c) => `<label class="chk"><input type="checkbox" name="isx-fix" value="${k}"${c ? " checked" : ""}> ${LL(ko, en)}</label>`;
    root.innerHTML = `<div class="layout"><aside class="panel">
      <h2>${LL("IsoriX 산지 추정", "IsoriX origin inference")}</h2>
      <p class="small muted">${LL("IsoriX(Courtiol & Rousset 2017; Courtiol et al. 2019)의 isofit → isoscape → calibfit → isofind 흐름을 고고학 자료(δ¹⁸O·δ²H·⁸⁷Sr/⁸⁶Sr)에 맞춰 브라우저에서 재구현했습니다. 결과는 '배제되지 않는 영역'이며 출신지를 단정하지 않습니다.",
        "The IsoriX workflow (isofit → isoscape → calibfit → isofind) re-implemented in the browser for archaeological δ18O, δ2H and 87Sr/86Sr. Results are regions not excluded, never origins.")}
        <a href="#" id="isx-guide">${LL("해설서 보기", "Read the guide")}</a></p>
      <div class="btnrow"><button type="button" class="btn" id="isx-example">${LL("예제 넣기 (SYNTHETIC)", "Load example (SYNTHETIC)")}</button>
        <label class="btn">${LL("엑셀 가져오기", "Import Excel")}<input type="file" id="isx-file" accept=".xlsx,.xls,.csv" hidden></label>
        <button type="button" class="btn" id="isx-xlsx">${LL("엑셀로 저장", "Save as Excel")}</button></div>
      <h2>① isoscape (isofit · isoscape)</h2>
      <div class="form">
        <label>${LL("값 이름", "Value label")} <input id="isx-label" placeholder="δ18O 강수 (‰ VSMOW)"></label>
        <label>${LL("구조 래스터 (DEM)", "Structural raster (DEM)")} <select id="isx-dem"></select></label>
        <button type="button" class="btn tiny" id="isx-getdem">${LL("원천 지점 범위의 DEM 받기", "Download a DEM for the sources")}</button>
        <fieldset><legend>${LL("고정효과 (mean_model_fix)", "Fixed effects (mean_model_fix)")}</legend>
          ${term("elev", "고도", "elevation", true)}${term("lat_abs", "|위도|", "|latitude|", true)}${term("lat_2", "위도²", "latitude²")}${term("long", "경도", "longitude")}${term("long_2", "경도²", "longitude²")}</fieldset>
        <label>${LL("Matérn ν (매끄러움)", "Matérn ν")} <select id="isx-nu"><option value="est">${LL("추정", "estimate")}</option><option>0.5</option><option>1.5</option><option>2.5</option></select></label>
        <label>${LL("월 고르기 (예: 6-8 또는 1,2,12, 비우면 전체)", "Months (e.g. 6-8 or 1,2,12; empty = all)")} <input id="isx-months"></label>
        <label class="chk"><input type="checkbox" id="isx-disp" checked> ${LL("잔차분산 모형(disp_fit) 적합", "Fit the dispersion model")}</label>
        <label class="chk"><input type="checkbox" id="isx-cmp" checked> ${LL("고정효과 조합 비교 (cAIC)", "Compare fixed effects (cAIC)")}</label>
        <label>${LL("격자 긴 변 최대 셀 수", "Max grid side (cells)")} <input id="isx-side" type="number" value="220" min="40" max="500"></label>
      </div>
      <button type="button" class="btn primary run" id="isx-run1">${LL("① isoscape 만들기", "① Build the isoscape")}</button>
      <h2>② ${LL("보정", "Calibration")} (calibfit · calibscape)</h2>
      <div class="form">
        <label>${LL("방법", "Method")} <select id="isx-method">
          <option value="wild">wild — ${LL("출처를 아는 정주 생물 (권장)", "known-origin sedentary organisms (preferred)")}</option>
          <option value="lab">lab — ${LL("시료·원천 짝 자료", "paired sample and source values")}</option>
          <option value="desk">desk — ${LL("발표된 식: 시료 ~ 원천", "published: sample ~ source")}</option>
          <option value="desk_inverse">desk_inverse — ${LL("발표된 식: 원천 ~ 시료", "published: source ~ sample")}</option></select></label>
        <div id="isx-desk" hidden>
          <label>${LL("미리 넣은 식", "Preset")} <select id="isx-preset"><option value="">—</option></select></label>
          <label>${LL("절편", "intercept")} <input id="isx-a" inputmode="decimal"></label><label>${LL("기울기", "slope")} <input id="isx-b" inputmode="decimal"></label>
          <label>${LL("절편 SE", "intercept SE")} <input id="isx-sa" inputmode="decimal"></label><label>${LL("기울기 SE", "slope SE")} <input id="isx-sb" inputmode="decimal"></label>
          <label>${LL("잔차분산 (SD 아님)", "residual variance (not SD)")} <input id="isx-rv" inputmode="decimal"></label>
          <span id="isx-inv" hidden><label>N <input id="isx-n" inputmode="numeric"></label>
          <label>${LL("원천 평균의 부호 (sign_mean_Y)", "sign of the source mean")} <select id="isx-sign"><option value="-1">−1</option><option value="1">+1</option></select></label></span>
          <p class="small muted">${LL("RMA(축소 주축) 회귀식은 쓰지 마십시오. 미리 넣은 식의 잔차분산은 예시값이니 원논문 값으로 바꾸세요.", "Do not use RMA fits. Preset residual variances are examples: replace them with published values.")}</p>
        </div>
      </div>
      <button type="button" class="btn primary run" id="isx-run2">${LL("② 보정", "② Calibrate")}</button>
      <h2>③ ${LL("산지 추정", "Assignment")} (isofind)</h2>
      <div class="form">
        <label>${LL("기준 p값 (cutoff)", "p cutoff")} <input id="isx-cut" type="number" value="0.05" step="0.01" min="0.001" max="0.5"></label>
        <label class="chk"><input type="checkbox" id="isx-resid"> ${LL("isoscape 잔차분산도 더하기 (보정 자료가 없을 때)", "Add the isoscape residual variance (no calibration data)")}</label>
      </div>
      <button type="button" class="btn primary run" id="isx-run3">${LL("③ 산지 추정", "③ Assign")}</button>
      <h2>R</h2>
      <button type="button" class="btn" id="isx-r">${LL("IsoriX R 스크립트 + 자료 ZIP", "IsoriX R script + data (ZIP)")}</button>
      <p class="small muted">${LL("데스크톱 R에서 실제 IsoriX(spaMM)로 같은 분석을 돌려 이 탭의 결과와 비교할 수 있습니다.", "Run the real IsoriX (spaMM) on the same data in desktop R and compare.")}</p>
    </aside>
    <div class="results">
      <div class="edcard"><div class="btnrow" id="isx-sheets">${Object.entries(SHEET_NAME()).map(([k, n]) => `<button type="button" class="btn tiny" data-sheet="${k}">${esc(n)}</button>`).join("")}</div>
        <p class="small muted" id="isx-hint"></p><div id="isx-table"></div></div>
      <div id="isx-r1"></div><div id="isx-r2"></div><div id="isx-r3"></div>
    </div></div>`;
    S.sheets = load();
    S.ed = new WBEditor.TableEditor($("#isx-table"), { t: window.t, onchange: () => save(), onselect: () => {} });
    show("src");
    $("#isx-sheets").onclick = (e) => { const b = e.target.closest("button[data-sheet]"); if (b) show(b.dataset.sheet); };
    $("#isx-example").onclick = example;
    $("#isx-file").onchange = importFile;
    $("#isx-xlsx").onclick = exportXlsx;
    $("#isx-getdem").onclick = (e) => getDem(e.target);
    $("#isx-run1").onclick = (e) => step(e.target, 1);
    $("#isx-run2").onclick = (e) => step(e.target, 2);
    $("#isx-run3").onclick = (e) => step(e.target, 3);
    $("#isx-r").onclick = rZip;
    $("#isx-guide").onclick = (e) => { e.preventDefault(); guide(); };
    $("#isx-method").onchange = () => { const m = val("isx-method"); $("#isx-desk").hidden = !/^desk/.test(m); $("#isx-inv").hidden = m !== "desk_inverse"; };
    $("#isx-preset").onchange = () => {
      const p = S.presets && S.presets[val("isx-preset")]; if (!p) return;
      $("#isx-a").value = +p.intercept.toFixed(4); $("#isx-b").value = +p.slope.toFixed(5); $("#isx-rv").value = +p.resid_var.toFixed(4); $("#isx-sa").value = ""; $("#isx-sb").value = "";
    };
    W().PY.run("isorix", { op: "presets", lang: LANG.cur }).then((p) => {
      S.presets = p;
      $("#isx-preset").innerHTML = `<option value="">—</option>` + Object.entries(p).map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("");
    }).catch(() => {});
    rasterOptions();
    S.inited = true;
  }

  async function example() {
    const ex = await W().PY.run("isorix", { op: "example", lang: LANG.cur });
    S.sheets = { src: ex.sources, cal: ex.calib, asg: ex.assign };
    S.cur = "src"; S.ed.setData(ex.sources.cols, ex.sources.rows); save(); show("src");
    $("#isx-label").value = "δ18O SYNTHETIC (‰ VSMOW)"; $("#isx-method").value = "wild"; $("#isx-method").onchange();
    W().toast(ex.note);
  }
  async function importFile(e) {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    const wb = XLSX.read(await f.arrayBuffer());
    const aoa = (n) => XLSX.utils.sheet_to_json(wb.Sheets[n], { header: 1, defval: "", raw: false }).filter((r) => r.some((v) => String(v).trim()));
    const pick = { src: /원천|기준|source|gnip|baseline/i, cal: /보정|calib/i, asg: /할당|assign|시료|sample|개체/i };
    let n = 0;
    save();
    for (const [k, re] of Object.entries(pick)) {
      const name = wb.SheetNames.find((s) => re.test(s));
      if (name) { const a = aoa(name); if (a.length) { S.sheets[k] = { cols: a[0].map(String), rows: a.slice(1) }; n++; } }
    }
    if (!n) { const a = aoa(wb.SheetNames[0]); if (a.length) S.sheets[S.cur] = { cols: a[0].map(String), rows: a.slice(1) }; }
    S.ed.setData(S.sheets[S.cur].cols, S.sheets[S.cur].rows); save();
    W().toast(n ? LL(`시트 ${n}개를 이름(원천·보정·할당)으로 맞춰 넣었습니다.`, `${n} sheets matched by name.`) : LL("첫 시트를 지금 보고 있는 표에 넣었습니다.", "First sheet loaded into the current table."));
  }
  function exportXlsx() {
    save();
    const wb = XLSX.utils.book_new();
    for (const [k, n] of Object.entries({ src: "원천", cal: "보정", asg: "할당" })) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([S.sheets[k].cols, ...S.sheets[k].rows]), n);
    XLSX.writeFile(wb, "isorix_workbook.xlsx");
  }

  function gisReady() { GB().api.init(); GB().initMap(); }
  async function getDem(btn) {
    save();
    const ll = sheetLatLon(S.sheets.src);
    if (!ll.length) { W().toast(LL("원천 표에 위도·경도가 필요합니다.", "The source table needs lat/lon.")); return; }
    const la = ll.map((p) => p[0]), lo = ll.map((p) => p[1]);
    const pad = (a) => Math.max(0.2, (Math.max(...a) - Math.min(...a)) * 0.12);
    btn.disabled = true;
    try {
      gisReady();
      const b = L.latLngBounds([Math.min(...la) - pad(la), Math.min(...lo) - pad(lo)], [Math.max(...la) + pad(la), Math.max(...lo) + pad(lo)]);
      const out = await GB().api.terrainTiles(b, 10, { key: "isx_dem_src", name: LL("IsoriX 구조 래스터 (DEM)", "IsoriX structural raster (DEM)"), maskSea: true });
      GB().api.registerRaster(out.info, out.layer, false); GB().api.refreshRasterLists();
      rasterOptions();
      W().toast(LL("DEM을 받았습니다 (바다는 결측). ① isoscape 만들기를 누르세요.", "DEM downloaded (sea masked). Build the isoscape next."));
    } catch (e) { W().toast(String(e.message || e)); } finally { btn.disabled = false; }
  }
  function sheetLatLon(sh) {
    const ci = (re) => sh.cols.findIndex((c) => re.test(String(c).trim()));
    const a = ci(/^(위도|lat|latitude)$/i), b = ci(/^(경도|lon|lng|long|longitude)$/i);
    if (a < 0 || b < 0) return [];
    return sh.rows.map((r) => [WBEditor.parseCoord(r[a]), WBEditor.parseCoord(r[b])]).filter((p) => Number.isFinite(p[0]) && Number.isFinite(p[1]));
  }
  function months() {
    const s = val("isx-months").trim(); if (!s) return null;
    const out = new Set();
    for (const part of s.split(/[,\s]+/)) { const m = part.match(/^(\d+)(?:-(\d+))?$/); if (!m) continue; const a = +m[1], b = m[2] ? +m[2] : a; for (let k = a; k <= b; k++) if (k >= 1 && k <= 12) out.add(k); }
    return [...out];
  }
  function params(n) {
    if (n === 1) return { op: "fit", sources: S.sheets.src, dem: val("isx-dem"), fix: [...document.querySelectorAll("input[name=isx-fix]:checked")].map((x) => x.value),
      nu: val("isx-nu"), months: months(), disp: on("isx-disp"), compare: on("isx-cmp"), max_side: +val("isx-side") || 220, label: val("isx-label").trim() };
    if (n === 2) return { op: "calib", method: val("isx-method"), calib: S.sheets.cal, preset: val("isx-preset"), intercept: val("isx-a"), slope: val("isx-b"),
      intercept_se: val("isx-sa"), slope_se: val("isx-sb"), resid_var: val("isx-rv"), N: val("isx-n"), sign_mean_Y: val("isx-sign") };
    return { op: "find", assign: S.sheets.asg, cutoff: +val("isx-cut") || 0.05, add_residvar: on("isx-resid") };
  }
  async function step(btn, n) {
    save();
    btn.disabled = true;
    const box = $(`#isx-r${n}`);
    box.innerHTML = `<p class="muted">${esc(LL("계산 중… (위치 수에 따라 수십 초)", "Computing… (may take tens of seconds)"))}</p>`;
    try {
      if (n === 1) gisReady();
      const res = await W().PY.run("isorix", Object.assign(params(n), { lang: LANG.cur }));
      W().renderResults(box, res, "isx" + n);
      if (res.layers && res.layers.length) { gisReady(); GB().api.handleLayers(res); }
      if (n === 1) { $("#isx-r2").innerHTML = ""; $("#isx-r3").innerHTML = ""; }
      if (n === 2) $("#isx-r3").innerHTML = "";
    } catch (e) { box.innerHTML = `<p class="err">${esc(String(e.message || e))}</p>`; } finally { btn.disabled = false; }
  }

  // ------------------------------------------------------------------ R script for the real package
  function colIdx(cols, re) { const i = cols.findIndex((c) => re.test(String(c).trim())); return i < 0 ? null : cols[i]; }
  const nv = (id) => { const x = parseFloat(val(id)); return Number.isFinite(x) ? String(x) : "NA"; };
  function rCol(name) { return name ? `d[[${JSON.stringify(name)}]]` : "NA"; }
  async function rZip(e) {
    save();
    const btn = e.target; btn.disabled = true;
    try {
      const JSZip = await window.WBReport.loadJSZip(), z = new JSZip();
      const csv = (sh) => XLSX.utils.sheet_to_csv(XLSX.utils.aoa_to_sheet([sh.cols, ...sh.rows]));
      for (const [k, n] of Object.entries({ src: "sources", cal: "calib", asg: "assign" })) z.file(`data/${n}.csv`, "\ufeff" + csv(S.sheets[k]));
      const s = S.sheets.src.cols, c = S.sheets.cal.cols, a = S.sheets.asg.cols;
      const id = colIdx(s, /지점|source_?id|station|^id$|유적|site/i), la = colIdx(s, /^(위도|lat|latitude)$/i), lo = colIdx(s, /^(경도|lon|lng|long|longitude)$/i);
      const el = colIdx(s, /고도|elev/i), mo = colIdx(s, /^(월|month)$/i), v = colIdx(s, /^(값|source_value|value|평균)$/i);
      const fix = ["elev", "lat_abs", "lat_2", "long", "long_2"].map((k) => `${k} = ${document.querySelector(`input[name=isx-fix][value=${k}]`).checked ? "TRUE" : "FALSE"}`).join(", ");
      const ll = sheetLatLon(S.sheets.src), LA = ll.map((p) => p[0]), LO = ll.map((p) => p[1]);
      const ext = ll.length ? `long_min = ${Math.min(...LO).toFixed(2)}, long_max = ${Math.max(...LO).toFixed(2)}, lat_min = ${Math.min(...LA).toFixed(2)}, lat_max = ${Math.max(...LA).toFixed(2)}` : "";
      const m = val("isx-method"), mm = months();
      let cal;
      if (m === "wild") cal = `d <- read.csv("data/calib.csv", check.names = FALSE, fileEncoding = "UTF-8-BOM")\ncal_data <- data.frame(site_ID = ${rCol(colIdx(c, /유적|site/i))}, lat = ${rCol(colIdx(c, /위도|lat/i))}, long = ${rCol(colIdx(c, /경도|lon/i))}, sample_value = ${rCol(colIdx(c, /시료값|sample_?value/i))})\ncalib <- calibfit(data = cal_data, isofit = fit, method = "wild")`;
      else if (m === "lab") cal = `d <- read.csv("data/calib.csv", check.names = FALSE, fileEncoding = "UTF-8-BOM")\ncal_data <- data.frame(sample_value = ${rCol(colIdx(c, /시료값|sample_?value/i))}, source_value = ${rCol(colIdx(c, /원천값|source_?value/i))})\ncalib <- calibfit(data = cal_data, method = "lab")`;
      else cal = `cal_data <- data.frame(intercept = ${nv("isx-a")}, slope = ${nv("isx-b")}, intercept_se = ${nv("isx-sa")}, slope_se = ${nv("isx-sb")}, resid_var = ${nv("isx-rv")}${m === "desk_inverse" ? `, N = ${nv("isx-n")}, sign_mean_Y = ${nv("isx-sign")}` : ""})\ncalib <- calibfit(data = cal_data, method = "${m}")`;
      const R = `# IsoriX — ${LL("고고 자연과학 워크벤치에서 내보낸 스크립트", "script exported from the Archaeo-Science Workbench")}
# ${LL("압축을 푼 폴더를 작업 폴더로 두고 실행하세요 (RStudio: Session > Set Working Directory > To Source File Location).", "Run with the unzipped folder as the working directory.")}
# install.packages("IsoriX")   # spaMM, terra ${LL("가 함께 설치됩니다", "are installed with it")}
library(IsoriX)
dir.create("out", showWarnings = FALSE)

## 1. prepsources
d <- read.csv("data/sources.csv", check.names = FALSE, fileEncoding = "UTF-8-BOM")
raw <- data.frame(source_ID = ${rCol(id)}, lat = ${rCol(la)}, long = ${rCol(lo)}, elev = ${rCol(el)}, source_value = ${rCol(v)}${mo ? `, month = ${rCol(mo)}` : ""})
src <- prepsources(raw${mm && mo ? `, month = c(${mm.join(", ")})` : ""})

## 2. isofit (${LL("고정효과는 탭에서 고른 것과 같음", "same fixed effects as in the tab")})
fit <- isofit(data = src, mean_model_fix = list(${fix}))
plot(fit)
fit
# ${LL("모형 비교: 다른 mean_model_fix로 fit2를 만든 뒤", "model comparison: fit fit2 with another mean_model_fix, then")} AIC(fit, fit2)

## 3. ${LL("구조 래스터와 isoscape", "structural raster and isoscape")}
elev <- getelev(file = "elevation.tif", z = 7, ${ext}, margin_pct = 10)
elev_r <- terra::rast("elevation.tif")
struct <- prepraster(elev_r, isofit = fit, aggregation_factor = 0)
scape <- isoscape(raster = struct, isofit = fit)
plot(scape, which = "mean"); plot(scape, which = "mean_predVar"); plot(scape, which = "mean_residVar"); plot(scape, which = "mean_respVar")
terra::writeRaster(scape$isoscapes, "out/isoscape.tif", overwrite = TRUE)

## 4. calibfit (${m})
${cal}
plot(calib)
cs <- calibscape(isoscape = scape, calibfit = calib)
plot(cs)

## 5. isofind
d <- read.csv("data/assign.csv", check.names = FALSE, fileEncoding = "UTF-8-BOM")
asg <- data.frame(sample_ID = ${rCol(colIdx(a, /시료$|sample_?id|^id$|개체/i))}, sample_value = ${rCol(colIdx(a, /시료값|sample_?value/i))})
res <- isofind(data = asg, isoscape = scape, calibfit = calib)
plot(res, who = "group")
plot(res, who = 1:min(6, nrow(asg)))
terra::writeRaster(res$group$pv, "out/group_pv.tif", overwrite = TRUE)
# ${LL("유의한 p값 = 그 위치에서 오지 않았다는 근거. p > 0.05 영역은 '배제되지 않는 곳'일 뿐 출신지가 아닙니다.", "Significant p = evidence the sample did not come from there; p > 0.05 only means not excluded.")}
`;
      z.file("isorix.R", R); z.folder("out");
      W().download("isorix_R_project.zip", await z.generateAsync({ type: "blob" }), "application/zip");
    } catch (err) { W().toast(String(err.message || err)); } finally { btn.disabled = false; }
  }

  async function guide() {
    const box = $("#isx-r1");
    try {
      const md = await fetch("docs/isorix_guide.ko.md").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.text(); });
      box.innerHTML = `<div class="manual">${window.WBManual.render(md).html}</div>`;
      box.scrollIntoView({ behavior: "smooth" });
    } catch (e) { box.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  }

  W().onTab.isorix = () => { if (!S.inited) build(); else rasterOptions(); };
  if (location.hash === "#isorix") W().onTab.isorix();
})();
