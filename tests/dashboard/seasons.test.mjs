// Exercise the same router and views as a link click, with the network and page elements in memory.
import test from "node:test";
import assert from "node:assert/strict";
import { App } from "../../dashboard/js/app.js";
import { EventsView } from "../../dashboard/js/events.js";
import { calendarEvent } from "../../dashboard/js/soonpage.js";
import { loadField, periodsOf } from "../../dashboard/js/data.js";
import { GAMES, calendarGroups, calendarLines, daysUntil } from "../../dashboard/js/seasons.js";

const district = { name: "ONT District University & College Event", short_name: "University", district: "ont", week: 0,
  start_date: "2025-03-01", end_date: "2025-03-02", city: "North Bay", state_prov: "ON", country: "Canada", event_type: 1 };
const future = { ...district, start_date: "2027-03-15", end_date: "2027-03-17", week: 1 };

test("local calendar days, including a clock change, and no countdown once play can have begun", () => {
  const now = new Date(2027, 2, 13, 23, 59);
  assert.equal(daysUntil(future.start_date, now), 2);
  const page = calendarEvent("2027aa", future, null, now);
  assert.match(page, /Not played yet.*starts in 2 days/);
  assert.match(page, /Week\u00a02/);
  assert.match(calendarEvent("2027aa", future, null, new Date(2027, 2, 14)), /starts in 1 day\./);
  assert.doesNotMatch(calendarEvent("2027aa", future, null, new Date(2027, 2, 15)), /starts in|Not played/);
});

test("weeks start at one, the next dates come first and dates outside the season stay dates", () => {
  const rows = calendarLines({ "2027aa": future, "2027bb": { ...future, week: 0, start_date: "2027-03-05", end_date: "2027-03-07" },
    "2027cc": { ...future, week: 1, start_date: "2027-03-13" }, "2026iscmp": { ...district, district: "isr", week: 18 } }, new Date(2027, 2, 12));
  assert.deepEqual(calendarGroups(rows, "week").map(([h, l]) => [h, l.map((e) => e.key)]),
    [["Week 2", ["2027cc", "2027aa"]], ["Other events", ["2026iscmp"]], ["Week 1", ["2027bb"]]]);
  assert.equal(calendarGroups(rows, "district")[0][0], "Ontario");
  assert.equal(rows.at(-1).week, null);
  assert.equal(calendarLines({ "2025foo": { ...district, district: "chs" } })[0].district, "Chesapeake");
});

test("seasons without scoring have no published field, and never use the 2026 shifts", async () => {
  for (const y of [2024, 2025]) {
    assert.equal(GAMES[y].field, null);
    assert.equal(await loadField(y), null);
    assert.deepEqual(periodsOf({ event_key: y + "oncmp" }), ["auto", "teleop"]);
  }
  assert.deepEqual(periodsOf({ id: "2027aa_qm1" }), []);
  assert.equal(periodsOf({ id: "2026aa_qm1" }).at(-1), "shift6");
});

test("open an archive, an event, the default, and an old tracked link without mixing seasons", async () => {
  const files = {
    "lists/seasons.json": { default: 2026, years: { 2024: { events: 1 }, 2025: { events: 1, game: "REEFSCAPE" }, 2026: { events: 2, tracked: 1 }, 2027: { events: 1 } } },
    "lists/season-2025.json": { "2025aa": district },
    "lists/season-2026.json": { "2026aa": { ...district, tracked: true }, "2026bb": { ...district, name: "Test <event>" } },
    "lists/start.json": { events: { "2026aa": { ...district, n: 1, list: { file: "lists/2026aa.json", version: "v" } } }, teams: {},
      season: { file: "season.json", version: "1" } },
    "lists/2026aa.json": { event: "2026aa", version: "v", matches: [{ id: "2026aa_qm1", event_key: "2026aa" }] },
    "season.json": { version: "1", season: { matches: 1, teams: 6 }, events: { "2026aa": { matches: 1 } }, teams: Object.fromEntries([1, 2, 3, 4, 5, 6].map((t) => [t, { season: {}, events: { "2026aa": {} } }])), match_ids: ["2026aa_qm1"] },
  };
  const asked = [], nodes = {}, node = (id) => nodes[id] ||= { classList: { add() {}, remove() {} }, querySelector() { return null; } };
  globalThis.document = { getElementById: node, querySelectorAll: () => [] };
  globalThis.window = { scrollTo() {}, matchMedia: () => ({ matches: true }) };
  globalThis.fetch = async (url) => {
    const key = url.split("?")[0].slice(6);
    asked.push(key);
    return { ok: !!files[key], status: files[key] ? 200 : 404, json: async () => files[key] };
  };
  const app = new App();
  app.eventsView = new EventsView(app);
  app.setView = (v) => { app.view = v; };
  app.showMissing = (kind) => { app.view = "missing-" + kind; };
  app.failLoad = (e) => { throw e; };
  const visit = async (pathname) => { globalThis.location = { pathname, hash: "" }; await app.route(); };
  await visit("/events/2025");
  assert.deepEqual(asked, ["lists/seasons.json", "lists/season-2025.json"]);
  assert.match(node("evsYears").innerHTML, /href="\/events\/2025" aria-current="page"/);
  assert.match(node("evsList").innerHTML, /University &amp; College.*Mar 1–2.*North Bay, ON/);
  assert.match(node("eventsBody").innerHTML, /Reefscape.*haven’t tracked/);
  assert.doesNotMatch(node("eventsBody").innerHTML, /fuel|queue|svg/);
  await visit("/event/2025aa/rankings");
  const html = node("view-event").innerHTML;
  for (const s of ["University &amp; College", "North Bay, ON", "2025", "Ontario", "Week\u00a01", "haven’t tracked", "/events/2025", "thebluealliance.com/event/2025aa"]) assert.ok(html.includes(s), s);
  assert.doesNotMatch(html, /subtabs|class="error"|Scouting|undefined/);
  await visit("/event/2025zz");
  assert.equal(app.view, "missing-event");
  await visit("/events/2025/no");
  assert.equal(app.view, "missing-page");
  assert.ok(!asked.includes("lists/start.json"));
  await visit("/events");
  assert.match(node("evsYears").innerHTML, /href="\/events\/2026" aria-current/);
  assert.match(node("evsList").innerHTML, /2026aa.*svg/);
  assert.doesNotMatch(node("evsList").innerHTML, /2026bb|2025aa/);
  assert.match(node("eventsBody").innerHTML, /<details class="evs-extra"><summary>1 event without tracking/);
  assert.match(node("evsOther").innerHTML, /2026bb.*Test &lt;event&gt;/);
  assert.doesNotMatch(node("evsOther").innerHTML, /2026aa|<svg/);
  app.eventView = { show: (ek, tab) => { assert.deepEqual([ek, tab], ["2026aa", "matches"]); } };
  await visit("/event/2026aa/matches");
  assert.ok(app.matchById.has("2026aa_qm1"));
  assert.ok(!asked.some((k) => /2024|2027|event-search|field|frames/.test(k)));
});

test("queue status is separate from match data and the queue's words are escaped", () => {
  const status = calendarEvent("2026bb", district, { stage: "waiting", at: 1, ahead: 0, why: "Test <entry>" }, new Date(2026, 10, 1));
  assert.match(status, /in the processing queue.*&lt;entry&gt;.*first in line/);
  assert.match(status, /href="\/queue"/);
  assert.doesNotMatch(status, /<entry>|subtabs/);
});
