// Auto view: the autonomous period only.
//  - By match (/auto/<match>): the auto video with the live overlay (shared with Playback) synced to a scrubber over the
//    auto period, all six auto paths on the field (camera orientation), and one card per robot with its routine.
//  - By team (/autoteam/<team>): that team's auto paths from every match it played, rotated into a common
//    "own alliance" frame, overlaid on one field and as small multiples, with per-match auto fuel.
// By match, the field beside the video is the 2D map (default) or the 3D replay, switched by the "Field: 3D | 2D"
// row as on the match page (js/field3d.js FieldView with this view as its clock; the choice is kept under its own
// key, "frcdash.autoFieldView"). By team stays 2D only.
// The facts (zones in order, scoring bursts, start lane, ...) come from the exporter (meta.auto, metres and seconds);
// this file only words them and converts units (data.js).
import { SLOTS, loadMatch, trackAt, shootingAt, fuelActionAt, teamLabel, teamShort, teamText, teamHtml, idMark, isAbsent, isDoubtful, esc, fmtFt, fmtVideoTime, gradeTip, fuelCaveat, moveLabel, notSeenAt, notSeenText, NOT_SEEN_S, seenWord, VIEW_TEXT } from "./data.js";
import { STYLE, slotColor, slotShape, fitCanvas, fieldTransform, drawField, drawMarker, drawRays, drawLabel, labelSize,
  placeLabels, markerPath, withAlpha, OWN_COLORS, drawViewMark, VIEW_MARK_SVG } from "./draw.js";
import { drawVideoOverlay, shapeSvg, buildVideoControls, syncVideoControls, LAYERS, snapToVideo, NOT_SEEN_ALPHA, NOT_SEEN_LABEL_ALPHA, NOT_SEEN_KEY, VIEW_KEY } from "./playback.js";
import { Player, loadPref, savePref } from "./player.js";
import { bindTimelinePointer } from "./touch.js";
import { teamLink, tbaTeamLink, nickSpan, matchLink, offTag } from "./tba.js";
import { FieldView, AUTO_STORE_KEY } from "./field3d.js";

const $ = (id) => document.getElementById(id);
const SRC_W = 1920;
const TICK_S = 5; // time ticks along the paths
// categorical colours for matches in the team view (distinct on the light field; not red/blue so they do not read as
// alliances); cycles after ten matches
export const MATCH_COLORS = ["#e8590c", "#1971c2", "#2b8a3e", "#862e9c", "#c2255c", "#0b7285", "#8d5524", "#5c940d", "#364fc7", "#e67700"];


// ------------------------------------------------------------------ geometry and wording
// The REBUILT field is point-symmetric between the alliances (towers, depots, outposts and AprilTags of one alliance
// are those of the other rotated 180 degrees about the field centre; a mirror would swap the depot and outpost
// sides). So a blue robot's path is rotated into the red frame: own wall at x = length (drawn on the left), outpost
// near side (bottom), depot far side (top). The exporter uses the same transform for lanes (dashboard_export.own_xy).
export function ownXY(field, x, y, alliance) {
  return alliance === "blue" ? [field.length - x, field.width - y] : [x, y];
}

const LANE = {
  outpost_trench: { at: "at the outpost-side trench", side: "on the outpost side", short: "outpost trench" },
  outpost_bump: { at: "at the outpost-side bump", side: "on the outpost side", short: "outpost bump" },
  hub: { at: "in front of the hub", side: "in the middle", short: "hub" },
  depot_bump: { at: "at the depot-side bump", side: "on the depot side", short: "depot bump" },
  depot_trench: { at: "at the depot-side trench", side: "on the depot side", short: "depot trench" },
};
const ZONE_WORD = {
  own_az: "own alliance zone", own_band: "own hub/bump/trench line", neutral: "neutral zone",
  opp_band: "opponent's hub/bump/trench line", opp_az: "opponent alliance zone", outside: "outside the field",
};
const ZONE_SHORT = { own_az: "own AZ", own_band: "own line", neutral: "neutral", opp_band: "opp. line", opp_az: "opp. AZ", outside: "outside" };
// own-relative zone -> the colour of the real zone it maps to (red frame), as in the Robots view
const ZONE_REAL = { own_az: "red_alliance_zone", own_band: "red_hub_bump_trench", neutral: "neutral_zone",
  opp_band: "blue_hub_bump_trench", opp_az: "blue_alliance_zone", outside: "outside" };
const zoneColor = (z) => (STYLE.zone_color && STYLE.zone_color[ZONE_REAL[z]]) || "#777";

const fmtS = (t) => (Number.isFinite(t) ? t.toFixed(1) : "–");
const fmtRange = (a, b) => `${fmtS(a)}–${fmtS(b)} s`;
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

// path quality from the share of auto frames with a matched detection and the longest estimated gap
export function quality(r) {
  if (!r || !r.has_track) return "uncertain";
  if (r.detected_frac >= 0.8 && r.longest_gap_s <= 2.5) return "good";
  if (r.detected_frac >= 0.5) return "partial";
  return "uncertain";
}
const QUAL_LABEL = { good: "path well tracked", partial: "path partly estimated", uncertain: "path uncertain" };

function startPhrase(r, lanes) {
  const s = r.start, ln = LANE[s.lane] || LANE.hub;
  const lineDepth = (lanes && lanes.starting_line_depth) || 4.03;
  if (s.depth_m < lineDepth - 1.4) return `starts back near the alliance wall ${ln.side}`;
  if (s.depth_m <= lineDepth + 1.2) return `starts on the starting line ${ln.at}`;
  return `starts ${ln.side} in the ${ZONE_WORD[s.zone] || "field"}`;
}

function shotWhere(b) {
  const where = b.zone === "own_az" ? `from the own alliance zone (${(LANE[b.lane] || LANE.hub).short} side)` : `from the ${ZONE_WORD[b.zone] || b.zone}`;
  return `${where}, ~${fmtFt(b.hub_dist_m)} from the hub`;
}

// Moves between the main zones; band (hub/bump/trench line) visits become "via ..." on the move that crosses them.
function moves(r) {
  const out = [];
  let via = null;
  // a band visit is a place of its own when the robot stays there (>= 2 s), otherwise a crossing ("via")
  const main = (z) => z.zone === "own_az" || z.zone === "neutral" || z.zone === "opp_az" || z.zone === "outside" || z.t1 - z.t0 >= 2;
  let cur = r.zones.length ? r.zones[0].zone : null;
  if (cur && !main(r.zones[0])) { via = r.zones[0]; cur = cur.startsWith("own") ? "own_az" : "opp_az"; } // started on the line
  for (let i = 1; i < r.zones.length; i++) {
    const z = r.zones[i];
    if (!main(z)) { via = z; continue; }
    if (z.zone !== cur) out.push({ to: z.zone, lane: z.lane, t: z.t0, via, det: z.det, viaDet: via ? via.det : 1 });
    cur = z.zone; via = null;
  }
  return out;
}

function viaWord(v) {
  if (!v) return "";
  const ln = v.lane || "";
  if (ln.endsWith("trench")) return ` through the ${ln.startsWith("outpost") ? "outpost" : "depot"}-side trench`;
  if (ln.endsWith("bump")) return ` over the ${ln.startsWith("outpost") ? "outpost" : "depot"}-side bump`;
  return "";
}

// One plain-language line, generated only from the data. When the robot was not detected for most of auto, it says
// the path is uncertain and lists only the stretches where it was seen, instead of narrating the estimated path.
export function describeAuto(r, auto, falseLaunches) {
  if (!r || !r.has_track) return { text: "No track in auto.", q: "uncertain" };
  const q = quality(r), parts = [];
  const shots = r.bursts || [];
  const shotTxt = () => {
    if (!shots.length) return r.launches && r.launches.length ? `${r.launches.length} shot${r.launches.length > 1 ? "s" : ""} detected but no sustained scoring` : "no scoring detected";
    if (falseLaunches) return `shots detected at ${shots.map((b) => fmtRange(b.t0, b.t1)).join(" and ")} are treated as false by the fuel estimate (balls off a hub nearby)`;
    return shots.map((b, i) => `${i ? "again " : "shoots "}${shotWhere(b)} at ${fmtRange(b.t0, b.t1)}${b.det < 0.5 ? " (position estimated)" : ""}`).join("; ");
  };
  if (q === "uncertain") {
    const seen = r.zones.filter((z) => z.det >= 0.6 && z.t1 - z.t0 >= 0.8);
    parts.push(`Path uncertain: detected for only ${Math.round(r.detected_frac * 100)}% of auto (longest gap ${fmtS(r.longest_gap_s)} s)`);
    parts.push(seen.length ? `seen in the ${seen.map((z) => `${ZONE_WORD[z.zone]} ${fmtRange(z.t0, z.t1)}`).join(", ")}` : "not seen long enough to say where it went");
    parts.push(shotTxt());
    return { text: parts.join("; ") + ".", q };
  }
  // start
  const startSeen = r.start.status === "d" || (r.first_detected_s !== null && r.first_detected_s <= 0.6);
  parts.push(startSeen ? startPhrase(r, auto.lanes_m) : `start not seen (first detected at ${fmtS(r.first_detected_s)} s)`);
  // route
  const mv = moves(r);
  if (!mv.length) {
    parts.push(r.distance_m < 0.5 ? "stays where it starts" : `stays in the ${ZONE_WORD[r.zones[0].zone]} (moves ${fmtFt(r.distance_m)})`);
  } else {
    const words = mv.map((m, i) => {
      const est = m.det < 0.5 || m.viaDet < 0.5 ? " (estimated)" : "";
      const band = m.to === "own_band" || m.to === "opp_band" ? ` (${(LANE[m.lane] || {}).short || ""})` : "";
      const verb = m.to === "own_az" ? (i ? "returns to the own alliance zone" : "drives into the own alliance zone") : `drives to the ${ZONE_WORD[m.to]}${band}`;
      return `${verb}${viaWord(m.via)} at ${fmtS(m.t)} s${est}`;
    });
    parts.push(words.join(", "));
  }
  parts.push(shotTxt());
  let text = parts.join("; ");
  if (q === "partial") text += `. Partly estimated: detected ${Math.round(r.detected_frac * 100)}% of auto`;
  return { text: cap(text) + ".", q };
}

// auto path samples: [{x, y, d (detected), t (s from auto start), f (frame)}] or null for gaps
export function autoPoints(r, auto, field, own = false) {
  const p = r.path, out = [];
  for (let i = 0; i < p.x.length; i++) {
    if (p.x[i] === null) { out.push(null); continue; }
    const [x, y] = own ? ownXY(field, p.x[i], p.y[i], r.alliance) : [p.x[i], p.y[i]];
    const f = p.f0 + i * p.step;
    out.push({ x, y, d: p.status[i] === "d", t: (f - auto.a0) / auto.fps, f });
  }
  return out;
}

// path: detected segments solid, estimated (coasted) segments dashed and thinner; chevrons show the direction
function strokePath(g, T, pts, color, { lw = 2.4, alpha = 1, chevrons = false, upto = Infinity, skip = null } = {}) {
  g.save(); g.lineCap = "round"; g.lineJoin = "round"; g.strokeStyle = color;
  for (let i = 1; i < pts.length; i++) {
    const p = pts[i - 1], q = pts[i];
    if (!p || !q || q.f > upto || (skip && (skip(p.f) || skip(q.f)))) continue;
    const est = !p.d || !q.d;
    g.globalAlpha = alpha * (est ? 0.6 : 1);
    g.setLineDash(est ? [Math.max(3, lw * 1.6), Math.max(3, lw * 1.6)] : []);
    g.lineWidth = est ? Math.max(1, lw * 0.6) : lw;
    const a = T.px(p.x, p.y), b = T.px(q.x, q.y);
    g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke();
  }
  g.setLineDash([]);
  if (chevrons) {
    let acc = 0;
    const every = 1.6; // metres of path between arrowheads
    for (let i = 1; i < pts.length; i++) {
      const p = pts[i - 1], q = pts[i];
      if (!p || !q) continue;
      const dl = Math.hypot(q.x - p.x, q.y - p.y);
      acc += dl;
      if (acc < every || dl < 0.02) continue;
      acc = 0;
      const a = T.px(p.x, p.y), b = T.px(q.x, q.y), ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
      const s = Math.max(3.5, lw * 1.8), cx = (a[0] + b[0]) / 2, cy = (a[1] + b[1]) / 2;
      g.globalAlpha = alpha * (p.d && q.d ? 1 : 0.6);
      g.beginPath();
      g.moveTo(cx + s * Math.cos(ang), cy + s * Math.sin(ang));
      g.lineTo(cx + s * Math.cos(ang + 2.5), cy + s * Math.sin(ang + 2.5));
      g.lineTo(cx + s * Math.cos(ang - 2.5), cy + s * Math.sin(ang - 2.5));
      g.closePath(); g.fillStyle = color; g.fill(); g.lineWidth = 1; g.strokeStyle = "rgba(20,20,20,0.8)"; g.stroke();
    }
  }
  g.restore();
}

// start: marker in the start's status style (filled = seen, hollow + dashed ring = estimated) inside a solid
// double ring; end: a cross
function startMarker(g, x, y, color, detected, size, shapeOf = null) {
  g.save();
  g.beginPath(); g.arc(x, y, size * 2.05, 0, Math.PI * 2); g.lineWidth = 3.5; g.strokeStyle = "#fff"; g.stroke();
  g.lineWidth = 1.6; g.strokeStyle = "#111"; g.stroke();
  g.restore();
  if (shapeOf) drawMarker(g, x, y, shapeOf, size, { coasted: !detected, outline: "#111", ring: size * 1.55 });
  else {
    g.save(); g.beginPath(); g.arc(x, y, size, 0, Math.PI * 2);
    if (detected) { g.fillStyle = color; g.fill(); g.lineWidth = 1.5; g.strokeStyle = "#111"; g.stroke(); }
    else { g.lineWidth = 2.2; g.strokeStyle = color; g.setLineDash([3, 2]); g.stroke(); }
    g.restore();
  }
}
function endMarker(g, x, y, color, s = 4.5) {
  g.save(); g.lineCap = "round";
  for (const [lw, c] of [[4, "#111"], [2, color]]) {
    g.lineWidth = lw; g.strokeStyle = c; g.beginPath();
    g.moveTo(x - s, y - s); g.lineTo(x + s, y + s); g.moveTo(x + s, y - s); g.lineTo(x - s, y + s); g.stroke();
  }
  g.restore();
}
function tickDots(g, T, pts, color, { labels = false, fs = 10, dur = 20 } = {}) {
  g.save();
  for (let t = TICK_S; t < dur - 0.5; t += TICK_S) {
    let best = null;
    for (const p of pts) if (p && (!best || Math.abs(p.t - t) < Math.abs(best.t - t))) best = p;
    if (!best || Math.abs(best.t - t) > 0.25) continue;
    const [x, y] = T.px(best.x, best.y);
    g.beginPath(); g.arc(x, y, 3.6, 0, Math.PI * 2); g.fillStyle = "#fff"; g.fill(); g.lineWidth = 1.8; g.strokeStyle = color; g.stroke();
    if (labels) {
      g.font = `700 ${fs}px system-ui, sans-serif`; g.textAlign = "left"; g.textBaseline = "middle";
      g.lineWidth = 3; g.strokeStyle = "rgba(255,255,255,0.9)"; g.strokeText(`${t}s`, x + 5, y - 6);
      g.fillStyle = "#1a1a1a"; g.fillText(`${t}s`, x + 5, y - 6);
    }
  }
  g.restore();
}
function burstMarks(g, T, r, color, { labels = false, fs = 10, falseL = false } = {}) {
  for (const b of r.bursts || []) {
    const [x, y] = T.px(b.x, b.y);
    drawRays(g, x, y, 5, 10, falseL ? STYLE.shoot_false_color : STYLE.shoot_color, 2);
    if (labels) {
      const t = `shoot ${fmtRange(b.t0, b.t1)}`;
      g.save(); g.font = `600 ${fs}px system-ui, sans-serif`; g.textAlign = "center"; g.textBaseline = "top";
      g.lineWidth = 3; g.strokeStyle = "rgba(255,255,255,0.9)"; g.strokeText(t, x, y + 11);
      g.fillStyle = "#1a1a1a"; g.fillText(t, x, y + 11); g.restore();
    }
  }
}

function fuelText(r, meta, withGrade = true) {
  const fu = r && r.fuel;
  if (!fu || fu.fuel_est === null || fu.fuel_est === undefined) return `<span class="dim">no fuel estimate</span>`;
  return `<span class="big">~${fu.fuel_est}</span> <span class="dim">range ${fu.fuel_low}–${fu.fuel_high}</span>` +
    (withGrade && fu.confidence && fu.confidence !== "-" ? ` <span class="grade g${esc(fu.confidence)}" title="${esc(gradeTip(meta, "confidence grade of the auto estimate"))}">${esc(fu.confidence)}</span>` : "") +
    ` <span class="est-tag">estimate</span>`;
}

function zoneChips(r) {
  return `<div class="zchips">${r.zones.map((z) => {
    const est = z.det < 0.5;
    const ln = (z.zone === "own_band" || z.zone === "opp_band") ? ` (${(LANE[z.lane] || {}).short || ""})` : "";
    return `<span class="zchip ${est ? "est" : ""}" style="--zc:${zoneColor(z.zone)}" title="${esc(ZONE_WORD[z.zone])}${esc(ln)}: ${fmtRange(z.t0, z.t1)}, detected ${Math.round(z.det * 100)}% of that time${est ? " (mostly estimated)" : ""}">${esc(ZONE_SHORT[z.zone])}${esc(ln)} <span class="dim">${fmtS(z.t0)}</span></span>`;
  }).join("")}</div>`;
}
function shotsList(r, falseL) {
  if (!(r.bursts || []).length) return `<span class="dim">none detected${r.launches && r.launches.length ? ` (${r.launches.length} isolated shot${r.launches.length > 1 ? "s" : ""})` : ""}</span>`;
  return r.bursts.map((b) => `<div>${fmtRange(b.t0, b.t1)} · ${esc(shotWhere(b))} · ${b.hub_launches} hub shot${b.hub_launches === 1 ? "" : "s"} detected${b.det < 0.5 ? ` <span class="est">position estimated</span>` : ""}${falseL ? ` <span class="dim">(treated as false)</span>` : ""}</div>`).join("");
}

// official auto fuel per alliance (TBA) beside the score bar's count at the end of auto
function officialAuto(meta) {
  const row = meta.tba && meta.tba.periods && meta.tba.periods.find((r) => r.period === "auto");
  if (!row) return "";
  const part = (a) => `${a} <b>${row[a].official ?? "–"}</b>${Number.isFinite(row[a].bar) ? ` <span class="dim">(score bar ${row[a].bar})</span>` : ""}`;
  return ` <br>Official auto fuel, alliance totals: ${part("red")} · ${part("blue")} ${offTag()} <span class="dim">— TBA has no per-robot split.</span>`;
}

// ================================================================== the view
export class AutoView {
  constructor(app) {
    this.app = app;
    this.overlay = $("aOverlay"); this.mapC = $("aMap"); this.scC = $("aScrub"); this.atMapC = $("atMap");
    this.m = null; this.frame = 0;
    this.mapStatic = null; this.scStatic = null;
    this.loopOn = loadPref("autoLoop", false); this.crop = loadPref("autoCrop", true);
    this.overlayOn = loadPref("overlayOn", false);
    this.team = null; this.entries = []; this.atHidden = new Set(); this.atHi = null; this.atPinned = null;
    this.mode = "match";
    this.player = new Player({ wrap: $("aVideoWrap"), video: $("aVideo"), ytBox: $("aYtBox"), msg: $("aVideoMsg"),
      onFrame: (f) => this.onFrame(f), onState: () => this.onState() });
    this.bind();
    // the field: 2D map (default) or the 3D replay, driven by this view's player (js/field3d.js)
    this.fv = new FieldView(app, { page: () => this, storeKey: AUTO_STORE_KEY, defaultView: "2d",
      els: { seg: $("aFieldSeg"), note: $("aFieldNote"), box: $("aField3d"), root: $("aField3dRoot"),
        loading: $("aField3dLoading"), map2d: [$("aMapWrap"), $("aMapTools")], pick: null,
        cam: $("aFieldCam"), labels: $("aFieldLabels") } });
    const ro = new ResizeObserver(() => this.layout());
    for (const el of [$("aVideoWrap"), this.mapC, $("aScrubWrap"), this.atMapC]) ro.observe(el);
  }

  get pb() { return this.app.pb; }
  get layers() { return this.pb.layers; }
  get auto() { return this.m && this.m.meta.auto; }
  get selected() { return this.app.selected; }
  visible(s) { return this.pb.visible(s); }
  active() { return this.app.view === "auto" && this.mode === "match" && this.m && this.auto; }

  // ------------------------------------------------------------------ controls
  bind() {
    buildVideoControls("a", this, { layers: LAYERS.filter(([k]) => k !== "flights") });
    $("aBackBtn").onclick = () => this.step(-1);
    $("aFwdBtn").onclick = () => this.step(1);
    $("aBack1Btn").onclick = () => this.seekSeconds(-1);
    $("aFwd1Btn").onclick = () => this.seekSeconds(1);
    $("aPrevBtn").onclick = () => this.jumpTick(-1);
    $("aNextBtn").onclick = () => this.jumpTick(1);
    $("aLoopBtn").onclick = () => { this.loopOn = !this.loopOn; savePref("autoLoop", this.loopOn); this.onState(); };
    this.overlay.addEventListener("click", (e) => this.pick(e, this.vMarks, this.overlay, 30));
    this.mapC.addEventListener("click", (e) => this.pick(e, this.mMarks, this.mapC, 28));
    $("aRobotPick").addEventListener("click", (e) => { const b = e.target.closest("[data-pick]"); if (b) this.app.select(b.dataset.pick === "" || b.dataset.pick === this.selected ? null : b.dataset.pick); });
    $("aCards").addEventListener("click", (e) => {
      if (e.target.closest("button, a, summary")) return;
      const c = e.target.closest(".acard"); if (c) this.app.select(c.dataset.slot === this.selected ? null : c.dataset.slot);
    });
    $("aCards").addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || e.target.closest("button, a, summary")) return;
      const c = e.target.closest(".acard"); if (c) this.app.select(c.dataset.slot === this.selected ? null : c.dataset.slot);
    });
    $("autoModeSeg").onclick = (e) => {
      const b = e.target.closest("[data-amode]"); if (!b) return;
      if (b.dataset.amode === "team") this.app.go("autoteam", this.app.team && this.app.index.teams[this.app.team] ? this.app.team : this.app.defaultTeam());
      else this.app.go("auto", this.app.matchId || this.app.index.matches[0].id);
    };
    $("atLegend").addEventListener("click", (e) => {
      const b = e.target.closest("[data-k]"); if (!b) return;
      if (b.dataset.k === "all") { this.atHidden = new Set(); }
      else if (b.dataset.k === "only") { if (this.atPinned !== null) this.atHidden = new Set(this.entries.map((_, i) => i).filter((i) => i !== this.atPinned)); }
      else {
        const k = +b.dataset.k;
        if (e.altKey || e.shiftKey) { this.atHidden = new Set(this.entries.map((_, i) => i).filter((i) => i !== k)); }
        else this.atHidden.has(k) ? this.atHidden.delete(k) : this.atHidden.add(k);
      }
      this.renderLegend(); this.drawTeamMap();
    });
    for (const el of [$("atLegend"), $("atGrid")]) {
      el.addEventListener("mouseover", (e) => { if (this.atPinned !== null) return; const b = e.target.closest("[data-k]"); const k = b && /^\d+$/.test(b.dataset.k) ? +b.dataset.k : null; if (k !== this.atHi) { this.atHi = k; this.drawTeamMap(); this.markHi(); } });
      el.addEventListener("mouseleave", () => { if (this.atPinned !== null) return; this.atHi = null; this.drawTeamMap(); this.markHi(); });
    }
    // tap (or click) a match card: highlight that match on the overlay map until tapped again (touch path for hover)
    $("atGrid").addEventListener("click", (e) => {
      if (e.target.closest("button, a, summary")) return;
      const c = e.target.closest(".at-card"); if (!c) return;
      const k = +c.dataset.k;
      this.atPinned = this.atPinned === k ? null : k; this.atHi = this.atPinned;
      this.renderLegend(); this.drawTeamMap(); this.markHi();
    });
    document.addEventListener("click", (e) => {
      const b = e.target.closest("[data-auto]"); if (!b) return;
      this.app.selected = b.dataset.slot || null; this.app.go("auto", b.dataset.auto);
    });
    this.bindScrub();
    this.onState();
  }
  onState() {
    syncVideoControls("a", this);
    $("aLoopBtn").classList.toggle("on", this.loopOn);
    $("aLoopBtn").setAttribute("aria-pressed", String(this.loopOn));
    if (this.active()) this.render(true);
  }
  toggleLayer(k) { this.pb.toggleLayer(k); }
  toggleOverlay() { this.pb.toggleOverlay(); }
  toggleCrop() { if (this.player.mode !== "local") return; this.crop = !this.crop; savePref("autoCrop", this.crop); this.onState(); }
  toggleMute() { this.player.toggleMute(); }
  bumpRate(dir) {
    const opts = this.player.rates(), i = opts.indexOf(this.player.rate);
    this.player.setRate(opts[Math.max(0, Math.min(opts.length - 1, (i < 0 ? opts.indexOf(1) : i) + dir))]);
  }
  pick(e, marks, el, radius) {
    if (!marks) return;
    const r = el.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = null, bd = radius;
    for (const k of marks) { const d = Math.hypot(k.x - x, k.y - y); if (d < bd) { bd = d; best = k.s; } }
    if (best) this.app.select(best === this.selected ? null : best);
  }

  // ------------------------------------------------------------------ match
  async showMatch(id, startFrame = null) {
    this.mode = "match";
    const m = await loadMatch(id);
    const same = this.m === m;
    this.m = m;
    $("autoMatch").classList.remove("hidden"); $("autoTeam").classList.add("hidden");
    this.setModeButtons();
    const A = m.meta.auto;
    $("autoTitle").textContent = "Autonomous period"; // the match header above names the match
    if (!A) {
      $("autoNote").textContent = "This match has no auto data in its export (no auto phase found). Re-run the exporter.";
      $("aCards").innerHTML = ""; this.fv.leave(); return;
    }
    $("autoNote").innerHTML = `Auto period = frames ${A.a0}–${A.a1 - 1} (${fmtS(A.duration_s)} s), the score bar's AUTO phase. Solid path = robot detected, dashed = position
      <b>estimated</b> between detections (tracking is weakest in auto: trust a path in proportion to its detected share). Auto fuel per robot is an <b>estimate</b> with a range.${officialAuto(m.meta)}`;
    $("aTEnd").textContent = `${fmtS(A.duration_s)} s`;
    const f0 = startFrame !== null ? Math.max(A.a0, Math.min(A.a1 - 1, startFrame)) : A.a0;
    if (!same) {
      this.frame = f0;
      this.mapStatic = null; this.scStatic = null;
      this.player.setMatch(m, f0);
      this.renderCards();
      this.renderMapKey();
      this.renderPick();
    } else {
      this.renderCards();
      if (startFrame !== null) this.seekFrame(f0);
    }
    this.layout();
    if (this.active()) this.fv.showMatch(m); // mounts the 3D view (or keeps it) only when the visitor chose 3D
  }
  setModeButtons() { for (const b of $("autoModeSeg").querySelectorAll("[data-amode]")) b.classList.toggle("on", b.dataset.amode === this.mode); }
  renderPick() {
    const m = this.m;
    $("aRobotPick").innerHTML = SLOTS.map((s) => `<button type="button" class="pick${isAbsent(m.meta, s) ? " dnp" : isDoubtful(m.meta, s) ? " maybe" : ""}" data-pick="${s}" title="${isAbsent(m.meta, s) ? `${esc(teamText(m.meta, s))}: not on the field this match` : `Select ${esc(teamText(m.meta, s))}`} (key ${SLOTS.indexOf(s) + 1})"><svg width="14" height="14" aria-hidden="true">${shapeSvg(s, 7, 7, 5.5)}</svg>${esc(teamShort(m.meta, s))}${isAbsent(m.meta, s) ? ` <span class="pk-dnp">DNP</span>` : ""}</button>`).join("") +
      `<button type="button" class="pick clear" data-pick="" title="Clear the selection (Esc)">Clear</button>`;
    this.renderPickState();
  }
  renderPickState() {
    for (const b of $("aRobotPick").querySelectorAll("[data-pick]")) {
      if (b.dataset.pick === "") { b.disabled = !this.selected; continue; } // Clear: only when a robot is selected
      const on = b.dataset.pick === this.selected; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on));
    }
  }

  // ------------------------------------------------------------------ clock (js/player.js), limited to the auto period
  get paused() { return this.player.paused; }
  play() {
    if (!this.active()) return;
    const A = this.auto;
    if (this.frame >= A.a1 - 1) this.seekFrame(A.a0);
    this.player.play();
  }
  pause() { this.player.pause(); }
  togglePlay() { if (this.paused) { this.play(); snapToVideo("autoMatch"); } else this.pause(); }
  step(df) { this.player.pause(); this.seekFrame(this.frame + df); }
  seekSeconds(ds) { this.seekFrame(this.frame + ds * this.m.fps); }
  jumpTick(dir) {
    const A = this.auto, t = (this.frame - A.a0) / A.fps;
    const k = dir > 0 ? Math.floor(t / TICK_S + 1e-6) + 1 : Math.ceil(t / TICK_S - 1e-6) - 1;
    this.seekFrame(A.a0 + Math.max(0, k * TICK_S) * A.fps);
  }
  seekFrame(f, opts) {
    if (!this.m || !this.auto) return;
    const A = this.auto;
    f = Math.max(A.a0, Math.min(A.a1 - 1, Math.round(f)));
    this.onFrame(f, true);
    this.player.seekFrame(f, opts);
  }
  onFrame(f, force = false) {
    if (!this.m || !this.auto) return;
    const A = this.auto;
    if (!this.paused && f >= A.a1 - 1) {
      // end of auto: loop (keeps playing) or stop on the last auto frame
      if (this.loopOn) { this.seekFrame(A.a0); return; }
      this.player.pause(); f = A.a1 - 1;
      this.player.seekFrame(f);
    }
    if (f < A.a0 && !this.paused) f = A.a0; // e.g. YouTube's own controls moved before auto
    f = Math.max(0, Math.min(this.m.n - 1, f));
    if (f === this.frame && !force) return;
    this.frame = f;
    this.render(force);
  }

  // ------------------------------------------------------------------ render (match)
  layout() {
    this.mapStatic = null; this.scStatic = null;
    if (this.app.view === "autoteam") this.drawTeamAll(); else if (this.app.view === "auto") this.render(true);
  }
  render(force = false) {
    if (!this.active()) return;
    this.vMarks = null;
    if (this.player.mode === "local" && this.overlayOn) { // the video overlay: local file only, when switched on
      const { ctx, w, h } = fitCanvas(this.overlay);
      ctx.clearRect(0, 0, w, h);
      this.vMarks = drawVideoOverlay(ctx, w, h, this.m, this.frame, { layers: { ...this.pb.layers, flights: false }, visible: (s) => this.visible(s), selected: this.selected });
    }
    this.drawMap();
    this.drawScrub();
    if (this.fv) this.fv.onFrame(this.frame); // the 3D field view follows this frame (js/field3d.js)
    const A = this.auto;
    $("aTNow").textContent = `${fmtS((this.frame - A.a0) / A.fps)} s`;
    $("aVNow").textContent = fmtVideoTime(this.frame / this.m.fps);
    if (force || this.lastSel !== this.selected) {
      this.lastSel = this.selected;
      this.renderPickState();
      for (const c of document.querySelectorAll("#aCards .acard")) c.classList.toggle("is-sel", c.dataset.slot === this.selected);
    }
  }

  drawMap() {
    const { ctx, w, h, dpr } = fitCanvas(this.mapC);
    if (!(w > 0 && h > 0)) { this.mMarks = null; return; } // the 2D map is hidden while the 3D field view is shown
    const field = this.app.field, T = fieldTransform(field, w, h), A = this.auto, m = this.m, sel = this.selected;
    const hiddenKey = SLOTS.filter((s) => !this.visible(s)).join(",");
    const key = `${w}x${h}|${sel}|${hiddenKey}|${m.id}`;
    const size = Math.max(5, T.s * 0.28), fs = Math.max(9, Math.min(12, T.s * 0.3));
    if (!this.mapStatic || this.mapStatic.key !== key) {
      const c = document.createElement("canvas");
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
      const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
      drawField(g, field, T, { labels: true });
      g.fillStyle = "rgba(255,255,255,0.25)"; g.fillRect(0, 0, w, h);
      const order = SLOTS.filter((s) => this.visible(s) && s !== sel).concat(sel && this.visible(sel) ? [sel] : []);
      this.pts = {};
      for (const s of SLOTS) { const r = A.robots[s]; this.pts[s] = r && r.has_track ? autoPoints(r, A, field) : []; }
      for (const s of order) {
        const r = A.robots[s]; if (!r || !r.has_track) continue;
        const dim = sel && sel !== s;
        // the whole auto path, faint: the part already driven is drawn bold on top each frame
        strokePath(g, T, this.pts[s], slotColor(s), { lw: 2.2, alpha: dim ? 0.18 : 0.42, chevrons: !dim });
        g.globalAlpha = dim ? 0.3 : 1;
        tickDots(g, T, this.pts[s], slotColor(s), { labels: !dim && (sel === s || (!sel && T.s > 34)), fs: fs - 1, dur: A.duration_s });
        burstMarks(g, T, r, slotColor(s), { labels: sel === s, fs: fs - 1, falseL: r.launches_false });
        const p0 = this.pts[s].find((p) => p), p1 = [...this.pts[s]].reverse().find((p) => p);
        if (p1) endMarker(g, ...T.px(p1.x, p1.y), slotColor(s));
        if (p0) startMarker(g, ...T.px(p0.x, p0.y), slotColor(s), p0.d, size * 0.85, s);
        g.globalAlpha = 1;
      }
      this.mapStatic = { c, key };
    }
    ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(this.mapStatic.c, 0, 0); ctx.restore();
    // driven so far: bold; current positions (full frame rate) with shooting rays and labels
    const f = this.frame, marks = [];
    for (const s of SLOTS) {
      if (!this.visible(s) || !this.pts[s] || !this.pts[s].length) continue;
      const dim = sel && sel !== s;
      // not seen (data.js notSeenAt): the bold path stops at the last seen spot and leaves the not-seen stretches
      // out; a faint hollow marker stays there
      const cur = trackAt(m, s, f), ns = cur && cur.notSeen ? notSeenAt(m, s, f) : null;
      const skip = m.notSeenRuns[s].length ? (k) => { const t = trackAt(m, s, k); return !!(t && t.notSeen); } : null;
      strokePath(ctx, T, this.pts[s], slotColor(s), { lw: sel === s ? 3.4 : 2.8, alpha: dim ? 0.35 : 1, upto: ns ? ns.lastFrame : f, skip });
      if (ns) { if (ns.last && Number.isFinite(ns.last.x)) { const [x, y] = T.px(ns.last.x, ns.last.y); marks.push({ s, x, y, coasted: true, ns: true }); } }
      else if (cur && Number.isFinite(cur.x)) { const [x, y] = T.px(cur.x, cur.y); marks.push({ s, x, y, coasted: cur.coasted, view: cur.inView }); }
    }
    for (const k of marks) {
      ctx.globalAlpha = (sel && sel !== k.s ? 0.5 : 1) * (k.ns ? NOT_SEEN_ALPHA : 1);
      if (this.pb.layers.shooting && !k.ns && shootingAt(m, k.s, f)) drawRays(ctx, k.x, k.y, size * 1.9, size * 3, m.falseSlots.has(k.s) ? STYLE.shoot_false_color : STYLE.shoot_color, Math.max(2, size * 0.28));
      if (sel === k.s) { ctx.beginPath(); ctx.arc(k.x, k.y, size * 2.4, 0, Math.PI * 2); ctx.lineWidth = 2.5; ctx.strokeStyle = "#111"; ctx.stroke(); }
      drawMarker(ctx, k.x, k.y, k.s, size, { coasted: k.coasted, outline: "#111", ring: size * 1.7 });
      if (k.view) drawViewMark(ctx, k.x + size * 1.15, k.y + size * 1.05, size);   // seen in an alliance camera
      ctx.globalAlpha = 1;
    }
    if (this.pb.layers.labels) {
      const items = marks.map((k) => { const { text: t, name } = moveLabel(m, k.s, f), sz = labelSize(ctx, t, fs); return { s: k.s, t, name, c: k.coasted, x: k.x - sz.w / 2, y: k.y - size * 1.9 - sz.h, w: sz.w, h: sz.h, anchor: [k.x, k.y] }; });
      const obst = marks.map((k) => ({ x: k.x - size * 1.7, y: k.y - size * 1.7, w: size * 3.4, h: size * 3.4 }));
      const placed = placeLabels(items, obst, [0, 0, w, h]);
      items.forEach((it, i) => { ctx.globalAlpha = (sel && sel !== it.s ? 0.55 : 1) * (marks[i].ns ? NOT_SEEN_LABEL_ALPHA : 1); drawLabel(ctx, it.t, placed[i].x, placed[i].y, it.s, it.c, fs, it.name); });
      ctx.globalAlpha = 1;
    }
    this.mMarks = marks;
  }
  renderMapKey() {
    const m = this.m;
    $("aMapKey").innerHTML = `<span class="k"><svg width="26" height="10"><line x1="1" y1="5" x2="25" y2="5" stroke="#bbb" stroke-width="2.5"/></svg>detected</span>
      <span class="k"><svg width="26" height="10"><line x1="1" y1="5" x2="25" y2="5" stroke="#bbb" stroke-width="1.5" stroke-dasharray="4 4"/></svg>estimated (not detected)</span>
      <span class="k" title="${esc(NOT_SEEN_KEY)}"><svg width="18" height="18" opacity="${NOT_SEEN_ALPHA}"><circle cx="9" cy="9" r="4.5" fill="none" stroke="#bbb" stroke-width="2"/><circle cx="9" cy="9" r="8" fill="none" stroke="#bbb" stroke-width="1.3" stroke-dasharray="3 3"/></svg>faint: not seen (a gap over ${NOT_SEEN_S} s), shown where last seen</span>${m.hasViews ? `
      <span class="k" title="${esc(VIEW_KEY)}">${VIEW_MARK_SVG}${VIEW_TEXT} (under the field view)</span>` : ""}
      <span class="k"><svg width="20" height="20"><circle cx="10" cy="10" r="8" fill="none" stroke="#fff" stroke-width="3"/><circle cx="10" cy="10" r="8" fill="none" stroke="#111" stroke-width="1.3"/><circle cx="10" cy="10" r="4" fill="#bbb"/></svg>start (hollow = start estimated)</span>
      <span class="k"><svg width="12" height="12"><path d="M2 2L10 10M10 2L2 10" stroke="#bbb" stroke-width="2"/></svg>end of auto</span>
      <span class="k"><svg width="12" height="12"><circle cx="6" cy="6" r="3.6" fill="#fff" stroke="#bbb" stroke-width="1.8"/></svg>every ${TICK_S} s</span>
      <span class="k"><svg width="14" height="12"><path d="M2 2L12 6L2 10Z" fill="#bbb"/></svg>direction</span>
      <span class="k"><svg width="18" height="18">${[...Array(8)].map((_, k) => { const a = Math.PI / 8 + k * Math.PI / 4; return `<line x1="${9 + 4 * Math.cos(a)}" y1="${9 + 4 * Math.sin(a)}" x2="${9 + 8 * Math.cos(a)}" y2="${9 + 8 * Math.sin(a)}" stroke="${STYLE.shoot_color}" stroke-width="1.6"/>`; }).join("")}</svg>scoring or passing${m.falseSlots.size ? `; grey = treated as false (${[...m.falseSlots].sort().join(", ")})` : ""}</span>
      <span class="k dim">bold = driven so far · red end left, far side on top (as the camera)</span>`;
  }

  // ------------------------------------------------------------------ scrubber (auto period only, seconds from auto start)
  scLayout(w) {
    const narrow = w < 560, G = narrow ? 76 : 104, R = narrow ? 10 : 16, top = 4, rows = {};
    const lane = matchMedia("(pointer: coarse)").matches ? 24 : 20;
    let y = top;
    rows.axis = [y, 16]; y += 20;
    for (const s of SLOTS) { rows[s] = [y, lane]; y += lane + 3; }
    const A = this.auto, n = A.a1 - A.a0;
    return { G, R, rows, H: y + 2, narrow, x: (f) => G + ((f - A.a0) / Math.max(1, n - 1)) * (w - G - R), f: (x) => A.a0 + ((x - G) / (w - G - R)) * (n - 1) };
  }
  drawScrub() {
    const wrap = $("aScrubWrap");
    const L0 = this.scLayout(wrap.clientWidth || 800);
    this.scC.style.height = L0.H + "px";
    const { ctx, w, h, dpr } = fitCanvas(this.scC);
    const L = this.scLayout(w);
    this.sc = L;
    const key = `${w}x${h}|${this.selected}|${this.m.id}|${SLOTS.filter((s) => !this.visible(s)).join(",")}`;
    if (!this.scStatic || this.scStatic.key !== key) {
      const c = document.createElement("canvas");
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
      const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.drawScrubStatic(g, L, w, h);
      this.scStatic = { c, key };
    }
    ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, this.scC.width, this.scC.height); ctx.drawImage(this.scStatic.c, 0, 0); ctx.restore();
    const x = L.x(this.frame);
    ctx.fillStyle = "#fff"; ctx.fillRect(Math.round(x) - 0.75, L.rows.axis[0] + 12, 1.5, h - L.rows.axis[0] - 12);
    ctx.beginPath(); ctx.moveTo(x - 5, L.rows.axis[0] + 10); ctx.lineTo(x + 5, L.rows.axis[0] + 10); ctx.lineTo(x, L.rows.axis[0] + 16); ctx.closePath(); ctx.fill();
  }
  drawScrubStatic(g, L, w, h) {
    const m = this.m, A = this.auto, css = getComputedStyle(document.documentElement), sel = this.selected;
    const text = css.getPropertyValue("--text").trim() || "#e8e8ea", text2 = css.getPropertyValue("--text-2").trim() || "#a9adb5";
    const grid = css.getPropertyValue("--grid").trim() || "#2c2f35";
    const X = L.x;
    // axis: seconds of auto
    const [ay] = L.rows.axis;
    g.font = "10px system-ui, sans-serif"; g.textBaseline = "middle"; g.textAlign = "center";
    for (let t = 0; t <= A.duration_s + 1e-6; t += 1) {
      const x = X(A.a0 + t * A.fps), major = t % TICK_S === 0;
      g.fillStyle = major ? text2 : grid;
      g.fillRect(Math.round(x), ay + 10, 1, major ? 6 : 3);
      if (major || (w > 900 && t % 1 === 0)) { g.fillStyle = major ? text : text2; g.fillText(`${t}`, x, ay + 4); }
      if (major) { g.fillStyle = "rgba(255,255,255,0.06)"; g.fillRect(Math.round(x), ay + 16, 1, h - ay - 16); }
    }
    g.textAlign = "right"; g.fillStyle = text2; g.fillText(L.narrow ? "s of auto" : "seconds of auto", L.G - 8, ay + 4);
    for (const s of SLOTS) {
      const [y, hh] = L.rows[s], vis = this.visible(s), dim = (sel && sel !== s) || !vis;
      g.globalAlpha = 1;
      g.fillStyle = sel === s ? "rgba(255,255,255,0.10)" : "rgba(255,255,255,0.035)";
      g.fillRect(L.G, y, w - L.G - L.R, hh);
      g.globalAlpha = dim ? 0.35 : 1;
      g.save(); markerPath(g, 12, y + hh / 2, slotShape(s), 5); g.fillStyle = slotColor(s); g.fill(); g.lineWidth = 1; g.strokeStyle = "#fff"; g.stroke(); g.restore();
      g.fillStyle = sel === s ? text : text2; g.font = `${sel === s ? 700 : 500} 11px system-ui, sans-serif`; g.textAlign = "left";
      g.fillText(teamShort(m.meta, s), 22, y + hh / 2 + 0.5);
      // zone strip (real zone colours, as the Robots view), then detected / estimated baseline, shooting bars, launches
      const t = m.tracks[s], f0 = m.f0;
      let run = null;
      const flush = (end) => { if (run && run.z !== "-") { g.fillStyle = STYLE.zone_color[STYLE.zones[+run.z]] || "#666"; g.fillRect(X(run.a), y + 1, Math.max(1, X(end) - X(run.a)), 4); } };
      for (let f = A.a0; f < A.a1; f++) {
        const z = t.zone[f - f0] || "-";
        if (!run || run.z !== z) { flush(f); run = { a: f, z }; }
      }
      flush(A.a1 - 1);
      const by = y + hh - 2;
      g.lineWidth = 2.5; g.strokeStyle = withAlpha(slotColor(s), 0.85); g.setLineDash([]);
      g.beginPath(); for (const [a, b] of m.detRuns[s]) { if (b <= A.a0 || a >= A.a1) continue; g.moveTo(X(Math.max(a, A.a0)), by); g.lineTo(X(Math.min(b, A.a1 - 1)), by); } g.stroke();
      g.strokeStyle = "rgba(220,220,220,0.6)"; g.lineWidth = 1.5; g.setLineDash([2, 3]);
      g.beginPath(); for (const [a, b] of m.estRuns[s]) { if (b <= A.a0 || a >= A.a1) continue; g.moveTo(X(Math.max(a, A.a0)), by); g.lineTo(X(Math.min(b, A.a1 - 1)), by); } g.stroke();
      if (m.viewRuns[s].length) {   // seen in an alliance camera: a thinner solid line
        g.setLineDash([]); g.strokeStyle = withAlpha(slotColor(s), 0.85); g.lineWidth = 1.25;
        g.beginPath(); for (const [a, b] of m.viewRuns[s]) { if (b <= A.a0 || a >= A.a1) continue; g.moveTo(X(Math.max(a, A.a0)), by); g.lineTo(X(Math.min(b, A.a1 - 1)), by); } g.stroke();
      }
      g.setLineDash([]);
      g.fillStyle = m.falseSlots.has(s) ? STYLE.shoot_false_color : STYLE.shoot_color;
      for (const [a, b] of m.shootRuns[s]) { if (b <= A.a0 || a >= A.a1) continue; g.fillRect(X(Math.max(a, A.a0)), y + 7, Math.max(1.5, X(Math.min(b, A.a1 - 1)) - X(Math.max(a, A.a0))), hh - 12); }
      g.fillStyle = "#141414";
      for (const l of m.launches) if (l.slot === s && l.launch_frame >= A.a0 && l.launch_frame < A.a1) g.fillRect(Math.round(X(l.launch_frame)), y + 8, 1, hh - 14);
      g.globalAlpha = 1;
    }
  }
  bindScrub() {
    bindTimelinePointer(this.scC, $("aTip"), {
      layout: () => (this.active() && this.sc ? this.sc : null),
      rowAt: (y) => { if (!this.sc) return null; for (const [k, [y0, hh]] of Object.entries(this.sc.rows)) if (y >= y0 - 1 && y <= y0 + hh + 1) return k; return null; },
      onGutter: (r) => { if (SLOTS.includes(r)) this.app.select(r === this.selected ? null : r); },
      seek: (f, scrub) => { if (scrub && !this.paused) this.pause(); this.seekFrame(f, { scrub }); },
      tipHtml: (x, y, row) => {
        const A = this.auto, f = Math.max(A.a0, Math.min(A.a1 - 1, Math.round(this.sc.f(x))));
        let s = `<b>${fmtS((f - A.a0) / A.fps)} s</b> of auto · frame ${f}`;
        if (SLOTS.includes(row)) {
          const t = trackAt(this.m, row, f), ns = t && t.notSeen ? notSeenAt(this.m, row, f) : null;
          s += `<br><b>${esc(teamText(this.m.meta, row))}</b>: ${ns ? `${notSeenText(ns)} (position not drawn)` : t ? `${t.inView ? seenWord(t, true) : t.coasted ? "position estimated" : "detected"}, ${esc(STYLE.zone_label[t.zone] || t.zone)}` : "no track"}`;
          if (shootingAt(this.m, row, f)) s += `, ${fuelActionAt(this.m, row, f)}`;
        }
        return s;
      },
    });
  }
  // ------------------------------------------------------------------ robot cards
  renderCards() {
    const m = this.m, A = this.auto;
    if (!A) return;
    $("aCards").innerHTML = SLOTS.map((s) => {
      const r = A.robots[s] || { has_track: false }, al = m.meta.robots[s].alliance;
      const d = describeAuto(r, A, r.launches_false), q = d.q;
      if (!r.has_track) return `<article class="acard ${al}${isAbsent(m.meta, s) ? " absent" : isDoubtful(m.meta, s) ? " doubt" : ""}" data-slot="${s}"><header><svg width="18" height="18">${shapeSvg(s, 9, 9, 7)}</svg><h3>${teamHtml(m.meta, s, (t) => teamLink(t, m.meta.event_key))}</h3></header><p class="desc dim">${isAbsent(m.meta, s) ? "Did not play this match (not on the field)." : isDoubtful(m.meta, s) ? "May not have played this match: its auto numbers are left out until the video is checked." : "No track in auto."}</p></article>`;
      const st = r.start, startEst = st.status !== "d";
      return `<article class="acard ${al}" data-slot="${s}" tabindex="0">
        <header><svg width="18" height="18">${shapeSvg(s, 9, 9, 7)}</svg><h3>${teamHtml(m.meta, s, (t) => teamLink(t, m.meta.event_key))}</h3>${m.meta.robots[s].team ? nickSpan(teamLabel(m.meta, s), m.meta.event_key) : ""}
          <span class="dim">${al}</span><span class="qual ${q}" title="detected ${Math.round(r.detected_frac * 100)}% of auto; longest estimated gap ${fmtS(r.longest_gap_s)} s">${QUAL_LABEL[q]}</span>
          <button type="button" class="link" data-play="${esc(m.id)}" data-slot="${s}" title="Open in Playback">Replay ▸</button></header>
        <p class="desc ${q === "uncertain" ? "uncertain" : ""}">${esc(d.text)}</p>
        <dl class="facts">
          <dt>Auto fuel</dt><dd class="fuel-line">${fuelText(r, m.meta)}</dd>
          <dt>Tracking</dt><dd>detected ${Math.round(r.detected_frac * 100)}% · longest estimated gap ${fmtS(r.longest_gap_s)} s${r.coasted_s.length ? ` <span class="dim">(estimated ${r.coasted_s.filter(([a, b]) => b - a >= 0.5).map(([a, b]) => fmtRange(a, b)).join(", ") || "only in short gaps"})</span>` : ""}</dd>
          <dt>Start</dt><dd>${esc(cap(startPhrase(r, A.lanes_m).replace(/^starts /, "")))}${startEst ? ` <span class="est">estimated — first detected at ${fmtS(r.first_detected_s)} s</span>` : ""}</dd>
          <dt>Route</dt><dd>${zoneChips(r)}</dd>
          <dt>Distance</dt><dd>${fmtFt(r.distance_m)} driven <span class="dim">· furthest ${fmtFt(r.furthest.depth_m)} from own wall at ${fmtS(r.furthest.t)} s${r.furthest.status !== "d" ? " (estimated)" : ""}</span></dd>
          <dt>Scoring</dt><dd>${shotsList(r, r.launches_false)}</dd>
        </dl>
        ${r.fuel && fuelCaveat(m.meta, r.fuel.confidence_reason) ? `<details class="notes"><summary>Fuel estimate caveats</summary><p>${esc(fuelCaveat(m.meta, r.fuel.confidence_reason))}</p></details>` : ""}
      </article>`;
    }).join("");
    for (const c of document.querySelectorAll("#aCards .acard")) c.classList.toggle("is-sel", c.dataset.slot === this.selected);
  }

  // ------------------------------------------------------------------ keyboard (same conventions as Playback)
  onKey(e, k) {
    if (this.mode !== "match" || !this.active()) return false;
    const slotKeys = { 1: "R1", 2: "R2", 3: "R3", 4: "B1", 5: "B2", 6: "B3" };
    const A = this.auto, handled = () => { e.preventDefault(); return true; };
    if (k === " " || k === "k" || k === "K") { this.togglePlay(); return handled(); }
    if (k === "ArrowLeft") { e.shiftKey ? this.seekSeconds(-1) : this.step(-1); return handled(); }
    if (k === "ArrowRight") { e.shiftKey ? this.seekSeconds(1) : this.step(1); return handled(); }
    if (k === ",") { this.step(-1); return handled(); }
    if (k === ".") { this.step(1); return handled(); }
    if (k === "j" || k === "J") { this.seekSeconds(-5); return handled(); }
    if (k === "l" || k === "L") { this.seekSeconds(5); return handled(); }
    if (k === "PageUp") { this.jumpTick(-1); return handled(); }
    if (k === "PageDown") { this.jumpTick(1); return handled(); }
    if (k === "Home") { this.seekFrame(A.a0); return handled(); }
    if (k === "End") { this.seekFrame(A.a1 - 1); return handled(); }
    if (k === "[") { this.bumpRate(-1); return handled(); }
    if (k === "]") { this.bumpRate(1); return handled(); }
    if (slotKeys[k]) { this.app.select(this.selected === slotKeys[k] ? null : slotKeys[k]); return handled(); }
    if (k === "Escape" || k === "0") { this.app.select(null); return handled(); }
    if ("bBtTnNsS".includes(k) && k.length === 1) { this.toggleLayer({ b: "boxes", t: "trails", n: "labels", s: "shooting" }[k.toLowerCase()]); return handled(); }
    if (k === "v" || k === "V") { this.toggleCrop(); return handled(); }
    if (k === "o" || k === "O") { this.toggleOverlay(); return handled(); }
    if (k === "m" || k === "M") { this.toggleMute(); return handled(); }
    return false;
  }

  // ================================================================== team across matches
  async showTeam(team, entries) {
    // entries: [{meta, slot}] in match order
    this.mode = "team";
    this.pause();
    this.fv.leave(); // By team is 2D only: free the 3D view
    if (this.team !== team) { this.atHidden = new Set(); this.atHi = null; this.atPinned = null; }
    this.team = team; this.entries = entries;
    $("autoMatch").classList.add("hidden"); $("autoTeam").classList.remove("hidden");
    this.setModeButtons();
    const ek = (entries.find((e) => e.meta.event_key) || { meta: {} }).meta.event_key;
    $("autoTitle").innerHTML = `Auto routines <span class="dim small">${entries.length} tracked match${entries.length === 1 ? "" : "es"}</span>`; // the team header above names the team
    $("autoNote").innerHTML = `Every auto this team played, in one <b>own-alliance frame</b>: blue runs are rotated 180° about the field centre
      (the REBUILT field is point-symmetric, so a red-side and a blue-side run of the same routine land on the same spot), own wall on the left,
      outpost at the bottom, depot at the top. Dashed = position <b>estimated</b>; fuel numbers are <b>estimates</b> with ranges.`;
    this.renderLegend();
    $("atGrid").innerHTML = entries.map((e, i) => this.teamCard(e, i)).join("");
    $("atSummary").innerHTML = this.teamSummary();
    $("atTable").innerHTML = this.teamTable();
    $("atKey").innerHTML = `<span class="k"><svg width="26" height="10"><line x1="1" y1="5" x2="25" y2="5" stroke="#bbb" stroke-width="2.5"/></svg>detected</span>
      <span class="k"><svg width="26" height="10"><line x1="1" y1="5" x2="25" y2="5" stroke="#bbb" stroke-width="1.5" stroke-dasharray="4 4"/></svg>estimated</span>
      <span class="k"><svg width="20" height="20"><circle cx="10" cy="10" r="8" fill="none" stroke="#fff" stroke-width="3"/><circle cx="10" cy="10" r="8" fill="none" stroke="#111" stroke-width="1.3"/><circle cx="10" cy="10" r="4" fill="#bbb"/></svg>start (hollow = estimated)</span>
      <span class="k"><svg width="12" height="12"><path d="M2 2L10 10M10 2L2 10" stroke="#bbb" stroke-width="2"/></svg>end</span>
      <span class="k"><svg width="12" height="12"><circle cx="6" cy="6" r="3.6" fill="#fff" stroke="#bbb" stroke-width="1.8"/></svg>every ${TICK_S} s</span>
      <span class="k"><svg width="18" height="18">${[...Array(8)].map((_, k) => { const a = Math.PI / 8 + k * Math.PI / 4; return `<line x1="${9 + 4 * Math.cos(a)}" y1="${9 + 4 * Math.sin(a)}" x2="${9 + 8 * Math.cos(a)}" y2="${9 + 8 * Math.sin(a)}" stroke="${STYLE.shoot_color}" stroke-width="1.6"/>`; }).join("")}</svg>scoring burst</span>
      <span class="k dim">click a match to hide/show it, Shift+click to show only that match; hover or tap a match card below to highlight it</span>`;
    this.drawTeamAll();
  }
  entryColor(i) { return MATCH_COLORS[i % MATCH_COLORS.length]; }
  entryAuto(e) { const A = e.meta.auto; return A ? { A, r: A.robots[e.slot] } : { A: null, r: null }; }
  renderLegend() {
    $("atLegend").innerHTML = this.entries.map((e, i) => `<button type="button" class="chip ${this.atHidden.has(i) ? "" : "on"}" data-k="${i}" aria-pressed="${!this.atHidden.has(i)}" title="${esc(e.meta.id)}: ${esc(teamText(e.meta, e.slot))}, ${esc(e.meta.robots[e.slot].alliance)} alliance — show / hide (Shift+click: only this one)"><i style="background:${this.entryColor(i)}"></i>${esc(e.meta.id)}${idMark(e.meta, e.slot)}</button>`).join("") +
      (this.entries.length > 1 ? `<button type="button" class="chip" data-k="all" title="Show every match">All</button>` : "") +
      (this.atPinned !== null && this.entries.length > 1 ? `<button type="button" class="chip" data-k="only" title="Show only the highlighted match">Only ${esc(this.entries[this.atPinned].meta.id)}</button>` : "");
  }
  markHi() { for (const c of document.querySelectorAll("#atGrid .at-card")) c.classList.toggle("hi", +c.dataset.k === this.atHi); }
  teamCard(e, i) {
    const { A, r } = this.entryAuto(e), al = e.meta.robots[e.slot].alliance;
    const head = `<header><i class="sw-bar" style="background:${this.entryColor(i)}"></i><h3>${matchLink(e.meta)}</h3>${idMark(e.meta, e.slot)}<span class="dim">${esc(al)}</span>
      ${r && r.has_track ? `<span class="qual ${quality(r)}">${QUAL_LABEL[quality(r)]}</span>` : ""}
      <button type="button" class="link" data-auto="${esc(e.meta.id)}" data-slot="${esc(e.slot)}">Auto ▸</button></header>`;
    if (!A || !r || !r.has_track) return `<article class="at-card" data-k="${i}" style="--mc:${this.entryColor(i)}">${head}<p class="dim">No auto data for this match (re-run the exporter).</p></article>`;
    const d = describeAuto(r, A, r.launches_false);
    return `<article class="at-card" data-k="${i}" style="--mc:${this.entryColor(i)}">${head}
      <canvas class="at-mini" data-k="${i}"></canvas>
      <p class="desc small ${d.q === "uncertain" ? "est" : ""}">${esc(d.text)}</p>
      <dl class="facts"><dt>Auto fuel</dt><dd class="fuel-line">${fuelText(r, e.meta)}</dd>
        <dt>Detected</dt><dd>${Math.round(r.detected_frac * 100)}% · longest gap ${fmtS(r.longest_gap_s)} s</dd>
        <dt>Distance</dt><dd>${fmtFt(r.distance_m)}</dd></dl>
    </article>`;
  }
  teamSummary() {
    const rows = this.entries.map((e, i) => ({ e, i, ...this.entryAuto(e) })).filter((x) => x.r && x.r.has_track);
    if (!rows.length) return `<p class="dim">No auto data.</p>`;
    // start lanes (only starts that were seen count as evidence)
    const lanes = {};
    for (const x of rows) {
      const seen = x.r.start.status === "d" || (x.r.first_detected_s !== null && x.r.first_detected_s <= 0.6);
      const k = x.r.start.lane;
      lanes[k] = lanes[k] || { seen: 0, est: 0 };
      lanes[k][seen ? "seen" : "est"] += 1;
    }
    const laneTxt = Object.entries(lanes).sort((a, b) => (b[1].seen + b[1].est) - (a[1].seen + a[1].est))
      .map(([k, v]) => `${esc((LANE[k] || {}).short || k)}: ${v.seen + v.est} of ${rows.length}${v.est ? ` <span class="est">(${v.est} start${v.est > 1 ? "s" : ""} estimated)</span>` : ""}`).join(" · ");
    const left = rows.filter((x) => x.r.zones.some((z) => z.zone === "neutral" || z.zone.startsWith("opp"))).length;
    const shot = rows.filter((x) => (x.r.bursts || []).length && !x.r.launches_false);
    const firstShot = shot.map((x) => x.r.bursts[0].t0).sort((a, b) => a - b);
    const med = (a) => (a.length ? a[Math.floor((a.length - 1) / 2)] : null);
    // auto fuel per match: dot = estimate, whisker = low-high, shared scale
    const fu = rows.map((x) => ({ x, f: x.r.fuel })).filter((o) => o.f && o.f.fuel_est !== null && o.f.fuel_est !== undefined);
    const mx = Math.max(10, ...fu.map((o) => o.f.fuel_high || 0));
    const W = 360, rowH = 20, l = 92, rr = 40, pw = W - l - rr, H = fu.length * rowH + 22;
    const X = (v) => l + (v / mx) * pw;
    const step = mx > 60 ? 20 : mx > 25 ? 10 : 5;
    let svg = "";
    for (let v = 0; v <= mx; v += step) svg += `<line x1="${X(v)}" x2="${X(v)}" y1="2" y2="${H - 18}" class="grid"/><text x="${X(v)}" y="${H - 6}" class="tick" text-anchor="middle">${v}</text>`;
    fu.forEach((o, k) => {
      const y = 10 + k * rowH, f = o.f, c = this.entryColor(o.x.i);
      svg += `<g><title>${esc(o.x.e.meta.id)}: auto fuel estimate ${f.fuel_est} (range ${f.fuel_low}–${f.fuel_high}), grade ${esc(f.confidence || "–")}</title>
        <text x="0" y="${y + 4}" class="tick">${esc(o.x.e.meta.id)}</text>
        <line x1="${X(f.fuel_low)}" x2="${X(f.fuel_high)}" y1="${y}" y2="${y}" class="whisk"/>
        <circle cx="${X(f.fuel_est)}" cy="${y}" r="5" fill="${c}" stroke="#111"/>
        <text x="${W - rr + 6}" y="${y + 4}" class="val">~${f.fuel_est}${f.confidence && f.confidence !== "-" ? ` ${esc(f.confidence)}` : ""}</text></g>`;
    });
    return `<h3>Auto fuel by match <span class="est-tag">estimate</span></h3>
      ${fu.length ? `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Auto fuel estimate per match with range">${svg}</svg>
      <div class="chart-key"><span><i class="sw-bar" style="background:#bbb;border-radius:50%"></i>estimate</span><span><i class="sw-line"></i>range (low–high)</span><span class="dim">letter = confidence grade</span></div>` : `<p class="dim">No auto fuel estimates.</p>`}
      <h3>Routine</h3>
      <p><b>Start</b>: ${laneTxt}</p>
      <p><b>Leaves the alliance zone</b> in ${left} of ${rows.length} match${rows.length > 1 ? "es" : ""}.</p>
      <p><b>Shoots in auto</b> in ${shot.length} of ${rows.length}${firstShot.length ? `; first burst at ${firstShot.map(fmtS).join(", ")} s (median ${fmtS(med(firstShot))} s)` : ""}.</p>
      <p><b>Tracking</b>: detected ${rows.map((x) => `${Math.round(x.r.detected_frac * 100)}%`).join(", ")} of auto; read uncertain paths with care.</p>`;
  }
  teamTable() {
    const rows = this.entries.map((e, i) => ({ e, i, ...this.entryAuto(e) }));
    return `<table class="data"><thead><tr><th>Match</th><th>Alliance</th><th>Start</th><th class="n">Detected</th><th class="n">Distance</th><th>Zones in order</th><th>Scoring</th><th class="n">Auto fuel (est.)</th><th>Grade</th></tr></thead><tbody>
      ${rows.map((x) => {
        const r = x.r;
        if (!r || !r.has_track) return `<tr><td><b>${matchLink(x.e.meta)}</b>${idMark(x.e.meta, x.e.slot)}</td><td></td><td colspan="7" class="dim">${isAbsent(x.e.meta, x.e.slot) ? "did not play" : isDoubtful(x.e.meta, x.e.slot) ? "may not have played: numbers left out" : "no auto data"}</td></tr>`;
        const f = r.fuel || {};
        return `<tr><td><i class="sw-bar" style="background:${this.entryColor(x.i)}"></i> <b>${matchLink(x.e.meta)}</b>${idMark(x.e.meta, x.e.slot)}</td><td>${esc(r.alliance)}</td>
          <td>${esc((LANE[r.start.lane] || {}).short || r.start.lane)}${r.start.status !== "d" ? ` <span class="est">est.</span>` : ""}</td>
          <td class="n">${Math.round(r.detected_frac * 100)}%</td><td class="n">${fmtFt(r.distance_m)}</td>
          <td>${r.zones.map((z) => esc(ZONE_SHORT[z.zone])).join(" → ")}</td>
          <td>${(r.bursts || []).map((b) => fmtRange(b.t0, b.t1)).join(", ") || "–"}${r.launches_false ? ` <span class="dim">(treated as false)</span>` : ""}</td>
          <td class="n">~${f.fuel_est ?? "–"} <span class="dim">(${f.fuel_low ?? "–"}–${f.fuel_high ?? "–"})</span></td>
          <td>${f.confidence && f.confidence !== "-" ? `<span class="grade g${esc(f.confidence)}">${esc(f.confidence)}</span>` : "–"}</td></tr>`;
      }).join("")}</tbody></table>
      <p class="note small">Zones are relative to the team's own alliance (own AZ = own alliance zone; own line = the hub/bump/trench band in front of it). Auto fuel = balls shot in auto (or the disabled transition) as estimated by the fuel stage.</p>`;
  }
  drawTeamAll() {
    if (this.app.view !== "autoteam") return;
    this.drawTeamMap();
    for (const c of document.querySelectorAll("#atGrid canvas.at-mini")) this.drawTeamPaths(c, [+c.dataset.k], { mini: true });
  }
  drawTeamMap() {
    if (this.app.view !== "autoteam") return;
    const ks = this.entries.map((_, i) => i).filter((i) => !this.atHidden.has(i));
    this.drawTeamPaths(this.atMapC, ks, { mini: false });
  }
  drawTeamPaths(canvas, ks, { mini }) {
    const { ctx: g, w, h } = fitCanvas(canvas);
    const field = this.app.field, T = fieldTransform(field, w, h);
    drawField(g, field, T, { labels: !mini, own: true });
    g.fillStyle = "rgba(255,255,255,0.22)"; g.fillRect(0, 0, w, h);
    const hi = mini ? null : this.atHi, fs = Math.max(9, Math.min(12, T.s * 0.3));
    const order = ks.filter((k) => k !== hi).concat(hi !== null && ks.includes(hi) ? [hi] : []);
    for (const k of order) {
      const e = this.entries[k], { A, r } = this.entryAuto(e);
      if (!A || !r || !r.has_track) continue;
      const c = this.entryColor(k), pts = autoPoints(r, A, field, true), dim = hi !== null && hi !== k;
      strokePath(g, T, pts, c, { lw: mini ? 2.4 : 2.6, alpha: dim ? 0.22 : 1, chevrons: !dim });
      g.globalAlpha = dim ? 0.3 : 1;
      tickDots(g, T, pts, c, { labels: mini || hi === k, fs: fs - 1, dur: A.duration_s });
      // bursts in the own frame
      for (const b of r.bursts || []) {
        const [bx, by] = ownXY(field, b.x, b.y, r.alliance), [x, y] = T.px(bx, by);
        drawRays(g, x, y, 5, 10, r.launches_false ? STYLE.shoot_false_color : STYLE.shoot_color, 2);
        if (mini || hi === k) {
          const t = fmtRange(b.t0, b.t1);
          g.save(); g.font = `600 ${fs - 1}px system-ui, sans-serif`; g.textAlign = "center"; g.textBaseline = "top";
          g.lineWidth = 3; g.strokeStyle = "rgba(255,255,255,0.9)"; g.strokeText(t, x, y + 11); g.fillStyle = "#1a1a1a"; g.fillText(t, x, y + 11); g.restore();
        }
      }
      const p0 = pts.find((p) => p), p1 = [...pts].reverse().find((p) => p);
      if (p1) endMarker(g, ...T.px(p1.x, p1.y), c);
      if (p0) {
        const [x, y] = T.px(p0.x, p0.y);
        startMarker(g, x, y, c, p0.d, Math.max(4, T.s * 0.2));
        if (!mini) {
          g.save(); g.font = `700 ${fs}px system-ui, sans-serif`; g.textAlign = "left"; g.textBaseline = "middle";
          g.lineWidth = 3; g.strokeStyle = "rgba(255,255,255,0.92)"; g.strokeText(e.meta.id, x + 10, y - 9); g.fillStyle = c; g.fillText(e.meta.id, x + 10, y - 9); g.restore();
        }
      }
      g.globalAlpha = 1;
    }
    if (!mini) {
      g.save(); g.font = `600 ${fs}px system-ui, sans-serif`; g.fillStyle = OWN_COLORS.own; g.textAlign = "left"; g.textBaseline = "top";
      g.fillText("own-alliance frame (blue runs rotated 180°)", 6, 4); g.restore();
    }
  }
}
