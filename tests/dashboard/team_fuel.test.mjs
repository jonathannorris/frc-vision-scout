// The team's season chart, from the event list and TBA rows through to selecting one match.
import test from "node:test";
import assert from "node:assert/strict";
import { addList, openStart } from "../../dashboard/js/data.js";
import { loadFigures } from "../../dashboard/js/home.js";
import { TBA } from "../../dashboard/js/tba.js";
import { teamEvents } from "../../dashboard/js/teampage.js";
import { fuelHistory, fuelHistoryHtml, bindFuelHistory } from "../../dashboard/js/teamfuel.js";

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
  const html = fuelHistoryHtml(history);
  assert.match(html, /Fuel EPA/);
  assert.match(html, /Fuel OPR/);
  assert.match(html, /earlier seasons/);
  assert.match(html, /EPA follows the schedule/);
  assert.equal(html.match(/<circle /g).length, 2);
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
  const html = fuelHistoryHtml(history);
  assert.match(html, /<path class="opr" d="M0 100H25V97.5H50M75 62.5H100"/);
  assert.doesNotMatch(html, /out of order/);
  assert.match(html, /<path class="epa" d="M[^"]+L[^"]+M[^"]+h0"/);
  assert.equal(html.match(/<i style="left:/g).length, 3);
  assert.equal(html.match(/<circle /g).length, 4);
});

test("old lists and the whole index still show our estimates, including zero, and never use total EPA", () => {
  const ev = event("x", [0, null, 0]);
  delete ev.fuelEpa;
  const html = fuelHistoryHtml(fuelHistory([ev], "10"));
  assert.doesNotMatch(html, /NaN|undefined|Infinity|EPA|OPR/);
  assert.match(html, /Average of last 10/);
  assert.equal(fuelHistoryHtml(fuelHistory([event("x", [null])], "10")), "");
  const single = fuelHistoryHtml(fuelHistory([event("x", [null], [5])], "10"));
  assert.match(single, /Fuel EPA/);
  assert.doesNotMatch(single, /Video estimate|Fuel OPR/);
});

test("a hundred matches with two short finals events fit the axis with room for names", () => {
  const evs = [24, 23, 24, 2, 25, 2].map((n, i) => event("event" + i, Array(n).fill(5)));
  const { events, points } = fuelHistory(evs, "10");
  assert.equal(points.length, 100);
  assert.ok(points.every((p, i) => p.x > (i ? points[i - 1].x : 0) && p.x < 100));
  for (const e of events) {
    assert.ok(e.width * (375 - 32 - 38) / 100 > 35);
    assert.ok(points[e.start].x > e.left && points[e.start + e.n - 1].x < e.left + e.width);
  }
});

test("tap, hover, keys and buttons update the same numbers and accessible description", async (t) => {
  const history = await example(t);
  const listeners = {}, attrs = {}, at = { style: {} }, match = {}, buttons = [{}, {}];
  const plot = { querySelector: () => at, setAttribute: (k, v) => { attrs[k] = String(v); },
    getBoundingClientRect: () => ({ left: 25, width: 300 }), addEventListener: (k, fn) => { listeners[k] = fn; } };
  const values = ["fuel", "avg", "epa", "opr"].map((value) => ({ dataset: { value }, previousElementSibling: { textContent: value } }));
  const chart = { querySelector: (k) => k === "strong" ? match : plot, querySelectorAll: (k) => k === "button" ? buttons : values };
  bindFuelHistory({ querySelector: () => chart }, history);
  const key = (key) => listeners.keydown({ key, preventDefault() {} });
  assert.equal(attrs["aria-valuenow"], "4");
  assert.ok(buttons[1].disabled);
  listeners.pointerdown({ clientX: 120 });
  assert.match(attrs["aria-valuetext"], /Qual 2.*Not tracked.*avg 5.0.*epa 11.2.*opr -2.5/);
  listeners.pointermove({ clientX: 25 });
  assert.deepEqual(values.map((v) => v.textContent), ["5 (0 to 9)", "5.0", "0.0", "-2.5"]);
  assert.ok(buttons[0].disabled);
  key("ArrowRight"); key("ArrowRight");
  assert.match(attrs["aria-valuetext"], /Qual 4.*unavailable/);
  key("ArrowLeft");
  assert.equal(attrs["aria-valuenow"], "2");
  key("End"); buttons[0].onclick();
  assert.equal(attrs["aria-valuenow"], "3");
  key("Home"); buttons[1].onclick();
  assert.equal(at.style.left, "37.5%");
});

test("our line is the average of the last 10 counted matches, so an improving robot is not held back by its first ones", () => {
  const rows = Array.from({ length: 13 }, (_, i) => ({ key: `k${i}`, label: `Qual ${i}`, o: null, t: { id: `m${i}` } }));
  const games = rows.map((r, i) => ({ id: r.t.id, fuel: i < 3 ? 0 : 100 }));
  const avg = fuelHistory([{ ek: "2026zz", name: "x", rows, games }], "1").points.map((p) => p.avg);
  assert.deepEqual([avg[2], avg[3], avg[9], avg[12]], [0, 25, 70, 100]);
});
