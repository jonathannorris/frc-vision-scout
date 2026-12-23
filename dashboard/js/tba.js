// The Blue Alliance: outbound links and the TBA data the exporter wrote (data/tba/<event>.json, meta.tba).
// The page never requests anything from TBA: links are plain <a target="_blank">, data comes from our own server.
import { loadJSON, esc } from "./data.js";

const SITE = "https://www.thebluealliance.com";
const EVENT_RE = /^(\d{4})[a-z0-9]{1,24}$/;
const MATCH_RE = /^\d{4}[a-z0-9]{1,24}_(?:qm\d{1,3}|(?:ef|qf|sf|f)\d{1,2}m\d{1,2})$/;
export const TBA = { events: {}, index: null };

// Event files listed in index.json; a missing or broken file just means no TBA data for that event.
// keys names the events a page needs (a match or event page needs one); null loads every event (home, teams, team
// and training pages, and the search box). Each file is requested once however often this is called, so a visitor who
// opens one match costs one event file, not all of them.
const tbaLoads = new Map(); // event key -> promise of its file being in TBA.events (or having failed)
export async function loadTba(index, keys = null) {
  TBA.index = index;
  const evs = Object.entries(index.events || {}).filter(([ek, e]) => e.file && (!keys || keys.includes(ek)));
  await Promise.all(evs.map(([ek, e]) => {
    if (!tbaLoads.has(ek)) tbaLoads.set(ek, loadJSON(`/data/${e.file}`, index.generated_at)
      .then((d) => { TBA.events[ek] = d; }, (err) => { console.warn(`TBA data for ${ek}: ${err.message}`); }));
    return tbaLoads.get(ek);
  }));
}

export const yearOf = (ek) => { const m = EVENT_RE.exec(ek || ""); return m ? +m[1] : null; };
export const teamUrl = (team, year) => `${SITE}/team/${+team}${year ? `/${year}` : ""}`;
export const matchUrl = (mk) => `${SITE}/match/${mk}`;
export const eventUrl = (ek) => `${SITE}/event/${ek}`;

const ext = (href, html, title, cls = "") => `<a class="tba ${cls}" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(title)}">${html}</a>`;

export function teamInfo(team, ek = null) {
  const t = String(team);
  if (ek && TBA.events[ek] && TBA.events[ek].teams && TBA.events[ek].teams[t]) return TBA.events[ek].teams[t];
  for (const e of Object.values(TBA.events)) if (e.teams && e.teams[t]) return e.teams[t];
  return null;
}
export function nickname(team, ek = null) { const i = teamInfo(team, ek); return i && i.nickname ? i.nickname : ""; }

// team number -> link to its TBA page for the season (text = the number); slot labels (R1 ...) stay plain text
export function tbaTeamLink(team, ek = null, { text = null, cls = "" } = {}) {
  const t = String(team ?? "");
  if (!/^\d{1,5}$/.test(t)) return esc(text ?? t);
  const nick = nickname(t, ek), year = yearOf(ek);
  return ext(teamUrl(t, year), esc(text ?? t), `Team ${t}${nick ? ` (${nick})` : ""} on The Blue Alliance${year ? `, ${year}` : ""}`, cls);
}
// a team with its own page in the Teams view (it appears in an analysed match: index.json "teams") -> that page's
// hash route; null otherwise
export function teamPageHref(team) {
  const t = String(team ?? "");
  return /^\d{1,5}$/.test(t) && TBA.index && TBA.index.teams && TBA.index.teams[t] ? `/team/${t}` : null;
}
// team number -> link to the team's page in the Teams view (a plain <a href="/team/N">: keyboard, middle-click and
// Back work); a team without a page there keeps the link to its TBA page (never the default team's page)
export function teamLink(team, ek = null, { text = null, cls = "" } = {}) {
  const t = String(team ?? ""), href = teamPageHref(t);
  if (!href) return tbaTeamLink(team, ek, { text, cls });
  const nick = nickname(t, ek);
  return `<a class="teamlink ${cls}" href="${href}" title="${esc(`Team ${t}${nick ? ` (${nick})` : ""}: open its page in Teams`)}">${esc(text ?? t)}</a>`;
}
export function nickSpan(team, ek = null) {
  const n = nickname(team, ek), href = teamPageHref(team);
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
export function officialResult(meta) {
  const t = meta.tba;
  if (!meta.tba_match_key) return "";
  if (!t || t.red.score === null || t.blue.score === null) return `<div class="official"><p class="dim">No official result yet. ${matchLink(meta, "The Blue Alliance")}</p></div>`;
  const hub = (a) => t[a].hub || {}, rows = [["Fuel in auto", (a) => hub(a).autoCount], ["Fuel after auto", (a) => hub(a).teleopCount], ["Tower points", (a) => t[a].tower_points], ["Points from fouls", (a) => t[a].foul_points], ["Ranking points", (a) => t[a].rp]];
  const cell = (a, v, o) => `<td class="${a}${Number.isFinite(v) && v > o ? " w" : ""}">${num(v)}</td>`;
  const note = (a) => [...(t[a].surrogates || []).map((n) => `${n} played as a surrogate`), ...(t[a].dqs || []).map((n) => `${n} was disqualified`)];
  const notes = [...note("red"), ...note("blue")];
  return `<div class="official"><h2>Official result</h2>
    <table class="off-t"><thead><tr><th class="red">Red</th><th></th><th class="blue">Blue</th></tr></thead><tbody>${rows.filter(([, f]) => Number.isFinite(f("red")) && Number.isFinite(f("blue"))).map(([name, f]) => `<tr>${cell("red", f("red"), f("blue"))}<th scope="row">${name}</th>${cell("blue", f("blue"), f("red"))}</tr>`).join("")}</tbody></table>
    <p class="note small">${notes.length ? `${esc(notes.join(". "))}. ` : ""}From ${matchLink(meta, "The Blue Alliance")}.</p></div>`;
}

// Official hub fuel per period (TBA) beside what the pipeline read off the broadcast's score bar
export function periodComparison(meta) {
  const t = meta.tba;
  if (!t || !t.periods) return "";
  const cells = (x) => `<td class="n off-col">${num((x || {}).official)}</td><td class="n">${num((x || {}).bar)}</td>`, hdr = `<th class="n off-col">Official</th><th class="n">Our count</th>`;
  return `<table class="data periods"><thead><tr><th rowspan="2"></th><th colspan="2" class="al-h red">Red</th><th colspan="2" class="al-h blue">Blue</th></tr><tr>${hdr}${hdr}</tr></thead><tbody>
    ${t.periods.map((r) => `<tr class="${r.period === "total" ? "tot" : ""}"><td>${esc(r.label)}</td>${cells(r.red)}${cells(r.blue)}</tr>`).join("")}</tbody></table>
    <p class="note small">Our count is read from the score on the broadcast. It stops at the buzzer; the official one also counts balls still falling through the hub.</p>`;
}
