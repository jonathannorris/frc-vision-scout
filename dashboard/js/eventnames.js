// Events as people know them: short name, district and week of the season, and the groups made of them. Used by the Events page
// (events.js) and the two search fields (search.js, landing.js); it imports only the small offseason.js, so the landing page stays light.
import { isOffseason, OFFSEASON } from "./offseason.js";
// a district event's name starts with its district: "ONT District North Bay Event"
const DISTRICTS = { ONT: "Ontario", CA: "California", FCH: "Chesapeake", FIN: "Indiana", ISR: "Israel", FIM: "Michigan", FMA: "Mid-Atlantic", NE: "New England", FNC: "North Carolina",
  PNW: "Pacific Northwest", PCH: "Peachtree", FSC: "South Carolina", FIT: "Texas", WIN: "Wisconsin", CHS: "Chesapeake", TX: "Texas" };
export const districtName = (code) => DISTRICTS[String(code).toUpperCase()] || code;
const PROVINCIALS = { oncmp1: "Provincials, Science", oncmp2: "Provincials, Technology", oncmp: "Ontario Provincial Championship" };
// a district's own championship: the letters before "cmp" in its key
const CMP = { on: "ONT", ca: "CA", ch: "FCH", ga: "PCH", in: "FIN", is: "ISR", mi: "FIM", mr: "FMA", nc: "FNC", ne: "NE", pn: "PNW", sc: "FSC", tx: "FIT", wi: "WIN" };
const HOUSTON = ["cmptx", "arc", "cur", "dal", "gal", "hop", "joh", "mil", "new"], CHAMPS = "Championship in Houston", REGIONALS = "Regionals", OTHER = "Other events";
const WEEK_1 = { 2026: "2026-03-02" }; // the Monday of the season's first week, as The Blue Alliance counts the weeks
const DAY = 86400000;

export const officialName = (key, e) => key === "2026oncmp" ? PROVINCIALS.oncmp : e.name || e.short_name || key;

// the week of the season an event is played in (1, 2, ...); null for a season without a first week here, and for an event
// moved out of the season (Israel's, to July 2026), which goes by its date
export function seasonWeek(key, start) {
  const first = WEEK_1[key.slice(0, 4)];
  if (!first || !start) return null;
  const w = Math.floor((Date.parse(start) - Date.parse(first)) / (7 * DAY)) + 1;
  return w > 0 && w <= 8 ? w : null;
}

// "Mid-Atlantic champs", with its division or half of the state where it has them; Ontario's are the provincials. The region is
// always in it: the team pages, the weeks and the Data page show the name without the district's heading
function champName(code, name, own) {
  const part = / - (.+?) Division/.exec(name) || /\b(Northern|Southern) State\b/.exec(name);
  return PROVINCIALS[code] || `${own} champs${part ? `, ${part[1].replace(/ Foundation$/, "")}` : ""}`;
}

const monthDay = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
export const shortDay = (d) => monthDay.format(new Date(`${d}T00:00:00Z`));

// one line of the index; info: the event's name, short_name, start_date and TBA type
export function eventLine(key, info) {
  if (isOffseason(info)) return { key, district: OFFSEASON, name: (info.name || info.short_name || key).trim(), week: null, start: info.start_date || "", order: 0 };
  const code = key.slice(4), name = info.name || "", houston = HOUSTON.includes(code), cmp = /^([a-z]{2})s?cmp\d?$/.exec(code), prefix = /^([A-Z]{2,4}) District /.exec(name);
  const own = cmp && CMP[cmp[1]] ? DISTRICTS[CMP[cmp[1]]] : code === "cancmp" ? DISTRICTS.CA : null;
  const district = houston ? CHAMPS : DISTRICTS[String(info.district).toUpperCase()] || own || (prefix ? DISTRICTS[prefix[1]] || `${prefix[1]} District` : info.event_type === 0 || info.type === "Regional" || /\bRegional\b/.test(name) ? REGIONALS : OTHER);
  const week = Number.isInteger(info.week) ? info.week + 1 : seasonWeek(key, info.start_date);
  return { key, district, name: own ? champName(code, name, own) : info.short_name || name || key, week: houston || week > 8 ? null : week, start: info.start_date || "", order: houston ? HOUSTON.indexOf(code) : 0 };
}

// [[heading, lines]]: districts by name with Ontario first, or weeks in order; then regionals, others, Houston and the off-season events
export function groupLines(lines, by) {
  const headOf = (l) => (l.district === CHAMPS || isOff(l) ? l.district : by === "week" ? (l.week ? `Week ${l.week}` : OTHER) : l.district);
  const rank = (h) => (h === OFFSEASON ? 10 : h === CHAMPS ? 9 : h === OTHER ? 8 : h === REGIONALS ? 7 : h === DISTRICTS.ONT ? 0 : 1);
  const heads = new Map();
  for (const l of [...lines].sort((a, b) => a.order - b.order || a.start.localeCompare(b.start) || a.name.localeCompare(b.name))) {
    const h = headOf(l);
    if (!heads.has(h)) heads.set(h, []);
    heads.get(h).push(l);
  }
  return [...heads].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b, "en", { numeric: true }));
}

export const isHouston = (line) => line.district === CHAMPS;
export const isOff = (line) => line.district === OFFSEASON;

// ------------------------------------------------------------------ the search fields (top bar, js/search.js; homepage, js/landing.js)
// In a list of results the region comes first, so that two championships are told apart at a glance: "ONT Provincials, Science",
// "MI State, DTE Energy", "TX District Champs, Apollo". The other lists keep the names of eventLine.
const REGION = { on: "ONT", ca: "CA", ch: "FCH", ga: "PCH", in: "IN", is: "ISR", mi: "MI", mr: "FMA", nc: "NC", ne: "NE", pn: "PNW", sc: "SC", tx: "TX", wi: "WI" };
function regionName(key, name, all) {
  const code = key.slice(4), m = /^([a-z]{2})s?cmp(\d?)$/.exec(code), at = code === "cancmp" ? "ca" : m && m[1], region = REGION[at];
  if (!region) return null;
  const half = /\b(Northern|Southern) State\b/.exec(name), part = / - (.+?) Division/.exec(name);
  const what = at === "on" ? "Provincials" : half ? half[0] : /\bState Championship\b/.test(name) ? "State" : "District Champs";
  // the last matches of a championship with divisions are an event of their own: the same key without a number
  const last = m && !m[2] && all.some((k) => k !== key && k.startsWith(key) && /^\d$/.test(k.slice(key.length)));
  return `${region} ${what}${part ? `, ${part[1].replace(/ (Foundation|Semiconductor)$/, "")}` : last ? ", Finals" : ""}`;
}
const wordsOf = (...texts) => texts.join(" ").normalize("NFD").replace(/[\u0300-\u036f']/g, "").replace(/ı/g, "i").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
export function eventDates({ start_date: a, end_date: b }) {
  if (!a) return "";
  if (!b || a === b) return shortDay(a);
  return a.slice(0, 7) === b.slice(0, 7) ? `${shortDay(a)}\u2013${+b.slice(8)}` : `${shortDay(a)} \u2013 ${shortDay(b)}`;
}
// "Albany, NY"; outside the USA and Canada the country, as The Blue Alliance's code for the region says little there ("34" for Istanbul)
export const placeOf = (e) => [e.city, !e.country || /^(USA|Canada)$/.test(e.country) ? e.state_prov : e.country].filter(Boolean).join(", ");
// the country as a search finds it: not the USA, where most events are; Türkiye by its older English name too
const countryWords = (c) => (!c || c === "USA" ? "" : c === "Türkiye" ? "Türkiye Turkey" : c);
// one event as the search fields show and find it. names: words of the names people use; also: words of the official name, the city and
// the country. all: the keys of every event here
export function searchEvent(key, info, all = []) {
  const line = eventLine(key, info), full = officialName(key, info), region = regionName(key, full, all), name = region || line.name, prefix = /^([A-Z]{2,4}) District /.exec(full);
  const extra = isOff(line) ? "offseason" : isHouston(line) ? "Championship champs worlds" : region ? `${CMP[key.slice(4, 6)]} champs championship districts dcmp${/State|Provincial/.test(name) ? " states" : ""}` : prefix ? prefix[1] : "";
  return { key, line, name, full: isOff(line) ? OFFSEASON : full, dates: eventDates(info), names: wordsOf(name, line.name, line.district, info.short_name || "", key, key.slice(4), whenOf(line), extra), also: wordsOf(info.name || full, info.city || "", countryWords(info.country)) };
}
// Combine the official list with anything already known locally. A queue entry may be in both.
export function searchCatalog(catalog, local = {}, waiting = []) {
  const current = catalog?.default ?? 2026, info = { ...local, ...catalog?.events };
  const stages = new Map(waiting.map((e) => [e.key, e.soon]));
  const keys = Object.keys(info);
  const label = (e) => {
    const year = e.key.slice(0, 4), other = +year !== current;
    return { ...e, other, name: other ? `${e.name} · ${year}` : e.name, soon: stages.get(e.key) };
  };
  return [...keys.map((k) => searchEvent(k, info[k], keys)), ...waiting.filter((e) => !info[e.key])].map(label);
}
// how well an event fits what was typed: 2 every typed word begins a word of its names, 1 with the official name, the city and the country too, 0 not
export function eventFit(ev, text) {
  const typed = wordsOf(text), all = (list) => typed.every((w) => list.some((x) => x.startsWith(w)));
  return !typed.length ? 0 : all(ev.names) ? 2 : all([...ev.names, ...ev.also]) ? 1 : 0;
}
// the events that fit, the best first; for "champs" Houston's come before the districts'
export function findEvents(events, text) {
  const champs = /^champ/i.test(text.trim());
  const byDate = (a, b) => (isHouston(a) && isHouston(b) ? a.order - b.order : a.start.localeCompare(b.start));
  const houston = /^championship$/i.test(text.trim());
  return events.map((ev) => ({ ev, fit: eventFit(ev, text) })).filter((x) => x.fit && (!houston || isHouston(x.ev.line))).sort((a, b) => !!a.ev.other - !!b.ev.other || b.fit - a.fit || (champs ? isHouston(b.ev.line) - isHouston(a.ev.line) : 0)
    || byDate(a.ev.line, b.ev.line) || a.ev.name.localeCompare(b.ev.name)).map((x) => x.ev);
}

// what stands beside the name: the week, or the date of an event outside the weeks; nothing for Houston's, under their heading
export const whenOf = (l) => (l.week ? `Week ${l.week}` : isHouston(l) || !l.start ? "" : shortDay(l.start));

// Events of The Blue Alliance's calendar with no place on the site: 2026isde3 and 2026isde4 were never played, 2026isde1 has no match videos
// (the owner's decision, 1 Jan 2027). dashboard/sitemap.py has the same list.
export const LEFT_OUT = new Set(["2026isde1", "2026isde3", "2026isde4"]);
export const listed = (calendar) => Object.fromEntries(Object.entries(calendar).filter(([key]) => !LEFT_OUT.has(key)));
