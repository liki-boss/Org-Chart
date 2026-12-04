/* Org Chart Inference: static front end (no build step). Data comes from data/*.json written by export.py */
"use strict";

const S = {
  index: [], meta: null, metrics: null, comp: null, cid: null,
  thr: 0.8, truth: false, sel: null, expanded: new Set(), zoom: null, hits: new Set(),
};
const RANK = { 0: "CEO", 1: "C-suite", 2: "Function head / VP", 3: "Director", 4: "Manager", 5: "Lead / Supervisor",
  6: "Senior IC", 7: "IC", 8: "Junior / Intern" };
const PALETTE = ["#2f5bd3", "#c2410c", "#0f766e", "#7c3aed", "#b91c1c", "#0369a1", "#a16207", "#15803d", "#be185d",
  "#4d7c0f", "#6d28d9", "#0e7490", "#9f1239", "#475569"];
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x, d = 0) => (x == null ? "–" : (100 * x).toFixed(d) + "%");

function funcColor(f) {
  if (!f) return "#9aa3b4";
  let h = 0;
  for (const ch of f) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
}
function flabel(f) { return (S.meta && S.meta.func_labels[f]) || f || "Unknown function"; }
function confClass(c) { return c >= 0.85 ? "hi" : c >= 0.6 ? "mid" : "lo"; }

/* ------------------------------------------------------------------ boot */
async function boot() {
  const idx = await fetch("data/index.json").then((r) => r.json());
  S.index = idx.companies; S.meta = idx.meta;
  S.thr = S.meta.thresholds.indirect;
  $("#thr").value = S.thr; $("#thrv").textContent = S.thr.toFixed(2);
  const inds = [...new Set(S.index.map((c) => c.true_industry))].sort();
  for (const i of inds) $("#findustry").insertAdjacentHTML("beforeend", `<option>${esc(i)}</option>`);
  renderList();
  $("#csearch").addEventListener("input", renderList);
  $("#findustry").addEventListener("change", renderList);
  $("#testonly").addEventListener("change", renderList);
  $("#thr").addEventListener("input", (e) => { S.thr = +e.target.value; $("#thrv").textContent = S.thr.toFixed(2); rebuild(); });
  $("#truth").addEventListener("change", (e) => { S.truth = e.target.checked; rebuild(); });
  $("#expand").onclick = () => { S.expanded = new Set(S.comp.people.map((_, i) => i)); S.expanded.add("unplaced"); draw(); };
  $("#collapse").onclick = () => { defaultExpand(); draw(true); };
  $("#fit").onclick = () => fit();
  $("#askform").addEventListener("submit", (e) => { e.preventDefault(); ask($("#ask").value); });
  document.querySelectorAll(".tab").forEach((b) => b.onclick = () => showView(b.dataset.view));
  document.querySelectorAll(".ptab").forEach((b) => b.onclick = () => showPanel(b.dataset.p));
  window.addEventListener("hashchange", fromHash);
  setupSvg();
  if (!fromHash()) {
    const pick = S.index.find((c) => c.split === "test" && c.true_industry === "Software" && c.people > 220 && c.people < 320) || S.index[0];
    openCompany(pick.id);
  }
}

function fromHash() {
  const h = location.hash.slice(1);
  if (["eval", "about"].includes(h)) { showView(h); return true; }
  const m = h.match(/^c=([A-Z]\d+)/);
  if (m && S.index.some((c) => c.id === m[1])) { showView("chart"); openCompany(m[1]); return true; }
  return false;
}

function showView(v) {
  document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b.dataset.view === v));
  $("#chartview").hidden = v !== "chart"; $("#evalview").hidden = v !== "eval"; $("#aboutview").hidden = v !== "about";
  if (v === "eval") renderEval();
  if (v === "about") renderAbout();
  if (v !== "chart") history.replaceState(null, "", "#" + v);
  else if (S.cid) history.replaceState(null, "", "#c=" + S.cid);
}
function showPanel(p) {
  document.querySelectorAll(".ptab").forEach((b) => b.classList.toggle("active", b.dataset.p === p));
  for (const k of ["person", "unresolved", "excluded", "review"]) $("#p-" + k).hidden = k !== p;
}

/* ------------------------------------------------------------------ company list */
function renderList() {
  const q = $("#csearch").value.toLowerCase().trim();
  const ind = $("#findustry").value;
  const testOnly = $("#testonly").checked;
  const list = S.index.filter((c) => (!q || c.name.toLowerCase().includes(q)) && (!ind || c.true_industry === ind)
    && (!testOnly || c.split === "test"));
  $("#ccount").textContent = `${list.length} of ${S.index.length} companies`;
  $("#clist").innerHTML = list.slice(0, 600).map((c) => `
    <div class="citem ${c.id === S.cid ? "active" : ""}" data-id="${c.id}">
      <div class="n">${esc(c.name)}</div>
      <div class="m"><span>${esc(c.true_industry)}</span><span>${c.people} people</span>
      ${c.split === "test" ? '<span class="tag test">test</span>' : `<span class="tag">${c.split}</span>`}</div>
    </div>`).join("");
  $("#clist").querySelectorAll(".citem").forEach((el) => el.onclick = () => openCompany(el.dataset.id));
}

/* ------------------------------------------------------------------ company */
async function openCompany(id) {
  if (S.cid === id && S.comp) return;
  $("#loading").hidden = false;
  const data = await fetch(`data/c/${id}.json`).then((r) => r.json());
  S.comp = data; S.cid = id; S.sel = null; S.hits = new Set();
  history.replaceState(null, "", "#c=" + id);
  document.querySelectorAll(".citem").forEach((el) => el.classList.toggle("active", el.dataset.id === id));
  $("#answer").hidden = true;
  rebuild(true);
  defaultExpand();
  draw(true);
  renderSuggestions();
  $("#p-person").innerHTML = '<p class="muted">Click anyone in the chart to see their record, how their manager was chosen and the alternatives considered.</p>';
  showPanel("person");
  $("#loading").hidden = true;
}

/* edges at the current threshold */
function edgesAt(thr) {
  const P = S.comp.people, D = S.comp.dec;
  const parent = new Array(P.length).fill(null), kind = new Array(P.length).fill("none"), conf = new Array(P.length).fill(null);
  D.forEach((d, i) => {
    if (d.k === "root") { kind[i] = "root"; return; }
    if (d.lf) return;    // probably no longer works here: never drawn, whatever the slider says
    // a direct line always needs the model's calibrated direct threshold; the slider moves up-through lines
    if (d.c != null && d.c >= Math.max(thr, S.meta.thresholds.direct)) { parent[i] = d.t; kind[i] = "direct"; conf[i] = d.c; }
    else if (d.L) {
      const opt = d.L.find(([n, c]) => c >= thr);
      if (opt) { parent[i] = opt[0]; kind[i] = "indirect"; conf[i] = opt[1]; }
    }
  });
  // reviewer decisions override the model (human approval before anything is trusted)
  for (const [i, o] of Object.entries(reviewLog())) {
    if (o.action === "confirm") { parent[+i] = o.parent; kind[+i] = "confirmed"; conf[+i] = 1; }
    else if (o.action === "reject") { parent[+i] = null; kind[+i] = "rejected"; conf[+i] = null; }
  }
  return { parent, kind, conf };
}

/* ------------------------------------------------------------------ human review (stored locally, per company) */
function reviewKey() { return "orgchart-review-" + S.cid; }
function reviewLog() {
  try { return JSON.parse(localStorage.getItem(reviewKey()) || "{}"); } catch (e) { return {}; }
}
function saveReview(log) { localStorage.setItem(reviewKey(), JSON.stringify(log)); rebuild(); renderReview(); }
function review(i, action, parent) {
  const log = reviewLog(), d = S.comp.dec[i];
  log[i] = { action, parent: parent ?? null, at: new Date().toISOString(), person: S.comp.people[i].n,
    title: S.comp.people[i].t, chosen: parent != null ? S.comp.people[parent].n : null,
    model_before: { kind: S.E.kind[i], parent: S.E.parent[i] != null ? S.comp.people[S.E.parent[i]].n : null,
      conf: S.E.conf[i] }, model_candidates: (d.a || []).map(([q, w]) => [S.comp.people[q].n, w]) };
  saveReview(log);
}
function undoReview(i) { const log = reviewLog(); delete log[i]; saveReview(log); }
function downloadReview() {
  const blob = new Blob([JSON.stringify({ company: S.comp.company.name, decisions: reviewLog() }, null, 1)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = `review-${S.cid}.json`; a.click();
}

function renderReview() {
  const P = S.comp.people, D = S.comp.dec, log = reviewLog();
  // queue: people with no line but real candidates, ordered by how many people one confirmation would place
  const q = S.unplaced.filter((i) => !D[i].lf && (D[i].a || []).length && !log[i])
    .map((i) => ({ i, gain: 1 + descCount(i), top: D[i].a[0][1] }))
    .sort((a, b) => b.gain - a.gain || b.top - a.top).slice(0, 60);
  const done = Object.keys(log).length;
  $("#nrev").textContent = q.length;
  $("#p-review").innerHTML = `<p class="small muted">Lines the engine wasn't sure enough to draw, ordered by how many people one decision would place
    (the person plus everyone already attached under them). Confirm a candidate or leave it. Decisions override the model, are kept in this browser,
    and can be downloaded as an audit log (who was chosen, what the model said before, when).</p>
    ${done ? `<p class="small"><b>${done}</b> reviewer decision${done > 1 ? "s" : ""} · <a class="linkish" id="dlrev">download log</a></p>` : ""}
    ${q.map(({ i, gain }) => `<div class="rowitem">${plink(i)} <span class="muted">· ${esc(trunc(P[i].t || "(no title)", 36))}</span>
      <span class="tag">places ${gain}</span>
      <div class="why">${(D[i].a || []).slice(0, 3).map(([c, w]) => `<button class="rv" data-i="${i}" data-q="${c}" title="${esc(P[c].t)}">${esc(trunc(P[c].n, 18))} ${pct(w)}</button>`).join(" ")}</div></div>`).join("")
      || '<p class="muted">Nothing left to review at this threshold.</p>'}`;
  bindLinks($("#p-review"));
  $("#p-review").querySelectorAll("button.rv").forEach((b) => b.onclick = () => review(+b.dataset.i, "confirm", +b.dataset.q));
  const dl = $("#dlrev"); if (dl) dl.onclick = downloadReview;
}

function judge(i) {
  const T = S.comp.truth, E = S.E;
  const t = T[i];
  if (E.parent[i] == null) {
    if (t.st !== "active") return "nontree-ok";
    return t.p == null ? "noedge-ok" : "missed";
  }
  if (t.st !== "active" || t.p == null) return "wrong";
  if ((E.kind[i] === "direct" || E.kind[i] === "confirmed") && E.parent[i] === t.p) return "exact";
  let a = t.p, g = 0;
  while (a != null && g++ < 40) { if (a === E.parent[i]) return "lineage"; a = T[a].p; }
  return "wrong";
}

function rebuild(first) {
  if (!S.comp) return;
  S.E = edgesAt(S.thr);
  const P = S.comp.people;
  S.children = P.map(() => []);
  S.E.parent.forEach((p, i) => { if (p != null) S.children[p].push(i); });
  const order = (a, b) => (P[a].r ?? 9) - (P[b].r ?? 9) || String(P[a].f).localeCompare(String(P[b].f)) || P[a].n.localeCompare(P[b].n);
  S.children.forEach((c) => c.sort(order));
  S.roots = P.map((_, i) => i).filter((i) => S.E.parent[i] == null && S.E.kind[i] === "root").sort(order);
  S.unplaced = P.map((_, i) => i).filter((i) => S.E.parent[i] == null && S.E.kind[i] !== "root").sort(order);
  renderHeader();
  renderUnresolved();
  renderExcluded();
  renderReview();
  renderLegend();
  if (!first) draw();
  if (S.sel != null) renderPerson(S.sel);
}

function defaultExpand() {
  S.expanded = new Set();
  for (const r of S.roots) S.expanded.add(r);
}

function descCount(i) {
  let n = 0; const st = [...S.children[i]];
  while (st.length) { const x = st.pop(); n++; st.push(...S.children[x]); }
  return n;
}

function renderHeader() {
  const c = S.comp.company, E = S.E;
  const nd = E.kind.filter((k) => k === "direct").length, ni = E.kind.filter((k) => k === "indirect").length;
  const nn = S.unplaced.length;
  let truthChips = "";
  if (S.truth) {
    const cnt = { exact: 0, lineage: 0, wrong: 0, missed: 0 };
    S.comp.people.forEach((_, i) => { const j = judge(i); if (j in cnt) cnt[j]++; });
    const edges = cnt.exact + cnt.lineage + cnt.wrong;
    truthChips = `<span class="chip ok">exact <b>${cnt.exact}</b></span><span class="chip warn">reports-up-through ✓ <b>${cnt.lineage}</b></span>
      <span class="chip bad">wrong <b>${cnt.wrong}</b></span><span class="chip">left blank (had a manager) <b>${cnt.missed}</b></span>
      <span class="chip"><b>${edges ? pct((cnt.exact + cnt.lineage) / edges, 1) : "–"}</b> of lines correct</span>`;
  }
  const indNote = c.industry !== c.true_industry ? ` <span class="chip bad">industry read as ${esc(c.industry)}</span>` : "";
  $("#chead").innerHTML = `<h1>${esc(c.name)}</h1>
    <div class="chips">
      <span class="chip">${esc(c.true_industry)}${c.industry_src !== "label" ? " (inferred from titles)" : ""}</span>${indNote}
      ${c.bank_ladder ? '<span class="chip">bank title ladder</span>' : ""}
      <span class="chip"><b>${c.people}</b> people · ${c.records} records</span>
      <span class="chip"><b>${nd}</b> direct</span><span class="chip"><b>${ni}</b> reports-up-through</span>
      <span class="chip"><b>${nn}</b> no manager shown</span>
      <span class="chip"><b>${c.excluded}</b> excluded · <b>${c.merged}</b> duplicates merged</span>
      ${c.split === "test" ? '<span class="chip ok">held-out test company</span>' : `<span class="chip">${c.split} split</span>`}
      ${truthChips}
    </div>`;
}

function renderLegend() {
  $("#legend").innerHTML = S.truth
    ? `<span><i class="ok"></i>exact manager</span><span><i class="warn dash"></i>correct, but skips a level</span><span><i class="bad"></i>wrong</span><span>red outline = wrong line into this person</span>`
    : `<span><i></i>direct manager (darker = more confident)</span><span><i class="dash"></i>reports up through (exact manager unclear)</span><span>Unplaced group = no line shown</span>`;
  $("#nunres").textContent = S.unplaced.length;
  $("#nexcl").textContent = S.comp.excluded.length;
}

/* ------------------------------------------------------------------ chart */
const CW = 228, CH = 46, GX = 300, GY = 56;

function setupSvg() {
  const svg = d3.select("#svg");
  S.g = svg.append("g");
  S.gl = S.g.append("g"); S.gn = S.g.append("g");
  S.zoom = d3.zoom().scaleExtent([0.08, 2.2]).on("zoom", (e) => S.g.attr("transform", e.transform));
  svg.call(S.zoom).on("dblclick.zoom", null);
}

function buildHierarchy() {
  const mk = (i) => {
    const node = { id: i, kids: S.children[i] };
    if (S.expanded.has(i)) node.children = S.children[i].map(mk);
    return node;
  };
  const top = S.roots.map(mk);
  if (S.unplaced.length) {
    const g = { id: "unplaced", group: true, kids: S.unplaced };
    if (S.expanded.has("unplaced")) g.children = S.unplaced.map(mk);
    top.push(g);
  }
  return d3.hierarchy({ id: "virtual", children: top });
}

function draw(refit) {
  if (!S.comp) return;
  const P = S.comp.people;
  const root = buildHierarchy();
  d3.tree().nodeSize([GY, GX]).separation((a, b) => (a.parent === b.parent ? 1 : 1.15))(root);
  const nodes = root.descendants().filter((d) => d.data.id !== "virtual");
  const links = root.links().filter((l) => l.source.data.id !== "virtual" && !l.source.data.group);
  const hx = (d) => d.y - GX, hy = (d) => d.x;  // horizontal layout, virtual root at depth 0
  const lk = S.gl.selectAll("path.link").data(links, (l) => l.target.data.id);
  lk.exit().remove();
  lk.enter().append("path").attr("class", "link").merge(lk)
    .attr("d", (l) => {
      const sx = hx(l.source) + CW, sy = hy(l.source), tx = hx(l.target), ty = hy(l.target), mx = (sx + tx) / 2;
      return `M${sx},${sy}C${mx},${sy} ${mx},${ty} ${tx},${ty}`;
    })
    .attr("class", (l) => {
      const i = l.target.data.id;
      let c = "link" + (S.E.kind[i] === "indirect" ? " ind" : "");
      if (S.truth) { const j = judge(i); c += j === "exact" ? " t-exact" : j === "lineage" ? " t-lineage" : j === "wrong" ? " t-wrong" : ""; }
      return c;
    })
    .attr("stroke-opacity", (l) => S.truth ? 0.95 : 0.25 + 0.75 * (S.E.conf[l.target.data.id] ?? 0.5));

  const nd = S.gn.selectAll("g.node").data(nodes, (d) => d.data.id);
  nd.exit().remove();
  const en = nd.enter().append("g").attr("class", "node");
  en.append("rect").attr("class", "card").attr("width", CW).attr("height", CH).attr("y", -CH / 2);
  en.append("rect").attr("class", "stripe").attr("width", 4).attr("height", CH - 12).attr("x", 5).attr("y", -CH / 2 + 6).attr("rx", 2);
  en.append("text").attr("class", "nm").attr("x", 16).attr("y", -4);
  en.append("text").attr("class", "ti").attr("x", 16).attr("y", 12);
  en.append("text").attr("class", "cnt").attr("x", CW - 8).attr("y", 4).attr("text-anchor", "end");
  en.on("click", (e, d) => {
    if (d.data.group) { toggle("unplaced"); return; }
    select(d.data.id);
  });
  en.on("dblclick", (e, d) => { if (!d.data.group) toggle(d.data.id); });
  const all = en.merge(nd);
  all.attr("transform", (d) => `translate(${hx(d)},${hy(d)})`)
    .attr("class", (d) => {
      if (d.data.group) return "node group";
      const i = d.data.id;
      let c = "node";
      if (i === S.sel) c += " sel";
      if (S.hits.has(i)) c += " hit";
      if (S.truth && judge(i) === "wrong") c += " tbad";
      return c;
    });
  all.select("rect.stripe").attr("fill", (d) => d.data.group ? "transparent" : funcColor(P[d.data.id].f));
  all.select("text.nm").text((d) => d.data.group ? `No manager shown (${S.unplaced.length})` : trunc(P[d.data.id].n, 26));
  all.select("text.ti").text((d) => d.data.group ? "people the engine wouldn't place" : trunc(P[d.data.id].t || "(no title)", 34));
  all.select("text.cnt").text((d) => {
    const k = d.data.kids || [];
    if (!k.length) return "";
    const open = d.data.group ? S.expanded.has("unplaced") : S.expanded.has(d.data.id);
    return open ? "−" : "+" + (d.data.group ? k.length : descCount(d.data.id));
  }).style("cursor", "pointer").on("click", (e, d) => { e.stopPropagation(); toggle(d.data.group ? "unplaced" : d.data.id); });
  S.layout = new Map(nodes.map((d) => [d.data.id, d]));
  if (refit) fit();
}

function trunc(s, n) { s = String(s); return s.length > n ? s.slice(0, n - 1) + "…" : s; }
function toggle(id) { S.expanded.has(id) ? S.expanded.delete(id) : S.expanded.add(id); draw(); }

function fit() {
  const b = S.g.node().getBBox();
  const w = $("#svg").clientWidth, h = $("#svg").clientHeight;
  if (!b.width || !w) return;
  const k = Math.min(1.1, 0.92 * Math.min(w / b.width, h / b.height));
  const t = d3.zoomIdentity.translate(w / 2 - k * (b.x + b.width / 2), h / 2 - k * (b.y + b.height / 2)).scale(k);
  d3.select("#svg").transition().duration(350).call(S.zoom.transform, t);
}

function reveal(i) {
  // expand every ancestor so the person is on screen, then centre them
  let a = S.E.parent[i], g = 0;
  const top = () => { let x = i, gg = 0; while (S.E.parent[x] != null && gg++ < 50) x = S.E.parent[x]; return x; };
  while (a != null && g++ < 50) { S.expanded.add(a); a = S.E.parent[a]; }
  if (S.unplaced.includes(top())) S.expanded.add("unplaced");
  draw();
  const d = S.layout.get(i);
  if (!d) return;
  const w = $("#svg").clientWidth, h = $("#svg").clientHeight;
  const k = 0.95;
  const t = d3.zoomIdentity.translate(w / 2 - k * (d.y - GX + CW / 2), h / 2 - k * d.x).scale(k);
  d3.select("#svg").transition().duration(400).call(S.zoom.transform, t);
}

function select(i, doReveal) {
  S.sel = i;
  if (doReveal) reveal(i); else draw();
  renderPerson(i);
  showPanel("person");
}

/* ------------------------------------------------------------------ person panel */
function plink(i, label) {
  const p = S.comp.people[i];
  return `<a class="person" data-i="${i}" title="${esc(p.t)}">${esc(label ?? p.n)}</a>`;
}
function bindLinks(root) {
  root.querySelectorAll("a.person").forEach((a) => a.onclick = () => select(+a.dataset.i, true));
}

function chainOf(i) {
  const out = []; let a = i, g = 0;
  while (S.E.parent[a] != null && g++ < 40) { out.push({ i: S.E.parent[a], kind: S.E.kind[a], conf: S.E.conf[a] }); a = S.E.parent[a]; }
  return out;
}
function buyerOf(i) {
  return chainOf(i).find((x) => S.comp.people[x.i].r != null && S.comp.people[x.i].r <= 3);
}

function renderPerson(i) {
  const p = S.comp.people[i], d = S.comp.dec[i], E = S.E;
  const kids = S.children[i];
  let edge;
  const rv = reviewLog()[i];
  if (rv) edge = `<div class="edgebox"><b>${rv.action === "confirm" ? "Confirmed by a reviewer" : "Line rejected by a reviewer"}</b>
      ${rv.action === "confirm" ? ` → ${plink(rv.parent)}` : ""} <span class="muted small">(${esc(rv.at.slice(0, 16).replace("T", " "))}; model said:
      ${rv.model_before.kind}${rv.model_before.parent ? " " + esc(rv.model_before.parent) : ""})</span>
      <div style="margin-top:6px"><button id="undo">Undo</button></div></div>`;
  else if (E.kind[i] === "root") edge = `<div class="edgebox"><b>Top of the org.</b> <span class="muted">${esc(d.why || "")}</span></div>`;
  else if (E.parent[i] != null) {
    const ind = E.kind[i] === "indirect";
    edge = `<div class="edgebox">
      <div>${ind ? "Reports up through" : "Reports to"} <span class="mgr">${plink(E.parent[i])}</span>
        <span class="conf ${confClass(E.conf[i])}">${pct(E.conf[i])}</span></div>
      <div class="muted small">${esc(S.comp.people[E.parent[i]].t)}</div>
      ${ind ? `<div class="small" style="margin-top:6px">The exact manager is unclear (best guess ${plink(d.t)}, only ${pct(d.c)} likely to be exact), but this person is above them with ${pct(E.conf[i])} confidence. See the candidates below.</div>` : ""}
      <div style="margin-top:6px"><button id="reject" title="Remove this line and log it">Reject line</button></div>
      ${!ind && d.e && d.e.length ? `<ul class="ev">${d.e.map((x) => `<li class="${x[0] === "-" ? "neg" : ""}">${esc(x.slice(1))}${x[0] === "-" ? " (counted against)" : ""}</li>`).join("")}</ul>` : ""}
    </div>`;
  } else {
    edge = `<div class="edgebox"><b>No manager shown.</b> <span class="muted">${esc(d.why || (d.c != null ? `best guess ${S.comp.people[d.t].n} at ${pct(d.c)}, below the ${S.thr.toFixed(2)} threshold` : ""))}</span></div>`;
  }
  const alts = (d.a || []).map(([q, w]) => `<li><span>${plink(q)} <span class="muted">· ${esc(trunc(S.comp.people[q].t, 34))}</span>
      ${!rv ? `<button class="rv" data-q="${q}" title="Confirm as manager">✓</button>` : ""}</span>
      <span class="bar" title="${pct(w, 1)}"><span style="width:${(100 * w).toFixed(1)}%"></span></span></li>`).join("");
  const chain = chainOf(i);
  const buyer = buyerOf(i);
  let truth = "";
  if (S.truth) {
    const t = S.comp.truth[i], j = judge(i);
    const msg = { exact: "Correct: this is the exact manager.", lineage: "Correct, but skips a level: the real manager is between the two.",
      wrong: "Wrong line.", missed: "Left blank, but this person does have a manager in the data.", "noedge-ok": "Correctly left blank: no manager of theirs is in the data.",
      "nontree-ok": "Correctly left out: not a current employee." }[j] || "";
    truth = `<h3>Hidden truth</h3><div class="truthbox ${j === "nontree-ok" || j === "noedge-ok" ? "exact" : j}">${msg}
      <div class="small" style="margin-top:4px">True title: <b>${esc(t.title)}</b> · status ${esc(t.st)}<br>
      Nearest true manager in data: ${t.p != null ? plink(t.p) : "<i>none</i>"}</div></div>`;
  }
  const html = `
    <h2>${esc(p.n)}</h2>
    <div class="muted">${esc(p.t || "(no title)")}</div>
    <h3>Reporting line</h3>${edge}
    ${alts ? `<h3>Managers considered (${d.nc})</h3><ul class="alts">${alts}</ul>` : ""}
    ${truth}
    <h3>Chain of command</h3>
    ${chain.length ? `<ul class="chain">${chain.map((x) => `<li>${x.kind === "indirect" ? "⇢" : "→"} ${plink(x.i)} <span class="k">${esc(trunc(S.comp.people[x.i].t, 38))} · ${pct(x.conf)}</span></li>`).join("")}</ul>` : '<p class="muted small">No one above.</p>'}
    ${buyer ? `<p class="small"><b>Economic buyer</b> (nearest Director or above): ${plink(buyer.i)}</p>` : ""}
    ${kids.length ? `<h3>Direct reports (${kids.length})</h3><ul class="chain">${kids.slice(0, 40).map((k) => `<li>${S.E.kind[k] === "indirect" ? "⇢" : "→"} ${plink(k)} <span class="k">${esc(trunc(S.comp.people[k].t, 40))}</span></li>`).join("")}${kids.length > 40 ? `<li class="muted">… ${kids.length - 40} more</li>` : ""}</ul>` : ""}
    <h3>Record</h3>
    <dl class="kv">
      <dt>Raw title</dt><dd>${esc(p.t) || "<i class='muted'>empty</i>"}</dd>
      <dt>Read as</dt><dd><span class="mono">${esc(p.clean) || "–"}</span></dd>
      <dt>Level</dt><dd>${p.r == null ? "unknown" : esc(RANK[p.r])}</dd>
      <dt>Function</dt><dd>${esc(flabel(p.f))}${p.fs && p.fs !== "title" ? ` <span class="muted small">(from ${esc(p.fs)})</span>` : ""}</dd>
      <dt>Team words</dt><dd>${p.tk.length ? p.tk.map((t) => `<span class="tag">${esc(t)}</span>`).join(" ") : "–"}</dd>
      <dt>Department</dt><dd>${esc(p.d) || "–"}</dd>
      <dt>Location</dt><dd>${esc(p.l) || "–"}${p.c ? ` <span class="muted small">→ ${esc(p.c)}</span>` : ""}</dd>
      <dt>Started</dt><dd>${esc(p.s) || "–"}</dd>
      <dt>Headline</dt><dd>${esc(p.b) || "–"}</dd>
      <dt>Flags</dt><dd>${p.fl.length ? p.fl.map((t) => `<span class="tag">${esc(t)}</span>`).join(" ") : "–"}</dd>
      <dt>Source</dt><dd>${esc(p.src)}${p.m.length ? `<br><span class="small">merged duplicate${p.m.length > 1 ? "s" : ""}: ${p.m.map((m) => `${esc(m.n)} (“${esc(m.t)}”, ${esc(m.src)})`).join("; ")}</span>` : ""}</dd>
    </dl>`;
  $("#p-person").innerHTML = html;
  const ub = $("#undo"); if (ub) ub.onclick = () => undoReview(i);
  $("#p-person").querySelectorAll("button.rv").forEach((b) => b.onclick = () => review(i, "confirm", +b.dataset.q));
  const rj = $("#reject"); if (rj) rj.onclick = () => review(i, "reject");
  bindLinks($("#p-person"));
}

function renderUnresolved() {
  const P = S.comp.people, D = S.comp.dec;
  const items = S.unplaced.map((i) => {
    const d = D[i];
    const why = d.why || (d.c != null ? `best guess ${P[d.t].n} (${pct(d.c)}) is below the threshold` : "");
    return `<div class="rowitem">${plink(i)} <span class="muted">· ${esc(trunc(P[i].t || "(no title)", 40))}</span>
      ${S.truth ? `<span class="tag">${judge(i) === "missed" ? "had a manager" : "correctly blank"}</span>` : ""}
      <div class="why">${esc(why)}</div></div>`;
  }).join("");
  $("#p-unresolved").innerHTML = `<p class="small muted">These people get no line because no single manager is likely enough, and the likely managers don't share a boss the engine could fall back to. Lower the threshold to see more guesses.</p>${items || '<p class="muted">Everyone is placed.</p>'}`;
  bindLinks($("#p-unresolved"));
}

function renderExcluded() {
  const X = S.comp.excluded;
  const merged = S.comp.people.flatMap((p, i) => p.m.map((m) => ({ i, m })));
  $("#p-excluded").innerHTML = `<p class="small muted">Records kept out of the chart: board members, advisors and former employees. A wrong line is worse than no line.</p>
    ${X.map((x) => `<div class="rowitem"><b>${esc(x.n)}</b> <span class="muted">· ${esc(x.t)}</span><div class="why">${esc(x.why)}${S.truth ? ` · truth: <b>${esc(x.ts)}</b>` : ""}</div></div>`).join("") || '<p class="muted">None.</p>'}
    <h3>Duplicates merged (${merged.length})</h3>
    ${merged.map(({ i, m }) => `<div class="rowitem">${esc(m.n)} <span class="muted">“${esc(m.t)}” (${esc(m.src)})</span><div class="why">merged into ${plink(i)}</div></div>`).join("") || '<p class="muted">None.</p>'}`;
  bindLinks($("#p-excluded"));
}

/* ------------------------------------------------------------------ ask */
const FUNC_SYN = {
  engineering: ["engineering", "tech", "technology", "software", "dev", "development", "developers", "engineers", "platform"],
  data: ["data", "analytics", "data science", "bi", "machine learning", "ml", "ai", "insights"],
  security: ["security", "infosec", "cyber", "cybersecurity", "information security"],
  it: ["it", "information technology", "service desk", "helpdesk"], product: ["product", "product management"],
  design: ["design", "ux", "ui"], sales: ["sales", "revenue", "commercial", "go to market", "gtm"],
  marketing: ["marketing", "brand", "growth marketing"], customer_success: ["customer success", "cs", "customer experience", "cx"],
  support: ["support", "customer support", "customer service", "customer care"], finance: ["finance", "accounting", "fp&a"],
  people: ["people", "hr", "human resources", "talent", "recruiting", "people and culture"], legal: ["legal", "compliance and legal"],
  operations: ["operations", "ops"], risk: ["risk", "compliance", "risk and compliance", "fraud"],
  markets: ["markets", "trading", "banking", "corporate banking"], wealth: ["wealth", "wealth management", "private banking"],
  clinical: ["clinical", "nursing", "medical", "clinical services"], research: ["research", "r&d", "science"],
  quality: ["quality", "qa"], store_ops: ["stores", "retail", "store", "retail operations"], merchandising: ["merchandise", "buying", "merchandising"],
  supply_chain: ["supply chain", "logistics", "procurement"], production: ["production", "manufacturing", "plant"],
  mech_engineering: ["engineering"], hse: ["safety", "hse", "health and safety", "health & safety"], geology: ["exploration", "geology"],
  site_ops: ["mining", "mining operations", "site operations", "operations"], maintenance: ["maintenance", "asset management"],
  consulting: ["consulting", "advisory", "delivery"], bizdev: ["business development", "bd"], academic: ["academic", "teaching", "faculty"],
  student_services: ["student services", "admissions", "students"], warehouse: ["warehouse", "warehousing", "distribution centre"],
  fleet: ["fleet", "transport", "drivers"],
};

function findFunction(phrase) {
  phrase = phrase.toLowerCase().replace(/\b(the|team|function|department|org|organisation|organization|group)\b/g, "").trim();
  const present = new Set(S.comp.people.map((p) => p.f));
  let best = null, bl = 0;
  for (const [f, syns] of Object.entries(FUNC_SYN)) {
    if (!present.has(f)) continue;
    for (const s of syns) if ((phrase === s || phrase.includes(s)) && s.length > bl) { best = f; bl = s.length; }
  }
  return best;
}

function findPeople(phrase) {
  const q = phrase.toLowerCase().replace(/[?.!]/g, "").replace(/^(the|our|their|a|an)\s+/, "").trim();
  if (!q) return [];
  const P = S.comp.people;
  const byName = P.map((p, i) => i).filter((i) => P[i].n.toLowerCase() === q);
  if (byName.length) return byName;
  const partName = P.map((p, i) => i).filter((i) => P[i].n.toLowerCase().includes(q));
  if (partName.length && partName.length <= 5) return partName;
  // title match: score by word overlap on raw + cleaned title, prefer seniority
  const words = q.split(/\s+/).filter((w) => w.length > 1);
  const exp = { cto: "chief technology officer", cfo: "chief financial officer", ceo: "chief executive officer", coo: "chief operating officer",
    ciso: "chief information security officer", vp: "vice president", cro: "cro", cmo: "cmo" };
  const qx = words.map((w) => exp[w] || w).join(" ").split(" ");
  const scored = P.map((p, i) => {
    const hay = (p.t + " " + p.clean).toLowerCase();
    const hit = qx.filter((w) => hay.includes(w)).length;
    return { i, s: hit / qx.length, r: p.r ?? 9 };
  }).filter((x) => x.s >= 0.99 || (x.s >= 0.66 && qx.length >= 3));
  scored.sort((a, b) => b.s - a.s || a.r - b.r);
  if (!scored.length) return partName;
  const top = scored.filter((x) => x.s === scored[0].s && x.r === scored[0].r);
  return top.slice(0, 6).map((x) => x.i);
}

function leaderOf(f) {
  const P = S.comp.people;
  const c = P.map((p, i) => i).filter((i) => P[i].f === f && P[i].r != null);
  if (!c.length) return [];
  const rmin = Math.min(...c.map((i) => P[i].r));
  let top = c.filter((i) => P[i].r === rmin);
  if (top.length > 1) {
    const depth = (i) => chainOf(i).length;
    const dm = Math.min(...top.map(depth));
    top = top.filter((i) => depth(i) === dm);
  }
  return top;
}

function answer(html, q, hits) {
  S.hits = new Set(hits || []);
  $("#answer").innerHTML = `<button class="x" title="Close">✕</button><div class="q">${esc(q)}</div>${html}`;
  $("#answer").hidden = false;
  $("#answer .x").onclick = () => { $("#answer").hidden = true; S.hits = new Set(); draw(); };
  bindLinks($("#answer"));
  if (hits && hits.length) { hits.forEach((h) => reveal(h)); reveal(hits[0]); }
  else draw();
}

function edgeSentence(i) {
  const P = S.comp.people, E = S.E, d = S.comp.dec[i];
  if (E.kind[i] === "root") return `${plink(i)} is at the top of the org.`;
  if (E.parent[i] != null) {
    const ind = E.kind[i] === "indirect";
    return `${plink(i)} (${esc(P[i].t)}) ${ind ? "reports up through" : "reports to"} ${plink(E.parent[i])} (${esc(P[E.parent[i]].t)}),
      <span class="conf ${confClass(E.conf[i])}">${pct(E.conf[i])}</span>${ind ? `. Exact manager unclear; most likely ${(d.a || []).slice(0, 3).map(([q, w]) => `${plink(q)} ${pct(w)}`).join(", ")}` : ""}.`;
  }
  const alts = (d.a || []).slice(0, 3).map(([q, w]) => `${plink(q)} ${pct(w)}`).join(", ");
  return `${plink(i)} (${esc(P[i].t)}): <b>no manager shown</b> (not confident enough). ${alts ? "Candidates: " + alts : esc(d.why || "")}`;
}

function ask(raw) {
  if (!S.comp) return;
  const q = raw.trim();
  if (!q) return;
  let m;
  if ((m = q.match(/^(?:who\s+(?:runs|leads|heads|owns|is\s+(?:the\s+)?head\s+of|is\s+in\s+charge\s+of))\s+(.+?)\??$/i))) {
    const f = findFunction(m[1]);
    if (!f) return answer(`<p>I couldn't match “${esc(m[1])}” to a function at this company.</p>`, q);
    const L = leaderOf(f);
    if (!L.length) return answer(`<p>No one in ${esc(flabel(f))} was found.</p>`, q);
    if (L.length > 1) return answer(`<p>${esc(flabel(f))} has ${L.length} equally senior people, so there's no single head: ${L.map((i) => plink(i)).join(", ")}.</p>`, q, L);
    const ch = chainOf(L[0]);
    return answer(`<p><b>${plink(L[0])}</b> · ${esc(S.comp.people[L[0]].t)} runs ${esc(flabel(f))}.</p>
      <p class="small">${ch.length ? "Reports into: " + ch.map((x) => plink(x.i)).join(" → ") : "Top of the org."}</p>`, q, L);
  }
  if ((m = q.match(/^who\s+does\s+(.+?)\s+report\s+to\??$/i)) || (m = q.match(/^(?:manager|boss)\s+of\s+(.+?)\??$/i))) {
    const ps = findPeople(m[1]);
    if (!ps.length) return answer(`<p>No one matching “${esc(m[1])}”.</p>`, q);
    return answer(ps.map((i) => `<p>${edgeSentence(i)}</p>`).join(""), q, ps);
  }
  if ((m = q.match(/^(?:who\s+is\s+(?:the\s+)?)?(?:economic\s+buyer|budget\s+holder|decision\s+maker)\s+(?:above|for|over)\s+(.+?)\??$/i))
    || (m = q.match(/^who\s+is\s+above\s+(.+?)\??$/i))) {
    const ps = findPeople(m[1]);
    if (!ps.length) return answer(`<p>No one matching “${esc(m[1])}”.</p>`, q);
    const out = ps.map((i) => {
      const b = buyerOf(i);
      return b ? `<p>Above ${plink(i)}, the nearest Director or more senior person is <b>${plink(b.i)}</b> (${esc(S.comp.people[b.i].t)}).
        Chain: ${chainOf(i).map((x) => plink(x.i)).join(" → ")}</p>`
        : `<p>${plink(i)}: the chain above stops before reaching a Director or above. ${edgeSentence(i)}</p>`;
    });
    return answer(out.join(""), q, ps.map((i) => (buyerOf(i) || { i }).i));
  }
  if ((m = q.match(/^who\s+reports\s+to\s+(.+?)\??$/i))) {
    const ps = findPeople(m[1]);
    if (!ps.length) return answer(`<p>No one matching “${esc(m[1])}”.</p>`, q);
    return answer(ps.map((i) => `<p>${plink(i)} has ${S.children[i].length} direct report(s): ${S.children[i].slice(0, 25).map((k) => plink(k)).join(", ") || "none shown"}</p>`).join(""), q, ps);
  }
  const ps = findPeople(q);
  if (ps.length) return answer(ps.map((i) => `<p>${edgeSentence(i)}</p>`).join(""), q, ps);
  answer(`<p>Try: <i>who runs the data team?</i> · <i>who does the Head of Security report to?</i> · <i>economic buyer above &lt;name&gt;</i> · <i>who reports to the CFO?</i></p>`, q);
}

function renderSuggestions() {
  const P = S.comp.people;
  const sugg = [];
  const fs = new Set(P.map((p) => p.f));
  if (fs.has("data")) sugg.push("who runs the data team?");
  else if (fs.has("engineering")) sugg.push("who runs engineering?");
  else { const f = [...fs].find((x) => x && x !== "exec_office"); if (f) sugg.push(`who runs ${FUNC_SYN[f] ? FUNC_SYN[f][0] : f}?`); }
  const sec = P.find((p) => /security|ciso/i.test(p.t) && p.r != null && p.r <= 3);
  if (sec) sugg.push(`who does the ${sec.t} report to?`);
  const ic = P.findIndex((p, i) => p.r >= 6 && S.E.parent[i] != null && /account executive|engineer|manager|consultant/i.test(p.t));
  if (ic >= 0) sugg.push(`economic buyer above ${P[ic].n}`);
  if (P.some((p) => /chief financial officer|cfo/i.test(p.t))) sugg.push("who reports to the CFO?");
  $("#suggest").innerHTML = sugg.map((s) => `<button>${esc(s)}</button>`).join("");
  $("#suggest").querySelectorAll("button").forEach((b) => b.onclick = () => { $("#ask").value = b.textContent; ask(b.textContent); });
}

/* ------------------------------------------------------------------ evaluation view */
async function loadMetrics() {
  if (!S.metrics) S.metrics = await fetch("data/metrics.json").then((r) => r.json());
  return S.metrics;
}

function card(v, l, s) { return `<div class="card"><div class="v">${v}</div><div class="l">${l}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`; }

function curveChart(series) {
  const W = 520, H = 300, m = { l: 46, r: 14, t: 12, b: 40 };
  const x = d3.scaleLinear().domain([0, 1]).range([m.l, W - m.r]);
  const y = d3.scaleLinear().domain([0.5, 1]).range([H - m.b, m.t]);
  const svg = d3.create("svg").attr("viewBox", `0 0 ${W} ${H}`);
  svg.append("g").attr("class", "grid").selectAll("line").data(y.ticks(5)).join("line")
    .attr("x1", m.l).attr("x2", W - m.r).attr("y1", y).attr("y2", y);
  svg.append("g").attr("class", "axis").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(5).tickFormat(d3.format(".0%")));
  svg.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(d3.format(".0%")));
  svg.append("text").attr("class", "lbl").attr("x", (W + m.l) / 2).attr("y", H - 6).attr("text-anchor", "middle").text("share of people with a true manager who get a correct line");
  svg.append("text").attr("class", "lbl").attr("transform", `translate(12,${(H - m.b) / 2}) rotate(-90)`).attr("text-anchor", "middle").text("lines that are correct");
  series.forEach((s) => {
    const pts = s.data.filter((d) => d.edge_precision != null);
    svg.append("path").attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2)
      .attr("d", d3.line().x((d) => x(d.lineage_coverage)).y((d) => y(d.edge_precision))(pts));
    svg.append("g").selectAll("circle").data(pts).join("circle").attr("r", 3.2).attr("fill", s.color)
      .attr("cx", (d) => x(d.lineage_coverage)).attr("cy", (d) => y(d.edge_precision))
      .append("title").text((d) => `threshold ${d.threshold}: ${pct(d.edge_precision, 1)} correct, ${pct(d.lineage_coverage, 1)} of people placed`);
    svg.append("g").selectAll("text").data(pts.filter((d, i) => i % 2 === 0)).join("text").attr("class", "lbl")
      .attr("x", (d) => x(d.lineage_coverage) + 5).attr("y", (d) => y(d.edge_precision) - 5).text((d) => d.threshold);
  });
  const lg = svg.append("g").attr("transform", `translate(${m.l + 10},${H - m.b - 14 - 16 * series.length})`);
  series.forEach((s, i) => {
    lg.append("rect").attr("x", 0).attr("y", i * 16).attr("width", 12).attr("height", 3).attr("fill", s.color);
    lg.append("text").attr("class", "lbl").attr("x", 18).attr("y", i * 16 + 5).text(s.name);
  });
  return svg.node().outerHTML;
}

function reliabilityChart(series) {
  const W = 520, H = 300, m = { l: 46, r: 14, t: 12, b: 40 };
  const x = d3.scaleLinear().domain([0, 1]).range([m.l, W - m.r]);
  const y = d3.scaleLinear().domain([0, 1]).range([H - m.b, m.t]);
  const svg = d3.create("svg").attr("viewBox", `0 0 ${W} ${H}`);
  svg.append("g").attr("class", "grid").selectAll("line").data(y.ticks(5)).join("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y).attr("y2", y);
  svg.append("line").attr("x1", x(0)).attr("y1", y(0)).attr("x2", x(1)).attr("y2", y(1)).attr("stroke", "var(--muted)").attr("stroke-dasharray", "4 4");
  svg.append("g").attr("class", "axis").attr("transform", `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(5).tickFormat(d3.format(".0%")));
  svg.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(d3.format(".0%")));
  svg.append("text").attr("class", "lbl").attr("x", (W + m.l) / 2).attr("y", H - 6).attr("text-anchor", "middle").text("stated confidence");
  svg.append("text").attr("class", "lbl").attr("transform", `translate(12,${(H - m.b) / 2}) rotate(-90)`).attr("text-anchor", "middle").text("how often it was right");
  series.forEach((s) => {
    const pts = s.data;
    svg.append("path").attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2)
      .attr("d", d3.line().x((d) => x(d.mean_conf)).y((d) => y(d.accuracy))(pts));
    svg.append("g").selectAll("circle").data(pts).join("circle").attr("fill", s.color)
      .attr("r", (d) => Math.max(2.5, Math.min(8, Math.sqrt(d.n) / 6)))
      .attr("cx", (d) => x(d.mean_conf)).attr("cy", (d) => y(d.accuracy))
      .append("title").text((d) => `${d.n} edges, said ${pct(d.mean_conf)} → right ${pct(d.accuracy)}`);
  });
  const lg = svg.append("g").attr("transform", `translate(${m.l + 10},${m.t + 6})`);
  series.forEach((s, i) => {
    lg.append("rect").attr("x", 0).attr("y", i * 16).attr("width", 12).attr("height", 3).attr("fill", s.color);
    lg.append("text").attr("class", "lbl").attr("x", 18).attr("y", i * 16 + 5).text(s.name);
  });
  return svg.node().outerHTML;
}

function sumRow(name, s, hl) {
  return `<tr class="${hl ? "hl" : ""}"><td>${esc(name)}</td><td>${s.records.toLocaleString()}</td><td>${pct(s.edge_precision, 1)}</td>
    <td>${pct(s.direct_precision, 1)}</td><td>${pct(s.exact_coverage, 1)}</td><td>${pct(s.lineage_coverage, 1)}</td><td>${s.wrong_per_100_people?.toFixed(1)}</td></tr>`;
}
const SUMHEAD = `<tr><th></th><th>records</th><th>lines correct</th><th>direct exact</th><th>exact manager found</th><th>correct line (any level)</th><th>wrong lines / 100 people</th></tr>`;

async function renderEval() {
  const M = await loadMetrics();
  if (S.real === undefined) S.real = await fetch("data/real_holdout.json").then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const R = S.real;
  const T = M.test, St = M.stress, s = T.summary, ss = St.summary;
  const b = M.baselines;
  const br = (dim, rep) => `<table class="t">${SUMHEAD}${Object.entries(rep.breakdowns[dim]).sort((a, c) => c[1].records - a[1].records)
    .map(([g, v]) => sumRow(g, v)).join("")}</table>`;
  const abl = M.ablations ? `<h2>Ablations: what each signal is worth</h2>
    <p class="note">Each row retrains and recalibrates the model without one group of signals, then scores it on the same test companies.</p>
    <table class="t">${SUMHEAD}${sumRow("full model", s, true)}${Object.entries(M.ablations).map(([k, v]) => sumRow(k.replaceAll("_", " "), v)).join("")}</table>` : "";
  const st = T.stages;
  $("#evalview").innerHTML = `<div class="wrap">
    <h1>How well it works</h1>
    <p>There's no real labelled org-chart data, so the generator first builds a <b>true</b> reporting tree for every company and then
    produces the messy records the platform would actually see. The truth never reaches the inference engine. The model is fit on
    ${M.split.fit} companies and calibrated on ${M.split.calibrate} others; every number below comes from the <b>${M.split.test} held-out test companies</b>
    or from a separate <b>stress set</b> of 120 companies with twice the noise, lower coverage and different reporting habits.</p>
    <div class="cards">
      ${card(pct(s.edge_precision, 1), "of lines shown are correct", T.ci95 ? `95% CI ${pct(T.ci95.edge_precision[0], 1)}–${pct(T.ci95.edge_precision[1], 1)} (company bootstrap)` : "held-out test")}
      ${card(pct(s.direct_precision, 1), "direct lines are the exact manager", `${s.direct_edges.toLocaleString()} direct lines`)}
      ${card(pct(s.exact_coverage, 1), "of people get their exact manager", "among people whose manager is in the data")}
      ${card(pct(s.lineage_coverage, 1), "get a correct line at some level", T.ci95 ? `exact or skip-level · CI ${pct(T.ci95.lineage_coverage[0])}–${pct(T.ci95.lineage_coverage[1])}` : "exact, or a correct skip-level")}
      ${card(s.wrong_per_100_people.toFixed(1), "wrong lines per 100 people", `best simple baseline: ${b.function_head.wrong_per_100_people.toFixed(1)}`)}
      ${card(pct(T.ece_direct, 1), "calibration error (ECE)", "stated confidence vs how often it was right")}
    </div>
    <div class="grid2">
      <div class="panelbox"><b>Accuracy vs coverage</b><div class="note">Each point is a confidence threshold, the same one as the slider in the chart view. Raising it shows fewer lines, and more of them are right.</div>
        <div class="chart">${curveChart([{ name: "test", color: "var(--accent)", data: T.curve }, { name: "stress (shifted)", color: "var(--warn)", data: St.curve }])}</div></div>
      <div class="panelbox"><b>Is the confidence honest?</b><div class="note">Calibration of direct lines: if it says 80%, it should be right about 80% of the time. On the dashed line means perfect.</div>
        <div class="chart">${reliabilityChart([{ name: "test", color: "var(--accent)", data: T.calibration_direct }, { name: "stress (shifted)", color: "var(--warn)", data: St.calibration_direct }])}</div></div>
    </div>
    <h2>Against simple baselines (test companies)</h2>
    <p class="note">Baselines always guess. "Always guess" is our model with abstention turned off, which isolates what leaving a line blank buys.</p>
    <table class="t">${SUMHEAD}
      ${sumRow("Our model (operating point)", b.ours, true)}
      ${sumRow("Our model, always guess", b.ours_always_guess)}
      ${sumRow("Baseline: most senior person in the function", b.function_head)}
      ${sumRow("Baseline: nearest more-senior person in the function", b.nearest_senior)}
      ${sumRow("Stress set: our model", ss)}
      ${St.breakdowns.noise_tag.dialect ? sumRow("Stress set: titles in unseen phrasing", St.breakdowns.noise_tag.dialect) : ""}
    </table>
    ${M.timing ? `<h2>Tiered processing and cost</h2>
    <p class="note">Tier 1 (rules: parsing, dedupe, exclusions) runs on every record; tier 2 (ranker, chain of command, confidence) on every
    person; an LLM is only worth calling for the titles tier 1 can't read.</p>
    <table class="t"><tr><th>stage</th><th>records</th><th>seconds</th><th>records / second</th></tr>
      ${["main", "stress"].filter((k) => M.timing[k] && M.timing[k].tier1_parse_dedupe_s).map((k) => { const t = M.timing[k];
        return `<tr><td>${k}: tier 1 parse + dedupe</td><td>${t.records.toLocaleString()}</td><td>${t.tier1_parse_dedupe_s}</td><td>${Math.round(t.records / t.tier1_parse_dedupe_s).toLocaleString()}</td></tr>`; }).join("")}
      ${["test", "stress"].filter((k) => M.timing[k] && M.timing[k].tier2_rank_decide_s).map((k) => { const t = M.timing[k];
        return `<tr><td>${k}: tier 2 rank + decide</td><td>${t.records_scored.toLocaleString()}</td><td>${t.tier2_rank_decide_s}</td><td>${Math.round(t.records_scored / t.tier2_rank_decide_s).toLocaleString()}</td></tr>`; }).join("")}
    </table>
    ${M.tiers ? `<p class="note">${pct(M.tiers.share_needing_llm, 1)} of records have a title tier 1 can't read confidently: ${M.tiers.unique_strings.toLocaleString()} unique strings,
    about $${M.tiers.est_cost_usd.toFixed(2)} to send all of them to ${esc(M.tiers.model)} once (answers are cached and reused).</p>` : ""}` : ""}
    ${R ? `<h2>Real-data hold-out</h2>
    <p class="note">AdventureWorks is Microsoft's sample company (fictional
    people, but a structure someone else designed). The UK files are real senior civil-service posts from data.gov.uk, with their
    real "reports to" posts. ${esc(R.note || "")}</p>
    <table class="t">${SUMHEAD}${R.rows.map(([name, v]) => sumRow(name, v)).join("")}</table>` : ""}
    <h2>Questions sales actually asks</h2>
    <div class="cards">
      ${card(pct(T.function_leader.precision, 1), "“who runs the X team?” answered correctly", `answered ${pct(T.function_leader.answer_rate)} of ${T.function_leader.questions} questions`)}
      ${card(pct(T.economic_buyer.valid_senior_precision, 1), "economic buyer above an IC is a true Director+ in their line", `answered for ${pct(T.economic_buyer.answer_rate)} of ICs · the nearest one exactly: ${pct(T.economic_buyer.precision)}`)}
      ${card(pct(St.function_leader.precision, 1), "“who runs X” on the stress set", `answered ${pct(St.function_leader.answer_rate)}`)}
      ${card(pct(St.economic_buyer.valid_senior_precision, 1), "economic buyer on the stress set", `answered ${pct(St.economic_buyer.answer_rate)}`)}
    </div>
    <h2>Pipeline stages</h2>
    <table class="t"><tr><th>stage</th><th>metric</th><th>test</th><th>stress</th></tr>
      <tr><td>Title parsing</td><td>function correct</td><td>${pct(st.function_accuracy, 1)}</td><td>${pct(St.stages.function_accuracy, 1)}</td></tr>
      <tr><td>Title parsing</td><td>manager parsed as more senior than report</td><td>${pct(st.rank_order_accuracy, 1)}</td><td>${pct(St.stages.rank_order_accuracy, 1)}</td></tr>
      <tr><td>Candidate generation</td><td>true manager among candidates</td><td>${pct(st.candidate_recall, 1)}</td><td>${pct(St.stages.candidate_recall, 1)}</td></tr>
      <tr><td>Dedupe</td><td>precision / recall</td><td>${pct(st.dedupe_precision, 1)} / ${pct(st.dedupe_recall, 1)}</td><td>${pct(St.stages.dedupe_precision, 1)} / ${pct(St.stages.dedupe_recall, 1)}</td></tr>
      <tr><td>Board / ex-employee exclusion</td><td>precision / recall</td><td>${pct(st.exclusion_precision, 1)} / ${pct(st.exclusion_recall, 1)}</td><td>${pct(St.stages.exclusion_precision, 1)} / ${pct(St.stages.exclusion_recall, 1)}</td></tr>
    </table>
    ${abl}
    <h2>Where it breaks</h2>
    <div class="grid2">
      <div><b>By true level</b>${br("true_level", T)}</div>
      <div><b>By industry</b>${br("industry", T)}</div>
    </div>
    <h2>By noise in the record</h2>
    <p class="note">Each record carries the noise the generator injected (hidden from the engine), so errors can be traced to their cause.</p>
    ${br("noise_tag", T)}
    <h2>By company size</h2>${br("company_size", T)}
    <p class="note" style="margin-top:24px">Operating point: direct lines need ≥ ${M.thresholds.direct} calibrated confidence and reports-up-through lines ≥ ${M.thresholds.indirect}. Both were
    chosen on the calibration companies to reach ${pct(M.thresholds.target_precision)} precision. Generated ${esc(M.generated)}.</p>
  </div>`;
}

function renderAbout() {
  $("#aboutview").innerHTML = `<div class="wrap">
  <h1>Approach</h1>
  <p>The full write-up, generator and code are in the repository README. In short:</p>
  <h2>1 · Generate a truth, then hide it</h2>
  <p>Each of the 520 companies (10 industries, 9 countries, 108–968 observed people, 113k records) gets a real reporting tree first:
  CEO → executives and function heads (with deliberately ambiguous lines, e.g. Security under the CTO, CIO or CEO) → VPs, directors,
  managers and leads → ICs, each with a canonical title, team, office and start date. Then an <i>observation channel</i> produces the
  records a vendor actually sees. Only 70–95% of people are observed, so true managers go missing. Titles are abbreviated, misspelled,
  vanity-titled ("Code Wizard"), stuffed with "| AWS | Ex-Atlassian", translated (Vietnamese, Bahasa, Japanese) or empty. Fields go
  missing, second sources create duplicates, and ex-employees and board members turn up in the list. Industry-specific title ladders
  are built in: a bank VP is a mid-level manager or even a senior IC, a consulting Partner runs a practice, "CRO" means revenue in a SaaS company and risk in a bank,
  and an "Account Manager" manages no one.</p>
  <h2>2 · Infer cheaply first, model only where it earns its place</h2>
  <ul>
    <li><b>Deterministic parsing</b>: level (CEO to intern), function and open-vocabulary team words from each title, with abbreviation expansion,
    typo repair, translation, and industry-aware readings. Free-text headlines are mined for present-tense hints ("reporting to the CTO")
    while past-tense ones are ignored ("previously … reported to").</li>
    <li><b>Resolution</b>: duplicate records are merged, and board members, advisors and ex-employees are excluded.</li>
    <li><b>Ranking</b>: for every person, every plausible more-senior colleague is scored by a conditional-logit model over around 55 interpretable
    signals (same function, team-word overlap, nobody in between, same office or region, tenure, headline evidence, learned
    function-to-function reporting priors). The scores are normalised across that person's candidates.</li>
    <li><b>Calibration and abstention</b>: isotonic calibration on companies the model never trained on. A <i>direct</i> line is drawn only
    above the operating threshold. Otherwise, if the likely managers all sit under one person, the engine draws a dashed
    <i>reports up through</i> line to the deepest such person. Otherwise it leaves the line out and lists the candidates.</li>
  </ul>
  <h2>3 · Measure it like a product</h2>
  <p>Precision of the lines shown, coverage, wrong lines per 100 people, calibration, task-level accuracy ("who runs data?",
  economic buyer), stage-by-stage diagnostics, baselines, ablations, and a distribution-shifted stress set. See <a class="linkish" href="#eval">How well it works</a>.</p>
  </div>`;
}

boot();
