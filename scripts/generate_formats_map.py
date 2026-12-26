#!/usr/bin/env python3
"""Generate a standalone interactive HTML conversion map from the live morph registry.

Outputs: docs/formats-map.html
Usage:   python scripts/generate_formats_map.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import morph.converters  # noqa: F401
from morph.engine import _worst_lossiness
from morph.registry import registry


def build_payload() -> dict:
    fmts_by_fam = registry.formats_by_family()
    # Map each format to its primary family (most common outgoing or first seen)
    fam_counts: dict[str, dict[str, int]] = {}
    for spec in registry.all_specs():
        fam_counts.setdefault(spec.src, {})
        fam_counts[spec.src][spec.family] = fam_counts[spec.src].get(spec.family, 0) + 1
    primary_family: dict[str, str] = {}
    all_fmts = sorted(registry.all_formats())
    for fmt in all_fmts:
        counts = fam_counts.get(fmt)
        if counts:
            primary_family[fmt] = max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]
        else:
            found = next((fam for fam, s in sorted(fmts_by_fam.items()) if fmt in s), "other")
            primary_family[fmt] = found

    edges = []
    for s in sorted(registry.all_specs(), key=lambda x: (x.src, x.dst, -x.priority, x.backend, x.intent)):
        edges.append({
            "src": s.src,
            "dst": s.dst,
            "backend": s.backend,
            "intent": s.intent,
            "family": s.family,
            "priority": s.priority,
            "lossiness": s.lossiness,
            "dep": s.requires_binary or "",
            "desc": s.description,
            "caveats": list(s.caveats),
            "options": [opt.flags[-1] for opt in s.options],
            "multi_output": s.multi_output,
        })

    # Precompute best reachable paths (compact) for instant browser UX
    # Format: reachable[src][dst] = [hops_count, worst_lossiness, [edge_idx...]]
    edge_index: dict[tuple[str, str, str, str], int] = {
        (e["src"], e["dst"], e["backend"], e["intent"]): idx
        for idx, e in enumerate(edges)
    }

    reachable: dict[str, dict[str, list]] = {}
    for src in all_fmts:
        targets = registry.reachable_targets(src)
        entry: dict[str, list] = {}
        for dst, path in sorted(targets.items()):
            idxs = [edge_index[(sp.src, sp.dst, sp.backend, sp.intent)] for sp in path]
            entry[dst] = [len(path), _worst_lossiness(path), idxs]
        reachable[src] = entry

    return {
        "formats": all_fmts,
        "primaryFamily": primary_family,
        "families": sorted({primary_family[f] for f in all_fmts}),
        "edges": edges,
        "reachable": reachable,
        "stats": {
            "formats": len(all_fmts),
            "primaryRoutes": len(registry._edges),
            "totalEdges": len(edges),
            "families": len(fmts_by_fam),
        },
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Morph — Interactive Format Conversion Map</title>
<style>
  :root {
    --bg: #0b0e14;
    --surface: #121722;
    --card: #171d2b;
    --border: #252e42;
    --text: #e6edf7;
    --muted: #8b9bb4;
    --accent: #38bdf8;
    --green: #34d399;
    --amber: #fbbf24;
    --orange: #fb923c;
    --red: #f87171;
    --violet: #a78bfa;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    line-height: 1.45;
  }
  header {
    padding: 20px 24px;
    border-bottom: 1px solid var(--border);
    background: linear-gradient(180deg, #111827 0%, var(--bg) 100%);
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: center;
    justify-content: space-between;
  }
  .brand h1 { margin: 0; font-size: 20px; letter-spacing: .3px; }
  .brand h1 span { color: var(--accent); }
  .brand p { margin: 4px 0 0; font-size: 13px; color: var(--muted); }
  .stats { display: flex; gap: 10px; flex-wrap: wrap; }
  .stat {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    color: var(--muted);
  }
  .stat strong { color: var(--text); font-family: var(--mono); margin-right: 4px; }
  .tabs {
    display: flex;
    gap: 8px;
    padding: 12px 24px;
    border-bottom: 1px solid var(--border);
    background: var(--surface);
    flex-wrap: wrap;
    align-items: center;
  }
  .tab-btn {
    background: transparent;
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: all .15s ease;
  }
  .tab-btn:hover { color: var(--text); border-color: var(--accent); }
  .tab-btn.active { background: rgba(56,189,248,.14); color: var(--accent); border-color: var(--accent); }
  .controls { margin-left: auto; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  input[type="search"], select {
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 6px 10px;
    font-size: 13px;
    font-family: var(--sans);
  }
  input[type="search"]:focus, select:focus { outline: none; border-color: var(--accent); }
  label.chk { font-size: 12px; color: var(--muted); display: inline-flex; gap: 5px; align-items: center; cursor: pointer; }
  main { padding: 20px 24px; max-width: 1520px; margin: 0 auto; }
  .panel { display: none; }
  .panel.active { display: block; }

  /* Explorer layout */
  .explorer {
    display: grid;
    grid-template-columns: 320px 1fr;
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 980px) { .explorer { grid-template-columns: 1fr; } }
  .box {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
  }
  .box-head {
    padding: 10px 14px;
    border-bottom: 1px solid var(--border);
    background: var(--card);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: .5px;
    text-transform: uppercase;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .fmt-groups { padding: 10px 12px; max-height: 70vh; overflow-y: auto; }
  .fam-block { margin-bottom: 12px; }
  .fam-title {
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: .4px;
    margin-bottom: 6px;
    display: flex;
    justify-content: space-between;
  }
  .chip-row { display: flex; flex-wrap: wrap; gap: 5px; }
  .chip {
    font-family: var(--mono);
    font-size: 11px;
    padding: 4px 8px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--text);
    cursor: pointer;
    transition: all .12s ease;
  }
  .chip:hover { border-color: var(--accent); transform: translateY(-1px); }
  .chip.selected { background: var(--accent); color: #05121d; border-color: var(--accent); font-weight: 700; }
  .chip.direct-lossless { border-color: rgba(52,211,153,.55); background: rgba(52,211,153,.10); color: #a7f3d0; }
  .chip.direct-lossy { border-color: rgba(251,191,36,.55); background: rgba(251,191,36,.10); color: #fde68a; }
  .chip.multi { border-color: rgba(56,189,248,.45); background: rgba(56,189,248,.08); color: #bae6fd; }
  .chip.dim { opacity: .28; }
  .chip.target-selected { outline: 2px solid #fff; outline-offset: 1px; }

  .right-stack { display: flex; flex-direction: column; gap: 16px; }
  .route-detail { padding: 16px; }
  .route-chain {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin: 10px 0 12px;
  }
  .node {
    font-family: var(--mono);
    font-weight: 700;
    font-size: 14px;
    padding: 6px 12px;
    border-radius: 8px;
    background: var(--card);
    border: 1px solid var(--accent);
  }
  .hop-pill {
    font-size: 11px;
    padding: 4px 8px;
    border-radius: 999px;
    background: var(--bg);
    border: 1px solid var(--border);
    color: var(--muted);
    font-family: var(--mono);
  }
  .cmd-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    background: #07090e;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 12px;
    font-family: var(--mono);
    font-size: 12px;
    color: var(--green);
    overflow-x: auto;
  }
  .copy-btn {
    margin-left: auto;
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 3px 9px;
    font-size: 11px;
    cursor: pointer;
    flex-shrink: 0;
  }
  .copy-btn:hover { border-color: var(--accent); }
  .badge {
    display: inline-block;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding: 2px 6px;
    border-radius: 5px;
    font-family: var(--mono);
  }
  .b-lossless { background: rgba(52,211,153,.16); color: var(--green); }
  .b-metadata_loss { background: rgba(251,191,36,.16); color: var(--amber); }
  .b-visual_loss { background: rgba(251,146,60,.16); color: var(--orange); }
  .b-structural_loss { background: rgba(248,113,113,.16); color: var(--red); }
  .b-intent { background: rgba(167,139,250,.16); color: var(--violet); }
  .b-dep { background: rgba(56,189,248,.12); color: var(--accent); }

  .legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 11px; color: var(--muted); }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: -1px; }

  .svg-wrap { padding: 8px; overflow-x: auto; text-align: center; background: #0d121c; }
  .alt-list { margin-top: 10px; display: flex; flex-direction: column; gap: 6px; }
  .alt-item {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 12px;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }

  /* Matrix */
  .matrix-wrap { overflow: auto; max-height: 74vh; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
  table.matrix { border-collapse: collapse; font-family: var(--mono); font-size: 10px; }
  table.matrix th, table.matrix td {
    border: 1px solid #1b2232;
    min-width: 24px;
    height: 24px;
    text-align: center;
    padding: 0;
  }
  table.matrix th.row-hdr {
    position: sticky;
    left: 0;
    background: var(--card);
    z-index: 2;
    padding: 0 6px;
    text-align: right;
    color: var(--text);
  }
  table.matrix thead th {
    position: sticky;
    top: 0;
    background: var(--card);
    z-index: 3;
    height: 62px;
    vertical-align: bottom;
    padding-bottom: 4px;
    color: var(--muted);
  }
  table.matrix thead th.corner { left: 0; z-index: 4; }
  table.matrix thead th span {
    writing-mode: vertical-rl;
    transform: rotate(180deg);
    display: inline-block;
  }
  td.cell-same { background: #1e293b; color: #475569; }
  td.cell-dl { background: rgba(52,211,153,.55); cursor: pointer; }
  td.cell-dy { background: rgba(251,191,36,.48); cursor: pointer; }
  td.cell-m2 { background: rgba(56,189,248,.34); cursor: pointer; }
  td.cell-m3 { background: rgba(167,139,250,.24); cursor: pointer; }
  td.cell-no { background: transparent; }

  /* Edges table */
  .table-wrap { overflow: auto; max-height: 74vh; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
  table.edges { width: 100%; border-collapse: collapse; font-size: 12px; }
  table.edges th {
    position: sticky;
    top: 0;
    background: var(--card);
    text-align: left;
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: .4px;
    color: var(--muted);
  }
  table.edges td { padding: 7px 10px; border-bottom: 1px solid #1b2232; vertical-align: top; }
  table.edges tr:hover td { background: rgba(56,189,248,.06); }
  code { font-family: var(--mono); }
  .note-muted { font-size: 12px; color: var(--muted); }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>🦋 <span>morph</span> — Format Conversion Map</h1>
    <p>Explore every direct conversion, multi-hop route, alternate backend, and intent across the entire registry.</p>
  </div>
  <div class="stats" id="stats"></div>
</header>

<div class="tabs">
  <button class="tab-btn active" data-tab="explorer">Route Explorer & Map</button>
  <button class="tab-btn" data-tab="matrix">From × To Matrix</button>
  <button class="tab-btn" data-tab="edges">All Direct Edges</button>
  <div class="controls">
    <input type="search" id="searchBox" placeholder="Search format or backend…" />
    <select id="familyFilter"><option value="">All families</option></select>
    <select id="intentFilter">
      <option value="">All intents</option>
      <option value="convert">convert</option>
      <option value="extract">extract</option>
      <option value="ocr">ocr</option>
      <option value="qr">qr</option>
      <option value="render">render</option>
      <option value="vectorize">vectorize</option>
    </select>
    <label class="chk"><input type="checkbox" id="directOnly" /> Direct only</label>
    <label class="chk"><input type="checkbox" id="losslessOnly" /> Lossless only</label>
  </div>
</div>

<main>
  <section id="panel-explorer" class="panel active">
    <div class="explorer">
      <div class="box">
        <div class="box-head"><span>1. Source Format</span><span id="srcCount"></span></div>
        <div class="fmt-groups" id="srcGroups"></div>
      </div>

      <div class="right-stack">
        <div class="box">
          <div class="box-head">
            <span>2. Reachable Targets from <code id="curSrcLabel">—</code></span>
            <div class="legend">
              <span><i style="background:rgba(52,211,153,.7)"></i>Direct lossless</span>
              <span><i style="background:rgba(251,191,36,.7)"></i>Direct lossy</span>
              <span><i style="background:rgba(56,189,248,.6)"></i>Multi-hop</span>
            </div>
          </div>
          <div class="fmt-groups" id="dstGroups" style="max-height:28vh;"></div>
        </div>

        <div class="box">
          <div class="box-head"><span>3. Route Details & Copyable Command</span><span id="routeBadge"></span></div>
          <div class="route-detail" id="routeDetail">
            <span class="note-muted">Click a source and target format to inspect the exact conversion route, alternates, caveats, and command.</span>
          </div>
        </div>

        <div class="box">
          <div class="box-head"><span>Direct Outgoing Graph for <code id="svgSrcLabel">—</code></span><span class="note-muted">click any target node</span></div>
          <div class="svg-wrap" id="svgWrap"></div>
        </div>
      </div>
    </div>
  </section>

  <section id="panel-matrix" class="panel">
    <div style="margin-bottom:10px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;align-items:center;">
      <div class="legend">
        <span><i style="background:rgba(52,211,153,.6)"></i>Direct lossless</span>
        <span><i style="background:rgba(251,191,36,.55)"></i>Direct lossy</span>
        <span><i style="background:rgba(56,189,248,.4)"></i>2-hop route</span>
        <span><i style="background:rgba(167,139,250,.3)"></i>3+ hop route</span>
      </div>
      <span class="note-muted">Click any colored cell to inspect the route in Explorer. Use the family filter above to zoom in.</span>
    </div>
    <div class="matrix-wrap" id="matrixWrap"></div>
  </section>

  <section id="panel-edges" class="panel">
    <div class="note-muted" id="edgeCount" style="margin-bottom:8px;"></div>
    <div class="table-wrap">
      <table class="edges">
        <thead>
          <tr><th>Source</th><th>Target</th><th>Backend</th><th>Intent</th><th>Quality</th><th>Prio</th><th>Requires</th><th>Options</th><th>Notes</th></tr>
        </thead>
        <tbody id="edgesBody"></tbody>
      </table>
    </div>
  </section>
</main>

<script id="morph-data" type="application/json">__MORPH_DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById("morph-data").textContent);

const FAM_COLORS = {
  document: "#38bdf8",
  audio: "#34d399",
  video: "#c084fc",
  image: "#fbbf24",
  ocr: "#f472b6",
  data: "#60a5fa",
  archive: "#fb923c",
  font: "#2dd4bf",
  ebook: "#a3e635",
  subtitle: "#fcd34d",
  "3d_model": "#93c5fd",
  web: "#22d3ee",
};

const directByPair = new Map();
for (const e of DATA.edges) {
  const k = e.src + "->" + e.dst;
  if (!directByPair.has(k)) directByPair.set(k, []);
  directByPair.get(k).push(e);
}

let state = {
  tab: "explorer",
  src: DATA.formats.includes("png") ? "png" : DATA.formats[0],
  dst: "txt",
  search: "",
  family: "",
  intent: "",
  directOnly: false,
  losslessOnly: false,
};

// Stats header
document.getElementById("stats").innerHTML = `
  <div class="stat"><strong>${DATA.stats.formats}</strong>formats</div>
  <div class="stat"><strong>${DATA.stats.primaryRoutes}</strong>primary routes</div>
  <div class="stat"><strong>${DATA.stats.totalEdges}</strong>total edges (incl. alternates)</div>
  <div class="stat"><strong>${DATA.stats.families}</strong>families</div>
`;

// Populate family filter
const famSel = document.getElementById("familyFilter");
for (const f of DATA.families) {
  const opt = document.createElement("option");
  opt.value = f; opt.textContent = f;
  famSel.appendChild(opt);
}

// Wire tabs & filters
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    state.tab = btn.dataset.tab;
    document.getElementById("panel-" + state.tab).classList.add("active");
    render();
  });
});
document.getElementById("searchBox").addEventListener("input", e => { state.search = e.target.value.trim().toLowerCase().replace(/^\./, ""); render(); });
document.getElementById("familyFilter").addEventListener("change", e => { state.family = e.target.value; render(); });
document.getElementById("intentFilter").addEventListener("change", e => { state.intent = e.target.value; render(); });
document.getElementById("directOnly").addEventListener("change", e => { state.directOnly = e.target.checked; render(); });
document.getElementById("losslessOnly").addEventListener("change", e => { state.losslessOnly = e.target.checked; render(); });

function groupFormats(fmts) {
  const g = {};
  for (const f of fmts) {
    const fam = DATA.primaryFamily[f] || "other";
    if (!g[fam]) g[fam] = [];
    g[fam].push(f);
  }
  return g;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function filteredFormats() {
  return DATA.formats.filter(f => {
    if (state.family && DATA.primaryFamily[f] !== state.family) return false;
    if (state.search) {
      if (f.includes(state.search)) return true;
      const out = DATA.reachable[f] || {};
      return Object.values(out).some(info => info[2].some(idx => DATA.edges[idx].backend.toLowerCase().includes(state.search)));
    }
    return true;
  });
}

function renderExplorer() {
  const srcList = filteredFormats();
  document.getElementById("srcCount").textContent = `${srcList.length} shown`;
  const srcGroupsEl = document.getElementById("srcGroups");
  srcGroupsEl.innerHTML = "";
  const sg = groupFormats(srcList);
  for (const fam of Object.keys(sg).sort()) {
    const block = document.createElement("div");
    block.className = "fam-block";
    const col = FAM_COLORS[fam] || "#94a3b8";
    block.innerHTML = `<div class="fam-title" style="color:${col}"><span>${fam}</span><span>${sg[fam].length}</span></div>`;
    const row = document.createElement("div");
    row.className = "chip-row";
    for (const fmt of sg[fam]) {
      const btn = document.createElement("button");
      btn.className = "chip" + (fmt === state.src ? " selected" : "");
      btn.textContent = "." + fmt;
      btn.onclick = () => {
        state.src = fmt;
        const reach = DATA.reachable[fmt] || {};
        if (!reach[state.dst]) {
          const firstDirect = Object.keys(reach).find(t => reach[t][0] === 1);
          state.dst = firstDirect || Object.keys(reach)[0] || "";
        }
        render();
      };
      row.appendChild(btn);
    }
    block.appendChild(row);
    srcGroupsEl.appendChild(block);
  }

  // Targets
  document.getElementById("curSrcLabel").textContent = "." + state.src;
  const dstGroupsEl = document.getElementById("dstGroups");
  dstGroupsEl.innerHTML = "";
  const reach = DATA.reachable[state.src] || {};
  const targetFmts = Object.keys(reach).filter(t => {
    const [hops, loss, idxs] = reach[t];
    if (state.directOnly && hops !== 1) return false;
    if (state.losslessOnly && loss !== "lossless") return false;
    if (state.intent && !idxs.some(i => DATA.edges[i].intent === state.intent)) return false;
    return true;
  });

  if (!targetFmts.length) {
    dstGroupsEl.innerHTML = `<span class="note-muted">No matching outgoing routes from .${escapeHtml(state.src)} with current filters.</span>`;
  } else {
    const dg = groupFormats(targetFmts);
    for (const fam of Object.keys(dg).sort()) {
      const block = document.createElement("div");
      block.className = "fam-block";
      const col = FAM_COLORS[fam] || "#94a3b8";
      block.innerHTML = `<div class="fam-title" style="color:${col}"><span>${fam}</span><span>${dg[fam].length}</span></div>`;
      const row = document.createElement("div");
      row.className = "chip-row";
      for (const t of dg[fam]) {
        const [hops, loss] = reach[t];
        const cls = hops === 1 ? (loss === "lossless" ? "direct-lossless" : "direct-lossy") : "multi";
        const btn = document.createElement("button");
        btn.className = `chip ${cls}` + (t === state.dst ? " target-selected" : "");
        btn.textContent = `.${t}${hops > 1 ? ` (${hops}h)` : ""}`;
        btn.onclick = () => { state.dst = t; renderRouteDetail(); renderSvg(); highlightTarget(t); };
        row.appendChild(btn);
      }
      block.appendChild(row);
      dstGroupsEl.appendChild(block);
    }
  }

  renderRouteDetail();
  renderSvg();
}

function highlightTarget(t) {
  document.querySelectorAll("#dstGroups .chip").forEach(c => {
    c.classList.toggle("target-selected", c.textContent.replace(/\s*\(\dh\)$/, "") === "." + t);
  });
}

function renderRouteDetail() {
  const el = document.getElementById("routeDetail");
  const badgeEl = document.getElementById("routeBadge");
  const reach = DATA.reachable[state.src] || {};
  const info = state.dst ? reach[state.dst] : null;
  if (!info) {
    badgeEl.textContent = "";
    el.innerHTML = `<span class="note-muted">No route from <code>.${escapeHtml(state.src)}</code> to <code>.${escapeHtml(state.dst || "?")}</code>.</span>`;
    return;
  }
  const [hops, loss, idxs] = info;
  const stepEdges = idxs.map(i => DATA.edges[i]);
  badgeEl.innerHTML = `<span class="badge b-${loss}">${loss.replace("_", " ")}</span>`;

  let chainHtml = `<div class="route-chain"><span class="node">.${escapeHtml(state.src)}</span>`;
  const deps = new Set();
  const caveats = new Set();
  const opts = new Set();
  for (const e of stepEdges) {
    if (e.dep) deps.add(e.dep);
    for (const c of e.caveats) caveats.add(c);
    for (const o of e.options) opts.add(o);
    const intentTag = e.intent !== "convert" ? ` · ${e.intent}` : "";
    chainHtml += `<span class="hop-pill">${escapeHtml(e.backend)}${escapeHtml(intentTag)}</span><span style="color:var(--muted)">→</span><span class="node">.${escapeHtml(e.dst)}</span>`;
  }
  chainHtml += `</div>`;

  const primary = stepEdges[0];
  const cmdFlags = [];
  if (hops === 1 && primary.intent !== "convert") cmdFlags.push(`--intent ${primary.intent}`);
  const cmd = `morph input.${state.src} output.${state.dst}${cmdFlags.length ? " " + cmdFlags.join(" ") : ""}`;

  let metaHtml = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">`;
  metaHtml += `<span class="badge b-dep">${hops === 1 ? "direct" : hops + " hops"}</span>`;
  for (const d of deps) metaHtml += `<span class="badge b-dep">requires: ${escapeHtml(d)}</span>`;
  if (stepEdges.some(e => e.multi_output)) metaHtml += `<span class="badge b-metadata_loss">multi-output</span>`;
  metaHtml += `</div>`;

  if (caveats.size) {
    metaHtml += `<div style="font-size:12px;color:var(--amber);margin-bottom:8px;">⚠ ${[...caveats].map(escapeHtml).join(" · ")}</div>`;
  }
  if (opts.size) {
    metaHtml += `<div style="font-size:12px;color:var(--muted);margin-bottom:10px;">Options: ${[...opts].slice(0, 12).map(o => `<code>${escapeHtml(o)}</code>`).join(" ")}${opts.size > 12 ? ` (+${opts.size - 12} more)` : ""}</div>`;
  }

  let cmdHtml = `<div class="cmd-bar"><code>${escapeHtml(cmd)}</code><button class="copy-btn" id="copyCmdBtn">Copy</button></div>`;

  // Alternates for direct pair
  const alts = (directByPair.get(state.src + "->" + state.dst) || []);
  let altHtml = "";
  if (alts.length > 1) {
    altHtml = `<div class="alt-list"><div class="note-muted" style="font-weight:700;margin-top:4px;">Alternate direct backends / intents (${alts.length}):</div>`;
    for (const a of alts) {
      altHtml += `<div class="alt-item">
        <code>${escapeHtml(a.backend)}</code>
        <span class="badge b-intent">${escapeHtml(a.intent)}</span>
        <span class="badge b-${a.lossiness}">${a.lossiness.replace("_", " ")}</span>
        <span class="note-muted">prio ${a.priority}</span>
        ${a.dep ? `<span class="badge b-dep">req: ${escapeHtml(a.dep)}</span>` : ""}
        <code style="margin-left:auto;color:var(--green)">morph in.${state.src} out.${state.dst} --backend ${escapeHtml(a.backend)} --intent ${escapeHtml(a.intent)}</code>
      </div>`;
    }
    altHtml += `</div>`;
  }

  el.innerHTML = chainHtml + metaHtml + cmdHtml + altHtml;
  const copyBtn = document.getElementById("copyCmdBtn");
  if (copyBtn) {
    copyBtn.onclick = async () => {
      try { await navigator.clipboard.writeText(cmd); copyBtn.textContent = "Copied!"; setTimeout(() => copyBtn.textContent = "Copy", 1200); }
      catch { copyBtn.textContent = "Select & copy"; }
    };
  }
}

function renderSvg() {
  document.getElementById("svgSrcLabel").textContent = "." + state.src;
  const wrap = document.getElementById("svgWrap");
  const outs = DATA.edges.filter(e => e.src === state.src && (!state.intent || e.intent === state.intent) && (!state.losslessOnly || e.lossiness === "lossless"));
  // Deduplicate by dst keeping primary
  const seen = new Map();
  for (const e of outs) {
    if (!seen.has(e.dst)) seen.set(e.dst, e);
  }
  const nodes = [...seen.values()].slice(0, 28);
  if (!nodes.length) {
    wrap.innerHTML = `<div class="note-muted" style="padding:18px;">No direct outgoing edges for .${escapeHtml(state.src)}</div>`;
    return;
  }

  const W = 760, H = Math.max(300, Math.min(520, nodes.length * 22 + 120));
  const cx = W / 2, cy = H / 2;
  const rx = Math.min(280, W * 0.36), ry = Math.min(H * 0.40, 210);

  let lines = "";
  let circles = "";
  nodes.forEach((e, i) => {
    const angle = (Math.PI * 2 * i) / nodes.length - Math.PI / 2;
    const tx = cx + rx * Math.cos(angle);
    const ty = cy + ry * Math.sin(angle);
    const col = e.lossiness === "lossless" ? "#34d399" : (e.intent === "ocr" ? "#f472b6" : (e.intent === "qr" ? "#a78bfa" : "#fbbf24"));
    const isSel = e.dst === state.dst;
    lines += `<line x1="${cx}" y1="${cy}" x2="${tx.toFixed(1)}" y2="${ty.toFixed(1)}" stroke="${col}" stroke-opacity="${isSel ? 1 : 0.45}" stroke-width="${isSel ? 2.5 : 1.3}" />`;
    circles += `<g class="svg-node" data-dst="${escapeHtml(e.dst)}" style="cursor:pointer">
      <rect x="${(tx - 28).toFixed(1)}" y="${(ty - 11).toFixed(1)}" width="56" height="22" rx="6" fill="${isSel ? col : '#171d2b'}" stroke="${col}" stroke-width="${isSel ? 2 : 1.2}" />
      <text x="${tx.toFixed(1)}" y="${(ty + 4).toFixed(1)}" text-anchor="middle" font-family="ui-monospace,monospace" font-size="10.5" font-weight="700" fill="${isSel ? '#07111a' : '#e6edf7'}">.${escapeHtml(e.dst)}</text>
    </g>`;
  });

  const centerCol = FAM_COLORS[DATA.primaryFamily[state.src]] || "#38bdf8";
  const more = seen.size > nodes.length ? `<text x="${cx}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#8b9bb4">Showing ${nodes.length} of ${seen.size} direct targets</text>` : "";
  wrap.innerHTML = `<svg width="100%" viewBox="0 0 ${W} ${H}" style="max-width:${W}px;">
    ${lines}
    ${circles}
    <circle cx="${cx}" cy="${cy}" r="36" fill="#0b0e14" stroke="${centerCol}" stroke-width="2.5" />
    <text x="${cx}" y="${cy + 4}" text-anchor="middle" font-family="ui-monospace,monospace" font-size="13" font-weight="700" fill="#e6edf7">.${escapeHtml(state.src)}</text>
    ${more}
  </svg>`;

  wrap.querySelectorAll(".svg-node").forEach(g => {
    g.addEventListener("click", () => {
      state.dst = g.dataset.dst;
      renderRouteDetail();
      renderSvg();
      highlightTarget(state.dst);
    });
  });
}

function renderMatrix() {
  const wrap = document.getElementById("matrixWrap");
  const fmts = filteredFormats();
  let html = `<table class="matrix"><thead><tr><th class="corner"></th>`;
  for (const dst of fmts) html += `<th><span>.${escapeHtml(dst)}</span></th>`;
  html += `</tr></thead><tbody>`;
  for (const src of fmts) {
    html += `<tr><th class="row-hdr">.${escapeHtml(src)}</th>`;
    const reach = DATA.reachable[src] || {};
    for (const dst of fmts) {
      if (src === dst) { html += `<td class="cell-same">·</td>`; continue; }
      const info = reach[dst];
      if (!info) { html += `<td class="cell-no"></td>`; continue; }
      const [hops, loss, idxs] = info;
      if (state.directOnly && hops !== 1) { html += `<td class="cell-no"></td>`; continue; }
      if (state.losslessOnly && loss !== "lossless") { html += `<td class="cell-no"></td>`; continue; }
      const cls = hops === 1 ? (loss === "lossless" ? "cell-dl" : "cell-dy") : (hops === 2 ? "cell-m2" : "cell-m3");
      const title = `${src} → ${dst} (${hops} hop, ${loss}, via ${idxs.map(i => DATA.edges[i].backend).join(" → ")})`;
      html += `<td class="${cls}" title="${escapeHtml(title)}" data-src="${escapeHtml(src)}" data-dst="${escapeHtml(dst)}"></td>`;
    }
    html += `</tr>`;
  }
  html += `</tbody></table>`;
  wrap.innerHTML = html;
  wrap.querySelectorAll("td[data-src]").forEach(td => {
    td.addEventListener("click", () => {
      state.src = td.dataset.src;
      state.dst = td.dataset.dst;
      document.querySelector('.tab-btn[data-tab="explorer"]').click();
    });
  });
}

function renderEdges() {
  const rows = DATA.edges.filter(e => {
    if (state.family && e.family !== state.family) return false;
    if (state.intent && e.intent !== state.intent) return false;
    if (state.losslessOnly && e.lossiness !== "lossless") return false;
    if (state.search) {
      const hay = `${e.src} ${e.dst} ${e.backend} ${e.intent} ${e.desc}`.toLowerCase();
      if (!hay.includes(state.search)) return false;
    }
    return true;
  });
  document.getElementById("edgeCount").textContent = `${rows.length} of ${DATA.edges.length} direct edges shown`;
  document.getElementById("edgesBody").innerHTML = rows.map(e => `<tr>
    <td><code>.${escapeHtml(e.src)}</code></td>
    <td><code>.${escapeHtml(e.dst)}</code></td>
    <td><code>${escapeHtml(e.backend)}</code></td>
    <td><span class="badge b-intent">${escapeHtml(e.intent)}</span></td>
    <td><span class="badge b-${e.lossiness}">${e.lossiness.replace("_", " ")}</span></td>
    <td><code>${e.priority}</code></td>
    <td>${e.dep ? `<code>${escapeHtml(e.dep)}</code>` : `<span class="note-muted">—</span>`}</td>
    <td class="note-muted">${e.options.slice(0, 5).map(o => `<code>${escapeHtml(o)}</code>`).join(" ")}${e.options.length > 5 ? ` +${e.options.length - 5}` : ""}</td>
    <td class="note-muted">${escapeHtml(e.caveats.join("; ") || e.desc)}</td>
  </tr>`).join("");
}

function render() {
  if (state.tab === "explorer") renderExplorer();
  else if (state.tab === "matrix") renderMatrix();
  else renderEdges();
}

render();
</script>
</body>
</html>
"""


def main() -> None:
    payload = build_payload()
    out_dir = ROOT / "docs"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "formats-map.html"
    # Escape closing script tags safely if ever present in strings
    data_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    out_path.write_text(HTML_TEMPLATE.replace("__MORPH_DATA__", data_json), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size / 1024:.1f} KB, {payload['stats']['formats']} formats, {payload['stats']['totalEdges']} edges)")


if __name__ == "__main__":
    main()
