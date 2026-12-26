// Scoring and passing apart in auto (dashboard/js/autoview.js, data.js mostlyPasses), and values that are not known (null).
import test from "node:test"; import assert from "node:assert/strict";
import { autoBursts, autoPoints, autoWords, quality } from "../../dashboard/js/autoview.js";
import { decode, fuelAt, fuelActionAt, mostlyPasses, SLOTS } from "../../dashboard/js/data.js";
import { barHtml, robotDetail, scoutingTable } from "../../dashboard/js/stats.js";

const FPS = 30, N = 600;
// one blue robot (own wall at x = 0): sends fuel off at frames a..b, rows = [frame, x, target]
function match(stretches, rows, extra = {}) {
  const flags = Array(N).fill("0"); for (const [a, b] of stretches) flags.fill("1", a, b);
  const none = { x: Array(N).fill(null), y: Array(N).fill(null), u: [], v: [], b0: [], b1: [], b2: [], b3: [], sp: [], status: "d".repeat(N), zone: "0".repeat(N) };
  const F = ["slot", "alliance", "launch_frame", "launch_x", "land_x", "target"], robot = { slot: "B3", alliance: "blue", has_track: true, detected_frac: 1, longest_gap_s: 0, start: { lane: "hub" }, path: { f0: 0, step: 3, x: [], y: [], status: "" },
    bursts: extra.bursts || stretches.map(([a, b]) => ({ t0: a / FPS, t1: b / FPS, x: 1, y: 1 })), launches: rows.map(([f, x, t]) => [f / FPS, x, 2, t, "d"]) };
  const meta = { id: "t", fps: FPS, zones: [], robots: {}, events: { match_start: 0 }, auto: { a0: 0, a1: N, fps: FPS, robots: { B3: robot } }, tables: {} };
  const m = decode(meta, { frames: N, tracks_f0: 0, tracks_f1: N, tracks: Object.fromEntries(SLOTS.map((s) => [s, none])), shooting: Object.fromEntries(SLOTS.map((s) => [s, s === "B3" ? flags.join("") : "0".repeat(N)])), fuel: extra.fuel, launches: { fields: F, rows: rows.map(([f, x, t]) => ["B3", "blue", f, x, null, t]) } });
  return { m, robot, A: meta.auto };
}
const words = ({ m, robot, A }) => autoWords(robot, autoBursts(robot, A, m));

test("a stretch is what it mostly holds; a tie, or nothing that can be told, is scoring", () => {
  assert.equal(mostlyPasses(["pass", "pass", "score"]), true);
  for (const k of [["pass", "score"], [null], [], ["score"]]) assert.equal(mostlyPasses(k), false);
});
test("the sentence names passing apart, as the timeline colours it", () => {
  const x = match([[30, 60], [150, 210]], [[33, 6.9, "pass"], [48, 5.9, "pass"], [160, 3.4, "own_hub"], [170, 3.4, "own_hub"]]);
  assert.equal(words(x), "Starts in front of the hub. Scoring at 5 to 7 s. Passing at 1 to 2 s.");
  assert.deepEqual([40, 160].map((f) => fuelActionAt(x.m, "B3", f)), ["passing", "scoring"]);
  assert.deepEqual(autoBursts(x.robot, x.A).map((b) => b.pass), [true, false]); // the team page's way, without the frames
});
test("only passing; and numbers left out are not told", () => {
  const x = match([[30, 60]], [[33, 6.9, "own_hub"]]); // flown at the hub from beyond the alliance zone: a pass
  assert.equal(words(x), "Starts in front of the hub. Passing at 1 to 2 s.");
  assert.equal(autoWords({ ...x.robot, launches_false: true }, autoBursts(x.robot, x.A, x.m)), "Starts in front of the hub.");
});
test("a stretch joined from both is what most of its time on the timeline is", () => {
  const rows = [[33, 6.9, "pass"], [80, 3.4, "own_hub"]], one = (s) => { const x = match(s, rows, { bursts: [{ t0: 1, t1: 4, x: 1, y: 1 }] }); return autoBursts(x.robot, x.A, x.m)[0].pass; };
  assert.equal(one([[30, 70], [78, 90]]), true); assert.equal(one([[30, 40], [78, 120]]), false);
});
test("null is not known, never 0", () => {
  const x = match([], [], { fuel: Object.fromEntries(SLOTS.map((s) => [s, [[0, [null, null, null]], [300, [4, 2, 7]], [400, null]]])) });
  assert.deepEqual([0, 299, 300, 400].map((f) => fuelAt(x.m, "B3", f)), [null, null, { est: 4, low: 2, high: 7 }, null]);
  const r = { slot: "B3", alliance: "blue", has_track: true, detected_frac: null, longest_gap_s: null, start: null, path: null, bursts: null, launches: null, fuel: null };
  assert.deepEqual([autoPoints(r, x.A, null), autoBursts(r, x.A), autoBursts(r, x.A, x.m), quality(r)], [[], [], [], "uncertain"]);
  assert.match(autoWords(r, []), /^Starts in front of the hub\./);
  assert.doesNotMatch(barHtml(null, [null, null], 1), /NaN|null/);
  const row = { slot: "B3", team: 1, alliance: "blue" }, meta = { id: "t", event_key: "e", robots: { B3: { team: "1", alliance: "blue" } }, tables: {
    scouting_summary: [{ ...row, auto_fuel_est: null, auto_fuel_low: null, auto_fuel_high: null, teleop_fuel_est: 5, teleop_fuel_low: 3, teleop_fuel_high: 9, total_fuel_est: null }],
    robot_fuel: [{ ...row, period: "auto", fuel_est: null, fuel_low: null, fuel_high: null }, { ...row, period: "shift1", fuel_est: 5, fuel_low: 3, fuel_high: 9 }] } };
  const h = robotDetail(meta, "B3", "heat");
  assert.match(h, /title="Auto: not known"><b>–<\/b>/); assert.doesNotMatch(h, /null|NaN|undefined/);
});
