// The match page's bar, the robots before the match (dashboard/js/playback.js), and the Auto tab's times line and team
// link (dashboard/js/autoview.js).
import test from "node:test"; import assert from "node:assert/strict"; import { readFileSync } from "node:fs";
import { startPlace } from "../../dashboard/js/playback.js";
import { AutoView, autoTimesLine, slotOfTeam } from "../../dashboard/js/autoview.js";
import { posFields } from "../../dashboard/js/data.js";

const read = (f) => readFileSync(new URL(`../../dashboard/${f}`, import.meta.url), "utf8");

const match = (status, { ms = 100, f0 = 100, x = 3 } = {}) => {
  const n = status.length, of = (v) => new Float32Array(n).fill(v);
  const t = { x: of(x), y: of(4), u: of(1), v: of(1), b0: of(0), b1: of(0), b2: of(0), b3: of(0), sp: of(0), status, zone: "0".repeat(n) };
  return { f0, notSeenN: 30, meta: { events: { match_start: ms }, zones: ["own_az"], robots: {} }, tracks: { R1: Object.assign(t, posFields(t)) } };
};
test("before the match a robot waits at its starting place", () => {
  const seen = match("d".repeat(60));
  for (const f of [0, 50, 99]) assert.deepEqual([startPlace(seen, "R1", f).x, startPlace(seen, "R1", f).coasted], [3, false]);
  assert.equal(startPlace(seen, "R1", 100), null, "the match is on");
  assert.equal(startPlace(match("c".repeat(20) + "d".repeat(60)), "R1", 0).coasted, true, "seen within a second: drawn as estimated");
});
test("a starting place that is not known is not drawn", () => {
  assert.equal(startPlace(match("c".repeat(60) + "d".repeat(60)), "R1", 0), null, "first seen two seconds in");
  assert.equal(startPlace(match("-".repeat(60)), "R1", 0), null, "no track");
  assert.equal(startPlace(match("d".repeat(60), { x: NaN }), "R1", 0), null, "no position");
  assert.equal(startPlace(match("d".repeat(60), { ms: 0 }), "R1", 50), null, "the tracks begin long after the match did");
});

test("the times of the picked robot in one line", () => {
  const b = [{ t0: 7.1, t1: 10.8 }, { t0: 18, t1: 20.2 }], p = { t0: 2.9, t1: 3.2, pass: true };
  assert.equal(autoTimesLine("610", {}, b), "610 scores at 7 to 11 s and 18 to 20 s.");
  assert.equal(autoTimesLine("610", {}, [...b, p]), "610 scores at 7 to 11 s and 18 to 20 s, and passes at 3 s.");
  assert.equal(autoTimesLine("610", {}, [p], 4.2), "610 passes at 7 s.");
  assert.equal(autoTimesLine("610", {}, []), "610: no scoring or passing times in auto.");
  assert.equal(autoTimesLine("610", { launches_false: true }, b), "610: no scoring or passing times in auto.");
});

test("?team= finds that team's robot, and nothing for a team that is not in the match", () => {
  const meta = { robots: { R1: { team: "4308" }, R2: { team: "610" }, B1: { team: null }, B2: {} } };
  assert.equal(slotOfTeam(meta, "610"), "R2");
  for (const t of [null, "", "61", "999", "null", "undefined"]) assert.equal(slotOfTeam(meta, t), null, String(t));
});

test("the auto timeline is not drawn while it has no size", () => {
  const was = [globalThis.document, globalThis.window, globalThis.matchMedia];
  const wrap = { clientWidth: 0 }, ctx = new Proxy({}, { get: () => () => { throw new Error("drawn"); }, set: () => true });
  globalThis.document = { getElementById: () => wrap, createElement: () => { throw new Error("drawn"); } };
  globalThis.window = { devicePixelRatio: 1 }; globalThis.matchMedia = () => ({ matches: false });
  try {
    const canvas = { style: {}, clientWidth: 0, clientHeight: 0, width: 0, height: 0, getContext: () => new Proxy({}, { get: (o, k) => (k === "setTransform" ? () => {} : ctx[k]), set: () => true }), getBoundingClientRect: () => ({ width: 0, height: 0 }) };
    const view = Object.assign(Object.create(AutoView.prototype), { scC: canvas, app: {}, frame: 0, m: { id: "x", meta: { auto: { a0: 0, a1: 600, fps: 30 }, robots: {} } } });
    view.drawScrub();
    assert.equal(view.scStatic, undefined);
  } finally { [globalThis.document, globalThis.window, globalThis.matchMedia] = was; }
});

test("the video time is gone from the bar, and every step button is still there", () => {
  const html = read("app.html"), js = read("js/playback.js") + read("js/autoview.js");
  for (const id of ["tNow", "tEnd", "aVNow"]) assert.ok(!html.includes(`id="${id}"`) && !js.includes(`"${id}"`), id);
  for (const p of ["prev", "back", "fwd", "next"]) for (const id of [`${p}Btn`, `a${p[0].toUpperCase()}${p.slice(1)}Btn`]) assert.match(html, new RegExp(`class="tbtn t-more" id="${id}"[^>]*aria-label=`), id);
  for (const id of ["moreBtn", "aMoreBtn"]) assert.match(html, new RegExp(`id="${id}"[^>]*aria-expanded="false" aria-controls="a?[tT]Steps"`), id);
});
