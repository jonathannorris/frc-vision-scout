// The comparisons under the Events page (dashboard/js/seasonnumbers.js).
import test from "node:test";
import assert from "node:assert/strict";
import { ballUnit, daysHours, heap, journey, seasonFigures } from "../../dashboard/js/seasonnumbers.js";

test("the distance is set against the next place further away", () => {
  const a = journey(1219);
  assert.equal(a.name, "Houston"); assert.ok(Math.abs(a.miles - 1301) < 3); assert.ok(a.share > 0.93 && a.share < 0.95);
  const b = journey(2500);
  assert.equal(b.name, "London"); assert.deepEqual(b.passed.map((c) => c.name), ["Houston", "Vancouver"]);
  assert.equal(journey(12000).name, null);
});

test("the pile keeps a drawable number of balls as the season fills", () => {
  for (const fuel of [90000, 1332049, 5e6, 14e6]) { const n = fuel / ballUnit(fuel); assert.ok(n >= 600 && n <= 1800, `${fuel}: ${n}`); }
  for (const [n, w, h] of [[1332, 880, 244], [1332, 339, 184], [700, 339, 184], [1800, 300, 184]]) { const p = heap(n, w, h); assert.equal(p.rows.reduce((a, b) => a + b, 0), n); assert.ok(p.d > 2.5 && p.rows[0] * p.d <= w); }
});

test("time in days and hours", () => {
  assert.equal(daysHours(2037 * 166), "3 days 22 hours"); assert.equal(daysHours(86400), "1 day"); assert.equal(daysHours(3600), "1 hour");
});

test("attempts: per robot where they were counted, else those seen, and nothing where there are none", () => {
  const says = (s) => (/<li>([^<]*scoring attempts[^<]*)<\/li>/.exec(seasonFigures({ matches: 2, ...s })) || [])[1] || null;
  assert.match(says({ totals: { hub_launches: 900 }, attempts: { robots: 10, n: 900, few: 0 } }), /^About 90 scoring attempts per robot per match/);
  assert.match(says({ totals: { hub_launches: 900 } }), /^900 scoring attempts were seen/);
  assert.equal(says({ totals: { hub_launches: 0 } }), null); assert.equal(says({ totals: {} }), null);
});
