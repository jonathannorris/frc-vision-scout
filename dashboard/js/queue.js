// The events of the season that are not processed yet, from /data/queue.json, which is made anew every hour, apart from the exports. Used by the
// Queue page (queuepage.js), the Events page, an unprocessed event's page, the search and the team pages. The file is a help and never needed: when
// it is missing or not what it should be, loadQueue gives null and every page is as it was before there was one.
// An event of index.json is on the site, whatever queue.json still says about it: index.json wins (waiting()). So an event that goes live needs
// no change here.
import { dataUrl } from "./datahome.js";
import { esc, loadJSON } from "./data.js";
import { LEFT_OUT, eventLine, whenOf } from "./eventnames.js";
import { FIELDS, isOffseason } from "./offseason.js";

// ------------------------------------------------------------------ the stages
// what is being done now, in the order it is done; then the line; then the events that are in no line
export const STEPS = ["cameras", "finding", "naming", "checks"];
const LINE = ["next", "waiting"], ASIDE = ["hold", "unusable", "novideo"];
export const STAGE = {
  cameras: { word: "Placing the cameras", say: "We are working out where the cameras stand" },
  finding: { word: "Finding the robots", say: "We are finding the robots in its videos" },
  naming: { word: "Matching robots to teams", say: "We are working out which robot is which team" },
  checks: { word: "Final checks", say: "It is processed and in its last checks" },
  next: { word: "Up next", say: "It is one of the next to start" },
  waiting: { word: "In line", say: "" },
  hold: { word: "On hold", say: "It is on hold and has no place in line for now" },
  unusable: { word: "Trying another way", say: "Its video does not show the whole field well, so we are trying other ways to follow the robots" },
  novideo: { word: "No video", say: "We know of no match videos of it, or only a few, so it can't be processed" },
};
export const WEAK = "Hard to follow on video: it may come late or be incomplete.";
// the reason of this event (`why` in the file), or what its stage says in general; no full stop
export const reasonOf = (e) => e.why || STAGE[e.stage].say;
export const isWorking = (e) => STEPS.includes(e.stage), isInLine = (e) => LINE.includes(e.stage), isAside = (e) => ASIDE.includes(e.stage);

// ------------------------------------------------------------------ the file
const KEY = /^\d{4}[a-z0-9]{2,12}$/, num = (v) => (Number.isFinite(v) && v >= 0 ? v : 0), text = (v) => (typeof v === "string" ? v : "");
// what the pages use of the file, or null if it is not a queue. An entry that cannot be read is left out; a stage we do not know is "waiting"
export function readQueue(raw) {
  if (!raw || typeof raw !== "object" || !Array.isArray(raw.queue)) return null;
  const list = (v) => (Array.isArray(v) ? v : []);
  return {
    updated: Date.parse(raw.updated) || null, processed: num(raw.processed), expected: num(raw.expected_total), site: raw.on_site || {},
    perDay: raw.hours_counted > 0 ? (num(raw.last24) / raw.hours_counted) * 24 : 0,
    hours: list(raw.by_hour).filter((h) => Array.isArray(h) && Date.parse(h[0]) && Number.isFinite(h[1])).map(([at, n]) => ({ at: Date.parse(at), n })),
    events: list(raw.queue).filter((e) => e && KEY.test(e.event) && !LEFT_OUT.has(e.event)).map((e) => ({
      key: e.event, name: text(e.name) || e.event, start: /^\d{4}-\d\d-\d\d$/.test(e.start) ? e.start : "", place: text(e.place), stage: STAGE[e.stage] ? e.stage : "waiting", matches: num(e.matches), expected: num(e.expected),
      weak: e.view === "weak", teams: list(e.teams).map(String), found: num(e.found), named: num(e.named), total: num(e.total), why: text(e.why).slice(0, 200), ...(isOffseason(e) ? { [FIELDS.offseason]: true } : {}),
    })),
    redo: readRedo(raw.redo),
    added: list(raw.added).filter((e) => e && KEY.test(e.event)).map((e) => ({ key: e.event, name: text(e.name) || e.event, matches: num(e.matches), at: Date.parse(e.processed) || null })),
  };
}

// ------------------------------------------------------------------ the redo
// Every event of the site is gone through again with a newer version (queue.json `redo`, in the order it is done). null when the file says nothing
// of it, and when every event is live: then nothing on the site speaks of it any more.
// at: its place among those not begun (1 is next); ahead, matchesAhead: events and matches still to do before it, those under way included
const REDO = ["waiting", "redoing", "checks", "live"];
export function readRedo(raw) {
  const events = (Array.isArray(raw?.events) ? raw.events : []).filter((e) => e && KEY.test(e.event)).map((e) => ({
    key: e.event, name: text(e.name) || e.event, group: text(e.group) || "The other events", matches: num(e.matches), stage: REDO.includes(e.stage) ? e.stage : "waiting",
    done: Math.min(num(e.done), num(e.matches)), when: Date.parse(e.at) || null,
  }));
  if (!events.some((e) => e.stage !== "live")) return null;
  const now = events.filter(isRedoing), line = events.filter((e) => e.stage === "waiting"), sum = (list, of) => list.reduce((a, e) => a + of(e), 0);
  let before = sum(now, (e) => e.matches - e.done);
  line.forEach((e, i) => { Object.assign(e, { at: i + 1, ahead: now.length + i, matchesAhead: before }); before += e.matches - e.done; });
  const live = events.filter((e) => e.stage === "live").sort((a, b) => (b.when || 0) - (a.when || 0));
  const total = num(raw.matches) || sum(events, (e) => e.matches);
  return { events, now, line, live, matches: total, done: Math.min(num(raw.done), total) };
}
export const isRedoing = (e) => e.stage === "redoing" || e.stage === "checks";
export const redoOf = (q, key) => q?.redo?.events.find((e) => e.key === key) || null;
// the line's groups in their order: [["Ontario", [...]], ...]
export function redoGroups(line) {
  const by = new Map();
  for (const e of line) by.set(e.group, [...(by.get(e.group) || []), e]);
  return [...by];
}
// what happens and why, and what it means for the numbers on the site
export const REDO_SAY = "Every event is being processed again with an improved version, for better estimates of fuel per robot, autonomous fuel and scoring attempts (new for about 4,800 matches). An event’s numbers stay as they are until its new version is live, and then some of them can change.";
export const redoEvent = (e) => (!e || e.stage === "live" ? "" : `This event ${e.stage === "waiting" ? "will be" : "is being"} processed again, so some numbers can change.`);
const matchesOf = (n) => `${n.toLocaleString("en-US")} ${n === 1 ? "match" : "matches"}`;
export const redoWork = (e) => (e.stage === "checks" ? `${matchesOf(e.matches)}, in the last checks` : `${e.done.toLocaleString("en-US")} of ${matchesOf(e.matches)} done`);
// its turn in a sentence or two; `ago` says when it went live
export function redoSay(e, ago = null) {
  if (e.stage === "live") return ago && e.when ? `Its new version went live ${ago(e.when)}.` : "Its new version is live.";
  if (e.stage === "checks") return "It has been processed again and is in its last checks.";
  if (e.stage === "redoing") return `It is being processed again now: ${redoWork(e)}.`;
  const n = e.matchesAhead, before = !n ? "" : n === 1 ? " 1 match comes before it." : ` ${n >= 100 ? "About " : ""}${about(n)} matches come before it.`;
  return `It is ${e.at === 1 ? "next" : nth(e.at)} in line to be processed again.${before}`;
}

// the events that are not on the site, each with its place: work under way first, then the line (at: 1 is the next to start; ahead, matchesAhead:
// what comes before it, with the work under way), then the events outside the line
export function waiting(q, index) {
  if (!q) return [];
  const left = q.events.filter((e) => !(index.events || {})[e.key]), now = left.filter(isWorking).sort((a, b) => STEPS.indexOf(b.stage) - STEPS.indexOf(a.stage));
  const line = [...left.filter((e) => e.stage === "next"), ...left.filter((e) => e.stage === "waiting")], out = [...now];
  let before = now.reduce((a, e) => a + e.expected, 0);
  line.forEach((e, i) => { out.push({ ...e, at: i + 1, ahead: now.length + i, matchesAhead: before }); before += e.expected; });
  return [...out, ...left.filter(isAside)];
}

let asked = null, askedAt = 0;
const FRESH = 5 * 60000; // as long as the site's own copy lives
// the queue, or null. One request serves every page for a few minutes; a failed one is tried again by the next page
export function loadQueue(now = Date.now()) {
  if (!asked || now - askedAt > FRESH) { askedAt = now; asked = loadJSON(dataUrl("queue.json")).then(readQueue).catch(() => null).then((q) => { if (!q) asked = null; return q; }); }
  return asked;
}

// ------------------------------------------------------------------ words
// "FIM District Troy Event #2" -> "Troy #2", "St. Louis Regional" -> "St. Louis": as The Blue Alliance shortens its names, which queue.json does not have
export const shortName = (name) => name.replace(/^[A-Z]{2,4} District (?=.)/, "").replace(/ Event(?= #\d|$)/, "").replace(/^Regional (?=.)| Regional$/, "");
// an entry as the rest of the site knows events (eventnames.js, tba.js fmtDates)
export function infoOf(e) {
  const p = e.place.split(", "), country = p.pop();
  return { name: e.name, short_name: shortName(e.name), start_date: e.start, state_prov: p[0] || "", country, ...(isOffseason(e) ? { [FIELDS.offseason]: true } : {}) };
}
export const lineOf = (e) => ({ ...eventLine(e.key, infoOf(e)), queued: e });
export const nth = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? "th" : { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th"}`;
// its stage and place in a few words: "In line, 31st"
export const stageWords = (e) => (e.at ? `${STAGE[e.stage].word}, ${nth(e.at)}` : STAGE[e.stage].word);
export const about = (n) => (n >= 1000 ? Math.round(n / 100) * 100 : n >= 100 ? Math.round(n / 10) * 10 : n).toLocaleString("en-US");
// the same as a sentence or two
export function stageSay(e) {
  const now = e.ahead - e.at + 1, place = !e.at ? "" : e.ahead ? `It is ${nth(e.at)} in line${now > 0 ? `, after the ${now} being worked on` : ""}. About ${about(e.matchesAhead)} matches come before it.` : "It is first in line.";
  const say = reasonOf(e);
  return [say && `${say}.`, place].filter(Boolean).join(" ");
}
const playedOf = (e) => whenOf(lineOf(e)).replace(/^Week/, "Played week");
export const whereWhen = (e) => [playedOf(e), e.place.replace(/, (USA|Canada)$/, "")].filter(Boolean).join(", ");
// links to some waiting events, with their places: "Troy (in line, 31st) and Midland (final checks)"
export const soonLinks = (events) => events.map((e) => `<a href="/event/${encodeURIComponent(e.key)}">${esc(lineOf(e).name)}</a> <span class="nb">(${stageWords(e).replace(/^./, (c) => c.toLowerCase())})</span>`).reduce((a, x, i, l) => a + (i ? (i === l.length - 1 ? " and " : ", ") : "") + x, "");
// how far the work on an event is: a share of each step, in the order of STEPS. Only finding and naming are counted; the cameras' step is not
export function stepsDone(e) {
  const at = STEPS.indexOf(e.stage), share = !e.total ? null : e.stage === "finding" ? e.found / e.total : e.stage === "naming" ? e.named / e.total : null;
  return STEPS.map((_, i) => (i < at ? 1 : i > at ? 0 : share === null ? null : Math.min(1, share)));
}

// ------------------------------------------------------------------ search
const wordsOf = (s) => s.normalize("NFD").replace(/[\u0300-\u036f']/g, "").replace(/ı/g, "i").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
// the waiting events that fit what was typed: a number is a team, anything else is words of the name, the place or the key
export function findQueued(events, typed) {
  const q = typed.trim(), team = teamIn(q);
  if (!q) return [];
  if (team) return events.filter((e) => e.teams.includes(team));
  const want = wordsOf(q);
  return !want.length ? [] : events.filter((e) => { const l = lineOf(e), have = wordsOf([e.name, l.name, l.district, e.place, e.key, e.key.slice(4), whenOf(l)].join(" ")); return want.every((w) => have.some((h) => h.startsWith(w))); });
}
// "177", "team 177", "frc177" -> "177"; null when it is not a team number
export const teamIn = (typed) => { const m = /^(?:team|frc)?\s*#?\s*0*([1-9]\d{0,4})$/i.exec(typed.trim()); return m && m[1]; };
