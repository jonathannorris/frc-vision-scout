// The Compare page (dashboard/js/comparepage.js): its addresses, and that its numbers are the team page's own.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { sidesOf, compareHref, leftOut, teamFacts, compareRows, rowHtml, sideFuel, fewWords } from "../../dashboard/js/comparepage.js";
import { TeamView, teamEvents, seasonOf, standing, num } from "../../dashboard/js/teampage.js";
import { seasonWords } from "../../dashboard/js/teamsummary.js";
import { partsOf } from "../../dashboard/js/route.js";
import { TBA } from "../../dashboard/js/tba.js";

const known = (t) => ["610", "1114", "2056", "4039", "4388B"].includes(t), read = (href) => { const [, red, blue] = partsOf(href), S = sidesOf(red, blue, known); return [S.red, S.blue]; };

test("addresses: each one leads back to the same teams", () => {
  for (const [red, blue, want] of [[["610"], ["1114"], "/compare/610/1114"], [["610", "1114"], [], "/compare/610,1114"], [[], ["1114"], "/compare/-/1114"], [[], [], "/compare"], [["610", "4388B", "2056"], ["1114", "4039"], "/compare/610,4388B,2056/1114,4039"]]) {
    assert.equal(compareHref(red, blue), want);
    assert.deepEqual(read(want), [red, blue]);
  }
  assert.deepEqual(read("/compare/610%2C1114/2056"), [["610", "1114"], ["2056"]]);
});

test("unknown, repeated and surplus teams are left out and named", () => {
  const S = sidesOf("610, 0610,99999,4388b,,1114,2056", "610,x<b>", known);
  assert.deepEqual([S.red, S.blue, S.unknown, S.twice, S.more], [["610", "4388B", "1114"], [], ["99999", "X<B>"], ["610"], ["2056"]]);
  assert.equal(leftOut(sidesOf("610,99999", "1114", known)), "Team 99999 has no tracked matches on this site.");
  assert.equal(leftOut(sidesOf("610,98,99", "610", known)), "Teams 98 and 99 have no tracked matches on this site. 610 was there twice and is shown once.");
  assert.equal(leftOut(sidesOf("610,1114,2056,4039", "", known)), "A side has up to 3 teams, so 4039 is left out.");
  assert.equal(leftOut(sidesOf("610", "", known)), "");
});

const fact = (team, s, def = { d: 0, n: 0 }, got = { d: 0, n: 0 }) => ({ team, evs: [], s, def, got });
const row = (facts, id) => compareRows(facts).find((r) => r.id === id), best = (r) => r.cells.filter((c) => c.best).map((c) => c.team);

test("rows: the highest is marked, not known stays a dash, the zones share a scale", () => {
  const A = fact("1", { n: 5, fuel: 100, fuel_lo: 80, fuel_hi: 240, spd_p95: 3.05, z_own: 0.5, z_mid: 0.3, z_bump: 0.1, z_opp: 0.1 }, { d: 7, n: 49 }), B = fact("2", { n: 20, fuel: 100.2, spd_p95: null, z_own: 0.2, z_mid: 0.8 }, { d: 7, n: 10 }), C = fact("3", null);
  const fuel = row([A, B, C], "fuel"), all = [A, B, C];
  assert.deepEqual([fuel.top, fuel.cells.map((c) => c.say), best(fuel)], [250, ["100", "100", "–"], []]); // both read 100
  assert.deepEqual([row(all, "speed").cells.map((c) => c.say), best(row(all, "speed"))], [["10.0", "–", "–"], []]); // nothing to compare it with
  assert.deepEqual([row(all, "def").cells.map((c) => `${c.say} ${c.under}`), best(row(all, "def"))], [["7 of 49", "7 of 10", "– "], ["2"]]);
  assert.deepEqual(row(all, "got").cells.map((c) => c.v), [null, null, null]);
  assert.deepEqual([row(all, "mid").cells.map((c) => c.say), row(all, "opp").cells.map((c) => c.say)], [["40%", "80%", "–"], ["10%", "0%", "–"]]);
  assert.equal(new Set(["own", "mid", "opp"].map((id) => row(all, id).top)).size, 1);
  assert.deepEqual(best(row(all, "n")), []);
  const html = compareRows(all).map((r) => rowHtml(r, () => "red")).join("");
  assert.doesNotMatch(html, /null|undefined|NaN/);
  assert.match(rowHtml(fuel, () => ""), /not known/);
});

test("a full side's fuel is a sum; few matches are said", () => {
  const f = (n, fuel) => fact(String(n), { n, fuel });
  assert.deepEqual([sideFuel([f(9, 100), f(8, 50), f(7, 30)]), sideFuel([f(9, 100), f(8, 50)]), sideFuel([f(9, 1), f(8, 1), fact("5", null)])], [180, null, null]);
  assert.equal(fewWords([f(8, 1), f(9, 1)]), "");
  assert.equal(fewWords([f(1, 1)]), "Only 1 match for 1, so its numbers can still move a lot.");
  assert.equal(fewWords([f(5, 1), f(7, 1), f(6, 1), fact("99", null)]), "Only 5 matches for 5, 7 for 7 and 6 for 6, so their numbers can still move a lot. No numbers from video yet for 99.");
});

// the same teams through the team page's own functions, on the real files
const dir = process.env.DASHBOARD_DATA ? new URL(`file://${process.env.DASHBOARD_DATA.replace(/\/?$/, "/")}`) : new URL("../../data/dashboard/", import.meta.url), have = existsSync(new URL("season.json", dir));
test("the numbers are the team page's", { skip: !have && "no data here" }, () => {
  const json = (f) => JSON.parse(readFileSync(new URL(f, dir), "utf8")), index = json("index.json"), season = json("season.json"), figs = json("season_matches.json");
  figs.get = (id, slot) => { const m = figs.matches[id], i = figs.slots.indexOf(slot); return m && m.s && m.s[i] ? Object.fromEntries(figs.fields.map((k, j) => [k, m.s[i][j]])) : null; };
  const app = { index, matchById: new Map(index.matches.map((m) => [m.id, m])) }, view = TeamView.prototype;
  for (const team of ["610", "1114", "7607"]) {
    TBA.events = Object.fromEntries(readdirSync(new URL("tba/", dir)).map((f) => [f.slice(0, -5), f]).filter(([ek]) => season.teams[team].events[ek]).map(([ek, f]) => [ek, json(`tba/${f}`)]));
    const f = teamFacts(app, team, season, figs), cell = (id) => row([f], id).cells[0], evs = seasonOf(teamEvents(app, team, figs)), s = season.teams[team].season, def = view.defence(evs), got = view.wasDefended(evs);
    const words = seasonWords(team, s, [], def, null, got).replace(/<[^>]*>/g, "");
    assert.ok(words.includes(`scores about ${cell("fuel").say} fuel a match`), words);
    assert.deepEqual([`${cell("def").say} ${cell("def").under}`, `${cell("got").say} ${cell("got").under}`], [`${def.d} of ${def.n}`, `${got.d} of ${got.n}`]);
    assert.deepEqual([def.d, def.n], [s.def_played || 0, s.def_n], "and the season file's");
    assert.equal(cell("n").v, evs.flatMap((e) => e.games).length);
    const place = Object.fromEntries(standing(season, team).map((m) => [m.k, m.v]));
    assert.deepEqual([cell("fuel").v, cell("auto").v, cell("speed").v], [place.fuel, place.auto, place.spd_p95]);
    assert.equal(cell("auto").say, num(place.auto));
  }
  TBA.events = {};
});
