// Off-season events (js/offseason.js): labelled and listed on their own, in no number of the season; and nothing changes without one.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { bumperNotes, FIELDS, isOffseason, isUnofficialTeam, matchNotes, unofficialSay } from "../../dashboard/js/offseason.js";
import { eventLine, groupLines, searchEvent } from "../../dashboard/js/eventnames.js";
import { inSeason, matchCount, SLOTS, teamCount, teamEventKeys, unofficialEvents } from "../../dashboard/js/data.js";
import { nickname, TBA, tbaTeamLink, teamLink, teamPageHref } from "../../dashboard/js/tba.js";
import { searchResults } from "../../dashboard/js/search.js";
import { askedEvent, averageAt, firstEvent, groupsOf, offsOf, seasonOf, standing, teamEvents } from "../../dashboard/js/teampage.js";
import { measuresOf, places, ranking } from "../../dashboard/js/teamlist.js";
import { official } from "../../dashboard/js/home.js";
import { leftOut } from "../../dashboard/js/comparepage.js";
import { officialTeams, robotRows, teamRows } from "../../dashboard/js/datapage.js";
import { bumpersHtml } from "../../dashboard/js/stats.js";
import { foundHtml } from "../../dashboard/js/queuepage.js";
import { inEvent } from "../../dashboard/js/pages.js";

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
test("a robot without a name: its slot, what its bumpers showed, and that we do not know it", () => {
  const r = { alliance: "red", team: null, [FIELDS.unnamed]: "no number read, and the weak reads do not agree" }, say = "We could not tell which team this robot is.";
  assert.deepEqual(bumperNotes(r), [say]);
  assert.deepEqual(bumperNotes({ ...r, [FIELDS.number]: 9999 }), ["Its bumpers showed 9999, which is not in the match list.", say]);
  assert.deepEqual(bumperNotes({ ...r, team: 610 }), []);
  assert.deepEqual(matchNotes({ robots: { R2: r, B1: { team: 9990, [FIELDS.odd]: true } } }, SLOTS), [["R2", say], ["9990", "Not an official team."]]);
});
// 610 played an Ontario event and an off-season one there; 9980 and 9990 only the latter: no season of their own
const num = (fuel, n = 5) => ({ n, fuel, z_own: 0.5, z_mid: 0.3, dist_m: 100, dist_n: n });
const season = { min_matches: 3, season: {}, events: { "2026onaa": { district: "ont" }, "2026onbb": { district: "ont" }, "2026onham1": { district: "ont" } }, teams: {
  610: { season: num(20, 10), events: { "2026onaa": num(10), "2026onbb": num(30), "2026onham1": num(500) } },
  1114: { season: num(25), events: { "2026onaa": num(25) } },
  9980: { season: null, events: { "2026onham1": num(900) } }, 9990: { season: null, events: {} } } };
const atHamilton = (run) => { const was = [TBA.index, TBA.events], ev = (rank, more = {}) => ({ event: { district: { key: "2026ont", abbreviation: "ont", display_name: "Ontario" } }, teams: {}, matches: [], rankings: { count: 30, teams: { 610: { rank, wins: 5, losses: 1, ties: 0 } } }, ...more });
  TBA.index = { events: { "2026onaa": event("A", "2026-03-05"), "2026onbb": event("B", "2026-03-12"), "2026onham1": event("STEMley Cup Championship", "2026-10-30", { [FIELDS.offseason]: true }) } };
  TBA.events = { "2026onaa": ev(7), "2026onbb": ev(4), "2026onham1": ev(1) };
  try { run(); } finally { [TBA.index, TBA.events] = was; } };
test("a team without an official match breaks no ranking and is in none", () => atHamilton(() => {
  for (const eks of [null, ["2026onaa"], ["2026onaa", "2026onbb"]]) {
    assert.deepEqual(ranking(season, "fuel", eks).map((r) => r.team).sort(), ["1114", "610"]);
    for (const t of ["9980", "9990"]) { assert.equal(averageAt(season.teams[t], eks), null); assert.deepEqual(standing(season, t, eks), []); }
    assert.equal(standing(season, 610, eks).find((m) => m.k === "fuel").of, 2);
  }
  assert.ok(measuresOf(season).length); assert.ok(groupsOf(season, 9980).every((g) => !(g.eks || []).includes("2026onham1")));
}));
test("wins, best rank and the district leave the off-season event out", () => atHamilton(() => {
  const o = official(610);
  assert.deepEqual([o.w, o.l, o.events, o.best.rank, o.best.ek], [10, 2, 2, 4, "2026onbb"]);
  assert.equal(official(610, "2026onham1").best.rank, 1);              // its own page has its own rank
  for (const g of [...places(season), ...groupsOf(season, 610)]) assert.ok(!(g.eks || []).includes("2026onham1"), g.id);
  const ontario = places(season).find((p) => p.eks);
  assert.deepEqual(ontario.eks, ["2026onaa", "2026onbb"]);
  assert.equal(averageAt(season.teams[610], ontario.eks).fuel, 20); assert.equal(averageAt(season.teams[610], null).fuel, 20);
}));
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

test("the queue's search: a team that only played at off-season events, an extra robot's number, and the event's own name", () => withIndex(() => {
  for (const idx of [index, partial]) {
    const team = foundHtml("12000", [], idx), robot = foundHtml("9980", [], idx);
    assert.match(team, /<a href="\/team\/12000">team 12000<\/a> at off-season events only[\s\S]*href="\/event\/2026zz"><b>Made-up Invitational/);
    assert.match(robot, /Not an official team[\s\S]*\/event\/2026zz/); assert.doesNotMatch(robot, /href="\/team/);
    assert.match(foundHtml("610", [], idx), /has 1 match already/); assert.match(foundHtml("777", [], idx), /no 2026 event of team 777/);
    assert.match(foundHtml("made-up", [], idx), /<b>Made-up Invitational ?<\/b><span class="sub"><span class="off-season">Off-season<\/span>/);
  }
}));

test("a second robot such as 610B has no link in an off-season event's charts", () => withIndex(() => {
  const html = inEvent('<a class="r" href="/team/610B">610B</a><a class="r" href="/team/610">610</a>', "2026zz");
  assert.equal(html, '<a class="r">610B</a><a class="r" href="/team/610/matches?event=2026zz">610</a>');
}));
