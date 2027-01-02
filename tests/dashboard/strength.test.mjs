// How strong an event's robots were (js/strength.js): the list on the Events page and the chart on an event's Rankings tab.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fieldHtml, measuresOf, nth, rankEvents, robotsAt, strengthList, strengthOf, strengths } from "../../dashboard/js/strength.js";
import { eventLine } from "../../dashboard/js/eventnames.js";
import { TBA, unpackScores } from "../../dashboard/js/tba.js";

const values = (top, n = 30) => Array.from({ length: n }, (_, i) => top - i * 2);
const info = { "2026aa": { name: "Aa Regional", start_date: "2026-03-05", type: "Regional" }, "2026bb": { name: "B<b> Regional", start_date: "2026-03-12", type: "Regional" },
  "2026cc": { name: "ONT District Cc Event", short_name: "Cc", start_date: "2026-03-12", type: "District" }, "2026dd": { name: "Few", start_date: "2026-04-12" }, "2026zz": { name: "Invitational", start_date: "2026-10-10", offseason: true } };
// fuel only at aa and bb, EPA at aa, bb and cc; dd has six robots
const at = { "2026aa": [values(100), values(90)], "2026bb": [values(200), values(80)], "2026cc": [[], values(300)], "2026dd": [values(400, 6), values(400, 6)], "2026zz": [values(500), []] };
const season = { events: Object.fromEntries(Object.keys(at).map((k) => [k, {}])), teams: {} };
for (const [ek, [fuel, epa]] of Object.entries(at)) for (let i = 0; i < 30; i++) if (fuel.length > i || epa.length > i) (season.teams[i + 1] ??= { events: {} }).events[ek] = { n: 5, fuel: fuel[i] ?? null, sb: epa.length > i ? { fuel: epa[i] } : null };
const inIndex = (run) => { const was = TBA.index; TBA.index = { events: info, teams: {}, matches: [] }; try { return run(); } finally { TBA.index = was; } };
const lines = new Map(["2026aa", "2026bb", "2026cc", "2026dd"].map((k) => [k, { ...eventLine(k, info[k]), n: k === "2026bb" ? 10 : 80, official: 80 }]));
const pick = { measure: "fuel", rank: "8th", district: "", all: false };

test("best, 8th, 24th and average; nothing with fewer than 24 robots; a rating below 0 counts as 0", () => {
  assert.deepEqual(strengthOf(values(100, 24)), [100, 86, 54, 77]);
  assert.equal(strengthOf(values(100, 23)), null);
  assert.equal(strengthOf([...values(100, 23), null, undefined]), null);
  assert.equal(strengthOf([...values(100, 23), -50])[2], 0);
  assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111].map(nth), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "101st", "111th"]);
});

test("the published list has the same numbers as the page works out", () => {
  const list = [...values(100.37, 27), null, -4], py = `import json,sys; sys.path.insert(0, "dashboard"); from site_lists import field_strength; print(json.dumps([field_strength(json.loads(sys.argv[1])), field_strength([1] * 23)]))`;
  const [made, few] = JSON.parse(execFileSync("python3", ["-c", py, JSON.stringify(list)], { cwd: new URL("../..", import.meta.url), encoding: "utf8" }));
  strengthOf(list).forEach((v, i) => assert.ok(Math.abs(v - made[i]) <= 0.00051, `${v} ${made[i]}`)); assert.equal(few, null);
});

test("the order of the events, without off-season ones and those with few robots", () => inIndex(() => {
  const S = strengths(season, unpackScores({ "2026aa": { type: "Regional", matches: [], opr: [95, 70, 20, 60] } }));
  assert.ok(!S.has("2026zz")); assert.deepEqual(measuresOf(S).map((m) => m.id), ["fuel", "epa", "opr"]);
  assert.deepEqual(rankEvents(S, "fuel", "8th"), [{ ek: "2026bb", pos: 1 }, { ek: "2026aa", pos: 2 }, { ek: "2026cc", pos: null }]);
  assert.deepEqual(rankEvents(S, "epa", "best").map((e) => e.ek), ["2026cc", "2026aa", "2026bb"]);
  const same = new Map([["a", { fuel: [9, 5, 1, 4], epa: null, opr: null }], ["b", { fuel: [8, 5.2, 1, 4], epa: null, opr: null }], ["c", { fuel: [7, 3, 1, 4], epa: null, opr: null }]]);
  assert.deepEqual(rankEvents(same, "fuel", "8th"), [{ ek: "b", pos: 1 }, { ek: "a", pos: 1 }, { ek: "c", pos: 3 }]);
}));

test("the list: dashes, how much of an event we saw, a district, and no OPR before it is published", () => inIndex(() => {
  const S = strengths(season), html = strengthList(S, lines, pick);
  assert.ok(!/OPR<\/button>|by our count from the video, EPA and OPR/.test(html)); assert.match(html, /by our count from the video and <span class="sr-last">EPA\./);
  assert.match(html, /B&lt;b&gt;/); assert.doesNotMatch(html, /undefined|NaN|null/);
  assert.match(html, /10 of 80 matches/); assert.doesNotMatch(strengthList(S, lines, { ...pick, measure: "epa" }), /10 of 80 matches/);
  assert.match(html, /1 event without enough robots in our count is at the end\. 1 event with numbers for fewer than 24 robots is not listed\. EPA here is for fuel alone/);
  assert.match(html, /EPA\.<button[^>]*class="help"[^>]*>\?<\/button><span class="help-box" popover[^>]*>The grey bar runs/);
  assert.doesNotMatch(html, /Off-season/); assert.match(strengthList(S, lines, { ...pick, offs: true }), /not listed\. Off-season events are left out\. EPA here/);
  const ont = strengthList(S, lines, { ...pick, district: "Ontario" }); assert.equal(ont.match(/<li>/g).length, 1); assert.match(ont, /<option selected>Ontario/);
  assert.doesNotMatch(strengthList(S, lines, { ...pick, measure: "epa", district: "Ontario" }), /at the end|not listed/); // the note is about the district
  assert.equal(strengthList(S, lines, { ...pick, district: "Gone" }).match(/<li>/g).length, 3);
}));

test("an event's robots: its place, the measures it has, a chosen team", () => inIndex(() => {
  const S = strengths(season), robots = robotsAt(season, "2026aa", { coprs: { 1: { fuel_total: 50 } } });
  const html = fieldHtml(robots, S, "2026aa", { measure: "fuel", team: "3" });
  assert.match(html, /<b>2nd strongest<\/b> of 2 events, by our fuel count of its 8th best robot/); assert.match(html, /\/team\/3\/matches\?event=2026aa"><b>Team 3<\/b><\/a>, 3rd here/);
  assert.equal(html.match(/<i /g).length, 30); assert.match(html, /data-measure="opr"[^>]*disabled/);
  assert.match(fieldHtml(robotsAt(season, "2026cc", null), S, "2026cc", { measure: "fuel" }), /1st strongest<\/b> of 3 events, by the fuel EPA/);
  assert.equal(fieldHtml(robotsAt(season, "2026dd", null), S, "2026dd", { measure: "fuel" }), "");
  const few = fieldHtml(robotsAt({ teams: Object.fromEntries(Object.entries(season.teams).slice(0, 24)) }, "2026aa", null), S, "2026aa", { measure: "fuel" }); assert.match(few, /right:0;bottom:[\d.]+%"><b>54<\/b> 24th/); // its label stays inside
  const off = fieldHtml(robotsAt(season, "2026zz", null), null, "2026zz", { measure: "fuel" }); assert.doesNotMatch(off, /strongest<\/b>/); assert.match(off, /Fuel per match of each robot, by our fuel count\./);
}));

test("a scores list from before OPR was in it: no column in the list, no place by OPR on the event's page, no broken value", () => inIndex(() => {
  const S = strengths(season, unpackScores({ "2026aa": { type: "Regional", matches: [] }, "2026bb": { type: "Regional", matches: [] } }));
  assert.deepEqual(measuresOf(strengths({ events: { "2026aa": {} }, teams: {} })), []); // a season that has just begun: no button
  assert.ok([...S.values()].every((s) => s.opr === null)); assert.deepEqual(measuresOf(S).map((m) => m.id), ["fuel", "epa"]);
  const html = strengthList(S, lines, { ...pick, measure: "opr" }); assert.doesNotMatch(html, /data-measure="opr"|undefined|NaN|null/); assert.match(html, /class="fuel on"/); // a choice that is gone
  const robots = robotsAt(season, "2026aa", { coprs: Object.fromEntries(values(90).map((v, i) => [i + 1, { fuel_total: v }])) });
  const event = fieldHtml(robots, S, "2026aa", { measure: "opr" }); assert.match(event, /Fuel per match of each robot, by the fuel OPR\./); assert.doesNotMatch(event, /strongest<\/b> of|undefined|NaN|null/);
}));
