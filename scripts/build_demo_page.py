"""Build demo/index.html: a static replay of recorded live runs (demo/replay.json).

    uv run python scripts/build_demo_page.py

One self-contained file (no external scripts or fonts), safe to host anywhere.
All recorded text is inserted with textContent, never as HTML.
"""

from __future__ import annotations

import json

from meal_assistant.config import PROJECT_ROOT

REPO = "https://github.com/gondamol/meal-data-assistant"
CASE = "https://gondamol.github.io/projects/ai-applications/meal-data-assistant/"

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MEAL data assistant: recorded demo</title>
<style>
:root{--ink:#1d2433;--muted:#5b6475;--line:#e3e6ec;--soft:#f5f7fa;--accent:#1f5f8b;--ok:#2e7d4f;--warn:#9a5b00}
*{box-sizing:border-box} body{margin:0;font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--ink);background:#fff}
main{max-width:56rem;margin:0 auto;padding:2rem 1.25rem 4rem}
h1{font-size:1.7rem;margin:.2rem 0 .3rem} .sub{color:var(--muted);margin:0 0 1.2rem}
.banner{background:var(--soft);border:1px solid var(--line);border-radius:8px;padding:.7rem 1rem;font-size:.92rem;color:var(--muted);margin-bottom:1.4rem}
.banner a,.back{color:var(--accent)}
.qs{display:grid;gap:.5rem;margin-bottom:1.6rem}
.qs button{text-align:left;font:inherit;padding:.65rem .9rem;border:1px solid var(--line);border-radius:8px;background:#fff;cursor:pointer;color:var(--ink)}
.qs button:hover{border-color:var(--accent)} .qs button.on{border-color:var(--accent);background:#eef5fa}
.panel{border-top:2px solid var(--line);padding-top:1.2rem;display:none} .panel.show{display:block}
.label{font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:1.2rem 0 .4rem}
.step{border:1px solid var(--line);border-radius:6px;margin:.35rem 0;background:#fff;opacity:0;transform:translateY(4px);transition:all .25s}
.step.in{opacity:1;transform:none} .step summary{cursor:pointer;padding:.45rem .7rem;font-size:.92rem}
.step code{background:var(--soft);padding:.05rem .3rem;border-radius:4px;font-size:.85rem}
.step pre{margin:0;padding:.6rem .8rem;background:var(--soft);font-size:.78rem;white-space:pre-wrap;word-break:break-word;max-height:16rem;overflow:auto}
.tool{font-weight:600;color:var(--accent)} .err{color:#b3261e}
.thinking{color:var(--muted);font-style:italic;font-size:.92rem;min-height:1.4rem}
.facts{list-style:none;padding:0;margin:0}
.facts li{padding:.6rem .8rem;border-left:3px solid var(--ok);background:#f6faf7;margin:.4rem 0;border-radius:0 6px 6px 0}
.cite{display:inline-block;font-size:.75rem;color:var(--muted);background:#fff;border:1px solid var(--line);border-radius:4px;padding:0 .35rem;margin:.25rem .3rem 0 0}
.na{padding:.7rem .9rem;border-left:3px solid var(--warn);background:#fdf8ef;border-radius:0 6px 6px 0}
.notes p{margin:.3rem 0;color:var(--muted);font-size:.92rem}
table{border-collapse:collapse;width:100%;font-size:.88rem} th,td{border-bottom:1px solid var(--line);padding:.35rem .5rem;text-align:left} th{color:var(--muted);font-weight:600}
.tabs{display:flex;gap:.4rem;margin:0 0 1rem}.tabs button{font:inherit;padding:.45rem .9rem;border:1px solid var(--line);border-radius:999px;background:#fff;cursor:pointer}.tabs button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
#report h2{font-size:1.25rem}#report h3{font-size:1.05rem;margin-top:1.3rem}#report em{color:var(--muted)}
.meta{font-size:.85rem;color:var(--muted);margin-top:1rem}
footer{margin-top:2.5rem;font-size:.82rem;color:var(--muted)}
</style></head><body><main>
<p class="sub" style="margin:0"><a class="back" href="__CASE__">&larr; Case study</a></p>
<h1>MEAL data assistant</h1>
<p class="sub">A programme manager's questions about a community maternal and child health programme, answered from a dbt + DuckDB warehouse of its monitoring data, plus a drafted quarterly results section. Every number is checked against the warehouse row it cites.</p>
<div class="banner"><b>Recorded demo.</b> These are real answers from a live run on __DATE__ with <code>__MODEL__</code>, replayed here so the page costs nothing to visit. The steps are the tool calls the agent actually made. The programme and its data are synthetic. To ask your own questions, run it from the <a href="__REPO__">repository</a>.</div>
<div class="tabs"><button id="t-ask" class="on">Ask the data</button><button id="t-rep">Quarterly report draft</button></div>
<div id="ask">
<div class="qs" id="qs"></div>
<div class="panel" id="panel">
  <div class="label">Question</div><div id="q" style="font-weight:600"></div>
  <div class="label">What the agent did</div><div id="steps"></div><div id="thinking" class="thinking"></div>
  <div id="result"></div>
</div>
</div>
<div id="report" style="display:none"></div>
<footer>Synthetic data: the "Mama na Mtoto" programme, its CHVs, households and referrals are generated (scripts/generate_data.py) with planted data problems. No real people. Portfolio project.</footer>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById("data").textContent);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const qs = document.getElementById("qs"); let timers = [];
D.answers.forEach((a, i) => { const b = el("button", "", a.question); b.onclick = () => show(i, b); qs.appendChild(b); });
function show(i, btn) {
  timers.forEach(clearTimeout); timers = [];
  document.querySelectorAll(".qs button").forEach(b => b.classList.remove("on")); btn.classList.add("on");
  const a = D.answers[i], steps = document.getElementById("steps"), result = document.getElementById("result"), thinking = document.getElementById("thinking");
  document.getElementById("panel").classList.add("show");
  document.getElementById("q").textContent = a.question; steps.replaceChildren(); result.replaceChildren();
  thinking.textContent = "Choosing a tool...";
  a.steps.forEach((s, k) => timers.push(setTimeout(() => {
    const d = el("details", "step"), sum = el("summary");
    sum.append(el("span", "tool" + (s.error ? " err" : ""), s.tool), " ");
    sum.append(el("code", "", JSON.stringify(s.input)));
    d.append(sum, el("pre", "", s.output + (s.truncated ? "\n[... shortened for display]" : "")));
    steps.appendChild(d); requestAnimationFrame(() => d.classList.add("in"));
    thinking.textContent = k < a.steps.length - 1 ? "Working..." : "Checking every number against the data...";
  }, 700 * (k + 1))));
  timers.push(setTimeout(() => { thinking.textContent = ""; renderResult(a, result); }, 700 * (a.steps.length + 1) + 700));
}
function renderResult(a, root) {
  root.append(el("div", "label", "Answer"));
  if (a.status === "not_available") {
    const box = el("div", "na"); box.append(el("b", "", "Not available in the programme data. "), a.explanation); root.append(box);
  } else {
    const ul = el("ul", "facts");
    a.facts.forEach(f => { const li = el("li", "", f.statement); const c = el("div");
      f.citations.filter(x => !x.startsWith("calculated")).forEach(x => c.append(el("span", "cite", x))); li.append(c); ul.append(li); });
    root.append(ul);
  }
  if (a.dropped.length) { const p = el("p", "", a.dropped.length + " statement(s) removed because their numbers did not match the data."); p.style.color = "#9a5b00"; root.append(p); }
  if (a.caveats.length) { root.append(el("div", "label", "Notes")); const n = el("div", "notes"); a.caveats.forEach(c => n.append(el("p", "", c))); root.append(n); }
  if (a.data.length) {
    root.append(el("div", "label", "Data behind the answer"));
    const t = el("table"), h = el("tr"); ["ref", "source", "row", "value"].forEach(x => h.append(el("th", "", x))); t.append(h);
    a.data.forEach(r => { const tr = el("tr");
      const cells = [r.ref, r.source.startsWith("calculated") ? "calculated" : r.source, r.detail, r.value === null ? "" : Math.round(r.value * 100) / 100];
      cells.forEach(x => tr.append(el("td", "", String(x)))); t.append(tr); });
    root.append(t);
  }
  root.append(el("div", "meta", a.steps.length + " tool calls · " + a.model_calls + " model calls · " + a.latency_s + " s · $" + a.cost_usd.toFixed(3) + " when recorded"));
}
const tabs = {ask: document.getElementById("t-ask"), rep: document.getElementById("t-rep")};
tabs.ask.onclick = () => { tabs.ask.classList.add("on"); tabs.rep.classList.remove("on"); document.getElementById("ask").style.display = ""; document.getElementById("report").style.display = "none"; };
tabs.rep.onclick = () => { tabs.rep.classList.add("on"); tabs.ask.classList.remove("on"); document.getElementById("ask").style.display = "none"; document.getElementById("report").style.display = ""; };
(function renderReport() {
  const root = document.getElementById("report"), R = D.report;
  root.append(el("div", "banner", "One model call drafts the narrative from indicator rows the code pulls, with every change and gap to target already calculated. Statements whose numbers do not match the data are removed. The table at the end comes straight from the warehouse."));
  let table = null, list = null;
  R.markdown.split("\n").forEach(line => {
    if (!line.startsWith("|")) table = null;
    if (!line.startsWith("- ")) list = null;
    if (line.startsWith("# ")) root.append(el("h2", "", line.slice(2)));
    else if (line.startsWith("## ")) root.append(el("h3", "", line.slice(3)));
    else if (line.startsWith("- ")) { if (!list) { list = el("ul"); root.append(list); } list.append(el("li", "", line.slice(2))); }
    else if (line.startsWith("|")) {
      if (/^\|[-| ]+\|$/.test(line)) return;
      const cells = line.split("|").slice(1, -1).map(c => c.trim());
      if (!table) { table = el("table"); root.append(table); const tr = el("tr"); cells.forEach(c => tr.append(el("th", "", c))); table.append(tr); }
      else { const tr = el("tr"); cells.forEach(c => tr.append(el("td", "", c))); table.append(tr); }
    }
    else if (line.startsWith("_") && line.endsWith("_")) { const p = el("p"); p.append(el("em", "", line.slice(1, -1))); root.append(p); }
  });
  if (R.dropped.length) { root.append(el("div", "label", "Removed by the number check")); R.dropped.forEach(d => { const p = el("p", "", d.statement + " (" + d.problem + ")"); p.style.color = "#9a5b00"; root.append(p); }); }
  root.append(el("div", "meta", "1 model call · " + R.latency_s + " s · $" + R.cost_usd.toFixed(3) + " when recorded"));
})();
</script></body></html>
"""


def main() -> int:
    replay = json.loads((PROJECT_ROOT / "demo" / "replay.json").read_text())
    data = json.dumps(replay, ensure_ascii=False).replace("</", "<\\/")
    html = (
        PAGE.replace("__DATA__", data)
        .replace("__DATE__", replay["recorded_at"])
        .replace("__MODEL__", replay["model"])
        .replace("__REPO__", REPO)
        .replace("__CASE__", CASE)
    )
    out = PROJECT_ROOT / "demo" / "index.html"
    out.write_text(html)
    print(f"wrote {out} ({len(html) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
