// The Events page's index (dashboard/js/events.js).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { bars, offsLink, openedFrom, openGroups } from "../../dashboard/js/events.js";
import { eventLine, groupLines, seasonWeek } from "../../dashboard/js/eventnames.js";
import { officialTeams } from "../../dashboard/js/datapage.js";
import { TBA } from "../../dashboard/js/tba.js";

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
  assert.deepEqual(groupLines(lines, "district").map(([h, l]) => [h, l.map((x) => x.name)]), [["Ontario", ["North Bay", "Ontario Provincial Championship"]], ["California", ["Half Moon Bay"]],
    ["XX District", ["Somewhere"]], ["Regionals", ["Southern Cross Regional"]], ["Championship in Houston", ["Einstein Field", "Archimedes Division"]]]);
});

test("by week: in order, Houston last", () => {
  assert.deepEqual(groupLines(lines, "week").map(([h, l]) => [h, l.length]), [["Week 1", 1], ["Week 2", 1], ["Week 3", 2], ["Week 7", 1], ["Championship in Houston", 2]]);
});

test("a district's championship is in its district", () => {
  const at = (k, n) => { const l = line(k, n, "2026-04-15", "District Championship"); return `${l.district}: ${l.name}`; };
  assert.equal(at("2026txcmp1", "FIRST In Texas District Championship - Mercury Division"), "Texas: Texas champs, Mercury");
  assert.equal(at("2026cancmp", "FIRST California Northern State Championship"), "California: California champs, Northern");
  assert.equal(at("2026cascmp", "FIRST California Southern State Championship presented by Qualcomm"), "California: California champs, Southern");
  assert.equal(at("2026necmp", "New England FIRST District Championship"), "New England: New England champs");
});

test("bars: played matches in order, tracked or not, playoffs marked", () => {
  const m = (key, comp_level, number, red, blue, played = true) => ({ key, comp_level, set: 1, number, played, winner: red > blue ? "red" : "blue", red: { score: red }, blue: { score: blue } });
  assert.deepEqual(bars([m("f1", "f", 1, 80, 200), m("q2", "qm", 2, 10, 300), m("q1", "qm", 1, 100, 50), m("q3", "qm", 3, -1, -1, false)], new Set(["q1", "f1"])),
    [{ top: 100, cls: "red" }, { top: 300, cls: "none" }, { top: 200, cls: "blue po" }]);
});

test("the open groups on a phone: the first one at the start, then what the visitor left open", () => {
  assert.deepEqual([...openGroups(["Ontario", "Texas"], undefined)], ["Ontario"]);
  assert.deepEqual([...openGroups(["Ontario", "Texas"], ["Texas", "Gone"])], ["Texas"]); assert.deepEqual([...openGroups(["Ontario"], [])], []);
  assert.deepEqual([...openGroups(["Ontario", "Texas"], ["California"])], ["Ontario"]); // a season from before that district
  assert.deepEqual(openedFrom('{"district":["Texas",3],"week":"x","other":[]}'), { district: ["Texas"] });
  for (const bad of [null, "", "{", "null", "4", "[]"]) assert.deepEqual(openedFrom(bad), {});
});

test("the off-season events at the bottom have a link in the lead, and only when there are any", () => {
  assert.equal(offsLink(0), ""); assert.match(offsLink(1), /^ Also <button type="button" id="evsOff">1 off-season event<\/button>\.$/); assert.match(offsLink(3), /3 off-season events/);
});

test("the teams of the season: one with withheld numbers counts, as on the homepage, one that was only at an off-season event does not", () => {
  const was = TBA.index; TBA.index = { matches: [], teams: {}, events: { "2026aa": { name: "Aa" }, "2026zz": { name: "Zz", offseason: true } } };
  try { assert.equal(officialTeams({ teams: { 1: { events: { "2026aa": { n: 3 } } }, 9419: { events: { "2026aa": { n: 0, doubt: 4 } } }, 9996: { events: { "2026zz": { n: 7 } } } } }), 2); } finally { TBA.index = was; }
  // both pages use this count, not the export's count of teams with numbers
  assert.match(readFileSync(new URL("../../dashboard/js/events.js", import.meta.url), "utf8"), /officialTeams\(season\)/);
});
