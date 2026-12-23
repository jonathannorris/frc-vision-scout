// A team's best official rank over its events (js/home.js official): with a tie always the same event, in whatever order the files loaded.
import test from "node:test";
import assert from "node:assert/strict";
import { official } from "../../dashboard/js/home.js";
import { TBA } from "../../dashboard/js/tba.js";

const event = (rank, count) => ({ teams: { 7: {} }, rankings: { count, teams: { 7: { rank, wins: 1, losses: 0, ties: 0 } } } });
test("tied ranks: the event with more teams, then by key", () => {
  const all = { "2026b": event(1, 30), "2026a": event(1, 30), "2026c": event(1, 41), "2026d": event(2, 75) }, keep = TBA.events;
  try {
    for (const order of [["2026a", "2026b", "2026c", "2026d"], ["2026d", "2026c", "2026b", "2026a"]]) {
      TBA.events = Object.fromEntries(order.map((k) => [k, all[k]]));
      assert.equal(official("7", null).best.ek, "2026c");
      TBA.events = Object.fromEntries(order.filter((k) => k !== "2026c").map((k) => [k, all[k]]));
      assert.equal(official("7", null).best.ek, "2026a");
    }
  } finally { TBA.events = keep; }
});
