// The Events page's index (dashboard/js/events.js).
import test from "node:test";
import assert from "node:assert/strict";
import { eventLine, groupLines, seasonWeek } from "../../dashboard/js/events.js";

test("weeks as The Blue Alliance counts them in 2026", () => {
  for (const [day, week] of [["2026-03-06", 1], ["2026-03-12", 2], ["2026-03-20", 3], ["2026-03-26", 4], ["2026-04-08", 6], ["2026-04-19", 7]]) assert.equal(seasonWeek("2026onx", day), week, day);
  assert.equal(seasonWeek("2025onx", "2025-03-06"), null);
  assert.equal(seasonWeek("2026isde1", "2026-06-24"), null);
});

const line = (k, name, d, type = "District") => eventLine(k, { name, short_name: name.replace(/^[A-Z]+ District | Event$/g, ""), start_date: d, type });
const lines = [line("2026arc", "Archimedes Division", "2026-04-29"), line("2026cmptx", "Einstein Field", "2026-05-02"), line("2026oncmp", "FIRST Ontario Provincial Championship", "2026-04-19"),
  line("2026cahal", "CA District Half Moon Bay Event", "2026-03-06"), line("2026onnob", "ONT District North Bay Event", "2026-03-20"), line("2026xxabc", "XX District Somewhere Event", "2026-03-20"),
  line("2026ausc", "Southern Cross Regional", "2026-03-12", "Regional")];

test("by district: Ontario first with its provincials, regionals, then Houston", () => {
  assert.deepEqual(groupLines(lines, "district").map(([h, l]) => [h, l.map((x) => x.name)]), [["Ontario", ["North Bay", "Provincial final"]], ["California", ["Half Moon Bay"]],
    ["XX District", ["Somewhere"]], ["Regionals", ["Southern Cross Regional"]], ["Championship in Houston", ["Einstein Field", "Archimedes Division"]]]);
});

test("by week: in order, Houston last", () => {
  assert.deepEqual(groupLines(lines, "week").map(([h, l]) => [h, l.length]), [["Week 1", 1], ["Week 2", 1], ["Week 3", 2], ["Week 7", 1], ["Championship in Houston", 2]]);
});

test("a district's championship is in its district", () => {
  const at = (k, n) => { const l = line(k, n, "2026-04-15", "District Championship"); return `${l.district}: ${l.name}`; };
  assert.equal(at("2026txcmp1", "FIRST In Texas District Championship - Mercury Division"), "Texas: District championship, Mercury");
  assert.equal(at("2026cancmp", "FIRST California Northern State Championship"), "California: District championship, Northern");
  assert.equal(at("2026cascmp", "FIRST California Southern State Championship presented by Qualcomm"), "California: District championship, Southern");
  assert.equal(at("2026necmp", "New England FIRST District Championship"), "New England: District championship");
});
