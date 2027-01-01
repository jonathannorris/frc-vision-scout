// Off-season events (js/offseason.js): labelled and listed on their own, in no number of the season; and nothing changes without one.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { bumperNotes, FIELDS, isOffseason, isUnofficialTeam, matchNotes, unofficialSay } from "../../dashboard/js/offseason.js";
import { eventLine, groupLines, searchEvent } from "../../dashboard/js/eventnames.js";
import { inSeason, matchCount, SLOTS, teamCount, teamEventKeys, unofficialEvents } from "../../dashboard/js/data.js";
import { nickname, TBA, tbaTeamLink, teamLink, teamPageHref } from "../../dashboard/js/tba.js";
import { searchResults } from "../../dashboard/js/search.js";
import { askedEvent, firstEvent, offsOf, seasonOf, teamEvents } from "../../dashboard/js/teampage.js";
import { leftOut } from "../../dashboard/js/comparepage.js";
import { officialTeams, robotRows, teamRows } from "../../dashboard/js/datapage.js";
import { bumpersHtml } from "../../dashboard/js/stats.js";

const event = (name, start, more = {}) => ({ name, short_name: name, start_date: start, end_date: start, n: 1, ...more });
const OFF = event("Made-up Invitational ", "2026-10-10", { [FIELDS.offseason]: true, [FIELDS.unofficial]: [9980, 150] });
const teams = { R1: "610", R2: "9980", R3: "12000", B1: "1", B2: "2", B3: "3" };
const matches = [{ id: "2026aa_qm1", event_key: "2026aa", teams: { ...teams, R2: "4", R3: "5" } }, { id: "2026zz_qm1", event_key: "2026zz", teams }];
const byTeam = {};
for (const m of matches) for (const s of SLOTS) (byTeam[m.teams[s]] ||= []).push({ match: m.id, slot: s });
const index = { matches, teams: byTeam, events: { "2026aa": event("Aa Regional", "2026-03-05"), "2026zz": OFF } };
const partial = { partial: true, events: index.events, teams: {}, played: { 610: { n: 1, events: ["2026aa", "2026zz"] }, 12000: { n: 0, events: ["2026zz"] }, 9980: { n: 0, events: ["2026zz"] } } };
const withIndex = (run) => { const was = [TBA.index, TBA.events]; TBA.index = index; TBA.events = { "2026aa": { event: {}, teams: { 610: { nickname: "Coyotes" } }, matches: [] }, "2026zz": { event: {}, teams: { 9980: { nickname: "Off-Season Demo Team 9980" } }, matches: [] } }; try { return run(); } finally { [TBA.index, TBA.events] = was; } };

test("what is an off-season event: our flag first, else The Blue Alliance's type", () => {
  for (const e of [{ offseason: true }, { event_type: 99 }, { event_type: 100 }, { type: "Offseason" }, { type: "Preseason" }]) assert.equal(isOffseason(e), true, JSON.stringify(e));
  for (const e of [null, undefined, {}, { type: "Regional" }, { event_type: 0 }, { offseason: false, event_type: 99 }]) assert.equal(isOffseason(e), false, JSON.stringify(e));
});
test("no official team: only at an off-season event; listed, a demo number, or a second robot", () => {
  for (const t of [9980, "9980", "150", "9970", "9999", "610B"]) assert.equal(isUnofficialTeam(t, OFF), true, t);
  for (const t of ["610", "9969", "10000", "", null]) assert.equal(isUnofficialTeam(t, OFF), false, t);
  for (const t of ["9980", "610B"]) assert.equal(isUnofficialTeam(t, index.events["2026aa"]), false, t);
  assert.deepEqual([unofficialSay([]), unofficialSay([9981]), unofficialSay(["9982", "9980", "9981"])], ["", "9981 is not an official team.", "9980, 9981 and 9982 are not official teams."]);
});
test("bumpers: a sentence only where they differ from the match list, which keeps the alliance", () => {
  const r = { alliance: "red", team: "610" };
  assert.deepEqual(bumperNotes({ ...r, [FIELDS.colour]: "blue" }), ["Wore blue bumpers in this match, played for red."]);
  assert.deepEqual(bumperNotes({ ...r, [FIELDS.number]: 9999 }), ["Its bumpers showed 9999; the match list says 610."]);
  for (const x of [r, { ...r, [FIELDS.colour]: "red", [FIELDS.number]: "610" }, { ...r, [FIELDS.colour]: "green", [FIELDS.number]: "<b>" }, null]) assert.deepEqual(bumperNotes(x), []);
  const meta = { event_key: "2026zz", robots: Object.fromEntries(SLOTS.map((s) => [s, { team: teams[s], alliance: s[0] === "R" ? "red" : "blue" }])) };
  meta.robots.B1[FIELDS.colour] = "red";
  assert.deepEqual(matchNotes(meta, SLOTS), [["1", "Wore red bumpers in this match, played for blue."]]);
  withIndex(() => { const html = bumpersHtml(meta); assert.match(html, /9980.*Not an official team\..*Wore red bumpers/s); assert.equal(bumpersHtml({ ...meta, event_key: "2026aa", robots: {} }), ""); });
});
test("the list of events: a group of its own after the weeks, in both groupings, by the full name", () => {
  const lines = Object.entries(index.events).map(([k, e]) => eventLine(k, e)); lines.push(eventLine("2026cmptx", event("Einstein Field", "2026-05-02")));
  for (const by of ["week", "district"]) assert.deepEqual(groupLines(lines, by).at(-1)[0], "Off-season", by);
  const l = eventLine("2026zz", OFF); assert.deepEqual([l.name, l.week, l.district], ["Made-up Invitational", null, "Off-season"]);
  assert.equal(searchEvent("2026zz", OFF).full, "Off-season");
});
test("counts are of official matches, with the whole index and with the first lists", () => {
  for (const i of [index, partial]) {
    assert.equal(matchCount(i), 1); assert.deepEqual([teamCount(i, "610"), teamCount(i, "12000"), teamEventKeys(i, "610").length], [1, 0, 2]);
    assert.deepEqual([inSeason(i, "610"), inSeason(i, "12000"), unofficialEvents(i, "9980"), unofficialEvents(i, "12000"), unofficialEvents(i, "610")], [true, false, ["2026zz"], [], []]);
  }
});
test("a number that is no official team has no link, to us or to The Blue Alliance", () => withIndex(() => {
  assert.equal(nickname("9980", "2026zz"), "Not an official team"); assert.equal(teamPageHref("9980", "2026zz"), null);
  for (const html of [teamLink("9980", "2026zz"), tbaTeamLink("9980", "2026zz")]) assert.doesNotMatch(html, /href/);
  assert.match(teamLink("610", "2026zz"), /href="\/team\/610"/);
  assert.deepEqual(searchResults("9980", [{ num: "9980", name: "", odd: "2026zz" }], []).map((r) => [r.href, r.sub]), [["/event/2026zz", "Not an official team"]]);
  assert.equal(leftOut({ unknown: ["9980"], twice: [], more: [] }, () => true), "9980 is not an official team.");
}));
test("a team's events: the season is the official ones, the off-season ones come after", () => withIndex(() => {
  const app = { index, matchById: new Map(matches.map((m) => [m.id, m])) }, evs = teamEvents(app, "610", { matches: {}, get: () => ({ fuel: 1 }) });
  assert.deepEqual(evs.map((e) => [e.ek, !!e.off]), [["2026aa", false], ["2026zz", true]]);
  assert.deepEqual([seasonOf(evs).length, offsOf(evs).length, firstEvent(evs), firstEvent(offsOf(evs))], [1, 1, "2026aa", "2026zz"]);
  assert.deepEqual([askedEvent("?event=2026zz", evs), askedEvent("?event=all", evs)], ["2026zz", null]); // one official event: nothing to add up
  assert.deepEqual(teamEvents(app, "9980", null), []);
}));
test("the downloads: all events are the official ones, an off-season event is a file of its own", () => withIndex(() => {
  const figs = { matches: { "2026aa_qm1": {}, "2026zz_qm1": {} }, get: () => ({ fuel: 1 }) }, s = { n: 1 }, season = { teams: { 610: { season: s, events: { "2026aa": s, "2026zz": s } }, 9980: { season: null, events: { "2026zz": s } } } };
  assert.deepEqual([...new Set(robotRows(index, figs, "").map((r) => r.ek))], ["2026aa"]); assert.equal(robotRows(index, figs, "2026zz").length, 6);
  assert.deepEqual(teamRows(season, "", () => "x").map((r) => r.team), ["610"]);
  assert.equal(teamRows(season, "2026zz", () => "x").find((r) => r.team === "9980").name, "Not an official team"); assert.equal(officialTeams(season), 1);
}));
test("the scripts use the same field names and types", () => {
  const py = readFileSync(new URL("../../dashboard/offseason.py", import.meta.url), "utf8");
  assert.ok(py.includes(`OFFSEASON, UNOFFICIAL = "${FIELDS.offseason}", "${FIELDS.unofficial}"`)); assert.match(py, /CODES, TYPES = \(99, 100\), \("Offseason", "Preseason"\)/);
});
