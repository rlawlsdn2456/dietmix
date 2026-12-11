/* Manual and references tab: renders workbench/docs/manual.<lang>.md and references.md (a small Markdown subset:
 * headings, paragraphs, lists with one nested level, tables, block quotes, fenced code, bold, italics, code, links). */
(function () {
  "use strict";
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function inline(s) {
    let h = esc(s).replace(/\\\|/g, "&#124;").replace(/\\\*/g, "&#42;");
    h = h.replace(/`([^`]+)`/g, (m, c) => `<code>${c}</code>`);
    h = h.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>");
    h = h.replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    h = h.replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;])/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
    return h;
  }
  function render(md) {
    const lines = md.replace(/\r/g, "").split("\n"); const out = []; const toc = []; let i = 0, n = 0;
    const cells = (l) => l.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split(/(?<!\\)\|/).map((c) => c.trim());
    while (i < lines.length) {
      const l = lines[i];
      if (!l.trim()) { i++; continue; }
      if (/^```/.test(l)) { const b = []; i++; while (i < lines.length && !/^```/.test(lines[i])) b.push(lines[i++]); i++; out.push(`<pre><code>${esc(b.join("\n"))}</code></pre>`); continue; }
      const h = l.match(/^(#{1,4})\s+(.*)$/);
      if (h) { const lv = h[1].length, id = "m" + (++n); if (lv === 2) toc.push([id, h[2]]); out.push(`<h${lv} id="${id}">${inline(h[2])}</h${lv}>`); i++; continue; }
      if (/^\s*\|/.test(l) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
        const head = cells(l); i += 2; const rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(cells(lines[i++]));
        out.push(`<div class="tw"><table><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
        continue;
      }
      if (/^>\s?/.test(l)) { const b = []; while (i < lines.length && /^>\s?/.test(lines[i])) b.push(lines[i++].replace(/^>\s?/, "")); out.push(`<div class="must">${inline(b.join(" "))}</div>`); continue; }
      if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
        const ordered = /^\s*\d+\./.test(l); let html = ordered ? "<ol>" : "<ul>"; let open = false;
        while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && lines[i].trim()))) {
          const m = lines[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
          if (!m) { html += " " + inline(lines[i].trim()); i++; continue; }
          if (m[1].length >= 2) {
            const sub = []; const subOrdered = /\d+\./.test(m[2]);
            while (i < lines.length) { const s = lines[i].match(/^(\s{2,})([-*]|\d+\.)\s+(.*)$/); if (!s) break; sub.push(`<li>${inline(s[3])}</li>`); i++; }
            html += `<${subOrdered ? "ol" : "ul"}>${sub.join("")}</${subOrdered ? "ol" : "ul"}>`; continue;
          }
          if (open) html += "</li>"; html += `<li>${inline(m[3])}`; open = true; i++;
        }
        html += (open ? "</li>" : "") + (ordered ? "</ol>" : "</ul>"); out.push(html); continue;
      }
      const p = []; while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\s*\||>|```|\s*([-*]|\d+\.)\s)/.test(lines[i])) p.push(lines[i++]);
      out.push(`<p>${inline(p.join(" "))}</p>`);
    }
    return { html: out.join("\n"), toc };
  }
  let loaded = null;
  async function show() {
    const box = document.getElementById("manual-body"); if (!box) return;
    const lang = LANG.cur === "en" ? "en" : "ko";
    if (loaded === lang) return;
    box.innerHTML = "…";
    try {
      const [m, r] = await Promise.all([`docs/manual.${lang}.md`, "docs/references.md"].map((u) => fetch(u).then((x) => { if (!x.ok) throw new Error(`${u}: HTTP ${x.status}`); return x.text(); })));
      const a = render(m), b = render(r);
      const toc = a.toc.concat(b.toc.map(([id, t]) => ["r" + id, t]));
      box.innerHTML = `<p class="btnrow"><a class="btn tiny" href="docs/manual.${lang}.md" download>${lang === "en" ? "Download the manual (.md)" : "설명서 받기 (.md)"}</a><a class="btn tiny" href="docs/references.md" download>${lang === "en" ? "Download the references (.md)" : "참고문헌 받기 (.md)"}</a><button type="button" class="btn tiny" id="manual-print">${lang === "en" ? "Print / save as PDF" : "인쇄·PDF로 저장"}</button></p>
        <ol class="toc">${toc.map(([id, t]) => `<li><a href="#${id}" data-jump="${id}">${esc(t.replace(/^\d+\.\s*/, ""))}</a></li>`).join("")}</ol>${a.html}${b.html.replace(/id="m(\d+)"/g, 'id="rm$1"')}`;
      box.querySelectorAll("[data-jump]").forEach((x) => x.addEventListener("click", (e) => { e.preventDefault(); const t = document.getElementById(x.dataset.jump); if (t) t.scrollIntoView({ behavior: "smooth", block: "start" }); }));
      document.getElementById("manual-print").addEventListener("click", () => { const w = window.open("", "_blank"); if (!w) return; w.document.write(`<!doctype html><meta charset="utf-8"><title>manual</title><style>body{font:14px/1.7 "Noto Sans KR","Malgun Gothic",sans-serif;max-width:900px;margin:24px auto;padding:0 16px}table{border-collapse:collapse;font-size:12px}th,td{border:1px solid #bbb;padding:3px 6px;text-align:left;vertical-align:top}h2{border-top:2px solid #000;padding-top:10px;margin-top:28px}.must{border-left:4px solid #c00;padding:6px 12px}code{background:#eee}.btnrow,.toc{display:none}</style>${box.innerHTML}`); w.document.close(); setTimeout(() => w.print(), 400); });
      loaded = lang;
    } catch (e) { box.textContent = e.message; }
  }
  document.addEventListener("DOMContentLoaded", () => {
    window.WB.onTab.manual = show;
    window.WB.onLang.push(() => { if (!document.getElementById("tab-manual").hidden) show(); else loaded = null; });
    if (location.hash === "#manual") show();
  });
  window.WBManual = { render, show };
})();
