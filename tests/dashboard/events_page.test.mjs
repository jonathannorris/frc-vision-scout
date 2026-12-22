// The Events page's figures (dashboard/js/events.js).
import test from "node:test";
import assert from "node:assert/strict";
import { eventLine, groupLines, seasonWeek } from "../../dashboard/js/events.js";

const m = (key, level, number, red, blue, set = 1) => ({ key, label: key, comp_level: level, set, number, played: true, winner: red > blue ? "red" : blue > red ? "blue" : "", red: { teams: [1, 2, 3], score: red }, blue: { teams: [4, 5, 6], score: blue } });

test("weeks as The Blue Alliance counts them in 2026", () => {
  for (const [day, week] of [["2026-03-06", 1], ["2026-03-12", 2], ["2026-03-20", 3], ["2026-03-26", 4], ["2026-04-08", 6], ["2026-04-19", 7]]) assert.equal(seasonWeek("2026onx", day), week, day);
  assert.equal(seasonWeek("2025onx", "2025-03-06"), null);
});

test("a line: order, typical and highest winning score, winners, tracked matches", () => {
  const l = eventLine("2026onnob", { short_name: "North Bay", start_date: "2026-03-20", end_date: "2026-03-22" },
    [m("f2", "f", 2, 90, 400), m("q2", "qm", 2, 10, 300), m("q1", "qm", 1, 100, 50), m("f1", "f", 1, 80, 200), { ...m("q3", "qm", 3, 1, 2), played: false }], new Set(["q1", "f1"]));
  assert.deepEqual(l.matches.map((x) => x.id), ["q1", "q2", "f1", "f2"]);
  assert.deepEqual(l.matches.map((x) => x.tracked), [true, false, true, false]);
  assert.equal(l.typical, 300); assert.equal(l.best.id, "f2"); assert.deepEqual(l.won, [4, 5, 6]);
  assert.equal(l.week, 3); assert.equal(l.dates, "Mar 20 to 22"); assert.equal(l.district, "Ontario");
});

test("groups: Houston last, provincials not in it", () => {
  const line = (k, d) => eventLine(k, { short_name: k, start_date: d, end_date: d }, [], new Set());
  const lines = [line("2026arc", "2026-04-29"), line("2026cmptx", "2026-05-02"), line("2026oncmp", "2026-04-19"), line("2026cahal", "2026-03-06"), line("2026onnob", "2026-03-20"), line("2026txwac", "2026-03-20")];
  assert.deepEqual(groupLines(lines, "district").map(([h, l]) => [h, l.map((x) => x.key)]),
    [["Ontario", ["2026onnob", "2026oncmp"]], ["California", ["2026cahal"]], ["Other events", ["2026txwac"]], ["Championship in Houston", ["2026cmptx", "2026arc"]]]);
  assert.deepEqual(groupLines(lines, "week").map(([h, l]) => [h, l.length]), [["Week 1", 1], ["Week 3", 2], ["Week 7", 1], ["Championship in Houston", 2]]);
});
