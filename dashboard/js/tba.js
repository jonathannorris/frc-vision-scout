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
// small, clearly labelled external link to the team's TBA page (beside a name that links inside the dashboard)
export function tbaMark(team, ek = null) {
  const t = String(team ?? "");
  if (!/^\d{1,5}$/.test(t) || !teamPageHref(t)) return "";
  return tbaTeamLink(t, ek, { text: "TBA", cls: "tba-mark" });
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
  if (!t) {
    return `<div class="official"><div class="off-head">${offTag("official")} <span class="dim">Official result not available here (${esc(meta.tba_status || "no TBA data")}).</span>
      ${matchLink(meta, "Open on TBA")}</div></div>`;
  }
  const ek = meta.event_key, per = t.periods || [];
  const tot = per.find((r) => r.period === "total");
  const played = t.red.score !== null && t.blue.score !== null;
  const win = t.winner ? `${AL[t.winner]} wins` : played ? "Tie" : "Not played yet";
  const rows = ["red", "blue"].map((a) => {
    const x = t[a], hub = x.hub || {}, bar = tot && tot[a] ? tot[a].bar : null;
    const fouls = [x.fouls && x.fouls.major ? `${x.fouls.major} major` : "", x.fouls && x.fouls.minor ? `${x.fouls.minor} minor` : ""].filter(Boolean).join(", ") || "none";
    const teams = x.teams.map((n) => `${teamLink(n, ek)}${x.surrogates.includes(n) ? `<sup title="surrogate">S</sup>` : ""}${x.dqs.includes(n) ? `<sup title="disqualified">DQ</sup>` : ""}`).join(" ");
    return `<tr class="${a}"><td><span class="al-dot ${a}"></span>${AL[a]}${t.winner === a ? ` <span class="win">win</span>` : ""}</td><td class="teams">${teams}</td>
      <td class="n"><b>${num(x.score)}</b></td>
      <td class="n">${num(hub.totalCount)} <span class="dim">(${num(hub.autoCount)} + ${num(hub.teleopCount)})</span></td>
      <td class="n">${num(bar)} ${Number.isFinite(bar) && Number.isFinite(hub.totalCount) ? fmtDiff(bar - hub.totalCount) : ""}</td>
      <td class="n">${num(x.tower_points)}</td><td class="n">${num(x.foul_points)}</td><td>${fouls}</td>
      <td class="n">${x.rp === null || x.rp === undefined ? "–" : `<b>${x.rp}</b>`}${x.bonus_rp && x.bonus_rp.length ? ` <span class="dim">${esc(x.bonus_rp.join(", "))}</span>` : ""}</td></tr>`;
  }).join("");
  const ev = eventSummary(ek);
  return `<div class="official">
    <div class="off-head"><b>${matchLink(meta, t.label || meta.id)}</b>${ev && ev.name ? ` <span class="dim">· ${eventLink(ek)}</span>` : ""}${t.time ? ` <span class="dim">· ${esc(fmtMatchTime(t.time))}</span>` : ""}
      <span class="sep"></span><span>${esc(win)}${played ? ` ${num(t.red.score)}–${num(t.blue.score)}` : ""}</span> ${offTag(undefined, meta.tba_status)}</div>
    <div class="table-wrap"><table class="data off"><thead><tr><th>Alliance</th><th>Teams</th><th class="n">Score</th><th class="n">Fuel <span class="dim">(auto + teleop)</span></th>
      <th class="n" title="the score bar's final fuel counter, read by the pipeline; it stops at the buzzer">Score bar fuel <span class="dim">Δ</span></th>
      <th class="n">Tower pts</th><th class="n" title="penalty points awarded to this alliance for the other alliance's fouls">Foul pts received</th><th>Fouls committed</th><th class="n">RP</th></tr></thead>
      <tbody>${rows}</tbody></table></div></div>`;
}

// Official hub fuel per period (TBA) beside the pipeline's counts for the same period
export function periodComparison(meta) {
  const t = meta.tba;
  if (!meta.tba_match_key) return "";
  if (!t || !t.periods) return `<p class="dim small">No official per-period fuel for this match (${esc(meta.tba_status || "no TBA data")}).</p>`;
  const BAR = { auto: "Auto", shift1: "S1", shift2: "S2", shift3: "S3", shift4: "S4", shift5: "S5", shift6: "S6", total: "" };
  const cells = (r, a) => {
    const x = r[a] || {}, tot = r.period === "total";
    return `<td class="n off-col">${tot ? `<b>${num(x.official)}</b>` : num(x.official)}</td><td class="n">${num(x.bar)}</td>
      <td class="n">${Number.isFinite(x.bar) && Number.isFinite(x.official) ? fmtDiff(x.bar - x.official) : "–"}</td>
      <td class="n dim">${num(x.launch)}</td>`;
  };
  const hdr = (a) => `<th class="n off-col">Official</th><th class="n" title="the broadcast's fuel counter, split at the score bar's own shift boundaries (when the balls were counted)">Score bar</th><th class="n" title="score bar minus official">Δ</th><th class="n" title="the same counted balls, placed in the period they were shot in, by estimate (the fuel stage's split, used for the per-robot estimates)">By shot <span class="est-tag">est.</span></th>`;
  const unc = ["red", "blue"].map((a) => (t[a].hub || {}).uncounted).filter((v) => Number.isFinite(v));
  return `<table class="data periods"><thead>
      <tr><th rowspan="2">Period</th><th rowspan="2" class="dim">Score bar</th><th colspan="4" class="al-h red">Red</th><th colspan="4" class="al-h blue">Blue</th></tr>
      <tr>${hdr("red")}${hdr("blue")}</tr></thead><tbody>
    ${t.periods.map((r) => `<tr class="${r.period === "total" ? "tot" : ""}"><td>${esc(r.label)}</td><td class="dim">${esc(BAR[r.period] ?? r.period)}</td>${cells(r, "red")}${cells(r, "blue")}</tr>`).join("")}
    </tbody></table>
    <p class="note small">${offTag()} Official = TBA's hub fuel counts per period (alliance totals only; TBA has no per-robot fuel, so every per-robot number on this page is an estimate).
      Score bar = the broadcast's fuel counter read by the pipeline, split at the bar's shift boundaries (S1 is the 10 s transition, S2–S5 are shifts 1–4, S6 the endgame).
      Δ = score bar − official: balls counted in the first seconds after an alliance's hub turns off are credited by TBA to the period before, and the bar stops at the buzzer while
      the official count includes balls still draining from the hub. By shot = the fuel stage's split of the same balls by the estimated time of the shot (balls shot before a boundary and counted after it move back a period).${unc.length ? ` TBA also reports "uncounted" fuel: red ${num(t.red.hub.uncounted)}, blue ${num(t.blue.hub.uncounted)} (in neither count).` : ""}</p>`;
}

// every TBA match of an event that a team played (or is scheduled for), in match order
export function teamMatches(ek, team) {
  const ev = TBA.events[ek];
  if (!ev || !ev.matches) return [];
  const t = +team;
  return ev.matches.filter((m) => ["red", "blue"].some((a) => m[a].teams.includes(t) || m[a].surrogates.includes(t)));
}

const eventsOf = (entries) => [...new Set(entries.map((e) => e.meta.event_key).filter(Boolean))];
const fixed = (v, d) => (Number.isFinite(+v) ? (+v).toFixed(d) : "–");

// Teams view, top: the team at each event of its analysed matches (TBA ranking, component OPRs vs the pipeline)
export function teamEventSummary(team, entries) {
  return eventsOf(entries).map((ek) => {
    const ev = TBA.events[ek], s = eventSummary(ek);
    const head = `<h3>${eventLink(ek)}${s && s.start_date ? ` <span class="dim">${esc(fmtDates(s))}</span>` : ""}</h3>`;
    if (!ev || !ev.ok) return `<div class="tba-panel">${head}<p class="dim small">No TBA data for this event (${esc((ev && ev.status) || (s && s.status) || "not exported")}).</p></div>`;
    const info = (ev.teams || {})[team] || {};
    const where = [info.city, info.state_prov, info.country].filter(Boolean).join(", ");
    const rk = ev.rankings && ev.rankings.teams[team];
    let rank = `<p class="dim small">No ranking for this team at this event.</p>`;
    if (rk) {
      const so = (ev.rankings.sort_names || []).map((n, i) => `${esc(n)} <b>${fixed(rk.sort[i], ev.rankings.sort_precision[i] ?? 2)}</b>`);
      const ex = (ev.rankings.extra_names || []).map((n, i) => `${esc(n)} <b>${rk.extra[i] ?? "–"}</b>`);
      rank = `<p><b>Rank ${rk.rank}</b> of ${ev.rankings.count} · record <b>${rk.wins}–${rk.losses}–${rk.ties}</b> <span class="dim">(W–L–T, ${rk.played} qualification matches${rk.dq ? `, ${rk.dq} DQ` : ""})</span></p>
        <p class="small">${[...so, ...ex].join(" · ")} <span class="dim">(TBA ranking; averages are over the team's alliances)</span></p>`;
    }
    const cp = ev.coprs && ev.coprs[team];
    let copr = "";
    if (cp) {
      const all = Object.values(ev.coprs).map((c) => c.fuel_total).filter(Number.isFinite).sort((a, b) => b - a);
      const pos = all.indexOf(cp.fuel_total) + 1;
      const mine = entries.filter((e) => e.meta.event_key === ek).map((e) => ({ id: e.meta.id, r: (e.meta.tables.scouting_summary || []).find((r) => r.slot === e.slot) }))
        .filter((x) => x.r && Number.isFinite(x.r.total_fuel_est));
      const avg = mine.length ? mine.reduce((s, x) => s + x.r.total_fuel_est, 0) / mine.length : null;
      copr = `<p class="small">Fuel per match from alliance totals <span class="dim">(TBA component OPR, all of the team's matches at this event)</span>:
          <b>${fixed(cp.fuel_total, 0)}</b> total <span class="dim">(rank ${pos} of ${all.length})</span> · ${fixed(cp.fuel_auto, 0)} auto · ${fixed(cp.fuel_teleop, 0)} teleop · OPR ${fixed(cp.points, 0)} points ${offTag("TBA")}</p>
        ${avg !== null ? `<p class="small">Pipeline, in the ${mine.length} analysed match${mine.length > 1 ? "es" : ""}: ~${avg.toFixed(0)} fuel per match <span class="dim">(${mine.map((x) => `${esc(x.id)} ~${x.r.total_fuel_est}`).join(", ")})</span> <span class="est-tag">estimate</span>
          <span class="dim">— both are estimates of the same thing by different methods: OPR solves alliance totals over many matches, the pipeline splits one match's counter by the shots seen.</span></p>` : ""}`;
    }
    return `<div class="tba-panel">${head}${where ? `<p class="dim small">${esc(info.nickname || "")}${info.nickname ? " · " : ""}${esc(where)}</p>` : ""}${rank}${copr}</div>`;
  }).join("");
}

// Teams view, bottom: every match the team has at the event (TBA), with the analysed ones marked
export function teamMatchList(team, entries, index) {
  const analysed = {};
  for (const m of index.matches) if (m.tba_match_key) analysed[m.tba_match_key] = m;
  const slotOf = Object.fromEntries((index.teams[team] || []).map((e) => [e.match, e.slot]));
  return eventsOf(entries).map((ek) => {
    const ev = TBA.events[ek];
    const list = teamMatches(ek, team);
    if (!ev || !list.length) return "";
    const t = +team;
    const nA = list.filter((m) => analysed[m.key]).length;
    const rows = list.map((m) => {
      const a = m.red.teams.includes(t) || m.red.surrogates.includes(t) ? "red" : "blue", o = a === "red" ? "blue" : "red";
      const own = m[a], opp = m[o], played = own.score !== null && opp.score !== null;
      const res = !played ? "" : m.winner === a ? "W" : m.winner === o ? "L" : "T";
      const mates = own.teams.filter((n) => n !== t).map((n) => teamLink(n, ek)).join(" ");
      const opps = opp.teams.map((n) => teamLink(n, ek)).join(" ");
      const an = analysed[m.key];
      const sur = own.surrogates.includes(t) ? ` <sup title="played as a surrogate">S</sup>` : "", dq = own.dqs.includes(t) ? ` <sup title="disqualified">DQ</sup>` : "";
      return `<tr class="${an ? "analysed" : ""}"><td>${matchKeyLink(m.key, m.label)}${sur}${dq}</td><td class="dim">${esc(fmtMatchTime(m.time))}</td>
        <td><span class="al-dot ${a}"></span>${AL[a]}</td><td class="teams">${mates}</td><td class="teams">${opps}</td>
        <td class="n">${played ? `${own.score}–${opp.score}` : `<span class="dim">not played</span>`}</td>
        <td class="res ${res}">${res}</td><td class="n">${own.rp ?? "–"}</td>
        <td>${an ? `<span class="done" title="this match has been analysed by the pipeline">analysed</span> <button type="button" class="link" data-play="${esc(an.id)}" data-slot="${esc(slotOf[an.id] || "")}">Replay ▸</button>` : `<span class="dim">–</span>`}</td></tr>`;
    }).join("");
    return `<h2>All matches at ${eventLink(ek)} <span class="dim small">${nA} of ${list.length} analysed · from TBA</span></h2>
      <div class="table-wrap"><table class="data tmatches"><thead><tr><th>Match</th><th>Time</th><th>Alliance</th><th>Partners</th><th>Opponents</th><th class="n">Score</th><th>Result</th><th class="n">RP</th><th>Pipeline</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }).join("");
}
