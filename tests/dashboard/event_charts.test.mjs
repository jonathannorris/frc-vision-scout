// The pictures on an event's page (dashboard/js/eventcharts.js).
import test from "node:test";
import assert from "node:assert/strict";
import * as C from "../../dashboard/js/eventcharts.js";
import { TBA } from "../../dashboard/js/tba.js";
import { bonusRp, inEvent } from "../../dashboard/js/pages.js";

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

test("playoffs: a full double elimination bracket, with seeds and the winner", () => {
  const g = (id, r, b, redWins) => row(id, A[r], A[b], redWins ? 200 : 100, redWins ? 100 : 200);
  const rows = [g("sf1m1", 1, 8, true), g("sf2m1", 4, 5, false), g("sf3m1", 2, 7, true), g("sf4m1", 3, 6, true), g("sf5m1", 8, 4, false), g("sf6m1", 7, 6, true), g("sf7m1", 1, 5, true), g("sf8m1", 2, 3, true),
    g("sf9m1", 5, 7, true), g("sf10m1", 3, 4, true), g("sf11m1", 1, 2, true), g("sf12m1", 3, 5, true), g("sf13m1", 2, 3, true), g("f1m1", 1, 2, false), g("f1m2", 1, 2, true), g("f1m3", 1, 2, false)];
  rows[13].o.blue.teams = [201, 202, 999]; // a backup robot
  const B = C.bracket(rows), at = (n) => B.games.find((x) => x.n === n).sides.map((x) => `${x.seed}${x.won ? "+" : "-"}`);
  assert.equal(B.complete, true);
  assert.deepEqual([at(1), at(5), at(10), at(13)], [["1+", "8-"], ["8-", "4+"], ["3+", "4-"], ["2+", "3-"]]);
  assert.deepEqual(B.final.sides.map((x) => [x.seed, x.wins, x.won]), [[1, 1, false], [2, 2, true]]);
  assert.match(C.championHtml(B), /won the event as alliance 2, beating alliance 1 by 2 matches to 1/);
  assert.equal(C.bracketHtml(B).split('class="gm').length - 1, 14);
  assert.equal(C.bracket(rows, { seeds: false }).games[0].sides[0].seed, null);
  // every match is where its alliances come from
  for (const g of B.games) for (const f of g.from) { const s = B.games.find((x) => x.n === +f.slice(1)).sides.find((x) => x.won === (f[0] === "W")); assert.ok(g.sides.some((x) => x.id === s.id), `${g.n} ${f}`); }
});

test("playoffs: finals only have no bracket, and a final that is not over has no winner", () => {
  const one = C.bracket([row("f1m1", A[1], A[2], 200, 100)]), two = C.bracket([row("f1m1", A[1], A[2], 200, 100), row("f1m2", A[2], A[1], 100, 200)]);
  assert.deepEqual([one.complete, C.championHtml(one), C.bracketHtml(two)], [false, "", ""]);
  assert.match(C.championHtml(two), /101<\/a>, .*102<\/a> and .*103<\/a><\/b> won the event, beating .* by 2 matches to 0/);
});

test("team links on an event's page go to its matches there; other links stay", () => {
  assert.equal(inEvent('<a class="t" href="/team/610">610</a><a href="/match/x">m</a><a href="https://x.org/team/610">s</a>', "2026onnob"), '<a class="t" href="/team/610/matches?event=2026onnob">610</a><a href="/match/x">m</a><a href="https://x.org/team/610">s</a>');
});
test("each robot's chart says the unit of its average, for every choice", () => {
  for (const [id, unit] of [["fuel", "fuel"], ["auto", "fuel"], ["att", "attempts"], ["pass_own", "passes"], ["def_s", "seconds"], ["dist_m", "ft"]])
    assert.match(C.stripsHtml(C.strips(new Map([["1", [{ [id]: 3, label: "Qual 1" }]]]), id), id, 9).replace(/<[^>]+>/g, ""), new RegExp(`average, ${unit}\\b`));
});
test("bonus ranking points: the total less the win or tie", () => {
  const o = (winner, red, blue) => ({ winner, red: { rp: red }, blue: { rp: blue } });
  assert.deepEqual([bonusRp(o("red", 5, 1), "red"), bonusRp(o("red", 5, 1), "blue"), bonusRp(o("", 1, 2), "blue"), bonusRp(o("red", null, null), "red")], [2, 1, 1, null]);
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

test("defence: an event's share beside the average event, its place, and nothing without the numbers", () => {
  const d = (qm, playoff, s_match, matches = 60) => ({ matches, defence: { qm, playoff, s_match } }), events = { a: d([10, 100], [6, 20], 30), b: d([30, 100], [0, 0], 50), c: d([20, 100], [2, 20], 10), finals: d([0, 0], [6, 12], 80, 2), old: {} };
  const g = (...v) => v.map((def_s) => ({ def_s })), h = C.defenceHtml(events, "a", new Map([["7", g(12, 10, 3, null)], ["8", g(50, 1)]]));
  assert.match(h, /<b>1 in 8<\/b> robots .* spent 30 seconds a match on it, 2nd of 3 events/);
  assert.deepEqual([...h.matchAll(/average event: (\d+)%/g)].map((m) => m[1]), ["20", "20"]);
  assert.match(h, /2 of 3<\/span>/); // the null match is not counted
  assert.doesNotMatch(h, /team\/8/); // one match is not "often"
  assert.equal(C.defenceHtml(events, "old", new Map()), "");
  const f = C.defenceHtml(events, "finals", new Map()); // two matches: compared with the average event, not ranked among them
  assert.match(f, /spent 80 seconds a match on it\. That is from 2 matches only\./);
});

test("shares in words", () => assert.deepEqual([0, 0.04, 0.21, 0.42, 0.5, 0.66, 0.92, 1].map(C.oneIn), ["none", "1 in 25", "1 in 5", "2 in 5", "1 in 2", "2 in 3", "9 in 10", "all"]));

test("axis ends are round numbers", () => { for (const [v, m] of [[247, 250], [9, 10], [250, 250], [0, 1], [612, 800]]) assert.equal(C.niceMax(v), m); });

test("passes, undercounted for now: listed by team number, not by the most, and never as a highlight", () => {
  const g = (v) => [{ id: "a", label: "Q1", playoff: false, pass_own: v, fuel: v }], games = new Map([["900", g(50)], ["12", g(1)], ["340", g(9)]]);
  const S = C.strips(games, "pass_own");
  assert.deepEqual(S.list.map((t) => t.team), ["12", "340", "900"]);
  assert.deepEqual(C.strips(games, "fuel").list.map((t) => t.team), ["900", "340", "12"]);
  assert.match(C.stripsHtml(S, "pass_own", 5), /ec-strips plain/);
  assert.doesNotMatch(C.stripsHtml(C.strips(games, "fuel"), "fuel", 5), /plain/);
});

test("the match by match list can be ordered by average, highest, lowest and either end of the middle half", () => {
  const g = (...v) => v.map((x, i) => ({ label: `Q${i}`, playoff: false, fuel: x, pass_own: x }));
  const games = new Map([["1", g(0, 50, 50, 50, 100)], ["2", g(40, 41, 42, 43, 44)], ["3", g(0, 10, 20, 90, 120)]]);
  const order = (s, m = "fuel") => C.strips(games, m, s).list.map((t) => t.team).join("");
  assert.deepEqual(C.SORTS.map((o) => order(o.id)), ["132", "312", "213", "123", "312"]); // lowest: 1 and 3 share a 0, the better average goes first
  assert.equal(order("max", "pass_own"), "123"); // passes are never ranked
  for (const [id, v, head] of [["avg", "50", "average"], ["max", "100", "highest"], ["min", "0", "lowest"], ["lo", "50", "middle low"], ["hi", "50", "middle high"]]) {
    const h = C.stripsHtml(C.strips(games, "fuel", id), "fuel", 9, id);
    assert.match(h, new RegExp(`${head}, <span>fuel`));
    assert.match(h, new RegExp(`team/1".*<span class="v">${v}</span></a>`));
  }
});
