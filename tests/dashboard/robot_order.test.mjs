import test from "node:test"; import assert from "node:assert/strict";
import { slotOrder, SLOTS } from "../../dashboard/js/data.js";
import { compareHtml } from "../../dashboard/js/stats.js";

const meta = (teams, red, blue) => ({ robots: Object.fromEntries(SLOTS.map((s, i) => [s, { team: teams[i], alliance: i < 3 ? "red" : "blue" }])), ...(red ? { tba: { red: { teams: red }, blue: { teams: blue } } } : {}) });

test("the robots stand in the order of the official teams; a slot without a listed team takes the place that is left", () => {
  assert.deepEqual(slotOrder(meta(["2403", "5653", "2345", "1", "2", "3"], [5653, 2345, 2403], [3, 1, 2])), ["R2", "R3", "R1", "B3", "B1", "B2"]);
  assert.deepEqual(slotOrder(meta(["2403", null, "5653", "1", "2", "3"], [5653, 2345, 2403], [1, 2, 3])), ["R3", "R2", "R1", "B1", "B2", "B3"]);
  assert.deepEqual(slotOrder(meta(["1", "1", "9", "1", "2", "3"], [1, 2, 3], [])), ["R1", "R2", "R3", "B1", "B2", "B3"]);
  assert.deepEqual(slotOrder(meta(["1", "2", "3", "4", "5", "6"])), SLOTS);
});

test("a second or two of defence is neither yellow nor a full bar", () => {
  const html = (sec) => { const m = meta(["1", "2", "3", "4", "5", "6"]); m.tables = { scouting_summary: SLOTS.map((slot) => ({ slot, total_fuel_est: 0, auto_fuel_est: 0 })) }; return compareHtml(m, { get: (id, s) => ({ def_s: s === "R1" ? sec : 0 }) }, null); };
  assert.ok(!html(1).includes(" top") && html(1).includes("width:10%"), "1 s");
  assert.ok(html(29).includes(" top") && html(29).includes("width:100%"), "29 s");
});
