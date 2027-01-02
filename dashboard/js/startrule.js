// Where the robots stand when the match starts, for the 2D maps, the Auto tab and the start figures of the team pages: the 3D replay's own rule
// (replay3d/js/start.js withStart, docs/START_RULE.md there), so all views agree. At many events the tracks begin up to 1.5 s after the robots set
// off, and a robot hidden at the start stands where it is first seen. Only places are filled in, and only for drawing and for the start lane: every
// measured number (fuel, speed, distance, times) stays as the export has it. Without the rule's file everything is drawn as measured.
import { SLOTS, loadJSON, trackAt, notSeenAt } from "./data.js";
import { teamTypesUrl } from "./field3d.js";

let rule = null, types = {}, loading = null;
// the rule's code and how tall each team's robot is (a low one may start in the trench); asked for once, again after a failure
export function loadStartRule(index, get = { code: () => import("./replay3d/start.js"), types: (u) => loadJSON(u) }) {
  if (rule) return Promise.resolve(true);
  const url = teamTypesUrl(index);
  return (loading ??= Promise.all([get.code(), url ? get.types(url) : null]).then(([c, t]) => { types = (t && t.teams) || {}; rule = c.withStart; return true; })
    .catch((e) => { loading = null; console.warn("start rule not loaded, starts are drawn as measured:", e.message); return false; }));
}
export const startRuleReady = () => !!rule;
// the same, waited for at most a few seconds: false when it is not there by then
export const startRuleSoon = (index, ms = 3000) => (rule ? Promise.resolve(true) : Promise.race([loadStartRule(index), new Promise((r) => setTimeout(r, ms, false))]));

// the lane of a place in the own-alliance frame: dashboard_export.py lane_of
const TRENCH_Y = 1.583, HUB_HALF = 0.597;
export function laneOf(y, field) {
  const W = field.width;
  return y > W - TRENCH_Y ? "outpost_trench" : y > W / 2 + HUB_HALF ? "outpost_bump" : y >= W / 2 - HUB_HALF ? "hub" : y >= TRENCH_Y ? "depot_bump" : "depot_trench";
}

// cm steps, rounded as the replay's data is (halves to even; the player's places are 32-bit numbers, so the third decimal is set right first)
const cm = (q) => { const v = Number((q * 100).toFixed(2)), a = Math.floor(v), d = v - a; return d > 0.5 || (d === 0.5 && a % 2) ? a + 1 : a; };
const steps = (v) => { let p = 0; return v.map((q) => { const c = cm(q), d = c - p; p = c; return d; }); };
const places = (d) => { let a = 0; return d.map((v) => (a += v) / 100); };
const runsOf = (s, ch, f0) => { const out = []; let a = -1; for (let i = 0; i <= s.length; i++) { const on = s[i] === ch; if (on && a < 0) a = i; else if (!on && a >= 0) { out.push([a + f0, i + f0]); a = -1; } } return out; };

// in: {id, f0, fps, matchStart, robots: {slot: {team, alliance, absent}}, tracks: {slot: {x, y (metres per frame, null or NaN for none), src, status}}, headings}
// out: {slot: {kind, x, y, lane, from, end, seen, at(f)}} for the robots whose start the rule fills in; the others start as measured.
//   kind "drive": under way when first seen, its way from the line filled in | "line": standing, moved onto the line | "hidden": not seen for over a
//   second, it waits at the line. x, y: the starting place. from, end: the frames [from, end) with a place from the rule. seen: seconds until first seen.
//   at(f): its place at a frame before end
export function startsFor(src, field) {
  if (!rule || !src) return {};
  const tracks = {}, robots = {};
  for (const s of SLOTS) {
    const t = src.tracks[s], r = src.robots[s] || {};
    if (!t || !t.x.length || r.absent) continue;
    const fill = (v) => { const a = Array.from(v); let last = a.find(Number.isFinite); if (last === undefined) return null; return a.map((q) => (Number.isFinite(q) && q !== null ? (last = q) : last)); };
    const x = fill(t.x), y = fill(t.y);
    if (!x || !y) continue;
    robots[s] = { alliance: r.alliance, type: (types[String(r.team)] || {}).type };
    tracks[s] = { n: x.length, x: steps(x), y: steps(y), est: runsOf(t.src, "c", src.f0), gap: runsOf(t.status, "-", src.f0) };
  }
  const m = { f0: src.f0, fps: src.fps, tracks, robots, events: { match_start: src.matchStart }, headings: src.headings || undefined }, w = rule(m, field), out = {};
  if (w === m) return out;
  const K = src.f0 - w.f0;
  for (const s of Object.keys(tracks)) {
    const t = w.tracks[s], X = places(t.x), Y = places(t.y), X0 = places(tracks[s].x), Y0 = places(tracks[s].y), seen = t.start - K;
    let kind, end = t.start;
    if (t.lead) kind = seen > Math.round(src.fps) ? "hidden" : "drive";
    else {
      end = K;
      for (let i = 0; i < X0.length; i++) if (Math.hypot(X[i + K] - X0[i], Y[i + K] - Y0[i]) > 0.015) end = i + K + 1;
      if (end === K) continue; // as measured
      kind = "line";
    }
    const from = w.f0, red = robots[s].alliance !== "blue", own = red ? Y[0] : field.width - Y[0];
    out[s] = { kind, x: X[0], y: Y[0], lane: laneOf(own, field), from, end: w.f0 + end, seen: kind === "line" ? 0 : seen / src.fps,
      at: (f) => { const i = Math.max(0, Math.min(end - 1, Math.round(f - from))); return { x: X[i], y: Y[i] }; } };
  }
  return out;
}

// a whole match as the player has it (data.js decode): every frame
const matches = new WeakMap();
export function startsOfMatch(m, field) {
  if (!rule || !m) return {};
  if (!matches.has(m)) {
    const M = m.meta, auto = (M.auto && M.auto.robots) || {}, got = startsFor({ f0: m.f0, fps: m.fps, matchStart: (M.events || {}).match_start, robots: M.robots, headings: m.headings,
      tracks: Object.fromEntries(SLOTS.map((s) => [s, { x: m.tracks[s].x, y: m.tracks[s].y, src: m.tracks[s].seenSrc || m.tracks[s].status || "", status: m.tracks[s].status || "" }])) }, field);
    matches.set(m, known(got, auto));
  }
  return matches.get(m);
}
// the same from a match's meta.json alone (team pages): its auto paths, a place every few frames
const metas = new WeakMap();
export function startsOfMeta(meta, field) {
  const A = meta && meta.auto;
  if (!rule || !A) return {};
  if (!metas.has(meta)) {
    const tracks = {};
    let f0 = A.a0;
    for (const s of SLOTS) {
      const p = A.robots[s] && A.robots[s].path;
      if (!p || !p.x || !p.x.length) continue;
      const n = (p.x.length - 1) * p.step + 1, mid = (v) => Array.from({ length: n }, (_, i) => { const k = Math.floor(i / p.step), a = v[k], b = v[k + 1], w = (i % p.step) / p.step; return a === null ? null : w && b !== null ? a + w * (b - a) : a; });
      // the samples' own state, and between them the export's exact estimated stretches
      const sts = Array.from({ length: n }, (_, i) => (p.status[Math.floor(i / p.step)] === "-" ? "-" : "d"));
      for (const [a, b] of A.robots[s].coasted_s || []) for (let i = Math.max(0, Math.round(a * A.fps)); i < Math.min(n, Math.round(b * A.fps)); i++) if (sts[i] === "d") sts[i] = "c";
      const st = sts.join("");
      f0 = p.f0;
      tracks[s] = { x: mid(p.x), y: mid(p.y), src: st, status: st };
    }
    metas.set(meta, known(startsFor({ f0, fps: A.fps, matchStart: (meta.events || {}).match_start, robots: meta.robots, tracks }, field), A.robots));
  }
  return metas.get(meta);
}
// the export gives no starting place (not shown by the broadcast, or first found on the other alliance's half, where no robot starts), or the robot was
// not seen once in auto, and where it turns up later says nothing about its start. Such a start stays not known, also where the rule could guess one
export const noStart = (r) => !!(r && r.start && (r.start.not_shown_s || r.start.other_half || r.start.status === "-")) || !!(r && r.has_track && r.first_detected_s === null);
// first seen this long after the recording's start, a robot's start is no longer counted in the start figures: of starts that were seen and then hidden
// for a test, the place found was right for 74 of 100 after 1.5 seconds, 66 after 2 and 59 after 3 (3,500 starts, 2 Jan 2027). The pictures keep the estimate
export const SEEN_BY_S = 2;
export const seenLate = (r) => !noStart(r) && r.first_detected_s >= SEEN_BY_S;
export const startCounts = (r) => !noStart(r) && !seenLate(r);
const known = (starts, auto) => Object.fromEntries(Object.entries(starts).filter(([s]) => !noStart(auto[s])));
// the start lane: the rule's where it fills the start in, else the measured one
const KNOWN = ["depot_trench", "depot_bump", "hub", "outpost_bump", "outpost_trench"];
export const startLane = (r, st) => { const k = st ? st.lane : r.start && r.start.lane; return KNOWN.includes(k) ? k : "hub"; };
// the place to draw for a robot at frame f while the rule fills it in (st: its entry of startsOfMatch), like trackAt's, as an estimate; hidden: the robot
// waits unseen at its line, drawn faint, under the name it has when first seen (at frame from). null where the measured track holds
export function filledAt(st, f) {
  if (!st || f >= st.end) return null;
  return { ...st.at(f), coasted: true, notSeen: false, inView: false, hidden: st.kind === "hidden", ...(st.kind === "hidden" && { from: st.end }) };
}
// the same for the maps of a loaded match: a robot moved onto its line can go out of view before it has driven off. It is then held, faint, where it was
// last seen, as anywhere else in the match; until: the frame its trail ends at
export function fillFor(m, s, st, f) {
  const q = filledAt(st, f);
  if (!st || st.kind !== "line") return q;
  const t = trackAt(m, s, f), ns = t && t.notSeen ? notSeenAt(m, s, f) : null;
  // also where the shift ends within the gap: the place does not jump while nobody sees the robot
  return ns && ns.last && ns.lastFrame < st.end ? { ...filledAt(st, ns.lastFrame), hidden: true, until: ns.lastFrame } : q;
}
