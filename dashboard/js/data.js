// Loading and decoding of the exported match data (data/dashboard/, written by frc_vision_scout.dashboard_export).
export const SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"];
export const PERIODS = ["auto", "shift1", "shift2", "shift3", "shift4", "shift5", "shift6", "post"];
export const PERIOD_LABEL = { auto: "Auto", shift1: "S1", shift2: "S2", shift3: "S3", shift4: "S4", shift5: "S5",
  shift6: "S6", post: "Post", total: "Total", teleop: "Teleop" };
// The periods a match's fuel tables have. Matches limited to the match window (export meta.match_window, records from
// the start of autonomous to the buzzer) have no "post" rows (balls by launch time after the buzzer), so they get no
// Post column or bar; older exports keep it, so their totals still add up on the page.
export function periodsOf(meta) {
  const rf = (meta && meta.tables && meta.tables.robot_fuel) || [];
  return rf.some((r) => r.period === "post") ? PERIODS : PERIODS.filter((p) => p !== "post");
}

// `version` (an export time from index.json) names one export of a file: the URL gets ?v=<version>, so the hosted
// site's cache and the browser may keep that file for good and a re-export is simply a new URL. Without a version
// the browser re-checks the file on every load. dashboard/server.py ignores the query and always answers
// "no-cache", so local preview behaves as before.
export async function loadJSON(url, version) {
  const r = version ? await fetch(`${url}?v=${encodeURIComponent(version)}`) : await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

let indexCache = null, fieldCache = null;
const metaCache = new Map(), matchCache = new Map();
// when this match was exported (index.json), or undefined before the index is loaded / for an unknown match
const matchVersion = (id) => ((indexCache && indexCache.matches || []).find((m) => m.id === id) || {}).exported_at;

// Natural order for the match list: events by start date, then quals before playoffs, by number. The exporter lists
// match folders by name, which puts qm10 before qm2 and mixes nothing else in, so the page sorts once on load.
const LEVEL = { qm: 0, ef: 1, qf: 2, sf: 3, f: 4 };
function matchRank(m, events) {
  const x = /^([a-z]+)(\d+)(?:m(\d+))?$/.exec(String(m.tba_match_key || m.id).split("_").pop()) || [];
  const e = (events || {})[m.event_key] || {};
  return [e.start_date || "9999", m.event_key || "", LEVEL[x[1]] ?? 9, +(x[2] || 0), +(x[3] || 0), m.id];
}
const cmpRank = (a, b) => { for (let i = 0; i < a.length && i < b.length; i++) { if (a[i] < b[i]) return -1; if (a[i] > b[i]) return 1; } return 0; };
export function sortIndex(index) {
  const rank = new Map(index.matches.map((m) => [m.id, matchRank(m, index.events)]));
  index.matches.sort((a, b) => cmpRank(rank.get(a.id), rank.get(b.id)));
  for (const list of Object.values(index.teams || {})) list.sort((a, b) => cmpRank(rank.get(a.match) || [], rank.get(b.match) || []));
  return index;
}

export async function loadIndex(force = false) {
  if (!indexCache || force) indexCache = sortIndex(await loadJSON("data/index.json"));
  return indexCache;
}
export async function loadField() {
  if (!fieldCache) fieldCache = await loadJSON("data/field.json");
  return fieldCache;
}
export async function loadMeta(id) {
  if (!metaCache.has(id)) metaCache.set(id, loadJSON(`data/${encodeURIComponent(id)}/meta.json`, matchVersion(id)));
  return metaCache.get(id);
}

// change points [[frame, value], ...] -> per-frame array (typed when numeric)
function expand(stepsList, n, Typed = Float32Array, map = (v) => v, empty = NaN) {
  const out = Typed ? new Typed(n) : new Array(n);
  out.fill(empty);
  if (!stepsList) return out;
  for (let k = 0; k < stepsList.length; k++) {
    const [f, v] = stepsList[k];
    const end = k + 1 < stepsList.length ? stepsList[k + 1][0] : n;
    const val = v === null || v === undefined ? empty : map(v);
    for (let i = f; i < end && i < n; i++) out[i] = val;
  }
  return out;
}

function f32(arr) {
  const a = new Float32Array(arr.length);
  for (let i = 0; i < arr.length; i++) a[i] = arr[i] === null ? NaN : arr[i];
  return a;
}

// runs of frames where pred(i) holds -> [[start, endExclusive], ...]
export function runs(n, pred) {
  const out = [];
  let s = -1;
  for (let i = 0; i < n; i++) {
    const on = pred(i);
    if (on && s < 0) s = i;
    else if (!on && s >= 0) { out.push([s, i]); s = -1; }
  }
  if (s >= 0) out.push([s, n]);
  return out;
}

// runs of a categorical per-frame value -> [{start, end, value}]
function valueRuns(n, get) {
  const out = [];
  let cur = undefined, s = 0;
  for (let i = 0; i <= n; i++) {
    const v = i < n ? get(i) : Symbol.for("end");
    if (i === 0) { cur = v; continue; }
    if (v !== cur) { out.push({ start: s, end: i, value: cur }); s = i; cur = v; }
  }
  return out;
}

// The parsed frames.json of the match loaded last, as read (decode() does not change it), for the 3D field view
// (js/field3d.js), which builds its own data from it. Only one is kept, so memory does not grow with every match
// visited; for any other match framesFor() gives the file's (versioned) URL instead.
let lastFrames = null;
export function framesFor(id) {
  if (lastFrames && lastFrames.id === id) return lastFrames.fr;
  const v = matchVersion(id);
  return `data/${encodeURIComponent(id)}/frames.json${v ? `?v=${encodeURIComponent(v)}` : ""}`;
}

export async function loadMatch(id) {
  if (matchCache.has(id)) return matchCache.get(id);
  const p = (async () => {
    const [meta, fr] = await Promise.all([loadMeta(id), loadJSON(`data/${encodeURIComponent(id)}/frames.json`, matchVersion(id))]);
    lastFrames = { id, fr };
    return decode(meta, fr);
  })();
  matchCache.set(id, p);
  p.catch(() => matchCache.delete(id));
  return p;
}

function decode(meta, fr) {
  const n = fr.frames, fps = meta.fps;
  const m = { id: meta.id, meta, n, fps, slots: SLOTS };
  // ---- tracks
  m.f0 = fr.tracks_f0; m.f1 = fr.tracks_f1;
  m.tracks = {};
  for (const s of SLOTS) {
    const t = fr.tracks[s];
    m.tracks[s] = { x: f32(t.x), y: f32(t.y), u: f32(t.u), v: f32(t.v), b0: f32(t.b0), b1: f32(t.b1),
      b2: f32(t.b2), b3: f32(t.b3), sp: f32(t.sp), status: t.status, zone: t.zone };
  }
  // ---- score bar
  const ov = fr.overlay || {};
  m.ov = {};
  for (const k of Object.keys(ov)) {
    if (k === "phase") m.ov.phase = expand(ov.phase, n, null, (v) => v, null);
    else m.ov[k] = expand(ov[k], n);
  }
  // ---- shooting
  m.shooting = fr.shooting || null;
  m.falseSlots = new Set(meta.launches_false_slots || []);
  // ---- fuel estimates (counter time)
  m.fuel = null;
  if (fr.fuel) {
    m.fuel = {};
    for (const s of SLOTS) {
      const st = fr.fuel[s];
      m.fuel[s] = { est: expand(st, n, Int16Array, (v) => v[0], -1), low: expand(st, n, Int16Array, (v) => v[1], -1),
        high: expand(st, n, Int16Array, (v) => v[2], -1), steps: st };
    }
  }
  m.allianceFuel = null;
  if (fr.alliance_fuel) {
    m.allianceFuel = {};
    for (const a of ["red", "blue"]) {
      const st = fr.alliance_fuel[a];
      m.allianceFuel[a] = { counter: expand(st, n, Int16Array, (v) => v[0], -1),
        robots: expand(st, n, Int16Array, (v) => v[1], -1), hp: expand(st, n, Int16Array, (v) => v[2], -1),
        unattr: expand(st, n, Int16Array, (v) => v[3], -1) };
    }
  }
  // ---- launches
  m.launches = [];
  if (fr.launches) {
    const F = fr.launches.fields;
    for (const r of fr.launches.rows) {
      const o = {};
      F.forEach((k, i) => (o[k] = r[i]));
      m.launches.push(o);
    }
    m.launches.sort((a, b) => a.launch_frame - b.launch_frame);
  }
  // ---- segments for the timeline
  const phase = m.ov.phase || new Array(n).fill(null);
  const shift = m.ov.shift_num || new Float32Array(n).fill(NaN);
  m.phaseRuns = valueRuns(n, (i) => {
    const p = phase[i];
    if (p === "teleop") return shift[i] >= 1 ? `S${shift[i]}` : "teleop";
    return p || "none";
  });
  const live = (i) => phase[i] === "auto" || phase[i] === "transition" || phase[i] === "teleop";
  m.hubRuns = {};
  for (const a of ["red", "blue"]) {
    const arr = m.ov[`${a}_arrow`];
    m.hubRuns[a] = arr ? runs(n, (i) => arr[i] === 1 && live(i)) : [];
  }
  m.shootRuns = {}; m.coastRuns = {}; m.detRuns = {};
  for (const s of SLOTS) {
    const sh = m.shooting && m.shooting[s];
    m.shootRuns[s] = sh ? runs(n, (i) => sh.charCodeAt(i) === 49) : [];
    const st = m.tracks[s].status, f0 = m.f0;
    m.coastRuns[s] = runs(st.length, (i) => st[i] === "c").map(([a, b]) => [a + f0, b + f0]);
    m.detRuns[s] = runs(st.length, (i) => st[i] === "d").map(([a, b]) => [a + f0, b + f0]);
  }
  // boundaries for PageUp/PageDown: phase and shift starts
  m.boundaries = m.phaseRuns.map((r) => r.start).filter((f) => f > 0);
  return m;
}

// ---- per-frame accessors
export function trackAt(m, s, f) {
  const i = f - m.f0;
  const t = m.tracks[s];
  if (i < 0 || i >= t.status.length) return null;
  const st = t.status[i];
  if (st === "-") return null;
  return { x: t.x[i], y: t.y[i], u: t.u[i], v: t.v[i], box: [t.b0[i], t.b1[i], t.b2[i], t.b3[i]], sp: t.sp[i],
    coasted: st !== "d", zone: m.meta.zones[+t.zone[i]] };
}
export function shootingAt(m, s, f) {
  return !!(m.shooting && m.shooting[s] && m.shooting[s].charCodeAt(f) === 49);
}
export function fuelAt(m, s, f) {
  if (!m.fuel || f < 0 || f >= m.n) return null;
  const e = m.fuel[s].est[f];
  return e < 0 ? null : { est: e, low: m.fuel[s].low[f], high: m.fuel[s].high[f] };
}
export function ovAt(m, f) {
  const o = {};
  for (const k of Object.keys(m.ov)) o[k] = m.ov[k][f];
  return o;
}

// ---- display units: the exported data are in metres and m/s; people read feet and ft/s (the only conversion)
export const FT_PER_M = 1 / 0.3048;
export const toFt = (m) => (m === null || m === undefined || !Number.isFinite(+m) ? NaN : +m * FT_PER_M);
// number only (for tiles that print the unit separately) / with the unit
export function ftNum(m, d = 0) { const v = toFt(m); return Number.isFinite(v) ? v.toFixed(d) : "–"; }
export function fmtFt(m, d = 0) { const v = toFt(m); return Number.isFinite(v) ? `${v.toFixed(d)} ft` : "–"; }
export function fmtFtps(mps, d = 1) { const v = toFt(mps); return Number.isFinite(v) ? `${v.toFixed(d)} ft/s` : "–"; }

// ---- formatting
export function fmtClock(s) {
  if (s === null || s === undefined || !Number.isFinite(s)) return "-:--";
  s = Math.max(0, Math.floor(s));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
export function fmtVideoTime(sec) {
  if (!Number.isFinite(sec)) return "-:--.-";
  const m = Math.floor(sec / 60), s = sec - m * 60;
  return `${m}:${s.toFixed(1).padStart(4, "0")}`;
}
export function teamLabel(meta, s) {
  const r = meta.robots[s];
  return r && r.team ? r.team : s;
}
// How sure the slot's team is (export fields robots[s].team / identity_method, meta.identity_check):
//   hand        read from the bumper in the video and entered by hand (bumper_read) or set by hand (override)
//   auto        read automatically from the bumper, alliance not flagged for a check
//   unconfirmed named by elimination / vote fill, or its alliance is flagged for a check
//   unknown     no team for this slot (the slot label is shown)
// The page shows the team number alone in every label. "auto" and "unconfirmed" get the same small grey "A" mark
// in headings and tables; its tooltip says how the team was named. No "?" is shown anywhere.
const METHOD_TEXT = {
  bumper_read: "read from the bumper in the video and entered by hand", override: "set by hand",
  auto_read: "read automatically from the bumper number",
  elimination: "not read: the remaining team after the other two robots of the alliance were identified",
  fill: "not read: guessed from automatic bumper reads along the track (vote fill)",
};
// A slot whose team did not play this match (export robots[s].absent, set by the tracker's no-show rule): the team is
// scheduled but was not on the field. It has no track, launches, fuel share or stats; the page says "did not play".
export function isAbsent(meta, s) {
  const r = meta && meta.robots && meta.robots[s];
  return !!(r && r.absent);
}
export const DNP_TEXT = "did not play this match: scheduled, but not on the field";
// why a team did not play: { note: one short sentence for the page (export absent_note), basis: "rule" | "rule_dq" |
// "checked_list" (absent_basis), detail: the long rule sentence with shares and percentages, for a tooltip or a
// <details> only (absent_reason without its "no_show: " prefix) }
export function absentWhy(meta, s) {
  const r = (meta && meta.robots && meta.robots[s]) || {};
  return {
    note: r.absent_note || `Not on the field: the software saw only two ${r.alliance || ""} robots.`.replace("  ", " "),
    basis: r.absent_basis || "",
    detail: String(r.absent_reason || "").replace(/^no_show:\s*/, ""),
  };
}
// A slot whose team may not have played (export robots[s].doubtful, the tracker's possible_no_show flag): the
// software saw two robots of that colour nearly all match and never read this team's number. Its track is kept and
// drawn dashed, but its numbers are left out of the export (tables, fuel, averages, rankings); the page says
// "may not have played". It is not "did not play": nobody has settled it.
export function isDoubtful(meta, s) {
  const r = meta && meta.robots && meta.robots[s];
  return !!(r && r.doubtful && !r.absent);
}
export const DOUBT_TEXT = "may not have played";
export function doubtWhy(meta, s) {
  const r = (meta && meta.robots && meta.robots[s]) || {};
  return {
    note: r.doubt_note || `May not have played: the software rarely saw three ${r.alliance || ""} robots together. Its numbers are left out until the video is checked.`.replace("  ", " "),
    detail: String(r.doubt_reason || "").replace(/^possible_no_show:\s*/, ""),
  };
}
export function identityOf(meta, s) {
  const r = meta.robots[s] || {}, al = r.alliance, method = r.identity_method || (r.team ? "bumper_read" : "unassigned");
  if (r.absent) {
    const w = absentWhy(meta, s);
    return { team: r.team || null, level: "absent", text: `Team ${r.team || s} did not play this match. ${w.note}`,
             detail: w.detail, flagged: false, absent: true };
  }
  if (r.doubtful) {
    const w = doubtWhy(meta, s);
    return { team: r.team || null, level: "doubt", text: `${r.team ? `Team ${r.team}` : s} may not have played this match. ${w.note}`,
             detail: w.detail, flagged: true, doubt: true };
  }
  if (!r.team) return { team: null, level: "unknown", text: "team unknown: no bumper read attributable to this robot" };
  const chk = meta.identity_check && al && meta.identity_check[al];
  const flagged = !!(chk && chk.needs_check);
  let level = method === "bumper_read" || method === "override" ? "hand" : method === "auto_read" ? "auto" : "unconfirmed";
  if (flagged && level === "auto") level = "unconfirmed";
  let text = `Team ${r.team}: ${METHOD_TEXT[method] || method}`;
  if (Number.isFinite(r.identity_reads)) text += `; ${r.identity_reads} confident read${r.identity_reads === 1 ? "" : "s"} on this robot`;
  if (flagged) text += `. The ${al} alliance is flagged for a check (${chk.reasons.join("; ")})`;
  return { team: r.team, level, text, flagged };
}
// canvas / plain-text label: the team, else the slot
export function teamShort(meta, s) {
  const i = identityOf(meta, s);
  return i.team ? `${i.team}` : s;
}
// plain text for tooltips and legends: "1114", "R1 (team unknown)"
export function teamText(meta, s) {
  const i = identityOf(meta, s);
  if (i.absent) return `${i.team || s} (did not play)`;
  if (i.doubt) return `${i.team || s} (may not have played)`;
  return i.team ? `${i.team}` : `${s} (team unknown)`;
}
// small HTML mark after a team number that was not entered by hand: a grey "A"; its tooltip says how it was named
export function idMark(meta, s) {
  const i = identityOf(meta, s);
  if (i.absent) return ` <span class="dnp" title="${esc(i.text + (i.detail ? `\n\nDetail: ${i.detail}` : ""))}">did not play</span>`;
  if (i.doubt) return ` <span class="maybe" title="${esc(i.text + (i.detail ? `\n\nDetail: ${i.detail}` : ""))}">may not have played</span>`;
  if (i.level === "auto" || i.level === "unconfirmed") return `<span class="idmark auto" title="${esc(i.text)}">A</span>`;
  return "";
}
// HTML for a team heading: link + mark, or the slot styled as "team unknown"; link(team) builds the team link
export function teamHtml(meta, s, link) {
  const i = identityOf(meta, s);
  if (!i.team) return `<span class="team-unknown" title="${esc(i.text)}">${esc(s)} <small>team unknown</small></span>${i.doubt ? idMark(meta, s) : ""}`;
  return `${link(i.team)}${idMark(meta, s)}`;
}
export function scoutRow(meta, s) {
  const rows = (meta.tables && meta.tables.scouting_summary) || [];
  return rows.find((r) => r.slot === s) || null;
}
// How a match's fuel ranges and grades were made (export key meta.fuel_method, present only for matches processed
// since 14 Dec 2026). range: the low and high say how far the split could move given the launches the software saw
// (before: the spread over the pipeline's alternative assumptions). grade: the letter follows the width of that range
// (before: it followed the old spread). Matches without the key keep the old wording everywhere.
export function fuelMethod(meta) {
  const m = (meta && meta.fuel_method) || {};
  return { range: !!m.range, grade: !!m.grade };
}
export const RANGE_NOTE_OLD = "Ranges are the min–max over the pipeline's named alternative assumptions; grades A–D are the pipeline's confidence.";
export const RANGE_NOTE_NEW = "Ranges show how far the split could move given the launches the software saw; it does not see every launch.";
export const GRADE_NOTE_NEW = "Grades A–D say how wide the range is beside the estimate: A narrow, D wider than the estimate itself.";
export const GRADE_NOTE_MID = "Grades A–D are an older check and do not follow these ranges.";
export const GRADE_TIP_NEW = "grade A to D: how wide the fuel range is beside the estimate (A narrow, D wider than the estimate itself)";
// the sentence about ranges and grades for one match
export function rangeNote(meta) {
  const f = fuelMethod(meta);
  return f.range ? `${RANGE_NOTE_NEW} ${f.grade ? GRADE_NOTE_NEW : GRADE_NOTE_MID}` : RANGE_NOTE_OLD;
}
// tooltip of a grade letter: the caller's old wording unless the match's grade follows the new range
export function gradeTip(meta, old) { return fuelMethod(meta).grade ? GRADE_TIP_NEW : old; }
// the pipeline's caveat text. Text made with the old grade ends with the old spread as "range a-b"; beside a new
// range that would read as a second, different range, so it is left off there (new grade text quotes the new range)
export function fuelCaveat(meta, text) {
  const f = fuelMethod(meta);
  return f.range && !f.grade ? String(text || "").replace(/(^|;\s*)range \d+-\d+\s*$/, "") : text || "";
}
export function summaryRow(meta, s) {
  const rows = (meta.tables && meta.tables.robot_summary) || [];
  return rows.find((r) => r.slot === s) || null;
}
export function fuelRows(meta, s) {
  const rows = (meta.tables && meta.tables.robot_fuel) || [];
  return rows.filter((r) => r.slot === s);
}
export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
