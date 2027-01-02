// Markdown versions of the pages, for requests that ask for them (Accept: text/markdown). README.md, "Markdown pages".
//
// A browser's page views never come here: a URL rewrite rule on the zone sends only requests whose Accept names text/markdown to
// /_md/<the page's path>, and the Worker answers those (wrangler.jsonc: assets.run_worker_first). The text is made from the same
// published JSON as the pages, with the pages' own rules where they can be had without a browser (dashboard/js/).
//
// CPU: the free plan allows 10 ms a request, and parsing index.json, season.json and season_matches.json (2 to 3 MB each) takes more than that. So
// they are read as text and only the entries a page needs are cut out and parsed (pick, below).
import { SLOTS, attemptsOf, doubtShort, doubtWhy, absentWhy, ftNum, isAbsent, isDoubtful, scoutRow, summaryRow, teamText, throwsNote, toFt } from "../../dashboard/js/data.js";
import { districtName, eventLine, groupLines, isOff, officialName, placeOf, listed, seasonWeek, whenOf } from "../../dashboard/js/eventnames.js";
import { bumperNotes, isOffseason, isUnofficialTeam, NOT_OFFICIAL, OFFSEASON } from "../../dashboard/js/offseason.js";
import { GAMES, calendarGroups, calendarLines, daysUntil, eventDetails, placed, seasonTeams } from "../../dashboard/js/seasons.js";
import { eventsYear } from "../../dashboard/js/route.js";
import { teamGames, nth } from "../../dashboard/js/eventcharts.js";
import { diffWords, isReplayed, matchCounts, REPLAYED, skippedNote } from "../../dashboard/js/fuelcount.js";
import { behind, fin, fx, int, pct, plural } from "../../dashboard/js/home.js";
import { eventUrl, firstUrl, fmtDates, matchUrl, teamUrl } from "../../dashboard/js/tba.js";
import { PUBLIC_DATA } from "../../dashboard/js/datahome.js";
import { CACHE_SAY, example, FILES, FILES_SAY, KEYS, ACCURACY, ACCURACY_SAYS, PAGES_ABOUT, REPO, TRAINING, MORE_TRAINING, ROBOT_COLUMNS, TEAM_COLUMNS, sizeOf } from "../../dashboard/js/datapage.js";

import { about, infoOf, isAside, isInLine, isWorking, lineOf, readQueue, redoEvent, REDO_SAY, redoGroups, redoOf, redoWork, STAGE, stageSay, stageWords, waiting, WEAK, whereWhen } from "../../dashboard/js/queue.js";

export const MD_PREFIX = "/_md";
const EVENT = /^\d{4}[a-z0-9]{2,12}$/, MATCH = /^(\d{4}[a-z0-9]{2,12})_[a-z0-9]+$/, TEAM = /^[1-9]\d{0,4}$/;

// ------------------------------------------------------------------ Accept
// Markdown only for a request that names text/markdown and does not rank HTML above it. "*/*" and "text/*" alone mean HTML; at the same q the
// markdown is sent, since a client that names it wants it and browsers never do.
export function wantsMarkdown(accept) {
  const q = {};
  for (const part of String(accept || "").toLowerCase().split(",")) {
    const [type, ...params] = part.split(";").map((s) => s.trim()), p = params.find((s) => /^q\s*=/.test(s));
    const v = p ? Number(p.split("=")[1]) : 1;
    if (type) q[type] = Math.max(q[type] ?? 0, v >= 0 && v <= 1 ? v : 0);
  }
  const html = q["text/html"] ?? q["text/*"] ?? q["*/*"] ?? 0;
  return (q["text/markdown"] ?? 0) > 0 && q["text/markdown"] >= html;
}

// ------------------------------------------------------------------ parts of a big JSON file
// the end of the JSON value that starts at i
function endOf(s, i) {
  let depth = 0;
  for (let p = i; p < s.length; p++) {
    const c = s.charCodeAt(p);
    if (c === 34) { for (p++; s.charCodeAt(p) !== 34; p++) if (s.charCodeAt(p) === 92) p++; if (!depth) return p + 1; }
    else if (c === 123 || c === 91) depth++;
    else if (c === 125 || c === 93) { if (!depth) return p; if (!--depth) return p + 1; }
    else if (c === 44 && !depth) return p;
  }
  return s.length;
}
// The exporter writes these files without spaces, which the cutting relies on; one written another way is brought to that form (slower, still right)
export const compact = (s) => (/^\{"[^"]*":\S/.test(s) ? s : JSON.stringify(JSON.parse(s)));
const cut = (s, i) => JSON.parse(s.slice(i, endOf(s, i)));
// the value of "key" whose text begins with `begins`, looked for from `from` on, then from the start. {v, at} or null
function pick(s, key, begins, from = 0) {
  const what = `"${key}":${begins}`;
  let i = s.indexOf(what, from);
  if (i < 0 && from) i = s.indexOf(what);
  return i < 0 ? null : { v: cut(s, i + key.length + 3), at: i };
}
export const indexEvents = (s) => { const i = s.lastIndexOf('"events":{'); return i < 0 ? {} : cut(s, i + 9); };
export const indexTeam = (s, team) => (pick(s, team, '[{"match":') || { v: null }).v;
export function indexMatch(s, id, from = 0) { const what = `{"id":"${id}",`; let i = s.indexOf(what, from); if (i < 0 && from) i = s.indexOf(what); return i < 0 ? null : { v: cut(s, i), at: i }; }
// the matches of one event: they stand together, as the exporter lists them by name
export function indexMatches(s, ek) {
  const out = [], what = `{"id":"${ek}_`;
  for (let i = s.indexOf(what); i >= 0; i = s.indexOf(what, i + 1)) { const e = endOf(s, i); out.push(JSON.parse(s.slice(i, e))); if (!s.startsWith(`,${what}`, e)) break; i = e; }
  return out;
}
// where an entry of index.json's last part points: {file, version} of season.json or season_matches.json, or null
const pointer = (s, key) => { const i = s.lastIndexOf(`"${key}":{"file":`); return i < 0 ? null : cut(s, i + key.length + 3); };
export const seasonAll = (s) => (pick(s, "season", '{"matches":') || { v: null }).v;
export const seasonEvents = (s) => { const i = s.indexOf('"events":{"'); return i < 0 ? {} : cut(s, i + 9); };
export const seasonTeam = (s, team, from = 0) => pick(s, team, '{"season":', from); // null there: a team of off-season events only
const minMatches = (s) => +((/"min_matches":(\d+)/.exec(s.slice(0, 500)) || [])[1] || 3);
// the head of every team's season numbers: [{team, n, fuel, fuel_lo, fuel_hi, auto}]
export function seasonHeads(s) {
  const out = [], mark = '":{"season":{';
  for (let i = s.indexOf(mark); i >= 0; i = s.indexOf(mark, i + 1)) {
    const v = JSON.parse(`${s.slice(i + mark.length - 1, s.indexOf(',"tele":', i))}}`);
    out.push({ team: s.slice(s.lastIndexOf('"', i - 1) + 1, i), ...v });
  }
  return out;
}
// some matches of season_matches.json, with get(id, slot) as home.js loadFigures gives it
export function figuresOf(s, ids) {
  const list = (key) => { const p = s && pick(s, key, "["); return p ? p.v : []; }, F = list("fields"), S = list("slots"), matches = {};
  let at = 0;
  for (const id of [...ids].sort()) { const p = s && pick(s, id, "{", at); if (p) { matches[id] = p.v; at = p.at; } }
  return { matches, get(id, slot) { const row = ((matches[id] || {}).s || [])[S.indexOf(slot)]; return row ? Object.fromEntries(F.map((k, j) => [k, row[j]])) : null; } };
}

// ------------------------------------------------------------------ writing
// text from the data (names) as plain text: nothing in it is taken for markdown, a link or a table's edge
const t = (s) => String(s ?? "").replace(/\s+/g, " ").trim().replace(/[\\`*_[\]<>|#]/g, "\\$&");
const table = (head, rows) => [head, head.map(() => "---"), ...rows].map((r) => `| ${r.join(" | ")} |`).join("\n");
const page = (...parts) => `${parts.flat().filter(Boolean).join("\n\n")}\n`;
const list = (items) => items.filter(Boolean).map((x) => `- ${x}`).join("\n");
const dash = (v, d = 0) => fx(v, d);                                  // "–" for a number that is not known
const range = (v, lo, hi, d = 0) => (fin(v) ? `${fx(v, d)}${fin(lo) && fin(hi) ? ` (${fx(lo)} to ${fx(hi)})` : ""}` : "–");
const some = (s, k, show = (v) => fx(v, 1)) => (fin(s[k]) ? `${show(s[k])}${behind(s, k) < s.n ? "\\*" : ""}` : "–"); // *: from only some of the matches, as in the site's table
const ESTIMATE = "Numbers for one robot come from vision models and code that watch the match video. Fuel per robot is an estimate, given with how low and how high it could be. A dash means not known or not counted.";
const TBA_SOURCE = "Official results and team names are from [The Blue Alliance](https://www.thebluealliance.com/).";
const LEVEL = { qm: 0, ef: 1, qf: 2, sf: 3, f: 4 };
const order = (a, b) => (LEVEL[a.comp_level] ?? 9) - (LEVEL[b.comp_level] ?? 9) || a.set - b.set || a.number - b.number;
const played = (o) => !!o && fin(o.red.score) && fin(o.blue.score);
const score = (o) => (played(o) ? `${o.red.score}–${o.blue.score}` : "not played");
const WINNER = { red: "Red", blue: "Blue" };

// ------------------------------------------------------------------ the pages: text, UPDATING for a match between exports, or null for a page that does not exist
const UPDATING = Symbol("updating");
// x: { site, index (text), read(name, version) -> text or null, asset(path) -> text or null }
const seasonFile = async (x, key) => { const p = pointer(x.index, key); const s = p && compact(await x.read(p.file, p.version) || "{}"); return s && (/"version":"([^"]*)"/.exec(s.slice(0, 200)) || [])[1] === p.version ? s : null; }; // not another build's (home.js, ofIndex)
const generated = (x) => (/^\{"generated_at":"([^"]+)"/.exec(x.index) || [])[1];
const eventFile = async (x, ek, e) => { const s = e && e.file && await x.read(e.file, generated(x)); return s ? JSON.parse(s) : null; };

async function home(x) {
  const years = [...new Set(Object.entries(indexEvents(x.index)).filter(([, e]) => !isOffseason(e)).map(([key]) => key).map((key) => key.slice(0, 4)))];
  const s = years.length === 1 && GAMES[years[0]]?.scoring && await seasonFile(x, "season");
  const all = s && seasonAll(s), sum = (all && all.totals) || {};
  const fuel = all && sum.official_fuel_matches === all.matches ? sum.official_fuel : sum.score_bar_fuel;
  return page("# FRC Vision Scout: open scouting data from FRC match videos",
    `Vision models and code find each robot in the broadcast of FIRST Robotics Competition matches, then trace where it drives and what it scores. The result is an open scouting dataset that anyone can use${all ? `: ${int(all.matches)} matches, ${int(seasonHeads(s).length)} teams and ${int(all.events)} events so far` : ""}.`,
    "## Pages", list([`[Events](${x.site}/events): every event`, `[Teams](${x.site}/teams): every team`, `[Data](${x.site}/data): all of it to download, free to use`, `[Processing queue](${x.site}/queue): which events come next`,
      `One event: ${x.site}/event/2026oncmp1 (the event's key on The Blue Alliance)`, `One team: ${x.site}/team/610`, `One match: ${x.site}/match/2026onnob_sf7m1`]),
    "These pages are also sent as markdown to a request with `Accept: text/markdown`.",
    "## How it works",
    "From the broadcast to the data in seven steps. Four use vision models we trained ourselves.",
    [
      "1. **Fit the camera** AprilTags map the video to the field",
      "2. **Find every robot** Our model spots it in the video",
      "3. **Read the bumper** Our model reads the team number",
      "4. **Compare its looks** Our model checks it against photos",
      "5. **Measure its angle** Our model sees how it is turned",
      "6. **Follow its path** Code joins up where it was seen",
      "7. **Count the fuel** Computer vision tracks fuel and score",
    ].join("\n"),
    `**It is quicker than the match.** Our PC, with one AMD Radeon RX 9070 XT graphics card, takes 31 to 54 seconds per match. [How long each step takes](${x.site}/data#how-long-a-match-takes) [Our models](https://github.com/jonathannorris/frc-vision-scout/blob/main/docs/models.md)`,
    "## How far to trust it", list([
      "**Measured** Where each robot is, typically within about a foot. Each alliance's fuel and score.",
      "**Estimated** Fuel per robot. Where a hidden robot is. How fuel flies in the 3D replay.",
      "**Not perfect** Some scoring is missed, some team numbers are wrong.",
      `**Open** All of it is free to use. [Download the data](${x.site}/data)`,
    ]),
    all && "## The season in numbers", all && list([fin(fuel) && `${int(fuel)} fuel scored`, fin(sum.distance_m) && `${int(sum.distance_m / 1609.344)} miles driven, all robots together`, all.levels && `${int(all.levels.qm)} qualification and ${int(all.levels.playoff)} playoff matches`]),
    `Match data: [The Blue Alliance](https://www.thebluealliance.com/). Ratings: [Statbotics](https://www.statbotics.io/). FRC Vision Scout is a community project, not affiliated with or endorsed by FIRST.`);
}

const linesOf = (events, info) => Object.keys(events).filter(Boolean).map((k) => ({ ...eventLine(k, { ...events[k], ...(info[k] || {}) }), n: events[k].matches, teams: events[k].teams }));
// the off-season events of a year: not in the official calendar, and in none of the season's numbers
function offseasonTable(x, totals, year = "") {
  const info = indexEvents(x.index), lines = Object.keys(info).filter((k) => k.startsWith(year) && isOffseason(info[k])).map((k) => eventLine(k, info[k])).sort((a, b) => a.start.localeCompare(b.start) || a.name.localeCompare(b.name));
  return lines.length > 0 && [`## ${OFFSEASON}`, "Not official events, so they are not in the season's numbers.", table(["Event", "When", "Matches tracked", "Teams"],
    lines.map((l) => [`[${t(l.name)}](${x.site}/event/${l.key})`, whenOf(l) || "–", int(totals[l.key]?.matches), int(totals[l.key]?.teams)]))].join("\n\n");
}
async function calendarPage(x, requested) {
  const seasons = x.seasons === undefined ? JSON.parse(await x.read("lists/seasons.json") || "null") : x.seasons;
  if (!seasons) return requested && requested !== "2026" ? null : events(x);
  const year = eventsYear(requested, null, seasons);
  if (!year) return null;
  const meta = seasons.years[year], raw = await x.read(`lists/season-${year}.json`);
  if (!raw) return page(`# ${year} events`, "The calendar is not available at the moment.");
  const calendar = listed(JSON.parse(raw)), links = Object.keys(seasons.years).map((y) => `[${y}](${x.site}/events/${y})`);
  const s = meta.tracked && GAMES[year].scoring && await seasonFile(x, "season");
  const totals = s ? seasonEvents(s) : {};
  const lines = calendarLines(calendar), tracked = lines.filter((l) => calendar[l.key].tracked).map(({ key }) => ({
    ...eventLine(key, calendar[key]), n: totals[key]?.matches, teams: totals[key]?.teams,
  }));
  const other = lines.filter((l) => !calendar[l.key].tracked);
  const upcoming = other.some((l) => !l.past);
  const link = (e) => `[${t(e.name)}](${x.site}/event/${e.key})`;
  return page(`# ${year} events${meta.game ? ` · ${t(meta.game)}` : ""}`, links.join(" · "),
    `${plural(lines.length, "event")}. ${meta.tracked ? `Matches tracked at ${plural(meta.tracked, "event")}.` : upcoming ? "Dates may change." : "We haven’t tracked these matches yet."}`,
    groupLines(tracked, "district").flatMap(([h, rows]) => [`## ${t(h)}`, table(["Event", "When", "Matches tracked", "Teams"],
      rows.map((e) => [link(e), whenOf(e) || fmtDates(calendar[e.key]), int(e.n), int(e.teams)]))]),
    tracked.length > 0 && offseasonTable(x, totals, year),
    !tracked.length && calendarGroups(other, upcoming ? "week" : "district").flatMap(([h, rows]) => [`## ${t(h)}`,
      table(["Event", "Dates", "Place"], rows.map((e) => [link(e), t(e.dates), t(e.place)]))]));
}

// Older exports with no calendar.
async function events(x) {
  const s = await seasonFile(x, "season"), info = indexEvents(x.index);
  if (!s) return page("# Events", "Season numbers are not available at the moment.", list(Object.keys(info).map((k) => `[${t(eventLine(k, info[k]).name)}](${x.site}/event/${k})`)));
  const totals = seasonEvents(s), lines = linesOf(totals, info).filter((l) => !isOff(l)), all = seasonAll(s), soon = await soonOf(x);
  return page("# Events", `${int(all.matches)} matches tracked at ${plural(lines.length, "event")}, with ${int(seasonHeads(s).length)} teams.`, soon.length > 0 && `${plural(soon.length, "more event")} of the season are not processed yet: ${x.site}/queue`,
    groupLines([...lines, ...soon.map(lineOf)], "district").flatMap(([head, l]) => [`## ${t(head)}`, table(["Event", "When", "Matches tracked", "Teams"], l.map((e) => [`[${t(e.name)}](${x.site}/event/${e.key})`, whenOf(e) || fmtDates(info[e.key]) || "–", ...(e.queued ? ["Not processed yet", "–"] : [int(e.n), int(e.teams)])]))]), offseasonTable(x, totals));
}

async function event(x, ek) {
  if (!EVENT.test(ek)) return null;
  const info = indexEvents(x.index)[ek], tracked = info && indexMatches(x.index, ek);
  if (!tracked?.length) return soonEvent(x, ek);
  const [ev, s, q] = await Promise.all([eventFile(x, ek, info), GAMES[ek.slice(0, 4)]?.scoring && seasonFile(x, "season"), queueFile(x)]), again = redoOf(q, ek);
  const e = { ...info, ...((ev && ev.event) || {}) }, min = s ? minMatches(s) : 3;
  const names = (ev && ev.teams) || {}, teams = new Set([...Object.keys(names), ...tracked.flatMap((m) => Object.values(m.teams)).filter(Boolean)]), rows = [];
  let at = 0;
  if (s) for (const team of [...teams].sort((a, b) => a - b)) { const p = seasonTeam(s, team, at); if (p) { at = p.at; if (p.v.events[ek]) rows.push({ team, s: p.v.events[ek] }); } }
  // the order of the site's own table: by fuel, the teams with too few matches last
  rows.sort((a, b) => (a.s.n < min) - (b.s.n < min) || fin(b.s.fuel) - fin(a.s.fuel) || b.s.fuel - a.s.fuel || a.team - b.team);
  const rank = (ev && ev.rankings && ev.rankings.teams) || {}, epa = rows.some((r) => r.s.sb && fin(r.s.sb.epa)), ranked = rows.some((r) => rank[r.team]), off = isOffseason(info) || isOffseason(ev?.event), week = off ? null : seasonWeek(ek, e.start_date);
  const odd = (team) => isUnofficialTeam(team, isOffseason(info) ? info : ev?.event);
  const byKey = new Map(tracked.map((m) => [m.tba_match_key || m.id, m])), official = [...((ev && ev.matches) || [])].sort(order);
  const nameOf = (label, m) => (m ? `[${t(label)}](${x.site}/match/${m.id})` : `${t(label)} (no replay)`), side = (a) => (a.teams || []).join(", ");
  const zip = JSON.parse(await x.read("downloads/index.json") || "{}"), z = (zip.events || {})[ek];
  return page(`# ${t(officialName(ek, e))}`,
    `${[week ? `Week ${week}` : "", fmtDates(e), t(placeOf(e))].filter(Boolean).join(", ")}. ${int(tracked.length)}${official.length ? ` of ${int(official.length)}` : ""} matches tracked.${off ? ` ${OFFSEASON} event: not counted in the season's numbers.` : ""}${again && again.stage !== "live" ? ` ${redoEvent(again)}` : ""}`,
    list([`Page: ${x.site}/event/${ek}`, z && `All its data, ${plural(z.matches, "match", "matches")}: ${PUBLIC_DATA}downloads/${z.file} (ZIP, ${sizeOf(z.bytes)})`, `Results file: ${PUBLIC_DATA}tba/${ek}.json`, `On The Blue Alliance: ${eventUrl(ek)}`]),
    rows.length && "## Teams", rows.length && `Averages per match. ${ESTIMATE}${ranked ? " Rank and record are the official ones, from the qualification matches." : ""}${epa ? " EPA is a rating from official results: the points a team adds to its alliance's score." : ""}`,
    rows.length && table(["Team", "Name", "Matches", "Fuel", "Auto fuel", "Scoring attempts", "Distance, ft", "Top speed, ft/s", ...(ranked ? ["Rank", "Record"] : []), ...(epa ? ["EPA"] : [])],
      rows.map(({ team, s: v }) => [odd(team) ? team : `[${team}](${x.site}/team/${team})`, odd(team) ? NOT_OFFICIAL : t((names[team] || {}).nickname), `${v.n}${v.n < min ? " (few)" : ""}`, range(v.fuel, v.fuel_lo, v.fuel_hi), dash(v.auto, 1), some(v, "att"), some(v, "dist_m", (d) => fx(toFt(d), 0)), some(v, "spd_p95", (d) => fx(toFt(d), 1)),
        ...(ranked ? (rank[team] ? [rank[team].rank, `${rank[team].wins}–${rank[team].losses}–${rank[team].ties}`] : ["–", "–"]) : []), ...(epa ? [dash((v.sb || {}).epa, 1)] : [])])),
    rows.some((r) => r.s.n < min) && `(few): fewer than ${min} matches tracked, so listed last.`,
    rows.some((r) => fin(r.s.att) && behind(r.s, "att") < r.s.n) && "\\* counted in only some of the team's matches.",
    (official.length || tracked.length) && "## Matches",
    official.length ? table(["Match", "Red", "Blue", "Score, red–blue", "Winner"], official.map((o) => [nameOf(o.label, byKey.get(o.key)), side(o.red), side(o.blue), score(o), played(o) ? WINNER[o.winner] || "Tie" : "–"]))
      : list(tracked.map((m) => nameOf(m.tba_label || m.id, m))),
    TBA_SOURCE);
}

// an event that is still in the queue: its place there and its official results, none of our own numbers
async function soonEvent(x, ek) {
  const year = ek.slice(0, 4);
  const entry = GAMES[year] && listed(JSON.parse(await x.read(`lists/season-${year}.json`) || "{}"))[ek];
  const future = entry && daysUntil(entry.start_date) > 0;
  const e = !future && (await soonOf(x)).find((q) => q.key === ek);
  if (!e) return entry ? page(`# ${t(officialName(ek, entry))}`, t(eventDetails(ek, entry)),
    future ? "Not played yet." : "We haven’t tracked these matches yet.",
    list([`[${year} events](${x.site}/events/${year})`, `[The Blue Alliance](${eventUrl(ek)})`])) : null;
  let ev = null;
  try { ev = JSON.parse(await x.read(`tba/${ek}.json`) || "null"); } catch { /* as if there were none */ }
  const info = { ...infoOf(e), ...((ev && ev.event) || {}) }, names = (ev && ev.teams) || {}, rank = (ev && ev.rankings && ev.rankings.teams) || {}, week = seasonWeek(ek, e.start), official = [...((ev && ev.matches) || [])].sort(order), side = (a) => (a.teams || []).join(", ");
  const list_ = (Object.keys(names).length ? Object.keys(names) : e.teams).sort((a, b) => (rank[a] || { rank: 999 }).rank - (rank[b] || { rank: 999 }).rank || a - b);
  return page(`# ${t(officialName(ek, entry || info))}`, entry ? t(eventDetails(ek, entry)) : `${[week ? `Week ${week}` : "", fmtDates(info), t(placeOf(info))].filter(Boolean).join(", ")}.`,
    `${isAside(e) ? STAGE[e.stage].word : "In the processing queue"}. ${t(stageSay(e))}${e.weak ? ` ${WEAK}` : ""} So there are no numbers from video here.`,
    list([`Page: ${x.site}/event/${ek}`, `The whole queue: ${x.site}/queue`, ev && `Results file: ${PUBLIC_DATA}tba/${ek}.json`, `On The Blue Alliance: ${eventUrl(ek)}`]),
    list_.length > 0 && "## Teams", list_.length > 0 && (Object.keys(names).length ? table(["Team", "Name", "Rank", "Record"], list_.map((n) => [n, t((names[n] || {}).nickname), rank[n] ? rank[n].rank : "–", rank[n] ? `${rank[n].wins}–${rank[n].losses}–${rank[n].ties}` : "–"])) : list_.join(", ")),
    official.length > 0 && "## Matches", official.length > 0 && table(["Match", "Red", "Blue", "Score, red–blue", "Winner"], official.map((o) => [t(o.label), side(o.red), side(o.blue), score(o), played(o) ? WINNER[o.winner] || "Tie" : "–"])),
    TBA_SOURCE);
}

async function teams(x) {
  const [s, names] = await Promise.all([seasonFile(x, "season"), x.asset("/img/landing/teams.json").then((j) => JSON.parse(j || "{}"))]);
  if (!s) return page("# Teams", "Season numbers are not available at the moment.");
  const all = seasonHeads(s), min = minMatches(s), top = all.filter((r) => r.n >= min && fin(r.fuel)).sort((a, b) => b.fuel - a.fuel || a.team - b.team), TOP = 50;
  return page("# Teams", `${int(all.length)} teams. ${ESTIMATE}`, `A team's own page is ${x.site}/team/ and its number, such as ${x.site}/team/610.`,
    `## Top ${Math.min(TOP, top.length)} by fuel a match, over the season`, `Of the ${int(top.length)} teams with at least ${min} matches tracked.`,
    table(["Place", "Team", "Name", "Matches", "Fuel", "Auto fuel"], top.slice(0, TOP).map((r) => [1 + top.findIndex((o) => o.fuel === r.fuel), `[${r.team}](${x.site}/team/${r.team})`, t(names[r.team]), r.n, range(r.fuel, r.fuel_lo, r.fuel_hi), dash(r.auto, 1)])),
    "## All teams by number", all.map((r) => r.team).sort((a, b) => a - b).join(", "));
}

// another season's teams: official results, or who has registered so far (the page: js/seasonteams.js)
async function teamsOf(x, year) {
  if (x.seasons ? x.seasons.years[year]?.tracked : year === "2026") return teams(x);
  const raw = x.seasons && await x.read(`lists/teams-${year}.json`);
  if (!raw) return x.seasons?.years[year] ? page(`# ${year} teams`, "The list is not available at the moment.") : null;
  const d = seasonTeams(JSON.parse(raw)), n = plural(d.teams.length, "team"), name = (r) => [`[${r.team}](${teamUrl(r.team, year)})`, t(r.name), t(r.place)];
  const game = x.seasons.years[year].game, links = Object.keys(x.seasons.years).map((y) => `[${y}](${x.site}/teams/${y})`).join(" · ");
  const top = [`# ${year} teams${game ? ` · ${t(game)}` : ""}`, links], numbers = ["## All teams by number", d.teams.map((r) => r.team).join(", ")];
  const file = `Every team with these numbers, as JSON (\`fields\` names the columns): ${PUBLIC_DATA}lists/teams-${year}.json`;
  if (!d.fields.includes("epa")) {
    const fresh = d.teams.filter((r) => r.rookie === +year);
    return page(...top, `${n} registered so far. The list will grow.`, file, fresh.length > 0 && `## New in ${year}`, fresh.length > 0 && table(["Team", "Name", "Place"], fresh.map(name)), ...numbers, TBA_SOURCE);
  }
  const all = placed(d.teams, "world"), TOP = 50;
  for (const code of new Set(all.map((r) => r.district).filter(Boolean))) placed(all.filter((r) => r.district === code), "inDistrict");
  return page(...top, `${n}, from official results. We haven’t tracked these matches.`, "EPA is a rating from official results: the points a team adds to its alliance's score, at the end of the season, worked out by us the way [Statbotics](https://www.statbotics.io) does it. The record counts every official match, playoffs too.", file,
    `## Top ${Math.min(TOP, all.length)} by EPA`, table(["Place", "Team", "Name", "From", "EPA", "Place in its district", "Record", "Events"],
      all.slice(0, TOP).map((r) => [r.world, ...name(r), fx(r.epa, 1), r.district ? `${r.inDistrict} (${t(districtName(r.district))})` : "–", `${r.wins}–${r.losses}–${r.ties}`, r.events])),
    ...numbers, TBA_SOURCE);
}

const AVERAGES = ["Event", "Matches", "Fuel", "Auto fuel", "Scoring attempts", "Distance, ft", "Top speed, ft/s", "Defence, s", "Defended, s", "Stopped, s", "Rank", "Record", "Fuel EPA at end", "Fuel OPR"];
async function team(x, number) {
  const info = indexEvents(x.index), own = TEAM.test(number) ? indexTeam(x.index, number)?.filter((m) => !isUnofficialTeam(number, info[m.match.split("_")[0]])) : null;
  if (!own?.length) return null;
  const slots = new Map(own.map((m) => [m.match, m.slot])), ids = [...slots.keys()].sort(), found = new Map();
  let at = 0;
  for (const id of ids) { const p = indexMatch(x.index, id, at); if (p) { found.set(id, p.v); at = p.at; } }
  const eks = [...new Set([...found.values()].map((m) => m.event_key))].sort((a, b) => isOffseason(info[a]) - isOffseason(info[b]) || ((info[a] || {}).start_date || "9999").localeCompare((info[b] || {}).start_date || "9999") || a.localeCompare(b));
  const [s, f, ...files] = await Promise.all([seasonFile(x, "season"), seasonFile(x, "season_matches"), ...eks.map((ek) => eventFile(x, ek, info[ek]))]);
  const figs = figuresOf(f, ids), p = s && seasonTeam(s, number), num = p ? p.v : { season: null, events: {} }, who = files.map((ev) => ((ev && ev.teams) || {})[number]).find(Boolean) || {};
  const evs = eks.map((ek, i) => {
    const byKey = new Map(((files[i] && files[i].matches) || []).map((o) => [o.key, o]));
    const rows = [...found.values()].filter((m) => m.event_key === ek).map((m) => { const o = byKey.get(m.tba_match_key) || null; return { o, label: (o && o.label) || m.tba_label || m.id, playoff: !!o && o.comp_level !== "qm", t: { id: m.id, teams: { [slots.get(m.id)]: number } } }; })
      .sort((a, b) => (a.o && b.o ? order(a.o, b.o) : !a.o - !b.o));
    const lo = (g) => figs.get(g.id, slots.get(g.id));
    const games = (teamGames(rows, figs).get(number) || []).map((g) => { const o = rows.find((r) => r.t.id === g.id).o, a = slots.get(g.id)[0] === "R" ? "red" : "blue", b = a === "red" ? "blue" : "red"; return { ...g, lo: lo(g).fuel_lo, hi: lo(g).fuel_hi, res: played(o) && !isReplayed(figs.matches[g.id]) ? `${o.winner === a ? "won" : o.winner ? "lost" : "tied"} ${o[a].score}–${o[b].score}` : "–" }; });
    const name = /^\d{4}oncmp$/.test(ek) ? "Provincials, Finals" : eventLine(ek, info[ek] || {}).name;
    return { ek, off: isOffseason(info[ek]), name, games, opr: files[i]?.coprs?.[number]?.fuel_total, rank: files[i]?.rankings?.teams?.[number], of: files[i]?.rankings?.count };
  });
  const S = num.season, games = evs.filter((e) => !e.off).flatMap((e) => e.games), all = evs.flatMap((e) => e.games), offs = evs.filter((e) => e.off), avg = (v) => [int(v.n), range(v.fuel, v.fuel_lo, v.fuel_hi), dash(v.auto, 1), some(v, "att"), some(v, "dist_m", (d) => fx(toFt(d), 0)), some(v, "spd_p95", (d) => fx(toFt(d), 1)), dash(v.def_s, 1), dash(v.defd_s, 1), some(v, "dead_s")];
  const left = S && [S.dnp ? `${int(S.dnp)} it did not play` : "", S.doubt ? `${int(S.doubt)} where it may not have played, was out of sight, or its fuel could not be counted or told from a partner's` : ""].filter(Boolean).join(" and ");
  const blind = games.filter((g) => (found.get(g.id).human_throws_not_shown || []).includes(slots.get(g.id)[0] === "R" ? "red" : "blue")).length, sb = S && S.sb;
  const year = +eks[0].slice(0, 4), soon = (await soonOf(x)).filter((e) => e.teams.includes(number));
  return page(`# Team ${number}${who.nickname ? `, ${t(who.nickname)}` : ""}`, [who.city, who.state_prov, who.country].filter(Boolean).map(t).join(", "),
    list([`Page: ${x.site}/team/${number}`, `On The Blue Alliance: ${teamUrl(number, year)}`]), soon.length > 0 && `Not processed yet: ${soon.map((e) => `[${t(e.name)}](${x.site}/event/${e.key}) (${stageWords(e)})`).join(", ")}.`,
    "## Averages per match", ESTIMATE,
    S ? table(AVERAGES,
      [...evs.filter((e) => !e.off && num.events[e.ek]).map((e) => [`[${t(e.name)}](${x.site}/event/${e.ek})`, ...avg(num.events[e.ek]), e.rank ? `${e.rank.rank} of ${e.of}` : "–", e.rank ? `${e.rank.wins}–${e.rank.losses}–${e.rank.ties}` : "–", dash(num.events[e.ek].sb?.fuel, 1), dash(e.opr, 1)]), ["All", ...avg(S), "", "", dash(sb?.fuel, 1), ""]]) : `No numbers from ${offs.length ? "official events" : "video"} for this team yet.`,
    S && "Fuel EPA uses Statbotics’ method and official scores. It starts from earlier seasons and changes slowly. The Blue Alliance gives one fuel OPR per event.",
    S && list(["Scoring attempts: fuel sent at its own hub, in or not. \\* means counted in only some of its matches.", "Defence: seconds within 5 ft of an opponent, in the opponents' zone. Defended: seconds an opponent was that close to it in its own zone. Stopped: seconds it stood still for no visible reason.",
      "Rank and record: official, from the qualification matches.", left && `Left out: ${left}.`, blind && `In ${blind} of ${games.length} matches no camera shows its human player's throws, so its auto fuel there is probably 1 to 3 too high.`]),
    S && fin(S.z_own) && `Where it spends a match: ${pct(S.z_own)} in its own zone, ${pct((S.z_mid || 0) + (S.z_bump || 0))} in the middle, ${pct(S.z_opp || 0)} in the opponents' zone.`,
    sb && fin(sb.epa) && `EPA ${fx(sb.epa)}: a rating from official results, the points it adds to its alliance's score.${fin(sb.rank_w) ? ` ${nth(sb.rank_w)} of ${int(sb.of_w)} in the world${fin(sb.rank_d) ? `, ${nth(sb.rank_d)} of ${int(sb.of_d)} in its district` : ""}.` : ""}`,
    offs.length > 0 && `## ${OFFSEASON}`, offs.length > 0 && "Off-season events are not official, so they are not in the numbers above.",
    offs.length > 0 && table(AVERAGES.slice(0, 12), offs.filter((e) => num.events[e.ek]).map((e) => [`[${t(e.name)}](${x.site}/event/${e.ek})`, ...avg(num.events[e.ek]), e.rank ? `${e.rank.rank} of ${e.of}` : "–", e.rank ? `${e.rank.wins}–${e.rank.losses}–${e.rank.ties}` : "–"])),
    all.length && "## Match by match",
    evs.filter((e) => e.games.length).flatMap((e) => [`### ${t(e.name)}${e.off ? ` (${OFFSEASON.toLowerCase()})` : ""}`, table(["Match", "Result", "Fuel", "Auto fuel", "Scoring attempts", "Defence, s", "Defended, s", "Distance, ft", "Stopped, s"],
      e.games.map((g) => [`[${t(g.label)}](${x.site}/match/${g.id})`, g.res, range(g.fuel, g.lo, g.hi), dash(g.auto), g.attMin ? `at least ${Math.round(g.attMin)}` : dash(g.att), dash(g.def_s), dash(g.defd_s), dash(g.dist_m), dash(g.dead_s)]))]),
    TBA_SOURCE);
}

const PARTS = [["Auto", "autoCount"], ["Transition", "transitionCount"], ["Shift 1", "shift1Count"], ["Shift 2", "shift2Count"], ["Shift 3", "shift3Count"], ["Shift 4", "shift4Count"], ["End game", "endgameCount"]];
const known = (v, d = 0) => (fin(v) ? fx(v, d) : "not known");
async function match(x, id) {
  const ek = (MATCH.exec(id) || [])[1], at = ek && indexMatch(x.index, id);
  if (!at) return null;
  if (!at.v.exported_at) return UPDATING;
  const m = at.v, info = indexEvents(x.index)[ek] || {}, [file, f, ev] = await Promise.all([x.read(`${id}/meta.json`, m.exported_at), seasonFile(x, "season_matches"), eventFile(x, ek, info)]);
  let meta;
  try { meta = file && JSON.parse(file); } catch { return UPDATING; }
  if (meta?.exported_at !== m.exported_at) return UPDATING;
  const figs = figuresOf(f, [id]), T = meta.tba, done = T && played(T), names = (ev && ev.teams) || {}, label = String((T && T.label) || m.tba_label || id).replace(/^Qual\b/, "Qualification");
  const extra = [["Tower", "tower_points"], ["Fouls", "foul_points"], ["Adjustment", "adjust_points"]].filter(([, k]) => T && (T.red[k] || T.blue[k]));
  const parts = T ? PARTS.filter(([, k]) => fin((T.red.hub || {})[k]) && fin((T.blue.hub || {})[k])) : [], bracket = !ev || !Array.isArray(ev.matches) || ev.matches.some((o) => /_sf\d/.test(o.key));
  const counts = isReplayed(meta) ? [] : matchCounts(meta), first = isOffseason(isOffseason(info) ? info : ev?.event) ? null : firstUrl(m.tba_match_key, bracket), v = encodeURIComponent(m.exported_at);
  const offEvent = isOffseason(info) ? info : ev?.event;
  const robots = SLOTS.map((s) => {
    const r = meta.robots[s], odd = isUnofficialTeam(r.team, offEvent), al = WINNER[r.alliance], name = odd ? r.team : r.team ? `[${r.team}](${x.site}/team/${r.team})` : t(teamText(meta, s)), nick = odd ? NOT_OFFICIAL : t((names[r.team] || {}).nickname);
    if (isAbsent(meta, s) || isDoubtful(meta, s)) return [name, nick, al, isAbsent(meta, s) ? "did not play" : "left out", "–", "–", "–", "–", "–", "–"];
    const sc = scoutRow(meta, s) || {}, sm = summaryRow(meta, s) || {}, g = figs.get(id, s) || {}, a = attemptsOf(meta, s), ft = ftNum(sm.distance_m ?? sc.distance_m), is = (n, lo, hi) => (fin(n) ? range(n, lo, hi) : "not known");
    return [name, nick, al, is(sc.total_fuel_est, sc.total_fuel_low, sc.total_fuel_high), is(sc.auto_fuel_est, sc.auto_fuel_low, sc.auto_fuel_high), !a ? "–" : a.few ? `at least ${a.n}` : range(a.n, a.lo, a.hi), dash(g.def_s), dash(g.defd_s), ft === "–" ? "not known" : ft, pct(sm.detected_frac)];
  });
  const out = SLOTS.filter((s) => isAbsent(meta, s) || isDoubtful(meta, s)).map((s) => `${t(teamText(meta, s))}: ${t(((isAbsent(meta, s) ? absentWhy(meta, s) : doubtWhy(meta, s)).note || doubtShort(meta, s, true)).split(/ Checked by /)[0])}`);
  const wore = SLOTS.flatMap((s) => bumperNotes(meta.robots[s]).map((say) => `${t(teamText(meta, s))}: ${say}`));
  return page(`# ${t(label)}, ${t(eventLine(ek, info).name)}`,
    isOffseason(offEvent) && "Off-season event: not counted in the season's numbers.",
    meta.partial?.note && `> ${t(meta.partial.note)}`,
    done && `${T.winner ? `${WINNER[T.winner]} won` : "A tie"}, red ${T.red.score} to blue ${T.blue.score}.`,
    list([`Page: ${x.site}/match/${id}`, `Event: [${t(info.name || ek)}](${x.site}/event/${ek})`, m.youtube_id && `Video: https://www.youtube.com/watch?v=${m.youtube_id}`, m.tba_match_key && `On The Blue Alliance: ${matchUrl(m.tba_match_key)}`, first && `On FIRST's results site: ${first}`]),
    "## Official result", done ? table(["Alliance", "Teams", ...parts.map(([n]) => n), ...extra.map(([n]) => n), "Score", ...(fin(T.red.rp) ? ["Ranking points"] : [])],
      ["red", "blue"].map((a) => [WINNER[a], T[a].teams.join(", "), ...parts.map(([, k]) => T[a].hub[k]), ...extra.map(([, k]) => T[a][k] || 0), T[a].score, ...(fin(T.red.rp) ? [`${T[a].rp}${(T[a].bonus_rp || []).length ? ` (${T[a].bonus_rp.map(t).join(", ")})` : ""}`] : [])])) : "No official result yet.",
    done && parts.length > 0 && "The parts of the match are in fuel; a fuel is a point.",
    isReplayed(meta) && REPLAYED,
    counts.length > 0 && `Fuel, official and read from the video: ${counts.map((c) => `${c.name.toLowerCase()} ${c.off} and ${known(c.ours)}${c.ours === null ? "" : ` (${diffWords(c.off, c.ours)})`}`).join(", ")}.`,
    "## Robots", [ESTIMATE, t(skippedNote(meta)), t(throwsNote(meta, { matches: [m], notes: notesOf(x.index) }))].filter(Boolean).join(" "),
    table(["Team", "Name", "Alliance", "Fuel", "Auto fuel", "Scoring attempts", "Defence, s", "Defended, s", "Distance, ft", "Seen by a camera"], robots),
    out.length > 0 && list(out), wore.length > 0 && list(wore),
    "## Data files", list([`Teams, times, official result and totals (JSON, about 0.2 MB): ${PUBLIC_DATA}${id}/meta.json?v=${v}`, `Where every robot was in every video frame (JSON, about 2 MB): ${PUBLIC_DATA}${id}/frames.json?v=${v}`]),
    TBA_SOURCE);
}
const notesOf = (s) => { const i = s.lastIndexOf('"notes":{'); return i < 0 ? {} : cut(s, i + 8); };

// the page's own words without its tags
const plain = (html) => html.replace(/<a href="([^"]+)"[^>]*>([^<]*)<\/a>/g, "[$2]($1)").replace(/<\/?code>/g, "`");
async function data(x) {
  const s = await seasonFile(x, "season"), all = s && seasonAll(s), info = indexEvents(x.index), zips = JSON.parse(await x.read("downloads/index.json") || "{}").events || {};
  const lines = groupLines(Object.keys(zips).filter((k) => info[k]).map((k) => eventLine(k, info[k])), "district").flatMap(([, l]) => l);
  const columns = (cols) => list(cols.map(([k, what]) => `\`${k}\`: ${t(what)}`));
  return page("# Data", `Everything this site has measured, free to use however you like.${all ? ` ${int(all.matches)} matches, ${int(seasonHeads(s).length)} teams and ${int(all.events)} events so far.` : ""}`,
    list([`Code: ${REPO}`, ...PAGES_ABOUT.map(([url, name, what]) => `[${name}](${url}): ${what}`)]),
    "## Raw match data", "One ZIP per event, with two JSON files for each match.",
    table(["Event", "Key", "Matches", "ZIP"], lines.map((l) => { const z = zips[l.key]; return [`[${t(l.name)}](${x.site}/event/${l.key})${isOff(l) ? ` (${OFFSEASON.toLowerCase()})` : ""}`, l.key, int(z.matches), `[${sizeOf(z.bytes)}](${PUBLIC_DATA}downloads/${z.file}?v=${z.version})`]; })),
    list([`\`meta.json\`: teams (\`robots\`), when each part starts (\`events\`), the official result (\`tba\`) and the totals per robot and per period (\`tables\`). Optional partial: reason and note about missing data. One match: ${PUBLIC_DATA}2026onnob_sf7m1/meta.json`,
      `\`frames.json\`: what changes during the match, such as each robot's position in every video frame (\`tracks\`). One match: ${PUBLIC_DATA}2026onnob_sf7m1/frames.json`,
      `\`field.json\`: the field's size, zones and structures: ${PUBLIC_DATA}field.json`, `The list of these ZIPs: ${PUBLIC_DATA}downloads/index.json`, "Units in the files: metres and metres per second."]),
    "## How accurate is it?", ACCURACY_SAYS.how, list(ACCURACY_SAYS.found.map(([what, say]) => `${what}: ${say}`)), ACCURACY_SAYS.real.join(" "),
    table(["Simulated matches", "9 unseen", "All 21"], ACCURACY), list(ACCURACY_SAYS.notes),
    "## Training pictures", "The pictures our models learned from, free to use for training. Software made the labels of the real ones, so some are wrong. The rights to the broadcast footage stay with its owners.",
    list([`Bumper numbers: ${int(TRAINING.real)} real pictures and ${int(TRAINING.rendered)} drawn in Blender. What each file holds: ${TRAINING.base}/README.md`, `Robots with boxes: ${int(MORE_TRAINING[0].pictures)} pictures, some of them drawn in Blender. What each file holds: ${MORE_TRAINING[0].base}/README.md`,
      `Robots by team: ${int(MORE_TRAINING[1].pictures)} pictures. What each file holds: ${MORE_TRAINING[1].base}/README.md`,
      `Which way a robot faces: ${int(MORE_TRAINING[2].pictures)} pictures, each with an angle. What each file holds: ${MORE_TRAINING[2].base}/README.md`]),
    "## Season files", list([`Averages of every team, by event and over the season: ${PUBLIC_DATA}season.json`, `Every robot in every match: ${PUBLIC_DATA}season_matches.json`, `The list of matches: ${PUBLIC_DATA}index.json`]),
    "## Use the data", `You are welcome to use the data directly in your own app, API or anything else. These are the files behind this site, as JSON and ZIP, hosted by Cloudflare's CDN at ${PUBLIC_DATA}`,
    table(["File", "What it is", "Kept in the browser", "Kept at Cloudflare"], FILES.map(([path, what, open, ...kept]) => [`[${path}](${PUBLIC_DATA}${open})`, plain(what), ...kept])),
    list(FILES_SAY.map(plain)), "Event and match names are The Blue Alliance's keys. `index.json` lists the ones we have tracked.", table(["Name", "What it is"], KEYS.map(([k, what]) => [k, plain(what)])), "Caching:", list(CACHE_SAY.map(plain)), "```js\n" + example + "\n```",
    "## Spreadsheets", `The page ${x.site}/data makes two CSV files in the browser, for the season or one event. Distances are in feet.`,
    "Every robot in every match:", columns(ROBOT_COLUMNS), "Team averages:", columns(TEAM_COLUMNS),
    "## Before you use it", list(["Software makes these numbers from the match broadcasts. Fuel per robot is an estimate, so use the low and high with it.", "In real matches some team numbers are wrong. Most were read by software, not by a person.", "The numbers change: matches are being processed again with better software, event by event.", "Passes are not counted for each robot at present, so the spreadsheets have none.", "Official scores and team names come from [The Blue Alliance](https://www.thebluealliance.com/)."]));
}

const soonOf = async (x) => waiting(await queueFile(x), { events: indexEvents(x.index) });
const queueFile = async (x) => { try { return readQueue(JSON.parse(await x.read("queue.json") || "null")); } catch { return null; } };
async function queue(x) {
  const q = await queueFile(x);
  if (!q) return page("# Processing queue", "The queue is not available at the moment.");
  const index = { events: indexEvents(x.index) }, all = waiting(q, index), link = (e) => `[${t(e.name)}](${x.site}/event/${e.key})`, line = all.filter(isInLine), now = all.filter(isWorking), aside = all.filter(isAside);
  const r = q.redo, when = (e) => (e.when ? `${new Date(e.when).toISOString().slice(0, 16).replace("T", " ")} UTC` : "–"), again = (list, head, cell) => table(["Event", head, "Matches"], list.map((e) => [link(e), cell(e), int(e.matches)]));
  if (r) return page("# Processing queue", REDO_SAY, `${int(r.live.length)} of ${plural(r.events.length, "event")} ${r.live.length === 1 ? "has its" : "have their"} new version live; ${int(r.done)} of ${plural(r.matches, "match", "matches")} processed again.`,
    q.updated && `Updated ${when({ when: q.updated })}; a new version comes every hour. The order can change, and we promise no dates.`,
    list([`Page: ${x.site}/queue`, `One team or event: ${x.site}/queue?q=177`, `The same as JSON: ${PUBLIC_DATA}queue.json`]),
    r.now.length > 0 && "## Being processed again now", r.now.length > 0 && again(r.now, "Step", redoWork),
    r.line.length > 0 && "## In line", ...redoGroups(r.line).flatMap(([name, l]) => [`### ${t(name)}`, table(["Place", "Event", "Matches"], l.map((e) => [e.at, link(e), int(e.matches)]))]),
    r.live.length > 0 && "## New versions, latest first", r.live.length > 0 && again(r.live, "Since", when),
    all.length > 0 && "## Not on the site yet", list(all.map((e) => `${link(e)}: ${stageWords(e)}. ${t(stageSay(e))}`)));
  return page("# Processing queue", q.expected && `${pct(Math.min(1, q.processed / q.expected))} of the 2026 season is processed: ${int(q.processed)} of about ${about(q.expected)} matches.${q.perDay ? ` About ${about(q.perDay)} matches a day at the present pace.` : ""}`,
    q.updated && `Updated ${new Date(q.updated).toISOString().slice(0, 16).replace("T", " ")} UTC; a new version comes every hour. The order can change, and we promise no dates.`,
    list([`Page: ${x.site}/queue`, `One team or event: ${x.site}/queue?q=177`, `The same as JSON, with the teams of each event: ${PUBLIC_DATA}queue.json`]),
    now.length > 0 && "## Being worked on now", now.length > 0 && table(["Event", "Step", "Played", "Matches"], now.map((e) => [link(e), STAGE[e.stage].word, t(whereWhen(e)), int(e.matches)])),
    line.length > 0 && "## In line", line.length > 0 && table(["Place", "Event", "Played", "Matches"], line.map((e) => [e.at, `${link(e)}${e.weak ? " \\*" : ""}`, t(whereWhen(e)), int(e.matches)])), line.some((e) => e.weak) && `\\* ${WEAK}`,
    aside.length > 0 && "## Not in line", list(aside.map((e) => `${link(e)}: ${STAGE[e.stage].say}.`)));
}

// the pages by path; the tabs of an event, a team and a match are one text
const TABS = { event: /^(?:scouting|matches|rankings|teams|numbers)$/, team: /^(?:auto|matches|compare)$/, match: /^(?:play|robots|auto|\d{1,6})(?:\/\d{1,6})?$/ };
export function pageOf(path) {
  let p;
  try { p = path.split("/").filter(Boolean).map(decodeURIComponent); } catch { return null; }
  const [name, arg, ...tab] = p;
  if (!name) return (x) => home(x);
  if (name === "events" && !tab.length && (!arg || Object.hasOwn(GAMES, arg))) return (x) => calendarPage(x, arg);
  if (name === "teams" && !tab.length && Object.hasOwn(GAMES, arg ?? "")) return (x) => teamsOf(x, arg);
  if (p.length === 1 && path !== "/data/") return { __proto__: null, teams, data, queue }[name] || null;
  const one = { __proto__: null, event, team, match }[name];
  return one && arg && (!tab.length || TABS[name].test(tab.join("/"))) ? (x) => one(x, arg) : null;
}

// ------------------------------------------------------------------ the answer
// data: the Worker's own answer to a /data/ request, so both use one cache and one list of files that may be read
export async function markdownPage(request, env, data) {
  const url = new URL(request.url), path = url.pathname.slice(MD_PREFIX.length) || "/", accept = request.headers.get("Accept") || "";
  const say = (status, text, headers = {}) => new Response(request.method === "HEAD" ? null : text, { status, headers: { "X-Content-Type-Options": "nosniff", "Content-Type": "text/markdown; charset=utf-8", "Cache-Control": "no-store", Vary: "Accept", ...headers } });
  // the zone's rule sends only requests that name text/markdown; anything else asked for this address itself
  if (!/text\/markdown/i.test(accept)) return say(404, "Not found\n", { "Content-Type": "text/plain; charset=utf-8" });
  if (request.method !== "GET" && request.method !== "HEAD") return say(405, "Method not allowed\n", { Allow: "GET, HEAD" });
  const asset = (p, init) => env.ASSETS.fetch(new Request(url.origin + p, init));
  if (!wantsMarkdown(accept)) return asset(path + url.search, { method: request.method, headers: request.headers });
  const make = pageOf(path), missing = () => say(404, `# Not found\n\nThere is no such page. Events: ${url.origin}/events. Teams: ${url.origin}/teams.\n`);
  if (!make) return missing();
  const read = async (name, version) => {
    const r = await data(new Request(`${url.origin}/data/${name}${version ? `?v=${encodeURIComponent(version)}` : ""}`));
    if (r.status !== 200 && r.status !== 404 && r.status !== 503) throw new Error(`${name}: ${r.status}`);
    return r.status === 200 ? r.text() : null;
  };
  // A calendar-only visit has no need for the large match index.
  const [name, arg] = path.split("/").filter(Boolean).map(decodeURIComponent);
  const seasons = name === "events" || name === "event" || (name === "teams" && arg) ? JSON.parse(await read("lists/seasons.json") || "null") : null;
  const year = arg?.slice(0, 4) || seasons?.default;
  const calendarOnly = seasons && !seasons.years[year]?.tracked;
  const index = calendarOnly ? "{}" : await read("index.json");
  if (!index) return say(503, "The data is not available at the moment.\n", { "Retry-After": "60" });
  const text = await make({ site: url.origin, index: compact(index), read, seasons, asset: async (p) => { const r = await asset(p); return r.ok ? r.text() : null; } });
  if (text === null) return missing();
  // the headers of the HTML page at the same address (build.py, _headers): policy, referrer, indexing
  const html = await asset(path, { method: "HEAD" }), same = {};
  for (const h of ["Content-Security-Policy", "Referrer-Policy", "X-Robots-Tag"]) if (html.headers.has(h)) same[h] = html.headers.get(h);
  if (text === UPDATING) return say(503, "This match is being updated. Try again in a few minutes.\n", { ...same, "Retry-After": "120" });
  return say(200, text, { ...same, "Cache-Control": "public, max-age=60" });
}
