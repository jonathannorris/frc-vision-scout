import test from "node:test"; import assert from "node:assert/strict"; import fs from "node:fs";
import { seasonWords, eventWords, favouriteSpot } from "../../dashboard/js/teamsummary.js";

const text = (h) => h.replace(/<[^>]+>/g, ""), S = { fuel: 172.2, auto: 26.6, z_own: 0.524, z_bump: 0.06, z_mid: 0.348, z_opp: 0.068, spd_p95: 3, dead_s: 3 };
const list = (o = {}) => [{ k: "fuel", rank: 132, of: 761 }, { k: "spd_p95", rank: 131, of: 761 }, { k: "dead_s", rank: 39, of: 268 }].map((m) => ({ ...m, ...(o[m.k] || {}) }));
test("the season in words", () => {
  assert.equal(text(seasonWords("610", S, list(), { d: 6, n: 49 }, 0.21)), "610 scores about 172 fuel a match, more than 82% of the teams here, with 27 of it in auto. It spends the most time in its own zone, 52%. It rarely plays defence, in 6 of 49 matches.");
});
test("only what the numbers say: no rank for few teams or the lowest, defence in four steps, the opponents' zone", () => {
  assert.doesNotMatch(text(seasonWords("1", S, list({ fuel: { rank: 3, of: 12 } }), null, 0.2)), /more than|defence/);
  assert.doesNotMatch(text(seasonWords("1", S, list({ fuel: { rank: 740 } }), null, 0.2)), /more than/);
  const def = (d) => text(seasonWords("1", S, list(), { d, n: 10 }, 0.2));
  assert.match(def(0), /played no defence in 10/); assert.match(def(2), /sometimes plays/); assert.match(def(4), /often plays defence, in 4 of 10 matches\. The average robot does in 1 in 5\./); assert.match(def(9), /most of the time/);
  assert.match(text(seasonWords("1", { ...S, z_opp: 0.42 }, list({ spd_p95: { rank: 10 }, dead_s: { rank: 260 } }), null, 0.2)), /opponents' zone, 42% of its time\. It is one of the fastest robots here, with a top speed of .* ft\/s\. It stood still for 3 seconds a match, more than most\./);
  assert.equal(seasonWords("1", {}, [], null, null), "");
});
test("few matches: said first, with those it missed; one is a match", () => {
  const w = (played, n = S) => text(seasonWords("7607", n, list(), null, null, null, null, played));
  assert.match(w({ n: 5, missed: 8 }), /^Only 5 matches\. It did not play in 8 others\. These numbers can still move a lot\. 7607 scores/);
  assert.match(w({ n: 1, missed: 1 }), /^Only 1 match\. These numbers can still move a lot\. 7607/);
  assert.match(w({ n: 8, missed: 0 }), /^7607 scores/);
  assert.match(w({ n: 40, missed: 3 }), /^7607 scores [^.]*\. It did not play in 3 other matches\. /);
  assert.doesNotMatch(w({ n: 40, missed: 1 }), /did not play/);
});
test("often defended: said from 4 matches in 10, and only where it was counted", () => {
  const w = (got) => text(seasonWords("610", S, list(), null, null, got, 0.257));
  assert.match(w({ d: 23, n: 49 }), /Opponents often defend it, in 23 of 49 matches\. The average robot is defended in 1 in 4\./);
  for (const got of [{ d: 3, n: 10 }, { d: 3, n: 4 }, { d: 0, n: 0 }, null]) assert.doesNotMatch(w(got), /defend/);
});
const field = JSON.parse(fs.readFileSync(new URL("./fixtures/field_zones.json", import.meta.url)));
const heat = (x, y, matches = 5) => { const nx = 67, ny = 33, cell_m = 0.25, frames = new Float32Array(nx * ny).fill(0.01); frames[Math.floor(y / cell_m) * nx + Math.floor(x / cell_m)] = 100; return { nx, ny, cell_m, frames, matches }; };
test("the favourite place, for its size", () => {
  for (const [x, y, k] of [[15, 1, "depot"], [15, 4, "tower"], [15, 7, "outpost"], [12, 6, "cross"], [9, 4, "near"], [7, 4, "far"], [2, 4, "opp"]]) assert.equal(favouriteSpot(field, heat(x, y)).spot, k);
  const even = { nx: 67, ny: 33, cell_m: 0.25, frames: new Float32Array(67 * 33).fill(1), matches: 5 };
  assert.equal(eventWords("1", "At X", field, { starts: [], autos: 0, heat: even }), "");
});
test("the link to its autos keeps the event", () => {
  assert.match(eventWords("610", "At X", field, { starts: [{ lane: "hub", list: Array(5) }], autos: 5, heat: heat(15, 7), query: "?event=2026onnob" }), /href="\/team\/610\/auto\?event=2026onnob"/);
});
test("an event in words", () => {
  const starts = (n) => [{ lane: "depot_trench", list: Array(n) }], w = (n, m = 5) => text(eventWords("610", "At X", field, { starts: starts(n), autos: 14, heat: heat(15, 7, m) }));
  assert.match(w(9), /^At X it usually started at the depot trench, 9 of 14 autos, and its favourite place in teleop was the outpost side of its own zone, \d+% of the time\.$/);
  assert.match(w(14, 2), /^At X it always started at the depot trench, 14 of 14 autos\.$/);
  assert.match(w(4, 0), /^At X it started its autos in different places\.$/);
});
