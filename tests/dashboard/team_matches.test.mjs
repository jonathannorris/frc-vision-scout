// the matches under a team's chart: bars or a table, and the file of them (teampage.js, datapage.js)
import test from "node:test";
import assert from "node:assert/strict";
import { eventFolds, onBar } from "../../dashboard/js/teampage.js";
import { teamMatchesCsv, teamMatchesFile } from "../../dashboard/js/datapage.js";
import { METRICS } from "../../dashboard/js/eventcharts.js";

const game = (id, label, fuel, o = {}) => ({ id, label, playoff: false, fuel, lo: fuel - 5, hi: fuel + 9, auto: 3, att: null, pass_own: null, def_s: 0, defd_s: null, dist_m: 500, dead_s: 0, res: "won", score: "90–80", ...o });
const evs = [
  { ek: "2026aa", name: "First", games: [game("2026aa_qm1", "Qual 1", 20), game("2026aa_qm9", "Qual 9", 40)] },
  { ek: "2026none", name: "Not tracked", games: [] },
  { ek: "2026bb", name: "Second", games: [game("2026bb_sf1m1", "Playoff 1", 60, { playoff: true, res: "lost", attMin: 70 })] },
];
const [fuel, att] = ["fuel", "att"].map((id) => METRICS.find((k) => k.id === id));

test("a section for each tracked event, with only the chosen one open", () => {
  const html = eventFolds(evs, fuel, "2026bb");
  assert.deepEqual([...html.matchAll(/<details class="tp-ev" data-ek="(\w+)"( open)?>/g)].map((m) => [m[1], !!m[2]]), [["2026aa", false], ["2026bb", true]]);
  assert.match(html, /2 matches, average <b>30<\/b>/);
  assert.match(html, /1 match, average <b>60<\/b>/);
});
test("an average says how many matches it is from, where some have no number", () => {
  const some = [{ ...evs[0], games: [game("2026aa_qm1", "Qual 1", 20), { ...game("2026aa_qm9", "Qual 9", 0), fuel: null }] }];
  assert.match(eventFolds(some, fuel, "2026aa"), /2 matches, average <b>20<\/b> from 1</);
});
test("bars first; the table has every number", () => {
  const bars = eventFolds(evs, fuel, "2026bb"), table = eventFolds(evs, fuel, "2026bb", true);
  assert.equal((bars.match(/class="r( po)?" data-id=/g) || []).length, 3);
  assert.ok(!bars.includes("<table") && bars.includes("55–69") && bars.includes('href="/match/2026bb_sf1m1"'));
  assert.equal((table.match(/<tr data-id=/g) || []).length, 3);
  assert.ok(table.includes("Distance") && !table.includes("Could be") && !table.includes("tp-list"));
});
test("attempts that are only a floor say so", () => {
  const html = eventFolds(evs, att, "2026bb");
  assert.equal((html.match(/70\+/g) || []).length, 2); // on the bar for a phone, beside it on a wide screen
  assert.match(html, /<span class="ov out">–<\/span>/);
});

test("the file has this team's matches only, event by event", () => {
  const f = { fuel: 20, fuel_lo: 15, fuel_hi: 29, auto: 3, pass_own: 4, dead_s: 2.25 };
  const m = (id, ek, slot, team) => ({ id, event_key: ek, tba_label: id, tba_match_key: id, teams: { [slot]: team, R1: slot === "R1" ? team : 99 } });
  const index = { matches: [m("b1", "2026bb", "B2", 610), m("a1", "2026aa", "R1", 610), m("a2", "2026aa", "R2", 7)] };
  const figs = { matches: { b1: {}, a1: {}, a2: {} }, get: () => f };
  const lines = teamMatchesCsv(index, figs, "610", ["2026aa", "2026bb"], {}).trim().split("\r\n");
  assert.match(lines[0], /^event,match,team,alliance,fuel,.*,stopped_s$/);
  assert.deepEqual(lines.slice(1).map((l) => l.split(",").slice(0, 4).join()), ["2026aa,a1,610,red", "2026bb,b1,610,blue"]);
  assert.equal(teamMatchesFile("610"), "frc-vision-scout-team-610.csv");
});

test("the number on a bar stays readable: on the bar, after a short one, dark on yellow", () => {
  assert.equal(onBar(200, 20, 250), "");
  assert.equal(onBar(20, 0, 250), " out");
  assert.equal(onBar(100, 90, 250), " out");
  assert.equal(onBar(240, 230, 250), " au");
});
