// node tests/check_summaries.mjs DATA/dashboard DIRECTORY_WITH_GENERATED_LISTS
// Read one original event at a time. Keep the small ranking fields, names and CSV rows for the season checks.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { sortIndex, openStart, addList } from "../dashboard/js/data.js";
import { TBA, unpackScores, nickname } from "../dashboard/js/tba.js";
import { bars } from "../dashboard/js/events.js";
import { eventLine, groupLines } from "../dashboard/js/eventnames.js";
import { eventRows } from "../dashboard/js/pages.js";
import { official, withGet, RankTable } from "../dashboard/js/home.js";
import { robotRows, teamRows, table, sheetInfo, ROBOT_COLUMNS, TEAM_COLUMNS, toCsv, teamsCsv } from "../dashboard/js/datapage.js";

const [root, dir] = process.argv.slice(2);
const read = (file) => JSON.parse(readFileSync(join(root, file)));
const index = sortIndex(read("index.json")), season = read("season.json"), figs = withGet(read("season_matches.json"), index);
const list = (key) => JSON.parse(readFileSync(join(dir, key + ".json")));
const start = list("start");
assert.equal(index.generated_at, start.generated_at, "Rebuild lists for this index before comparing");
assert.equal(index.season.version, season.version);
assert.equal(index.season_matches.version, figs.version);
const summary = (name) => {
  const { version, data } = list(name);
  assert.equal(version, start.summaries[name].version);
  return data;
};
const teams = summary("teams"), scores = unpackScores(summary("scores")), downloads = summary("data");
const ids = new Set(season.match_ids), before = {}, names = new Map(), robots = [], lines = [], after = [];
const all = new Set(Object.keys(index.teams));
for (const ek of Object.keys(index.events)) {
  const ev = read(index.events[ek].file), next = teams[ek], compact = scores[ek];
  assert.equal(compact.event.type, ev.event.type);
  for (const k of ["name", "short_name", "start_date", "end_date", "city", "state_prov", "country"]) assert.equal(next.event[k], ev.event[k]);
  assert.equal(compact.matches.length, ev.matches.length);
  assert.deepEqual(bars(compact.matches, ids), bars(ev.matches, ids));
  lines.push(eventLine(ek, ev.event));
  after.push(eventLine(ek, next.event));
  assert.deepEqual(downloads.events[ek].event, next.event);
  assert.deepEqual(downloads.events[ek].matches, eventRows({ index }, ek, ev).filter((r) => r.t)
    .map(({ t, label }) => [t.id, t.exported_at, label, t.tba_label ?? null]));
  assert.deepEqual(Object.keys(next.teams), Object.keys(ev.teams || {}));
  for (const [t, info] of Object.entries(ev.teams || {})) {
    all.add(t);
    for (const field of ["nickname", "city", "state_prov", "country"]) assert.equal(next.teams[t][field], info[field]);
    if (!names.has(t)) names.set(t, info.nickname || "");
  }
  const rankings = ev.rankings || {};
  before[ek] = { rankings: { count: rankings.count, teams: {} } };
  for (const [t, { rank, wins, losses, ties }] of Object.entries(rankings.teams || {})) {
    before[ek].rankings.teams[t] = { rank, wins, losses, ties };
  }
  assert.deepEqual(next.rankings.teams, before[ek].rankings.teams);
  assert.equal(next.rankings.count, rankings.count ?? null);
  robots.push(...robotRows(index, figs, ek, { [ek]: ev }));
}
for (const by of ["district", "week"]) assert.deepEqual(groupLines(lines, by), groupLines(after, by));
const ranks = new RankTable({}, null);
ranks.season = season;
TBA.events = before;
const standings = ranks.rows(), records = [...all].map((t) => official(t));
TBA.events = teams;
assert.deepEqual(ranks.rows(), standings);
assert.deepEqual([...all].map((t) => official(t)), records);
for (const t of all) assert.equal(nickname(t), names.get(t) || "");

// Original CSV quoting and line endings.
const text = (v) => typeof v === "string" && /^[=+\-@\t\r]/.test(v) ? "'" + v : v;
const cell = (v) => /[",\r\n]/.test(v) ? '"' + String(v).replaceAll('"', '""') + '"' : String(v ?? "");
const csv = (head, rows) => [head, ...rows].map((r) => r.map((v) => cell(text(v))).join(",")).join("\r\n") + "\r\n";
const order = new Map(index.matches.map((m, i) => [m.id, i]));
robots.sort((a, b) => order.get(a.id) - order.get(b.id));
const current = robotRows(index, figs, "", scores);
const cached = new Map([...all].map((t) => [t, nickname(t)]));
for (const ek of ["", ...Object.keys(index.events)]) {
  const at = (r) => !ek || r.ek === ek;
  const old = [csv(...table(ROBOT_COLUMNS, robots.filter(at))), csv(...table(TEAM_COLUMNS, teamRows(season, ek, (t) => names.get(t))))];
  const partial = ek && addList(openStart(start), list(ek));
  const rows = ek ? robotRows(partial, withGet(partial.figures, partial), ek, { [ek]: scores[ek] }) : current;
  const averages = teamRows(season, ek, (t) => cached.get(t));
  const now = [toCsv(...table(ROBOT_COLUMNS, rows)), teamsCsv(averages)];
  for (const i of [0, 1]) assert.ok(Buffer.from(old[i]).equals(Buffer.from(now[i])), ek + " CSV " + i);
  assert.deepEqual(downloads.sheets[ek], JSON.parse(JSON.stringify(sheetInfo(rows, averages))));
  if (!ek) console.log("Season CSV characters", now.map((s) => s.length));
}
console.log(lines.length, "events,", all.size, "teams,", robots.length, "robot rows,", 2 * (lines.length + 1), "identical CSVs");
