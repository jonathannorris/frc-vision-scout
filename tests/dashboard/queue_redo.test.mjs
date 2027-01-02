// While every event is gone through again (queue.json `redo`): the order, the words, the search, and that all of it is gone when it is done.
import test from "node:test"; import assert from "node:assert/strict";
import { readQueue, redoEvent, redoGroups, redoOf, redoSay, REDO_SAY } from "../../dashboard/js/queue.js";
import { foundHtml, redoHead, redoLists } from "../../dashboard/js/queuepage.js";
import { pageOf } from "../../hosting/src/markdown.js";

const ev = (event, group, stage, matches, done = 0, more = {}) => ({ event, name: `Name of ${event}`, group, matches, stage, done, ...more });
const EVENTS = [ev("2026on1", "Ontario", "live", 10, 10, { at: "2027-01-02T10:00-05:00" }), ev("2026on2", "Ontario", "live", 20, 20, { at: "2027-01-02T12:00-05:00" }), ev("2026on3", "Ontario", "checks", 30, 30), ev("2026on4", "Ontario", "redoing", 40, 15),
  ev("2026on5", "Ontario", "waiting", 50), ev("2026ho1", "Championship", "waiting", 60), ev("2026zz1", "The other events", "waiting", 1)];
const raw = (events, more = {}) => ({ updated: "2027-01-02T12:30-05:00", queue: [{ event: "2026sccha", name: "Charleston", stage: "hold" }], redo: { started: "2027-01-02", matches: 211, done: 75, live: 30, events_live: 2, events, ...more } });
const q = readQueue(raw(EVENTS)), r = q.redo, index = { events: Object.fromEntries(EVENTS.map((e) => [e.event, { name: e.name }])), teams: { 610: [{ match: "2026ho1_qm1" }, { match: "2026on1_qm1" }, { match: "2026ho1_qm2" }] } };

test("no redo: missing, broken, empty, or every event live", () => {
  for (const redo of [undefined, null, 5, {}, { events: "x" }, { events: [] }, { events: [null, { event: "<b>" }] }, { events: EVENTS.slice(0, 2) }]) assert.equal(readQueue({ queue: [], redo }).redo, null);
  assert.equal(redoOf(null, "2026on1"), null); assert.equal(redoOf(readQueue({ queue: [] }), "2026on1"), null);
  const odd = readQueue({ queue: [], redo: { events: [{ event: "2026aa", stage: "constructor", done: 9 }] } }).redo; assert.deepEqual([odd.line[0].stage, odd.line[0].done, odd.line[0].name], ["waiting", 0, "2026aa"]);
});

test("the order of the file: under way, then the line with places and what comes before, then live with the newest first", () => {
  assert.deepEqual(r.now.map((e) => e.key), ["2026on3", "2026on4"]); assert.deepEqual(r.line.map((e) => [e.key, e.at, e.ahead, e.matchesAhead]), [["2026on5", 1, 2, 25], ["2026ho1", 2, 3, 75], ["2026zz1", 3, 4, 135]]);
  assert.deepEqual(r.live.map((e) => e.key), ["2026on2", "2026on1"]); assert.deepEqual(redoGroups(r.line).map(([g, l]) => [g, l.length]), [["Ontario", 1], ["Championship", 1], ["The other events", 1]]);
});

test("the page: counts, groups with the first one open, one match is a match", () => {
  const head = redoHead(r), lists = redoLists(r, [{ key: "2026sccha", name: "Charleston", stage: "hold", why: "Too narrow" }]);
  assert.match(head, /<b>2<\/b> of 7 events have their new version live/); assert.match(head, /75 of 211 matches processed again/); assert.match(lists, /15 of 40 matches done/); assert.match(lists, /30 matches, in the last checks/); assert.match(lists, />1 match</);
  assert.equal((lists.match(/<details/g) || []).length, 3); assert.equal((lists.match(/ open>/g) || []).length, 1); assert.match(lists, /Not on the site yet[\s\S]*Too narrow\./);
  assert.doesNotMatch(`${head}${lists}`, /undefined|NaN|hours from|tomorrow|\bdays?\b/); assert.equal(REDO_SAY.split(/\. /).length, 2);
});

test("a long group is cut and says how long it is", () => {
  const long = readQueue(raw(Array.from({ length: 30 }, (_, i) => ev(`2026aa${i}`, "The other events", "waiting", 5)))).redo, html = redoLists(long, []);
  assert.equal((html.match(/class="n"/g) || []).length, 20); assert.match(html, /Show all 30/); assert.doesNotMatch(html, /Not on the site yet|processed again now|New versions/);
});

test("the search answers with the turn of an event, and with every event of a team", () => {
  const team = foundHtml("610", [], index, r); assert.ok(team.indexOf("2026on1") < team.indexOf("2026ho1")); assert.match(team, /Its new version went live/); assert.match(team, /It is 2nd in line to be processed again\. 75 matches come before it\./); assert.match(team, /href="\/team\/610"/);
  assert.match(foundHtml("2026on4", [], index, r), /being processed again now: 15 of 40 matches done\./); assert.match(foundHtml("2026on3", [], index, r), /last checks/);
  assert.doesNotMatch(foundHtml("610", [], index), /again|new version/); assert.equal(redoSay({ stage: "waiting", at: 1, ahead: 0, matchesAhead: 0 }), "It is next in line to be processed again.");
  assert.equal(redoSay({ stage: "waiting", at: 1, ahead: 1, matchesAhead: 1 }), "It is next in line to be processed again. 1 match comes before it."); assert.match(redoSay({ stage: "waiting", at: 4, ahead: 3, matchesAhead: 222 }), /4th in line.* About 220 matches/);
  assert.deepEqual(r.events.slice(1, 5).map(redoEvent), ["", "This event is being processed again, so some numbers can change.", "This event is being processed again, so some numbers can change.", "This event will be processed again, so some numbers can change."]); assert.equal(redoEvent(null), "");
});

test("the markdown twin says the same", async () => {
  const x = (file) => ({ site: "https://s", index: JSON.stringify(index), read: async (k) => (k === "queue.json" ? JSON.stringify(file) : null) });
  const on = await pageOf("/queue")(x(raw(EVENTS))), off = await pageOf("/queue")(x(raw(EVENTS.slice(0, 2))));
  assert.match(on, /2 of 7 events have their new version live; 75 of 211 matches processed again/); assert.match(on, /### Championship/); assert.match(on, /2027-01-02 17:00 UTC/); assert.match(on, /Charleston\]/); assert.doesNotMatch(on, /undefined|NaN/); assert.doesNotMatch(off, /new version live|again/i);
});
