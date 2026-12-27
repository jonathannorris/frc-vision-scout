// The fuel of the picked robot (js/app.js renderDetail) and at the end of each lane (js/playback.js): fuelSoFar.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fuelSoFar } from "../../dashboard/js/playback.js";

const est = [-1, -1, 0, 3, 7, 9, -1, -1], arr = Int16Array.from(est);   // the match is frames 2 to 5, the video goes on
const match = (fuel) => ({ n: 8, meta: { events: { match_start: 2, match_end: 6 }, match_window: { applied: true, last_frame: 5 } }, fuel: { R1: { est: fuel, low: fuel, high: fuel } } });
test("0 before the match, its last number after it, nothing where the fuel is not known", () => {
  const m = match(arr), x = match(new Int16Array(8).fill(-1));
  assert.deepEqual([0, 3, 5, 7].map((f) => fuelSoFar(m, "R1", f).est), [0, 3, 9, 9]);
  assert.deepEqual([0, 3, 7].map((f) => (fuelSoFar(x, "R1", f) || { est: null }).est), [0, null, null]);
});
test("the picked robot's panel uses it, and a dash for not known", () => {
  const app = readFileSync(new URL("../../dashboard/js/app.js", import.meta.url), "utf8");
  assert.match(app, /fu = fuelSoFar\(m, s, f\)/); assert.match(app, /!fu \? "–"/); assert.doesNotMatch(app, /fuelAt\(/);
});
