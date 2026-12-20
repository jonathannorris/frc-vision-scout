// The "not seen" display rule on the match page (js/data.js NOT_SEEN_S, notSeenFrames, coastRunLength,
// notSeenMask, notSeenAt, notSeenText, seenShare, seenBarHtml; trackAt(...).notSeen; js/playback.js
// drawVideoOverlay): a robot is not seen for the whole of any unbroken run of status "c" longer than
// round(1.0 * fps) frames; shorter runs stay "estimated" exactly as before.
// Run: node --test tests/dashboard      (Node 22 or later; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import { NOT_SEEN_S, notSeenFrames, coastDepth, coastRunLength, notSeenMask, notSeenAt, notSeenText, seenShare,
  seenBarHtml, trackAt, SLOTS } from "../../dashboard/js/data.js";
import { setStyle } from "../../dashboard/js/draw.js";
import { drawVideoOverlay } from "../../dashboard/js/playback.js";

test("the limit is round(1.0 * fps) frames", () => {
  assert.equal(NOT_SEEN_S, 1.0);
  assert.equal(notSeenFrames(30), 30);
  assert.equal(notSeenFrames(29.97), 30);
  assert.equal(notSeenFrames(59.94), 60);
  assert.equal(notSeenFrames(25), 25);
});

test("a run longer than the limit is not seen from its first frame to its last; at the limit it stays estimated", () => {
  const N = 3, fps = 3;   // round(1.0 * 3) = 3 frames
  assert.deepEqual([...coastDepth("dcccd")], [0, 1, 2, 3, 0]);
  assert.deepEqual([...coastRunLength("dccccd-cc")], [0, 4, 4, 4, 4, 0, 0, 2, 2]);
  assert.equal(notSeenFrames(fps), N);
  assert.deepEqual([...notSeenMask("dcccd", fps)], [0, 0, 0, 0, 0]);          // 3 frames = the limit: estimated
  assert.deepEqual([...notSeenMask("dccccd", fps)], [0, 1, 1, 1, 1, 0]);      // 4 frames: the whole run
  // "-" (no track) breaks a run; a run at the start or end of the track counts the same
  assert.deepEqual([...notSeenMask("cccc-ccd-cc", fps)], [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]);
  assert.deepEqual([...notSeenMask("ddcccc", fps)], [0, 0, 1, 1, 1, 1]);
  assert.deepEqual([...notSeenMask("", fps)], []);
  // at 30 fps: 30 estimated frames stay estimated, 31 are not seen
  assert.equal(notSeenMask("d" + "c".repeat(30) + "d", 30).reduce((a, b) => a + b, 0), 0);
  assert.equal(notSeenMask("d" + "c".repeat(31) + "d", 30).reduce((a, b) => a + b, 0), 31);
});

// a match shaped like data.js decode's output (fps 3, so the limit is 3 frames)
function match(statusBySlot) {
  const meta = { id: "t_qm1", fps: 3, zones: ["neutral_zone"], events: { match_start: 10, match_end: 20 },
    robots: Object.fromEntries(SLOTS.map((s) => [s, { team: String(1000 + SLOTS.indexOf(s)), alliance: s[0] === "R" ? "red" : "blue" }])) };
  const tracks = {};
  for (const s of SLOTS) {
    const st = statusBySlot[s] || "-".repeat(10), n = st.length, a = (v) => Float32Array.from({ length: n }, (_, i) => v + i);
    tracks[s] = { status: st, x: a(1), y: a(2), u: a(100), v: a(200), b0: a(90), b1: a(190), b2: a(110), b3: a(210),
      sp: a(0.5), zone: "0".repeat(n), name: null, cDepth: coastDepth(st), cRun: coastRunLength(st) };
  }
  return { id: meta.id, meta, fps: 3, n: 40, f0: 10, tracks, notSeenN: notSeenFrames(3), hasNames: false, falseSlots: new Set(), launches: [] };
}

test("notSeenAt: seconds since the last detection and the last seen position; trackAt carries the flag", () => {
  const m = match({ R1: "ddccccccdd", R2: "dddcccdddd", R3: "ccccdddddd" });
  assert.equal(notSeenAt(m, "R1", 11), null);                 // detected
  const ns = notSeenAt(m, "R1", 12);                          // first frame of a 6-frame gap: already not seen
  assert.ok(ns);
  assert.equal(ns.lastFrame, 11);
  assert.ok(Math.abs(ns.secs - 1 / 3) < 1e-9);
  assert.deepEqual(ns.last, { x: 2, y: 3, u: 101, v: 201 });  // position at the last "d" frame (index 1)
  const late = notSeenAt(m, "R1", 17);
  assert.equal(late.lastFrame, 11);
  assert.equal(late.secs, 2);
  assert.equal(notSeenText(late), "not seen 2 s");
  assert.equal(notSeenText(ns), "not seen <1 s");
  assert.equal(notSeenAt(m, "R1", 18), null);                 // seen again
  assert.equal(trackAt(m, "R1", 12).notSeen, true);
  assert.equal(trackAt(m, "R1", 12).coasted, true);
  assert.equal(trackAt(m, "R1", 11).notSeen, false);
  for (let f = 13; f <= 15; f++) { assert.equal(notSeenAt(m, "R2", f), null); assert.equal(trackAt(m, "R2", f).notSeen, false); }  // 3 frames: estimated
  const r3 = notSeenAt(m, "R3", 11);                          // the gap starts the track: no last seen position
  assert.ok(r3); assert.equal(r3.last, null);
  assert.equal(notSeenAt(m, "R1", 9), null);                  // before the track
  assert.equal(notSeenAt(m, "R1", 40), null);                 // after it
});

test("seen share over the match; under half is marked low", () => {
  const m = match({ R1: "ddccccccdd", R2: "dddcccdddd", R3: "cccccccccc", B1: "ddddd-----" });
  assert.ok(Math.abs(seenShare(m, "R1") - 0.4) < 1e-9);
  assert.equal(seenShare(m, "R2"), 1);
  assert.equal(seenShare(m, "R3"), 0);
  assert.equal(seenShare(m, "B1"), 0.5);                       // no track counts as not seen
  assert.match(seenBarHtml(m, "R1"), /seen-share low/);
  assert.match(seenBarHtml(m, "R1"), /seen <b>40%<\/b> of the match/);
  assert.doesNotMatch(seenBarHtml(m, "R2"), /low/);
  assert.doesNotMatch(seenBarHtml(m, "B1"), /seen-share low/);  // exactly half: not low
  assert.equal(seenBarHtml(m, "B2"), "");                        // no track at all: no bar
});

// a canvas context that records what is drawn
function fakeCtx() {
  const calls = [];
  const ctx = new Proxy({}, {
    get: (o, k) => (k in o ? o[k] : k === "measureText" ? () => ({ width: 20 }) : (...a) => { calls.push([k, ...a]); }),
    set: (o, k, v) => { o[k] = v; return true; },
  });
  return { ctx, calls };
}

test("video overlay: nothing for a robot that is not seen, from the first frame of the gap", () => {
  setStyle({ style: { trail_s: 1, slot_color: Object.fromEntries(SLOTS.map((s) => [s, "#cc3333"])), slot_light_text: [],
    alliance_color: { red: "#d00", blue: "#00d" }, shapes: { 1: "circle", 2: "square", 3: "triangle" }, shoot_color: "#ff0",
    shoot_false_color: "#999" } });
  const m = match({ R1: "ddccccccdd", R2: "dddcccdddd" });
  const layers = { trails: true, boxes: true, labels: true, shooting: false, flights: false };
  for (const f of [12, 15, 17]) {
    const marks = drawVideoOverlay(fakeCtx().ctx, 1920, 1080, m, f, { layers });
    assert.deepEqual(marks.map((k) => k.s), ["R2"], `frame ${f}`);
  }
  const back = drawVideoOverlay(fakeCtx().ctx, 1920, 1080, m, 18, { layers });
  assert.deepEqual(back.map((k) => k.s), ["R1", "R2"]);
  assert.equal(back[0].coasted, false);
  // a gap at the limit is drawn as before: estimated (hollow, dashed)
  const est = drawVideoOverlay(fakeCtx().ctx, 1920, 1080, m, 14, { layers }).find((k) => k.s === "R2");
  assert.equal(est.coasted, true);
});
