/* Code tab: a Python editor (the page's Pyodide worker, with the workbench tables and rasters in scope) and an R editor
 * (webR, R compiled to WebAssembly, loaded on first use). Templates follow the cookbook recipes R1–R9.
 * Everything runs in this browser; nothing is uploaded. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const LL = (ko, en) => (LANG.cur === "en" ? en : ko);
  const W = () => window.WB;
  const GB = () => window.WBGIS;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const opt = (v, l, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(l ?? v)}</option>`;
  const CM = "https://cdnjs.cloudflare.com/ajax/libs/codemirror/5.65.16/";
  const WEBR = "https://cdn.jsdelivr.net/npm/webr@0.6.1/dist/";
  const S = { lang: "python", ed: null, webr: null, shelter: null, drafts: {} };

  // ------------------------------------------------------------------ templates (cookbook R1–R9)
  const TPL = {
    python: [
      ["py0", "자료 둘러보기", "Look at the data", `# T: 표 (T["gis"] 이 탭들의 지점 표, T["iso"] 아이소스케이프 탭 표, T["stats"] 통계 탭 표, T["T03"] … 가져온 양식)
# RASTERS: 불러온 래스터 {키: {"name", "z", "south", "west", "north", "east", ...}}
# 도우미: show(df, 제목) 표 출력 · grid(키) → (값, 위도, 경도) · add_raster(z, like=키, name=...) 지도에 올리기
#        pts(df) 표 → 지점 · recipe("lisa", ...) 워크벤치 레시피 실행 · sample(RASTERS[키], 위도, 경도)
for name, df in T.items():
    print(name, df.shape, list(df.columns)[:8])
for k, r in RASTERS.items():
    print(k, r["name"], r["z"].shape, r["kind"])
`],
      ["py1", "R1 Moran's I · LISA (레시피)", "R1 Moran's I, LISA (recipe)", `# 기준시료(아이소스케이프 탭 표)의 Sr을 지질 공변량 회귀 잔차로 검정합니다. 열 이름은 자료에 맞게 고치세요.
df = T["iso"]
res = recipe("lisa", points=pts(df), field="Sr8786", k=6, perms=999, alpha=0.05,
             cov_keys=[k for k, r in RASTERS.items() if r["kind"] == "categorical"])
print(res["summary"]["findings"])
`],
      ["py2", "R2 아이소스케이프 방법 비교 (블록 CV)", "R2 Compare isoscape methods (block CV)", `# 같은 공간 블록으로 IDW·정규크리깅·회귀크리깅(·랜덤포레스트)을 비교합니다.
df = T["iso"]
covs = [k for k, r in RASTERS.items() if r["kind"] in ("categorical", "dem")]
res = recipe("isoscape_cov", points=pts(df), field="Sr8786", method="rk", cov_keys=covs, block_km=15, discriminate=0.001)
for row in res["tables"]["iso_cv"]["rows"]:
    print(row)
`],
      ["py8", "R8 코사인 적합 (scipy, 직접)", "R8 Cosine fit (scipy, by hand)", `# T03 법랑질 순차: δ = M + A·cos(2π(x − x0)/X)
from scipy.optimize import curve_fit
t3 = T["T03"].copy()
t3["x"] = pd.to_numeric(t3["dist_ERJ_mm"], errors="coerce")
t3["v"] = 1.03092 * pd.to_numeric(t3["d18O_VPDB"], errors="coerce") + 30.92   # VSMOW, Brand et al. 2014
f = lambda x, M, A, x0, X: M + A * np.cos(2 * np.pi * (x - x0) / X)
rows = []
for sid, g in t3.dropna(subset=["x", "v"]).groupby("specimen_id"):
    best = None
    for X0 in np.arange(20, 61, 5):
        try:
            p, _ = curve_fit(f, g.x, g.v, p0=[g.v.mean(), np.ptp(g.v) / 2, g.x.mean(), X0], maxfev=5000)
        except RuntimeError:
            continue
        sse = float(((g.v - f(g.x, *p)) ** 2).sum())
        if best is None or sse < best[0]:
            best = (sse, p)
    if best:
        M, A, x0, X = best[1]
        rows.append([sid, len(g), M, abs(A), abs(X), x0 % abs(X)])
        plt.figure(figsize=(4, 2.6)); plt.plot(g.x, g.v, "o"); xs = np.linspace(g.x.min(), g.x.max(), 200); plt.plot(xs, f(xs, *best[1])); plt.title(sid)
show(pd.DataFrame(rows, columns=["specimen_id", "n", "M", "A", "X_mm", "x0_mm"]), "R8 cosine fits")
`],
      ["py9", "래스터 계산 · 지도에 올리기", "Raster maths, add to the map", `# 첫 래스터를 표준화해 지도에 올립니다.
key = next(iter(RASTERS))
z, lat, lon = grid(key)
zs = (z - np.nanmean(z)) / np.nanstd(z)
add_raster(zs, like=key, name=RASTERS[key]["name"] + " (z)", cmap="RdBu_r")
print("평균", np.nanmean(z), "SD", np.nanstd(z))
`],
    ],
    r: [
      ["r0", "자료 둘러보기", "Look at the data", `# /data/gis.csv 지점 표 · /data/iso.csv 아이소스케이프 탭 표 · /data/forms/T03.csv … 가져온 양식
# /data/rasters/*.tif 불러온 래스터(WGS84) · /out 에 쓴 .tif는 지도로, 나머지는 내려받기로 돌아옵니다.
print(list.files("/data", recursive = TRUE))
if (file.exists("/data/iso.csv")) { iso <- read.csv("/data/iso.csv", check.names = FALSE); str(iso) }
`],
      ["r1", "R1 Moran's I · LISA (기본 R)", "R1 Moran's I, LISA (base R)", `# Cookbook R1: 공변량 회귀 잔차, k = 6 최근접 이웃, 순열 999, FDR. 기본 R만 씁니다.
# (spdep이 설치되면: nb <- knn2nb(knearneigh(xy, k = 6)); lw <- nb2listw(nb); moran.mc(...); localmoran_perm(...))
d <- read.csv("/data/iso.csv", check.names = FALSE)
v <- as.numeric(d[["Sr8786"]]); la <- as.numeric(d[["위도"]]); lo <- as.numeric(d[["경도"]])
ok <- is.finite(v) & is.finite(la) & is.finite(lo); v <- v[ok]; la <- la[ok]; lo <- lo[ok]
xy <- cbind(lo * cos(mean(la) * pi / 180) * 111.32, la * 110.57)           # km
k <- 6; D <- as.matrix(dist(xy))
Wm <- t(apply(D, 1, function(r) { w <- numeric(length(r)); w[order(r)[2:(k + 1)]] <- 1 / k; w }))
z <- v - mean(v)                                                         # 공변량이 있으면 resid(lm(v ~ 지질))
moranI <- function(z) sum(Wm * outer(z, z)) / sum(z^2)
set.seed(1); obs <- moranI(z); sim <- replicate(999, moranI(sample(z)))
cat("Moran's I =", round(obs, 3), " p =", (sum(sim >= obs) + 1) / 1000, "\\n")
m2 <- mean(z^2); lag <- as.vector(Wm %*% z); Ii <- z * lag / m2         # 국지 Moran (Anselin 1995)
p_loc <- sapply(seq_along(z), function(i) {                              # 조건부 순열
  s <- replicate(999, z[i] * mean(sample(z[-i], k)) / m2)
  (min(sum(s >= Ii[i]), sum(s <= Ii[i])) + 1) / 1000 })
q <- p.adjust(p_loc, "fdr")
cl <- ifelse(q >= 0.05, "NS", ifelse(z > 0, ifelse(lag > 0, "HH", "HL"), ifelse(lag > 0, "LH", "LL")))
print(table(cl))
plot(xy, col = c(HH = "red", LL = "blue", HL = "pink", LH = "skyblue", NS = "grey")[cl], pch = 19, asp = 1, main = "LISA (FDR)")
dir.create("/out", showWarnings = FALSE)
write.csv(data.frame(d[ok, ], LISA = cl, q_fdr = q), "/out/R1_lisa.csv", row.names = FALSE)
`],
      ["r8", "R8 코사인 적합 nls (T12)", "R8 Cosine fit with nls (T12)", `# Cookbook R8: nls()로 d18O ~ M + A*cos(2*pi*(x - x0)/X). 결과는 T12 양식 열로 /out에 씁니다.
t3 <- read.csv("/data/forms/T03.csv", check.names = FALSE)
t3$x <- as.numeric(t3$dist_ERJ_mm)
t3$d18O <- 1.03092 * as.numeric(t3$d18O_VPDB) + 30.92                    # VSMOW (Brand et al. 2014)
fit1 <- function(d) {
  best <- NULL
  for (X in seq(20, 60, by = 5)) for (x0 in seq(0, X, length.out = 6)) {
    f <- try(nls(d18O ~ M + A * cos(2 * pi * (x - x0) / X), data = d,
                 start = list(M = mean(d$d18O), A = diff(range(d$d18O)) / 2, x0 = x0, X = X)), silent = TRUE)
    if (!inherits(f, "try-error") && abs(coef(f)["X"]) >= 15 && (is.null(best) || deviance(f) < deviance(best))) best <- f   # no sub-annual periods
  }
  best
}
out <- do.call(rbind, lapply(split(t3, t3$specimen_id), function(d) {
  d <- d[is.finite(d$x) & is.finite(d$d18O), ]; if (nrow(d) < 5) return(NULL)
  f <- fit1(d); if (is.null(f)) return(NULL); cf <- coef(f)
  data.frame(specimen_id = d$specimen_id[1], isotope = "d18O", n_points = nrow(d), M_mean = cf["M"], A_amp = abs(cf["A"]),
             X_period_mm = abs(cf["X"]), x0_mm = cf["x0"] %% abs(cf["X"]), R2 = 1 - deviance(f) / sum((d$d18O - mean(d$d18O))^2),
             RMSE = sqrt(deviance(f) / nrow(d)), fit_ok = ifelse(nrow(d) >= 8 && diff(range(d$x)) >= 0.9 * abs(cf["X"]), "Y", "N"))
}))
print(out, row.names = FALSE)
dir.create("/out", showWarnings = FALSE); write.csv(out, "/out/T12_cosfit.csv", row.names = FALSE)
`],
      ["r2", "R2 회귀크리깅 (terra·gstat·sf 설치 필요)", "R2 Regression kriging (needs terra, gstat, sf)", `# Cookbook R2. 패키지를 처음 한 번 설치합니다(브라우저 안, 수십 MB, 실패할 수 있음).
webr::install(c("sf", "terra", "gstat"))
library(sf); library(terra); library(gstat)
d <- read.csv("/data/iso.csv", check.names = FALSE)
pts <- st_transform(st_as_sf(d[is.finite(d$Sr8786), ], coords = c("경도", "위도"), crs = 4326), 5179)   # EPSG:5179
cov <- project(rast(list.files("/data/rasters", full.names = TRUE)[1]), "EPSG:5179")
names(cov) <- "cov1"
pts <- cbind(pts, extract(cov, vect(pts), ID = FALSE))
fit <- lm(Sr8786 ~ cov1, data = pts); pts$res <- resid(fit)
v <- variogram(res ~ 1, pts); vm <- fit.variogram(v, vgm("Exp")); plot(v, vm)
grid <- as.data.frame(cov, xy = TRUE, na.rm = TRUE)
kr <- krige(res ~ 1, pts, st_as_sf(grid, coords = c("x", "y"), crs = 5179), model = vm)
grid$mean <- predict(fit, grid) + kr$var1.pred
grid$sd <- sqrt(predict(fit, grid, se.fit = TRUE)$se.fit^2 + kr$var1.var)
dir.create("/out", showWarnings = FALSE)
writeRaster(rast(grid[, c("x", "y", "mean")], crs = "EPSG:5179"), "/out/iso_Sr_mean.tif", overwrite = TRUE)
writeRaster(rast(grid[, c("x", "y", "sd")], crs = "EPSG:5179"), "/out/iso_Sr_sd.tif", overwrite = TRUE)
`],
    ],
  };

  // ------------------------------------------------------------------ editor
  const loadCss = (href) => new Promise((res) => { const l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; l.onload = l.onerror = res; document.head.appendChild(l); });
  const loadJs = (src) => new Promise((res, rej) => { const s = document.createElement("script"); s.src = src; s.onload = res; s.onerror = () => rej(new Error(src)); document.head.appendChild(s); });
  async function editor() {
    if (S.ed) return S.ed;
    const ta = $("#code-src");
    try {
      await loadCss(CM + "codemirror.min.css");
      await loadJs(CM + "codemirror.min.js");
      await Promise.all([loadJs(CM + "mode/python/python.min.js"), loadJs(CM + "mode/r/r.min.js")]);
      const cm = window.CodeMirror.fromTextArea(ta, { lineNumbers: true, indentUnit: 4, mode: "python", viewportMargin: Infinity });
      S.ed = { get: () => cm.getValue(), set: (v) => cm.setValue(v), mode: (m) => cm.setOption("mode", m === "r" ? "r" : "python"), cm };
    } catch (e) {   // plain textarea when the CDN is unreachable
      S.ed = { get: () => ta.value, set: (v) => { ta.value = v; }, mode: () => {} };
    }
    return S.ed;
  }
  function draftKey() { return "wb.code." + S.lang; }
  function saveDraft() { try { if (S.ed) localStorage.setItem(draftKey(), S.ed.get()); } catch (e) { /* storage off */ } }
  async function setLang(l) {
    saveDraft(); S.lang = l;
    document.querySelectorAll("#code-lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.l === l)));
    $("#code-tpl").innerHTML = TPL[l].map(([k, ko, en], i) => opt(k, LL(ko, en), i === 0)).join("");
    $("#code-rpk").hidden = $("#code-rzip").hidden = l !== "r";
    const ed = await editor(); ed.mode(l);
    let d = null; try { d = localStorage.getItem(draftKey()); } catch (e) { /* storage off */ }
    ed.set(d || TPL[l][0][3]);
  }
  function useTemplate() { const t = TPL[S.lang].find((x) => x[0] === $("#code-tpl").value); if (t && S.ed) S.ed.set(t[3]); }

  // ------------------------------------------------------------------ the data handed to the code
  function edTable(ed) { return ed && ed.cols.length ? { cols: ed.cols.slice(), rows: ed.rows.filter((r) => r.some((v) => String(v ?? "").trim() !== "")) } : null; }
  function tables() {
    const out = {};
    if (GB()) { GB().api.init(); const g = edTable(GB().G.ed); if (g) out.gis = g; }
    const iso = edTable(W().iso && W().iso.ed); if (iso) out.iso = iso;
    const st = edTable(W().stats && W().stats.ed); if (st) out.stats = st;
    if (window.WBRecipes) for (let i = 1; i <= 13; i++) {
      const code = "T" + String(i).padStart(2, "0"), rows = window.WBRecipes.formRows(code);
      if (rows.length) { const cols = Object.keys(rows[0]); out[code] = { cols, rows: rows.map((r) => cols.map((c) => r[c])) }; }
    }
    return out;
  }
  const csv = (t) => "\ufeff" + [t.cols].concat(t.rows).map((r) => r.map((v) => { const s = String(v ?? ""); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }).join(",")).join("\n") + "\n";
  const out = (s, append) => { const e = $("#code-out"); e.textContent = append ? e.textContent + s : s; e.hidden = !e.textContent; };

  // ------------------------------------------------------------------ Python
  async function runPython() {
    await W().PY.init();
    const res = await W().PY.run("code", { code: S.ed.get(), tables: tables(), lang: LANG.cur });
    out(res.stdout || (res.ok ? LL("(출력 없음)", "(no output)") : ""));
    const box = $("#code-results"); box.innerHTML = "";
    if (Object.keys(res.tables || {}).length || Object.keys(res.figures || {}).length) {
      const d = document.createElement("div"); box.appendChild(d);
      W().renderResults(d, res, "code", () => ({ title: LL("코드 실행 결과", "Code result"), file: LL("코드 탭 (Python)", "Code tab (Python)"), n: 0, settings: [], extraFiles: [{ name: "script.py", data: S.ed.get() }] }));
    }
    if ((res.layers || []).length) { GB().api.init(); GB().api.initMap(); GB().api.handleLayers(res); W().toast(LL(`지도에 레이어 ${res.layers.length}개를 올렸습니다 (공간·환경 탭).`, `${res.layers.length} layer(s) added to the map (GIS tab).`)); }
  }

  // ------------------------------------------------------------------ R (webR)
  async function webr() {
    if (S.webr) return S.webr;
    out(LL("webR(브라우저용 R) 불러오는 중… 처음에는 1분쯤 걸립니다.", "Loading webR (R for the browser)… about a minute the first time."));
    const { WebR, ChannelType } = await import(WEBR + "webr.js");
    const w = new WebR({ baseUrl: WEBR, channelType: ChannelType.PostMessage });
    await w.init();
    S.webr = w; S.shelter = await new w.Shelter();
    return w;
  }
  const mkdirp = async (w, p) => { try { await w.FS.mkdir(p); } catch (e) { /* exists */ } };
  // [path, bytes] for /data: tables as CSV, forms under /data/forms, rasters as GeoTIFF under /data/rasters
  async function dataFiles() {
    const enc = new TextEncoder(), files = [];
    for (const [n, t] of Object.entries(tables())) files.push([/^T\d\d$/.test(n) ? `/data/forms/${n}.csv` : `/data/${n}.csv`, enc.encode(csv(t))]);
    if ($("#code-rast").checked && GB()) {
      for (const r of Object.values(GB().G.rasters).filter((x) => x.kind !== "hillshade")) {
        const res = await GB().api.gisCall("export", { key: r.key, epsg: 4326, png: false });
        const f = Object.entries(res.files).find(([n]) => n.endsWith(".tif"));
        if (f) files.push([`/data/rasters/${f[0]}`, Uint8Array.from(atob(f[1].b64), (c) => c.charCodeAt(0))]);
      }
    }
    return files;
  }
  async function stageData(w) {
    for (const d of ["/data", "/data/forms", "/data/rasters", "/out"]) await mkdirp(w, d);
    await w.evalRVoid('unlink(list.files("/out", full.names = TRUE))');
    for (const [p, b] of await dataFiles()) await w.FS.writeFile(p, b);
  }
  // the same data and script for desktop R (packages webR lacks: sf, terra, gstat …); paths become relative to the unzipped folder
  async function desktopZip(btn) {
    btn.disabled = true;
    try {
      const JSZip = await window.WBReport.loadJSZip(), z = new JSZip();
      for (const [p, b] of await dataFiles()) z.file(p.slice(1), b);
      z.folder("out");
      const src = (S.lang === "r" && S.ed ? S.ed.get() : "").replace(/(["'])\/(data|out)\//g, "$1$2/");
      z.file("script.R", `# ${LL("압축을 푼 폴더를 작업 폴더로 두고 실행하세요: setwd(\"…\") 또는 RStudio에서 이 파일을 연 뒤 Session > Set Working Directory > To Source File Location", "Run with the unzipped folder as the working directory (RStudio: Session > Set Working Directory > To Source File Location)")}\ndir.create("out", showWarnings = FALSE)\n\n${src}`);
      W().download("workbench_R_project.zip", await z.generateAsync({ type: "blob" }), "application/zip");
    } catch (e) { out(String(e.message || e)); } finally { btn.disabled = false; }
  }
  function csvToStats(name, data) {
    const wb = XLSX.read(new TextDecoder().decode(data), { type: "string" }), aoa = XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { header: 1, defval: "" });
    if (!aoa.length) return;
    if (W().stats.ed.nonEmptyCount() && !confirm(LL(`통계 탭 표를 ${name}(으)로 바꿀까요?`, `Replace the Statistics table with ${name}?`))) return;
    W().stats.ed.setData(aoa[0].map(String), aoa.slice(1));
    W().toast(LL(`${name}을(를) 통계 탭에 넣었습니다.`, `${name} loaded into the Statistics tab.`));
  }
  async function runR() {
    const w = await webr();
    out(LL("자료를 /data에 넣는 중…", "Writing data to /data…"));
    await stageData(w);
    out("");
    const r = await S.shelter.captureR(S.ed.get(), { withAutoprint: true, captureStreams: true, captureConditions: false, captureGraphics: { width: 720, height: 520 } });
    out(r.output.map((l) => (l.type === "stderr" ? "! " : "") + l.data).join("\n") || LL("(출력 없음)", "(no output)"));
    const box = $("#code-results"); box.innerHTML = "";
    for (const img of r.images) {
      const c = document.createElement("canvas"); c.width = img.width; c.height = img.height; c.className = "rplot"; c.getContext("2d").drawImage(img, 0, 0); box.appendChild(c);
      const a = document.createElement("button"); a.type = "button"; a.className = "btn tiny"; a.textContent = LL("그림 PNG 받기", "Download PNG");
      a.onclick = () => c.toBlob((b) => W().download(`R_plot_${box.querySelectorAll("canvas").length}.png`, b, "image/png")); box.appendChild(a);
    }
    await S.shelter.purge();
    // files the script wrote to /out: GeoTIFFs to the map, everything else as downloads
    const files = (await w.evalRString('paste(list.files("/out"), collapse = "\\n")')).split("\n").filter(Boolean);
    const row = document.createElement("div"); row.className = "btnrow"; box.appendChild(row);
    for (const name of files) {
      const data = await w.FS.readFile("/out/" + name);
      const b = document.createElement("button"); b.type = "button"; b.className = "btn tiny"; b.textContent = "⤓ " + name;
      b.onclick = () => W().download(name, new Blob([data]), "application/octet-stream"); row.appendChild(b);
      if (/\.csv$/i.test(name)) { const c = document.createElement("button"); c.type = "button"; c.className = "btn tiny"; c.textContent = LL(`${name} → 통계 탭`, `${name} → Statistics`); c.onclick = () => csvToStats(name, data); row.appendChild(c); }
      if (/\.tiff?$/i.test(name) && GB()) {
        try { GB().api.init(); GB().initMap(); const GT = await GB().api.loadGeoTIFF(); await GB().api.readTiff(await GT.fromArrayBuffer(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength)), name.replace(/\.[^.]+$/, ""), false, { kind: "value", group: "", epsg: "auto" }); }
        catch (e) { W().toast(name + ": " + e.message); }
      }
    }
    if (files.some((n) => /\.tiff?$/i.test(n))) W().toast(LL("/out의 GeoTIFF를 지도에 올렸습니다 (공간·환경 탭).", "GeoTIFFs from /out were added to the map (GIS tab)."));
  }
  async function installR() {
    const pk = $("#code-pk").value.split(/[,\s]+/).filter(Boolean); if (!pk.length) return;
    const w = await webr();
    out(LL(`설치 중: ${pk.join(", ")} (repo.r-wasm.org)…`, `Installing ${pk.join(", ")} (repo.r-wasm.org)…`));
    try { await w.installPackages(pk); out(LL(`설치했습니다: ${pk.join(", ")}`, `Installed: ${pk.join(", ")}`)); }
    catch (e) { out(LL(`설치 실패: ${e.message}\n이 패키지는 webR용으로 빌드되지 않았을 수 있습니다. 데스크톱 R에서는 같은 코드가 돕니다.`, `Install failed: ${e.message}\nThe package may not be built for webR; the same code runs in desktop R.`)); }
  }

  // ------------------------------------------------------------------ panel
  function build() {
    $("#code-panel").innerHTML = `
      <div class="modeseg" id="code-lang" role="group"><button type="button" data-l="python" aria-pressed="true">Python</button><button type="button" data-l="r" aria-pressed="false">R (webR)</button></div>
      <p class="small muted">${LL("코드는 이 브라우저 안에서만 돕니다. 파이썬은 워크벤치와 같은 엔진(Pyodide)이라 표·래스터를 바로 쓰고, R은 webR(WebAssembly용 R)을 처음 쓸 때 내려받습니다.", "Code runs only in this browser. Python shares the workbench engine (Pyodide) and sees its tables and rasters; R is webR (R for WebAssembly), downloaded on first use.")}</p>
      <label>${LL("견본 (Cookbook R1–R9)", "Templates (cookbook R1–R9)")}</label><select id="code-tpl"></select>
      <div class="btnrow"><button type="button" class="btn tiny" id="code-use">${LL("견본 넣기", "Insert template")}</button><button type="button" class="btn tiny" id="code-dl">${LL("스크립트 받기", "Download script")}</button><button type="button" class="btn tiny" id="code-rzip" hidden>${LL("데스크톱 R용 ZIP (자료+스크립트)", "ZIP for desktop R (data + script)")}</button></div>
      <label class="inline"><input type="checkbox" id="code-rast" checked>${LL("R: 래스터를 /data/rasters에 GeoTIFF로 넣기", "R: put rasters in /data/rasters as GeoTIFF")}</label>
      <div id="code-rpk" hidden><label>${LL("R 패키지 설치 (webR 저장소)", "Install R packages (webR repository)")}</label><input id="code-pk" placeholder="spdep, gstat, terra, sf"><button type="button" class="btn tiny" id="code-inst">${LL("설치", "Install")}</button></div>
      <button type="button" class="btn primary run" id="code-run">${LL("실행 (Ctrl+Enter)", "Run (Ctrl+Enter)")}</button>
      <p class="small muted">${LL("자료: 공간·환경 탭 표(gis), 아이소스케이프 탭 표(iso), 통계 탭 표(stats), 가져온 양식(T01–T13), 불러온 래스터. 결과 표·그림은 아래에, 래스터는 지도에 들어갑니다.", "Data: the GIS table (gis), the Isoscape table (iso), the Statistics table (stats), imported forms (T01–T13) and loaded rasters. Tables and figures appear below; rasters go to the map.")}</p>`;
    $("#code-edcard").innerHTML = `<textarea id="code-src" spellcheck="false" rows="22"></textarea>`;
    S.ed = null;
    document.querySelectorAll("#code-lang button").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.l)));
    $("#code-use").addEventListener("click", useTemplate);
    $("#code-dl").addEventListener("click", () => W().download(S.lang === "r" ? "workbench_script.R" : "workbench_script.py", S.ed ? S.ed.get() : "", "text/plain"));
    $("#code-inst").addEventListener("click", installR);
    $("#code-rzip").addEventListener("click", (e) => desktopZip(e.currentTarget));
    $("#code-run").addEventListener("click", run);
    $("#code-edcard").addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run(); } });
    setLang(S.lang);
  }
  async function run() {
    const btn = $("#code-run"); if (btn.disabled) return;
    btn.disabled = true; saveDraft();
    try { await (S.lang === "r" ? runR() : runPython()); } catch (e) { out(String(e.message || e)); }
    btn.disabled = false;
  }
  document.addEventListener("DOMContentLoaded", () => {
    W().onTab.code = () => { if (!$("#code-panel").childElementCount) build(); };
    W().onLang.push(() => { if ($("#code-panel").childElementCount) { saveDraft(); build(); } });
    if (location.hash === "#code") W().onTab.code();
  });
})();
