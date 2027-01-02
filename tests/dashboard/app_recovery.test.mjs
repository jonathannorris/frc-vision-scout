// Start the real app with a small page, browser storage and data files, all local.
import test from "node:test";
import assert from "node:assert/strict";
import { Playback } from "../../dashboard/js/playback.js";
import { AutoView } from "../../dashboard/js/autoview.js";
import { loadTba, TBA } from "../../dashboard/js/tba.js";
import { loadFigures } from "../../dashboard/js/home.js";

function browser(t, saved) {
  const elements = {}, listeners = {};
  const element = () => ({
    dataset: {}, classList: Object.assign(new Set(), { remove(k) { this.delete(k); }, toggle() {} }),
    addEventListener() {}, setAttribute() {}, querySelectorAll: () => [], querySelector: () => null,
    appendChild() {}, append(...items) { this.children = items; },
  });
  const get = (id) => elements[id] ||= element();
  globalThis.document = { ...element(), body: element(), getElementById: get, createElement: element };
  globalThis.localStorage = { getItem: (k) => saved[k] ?? null, setItem: (k, v) => { saved[k] = v; } };
  globalThis.window = { localStorage, scrollTo() {}, addEventListener(k, f) { listeners[k] = f; } };
  globalThis.location = { hostname: "frcscout.app", pathname: "/event/2026aa/matches", hash: "", search: "" };
  globalThis.ResizeObserver = class { observe() {} };
  globalThis.requestAnimationFrame = () => {};
  t.mock.method(globalThis, "setInterval", () => {});
  return { get, listeners };
}

test("damaged settings default individually in Playback and Auto, valid choices survive a reload", (t) => {
  const saved = { "frcdash.layers": '{"trails":false,"boxes":0,"flights":"true","other":true,"__proto__":{"boxes":false}}',
    "frcdash.crop": "0", "frcdash.overlayOn": '"false"', "frcdash.autoCrop": "null", "frcdash.autoLoop": "[]" };
  browser(t, saved);
  for (const value of ["{", "{}", "true", "1", "null", '"R1"', '["B1","R4"]', '[["R1"]]']) {
    saved["frcdash.hiddenSlots"] = value;
    const pb = new Playback({});
    assert.deepEqual([...pb.hidden], [], value);
    assert.deepEqual(pb.layers, { boxes: true, trails: false, labels: true, shooting: true, flights: false });
    const av = new AutoView({ pb });
    assert.deepEqual([pb.crop, pb.overlayOn, av.crop, av.overlayOn, av.loopOn], [true, false, true, false, false]);
  }
  for (const value of ['"0.6"', "[0.6]", "0.05", "0.95", '{"toString":null}']) {
    saved["frcdash.playSplit"] = value;
    assert.equal(Playback.prototype.loadSplit(), null);
  }
  const first = new Playback({});
  first.toggleSlot("B3"); first.toggleSlot("R2");
  Object.assign(saved, { "frcdash.crop": "false", "frcdash.overlayOn": "true", "frcdash.autoCrop": "false", "frcdash.autoLoop": "true", "frcdash.playSplit": "0.6" });
  const pb = new Playback({}), av = new AutoView({ pb });
  assert.deepEqual([...pb.hidden], ["B3", "R2"]);
  assert.deepEqual([pb.crop, pb.overlayOn, av.crop, av.overlayOn, av.loopOn, pb.loadSplit()], [false, true, false, true, true, 0.6]);
});

const index = { events: { "2026aa": { file: "tba/2026aa.json", name: "From index" } }, teams: {}, matches: [{ id: "2026aa_qm1", event_key: "2026aa" }],
  season_matches: { file: "season_matches.json", version: "v" } };
const ok = (d) => ({ ok: true, json: async () => d }), down = { ok: false, status: 503 };
const tick = () => new Promise(setImmediate);

test("an unexpected startup failure replaces Loading with a working Reload button", async (t) => {
  const { get } = browser(t, {});
  get("error").classList.add("hidden");
  globalThis.fetch = async (u) => u.endsWith("field.json") ? ok({}) : u.endsWith("index.json") ? ok(index) : down;
  const log = t.mock.method(console, "error", () => {});
  globalThis.ResizeObserver = class { constructor() { throw new Error("cannot observe"); } };
  await import("../../dashboard/js/app.js?broken");
  await tick();
  assert.match(log.mock.calls[0].arguments[0].message, /cannot observe/);
  assert.ok(get("loading").classList.has("hidden") && !get("error").classList.has("hidden"));
  assert.match(get("error").textContent, /could not start/);
  const button = get("error").children.at(-1);
  assert.equal(button.textContent, "Reload");
  location.reload = t.mock.fn();
  button.onclick();
  assert.equal(location.reload.mock.callCount(), 1);
});

test("coming online retries only missing files once and updates the open event", async (t) => {
  const { get, listeners } = browser(t, { "frcdash.hiddenSlots": "{}", "frcdash.fieldView": "true", "frcdash.autoFieldView": '"3d"',
    eventsGroup: "week", eventsGroupOpen: '{"district":true,"week":["Week 2",1]}', "frc.training.review.v1": "[]" });
  const asked = [];
  let results = false, figures = false, calendar = false, manifest = false;
  const calendars = [];
  t.mock.method(console, "warn", () => {});
  globalThis.fetch = async (u) => {
    const path = new URL(u).pathname;
    if (path.endsWith("field.json")) return ok({});
    if (path.endsWith("start.json") || path.endsWith("queue.json")) return down; // the page does without them
    if (path.endsWith("index.json")) return ok(index);
    if (path.includes("/lists/")) {
      calendars.push(path);
      if (path.endsWith("/seasons.json")) return !manifest ? down : ok({ default: 2026, years: { 2026: { tracked: true, events: 1 } } });
      return calendar ? ok({}) : down;
    }
    asked.push(path);
    if (path.includes("/tba/")) return results ? ok({ event: { name: "Official name" }, matches: [] }) : down;
    return figures ? ok({ version: "v" }) : down;
  };
  await import("../../dashboard/js/app.js?recover");
  await tick();
  const app = window.__frcDashboard;
  assert.deepEqual([app.field3d.want, app.av.fv.want, app.training.marks.list()], ["3d", "3d", []]);
  assert.deepEqual(calendars, ["/br/lists/seasons.json", "/lists/seasons.json"]);
  assert.equal(app.missingCalendar, true);
  manifest = true;
  assert.match(get("view-event").innerHTML, /From index/);
  assert.deepEqual(asked, ["/br/tba/2026aa.json", "/tba/2026aa.json", "/br/season_matches.json", "/season_matches.json"]);
  await Promise.all([listeners.online(), listeners.online()]);
  await tick();
  assert.equal(app.missingCalendar, false);
  assert.equal(asked.length, 8); // still down: no loop
  results = true;
  await Promise.all([listeners.online(), listeners.online()]);
  assert.match(get("view-event").innerHTML, /Official name/);
  figures = true;
  await listeners.online();
  assert.deepEqual(asked.slice(8), ["/br/tba/2026aa.json", "/br/season_matches.json", "/season_matches.json", "/br/season_matches.json"]);
  assert.equal((await loadFigures(index)).version, "v");
  const turn = app.turn;
  await listeners.online();
  assert.equal(app.turn, turn);
  assert.equal(asked.length, 12);
  location.pathname = "/events/2026";
  t.mock.method(console, "error", () => {});
  await app.route();
  assert.equal(app.missingCalendar, true);
  calendar = true;
  await Promise.all([listeners.online(), listeners.online()]);
  assert.deepEqual(calendars.slice(2), ["/br/lists/seasons.json", "/br/lists/season-2026.json", "/lists/season-2026.json", "/br/lists/season-2026.json"]);
  assert.deepEqual([app.eventsView.by, app.eventsView.opened], ["week", { week: ["Week 2"] }]);
  localStorage.setItem("eventsGroup", "broken"); // the default, by week
  localStorage.setItem("eventsGroupOpen", '{"district":[1,null],"week":true}');
  await app.route();
  assert.deepEqual([app.eventsView.by, app.eventsView.opened], ["week", {}]);
  assert.equal(asked.length, 12);
  app.index.events["2026zz"] = { file: "tba/2026zz.json", n: 1 };
  app.index.matches.push({ event_key: "2026zz", id: "2026zz_qm1" });
  results = false;
  await app.route();
  assert.equal(app.missingTba, true);
  results = true;
  await Promise.all([listeners.online(), listeners.online()]);
  assert.equal(app.missingTba, false);
  assert.deepEqual(asked.slice(12), ["/br/tba/2026zz.json", "/tba/2026zz.json", "/br/tba/2026zz.json"]);
});

test("visits during the connection waits share one load, a later visit retries only failures", async (t) => {
  globalThis.location = { hostname: "localhost" };
  const { loadFigures: figures } = await import("../../dashboard/js/home.js?visits");
  const data = { ...index, events: { "2026cc": { file: "tba/cc.json" }, "2026dd": { file: "tba/dd.json" } } };
  const asked = [], waits = [];
  let up = false;
  t.mock.method(console, "warn", () => {});
  t.mock.method(globalThis, "setTimeout", (resolve, ms) => waits.push({ resolve, ms }));
  globalThis.fetch = async (u) => {
    asked.push(u);
    if (!up && !u.endsWith("dd.json")) throw new TypeError("offline");
    return ok({ version: "v" });
  };
  const visit = () => Promise.all([loadTba(data), figures(data)]);
  const first = visit();
  await tick();
  const second = visit();
  for (const ms of [500, 2000]) {
    assert.deepEqual(waits.map((w) => w.ms), [ms, ms]);
    for (const w of waits.splice(0)) w.resolve();
    await tick();
  }
  assert.equal((await first)[1], null);
  assert.equal((await second)[1], null);
  assert.equal(asked.length, 7);
  up = true;
  const [[, a], [, b]] = await Promise.all([visit(), visit()]);
  assert.ok(TBA.events["2026cc"] && a && a === b);
  await visit();
  assert.deepEqual(asked.slice(7), ["/data/tba/cc.json", "/data/season_matches.json?v=v"]);
});
