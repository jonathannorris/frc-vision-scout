// Auto times where the broadcast did not show the start of the match (dashboard/js/autoview.js).
import test from "node:test"; import assert from "node:assert/strict";
import { officialAuto, autoLead, autoWords, autoPoints, autoBursts, matchNotShown, startUnknown } from "../../dashboard/js/autoview.js";

const robot = (no) => ({ has_track: true, alliance: "red", detected_frac: 1, longest_gap_s: 0, start: no ? { lane: null, not_shown_s: no } : { lane: "depot_bump" }, bursts: [{ t0: 0.9, t1: 2.1 }, { t0: 10, t1: 12.4 }], path: { f0: 0, step: 30, x: [1, null, 2], y: [1, null, 2], status: "d-d" } });
const meta = (ms, no, a0 = Math.max(0, ms)) => ({ events: { match_start: ms }, auto: { a0, a1: a0 + 475, fps: 30, robots: { R1: { has_track: false }, R2: robot(no) } } });
const words = (m) => autoWords(m.auto.robots.R2, autoBursts(m.auto.robots.R2, m.auto), autoLead(m));

test("the video begins 4.2 s late: every time counts from the start of the match", () => {
  const m = meta(-126, 4.2);
  assert.equal(autoLead(m), 4.2); assert.equal(matchNotShown(m), 4.2);
  assert.equal(words(m), "The broadcast did not show the first 4 seconds. Scoring at 5 to 6 s and 14 to 17 s.");
  const p = autoPoints(m.auto.robots.R2, m.auto, null, false, autoLead(m));
  assert.deepEqual([p[0].t, p[1], p[2].t, p[2].f], [4.2, null, 6.2, 60]);
});
test("the video runs from the start but shows something else: its times are match time already", () => {
  const m = meta(163, 14.6);
  assert.equal(autoLead(m), 0); assert.equal(matchNotShown(m), 14.6);
  assert.equal(words(m), "The broadcast did not show the first 15 seconds. Scoring at 1 to 2 s and 10 to 12 s.");
});
test("scoring right after a hidden start never reads as earlier than the picture came back", () => {
  const at = (no, t0, t1) => autoWords({ ...robot(no), bursts: [] }, [{ t0, t1 }]);
  assert.match(at(2.57, 2.4, 3.13), /first 3 seconds\. Scoring at 3 s\./);
  assert.match(at(5.6, 5.43, 9.17), /first 6 seconds\. Scoring at 6 to 9 s\./);
  assert.match(at(0, 0.4, 2.1), /Scoring at 0 to 2 s\./);
});
test("two bursts that meet in whole seconds read as one", () => {
  const say = (...b) => autoWords({ ...robot(0), bursts: [] }, b.map(([t0, t1, pass]) => ({ t0, t1, pass })));
  assert.match(say([5, 7], [13.9, 15.8], [16.1, 17.2]), /Scoring at 5 to 7 s and 14 to 17 s\./);
  assert.match(say([14, 16], [17, 18], [16, 17, true]), /Scoring at 14 to 16 s and 17 to 18 s\. Passing at 16 to 17 s\./);
});
test("a robot first seen on the other alliance's half: its start is not known, its times stay", () => {
  const m = meta(163, 0); m.auto.robots.R2.start = { x: null, lane: null, other_half: true };
  assert.equal(startUnknown(m.auto.robots.R2), true); assert.equal(startUnknown(robot(0)), false); assert.equal(startUnknown(robot(4.2)), true); assert.equal(matchNotShown(m), 0);
  assert.equal(words(m), "Where it started is not known. Scoring at 1 to 2 s and 10 to 12 s.");
});
test("nothing changes where the data does not say that the start is missing", () => {
  for (const m of [meta(163, 0), meta(0, 0), meta(-126, 0), { auto: meta(0, 0).auto }]) {
    assert.deepEqual([autoLead(m), matchNotShown(m)], [0, 0]);
    assert.equal(words(m), "Starts at the depot bump. Scoring at 1 to 2 s and 10 to 12 s.");
  }
  assert.deepEqual([autoLead({ events: {} }), matchNotShown({})], [0, 0]);
});

test("the official fuel in auto is not shown beside the auto of a play that was played again", () => {
  const tba = { periods: [{ period: "auto", red: { official: 49 }, blue: { official: 87 } }] };
  assert.match(officialAuto({ tba }), /red <b>49<\/b>, blue <b>87<\/b>/);
  assert.equal(officialAuto({ tba: null }), "");
  const again = officialAuto({ tba, video_of_replayed_play: true });
  assert.match(again, /played twice/); assert.doesNotMatch(again, /49|87/);
});
