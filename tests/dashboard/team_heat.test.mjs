import test from "node:test"; import assert from "node:assert/strict";
import { teleopHeat, GAP_S } from "../../dashboard/js/heat.js";

const field = { length: 16, width: 8 }, fps = 30, step = 3; // ten positions a second
const meta = (alliance, x, y, status, events = { teleop_start: 0, match_end: 1e6 }) => ({ fps, events, robots: { R1: { alliance, path: { f0: 0, step, x, y, status } } } });
const sum = (h) => h.frames.reduce((a, b) => a + b, 0), at = (h, x, y) => h.frames[Math.floor(y / h.cell_m) * h.nx + Math.floor(x / h.cell_m)];
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-4, `${a} is not ${b}`);

test("seconds per cell, a blue robot turned round to the same end", () => {
  const h = teleopHeat(field, [{ meta: meta("red", [12.1, 12.1], [2.1, 2.1], "dd"), slot: "R1" }, { meta: meta("blue", [3.9], [5.9], "d"), slot: "R1" }]);
  near(sum(h), 0.3); near(at(h, 12.1, 2.1), 0.3); assert.equal(h.matches, 2);
});
test("only teleop counts", () => {
  const n = 40, h = teleopHeat(field, [{ meta: meta("red", Array(n).fill(1), Array(n).fill(1), "d".repeat(n), { teleop_start: 30, match_end: 59 }), slot: "R1" }]);
  near(sum(h), 1.0); // positions 10 to 19
});
test("a short gap counts, a long one does not, also when it began before teleop", () => {
  const k = GAP_S * 10, run = (gap, ev) => { const s = `d${"c".repeat(gap)}d`; return sum(teleopHeat(field, [{ meta: meta("red", Array(s.length).fill(1), Array(s.length).fill(1), s, ev), slot: "R1" }])); };
  near(run(k), (k + 2) / 10); near(run(k + 1), 0.2);
  near(run(k + 5, { teleop_start: 60, match_end: 1e6 }), 0.1);
});
test("no path, no times, or a place outside the walls", () => {
  const h = teleopHeat(field, [{ meta: { fps, events: {}, robots: { R1: {} } }, slot: "R1" }, { meta: meta("red", [null, 17, -1], [null, 9, -1], "ddd"), slot: "R1" }]);
  near(sum(h), 0.2); assert.equal(h.matches, 1);
});
test("a frozen picture or a replay in the broadcast is not time on the field, nor part of a gap", () => {
  const n = 40, one = (status, cuts) => sum(teleopHeat(field, [{ meta: { ...meta("red", Array(n).fill(1), Array(n).fill(1), status), broadcast_stalls: { cuts } }, slot: "R1" }]));
  near(one("d".repeat(n), []), 4); near(one("d".repeat(n), [[31, 91]]), 2);                      // two of the four seconds are cut, from inside a position on
  const gap = `d${"c".repeat(n - 2)}d`;                                                          // 3.8 s out of sight, of which 2 s are cut
  near(one(gap, []), 0.2); near(one(gap, [[30, 90]]), 2);
});
