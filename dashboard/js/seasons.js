// Only published fields and scoring tables belong here. The calendar works without either.
import { eventDates, eventLine, groupLines, isOff, officialName, placeOf, heldOnly } from "./eventnames.js";
import { dataUrl, fetchJson } from "./datahome.js";

export const GAMES = {
  2024: { scoring: false, field: null, periods: ["auto", "teleop"] },
  2025: { scoring: false, field: null, periods: ["auto", "teleop"] },
  2026: { scoring: true, field: "field.json", periods: ["auto", "shift1", "shift2", "shift3", "shift4", "shift5", "shift6", "post"] },
  2027: { scoring: false, field: null, periods: [] },
};

const lists = new Map();
function read(name) {
  if (!lists.has(name)) lists.set(name, fetchJson(dataUrl(`lists/${name}.json`), { cache: "no-cache" })
    .catch((e) => { lists.delete(name); throw e; }));
  return lists.get(name);
}

// Older exports (including the local one-event download) have just the tracked list.
export const loadSeasons = () => read("seasons").catch(() => ({ missing: true, default: 2026, years: { 2026: { tracked: true } } }));
export const loadCalendar = (year) => Object.hasOwn(GAMES, year) ? read(`season-${year}`).then(heldOnly) : Promise.resolve({});
export const loadEventSearch = () => read("event-search").then((d) => ({ ...d, events: heldOnly(d.events) }));

// A season's teams where we tracked no match (dashboard/season_teams.py), as objects with the file's own field names
export const seasonTeams = (d) => ({ ...d, teams: d.teams.map((r) => ({ ...Object.fromEntries(d.fields.map((f, i) => [f, r[i]])), team: String(r[0]) })) });
export const loadSeasonTeams = (year) => read(`teams-${year}`).then(seasonTeams);
// adds each team's place among these by EPA, the highest first. What shows as the same number shares a place
export function placed(teams, key = "pos") {
  const out = [...teams].sort((a, b) => b.epa - a.epa || a.team - b.team);
  out.forEach((t, i) => { t[key] = i && out[i - 1].epa === t.epa ? out[i - 1][key] : i + 1; });
  return out;
}

// the seasons beside a page's title. page: "events" or "teams"
export function yearLinks(years, active, page = "events") {
  return Object.keys(years).filter((y) => Object.hasOwn(GAMES, y)).map((y) => `<a href="/${page}/${y}"${+y === active ? ' aria-current="page"' : ""}>${y}</a>`).join("");
}

// Compare calendar dates in the visitor's time zone. Midnight to midnight may be 23 or 25 hours.
export function daysUntil(start, now = new Date()) {
  return start ? (Date.parse(start) - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000 : null;
}

export function calendarLines(calendar, now = new Date()) {
  return Object.entries(calendar).map(([key, e]) => ({
    ...eventLine(key, e), name: officialName(key, e), dates: eventDates(e), place: placeOf(e),
    past: daysUntil(e.end_date || e.start_date, now) < 0,
  }));
}

// In a season still being played, put the next week first, even after the first weekend.
export function calendarGroups(lines, by) {
  const groups = groupLines(lines, by);
  if (by === "week" && lines.some((l) => !l.past)) {
    const order = (a, b) => a.past - b.past || a.start.localeCompare(b.start);
    for (const [, rows] of groups) rows.sort(order);
    groups.sort((a, b) => isOff(a[1][0]) - isOff(b[1][0]) || order(a[1][0], b[1][0]));
  }
  return groups;
}

export function eventDetails(key, info) {
  const { district, week } = eventLine(key, info);
  const dates = [eventDates(info), key.slice(0, 4)].filter(Boolean).join(", ");
  return [dates, placeOf(info), district === "Regionals" ? "Regional" : district, week && `Week\u00a0${week}`].filter(Boolean).join(" · ");
}
