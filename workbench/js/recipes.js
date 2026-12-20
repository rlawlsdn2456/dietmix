/* Isotope–spatial recipes R1–R9 (Cookbook workflow) in the GIS tab: LISA/Gi* with FDR, covariate isoscapes with spatial
 * block CV, geographic assignment with QA, palaeoclimate delta method, sea-level scenarios, sequential-tooth cosine fits,
 * integration of result layers, and a raster calculator. Calculations: py/wb_recipes.py. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const W = () => window.WB;
  const GB = () => window.WBGIS;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const opt = (v, l, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(l ?? v)}</option>`;
  const val = (id) => { const e = document.getElementById(id); return e ? e.value : ""; };
  const num = (id, d) => { const v = parseFloat(val(id)); return Number.isFinite(v) ? v : d; };
  const list = (id) => val(id).split(/[,\s;]+/).map(Number).filter(Number.isFinite);
  const checked = (name) => $$(`input[name="${name}"]`).filter((x) => x.checked).map((x) => x.value);
  const toast = (m) => W().toast(m);

  // ------------------------------------------------------------------ data sources
  function isoEd() { return W().iso && W().iso.ed; }
  function srcCols(src) { const ed = src === "iso" ? isoEd() : GB().G.ed; return ed ? ed.cols : []; }
  function srcPoints(src) {
    if (src !== "iso") return GB().pointRows().map((p) => ({ lat: p.lat, lon: p.lon, id: String(p.id), vals: p.rec }));
    const ed = isoEd(); if (!ed) return [];
    const cols = ed.cols, f = (re) => cols.find((c) => re.test(String(c).trim()));
    const la = f(/^(위도|lat|latitude)$/i) || f(/위도|lat/i), lo = f(/^(경도|lon|lng|longitude)$/i) || f(/경도|lon|lng/i), idc = f(/지점|sample|id|name/i) || cols[0];
    return ed.rows.map((r, i) => { const rec = Object.fromEntries(cols.map((c, j) => [c, r[j]])); return { lat: parseFloat(rec[la]), lon: parseFloat(rec[lo]), id: String(rec[idc] ?? i + 1), vals: rec }; })
      .filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon));
  }
  // one form (e.g. "T03") from the last 'Import data forms': header row found by its id column; example and QC-fail rows dropped
  function formRows(code) {
    for (const [name, aoa] of Object.entries(GB().G.formsTables || {})) {
      if (!new RegExp(`(^|[:/])${code}(_|$)`).test(name)) continue;
      const h = aoa.findIndex((r) => r.some((c) => /^(sample_id|specimen_id|occ_id|site_code)$/.test(String(c).trim())));
      if (h < 0) continue;
      const hdr = aoa[h].map((c) => String(c).trim());
      return aoa.slice(h + 1).map((r) => Object.fromEntries(hdr.map((c, j) => [c, r[j]])))
        .filter((r) => Object.values(r).some((v) => String(v).trim() !== "") && !Object.values(r).some((v) => /예시 행|example row/i.test(String(v))) && String(r.qc_flag || "").trim() !== "fail");
    }
    return [];
  }
  const rasters = (kinds, not) => Object.values(GB().G.rasters).filter((r) => (!kinds || kinds.includes(r.kind)) && !(not || []).includes(r.kind));
  const rOpts = (rs, empty, def) => (empty ? opt("", empty) : "") + rs.map((r) => opt(r.key, `${r.name}${r.group ? " · " + r.group : ""}`, r.key === def)).join("");
  const fOpts = (cols, guess) => { const g = guess && cols.find((c) => guess.test(c)); return opt("", "–") + cols.map((c) => opt(c, c, c === g)).join(""); };
  // options are rebuilt only when the list itself changes, so an open select or a click on a checkbox is never disturbed
  function fill(id, html) {
    const e = document.getElementById(id); if (!e || e.dataset.sig === html) return;
    const v = e.value; e.dataset.sig = html; e.innerHTML = html;
    if (v && [...e.options].some((o) => o.value === v)) e.value = v;
  }
  function fillChecks(id, name, rs) {
    const e = document.getElementById(id), sig = rs.map((r) => r.key + r.name).join("|"); if (!e || e.dataset.sig === sig) return;
    const was = new Set(checked(name)); e.dataset.sig = sig;
    e.innerHTML = rs.map((r) => `<label><input type="checkbox" name="${name}" value="${esc(r.key)}" ${was.has(r.key) ? "checked" : ""}>${esc(r.name)}${r.group ? ` <span class="muted">(${esc(r.group)})</span>` : ""}</label>`).join("") || `<span class="small muted">–</span>`;
  }

  // refill every select / checklist from the current tables and rasters (called whenever the panel is touched)
  function refresh() {
    if (!$("#rc-main") || !GB()) return;
    const env = rasters(null, ["hillshade", "posterior", "mess", "band", "sdmbin"]);
    const gcols = srcCols("gis"), icols = srcCols("iso"), all = rasters(null, ["hillshade"]);
    fill("rc-l-f", fOpts(gcols, /87|sr|d18o|δ18|d13c|d15n/i)); fillChecks("rc-l-cov", "rc-l-c", env);
    fill("rc-i-f", fOpts(srcCols(val("rc-i-src")), /87|sr|d18o/i)); fillChecks("rc-i-cov", "rc-i-c", env);
    fill("rc-i-grid", rOpts(rasters(["dem", "value", "categorical"]), "", GB().G.dem));
    const isos = rasters(["isoscape"]);
    for (const k of [1, 2, 3]) {
      fill(`rc-a-m${k}`, rOpts(isos, k === 1 ? "" : LL("(안 씀)", "(none)")));
      fill(`rc-a-f${k}`, fOpts(gcols, k === 1 ? /87|sr/i : null));
      fill(`rc-a-q${k}`, fOpts(icols, k === 1 ? /^(sr8786|87sr)/i : null));
    }
    fill("rc-a-prior", rOpts(rasters(["sdm", "value"]), LL("(균등)", "(uniform)")));
    fill("rc-a-qcol", fOpts(icols, /use_for|용도/i));
    fill("rc-d-obs", rOpts(all, "")); fill("rc-d-now", rOpts(all, "")); fillChecks("rc-d-past", "rc-d-p", all);
    fill("rc-s-dem", rOpts(rasters(["dem"]), "", GB().G.dem));
    for (const id of ["rc-c-id", "rc-c-x", "rc-c-v"]) fill(id, fOpts(gcols));
    fill("rc-c-band", rOpts(all, LL("(띠 지도 안 만듦)", "(no band map)")));
    fill("rc-g-post", rOpts(rasters(["posterior"]), ""));
    fill("rc-g-hab", rOpts(rasters(["sdm", "value"]), LL("(안 씀)", "(none)")));
    fill("rc-g-time", rOpts(rasters(["time"]), LL("(안 씀)", "(none)")));
    fillChecks("rc-x-r", "rc-x-k", all);
    const nT3 = formRows("T03").length, t3 = $("#rc-c-t3");
    if (t3) t3.textContent = nT3 ? LL(`가져온 양식 T03: ${nT3}행`, `imported form T03: ${nT3} rows`) : LL("가져온 T03 양식 없음 (‘자료 양식 가져오기’)", "no imported T03 form (‘Import data forms’)");
  }

  // ------------------------------------------------------------------ panel
  function build() {
    const box = $("#recipe-panels"); if (!box) return;
    const keep = $$("#recipe-panels select, #recipe-panels input").map((e) => [e.id, e.type === "checkbox" ? e.checked : e.value]);
    const openIds = $$("#recipe-panels details[open]").map((d) => d.id);
    const sub = (id, title, body) => `<details class="more" id="${id}"><summary>${title}</summary><div class="form">${body}</div></details>`;
    box.innerHTML = `<details class="acc" id="rc-main"><summary>${LL("⑥ 동위원소 공간분석 레시피 (R1–R9)", "⑥ Isotope–spatial recipes (R1–R9)")}</summary><div class="form">
      <p class="small muted">${LL("표의 지점과 불러온 래스터로 가야 공간분석 Cookbook의 단계를 바로 실행합니다. 결과 래스터는 지도와 레이어 목록에 들어가 다음 단계의 입력이 됩니다. 같은 일을 R·파이썬 코드로 하려면 ‘코드’ 탭의 견본을 쓰세요.", "Runs the cookbook steps on the table points and loaded rasters. Result rasters join the map and become inputs to later steps. For the same in R or Python code, use the templates in the Code tab.")}</p>
      ${sub("rc-r1", LL("R1 공간 자기상관: Moran's I · LISA · Gi* (FDR)", "R1 Spatial autocorrelation: Moran's I, LISA, Gi* (FDR)"), `
        <div class="row2"><div><label>${LL("값 열", "Value field")}</label><select id="rc-l-f"></select></div><div><label>k ${LL("최근접 이웃", "nearest neighbours")}</label><input type="number" id="rc-l-k" value="6" min="2" max="20"></div></div>
        <label>${LL("공변량 (고르면 회귀 잔차로 검정)", "Covariates (test the regression residuals)")}</label><div class="checks" id="rc-l-cov"></div>
        <div class="row2"><div><label>${LL("순열 횟수", "Permutations")}</label><input type="number" id="rc-l-perm" value="999"></div><div><label>α (FDR)</label><input type="number" id="rc-l-a" value="0.05" step="0.01"></div></div>
        <button type="button" class="btn" id="rc-l-run">${LL("자기상관 분석", "Run")}</button>`)}
      ${sub("rc-r2", LL("R2 공변량 아이소스케이프: IDW · OK · 회귀크리깅 · 랜덤포레스트 + 공간 블록 CV", "R2 Covariate isoscape: IDW, OK, regression kriging, random forest + spatial block CV"), `
        <div class="row2"><div><label>${LL("자료", "Data")}</label><select id="rc-i-src">${opt("iso", LL("아이소스케이프 탭 표 (T05 기준시료)", "Isoscape tab table (T05 baselines)"), true)}${opt("gis", LL("이 탭의 표", "this tab's table"))}</select></div><div><label>${LL("값 열", "Value field")}</label><select id="rc-i-f"></select></div></div>
        <div class="row2"><div><label>${LL("방법", "Method")}</label><select id="rc-i-m">${opt("rk", LL("회귀크리깅", "regression kriging"), true)}${opt("ok", LL("정규크리깅", "ordinary kriging"))}${opt("idw", "IDW")}${opt("rf", LL("랜덤포레스트 (분위 SD)", "random forest (quantile SD)"))}</select></div><div><label>${LL("격자 (해상도·범위)", "Grid (resolution, extent)")}</label><select id="rc-i-grid"></select></div></div>
        <label>${LL("공변량 래스터 (지질, 고도, 해안거리 등)", "Covariate rasters (geology, elevation, distance to coast…)")}</label><div class="checks" id="rc-i-cov"></div>
        <div class="row2"><div><label>${LL("블록 크기 km (비우면 변이도 범위)", "Block size km (empty = variogram range)")}</label><input type="number" id="rc-i-blk" step="1"></div><div><label>${LL("판별하려는 차이 (선택)", "Difference to discriminate (optional)")}</label><input type="number" id="rc-i-d" step="any" placeholder="0.001"></div></div>
        <button type="button" class="btn" id="rc-i-run">${LL("아이소스케이프 (평균 + SD)", "Isoscape (mean + SD)")}</button>`)}
      ${sub("rc-r4", LL("R4 지리 할당: 사후확률면 · 상위 면적 · 검증(QA)", "R4 Geographic assignment: posterior, top area, QA"), `
        <p class="small muted">${LL("대상 개체는 이 탭의 표(양식에서는 T07 값이 붙은 개체)입니다. 아이소스케이프는 R2 결과(평균, SD 자동)를 고릅니다.", "Targets are this tab's table rows (from forms: specimens with T07 values). Isoscapes: R2 results (mean; SD found automatically).")}</p>
        ${[1, 2, 3].map((k) => `<div class="row3"><div><label>${LL("아이소스케이프", "Isoscape")} ${k}</label><select id="rc-a-m${k}"></select></div><div><label>${LL("대상 값 열", "Target field")}</label><select id="rc-a-f${k}"></select></div><div><label>${LL("개체 SD", "Individual SD")}</label><input type="number" id="rc-a-s${k}" step="any" placeholder="0"></div></div>`).join("")}
        <div class="row2"><div><label>${LL("사전확률 래스터 (선택, 예: R6 적합도)", "Prior raster (optional, e.g. R6 suitability)")}</label><select id="rc-a-prior"></select></div><div><label>${LL("상위 면적 비율", "Top area share")}</label><input type="number" id="rc-a-top" value="0.1" step="0.05" min="0.01" max="0.9"></div></div>
        <label class="inline"><input type="checkbox" id="rc-a-qa">${LL("검증: 아이소스케이프 탭 표의 시료를 다시 할당 (출신을 아는 시료)", "QA: reassign known-origin samples from the Isoscape tab table")}</label>
        <div class="row2"><div><label>${LL("검증 행 고르기 열", "QA row filter field")}</label><select id="rc-a-qcol"></select></div><div><label>${LL("값", "Value")}</label><input id="rc-a-qval" value="validation"></div></div>
        <div class="row3">${[1, 2, 3].map((k) => `<div><label>${LL("검증 값 열", "QA field")} ${k}</label><select id="rc-a-q${k}"></select></div>`).join("")}</div>
        <button type="button" class="btn" id="rc-a-run">${LL("할당 계산", "Assign")}</button>`)}
      ${sub("rc-r5", LL("R5 고기후 델타법 (가산 · 비율)", "R5 Palaeoclimate delta method (additive, ratio)"), `
        <div class="row2"><div><label>${LL("현재 관측 (WorldClim·CHELSA)", "Observed present (WorldClim, CHELSA)")}</label><select id="rc-d-obs"></select></div><div><label>${LL("모델 현재", "Model present")}</label><select id="rc-d-now"></select></div></div>
        <label>${LL("모델 과거 (여러 개면 평균 + SD)", "Model past (several = mean + SD)")}</label><div class="checks" id="rc-d-past"></div>
        <div class="row2"><div><label>${LL("방식", "Mode")}</label><select id="rc-d-mode">${opt("additive", LL("가산 (기온)", "additive (temperature)"), true)}${opt("ratio", LL("비율 (강수)", "ratio (precipitation)"))}</select></div><div><label>${LL("시기 이름 (레이어 묶음)", "Period name (layer group)")}</label><input id="rc-d-lab" placeholder="${LL("예: 가야", "e.g. 1600BP")}"></div></div>
        <button type="button" class="btn" id="rc-d-run">${LL("델타 보정", "Apply delta")}</button>`)}
      ${sub("rc-r7", LL("R7 해수면 시나리오 (해안선 · 해안거리)", "R7 Sea-level scenarios (coastline, distance to coast)"), `
        <div class="row2"><div><label>DEM</label><select id="rc-s-dem"></select></div><div><label>${LL("해수면 높이 m (쉼표)", "Sea levels m (commas)")}</label><input id="rc-s-lv" value="2.0, 2.6"></div></div>
        <p class="small muted">${LL("시나리오별 육지 DEM은 ‘보행 시간 권역’(R7 Tobler)의 입력으로 고를 수 있습니다.", "Each scenario's land DEM can be chosen as the input of the walking-time catchments (R7 Tobler).")}</p>
        <button type="button" class="btn" id="rc-s-run">${LL("시나리오 만들기", "Make scenarios")}</button>`)}
      ${sub("rc-r8", LL("R8 순차 치아 코사인 적합 (T12)", "R8 Sequential tooth cosine fits (T12)"), `
        <div class="row2"><div><label>${LL("자료", "Data")}</label><select id="rc-c-src">${opt("t3", LL("양식 T03 (법랑질 순차)", "form T03 (enamel series)"), true)}${opt("gis", LL("이 탭의 표", "this tab's table"))}</select></div><div><label>${LL("동위원소", "Isotope")}</label><select id="rc-c-iso">${opt("d18O", "δ18O (VSMOW)", true)}${opt("d13C", "δ13C (VPDB)")}</select></div></div>
        <p class="small muted" id="rc-c-t3"></p>
        <div class="row3"><div><label>${LL("개체 열", "Specimen")}</label><select id="rc-c-id"></select></div><div><label>${LL("위치 열 (mm)", "Position (mm)")}</label><select id="rc-c-x"></select></div><div><label>${LL("값 열", "Value")}</label><select id="rc-c-v"></select></div></div>
        <div class="row3"><div><label>${LL("띠 지도 래스터 (선택)", "Band raster (optional)")}</label><select id="rc-c-band"></select></div><div><label>${LL("값", "Value")}</label><input type="number" id="rc-c-bv" step="any"></div><div><label>±</label><input type="number" id="rc-c-bt" value="0.25" step="0.05"></div></div>
        <button type="button" class="btn" id="rc-c-run">${LL("코사인 적합", "Fit cosines")}</button>`)}
      ${sub("rc-r9", LL("R9 결과 통합: 할당 × 서식 적합도 × 이동 시간", "R9 Integration: assignment × habitat × travel time"), `
        <div class="row3"><div><label>${LL("할당 확률면 (R4)", "Posterior (R4)")}</label><select id="rc-g-post"></select></div><div><label>${LL("서식 적합도 (R6)", "Habitat (R6)")}</label><select id="rc-g-hab"></select></div><div><label>${LL("이동 시간 (R7)", "Travel time (R7)")}</label><select id="rc-g-time"></select></div></div>
        <div class="row2"><div><label>${LL("시간권 (시간, 쉼표)", "Hours (commas)")}</label><input id="rc-g-h" value="2, 4"></div><div><label>${LL("바닥값 c (3안: post × (c + (1−c)·hab))", "Floors c (post × (c + (1−c)·hab))")}</label><input id="rc-g-c" value="0.3, 0.5, 0.7"></div></div>
        <button type="button" class="btn" id="rc-g-run">${LL("통합", "Combine")}</button>`)}
      ${sub("rc-calc", LL("래스터 계산기", "Raster calculator"), `
        <p class="small muted">${LL("목록에서 고른 래스터가 위에서부터 r1, r2 …입니다. 예: (r1 - r2) / r2, where(r1 > 2, 1, 0), abs(r1 - 0.710) <= 0.001", "Ticked rasters are r1, r2 … from the top, e.g. (r1 - r2) / r2, where(r1 > 2, 1, 0), abs(r1 - 0.710) <= 0.001")}</p>
        <div class="checks" id="rc-x-r"></div><input id="rc-x-e" placeholder="r1 - r2"><input id="rc-x-n" placeholder="${LL("결과 이름", "result name")}">
        <button type="button" class="btn" id="rc-x-run">${LL("계산", "Calculate")}</button>`)}
    </div></details>`;
    for (const [id, v] of keep) { const e = document.getElementById(id); if (!e) continue; if (e.type === "checkbox") e.checked = v; else e.value = v; }
    openIds.forEach((id) => { const d = document.getElementById(id); if (d) d.open = true; });
    if (!box.dataset.wired) { box.dataset.wired = 1; box.addEventListener("toggle", refresh, true); box.addEventListener("focusin", refresh); }
    $("#rc-i-src").addEventListener("change", refresh);
    const click = (id, fn) => $("#" + id).addEventListener("click", (e) => go(e.target, fn));
    click("rc-l-run", runLisa); click("rc-i-run", runIso); click("rc-a-run", runAssign); click("rc-d-run", runDelta);
    click("rc-s-run", runSea); click("rc-c-run", runCos); click("rc-g-run", runCombine); click("rc-x-run", runCalc);
    refresh();
  }

  // ------------------------------------------------------------------ runs
  async function go(btn, fn) {
    const A = GB().api; A.busy(btn, true);
    try { await fn(); } catch (e) { toast(e.message); A.status(e.message); }
    A.busy(btn, false);
  }
  async function call(op, payload, title, settings) {
    const A = GB().api;
    const res = await W().PY.run("recipe", Object.assign({ op, lang: LANG.cur }, payload));
    A.handleLayers(res);
    A.showResult("rc_" + op, title, res, settings);
    return res;
  }
  const need = (pts) => { if (!pts.length) throw new Error(LL("좌표가 있는 지점이 없습니다.", "No points with coordinates.")); return pts; };
  const rn = (k) => (GB().G.rasters[k] || {}).name || k;

  const runLisa = () => { const f = val("rc-l-f"); if (!f) throw new Error(LL("값 열을 고르세요.", "Choose a value field."));
    return call("lisa", { points: need(srcPoints("gis")), field: f, cov_keys: checked("rc-l-c"), k: num("rc-l-k", 6), perms: num("rc-l-perm", 999), alpha: num("rc-l-a", 0.05) },
      LL("R1 공간 자기상관", "R1 Spatial autocorrelation"), [[LL("값", "Value"), f], ["k", num("rc-l-k", 6)], [LL("공변량", "Covariates"), checked("rc-l-c").map(rn).join(", ") || "–"]]); };
  async function runIso() {
    const f = val("rc-i-f"), m = val("rc-i-m"); if (!f) throw new Error(LL("값 열을 고르세요.", "Choose a value field."));
    if (m === "rf") await W().PY.ensure(["scikit-learn"]);
    return call("isoscape_cov", { points: need(srcPoints(val("rc-i-src"))), field: f, method: m, cov_keys: checked("rc-i-c"), grid: val("rc-i-grid"), block_km: num("rc-i-blk", null), discriminate: num("rc-i-d", null) },
      LL("R2 공변량 아이소스케이프", "R2 Covariate isoscape"), [[LL("값", "Value"), f], [LL("방법", "Method"), m.toUpperCase()], [LL("공변량", "Covariates"), checked("rc-i-c").map(rn).join(", ") || "–"]]);
  }
  function runAssign() {
    const pairs = [1, 2, 3].map((k) => ({ mean: val(`rc-a-m${k}`), field: val(`rc-a-f${k}`), sd_ind: num(`rc-a-s${k}`, 0), qa_field: val(`rc-a-q${k}`) || null })).filter((p) => p.mean && p.field);
    if (!pairs.length) throw new Error(LL("아이소스케이프와 대상 값 열을 한 쌍 이상 고르세요.", "Choose at least one isoscape and target field."));
    let qa = [];
    if ($("#rc-a-qa").checked) { const c = val("rc-a-qcol"), v = val("rc-a-qval").trim(); qa = srcPoints("iso").filter((p) => !c || String(p.vals[c] ?? "").trim() === v); }
    const pts = srcPoints("gis").filter((p) => pairs.some((q) => String(p.vals[q.field] ?? "").trim() !== ""));
    return call("assign", { pairs, points: need(pts), prior: val("rc-a-prior"), top: num("rc-a-top", 0.1), qa_points: qa },
      LL("R4 지리 할당", "R4 Geographic assignment"), [[LL("아이소스케이프", "Isoscapes"), pairs.map((p) => `${rn(p.mean)} ← ${p.field}`).join("; ")], [LL("대상", "Targets"), pts.length], [LL("검증 시료", "QA samples"), qa.length]]);
  }
  const runDelta = () => call("delta", { obs: val("rc-d-obs"), now: val("rc-d-now"), past: checked("rc-d-p"), mode: val("rc-d-mode"), label: val("rc-d-lab").trim() },
    LL("R5 델타법", "R5 Delta method"), [[LL("관측", "Observed"), rn(val("rc-d-obs"))], [LL("방식", "Mode"), val("rc-d-mode")]]);
  const runSea = () => call("sealevel", { dem: val("rc-s-dem"), levels: list("rc-s-lv") }, LL("R7 해수면 시나리오", "R7 Sea-level scenarios"), [[LL("해수면", "Levels"), list("rc-s-lv").join(", ") + " m"]]);
  function runCos() {
    const iso = val("rc-c-iso"); let rows = [], crown = {};
    if (val("rc-c-src") === "t3") {
      const t3 = formRows("T03"); if (!t3.length) throw new Error(LL("먼저 양식(T03 포함)을 가져오세요.", "Import the forms (with T03) first."));
      // VPDB → VSMOW (Brand et al. 2014) when the form's computed column is empty
      rows = t3.map((r) => ({ id: r.specimen_id, x: r.dist_ERJ_mm, v: iso === "d13C" ? r.d13C_VPDB : (r.d18O_VSMOW !== "" && r.d18O_VSMOW != null ? r.d18O_VSMOW : (r.d18O_VPDB === "" ? "" : 1.03092 * parseFloat(r.d18O_VPDB) + 30.92)) }));
      for (const r of formRows("T02")) if (r.crown_height_mm !== "" && r.crown_height_mm != null) crown[r.specimen_id] = r.crown_height_mm;
    } else {
      const [i, x, v] = ["rc-c-id", "rc-c-x", "rc-c-v"].map(val); if (!i || !x || !v) throw new Error(LL("개체·위치·값 열을 고르세요.", "Choose specimen, position and value fields."));
      const ed = GB().G.ed; rows = ed.rows.map((r) => ({ id: r[ed.cols.indexOf(i)], x: r[ed.cols.indexOf(x)], v: r[ed.cols.indexOf(v)] })).filter((r) => String(r.id ?? "").trim() !== "");
    }
    return call("cosfit", { rows, isotope: iso, crown, band_key: val("rc-c-band"), band_value: val("rc-c-bv"), band_tol: num("rc-c-bt", 0.25) },
      LL("R8 코사인 적합", "R8 Cosine fits"), [[LL("자료", "Data"), val("rc-c-src") === "t3" ? "T03" : LL("표", "table")], [LL("동위원소", "Isotope"), iso]]);
  }
  const runCombine = () => call("combine", { post: val("rc-g-post"), hab: val("rc-g-hab"), time: val("rc-g-time"), hours: list("rc-g-h"), bases: list("rc-g-c") },
    LL("R9 결과 통합", "R9 Integration"), [[LL("할당", "Posterior"), rn(val("rc-g-post"))], [LL("서식", "Habitat"), rn(val("rc-g-hab")) || "–"], [LL("이동 시간", "Travel time"), rn(val("rc-g-time")) || "–"]]);
  const runCalc = () => call("calc", { keys: checked("rc-x-k"), expr: val("rc-x-e"), name: val("rc-x-n").trim() }, LL("래스터 계산", "Raster calculation"), [[LL("식", "Expression"), val("rc-x-e")]]);

  document.addEventListener("DOMContentLoaded", () => {
    const start = () => { if (!$("#recipe-panels").childElementCount) build(); };
    const prev = W().onTab.gis;
    W().onTab.gis = () => { if (prev) prev(); start(); };
    W().onLang.push(() => { if ($("#recipe-panels").childElementCount) build(); });
    if (location.hash === "#gis") setTimeout(start, 0);
  });
  window.WBRecipes = { refresh, formRows, srcPoints };
})();
