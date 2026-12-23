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
// The match's page on FIRST's own results site. TBA's short division keys have longer codes there. FIRST numbers the playoffs in
// one run: the bracket's 13 matches, then the finals from 14; an event with finals only (Ontario's provincials) starts at 1.
const FIRST_CODE = { arc: "ARCHIMEDES", cur: "CURIE", dal: "DALY", gal: "GALILEO", hop: "HOPPER", joh: "JOHNSON", mil: "MILSTEIN", new: "NEWTON" };
export function firstUrl(mk, bracket = true) {
  const m = /^(\d{4})([a-z0-9]+)_(?:qm(\d+)|sf(\d+)m1|f1m(\d+))$/.exec(mk || "");
  if (!m) return null;
  const at = m[3] ? `qualifications/${m[3]}` : `playoffs/${m[4] || (bracket ? 13 : 0) + +m[5]}`;
  return `https://frc-events.firstinspires.org/${m[1]}/${FIRST_CODE[m[2]] || m[2].toUpperCase()}/${at}`;
}
const PARTS = [["Auto", "autoCount"], ["Transition", "transitionCount"], ["Shift 1", "shift1Count"], ["Shift 2", "shift2Count"], ["Shift 3", "shift3Count"], ["Shift 4", "shift4Count"], ["End game", "endgameCount"]];
// The official result: both scores, then where the points came from, red growing to the left and blue to the right. A fuel is a
// point, so the rows add up to the score.
export function officialResult(meta) {
  const t = meta.tba, mk = meta.tba_match_key;
  if (!mk) return "";
  const ev = TBA.events[meta.event_key], bracket = !ev || !Array.isArray(ev.matches) || ev.matches.some((m) => /_sf\d/.test(m.key)), first = firstUrl(mk, bracket);
  const links = `<p class="or-links"><a class="ec-more" href="${esc(matchUrl(mk))}" target="_blank" rel="noopener">The Blue Alliance</a>${first ? `<a class="ec-more" href="${esc(first)}" target="_blank" rel="noopener">FIRST results</a>` : ""}</p>`;
  if (!t || t.red.score === null || t.blue.score === null) return `<div class="official"><h2>Official result</h2><p class="dim">No official result yet.</p>${links}</div>`;
  const rows = PARTS.map(([name, k]) => [name, (t.red.hub || {})[k], (t.blue.hub || {})[k]]);
  rows.push(["Tower", t.red.tower_points, t.blue.tower_points], ["Fouls", t.red.foul_points, t.blue.foul_points]);
  if (t.red.adjust_points || t.blue.adjust_points) rows.push(["Adjustment", t.red.adjust_points, t.blue.adjust_points]);
  const shown = rows.filter(([, r, b]) => Number.isFinite(r) && Number.isFinite(b)), top = Math.max(1, ...shown.flatMap(([, r, b]) => [r, b])), w = (v) => `${((Math.max(0, v) / top) * 100).toFixed(1)}%`;
  const side = (a) => { const x = t[a], won = t.winner === a; return `<div class="${a}${won ? " w" : ""}"><b>${num(x.score)}</b><span>${won ? "won" : t.winner ? "" : "tied"}</span>${Number.isFinite(x.rp) ? `<small><i>${x.rp}</i> ranking point${x.rp === 1 ? "" : "s"}${(x.bonus_rp || []).length ? `, with ${esc(x.bonus_rp.join(" and "))}` : ""}</small>` : ""}</div>`; };
  const notes = ["red", "blue"].flatMap((a) => [...(t[a].surrogates || []).map((n) => `${n} played as a surrogate.`), ...(t[a].dqs || []).map((n) => `${n} was disqualified.`)]);
  return `<div class="official"><h2>Official result</h2>
    <div class="or-top">${side("red")}${side("blue")}</div>
    <div class="or-rows">${shown.map(([name, r, b]) => `<div class="r"><b class="${r > b ? "m" : ""}">${r}</b><span class="red"><i style="width:${w(r)}"></i></span><em>${name}</em><span class="blue"><i style="width:${w(b)}"></i></span><b class="${b > r ? "m" : ""}">${b}</b></div>`).join("")}</div>
    <p class="note small">Points, by part of the match. Points from fouls are for the other alliance's fouls.${notes.length ? ` ${esc(notes.join(" "))}` : ""}</p>${links}</div>`;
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
