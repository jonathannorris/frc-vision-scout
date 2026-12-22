// The Events page (/events): one line per event, by district or by week of the season. Each line has a chart with a bar for
// every official match of the event, in order: as tall as the winning score (one scale for the whole page), in the colour
// of the alliance that won, brighter for playoffs, grey when the match is not tracked here. Reads index.json, the TBA event
// files and season.json, all loaded already or by home.js.
import { esc } from "./data.js";
import { TBA, teamLink } from "./tba.js";
import { loadSeason, seasonTiles, officialCount, int, plural } from "./home.js";
import { go } from "./route.js";

const $ = (id) => document.getElementById(id);
const DISTRICTS = { on: "Ontario", ca: "California", nc: "North Carolina" }; // by the letters of the event key, in this order
const PROVINCIALS = { oncmp1: "Provincials, Science", oncmp2: "Provincials, Technology", oncmp: "Provincial final" };
const HOUSTON = ["cmptx", "arc", "cur", "dal", "gal", "hop", "joh", "mil", "new"], CHAMPS = "Championship in Houston";
const WEEK_1 = { 2026: "2026-03-02" }; // the Monday of the season's first week, as The Blue Alliance counts the weeks
const DAY = 86400000, ORDER = { qm: 0, ef: 1, qf: 1, sf: 1, f: 2 };

// the week of the season an event is played in (1, 2, ...); null for a season without a first week here
export function seasonWeek(key, start) {
  const first = WEEK_1[key.slice(0, 4)];
  if (!first || !start) return null;
  const w = Math.floor((Date.parse(start) - Date.parse(first)) / (7 * DAY)) + 1;
  return w > 0 ? w : null;
}
const shortDay = (d) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const days = (a, b) => (!a ? "" : !b || a === b ? shortDay(a) : a.slice(0, 7) === b.slice(0, 7) ? `${shortDay(a)} to ${Number(b.slice(8))}` : `${shortDay(a)} to ${shortDay(b)}`);

// what one line shows, from the event's official matches; `tracked` is a set of match ids
export function eventLine(key, info, official, tracked) {
  const code = key.slice(4), houston = HOUSTON.includes(code);
  const matches = (official || []).filter((m) => m.played && m.red.score >= 0 && m.blue.score >= 0)
    .sort((a, b) => (ORDER[a.comp_level] ?? 1) - (ORDER[b.comp_level] ?? 1) || a.set - b.set || a.number - b.number)
    .map((m) => ({ id: m.key, label: m.label, red: m.red.score, blue: m.blue.score, top: Math.max(m.red.score, m.blue.score), winner: m.winner || "", playoff: m.comp_level !== "qm", tracked: tracked.has(m.key) }));
  const tops = matches.map((m) => m.top).sort((a, b) => a - b), best = matches.reduce((a, m) => (!a || m.top > a.top ? m : a), null);
  const wins = { red: [], blue: [] };
  for (const m of official || []) if (m.comp_level === "f" && m.played && wins[m.winner]) wins[m.winner].push(m[m.winner].teams);
  const side = wins.red.length > wins.blue.length ? "red" : "blue", won = wins[side].length >= 2 ? wins[side][wins[side].length - 1] : null;
  return { key, name: PROVINCIALS[code] || info.short_name || info.name || key, district: houston ? CHAMPS : DISTRICTS[code.slice(0, 2)] || "Other events",
    week: houston ? null : seasonWeek(key, info.start_date), start: info.start_date || "", order: houston ? HOUSTON.indexOf(code) : 0, dates: days(info.start_date, info.end_date),
    matches, typical: tops.length ? tops[tops.length >> 1] : null, best, won };
}

// [[heading, lines]], by district or by week; Houston's events come last either way
export function groupLines(lines, by) {
  const sorted = [...lines].sort((a, b) => a.order - b.order || a.start.localeCompare(b.start) || a.name.localeCompare(b.name));
  const heads = new Map((by === "week" ? [...new Set(sorted.map((l) => l.week).filter(Boolean))].sort((a, b) => a - b).map((w) => `Week ${w}`) : Object.values(DISTRICTS))
    .concat("Other events", CHAMPS).map((h) => [h, []]));
  for (const l of sorted) heads.get(l.district === CHAMPS ? CHAMPS : by === "week" ? (l.week ? `Week ${l.week}` : "Other events") : l.district).push(l);
  return [...heads].filter(([, list]) => list.length);
}

const GAP = 1.6; // between qualification matches and playoffs, in bars
const place = (l) => { let x = 0; return l.matches.map((m, i) => { if (i && m.playoff && !l.matches[i - 1].playoff) x += GAP; return x++; }); };
function chart(l, scale) {
  const xs = place(l), width = Math.max(40, (xs[xs.length - 1] ?? 0) + 1), d = {};
  l.matches.forEach((m, i) => { const c = m.tracked ? `${m.winner || "tie"}${m.playoff ? " po" : ""}` : "none"; (d[c] = d[c] || []).push(`M${xs[i].toFixed(1)} 100V${(100 - (m.top / scale) * 100).toFixed(1)}h.74V100`); });
  return `<svg viewBox="0 0 ${width.toFixed(1)} 100" preserveAspectRatio="none" aria-hidden="true">${Object.entries(d).map(([c, v]) => `<path class="${c}" d="${v.join("")}"/>`).join("")}</svg>`;
}

export class EventsView {
  constructor(app) { this.app = app; this.by = "district"; try { if (localStorage.getItem("eventsBy") === "week") this.by = "week"; } catch { /* no storage */ } }

  async show() {
    const index = this.app.index, body = $("eventsBody");
    let season;
    try { season = await loadSeason(index); } catch (e) {
      body.innerHTML = `<p class="error">Season numbers not available (${esc(e.message)}). Build them with <code>uv run python -m frc_vision_scout.dashboard_season</code>.</p>`;
      return;
    }
    const tracked = new Set(index.matches.map((m) => m.id)), all = season.season;
    this.lines = Object.keys(season.events).filter(Boolean).map((k) => {
      const t = TBA.events[k] || {};
      return { ...eventLine(k, { ...season.events[k], ...(index.events[k] || {}) }, t.matches, tracked), n: season.events[k].matches, official: officialCount(k) };
    });
    this.scale = Math.max(1, ...this.lines.flatMap((l) => l.matches.map((m) => m.top)));
    const nOff = this.lines.reduce((a, l) => a + (l.official || 0), 0);
    const inSeason = new Set(season.match_ids || []), missing = [...tracked].filter((id) => !inSeason.has(id)).length, gone = [...inSeason].filter((id) => !tracked.has(id)).length;
    body.innerHTML = `
      <div class="evs-top">
        <p><b>${int(tracked.size)}</b>${nOff ? ` of ${int(nOff)}` : ""} matches tracked, at <b>${int(this.lines.length)}</b> events with <b>${int(all.teams)}</b> teams.
          <span class="evs-key"><i></i>Not tracked yet</span></p>
        <div class="seg" id="evsBy" role="group" aria-label="Group the events by">
          <button type="button" data-by="district">By district</button><button type="button" data-by="week">By week</button></div>
      </div>
      <div class="evs-heads" aria-hidden="true"><span>Event</span><span></span><span>Typical win</span><span>Highest score</span><span>Won by</span><span>Tracked</span></div>
      <div id="evsList"></div>
      <details class="more"><summary><h2>More season numbers <span class="est-tag">tracked</span></h2></summary>
        ${missing || gone ? `<p class="note diff">These numbers cover ${plural(inSeason.size, "match", "matches")}; the match list has ${int(tracked.size)}. They match again after the next export.</p>` : ""}
        <div class="home-tiles">${seasonTiles(all, all.events)}</div></details>`;
    $("evsBy").onclick = (e) => { const b = e.target.closest("[data-by]"); if (!b) return; this.by = b.dataset.by; try { localStorage.setItem("eventsBy", this.by); } catch { /* no storage */ } this.list(); };
    this.list();
  }

  list() {
    for (const b of document.querySelectorAll("#evsBy [data-by]")) { b.classList.toggle("on", b.dataset.by === this.by); b.setAttribute("aria-pressed", String(b.dataset.by === this.by)); }
    $("evsList").innerHTML = groupLines(this.lines, this.by).map(([head, lines]) => `<section class="evs-group"><h2>${esc(head)}</h2>${lines.map((l) => this.line(l)).join("")}</section>`).join("");
    for (const el of document.querySelectorAll("#evsList .evl-chart")) this.hover(el, this.lines.find((l) => l.key === el.dataset.ek));
  }

  line(l) {
    const where = this.by === "week" ? (l.district === CHAMPS ? "" : l.district) : l.week ? `Week ${l.week}` : "";
    const b = l.best, high = b ? (b.tracked ? `<a href="/match/${encodeURIComponent(b.id)}">${int(b.top)}</a>` : int(b.top)) : "–";
    return `<article class="evl">
      <h3><a class="evl-name" href="/event/${encodeURIComponent(l.key)}">${esc(l.name)}</a><span>${esc([where, l.dates].filter(Boolean).join(", "))}</span></h3>
      <div class="evl-chart" data-ek="${esc(l.key)}">${chart(l, this.scale)}<output hidden></output></div>
      <dl>
        <div class="f-typ" title="The middle one of the winning scores"><dt>Typical win</dt><dd>${int(l.typical)}</dd></div>
        <div class="f-top"><dt>Highest score</dt><dd>${high}${b ? ` <span>${esc(b.label)}</span>` : ""}</dd></div>
        <div class="f-won"><dt>Won by</dt><dd>${l.won ? l.won.map((t) => teamLink(t, l.key)).join(" ") : "–"}</dd></div>
        <div class="f-n"><dt>Tracked</dt><dd>${int(l.n)}${l.official ? `<span> of ${int(l.official)}</span>` : ""}</dd></div>
      </dl></article>`;
  }

  // with a mouse, the match under the pointer is named and a click opens it; a tap opens the event, like the rest of the line
  hover(el, l) {
    const out = el.querySelector("output"), svg = el.querySelector("svg"), xs = place(l), width = svg.viewBox.baseVal.width;
    let at = null;
    const find = (e) => {
      const r = svg.getBoundingClientRect(), x = ((e.clientX - r.left) / r.width) * width, i = xs.findIndex((v) => x >= v - 0.13 && x < v + 0.87);
      return i < 0 ? null : { m: l.matches[i], px: ((xs[i] + 0.37) / width) * r.width, w: r.width };
    };
    el.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      const hit = find(e);
      at = hit && hit.m;
      out.hidden = !hit; el.classList.toggle("can", !!(at && at.tracked));
      if (!hit) return;
      out.innerHTML = `${esc(at.label)} <b class="red">${int(at.red)}</b> <b class="blue">${int(at.blue)}</b>${at.tracked ? "" : " not tracked"}`;
      out.style.left = `${Math.max(0, Math.min(hit.w - out.offsetWidth, hit.px - out.offsetWidth / 2))}px`;
    });
    el.addEventListener("pointerleave", () => { at = null; out.hidden = true; });
    el.addEventListener("click", () => go(at && at.tracked ? `/match/${encodeURIComponent(at.id)}` : `/event/${encodeURIComponent(l.key)}`));
  }
}
