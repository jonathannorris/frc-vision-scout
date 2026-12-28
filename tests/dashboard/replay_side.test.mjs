// Which way round the video shows the field, for the 3D replay's Broadcast view (js/replay3d/sitedata.js redOnRight): the
// tracks decide (x along the field against u in the picture), then the score bar's order, else red on the left.
// Run: node --test tests/dashboard      (Node 22 or later; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import { redOnRight } from "../../dashboard/js/replay3d/sitedata.js";

// robots that drive up and down the field, seen with red on the right (dir 1) or on the left (dir -1)
const match = (dir, n = 3000, hole = () => false) => ({ tracks: Object.fromEntries(["R1", "R2", "B1", "B2"].map((s, k) => {
  const x = Array.from({ length: n }, (_, i) => (hole(i) ? null : 8.27 + 7 * Math.sin(i / 90 + k)));
  return [s, { x, u: x.map((v, i) => (v === null ? null : 960 + dir * 100 * (v - 8.27) + 20 * Math.sin(i))) }];
})) });
const bar = (swap) => ({ broadcast: { bar_swap: swap } });

test("the tracks tell the side, whatever the score bar says", () => {
  assert.equal(redOnRight(match(1), bar(true)), true);
  assert.equal(redOnRight(match(1), bar(false)), true);
  assert.equal(redOnRight(match(1), {}), true);
  assert.equal(redOnRight(match(-1), bar(false)), false);
  assert.equal(redOnRight(match(-1), bar(true)), false);
  assert.equal(redOnRight(match(1, 3000, (i) => i % 7 < 3), {}), true);
});
test("too few points or no clear answer: the score bar's order, else red on the left", () => {
  const still = { tracks: { R1: { x: Array(3000).fill(4), u: Array(3000).fill(700) } } };
  const noise = { tracks: { R1: { x: Array.from({ length: 3000 }, (_, i) => 8 + 7 * Math.sin(i)), u: Array.from({ length: 3000 }, (_, i) => 900 + 500 * Math.sin(i * 1.7)) } } };
  for (const f of [match(1, 100), match(-1, 100), still, noise, { tracks: { R1: { x: [1, 2, 3] } } }, { tracks: {} }, {}, null]) {
    assert.equal(redOnRight(f, bar(true)), true);
    assert.equal(redOnRight(f, bar(false)), false);
    assert.equal(redOnRight(f, {}), false);
    assert.equal(redOnRight(f, null), false);
  }
});
