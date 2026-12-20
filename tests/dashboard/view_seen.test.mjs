// "Seen in alliance camera" on the match page (js/data.js decode, posFields, stateAt, trackAt, notSeenAt,
// seenShare, seenWord; export fields frames.json tracks[slot].pos_state / pos_view / pos_vbox): "v" counts as seen,
// the k-th "v" maps to pos_view[k] / pos_vbox[k], and a match without pos_state is decoded exactly as before.
// Run: node --test tests/dashboard      (Node 22 or later; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import { decode, posFields, stateAt, trackAt, notSeenAt, notSeenText, seenShare, seenBarHtml, seenWord, coastDepth,
  coastRunLength, SLOTS, VIEW_TEXT } from "../../dashboard/js/data.js";

// a match at 3 fps (the not-seen limit is round(1.0 * 3) = 3 frames); tracks start at frame 10
function frames(statusBySlot, posBySlot = {}) {
  const tracks = {};
  for (const s of SLOTS) {
    const st = statusBySlot[s] || "d".repeat(12), n = st.length, a = (v) => Array.from({ length: n }, (_, i) => v + i);
    tracks[s] = { status: st, x: a(1), y: a(2), u: a(100), v: a(200), b0: a(90), b1: a(190), b2: a(110), b3: a(210),
      sp: a(0.5), zone: "0".repeat(n) };
    if (posBySlot[s]) Object.assign(tracks[s], posBySlot[s]);
  }
  return { frames: 40, tracks_f0: 10, tracks_f1: 21, tracks };
}
const META = { id: "t_qm1", fps: 3, zones: ["neutral_zone"], events: { match_start: 10, match_end: 22 },
  robots: Object.fromEntries(SLOTS.map((s) => [s, { team: String(1000 + SLOTS.indexOf(s)), alliance: s[0] === "R" ? "red" : "blue" }])) };

const ST = "ddcccccccccd";              // a 9-frame gap: not seen without the alliance cameras
const PS = "ddcccvvccccd";              // the same frames with pos_state: two "v" frames split it
const VIEW = { pos_state: PS, pos_view: "rb", pos_vbox: [[1, 2, 3, 4], [5, 6, 7, 8]] };

test("without pos_state everything is worked out from status exactly as before", () => {
  const m = decode(META, frames({ R1: ST }));
  assert.equal(m.hasViews, false);
  const t = m.tracks.R1;
  assert.equal(t.pos, null); assert.equal(t.vIdx, null);
  assert.deepEqual([...t.cDepth], [...coastDepth(ST)]);
  assert.deepEqual([...t.cRun], [...coastRunLength(ST)]);
  assert.deepEqual(m.viewRuns.R1, []);
  for (let f = 10; f < 22; f++) {
    const p = trackAt(m, "R1", f);
    assert.equal(p.inView, false); assert.equal(p.view, null); assert.equal(p.vbox, null);
    assert.equal(p.coasted, ST[f - 10] !== "d");
    assert.equal(p.notSeen, ST[f - 10] === "c");                  // the whole 9-frame run
    assert.equal(seenWord(p), ST[f - 10] === "d" ? "detected" : "estimated");
  }
  assert.ok(Math.abs(seenShare(m, "R1") - 3 / 12) < 1e-9);
  assert.doesNotMatch(seenBarHtml(m, "R1"), /alliance camera/);
  // a pos_state out of step with status (wrong length) is ignored
  const bad = decode(META, frames({ R1: ST }, { R1: { pos_state: "dd" } }));
  assert.equal(bad.tracks.R1.pos, null);
  assert.deepEqual([...bad.tracks.R1.cRun], [...coastRunLength(ST)]);
});

test("a v frame breaks an unseen run and counts as seen", () => {
  const m = decode(META, frames({ R1: ST }, { R1: VIEW }));
  assert.equal(m.hasViews, true);
  // runs of c in pos_state: 3 frames (12-14, at the limit: estimated), 4 frames (17-20: not seen)
  assert.deepEqual(SLOTS.slice(0, 1).map((s) => [10, 11, 12, 14, 15, 16, 17, 20, 21].map((f) => stateAt(m, s, f)))[0],
    ["d", "d", "c", "c", "v", "v", "n", "n", "d"]);
  assert.equal(trackAt(m, "R1", 14).notSeen, false);
  assert.equal(trackAt(m, "R1", 17).notSeen, true);
  const v = trackAt(m, "R1", 15);
  assert.equal(v.inView, true); assert.equal(v.coasted, false); assert.equal(v.notSeen, false);
  assert.equal(seenWord(v), VIEW_TEXT);
  assert.equal(seenWord(v, true), `${VIEW_TEXT} (red)`);
  assert.deepEqual(m.viewRuns.R1, [[15, 17]]);
  assert.deepEqual(m.notSeenRuns.R1, [[17, 21]]);
  assert.deepEqual(m.estRuns.R1, [[12, 15]]);
  // seen: d d c c c v v (7 of 12) + d at the end
  assert.ok(Math.abs(seenShare(m, "R1") - 8 / 12) < 1e-9);
  assert.match(seenBarHtml(m, "R1"), /alliance camera/);
});

test("the k-th v maps to pos_view[k] and pos_vbox[k]", () => {
  const m = decode(META, frames({ R1: ST }, { R1: VIEW }));
  assert.deepEqual([...m.tracks.R1.vIdx], [-1, -1, -1, -1, -1, 0, 1, -1, -1, -1, -1, -1]);
  assert.equal(trackAt(m, "R1", 15).view, "r"); assert.deepEqual(trackAt(m, "R1", 15).vbox, [1, 2, 3, 4]);
  assert.equal(trackAt(m, "R1", 16).view, "b"); assert.deepEqual(trackAt(m, "R1", 16).vbox, [5, 6, 7, 8]);
  assert.equal(trackAt(m, "R1", 14).vbox, null);
  // view / box lists out of step with the v count are left out, pos_state still counts
  const f = posFields({ status: ST, pos_state: PS, pos_view: "r", pos_vbox: [[1, 2, 3, 4]] });
  assert.equal(f.view, null); assert.equal(f.vbox, null); assert.equal(f.pos, PS);
});

test("not-seen seconds and the last seen position count from the last v frame", () => {
  const m = decode(META, frames({ R1: ST }, { R1: VIEW }));
  const ns = notSeenAt(m, "R1", 20);       // 4th frame after the last v (frame 16)
  assert.equal(ns.lastFrame, 16);
  assert.ok(Math.abs(ns.secs - 4 / 3) < 1e-9);
  assert.equal(notSeenText(ns), "not seen 1 s");
  assert.deepEqual(ns.last, { x: 7, y: 8, u: 106, v: 206 });   // the position at frame 16 (index 6)
  assert.equal(notSeenAt(m, "R1", 17).lastFrame, 16);
  assert.equal(notSeenText(notSeenAt(m, "R1", 17)), "not seen <1 s");
  // without pos_state the same frame counts from the last d (frame 11)
  const old = decode(META, frames({ R1: ST }));
  assert.equal(notSeenAt(old, "R1", 20).lastFrame, 11);
  assert.equal(notSeenText(notSeenAt(old, "R1", 20)), "not seen 3 s");
});
