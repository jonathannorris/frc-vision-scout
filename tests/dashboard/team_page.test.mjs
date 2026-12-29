// The team page (dashboard/js/teampage.js).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { tabOf, askedEvent, firstEvent, standing, groupsOf, averageAt, matchNumbers, byStart, metasOf, teamEvents, playoffResult, throwsWords } from "../../dashboard/js/teampage.js";
import { nth } from "../../dashboard/js/eventcharts.js";
import { TBA } from "../../dashboard/js/tba.js";

test("tabs: Scouting unless named, also for the old Compare tab", () => assert.deepEqual([undefined, "compare", "auto", "matches", "x"].map(tabOf), ["scouting", "scouting", "auto", "matches", "scouting"]));
test("places", () => assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 102, 111, 112, 2763].map(nth), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "102nd", "111th", "112th", "2,763rd"]));

test("autos open on the newest event with a fair number of them", () => {
  const e = (ek, n) => ({ ek, games: Array(n).fill({}) });
  assert.deepEqual([firstEvent([e("a", 12), e("b", 9), e("c", 2)]), firstEvent([e("a", 3), e("b", 5), e("c", 2)])], ["b", "b"]);
});

test("the event in the address: one the team has tracked matches at, or all of several; else as without it", () => {
  const two = [{ ek: "2026a" }, { ek: "2026b" }];
  assert.deepEqual(["?event=2026a", "?event=all", "?event=2026zz", "?event=", "", "?x=1"].map((s) => askedEvent(s, two)), ["2026a", "all", null, null, null, null]);
  assert.equal(askedEvent("?event=all", [two[0]]), null);
});
test("standing: among teams with enough matches; for time stopped less is better", () => {
  const t = (n, fuel, dead_s = null) => ({ season: { n, fuel, dead_s }, events: { e: {} } }), season = { min_matches: 3, teams: { 1: t(5, 100, 4), 2: t(5, 150, 9), 3: t(2, 900, 0), 4: t(9, 50) } };
  assert.deepEqual(standing(season, "1").map((m) => [m.k, m.rank, m.of]), [["fuel", 2, 3], ["dead_s", 1, 2]]);
  assert.deepEqual([standing(season, "3"), standing(season, "77")], [[], []]);
  const d = (def_s, def_n) => ({ season: { n: 9, def_s, def_n }, events: { e: {} } }), D = { min_matches: 3, teams: { 1: d(5, 9), 2: d(9, 2), 3: d(1, 3) } };
  assert.deepEqual([standing(D, "1").map((m) => [m.k, m.rank, m.of]), standing(D, "2")], [[["def_s", 1, 2]], []]);
});

test("groups: the team's district, its championship and Houston, where it played", () => {
  const ev = (name) => ({ name }), t = (...eks) => ({ season: { n: 9 }, events: Object.fromEntries(eks.map((k) => [k, { n: 3 }])) });
  const season = { events: { "2026onwat": ev("ONT District Waterloo Event"), "2026oncmp1": ev("FIRST Ontario Provincial Championship - Science Division"), "2026cahal": ev("CA District Half Moon Bay Event"), "2026cancmp": ev("FIRST California Northern State Championship"), "2026gal": ev("Galileo Division"), "2026ausc": { name: "Southern Cross Regional", type: "Regional" } },
    teams: { 1: t("2026onwat", "2026oncmp1", "2026gal"), 2: t("2026cahal", "2026cancmp"), 3: t("2026gal"), 4: t("2026ausc") } };
  const g = (n) => groupsOf(season, n).map((x) => [x.name, x.eks]);
  assert.deepEqual(g("1"), [["All", null], ["Ontario", ["2026onwat", "2026oncmp1"]], ["Provincials", ["2026oncmp1"]], ["Championship", ["2026gal"]]]);
  assert.deepEqual(g("2").map((x) => x[0]), ["All", "California", "State championship"]);
  assert.deepEqual([g("3").map((x) => x[0]), g("4").map((x) => x[0])], [["All", "Championship"], ["All"]]);
});

test("averages at some events: weighed by matches, passes by the matches they were counted in", () => {
  const t = { season: { n: 40, fuel: 1 }, events: { a: { n: 10, fuel: 100, pass_own: 4, extras_n: 10 }, b: { n: 20, fuel: 40, pass_own: 10, extras_n: 2 }, c: { n: 10, fuel: 0 } } };
  const x = averageAt(t, ["a", "b"]);
  assert.deepEqual([x.n, x.fuel, x.pass_own, x.dead_s], [30, 60, 5, null]);
  assert.equal(averageAt(t, ["a", "b", "c", "d"]), t.season);
  assert.equal(averageAt(t, ["d"]), null);
});

test("autos by start: most used first, an unknown lane counted at the hub, no estimate left out of the average", () => {
  const a = (lane, fuel) => ({ r: { start: { lane } }, fuel });
  assert.deepEqual(byStart([a("hub", 10), { r: { start: { lane: null, not_shown_s: 14.6 } }, fuel: 9 }]).map((s) => [s.lane, s.list.length, s.fuel]), [["hub", 1, 10]]); // the broadcast did not show the start
  assert.deepEqual(byStart([a("hub", 10), { r: { start: { lane: null, other_half: true } }, fuel: 9 }]).map((s) => [s.lane, s.list.length]), [["hub", 1]]); // first seen on the other half
  assert.deepEqual(byStart([a("hub", 10), a("depot_trench", 30), a("depot_trench", null), a("depot_trench", 40), a("odd", 20)]).map((s) => [s.lane, s.list.length, s.fuel]), [["depot_trench", 3, 35], ["hub", 2, 15]]);
});

test("a team's events: its matches in order, tracked ones with numbers and result, and how the playoffs ended", () => {
  const m = (key, comp_level, number, red, blue, rs, bs) => ({ key, label: key, comp_level, set: comp_level === "qm" ? number : 1, number, winner: rs > bs ? "red" : "blue", red: { teams: red, surrogates: [], dqs: [], score: rs, rp: null }, blue: { teams: blue, surrogates: [], dqs: [], score: bs, rp: null } });
  TBA.events = { "2026b": { event: { name: "B", start_date: "2026-03-20" }, teams: { 9: {} }, matches: [] },
    "2026a": { event: { name: "A", start_date: "2026-03-06" }, teams: { 9: {}, 1: {} }, matches: [m("2026a_qm1", "qm", 1, [9, 2, 3], [4, 5, 6], 10, 20), m("2026a_qm2", "qm", 2, [7, 2, 3], [4, 5, 6], 10, 20), m("2026a_f1m1", "f", 1, [1, 2, 3], [9, 5, 6], 10, 20), m("2026a_f1m2", "f", 2, [1, 2, 3], [9, 5, 6], 10, 20)] } };
  const matches = [{ id: "2026a_qm1", event_key: "2026a", tba_match_key: "2026a_qm1", teams: { R1: "9" } }];
  const app = { index: { teams: { 9: [{ match: "2026a_qm1", slot: "R1" }] }, matches }, matchById: new Map(matches.map((x) => [x.id, x])) };
  const evs = teamEvents(app, "9", { matches: {}, get: () => ({ fuel: 12, fuel_lo: 8, fuel_hi: 20, auto: 1, pass_own: null, dist_m: 10, dead_s: null }) });
  assert.deepEqual(evs.map((e) => [e.name, e.rows.length, e.games.length]), [["A", 3, 1], ["B", 0, 0]]);
  assert.deepEqual([evs[0].games[0].res, evs[0].games[0].score, evs[0].games[0].lo], ["lost", "10–20", 8]);
  const twice = teamEvents(app, "9", { matches: { "2026a_qm1": { video_of_replayed_play: true } }, get: () => ({ fuel: 12 }) })[0].games[0];   // the numbers are the first play's, the result the replay's
  assert.deepEqual([twice.fuel, twice.res, twice.score], [12, null, ""]);
  assert.deepEqual([playoffResult(evs[0], "9"), playoffResult(evs[1], "9")], ["Won the event", ""]);
  assert.equal(playoffResult(teamEvents(app, "1", null)[0], "1"), "Finalist");
  TBA.events = {};
});

test("a match file of a newer export with another team in the slot is not this team's", async () => {
  const teams = { "2026a_qm71": "9", "2026a_qm72": "4" }, before = globalThis.fetch;
  globalThis.fetch = async (url) => { const id = url.split("/")[2]; return teams[id] ? { ok: true, json: async () => ({ id, robots: { R1: { team: teams[id] } } }) } : { ok: false, status: 503 }; };
  const got = await metasOf(["2026a_qm71", "2026a_qm72", "2026a_qm73"].map((id) => ({ id, slot: "R1" })), "9"); globalThis.fetch = before;
  assert.deepEqual(got.map((m) => m && m.id), ["2026a_qm71", null, null]);
});

test("human player's throws no camera shows: counted for the team's own alliance only, no words without any", () => {
  const by = new Map([["a", { human_throws_not_shown: ["red"] }], ["b", { human_throws_not_shown: ["red", "blue"] }], ["c", {}]]), g = (id, slot) => ({ id, slot });
  assert.match(throwsWords([g("a", "R1"), g("b", "B2"), g("c", "R1")], by), /^In 2 of 3 matches no camera shows its human player's throws/);
  assert.match(throwsWords([g("a", "R1"), g("b", "B2")], by), /^In these matches /); assert.match(throwsWords([g("a", "R1")], by), /^In this match /);
  assert.deepEqual([throwsWords([g("a", "B1"), g("c", "R1"), g("z", "R1")], by), throwsWords([], by)], ["", ""]);
});

test("what the event page has under the same id is looked up inside the team page: the event page comes first in the document", () => {
  const src = (f) => readFileSync(new URL(`../../dashboard/js/${f}.js`, import.meta.url), "utf8"), ids = (t) => new Set([...t.matchAll(/ id="([A-Za-z][\w-]*)"/g)].map((m) => m[1]));
  const team = src("teampage"), both = [...ids(team)].filter((id) => ids(src("pages")).has(id));
  assert.ok(both.includes("ecMetric"));
  assert.deepEqual(both.filter((id) => team.includes(`$("${id}")`)), []);
});

test("averages at some events are made from the matches, as the season file makes them", () => {
  const F = ["fuel", "att", "att_few", "spd_p95"], S = ["R1", "R2"], m = (...v) => ({ s: [v, [999, 999, 0, 9]] });
  const matches = { a1: m(90, 100, 0, 1), a2: m(null, 130, 0, 2), a3: m(null, 10, 1, 2), b1: m(30, 160, 0, 3), b2: m(30, null, 0, 6), b3: m(30, null, 0, 6), c1: m(1000, 1, 0, 1), a4: { ...m(500, 500, 0, 50), doubt: ["R1"] }, b4: { ...m(500, 500, 0, 50), dnp: ["R1"] } };
  const figs = { matches, get: (id, slot) => Object.fromEntries(F.map((k, i) => [k, matches[id].s[S.indexOf(slot)][i]])) };
  const index = { matches: Object.keys(matches).map((id) => ({ id, event_key: id[0], teams: { R1: "610", R2: "9" } })) };
  const t = { season: { n: 7 }, events: { a: { n: 3, fuel: 90, att: null, att_n: 2, spd_p95: 2 }, b: { n: 3, fuel: 30, att: null, att_n: 1, spd_p95: 6 }, c: { n: 1 } } };
  const x = averageAt(t, ["a", "b"], matchNumbers(index, figs).get("610"));
  assert.deepEqual([x.n, x.fuel, x.att, x.att_n, x.spd_p95], [6, 45, 130, 3, 2.5]);   // fuel known in 4 of 6; attempts counted in 3; a median, not a mean of medians
  assert.equal(averageAt(t, ["b"], matchNumbers(index, figs).get("610")).att, null);     // counted in one match only
  const season = { min_matches: 3, teams: { 610: t, 9: { season: { n: 7 }, events: t.events } } };
  assert.equal(standing(season, "610", ["a", "b"], matchNumbers(index, figs)).find((k) => k.k === "fuel").v, 45);
});
