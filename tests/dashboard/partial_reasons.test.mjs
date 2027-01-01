// Numbers withheld in a partly tracked match: the right reason on the match page, and how many matches an average rests on.
import assert from "node:assert/strict";
import test from "node:test";
import { behindSay, standing } from "../../dashboard/js/teampage.js";
import { ranking } from "../../dashboard/js/teamlist.js";
import { robotDetail } from "../../dashboard/js/stats.js";

const team = (n, dist_n, dist_m) => ({ season: { n, fuel: 9, dist_m, dist_n, spd_p95: 2, spd_n: n }, events: {} });
const season = { min_matches: 3, events: {}, teams: { 1: team(18, 5, 100), 2: team(18, 18, 90), 3: team(18, 2, 999) } };

test("an average from fewer than three matches is not ranked, and the count is said", () => {
  assert.deepEqual(ranking(season, "dist_m", null).map((r) => r.team), ["1", "2"]);
  const mine = standing(season, 1);
  assert.equal(mine.find((m) => m.k === "dist_m").of, 2);
  assert.equal(behindSay(mine), " Distance: from 5 of its 18 matches.");
  assert.equal(behindSay(standing(season, 2)), "");
  assert.equal(standing(season, 3).some((m) => m.k === "dist_m"), false);
});

const match = (partial) => ({
  id: "2026qcmo_qm1", event_key: "2026qcmo", ...(partial ? { partial: { reason: "fuel" } } : {}), robots: { B1: { team: 1, alliance: "blue", has_track: true } },
  events: [], tables: { robot_summary: [{ slot: "B1" }], scouting_summary: [{ slot: "B1", fuel_not_known: true }], robot_fuel: ["auto", "shift 1"].map((period) => ({ slot: "B1", period, fuel_not_known: true })) },
});
test("withheld fuel names the scoreboard only where the scoreboard broke", () => {
  const p = robotDetail(match(true), "B1", "path"), f = robotDetail(match(false), "B1", "path");
  assert.match(p, /Not known: the fuel count could not be verified\./); assert.doesNotMatch(p, /scoreboard/);
  assert.match(f, /Not known: the scoreboard in the video broke\./);
});
