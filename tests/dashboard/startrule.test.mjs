// The start of a match on the 2D maps, the Auto tab and the team pages follows the 3D replay's start rule (dashboard/js/startrule.js).
import test from "node:test"; import assert from "node:assert/strict"; import fs from "node:fs";
import { loadStartRule, startRuleReady, startsFor, startsOfMeta, startsOfMatch, startLane, laneOf, noStart, filledAt, fillFor, startCounts, seenLate } from "../../dashboard/js/startrule.js";
import { autoPoints, autoWords, startUnknown } from "../../dashboard/js/autoview.js";
import { eventWords } from "../../dashboard/js/teamsummary.js";
import { byStart, autosOf, startsSay } from "../../dashboard/js/teampage.js";

const L = 16.541, W = 8.069, LINE = 4.028;
const field = { length: L, width: W, elements: [], zone_bounds: { blue_alliance_zone: [0, LINE], red_alliance_zone: [L - LINE, L] } };
const FPS = 30, N = 606, A0 = 100;
// a blue robot's path: u metres past its line at each frame
const path = (u, y, seen = 0) => { const x = [], ys = [], st = []; for (let i = 0; i < N; i += 3) { x.push(LINE + u(Math.max(i, seen))); ys.push(y); st.push(i < seen ? "c" : "d"); } return { f0: A0, step: 3, x, y: ys, status: st.join("") }; };
const robot = (p, lane, seen = 0) => ({ slot: "B1", alliance: "blue", has_track: true, detected_frac: 1, longest_gap_s: 0, first_detected_s: seen / FPS, coasted_s: seen ? [[0, seen / FPS]] : [], start: { x: p.x[0], y: p.y[0], status: p.status[0], lane }, path: p, bursts: [] });
const meta = (r) => ({ id: "t", events: { match_start: A0 }, robots: { B1: { team: 610, alliance: "blue" } }, auto: { a0: A0, a1: A0 + N, fps: FPS, robots: { B1: r } } });
const moving = robot(path((i) => 1.9 + i / FPS * 2, 2.5), "outpost_bump"), late = robot(path((i) => 2, 2.5, 90), "outpost_bump", 90), off = robot(path((i) => 0.5, 2.5), "outpost_bump"), fine = robot(path((i) => -0.5, 2.5), "outpost_bump");

test("without the rule's file everything stays as measured", async () => {
  assert.equal(startRuleReady(), false);
  assert.deepEqual(startsOfMeta(meta(moving), field), {});
  const warn = console.warn; console.warn = () => {};
  assert.equal(await loadStartRule(null, { code: () => Promise.reject(new Error("offline")) }), false);
  console.warn = warn;
  assert.equal(await loadStartRule({ team_types: { file: "t.json", version: "1" } }, { code: () => import("../../replay3d/js/start.js"), types: async () => ({ teams: { 610: { type: "tall" } } }) }), true);
});
test("under way at the first frame: a way from the line is put in front, every place of it an estimate", () => {
  const m = meta(moving), before = JSON.stringify(m), st = startsOfMeta(m, field).B1;
  assert.equal(JSON.stringify(m), before, "the data itself is not touched");
  assert.equal(st.kind, "drive"); assert.ok(st.x < LINE && st.x > LINE - 0.6); assert.equal(st.lane, "outpost_bump"); assert.ok(st.from < A0); assert.equal(st.end, A0);
  const raw = autoPoints(moving, m.auto, field), pts = autoPoints(moving, m.auto, field, false, 0, st), k = pts.length - raw.length;
  assert.ok(k > 5); assert.ok(pts.slice(0, k).every((p) => !p.d && p.t < 0)); assert.deepEqual(pts.slice(k), raw, "the measured path stays");
  assert.equal(filledAt(st, A0), null); assert.equal(filledAt(st, 0).x, st.x, "before the match it waits at its line");
  assert.equal(autoWords(moving, [], 0, st), "Start estimated at the outpost bump.");
});
test("not seen for three seconds: it waits at the line, faint, and the words say so", () => {
  const st = startsOfMeta(meta(late), field).B1;
  assert.equal(st.kind, "hidden"); assert.equal(st.end, A0 + 90); assert.equal(filledAt(st, A0 + 50).hidden, true); assert.equal(filledAt(st, A0 + 90), null);
  assert.equal(autoWords(late, [], 0, st), "Not seen for the first 3 seconds. Start estimated at the outpost bump.");
  assert.match(autoWords(late, [], 0, { ...st, lane: "hub" }), /Start estimated in front of the hub, first seen at the outpost bump\./);
});
test("standing a little off the line: moved onto it; standing at the line: as measured", () => {
  const st = startsOfMeta(meta(off), field).B1;
  assert.equal(st.kind, "line"); assert.ok(st.x < LINE - 0.4);
  assert.deepEqual(startsOfMeta(meta(fine), field), {});
  assert.equal(autoWords(fine, [], 0, undefined), "Starts at the outpost bump.");
});
test("moved onto the line, then out of view before it drove off: held faint where it was last seen", () => {
  const n = 300, src = "d".repeat(100) + "c".repeat(100) + "d".repeat(100), x = new Array(n).fill(LINE + 0.5), cRun = Array.from(src, (c) => (c === "c" ? 100 : 0)), cDepth = Array.from(src, (c, i) => (c === "c" ? i - 99 : 0));
  const m = { f0: 0, fps: FPS, notSeenN: 30, meta: { zones: [], events: {} }, tracks: { B1: { x, y: new Array(n).fill(2.5), u: x, v: x, b0: x, b1: x, b2: x, b3: x, sp: x, status: src, seenSrc: src, zone: "0".repeat(n), cRun, cDepth } } };
  const st = { kind: "line", end: n, at: (f) => ({ x: f, y: 2 }) };
  assert.equal(fillFor(m, "B1", st, 50).hidden, false);
  const q = fillFor(m, "B1", st, 150); assert.deepEqual([q.hidden, q.until, q.x], [true, 99, 99]);
  assert.equal(fillFor(m, "B1", st, 250).hidden, false);
  const ends = { ...st, end: 130 }; assert.deepEqual([fillFor(m, "B1", ends, 120).x, fillFor(m, "B1", ends, 150).x, fillFor(m, "B1", ends, 199).hidden, fillFor(m, "B1", ends, 200)], [99, 99, true, null]); assert.equal(fillFor(m, "B1", undefined, 150), null);
});
test("a start the export does not know, or a robot not seen once in auto, stays not known", () => {
  for (const s of [{ not_shown_s: 5.6 }, { other_half: true }, { status: "-" }]) { const r = { ...late, start: { ...late.start, ...s } }; assert.equal(noStart(r), true); assert.deepEqual(startsOfMeta(meta(r), field), {}); }
  const never = { ...late, first_detected_s: null };
  assert.equal(startUnknown(never), true); assert.deepEqual(startsOfMeta(meta(never), field), {});
  assert.equal(autoWords({ ...never, detected_frac: 0 }, []), "Not seen in auto, so where it started is not known.");
  assert.equal(autoWords({ ...never, detected_frac: 0 }, [{ t0: 13, t1: 14 }]), "Where it started is not known. Scoring at 13 to 14 s.");
});
test("the lanes are the exporter's", () => {
  assert.deepEqual([0.6, 2, W / 2, 6, 7.5].map((y) => laneOf(y, field)), ["depot_trench", "depot_bump", "hub", "outpost_bump", "outpost_trench"]);
  const py = fs.readFileSync(new URL("../../src/frc_vision_scout/dashboard_export.py", import.meta.url), "utf8");
  for (const k of ["outpost_trench", "outpost_bump", "hub", "depot_bump", "depot_trench"]) assert.ok(py.includes(`return "${k}"`));
  assert.equal(startLane({ start: { lane: "other" } }, null), "hub"); assert.equal(startLane(fine, { lane: "hub" }), "hub");
});
test("a team's start figures count the estimated starts, and the page says how many they are", () => {
  const metas = [moving, late, off, fine].map(meta), autos = autosOf(metas.map(() => ({ slot: "B1" })), metas, field);
  assert.deepEqual(autos.map((a) => a.st && a.st.kind), ["drive", "hidden", "line", null]);
  // the one first seen after 3 seconds is left out of the counts, and the page says so; its picture keeps the estimate
  assert.deepEqual(byStart(autos).map((s) => [s.lane, s.list.length]), [["outpost_bump", 3]]);
  assert.match(startsSay(autos), /^2 of 3 starts are estimates \(open ring\)/); assert.doesNotMatch(startsSay(autos), /another place|not known/);
  const moved = autos.map((a, i) => (i ? a : { ...a, r: { ...a.r, start: { ...a.r.start, lane: "hub" } } }));
  assert.match(startsSay(moved), /1 of them is counted at another place than where the robot was first seen\./);
  assert.match(startsSay(autos), /1 auto is left out of these counts: the robot was first seen 2 seconds or more after the start/);
  assert.match(startsSay([autos[1], autos[1]]), /^In 2 autos the start is not counted: the robot was first seen 2 seconds or more/); assert.deepEqual(byStart([autos[1]]), []);
  for (const [s, on] of [[0, true], [1.99, true], [2, false], [null, false], [undefined, true]]) assert.equal(startCounts({ has_track: true, start: { lane: "hub" }, first_detected_s: s }), on);
  assert.equal(seenLate({ has_track: true, start: { other_half: true }, first_detected_s: 5 }), false, "not known is said once");
  const words = (list) => eventWords("610", "Here", field, { starts: byStart(list), autos: list.filter((a) => startCounts(a.r)).length, left: list.filter((a) => !startCounts(a.r)).length, heat: { matches: 0 } });
  assert.match(words(autos), /3 of 3 autos<\/a> \(2 estimated, 1 more not counted\)/); assert.match(words([autos[0], autos[2], autos[0]]), /3 of 3 autos<\/a> \(estimated\)/); assert.doesNotMatch(words([autos[3], autos[3], autos[3]]), /estimated|not counted/);
  assert.equal(startsSay([autos[3]]), ""); assert.equal(startsSay([{ r: { has_track: true, start: { other_half: true } } }]), "In 1 auto the start is not known.");
});
