"""
export_html.py — generate a self-contained HTML report for one mountain.

Usage:
    python export_html.py -m "Santanoni Peak"
    python export_html.py -m "Santanoni Peak" --db ~/weather.db --out report.html
"""
import json
import sqlite3
import sys
from datetime import date

import click


# ── Wind direction helpers ────────────────────────────────────────────────────

def _deg_to_compass(deg) -> str:
    if deg is None:
        return ""
    dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
            "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return dirs[round(deg / 22.5) % 16]


# ── HTML template ─────────────────────────────────────────────────────────────

_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{mountain} — Weather History</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: #0f1117;
    color: #e2e8f0;
    margin: 0;
    padding: 1.5rem;
  }}
  h1 {{ font-size: 1.5rem; margin: 0 0 .25rem; }}
  .meta {{ color: #94a3b8; font-size: .85rem; margin-bottom: 1.5rem; }}
  .meta span {{ margin-right: 1.5rem; }}

  /* ── filter bar ── */
  .filters {{
    display: flex;
    flex-wrap: wrap;
    gap: .75rem;
    align-items: flex-end;
    background: #1e2130;
    border: 1px solid #2d3348;
    border-radius: 8px;
    padding: 1rem 1.25rem;
    margin-bottom: 1rem;
  }}
  .filters label {{ font-size: .8rem; color: #94a3b8; display: block; margin-bottom: .3rem; }}
  .filters input[type=date], .filters input[type=text], .filters select {{
    background: #0f1117;
    border: 1px solid #3d4460;
    color: #e2e8f0;
    border-radius: 6px;
    padding: .4rem .7rem;
    font-size: .9rem;
    outline: none;
  }}
  .filters input[type=date]:focus,
  .filters input[type=text]:focus,
  .filters select:focus {{ border-color: #6366f1; }}
  .btn {{
    background: #6366f1;
    color: #fff;
    border: none;
    border-radius: 6px;
    padding: .45rem 1rem;
    font-size: .9rem;
    cursor: pointer;
    align-self: flex-end;
  }}
  .btn:hover {{ background: #4f46e5; }}
  .btn.secondary {{
    background: transparent;
    border: 1px solid #3d4460;
    color: #94a3b8;
  }}
  .btn.secondary:hover {{ border-color: #6366f1; color: #e2e8f0; }}

  /* ── summary chips ── */
  .summary {{
    display: flex;
    flex-wrap: wrap;
    gap: .6rem;
    margin-bottom: 1rem;
    font-size: .82rem;
  }}
  .chip {{
    background: #1e2130;
    border: 1px solid #2d3348;
    border-radius: 20px;
    padding: .25rem .85rem;
    color: #cbd5e1;
  }}
  .chip strong {{ color: #e2e8f0; }}

  /* ── table ── */
  .table-wrap {{ overflow-x: auto; border-radius: 8px; border: 1px solid #2d3348; }}
  table {{
    border-collapse: collapse;
    width: 100%;
    font-size: .85rem;
  }}
  thead th {{
    background: #1e2130;
    color: #94a3b8;
    font-weight: 600;
    text-align: left;
    padding: .65rem .9rem;
    white-space: nowrap;
    position: sticky;
    top: 0;
    border-bottom: 1px solid #2d3348;
  }}
  tbody tr {{ border-bottom: 1px solid #1e2130; }}
  tbody tr:last-child {{ border-bottom: none; }}
  tbody tr:hover {{ background: #1a1e2e; }}
  td {{ padding: .5rem .9rem; white-space: nowrap; }}
  td.ts {{ color: #94a3b8; font-variant-numeric: tabular-nums; }}
  td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  td.dir {{ text-align: center; }}

  /* colour scales */
  .cold   {{ color: #93c5fd; }}
  .cool   {{ color: #a5f3fc; }}
  .mild   {{ color: #bbf7d0; }}
  .warm   {{ color: #fde68a; }}
  .hot    {{ color: #fca5a5; }}

  .snow   {{ color: #bfdbfe; font-weight: 600; }}
  .rain   {{ color: #6ee7b7; }}
  .storm  {{ color: #f87171; font-weight: 600; }}
  .fog    {{ color: #d1d5db; }}
  .clear  {{ color: #fde68a; }}
  .cloud  {{ color: #94a3b8; }}

  .wind-calm   {{ color: #94a3b8; }}
  .wind-light  {{ color: #a5f3fc; }}
  .wind-mod    {{ color: #fde68a; }}
  .wind-strong {{ color: #fb923c; font-weight: 600; }}
  .wind-storm  {{ color: #f87171; font-weight: 700; }}

  .hidden {{ display: none !important; }}
  #row-count {{ color: #94a3b8; font-size: .82rem; margin-bottom: .5rem; }}

  /* ── toolbar ── */
  .toolbar {{ display: flex; gap: .5rem; align-items: center; margin-bottom: .75rem; }}
  .btn:disabled {{ opacity: .35; cursor: not-allowed; pointer-events: none; }}

  /* ── graph overlay ── */
  #graph-overlay {{
    display: none; position: fixed; inset: 0;
    background: rgba(0,0,0,.65); z-index: 100;
    align-items: center; justify-content: center;
  }}
  #graph-overlay.visible {{ display: flex; }}
  #graph-panel {{
    background: #1e2130; border: 1px solid #3d4460; border-radius: 12px;
    padding: 1.5rem; max-width: 920px; width: 95vw; max-height: 90vh; overflow-y: auto;
  }}
  .graph-header {{
    display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.25rem;
  }}
  .graph-header h2 {{ margin: 0; font-size: 1rem; color: #e2e8f0; }}
  .graphs {{ display: flex; gap: 1.5rem; flex-wrap: wrap; }}
  .graph-box {{ flex: 1; min-width: 240px; }}
  .graph-box h3 {{
    font-size: .75rem; color: #64748b; text-transform: uppercase;
    letter-spacing: .06em; margin: 0 0 .5rem;
  }}
  canvas {{ display: block; background: #0f1117; border-radius: 6px; width: 100%; }}
</style>
</head>
<body>

<h1>{mountain}</h1>
<p class="meta">
  <span>&#x1F4CD; {lat}&deg; N, {lon}&deg; {ew}</span>
  <span>&#x26F0; {elev_m} m ({elev_ft} ft)</span>
  <span>&#x1F4C5; {total} hourly records</span>
  <span>Source: <a href="https://open-meteo.com/en/docs/historical-weather-api"
        style="color:#6366f1">Open-Meteo ERA5</a></span>
</p>

<div class="filters">
  <div>
    <label>From</label>
    <input type="date" id="f-from">
  </div>
  <div>
    <label>To</label>
    <input type="date" id="f-to">
  </div>
  <div>
    <label>Hour (UTC)</label>
    <select id="f-hour">
      <option value="">All hours</option>
      {hour_options}
    </select>
  </div>
  <div>
    <label>Condition</label>
    <input type="text" id="f-condition" placeholder="e.g. snow" style="width:140px">
  </div>
  <button class="btn" onclick="applyFilters()">Apply</button>
  <button class="btn secondary" onclick="last7Days()">7 days</button>
  <button class="btn secondary" onclick="resetFilters()">Reset</button>
</div>

<div class="summary" id="summary"></div>
<div id="row-count"></div>

<div class="toolbar">
  <button class="btn secondary" id="btn-graph" disabled onclick="showGraphs()">&#9782; Graph</button>
</div>

<div id="graph-overlay" onclick="if(event.target===this)hideGraphs()">
  <div id="graph-panel">
    <div class="graph-header">
      <h2>Charts &mdash; <span id="graph-label"></span></h2>
      <button class="btn secondary" onclick="hideGraphs()">&#10005; Close</button>
    </div>
    <div class="graphs">
      <div class="graph-box">
        <h3>Avg Wind Direction</h3>
        <canvas id="canvas-compass" width="240" height="240"></canvas>
      </div>
      <div class="graph-box" style="flex:2;min-width:340px">
        <h3>Temperature &middot; Snowfall &middot; Precipitation</h3>
        <canvas id="canvas-lines" width="560" height="240"></canvas>
      </div>
    </div>
  </div>
</div>

<div class="table-wrap">
<table id="tbl">
  <thead>
    <tr>
      <th>Date &amp; Time (UTC)</th>
      <th>Temp (°C)</th>
      <th>Wind (kts)</th>
      <th>Gusts (kts)</th>
      <th>Dir (°)</th>
      <th>Precip (mm)</th>
      <th>Snow (cm)</th>
      <th>Depth (m)</th>
      <th>Cloud (%)</th>
      <th>Condition</th>
    </tr>
  </thead>
  <tbody id="tbody"></tbody>
</table>
</div>

<script>
const ROWS = {rows_json};

function tempClass(t) {{
  if (t === null) return "";
  if (t < -15) return "cold";
  if (t < 0)   return "cool";
  if (t < 10)  return "mild";
  if (t < 20)  return "warm";
  return "hot";
}}

function windClass(w) {{
  if (w === null) return "";
  if (w < 7)   return "wind-calm";
  if (w < 17)  return "wind-light";
  if (w < 28)  return "wind-mod";
  if (w < 48)  return "wind-strong";
  return "wind-storm";
}}

function condClass(code) {{
  if (code === null) return "";
  if ([95,96,99].includes(code)) return "storm";
  if (code >= 71 && code <= 86) return "snow";
  if (code >= 51 && code <= 67) return "rain";
  if (code >= 80 && code <= 82) return "rain";
  if (code === 45 || code === 48) return "fog";
  if (code === 0  || code === 1)  return "clear";
  return "cloud";
}}

function fmt(v, digits) {{
  return v === null ? "—" : v.toFixed(digits);
}}

function buildRow(r) {{
  const tr = document.createElement("tr");
  tr.dataset.ts   = r.timestamp;
  tr.dataset.cond = (r.weather_description || "").toLowerCase();
  tr.innerHTML = `
    <td class="ts">${{r.timestamp}}</td>
    <td class="num ${{tempClass(r.temperature_c)}}">${{fmt(r.temperature_c, 1)}}</td>
    <td class="num ${{windClass(r.windspeed_10m_kts)}}">${{fmt(r.windspeed_10m_kts, 1)}}</td>
    <td class="num ${{windClass(r.windgusts_10m_kts)}}">${{fmt(r.windgusts_10m_kts, 1)}}</td>
    <td class="num">${{r.winddirection_10m_deg != null ? Math.round(r.winddirection_10m_deg) + "°" : "—"}}</td>
    <td class="num">${{fmt(r.precipitation_mm, 1)}}</td>
    <td class="num ${{r.snowfall_cm > 0 ? "snow" : ""}}">${{fmt(r.snowfall_cm, 1)}}</td>
    <td class="num">${{fmt(r.snow_depth_m, 2)}}</td>
    <td class="num">${{fmt(r.cloud_cover_pct, 0)}}</td>
    <td class="${{condClass(r.weather_code)}}">${{r.weather_description || "—"}}</td>
  `;
  return tr;
}}

const tbody = document.getElementById("tbody");
ROWS.forEach(r => tbody.appendChild(buildRow(r)));

// ── Filters ──────────────────────────────────────────────────────────────────
function applyFilters() {{
  const from  = document.getElementById("f-from").value;
  const to    = document.getElementById("f-to").value;
  const hour  = document.getElementById("f-hour").value;
  const cond  = document.getElementById("f-condition").value.trim().toLowerCase();

  let visible = 0;
  const rows = tbody.querySelectorAll("tr");
  rows.forEach(tr => {{
    const ts   = tr.dataset.ts;          // "2024-01-01T14:00"
    const date = ts.slice(0, 10);
    const h    = ts.slice(11, 13) + ":00";
    const cd   = tr.dataset.cond;

    const ok =
      (!from  || date >= from) &&
      (!to    || date <= to) &&
      (!hour  || h === hour) &&
      (!cond  || cd.includes(cond));

    tr.classList.toggle("hidden", !ok);
    if (ok) visible++;
  }});

  document.getElementById("row-count").textContent =
    `Showing ${{visible.toLocaleString()}} of ${{rows.length.toLocaleString()}} rows`;
  buildSummary(visible);
  updateToolbar();
}}

function last7Days() {{
  if (!ROWS.length) return;
  // Use the latest timestamp in the dataset, not today
  const latest = ROWS[ROWS.length - 1].timestamp.slice(0, 10);
  const d = new Date(latest + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() - 6);
  const from = d.toISOString().slice(0, 10);
  document.getElementById("f-from").value = from;
  document.getElementById("f-to").value = latest;
  document.getElementById("f-hour").value = "";
  document.getElementById("f-condition").value = "";
  applyFilters();
}}

function resetFilters() {{
  ["f-from","f-to","f-condition"].forEach(id => document.getElementById(id).value = "");
  document.getElementById("f-hour").value = "";
  tbody.querySelectorAll("tr").forEach(tr => tr.classList.remove("hidden"));
  document.getElementById("row-count").textContent =
    `Showing ${{ROWS.length.toLocaleString()}} of ${{ROWS.length.toLocaleString()}} rows`;
  buildSummary(ROWS.length);
  updateToolbar();
}}

// ── Summary chips ─────────────────────────────────────────────────────────────
function buildSummary(n) {{
  const visible = Array.from(tbody.querySelectorAll("tr:not(.hidden)"));
  if (!visible.length) {{ document.getElementById("summary").innerHTML = ""; return; }}

  function col(i) {{
    return visible.map(tr => {{
      const v = parseFloat(tr.cells[i].textContent);
      return isNaN(v) ? null : v;
    }}).filter(v => v !== null);
  }}

  const temps = col(1), winds = col(2), gusts = col(3), snow = col(6);
  const avg  = a => a.reduce((s,v) => s+v, 0) / a.length;
  const max  = a => Math.max(...a);
  const min  = a => Math.min(...a);

  const chips = [
    {{ label: "Avg temp", val: temps.length ? avg(temps).toFixed(1) + " °C" : "—" }},
    {{ label: "Min temp", val: temps.length ? min(temps).toFixed(1) + " °C" : "—" }},
    {{ label: "Max temp", val: temps.length ? max(temps).toFixed(1) + " °C" : "—" }},
    {{ label: "Max gust", val: gusts.length ? max(gusts).toFixed(1) + " kts" : "—" }},
    {{ label: "Total snow", val: snow.length ? snow.reduce((s,v)=>s+v,0).toFixed(1) + " cm" : "—" }},
  ];

  document.getElementById("summary").innerHTML =
    chips.map(c => `<div class="chip">${{c.label}}: <strong>${{c.val}}</strong></div>`).join("");
}}

// ── Toolbar ─────────────────────────────────────────────────────────────────
function isFiltered() {{
  return !!(document.getElementById("f-from").value ||
            document.getElementById("f-to").value   ||
            document.getElementById("f-hour").value ||
            document.getElementById("f-condition").value.trim());
}}

function updateToolbar() {{
  document.getElementById("btn-graph").disabled = !isFiltered();
}}

// ── Graph panel ───────────────────────────────────────────────────────────────
function showGraphs() {{
  const visible = Array.from(tbody.querySelectorAll("tr:not(.hidden)"));
  if (!visible.length) return;

  const tsMap = {{}};
  ROWS.forEach(r => {{ tsMap[r.timestamp] = r; }});

  const MAX = 500;
  const step = visible.length > MAX ? Math.ceil(visible.length / MAX) : 1;
  const sampled = visible.filter((_, i) => i % step === 0)
                         .map(tr => tsMap[tr.dataset.ts]).filter(Boolean);

  const from = document.getElementById("f-from").value;
  const to   = document.getElementById("f-to").value;
  document.getElementById("graph-label").textContent =
    (from && to) ? from + " \u2192 " + to : "filtered selection";

  document.getElementById("graph-overlay").classList.add("visible");

  const wdirs = sampled.map(r => r.winddirection_10m_deg).filter(v => v != null && !isNaN(v));
  const wspeeds = sampled.map(r => r.windspeed_10m_kts).filter(v => v != null);
  const avgSpeed = wspeeds.length ? wspeeds.reduce((a,b)=>a+b,0)/wspeeds.length : null;
  drawCompass(document.getElementById("canvas-compass"), meanWindDir(wdirs), avgSpeed);
  drawLineChart(document.getElementById("canvas-lines"), sampled);
}}

function hideGraphs() {{
  document.getElementById("graph-overlay").classList.remove("visible");
}}

function meanWindDir(degs) {{
  if (!degs.length) return null;
  let sinS = 0, cosS = 0;
  degs.forEach(d => {{ const rad = d * Math.PI / 180; sinS += Math.sin(rad); cosS += Math.cos(rad); }});
  const m = Math.atan2(sinS / degs.length, cosS / degs.length) * 180 / Math.PI;
  return m < 0 ? m + 360 : m;
}}

function drawCompass(canvas, avgDeg, avgSpeed) {{
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height, cx = W/2, cy = H/2;
  const r = Math.min(W, H) / 2 - 22;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#0f1117"; ctx.fillRect(0, 0, W, H);

  [1, 0.58].forEach(s => {{
    ctx.beginPath(); ctx.arc(cx, cy, r*s, 0, Math.PI*2);
    ctx.strokeStyle = s===1 ? "#3d4460" : "#2d3348"; ctx.lineWidth = 1; ctx.stroke();
  }});

  ["N","NE","E","SE","S","SW","W","NW"].forEach((lbl, i) => {{
    const ang = (i*45 - 90) * Math.PI/180, major = i%2===0;
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(ang)*r*(major ? 0.80 : 0.90), cy + Math.sin(ang)*r*(major ? 0.80 : 0.90));
    ctx.lineTo(cx + Math.cos(ang)*r, cy + Math.sin(ang)*r);
    ctx.strokeStyle = major ? "#64748b" : "#3d4460"; ctx.lineWidth = major ? 1.5 : 1; ctx.stroke();
    if (major) {{
      const lr = r*0.63;
      ctx.font = lbl==="N" ? "bold 12px sans-serif" : "11px sans-serif";
      ctx.fillStyle = lbl==="N" ? "#f87171" : "#94a3b8";
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(lbl, cx + Math.cos(ang)*lr, cy + Math.sin(ang)*lr);
    }}
  }});

  if (avgDeg == null) {{
    ctx.font="12px sans-serif"; ctx.fillStyle="#64748b";
    ctx.textAlign="center"; ctx.textBaseline="middle";
    ctx.fillText("No data", cx, cy); return;
  }}

  // Arrow points in direction wind is blowing TO (avgDeg + 180)
  const ang = (avgDeg + 90) * Math.PI / 180, len = r*0.50;
  const tx = cx + Math.cos(ang)*len, ty = cy + Math.sin(ang)*len;
  const bx = cx - Math.cos(ang)*len*0.35, by = cy - Math.sin(ang)*len*0.35;
  ctx.beginPath(); ctx.moveTo(bx,by); ctx.lineTo(tx,ty);
  ctx.strokeStyle="#6366f1"; ctx.lineWidth=3; ctx.lineCap="round"; ctx.stroke();
  const hl=11, ha=Math.PI/5.5;
  ctx.beginPath(); ctx.moveTo(tx,ty);
  ctx.lineTo(tx - hl*Math.cos(ang-ha), ty - hl*Math.sin(ang-ha));
  ctx.lineTo(tx - hl*Math.cos(ang+ha), ty - hl*Math.sin(ang+ha));
  ctx.closePath(); ctx.fillStyle="#6366f1"; ctx.fill();
  ctx.beginPath(); ctx.arc(cx,cy,3,0,Math.PI*2); ctx.fillStyle="#6366f1"; ctx.fill();
  ctx.font="bold 13px sans-serif"; ctx.fillStyle="#e2e8f0";
  ctx.textAlign="center"; ctx.textBaseline="middle";
  ctx.fillText(Math.round(avgDeg)+"\xb0", cx, cy - 10);
  ctx.font="10px sans-serif"; ctx.fillStyle="#64748b";
  ctx.fillText("from", cx, cy + 7);
  if (avgSpeed != null) {{
    ctx.font="bold 12px sans-serif"; ctx.fillStyle="#a5f3fc";
    ctx.fillText(avgSpeed.toFixed(1)+" kts avg", cx, cy + 23);
  }}
}}

function drawLineChart(canvas, rows) {{
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const pad = {{ top:26, right:52, bottom:34, left:46 }};
  const cW = W-pad.left-pad.right, cH = H-pad.top-pad.bottom, n = rows.length;
  ctx.clearRect(0,0,W,H); ctx.fillStyle="#0f1117"; ctx.fillRect(0,0,W,H);
  if (!n) {{
    ctx.fillStyle="#64748b"; ctx.font="12px sans-serif";
    ctx.textAlign="center"; ctx.textBaseline="middle";
    ctx.fillText("No data",W/2,H/2); return;
  }}

  const temps=rows.map(r=>r.temperature_c), snows=rows.map(r=>r.snowfall_cm), rains=rows.map(r=>r.precipitation_mm);
  const vt=temps.filter(v=>v!=null);
  const tMin=vt.length ? Math.floor(Math.min(...vt))-2 : -5;
  const tMax=vt.length ? Math.ceil(Math.max(...vt))+2 : 5;
  const vp=[...snows,...rains].filter(v=>v!=null);
  const pMax=vp.length ? Math.ceil(Math.max(...vp)*1.3)||1 : 5;

  const xP = i => pad.left + (i/Math.max(n-1,1))*cW;
  const yL = v => v==null ? null : pad.top+(1-(v-tMin)/(tMax-tMin))*cH;
  const yR = v => v==null ? null : pad.top+(1-v/pMax)*cH;

  for (let t=0;t<=4;t++) {{
    const y=pad.top+(t/4)*cH;
    ctx.beginPath(); ctx.moveTo(pad.left,y); ctx.lineTo(pad.left+cW,y);
    ctx.strokeStyle="#1e2130"; ctx.lineWidth=1; ctx.stroke();
  }}
  ctx.beginPath(); ctx.moveTo(pad.left,pad.top); ctx.lineTo(pad.left,pad.top+cH);
  ctx.lineTo(pad.left+cW,pad.top+cH); ctx.strokeStyle="#3d4460"; ctx.lineWidth=1; ctx.stroke();

  ctx.font="10px sans-serif"; ctx.textAlign="right";
  for (let t=0;t<=4;t++) {{
    ctx.fillStyle="#fb923c";
    ctx.fillText((tMin+(tMax-tMin)*(1-t/4)).toFixed(0)+"\xb0", pad.left-5, pad.top+(t/4)*cH+4);
  }}
  ctx.textAlign="left";
  for (let t=0;t<=4;t++) {{
    ctx.fillStyle="#94a3b8";
    ctx.fillText((pMax*(1-t/4)).toFixed(1), pad.left+cW+5, pad.top+(t/4)*cH+4);
  }}
  ctx.textAlign="center"; ctx.fillStyle="#64748b";
  const xStep=Math.max(1,Math.floor(n/5));
  for (let i=0;i<n;i+=xStep) ctx.fillText(rows[i].timestamp.slice(5,10), xP(i), pad.top+cH+20);

  function line(vals, yFn, color) {{
    ctx.beginPath(); ctx.strokeStyle=color; ctx.lineWidth=1.5; ctx.lineJoin="round";
    let on=false;
    vals.forEach((v,i) => {{ const y=yFn(v); if(y==null){{on=false;return;}} on?ctx.lineTo(xP(i),y):ctx.moveTo(xP(i),y); on=true; }});
    ctx.stroke();
  }}
  line(temps,yL,"#fb923c"); line(snows,yR,"#93c5fd"); line(rains,yR,"#6ee7b7");

  let lx=pad.left;
  [["Temp (\xb0C)","#fb923c"],["Snow (cm)","#93c5fd"],["Rain (mm)","#6ee7b7"]].forEach(([lbl,col]) => {{
    ctx.fillStyle=col; ctx.fillRect(lx,9,18,3);
    ctx.fillStyle="#94a3b8"; ctx.font="10px sans-serif"; ctx.textAlign="left";
    ctx.fillText(lbl, lx+22, 14); lx+=95;
  }});
}}

// Init
resetFilters();
</script>
</body>
</html>
"""

# ── CLI ───────────────────────────────────────────────────────────────────────

@click.command()
@click.option("--mountain", "-m", required=True, metavar="NAME",
              help="Mountain name (must exist in the database).")
@click.option("--db", "db_path", default="wxdata.db", show_default=True, metavar="PATH",
              help="Path to the SQLite database file.")
@click.option("--out", "out_path", default=None, metavar="PATH",
              help="Output HTML file (default: <mountain-slug>.html).")
def cli(mountain: str, db_path: str, out_path: str) -> None:
    """Generate a self-contained HTML weather report for a mountain."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    # Verify mountain exists in DB
    row = conn.execute("SELECT * FROM mountains WHERE name = ?", (mountain,)).fetchone()
    if not row:
        click.echo(f"Error: '{mountain}' not found in {db_path}. "
                   "Fetch data first with fetch.py.", err=True)
        conn.close()
        sys.exit(1)

    lat = row["latitude"]
    lon = row["longitude"]
    elev_m = row["elevation_m"] or 0

    # Fetch all observations (no date restriction — filter happens in browser)
    obs = conn.execute(
        """
        SELECT timestamp, temperature_c,
               windspeed_10m_kts, winddirection_10m_deg, windgusts_10m_kts,
               precipitation_mm, snowfall_cm, snow_depth_m,
               cloud_cover_pct, weather_code, weather_description
          FROM observations
         WHERE mountain_name = ?
         ORDER BY timestamp
        """,
        (mountain,),
    ).fetchall()
    conn.close()

    if not obs:
        click.echo(f"No observations found for '{mountain}' in {db_path}.", err=True)
        sys.exit(1)

    # Build JSON rows (add compass direction)
    records = []
    for r in obs:
        deg = r["winddirection_10m_deg"]
        records.append({
            "timestamp":        r["timestamp"],
            "temperature_c":    r["temperature_c"],
            "windspeed_10m_kts": r["windspeed_10m_kts"],
            "windgusts_10m_kts": r["windgusts_10m_kts"],
            "winddirection_10m_deg": deg,
            "wind_compass":     _deg_to_compass(deg),
            "precipitation_mm": r["precipitation_mm"],
            "snowfall_cm":      r["snowfall_cm"],
            "snow_depth_m":     r["snow_depth_m"],
            "cloud_cover_pct":  r["cloud_cover_pct"],
            "weather_code":     r["weather_code"],
            "weather_description": r["weather_description"],
        })

    # Hour options for filter dropdown
    hour_options = "\n      ".join(
        f'<option value="{h:02d}:00">{h:02d}:00</option>'
        for h in range(24)
    )

    html = _HTML.format(
        mountain=mountain,
        lat=f"{abs(lat):.4f}" + ("N" if lat >= 0 else "S"),
        lon=f"{abs(lon):.4f}",
        ew="W" if lon < 0 else "E",
        elev_m=int(elev_m),
        elev_ft=int(elev_m * 3.28084),
        total=len(records),
        rows_json=json.dumps(records, separators=(",", ":")),
        hour_options=hour_options,
    )

    if not out_path:
        slug = mountain.lower().replace(" ", "_").replace("'", "")
        out_path = f"{slug}.html"

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    click.echo(f"Written {len(records):,} rows → {out_path}")
    click.echo(f"Open with:  open {out_path}")


if __name__ == "__main__":
    cli()
