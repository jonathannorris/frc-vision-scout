// Broadcast stalls on the match page (js/data.js cutMask, coastDepth / coastRunLength with a skip mask, seenShare;
// experiment 85): frames of a stall's cut (meta.broadcast_stalls.cuts) are not match time. They count neither in the
// seen share nor in the length of a not-seen gap; without cuts everything is as before.
// Run: node --test tests/dashboard      (Node 22 or later; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import { cutMask, coastDepth, coastRunLength, notSeenAt, notSeenFrames, seenShare, SLOTS } from "../../dashboard/js/data.js";

function match(statusBySlot, cuts) {
  const meta = { id: "t_qm1", fps: 3, zones: ["neutral_zone"], events: { match_start: 10, match_end: 20 },
    broadcast_stalls: cuts ? { cuts } : undefined,
    robots: Object.fromEntries(SLOTS.map((s) => [s, { team: String(1000 + SLOTS.indexOf(s)), alliance: s[0] === "R" ? "red" : "blue" }])) };
  const tracks = {};
  const K = cuts ? cutMask(cuts, 10, "-".repeat(10)) : null;
  for (const s of SLOTS) {
    const st = statusBySlot[s] || "-".repeat(10);
    tracks[s] = { status: st, cDepth: coastDepth(st, K), cRun: coastRunLength(st, K) };
  }
  return { id: meta.id, meta, fps: 3, n: 40, f0: 10, tracks, notSeenN: notSeenFrames(3), cutMask: K };
}

test("the cut mask covers the cut frames of the track window", () => {
  assert.deepEqual([...cutMask([[12, 15], [30, 40]], 10, "dddddddddd")], [0, 0, 1, 1, 1, 0, 0, 0, 0, 0]);
  assert.deepEqual([...cutMask([[5, 11]], 10, "ddd")], [1, 0, 0]);
});

test("cut frames do not lengthen a gap", () => {
  const K = Uint8Array.from([0, 0, 1, 1, 1, 0, 0, 0, 0, 0]);
  // a 5-frame gap with frames 2-4 cut: 2 match frames of gap (under the limit of 3 frames: still estimated)
  assert.deepEqual([...coastRunLength("dcccccdddd", K)], [0, 2, 2, 2, 2, 2, 0, 0, 0, 0]);
  assert.deepEqual([...coastDepth("dcccccdddd", K)], [0, 1, 1, 1, 1, 2, 0, 0, 0, 0]);
  assert.deepEqual([...coastRunLength("dcccccdddd")], [0, 5, 5, 5, 5, 5, 0, 0, 0, 0]);   // no mask: as before
});

test("the seen share leaves the cut frames out", () => {
  const m = match({ R1: "ddddddcccc", R2: "dddddddddd" }, [[16, 18]]);
  // R1: frames 10-15 seen, 16-17 cut, 18-19 a 2-frame gap (estimated, seen): 8 of 8 match frames
  assert.equal(seenShare(m, "R1"), 1);
  const m2 = match({ R1: "ddddcccccc", R2: "dddddddddd" }, [[14, 16]]);
  // R1: 10-13 seen, 14-15 cut, 16-19: a gap of 4 match frames (over 3): not seen -> 4 of 8
  assert.equal(seenShare(m2, "R1"), 0.5);
  const m3 = match({ R1: "ddddcccccc" });
  assert.equal(seenShare(m3, "R1"), 0.4);   // no cuts: as before
});

test("the last seen place of a gap with a cut inside it is where it was seen last, not a frame of the cut", () => {
  const m = match({ R1: "ddcccccccc" }, [[14, 16]]), t = m.tracks.R1;   // seen to frame 11; a gap from 12 on, frames 14 and 15 cut
  Object.assign(t, { x: [...Array(10).keys()], y: Array(10).fill(0), u: Array(10).fill(0), v: Array(10).fill(0) });
  const late = notSeenAt(m, "R1", 19);
  assert.deepEqual([late.lastFrame, late.last && late.last.x, late.secs], [11, 1, 2]);   // 6 match frames at 3 a second
});
