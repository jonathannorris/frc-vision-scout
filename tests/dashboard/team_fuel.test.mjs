// The team's season chart, from the event list and TBA rows through to selecting one match.
import test from "node:test";
import assert from "node:assert/strict";
import { addList, openStart } from "../../dashboard/js/data.js";
import { loadFigures } from "../../dashboard/js/home.js";
import { TBA } from "../../dashboard/js/tba.js";
import { teamEvents } from "../../dashboard/js/teampage.js";
import { fuelHistory, fuelChartHtml, fuelRatingsHtml, fuelLinesSay, bindFuelChart } from "../../dashboard/js/teamfuel.js";

const side = (team, score = 50) => ({ teams: [team], surrogates: [], score });
const official = (i, time = i) => ({ key: "2026aa_qm" + i, label: "Qual " + i, time, red: side(10), blue: side(20) });
const tracked = (i) => ({ id: "2026aa_video" + i, tba_match_key: official(i).key, event_key: "2026aa", teams: { B2: "10" } });
const list = {
  event: "2026aa", matches: [tracked(1), tracked(3), tracked(4)],
  figures: { fields: ["fuel", "fuel_lo", "fuel_hi"], slots: ["B2"], matches: {
    "2026aa_video1": { s: [[5, 0, 9]] }, "2026aa_video3": { s: [[35, 29, 42]] }, "2026aa_video4": { s: [[900, 800, 999]], doubt: ["B2"] },
  } },
  fuel_epa: { "2026aa_qm1": { 10: 0, 20: 55 }, "2026aa_qm2": { 10: 11.15 }, "2026aa_qm3": { 10: 20 }, "2026aa_qm4": { 10: 18 } },
};

async function example(t) {
  const before = TBA.events;
  t.after(() => { TBA.events = before; });
  TBA.events = { "2026aa": { teams: { 10: {} }, event: { name: "Test" },
    coprs: { 10: { points: 500, fuel_total: -2.5 } },
    matches: [official(1), official(2), official(3, 5), official(4), { ...official(5), red: side(10, null) }] } };
  const index = openStart({ events: { "2026aa": {} }, teams: { 10: [3, 0] }, season_matches: { version: "v" } });
  addList(index, list);
  const app = { index, matchById: index.byId }, figs = await loadFigures(index);
  return fuelHistory(teamEvents(app, "10", figs), "10");
}

test("official play times, match keys and team numbers join to our own slots, leaving gaps out of the average", async (t) => {
  const history = await example(t);
  assert.deepEqual(history.points.map((p) => [p.label, p.fuel, p.avg, p.epa, p.opr]), [
    ["Qual 1", 5, 5, 0, -2.5], ["Qual 2", null, 5, 11.15, -2.5], ["Qual 4", null, 5, 18, -2.5], ["Qual 3", 35, 20, 20, -2.5],
  ]);
  const html = fuelChartHtml(history), say = fuelLinesSay(history);
  assert.match(html, /Fuel EPA/);
  assert.match(html, /Fuel OPR/);
  assert.match(say, /earlier seasons/);
  assert.match(say, /EPA follows the schedule/);
  assert.equal(html.match(/<rect class="ba"/g).length, 2);
  for (const h of html.matchAll(/height="([^"]+)%"/g)) assert.ok(+h[1] >= 0);
  assert.equal(html.match(/<line /g).length, 2);
  assert.match(html, /<path class="opr" d="M0 [\d.]+H100"/);
  assert.doesNotMatch(html, /NaN|Infinity|undefined/);
});

function event(ek, fuels, ratings = []) {
  const rows = fuels.map((fuel, i) => ({ key: ek + "_" + i, label: "Match " + (i + 1), o: official(i), t: fuel == null ? null : { id: i } }));
  const games = fuels.flatMap((fuel, id) => fuel == null ? [] : [{ id, fuel }]);
  const fuelEpa = Object.fromEntries(ratings.map((v, i) => [rows[i].key, { 10: v }]));
  return { ek, name: ek, rows, games, fuelEpa };
}

test("only one horizontal OPR per event, no diagonal joins or invented ratings in gaps", (t) => {
  const before = TBA.events;
  t.after(() => { TBA.events = before; });
  const opr = (fuel_total) => ({ coprs: { 10: { fuel_total } } });
  TBA.events = { a: opr(0), b: opr(10), d: opr(150) };
  const history = fuelHistory([event("a", [5, null], [4, 7]), event("b", [400, null]), event("c", [null, null], [9]), event("d", [0, 15])], "10");
  assert.deepEqual(history.points.map((p) => p.avg), [5, 5, 202.5, 202.5, 202.5, 202.5, 135, 105]);
  const html = fuelChartHtml(history);
  assert.match(html, /<path class="opr" d="M0 100H25V97.5H50M75 62.5H100"/);
  assert.doesNotMatch(fuelLinesSay(history), /out of order/);
  assert.match(html, /<path class="epa" d="M[^"]+L[^"]+M[^"]+h0"/);
  assert.equal(html.match(/<i style="left:/g).length, 3);
  assert.equal(html.match(/<rect class="ba"/g).length, 4);
});

test("old lists and the whole index still show our estimates, including zero, and never use total EPA", () => {
  const ev = event("x", [0, null, 0]);
  delete ev.fuelEpa;
  const old = fuelHistory([ev], "10"), html = fuelChartHtml(old) + fuelLinesSay(old);
  assert.doesNotMatch(html, /NaN|undefined|Infinity|EPA|OPR/);
  assert.match(html, /Average of last 10/);
  assert.equal(fuelRatingsHtml(fuelHistory([event("x", [null])], "10")), "");
  const single = fuelRatingsHtml(fuelHistory([event("x", [null], [5])], "10"));
  assert.match(single, /Fuel EPA/);
  assert.doesNotMatch(single, /In the playoffs|Average of last|Fuel OPR|<rect/);
});

test("a hundred matches with two short finals events fit the axis with room for names", () => {
  const evs = [24, 23, 24, 2, 25, 2].map((n, i) => event("event" + i, Array(n).fill(5)));
  const { events, points, total } = fuelHistory(evs, "10");
  assert.equal(points.length, 100);
  assert.ok(points.every((p, i) => p.x > (i ? points[i - 1].x : 0) && p.x < 100));
  for (const e of events) {
    assert.ok(e.width * total * 12 / 100 >= 59); // px: a match is at least 12 wide, the chart scrolls
    assert.ok(points[e.start].x > e.left && points[e.start + e.n - 1].x < e.left + e.width);
  }
});

// a stand-in for the chart's page; wide: what the matches take, in a box of 300
function page(wide) {
  const listeners = {}, attrs = {}, at = { style: {} }, read = { get textContent() { return this.innerHTML.replace(/<[^>]*>/g, ""); } }, classes = {}, key = {}, box = { scrollWidth: wide, clientWidth: 300 };
  const plot = { style: {}, offsetWidth: wide, querySelector: () => at, setAttribute: (k, v) => { attrs[k] = String(v); }, getBoundingClientRect: () => ({ left: 25, width: wide }), addEventListener: (k, fn) => { listeners[k] = fn; } };
  const values = ["avg", "epa", "opr"].map((value) => ({ dataset: { value } })), parts = { ".tf-plot": plot, ".tf-scroll": box, ".ec-read": read, ".tf-key": key };
  const chart = { querySelector: (k) => parts[k], querySelectorAll: () => values, classList: { toggle: (k, v) => { classes[k] = v; } } };
  return { root: { querySelector: () => chart }, listeners, attrs, at, read, values, classes, key, box };
}

test("tap, hover and keys choose a match, say it and pass it on", async (t) => {
  const history = await example(t), P = page(300), got = [];
  bindFuelChart(P.root, history, { onPick: (p, mouse) => got.push([p.label, p.id, mouse]) });
  const key = (key) => P.listeners.keydown({ key, preventDefault() {} });
  assert.equal(P.attrs["aria-valuenow"], "4");
  P.listeners.click({ type: "click", pointerType: "touch", clientX: 120 });
  assert.match(P.attrs["aria-valuetext"], /Qual 2: not tracked.*last 10 5\. Fuel EPA 11\. Fuel OPR -2\.5/);
  P.listeners.pointermove({ type: "pointermove", pointerType: "mouse", clientX: 25 });
  assert.match(P.read.innerHTML, /^<a href="\/match\/2026aa_video1">Test, Qual 1<\/a>: <b>5<\/b> fuel <span class="dim">\(0 to 9\)<\/span>/);
  assert.deepEqual(P.values.map((v) => v.textContent), ["5", "0", "-2.5"]);
  key("ArrowLeft"); // already at the first
  key("ArrowRight"); key("ArrowRight");
  assert.match(P.attrs["aria-valuetext"], /Qual 4: fuel not counted/);
  key("End"); key("Home");
  assert.deepEqual(got, [["Qual 2", undefined, false], ["Qual 1", "2026aa_video1", true], ["Qual 2", undefined, false], ["Qual 4", "2026aa_video4", false], ["Qual 3", "2026aa_video3", false], ["Qual 1", "2026aa_video1", false]]);
  assert.equal(P.at.style.left, "12.5%");
});

test("where the chart scrolls a touch that drags picks nothing, a tap does; the chosen match is kept in view", async (t) => {
  const history = await example(t), P = page(900), got = [];
  bindFuelChart(P.root, history, { onPick: (p) => got.push(p.label), sel: "2026aa_video4" });
  assert.match(P.read.textContent, /Qual 4/); assert.equal(P.box.scrollLeft, 412.5);
  const at = { pointerType: "touch", clientX: 30 };
  P.listeners.pointermove({ type: "pointermove", ...at });
  assert.deepEqual(got, []);
  P.listeners.click({ type: "click", ...at });
  assert.deepEqual(got, ["Qual 1"]);
});

test("a line's button hides it, and it stays hidden when the chart is drawn again", async (t) => {
  const history = await example(t), P = page(300), on = {};
  assert.equal(fuelChartHtml(history, on).match(/aria-pressed="true"/g).length, 3);
  bindFuelChart(P.root, history, { on });
  const b = { dataset: { line: "epa" }, pressed: "true", getAttribute() { return this.pressed; }, setAttribute(k, v) { this.pressed = v; } };
  P.key.onclick({ target: { closest: () => b } });
  assert.deepEqual([on, b.pressed, P.classes], [{ epa: false }, "false", { "no-epa": true }]);
  assert.match(fuelChartHtml(history, on), /class="tf no-epa"[\s\S]*data-line="epa" aria-label="Fuel EPA" aria-pressed="false"/);
});

test("our line is the average of the last 10 counted matches, so an improving robot is not held back by its first ones", () => {
  const rows = Array.from({ length: 13 }, (_, i) => ({ key: `k${i}`, label: `Qual ${i}`, o: null, t: { id: `m${i}` } }));
  const games = rows.map((r, i) => ({ id: r.t.id, fuel: i < 3 ? 0 : 100 }));
  const avg = fuelHistory([{ ek: "2026zz", name: "x", rows, games }], "1").points.map((p) => p.avg);
  assert.deepEqual([avg[2], avg[3], avg[9], avg[12]], [0, 25, 70, 100]);
});
