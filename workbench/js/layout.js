/* Map layout composer (like the QGIS print layout): a page with a map frame, legend, scale bar,
 * north arrow, graticule, title and text, locator (inset) map, analysis figures and images.
 * Items are placed in millimetres; the page is rendered as SVG (vectors stay vectors, the basemap and
 * raster layers are embedded images) and exported as SVG, PNG (300 dpi) or PDF. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const opt = (v, l, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(l ?? v)}</option>`;
  const R = 6378137, PT = 0.3528, FONT = "'Noto Sans KR','Malgun Gothic','Apple SD Gothic Neo','NanumGothic',sans-serif";
  const PAGES = { A4: [210, 297], A3: [297, 420], A5: [148, 210], Letter: [216, 279] };
  const TILE = {
    osm: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", max: 19, attr: "© OpenStreetMap contributors" },
    topo: { url: "https://a.tile.opentopomap.org/{z}/{x}/{y}.png", max: 17, attr: "© OpenStreetMap contributors, SRTM · © OpenTopoMap (CC-BY-SA)" },
    sat: { url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", max: 19, attr: "Tiles © Esri — Esri, Maxar, Earthstar Geographics" },
  };
  const LY = { page: { size: "A4", orient: "landscape" }, items: [], sel: null, seq: 0, cache: new Map(), basemap: null, scale: 3 };
  const mx = (lon) => R * lon * Math.PI / 180;
  const my = (lat) => R * Math.log(Math.tan(Math.PI / 4 + Math.max(-85, Math.min(85, lat)) * Math.PI / 360));
  const imx = (x) => x / R * 180 / Math.PI;
  const imy = (y) => (2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) * 180 / Math.PI;
  const pageWH = () => { const [a, b] = PAGES[LY.page.size] || PAGES.A4; return LY.page.orient === "landscape" ? [b, a] : [a, b]; };
  const toast = (m) => window.WB.toast(m);

  // ------------------------------------------------------------------ geometry of a map frame
  function frame(it) {
    // extent adjusted to the frame's aspect ratio (Web Mercator)
    const v = it.view;
    let x1 = mx(v.west), x2 = mx(v.east), y1 = my(v.south), y2 = my(v.north);
    const cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
    let w = x2 - x1, h = y2 - y1;
    const a = it.w / it.h;
    if (w / h > a) h = w / a; else w = h * a;
    x1 = cx - w / 2; x2 = cx + w / 2; y1 = cy - h / 2; y2 = cy + h / 2;
    const lat = imy(cy);
    const mPerMm = (w / it.w) * Math.cos(lat * Math.PI / 180);
    return { x1, x2, y1, y2, lat, mPerMm, scale: mPerMm * 1000,
      xy: (lon, la) => [it.x + (mx(lon) - x1) / (x2 - x1) * it.w, it.y + (y2 - my(la)) / (y2 - y1) * it.h],
      bounds: { west: imx(x1), east: imx(x2), south: imy(y1), north: imy(y2) } };
  }
  function setScale(it, denom) {
    const f = frame(it), c = { x: (f.x1 + f.x2) / 2, y: (f.y1 + f.y2) / 2 };
    const wm = it.w * denom / 1000 / Math.cos(f.lat * Math.PI / 180), hm = wm * it.h / it.w;
    it.view = { west: imx(c.x - wm / 2), east: imx(c.x + wm / 2), south: imy(c.y - hm / 2), north: imy(c.y + hm / 2) };
  }
  function zoom(it, k) {
    const f = frame(it), cx = (f.x1 + f.x2) / 2, cy = (f.y1 + f.y2) / 2, w = (f.x2 - f.x1) * k / 2, h = (f.y2 - f.y1) * k / 2;
    it.view = { west: imx(cx - w), east: imx(cx + w), south: imy(cy - h), north: imy(cy + h) };
  }
  function pan(it, dx, dy) {
    const f = frame(it), w = (f.x2 - f.x1) * dx, h = (f.y2 - f.y1) * dy;
    it.view = { west: imx(f.x1 + w), east: imx(f.x2 + w), south: imy(f.y1 + h), north: imy(f.y2 + h) };
  }

  // ------------------------------------------------------------------ raster part of a map (tiles + raster layers)
  const loadImg = (src) => new Promise((res) => { const im = new Image(); im.crossOrigin = "anonymous"; im.onload = () => res(im); im.onerror = () => res(null); im.src = src; });
  async function mapImage(it, ppm) {
    const st = window.WBGIS.state();
    const f = frame(it);
    const W = Math.max(2, Math.round(it.w * ppm)), H = Math.max(2, Math.round(it.h * ppm));
    const rasters = st.layers.filter((l) => l.type === "raster").slice().reverse();
    const key = JSON.stringify([W, H, f.x1, f.x2, f.y1, f.y2, it.base, rasters.map((l) => [l.id, l.opacity])]);
    if (LY.cache.has(key)) return LY.cache.get(key);
    const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
    const ctx = cv.getContext("2d");
    let failed = 0;
    if (TILE[it.base]) {
      const t = TILE[it.base], world = 2 * Math.PI * R;
      let z = Math.round(Math.log2(W * world / ((f.x2 - f.x1) * 256)));
      z = Math.max(0, Math.min(t.max, z));
      const n = 2 ** z, tsize = world / n;
      const tx0 = Math.floor((f.x1 + world / 2) / tsize), tx1 = Math.floor((f.x2 + world / 2) / tsize);
      const ty0 = Math.floor((world / 2 - f.y2) / tsize), ty1 = Math.floor((world / 2 - f.y1) / tsize);
      const jobs = [];
      for (let x = tx0; x <= tx1; x++) for (let y = ty0; y <= ty1; y++) {
        if (y < 0 || y >= n) continue;
        const xx = ((x % n) + n) % n;
        const url = t.url.replace("{z}", z).replace("{x}", xx).replace("{y}", y);
        jobs.push(loadImg(url).then((im) => {
          if (!im) { failed++; return; }
          const left = (x * tsize - world / 2 - f.x1) / (f.x2 - f.x1) * W, top = (f.y2 - (world / 2 - y * tsize)) / (f.y2 - f.y1) * H;
          ctx.drawImage(im, left, top, tsize / (f.x2 - f.x1) * W + 0.5, tsize / (f.y2 - f.y1) * H + 0.5);
        }));
        if (jobs.length > 400) break;
      }
      await Promise.all(jobs);
    }
    for (const l of rasters) {
      const im = await loadImg("data:image/png;base64," + l.png);
      if (!im) continue;
      const [[s, w], [n, e]] = l.bounds;
      const left = (mx(w) - f.x1) / (f.x2 - f.x1) * W, right = (mx(e) - f.x1) / (f.x2 - f.x1) * W;
      const top = (f.y2 - my(n)) / (f.y2 - f.y1) * H, bottom = (f.y2 - my(s)) / (f.y2 - f.y1) * H;
      ctx.globalAlpha = l.opacity; ctx.imageSmoothingEnabled = true;
      ctx.drawImage(im, left, top, right - left, bottom - top);
      ctx.globalAlpha = 1;
    }
    let url;
    try { url = cv.toDataURL("image/png"); } catch (e) { url = null; failed = -1; }
    const out = { url, failed };
    LY.cache.set(key, out);
    if (LY.cache.size > 40) LY.cache.delete(LY.cache.keys().next().value);
    return out;
  }

  // ------------------------------------------------------------------ vector basemap (Natural Earth, bundled)
  async function basemap() {
    if (LY.basemap) return LY.basemap;
    try { const r = await fetch("../scripts/dietmix/data/basemap_neasia.json"); LY.basemap = await r.json(); } catch (e) { LY.basemap = { countries: [] }; }
    return LY.basemap;
  }
  function landPaths(bm, f, it) {
    const out = [];
    for (const c of bm.countries || []) for (const ring of c.rings || []) {
      const pts = ring.map(([lo, la]) => f.xy(lo, la));
      out.push("M" + pts.map((p) => p[0].toFixed(2) + "," + p[1].toFixed(2)).join("L") + "Z");
    }
    return out.join("");
  }

  // ------------------------------------------------------------------ SVG of each item
  const txt = (x, y, s, size, o = {}) => `<text x="${x.toFixed(2)}" y="${y.toFixed(2)}" font-size="${(size * PT).toFixed(2)}" font-family="${FONT}"${o.anchor ? ` text-anchor="${o.anchor}"` : ""}${o.weight ? ` font-weight="${o.weight}"` : ""}${o.fill ? ` fill="${o.fill}"` : ' fill="#1a1b1d"'}${o.baseline ? ` dominant-baseline="${o.baseline}"` : ""}${o.halo ? ` stroke="#fff" stroke-width="${(size * PT * 0.25).toFixed(2)}" paint-order="stroke"` : ""}>${esc(s)}</text>`;
  function niceStep(span) {
    const steps = [0.001, 0.002, 0.005, 0.01, 0.02, 0.025, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20];
    return steps.find((s) => span / s <= 6) || 30;
  }
  const dms = (v, pos, neg) => { const a = Math.abs(v), d = Math.floor(a + 1e-9), m = (a - d) * 60; const mm = Math.round(m * 10) / 10; return `${d}°${mm ? (Number.isInteger(mm) ? mm : mm.toFixed(1)) + "′" : ""}${v >= 0 ? pos : neg}`; };
  async function mapSVG(it, ppm) {
    const st = window.WBGIS.state(), f = frame(it);
    const clip = `clip${it.id}`;
    let s = `<defs><clipPath id="${clip}"><rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}"/></clipPath></defs>`;
    s += `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="${it.base === "vector" ? "#dfeaf3" : "#ffffff"}"/>`;
    s += `<g clip-path="url(#${clip})">`;
    if (it.base === "vector") { const bm = await basemap(); s += `<path d="${landPaths(bm, f, it)}" fill="#f4f1e8" stroke="#8d8a80" stroke-width="0.15"/>`; }
    const img = await mapImage(it, ppm);
    if (img.url) s += `<image x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" href="${img.url}" preserveAspectRatio="none"/>`;
    // vector layers, bottom to top
    const lw = (mm) => mm.toFixed(2);
    for (const l of st.layers.slice().reverse()) {
      if (l.type === "vector") {
        for (const ft of l.geojson.features) {
          const g = ft.geometry, p = ft.properties || {};
          const col = l.role === "contours" ? "#7a4e1d" : l.role === "isochrones" ? "#3b528b" : p.color || "#2a78d6";
          const width = l.role === "contours" ? (p.index ? 0.3 : 0.14) : 0.35;
          if (g.type === "LineString") s += `<path d="M${g.coordinates.map(([a, b]) => f.xy(a, b).map((v) => v.toFixed(2)).join(",")).join("L")}" fill="none" stroke="${col}" stroke-width="${lw(width)}" stroke-opacity="${l.opacity}"${l.role === "isochrones" ? ' stroke-dasharray="1.2 0.6"' : ""}/>`;
          else if (g.type === "Polygon") s += `<path d="M${g.coordinates[0].map(([a, b]) => f.xy(a, b).map((v) => v.toFixed(2)).join(",")).join("L")}Z" fill="none" stroke="${col}" stroke-width="0.4" stroke-dasharray="1.5 0.8" stroke-opacity="${l.opacity}"/>`;
          else if (g.type === "Point") { const [x, y] = f.xy(...g.coordinates); s += `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${p.centre ? 0.9 : 1.3}" fill="${p.color || col}" stroke="#1a1b1d" stroke-width="0.15" fill-opacity="${l.opacity}"/>`; }
        }
        if (l.role === "contours" && it.contourLabels) {
          // label index contours only, at most one per line, skipping labels that would collide (8 mm cells)
          const used = new Set();
          for (const ft of l.geojson.features) {
            const cs = ft.geometry.coordinates;
            if (!ft.properties.index || cs.length < 6) continue;
            const pts = cs.map(([a, b]) => f.xy(a, b));
            let len = 0; for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
            if (len < 25) continue;
            const [x, y] = pts[Math.floor(pts.length / 2)];
            const cell = `${Math.floor(x / 8)},${Math.floor(y / 8)}`;
            if (used.has(cell) || x < it.x + 3 || x > it.x + it.w - 3 || y < it.y + 3 || y > it.y + it.h - 3) continue;
            used.add(cell);
            s += txt(x, y, String(ft.properties.elev), 5.5, { anchor: "middle", fill: "#7a4e1d", halo: true, baseline: "middle" });
          }
        }
      }
      if (l.type === "points") {
        const info = st.styleInfo(l), pts = st.pointRows(), stl = l.style, r = stl.size * 0.28;
        const maxTot = info.kind === "pie" ? Math.max(1, ...pts.map((p) => stl.pie.reduce((a, k) => a + (parseFloat(p.rec[k]) || 0), 0))) : 1;
        for (const p of pts) {
          const [x, y] = f.xy(p.lon, p.lat);
          if (x < it.x - 5 || x > it.x + it.w + 5 || y < it.y - 5 || y > it.y + it.h + 5) continue;
          if (info.kind === "pie") {
            const vals = stl.pie.map((k) => Math.max(0, parseFloat(p.rec[k]) || 0)), tot = vals.reduce((a, b) => a + b, 0) || 1;
            const rr = stl.pieScale ? 1.5 + 3 * Math.sqrt(tot / maxTot) : r * 1.6;
            let a0 = -Math.PI / 2;
            vals.forEach((v, i) => {
              if (v <= 0) return; const a1 = a0 + v / tot * 2 * Math.PI;
              if (v / tot > 0.9999) s += `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${rr.toFixed(2)}" fill="${info.colors[stl.pie[i]]}"/>`;
              else s += `<path d="M${x.toFixed(2)},${y.toFixed(2)} L${(x + rr * Math.cos(a0)).toFixed(2)},${(y + rr * Math.sin(a0)).toFixed(2)} A${rr.toFixed(2)},${rr.toFixed(2)} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${(x + rr * Math.cos(a1)).toFixed(2)},${(y + rr * Math.sin(a1)).toFixed(2)} Z" fill="${info.colors[stl.pie[i]]}"/>`;
              a0 = a1;
            });
            s += `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${rr.toFixed(2)}" fill="none" stroke="#1a1b1d" stroke-width="0.15"/>`;
          } else s += `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${r.toFixed(2)}" fill="${info.colorOf(p)}" stroke="#1a1b1d" stroke-width="0.18" fill-opacity="${l.opacity}"/>`;
          if (stl.label && String(p.rec[stl.label] ?? "").trim()) s += txt(x + r + 0.8, y, p.rec[stl.label], it.labelSize || 6.5, { baseline: "middle", halo: true });
        }
      }
    }
    // graticule lines inside
    let labels = "";
    if (it.grid) {
      const b = f.bounds, step = it.gridStep || niceStep(Math.max(b.east - b.west, b.north - b.south));
      const gl = "#5c5b57";
      for (let lo = Math.ceil(b.west / step) * step; lo <= b.east; lo += step) {
        const [x] = f.xy(lo, b.south);
        s += `<line x1="${x.toFixed(2)}" y1="${it.y}" x2="${x.toFixed(2)}" y2="${it.y + it.h}" stroke="${gl}" stroke-width="0.12" stroke-opacity="0.6"/>`;
        labels += txt(x, it.y + it.h + 3.2, dms(lo, "E", "W"), 6, { anchor: "middle" }) + `<line x1="${x.toFixed(2)}" y1="${it.y + it.h}" x2="${x.toFixed(2)}" y2="${it.y + it.h + 1}" stroke="#1a1b1d" stroke-width="0.2"/>`;
        labels += txt(x, it.y - 1.4, dms(lo, "E", "W"), 6, { anchor: "middle" }) + `<line x1="${x.toFixed(2)}" y1="${it.y}" x2="${x.toFixed(2)}" y2="${it.y - 0.8}" stroke="#1a1b1d" stroke-width="0.2"/>`;
      }
      for (let la = Math.ceil(b.south / step) * step; la <= b.north; la += step) {
        const [, y] = f.xy(b.west, la);
        s += `<line x1="${it.x}" y1="${y.toFixed(2)}" x2="${it.x + it.w}" y2="${y.toFixed(2)}" stroke="${gl}" stroke-width="0.12" stroke-opacity="0.6"/>`;
        labels += `<g transform="translate(${(it.x - 1.4).toFixed(2)},${y.toFixed(2)}) rotate(-90)">${txt(0, 0, dms(la, "N", "S"), 6, { anchor: "middle" })}</g>`;
        labels += `<g transform="translate(${(it.x + it.w + 3.4).toFixed(2)},${y.toFixed(2)}) rotate(-90)">${txt(0, 0, dms(la, "N", "S"), 6, { anchor: "middle" })}</g>`;
      }
    }
    if (it.attr !== false) {
      const a = [TILE[it.base] ? TILE[it.base].attr : it.base === "vector" ? "Natural Earth" : ""].concat(st.layers.some((l) => l.rkind === "dem" || l.rkind === "hillshade") ? ["DEM: Terrain Tiles (Mapzen/AWS)"] : []).filter(Boolean).join(" · ");
      if (a) s += txt(it.x + it.w - 1, it.y + it.h - 1, a, 4.5, { anchor: "end", fill: "#4f4e4a", halo: true });
    }
    s += `</g><rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="none" stroke="#1a1b1d" stroke-width="0.35"/>` + labels;
    return { svg: s, failed: img.failed };
  }
  function legendSVG(it) {
    const st = window.WBGIS.state();
    const rows = [];
    for (const l of st.layers) {
      if (l.type === "raster") {
        if (l.rkind === "hillshade" || !l.legend || !l.legend.stops) continue;
        rows.push({ head: l.name }); rows.push({ ramp: l.legend });
      } else if (l.type === "points") {
        const info = st.styleInfo(l);
        rows.push({ head: l.name + (l.style.field && (info.kind === "category" || info.kind === "graduated") ? ` (${l.style.field})` : "") });
        if (info.kind === "single") rows.push({ sym: l.style.color, text: LL("지점", "point") });
        if (info.kind === "category") info.cats.slice(0, 14).forEach((c) => rows.push({ sym: info.colors[c], text: c }));
        if (info.kind === "graduated") info.colors.forEach((c, i) => rows.push({ sym: c, text: `${+info.breaks[i].toPrecision(4)} – ${+info.breaks[i + 1].toPrecision(4)}` }));
        if (info.kind === "pie") info.fields.forEach((k) => rows.push({ box: info.colors[k], text: k }));
      } else if (l.type === "vector") {
        rows.push({ head: l.name });
        if (l.role === "contours") rows.push({ line: "#7a4e1d", text: LL("등고선 (굵은 선: 계곡선)", "contours (bold: index)") });
        else if (l.role === "isochrones") [...new Set(l.geojson.features.map((x) => x.properties.minutes))].forEach((m) => rows.push({ line: "#3b528b", dash: true, text: `${m} ${LL("분", "min")}` }));
        else if (l.legendItems) l.legendItems.forEach(([t, c]) => rows.push({ sym: c, text: t }));
        else [...new Map(l.geojson.features.filter((x) => x.properties.group).map((x) => [x.properties.group, x.properties.color])).entries()].forEach(([g, c]) => rows.push({ line: c, dash: true, text: g }));
      }
    }
    // shrink the text so that every row fits in the box (down to 4.5 pt)
    const nrow = rows.length + (it.title ? 1.4 : 0) + rows.filter((r) => r.ramp).length * 0.95;
    const fs = Math.max(4.5, Math.min(it.fontSize || 7.5, (it.h - 3) / (nrow * PT * 1.55))), lh = fs * PT * 1.55;
    let y = it.y + 2 + fs * PT, s = `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="#ffffff" fill-opacity="${it.bg === false ? 0 : 0.92}" stroke="${it.frame === false ? "none" : "#1a1b1d"}" stroke-width="0.25"/>`;
    if (it.title) { s += txt(it.x + 2, y, it.title, fs + 1.5, { weight: 700 }); y += lh * 1.2; }
    const gid = `lg${it.id}`;
    rows.forEach((r, k) => {
      if (y > it.y + it.h - 1) return;
      const x = it.x + 2.5;
      if (r.head) { s += txt(it.x + 2, y, r.head, fs, { weight: 600 }); y += lh; return; }
      if (r.ramp) {
        const id = `${gid}_${k}`;
        s += `<defs><linearGradient id="${id}">${r.ramp.stops.map((c, i) => `<stop offset="${(i / (r.ramp.stops.length - 1) * 100).toFixed(1)}%" stop-color="${c}"/>`).join("")}</linearGradient></defs>`;
        const bw = Math.min(it.w - 6, 40);
        s += `<rect x="${x}" y="${(y - fs * PT * 0.8).toFixed(2)}" width="${bw}" height="${(fs * PT * 0.9).toFixed(2)}" fill="url(#${id})" stroke="#1a1b1d" stroke-width="0.12"/>`;
        y += lh * 0.95;
        const u = r.ramp.unit ? ` ${r.ramp.unit}` : "";
        s += txt(x, y, `${+r.ramp.vmin.toPrecision(4)}${u}`, fs - 1) + txt(x + bw, y, `${+r.ramp.vmax.toPrecision(4)}${u}`, fs - 1, { anchor: "end" });
        y += lh; return;
      }
      const cy = y - fs * PT * 0.35;
      if (r.sym) s += `<circle cx="${x + 1.4}" cy="${cy.toFixed(2)}" r="1.2" fill="${r.sym}" stroke="#1a1b1d" stroke-width="0.15"/>`;
      if (r.box) s += `<rect x="${x + 0.2}" y="${(cy - 1.1).toFixed(2)}" width="2.4" height="2.2" fill="${r.box}" stroke="#1a1b1d" stroke-width="0.12"/>`;
      if (r.line) s += `<line x1="${x}" y1="${cy.toFixed(2)}" x2="${x + 3}" y2="${cy.toFixed(2)}" stroke="${r.line}" stroke-width="0.45"${r.dash ? ' stroke-dasharray="1 0.5"' : ""}/>`;
      s += txt(x + 4.5, y, r.text, fs - 0.5); y += lh;
    });
    return s;
  }
  function scaleSVG(it) {
    const m = LY.items.find((x) => x.id === it.mapId && x.type === "map") || LY.items.find((x) => x.type === "map");
    if (!m) return "";
    const f = frame(m);
    const target = it.w * 0.8 * f.mPerMm; // metres for 80% of the box
    const p = 10 ** Math.floor(Math.log10(target)); const nice = [1, 2, 2.5, 5, 10].map((k) => k * p).filter((v) => v <= target).pop() || p;
    const len = nice / f.mPerMm, seg = it.segments || 4, sh = 1.4, x0 = it.x + 1, y0 = it.y + it.h - 4;
    let s = "";
    for (let i = 0; i < seg; i++) s += `<rect x="${(x0 + i * len / seg).toFixed(2)}" y="${y0}" width="${(len / seg).toFixed(2)}" height="${sh}" fill="${i % 2 ? "#ffffff" : "#1a1b1d"}" stroke="#1a1b1d" stroke-width="0.15"/>`;
    const unit = nice >= 1000 ? "km" : "m", d = nice >= 1000 ? 1000 : 1;
    for (let i = 0; i <= seg; i += seg / 2) s += txt(x0 + i * len / seg, y0 - 0.9, `${+(nice * i / seg / d).toPrecision(3)}${i === seg ? " " + unit : ""}`, 6, { anchor: "middle" });
    if (it.showRatio !== false) s += txt(x0 + len + 2, y0 + sh, `1:${Math.round(f.scale / 10 ** Math.max(0, Math.floor(Math.log10(f.scale)) - 2)) * 10 ** Math.max(0, Math.floor(Math.log10(f.scale)) - 2)}`.replace(/\B(?=(\d{3})+(?!\d))/g, ","), 6);
    return s;
  }
  function northSVG(it) {
    const cx = it.x + it.w / 2, top = it.y + 1, h = it.h - 6, w = Math.min(it.w * 0.5, h * 0.5);
    return `<path d="M${cx},${top} L${cx + w / 2},${top + h} L${cx},${top + h * 0.78} Z" fill="#ffffff" stroke="#1a1b1d" stroke-width="0.25"/><path d="M${cx},${top} L${cx - w / 2},${top + h} L${cx},${top + h * 0.78} Z" fill="#1a1b1d"/>` +
      txt(cx, it.y + it.h - 0.6, "N", 9, { anchor: "middle", weight: 700 });
  }
  function textSVG(it) {
    const fs = it.size || 10, lh = fs * PT * 1.35, lines = String(it.text || "").split("\n");
    const ax = it.align === "center" ? it.x + it.w / 2 : it.align === "right" ? it.x + it.w : it.x;
    const anchor = it.align === "center" ? "middle" : it.align === "right" ? "end" : null;
    let s = it.frame ? `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="#fff" stroke="#1a1b1d" stroke-width="0.2"/>` : "";
    lines.forEach((ln, i) => { s += txt(ax + (anchor ? 0 : 0.5), it.y + fs * PT + i * lh, ln, fs, { anchor, weight: it.bold ? 700 : null }); });
    return s;
  }
  async function insetSVG(it) {
    const m = LY.items.find((x) => x.id === it.mapId && x.type === "map") || LY.items.find((x) => x.type === "map");
    const bm = await basemap();
    const b = m ? frame(m).bounds : { west: 124, east: 131, south: 33, north: 39 };
    const cx = (b.west + b.east) / 2, cy = (b.south + b.north) / 2, span = Math.max(b.east - b.west, b.north - b.south) * (it.zoomOut || 8);
    const fake = { id: it.id, x: it.x, y: it.y, w: it.w, h: it.h, view: { west: cx - span, east: cx + span, south: cy - span / 1.3, north: cy + span / 1.3 } };
    const f = frame(fake), clip = `clipi${it.id}`;
    const [ax, ay] = f.xy(b.west, b.north), [bx, by] = f.xy(b.east, b.south);
    return `<defs><clipPath id="${clip}"><rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}"/></clipPath></defs><rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="#dfeaf3"/>` +
      `<g clip-path="url(#${clip})"><path d="${landPaths(bm, f, fake)}" fill="#f4f1e8" stroke="#8d8a80" stroke-width="0.12"/>` +
      `<rect x="${ax.toFixed(2)}" y="${ay.toFixed(2)}" width="${Math.max(0.8, bx - ax).toFixed(2)}" height="${Math.max(0.8, by - ay).toFixed(2)}" fill="#e34948" fill-opacity="0.25" stroke="#e34948" stroke-width="0.4"/></g>` +
      `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="none" stroke="#1a1b1d" stroke-width="0.3"/>`;
  }
  function figureSVG(it) {
    if (!it.svg) return `<rect x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" fill="#f3f2ee" stroke="#bbb" stroke-width="0.2"/>`;
    const inner = it.svg.replace(/^<svg/, `<svg x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h - (it.caption ? 4 : 0)}" preserveAspectRatio="xMidYMid meet"`).replace(/\swidth="[\d.]+pt"\sheight="[\d.]+pt"/, "");
    return inner + (it.caption ? txt(it.x + it.w / 2, it.y + it.h - 0.8, it.caption, 7, { anchor: "middle" }) : "");
  }
  async function pageSVG(ppm) {
    const [W, H] = pageWH();
    let body = "", failed = 0;
    for (const it of LY.items) {
      if (it.type === "map") { const m = await mapSVG(it, ppm); body += m.svg; failed += Math.max(0, m.failed); if (m.failed < 0) failed = -1e9; }
      else if (it.type === "legend") body += legendSVG(it);
      else if (it.type === "scalebar") body += scaleSVG(it);
      else if (it.type === "north") body += northSVG(it);
      else if (it.type === "title" || it.type === "text") body += textSVG(it);
      else if (it.type === "inset") body += await insetSVG(it);
      else if (it.type === "figure") body += figureSVG(it);
      else if (it.type === "image" && it.src) body += `<image x="${it.x}" y="${it.y}" width="${it.w}" height="${it.h}" href="${it.src}" preserveAspectRatio="xMidYMid meet"/>`;
    }
    return { svg: `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${W}mm" height="${H}mm" viewBox="0 0 ${W} ${H}"><rect width="${W}" height="${H}" fill="#ffffff"/>${body}</svg>`, failed };
  }

  // ------------------------------------------------------------------ editor UI
  function defaults() {
    const st = window.WBGIS.state();
    const b = st.bounds || L.latLngBounds([35.1, 128.6], [35.4, 129.0]);
    const [W, H] = pageWH();
    LY.items = [];
    const add = (o) => { o.id = ++LY.seq; LY.items.push(o); return o; };
    add({ type: "title", x: 12, y: 8, w: W - 24, h: 10, text: LL("유적 분포와 지형", "Site distribution and terrain"), size: 16, bold: true, align: "left" });
    const m = add({ type: "map", x: 14, y: 24, w: W * 0.66, h: H - 52, view: { west: b.getWest(), east: b.getEast(), south: b.getSouth(), north: b.getNorth() }, base: st.base === "none" ? "vector" : (TILE[st.base] ? st.base : "osm"), grid: true, contourLabels: true });
    add({ type: "north", x: m.x + m.w - 13, y: m.y + 3, w: 10, h: 16 });
    add({ type: "legend", x: m.x + m.w + 8, y: 24, w: W - (m.x + m.w + 8) - 12, h: H * 0.48, title: LL("범례", "Legend"), fontSize: 7.5, mapId: m.id });
    add({ type: "inset", x: m.x + m.w + 8, y: 24 + H * 0.48 + 6, w: W - (m.x + m.w + 8) - 12, h: H * 0.26, mapId: m.id, zoomOut: 8 });
    add({ type: "scalebar", x: m.x, y: m.y + m.h + 5, w: 70, h: 9, mapId: m.id, segments: 4 });
    add({ type: "text", x: m.x + 80, y: m.y + m.h + 6, w: W - m.x - 92, h: 8, text: LL("자료: 고고 자연과학 워크벤치 · 좌표계 WGS84 (웹 메르카토르 표시)", "Data: Archaeo-Science Workbench · WGS84 (Web Mercator display)"), size: 6.5, align: "right" });
  }
  function availableFigures() {
    return $$(".fig").map((d) => ({ title: ($("h3", d) || {}).textContent || "figure", svg: ($("svg", d) || {}).outerHTML })).filter((x) => x.svg);
  }
  function ui() {
    const v = $("#layout-view");
    v.innerHTML = `<div class="lyhead">
      <b>${LL("조판 — 지도 도판 편집", "Layout — map figure editor")}</b>
      <label>${LL("용지", "Page")} <select id="ly-size">${Object.keys(PAGES).map((k) => opt(k, k, k === LY.page.size)).join("")}</select></label>
      <select id="ly-orient">${opt("landscape", LL("가로", "landscape"), LY.page.orient === "landscape")}${opt("portrait", LL("세로", "portrait"), LY.page.orient === "portrait")}</select>
      <span class="lysep"></span>
      ${[["map", LL("+ 지도틀", "+ map")], ["legend", LL("+ 범례", "+ legend")], ["scalebar", LL("+ 축척", "+ scale bar")], ["north", LL("+ 방위표", "+ north arrow")], ["title", LL("+ 제목", "+ title")], ["text", LL("+ 글상자", "+ text")], ["inset", LL("+ 위치도", "+ locator")], ["figure", LL("+ 분석 그래프", "+ chart")], ["image", LL("+ 이미지", "+ image")]]
        .map(([k, l]) => `<button type="button" class="btn tiny" data-add="${k}">${l}</button>`).join("")}
      <span class="lysep"></span>
      <button type="button" class="btn tiny primary" data-exp="png">PNG 300 dpi</button><button type="button" class="btn tiny" data-exp="pdf">PDF</button><button type="button" class="btn tiny" data-exp="svg">${LL("SVG (편집용)", "SVG (editable)")}</button>
      <button type="button" class="btn tiny" id="ly-save">${LL("조판 저장", "Save layout")}</button><label class="btn tiny">${LL("조판 열기", "Open layout")}<input type="file" id="ly-load" accept=".json" hidden></label>
      <button type="button" class="btn tiny" id="ly-reset">${LL("기본 배치", "Default layout")}</button>
      <select id="ly-tpl"><option value="">${LL("템플릿…", "Templates…")}</option></select><button type="button" class="btn tiny" id="ly-share">${LL("공유 링크", "Share link")}</button><button type="button" class="btn tiny" id="ly-submit">${LL("템플릿 제출", "Submit template")}</button>
      <button type="button" class="btn tiny" id="ly-close">${LL("← 지도로 돌아가기", "← Back to the map")}</button></div>
      <div class="lybody"><aside class="lyprops" id="ly-props"></aside><div class="lycanvas" id="ly-canvas"><div class="lypage" id="ly-page"><div id="ly-svg"></div><div id="ly-overlay"></div></div></div></div>
      <input type="file" id="ly-img" accept="image/*" hidden>`;
    $("#ly-size").addEventListener("change", (e) => { LY.page.size = e.target.value; refresh(); });
    $("#ly-orient").addEventListener("change", (e) => { LY.page.orient = e.target.value; refresh(); });
    $$("[data-add]", v).forEach((b) => b.addEventListener("click", () => addItem(b.dataset.add)));
    $$("[data-exp]", v).forEach((b) => b.addEventListener("click", () => exportAs(b.dataset.exp, b)));
    $("#ly-close").addEventListener("click", close);
    $("#ly-reset").addEventListener("click", () => { defaults(); LY.sel = null; refresh(); });
    $("#ly-save").addEventListener("click", () => window.WB.download("layout.json", JSON.stringify({ page: LY.page, items: LY.items }), "application/json"));
    $("#ly-load").addEventListener("change", async (e) => { const f = e.target.files[0]; if (!f) return; try { const d = JSON.parse(await f.text()); LY.page = d.page; LY.items = d.items; LY.seq = Math.max(0, ...LY.items.map((x) => x.id)); refresh(); } catch (err) { toast(err.message); } });
    fetch("layouts/index.json").then((r) => r.json()).then((d) => {
      LY.gallery = d;
      $("#ly-tpl").innerHTML += d.templates.map((t) => opt(t.id, t.title[LANG.cur] || t.title.ko)).join("");
    }).catch(() => {});
    $("#ly-tpl").addEventListener("change", (e) => { const t = LY.gallery && LY.gallery.templates.find((x) => x.id === e.target.value); if (t) applyTemplate(t); e.target.value = ""; });
    $("#ly-share").addEventListener("click", () => {
      const url = `${location.origin}${location.pathname}#layout=${b64(JSON.stringify(template()))}`;
      (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(() => toast(LL("공유 링크를 복사했습니다. 받는 사람의 지도 범위·자료로 같은 배치가 열립니다.", "Share link copied. It opens the same arrangement with the recipient's map extent and data.")), () => prompt(LL("공유 링크", "Share link"), url));
    });
    $("#ly-submit").addEventListener("click", () => {
      const g = (LY.gallery && LY.gallery.how_to_submit) || "https://github.com/rlawlsdn2456/dietmix/issues/new?template=layout.yml";
      window.open(`${g}&layout=${encodeURIComponent(JSON.stringify(template(), null, 1))}`, "_blank", "noopener");
    });
    $("#ly-img").addEventListener("change", (e) => { const f = e.target.files[0]; if (!f) return; const r = new FileReader(); r.onload = () => { const it = addItem("image", true); it.src = r.result; refresh(); }; r.readAsDataURL(f); });
    window.addEventListener("resize", () => { if (!v.hidden) refresh(true); });
  }
  // ------------------------------------------------------------------ templates: gallery, share link, submission
  // A template is the arrangement only: no map extent, figure SVG or image data. Incoming templates (links, gallery) are untrusted.
  const TYPES = ["map", "legend", "scalebar", "north", "title", "text", "inset", "figure", "image"];
  function template() {
    return { page: { size: LY.page.size, orient: LY.page.orient }, items: LY.items.map((x) => { const o = Object.assign({}, x); delete o.view; delete o.svg; delete o.src; return o; }) };
  }
  function sanitize(t) {
    if (!t || !Array.isArray(t.items)) throw new Error(LL("템플릿 형식이 아닙니다.", "Not a layout template."));
    const page = { size: PAGES[t.page && t.page.size] ? t.page.size : "A4", orient: t.page && t.page.orient === "portrait" ? "portrait" : "landscape" };
    const items = t.items.filter((x) => x && TYPES.includes(x.type)).slice(0, 60).map((x) => {
      const o = {};
      // strings only where the renderer escapes them or compares them; everything else must be a number or a flag
      for (const [k, v] of Object.entries(x)) {
        if (typeof v === "string" && ["type", "text", "title", "caption"].includes(k)) o[k] = v.slice(0, 500);
        else if ((typeof v === "number" && Number.isFinite(v)) || typeof v === "boolean") o[k] = v;
      }
      if (["osm", "topo", "sat", "vector", "none"].includes(x.base)) o.base = x.base;
      if (["left", "center", "right"].includes(x.align)) o.align = x.align;
      ["id", "x", "y", "w", "h"].forEach((k) => { o[k] = Number.isFinite(+o[k]) ? +o[k] : 10; });
      return o;
    });
    return { page, items };
  }
  function applyTemplate(t) {
    t = sanitize(t);
    const st = window.WBGIS.state(), b = st.bounds || L.latLngBounds([35.1, 128.6], [35.4, 129.0]), figs = availableFigures();
    LY.page = t.page;
    LY.items = t.items.map((x) => {
      if (x.type === "map") x.view = { west: b.getWest(), east: b.getEast(), south: b.getSouth(), north: b.getNorth() };
      if (x.type === "figure") { const f = figs[x.figIndex || 0]; x.svg = f ? f.svg : ""; x.caption = x.caption || (f ? f.title : ""); }
      if (x.type === "image") x.src = "";
      return x;
    });
    LY.seq = Math.max(0, ...LY.items.map((x) => x.id)); LY.sel = null;
    $("#ly-size").value = LY.page.size; $("#ly-orient").value = LY.page.orient;
    refresh();
  }
  const b64 = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const unb64 = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)));
  function addItem(type, silent) {
    const [W, H] = pageWH();
    const m = LY.items.find((x) => x.type === "map");
    const base = { id: ++LY.seq, type, x: W / 2 - 30, y: H / 2 - 20, w: 60, h: 40 };
    const st = window.WBGIS.state(), b = st.bounds;
    if (type === "map") Object.assign(base, { w: 120, h: 90, view: b ? { west: b.getWest(), east: b.getEast(), south: b.getSouth(), north: b.getNorth() } : { west: 128.6, east: 129, south: 35.1, north: 35.4 }, base: "osm", grid: true });
    if (type === "legend") Object.assign(base, { w: 55, h: 60, title: LL("범례", "Legend"), fontSize: 7.5, mapId: m && m.id });
    if (type === "scalebar") Object.assign(base, { w: 70, h: 9, mapId: m && m.id, segments: 4 });
    if (type === "north") Object.assign(base, { w: 10, h: 16 });
    if (type === "title") Object.assign(base, { w: 150, h: 10, text: LL("제목", "Title"), size: 16, bold: true });
    if (type === "text") Object.assign(base, { w: 80, h: 12, text: LL("글상자", "Text"), size: 8 });
    if (type === "inset") Object.assign(base, { w: 50, h: 45, mapId: m && m.id, zoomOut: 8 });
    if (type === "figure") { const figs = availableFigures(); Object.assign(base, { w: 90, h: 65, svg: figs[0] ? figs[0].svg : "", caption: figs[0] ? figs[0].title : "", figIndex: 0 }); if (!figs.length) toast(LL("먼저 다른 탭에서 분석을 실행하면 그 그래프를 넣을 수 있습니다.", "Run an analysis first; its charts can then be inserted.")); }
    if (type === "image" && !silent) { LY.seq--; $("#ly-img").click(); return null; }
    LY.items.push(base); LY.sel = base.id;
    if (!silent) refresh();
    return base;
  }
  function props() {
    const it = LY.items.find((x) => x.id === LY.sel), box = $("#ly-props");
    if (!it) { box.innerHTML = `<p class="small muted">${LL("페이지의 요소를 누르면 여기에서 고칠 수 있습니다. 끌어서 옮기고, 오른쪽 아래 모서리를 끌어 크기를 바꿉니다. 화살표 키로 1 mm씩 옮깁니다.", "Click an item on the page to edit it here. Drag to move, drag the lower-right corner to resize, arrow keys move by 1 mm.")}</p>`; return; }
    const n = (k, l, step = 1) => `<label>${l}<input type="number" step="${step}" data-k="${k}" value="${+(+it[k]).toFixed(2)}"></label>`;
    let h = `<h3>${esc({ map: LL("지도틀", "Map"), legend: LL("범례", "Legend"), scalebar: LL("축척", "Scale bar"), north: LL("방위표", "North arrow"), title: LL("제목", "Title"), text: LL("글상자", "Text"), inset: LL("위치도", "Locator map"), figure: LL("분석 그래프", "Chart"), image: LL("이미지", "Image") }[it.type])}</h3>
      <div class="row4">${n("x", "x (mm)")}${n("y", "y (mm)")}${n("w", LL("폭", "width"))}${n("h", LL("높이", "height"))}</div>`;
    if (it.type === "map") {
      const f = frame(it);
      h += `<label>${LL("배경지도", "Base map")}<select data-k="base">${opt("osm", "OpenStreetMap", it.base === "osm")}${opt("topo", "OpenTopoMap", it.base === "topo")}${opt("sat", LL("위성(Esri)", "Satellite (Esri)"), it.base === "sat")}${opt("vector", LL("단순 육지·바다 (벡터)", "simple land/sea (vector)"), it.base === "vector")}${opt("none", LL("없음 (흰 바탕)", "none (white)"), it.base === "none")}</select></label>
        <label>${LL("축척 1:", "Scale 1:")}<input type="number" data-scale value="${Math.round(f.scale)}" step="1000"></label>
        <div class="btnrow"><button type="button" class="btn tiny" data-z="0.8">${LL("확대", "zoom in")}</button><button type="button" class="btn tiny" data-z="1.25">${LL("축소", "zoom out")}</button>
        <button type="button" class="btn tiny" data-p="-0.15,0">◀</button><button type="button" class="btn tiny" data-p="0.15,0">▶</button><button type="button" class="btn tiny" data-p="0,0.15">▲</button><button type="button" class="btn tiny" data-p="0,-0.15">▼</button></div>
        <button type="button" class="btn tiny" data-fromgis>${LL("GIS 지도의 현재 범위 가져오기", "Use the GIS map's current view")}</button>
        <label class="inline"><input type="checkbox" data-k="grid" ${it.grid ? "checked" : ""}>${LL("경위도 격자", "graticule")}</label>
        <label>${LL("격자 간격 (°, 비우면 자동)", "Grid step (°, auto if empty)")}<input type="number" step="0.01" data-k="gridStep" value="${it.gridStep || ""}"></label>
        <label class="inline"><input type="checkbox" data-k="contourLabels" ${it.contourLabels ? "checked" : ""}>${LL("등고선 숫자", "contour labels")}</label>
        <label class="inline"><input type="checkbox" data-k="attr" ${it.attr !== false ? "checked" : ""}>${LL("출처 표기", "attribution")}</label>
        <p class="small muted">${LL("지도에 그려지는 레이어·기호는 GIS 탭의 레이어 패널(켜기·순서·투명도·기호)을 따릅니다.", "Layers and symbols follow the GIS tab's layer panel (visibility, order, opacity, style).")}</p>`;
    }
    if (it.type === "legend") h += `<label>${LL("제목", "Title")}<input data-k="title" value="${esc(it.title || "")}"></label>${n("fontSize", LL("글자 크기 (pt)", "font size (pt)"), 0.5)}<label class="inline"><input type="checkbox" data-k="frame" ${it.frame !== false ? "checked" : ""}>${LL("테두리", "frame")}</label>`;
    if (it.type === "scalebar") h += `${n("segments", LL("눈금 수", "segments"))}<label class="inline"><input type="checkbox" data-k="showRatio" ${it.showRatio !== false ? "checked" : ""}>${LL("1:N 표시", "show 1:N")}</label>`;
    if (it.type === "title" || it.type === "text") h += `<label>${LL("글", "Text")}<textarea data-k="text" rows="3">${esc(it.text || "")}</textarea></label>${n("size", LL("글자 크기 (pt)", "font size (pt)"), 0.5)}
      <label>${LL("정렬", "Align")}<select data-k="align">${opt("left", LL("왼쪽", "left"), it.align === "left" || !it.align)}${opt("center", LL("가운데", "centre"), it.align === "center")}${opt("right", LL("오른쪽", "right"), it.align === "right")}</select></label>
      <label class="inline"><input type="checkbox" data-k="bold" ${it.bold ? "checked" : ""}>${LL("굵게", "bold")}</label><label class="inline"><input type="checkbox" data-k="frame" ${it.frame ? "checked" : ""}>${LL("테두리", "frame")}</label>`;
    if (it.type === "inset") h += n("zoomOut", LL("넓게 보기 배율", "zoom-out factor"), 1);
    if (it.type === "figure") { const figs = availableFigures(); h += `<label>${LL("그래프", "Chart")}<select data-fig>${figs.map((f, i) => opt(i, f.title, i === it.figIndex)).join("") || opt("", LL("분석 결과가 없습니다", "no results yet"))}</select></label><label>${LL("설명", "Caption")}<input data-k="caption" value="${esc(it.caption || "")}"></label>`; }
    h += `<div class="btnrow"><button type="button" class="btn tiny" data-front>${LL("맨 앞으로", "bring to front")}</button><button type="button" class="btn tiny" data-del>${LL("지우기", "delete")}</button></div>`;
    box.innerHTML = h;
    box.oninput = box.onchange = (e) => {
      const k = e.target.dataset.k;
      if (k) { it[k] = e.target.type === "checkbox" ? e.target.checked : e.target.type === "number" ? (e.target.value === "" ? null : +e.target.value) : e.target.value; if (e.type === "change" || e.target.tagName === "TEXTAREA") refresh(true); }
      if (e.target.dataset.scale !== undefined && e.type === "change") { setScale(it, +e.target.value); refresh(); }
      if (e.target.dataset.fig !== undefined) { const f = availableFigures()[+e.target.value]; if (f) { it.svg = f.svg; it.caption = f.title; it.figIndex = +e.target.value; refresh(); } }
    };
    box.onclick = (e) => {
      const b = e.target;
      if (b.dataset.z) { zoom(it, +b.dataset.z); refresh(); }
      if (b.dataset.p) { const [dx, dy] = b.dataset.p.split(",").map(Number); pan(it, dx, dy); refresh(); }
      if (b.dataset.fromgis !== undefined) { const bb = window.WBGIS.state().bounds; if (bb) it.view = { west: bb.getWest(), east: bb.getEast(), south: bb.getSouth(), north: bb.getNorth() }; refresh(); }
      if (b.dataset.del !== undefined) { LY.items = LY.items.filter((x) => x !== it); LY.sel = null; refresh(); }
      if (b.dataset.front !== undefined) { LY.items = LY.items.filter((x) => x !== it).concat([it]); refresh(); }
    };
  }
  let rendering = 0;
  async function refresh(keepProps) {
    const [W, H] = pageWH();
    const cv = $("#ly-canvas"), page = $("#ly-page");
    const avail = Math.max(300, cv.clientWidth - 30), availH = Math.max(300, window.innerHeight - 200);
    LY.scale = Math.min(avail / W, availH / H, 4.5);
    page.style.width = W * LY.scale + "px"; page.style.height = H * LY.scale + "px";
    const ticket = ++rendering;
    const { svg, failed } = await pageSVG(Math.min(6, LY.scale * (window.devicePixelRatio || 1)));
    if (ticket !== rendering) return;
    $("#ly-svg").innerHTML = svg.replace(/width="[\d.]+mm" height="[\d.]+mm"/, `width="${W * LY.scale}" height="${H * LY.scale}"`);
    $("#ly-overlay").innerHTML = LY.items.map((it) => `<div class="lyitem${it.id === LY.sel ? " sel" : ""}" data-id="${it.id}" style="left:${it.x * LY.scale}px;top:${it.y * LY.scale}px;width:${it.w * LY.scale}px;height:${it.h * LY.scale}px"><span class="lyh"></span></div>`).join("");
    if (failed < 0) toast(LL("배경지도 타일이 외부 그림 사용(CORS)을 막아 내보내기에서 빠질 수 있습니다. 배경을 OSM 또는 벡터로 바꾸세요.", "Base map tiles block canvas use (CORS); switch the base map to OSM or vector."));
    if (!keepProps) props();
    try { localStorage.setItem("wb.layout", JSON.stringify({ page: LY.page, items: LY.items.map((x) => (x.type === "image" ? Object.assign({}, x, { src: "" }) : x)) })); } catch (e) { /* storage full or unavailable */ }
  }
  function wireDrag() {
    const ov = $("#ly-overlay");
    let drag = null;
    ov.addEventListener("pointerdown", (e) => {
      const d = e.target.closest(".lyitem"); if (!d) { LY.sel = null; refresh(); return; }
      const it = LY.items.find((x) => x.id === +d.dataset.id); LY.sel = it.id;
      drag = { it, mode: e.target.classList.contains("lyh") ? "size" : "move", sx: e.clientX, sy: e.clientY, x: it.x, y: it.y, w: it.w, h: it.h, el: d };
      $$(".lyitem", ov).forEach((x) => x.classList.toggle("sel", x === d));
      d.setPointerCapture(e.pointerId); props(); e.preventDefault();
    });
    ov.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = (e.clientX - drag.sx) / LY.scale, dy = (e.clientY - drag.sy) / LY.scale, it = drag.it;
      if (drag.mode === "move") { it.x = Math.round((drag.x + dx) * 2) / 2; it.y = Math.round((drag.y + dy) * 2) / 2; }
      else { it.w = Math.max(5, Math.round((drag.w + dx) * 2) / 2); it.h = Math.max(4, Math.round((drag.h + dy) * 2) / 2); }
      Object.assign(drag.el.style, { left: it.x * LY.scale + "px", top: it.y * LY.scale + "px", width: it.w * LY.scale + "px", height: it.h * LY.scale + "px" });
    });
    ov.addEventListener("pointerup", () => { if (drag) { drag = null; refresh(); } });
    document.addEventListener("keydown", (e) => {
      if ($("#layout-view").hidden || !LY.sel || /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
      const it = LY.items.find((x) => x.id === LY.sel); if (!it) return;
      const k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (k) { it.x += k[0]; it.y += k[1]; e.preventDefault(); refresh(); }
      if (e.key === "Delete") { LY.items = LY.items.filter((x) => x !== it); LY.sel = null; refresh(); }
    });
  }

  // ------------------------------------------------------------------ export
  let pdfLib = null;
  const loadPDF = () => (window.jspdf ? Promise.resolve(window.jspdf) : pdfLib || (pdfLib = new Promise((res, rej) => { const s = document.createElement("script"); s.src = "https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"; s.onload = () => res(window.jspdf); s.onerror = () => { pdfLib = null; rej(new Error("jsPDF could not be loaded")); }; document.head.appendChild(s); })));
  async function pngDataURL(dpi) {
    const [W, H] = pageWH(), ppm = dpi / 25.4;
    const { svg } = await pageSVG(ppm);
    const img = await new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => rej(new Error("SVG render failed")); im.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg); });
    const cv = document.createElement("canvas"); cv.width = Math.round(W * ppm); cv.height = Math.round(H * ppm);
    const ctx = cv.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, cv.width, cv.height); ctx.drawImage(img, 0, 0, cv.width, cv.height);
    return cv.toDataURL("image/png");
  }
  async function exportAs(kind, btn) {
    const label = btn.textContent; btn.disabled = true; btn.textContent = LL("만드는 중…", "Preparing…");
    try {
      const [W, H] = pageWH();
      if (kind === "svg") { const { svg } = await pageSVG(300 / 25.4); window.WB.download("map_layout.svg", svg, "image/svg+xml"); }
      if (kind === "png") { const url = await pngDataURL(300); const a = document.createElement("a"); a.href = url; a.download = "map_layout_300dpi.png"; document.body.appendChild(a); a.click(); a.remove(); }
      if (kind === "pdf") {
        const [url, lib] = await Promise.all([pngDataURL(300), loadPDF()]);
        const doc = new lib.jsPDF({ orientation: W > H ? "landscape" : "portrait", unit: "mm", format: [W, H] });
        doc.addImage(url, "PNG", 0, 0, W, H); doc.save("map_layout.pdf");
      }
    } catch (e) { toast(e.message); } finally { btn.disabled = false; btn.textContent = label; }
  }

  // ------------------------------------------------------------------ open / close
  function open() {
    window.WBGIS.initMap();
    const v = $("#layout-view");
    if (!v.dataset.ready) {
      ui(); wireDrag(); v.dataset.ready = "1";
      try { const s = JSON.parse(localStorage.getItem("wb.layout") || "null"); if (s && s.items && s.items.length) { LY.page = s.page; LY.items = s.items; LY.seq = Math.max(0, ...s.items.map((x) => x.id)); } } catch (e) { /* ignore */ }
      if (!LY.items.length) defaults();
    }
    $("#gis-main").hidden = true; v.hidden = false;
    refresh();
  }
  function close() { $("#layout-view").hidden = true; $("#gis-main").hidden = false; setTimeout(() => window.WBGIS.G.map && window.WBGIS.G.map.invalidateSize(), 50); }
  window.WB && window.WB.onLang && document.addEventListener("DOMContentLoaded", () => window.WB.onLang.push(() => { const v = $("#layout-view"); if (v && v.dataset.ready) { v.dataset.ready = ""; if (!v.hidden) open(); } }));
  // a shared link (#layout=…) opens the GIS tab's layout view with that arrangement
  document.addEventListener("DOMContentLoaded", () => {
    if (!location.hash.startsWith("#layout=")) return;
    let t; try { t = sanitize(JSON.parse(unb64(location.hash.slice(8)))); } catch (e) { toast(e.message); return; }
    location.hash = "gis";
    setTimeout(() => { try { open(); applyTemplate(t); toast(LL("공유받은 조판 템플릿을 열었습니다.", "Opened the shared layout template.")); } catch (e) { toast(e.message); } }, 600);
  });
  window.WBLayout = { open, close, pageSVG, LY, frame, applyTemplate, template, sanitize };
})();
