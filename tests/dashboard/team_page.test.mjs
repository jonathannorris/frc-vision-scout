// The team page (dashboard/js/teampage.js).
import test from "node:test";
import assert from "node:assert/strict";
import { tabOf, nth, firstEvent, standing, byStart, teamEvents, playoffResult } from "../../dashboard/js/teampage.js";
import { TBA } from "../../dashboard/js/tba.js";

test("tabs: Scouting unless named, also for the old Compare tab", () => assert.deepEqual([undefined, "compare", "auto", "matches", "x"].map(tabOf), ["scouting", "scouting", "auto", "matches", "scouting"]));
test("places", () => assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 102, 111, 112, 2763].map(nth), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "102nd", "111th", "112th", "2,763rd"]));

test("autos open on the newest event with a fair number of them", () => {
  const e = (ek, n) => ({ ek, games: Array(n).fill({}) });
  assert.deepEqual([firstEvent([e("a", 12), e("b", 9), e("c", 2)]), firstEvent([e("a", 3), e("b", 5), e("c", 2)])], ["b", "b"]);
});

test("standing: among teams with enough matches; for time stopped less is better", () => {
  const t = (n, fuel, dead_s = null) => ({ season: { n, fuel, dead_s } }), season = { min_matches: 3, teams: { 1: t(5, 100, 4), 2: t(5, 150, 9), 3: t(2, 900, 0), 4: t(9, 50) } };
  assert.deepEqual(standing(season, "1").map((m) => [m.k, m.rank, m.of]), [["fuel", 2, 3], ["dead_s", 1, 2]]);
  assert.deepEqual([standing(season, "3"), standing(season, "77")], [[], []]);
});

test("autos by start: most used first, an unknown lane counted at the hub, no estimate left out of the average", () => {
  const a = (lane, fuel) => ({ r: { start: { lane } }, fuel });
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
  assert.deepEqual([playoffResult(evs[0], "9"), playoffResult(evs[1], "9")], ["Won the event", ""]);
  assert.equal(playoffResult(teamEvents(app, "1", null)[0], "1"), "Finalist");
  TBA.events = {};
});
