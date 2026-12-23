// The official fuel count beside ours (dashboard/js/fuelcount.js).
import test from "node:test";
import assert from "node:assert/strict";
import { matchCounts, countsHtml, diffWords, countCell, hasCounts, countKey } from "../../dashboard/js/fuelcount.js";

const meta = (r, b) => ({ tba: { red: { hub: { totalCount: 219 } }, blue: { hub: { totalCount: 249 } } }, final: { red_fuel: r, blue_fuel: b } });
const rows = [{ t: { id: "a" } }, { t: { id: "b" } }, { t: null }], figs = { matches: { a: { off: [219, 249], bar: [218, 244] }, b: { off: [30, 40], bar: [30, null] } } };

test("a match: both counts per alliance, and nothing without an official one", () => {
  assert.deepEqual(matchCounts(meta(218, 244)).map((x) => [x.a, x.off, x.ours]), [["red", 219, 218], ["blue", 249, 244]]);
  assert.match(countsHtml(meta(218, null)), /1 fewer[\s\S]*–[\s\S]*not read/);
  assert.deepEqual([countsHtml({ final: { red_fuel: 1, blue_fuel: 2 } }), countsHtml({ tba: null })], ["", ""]);
});
test("the difference in words", () => assert.deepEqual([diffWords(10, 10), diffWords(10, 8), diffWords(10, 11), diffWords(10, null)], ["the same", "2 fewer", "1 more", ""]));
test("the lists: only with the official count in the data", () => {
  assert.deepEqual([hasCounts(rows, figs), hasCounts(rows, { matches: { a: { bar: [1, 2] } } }), hasCounts(rows, null), hasCounts([], figs)], [true, false, false, false]);
  assert.match(countCell(figs.matches.a, 1), /<b>249<\/b><small[^>]*>244</);
  assert.match(countCell(figs.matches.b, 1), /<b>40<\/b><small[^>]*>–</);
  assert.match(countCell(null, 0), /–/);
  assert.match(countKey(rows, figs), /Ours is 2 lower on average, mostly because it stops at the buzzer/);
});
