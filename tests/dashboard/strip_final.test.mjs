// The match page's score strip and fuel line at the match's last frame (dashboard/js/playback.js liveAt,
// liveStripHtml, fuelDetailHtml): from the last frame of the match on they give meta.final, every earlier frame the
// score bar's own reading. Pure functions, no page: synthetic matches shaped like the exported ones
// (js/data.js decode: m.meta, m.n, m.ov per-frame arrays, m.allianceFuel).
// Run: node --test tests/dashboard      (Node 22 or later; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import * as P from "../../dashboard/js/playback.js";

const { liveAt, liveStripHtml, fuelDetailHtml } = P;

// per-frame array of n values from [frame, value] steps (as frames.json's run-length series)
function steps(n, st) {
  const a = new Array(n).fill(null);
  let k = 0, v = null;
  for (let i = 0; i < n; i++) { while (k < st.length && st[k][0] <= i) v = st[k++][1]; a[i] = v; }
  return a;
}
// alliance fuel split [counter, robots, human player, unattributed]: -1 where there is none (as decode's expand)
function split(n, st) {
  const s = steps(n, st), col = (j) => Int16Array.from(s, (v) => (v ? v[j] : -1));
  return { counter: col(0), robots: col(1), hp: col(2), unattr: col(3) };
}

// Waterloo qm10 in small: the bar froze with 0:53 left (frame 50 here), the buzzer at frame 100 (match_end), the
// last kept frame 99 carries the closing step; the bar shows the final 117 / 439 only at frame 104, after the buzzer
function frozenBarMatch({ final = { red_score: 117, blue_score: 439, red_fuel: 117, red_fuel_target: 360, blue_fuel: 439, blue_fuel_target: 360 } } = {}) {
  const n = 120;
  const meta = {
    id: "test_qm10",
    match_window: {
      rule: "match_time_v2", applied: true, match_start: 0, match_end: 100, first_frame: 0, last_frame: 99,
      closing: { frame: 99, red: { balls: 52, in_match: 65, counter: 117 }, blue: { balls: 175, in_match: 264, counter: 439 } },
      bar: { last_tick_frame: 50, clock_s: 53, blind_s: 52.0, clock_vs_video_s: -0.0, video_after_buzzer_s: 17.9 },
    },
  };
  if (final) meta.final = final;
  const ov = {
    phase: steps(n, [[0, "teleop"], [100, "post"]]),
    timer_s: steps(n, [[0, 60], [50, 53]]),
    red_score: steps(n, [[0, 60], [50, 65], [104, 117]]), blue_score: steps(n, [[0, 250], [50, 264], [104, 439]]),
    red_fuel: steps(n, [[0, 60], [50, 65], [104, 117]]), blue_fuel: steps(n, [[0, 250], [50, 264], [104, 439]]),
    red_fuel_target: steps(n, [[0, 100], [104, 360]]), blue_fuel_target: steps(n, [[0, 360]]),
    shift_num: steps(n, [[0, 5], [104, null]]), shift_total: steps(n, [[0, 6], [104, null]]),
    shift_timer_s: steps(n, [[0, 30], [50, 23], [104, null]]),
    red_arrow: steps(n, [[0, 0]]), blue_arrow: steps(n, [[0, 1]]),
  };
  const allianceFuel = {
    red: split(n, [[0, [60, 42, 18, 0]], [50, [65, 47, 18, 0]], [99, [117, 93, 24, 0]], [100, null]]),
    blue: split(n, [[0, [250, 230, 20, 0]], [50, [264, 244, 20, 0]], [99, [439, 419, 20, 0]], [100, null]]),
  };
  return { id: meta.id, meta, n, fps: 30, ov, allianceFuel };
}

// an ordinary match under match_time_v1 (no closing record, nothing counted after the buzzer in its series): a live
// bar to the buzzer at frame 100; the bar's counter rose by two after it, so meta.final (its final reading) is 359
function v1Match() {
  const n = 120;
  const meta = {
    id: "test_qm1",
    match_window: { rule: "match_time_v1", applied: true, match_start: 0, match_end: 100, first_frame: 0, last_frame: 99 },
    final: { red_score: 496, blue_score: 364, red_fuel: 491, red_fuel_target: 500, blue_fuel: 359, blue_fuel_target: 360 },
  };
  const ov = {
    phase: steps(n, [[0, "teleop"], [100, "post"]]),
    timer_s: steps(n, [[0, 3], [40, 2], [70, 1], [100, 0]]),
    red_score: steps(n, [[0, 490], [80, 496]]), blue_score: steps(n, [[0, 362], [105, 364]]),
    red_fuel: steps(n, [[0, 485], [80, 491]]), blue_fuel: steps(n, [[0, 357], [105, 359]]),
    red_fuel_target: steps(n, [[0, 500]]), blue_fuel_target: steps(n, [[0, 360]]),
    shift_num: steps(n, [[0, 6]]), shift_total: steps(n, [[0, 6]]), shift_timer_s: steps(n, [[0, 3], [40, 2], [70, 1]]),
    red_arrow: steps(n, [[0, 1]]), blue_arrow: steps(n, [[0, 1]]),
  };
  const allianceFuel = {
    red: split(n, [[0, [485, 474, 11, 0]], [80, [491, 480, 11, 0]], [100, null]]),
    blue: split(n, [[0, [357, 342, 15, 0]], [100, null]]),
  };
  return { id: meta.id, meta, n, fps: 30, ov, allianceFuel };
}

const fuelLine = (L, a) => {
  const h = fuelDetailHtml(L), m = h.match(new RegExp(`<div class="fd ${a}">.*?<b>([^<]*)</b><span class="dim">/([^<]*)</span>`));
  return m && `${m[1]}/${m[2]}`;
};
const stripScores = (L) => [...liveStripHtml(L).matchAll(/<span class="ss-score">([^<]*)<\/span>/g)].map((x) => x[1]);

test("the match's last frame: the closing step's frame, else the window's last frame, else none", () => {
  const matchLastFrame = P.matchLastFrame;
  assert.equal(typeof matchLastFrame, "function");
  assert.equal(matchLastFrame(frozenBarMatch().meta), 99);
  assert.equal(matchLastFrame(v1Match().meta), 99);
  assert.equal(matchLastFrame({}), null);
  assert.equal(matchLastFrame({ match_window: { rule: "match_time_v2", applied: false, reason: "no match_end" } }), null);
  assert.equal(matchLastFrame({ match_window: { applied: true, last_frame: 80, closing: { frame: null } } }), 80);
});

test("v2 match with a closing record (frozen bar): the last frame shows meta.final; earlier frames the bar", () => {
  const m = frozenBarMatch();
  const end = liveAt(m, 99);
  assert.deepEqual(stripScores(end), ["117", "439"]);
  assert.equal(fuelLine(end, "red"), "117/360");
  assert.equal(fuelLine(end, "blue"), "439/360");
  // the fuel split already adds up to the final at the closing frame
  assert.equal(end.red.split.robots + end.red.split.hp + end.red.split.unattr, 117);
  assert.equal(end.blue.split.robots + end.blue.split.hp + end.blue.split.unattr, 439);
  // the bar froze 52 s before the buzzer: at the buzzer the clock is out, the last shift, both hubs counting (end game)
  assert.equal(end.clock, "0:00");
  assert.equal(end.phase, "TELEOP");
  assert.equal(end.shift, "Shift 6/6");
  assert.equal(end.shiftLeft, "0:00");
  assert.equal(end.red.hub, "on");
  assert.equal(end.blue.hub, "on");
  // one second before the end: unchanged, the bar's frozen reading
  const before = liveAt(m, 69);
  assert.deepEqual(stripScores(before), ["65", "264"]);
  assert.equal(fuelLine(before, "red"), "65/100");
  assert.equal(fuelLine(before, "blue"), "264/360");
  assert.deepEqual([before.clock, before.shift, before.shiftLeft, before.red.hub, before.blue.hub], ["0:53", "Shift 5/6", "0:23", "off", "on"]);
  // mid-match: the bar
  assert.deepEqual(stripScores(liveAt(m, 20)), ["60", "250"]);
  // after the buzzer (MATCH OVER, the bar still lagging at frame 101): the final, the clock out
  const post = liveAt(m, 101);
  assert.equal(post.phase, "MATCH OVER");
  assert.deepEqual(stripScores(post), ["117", "439"]);
  assert.equal(fuelLine(post, "red"), "117/360");
  assert.equal(post.clock, "0:00");
  assert.equal(post.red.hub, "none");
});

test("v1 match (no closing record): the window's last frame shows meta.final; earlier frames the bar", () => {
  const m = v1Match();
  const end = liveAt(m, 99);
  assert.deepEqual(stripScores(end), ["496", "364"]);
  assert.equal(fuelLine(end, "red"), "491/500");
  assert.equal(fuelLine(end, "blue"), "359/360");
  // a live bar: clock, period and hub marks at the last frame are the bar's own
  assert.deepEqual([end.clock, end.shift, end.shiftLeft, end.red.hub, end.blue.hub], ["0:01", "Shift 6/6", "0:01", "on", "on"]);
  const before = liveAt(m, 98);
  assert.deepEqual(stripScores(before), ["496", "362"]);
  assert.equal(fuelLine(before, "blue"), "357/360");
  assert.equal(before.clock, "0:01");
});

test("final values missing: each missing one falls back to the bar", () => {
  // playoff matches publish no fuel targets in meta.final: scores and fuel final, targets the bar's
  const m = frozenBarMatch({ final: { red_score: 117, blue_score: 439, red_fuel: 117, red_fuel_target: null, blue_fuel: 439, blue_fuel_target: null } });
  const end = liveAt(m, 99);
  assert.deepEqual(stripScores(end), ["117", "439"]);
  assert.equal(fuelLine(end, "red"), "117/100");
  assert.equal(fuelLine(end, "blue"), "439/360");
  // no meta.final at all: the scores and fuel the bar reads (as before); the frozen clock still reads out at the buzzer
  const none = liveAt(frozenBarMatch({ final: null }), 99);
  assert.deepEqual(stripScores(none), ["65", "264"]);
  assert.equal(fuelLine(none, "red"), "65/100");
  assert.equal(none.clock, "0:00");
  // no match window (not trimmed): the bar throughout, the last frame included
  const raw = v1Match();
  delete raw.meta.match_window;
  const L = liveAt(raw, 99);
  assert.deepEqual(stripScores(L), ["496", "362"]);
  assert.equal(L.clock, "0:01");
});
