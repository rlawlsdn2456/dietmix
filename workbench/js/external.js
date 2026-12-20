/* GIS tab: external data. Korea Heritage Service designated heritage (weekly snapshot of the open API, since the API
 * sends no CORS header) and IsoArcH measurements (live export API, CORS open). Only the chosen filters are sent. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const W = () => window.WB;
  const GB = () => window.WBGIS;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const opt = (v, l, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(l ?? v)}</option>`;
  const ISO = "https://explorer.isoarch.org";
  const S = { khs: null, hits: [] };

  function bounds() { GB().api.init(); const m = GB().api.initMap(); return m && m.getBounds(); }
  const inView = (b, lat, lon) => !b || (lat >= b.getSouth() && lat <= b.getNorth() && lon >= b.getWest() && lon <= b.getEast());

  // ------------------------------------------------------------------ 국가유산청
  async function khs() {
    if (S.khs) return S.khs;
    const r = await fetch("data/khs_heritage.json");
    if (!r.ok) throw new Error(LL("국가유산청 자료 사본이 아직 없습니다 (주 1회 갱신 작업이 만듭니다).", "The heritage snapshot is not there yet (a weekly job builds it)."));
    const d = await r.json(), ix = Object.fromEntries(d.cols.map((c, i) => [c, i]));
    S.khs = { meta: d, rows: d.rows.map((x) => Object.fromEntries(Object.entries(ix).map(([c, i]) => [c, x[i]]))) };
    return S.khs;
  }
  async function khsFill() {
    const K = await khs(), kinds = {}, sido = new Set();
    K.rows.forEach((r) => { kinds[r.kind] = (kinds[r.kind] || 0) + 1; sido.add(r.sido); });
    const want = new Set(["사적", "시도기념물", "문화유산자료"]);
    $("#xk-kind").innerHTML = Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<label><input type="checkbox" name="xk-kind" value="${esc(k)}" ${want.has(k) ? "checked" : ""}>${esc(k)} <span class="muted">${n}</span></label>`).join("");
    $("#xk-sido").innerHTML = opt("", LL("전체", "all")) + [...sido].sort().map((s) => opt(s)).join("");
    $("#xk-meta").textContent = LL(`자료: ${K.meta.source}, ${K.meta.updated} 기준 ${K.rows.length}건(좌표 있는 것).`, `Data: ${K.meta.source}, ${K.rows.length} records with coordinates as of ${K.meta.updated}.`);
  }
  async function khsFind() {
    const K = await khs(), kinds = new Set($$('input[name="xk-kind"]:checked').map((e) => e.value));
    const sido = $("#xk-sido").value, q = $("#xk-q").value.trim(), b = $("#xk-view").checked ? bounds() : null, live = $("#xk-live").checked;
    S.hits = K.rows.filter((r) => kinds.has(r.kind) && (!sido || r.sido === sido) && (!q || (r.name + r.hanja + r.sigungu).includes(q)) && (!live || !r.cancelled) && inView(b, r.lat, r.lon));
    $("#xk-out").innerHTML = `<p class="small">${LL(`${S.hits.length}건`, `${S.hits.length} records`)}</p><ul class="small">${S.hits.slice(0, 12).map((r) => `<li>${esc(r.name)} · ${esc(r.kind)} · ${esc(r.sido)} ${esc(r.sigungu)}</li>`).join("")}${S.hits.length > 12 ? "<li>…</li>" : ""}</ul>`;
    $("#xk-add").disabled = $("#xk-layer").disabled = !S.hits.length;
  }
  function khsToTable() {
    const ed = GB().G.ed, ci = (c) => ed.ensureCol(c);
    ["유적", "위도", "경도", "유형", "비고"].forEach(ci);
    const have = new Set(ed.rows.map((r) => `${r[ed.colIndex("유적")]}|${r[ed.colIndex("위도")]}`));
    let n = 0;
    for (const r of S.hits) {
      if (have.has(`${r.name}|${r.lat}`)) continue;
      ed.addRow({ "유적": r.name, "위도": r.lat, "경도": r.lon, "유형": r.kind, "비고": `국가유산청 ${r.sido} ${r.sigungu} ${r.asno}${r.cancelled ? " (지정 해제)" : ""}` }, false); n++;
    }
    W().toast(LL(`표에 ${n}건을 넣었습니다 (이미 있는 ${S.hits.length - n}건 제외).`, `${n} rows added (${S.hits.length - n} already there).`));
  }
  function khsToLayer() {
    const feats = S.hits.map((r) => ({ type: "Feature", properties: { [LL("이름", "name")]: r.name, [LL("종목", "kind")]: r.kind, [LL("소재지", "place")]: `${r.sido} ${r.sigungu}` }, geometry: { type: "Point", coordinates: [r.lon, r.lat] } }));
    GB().api.handleLayers({ layers: [{ kind: "vector", geom: "point", color: "#b5179e", name: LL(`국가유산 (${feats.length})`, `Heritage (${feats.length})`), key: "khs_" + Date.now(), geojson: { type: "FeatureCollection", features: feats } }] });
    W().toast(LL("지도에 국가유산 레이어를 올렸습니다.", "Heritage layer added to the map."));
  }

  // ------------------------------------------------------------------ IsoArcH
  const UNIT = { "‰vpdb": "VPDB", "‰air": "AIR", "‰vcdt": "VCDT", "‰vsmow": "VSMOW" };
  function isoName(c, mineral) {
    if (c === "δ13C (‰vpdb)") return mineral ? "d13C_탄산염" : "d13C_콜라겐";
    if (c === "δ15N (‰air)") return "d15N_콜라겐";
    if (c === "δ34S (‰vcdt)") return "d34S_콜라겐";
    const m = c.match(/^δ(\d+)([A-Z][a-z]?) \((‰\w+)\)$/);
    return m ? `d${m[1]}${m[2]}_${mineral ? "" : "콜라겐_"}${UNIT[m[3]] || m[3]}` : c;
  }
  const KEEP = { "Sample identifier": "ID", "Location name": "유적", "Latitude": "위도", "Longitude": "경도", "Material type": "재료", "Taxon name": "분류군", "Sample type": "시료유형", "Bone": "부위",
    "Relative dating - lower limit": "연대_하한", "Relative dating - upper limit": "연대_상한", "Relative dating timescale": "연대_기준", "Biological sex": "성별", "Biological age category": "연령",
    "collagen yield (%)": "수율", "%C": "%C", "%N": "%N", "C:N": "C:N", "Short references": "문헌", "Dataset DOI": "DOI" };
  function isoRows(wb) {
    const byId = new Map(), cols = [];
    const add = (c) => { if (!cols.includes(c)) cols.push(c); };
    for (const [sheet, mineral] of [["Organic measures", false], ["Mineral measures", true]]) {
      const ws = wb.Sheets[sheet]; if (!ws) continue;
      for (const r of XLSX.utils.sheet_to_json(ws, { defval: "" })) {
        const id = r["Sample identifier"] || `${sheet}:${byId.size}`, o = byId.get(id) || {};
        for (const [c, v] of Object.entries(r)) {
          if (v === "" || /uncertainty/i.test(c)) continue;
          const k = KEEP[c] || (/^(δ|87Sr|Sr conc)/.test(c) ? isoName(c, mineral) : null);
          if (k) { o[k] = v; add(k); }
        }
        byId.set(id, o);
      }
    }
    return { cols, rows: [...byId.values()] };
  }
  async function isoFetch(btn) {
    const code = ($("#xi-cc").value === "*" ? $("#xi-cc2").value : $("#xi-cc").value).trim().toUpperCase();
    if (!/^[A-Z]{3}$/.test(code)) { W().toast(LL("ISO 3자리 국가 코드를 넣으세요 (예: KOR).", "Enter a 3-letter ISO country code (e.g. KOR).")); return; }
    btn.disabled = true; const st = $("#xi-out"); st.textContent = LL("IsoArcH에 내보내기 요청 중…", "Requesting an IsoArcH export…");
    try {
      const r1 = await fetch(`${ISO}/api/v1/exports`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filters: { country_code: [code] } }) });
      if (!r1.ok) throw new Error(`IsoArcH HTTP ${r1.status}`);
      const ex = await r1.json(); st.textContent = LL(`${ex.meta && ex.meta.total} 행 내려받는 중…`, `Downloading ${ex.meta && ex.meta.total} rows…`);
      const r2 = await fetch(`${ex.download_url}?format=flat`); if (!r2.ok) throw new Error(`IsoArcH HTTP ${r2.status}`);
      const JSZip = await window.WBReport.loadJSZip(), zip = await JSZip.loadAsync(await r2.arrayBuffer());
      const xf = Object.values(zip.files).find((f) => /\.xlsx$/i.test(f.name)); if (!xf) throw new Error(LL("내려받은 파일에 엑셀이 없습니다.", "No workbook in the download."));
      const wb = XLSX.read(await xf.async("arraybuffer"), { type: "array" });
      let { cols, rows } = isoRows(wb);
      const b = $("#xi-view").checked ? bounds() : null;
      rows = rows.filter((r) => inView(b, +r["위도"], +r["경도"]));
      if (!rows.length) throw new Error(LL("조건에 맞는 자료가 없습니다 (지도 화면을 넓혀 보세요).", "Nothing matches (try a wider map view)."));
      const ds = wb.Sheets.Datasets ? XLSX.utils.sheet_to_json(wb.Sheets.Datasets) : [];
      const to = $("#xi-to").value, ed = to === "gis" ? GB().G.ed : to === "iso" ? W().iso.ed : W().stats.ed;
      if (ed.nonEmptyCount() && !confirm(LL("대상 표를 IsoArcH 자료로 바꿀까요?", "Replace the target table with the IsoArcH data?"))) { st.textContent = ""; return; }
      ed.setData(cols, rows);
      const refs = ds.map((d) => `${d["Dataset title"]} (doi:${d["Dataset DOI"]}, ${d["Dataset license"] || "?"})`);
      st.innerHTML = `<p class="small">${esc(LL(`${rows.length}개 시료를 넣었습니다.`, `${rows.length} samples loaded.`))}</p><p class="small muted">${esc(LL("인용할 데이터셋:", "Datasets to cite:"))}<br>${refs.map(esc).join("<br>")}<br>IsoArcH: ${esc(ISO)} · ${esc(ex.query_url || "")}</p>`;
      if (to !== "gis") W().toast(LL(`${to === "iso" ? "아이소스케이프" : "통계"} 탭 표에 넣었습니다.`, `Loaded into the ${to === "iso" ? "Isoscapes" : "Statistics"} tab.`));
    } catch (e) { st.textContent = e.message; } finally { btn.disabled = false; }
  }

  // ------------------------------------------------------------------ panel
  function build() {
    const box = $("#ext-panels"); if (!box) return;
    const open = !!$("#ext-main[open]");
    box.innerHTML = `<details class="acc" id="ext-main" ${open ? "open" : ""}><summary>${LL("외부 자료 연동: 국가유산청 · IsoArcH", "External data: Korea Heritage Service, IsoArcH")}</summary><div class="form">
      <b class="small">${LL("국가유산청 지정·등록 유산 (위치 점)", "Korea Heritage Service designated heritage (points)")}</b>
      <p class="small muted" id="xk-meta"></p>
      <div class="checks" id="xk-kind"></div>
      <div class="row3"><div><label>${LL("시도", "Province")}</label><select id="xk-sido"></select></div><div><label>${LL("이름·시군구", "Name or county")}</label><input id="xk-q"></div><div><label>&nbsp;</label><label class="inline"><input type="checkbox" id="xk-view" checked>${LL("지도 화면 안만", "map view only")}</label></div></div>
      <label class="inline"><input type="checkbox" id="xk-live" checked>${LL("지정 해제된 것 빼기", "skip cancelled designations")}</label>
      <div class="btnrow"><button type="button" class="btn tiny primary" id="xk-find">${LL("찾기", "Find")}</button><button type="button" class="btn tiny" id="xk-add" disabled>${LL("유적 표에 넣기", "Add to site table")}</button><button type="button" class="btn tiny" id="xk-layer" disabled>${LL("지도 레이어로", "As map layer")}</button></div>
      <div id="xk-out"></div>
      <p class="small muted">${LL("좌표는 지정 유산의 대표 지점이며 지정구역 경계가 아닙니다. 국보·보물 같은 동산은 소장처 위치입니다. 출처 표기: 국가유산청.", "Coordinates are representative points, not designated boundaries; movable heritage sits at its holding institution. Credit: Korea Heritage Service.")}</p>
      <hr><b class="small">${LL("IsoArcH 동위원소 자료 (실시간)", "IsoArcH isotope data (live)")}</b>
      <div class="row3"><div><label>${LL("국가", "Country")}</label><select id="xi-cc">${[["KOR", LL("한국", "Korea")], ["JPN", LL("일본", "Japan")], ["CHN", LL("중국", "China")], ["MNG", LL("몽골", "Mongolia")], ["RUS", LL("러시아", "Russia")], ["TWN", LL("대만", "Taiwan")], ["*", LL("직접 입력", "other")]].map(([v, l], i) => opt(v, l, !i)).join("")}</select></div><div><label>${LL("ISO3 코드", "ISO3 code")}</label><input id="xi-cc2" placeholder="VNM"></div><div><label>${LL("넣을 곳", "Load into")}</label><select id="xi-to">${opt("stats", LL("통계 탭", "Statistics tab"), true)}${opt("iso", LL("아이소스케이프 탭", "Isoscapes tab"))}${opt("gis", LL("이 탭 유적 표", "this tab's table"))}</select></div></div>
      <label class="inline"><input type="checkbox" id="xi-view">${LL("지도 화면 안만", "map view only")}</label>
      <button type="button" class="btn tiny primary" id="xi-go">${LL("IsoArcH에서 받기", "Get from IsoArcH")}</button>
      <div id="xi-out"></div>
      <p class="small muted">${LL("explorer.isoarch.org의 공개 내보내기 API로 국가 코드만 보냅니다. 콜라겐(유기)과 무기(탄산염·Sr) 측정을 시료 번호로 합칩니다. 데이터셋마다 DOI와 이용 조건(대개 CC-BY 4.0)을 따르세요.", "Only the country code is sent to the public export API of explorer.isoarch.org. Organic and mineral measures are joined by sample identifier. Cite each dataset's DOI and follow its licence (usually CC-BY 4.0).")}</p>
    </div></details>`;
    const click = (id, fn) => $("#" + id).addEventListener("click", (e) => Promise.resolve(fn(e.currentTarget)).catch((err) => W().toast(err.message)));
    click("xk-find", khsFind); click("xk-add", khsToTable); click("xk-layer", khsToLayer); click("xi-go", isoFetch);
    $("#ext-main").addEventListener("toggle", (e) => { if (e.target.open && !$("#xk-kind").childElementCount) khsFill().catch((err) => { $("#xk-meta").textContent = err.message; }); });
    if (open) khsFill().catch(() => {});
  }
  document.addEventListener("DOMContentLoaded", () => {
    const start = () => { if (!$("#ext-panels").childElementCount) build(); };
    const prev = W().onTab.gis;
    W().onTab.gis = () => { if (prev) prev(); start(); };
    W().onLang.push(() => { if ($("#ext-panels").childElementCount) build(); });
    if (location.hash === "#gis") setTimeout(start, 0);
  });
  window.WBExternal = { isoRows, isoName };
})();
