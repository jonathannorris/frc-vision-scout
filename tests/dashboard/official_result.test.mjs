// The official result on the match page (js/tba.js): FIRST's address of a match, and the points by part of the match.
import test from "node:test";
import assert from "node:assert/strict";
import { firstUrl, officialResult } from "../../dashboard/js/tba.js";

const at = (p) => `https://frc-events.firstinspires.org/2026/${p}`;
test("a match's page on FIRST's site", () => {
  assert.equal(firstUrl("2026onnob_qm14"), at("ONNOB/qualifications/14"));
  assert.equal(firstUrl("2026onnob_sf7m1"), at("ONNOB/playoffs/7"));
  assert.equal(firstUrl("2026arc_f1m3"), at("ARCHIMEDES/playoffs/16"));      // the finals follow the bracket's 13 matches
  assert.equal(firstUrl("2026oncmp_f1m2", false), at("ONCMP/playoffs/2"));   // an event with finals only
  for (const k of ["", null, "2026onnob", "2026onnob_qf1m2"]) assert.equal(firstUrl(k), null);
});

const side = (score, hub, o = {}) => ({ score, rp: null, bonus_rp: [], hub, tower_points: 0, foul_points: 0, adjust_points: 0, surrogates: [], dqs: [], ...o });
const hub = (a, t, s1, s2, s3, s4, e) => ({ autoCount: a, transitionCount: t, shift1Count: s1, shift2Count: s2, shift3Count: s3, shift4Count: s4, endgameCount: e });
const rowOf = (h, a) => [...h.match(new RegExp(`<tr class="${a}[ "].*?</tr>`))[0].matchAll(/<td[^>]*>(-?\d+)<\/td>/g)].map((m) => +m[1]);
const names = (h) => [...h.matchAll(/<th scope="col"[^>]*>(?:<abbr title="([^"]+)">|([^<]+))/g)].map((m) => m[1] || m[2]);
test("each row adds up to its score; links to both sites; no ranking points in the playoffs", () => {
  const meta = { event_key: "2026onnob", tba_match_key: "2026onnob_sf7m1", tba: { winner: "red", red: side(444, hub(49, 16, 103, 0, 116, 0, 145), { foul_points: 15 }), blue: side(273, hub(87, 28, 0, 52, 0, 57, 44), { foul_points: 5 }) } };
  const h = officialResult(meta);
  assert.deepEqual(names(h), ["Auto", "Transition", "Shift 1", "Shift 2", "Shift 3", "Shift 4", "End game", "Fouls", "Score"]);   // no tower points: no Tower column
  for (const [a, score] of [["red", 444], ["blue", 273]]) { const r = rowOf(h, a); assert.equal(r.pop(), score); assert.equal(r.reduce((s, v) => s + v, 0), score); }
  assert.match(h, /<tr class="red w">/); assert.match(h, /<tr class="blue">/);
  assert.match(h, /thebluealliance\.com\/match\/2026onnob_sf7m1/); assert.match(h, /ONNOB\/playoffs\/7/);
  assert.doesNotMatch(h, /ranking point/);
  assert.match(officialResult({ ...meta, tba: null }), /No official result yet/);
});
test("a disqualified alliance's adjustment, and the notes", () => {
  const meta = { event_key: "2026oncmp2", tba_match_key: "2026oncmp2_qm1", tba: { winner: "blue", red: side(0, hub(78, 54, 0, 62, 0, 163, 119), { tower_points: 25, foul_points: 5, adjust_points: -506, dqs: [1310, 4946, 1241], rp: 0 }), blue: side(213, hub(52, 0, 72, 0, 46, 0, 23), { foul_points: 20, rp: 4, bonus_rp: ["Energized"], surrogates: [99] }) } };
  const h = officialResult(meta);
  assert.deepEqual(names(h).slice(7), ["Tower", "Fouls", "Adjustment", "Score"]);
  assert.equal(rowOf(h, "red").reduce((s, v) => s + v, 0), 0);
  assert.match(h, /1310, 4946 and 1241 were disqualified\./); assert.match(h, /99 played as a surrogate\./); assert.match(h, /Blue: 4 ranking points, with Energized\./);
});
