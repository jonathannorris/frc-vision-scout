// Robot stats (one match, six robots) and team comparison (one team, every match it played).
import { SLOTS, periodsOf, PERIOD_LABEL, scoutRow, summaryRow, fuelRows, teamLabel, teamHtml, isAbsent, absentWhy, isDoubtful, doubtWhy, esc, ftNum, fuelMethod, gradeTip, fuelCaveat, nameBarHtml } from "./data.js";
import { STYLE, slotColor, allianceColor, fieldTransform, drawField, withAlpha } from "./draw.js";
import { shapeSvg } from "./playback.js";
import { teamLink, nickSpan, matchLink } from "./tba.js";

const fmt = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v) ? "–" : (+v).toFixed(d));
const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

function fuelByPeriod(meta, s) {
  const rows = fuelRows(meta, s), by = {};
  for (const r of rows) by[r.period] = r;
  return by;
}

// shared y-scale (balls) for the fuel-by-period charts of a set of robots
export function fuelScale(list) {
  let mx = 5;
  for (const [meta, s] of list) for (const r of fuelRows(meta, s)) if (r.period !== "total" && r.fuel_high > mx) mx = r.fuel_high;
  return mx;
}

function fuelChart(meta, s, ymax) {
  const by = fuelByPeriod(meta, s);
  if (!Object.keys(by).length) return `<p class="dim small">No fuel estimate for this match.</p>`;
  const W = 440, H = 150, l = 26, r = 6, t = 12, b = 30, pw = W - l - r, ph = H - t - b;
  const PERIODS = periodsOf(meta), n = PERIODS.length, slot = pw / n, bw = Math.max(6, slot - 8);
  const Y = (v) => t + ph - (v / ymax) * ph;
  const step = ymax > 150 ? 50 : ymax > 60 ? 20 : ymax > 25 ? 10 : 5;
  const al = meta.robots[s].alliance, hub = (meta.hub_active_by_period || {})[al] || {};
  let g = "";
  for (let v = 0; v <= ymax; v += step) g += `<line x1="${l}" x2="${W - r}" y1="${Y(v)}" y2="${Y(v)}" class="grid"/><text x="${l - 4}" y="${Y(v) + 3}" class="tick" text-anchor="end">${v}</text>`;
  let maxP = null;
  for (const p of PERIODS) if (by[p] && (!maxP || by[p].fuel_est > by[maxP].fuel_est)) maxP = p;
  PERIODS.forEach((p, i) => {
    const x = l + i * slot + (slot - bw) / 2, row = by[p];
    const on = hub[p];
    const hubTxt = on === undefined ? "" : on > 0.5 ? "own hub counting" : on > 0 ? "own hub counting part of the time" : "own hub not counting";
    g += `<rect x="${l + i * slot + 1}" y="${H - b + 15}" width="${slot - 2}" height="3" rx="1" fill="${on > 0.5 ? allianceColor(al) : on > 0 ? withAlpha(allianceColor(al), 0.45) : "#555"}"><title>${PERIOD_LABEL[p]}: ${hubTxt}</title></rect>`;
    g += `<text x="${l + i * slot + slot / 2}" y="${H - b + 11}" class="tick" text-anchor="middle">${PERIOD_LABEL[p]}</text>`;
    if (!row) return;
    const e = row.fuel_est || 0, lo = row.fuel_low ?? e, hi = row.fuel_high ?? e;
    const tip = `${PERIOD_LABEL[p]}: estimate ${e} balls (range ${lo}–${hi}), ${fuelMethod(meta).grade ? "grade" : "confidence"} ${row.confidence || "–"}; ${hubTxt}; scoring and passing ${fmt(row.seconds_shooting, 1)} s`;
    g += `<g><title>${esc(tip)}</title><rect x="${l + i * slot}" y="${t}" width="${slot}" height="${ph}" fill="transparent"/>`;
    if (e > 0) g += `<path d="${barPath(x, Y(e), bw, Y(0) - Y(e))}" fill="${slotColor(s)}"/>`;
    if (hi > lo) {
      const cx = x + bw / 2;
      g += `<line x1="${cx}" x2="${cx}" y1="${Y(hi)}" y2="${Y(lo)}" class="whisk"/><line x1="${cx - 4}" x2="${cx + 4}" y1="${Y(hi)}" y2="${Y(hi)}" class="whisk"/><line x1="${cx - 4}" x2="${cx + 4}" y1="${Y(lo)}" y2="${Y(lo)}" class="whisk"/>`;
    }
    if (p === maxP && e > 0) g += `<text x="${x + bw / 2}" y="${Y(hi) - 4}" class="val" text-anchor="middle">~${e}</text>`;
    g += `</g>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Estimated fuel by period with ranges">${g}</svg>
    <div class="chart-key"><span><i class="sw-bar" style="background:${slotColor(s)}"></i>estimate</span><span><i class="sw-whisk"></i>range (low–high)</span><span><i class="sw-strip" style="background:${allianceColor(al)}"></i>own hub counting</span></div>`;
}

function barPath(x, y, w, h) {
  // 4 px rounded data end at the top, square at the baseline
  if (h <= 0) return "";
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

function zoneBars(meta, s, smax) {
  const sm = summaryRow(meta, s);
  if (!sm) return "";
  const zones = STYLE.zones;
  const rows = [["Auto", "auto_s_"], ["Teleop", "teleop_s_"]];
  const W = 440, rowH = 16, l = 46, pw = W - l - 4;
  let g = "", y = 2;
  for (const [lab, pre] of rows) {
    let x = l;
    g += `<text x="0" y="${y + rowH / 2 + 4}" class="tick">${lab}</text>`;
    for (const z of zones) {
      const v = sm[pre + z] || 0;
      if (v <= 0) continue;
      const w = (v / smax) * pw;
      g += `<rect x="${x}" y="${y}" width="${Math.max(0.5, w - 2)}" height="${rowH}" fill="${STYLE.zone_color[z]}"><title>${lab}: ${esc(STYLE.zone_label[z] || z)} ${fmt(v, 1)} s</title></rect>`;
      if (w > 30) g += `<text x="${x + (w - 2) / 2}" y="${y + rowH / 2 + 4}" text-anchor="middle" class="inbar ${["red_alliance_zone", "blue_alliance_zone", "outside"].includes(z) ? "light" : "dark"}">${fmt(v)}s</text>`;
      x += w;
    }
    y += rowH + 6;
  }
  return `<svg class="chart" viewBox="0 0 ${W} ${y}" role="img" aria-label="Seconds in each zone, auto and teleop">${g}</svg>`;
}

export function zoneLegend() {
  return `<div class="chart-key zones">${STYLE.zones.map((z) => `<span><i class="sw-bar" style="background:${STYLE.zone_color[z]}"></i>${esc(STYLE.zone_short[z] || z)}</span>`).join("")}<span class="dim">seconds in each zone (from estimated positions where not detected)</span></div>`;
}

// a team that did not play (no-show rule): a short card, no numbers (the alliance's fuel went to the robots that played)
function absentCard(meta, s, heading) {
  const al = meta.robots[s].alliance, w = absentWhy(meta, s);
  return `<article class="scard ${al} absent" data-match="${esc(meta.id)}" data-slot="${s}">
    <header><svg width="18" height="18">${shapeSvg(s, 9, 9, 7)}</svg><h3>${teamHtml(meta, s, (t) => teamLink(t, meta.event_key))}</h3>${heading ? "" : nickSpan(teamLabel(meta, s), meta.event_key)}
      <span class="dim">${heading ? matchLink(meta, heading) + " · " : ""}${al}</span></header>
    <p class="dnp-note">Did not play this match. ${esc(w.note)}</p>
    <p class="dnp-note dim">No track, shots or stats; the ${esc(al)} alliance's fuel is shared among the two robots that played.</p>
    ${w.detail ? `<details class="dnp-why"><summary>Why</summary><p class="dim">${esc(w.detail)}</p></details>` : ""}
  </article>`;
}

// a team that may not have played (possible no-show): a short card, no numbers; the track stays on the map, dashed
function doubtCard(meta, s, heading, playLink) {
  const al = meta.robots[s].alliance, w = doubtWhy(meta, s);
  return `<article class="scard ${al} doubt" data-match="${esc(meta.id)}" data-slot="${s}">
    <header><svg width="18" height="18">${shapeSvg(s, 9, 9, 7)}</svg><h3>${teamHtml(meta, s, (t) => teamLink(t, meta.event_key))}</h3>
      <span class="dim">${heading ? matchLink(meta, heading) + " · " : ""}${al}</span>
      ${playLink ? `<button type="button" class="link" data-play="${esc(meta.id)}" data-slot="${s}">Replay ▸</button>` : ""}</header>
    <p class="dnp-note">${esc(w.note)}</p>
    <p class="dnp-note dim">Its track is drawn dashed on the map. Its numbers are not counted in this match's tables, the team's averages or the rankings.</p>
    ${w.detail ? `<details class="dnp-why"><summary>Why</summary><p class="dim">${esc(w.detail)}</p></details>` : ""}
  </article>`;
}

export function robotCard(meta, s, { ymax, smax, heading = null, playLink = true } = {}) {
  if (isAbsent(meta, s)) return absentCard(meta, s, heading);
  if (isDoubtful(meta, s)) return doubtCard(meta, s, heading, playLink);
  const sc = scoutRow(meta, s) || {}, sm = summaryRow(meta, s) || {}, by = fuelByPeriod(meta, s), tot = by.total || {};
  const team = teamLabel(meta, s), al = meta.robots[s].alliance;
  const grade = sc.confidence || tot.confidence;
  const fuelTile = tot.fuel_est !== undefined || sc.total_fuel_est !== undefined
    ? `<div class="tile hero"><div class="lab">Fuel scored <span class="est-tag">estimate</span></div>
        <div class="num">~${fmt(sc.total_fuel_est ?? tot.fuel_est)}</div>
        <div class="sub">range ${fmt(sc.total_fuel_low ?? tot.fuel_low)}–${fmt(sc.total_fuel_high ?? tot.fuel_high)}${grade ? ` · grade <span class="grade g${esc(grade)}"${fuelMethod(meta).grade ? ` title="${esc(gradeTip(meta, ""))}"` : ""}>${esc(grade)}</span>` : ""}</div>
        <div class="sub dim">auto ~${fmt(sc.auto_fuel_est)} (${fmt(sc.auto_fuel_low)}–${fmt(sc.auto_fuel_high)}) · teleop ~${fmt(sc.teleop_fuel_est)} (${fmt(sc.teleop_fuel_low)}–${fmt(sc.teleop_fuel_high)})</div>
        <div class="sub dim">${sc.share_of_alliance_fuel !== undefined ? `share of alliance fuel ${pct(sc.share_of_alliance_fuel)} (${pct(sc.share_low)}–${pct(sc.share_high)})` : ""}</div></div>`
    : `<div class="tile hero"><div class="lab">Fuel scored</div><div class="num dim">–</div><div class="sub">no estimate</div></div>`;
  const notes = fuelCaveat(meta, sc.notes || tot.confidence_reason || "");
  return `<article class="scard ${al}" data-match="${esc(meta.id)}" data-slot="${s}">
    <header><svg width="18" height="18">${shapeSvg(s, 9, 9, 7)}</svg><h3>${teamHtml(meta, s, (t) => teamLink(t, meta.event_key))}</h3>${heading || !meta.robots[s].team ? "" : nickSpan(team, meta.event_key)}
      <span class="dim">${heading ? matchLink(meta, heading) + " · " : ""}${al}</span>
      ${playLink ? `<button type="button" class="link" data-play="${esc(meta.id)}" data-slot="${s}">Replay ▸</button>` : ""}</header>
    ${nameBarHtml(meta, s, { long: true })}
    <div class="tiles">${fuelTile}
      <div class="tile"><div class="lab">Distance</div><div class="num">${ftNum(sm.distance_m ?? sc.distance_m)}<small> ft</small></div><div class="sub dim">auto ${ftNum(sm.distance_auto_m)} · teleop ${ftNum(sm.distance_teleop_m)}</div></div>
      <div class="tile"><div class="lab">Scoring and passing</div><div class="num">${fmt(sc.seconds_shooting, 1)}<small> s</small></div><div class="sub dim">${fmt(sc.hub_launches_detected)} hub shots detected${sc.wasted_hub_launches ? `, ${sc.wasted_hub_launches} while hub off` : ""}</div></div>
      <div class="tile"><div class="lab">Detected</div><div class="num">${pct(sm.detected_frac ?? sc.detected_frac)}</div><div class="sub dim">longest estimated gap ${fmt(sm.longest_coasted_gap_s, 1)} s</div></div>
      <div class="tile"><div class="lab">Speed</div><div class="num">${ftNum(sm.mean_speed_mps, 1)}<small> ft/s</small></div><div class="sub dim">mean · p95 ${ftNum(sm.p95_speed_mps, 1)}</div></div>
    </div>
    <h4>Fuel by period <span class="est-tag">estimate</span></h4>
    ${fuelChart(meta, s, ymax)}
    <h4>Time by zone</h4>
    ${zoneBars(meta, s, smax)}
    <h4 class="fieldh">On the field</h4>
    <canvas class="mini-field" data-match="${esc(meta.id)}" data-slot="${s}"></canvas>
    ${notes ? `<details class="notes"><summary>Caveats</summary><p>${esc(notes)}</p></details>` : ""}
  </article>`;
}

export function zoneScale(list) {
  let mx = 10;
  for (const [meta, s] of list) {
    const sm = summaryRow(meta, s); if (!sm) continue;
    for (const pre of ["auto_s_", "teleop_s_"]) { let t = 0; for (const z of STYLE.zones) t += sm[pre + z] || 0; mx = Math.max(mx, t); }
  }
  return mx;
}

// draw every .mini-field canvas inside root (heatmap or path)
export function drawMiniFields(root, field, metas, mode) {
  for (const c of root.querySelectorAll("canvas.mini-field")) {
    const meta = metas[c.dataset.match], s = c.dataset.slot;
    if (!meta) continue;
    const r = c.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    c.width = Math.round(r.width * dpr); c.height = Math.round(r.height * dpr);
    const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const T = fieldTransform(field, r.width, r.height);
    drawField(g, field, T, { labels: false });
    const rob = meta.robots[s];
    if (mode === "heat") drawHeat(g, T, rob, slotColor(s), meta.fps);
    else drawPath(g, T, rob, slotColor(s));
  }
}

function drawHeat(g, T, rob, color, fps) {
  const { nx, ny, frames, cell_m } = rob.heat;
  let a = Float32Array.from(frames);
  for (let pass = 0; pass < 2; pass++) a = blur(a, nx, ny);
  let mx = 0; for (const v of a) if (v > mx) mx = v;
  if (mx <= 0) return;
  // one pixel per cell, alpha = sqrt(time share), then scaled onto the field with smoothing (x mirrored: red left)
  const img = document.createElement("canvas");
  img.width = nx; img.height = ny;
  const ic = img.getContext("2d"), id = ic.createImageData(nx, ny);
  const n = parseInt(color.slice(1), 16), cr = (n >> 16) & 255, cg = (n >> 8) & 255, cb = n & 255;
  for (let i = 0; i < nx * ny; i++) {
    const v = a[i];
    id.data[4 * i] = cr; id.data[4 * i + 1] = cg; id.data[4 * i + 2] = cb;
    id.data[4 * i + 3] = v <= mx * 0.01 ? 0 : Math.round(255 * Math.min(0.95, 0.12 + 0.83 * Math.sqrt(v / mx)));
  }
  ic.putImageData(id, 0, 0);
  g.save();
  g.fillStyle = "rgba(255,255,255,0.35)"; g.fillRect(0, 0, T.w, T.h);
  const [x0, y0] = T.px(0, 0);
  g.translate(x0, y0);
  g.scale(-T.s * cell_m, T.s * cell_m);
  g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
  g.drawImage(img, 0, 0);
  g.restore();
}
function blur(a, nx, ny) {
  const t = new Float32Array(a.length), o = new Float32Array(a.length);
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { let s = 0, k = 0; for (let d = -1; d <= 1; d++) { const xx = x + d; if (xx >= 0 && xx < nx) { s += a[y * nx + xx]; k++; } } t[y * nx + x] = s / k; }
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { let s = 0, k = 0; for (let d = -1; d <= 1; d++) { const yy = y + d; if (yy >= 0 && yy < ny) { s += t[yy * nx + x]; k++; } } o[y * nx + x] = s / k; }
  return o;
}
function drawPath(g, T, rob, color) {
  const p = rob.path, n = p.x.length;
  g.save(); g.lineCap = "round"; g.lineJoin = "round";
  g.fillStyle = "rgba(255,255,255,0.3)"; g.fillRect(0, 0, T.w, T.h);
  let first = null, last = null;
  for (let i = 1; i < n; i++) {
    if (p.x[i - 1] === null || p.x[i] === null) continue;
    const a = T.px(p.x[i - 1], p.y[i - 1]), b = T.px(p.x[i], p.y[i]);
    if (!first) first = a; last = b;
    const coasted = p.status[i] === "c" || p.status[i - 1] === "c";
    g.globalAlpha = coasted ? 0.45 : 0.9; g.setLineDash(coasted ? [3, 3] : []); g.lineWidth = coasted ? 1 : 1.6; g.strokeStyle = color;
    g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke();
  }
  g.globalAlpha = 1; g.setLineDash([]);
  if (first) { g.beginPath(); g.arc(...first, 4, 0, Math.PI * 2); g.fillStyle = "#fff"; g.fill(); g.lineWidth = 2; g.strokeStyle = "#111"; g.stroke(); }
  if (last) { const [x, y] = last; g.lineWidth = 2.5; g.strokeStyle = "#111"; g.beginPath(); g.moveTo(x - 4, y - 4); g.lineTo(x + 4, y + 4); g.moveTo(x + 4, y - 4); g.lineTo(x - 4, y + 4); g.stroke(); }
  g.restore();
}

export function fieldKey(mode) {
  return mode === "heat"
    ? `<div class="chart-key"><span class="dim">Darker = more time there during the match (smoothed; includes estimated positions). Red end left, far side on top.</span></div>`
    : `<div class="chart-key"><span><i class="sw-line"></i>detected</span><span><i class="sw-line dashed"></i>estimated (coasted)</span><span>○ start · ✕ end</span><span class="dim">red end left, far side on top</span></div>`;
}

// ---------------------------------------------------------------- tables
export function scoutingTable(meta) {
  const rows = (meta.tables.scouting_summary || []).slice().sort((a, b) => SLOTS.indexOf(a.slot) - SLOTS.indexOf(b.slot));
  if (!rows.length) return `<p class="dim">No scouting_summary.csv for this match.</p>`;
  const rng = (e, l, h) => `~${fmt(e)} <span class="dim">(${fmt(l)}–${fmt(h)})</span>`;
  return `<table class="data"><thead><tr><th>Team</th><th class="n">Distance ft</th><th class="n">Detected</th><th class="n" title="seconds spent scoring or passing">Scoring s</th>
    <th class="n">Auto fuel (est.)</th><th class="n">Teleop fuel (est.)</th><th class="n">Total fuel (est.)</th><th class="n">Share of alliance</th>
    <th class="n">Hub shots</th><th class="n">While hub off</th><th>Grade</th></tr></thead><tbody>
    ${rows.map((r) => isAbsent(meta, r.slot) ? `<tr class="absent"><td><b>${teamHtml(meta, r.slot, (t) => teamLink(t, meta.event_key))}</b></td><td colspan="10" class="dim">did not play</td></tr>` : isDoubtful(meta, r.slot) ? `<tr class="doubt"><td><b>${teamHtml(meta, r.slot, (t) => teamLink(t, meta.event_key))}</b></td><td colspan="10" class="dim">numbers left out</td></tr>` : `<tr><td><b>${teamHtml(meta, r.slot, (t) => teamLink(t, meta.event_key))}</b></td><td class="n">${ftNum(r.distance_m)}</td><td class="n">${pct(r.detected_frac)}</td>
      <td class="n">${fmt(r.seconds_shooting, 1)}</td><td class="n">${rng(r.auto_fuel_est, r.auto_fuel_low, r.auto_fuel_high)}</td>
      <td class="n">${rng(r.teleop_fuel_est, r.teleop_fuel_low, r.teleop_fuel_high)}</td><td class="n">${rng(r.total_fuel_est, r.total_fuel_low, r.total_fuel_high)}</td>
      <td class="n">${pct(r.share_of_alliance_fuel)} <span class="dim">(${pct(r.share_low)}–${pct(r.share_high)})</span></td>
      <td class="n">${fmt(r.hub_launches_detected)}</td><td class="n">${fmt(r.wasted_hub_launches)}</td><td><span class="grade g${esc(r.confidence)}">${esc(r.confidence)}</span></td></tr>`).join("")}
    </tbody></table>
    ${periodTable(meta)}`;
}

function periodTable(meta) {
  const rf = meta.tables.robot_fuel || [];
  if (!rf.length) return "";
  const PERIODS = periodsOf(meta);
  return `<table class="data"><thead><tr><th>Team</th>${PERIODS.map((p) => `<th class="n">${PERIOD_LABEL[p]}</th>`).join("")}<th class="n">Total</th></tr></thead><tbody>
    ${SLOTS.map((s) => {
      if (isAbsent(meta, s)) return `<tr class="absent"><td><b>${teamHtml(meta, s, (t) => teamLink(t, meta.event_key))}</b></td><td colspan="${PERIODS.length + 1}" class="dim">did not play</td></tr>`;
      if (isDoubtful(meta, s)) return `<tr class="doubt"><td><b>${teamHtml(meta, s, (t) => teamLink(t, meta.event_key))}</b></td><td colspan="${PERIODS.length + 1}" class="dim">numbers left out</td></tr>`;
      const by = fuelByPeriod(meta, s);
      const cell = (p) => (by[p] ? `${fmt(by[p].fuel_est)} <span class="dim">(${fmt(by[p].fuel_low)}–${fmt(by[p].fuel_high)})</span>` : "–");
      return `<tr><td><b>${teamHtml(meta, s, (t) => teamLink(t, meta.event_key))}</b></td>${PERIODS.map((p) => `<td class="n">${cell(p)}</td>`).join("")}<td class="n">${cell("total")}</td></tr>`;
    }).join("")}</tbody></table><p class="note small">Estimated balls scored per robot and period (low–high in brackets). Periods by the estimated time of the shot; auto includes the transition.</p>`;
}

export function allianceTable(meta) {
  const rows = meta.tables.alliance_fuel || [];
  if (!rows.length) return `<p class="dim">No alliance_fuel.csv for this match.</p>`;
  // human-player and unattributed low-high are the spread over the pipeline's alternative assumptions, not the kind of
  // range the robots have since 14 Dec 2026; beside the new robot ranges they are left out
  const spread = !fuelMethod(meta).range;
  return `<table class="data"><thead><tr><th>Alliance</th><th>Period</th><th class="n" title="balls counted by the score bar, placed in the period they were shot in, by estimate">Counted, by when shot</th><th class="n">Robots (est.)</th><th class="n">Human player (est.)</th><th class="n">Unattributed</th></tr></thead><tbody>
    ${rows.map((r) => `<tr><td>${esc(r.alliance)}</td><td>${esc(PERIOD_LABEL[r.period] || r.period)}</td><td class="n">${fmt(r.counter_balls)}</td><td class="n">${fmt(r.robots_est)}</td>
      <td class="n">${fmt(r.human_player)}${spread ? ` <span class="dim">(${fmt(r.human_player_low)}–${fmt(r.human_player_high)})</span>` : ""}</td>
      <td class="n">${fmt(r.unattributed)}${spread ? ` <span class="dim">(${fmt(r.unattributed_low)}–${fmt(r.unattributed_high)})</span>` : ""}</td></tr>`).join("")}
    </tbody></table><p class="note small">Alliance totals are the score-bar counter (exact by construction); each counted ball is placed in the period it was shot in, by estimate, so per period these differ from the official counts above; the robots / human player / unattributed split is estimated.</p>${doubtNote(rows)}`;
}

// alliance_fuel "robots_in_doubt" (export, possible no-show): balls the estimate credits to a robot that may not have
// played; they stay in the robots' column (the counter is exact) but are not shown for any robot
function doubtNote(rows) {
  const parts = rows.filter((r) => r.period === "total" && r.robots_in_doubt > 0).map((r) => `${r.robots_in_doubt} of the ${esc(r.alliance)} robots' ${fmt(r.robots_est)}`);
  return parts.length ? `<p class="note small">Robots (est.) includes balls credited to a robot that may not have played (${parts.join("; ")}). They are not shown for any robot and not given to the others.</p>` : "";
}

export function teamTable(entries) {
  // entries: [{meta, slot}]
  const rows = [
    ["Slot / alliance", (m, s) => `${s} · ${m.robots[s].alliance}`],
    ["Result (official, TBA)", (m, s) => resultCell(m, s)],
    ["Alliance fuel (official, TBA)", (m, s) => { const t = m.tba, a = m.robots[s].alliance; const h = t && t[a] && t[a].hub; return h && Number.isFinite(h.totalCount) ? `${h.totalCount} <span class="dim">(${h.autoCount} + ${h.teleopCount})</span>` : "–"; }],
    ["Total fuel (est.)", (m, s) => { const r = scoutRow(m, s); return r ? `~${fmt(r.total_fuel_est)} <span class="dim">(${fmt(r.total_fuel_low)}–${fmt(r.total_fuel_high)})</span>` : "–"; }],
    ["Auto fuel (est.)", (m, s) => { const r = scoutRow(m, s); return r ? `~${fmt(r.auto_fuel_est)} <span class="dim">(${fmt(r.auto_fuel_low)}–${fmt(r.auto_fuel_high)})</span>` : "–"; }],
    ["Teleop fuel (est.)", (m, s) => { const r = scoutRow(m, s); return r ? `~${fmt(r.teleop_fuel_est)} <span class="dim">(${fmt(r.teleop_fuel_low)}–${fmt(r.teleop_fuel_high)})</span>` : "–"; }],
    ["Share of alliance fuel", (m, s) => { const r = scoutRow(m, s); return r ? `${pct(r.share_of_alliance_fuel)} <span class="dim">(${pct(r.share_low)}–${pct(r.share_high)})</span>` : "–"; }],
    ["Confidence grade", (m, s) => { const r = scoutRow(m, s); return r && r.confidence ? `<span class="grade g${esc(r.confidence)}">${esc(r.confidence)}</span>` : "–"; }],
    ["Seconds scoring and passing", (m, s) => fmt((scoutRow(m, s) || {}).seconds_shooting, 1)],
    ["Hub shots detected", (m, s) => fmt((scoutRow(m, s) || {}).hub_launches_detected)],
    ["Distance (ft)", (m, s) => ftNum((summaryRow(m, s) || {}).distance_m)],
    ["Mean speed (ft/s)", (m, s) => ftNum((summaryRow(m, s) || {}).mean_speed_mps, 1)],
    ["Detected", (m, s) => pct((summaryRow(m, s) || {}).detected_frac)],
    ...STYLE.zones.filter((z) => z !== "outside").map((z) => [`${STYLE.zone_short[z] || z} (s)`, (m, s) => fmt((summaryRow(m, s) || {})["s_" + z], 1)]),
  ];
  return `<table class="data"><thead><tr><th></th>${entries.map((e) => `<th class="n">${matchLink(e.meta)}</th>`).join("")}</tr></thead><tbody>
    ${rows.map(([lab, fn], k) => `<tr><td>${esc(lab)}</td>${entries.map((e) => `<td class="n">${k < 3 || !(isAbsent(e.meta, e.slot) || isDoubtful(e.meta, e.slot)) ? fn(e.meta, e.slot) : k === 3 ? (isAbsent(e.meta, e.slot) ? `<span class="dnp">did not play</span>` : `<span class="maybe">may not have played</span>`) : `<span class="dim">–</span>`}</td>`).join("")}</tr>`).join("")}
    </tbody></table>`;
}

// the team's alliance result in a match, from TBA: "W 373–356" (own score first)
function resultCell(m, s) {
  const t = m.tba, a = m.robots[s].alliance, o = a === "red" ? "blue" : "red";
  if (!t || t[a].score === null || t[o].score === null) return "–";
  const r = t.winner === a ? "W" : t.winner === o ? "L" : "T";
  return `<span class="res ${r}">${r}</span> ${t[a].score}–${t[o].score}${t[a].rp !== null && t[a].rp !== undefined ? ` <span class="dim">· ${t[a].rp} RP</span>` : ""}`;
}
