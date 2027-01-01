// /teams/<year> (js/seasonteams.js): the router, the places, and what a season without tracking shows. Network and page in memory.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { App } from "../../dashboard/js/app.js";
import { SeasonTeamsView, seasonPlaces, sorted, withPlaces } from "../../dashboard/js/seasonteams.js";
import { placed, seasonTeams } from "../../dashboard/js/seasons.js";
import { stack } from "../../dashboard/js/teamlist.js";

const PLAYED = { year: 2025, events: 2, fields: ["team", "name", "place", "epa", "wins", "losses", "ties", "events", "district", "houston"], teams: [
  [254, "The Cheesy Poofs", "San Jose, California", 92.8, 42, 7, 0, 3, null, 1], [610, "Crescent <Coyotes>", "Toronto, Ontario", 70.5, 47, 20, 0, 4, "ont", 0],
  [1114, "Simbotics", "St Catharines, Ontario", 70.5, 43, 22, 1, 4, "ont", 1], [9000, "Low", "", -1.5, 0, 9, 0, 1, "fim", 0]] };
const files = {
  "lists/seasons.json": { default: 2026, years: { 2024: { events: 1 }, 2025: { events: 2, game: "REEFSCAPE" }, 2026: { events: 2, tracked: 1 }, 2027: { events: 1 } } },
  "lists/teams-2025.json": PLAYED,
  "lists/teams-2027.json": { year: 2027, fields: ["team", "name", "place", "rookie"], teams: [[610, "Crescent Coyotes", "Toronto, Ontario", 2001], [2027, "Robotic Dragons", "", 2007], [12000, "New & Keen", "Oslo, Norway", 2027]] },
  "lists/start.json": { events: {}, teams: {}, summaries: {} },
};

function setup() {
  const asked = [], nodes = {}, tabs = ["events", "teams"].map((nav) => ({ dataset: { nav } }));
  const node = (id) => nodes[id] ||= { classList: { add() {}, remove() {} }, children: [], querySelector: () => null };
  globalThis.document = { getElementById: node, querySelectorAll: (q) => (q.startsWith(".tabs") ? tabs : []) };
  globalThis.window = { scrollTo() {}, addEventListener() {}, matchMedia: () => ({ matches: true }) };
  globalThis.history = { replaceState(a, b, path) { globalThis.location.pathname = path; } };
  globalThis.fetch = async (url) => { const key = url.split("?")[0].replace("/data/", ""); asked.push(key); return { ok: !!files[key], status: files[key] ? 200 : 404, json: async () => files[key] }; };
  const app = new App(), shown = [];
  app.teamList = { place: "all", show: async (y) => shown.push(`own ${y}`) };
  app.seasonTeams = new SeasonTeamsView(app);
  app.setView = (v) => { app.view = v; };
  app.showMissing = (kind) => { shown.push(`missing ${kind}`); };
  app.failLoad = (e) => { throw e; };
  const visit = async (pathname) => { shown.length = asked.length = 0; globalThis.location = { pathname, search: "", hash: "" }; await app.route(); };
  return { app, asked, node, tabs, shown, visit };
}

test("equal EPA shares a place, in the world and in a district; no district, no place there", () => {
  const teams = withPlaces(seasonTeams(PLAYED).teams);
  assert.deepEqual(teams.map((t) => [t.team, t.world, t.inDistrict]), [["254", 1, undefined], ["610", 2, 1], ["1114", 2, 1], ["9000", 4, 1]]);
  assert.deepEqual(placed(teams.slice(2)).map((t) => t.pos), [1, 2]);
});
test("where: only what has teams, Ontario and Houston first", () => {
  const P = seasonPlaces(seasonTeams(PLAYED).teams);
  assert.deepEqual(P.map((p) => p.name), ["All events", "Ontario", "Championship", "Michigan", "Regionals"]);
  assert.deepEqual(P.map((p) => seasonTeams(PLAYED).teams.filter(p.has).length), [4, 2, 2, 1, 1]);
});
test("the table sorts both ways and keeps teams without a value last", () => {
  const teams = withPlaces(seasonTeams(PLAYED).teams), ids = (s) => sorted(teams, s).map((t) => t.team);
  assert.deepEqual(ids({ id: "inDistrict", asc: true }).at(-1), "254"); assert.deepEqual(ids({ id: "inDistrict", asc: false }).at(-1), "254");
  assert.deepEqual(ids({ id: "record", asc: false }), ["254", "610", "1114", "9000"]);
  assert.deepEqual(ids({ id: "team", asc: false }), ["9000", "1114", "610", "254"]);
});
test("a rating below zero stays inside the hill", () => {
  const rows = [{ v: 90 }, { v: 0 }, { v: -3 }], S = stack(rows, 343, 190, true);
  assert.equal(S.lo, -3);
  assert.ok(rows.every((r) => r.x > 0 && r.x < 343));
});

test("four years are seasons, every other number a team; the top bar keeps a chosen year", async () => {
  const { visit, shown, asked, tabs, app } = setup(), hrefs = () => tabs.map((a) => a.href);
  app.seasonTeams.show = async (y) => shown.push(`official ${y}`);
  await visit("/teams"); assert.deepEqual(shown, ["own 2026"]); assert.deepEqual(hrefs(), ["/events", "/teams"]);
  await visit("/teams/2026"); assert.deepEqual(shown, ["own 2026"]);
  for (const y of [2024, 2025, 2027]) {
    await visit(`/teams/${y}`); assert.deepEqual(shown, [`official ${y}`]); assert.deepEqual(hrefs(), [`/events/${y}`, `/teams/${y}`]);
    assert.ok(!asked.includes("lists/start.json"), "no match index");
  }
  app.seasonTeams.show = async () => {};
  app.ensureIndex = async () => { app.index = { teams: {}, events: {}, matches: [] }; return app.index; };
  for (const [from, to] of [["/teams/610", "/team/610"], ["/teams/2028", "/team/2028"], ["/teams/2027/matches", "/team/2027/matches"]]) { await visit(from); assert.equal(location.pathname, to); }
});

test("a season that was played: official numbers, no fuel, teams open on The Blue Alliance", async () => {
  const { visit, asked, node, app } = setup(), view = app.seasonTeams;
  view.start = async (spots) => { node("tlTable").open = true; await view.compute(spots); };
  await visit("/teams/2025");
  assert.deepEqual(asked.filter((k) => k.startsWith("lists/")), ["lists/teams-2025.json"]);   // the seasons were read before
  const html = node("view-teamlist").innerHTML, rows = node("teamsRank").innerHTML;
  assert.match(html, /href="\/teams\/2025" aria-current="page"/);
  assert.match(html, /Reefscape · 4 teams, from official results\. We haven’t tracked these matches\./);
  assert.doesNotMatch(html, /fuel|tlMeasure|undefined|CSV/i);
  assert.match(rows, /href="https:\/\/www\.thebluealliance\.com\/team\/610\/2025" target="_blank" rel="noopener"/);
  assert.match(rows, /Crescent &lt;Coyotes&gt;.*Toronto, Ontario.*70\.5.*1 <span class="dim">Ontario<\/span>.*47–20–0/);
  assert.match(rows, /−1\.5/);
  assert.match(view.facts("1114"), /43–22–1 at 4 events/);
  view.q = "simb"; assert.deepEqual(view.hits(), ["1114"]);
});

test("a season to come: who has registered, and the new ones alone", async () => {
  const { visit, node } = setup();
  await visit("/teams/2027");
  assert.match(node("view-teamlist").innerHTML, /3 teams registered so far\. The list will grow\.[\s\S]*New in 2027 \(1\)/);
  assert.doesNotMatch(node("view-teamlist").innerHTML, /EPA|fuel/);
  assert.match(node("tlNew").innerHTML, /team\/2027\/2027"[\s\S]*Robotic Dragons[\s\S]*2007/);
  node("tlFresh").onclick({ target: { closest: () => ({ dataset: { v: "1" } }) } });
  assert.match(node("tlNew").innerHTML, /New &amp; Keen[\s\S]*Oslo, Norway/);
  assert.doesNotMatch(node("tlNew").innerHTML, /Coyotes/);
});

test("the top bar's search: an icon that is only drawn, and hidden on /teams at phone width alone", () => {
  const css = readFileSync(new URL("../../dashboard/style.css", import.meta.url), "utf8"), html = readFileSync(new URL("../../dashboard/app.html", import.meta.url), "utf8");
  assert.match(html, /role="search">\s*<svg [^>]*aria-hidden="true"[^>]*>.*<\/svg>\s*<input type="search" id="q" placeholder="Team or event"/);
  const hides = css.split("\n").filter((l) => /data-view="teamlist"\] \.search/.test(l));
  assert.equal(hides.length, 1); assert.match(hides[0], /^@media \(max-width: 700px\) \{ body/);
});
