// The Blue Alliance: outbound links and the TBA data the exporter wrote (data/tba/<event>.json, meta.tba).
// The page never requests anything from TBA: links are plain <a target="_blank">, data comes from our own server.
import { dataUrl } from "./datahome.js";
import { loadJSON, loadSummary, teamEventKeys, esc } from "./data.js";
import { isOffseason, isUnofficialTeam, NOT_OFFICIAL } from "./offseason.js";

const SITE = "https://www.thebluealliance.com";
const EVENT_RE = /^(\d{4})[a-z0-9]{1,24}$/;
const MATCH_RE = /^\d{4}[a-z0-9]{1,24}_(?:qm\d{1,3}|(?:ef|qf|sf|f)\d{1,2}m\d{1,2})$/;
export const TBA = { events: {}, index: null };

// Event files listed in index.json; a missing or broken file just means no TBA data for that event.
// keys names the events a page needs (a match or event page needs one); null loads every event on older exports. Share pending and successful requests. A failure can be tried on the next visit.
const tbaLoads = new Map();
export async function loadTba(index, keys = null) {
  TBA.index = index;
  const evs = Object.entries(index.events || {}).filter(([ek, e]) => e.file && (!keys || keys.includes(ek)));
  const loaded = await Promise.all(evs.map(([ek, e]) => {
    if (!tbaLoads.has(ek)) tbaLoads.set(ek, loadJSON(dataUrl(e.file), index.generated_at)
      .then((d) => { TBA.events[ek] = d; return true; }, (err) => { tbaLoads.delete(ek); console.warn(`TBA data for ${ek}: ${err.message}`); }));
    return tbaLoads.get(ek);
  }));
  return loaded.every(Boolean);
}

// A summary never satisfies a request for a full event. Keep details already loaded on another page.
export async function loadTeams(index) {
  TBA.index = index;
  const teams = await loadSummary(index, "teams");
  if (!teams || Object.keys(index.events || {}).some((k) => index.events[k].file && !teams[k])) return loadTba(index);
  for (const [k, e] of Object.entries(teams)) TBA.events[k] ??= e;
  return true;
}

export function loadTeamEvents(index, teams) {
  const keys = new Set(teams.flatMap((t) => teamEventKeys(index, t)));
  // Official appearances include events where this team's video is missing.
  for (const [k, e] of Object.entries(TBA.events)) if (teams.some((t) => e.teams?.[t])) keys.add(k);
  return loadTba(index, [...keys]);
}

export function unpackScores(scores) {
  return Object.fromEntries(Object.entries(scores).map(([k, e]) => [k, {
    event: { type: e.type }, opr: e.opr ?? null,
    matches: e.matches.map(([key, comp_level, set, number, played, red, blue, winner, label]) =>
      ({ key, comp_level, set, number, played, red: { score: red }, blue: { score: blue }, winner, label })),
  }]));
}

export async function loadScores(index, keys) {
  TBA.index = index;
  const scores = await loadSummary(index, "scores");
  if (scores && keys.every((k) => !index.events[k].file || scores[k])) return { events: unpackScores(scores), complete: true };
  return { events: TBA.events, complete: await loadTba(index, keys) };
}

export const yearOf = (ek) => { const m = EVENT_RE.exec(ek || ""); return m ? +m[1] : null; };
export const teamUrl = (team, year) => `${SITE}/team/${+team}${year ? `/${year}` : ""}`;
export const matchUrl = (mk) => `${SITE}/match/${mk}`;
export const eventUrl = (ek) => `${SITE}/event/${ek}`;

const ext = (href, html, title, cls = "") => `<a class="tba ${cls}" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(title)}">${html}</a>`;

// js/offseason.js by the event's key: what index.json says of it, else its TBA file
const offInfo = (ek) => { const e = TBA.index?.events?.[ek]; return isOffseason(e) ? e : TBA.events[ek]?.event; };
export const offseasonAt = (ek) => isOffseason(offInfo(ek));
export const unofficialAt = (team, ek) => !!ek && isUnofficialTeam(team, offInfo(ek));

export function teamInfo(team, ek = null) {
  const t = String(team);
  if (ek && TBA.events[ek] && TBA.events[ek].teams && TBA.events[ek].teams[t]) return TBA.events[ek].teams[t];
  for (const e of Object.values(TBA.events)) if (e.teams && e.teams[t]) return e.teams[t];
  return null;
}
export function nickname(team, ek = null) { if (unofficialAt(team, ek)) return NOT_OFFICIAL; const i = teamInfo(team, ek); return i && i.nickname ? i.nickname : ""; }

// team number -> link to its TBA page for the season (text = the number); slot labels (R1 ...) stay plain text
export function tbaTeamLink(team, ek = null, { text = null, cls = "" } = {}) {
  const t = String(team ?? "");
  if (!/^\d{1,5}$/.test(t) || unofficialAt(t, ek)) return esc(text ?? t);
  const nick = nickname(t, ek), year = yearOf(ek);
  return ext(teamUrl(t, year), esc(text ?? t), `Team ${t}${nick ? ` (${nick})` : ""} on The Blue Alliance${year ? `, ${year}` : ""}`, cls);
}
// a team with its own page in the Teams view (it appears in an analysed match: index.json "teams") -> that page's
// hash route; null otherwise, and for a number that is no official team at event ek
export function teamPageHref(team, ek = null) {
  const t = String(team ?? "");
  return !unofficialAt(t, ek) && /^\d{1,5}$/.test(t) && TBA.index && TBA.index.teams && TBA.index.teams[t] ? `/team/${t}` : null;
}
// team number -> link to the team's page in the Teams view (a plain <a href="/team/N">: keyboard, middle-click and
// Back work); a team without a page there keeps the link to its TBA page (never the default team's page)
export function teamLink(team, ek = null, { text = null, cls = "" } = {}) {
  const t = String(team ?? ""), href = teamPageHref(t, ek);
  if (unofficialAt(t, ek)) return `<span class="unofficial ${cls}" title="${NOT_OFFICIAL}">${esc(text ?? t)}</span>`;
  if (!href) return tbaTeamLink(team, ek, { text, cls });
  const nick = nickname(t, ek);
  return `<a class="teamlink ${cls}" href="${href}" title="${esc(`Team ${t}${nick ? ` (${nick})` : ""}: open its page in Teams`)}">${esc(text ?? t)}</a>`;
}
export function nickSpan(team, ek = null) {
  const n = nickname(team, ek), href = teamPageHref(team, ek);
  if (!n) return "";
  return href ? `<a class="nick teamlink" href="${href}" title="${esc(`${n} (team ${team}): open its page in Teams`)}">${esc(n)}</a>`
    : `<span class="nick" title="${esc(n)}">${esc(n)}</span>`;
}
// a match (meta.json or index entry) -> link to its TBA match page; plain text when it has no TBA match key
export function matchLink(m, text = null, cls = "") {
  const mk = m && m.tba_match_key, label = text ?? (m && m.id) ?? "";
  if (!mk || !MATCH_RE.test(mk)) return esc(label);
  return ext(matchUrl(mk), esc(label), `${mk} on The Blue Alliance`, cls);
}
export function matchKeyLink(mk, text, cls = "") {
  return MATCH_RE.test(mk || "") ? ext(matchUrl(mk), esc(text), `${mk} on The Blue Alliance`, cls) : esc(text);
}
export function eventLink(ek, text = null, cls = "") {
  if (!EVENT_RE.test(ek || "")) return esc(text ?? ek ?? "");
  const e = eventSummary(ek);
  return ext(eventUrl(ek), esc(text ?? (e && e.name) ?? ek), `${e && e.name ? e.name + " — " : ""}${ek} on The Blue Alliance`, cls);
}
// beside the name at the top of an event's and a team's page, as on a match's
const mark = (link) => `<span class="mh-tba">${link}</span>`;
export const eventMark = (ek) => mark(eventLink(ek, "TBA"));
export const teamMark = (team) => (/^\d{1,5}$/.test(team) ? mark(tbaTeamLink(team, null, { text: "TBA" })) : "");
export function eventSummary(ek) {
  const full = TBA.events[ek] && TBA.events[ek].event;
  const idx = TBA.index && TBA.index.events && TBA.index.events[ek];
  return full || idx || null;
}
export function fmtDates(e) {
  if (!e || !e.start_date) return "";
  const d = (s) => new Date(`${s}T12:00:00`);
  const a = d(e.start_date), b = e.end_date ? d(e.end_date) : a;
  const md = { month: "short", day: "numeric" };
  if (a.getTime() === b.getTime()) return a.toLocaleDateString(undefined, { ...md, year: "numeric" });
  return `${a.toLocaleDateString(undefined, md)} – ${b.toLocaleDateString(undefined, { ...md, year: "numeric" })}`;
}
export function fmtMatchTime(unix) {
  if (!Number.isFinite(unix)) return "";
  return new Date(unix * 1000).toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" });
}

const AL = { red: "Red", blue: "Blue" };
const num = (v) => (v === null || v === undefined || !Number.isFinite(+v) ? "–" : String(v));
export function fmtDiff(d) {
  if (!Number.isFinite(d)) return `<span class="dim">–</span>`;
  if (d === 0) return `<span class="dim">0</span>`;
  return `<span class="diff">${d > 0 ? "+" : "−"}${Math.abs(d)}</span>`;
}
export const offTag = (txt = "official · TBA", status = "") => `<span class="off-tag" title="From The Blue Alliance (the official match results)${status ? `. ${esc(status)}` : ""}">${esc(txt)}</span>`;

// The official result of a match (meta.tba), one row per alliance. Empty string when the match has no event key.
// The match's page on FIRST's own results site. TBA's short division keys have longer codes there. FIRST numbers the playoffs in
// one run: the bracket's 13 matches, then the finals from 14; an event with finals only (Ontario's provincials) starts at 1.
const FIRST_CODE = { arc: "ARCHIMEDES", cur: "CURIE", dal: "DALY", gal: "GALILEO", hop: "HOPPER", joh: "JOHNSON", mil: "MILSTEIN", new: "NEWTON" };
export function firstUrl(mk, bracket = true) {
  const m = /^(\d{4})([a-z0-9]+)_(?:qm(\d+)|sf(\d+)m1|f1m(\d+))$/.exec(mk || "");
  if (!m) return null;
  const at = m[3] ? `qualifications/${m[3]}` : `playoffs/${m[4] || (bracket ? 13 : 0) + +m[5]}`;
  return `https://frc-events.firstinspires.org/${m[1]}/${FIRST_CODE[m[2]] || m[2].toUpperCase()}/${at}`;
}
const PARTS = [["Auto", "Auto", "autoCount"], ["Transition", "Trans", "transitionCount"], ["Shift 1", "S1", "shift1Count"], ["Shift 2", "S2", "shift2Count"], ["Shift 3", "S3", "shift3Count"], ["Shift 4", "S4", "shift4Count"], ["End game", "End", "endgameCount"]];
// The official result as a box score: a row per alliance, a column per part of the match, the score last. A fuel is a point, so a
// row adds up to its score. Tower, fouls and adjustment have a column only in a match where they gave points.
export function officialResult(meta) {
  const t = meta.tba, mk = meta.tba_match_key;
  if (!mk) return "";
  const ev = TBA.events[meta.event_key], bracket = !ev || !Array.isArray(ev.matches) || ev.matches.some((m) => /_sf\d/.test(m.key)), first = offseasonAt(meta.event_key) ? null : firstUrl(mk, bracket); // FIRST's results site is for official events
  const link = (url, text, name) => `<a href="${esc(url)}" target="_blank" rel="noopener" aria-label="This match on ${name}">${text}</a>`;
  const head = `<div class="or-h"><h2>Official result</h2>${link(matchUrl(mk), "TBA", "The Blue Alliance")}${first ? link(first, "FIRST", "FIRST's results site") : ""}</div>`;
  if (!t || t.red.score === null || t.blue.score === null) return `<div class="official">${head}<p class="dim">No official result yet.</p></div>`;
  const cols = PARTS.map(([name, short, k]) => [name, short, (t.red.hub || {})[k], (t.blue.hub || {})[k]]);
  for (const [name, short, k] of [["Tower", "Tower", "tower_points"], ["Fouls", "Fouls", "foul_points"], ["Adjustment", "Adj", "adjust_points"]]) if (t.red[k] || t.blue[k]) cols.push([name, short, t.red[k] || 0, t.blue[k] || 0]);
  const shown = cols.filter(([, , r, b]) => Number.isFinite(r) && Number.isFinite(b));
  const row = (a, i) => `<tr class="${a}${t.winner === a ? " w" : ""}"><th scope="row"><span>${AL[a]}</span></th>${shown.map((c) => `<td${c[i] ? "" : ` class="z"`}>${c[i]}</td>`).join("")}<td class="t">${num(t[a].score)}</td></tr>`;
  const rp = ["red", "blue"].filter((a) => Number.isFinite(t[a].rp)).map((a) => `${AL[a]}: ${t[a].rp} ranking point${t[a].rp === 1 ? "" : "s"}${(t[a].bonus_rp || []).length ? `, with ${t[a].bonus_rp.join(" and ")}` : ""}.`);
  const all = (k, one, many) => { const x = ["red", "blue"].flatMap((a) => t[a][k] || []); return x.length ? [`${x.length > 1 ? `${x.slice(0, -1).join(", ")} and ${x[x.length - 1]}` : x[0]} ${x.length > 1 ? many : one}.`] : []; };
  const notes = [...rp, ...all("surrogates", "played as a surrogate", "played as surrogates"), ...all("dqs", "was disqualified", "were disqualified")];
  if (shown.some((c) => c[0] === "Fouls")) notes.push("Fouls: points from the other alliance's fouls.");
  return `<div class="official">${head}
    <div class="or-box"><table${shown.length > 9 ? ` class="n11"` : ""}><thead><tr><td></td>${shown.map(([name, short]) => `<th scope="col">${name === short ? name : `<abbr title="${name}"><span class="l">${name}</span><span class="s">${short}</span></abbr>`}</th>`).join("")}<th scope="col" class="t">Score</th></tr></thead><tbody>${row("red", 2)}${row("blue", 3)}</tbody></table></div>
    ${notes.map((n) => `<p class="note small">${esc(n)}</p>`).join("")}</div>`;
}

// Official hub fuel per period (TBA) beside what the pipeline read off the broadcast's score bar
export function periodComparison(meta) {
  const t = meta.tba;
  if (!t || !t.periods) return "";
  const cells = (x) => `<td class="n off-col">${num((x || {}).official)}</td><td class="n">${num((x || {}).bar)}</td>`, hdr = `<th class="n off-col">Official</th><th class="n">Score bar</th>`;
  return `<table class="data periods"><thead><tr><th rowspan="2"></th><th colspan="2" class="al-h red">Red</th><th colspan="2" class="al-h blue">Blue</th></tr><tr>${hdr}${hdr}</tr></thead><tbody>
    ${t.periods.map((r) => `<tr class="${r.period === "total" ? "tot" : ""}"><td>${esc(r.label)}</td>${cells(r.red)}${cells(r.blue)}</tr>`).join("")}</tbody></table>
    <p class="note small">The score bar is read from the broadcast and stops at the buzzer. The official count includes the fuel still falling through the hub.</p>`;
}
