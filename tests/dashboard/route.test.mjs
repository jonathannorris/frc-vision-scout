// Addresses of the app: every old "#/..." form still finds its page (dashboard/js/route.js), and the same list of pages
// is used by the page and the local server.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fromHash, isAppPath, partsOf, eventsYear, PAGES } from "../../dashboard/js/route.js";

test("events follows the published default, explicit years and old links stay put", () => {
  const seasons = { default: 2026, years: { 2024: {}, 2025: {}, 2026: {}, 2027: {} } };
  const year = (path) => { const [, arg, extra] = partsOf(path); return eventsYear(arg, extra, seasons); };
  assert.equal(year("/events"), 2026);
  seasons.default = 2027;
  assert.equal(year("/events/"), 2027);
  for (const y of Object.keys(seasons.years)) {
    assert.ok(isAppPath(`/events/${y}`));
    assert.equal(year(fromHash(`#/events/${y}`)), +y);
    assert.equal(fromHash(`#/home/${y}oncmp`), `/event/${y}oncmp`);
    assert.equal(fromHash(`#/play/${y}oncmp_qm1/99`), `/match/${y}oncmp_qm1/play/99`);
  }
  for (const bad of ["2023", "2025/matches", "2025.0", "constructor", "2026%2f"]) assert.equal(year("/events/" + bad), null);
});

test("old links become the new addresses", () => {
  const cases = {
    "#/": "/events", "#/events": "/events", "#/home": "/events", "#/home/2026onwat": "/event/2026onwat",
    "#/event/2026onwat/rankings": "/event/2026onwat/rankings", "#/match/2026onwat_f1m2/play/2034": "/match/2026onwat_f1m2/play/2034",
    "#/play/2026onwat_f1m2": "/match/2026onwat_f1m2", "#/play/2026onwat_f1m2/400": "/match/2026onwat_f1m2/play/400",
    "#/robots/2026onwat_f1m2": "/match/2026onwat_f1m2/robots", "#/auto/2026onwat_f1m2/90": "/match/2026onwat_f1m2/auto/90",
    "#/teams": "/teams", "#/team/610/compare": "/team/610/compare", "#/autoteam/610": "/team/610/auto", "#/training/2026onwat": "/training/2026onwat", "#/nonsense": "/events",
  };
  for (const [from, to] of Object.entries(cases)) assert.equal(fromHash(from), to, from);
  for (const none of ["", "#", "#main", "#find"]) assert.equal(fromHash(none), null);
});

test("an old link cannot lead to another site", () => {
  for (const h of ["#//evil.example", "#/event///evil.example", "#/match/%2F%2Fevil.example"]) assert.match(fromHash(h), /^\/[a-z]/);
});

test("addresses", () => {
  assert.deepEqual(partsOf("/match/2026onwat_f1m2/play"), ["match", "2026onwat_f1m2", "play"]);
  assert.deepEqual(partsOf("/team/%"), ["team", "%"]);
  assert.ok(isAppPath("/events") && isAppPath("/team/610") && !isAppPath("/") && !isAppPath("/data/index.json") && !isAppPath("/eventsx"));
  const server = readFileSync(new URL("../../dashboard/server.py", import.meta.url), "utf8").match(/APP_PAGES = \{([^}]*)\}/)[1];
  assert.deepEqual([...server.matchAll(/"([a-z]+)"/g)].map((m) => m[1]).sort(), [...PAGES].sort());
});

test("no link in the app uses the old form", () => {
  for (const f of ["index.html", "app.html", "js/landing.js", "js/app.js", "js/events.js", "js/home.js", "js/pages.js", "js/tba.js", "js/training.js"])
    assert.doesNotMatch(readFileSync(new URL(`../../dashboard/${f}`, import.meta.url), "utf8").replace(/^\s*\/\/.*$/gm, ""), /["'`(]#\/|app\.html#/, f);
});
