/* Space & environment (GIS) tab: map with a layer panel, site table with map picking, DEM loading
 * (terrain tiles, GeoTIFF, ASCII grid, SRTM .hgt), terrain and spatial analyses, SDM, SPD, and the
 * state the layout composer reads (window.WBGIS). Analyses run in Python (py/wb_gis.py, wb_sdm.py, wb_spd.py). */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const W = () => window.WB;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const opt = (v, l, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(l ?? v)}</option>`;
  const R = 6378137;
  const PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948", "#5c5b57", "#00a0b0"];
  const RAMP = ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"];
  const G = { map: null, layers: [], seq: 0, ed: null, rasters: {}, base: null, basemaps: {}, picking: false, curves: null, dem: null };

  // ------------------------------------------------------------------ helpers
  const toast = (m) => W().toast(m);
  const status = (m) => { const e = $("#gis-status"); if (e) e.textContent = m || ""; };
  async function gisCall(op, payload, buffers) {
    const out = await W().PY.run("gis", Object.assign({ op, lang: LANG.cur }, payload), buffers ? { buffers } : undefined);
    return out;
  }
  function busy(btn, on, label) {
    if (!btn) return;
    if (on) { btn.dataset.label = btn.textContent; btn.disabled = true; btn.textContent = label || LL("계산 중…", "Running…"); }
    else { btn.disabled = false; btn.textContent = btn.dataset.label || btn.textContent; }
  }
  const val = (id) => { const e = document.getElementById(id); return e ? e.value : ""; };
  const num = (id, d) => { const v = parseFloat(val(id)); return Number.isFinite(v) ? v : d; };
  const on = (id) => { const e = document.getElementById(id); return !!(e && e.checked); };
  const checked = (sel) => $$(sel).filter((x) => x.checked).map((x) => x.value);

  // ------------------------------------------------------------------ map and layers
  function initMap() {
    if (G.map) return G.map;
    const map = L.map("gmap", { zoomControl: true }).setView([35.25, 128.82], 11);
    G.basemaps = {
      osm: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap contributors", crossOrigin: "anonymous" }),
      topo: L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", { maxZoom: 17, attribution: "© OpenStreetMap contributors, SRTM · © OpenTopoMap (CC-BY-SA)", crossOrigin: "anonymous" }),
      sat: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 19, attribution: "Tiles © Esri — Esri, Maxar, Earthstar Geographics", crossOrigin: "anonymous" }),
      none: null,
    };
    const key = W().store.get("wb.vworld");
    if (key) G.basemaps.vworld = L.tileLayer(`https://api.vworld.kr/req/wmts/1.0.0/${encodeURIComponent(key)}/Base/{z}/{y}/{x}.png`, { maxZoom: 19, attribution: "© VWorld (국토교통부)" });
    G.base = "osm"; G.basemaps.osm.addTo(map);
    L.control.scale({ imperial: false }).addTo(map);
    map.on("click", (e) => { if (G.clickHook && G.clickHook(e.latlng)) return; if (G.picking) addLocation(e.latlng.lat, e.latlng.lng); });
    G.map = map;
    G.ptsLayer = addLayer({ key: "pts", name: LL("유적·자료 지점", "Sites and samples"), type: "points", style: defaultStyle() }, true);
    renderLayerPanel();
    return map;
  }
  function setBase(b) {
    if (G.basemaps[G.base]) G.basemaps[G.base].remove();
    G.base = b;
    if (G.basemaps[b]) G.basemaps[b].addTo(G.map).bringToBack();
  }
  function paneFor(l) {
    const name = "p" + l.id;
    if (!G.map.getPane(name)) G.map.createPane(name);
    return name;
  }
  function restack() {
    // layers[0] is drawn on top
    const n = G.layers.length;
    G.layers.forEach((l, i) => { const p = G.map.getPane("p" + l.id); if (p) p.style.zIndex = String(400 + (n - i) * 2 + (l.type === "raster" ? 0 : 1)); });
  }
  function addLayer(def, noPanel) {
    const l = Object.assign({ id: ++G.seq, visible: true, opacity: def.type === "raster" ? 0.8 : 1 }, def);
    // re-running an analysis replaces its layer in the same place; new layers go below the points,
    // vectors above rasters (the first item of G.layers is drawn on top)
    let at = -1;
    if (l.key) { const old = G.layers.find((x) => x.key === l.key); if (old) { at = G.layers.indexOf(old); l.visible = old.visible; l.opacity = old.opacity; removeLayer(old.id, true); } }
    if (at < 0) {
      if (l.type === "points") at = 0;
      else if (l.type === "vector") { at = G.layers.findIndex((x) => x.type !== "points"); if (at < 0) at = G.layers.length; }
      else { at = G.layers.findIndex((x) => x.type === "raster"); if (at < 0) at = G.layers.length; }
    }
    G.layers.splice(at, 0, l);
    drawLayer(l); restack();
    if (!noPanel) renderLayerPanel();
    return l;
  }
  function removeLayer(id, silent) {
    const i = G.layers.findIndex((x) => x.id === id); if (i < 0) return;
    const l = G.layers[i];
    if (l.leaflet) l.leaflet.remove();
    G.layers.splice(i, 1);
    if (l.rkey && !silent) gisCall("remove", { keys: [l.rkey] }).catch(() => {});
    if (!silent) renderLayerPanel();
  }
  function drawLayer(l) {
    if (l.leaflet) { l.leaflet.remove(); l.leaflet = null; }
    if (!G.map) return;
    const pane = paneFor(l);
    if (l.type === "raster") {
      l.leaflet = L.imageOverlay("data:image/png;base64," + l.png, l.bounds, { pane, opacity: l.opacity, interactive: false });
      if (l.visible) l.leaflet.addTo(G.map);
      const img = l.leaflet.getElement && l.leaflet.getElement(); if (img) img.style.imageRendering = "auto";
      return;
    }
    if (l.type === "vector") {
      l.leaflet = L.geoJSON(l.geojson, {
        pane,
        style: (f) => vectorStyle(l, f),
        pointToLayer: (f, ll) => L.circleMarker(ll, Object.assign({ pane, radius: f.properties.centre ? 4 : 6 }, vectorStyle(l, f))),
        onEachFeature: (f, lyr) => { const p = f.properties || {}; const keys = Object.keys(p).filter((k) => !["color", "index", "centre"].includes(k)); if (keys.length) lyr.bindPopup(keys.map((k) => `<b>${esc(k)}</b>: ${esc(typeof p[k] === "number" ? +p[k].toFixed(4) : p[k])}`).join("<br>")); },
      });
      if (l.visible) l.leaflet.addTo(G.map);
      return;
    }
    if (l.type === "points") {
      l.leaflet = L.layerGroup(pointMarkers(l, pane));
      if (l.visible) l.leaflet.addTo(G.map);
    }
  }
  function vectorStyle(l, f) {
    const p = f.properties || {}, op = l.opacity;
    if (l.role === "contours") return { color: "#7a4e1d", weight: p.index ? 1.2 : 0.6, opacity: 0.9 * op };
    if (l.role === "isochrones") { const t = p.minutes || 0, mx = Math.max(...l.geojson.features.map((x) => x.properties.minutes || 0), 1); return { color: rampColor(1 - t / mx), weight: 2, dashArray: "5 3", opacity: op }; }
    if (l.role === "sde") return { color: p.color || "#e34948", weight: 2, fill: !!p.centre, fillColor: p.color, fillOpacity: 0.9 * op, opacity: op, dashArray: p.centre ? null : "6 3" };
    if (l.role === "hotspot") return { color: "#1a1b1d", weight: 0.8, fillColor: p.color || "#999", fillOpacity: op, opacity: op };
    if (l.role === "sdmpts") return { color: "#ffffff", weight: 1, fillColor: p.color || l.color || "#1a1b1d", fillOpacity: 0.95 * op, opacity: op };
    return { color: l.color || "#2a78d6", weight: 1.5, opacity: op, fillOpacity: 0.2 * op };
  }
  function rampColor(f) {
    f = Math.min(1, Math.max(0, f)); const x = f * (RAMP.length - 1), i = Math.min(RAMP.length - 2, Math.floor(x)), w = x - i;
    const a = RAMP[i].match(/\w\w/g).map((h) => parseInt(h, 16)), b = RAMP[i + 1].match(/\w\w/g).map((h) => parseInt(h, 16));
    return "#" + a.map((v, k) => Math.round(v + (b[k] - v) * w).toString(16).padStart(2, "0")).join("");
  }

  // ------------------------------------------------------------------ point styling
  function defaultStyle() { return { mode: "single", field: "", color: "#e34948", size: 7, label: "", pie: [], pieScale: false, shape: "circle" }; }
  function pointRows() {
    if (!G.ed) return [];
    const recs = G.ed.rows.map((r) => Object.fromEntries(G.ed.cols.map((c, j) => [c, r[j]])));
    const cc = coordCols(false);
    if (!cc) return [];
    return recs.map((rec, i) => {
      let ll = null;
      if (cc.gps) { const p = WBEditor.parseLocation(rec[cc.gps]); ll = p && !p.short ? p : null; }
      else { const a = WBEditor.parseCoord(rec[cc.lat]), b = WBEditor.parseCoord(rec[cc.lon]); ll = Number.isFinite(a) && Number.isFinite(b) && Math.abs(a) <= 90 && Math.abs(b) <= 180 ? { lat: a, lon: b } : null; }
      return ll ? { lat: ll.lat, lon: ll.lon, row: i, rec, name: rec[nameCol()] || rec[idCol()] || `#${i + 1}`, id: rec[idCol()] || i + 1 } : null;
    }).filter(Boolean);
  }
  function styleInfo(l) {
    // categories / classes used by markers and by legends in the layout composer
    const st = l.style, pts = pointRows();
    if (st.mode === "category" && st.field) {
      const cats = [...new Set(pts.map((p) => String(p.rec[st.field] ?? "").trim() || "–"))];
      const colors = Object.fromEntries(cats.map((c, i) => [c, (st.colors && st.colors[c]) || PAL[i % PAL.length]]));
      return { kind: "category", cats, colors, colorOf: (p) => colors[String(p.rec[st.field] ?? "").trim() || "–"] };
    }
    if (st.mode === "graduated" && st.field) {
      const v = pts.map((p) => parseFloat(p.rec[st.field])).filter(Number.isFinite).sort((a, b) => a - b);
      const q = [0, 0.2, 0.4, 0.6, 0.8, 1].map((f) => v.length ? v[Math.min(v.length - 1, Math.round(f * (v.length - 1)))] : 0);
      const cls = (x) => (Number.isFinite(x) ? Math.min(4, Math.max(0, q.findIndex((b, i) => i > 0 && x <= b) - 1)) : -1);
      return { kind: "graduated", breaks: q, colors: RAMP, colorOf: (p) => { const c = cls(parseFloat(p.rec[st.field])); return c < 0 ? "#bbbbbb" : RAMP[c]; } };
    }
    if (st.mode === "pie" && st.pie.length) {
      return { kind: "pie", fields: st.pie, colors: Object.fromEntries(st.pie.map((f, i) => [f, PAL[i % PAL.length]])) };
    }
    return { kind: "single", colorOf: () => st.color };
  }
  function pieSVG(values, colors, size) {
    const tot = values.reduce((a, b) => a + b, 0) || 1, r = size / 2;
    let a0 = -Math.PI / 2, out = "";
    values.forEach((v, i) => {
      if (v <= 0) return;
      const a1 = a0 + (v / tot) * 2 * Math.PI;
      if (v / tot > 0.9999) { out += `<circle cx="${r}" cy="${r}" r="${r - 0.5}" fill="${colors[i]}"/>`; return; }
      const x0 = r + (r - 0.5) * Math.cos(a0), y0 = r + (r - 0.5) * Math.sin(a0), x1 = r + (r - 0.5) * Math.cos(a1), y1 = r + (r - 0.5) * Math.sin(a1);
      out += `<path d="M${r},${r} L${x0.toFixed(2)},${y0.toFixed(2)} A${r - 0.5},${r - 0.5} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${x1.toFixed(2)},${y1.toFixed(2)} Z" fill="${colors[i]}"/>`;
      a0 = a1;
    });
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">${out}<circle cx="${r}" cy="${r}" r="${r - 0.5}" fill="none" stroke="#1a1b1d" stroke-width="0.8"/></svg>`;
  }
  function pointMarkers(l, pane) {
    const st = l.style, info = styleInfo(l), pts = pointRows();
    const maxTot = info.kind === "pie" ? Math.max(1, ...pts.map((p) => st.pie.reduce((a, f) => a + (parseFloat(p.rec[f]) || 0), 0))) : 1;
    return pts.map((p) => {
      let m;
      if (info.kind === "pie") {
        const vals = st.pie.map((f) => Math.max(0, parseFloat(p.rec[f]) || 0)), tot = vals.reduce((a, b) => a + b, 0);
        const size = Math.round(st.pieScale ? 14 + 26 * Math.sqrt(tot / maxTot) : st.size * 4);
        m = L.marker([p.lat, p.lon], { pane, icon: L.divIcon({ className: "pieicon", html: pieSVG(vals, st.pie.map((f) => info.colors[f]), size), iconSize: [size, size], iconAnchor: [size / 2, size / 2] }) });
      } else {
        m = L.circleMarker([p.lat, p.lon], { pane, radius: st.size, color: "#1a1b1d", weight: 1, fillColor: info.colorOf(p), fillOpacity: l.opacity, opacity: l.opacity });
      }
      m.bindPopup(Object.entries(p.rec).filter(([, v]) => String(v).trim() !== "").slice(0, 14).map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)}`).join("<br>") +
        `<br><a href="https://www.google.com/maps/search/?api=1&query=${p.lat},${p.lon}" target="_blank" rel="noopener">Google Maps</a> · <a href="https://earth.google.com/web/@${p.lat},${p.lon},300a,15000d,35y,0h,0t,0r" target="_blank" rel="noopener">Google Earth</a>`);
      m.on("click", () => G.ed && G.ed.select(p.row, true));
      if (st.label && String(p.rec[st.label] ?? "").trim()) m.bindTooltip(esc(p.rec[st.label]), { permanent: true, direction: "right", className: "maplabel", offset: [st.size + 2, 0], pane });
      return m;
    });
  }
  function redrawPoints() { if (G.ptsLayer) { drawLayer(G.ptsLayer); restack(); } }

  // ------------------------------------------------------------------ layer panel
  function legendHTML(l) {
    if (l.type === "raster" && l.legend && l.legend.stops && l.rkind !== "hillshade") {
      const u = l.legend.unit ? ` ${l.legend.unit}` : "";
      return `<div class="lgbar" style="background:linear-gradient(90deg,${l.legend.stops.join(",")})"></div><div class="lgends"><span>${(+l.legend.vmin.toPrecision(4))}${u}</span><span>${(+l.legend.vmax.toPrecision(4))}${u}</span></div>`;
    }
    if (l.type === "vector" && l.legendItems) return l.legendItems.map(([t, c]) => `<div class="lgitem"><i style="background:${c}"></i>${esc(t)}</div>`).join("");
    if (l.type === "points") {
      const info = styleInfo(l);
      if (info.kind === "category") return info.cats.slice(0, 12).map((c) => `<div class="lgitem"><i style="background:${info.colors[c]}"></i>${esc(c)}</div>`).join("");
      if (info.kind === "graduated") return info.colors.map((c, i) => `<div class="lgitem"><i style="background:${c}"></i>${(+info.breaks[i].toPrecision(4))} – ${(+info.breaks[i + 1].toPrecision(4))}</div>`).join("");
      if (info.kind === "pie") return info.fields.map((f) => `<div class="lgitem"><i style="background:${info.colors[f]}"></i>${esc(f)}</div>`).join("");
    }
    return "";
  }
  function renderLayerPanel() {
    const box = $("#gis-layers"); if (!box || !G.map) return;
    box.innerHTML = `<div class="lphead"><b>${LL("레이어", "Layers")}</b>
      <label class="small">${LL("배경", "Base")} <select id="gl-base">${opt("osm", "OpenStreetMap", G.base === "osm")}${opt("topo", "OpenTopoMap", G.base === "topo")}${opt("sat", LL("위성(Esri)", "Satellite (Esri)"), G.base === "sat")}${G.basemaps.vworld ? opt("vworld", "VWorld", G.base === "vworld") : ""}${opt("none", LL("없음(흰 바탕)", "none (white)"), G.base === "none")}</select></label></div>
      <ul class="lplist">${G.layers.map((l, i) => `<li data-id="${l.id}">
        <div class="lprow"><input type="checkbox" data-act="vis" ${l.visible ? "checked" : ""} aria-label="${esc(l.name)}"><span class="lpname" title="${esc(l.name)}">${esc(l.name)}</span>
        <button type="button" class="x" data-act="up" title="${LL("위로", "up")}" ${i === 0 ? "disabled" : ""}>▲</button><button type="button" class="x" data-act="down" title="${LL("아래로", "down")}" ${i === G.layers.length - 1 ? "disabled" : ""}>▼</button>
        ${l.type === "points" ? `<button type="button" class="x" data-act="style" title="${LL("기호", "style")}">✎</button>` : ""}
        ${l.type === "raster" ? `<button type="button" class="x" data-act="rstyle" title="${LL("색 그라디언트·범위", "colours and range")}">🎨</button><button type="button" class="x" data-act="rexp" title="${LL("QGIS·R용 내보내기 (GeoTIFF·스타일·PNG·R)", "export for QGIS and R (GeoTIFF, style, PNG, R)")}">⤓</button>` : l.type === "vector" ? `<button type="button" class="x" data-act="gj" title="GeoJSON">⤓</button>` : ""}
        ${l.type !== "points" ? `<button type="button" class="x" data-act="rm" title="${LL("지우기", "remove")}">×</button>` : ""}</div>
        <input type="range" min="0.05" max="1" step="0.05" value="${l.opacity}" data-act="op" aria-label="opacity">
        <div class="lplegend">${legendHTML(l)}</div>
        ${l.type === "points" && G.styleOpen ? styleForm(l) : ""}
        ${l.type === "raster" && G.rOpen && G.rOpen.id === l.id ? (G.rOpen.what === "style" ? rasterStyleForm(l) : rasterExportForm(l)) : ""}</li>`).join("")}</ul>`;
    $("#gl-base").addEventListener("change", (e) => setBase(e.target.value));
    $$("li[data-id]", box).forEach((li) => {
      const l = G.layers.find((x) => x.id === +li.dataset.id);
      li.addEventListener("input", (e) => { if (e.target.dataset.act === "op") { l.opacity = +e.target.value; if (l.leaflet && l.leaflet.setOpacity) l.leaflet.setOpacity(l.opacity); else drawLayer(l); } });
      li.addEventListener("change", (e) => {
        const a = e.target.dataset.act;
        if (a === "vis") { l.visible = e.target.checked; if (l.leaflet) (l.visible ? l.leaflet.addTo(G.map) : l.leaflet.remove()); }
        if (a && a.startsWith("st-")) { readStyle(l, li); drawLayer(l); restack(); renderLayerPanel(); }
      });
      li.addEventListener("click", async (e) => {
        const a = e.target.dataset.act; const i = G.layers.indexOf(l);
        if (a === "up" && i > 0) { G.layers.splice(i, 1); G.layers.splice(i - 1, 0, l); restack(); renderLayerPanel(); }
        if (a === "down" && i < G.layers.length - 1) { G.layers.splice(i, 1); G.layers.splice(i + 1, 0, l); restack(); renderLayerPanel(); }
        if (a === "rm") removeLayer(l.id);
        if (a === "style") { G.styleOpen = !G.styleOpen; renderLayerPanel(); }
        if (a === "gj") W().download(`${l.name.replace(/[^\p{L}\p{N}_.-]+/gu, "_")}.geojson`, JSON.stringify(l.geojson), "application/geo+json");
        if (a === "rstyle" || a === "rexp") { const w = a === "rstyle" ? "style" : "export"; G.rOpen = G.rOpen && G.rOpen.id === l.id && G.rOpen.what === w ? null : { id: l.id, what: w }; renderLayerPanel(); }
        if (a === "rs-apply" || a === "rs-auto") await restyleRaster(l, li, a === "rs-auto");
        if (a === "rx-go") await exportRaster(l, li, e.target);
        if (a === "asc") { try { const r = await gisCall("asc", { key: l.rkey }); const b = l.name.replace(/[^\p{L}\p{N}_.-]+/gu, "_"); W().download(`${b}.asc`, r.asc, "text/plain"); W().download(`${b}.prj`, r.prj, "text/plain"); } catch (err) { toast(err.message); } }
      });
    });
  }
  // ------------------------------------------------------------------ raster colours (DEM gradient etc.) and export
  const CMAPS = ["terrain", "gist_earth", "cividis", "viridis", "magma", "inferno", "Greys", "YlOrBr", "YlGnBu", "BrBG", "RdYlBu_r", "Spectral_r", "Blues", "Reds"];
  function rasterStyle(l) {
    return l.rstyle || (l.rstyle = { cmap: l.legend && typeof l.legend.cmap === "string" ? l.legend.cmap.replace(/_r$/, "") : "viridis", rev: !!(l.legend && /_r$/.test(l.legend.cmap || "")),
      own: false, c1: "#1f4e3d", c2: "#d8c48a", c3: "#ffffff", mid: true, vmin: "", vmax: "" });
  }
  function rasterStyleForm(l) {
    const st = rasterStyle(l), lg = l.legend || {};
    return `<div class="stylef"><label>${LL("색 그라디언트", "Colour ramp")} <select data-rs="cmap">${CMAPS.map((c) => opt(c, c, !st.own && c === st.cmap)).join("")}${opt("__own", LL("직접 고르기", "my own colours"), st.own)}</select>
      <label class="inline"><input type="checkbox" data-rs="rev" ${st.rev ? "checked" : ""}>${LL("뒤집기", "reverse")}</label></label>
      <label>${LL("내 색 (낮음 → 높음)", "My colours (low → high)")} <input type="color" data-rs="c1" value="${st.c1}"><input type="color" data-rs="c2" value="${st.c2}"><input type="color" data-rs="c3" value="${st.c3}">
      <label class="inline"><input type="checkbox" data-rs="mid" ${st.mid ? "checked" : ""}>${LL("가운데 색", "middle colour")}</label></label>
      <label>${LL("범위", "Range")} <input type="number" step="any" data-rs="vmin" style="width:6em" placeholder="${(+(lg.vmin || 0)).toPrecision(4)}"> – <input type="number" step="any" data-rs="vmax" style="width:6em" placeholder="${(+(lg.vmax || 1)).toPrecision(4)}"></label>
      <div><button type="button" class="btn tiny" data-act="rs-apply">${LL("적용", "Apply")}</button> <button type="button" class="btn tiny" data-act="rs-auto">${LL("범위 자동", "Auto range")}</button></div>
      <p class="small muted">${LL("빈 범위는 자동(2–98 백분위). 바꾼 색과 범위는 ⤓ 내보내기(QGIS 스타일·PNG·R)에도 그대로 들어갑니다.", "Empty range = automatic (2nd–98th percentile). Colours and range go into the ⤓ export (QGIS style, PNG, R).")}</p></div>`;
  }
  async function restyleRaster(l, li, auto) {
    const g = (k) => $(`[data-rs="${k}"]`, li), st = rasterStyle(l);
    const sel = g("cmap").value;
    Object.assign(st, { own: sel === "__own", cmap: sel === "__own" ? st.cmap : sel, rev: g("rev").checked, c1: g("c1").value, c2: g("c2").value, c3: g("c3").value, mid: g("mid").checked,
      vmin: auto ? "" : g("vmin").value, vmax: auto ? "" : g("vmax").value });
    let cmap = st.own ? (st.mid ? [st.c1, st.c2, st.c3] : [st.c1, st.c3]) : st.cmap;
    if (st.rev) cmap = Array.isArray(cmap) ? cmap.slice().reverse() : cmap + "_r";
    const num_ = (x) => (x === "" || x == null || !isFinite(+x) ? null : +x);
    try {
      const r = await gisCall("render", { key: l.rkey, cmap, vmin: num_(st.vmin), vmax: num_(st.vmax) });
      Object.assign(l, { png: r.layer.png, legend: r.layer.legend });
      drawLayer(l); restack(); renderLayerPanel();
    } catch (err) { toast(err.message); }
  }
  function rasterExportForm(l) {
    return `<div class="stylef"><label>${LL("좌표계", "CRS")} <select data-rx="epsg">${opt("5179", "UTM-K (EPSG:5179)", true)}${opt("4326", "WGS84 (EPSG:4326)")}${opt("5186", LL("중부원점 (5186)", "Central Belt (5186)"))}${opt("5187", LL("동부원점 (5187)", "East Belt (5187)"))}${opt("5174", "Bessel (5174)")}${opt("32652", "UTM 52N (32652)")}</select></label>
      <label>${LL("재표본", "Resampling")} <select data-rx="method">${opt("", LL("자동 (연속 = bilinear, 범주 = near)", "auto (continuous bilinear, classes near)"), true)}${opt("bilinear", "bilinear")}${opt("near", "near")}</select></label>
      <label class="inline"><input type="checkbox" data-rx="png" checked>${LL("채색 PNG + 위치 파일(.pgw, .aux.xml)", "styled PNG + world file (.pgw, .aux.xml)")}</label>
      <div><button type="button" class="btn tiny primary" data-act="rx-go">${LL("ZIP 내려받기", "Download ZIP")}</button> <button type="button" class="btn tiny" data-act="asc">.asc</button></div>
      <p class="small muted">${LL("ZIP: GeoTIFF(Float32, NoData −9999) · 같은 이름의 .qml(QGIS가 열 때 이 색을 자동 적용) · 색표(QGIS '파일에서 색 불러오기') · R 스크립트(terra) · 채색 PNG. 채색 PNG는 QGIS에 그대로 올려 조판에 쓸 수 있습니다.", "ZIP: GeoTIFF (Float32, NoData −9999), a .qml with the same name (QGIS applies these colours when it opens the file), a colour table (QGIS 'load colour map from file'), an R script (terra) and a styled PNG that drops into a QGIS layout.")}</p></div>`;
  }
  async function exportRaster(l, li, btn) {
    const g = (k) => $(`[data-rx="${k}"]`, li), epsg = +g("epsg").value;
    busy(btn, true, LL("만드는 중…", "Building…"));
    try {
      if (epsg !== 4326) await W().PY.ensure(["pyproj"]);
      const r = await gisCall("export", { key: l.rkey, epsg, method: g("method").value || null, png: g("png").checked, base: l.name });
      const JSZip = await window.WBReport.loadJSZip(), z = new JSZip();
      for (const [n, f] of Object.entries(r.files)) f.b64 ? z.file(n, f.b64, { base64: true }) : z.file(n, f.text);
      W().download(`${r.base}.zip`, await z.generateAsync({ type: "blob" }), "application/zip");
      toast(r.note);
    } catch (err) { toast(err.message); }
    busy(btn, false);
  }

  function styleForm(l) {
    const st = l.style, cols = G.ed ? G.ed.cols : [];
    return `<div class="stylef"><label>${LL("기호 방식", "Symbology")} <select data-act="st-mode">${opt("single", LL("단일 기호", "single symbol"), st.mode === "single")}${opt("category", LL("범주별 색 (예: 시대)", "categorised (e.g. period)"), st.mode === "category")}${opt("graduated", LL("값 단계별 색 (예: δ13C)", "graduated (e.g. δ13C)"), st.mode === "graduated")}${opt("pie", LL("파이 차트 (구성비)", "pie charts (composition)"), st.mode === "pie")}</select></label>
      ${st.mode === "category" || st.mode === "graduated" ? `<label>${LL("열", "field")} <select data-act="st-field">${opt("", "–")}${cols.map((c) => opt(c, c, c === st.field)).join("")}</select></label>` : ""}
      ${st.mode === "single" ? `<label>${LL("색", "colour")} <input type="color" data-act="st-color" value="${st.color}"></label>` : ""}
      ${st.mode === "pie" ? `<div class="small">${LL("파이에 넣을 숫자 열 (종·식이원 비율 등)", "numeric fields for the pie (species counts, diet proportions …)")}</div><div class="checks">${cols.map((c) => `<label><input type="checkbox" data-act="st-pie" value="${esc(c)}" ${st.pie.includes(c) ? "checked" : ""}>${esc(c)}</label>`).join("")}</div><label><input type="checkbox" data-act="st-piescale" ${st.pieScale ? "checked" : ""}> ${LL("크기를 합계에 비례", "size by total")}</label>` : ""}
      <label>${LL("크기", "size")} <input type="range" min="3" max="16" value="${st.size}" data-act="st-size"></label>
      <label>${LL("이름표", "labels")} <select data-act="st-label">${opt("", LL("없음", "none"))}${cols.map((c) => opt(c, c, c === st.label)).join("")}</select></label></div>`;
  }
  function readStyle(l, li) {
    const g = (a) => $(`[data-act="${a}"]`, li);
    const st = l.style;
    if (g("st-mode")) st.mode = g("st-mode").value;
    if (g("st-field")) st.field = g("st-field").value;
    if (g("st-color")) st.color = g("st-color").value;
    if (g("st-size")) st.size = +g("st-size").value;
    if (g("st-label")) st.label = g("st-label").value;
    if (g("st-piescale")) st.pieScale = g("st-piescale").checked;
    if ($$('[data-act="st-pie"]', li).length) st.pie = $$('[data-act="st-pie"]', li).filter((x) => x.checked).map((x) => x.value);
  }

  // ------------------------------------------------------------------ site table
  const TEMPLATE = ["유적", "위도", "경도", "시대", "유형", "14C연대(BP)", "오차", "d13C_콜라겐", "d15N_콜라겐", "비고"];
  function coordCols(create) {
    const cols = G.ed.cols;
    const lat = cols.find((c) => /^(위도|lat|latitude|y)$/i.test(c.trim())) || cols.find((c) => /위도|lat/i.test(c));
    const lon = cols.find((c) => /^(경도|lon|lng|longitude|x)$/i.test(c.trim())) || cols.find((c) => /경도|lon/i.test(c));
    if (lat && lon) return { lat, lon };
    const gps = cols.find((c) => /gps|좌표|coord/i.test(c));
    if (gps) return { gps };
    if (!create) return null;
    G.ed.ensureCol("위도"); G.ed.ensureCol("경도");
    return { lat: "위도", lon: "경도" };
  }
  const nameCol = () => G.ed.cols.find((c) => /유적|site|지점명|장소|place|name/i.test(c) && !/id$|번호/i.test(c));
  const idCol = () => G.ed.cols.find((c) => /(^|[^a-z])id$|번호|lab/i.test(c));
  function addLocation(lat, lon, name) {
    const cc = coordCols(true);
    let i = G.ed.sel;
    const has = (k) => { if (k < 0 || k >= G.ed.rows.length) return false; if (cc.gps) return !!String(G.ed.get(k, cc.gps)).trim(); return !!String(G.ed.get(k, cc.lat)).trim(); };
    if (!(i >= 0 && i < G.ed.rows.length && !has(i))) i = G.ed.addRow(null, true);
    const f = WBEditor.fmtDeg;
    if (cc.gps) G.ed.setCell(i, cc.gps, `${f(lat)}, ${f(lon)}`); else { G.ed.setCell(i, cc.lat, f(lat), true); G.ed.setCell(i, cc.lon, f(lon)); }
    const n = nameCol(); if (name && n && !G.ed.get(i, n)) G.ed.setCell(i, n, name, true);
    G.ed.select(i, true);
    toast(`${LL("추가", "Added")} #${i + 1}: ${f(lat)}, ${f(lon)}`);
  }
  function setPicking(v) {
    G.picking = v; const b = $("#ge-pick"); if (!b) return;
    b.setAttribute("aria-pressed", String(v)); b.textContent = v ? LL("찍는 중 — 지도를 누르세요 (끝내려면 다시)", "Picking — click the map (click again to stop)") : LL("지도에서 찍어 추가", "Pick on map");
    if (G.map) G.map.getContainer().classList.toggle("picking", v);
  }
  function setupEditor() {
    const card = $("#gis-editor-card");
    card.innerHTML = `<div class="edhead"><h3>${LL("유적·자료 표", "Site and data table")}</h3><span class="small muted" id="ge-count"></span></div>
      <p class="small muted">${LL("유적 위치(위도·경도), 시대, 유형, 동위원소, 종·식물 구성비, 14C 연대 등을 한 표에 넣으면 지도 기호, 공간통계, SDM, SPD가 이 표를 씁니다. 엑셀처럼 고치거나 붙여넣고, 지도에서 찍거나 좌표·구글 지도 링크를 붙여넣어 위치를 추가하세요.",
        "Put site locations (latitude, longitude), period, type, isotopes, species or plant composition and 14C dates in one table: map symbols, spatial statistics, SDM and SPD all use it. Edit or paste as in Excel, and add locations by clicking the map or pasting coordinates or Google Maps links.")}</p>
      <div class="btnrow edtools"><button type="button" class="btn tiny" id="ge-addrow">${LL("+ 행", "+ row")}</button><button type="button" class="btn tiny" id="ge-addcol">${LL("+ 열", "+ column")}</button>
        <button type="button" class="btn tiny primary" id="ge-pick" aria-pressed="false"></button><button type="button" class="btn tiny" id="ge-new">${LL("새 빈 표", "New empty table")}</button>
        <button type="button" class="btn tiny" id="ge-xlsx">${LL("엑셀로 저장", "Save as Excel")}</button><button type="button" class="btn tiny" id="ge-kml">KML</button><button type="button" class="btn tiny" id="ge-geojson">GeoJSON</button>
        <button type="button" class="btn tiny" id="ge-restore" hidden>${LL("지난 작업 표 불러오기", "Restore last table")}</button></div>
      <div class="edloc"><form class="inline2" id="ge-paste-f"><input id="ge-paste" autocomplete="off" placeholder="${esc(LL("좌표·지도 링크 붙여넣기: 35.2287, 128.8894 / 35°13'43\"N 128°53'21\"E / 구글·OSM 주소", "Paste coordinates or a map link"))}"><button type="submit" class="btn tiny">${LL("추가", "Add")}</button></form>
        <form class="inline2" id="ge-q-f"><input id="ge-q" autocomplete="off" placeholder="${esc(LL("유적·지명 검색 (OpenStreetMap)", "Search a site or place (OpenStreetMap)"))}"><button type="submit" class="btn tiny">${LL("검색", "Search")}</button></form><div id="ge-results" class="edres"></div></div>
      <div class="edwrap" id="ge-table"></div>`;
    G.ed = new WBEditor.TableEditor($("#ge-table"), { t: window.t, storageKey: "wb.gis.table", onchange: onEdChange, onselect: () => {},
      suggest: (c) => (/시대|period/i.test(c) ? ["신석기", "청동기", "초기철기", "원삼국", "삼국", "통일신라", "고려", "조선"] : /유형|type/i.test(c) ? ["취락", "패총", "고분", "산성", "생산유적", "수혈", "주거지"] : []) });
    const saved = G.ed.saved();
    G.ed.setData(TEMPLATE, [], "init");
    if (saved && saved.rows.some((r) => r.some((v) => String(v).trim() !== ""))) {
      const b = $("#ge-restore"); b.hidden = false; b.textContent += ` (${saved.rows.length})`;
      b.addEventListener("click", () => { G.ed.setData(saved.cols, saved.rows); b.hidden = true; zoomToPoints(); });
    }
    setPicking(false);
    $("#ge-addrow").addEventListener("click", () => G.ed.addRow(null, true));
    $("#ge-addcol").addEventListener("click", () => { const n = prompt(LL("새 열 이름", "New column name")); if (n) G.ed.addCol(n); });
    $("#ge-pick").addEventListener("click", () => setPicking(!G.picking));
    $("#ge-new").addEventListener("click", () => { if (G.ed.nonEmptyCount() && !confirm(LL("지금 표를 비울까요?", "Clear the current table?"))) return; G.ed.setData(TEMPLATE, []); });
    $("#ge-xlsx").addEventListener("click", () => { const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([G.ed.cols].concat(G.ed.rows)), "sites"); XLSX.writeFile(wb, "gis_sites.xlsx"); });
    $("#ge-kml").addEventListener("click", () => { const x = (s) => String(s).replace(/[<&>]/g, (c) => ({ "<": "&lt;", "&": "&amp;", ">": "&gt;" }[c])); W().download("gis_sites.kml", `<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n${pointRows().map((p) => `<Placemark><name>${x(p.name)}</name><description>${x(Object.entries(p.rec).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join("; "))}</description><Point><coordinates>${p.lon},${p.lat},0</coordinates></Point></Placemark>`).join("\n")}\n</Document></kml>\n`, "application/vnd.google-earth.kml+xml"); });
    $("#ge-geojson").addEventListener("click", () => W().download("gis_sites.geojson", JSON.stringify({ type: "FeatureCollection", features: pointRows().map((p) => ({ type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] }, properties: p.rec })) }), "application/geo+json"));
    $("#ge-paste-f").addEventListener("submit", (e) => {
      e.preventDefault(); const ll = WBEditor.parseLocation($("#ge-paste").value);
      if (ll && ll.short) { toast(LL("짧은 공유 링크는 읽을 수 없습니다. 구글 지도에서 위치를 오른쪽 클릭해 좌표를 복사하세요.", "Short share links cannot be read; copy the coordinates by right-clicking the place in Google Maps.")); return; }
      if (!ll) { toast(LL("좌표를 읽지 못했습니다.", "Could not read coordinates.")); return; }
      addLocation(ll.lat, ll.lon); $("#ge-paste").value = ""; if (G.map) G.map.setView([ll.lat, ll.lon], Math.max(G.map.getZoom(), 13));
    });
    $("#ge-q-f").addEventListener("submit", async (e) => {
      e.preventDefault(); const q = $("#ge-q").value.trim(); if (!q) return; const box = $("#ge-results"); box.innerHTML = "…";
      try {
        const r = await fetch(`https://nominatim.openstreetmap.org/search?format=jsonv2&limit=8&accept-language=${LANG.cur === "en" ? "en,ko" : "ko,en"}&q=${encodeURIComponent(q)}`);
        const res = r.ok ? await r.json() : [];
        box.innerHTML = res.length ? `<ul>${res.map((x, k) => `<li><span>${esc(x.display_name)}</span> <button type="button" class="btn tiny" data-k="${k}" data-a="add">${LL("추가", "Add")}</button> <button type="button" class="btn tiny" data-k="${k}" data-a="go">${LL("이동", "Go")}</button></li>`).join("")}</ul><p class="small muted">${LL("검색", "Search")}: OpenStreetMap Nominatim</p>` : `<p class="small muted">${LL("검색 결과 없음", "No results")}</p>`;
        $$("button", box).forEach((b) => b.addEventListener("click", () => { const x = res[+b.dataset.k]; if (b.dataset.a === "add") addLocation(+x.lat, +x.lon, (x.name || x.display_name.split(",")[0]).trim()); G.map.setView([+x.lat, +x.lon], Math.max(G.map.getZoom(), 13)); }));
      } catch (err) { box.textContent = err.message; }
    });
  }
  function onEdChange(kind) {
    $("#ge-count").textContent = `${G.ed.nonEmptyCount()} ${LL("행", "rows")}`;
    if (kind === "structure" || kind === "init") refreshFieldSelects();
    redrawPoints(); renderLayerPanel();
  }
  // ------------------------------------------------------------------ data forms S00 / T01–T13 (py/wb_forms.py)
  async function formTables(files) {
    const tables = {};
    const sheetRows = (wb, base) => { for (const n of wb.SheetNames) tables[`${base}:${n}`] = XLSX.utils.sheet_to_json(wb.Sheets[n], { header: 1, defval: "", raw: true }); };
    for (const f of files) {
      const low = f.name.toLowerCase(), base = f.name.replace(/\.[^.]+$/, "");
      if (low.endsWith(".zip")) {
        const JSZip = await window.WBReport.loadJSZip(), zip = await JSZip.loadAsync(await f.arrayBuffer());
        const inner = Object.values(zip.files).filter((x) => !x.dir && /\.(csv|xlsx|xls)$/i.test(x.name) && !/(^|\/)(\.|~\$)/.test(x.name));
        Object.assign(tables, await formTables(await Promise.all(inner.map(async (x) => new File([await x.async("arraybuffer")], x.name.split("/").pop())))));
      } else if (low.endsWith(".csv")) {
        const text = (await f.text()).replace(/^\ufeff/, "");
        const wb = XLSX.read(text, { type: "string", raw: true });
        tables[base] = XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { header: 1, defval: "", raw: true });
      } else if (/\.xlsx?$/.test(low)) sheetRows(XLSX.read(await f.arrayBuffer(), { type: "array", cellDates: false }), base);
    }
    return tables;
  }
  async function importForms(files) {
    initMap();
    const btn = $("#gf-example"); busy(btn, true, LL("점검 중…", "Checking…"));
    try {
      const tables = await formTables(files);
      const synthetic = files.some((f) => /SYNTHETIC|가상/i.test(f.name));
      const res = await W().PY.run("forms", { tables, lang: LANG.cur, synthetic });
      G.formsTables = tables;
      showResult("forms", LL("자료 양식 점검", "Data form check"), res, [[LL("파일", "Files"), files.map((f) => f.name).join(", ")]]);
      if (res.gis) { G.ed.setData(res.gis.cols, res.gis.rows); zoomToPoints(); }
      if (res.iso && W().iso && W().iso.ed) W().iso.ed.setData(res.iso.cols, res.iso.rows);
      if (res.sdm && window.WBSDM) {
        const wb = XLSX.utils.book_new();
        for (const [n, aoa] of Object.entries(res.sdm)) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(aoa), n);
        await window.WBSDM.loadBook(synthetic ? "SYNTHETIC_forms_SDM.xlsx" : "forms_SDM.xlsx", XLSX.write(wb, { type: "array", bookType: "xlsx" }));
      }
      G.formsCS = res.chronoscape || null; G.formsSynthetic = synthetic;
      if ($("#gf-cs")) $("#gf-cs").disabled = !G.formsCS;
      toast((res.summary && res.summary.findings && res.summary.findings[0]) || LL("가져왔습니다.", "Imported."));
    } catch (e) { toast(e.message); status(e.message); }
    busy(btn, false);
  }

  function zoomToPoints() {
    const pts = pointRows(); if (!pts.length || !G.map) return;
    G.map.fitBounds(L.latLngBounds(pts.map((p) => [p.lat, p.lon])).pad(0.25), { maxZoom: 13 });
  }

  // ------------------------------------------------------------------ panels
  function sec(id, title, body, open) { return `<details class="acc" id="${id}" ${open ? "open" : ""}><summary>${title}</summary><div class="form">${body}</div></details>`; }
  function buildPanels() {
    const keep = $$("#gis-panels select, #gis-panels input").map((e) => [e.id, e.type === "checkbox" ? e.checked : e.value]);
    const openIds = $$("#gis-panels details[open]").map((d) => d.id);
    const gee = geeScript();
    $("#gis-panels").innerHTML =
      sec("gp-forms", LL("자료 양식 가져오기 (S00 · T01–T13)", "Import data forms (S00, T01–T13)"), `
        <p class="small muted">${LL("양식 CSV 여러 개, 양식 엑셀, 또는 이들을 담은 ZIP을 올리면 필드 규격·코드표·QC 기준으로 점검하고, 개체(T02 + T01 좌표)는 이 표로, 기준시료(T05)는 아이소스케이프 탭으로, 출현점(T09 keep = Y)은 MaxEnt·SDM 작업대로 보냅니다. 데스크톱 ChronoScape용 프로젝트도 받을 수 있습니다.", "Upload the form CSVs, the form workbook or a ZIP: each form is checked against its field specification, code lists and QC rules; specimens (T02 at T01 sites) go to this table, baselines (T05) to the Isoscape tab, presences (T09 keep = Y) to the MaxEnt/SDM workbench. A project for the ChronoScape desktop program can be downloaded.")}</p>
        <input type="file" id="gf-file" accept=".csv,.xlsx,.xls,.zip" multiple>
        <div class="row2"><button type="button" class="btn tiny" id="gf-example">${LL("가상 양식 예제로 해 보기", "Try the synthetic forms")}</button><button type="button" class="btn tiny" id="gf-cs" disabled>${LL("ChronoScape 프로젝트(.xlsx)", "ChronoScape project (.xlsx)")}</button></div>`, false) +
      sec("gp-dem", LL("① DEM·환경 레이어 불러오기", "① Load DEM and environmental layers"), `
        <p class="small muted">${LL("지도를 원하는 범위로 옮긴 뒤 누르면 그 범위의 DEM을 받습니다 (AWS 지형 타일, SRTM 등 기반, 한국 약 30 m).", "Move the map to the area and click: the DEM for the view is downloaded (AWS terrain tiles, SRTM-based, about 30 m in Korea).")}</p>
        <div class="row2"><div><label>${LL("해상도", "Resolution")}</label><select id="gd-res">${opt("auto", LL("자동 (화면에 맞춤)", "auto (fit view)"), true)}${opt("30", "≈ 30 m")}${opt("60", "≈ 60 m")}${opt("120", "≈ 120 m")}${opt("250", "≈ 250 m")}</select></div>
        <div><label>&nbsp;</label><label class="inline"><input type="checkbox" id="gd-sea" checked>${LL("바다 지우기", "mask the sea")}</label></div></div>
        <button type="button" class="btn primary" id="gd-fetch">${LL("지도 범위의 DEM 받기", "Get the DEM for this view")}</button>
        <p class="small muted">${LL("‘지형 타일’은 OpenStreetMap 계열 지도가 쓰는 AWS Terrain Tiles(Mapzen, SRTM·NASADEM 등 합성)입니다. OpenStreetMap 자체는 고도 자료를 배포하지 않습니다.", "The terrain tiles are AWS Terrain Tiles (Mapzen; merged SRTM, NASADEM and others), used by OpenStreetMap-based maps. OpenStreetMap itself publishes no elevation data.")}</p>
        <details class="more" id="gd-more"><summary>${LL("다른 DEM·기후 자료 받기: Copernicus GLO-30 · NASA · OpenTopography · 구글 어스 엔진 · 웹 GeoTIFF", "Other DEM and climate sources: Copernicus GLO-30, NASA, OpenTopography, Google Earth Engine, web GeoTIFF")}</summary>
          <p class="small muted">${LL("브라우저가 바로 읽을 수 있는 곳(CORS 허용)은 바로 불러오고, 아니면 지금 지도 범위에 맞는 내려받기 주소를 만들어 줍니다. 받은 파일(.tif, .hgt, .zip)은 아래 ‘파일 올리기’로 올리세요.", "Sources the browser may read (CORS) load directly; for the rest you get download links for the current view. Upload what you get (.tif, .hgt, .zip) below.")}</p>
          <div class="row2"><button type="button" class="btn tiny" id="gd-cop">${LL("Copernicus GLO-30 타일 주소", "Copernicus GLO-30 tile links")}</button><button type="button" class="btn tiny" id="gd-nasa">${LL("NASA SRTM·NASADEM 타일", "NASA SRTM / NASADEM tiles")}</button></div>
          <div id="gd-links" class="small"></div>
          <div class="row2"><div><label>OpenTopography API key</label><input id="gd-otkey" type="password" autocomplete="off" placeholder="${LL("opentopography.org 무료 키", "free key from opentopography.org")}"></div>
          <div><label>${LL("자료", "Dataset")}</label><select id="gd-ottype">${opt("COP30", "Copernicus GLO-30", true)}${opt("SRTMGL1", "SRTM GL1 (30 m)")}${opt("NASADEM", "NASADEM")}${opt("AW3D30", "ALOS AW3D30")}${opt("COP90", "Copernicus GLO-90")}</select></div></div>
          <button type="button" class="btn tiny" id="gd-ot">${LL("OpenTopography에서 지도 범위 받기", "Get the view from OpenTopography")}</button>
          <hr><label>${LL("웹 GeoTIFF·COG 주소 (지도 범위만 읽음)", "Web GeoTIFF / COG URL (reads the view only)")}</label>
          <input id="gd-url" placeholder="https://…/CHELSA_bio1_1981-2010_V.2.1.tif">
          <button type="button" class="btn tiny" id="gd-urlgo">${LL("주소에서 불러오기", "Load from URL")}</button>
          <p class="small muted">${LL("서버가 범위 요청과 CORS를 허용해야 합니다(못 읽으면 그 주소로 받아 올리세요). 경위도(EPSG:4326) 파일은 지도 범위만 잘라 읽고, 투영 좌표 파일은 전체를 줄여 읽습니다.", "The server must allow range requests and CORS (otherwise download it and upload). Lat/lon (EPSG:4326) files are read for the view only; projected files are read whole, reduced.")}</p>
        </details>
        <hr><label>${LL("파일 올리기: GeoTIFF(.tif), ASCII 격자(.asc), SRTM(.hgt), 이들을 담은 .zip", "Upload: GeoTIFF (.tif), ASCII grid (.asc), SRTM (.hgt), or a .zip of them")}</label>
        <input type="file" id="gd-file" accept=".tif,.tiff,.asc,.hgt,.txt,.zip" multiple>
        <div class="row2"><div><label>${LL("종류", "Kind")}</label><select id="gd-kind">${opt("dem", "DEM", true)}${opt("value", LL("기후·환경 변수", "climate / environment"))}</select></div>
        <div><label>${LL("좌표계", "CRS")}</label><select id="gd-epsg">${opt("auto", LL("파일에서 읽기", "from file"), true)}${opt("4326", "WGS84 (EPSG:4326)")}${opt("5186", "Korea 2000 중부 (5186)")}${opt("5185", "Korea 2000 서부 (5185)")}${opt("5187", "Korea 2000 동부 (5187)")}${opt("5188", "Korea 2000 동해 (5188)")}${opt("5179", "UTM-K (5179)")}${opt("5174", "Bessel 중부 (5174)")}${opt("32652", "UTM 52N (32652)")}${opt("3857", "Web Mercator (3857)")}</select></div></div>
        <div class="row2"><div><label>${LL("레이어 묶음(시기)", "Group (period)")}</label><input id="gd-group" placeholder="${LL("예: 현재, MH, LGM", "e.g. present, MH, LGM")}"></div><div><label>${LL("이름(비우면 파일명)", "Name (file name if empty)")}</label><input id="gd-name" placeholder="bio1"></div></div>
        <button type="button" class="btn tiny" id="gd-iso">${LL("아이소스케이프 결과 가져오기", "Import the isoscape surface")}</button>
        <details class="more"><summary>${LL("자료원 안내: 국토지리정보원 · NASA Earthdata · 구글 어스 엔진 · PaleoClim", "Sources: NGII · NASA Earthdata · Google Earth Engine · PaleoClim")}</summary>
          <ul class="small srclist">
          <li><b>${LL("국토지리정보원", "NGII (Korea)")}</b>: <a href="https://map.ngii.go.kr" target="_blank" rel="noopener">${LL("국토정보플랫폼", "National Geographic Information Platform")}</a> → ${LL("공간정보 다운로드 → 수치표고모델(DEM 5 m·90 m). 회원가입 후 받은 GeoTIFF·ASC를 올리고 좌표계(보통 EPSG:5186 중부원점, 5179 UTM-K)를 고르세요.", "download → digital elevation model (5 m, 90 m). Upload the GeoTIFF or ASC and choose its CRS (usually EPSG:5186 or 5179).")}</li>
          <li><b>NASA Earthdata</b>: <a href="https://search.earthdata.nasa.gov" target="_blank" rel="noopener">search.earthdata.nasa.gov</a> — ${LL("SRTMGL1(30 m), NASADEM, ASTER GDEM. Earthdata 로그인 후 .hgt 또는 GeoTIFF를 받아 올리세요.", "SRTMGL1 (30 m), NASADEM, ASTER GDEM. Log in, download .hgt or GeoTIFF and upload.")}</li>
          <li><b>Google Earth Engine</b>: ${LL("아래 스크립트를 code.earthengine.google.com에 붙여넣고 실행하면 지금 지도 범위의 SRTM DEM과 WorldClim 기후변수가 구글 드라이브로 GeoTIFF로 저장됩니다(GEE 계정 필요).", "Paste this script into code.earthengine.google.com: the SRTM DEM and WorldClim variables for the current view are exported to Google Drive as GeoTIFF (GEE account needed).")}
            <div class="row2"><div><label>DEM</label><select id="gd-gee-dem">${opt("srtm", "SRTM GL1 v003 (30 m)", true)}${opt("nasadem", "NASADEM (30 m)")}${opt("cop", "Copernicus GLO-30 (DSM)")}</select></div>
            <div><label>${LL("좌표계", "CRS")}</label><select id="gd-gee-crs">${opt("EPSG:5179", "UTM-K (5179)", true)}${opt("EPSG:4326", "WGS84 (4326)")}${opt("EPSG:5186", "5186")}</select></div></div>
            <textarea id="gd-gee" rows="7" readonly>${esc(gee)}</textarea><button type="button" class="btn tiny" id="gd-gee-copy">${LL("스크립트 복사", "Copy script")}</button></li>
          <li><b>PaleoClim (PCM)</b>: <a href="http://www.paleoclim.org" target="_blank" rel="noopener">paleoclim.org</a> — ${LL("고기후 모델(CCSM 등)로 만든 시기별 생물기후변수(bio1–bio19): 현재, 후기 홀로세(LH 4.2–0.3 ka), 중기 홀로세(MH 8.3–4.2 ka), 전기 홀로세(EH 11.7–8.3 ka), 영거드라이아스(YDS), 뵐링-알레뢰드(BA), 하인리히 1(HS1), 최종빙기 최성기(LGM) 등. 시기마다 같은 변수 이름(bio1 …)으로 올리고 '레이어 묶음'에 시기를 적으면 SDM을 그 시기로 투영할 수 있습니다.", "bioclimatic variables (bio1–bio19) from palaeoclimate models (CCSM etc.) for the present, Late, Middle and Early Holocene (LH, MH, EH), Younger Dryas (YDS), Bølling–Allerød (BA), Heinrich Stadial 1 (HS1) and LGM. Upload each period with the same variable names and its period as the group; SDM can then be projected to it.")}</li></ul></details>`, true) +
      sec("gp-terrain", LL("② 지형 분석 · 등고선 · 보행 권역 · 유역 · 가시권", "② Terrain, contours, catchments, watersheds, viewsheds"), `
        <label>DEM</label><select id="gt-dem"></select>
        <div class="checks">${[["hillshade", LL("음영기복", "hillshade"), 1], ["elevation", LL("고도 색", "elevation colours")], ["contours", LL("등고선", "contours"), 1], ["slope", LL("경사도", "slope")], ["aspect", LL("사면 향", "aspect")], ["tpi", "TPI"], ["tri", "TRI"]]
          .map(([v, l, c]) => `<label><input type="checkbox" name="gt-prod" value="${v}" ${c ? "checked" : ""}>${l}</label>`).join("")}</div>
        <div class="row3"><div><label>${LL("등고선 간격 (m)", "Contour interval (m)")}</label><input type="number" id="gt-int" min="1" placeholder="${LL("자동", "auto")}"></div><div><label>${LL("광원 방위 (°)", "Sun azimuth (°)")}</label><input type="number" id="gt-az" value="315"></div><div><label>${LL("광원 고도 (°)", "Sun altitude (°)")}</label><input type="number" id="gt-alt" value="45"></div></div>
        <div class="row2"><div><label>${LL("TPI 반경 (m)", "TPI radius (m)")}</label><input type="number" id="gt-tpir" value="300"></div><div><label>&nbsp;</label><label class="inline"><input type="checkbox" id="gt-multi">${LL("다방향 음영", "multidirectional")}</label></div></div>
        <button type="button" class="btn primary" id="gt-run">${LL("지형 분석 실행", "Run terrain analysis")}</button>
        <hr><b class="small">${LL("보행 시간 권역 (Tobler 보행 함수)", "Walking-time catchments (Tobler's hiking function)")}</b>
        <div class="row2"><div><label>${LL("시간 (분, 쉼표)", "Minutes (comma)")}</label><input id="gc-thr" value="30, 60, 120"></div><div><label>${LL("대상", "Sites")}</label><select id="gc-which">${opt("sel", LL("선택한 행", "selected row"))}${opt("all", LL("표의 모든 지점", "all points"), true)}</select></div></div>
        <button type="button" class="btn" id="gc-run">${LL("보행 권역 계산", "Compute catchments")}</button>
        <hr><b class="small">${LL("유역 · 하천 (D8 흐름)", "Watersheds and streams (D8 flow)")}</b>
        <div class="row3"><div><label>${LL("하천 기준 상류 면적 (km²)", "Stream threshold (km²)")}</label><input type="number" id="gw-thr" value="1" min="0.01" step="any"></div><div><label>${LL("하천으로 옮길 반경 (m)", "Snap radius (m)")}</label><input type="number" id="gw-snap" value="300" min="0"></div><div><label>${LL("대상", "Sites")}</label><select id="gw-which">${opt("sel", LL("선택한 행", "selected row"))}${opt("all", LL("표의 모든 지점", "all points"), true)}</select></div></div>
        <button type="button" class="btn" id="gw-run">${LL("유역 계산", "Delineate watersheds")}</button>
        <hr><b class="small">${LL("가시권", "Viewshed")}</b>
        <div class="row3"><div><label>${LL("관측자 높이 (m)", "Observer (m)")}</label><input type="number" id="gv-oh" value="1.6" step="0.1"></div><div><label>${LL("대상 높이 (m)", "Target (m)")}</label><input type="number" id="gv-th" value="0" step="0.5"></div><div><label>${LL("반경 (km)", "Radius (km)")}</label><input type="number" id="gv-rad" value="8"></div></div>
        <label>${LL("대상", "Observers")}</label><select id="gv-which">${opt("sel", LL("선택한 행 (단일 가시권)", "selected row (single)"), true)}${opt("all", LL("모든 지점 (누적 가시권)", "all points (cumulative)"))}</select>
        <button type="button" class="btn" id="gv-run">${LL("가시권 계산", "Compute viewshed")}</button>
        <hr><b class="small">${LL("지점 값 추출 (표에 열 추가)", "Extract values at points (adds columns)")}</b><div class="checks" id="gx-rasters"></div>
        <button type="button" class="btn tiny" id="gx-run">${LL("값 추출", "Extract")}</button>`) +
      sec("gp-spatial", LL("③ 공간통계 · 입지 분석", "③ Spatial statistics and site location"), `
        <b class="small">${LL("점 패턴: 최근린지수 · Ripley L · 표준편차 타원", "Point pattern: nearest neighbour · Ripley's L · deviational ellipse")}</b>
        <div class="row3"><div><label>${LL("분석 영역", "Region")}</label><select id="gs-region">${opt("hull", LL("볼록껍질+완충", "hull + buffer"), true)}${opt("bbox", LL("외접 사각형", "bounding box"))}${opt("dem", LL("DEM 범위", "DEM extent"))}</select></div><div><label>${LL("완충 (km)", "Buffer (km)")}</label><input type="number" id="gs-buf" value="2"></div><div><label>${LL("모의 횟수", "Simulations")}</label><input type="number" id="gs-nsim" value="199"></div></div>
        <label>${LL("집단별 타원 (선택)", "Ellipses by group (optional)")}</label><select id="gs-group" class="fieldsel"></select>
        <button type="button" class="btn" id="gs-run">${LL("점 패턴 분석", "Analyse point pattern")}</button>
        <hr><b class="small">${LL("커널밀도", "Kernel density")}</b>
        <div class="row2"><div><label>${LL("대역폭 (km, 비우면 자동)", "Bandwidth (km, auto if empty)")}</label><input type="number" id="gk-h" step="0.1"></div><div><label>${LL("가중치 열 (선택)", "Weight field (optional)")}</label><select id="gk-w" class="fieldsel"></select></div></div>
        <button type="button" class="btn" id="gk-run">${LL("커널밀도", "Kernel density")}</button>
        <hr><b class="small">${LL("핫스폿 (Getis–Ord Gi*)", "Hot spots (Getis–Ord Gi*)")}</b>
        <div class="row2"><div><label>${LL("값 열 (예: δ15N)", "Value field (e.g. δ15N)")}</label><select id="gh-v" class="fieldsel"></select></div><div><label>${LL("거리 대역 (km, 비우면 자동)", "Distance band (km, auto if empty)")}</label><input type="number" id="gh-band" step="0.1"></div></div>
        <label class="inline"><input type="checkbox" id="gh-holm">${LL("다중비교 보정 (Holm)", "multiple-testing correction (Holm)")}</label>
        <button type="button" class="btn" id="gh-run">${LL("핫스폿 분석", "Hot spot analysis")}</button>
        <hr><b class="small">${LL("유적 입지 대 무작위 배경", "Site locations vs random background")}</b><div class="checks" id="gl-rasters"></div>
        <div class="row2"><div><label>${LL("배경 지점 수", "Background points")}</label><input type="number" id="gl-n" value="2000"></div><div><label>${LL("배경 영역", "Background region")}</label><select id="gl-region">${opt("hull", LL("유적 볼록껍질+5 km", "site hull + 5 km"), true)}${opt("all", LL("래스터 전체", "whole raster"))}</select></div></div>
        <button type="button" class="btn" id="gl-run">${LL("입지 분석", "Site location analysis")}</button>`) +
      sec("gp-sdm", LL("④ 분포 모형: MaxEnt · GLM · 랜덤포레스트", "④ Distribution models: MaxEnt · GLM · random forest"), `
        <p class="small muted">${LL("표의 지점을 출현(presence)으로, 무작위 배경과 비교해 환경 적합도 지도를 만듭니다. 예: 특정 시대 유적의 입지 모형, 동물·식물 출토지의 서식 적합도.", "Table points are presences compared with random background to map environmental suitability, e.g. a locational model of sites of one period or habitat suitability for animal or plant finds.")}</p>
        <div class="row2"><div><label>${LL("지점 거르기 열", "Filter field")}</label><select id="gm-fcol" class="fieldsel"></select></div><div><label>${LL("값", "Value")}</label><input id="gm-fval" placeholder="${LL("예: 청동기", "e.g. Bronze Age")}"></div></div>
        <label>${LL("학습 레이어 묶음", "Training layer group")}</label><select id="gm-group"></select>
        <label>${LL("환경 변수", "Environmental variables")}</label><div class="checks" id="gm-covs"></div>
        <div class="row2"><div><label>${LL("모형", "Model")}</label><select id="gm-model">${opt("maxent", "MaxEnt", true)}${opt("glm", "GLM")}${opt("rf", LL("랜덤포레스트", "Random forest"))}</select></div><div><label>${LL("정칙화 β", "Regularisation β")}</label><input type="number" id="gm-beta" value="1" step="0.5" min="0.1"></div></div>
        <div class="checks">${[["l", LL("선형", "linear"), 1], ["q", LL("이차", "quadratic"), 1], ["p", LL("곱", "product")], ["h", LL("힌지", "hinge"), 1], ["auto", LL("자동 (지점 수: <10 l, <15 lq, <80 lqh, 그 이상 lqph)", "auto (by n: <10 l, <15 lq, <80 lqh, else lqph)")]].map(([v, l, c]) => `<label><input type="checkbox" name="gm-feat" value="${v}" ${c ? "checked" : ""}>${l}</label>`).join("")}
          <label><input type="checkbox" id="gm-tune">${LL("특성 × β 조율표 (ENMeval 방식, 오래 걸림)", "features × β tuning table (ENMeval-style; slow)")}</label></div>
        <div class="row3"><div><label>${LL("배경 수", "Background")}</label><input type="number" id="gm-nbg" value="10000"></div><div><label>${LL("교차검증", "Folds")}</label><input type="number" id="gm-folds" value="5"></div><div><label>${LL("방식", "Mode")}</label><select id="gm-cv">${opt("random", LL("무작위", "random"))}${opt("block", LL("공간 블록", "spatial blocks"), true)}</select></div></div>
        <label>${LL("다른 시기로 투영 (같은 변수 이름)", "Project to other periods (same variable names)")}</label><div class="checks" id="gm-proj"></div>
        <button type="button" class="btn primary" id="gm-run">${LL("분포 모형 실행", "Run the model")}</button>`) +
      sec("gp-spd", LL("⑤ 방사성탄소 SPD (합산 확률 분포)", "⑤ Radiocarbon SPD"), `
        <p class="small muted">${LL("표의 14C 연대·오차 열로 보정, 개별 연대 HPD, 유적별 묶음 SPD, 귀무모형 몬테카를로 검정, 집단 비교를 합니다(rcarbon 방식).", "Calibrates the 14C age and error columns, gives HPD ranges, a binned SPD, a Monte Carlo null-model test and group comparisons (as in rcarbon).")}</p>
        <div class="row2"><div><label>${LL("14C 연대 열", "14C age")}</label><select id="gp-c14" class="fieldsel"></select></div><div><label>${LL("오차 열", "Error")}</label><select id="gp-err" class="fieldsel"></select></div></div>
        <div class="row2"><div><label>${LL("유적 열 (묶음)", "Site (binning)")}</label><select id="gp-site" class="fieldsel"></select></div><div><label>${LL("집단 열 (비교, 선택)", "Group (optional)")}</label><select id="gp-grp" class="fieldsel"></select></div></div>
        <div class="row2"><div><label>${LL("시료번호 열", "Lab code")}</label><select id="gp-lab" class="fieldsel"></select></div><div><label>${LL("보정곡선 열 (선택)", "Curve field (optional)")}</label><select id="gp-curve" class="fieldsel"></select></div></div>
        <div class="row3"><div><label>${LL("묶음 h (년)", "Bin h (yr)")}</label><input type="number" id="gp-h" value="100"></div><div><label>${LL("이동평균 (년)", "Running mean (yr)")}</label><input type="number" id="gp-runm" value="50"></div><div><label>${LL("모의 횟수", "Simulations")}</label><input type="number" id="gp-nsim" value="200"></div></div>
        <div class="row3"><div><label>${LL("귀무모형", "Null model")}</label><select id="gp-model">${opt("exponential", LL("지수 성장", "exponential"), true)}${opt("uniform", LL("균등", "uniform"))}${opt("linear", LL("선형", "linear"))}${opt("none", LL("검정 안 함", "no test"))}</select></div><div><label>${LL("시작 (cal BP)", "Start (cal BP)")}</label><input type="number" id="gp-start"></div><div><label>${LL("끝 (cal BP)", "End (cal BP)")}</label><input type="number" id="gp-end"></div></div>
        <label class="inline"><input type="checkbox" id="gp-norm" checked>${LL("연대별 정규화", "normalise each date")}</label>
        <button type="button" class="btn primary" id="gp-run">${LL("SPD 계산", "Compute SPD")}</button>`);
    for (const [id, v] of keep) { const e = document.getElementById(id); if (!e) continue; if (e.type === "checkbox") e.checked = v; else if (e.type !== "file") e.value = v; }
    openIds.forEach((id) => { const d = document.getElementById(id); if (d) d.open = true; });
    wirePanels(); refreshRasterLists(); refreshFieldSelects();
  }
  function geeScript() {
    const b = G.map ? G.map.getBounds() : L.latLngBounds([35.1, 128.6], [35.4, 129.0]);
    const f = (x) => x.toFixed(4), crs = val("gd-gee-crs") || "EPSG:5179", which = val("gd-gee-dem") || "srtm";
    const D = { srtm: ["ee.Image('USGS/SRTMGL1_003').select('elevation')", "dem_srtm30"], nasadem: ["ee.Image('NASA/NASADEM_HGT/001').select('elevation')", "dem_nasadem30"],
      cop: ["ee.ImageCollection('COPERNICUS/DEM/GLO30').select('DEM').filterBounds(region).mosaic()", "dsm_copernicus30"] }[which];
    const tag = crs.replace(":", "");
    return `// Archaeo-Science Workbench: export a DEM and climate layers for the current map view (GeoTIFF to Google Drive)
var region = ee.Geometry.Rectangle([${f(b.getWest())}, ${f(b.getSouth())}, ${f(b.getEast())}, ${f(b.getNorth())}]);
var dem = ${D[0]}.clip(region);
Export.image.toDrive({image: dem, description: '${D[1]}_${tag}', region: region, scale: 30, crs: '${crs}', fileFormat: 'GeoTIFF', maxPixels: 1e10});
// WorldClim V1 (1.4) is the version in the Earth Engine catalogue; WorldClim 2.1 is downloaded from worldclim.org
var bio = ee.Image('WORLDCLIM/V1/BIO').select(['bio01', 'bio12', 'bio04', 'bio15']).clip(region);
Export.image.toDrive({image: bio, description: 'worldclim14_bio_${tag}', region: region, scale: 1000, crs: '${crs}', fileFormat: 'GeoTIFF'});
Map.centerObject(region); Map.addLayer(dem, {min: 0, max: 800}, 'DEM');`;
  }
  function viewTiles() {   // 1° tiles that touch the current view (SW corners)
    const b = G.map.getBounds(), out = [];
    for (let la = Math.floor(b.getSouth()); la < Math.ceil(b.getNorth()); la++) for (let lo = Math.floor(b.getWest()); lo < Math.ceil(b.getEast()); lo++) out.push([la, lo]);
    return out.slice(0, 12);
  }
  const ns = (la) => (la >= 0 ? "N" : "S") + String(Math.abs(la)).padStart(2, "0"), ew = (lo) => (lo >= 0 ? "E" : "W") + String(Math.abs(lo)).padStart(3, "0");
  function copLinks() {
    initMap();
    const t = viewTiles().map(([la, lo]) => { const n = `Copernicus_DSM_COG_10_${ns(la)}_00_${ew(lo)}_00_DEM`; return `<li><a href="https://copernicus-dem-30m.s3.amazonaws.com/${n}/${n}.tif" download>${n}.tif</a></li>`; });
    $("#gd-links").innerHTML = `<p>${LL("Copernicus GLO-30 (ESA, 지표면 DSM, 1 arc-second). 서버가 웹 페이지의 직접 읽기를 허용하지 않아 파일로 받습니다(타일당 수십 MB). 받은 .tif를 올리세요. 바다 타일은 없을 수 있습니다.", "Copernicus GLO-30 (ESA, surface model DSM, 1 arc-second). The server does not allow direct reading from web pages, so download the files (tens of MB each) and upload them. Sea tiles may not exist.")}</p><ul>${t.join("")}</ul>
      <p class="muted">© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA.</p>`;
  }
  function nasaLinks() {
    initMap();
    const b = G.map.getBounds(), bb = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => x.toFixed(3)).join(",");
    const names = viewTiles().map(([la, lo]) => ns(la) + ew(lo));
    $("#gd-links").innerHTML = `<p>${LL("NASA Earthdata 로그인이 필요해 파일로 받습니다. 아래 검색 화면에서 지금 지도 범위가 걸린 타일을 받아 .hgt(.zip) 그대로 올리세요.", "NASA Earthdata needs a login, so download the files: the searches below are set to the current view; upload the .hgt (.zip) as is.")}</p>
      <ul><li><a href="https://search.earthdata.nasa.gov/search?q=SRTMGL1&sb=${bb}" target="_blank" rel="noopener">SRTMGL1 v003 (30 m)</a></li><li><a href="https://search.earthdata.nasa.gov/search?q=NASADEM_HGT&sb=${bb}" target="_blank" rel="noopener">NASADEM_HGT v001 (30 m)</a></li></ul>
      <p>${LL("필요한 타일", "Tiles needed")}: ${names.join(", ")}</p>`;
  }
  async function openTopo(btn) {
    initMap();
    const key = val("gd-otkey").trim();
    if (!key) { toast(LL("OpenTopography API 키를 넣으세요 (opentopography.org 가입 후 무료 발급).", "Enter an OpenTopography API key (free after registering at opentopography.org).")); return; }
    const b = G.map.getBounds(), type = val("gd-ottype");
    const url = `https://portal.opentopography.org/API/globaldem?demtype=${type}&south=${b.getSouth().toFixed(5)}&north=${b.getNorth().toFixed(5)}&west=${b.getWest().toFixed(5)}&east=${b.getEast().toFixed(5)}&outputFormat=GTiff&API_Key=${encodeURIComponent(key)}`;
    busy(btn, true, LL("받는 중…", "Downloading…"));
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`OpenTopography ${r.status}: ${(await r.text()).slice(0, 200)}`);
      await loadFile(new File([await r.arrayBuffer()], `opentopo_${type}.tif`));
    } catch (err) {   // CORS or network: let the browser download it instead
      toast(LL(`바로 읽지 못했습니다 (${err.message}). 새 탭에서 받은 .tif를 올리세요.`, `Could not read it directly (${err.message}). Upload the .tif the new tab downloads.`));
      window.open(url, "_blank", "noopener");
    }
    busy(btn, false);
  }
  async function loadUrl(btn) {
    initMap();
    const url = val("gd-url").trim();
    if (!/^https:\/\//.test(url)) { toast(LL("https:// 로 시작하는 주소를 넣으세요.", "Enter an https:// address.")); return; }
    busy(btn, true, LL("읽는 중…", "Reading…"));
    try {
      const GT = await loadGeoTIFF();
      const tiff = await GT.fromUrl(url, { allowFullFile: false });
      await readTiff(tiff, url.split("/").pop().replace(/\.[^.]+$/, "").slice(0, 60), true);
    } catch (err) { toast(LL(`읽지 못했습니다: ${err.message}. 서버가 CORS를 허용하지 않으면 주소로 받아 올리세요.`, `Could not read it: ${err.message}. If the server does not allow CORS, download and upload it.`)); status(err.message); }
    busy(btn, false);
  }
  function refreshRasterLists() {
    const rs = Object.values(G.rasters);
    const dems = rs.filter((r) => r.kind === "dem");
    const prev = val("gt-dem");
    if ($("#gt-dem")) $("#gt-dem").innerHTML = dems.length ? dems.map((r) => opt(r.key, `${r.name}${r.group ? " · " + r.group : ""}`, r.key === prev || (!prev && r.key === G.dem))).join("") : opt("", LL("먼저 DEM을 불러오세요", "load a DEM first"));
    const cl = (id, list, name, def) => { const box = $(id); if (!box) return; const was = new Set($$(`input[name="${name}"]:checked`).map((x) => x.value)); const seen = new Set($$(`input[name="${name}"]`).map((x) => x.value)); box.innerHTML = list.map((r) => `<label><input type="checkbox" name="${name}" value="${r.key}" ${was.has(r.key) || (!seen.has(r.key) && def(r)) ? "checked" : ""}>${esc(r.name)}${r.group ? ` <span class="muted">(${esc(r.group)})</span>` : ""}</label>`).join("") || `<span class="small muted">–</span>`; };
    const env = rs.filter((r) => !["hillshade", "time", "viewshed", "kde", "sdm", "sdmbin", "mess", "posterior"].includes(r.kind));
    cl("#gx-rasters", env, "gx-r", () => false);
    cl("#gl-rasters", env, "gl-r", (r) => ["dem", "slope", "aspect"].includes(r.kind));
    const groups = [...new Set(env.map((r) => r.group || ""))];
    const pg = val("gm-group");
    if ($("#gm-group")) $("#gm-group").innerHTML = groups.map((g) => opt(g, g || LL("(묶음 없음)", "(no group)"), g === pg)).join("");
    const tg = val("gm-group");
    cl("#gm-covs", env.filter((r) => (r.group || "") === tg), "gm-c", (r) => ["dem", "slope", "tpi", "value"].includes(r.kind));
    const pbox = $("#gm-proj"); if (pbox) pbox.innerHTML = groups.filter((g) => g !== tg).map((g) => `<label><input type="checkbox" name="gm-p" value="${esc(g)}">${esc(g || LL("(묶음 없음)", "(no group)"))}</label>`).join("") || `<span class="small muted">${LL("다른 시기 레이어 묶음이 없습니다", "no other layer groups")}</span>`;
  }
  function refreshFieldSelects() {
    if (!G.ed) return;
    const cols = G.ed.cols;
    const guess = { "gp-c14": /14c|bp|연대/i, "gp-err": /오차|err|sd|±|sigma/i, "gp-site": /유적|site/i, "gp-lab": /lab|시료번호|code|id$/i, "gp-curve": /curve|곡선/i, "gp-grp": /지역|region|group|집단/i, "gs-group": /시대|period|시기/i, "gh-v": /d15n|d13c|δ/i, "gm-fcol": /시대|period|시기/i };
    $$(".fieldsel").forEach((s) => {
      const prev = s.value;
      const g = guess[s.id];
      const pick = prev && cols.includes(prev) ? prev : (["gp-c14", "gp-err", "gp-site", "gp-lab", "gh-v"].includes(s.id) && g ? cols.find((c) => g.test(c) && !(s.id === "gp-c14" && /오차|err/i.test(c))) || "" : "");
      s.innerHTML = opt("", "–") + cols.map((c) => opt(c, c, c === pick)).join("");
    });
  }
  function wirePanels() {
    const click = (id, fn) => { const b = document.getElementById(id); if (b) b.addEventListener("click", () => fn(b)); };
    click("gd-fetch", fetchTerrain);
    $("#gf-file").addEventListener("change", (e) => { const fs = [...e.target.files]; e.target.value = ""; if (fs.length) importForms(fs); });
    click("gf-example", async () => { try { const r = await fetch("examples/forms_SYNTHETIC.zip"); if (!r.ok) throw new Error(r.status); await importForms([new File([await r.arrayBuffer()], "forms_SYNTHETIC.zip")]); } catch (e) { toast(e.message); } });
    click("gf-cs", () => { const cs = G.formsCS; if (!cs) return; const wb = XLSX.utils.book_new(); for (const [n, aoa] of Object.entries(cs)) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(aoa), n.slice(0, 31)); XLSX.writeFile(wb, G.formsSynthetic ? "SYNTHETIC_chronoscape_project.xlsx" : "chronoscape_project.xlsx"); });
    click("gd-cop", copLinks); click("gd-nasa", nasaLinks); click("gd-ot", openTopo); click("gd-urlgo", loadUrl);
    ["gd-gee-dem", "gd-gee-crs"].forEach((id) => $("#" + id) && $("#" + id).addEventListener("change", () => { $("#gd-gee").value = geeScript(); }));
    $("#gd-file").addEventListener("change", (e) => { const fs = [...e.target.files]; e.target.value = ""; (async () => { for (const f of fs) await loadFile(f); })(); });
    click("gd-iso", importIso);
    click("gd-gee-copy", () => { navigator.clipboard.writeText(geeScript()).then(() => toast(LL("복사했습니다.", "Copied."))).catch((e) => toast(e.message)); });
    $("#gp-dem").addEventListener("toggle", () => { const t = $("#gd-gee"); if (t) t.value = geeScript(); });
    $("#gm-group").addEventListener("change", refreshRasterLists);
    click("gt-run", runTerrain); click("gc-run", runCatchment); click("gw-run", runWatershed); click("gv-run", runViewshed); click("gx-run", runExtract);
    click("gs-run", runPattern); click("gk-run", runKDE); click("gh-run", runHotspot); click("gl-run", runSiteLoc);
    click("gm-run", runSDM); click("gp-run", runSPD);
  }

  // ------------------------------------------------------------------ loading rasters
  function registerRaster(info, layer, visible) {
    G.rasters[info.key] = info;
    if (info.kind === "dem" && !G.dem) G.dem = info.key;
    if (layer) addRasterLayer(layer, visible);
    refreshRasterLists();
  }
  function addRasterLayer(lay, visible = true) {
    return addLayer({ key: "r:" + lay.key, rkey: lay.key, name: lay.name, type: "raster", png: lay.png, bounds: lay.bounds, legend: lay.legend, rkind: lay.rkind, visible });
  }
  function addVectorLayer(lay) {
    return addLayer({ key: "v:" + lay.key, name: lay.name, type: "vector", geojson: lay.geojson, role: lay.role, geom: lay.geom, legendItems: lay.legend || null, opacity: 1 });
  }
  function handleLayers(res) {
    for (const lay of res.layers || []) {
      if (lay.kind === "raster") { G.rasters[lay.key] = Object.assign(G.rasters[lay.key] || {}, { key: lay.key, name: lay.name, kind: lay.rkind, group: lay.group || "" }); addRasterLayer(lay); }
      else addVectorLayer(lay);
    }
    refreshRasterLists(); renderLayerPanel();
  }
  async function fetchTerrain(btn) {
    initMap(); busy(btn, true, LL("DEM 받는 중…", "Downloading…"));
    try {
      const b = G.map.getBounds(), lat = b.getCenter().lat;
      const res = val("gd-res");
      let z;
      if (res === "auto") z = Math.min(14, G.map.getZoom() + 1);
      else z = Math.round(Math.log2((156543.03 * Math.cos(lat * Math.PI / 180)) / +res));
      const out = await terrainTiles(b, z, { name: null, key: "dem" + (Object.keys(G.rasters).length + 1), maskSea: on("gd-sea") });
      registerRaster(out.info, out.layer, true);
      G.dem = out.info.key; refreshRasterLists();
      status(`DEM: ${out.info.ncols} × ${out.info.nrows}, ${LL("셀", "cell")} ≈ ${out.info.cell_m.toFixed(0)} m · Terrain Tiles (Mapzen/Tilezen, AWS Open Data; SRTM, GMTED, ETOPO1)`);
      toast(LL("DEM을 불러왔습니다. ② 지형 분석을 실행하세요.", "DEM loaded. Run ② terrain analysis next."));
      const t = $("#gp-terrain"); if (t) t.open = true;
    } catch (e) { toast(e.message); status(e.message); } finally { busy(btn, false); }
  }
  /* Terrain tiles (terrarium PNG) for bounds b at zoom z (lowered until at most `maxTiles` tiles), cropped and passed to Python. */
  async function terrainTiles(b, z, o = {}) {
    initMap();
    {
      z = Math.max(4, Math.min(14, z));
      const maxTiles = o.maxTiles || 49;
      const tx = (lon, zz) => Math.floor((lon + 180) / 360 * 2 ** zz);
      const ty = (la, zz) => { const r = la * Math.PI / 180; return Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * 2 ** zz); };
      let x0, x1, y0, y1;
      for (;;) { x0 = tx(b.getWest(), z); x1 = tx(b.getEast(), z); y0 = ty(b.getNorth(), z); y1 = ty(b.getSouth(), z); if ((x1 - x0 + 1) * (y1 - y0 + 1) <= maxTiles || z <= 4) break; z--; }
      const nx = x1 - x0 + 1, ny = y1 - y0 + 1;
      const cv = document.createElement("canvas"); cv.width = nx * 256; cv.height = ny * 256;
      const ctx = cv.getContext("2d", { willReadFrequently: true });
      let done = 0;
      await Promise.all([...Array(nx * ny).keys()].map(async (k) => {
        const x = x0 + (k % nx), y = y0 + Math.floor(k / nx);
        const r = await fetch(`https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${z}/${x}/${y}.png`);
        if (!r.ok) throw new Error(`tile ${z}/${x}/${y}: HTTP ${r.status}`);
        const bmp = await createImageBitmap(await r.blob());
        ctx.drawImage(bmp, (x - x0) * 256, (y - y0) * 256);
        status(`${LL("지형 타일", "terrain tiles")} ${++done}/${nx * ny}`);
      }));
      // crop to the view
      const size = 2 * Math.PI * R, tile = size / 2 ** z, px = tile / 256;
      const mx = (lon) => R * lon * Math.PI / 180, my = (la) => R * Math.log(Math.tan(Math.PI / 4 + la * Math.PI / 360));
      const left0 = x0 * tile - size / 2, top0 = size / 2 - y0 * tile;
      const c0 = Math.max(0, Math.floor((mx(b.getWest()) - left0) / px)), c1 = Math.min(cv.width, Math.ceil((mx(b.getEast()) - left0) / px));
      const r0 = Math.max(0, Math.floor((top0 - my(b.getNorth())) / px)), r1 = Math.min(cv.height, Math.ceil((top0 - my(b.getSouth())) / px));
      const w = c1 - c0, h = r1 - r0;
      const d = ctx.getImageData(c0, r0, w, h).data, arr = new Float32Array(w * h);
      for (let i = 0; i < w * h; i++) arr[i] = d[i * 4] * 256 + d[i * 4 + 1] + d[i * 4 + 2] / 256 - 32768;
      status(LL("파이썬으로 넘기는 중…", "Passing to Python…"));
      const out = await gisCall("load", { format: "array", nrows: h, ncols: w, epsg: 3857, x_left: left0 + c0 * px, y_top: top0 - r0 * px, dx: px, dy: px,
        name: o.name || `DEM (z${z})`, kind: "dem", mask_sea: o.maskSea !== false, key: o.key || "dem" + (Object.keys(G.rasters).length + 1) }, { z: arr });
      G.map.attributionControl.addAttribution("DEM: Terrain Tiles (Mapzen/Tilezen, AWS Open Data)");
      return out;
    }
  }
  let geotiffLib = null;
  function loadGeoTIFF() {
    if (window.GeoTIFF) return Promise.resolve(window.GeoTIFF);
    return geotiffLib || (geotiffLib = new Promise((res, rej) => { const s = document.createElement("script"); s.src = "https://cdn.jsdelivr.net/npm/geotiff@2.1.3/dist-browser/geotiff.js"; s.onload = () => res(window.GeoTIFF); s.onerror = () => { geotiffLib = null; rej(new Error("geotiff.js could not be loaded")); }; document.head.appendChild(s); }));
  }
  async function readTiff(tiff, base, viewOnly, o = {}) {
    // GeoTIFF / COG -> raster store. viewOnly: a lat/lon file read for the map view only (remote COGs); o overrides the panel's kind/group/CRS
    const kind = o.kind || val("gd-kind"), group = o.group ?? val("gd-group").trim();
    let epsg = o.epsg || val("gd-epsg");
    const common = { kind, group, mask_sea: kind === "dem" && on("gd-sea"), unit: kind === "dem" ? "m" : "" };
    const needProj = (e) => e && !["4326", "3857", "auto"].includes(String(e));
    const img = await tiff.getImage();
    const [xmin, ymin, xmax, ymax] = img.getBoundingBox();
    const gk = img.getGeoKeys() || {};
    if (epsg === "auto") epsg = String(gk.ProjectedCSTypeGeoKey || gk.GeographicTypeGeoKey || 4326);
    if (+epsg === 32767 || !+epsg) throw new Error(LL("좌표계를 읽지 못했습니다. '좌표계'에서 직접 고르세요.", "Unknown CRS: choose it under 'CRS'."));
    if (needProj(epsg)) await W().PY.ensure(["pyproj"]);
    const w = img.getWidth(), h = img.getHeight();
    let bx = [xmin, ymin, xmax, ymax];
    if (viewOnly && +epsg === 4326) {     // only the part under the map
      const b = G.map.getBounds();
      bx = [Math.max(xmin, b.getWest()), Math.max(ymin, b.getSouth()), Math.min(xmax, b.getEast()), Math.min(ymax, b.getNorth())];
      if (bx[2] <= bx[0] || bx[3] <= bx[1]) throw new Error(LL("지도 범위가 파일 범위 밖입니다.", "The map view is outside the file."));
    }
    const fw = w * (bx[2] - bx[0]) / (xmax - xmin), fh = h * (bx[3] - bx[1]) / (ymax - ymin);
    const scale = Math.min(1, Math.sqrt(4e6 / (fw * fh)));
    const w2 = Math.max(2, Math.round(fw * scale)), h2 = Math.max(2, Math.round(fh * scale));
    // a remote file is read through the tiff (it picks a matching overview); a local file through its full image
    const bands = viewOnly ? await tiff.readRasters({ bbox: bx, width: w2, height: h2, resampleMethod: "bilinear" })
      : await img.readRasters(scale < 1 ? { width: w2, height: h2, resampleMethod: "bilinear" } : {});
    const nod = img.getGDALNoData();
    for (let k = 0; k < bands.length; k++) {
      const arr = Float32Array.from(bands[k]);
      const name = bands.length > 1 ? `${base}_b${k + 1}` : base;
      const out = await gisCall("load", Object.assign({ format: "array", nrows: h2, ncols: w2, epsg: +epsg, x_left: bx[0], y_top: bx[3], dx: (bx[2] - bx[0]) / w2, dy: (bx[3] - bx[1]) / h2, nodata: nod, name, key: "f" + Date.now() + "_" + k }, common), { z: arr });
      registerRaster(out.info, out.layer, k === 0);
    }
  }
  async function loadFile(file) {
    initMap();
    const kind = val("gd-kind"), group = val("gd-group").trim(), base = (val("gd-name").trim() || file.name.replace(/\.[^.]+$/, ""));
    let epsg = val("gd-epsg");
    status(`${file.name} …`);
    try {
      const ext = file.name.split(".").pop().toLowerCase();
      const common = { kind, group, mask_sea: kind === "dem" && on("gd-sea"), unit: kind === "dem" ? "m" : "" };
      const needProj = (e) => e && !["4326", "3857", "auto"].includes(String(e));
      if (ext === "asc" || ext === "txt") {
        if (epsg === "auto") epsg = "4326";
        if (needProj(epsg)) await W().PY.ensure(["pyproj"]);
        const out = await gisCall("load", Object.assign({ format: "asc", text: await file.text(), epsg: +epsg, name: base, key: "f" + Date.now() }, common));
        registerRaster(out.info, out.layer, true);
      } else if (ext === "hgt") {
        const buf = new DataView(await file.arrayBuffer());
        const n = Math.round(Math.sqrt(buf.byteLength / 2));
        const m = file.name.match(/([NS])(\d+)([EW])(\d+)/i);
        if (!m) throw new Error(LL("파일 이름에서 위치를 읽지 못했습니다 (예: N35E128.hgt).", "Cannot read the tile position from the file name (e.g. N35E128.hgt)."));
        const la = (m[1].toUpperCase() === "N" ? 1 : -1) * +m[2], lo = (m[3].toUpperCase() === "E" ? 1 : -1) * +m[4];
        const step = n > 1801 ? 2 : 1, nn = Math.floor((n - 1) / step) + 1, arr = new Float32Array(nn * nn);
        for (let i = 0; i < nn; i++) for (let j = 0; j < nn; j++) { const v = buf.getInt16(((i * step) * n + j * step) * 2, false); arr[i * nn + j] = v === -32768 ? NaN : v; }
        const cell = step / (n - 1);
        const out = await gisCall("load", Object.assign({ format: "array", nrows: nn, ncols: nn, epsg: 4326, x_left: lo - cell / 2, y_top: la + 1 + cell / 2, dx: cell, dy: cell, name: base, key: "f" + Date.now() }, common), { z: arr });
        registerRaster(out.info, out.layer, true);
      } else if (ext === "zip") {
        const JSZip = await window.WBReport.loadJSZip(), zip = await JSZip.loadAsync(await file.arrayBuffer());
        const inner = Object.values(zip.files).filter((f) => !f.dir && /\.(tif|tiff|hgt|asc)$/i.test(f.name));
        if (!inner.length) throw new Error(LL("ZIP 안에 .tif, .hgt, .asc가 없습니다.", "No .tif, .hgt or .asc inside the ZIP."));
        for (const f of inner) await loadFile(new File([await f.async("arraybuffer")], f.name.split("/").pop()));
        return;
      } else {
        const GT = await loadGeoTIFF();
        await readTiff(await GT.fromArrayBuffer(await file.arrayBuffer()), base, false);
      }
      const r = Object.values(G.rasters).slice(-1)[0];
      if (r && r.bounds) G.map.fitBounds(r.bounds);
      status(`${file.name}: ${LL("불러옴", "loaded")}`);
    } catch (e) { toast(e.message); status(e.message); }
  }
  async function importIso() {
    const res = W().iso && W().iso.last;
    if (!res) { toast(LL("먼저 아이소스케이프 탭에서 분석을 실행하세요.", "Run an analysis in the Isoscape tab first.")); return; }
    initMap();
    try {
      const out = await gisCall("import_grid", { grid: res.data.grid, name: res.data.label, key: "iso_import", cmap: W().iso.cmap || "viridis" });
      registerRaster(out.info, out.layer, true);
      G.map.fitBounds(out.info.bounds);
    } catch (e) { toast(e.message); }
  }

  // ------------------------------------------------------------------ analyses
  function needDem() { const d = val("gt-dem") || G.dem; if (!d) { toast(LL("먼저 DEM을 불러오세요 (①).", "Load a DEM first (①).")); return null; } return d; }
  function needPts(which) {
    let pts = pointRows();
    if (which === "sel") { const i = G.ed.sel; pts = pts.filter((p) => p.row === i); if (!pts.length) { toast(LL("표에서 좌표가 있는 행을 하나 고르세요.", "Select a table row with coordinates.")); return null; } }
    if (!pts.length) { toast(LL("표에 좌표가 있는 지점이 없습니다.", "No points with coordinates in the table.")); return null; }
    return pts;
  }
  const lite = (pts) => pts.map((p) => ({ lat: p.lat, lon: p.lon, name: String(p.name), id: String(p.id) }));
  function showResult(type, title, res, settings, metaExtra) {
    let box = document.getElementById("gr-" + type);
    if (!box) { box = document.createElement("section"); box.id = "gr-" + type; box.className = "gisres"; $("#gis-results").prepend(box); }
    box.innerHTML = `<h2>${esc(title)}</h2><div class="gisres-body"></div>`;
    W().renderResults($(".gisres-body", box), res, "gis_" + type, () => Object.assign({
      title: title, file: LL("공간·환경 분석 탭", "GIS tab"), n: pointRows().length, settings: settings || [],
      dataAoa: [G.ed.cols].concat(G.ed.rows),
      extraFiles: (res.layers || []).filter((l) => l.kind === "vector").map((l) => ({ name: `layers/${l.key}.geojson`, data: JSON.stringify(l.geojson) })),
    }, typeof metaExtra === "function" ? metaExtra() : metaExtra || {}));
    box.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  async function run(btn, fn) { busy(btn, true); try { await fn(); } catch (e) { toast(e.message); status(e.message); } finally { busy(btn, false); } }
  const runTerrain = (btn) => run(btn, async () => {
    const dem = needDem(); if (!dem) return;
    const products = checked('input[name="gt-prod"]');
    const res = await gisCall("terrain", { dem, products, interval: num("gt-int", null), azimuth: num("gt-az", 315), altitude: num("gt-alt", 45), multi: on("gt-multi"), tpi_radius: num("gt-tpir", 300) });
    handleLayers(res);
    if (products.includes("hillshade")) { const hs = G.layers.find((l) => l.rkey === dem + "_hs"); if (hs) { hs.opacity = 0.55; drawLayer(hs); } const d = G.layers.find((l) => l.rkey === dem); if (d) { d.visible = false; drawLayer(d); } restack(); renderLayerPanel(); }
    showResult("terrain", LL("지형 분석", "Terrain analysis"), res, [[LL("산출물", "Products"), products.join(", ")], [LL("등고선 간격", "Contour interval"), val("gt-int") ? `${num("gt-int", 20)} m` : LL("자동", "auto")]]);
  });
  const runCatchment = (btn) => run(btn, async () => {
    const dem = needDem(); if (!dem) return; const pts = needPts(val("gc-which")); if (!pts) return;
    const thr = val("gc-thr").split(/[,\s]+/).map(Number).filter((x) => x > 0);
    const res = await gisCall("catchment", { dem, points: lite(pts), thresholds: thr });
    handleLayers(res);
    showResult("catch", LL("보행 시간 권역", "Walking-time catchments"), res, [[LL("시간", "Minutes"), thr.join(", ")], [LL("지점 수", "Points"), pts.length]]);
  });
  const runWatershed = (btn) => run(btn, async () => {
    const dem = needDem(); if (!dem) return; const pts = needPts(val("gw-which")); if (!pts) return;
    const res = await gisCall("watershed", { dem, points: lite(pts), stream_km2: num("gw-thr", 1), snap_m: num("gw-snap", 300) });
    handleLayers(res);
    showResult("basin", LL("유역 분석", "Watersheds"), res, [[LL("하천 기준", "Stream threshold"), `${num("gw-thr", 1)} km²`], [LL("옮김 반경", "Snap radius"), `${num("gw-snap", 300)} m`], [LL("지점 수", "Points"), pts.length]]);
  });
  const runViewshed = (btn) => run(btn, async () => {
    const dem = needDem(); if (!dem) return; const pts = needPts(val("gv-which")); if (!pts) return;
    const res = await gisCall("viewshed", { dem, points: lite(pts), observer_h: num("gv-oh", 1.6), target_h: num("gv-th", 0), radius_km: num("gv-rad", 8) });
    handleLayers(res);
    showResult("view", LL("가시권", "Viewshed"), res, [[LL("반경", "Radius"), `${num("gv-rad", 8)} km`], [LL("관측자 높이", "Observer height"), `${num("gv-oh", 1.6)} m`]]);
  });
  const runExtract = (btn) => run(btn, async () => {
    const keys = checked('input[name="gx-r"]'); if (!keys.length) { toast(LL("래스터를 고르세요.", "Choose rasters.")); return; }
    const pts = needPts("all"); if (!pts) return;
    const res = await gisCall("extract", { points: lite(pts), keys });
    for (const [name, vals] of Object.entries(res.columns)) {
      const col = G.ed.rows.map(() => "");
      pts.forEach((p, k) => { col[p.row] = vals[k] === null ? "" : String(vals[k]); });
      G.ed.setColumn(name, col);
    }
    toast(LL("표에 열을 추가했습니다.", "Columns added to the table."));
  });
  const runPattern = (btn) => run(btn, async () => {
    const pts = needPts("all"); if (!pts) return;
    const gcol = val("gs-group");
    const res = await gisCall("pattern", { points: lite(pts), region: val("gs-region"), buffer_km: num("gs-buf", 2), nsim: num("gs-nsim", 199), dem: G.dem, group_values: gcol ? pts.map((p) => String(p.rec[gcol] ?? "")) : null });
    handleLayers(res);
    showResult("pattern", LL("점 패턴 분석", "Point pattern analysis"), res, [[LL("영역", "Region"), val("gs-region")], [LL("모의 횟수", "Simulations"), num("gs-nsim", 199)], [LL("집단", "Group"), gcol || "–"]]);
  });
  const runKDE = (btn) => run(btn, async () => {
    const pts = needPts("all"); if (!pts) return;
    const wcol = val("gk-w");
    const res = await gisCall("kde", { points: lite(pts), bandwidth_km: num("gk-h", null), weights: wcol ? pts.map((p) => parseFloat(p.rec[wcol]) || 0) : null });
    handleLayers(res);
    showResult("kde", LL("커널밀도", "Kernel density"), res, [[LL("대역폭", "Bandwidth"), val("gk-h") || LL("자동", "auto")], [LL("가중치", "Weights"), wcol || "–"]]);
  });
  const runHotspot = (btn) => run(btn, async () => {
    const pts = needPts("all"); if (!pts) return; const vcol = val("gh-v"); if (!vcol) { toast(LL("값 열을 고르세요.", "Choose a value field.")); return; }
    const res = await gisCall("hotspot", { points: lite(pts), values: pts.map((p) => parseFloat(p.rec[vcol])), band_km: num("gh-band", null), adjust: on("gh-holm") ? "holm" : "", label: vcol });
    handleLayers(res);
    showResult("hot", LL("핫스폿 분석 (Gi*)", "Hot spot analysis (Gi*)"), res, [[LL("값", "Value"), vcol], [LL("거리 대역", "Distance band"), val("gh-band") || LL("자동", "auto")]]);
  });
  const runSiteLoc = (btn) => run(btn, async () => {
    const pts = needPts("all"); if (!pts) return; const keys = checked('input[name="gl-r"]');
    const res = await gisCall("siteloc", { points: lite(pts), keys, n_bg: num("gl-n", 2000), region: val("gl-region") });
    showResult("siteloc", LL("유적 입지 분석", "Site location analysis"), res, [[LL("변수", "Variables"), keys.map((k) => (G.rasters[k] || {}).name).join(", ")], [LL("배경 수", "Background"), num("gl-n", 2000)]]);
  });
  const runSDM = (btn) => run(btn, async () => {
    let pts = needPts("all"); if (!pts) return;
    const fc = val("gm-fcol"), fv = val("gm-fval").trim();
    if (fc && fv) pts = pts.filter((p) => String(p.rec[fc] ?? "").trim() === fv);
    const keys = checked('input[name="gm-c"]'); if (!keys.length) { toast(LL("환경 변수를 고르세요.", "Choose environmental variables.")); return; }
    status(LL("scikit-learn 불러오는 중 (처음 한 번)…", "Loading scikit-learn (first time only)…"));
    await W().PY.ensure(["scikit-learn"]);
    status("");
    const model = val("gm-model");
    const res = await gisCall("sdm", { points: lite(pts), keys, model, features: checked('input[name="gm-feat"]').includes("auto") ? "auto" : checked('input[name="gm-feat"]').join("") || "lq", tune: !!(document.getElementById("gm-tune") || {}).checked, beta: num("gm-beta", 1), n_bg: num("gm-nbg", 10000), folds: num("gm-folds", 5), cv: val("gm-cv"), project_groups: checked('input[name="gm-p"]') });
    handleLayers(res);
    showResult("sdm", LL("분포 모형", "Distribution model") + ` (${model === "rf" ? "Random forest" : model.toUpperCase().replace("MAXENT", "MaxEnt")})`, res,
      [[LL("출현 지점", "Presences"), `${pts.length}${fc && fv ? ` (${fc} = ${fv})` : ""}`], [LL("변수", "Variables"), keys.map((k) => (G.rasters[k] || {}).name).join(", ")], ["β", num("gm-beta", 1)], [LL("교차검증", "Cross-validation"), `${num("gm-folds", 5)} × ${val("gm-cv")}`]]);
  });
  const runSPD = (btn) => run(btn, async () => {
    const c14 = val("gp-c14"), err = val("gp-err");
    if (!c14 || !err) { toast(LL("14C 연대와 오차 열을 고르세요.", "Choose the 14C age and error columns.")); return; }
    const recs = G.ed.rows.map((r) => Object.fromEntries(G.ed.cols.map((c, j) => [c, r[j]])));
    const g = (r, c) => (c ? String(r[c] ?? "").trim() : "");
    const dates = recs.filter((r) => g(r, c14) && g(r, err)).map((r) => ({ c14: parseFloat(g(r, c14)), err: parseFloat(g(r, err)), site: g(r, val("gp-site")) || "site", lab: g(r, val("gp-lab")), group: g(r, val("gp-grp")), curve: g(r, val("gp-curve")) || "intcal20" }));
    if (!G.curves) {
      status(LL("보정곡선 불러오는 중…", "Loading calibration curves…"));
      const [a, b] = await Promise.all(["intcal20", "marine20"].map((n) => fetch(`../scripts/dietmix/data/${n}.14c`).then((r) => r.text())));
      G.curves = { intcal20: a, marine20: b };
    }
    const res = await gisCall("spd", { dates, curves: G.curvesSent ? {} : G.curves, model: val("gp-model"), nsim: num("gp-nsim", 200), bin_h: num("gp-h", 100), runm: num("gp-runm", 50), normalise: on("gp-norm"), start_bp: num("gp-start", null), end_bp: num("gp-end", null) });
    G.curvesSent = true; status("");
    showResult("spd", LL("방사성탄소 SPD", "Radiocarbon SPD"), res, [[LL("연대 수", "Dates"), dates.length], [LL("귀무모형", "Null model"), val("gp-model")], [LL("묶음 h", "Bin h"), `${num("gp-h", 100)} yr`], [LL("이동평균", "Running mean"), `${num("gp-runm", 50)} yr`]]);
  });

  // ------------------------------------------------------------------ loader, tab hooks, state for the composer
  function init() {
    if (G.inited) return; G.inited = true;
    const loader = new (W().Loader)($("#gis-loader"), { example: "examples/gis_example.xlsx" });
    loader.onchange = (rows) => { const cols = []; rows.forEach((r) => Object.keys(r).forEach((c) => { if (!cols.includes(c)) cols.push(c); })); G.ed.setData(cols, rows); zoomToPoints(); };
    G.loader = loader;
    setupEditor();
    buildPanels();
    $("#gis-layout-open").addEventListener("click", () => window.WBLayout && window.WBLayout.open());
  }
  function onShow() {
    init(); initMap();
    setTimeout(() => { G.map.invalidateSize(); redrawPoints(); renderLayerPanel(); }, 60);
  }
  document.addEventListener("DOMContentLoaded", () => {
    W().onTab.gis = onShow;
    W().onLang.push(() => { if (!G.inited) return; setupEditorLabels(); buildPanels(); renderLayerPanel(); });
    if (location.hash === "#gis") onShow();
  });
  function setupEditorLabels() {
    const saved = { cols: G.ed.cols.slice(), rows: G.ed.rows.map((r) => r.slice()) };
    setupEditor(); G.ed.setData(saved.cols, saved.rows); redrawPoints();
  }

  window.WBGIS = {
    G, pointRows, styleInfo, pieSVG, legendHTML, initMap,
    api: { gisCall, handleLayers, readTiff, needPts, initMap, addLayer, removeLayer, drawLayer, restack, addRasterLayer, addVectorLayer, registerRaster, refreshRasterLists, renderLayerPanel, showResult,
      terrainTiles, loadGeoTIFF, status, busy, init, onShow },
    state() {
      return { map: G.map, base: G.base, layers: G.layers.filter((l) => l.visible), all: G.layers, bounds: G.map ? G.map.getBounds() : null, styleInfo, pointRows, pieSVG };
    },
  };
})();
