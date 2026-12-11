/* Result reports and bundles: standalone HTML report, Word (.docx) report, print, and a ZIP of everything.
 * meta = { title, lang, file, n, settings: [[label, value]], recommendations: [{level, title, why}], dataAoa: [[...]],
 *          extraFiles: [{name, data}], prefix }
 */
(function () {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const xml = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "");
  const L = (lang, ko, en) => (lang === "en" ? en : ko);
  function cell(v) {
    if (v === null || v === undefined || v === "") return "–";
    if (typeof v !== "number") return String(v);
    if (Number.isInteger(v)) return String(v);
    const a = Math.abs(v);
    if (a !== 0 && a < 0.001) return v.toExponential(2);
    return a >= 100 ? v.toFixed(1) : v.toFixed(3);
  }
  const stamp = () => { const d = new Date(); const p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };

  // ------------------------------------------------------------------ JSZip (loaded on demand from cdnjs)
  let zipLib = null;
  function loadJSZip() {
    if (window.JSZip) return Promise.resolve(window.JSZip);
    if (zipLib) return zipLib;
    zipLib = new Promise((res, rej) => {
      const s = document.createElement("script");
      s.src = "https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js";
      s.onload = () => res(window.JSZip); s.onerror = () => { zipLib = null; rej(new Error("JSZip could not be loaded")); };
      document.head.appendChild(s);
    });
    return zipLib;
  }

  // ------------------------------------------------------------------ HTML report
  function html(res, meta) {
    const lang = meta.lang;
    const sum = res.summary || { methods: "", findings: [] };
    const figs = Object.values(res.figures || {});
    const tabs = Object.values(res.tables || {});
    const recs = (meta.recommendations || []).filter((r) => r.level !== "info");
    return `<!doctype html><html lang="${lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(meta.title)}</title>
<style>
:root{--ink:#1a1b1d;--ink2:#4f4e4a;--muted:#807e77;--line:#dcdad3;--accent:#1c5cab;--page:#fff;--soft:#f5f4f0}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--ink:#ecebe6;--ink2:#c5c3bc;--muted:#95938c;--line:#36373b;--accent:#8ab8f0;--page:#17181a;--soft:#202125}}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.6 "Noto Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif}
main{max-width:980px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:30px 0 8px;padding-top:12px;border-top:2px solid var(--ink)}h3{font-size:15px;margin:18px 0 6px}
.meta{color:var(--muted);font-size:13px}
table{border-collapse:collapse;font-size:12.5px;margin:6px 0 4px;width:100%}th,td{border-bottom:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top}
th{background:var(--soft)}td.num{text-align:right;font-variant-numeric:tabular-nums}
.tw{overflow-x:auto}.note{color:var(--ink2);font-size:13px}
.fig{margin:14px 0;break-inside:avoid}.fig svg{max-width:100%;height:auto;background:#fff;border-radius:6px}
ul.f li{margin:5px 0}.kv td:first-child{width:28%;color:var(--ink2)}
.foot{margin-top:40px;color:var(--muted);font-size:12px}
@media print{body{background:#fff;color:#000}h2{break-after:avoid}table{font-size:10px}.fig{break-inside:avoid}main{padding:0}}
</style></head><body><main>
<h1>${esc(meta.title)}</h1>
<p class="meta">${esc(L(lang, "작성", "Created"))}: ${stamp()} · ${esc(meta.file || "")} · n = ${esc(meta.n ?? "")}</p>
<h2>${esc(L(lang, "1. 분석 개요", "1. Overview"))}</h2>
<table class="kv">${(meta.settings || []).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}</table>
<h2>${esc(L(lang, "2. 방법", "2. Methods"))}</h2><p>${esc(sum.methods)}</p>
<h2>${esc(L(lang, "3. 주요 결과", "3. Main results"))}</h2><ul class="f">${(sum.findings || []).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
${recs.length ? `<h3>${esc(L(lang, "자료 구성에 따른 권장 분석", "Analyses recommended for these data"))}</h3><ul class="f">${recs.map((r) => `<li><b>${esc(r.title)}</b> — ${esc(r.why)}</li>`).join("")}</ul>` : ""}
${(res.notes || []).length ? `<h3>${esc(L(lang, "참고 사항", "Notes"))}</h3><ul class="f">${res.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
<h2>${esc(L(lang, "4. 그림", "4. Figures"))}</h2>
${figs.map((f, i) => `<div class="fig"><h3>${esc(L(lang, "그림", "Figure"))} ${i + 1}. ${esc(f.title)}</h3>${f.svg}</div>`).join("")}
<h2>${esc(L(lang, "5. 표", "5. Tables"))}</h2>
${tabs.map((t, i) => `<h3>${esc(L(lang, "표", "Table"))} ${i + 1}. ${esc(t.title)}</h3>${t.note ? `<p class="note">${esc(t.note)}</p>` : ""}<div class="tw"><table><thead><tr>${t.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${t.rows.map((r) => `<tr>${r.map((v) => `<td class="${typeof v === "number" ? "num" : ""}">${esc(cell(v))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`).join("")}
${res.citations ? `<h2>${esc(L(lang, "6. 인용 안내와 참고문헌", "6. How to cite, and references"))}</h2><ul class="f">${res.citations.notices.map((n) => `<li>${esc(n)}</li>`).join("")}</ul><ol class="note">${res.citations.refs.map((r) => `<li>${esc(r)}</li>`).join("")}</ol>` : ""}
<p class="foot">${esc(L(lang, "고고 자연과학 워크벤치 (MIT) — https://rlawlsdn2456.github.io/dietmix/workbench/ · 계산: Python(NumPy·SciPy·pandas, Pyodide). 자동 작성된 문장은 초안이므로 연구자가 검토해 쓰십시오.",
      "Archaeo-Science Workbench (MIT) — https://rlawlsdn2456.github.io/dietmix/workbench/ · computed with Python (NumPy, SciPy, pandas; Pyodide). Generated sentences are drafts; review them before use."))}</p>
</main></body></html>`;
  }

  // ------------------------------------------------------------------ DOCX report
  const EMU_CM = 360000;
  function pngSize(u8) {
    const v = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    return { w: v.getUint32(16), h: v.getUint32(20) };
  }
  const P = (text, style, opts) => {
    const o = opts || {};
    const runs = Array.isArray(text) ? text : [{ t: text, b: o.b }];
    return `<w:p>${style ? `<w:pPr><w:pStyle w:val="${style}"/></w:pPr>` : ""}${runs.map((r) => `<w:r>${r.b || r.i || r.sz ? `<w:rPr>${r.b ? "<w:b/>" : ""}${r.i ? "<w:i/>" : ""}${r.sz ? `<w:sz w:val="${r.sz}"/><w:szCs w:val="${r.sz}"/>` : ""}</w:rPr>` : ""}<w:t xml:space="preserve">${xml(r.t)}</w:t></w:r>`).join("")}</w:p>`;
  };
  function tbl(t, maxRows) {
    const rows = t.rows.slice(0, maxRows);
    const sz = t.columns.length > 9 ? 13 : t.columns.length > 6 ? 15 : 17;
    const tc = (v, head) => `<w:tc><w:tcPr><w:tcMar><w:left w:w="50" w:type="dxa"/><w:right w:w="50" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:spacing w:before="0" w:after="0"/>${typeof v === "number" && !head ? '<w:jc w:val="right"/>' : ""}</w:pPr><w:r><w:rPr>${head ? "<w:b/>" : ""}<w:sz w:val="${sz}"/><w:szCs w:val="${sz}"/></w:rPr><w:t xml:space="preserve">${xml(head ? v : cell(v))}</w:t></w:r></w:p></w:tc>`;
    return `<w:tbl><w:tblPr><w:tblStyle w:val="WBTable"/><w:tblW w:w="5000" w:type="pct"/><w:tblLayout w:type="autofit"/></w:tblPr>
<w:tr><w:trPr><w:tblHeader/></w:trPr>${t.columns.map((c) => tc(c, true)).join("")}</w:tr>${rows.map((r) => `<w:tr>${r.map((v) => tc(v, false)).join("")}</w:tr>`).join("")}</w:tbl>`;
  }
  function image(rid, n, u8, maxCm) {
    const { w, h } = pngSize(u8);
    const cx = Math.round(Math.min(maxCm, (w / 200) * 2.54) * EMU_CM), cy = Math.round(cx * h / w);
    return `<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="${cx}" cy="${cy}"/><wp:docPr id="${n}" name="Figure ${n}"/>
<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">
<pic:nvPicPr><pic:cNvPr id="${n}" name="figure${n}.png"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="${rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="${cx}" cy="${cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>`;
  }
  const STYLES = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Malgun Gothic" w:hAnsi="Malgun Gothic" w:eastAsia="맑은 고딕" w:cs="Malgun Gothic"/><w:sz w:val="20"/><w:szCs w:val="20"/><w:lang w:val="ko-KR" w:eastAsia="ko-KR"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="100" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="34"/><w:szCs w:val="34"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="100"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="caption"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/></w:pPr><w:rPr><w:b/><w:sz w:val="19"/><w:szCs w:val="19"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Small"><w:name w:val="Small"/><w:basedOn w:val="Normal"/><w:rPr><w:color w:val="555555"/><w:sz w:val="17"/><w:szCs w:val="17"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="360" w:hanging="240"/></w:pPr></w:style>
<w:style w:type="table" w:styleId="WBTable"><w:name w:val="WB Table"/><w:tblPr><w:tblBorders><w:top w:val="single" w:sz="8" w:color="333333"/><w:bottom w:val="single" w:sz="8" w:color="333333"/><w:insideH w:val="single" w:sz="2" w:color="BBBBBB"/></w:tblBorders><w:tblCellMar><w:top w:w="20" w:type="dxa"/><w:bottom w:w="20" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
</w:styles>`;

  async function docx(res, meta, pngs) {
    const JSZip = await loadJSZip();
    const lang = meta.lang, sum = res.summary || { methods: "", findings: [] };
    const body = [];
    body.push(P(meta.title, "Title"));
    body.push(P(`${L(lang, "작성", "Created")}: ${stamp()} · ${meta.file || ""} · n = ${meta.n ?? ""}`, "Small"));
    body.push(P(L(lang, "1. 분석 개요", "1. Overview"), "Heading1"));
    body.push(tbl({ columns: [L(lang, "항목", "Item"), L(lang, "내용", "Value")], rows: (meta.settings || []).map(([k, v]) => [k, String(v)]) }, 999));
    body.push(P(L(lang, "2. 방법", "2. Methods"), "Heading1"));
    body.push(P(sum.methods));
    body.push(P(L(lang, "3. 주요 결과", "3. Main results"), "Heading1"));
    (sum.findings || []).forEach((f) => body.push(P("• " + f, "ListBullet")));
    const recs = (meta.recommendations || []).filter((r) => r.level !== "info");
    if (recs.length) { body.push(P(L(lang, "자료 구성에 따른 권장 분석", "Analyses recommended for these data"), "Heading2")); recs.forEach((r) => body.push(P([{ t: "• " + r.title, b: true }, { t: " — " + r.why }], "ListBullet"))); }
    if ((res.notes || []).length) { body.push(P(L(lang, "참고 사항", "Notes"), "Heading2")); res.notes.forEach((n) => body.push(P("• " + n, "ListBullet"))); }
    body.push(P(L(lang, "4. 그림", "4. Figures"), "Heading1"));
    const rels = [`<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>`];
    const zip = new JSZip();
    let n = 0;
    Object.entries(res.figures || {}).forEach(([k, f]) => {
      const u8 = pngs[f.key || k]; if (!u8) return;
      n++; const rid = `rIdImg${n}`;
      zip.file(`word/media/figure${n}.png`, u8);
      rels.push(`<Relationship Id="${rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/figure${n}.png"/>`);
      body.push(P(`${L(lang, "그림", "Figure")} ${n}. ${f.title}`, "Caption"));
      body.push(image(rid, n, u8, 16));
    });
    body.push(P(L(lang, "5. 표", "5. Tables"), "Heading1"));
    Object.values(res.tables || {}).forEach((t, i) => {
      body.push(P(`${L(lang, "표", "Table")} ${i + 1}. ${t.title}`, "Caption"));
      if (t.note) body.push(P(t.note, "Small"));
      body.push(tbl(t, 60));
      if (t.rows.length > 60) body.push(P(L(lang, `… 전체 ${t.rows.length}행은 결과 엑셀 파일에 있습니다.`, `… all ${t.rows.length} rows are in the results workbook.`), "Small"));
      body.push(P(""));
    });
    if (res.citations) {
      body.push(P(L(lang, "6. 인용 안내와 참고문헌", "6. How to cite, and references"), "Heading1"));
      res.citations.notices.forEach((n) => body.push(P("• " + n, "ListBullet")));
      res.citations.refs.forEach((r, i) => body.push(P(`${i + 1}. ${r}`, "Small")));
    }
    body.push(P(L(lang, "고고 자연과학 워크벤치(MIT)에서 자동 작성한 초안입니다. 문장과 수치를 검토한 뒤 사용하십시오.", "Draft generated by the Archaeo-Science Workbench (MIT). Review the text and numbers before use."), "Small"));
    const doc = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">
<w:body>${body.join("\n")}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>`;
    zip.file("[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>`);
    zip.file("_rels/.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>`);
    zip.file("word/_rels/document.xml.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${rels.join("")}</Relationships>`);
    zip.file("word/styles.xml", STYLES);
    zip.file("word/document.xml", doc);
    return zip.generateAsync({ type: "blob", mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
  }

  // ------------------------------------------------------------------ results workbook
  function resultsWorkbook(res, meta) {
    const wb = XLSX.utils.book_new(); const used = new Set();
    const add = (name, aoa) => { name = String(name).replace(/[\][:*?/\\]/g, " ").slice(0, 28); let n = name, i = 2; while (used.has(n)) n = name.slice(0, 25) + " " + i++; used.add(n); XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(aoa), n); };
    const sum = res.summary || { methods: "", findings: [] };
    add(L(meta.lang, "요약", "Summary"), [[meta.title], [], [L(meta.lang, "방법", "Methods")], [sum.methods], [], [L(meta.lang, "주요 결과", "Main results")]].concat((sum.findings || []).map((f) => [f])));
    Object.entries(res.tables || {}).forEach(([k, t]) => add(t.title || k, [t.columns].concat(t.rows)));
    if (res.citations) add(L(meta.lang, "인용·참고문헌", "References"), [[L(meta.lang, "인용 안내", "How to cite")]].concat(res.citations.notices.map((n) => [n]), [[], [L(meta.lang, "참고문헌", "References")]], res.citations.refs.map((r) => [r])));
    return wb;
  }

  async function zip(res, meta, pngs) {
    const JSZip = await loadJSZip();
    const z = new JSZip(); const p = meta.prefix || "results";
    z.file(`${p}_report.html`, html(res, meta));
    z.file(`${p}_report.docx`, await docx(res, meta, pngs));
    z.file(`${p}_results.xlsx`, XLSX.write(resultsWorkbook(res, meta), { type: "array", bookType: "xlsx" }));
    if (meta.dataAoa && meta.dataAoa.length > 1) {
      const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(meta.dataAoa), "data");
      z.file(`${p}_input_data.xlsx`, XLSX.write(wb, { type: "array", bookType: "xlsx" }));
    }
    const sum = res.summary || { methods: "", findings: [] };
    z.file(`${p}_summary.txt`, `${meta.title}\n\n${L(meta.lang, "[방법]", "[Methods]")}\n${sum.methods}\n\n${L(meta.lang, "[주요 결과]", "[Main results]")}\n${(sum.findings || []).map((f) => "- " + f).join("\n")}\n${res.citations ? `\n${L(meta.lang, "[인용 안내]", "[How to cite]")}\n${res.citations.notices.map((n) => "- " + n).join("\n")}\n\n${L(meta.lang, "[참고문헌]", "[References]")}\n${res.citations.refs.map((r, i) => `${i + 1}. ${r}`).join("\n")}\n` : ""}`);
    Object.entries(res.figures || {}).forEach(([k, f]) => {
      const key = f.key || k;
      z.file(`figures/${key}.svg`, f.svg);
      if (pngs[key]) z.file(`figures/${key}.png`, pngs[key]);
    });
    (meta.extraFiles || []).forEach((f) => z.file(f.name, f.data));
    return z.generateAsync({ type: "blob" });
  }

  window.WBReport = { html, docx, zip, resultsWorkbook, loadJSZip };
})();
