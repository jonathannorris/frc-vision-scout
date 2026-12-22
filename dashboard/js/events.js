// The Events page (/events): an index of every event, one short line each, in columns by district or by week of the season.
// Made for a full season (about 200 events). Reads index.json, the TBA event files and season.json, all loaded already or
// by home.js.
import { esc } from "./data.js";
import { TBA } from "./tba.js";
import { loadSeason, seasonTiles, officialCount, int, plural } from "./home.js";

const $ = (id) => document.getElementById(id);
// a district event's name starts with its district: "ONT District North Bay Event"
const DISTRICTS = { ONT: "Ontario", CA: "California", FCH: "Chesapeake", FIN: "Indiana", ISR: "Israel", FIM: "Michigan", FMA: "Mid-Atlantic", NE: "New England", FNC: "North Carolina",
  PNW: "Pacific Northwest", PCH: "Peachtree", FSC: "South Carolina", FIT: "Texas", WIN: "Wisconsin" };
const PROVINCIALS = { oncmp1: "Provincials, Science", oncmp2: "Provincials, Technology", oncmp: "Provincial final" };
// a district's own championship: the letters before "cmp" in its key
const CMP = { on: "ONT", ca: "CA", ch: "FCH", ga: "PCH", in: "FIN", is: "ISR", mi: "FIM", mr: "FMA", nc: "FNC", ne: "NE", pn: "PNW", sc: "FSC", tx: "FIT", wi: "WIN" };
const HOUSTON = ["cmptx", "arc", "cur", "dal", "gal", "hop", "joh", "mil", "new"], CHAMPS = "Championship in Houston", REGIONALS = "Regionals", OTHER = "Other events";
const WEEK_1 = { 2026: "2026-03-02" }; // the Monday of the season's first week, as The Blue Alliance counts the weeks
const DAY = 86400000;

// the week of the season an event is played in (1, 2, ...); null for a season without a first week here, and for an event
// moved out of the season (Israel's, to July 2026), which goes by its date
export function seasonWeek(key, start) {
  const first = WEEK_1[key.slice(0, 4)];
  if (!first || !start) return null;
  const w = Math.floor((Date.parse(start) - Date.parse(first)) / (7 * DAY)) + 1;
  return w > 0 && w <= 8 ? w : null;
}

// "District champs", with its division or half of the state where it has them; Ontario's are the provincials
function champName(code, name) {
  const part = / - (.+?) Division/.exec(name) || /\b(Northern|Southern) State\b/.exec(name);
  return PROVINCIALS[code] || `District champs${part ? `, ${part[1].replace(/ Foundation$/, "")}` : ""}`;
}

const shortDay = (d) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

// one line of the index; info: the event's name, short_name, start_date and TBA type
export function eventLine(key, info) {
  const code = key.slice(4), name = info.name || "", houston = HOUSTON.includes(code), cmp = /^([a-z]{2})s?cmp\d?$/.exec(code), prefix = /^([A-Z]{2,4}) District /.exec(name);
  const own = cmp && CMP[cmp[1]] ? DISTRICTS[CMP[cmp[1]]] : code === "cancmp" ? DISTRICTS.CA : null;
  const district = houston ? CHAMPS : own || (prefix ? DISTRICTS[prefix[1]] || `${prefix[1]} District` : info.type === "Regional" ? REGIONALS : OTHER);
  return { key, district, name: own ? champName(code, name) : info.short_name || name || key, week: houston ? null : seasonWeek(key, info.start_date), start: info.start_date || "", order: houston ? HOUSTON.indexOf(code) : 0 };
}

// [[heading, lines]]: districts by name with Ontario first, or weeks in order; then regionals, others and Houston
export function groupLines(lines, by) {
  const headOf = (l) => (l.district === CHAMPS ? CHAMPS : by === "week" ? (l.week ? `Week ${l.week}` : OTHER) : l.district);
  const rank = (h) => (h === CHAMPS ? 9 : h === OTHER ? 8 : h === REGIONALS ? 7 : h === DISTRICTS.ONT ? 0 : 1);
  const heads = new Map();
  for (const l of [...lines].sort((a, b) => a.order - b.order || a.start.localeCompare(b.start) || a.name.localeCompare(b.name))) {
    const h = headOf(l);
    if (!heads.has(h)) heads.set(h, []);
    heads.get(h).push(l);
  }
  return [...heads].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b, "en", { numeric: true }));
}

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
    this.lines = Object.keys(season.events).filter(Boolean).map((k) => ({
      ...eventLine(k, { ...season.events[k], ...(index.events[k] || {}), type: ((TBA.events[k] || {}).event || {}).type }), n: season.events[k].matches, official: officialCount(k), bars: bars((TBA.events[k] || {}).matches, tracked),
    }));
    const nOff = this.lines.reduce((a, l) => a + (l.official || 0), 0);
    const inSeason = new Set(season.match_ids || []), missing = [...tracked].filter((id) => !inSeason.has(id)).length, gone = [...inSeason].filter((id) => !tracked.has(id)).length;
    body.innerHTML = `
      <div class="evs-top">
        <p>${int(tracked.size)}${nOff ? ` of ${int(nOff)}` : ""} matches tracked at ${plural(this.lines.length, "event")}, with ${int(all.teams)} teams.</p>
        <div class="seg" id="evsBy" role="group" aria-label="Group the events by">
          <button type="button" data-by="district">By district</button><button type="button" data-by="week">By week</button></div>
      </div>
      <div id="evsList"></div>
      <details class="more"><summary><h2>More season numbers <span class="est-tag">tracked</span></h2></summary>
        ${missing || gone ? `<p class="note diff">These numbers cover ${plural(inSeason.size, "match", "matches")}; the match list has ${int(tracked.size)}. They match again after the next export.</p>` : ""}
        <div class="home-tiles">${seasonTiles(all, all.events)}</div></details>`;
    $("evsBy").onclick = (e) => { const b = e.target.closest("[data-by]"); if (!b) return; this.by = b.dataset.by; try { localStorage.setItem("eventsBy", this.by); } catch { /* no storage */ } this.list(); };
    this.list();
  }

  list() {
    for (const b of document.querySelectorAll("#evsBy [data-by]")) { b.classList.toggle("on", b.dataset.by === this.by); b.setAttribute("aria-pressed", String(b.dataset.by === this.by)); }
    const scale = Math.max(1, ...this.lines.flatMap((l) => l.bars.map((b) => b.top)));
    // a full season is a long scroll on a phone: there the groups start folded, and open at a tap
    const open = this.lines.length <= 40 || !window.matchMedia("(max-width: 700px)").matches ? " open" : "";
    $("evsList").innerHTML = groupLines(this.lines, this.by).map(([head, lines]) => `<details${open}><summary><h2>${esc(head)}</h2><span class="c">${plural(lines.length, "event")}</span><span class="m">Matches</span></summary>
      <ul>${lines.map((l) => this.line(l, scale)).join("")}</ul></details>`).join("");
  }

  line(l, scale) {
    const mid = this.by === "week" ? (l.district === CHAMPS ? "" : l.district) : l.week ? `Week ${l.week}` : l.district === CHAMPS || !l.start ? "" : shortDay(l.start);
    return `<li><a href="/event/${encodeURIComponent(l.key)}"${l.official ? ` title="${int(l.n)} of ${int(l.official)} matches tracked"` : ""}><b>${esc(l.name)}</b>${spark(l.bars, scale)}<span class="mid">${esc(mid)}</span><span class="n">${int(l.n)}</span></a></li>`;
  }
}
