// The pictures on an event's page (dashboard/js/eventcharts.js).
import test from "node:test";
import assert from "node:assert/strict";
import * as C from "../../dashboard/js/eventcharts.js";
import { TBA } from "../../dashboard/js/tba.js";

const row = (id, red, blue, rs, bs, tracked = true) => {
  const [, comp_level, set, n] = /^(qm|sf|f)(\d+)(?:m(\d+))?$/.exec(id), qm = comp_level === "qm";
  return { key: `2026x_${id}`, label: qm ? `Qual ${set}` : comp_level === "sf" ? `Playoff ${set}` : `Final ${n}`, playoff: !qm, t: tracked ? { id: `2026x_${id}`, teams: { R1: String(red[0]), B1: String(blue[0]) } } : null,
    o: { comp_level, set: +set, number: +(n || set), winner: rs > bs ? "red" : bs > rs ? "blue" : "", red: { teams: red, score: rs }, blue: { teams: blue, score: bs } } };
};
const A = Object.fromEntries([1, 2, 3, 4, 5, 6, 7, 8].map((n) => [n, [n * 100 + 1, n * 100 + 2, n * 100 + 3]]));

test("skyline: played matches only, untracked ones without a link", () => {
  const s = C.skyline([row("qm1", A[1], A[2], 10, 20), row("qm2", A[1], A[2], 5, 5, false), row("qm3", A[1], A[2], -1, -1)]);
  assert.deepEqual(s.map((m) => [m.label, m.winner, m.href]), [["Qual 1", "blue", "/match/2026x_qm1"], ["Qual 2", "", null]]);
});

test("playoffs: a full double elimination bracket, with seeds and places", () => {
  const g = (id, r, b, redWins) => row(id, A[r], A[b], redWins ? 200 : 100, redWins ? 100 : 200);
  const rows = [g("sf1m1", 1, 8, true), g("sf2m1", 4, 5, false), g("sf3m1", 2, 7, true), g("sf4m1", 3, 6, true), g("sf5m1", 8, 4, false), g("sf6m1", 7, 6, true), g("sf7m1", 1, 5, true), g("sf8m1", 2, 3, true),
    g("sf9m1", 5, 7, true), g("sf10m1", 3, 4, true), g("sf11m1", 1, 2, true), g("sf12m1", 3, 5, true), g("sf13m1", 2, 3, true), g("f1m1", 1, 2, false), g("f1m2", 1, 2, true), g("f1m3", 1, 2, false)];
  rows[13].o.blue.teams = [201, 202, 999]; // a backup robot
  const runs = C.playoffRuns(rows);
  assert.deepEqual(runs.map((a) => [a.seed, a.place]), [[2, "Winner"], [1, "Finalist"], [3, "Third"], [5, "Fourth"], [4, "Out in round 3"], [7, "Out in round 3"], [6, "Out in round 2"], [8, "Out in round 2"]]);
  assert.deepEqual(runs[0].teams, [201, 202, 203, 999]);
  assert.deepEqual(runs[0].games.map((x) => x.short + (x.won ? "+" : "-")), ["P3+", "P8+", "P11-", "P13+", "F1+", "F2-", "F3+"]);
  assert.equal(C.playoffRuns(rows, { seeds: false })[0].seed, null);
});

test("playoffs: a final that is not over has no winner", () => {
  assert.deepEqual(C.playoffRuns([row("f1m1", A[1], A[2], 200, 100)]).map((a) => a.place), ["In the final", "In the final"]);
});

const figs = (values) => ({ matches: { "2026x_qm2": { dnp: ["B1"] } }, get: (id, slot) => (slot === "R1" ? values[id] : { fuel: 7, auto: 1, pass_own: null, dist_m: 30, dead_s: null }) });
test("each robot's matches: no-shows left out, measures nobody has not offered", () => {
  const rows = [row("qm1", A[1], A[2], 9, 1), row("qm2", A[1], A[2], 9, 1), row("sf1m1", A[1], A[2], 9, 1)], v = (fuel) => ({ fuel, auto: 0, pass_own: null, dist_m: 100, dead_s: null });
  const games = C.teamGames(rows, figs({ "2026x_qm1": v(10), "2026x_qm2": v(20), "2026x_sf1m1": v(60) }));
  assert.equal(games.get("201").length, 2);
  assert.deepEqual(C.metricsOf(games).map((m) => m.id), ["fuel", "auto", "dist_m"]);
  const s = C.strips(games, "fuel");
  assert.deepEqual([s.list[0].team, s.list[0].avg, s.list[0].lo, s.list[0].hi, s.max], ["101", 30, 15, 40, 60]);
  assert.ok(Math.abs(games.get("101")[0].dist_m - 328.08) < 0.01); // feet
});

test("more or less as the event went on: halves of the qualification matches", () => {
  const g = (vals, playoff = false) => vals.map((fuel) => ({ fuel, playoff }));
  const T = C.trends(new Map([["1", [...g([10, 10, 10, 99, 40, 40, 40]), ...g([500], true)]], ["2", g([50, 50, 50, 20, 20, 20])], ["3", g([5, 5, 5, 9, 9, 9])], ["4", g([0, 90])]]));
  assert.deepEqual(T.up.map((t) => [t.team, t.a, t.b]), [["1", 10, 40]]);
  assert.deepEqual(T.down.map((t) => t.team), ["2"]);
});

test("ratings: EPA where Statbotics has it, else OPR, else none", () => {
  TBA.events.x = { rankings: { teams: { 1: { rank: 2, wins: 3, losses: 1, ties: 0, sort: [2.5] }, 2: { rank: 1, wins: 4, losses: 0, ties: 1, sort: [3] } } }, coprs: { 1: { points: 50, fuel_auto: 5, fuel_total: 45 }, 2: { points: 20, fuel_auto: 2, fuel_total: 18 } } };
  const season = (sb) => ({ min_matches: 1, teams: { 1: { events: { x: { n: 5, fuel: 40, sb: sb && { epa: 60, auto: 9, fuel: 55 } } } }, 2: { events: { x: { n: 5, fuel: 15 } } } } });
  const opr = C.ratings(season(false), "x"), epa = C.ratings(season(true), "x");
  assert.deepEqual(opr.list.map((t) => [t.team, t.rank, t.rec, t.val, t.pos]), [["1", 2, "3–1", 50, 1], ["2", 1, "4–0–1", 20, 2]]);
  assert.deepEqual([opr.kind, epa.kind, epa.list[0].val, epa.list[1].pos], ["OPR", "EPA", 60, undefined]);
  assert.deepEqual(C.agreement(season(false), "x", opr).map((p) => [p.x, p.y]), [[45, 40], [18, 15]]);
  assert.deepEqual(C.agreement(season(true), "x", epa).map((p) => [p.x, p.y]), [[55, 40]]);
  TBA.events.y = {};
  assert.equal(C.ratings({ teams: {} }, "y").kind, null);
  delete TBA.events.x; delete TBA.events.y;
});

test("axis ends are round numbers", () => { for (const [v, m] of [[247, 250], [9, 10], [250, 250], [0, 1], [612, 800]]) assert.equal(C.niceMax(v), m); });
