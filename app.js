// Job Radar dashboard: reads data/jobs.json (refreshed daily by a GitHub Action) plus optional local email-alert jobs.
(function () {
  "use strict";
  const KEY = "jobradar.v1";
  const $ = (id) => document.getElementById(id);
  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") e.className = v; else if (k === "style") e.style.cssText = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
    return e;
  };
  const safeUrl = (u) => (/^https:\/\//i.test(u || "") ? u : "#");
  const ago = (iso) => { if (!iso) return "date not given"; const d = Math.floor((Date.now() - new Date(iso)) / 864e5); return d <= 0 ? "today" : d === 1 ? "yesterday" : `${d} days ago`; };
  const STAGES = ["Saved", "Applied", "Referral asked", "Interviewing", "Offer", "Closed"];

  let st = { saved: {}, hidden: [], lastVisit: null, local: [] };
  try { const raw = localStorage.getItem(KEY); if (raw) st = Object.assign(st, JSON.parse(raw)); } catch (e) {}
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {} };
  const prevVisit = st.lastVisit; st.lastVisit = new Date().toISOString(); save();

  let data = { meta: {}, jobs: [] };
  const all = () => data.jobs.concat(st.local || []);
  const isNew = (j) => (prevVisit ? (j.first_seen || "") > prevVisit.slice(0, 10) || (j.first_seen || "") === new Date().toISOString().slice(0, 10) && j.new : j.new);

  function ringColor(s) { return s >= 80 ? "background:var(--ok-soft);color:var(--ok)" : s >= 65 ? "background:var(--accent-soft);color:var(--accent)" : "background:var(--soft);color:var(--muted)"; }

  function card(j) {
    const saved = !!st.saved[j.id], hidden = st.hidden.includes(j.id);
    return el("article", { class: "job" + (hidden ? " hidden" : "") },
      el("div", { class: "ring", style: ringColor(j.score), title: "Match score" }, j.score),
      el("div", {}, el("h3", {}, el("a", { href: safeUrl(j.url), target: "_blank", rel: "noopener" }, j.title)),
        el("div", { class: "co" }, `${j.company} · ${j.location || "location not given"}${j.other_locations ? ` (also ${j.other_locations.join(", ")})` : ""} · ${ago(j.posted)} · ${j.source}`),
        el("div", { class: "why" }, isNew(j) ? el("span", { class: "pill warn" }, "New") : null, ...(j.why || []).filter((w) => !/^Mentions/.test(w)).map((w) => el("span", { class: "pill" }, w))),
        ...(j.why || []).filter((w) => /^Mentions/.test(w)).map((w) => el("div", { class: "small", style: "color:var(--accent);margin-top:6px" }, w)),
        j.snippet ? el("div", { class: "snip" }, j.snippet.slice(0, 220) + (j.snippet.length > 220 ? "…" : "")) : null),
      el("div", { class: "acts" },
        el("button", { class: "btn", "aria-pressed": saved, onclick: () => { saved ? delete st.saved[j.id] : (st.saved[j.id] = { stage: "Saved", at: new Date().toISOString().slice(0, 10), job: { title: j.title, company: j.company, url: j.url, score: j.score } }); save(); render(); } }, saved ? "★ Saved" : "☆ Save"),
        el("button", { class: "btn", onclick: () => { hidden ? (st.hidden = st.hidden.filter((x) => x !== j.id)) : st.hidden.push(j.id); save(); render(); } }, hidden ? "Unhide" : "Hide"),
        el("a", { class: "btn", href: safeUrl(j.url), target: "_blank", rel: "noopener", style: "text-decoration:none;text-align:center" }, "Open")));
  }

  function filtered() {
    const min = +$("minScore").value, co = $("company").value, q = $("q").value.toLowerCase().trim(), nu = $("newOnly").checked, sh = $("showHidden").checked;
    let out = all().filter((j) => j.score >= min && (!co || j.company === co) && (!q || `${j.title} ${j.company} ${j.location} ${j.snippet || ""} ${(j.why || []).join(" ")}`.toLowerCase().includes(q)) && (!nu || isNew(j)) && (sh || !st.hidden.includes(j.id)));
    out.sort($("sort").value === "new" ? (a, b) => (b.posted || "").localeCompare(a.posted || "") : (a, b) => b.score - a.score || (b.posted || "").localeCompare(a.posted || ""));
    return out;
  }

  function render() {
    const jobs = all(), out = filtered();
    $("minOut").textContent = $("minScore").value;
    const k = (b, s) => el("div", { class: "card kpi" }, el("b", {}, b), el("span", {}, s));
    const boards = data.meta.companies || [];
    $("kpis").replaceChildren(k(jobs.length, "matching product roles"), k(jobs.filter(isNew).length, prevVisit ? "new since your last visit" : "new in the latest run"), k(jobs.filter((j) => j.score >= 80).length, "strong matches (80+)"), k(`${boards.filter((b) => b.ok).length}/${boards.length}`, "job boards read OK"));
    $("count").textContent = `${out.length} role${out.length === 1 ? "" : "s"}`;
    $("list").replaceChildren(...(out.length ? out.map(card) : [el("p", { class: "empty" }, "No roles match. Lower the minimum score or clear the search.")]));
    const ids = Object.keys(st.saved); $("savedN").textContent = ids.length ? `(${ids.length})` : "";
    $("savedTable").replaceChildren(el("tr", {}, el("th", {}, "Role"), el("th", {}, "Company"), el("th", { class: "num" }, "Score"), el("th", {}, "Saved"), el("th", {}, "Stage")),
      ...(ids.length ? ids.map((id) => { const s = st.saved[id]; return el("tr", {}, el("td", {}, el("a", { href: safeUrl(s.job.url), target: "_blank", rel: "noopener" }, s.job.title)), el("td", {}, s.job.company), el("td", { class: "num" }, s.job.score), el("td", {}, s.at),
        el("td", {}, el("select", { style: "width:auto;padding:4px 8px", "aria-label": "Stage", onchange: (e) => { s.stage = e.target.value; save(); } }, ...STAGES.map((x) => el("option", { selected: x === s.stage || null }, x))))); }) : [el("tr", {}, el("td", { colspan: 5, class: "empty" }, "Save roles from the Roles tab to track them here."))]));
    $("genAt").textContent = data.meta.generated ? `Last refreshed ${new Date(data.meta.generated).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}${data.meta.sample ? " (sample data)" : ""}.` : "";
    $("boards").replaceChildren(el("tr", {}, el("th", {}, "Company"), el("th", {}, "Board"), el("th", {}, "Status"), el("th", { class: "num" }, "Open roles"), el("th", { class: "num" }, "Matches")),
      ...boards.map((b) => el("tr", {}, el("td", {}, b.company), el("td", {}, b.ats), el("td", {}, el("span", { class: "pill " + (b.ok ? "ok" : "warn") }, b.ok ? "OK" : "Failed")), el("td", { class: "num" }, b.ok ? b.postings : "–"), el("td", { class: "num" }, b.ok ? b.matched : el("span", { class: "small muted" }, b.error || "")))));
  }

  async function load() {
    for (const [path, isSample] of [["data/jobs.json", false], ["data/jobs.sample.json", true]]) {
      let sample = isSample;
      try {
        const r = await fetch(path + "?v=" + Date.now()); if (!r.ok) continue;
        data = await r.json();
        if (data.meta && data.meta.sample) sample = true;
        $("dataNote").hidden = !sample;
        if (sample) $("dataNote").textContent = "Showing sample roles from made-up companies. Real roles appear after the first daily refresh.";
        break;
      } catch (e) {}
    }
    if (!data.jobs.length && !(st.local || []).length) { $("dataNote").hidden = false; $("dataNote").textContent = "No job data yet. If you opened this file directly, serve the folder (python3 -m http.server) or use the live demo."; }
    const cos = [...new Set(all().map((j) => j.company))].sort();
    $("company").replaceChildren(el("option", { value: "" }, "All companies"), ...cos.map((c) => el("option", {}, c)));
    render();
  }

  ["minScore", "company", "q", "sort", "newOnly", "showHidden"].forEach((id) => $(id).addEventListener("input", render));
  document.querySelectorAll(".tabbtn").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".tabbtn").forEach((x) => x.setAttribute("aria-selected", x === b));
    document.querySelectorAll("main > section").forEach((s) => (s.hidden = s.id !== "v-" + b.dataset.v));
  }));
  $("localIn").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const d = JSON.parse(await f.text()); const have = new Set((st.local || []).map((j) => j.id)); st.local = (st.local || []).concat((d.jobs || []).filter((j) => !have.has(j.id))); save(); load(); }
    catch (err) { $("dataNote").hidden = false; $("dataNote").textContent = "That isn't a local-jobs.json file from radar/gmail_alerts.py."; }
  });
  $("csv").addEventListener("click", () => {
    const rows = [["score", "title", "company", "location", "posted", "source", "url"], ...filtered().map((j) => [j.score, j.title, j.company, j.location, (j.posted || "").slice(0, 10), j.source, j.url])];
    const csv = rows.map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = el("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: "job-radar.csv" }); document.body.append(a); a.click(); a.remove();
  });
  load();
})();
