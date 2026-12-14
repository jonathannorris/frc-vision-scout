// Season data and the pieces the list pages share: season.json and season_matches.json loading, the season / event
// number tiles, the sortable team rankings table (RankTable: Teams page = all events, event page = one event), and the
// Events home page (#/, #/events). Reads only index.json (already loaded), the TBA event files (already loaded),
// season.json and season_matches.json (both written by frc_vision_scout.dashboard_season); never a match's meta.json or
// frames.json.
import { loadJSON, esc, toFt } from "./data.js";
import { TBA, teamLink, nickSpan, fmtDates, offTag } from "./tba.js";

const $ = (id) => document.getElementById(id);
export const fin = (v) => v !== null && v !== undefined && Number.isFinite(+v);
export const fx = (v, d = 0) => (fin(v) ? (+v).toFixed(d) : "–");
export const int = (v) => (fin(v) ? Math.round(+v).toLocaleString("en-US") : "–");
export const pct = (v) => (fin(v) ? `${Math.round(+v * 100)}%` : "–");
export const plural = (n, w, ws = `${w}s`) => `${int(n)} ${n === 1 ? w : ws}`;

let seasonCache = null;
// season.json?v=<content hash from index.json>, so the hosted cache never serves an old aggregate; without an index
// entry (aggregate not built by the exporter yet) the file is asked for without a version (re-checked every load)
export async function loadSeason(index) {
  if (!seasonCache) {
    const s = index.season || {};
    seasonCache = loadJSON(`data/${s.file || "season.json"}`, s.version);
    seasonCache.catch(() => { seasonCache = null; });
  }
  return seasonCache;
}

// season_matches.json: per match, the score-bar fuel per alliance and each slot's tracked numbers (fuel estimate,
// passes, dead time, distance...); asked for with the version index.json names (else re-checked on every load).
// Resolves to null when the file is missing, so the pages show dashes instead of failing.
let figCache = null;
export async function loadFigures(index) {
  if (!figCache) {
    const s = index.season_matches || {};
    figCache = loadJSON(`data/${s.file || "season_matches.json"}`, s.version).then((d) => {
      const F = d.fields || [], S = d.slots || [];
      // one slot's numbers as an object: fig(matchId, slot) -> {fuel, fuel_lo, ..., grade} or null
      d.get = (id, slot) => {
        const m = d.matches && d.matches[id], i = S.indexOf(slot);
        if (!m || i < 0 || !m.s || !m.s[i]) return null;
        return Object.fromEntries(F.map((k, j) => [k, m.s[i][j]]));
      };
      return d;
    }).catch((e) => { console.warn(`season_matches.json: ${e.message}`); return null; });
  }
  return figCache;
}

// official (TBA) facts for a team: at one event, or summed over every event loaded
export function official(team, ek) {
  const evs = ek ? [ek] : Object.keys(TBA.events);
  let w = 0, l = 0, t = 0, n = 0, best = null, opr = null;
  for (const k of evs) {
    const ev = TBA.events[k];
    const rk = ev && ev.rankings && ev.rankings.teams && ev.rankings.teams[team];
    if (rk) {
      w += rk.wins; l += rk.losses; t += rk.ties; n++;
      if (!best || rk.rank < best.rank) best = { rank: rk.rank, count: ev.rankings.count, ek: k };
    }
    if (ek && ev && ev.coprs && ev.coprs[team] && fin(ev.coprs[team].fuel_total)) opr = ev.coprs[team].fuel_total;
  }
  return n ? { w, l, t, best, events: n, opr } : { opr };
}

// columns of the rankings table: get(row) -> number for sorting (null = no value, always last)
const COLS = [
  { id: "team", label: "Team", get: (r) => +r.team, grp: "team" },
  { id: "n", label: "Matches", title: "matches tracked for this team (in this scope); per-match averages from fewer than the minimum are marked and listed last", get: (r) => r.s.n, grp: "team" },
  { id: "fuel", label: "Fuel / match", title: "estimated balls scored per match (mean of the pipeline's per-robot estimate); range = mean of the per-match low and high", get: (r) => r.s.fuel, grp: "trk", est: true },
  { id: "auto", label: "Auto", title: "estimated auto fuel per match", get: (r) => r.s.auto, grp: "trk" },
  { id: "tele", label: "Teleop", title: "estimated teleop fuel per match", get: (r) => r.s.tele, grp: "trk" },
  { id: "hub", label: "Hub launches", title: "launches toward its own hub detected per match (detected, not counted as scored)", get: (r) => r.s.hub, grp: "trk" },
  // passes and dead time: per robot-match analyses joined by the season build (season.json pass_own / dead_s; null = not
  // analysed). The older shot-detector count "pass" (launches classed as passes, any direction) stays in season.json.
  { id: "pown", label: "Passes", title: "passes per match: fuel the robot launched toward its own alliance zone from the neutral zone or the opponents' side (not aimed at a hub; it need not be seen landing). Counts what the software saw: the software does not see every launch. On a number: how many were seen landing inside its own zone", get: (r) => r.s.pass_own, grp: "trk" },
  { id: "shoot", label: "Shooting s", title: "seconds spent shooting per match", get: (r) => r.s.shoot_s, grp: "trk" },
  { id: "dead", label: "Dead s", title: "dead time: seconds per match the robot sat still for no visible reason (still 3 s or more while not launching and not at its tower in the endgame, or stopped until the end). The auto-teleop pause and stretches of frozen video are left out. What the software saw, from tracked positions", get: (r) => r.s.dead_s, grp: "trk" },
  { id: "dist", label: "Distance ft", title: "distance driven per match, match start to end", get: (r) => r.s.dist_m, grp: "trk" },
  { id: "spd", label: "Top speed ft/s", title: "robust top speed: each match's 95th-percentile speed, then the median over the matches (one false spike cannot set it)", get: (r) => r.s.spd_p95, grp: "trk" },
  { id: "zown", label: "Own zone", title: "share of match time in its own alliance zone", get: (r) => r.s.z_own, grp: "trk" },
  { id: "zmid", label: "Neutral", title: "share of match time in the neutral zone", get: (r) => r.s.z_mid, grp: "trk" },
  { id: "zopp", label: "Opp. zone", title: "share of match time in the opponents' alliance zone", get: (r) => r.s.z_opp, grp: "trk" },
  { id: "det", label: "Detected", title: "share of frames the robot was detected (the rest is estimated position); trust distance, speed and zones in proportion", get: (r) => r.s.det, grp: "trk" },
  { id: "grade", label: "Grade A/B", title: "share of matches whose fuel estimate has confidence grade A or B", get: (r) => gradeAB(r.s), grp: "trk" },
  { id: "soft", label: "Named by software", title: "matches where the team number was read or inferred by software (grey A elsewhere), not entered by hand", get: (r) => r.s.id_soft, grp: "id" },
  { id: "flag", label: "Flagged", title: "matches where the team's alliance is flagged for an identity check", get: (r) => r.s.id_flag, grp: "id" },
  { id: "orank", label: "Rank", title: "official qualification rank (The Blue Alliance); all events: the best rank", get: (r) => (r.o.best ? r.o.best.rank : null), grp: "off", asc: true },
  { id: "orec", label: "W–L–T", title: "official qualification record (The Blue Alliance); all events: summed", get: (r) => (r.o.events ? (r.o.w + 0.5 * r.o.t) / Math.max(1, r.o.w + r.o.l + r.o.t) : null), grp: "off" },
  { id: "oopr", label: "Fuel OPR", title: "official component OPR for fuel (The Blue Alliance): fuel per match solved from alliance totals over all the team's matches at the event; one event only", get: (r) => r.o.opr, grp: "off", evOnly: true },
  // Statbotics EPA (statbotics.io; fetched at build time by frc_vision_scout.statbotics, carried in season.json as "sb"):
  // one event = the team's EPA at the end of that event; all events = its season EPA (after its last match of the year)
  { id: "sepa", label: "EPA", title: "Statbotics total EPA: points per match the team adds to its alliance's official score (includes tower / climb points, which have no column here). One event: EPA at the end of that event; all events: the team's season EPA after its last match of the year", get: (r) => sbv(r, "epa"), grp: "sb" },
  { id: "srank", label: "EPA rank", title: "rank by Statbotics total EPA. One event: among the event's teams in Statbotics (1 = highest); all events: world rank of the season EPA (tooltip on the number: Ontario district rank)", get: (r) => sbv(r, r.ek ? "rank" : "rank_w"), grp: "sb", asc: true },
  { id: "sfuel", label: "Fuel EPA", title: "Statbotics EPA of fuel points only (auto + teleop; 1 point per ball in an active hub), comparable with Fuel / match and Fuel OPR", get: (r) => sbv(r, "fuel"), grp: "sb" },
  { id: "sauto", label: "Auto fuel", title: "Statbotics EPA of auto fuel points (no tower points)", get: (r) => sbv(r, "auto"), grp: "sb" },
  { id: "stele", label: "Teleop fuel", title: "Statbotics EPA of teleop fuel points: transition, the four shifts and the endgame period (no tower points)", get: (r) => sbv(r, "tele"), grp: "sb" },
];
const sbv = (r, k) => (r.sb && fin(r.sb[k]) ? +r.sb[k] : null);
const GRP_CLS = { off: " off-col", sb: " sb-col" };
const SB_SITE = "https://www.statbotics.io";
function gradeAB(s) { const g = s.grades || {}; return s.n ? ((g.A || 0) + (g.B || 0)) / s.n : null; }

// ------------------------------------------------------------------ season / event numbers (tiles)
// sub-line of the "Fuel by robots" tile. Old ranges: the robots' lows and highs added up, as before. For a group with
// matches whose range allows for launches the software did not see (totals.fuel_range_new_matches), no summed range:
// partners share one counted total, so their highs cannot all happen at once and the sum would exceed what was counted.
export function robotFuelSub(t) {
  return t.fuel_range_new_matches ? `of ${int(t.score_bar_fuel)} counted on the score bar` : `range ${int(t.robot_fuel_low)}–${int(t.robot_fuel_high)}`;
}
export function seasonTiles(s, nEvents = null) {
  const t = s.totals || {}, id = s.identity || {};
  const mi = toFt(t.distance_m) / 5280;
  const x = s.extras || {}, xPart = x.matches && x.matches < s.matches ? ` · ${int(x.matches)} of ${int(s.matches)} matches` : "";
  const tile = (lab, num, sub = "") => `<div class="tile"><div class="lab">${lab}</div><div class="num">${num}</div>${sub ? `<div class="sub dim">${sub}</div>` : ""}</div>`;
  return [
    nEvents !== null ? tile("Events", int(nEvents)) : "",
    tile("Matches tracked", int(s.matches), [s.levels && s.levels.qm ? `${s.levels.qm} qual` : "", s.levels && s.levels.playoff ? `${s.levels.playoff} playoff` : ""].filter(Boolean).join(" · ")),
    tile("Teams seen", int(s.teams), `${int(s.robot_slots)} robot slots`),
    tile(`Fuel by robots <span class="est-tag">est.</span>`, int(t.robot_fuel_est), robotFuelSub(t)),
    tile("Fuel on the score bar", int(t.score_bar_fuel), fin(t.official_fuel) && t.official_fuel_matches ? `official ${int(t.official_fuel)} in ${t.official_fuel_matches} matches ${offTag("TBA")}` : ""),
    tile("Distance driven", `${int(toFt(t.distance_m))}<small> ft</small>`, fin(mi) ? `about ${mi.toFixed(1)} miles, all robots` : ""),
    tile("Hub launches detected", int(t.hub_launches), `${int(t.shooting_s / 60)} min shooting`),
    tile("Passes to own zone", x.matches ? int(x.passes_own) : "–", x.matches ? `${int(x.passes_own_land)} seen landing there${xPart}` : "not analysed for these matches yet"),
    tile("Dead time", x.matches ? `${int(x.dead_s / 60)}<small> min</small>` : "–", x.matches ? `about ${fx(x.dead_s / Math.max(1, x.robot_slots))} s per robot per match${xPart}` : "not analysed for these matches yet"),
    tile("Team identities", `${int(id.software)}<small> of ${int((id.software || 0) + (id.hand || 0))}</small>`, `named by software · ${int(id.flagged)} in flagged alliances${s.slots_no_team ? ` · ${int(s.slots_no_team)} slots without team` : ""}`),
  ].join("");
}

// how many official matches TBA lists for an event (0 when its file is missing)
export function officialCount(ek) { const ev = TBA.events[ek]; return (ev && ev.matches && ev.matches.length) || 0; }

// ------------------------------------------------------------------ Events home (#/, #/events)
export class EventsView {
  constructor(app) { this.app = app; }

  async show() {
    const index = this.app.index, body = $("eventsBody");
    let season;
    try { season = await loadSeason(index); } catch (e) {
      body.innerHTML = `<p class="error">Season numbers not available (${esc(e.message)}). Build them with <code>uv run python -m frc_vision_scout.dashboard_season</code>.</p>`;
      return;
    }
    const all = season.season, t = all.totals || {};
    const nOff = Object.keys(season.events).reduce((a, k) => a + officialCount(k), 0);
    const listed = new Set(index.matches.map((m) => m.id)), inSeason = new Set(season.match_ids || []);
    const notListed = [...inSeason].filter((id) => !listed.has(id)).length, notInSeason = [...listed].filter((id) => !inSeason.has(id)).length;
    const tile = (lab, num, sub = "") => `<div class="tile"><div class="lab">${lab}</div><div class="num">${num}</div>${sub ? `<div class="sub dim">${sub}</div>` : ""}</div>`;
    body.innerHTML = `
      <p class="note">Matches replayed from their video, with every robot tracked. Pick an event to see all its matches, or a
        team (<a href="#/teams">Teams</a>, or the search box) to see its matches across the season. Tracked numbers are
        <b>estimates from video</b>; official results come from The Blue Alliance ${offTag("TBA")}.${notListed || notInSeason ? ` <span class="diff">The season numbers cover ${int(inSeason.size)} matches; the match list has ${int(listed.size)} (${[notInSeason ? `${notInSeason} not in the aggregate yet` : "", notListed ? `${notListed} not in the list` : ""].filter(Boolean).join(", ")}). They match again after the next export.</span>` : ""}</p>
      <div class="home-tiles head-tiles">
        ${tile("Events", int(all.events))}
        ${tile("Matches tracked", int(all.matches), nOff ? `of ${int(nOff)} official matches` : "")}
        ${tile("Teams seen", int(all.teams))}
        ${tile(`Fuel by robots <span class="est-tag">est.</span>`, int(t.robot_fuel_est), robotFuelSub(t))}
      </div>
      <h2>Events <span class="dim small">${plural(all.events, "event")}, by date</span></h2>
      <div class="ev-list">${this.eventCards(season)}</div>
      <details class="more"><summary><h2>More season numbers <span class="est-tag">tracked</span></h2></summary>
        <div class="home-tiles">${seasonTiles(all, all.events)}</div></details>`;
  }

  eventCards(season) {
    return Object.entries(season.events).map(([k, e]) => {
      const full = (TBA.events[k] && TBA.events[k].event) || {};
      const nOff = officialCount(k), where = [full.city, full.state_prov].filter(Boolean).join(", ");
      const href = k ? `#/event/${encodeURIComponent(k)}` : "#/";
      const lv = e.levels ? [e.levels.qm ? `${e.levels.qm} qual` : "", e.levels.playoff ? `${e.levels.playoff} playoff` : ""].filter(Boolean).join(", ") : "";
      const share = nOff ? Math.min(1, e.matches / nOff) : null;
      return `<a class="ev-card" href="${href}">
        <span class="ev-name">${esc(e.name || e.short_name || k || "No event")}</span>
        <span class="dim small">${esc(fmtDates(e) || k)}${where ? ` · ${esc(where)}` : ""}</span>
        <span class="ev-stats"><span><b>${int(e.matches)}</b>${nOff ? ` of ${int(nOff)}` : ""} matches tracked${lv ? ` <span class="dim">(${lv})</span>` : ""}</span>
          <span><b>${int(e.teams)}</b> teams</span></span>
        ${share !== null ? `<span class="ev-bar" title="${Math.round(share * 100)}% of the official matches tracked"><i style="width:${(share * 100).toFixed(1)}%"></i></span>` : ""}</a>`;
    }).join("");
  }
}

// ------------------------------------------------------------------ team rankings (one event, or all events)
// el: the container; ek: event key or null (all events); opts.eventSelect: show the event selector (Teams page; choosing
// an event opens that event's Rankings tab); opts.filter(team) -> bool: rows to show (the Teams page search)
export class RankTable {
  constructor(app, el, { eventSelect = false } = {}) {
    this.app = app; this.el = el; this.eventSelect = eventSelect;
    this.sort = { id: "fuel", desc: true }; this.showFew = true; this.filter = null;
  }

  render(season, ek) {
    this.season = season; this.ek = ek && season.events[ek] ? ek : null;
    const min = season.min_matches || 3, s = this.ek ? season.events[this.ek] : season.season;
    this.el.innerHTML = `
      <div class="rank-ctl">
        ${this.eventSelect ? `<label class="sel">Event <select data-rank-ev><option value="">All events</option>${Object.entries(season.events).map(([k, e]) => `<option value="${esc(k)}"${k === this.ek ? " selected" : ""}>${esc(e.short_name || e.name || k || "No event")}</option>`).join("")}</select></label>` : ""}
        <label class="chk"><input type="checkbox" data-rank-few${this.showFew ? " checked" : ""}> Show teams with fewer than ${min} matches</label>
      </div>
      <div class="table-wrap" data-rank-table></div>
      <p class="note small">Click a column heading to sort (again to reverse). Distances in feet and speeds in ft/s. Fuel per robot is the pipeline's split of the
        score bar's alliance counter by detected launches (TBA has alliance totals only), so it depends on partners and the shot detector; there is no
        measured shot accuracy. Per-match averages from fewer than ${min} tracked matches are marked <span class="few-tag">few</span> and ranked after the others.
        Robots whose slot has no team number cannot be ranked${s.slots_no_team ? `: ${plural(s.slots_no_team, "robot slot")} in ${plural(s.matches_with_unknown_slots, "match", "matches")} left out` : " (none here)"}.
        Passes and Dead s show what the software saw: passes are fuel launched toward the team's own alliance zone from the
        neutral zone or the opponents' side (the software does not see every pass, so they are a floor), dead time is seconds
        per match standing still for no visible reason. A dash: not analysed for that team's matches yet${xNote(s)}.
        Identity columns count matches; no identity on this page has been confirmed by a person.${sbNote(season, this.ek)}</p>`;
    const sel = this.el.querySelector("[data-rank-ev]");
    if (sel) sel.onchange = (e) => { if (e.target.value) location.hash = `#/event/${encodeURIComponent(e.target.value)}/rankings`; };
    this.el.querySelector("[data-rank-few]").onchange = (e) => { this.showFew = e.target.checked; this.renderTable(); };
    this.renderTable();
  }

  rows() {
    const season = this.season, ek = this.ek;
    const out = [];
    for (const [team, t] of Object.entries(season.teams)) {
      const s = ek ? t.events[ek] : t.season;
      if (s) out.push({ team, s, o: official(team, ek), sb: s.sb || null, ek });
    }
    return out;
  }

  renderTable() {
    const min = this.season.min_matches || 3, ek = this.ek, wrap = this.el.querySelector("[data-rank-table]");
    if (!wrap) return;
    const cols = COLS.filter((c) => !(c.evOnly && !ek));
    const col = cols.find((c) => c.id === this.sort.id) || cols[2];
    const dir = this.sort.desc ? -1 : 1;
    let rows = this.rows();
    if (!this.showFew) rows = rows.filter((r) => r.s.n >= min);
    rows.sort((a, b) => {
      const fa = a.s.n < min, fb = b.s.n < min;
      if (fa !== fb) return fa ? 1 : -1;
      const va = col.get(a), vb = col.get(b);
      if (!fin(va) || !fin(vb)) return fin(va) ? -1 : fin(vb) ? 1 : +a.team - +b.team;
      return va === vb ? +a.team - +b.team : (va - vb) * dir;
    });
    // the position number counts every ranked team in the sort, also those the search hides
    let rank = 0;
    for (const r of rows) r.pos = r.s.n < min ? null : ++rank;
    const shown = this.filter ? rows.filter((r) => this.filter(r.team)) : rows;
    const span = (g) => cols.filter((c) => c.grp === g).length;
    const head1 = `<tr class="grp"><th colspan="${span("team") + 1}"></th><th colspan="${span("trk")}" class="g-trk">Tracked from video, per match <span class="est-tag">estimate</span></th>
      <th colspan="${span("id")}" class="g-id">Team identity</th><th colspan="${span("off")}" class="g-off off-col">${offTag()}</th>
      <th colspan="${span("sb")}" class="g-sb sb-col"><a class="tba" href="${SB_SITE}${ek ? `/event/${encodeURIComponent(ek)}` : ""}" target="_blank" rel="noopener" title="${ek ? `${esc(ek)} on Statbotics` : "Statbotics"}: ratings from official match scores, not from video">Statbotics EPA</a></th></tr>`;
    const head2 = `<tr><th class="n" title="position in the current sort among teams with at least ${min} matches">#</th>${cols.map((c) => `<th class="${c.id === "team" ? "" : "n"}${GRP_CLS[c.grp] || ""}" ${c.id === col.id ? `aria-sort="${this.sort.desc ? "descending" : "ascending"}"` : ""}>
      <button type="button" class="sort${c.id === col.id ? " on" : ""}" data-sort="${c.id}" title="${esc(c.title || "")}">${esc(c.label)}${c.id === col.id ? (this.sort.desc ? " ▾" : " ▴") : ""}</button></th>`).join("")}</tr>`;
    const body = shown.map((r) => {
      const s = r.s, few = s.n < min, o = r.o;
      const g = s.grades || {};
      const cell = {
        team: `<b>${teamLink(r.team, ek)}</b> ${nickSpan(r.team, ek)}`,
        n: `${s.n}${few ? ` <span class="few-tag" title="fewer than ${min} tracked matches: the averages are not ranked with the others">few</span>` : ""}${s.dnp ? ` <span class="dnp-sup" title="also scheduled in ${s.dnp} match${s.dnp === 1 ? "" : "es"} it did not play (not counted in the averages)">+${s.dnp} DNP</span>` : ""}${s.doubt ? ` <span class="dnp-sup" title="in ${s.doubt} match${s.doubt === 1 ? "" : "es"} it may not have played: its numbers there are left out until the video is checked (not counted in the averages)">+${s.doubt} in doubt</span>` : ""}`,
        fuel: `~${fx(s.fuel)} <span class="dim">(${fx(s.fuel_lo)}–${fx(s.fuel_hi)})</span>`,
        auto: fx(s.auto, 1), tele: fx(s.tele, 1), hub: fx(s.hub, 1), shoot: fx(s.shoot_s, 1),
        pown: xCell(s, "pass_own", fin(s.pass_own_land) ? `${fx(s.pass_own_land, 1)} per match seen landing inside its own zone` : ""),
        dead: xCell(s, "dead_s", ""),
        dist: fx(toFt(s.dist_m)), spd: fx(toFt(s.spd_p95), 1),
        zown: pct(s.z_own), zmid: pct(s.z_mid), zopp: pct(s.z_opp), det: pct(s.det),
        grade: `<span title="${esc(["A", "B", "C", "D", "-"].filter((k) => g[k]).map((k) => `${k === "-" ? "no grade" : k}: ${g[k]}`).join(", "))}">${pct(gradeAB(s))}</span>`,
        soft: s.id_soft ? `<span class="idmark auto" title="named by software in ${s.id_soft} of ${s.n} matches (bumper read, elimination or vote fill); entered by hand in ${s.id_hand}">A</span> ${s.id_soft}/${s.n}` : `0/${s.n}`,
        flag: s.id_flag ? `<span class="diff" title="the team's alliance is flagged for an identity check in ${s.id_flag} match${s.id_flag === 1 ? "" : "es"}">${s.id_flag}</span>` : `<span class="dim">0</span>`,
        orank: o.best ? `${o.best.rank}<span class="dim">/${o.best.count}${!ek && o.events > 1 ? ` ${esc(shortEv(o.best.ek))}` : ""}</span>` : `<span class="dim">–</span>`,
        orec: o.events ? `${o.w}–${o.l}–${o.t}` : `<span class="dim">–</span>`,
        oopr: fin(o.opr) ? fx(o.opr) : `<span class="dim">–</span>`,
        sepa: sbCell(r, "epa"), sfuel: sbCell(r, "fuel"), sauto: sbCell(r, "auto"), stele: sbCell(r, "tele"),
        srank: sbRank(r),
      };
      return `<tr class="${few ? "few" : ""}"><td class="n dim">${r.pos ?? ""}</td>${cols.map((c) => `<td class="${c.id === "team" ? "tm" : "n"}${GRP_CLS[c.grp] || ""}">${cell[c.id]}</td>`).join("")}</tr>`;
    }).join("");
    wrap.innerHTML = shown.length ? `<table class="data rank"><thead>${head1}${head2}</thead><tbody>${body}</tbody></table>`
      : rows.length ? `<p class="dim">No team here matches the search.</p>`
        : `<p class="dim">No team has ${min} or more tracked matches here; tick "Show teams with fewer" to list them.</p>`;
    for (const b of wrap.querySelectorAll("button[data-sort]")) b.onclick = () => {
      const c = COLS.find((x) => x.id === b.dataset.sort);
      if (this.sort.id === c.id) this.sort.desc = !this.sort.desc;
      else this.sort = { id: c.id, desc: !(c.id === "team" || c.asc) };
      this.renderTable();
    };
  }
}

const DASH = `<span class="dim">–</span>`;
// a pass / dead-time cell: dash without data; tooltip = extra detail and, when only some of the team's matches have
// the numbers, how many
function xCell(s, k, detail) {
  if (!fin(s[k])) return DASH;
  const part = fin(s.extras_n) && s.extras_n < s.n ? `from ${s.extras_n} of ${s.n} tracked matches` : "";
  const tip = [detail, part].filter(Boolean).join("; ");
  return tip ? `<span title="${esc(tip)}">${fx(s[k], 1)}${part ? "*" : ""}</span>` : fx(s[k], 1);
}
// coverage of the pass / dead-time numbers in this scope, for the note under the table
function xNote(s) {
  const x = s.extras || {};
  if (!x.matches) return "; no match here has been analysed yet";
  return x.matches < s.matches ? ` (they cover ${int(x.matches)} of ${int(s.matches)} matches here; * = from only some of the team's matches)` : "";
}
function sbCell(r, k) { return fin(sbv(r, k)) ? fx(sbv(r, k), 1) : DASH; }
function sbRank(r) {
  const b = r.sb;
  if (r.ek) return b && fin(b.rank) ? `${b.rank}<span class="dim">/${b.of}</span>` : DASH;
  if (!b || !fin(b.rank_w)) return DASH;
  const d = fin(b.rank_d) ? `${String(b.district || "").toUpperCase()} district ${b.rank_d} of ${b.of_d}; ` : "";
  return `<span title="${esc(`${d}world ${b.rank_w} of ${b.of_w} (Statbotics season EPA)`)}">${b.rank_w}<span class="dim">/${b.of_w}</span></span>`;
}

// one line for the note under the rankings: where the EPA columns come from and, per event, whether Statbotics had it
function sbNote(season, ek) {
  const sb = season.statbotics;
  if (!sb) return " Statbotics EPA columns: no Statbotics data in this build.";
  const e = ek ? sb.events && sb.events[ek] : sb.season;
  const when = e && e.fetched ? ` (fetched ${esc(e.fetched)})` : "";
  const miss = !e ? " Not fetched for this event yet." : !e.ok ? ` Statbotics has no ratings for this ${ek ? "event" : "season"} (${esc(e.status || "unavailable")}).` : "";
  return ` EPA columns: ratings from <a class="tba" href="${SB_SITE}" target="_blank" rel="noopener">Statbotics</a>${when}, computed from official match scores, not from this project's video tracking; total EPA includes tower points, which have no column here.${miss}`;
}

export function shortEv(ek) {
  const e = TBA.events[ek] && TBA.events[ek].event;
  return (e && e.short_name) || ek;
}
