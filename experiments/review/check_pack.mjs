// Checks a built review pack: node check_pack.mjs <site dir> [<second build dir>]
// - case ids unique, of the form <match>_<slot>_<frame_start>, and (with a second build) identical in both builds
// - match time only (page version "f" on): every case in match time, every top photo and field view in match time
// - order: no agent could settle first, then settled by an agent; a match's cases together inside each group,
//   longest first; set-aside cases (page version "g", field set_aside) after the queue, each with a known reason that
//   holds and a resume_id pointing at a queue case
// - nothing to judge (page version "g"): a queue case should have a photo the software filter does not flag and, if cut
//   at the buzzer, at least 1.0 s left; the live pack keeps such cases only when the owner already answered or marked
//   them, so they are listed here (not failed) for a look
// - every sheet a case or team points at exists; every cell lies inside its JPEG; JPEG sizes match the JSON
// - publishing limits: files, total size, largest file
import fs from "node:fs";
import path from "node:path";

const dir = process.argv[2];
const other = process.argv[3];
let bad = 0;
const fail = (m) => { bad++; console.log("FAIL", m); };

function jpegSize(file) {
  const b = fs.readFileSync(file);
  if (b[0] !== 0xff || b[1] !== 0xd8) return null;
  let i = 2;
  while (i < b.length) {
    if (b[i] !== 0xff) { i++; continue; }
    const m = b[i + 1];
    const len = b.readUInt16BE(i + 2);
    if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) {
      return { h: b.readUInt16BE(i + 5), w: b.readUInt16BE(i + 7) };
    }
    i += 2 + len;
  }
  return null;
}

const cases = JSON.parse(fs.readFileSync(path.join(dir, "cases.json"), "utf8"));
const teams = JSON.parse(fs.readFileSync(path.join(dir, "teams.json"), "utf8"));

// ids
const ids = cases.map((c) => c.id);
if (new Set(ids).size !== ids.length) fail("case ids not unique");
for (const c of cases) if (c.id !== `${c.match}_${c.slot}_${c.frame_start}`) fail("id not derived from data: " + c.id);
if (other) {
  const c2 = JSON.parse(fs.readFileSync(path.join(other, "cases.json"), "utf8"));
  const same = JSON.stringify(c2.map((c) => c.id)) === JSON.stringify(ids);
  console.log("second build: same ids in the same order:", same);
  if (!same) fail("ids differ between builds");
  const geo = (cs) => JSON.stringify(cs.map((c) => [c.id, c.sheet, c.sheet_w, c.sheet_h, c.crops.map((x) => [x.frame, x.x, x.y]), c.wide && c.wide.y]));
  console.log("second build: same sheets and geometry:", geo(c2) === geo(cases));
}

// order
const g = { unsettled: 0, settled_by_agent: 1 };
const counts = {};
const allFlagged = (c) => c.crops.length > 0 && c.crops.every((x) => x.auto && x.auto.hide === true);
const queue = cases.filter((c) => !c.set_aside);
const aside = cases.filter((c) => c.set_aside);
const queueIds = new Set(queue.map((c) => c.id));
for (let i = 0; i < cases.length; i++) {
  const c = cases[i];
  if (c.order !== i + 1) fail("order field " + c.id);
  if (c.set_aside) {
    if (i < queue.length) fail("set-aside case inside the queue " + c.id);
    const r = c.set_aside.reason;
    if (r === "no_robot_any_photo") { if (!allFlagged(c)) fail("set aside as no robot, but a photo is not flagged " + c.id); }
    else if (r === "under_1s_after_cut") { if (!(c.stretch_before_cut && c.seconds < 1.0)) fail("set aside as short, but it is not " + c.id); }
    else fail("unknown set-aside reason " + c.id);
    if (typeof c.set_aside.text !== "string" || !c.set_aside.text) fail("set-aside text " + c.id);
    if (c.set_aside.resume_id !== null && !queueIds.has(c.set_aside.resume_id)) fail("resume_id not a queue case " + c.id);
    continue;
  }
  counts[c.group] = (counts[c.group] || 0) + 1;
  if (!c.in_match_time) fail("case outside match time " + c.id);
  if (c.crops.some((x) => x.in_match !== true)) fail("photo outside match time in " + c.id);
  if (c.wide && c.wide.in_match !== true) fail("field view outside match time in " + c.id);
  const want = c.agent.judged_right === "cannot_tell" ? "unsettled" : "settled_by_agent";
  if (c.group !== want) fail("group " + c.id);
  if (i && g[cases[i - 1].group] > g[c.group]) fail("groups out of order at " + c.id);
}
console.log(`queue ${queue.length}, set aside ${aside.length}: ` + aside.map((c) => `${c.id} (${c.set_aside.reason})`).join(", "));
console.log("queue cases with every photo flagged (allowed only if the owner answered or marked them):",
  queue.filter(allFlagged).map((c) => c.id).join(", ") || "none");
console.log("queue cases cut at the buzzer to under 1.0 s (same):",
  queue.filter((c) => c.stretch_before_cut && c.seconds < 1.0).map((c) => c.id).join(", ") || "none");
for (const grp of Object.keys(g)) {
  const cs = queue.filter((c) => c.group === grp);
  const seen = new Set();
  let prevMatch = null;
  for (const c of cs) {
    if (c.match !== prevMatch) {
      if (seen.has(c.match)) fail(`match ${c.match} split inside ${grp}`);
      seen.add(c.match);
      prevMatch = c.match;
    }
  }
  for (let i = 1; i < cs.length; i++) {
    const sec = (c) => (c.stretch_before_cut || c).seconds;   // order uses the stretch as built (before any cut at the buzzer)
    if (cs[i].match === cs[i - 1].match && sec(cs[i]) > sec(cs[i - 1])) fail("not longest first: " + cs[i].id);
  }
}
console.log("groups:", counts, "first cases:", cases.slice(0, 3).map((c) => `${c.id} ${c.seconds}s`).join(", "));

// sheets and cells
const sizeCache = new Map();
function checkSheet(rel, w, h, cells, who) {
  const f = path.join(dir, rel);
  if (!fs.existsSync(f)) { fail(`${who}: missing ${rel}`); return; }
  const s = sizeCache.get(f) || jpegSize(f);
  sizeCache.set(f, s);
  if (!s) { fail(`${who}: not a JPEG ${rel}`); return; }
  if (s.w !== w || s.h !== h) fail(`${who}: sheet ${s.w}x${s.h} but JSON says ${w}x${h}`);
  for (const c of cells) {
    if (c.x < 0 || c.y < 0 || c.x + c.w > s.w || c.y + c.h > s.h) fail(`${who}: cell outside ${rel}`);
  }
}
let nCrops = 0;
for (const c of cases) {
  if (!c.sheet) { fail("no sheet " + c.id); continue; }
  if (c.crops.length < 1 || c.crops.length > 6) fail(`${c.id}: ${c.crops.length} crops`);   // 4-6 cut; fewer after dropping out-of-match photos
  nCrops += c.crops.length;
  checkSheet(c.sheet, c.sheet_w, c.sheet_h, c.crops.concat(c.wide ? [c.wide] : []), c.id);
  if (!c.video_url.startsWith("https://") || !/#t=\d+(\.\d+)?$/.test(c.video_url)) fail("video url " + c.id);
  if (c.teams.length !== 3) fail("teams " + c.id);
}
const needTeams = new Set(cases.flatMap((c) => c.teams));
const teamRec = new Map(teams.map((t) => [t.team, t]));
let withPhotos = 0, none = [], src = {};
for (const t of needTeams) {
  const r = teamRec.get(t);
  if (!r) { fail("no team record " + t); continue; }
  if (!r.sheet) { none.push(t); continue; }
  withPhotos++;
  checkSheet(r.sheet, r.sheet_w, r.sheet_h, r.photos, "team " + t);
  for (const p of r.photos) src[p.source] = (src[p.source] || 0) + 1;
}
console.log(`crops ${nCrops}; teams ${needTeams.size}: with photos ${withPhotos}, none ${JSON.stringify(none)}; photos by source ${JSON.stringify(src)}`);

// limits
let files = 0, total = 0, biggest = 0, bigName = "";
(function walk(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p);
    else {
      files++;
      const s = fs.statSync(p).size;
      total += s;
      if (s > biggest) { biggest = s; bigName = p; }
    }
  }
})(dir);
console.log(`files ${files}, total ${(total / 1e6).toFixed(1)} MB, largest ${(biggest / 1e6).toFixed(2)} MB (${path.basename(bigName)})`);
if (files > 480) fail("more than 480 files");
if (total > 55e6) fail("over 55 MB");
if (biggest > 8e6) fail("a file over 8 MB");
console.log(bad ? `${bad} problems` : "all checks passed");
process.exit(bad ? 1 : 0);
