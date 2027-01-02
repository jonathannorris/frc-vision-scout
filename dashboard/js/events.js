// /events[/<year>]. Only a season with tracking needs the match index and its official results.
import { esc } from "./data.js";
import { loadScores } from "./tba.js";
import { eventLine, groupLines, isHouston, isOff, whenOf } from "./eventnames.js";
import { measuresOf, strengthList, strengths } from "./strength.js";
import { officialTeams } from "./datapage.js";
import { OFFSEASON } from "./offseason.js";
import { loadSeason, int, plural } from "./home.js";
import { seasonFigures } from "./seasonnumbers.js";
import { GAMES, calendarLines, calendarGroups, yearLinks } from "./seasons.js";

const $ = (id) => document.getElementById(id);
// the event's matches as a small chart: a bar for every official match in order, as tall as the winning score (one scale for
// all events), in the winner's colour, brighter for playoffs, grey when the match is not tracked here
const ORDER = { qm: 0, ef: 1, qf: 1, sf: 1, f: 2 };
export function bars(official, tracked) {
  return (official || []).filter((m) => m.played && m.red.score >= 0 && m.blue.score >= 0)
    .sort((a, b) => (ORDER[a.comp_level] ?? 1) - (ORDER[b.comp_level] ?? 1) || a.set - b.set || a.number - b.number)
    .map((m) => ({ top: Math.max(m.red.score, m.blue.score), cls: tracked.has(m.key) ? `${m.winner || "tie"}${m.comp_level === "qm" ? "" : " po"}` : "none" }));
}
function spark(list, scale) {
  const d = {}, n = Math.max(24, list.length);
  list.forEach((b, i) => { (d[b.cls] = d[b.cls] || []).push(`M${i} 100V${(100 - (b.top / scale) * 100).toFixed(0)}h.8V100`); });
  return `<svg viewBox="0 0 ${n} 100" preserveAspectRatio="none" aria-hidden="true">${Object.entries(d).map(([c, v]) => `<path class="${c}" d="${v.join("")}"/>`).join("")}</svg>`;
}

// the groups a visitor has open on a phone, kept in this browser: {district: [headings], week: [headings]}; a way of grouping that is
// not there yet opens its first group. What was kept may be anything
export function openedFrom(text) {
  let v = null;
  try { v = JSON.parse(text); } catch { /* not ours */ }
  const opened = {};
  for (const k of ["district", "week"]) if (Array.isArray(v?.[k])) {
    const heads = v[k].filter((h) => typeof h === "string" && h);
    if (heads.length || !v[k].length) opened[k] = heads; // [] is a choice to close them all
  }
  return opened;
}
// Every season shares the choice. One without any of the kept groups (a district that is newer) opens its first
export function openGroups(heads, kept) {
  const here = kept && heads.filter((h) => kept.includes(h));
  return new Set(here && (here.length || !kept.length) ? here : heads.slice(0, 1));
}

export function calendarRow(l) {
  return `<li><a class="scheduled" href="/event/${encodeURIComponent(l.key)}"><b>${esc(l.name)}</b><span>${esc(l.dates)}</span><span>${esc(l.place)}</span></a></li>`;
}

const BY_KEY = "eventsGroup", OPEN_KEY = "eventsGroupOpen"; // one choice for all seasons

// the off-season events are the last group on the page: the lead's words lead there
export const offsLink = (n) => (n ? ` Also <button type="button" id="evsOff">${plural(n, "off-season event")}</button>.` : "");

export class EventsView {
  constructor(app) { this.app = app; }

  async show(year, seasons) {
    const app = this.app, turn = app.turn, meta = seasons.years[year], tracked = meta.tracked;
    const [calendar, index] = await Promise.all([meta.events ? app.calendar(year) : {}, tracked ? app.ensureIndex() : null]);
    if (turn !== app.turn) return;
    let season, results, keys = [];
    if (tracked) {
      const played = index.partial ? null : new Set(index.matches.map((m) => m.event_key));
      keys = Object.keys(index.events).filter((k) => k.startsWith(year) && (played ? played.has(k) : index.events[k].n));
      [season, results] = await Promise.all([GAMES[year].scoring ? loadSeason(index).catch(() => null) : null, loadScores(index, keys)]);
      if (turn !== app.turn) return;
      app.missingTba = !results.complete;
    }
    const ids = new Set((index?.partial ? season?.match_ids || [] : index?.matches.map((m) => m.id) || []).filter((id) => id.startsWith(year)));
    this.lines = keys.map((k) => ({
      ...eventLine(k, { ...calendar[k], ...season?.events[k], ...index.events[k], type: results.events[k]?.event?.type }),
      n: index.events[k].n ?? index.matches.filter((m) => m.event_key === k).length,
      official: results.events[k]?.matches?.length || 0, bars: bars(results.events[k]?.matches, ids),
    }));
    const here = new Set(keys);
    this.other = calendarLines(calendar).filter((l) => !here.has(l.key));
    const upcoming = this.other.some((l) => !l.past);
    // by strength: only a season with our numbers, its official events
    const S = season ? strengths(season, results.events) : new Map(), strong = this.strong = measuresOf(S).length ? { S, lines: new Map(this.lines.filter((l) => !isOff(l)).map((l) => [l.key, l])) } : null;
    this.pick ??= { measure: "fuel", rank: "8th", district: "", all: false };
    this.by = "week";
    this.opened = {};
    try {
      const by = localStorage.getItem(BY_KEY);
      if (by === "week" || by === "district" || (by === "strength" && strong)) this.by = by;
      this.opened = openedFrom(localStorage.getItem(OPEN_KEY));
    } catch { /* no storage */ }
    // the season is its official events; the off-season ones are only listed
    const inSeason = this.lines.filter((l) => !isOff(l)), offs = this.lines.length - inSeason.length;
    const nOff = inSeason.reduce((a, l) => a + (l.official || 0), 0);
    const n = inSeason.reduce((a, l) => a + l.n, 0);
    const all = season && season.season.matches === n && Object.keys(season.events).every((k) => k.startsWith(year)) && season.season;
    const game = meta.game ? `${meta.game[0]}${meta.game.slice(1).toLowerCase()} · ` : "";
    const lead = inSeason.length
      ? `${int(n)}${nOff ? ` of ${int(nOff)}` : ""} matches tracked at ${plural(inSeason.length, "event")}${all ? `, with ${int(officialTeams(season))} teams` : ""}.${offsLink(offs)} <a href="/queue">Which events come next?</a>`
      : `${plural(this.other.length, "event")}. ${upcoming ? "Dates may change." : "We haven’t tracked these matches yet."}`;
    app.setView("events");
    document.title = `${year} events · FRC Vision Scout`;
    $("evsYears").innerHTML = yearLinks(seasons.years, year);
    $("eventsBody").innerHTML = `
      <div class="evs-top">
        <p>${esc(game)}${lead}</p>
        <div class="seg" id="evsBy" role="group" aria-label="Group the events by">
          <button type="button" data-by="week">By week</button><button type="button" data-by="district">By district</button>${strong ? '<button type="button" data-by="strength">By strength</button>' : ""}</div>
      </div>
      ${keys.length && this.other.length ? `<details class="evs-extra"><summary>${plural(this.other.length, "event")} without tracking</summary><div id="evsOther"></div></details>` : ""}
      <div id="evsList"></div>
      <div id="evsStrong"></div>
      ${all ? seasonFigures(all) : ""}`;
    $("evsBy").onclick = (e) => { const b = e.target.closest("[data-by]"); if (!b) return; this.by = b.dataset.by; try { localStorage.setItem(BY_KEY, this.by); } catch { /* no storage */ } this.list(); };
    if ($("evsOff")) $("evsOff").onclick = () => {
      if (this.by === "strength") { this.by = "week"; this.list(); } // they have no place in that list
      const at = [...$("evsList").children].find((d) => d.querySelector("h2").textContent === OFFSEASON), head = at?.querySelector("summary");
      if (!head) return;
      if (!at.open) head.click();
      at.scrollIntoView({ block: "start" });
      head.focus({ preventScroll: true });
    };
    this.list();
  }

  list() {
    for (const b of document.querySelectorAll("#evsBy [data-by]")) { b.classList.toggle("on", b.dataset.by === this.by); b.setAttribute("aria-pressed", String(b.dataset.by === this.by)); }
    const strong = this.by === "strength";
    $("evsList").hidden = strong;
    $("evsStrong").hidden = !strong;
    if ($("evsOther")) $("evsOther").innerHTML = calendarGroups(this.other, strong ? "week" : this.by).map(([h, rows]) =>
      `<section><h2>${esc(h)}</h2><ul>${rows.map(calendarRow).join("")}</ul></section>`).join("");
    if (strong) { this.strength(); return; }
    const scale = Math.max(1, ...this.lines.flatMap((l) => l.bars.map((b) => b.top)));
    const tracked = this.lines.length > 0;
    const groups = tracked ? groupLines(this.lines, this.by) : calendarGroups(this.other, this.by);
    const heads = groups.map(([h]) => h), fold = (tracked ? this.lines : this.other).length > 40 && window.matchMedia("(max-width: 700px)").matches;
    const open = fold ? openGroups(heads, this.opened[this.by]) : new Set(heads);
    $("evsList").className = this.by;
    $("evsList").innerHTML = groups.map(([head, lines]) => `<details${open.has(head) ? " open" : ""}><summary><h2>${esc(head)}</h2><span class="c">${plural(lines.length, "event")}</span>${tracked ? '<span class="m">Matches</span>' : ""}</summary>
      <ul>${lines.map((l) => tracked ? this.line(l, scale) : calendarRow(l)).join("")}</ul></details>`).join("");
    $("evsList").onclick = !fold ? null : (e) => {
      const at = e.target.closest("summary"), i = at ? [...$("evsList").children].indexOf(at.parentElement) : -1;
      if (i < 0) return;
      if (at.parentElement.open) open.delete(heads[i]); else open.add(heads[i]);
      const elsewhere = (this.opened[this.by] || []).filter((h) => !heads.includes(h)); // open in another season
      this.opened[this.by] = [...elsewhere, ...heads.filter((h) => open.has(h))];
      try { localStorage.setItem(OPEN_KEY, JSON.stringify(this.opened)); } catch { /* no storage */ }
    };
  }

  strength(focus) {
    const el = $("evsStrong"), set = (v, back) => { Object.assign(this.pick, v); this.strength(back); };
    el.innerHTML = strengthList(this.strong.S, this.strong.lines, this.pick);
    el.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.rank) set({ rank: b.dataset.rank }, `[data-rank="${b.dataset.rank}"]`);
      else if (b.dataset.measure) set({ measure: b.dataset.measure }, `[data-measure="${b.dataset.measure}"]`);
      else if ("all" in b.dataset) { const n = el.querySelectorAll("li").length; set({ all: true }); el.querySelectorAll("li a")[n]?.focus({ preventScroll: true }); }
    };
    $("srDistrict").onchange = (e) => set({ district: e.target.value }, "#srDistrict");
    if (focus) el.querySelector(focus)?.focus({ preventScroll: true });
  }

  line(l, scale) {
    const mid = this.by === "week" && !isOff(l) ? (isHouston(l) ? "" : l.district) : whenOf(l);
    return `<li><a href="/event/${encodeURIComponent(l.key)}"${l.official ? ` title="${int(l.n)} of ${int(l.official)} matches tracked"` : ""}><b>${esc(l.name)}</b>${spark(l.bars, scale)}<span class="mid">${esc(mid)}</span><span class="n">${int(l.n)}</span></a></li>`;
  }
}
