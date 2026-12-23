// The list pages and the headers that tie the site together (laid out like The Blue Alliance: events -> an event's
// matches -> a match; teams -> a team's matches across the season):
//   EventView     /event/<event>[/matches|scouting|rankings] (pictures: eventcharts.js)
//   TeamListView  /teams
//   TeamView      /team/<team>  (the Matches tab; Compare matches and Auto are app.js views under the same header)
//   matchHeader   the breadcrumb, previous / next and score box above a match's Playback / Robots / Auto tabs
//   teamHeader    the team's name, links and tabs above its Matches / Compare matches / Auto tabs
//   Search        the search box in the top bar (team number or nickname, event name)
// Reads only index.json, the TBA event files, season.json and season_matches.json; never a match's meta.json or
// frames.json (those load on the match page only).
import { esc, toFt } from "./data.js";
import { TBA, loadTba, teamLink, tbaTeamLink, nickname, teamInfo, eventUrl, fmtDates, offTag } from "./tba.js";
import { go } from "./route.js";
import { loadSeason, loadFigures, RankTable, official, fin, fx, int, officialCount } from "./home.js";
import { seasonFigures } from "./seasonnumbers.js";
import { seasonWeek } from "./eventnames.js";
import * as C from "./eventcharts.js";

const $ = (id) => document.getElementById(id);
const SB_SITE = "https://www.statbotics.io";
const LEVEL = { qm: 0, ef: 1, qf: 2, sf: 3, f: 4 };
const SLOT_ORDER = { red: ["R1", "R2", "R3"], blue: ["B1", "B2", "B3"] };

// ------------------------------------------------------------------ matches of an event, in play order
function keyParts(k) {
  const x = /^([a-z]+)(\d+)(?:m(\d+))?$/.exec(String(k || "").split("_").pop()) || [];
  return { lv: x[1] || "", set: +(x[2] || 0), num: +(x[3] || 0) };
}
// "Qual 12" -> "Qualification 12" (TBA's short labels elsewhere stay as they are)
export const longLabel = (label) => String(label || "").replace(/^Qual\b/, "Qualification");

// every official match TBA lists for the event (tracked or not) plus tracked matches TBA does not list, as
// {key, label, o (TBA match or null), t (index.json match or null), playoff}, qualifications then playoffs
export function eventRows(app, ek) {
  const tracked = app.index.matches.filter((m) => (m.event_key || "") === ek);
  const byKey = new Map(tracked.filter((m) => m.tba_match_key).map((m) => [m.tba_match_key, m]));
  const ev = TBA.events[ek], rows = [], used = new Set();
  for (const o of (ev && ev.matches) || []) {
    const t = byKey.get(o.key) || null;
    if (t) used.add(t.id);
    rows.push({ key: o.key, label: o.label, o, t });
  }
  for (const t of tracked) if (!used.has(t.id)) rows.push({ key: t.tba_match_key || t.id, label: t.tba_label || t.id, o: null, t });
  for (const r of rows) { const p = keyParts(r.key); r.rank = [LEVEL[p.lv] ?? 9, p.set, p.num]; r.playoff = p.lv !== "qm"; }
  rows.sort((a, b) => a.rank[0] - b.rank[0] || a.rank[1] - b.rank[1] || a.rank[2] - b.rank[2] || String(a.key).localeCompare(String(b.key)));
  return rows;
}

// the teams of one alliance of a row: [{team (string or null), slot, sur, dq}]
function allianceOf(r, a) {
  if (r.o) {
    const x = r.o[a];
    return x.teams.map((n) => ({ team: String(n), sur: x.surrogates.includes(n), dq: x.dqs.includes(n) }));
  }
  return SLOT_ORDER[a].map((s) => ({ team: (r.t.teams || {})[s] || null, slot: s }));
}
const played = (o) => !!o && o.red.score !== null && o.blue.score !== null && o.red.score !== undefined && o.blue.score !== undefined;
function whyUntracked(o) {
  if (o && !played(o)) return "not played";
  if (o && Array.isArray(o.videos) && !o.videos.length) return "no video";
  return "not tracked";
}

// the bonus ranking points an alliance earned in a qualification match: its ranking points less the 3 for a win or 1 for a tie
// (the event file has the total only, not which bonuses they were); null in the playoffs
export function bonusRp(o, a) {
  const rp = o && o[a].rp;
  return rp === null || rp === undefined ? null : Math.max(0, rp - (o.winner === a ? 3 : o.winner ? 0 : 1));
}
const rpDots = (n, rp) => (n === null ? "" : `<span class="rps" role="img" aria-label="${n} bonus, ${rp} ranking points" title="${n} bonus ranking point${n === 1 ? "" : "s"}, ${rp} in total">${[0, 1, 2].map((i) => `<i${i < n ? ` class="on"` : ""}></i>`).join("")}</span>`);

// ------------------------------------------------------------------ one match row (event page and team page)
// opts: {ek, figs (season_matches.json or null), team (the team page's team: highlighted, its own numbers shown),
//        slot (the team's slot in this match, from index.json)}
function matchRow(r, opts) {
  const { ek, figs, team } = opts, o = r.o, t = r.t;
  const isPlayed = played(o), win = o && isPlayed ? o.winner || "" : "";
  const mine = team ? (o ? (["red", "blue"].find((a) => o[a].teams.includes(+team) || o[a].surrogates.includes(+team)) || null)
    : opts.slot ? (opts.slot[0] === "R" ? "red" : "blue") : null) : null;
  // teams that did not play (season_matches.json "dnp": slots the tracker's no-show rule emptied; team via index.json)
  const fmDnp = t && figs && figs.matches && figs.matches[t.id] ? figs.matches[t.id].dnp || [] : [];
  const dnpTeams = new Set(fmDnp.map((sl) => String((t.teams || {})[sl] || "")).filter(Boolean));
  // teams that may not have played (season_matches.json "doubt": possible no-shows; their numbers are left out)
  const fmDoubt = t && figs && figs.matches && figs.matches[t.id] ? figs.matches[t.id].doubt || [] : [];
  const doubtTeams = new Set(fmDoubt.map((sl) => String((t.teams || {})[sl] || "")).filter(Boolean));
  const cells = (a) => allianceOf(r, a).map((x, i) => {
    const me = team && x.team === String(team), dnp = x.team && dnpTeams.has(x.team), maybe = x.team && !dnp && doubtTeams.has(x.team);
    const html = x.team ? `${teamLink(x.team, ek)}${x.sur ? `<sup title="surrogate">S</sup>` : ""}${x.dq ? `<sup title="disqualified">DQ</sup>` : ""}${dnp ? `<sup class="dnp-sup" title="did not play this match (not on the field)">DNP</sup>` : ""}`
      : `<span class="team-unknown" title="no team number for this robot">${esc(x.slot || "?")}</span>`;
    return `<div class="mc a-${a[0]}${i + 1} ${a}${win === a ? " w" : ""}${me ? " me" : ""}${dnp ? " dnp" : ""}${maybe ? " maybe" : ""}"${maybe ? ` title="${esc(x.team)} may not have played this match: its numbers are left out until the video is checked"` : ""}>${html}</div>`;
  }).join("");
  const score = (a) => `<div class="mc a-${a[0]}s sc ${a}${win === a ? " w" : ""}">${isPlayed ? `${rpDots(bonusRp(o, a), o[a].rp)}${o[a].score}` : `<span class="dim">–</span>`}</div>`;
  const fm = t && figs && figs.matches ? figs.matches[t.id] : null;
  const href = t ? `/match/${encodeURIComponent(t.id)}` : null;
  const why = t ? "" : whyUntracked(o);
  const name = `<div class="mc a-nm">${href ? `<a class="mlink" href="${href}">${esc(r.label)}</a>` : `<span class="mname">${esc(r.label)}</span>`}
    <span class="mr-sub">${href ? `<a href="${href}" class="mplay" aria-hidden="true" tabindex="-1">▶ replay</a>` : esc(why)}</span></div>`;
  let tail;
  if (team) {
    const res = !isPlayed || !mine ? "" : win === mine ? "W" : win ? "L" : "T";
    const f = t && figs && figs.get && opts.slot ? figs.get(t.id, opts.slot) : null;
    const v = (k, d = 0) => (f && fin(f[k]) ? fx(f[k], d) : "–");
    const meDnp = t && opts.slot && fmDnp.includes(opts.slot);
    const meDoubt = t && opts.slot && fmDoubt.includes(opts.slot);
    if (meDnp) tail = `<div class="mc a-x mr-x"><span class="xr res ${res}">${res}</span><span class="xn dnp" title="the team was scheduled but not on the field; not counted as a tracked match">did not play</span></div>`;
    else if (meDoubt) tail = `<div class="mc a-x mr-x"><span class="xr res ${res}">${res}</span><span class="xn dnp" title="the software saw two robots of this colour nearly all match and never read this team's number; its numbers are left out and not counted in its averages until the video is checked">may not have played</span></div>`;
    else tail = `<div class="mc a-x mr-x">
      <span class="xr res ${res}" title="${res ? { W: "won", L: "lost", T: "tie" }[res] : isPlayed ? "" : "not played"}">${res || (o && !isPlayed ? "–" : "")}</span>
      ${t ? `<span class="xf" title="${f && fin(f.fuel) ? (fm && fm.range_method ? `fuel this robot scored, estimate (could be ${v("fuel_lo")}–${v("fuel_hi")} given the shots the software saw; auto ${v("auto")}); ${fm.grade_method ? `grade ${f.grade || "–"}: how wide that range is beside the estimate` : `confidence grade ${f.grade || "–"} (an older check; it does not follow that range)`}` : `fuel this robot scored, estimate (range ${v("fuel_lo")}–${v("fuel_hi")}; auto ${v("auto")}); confidence grade ${f.grade || "–"}`) : "no estimate"}"><span class="xl">fuel </span>~${v("fuel")}${f && f.grade ? ` <span class="grade g${esc(f.grade)}">${esc(f.grade)}</span>` : ""}</span>
      <span class="xp" title="${f && fin(f.pass_own) ? `passes toward its own alliance zone (${v("pass_own_land")} seen landing there); the software does not see every pass` : "passes not analysed for this match"}"><span class="xl">passes </span>${v("pass_own")}</span>
      <span class="xd" title="seconds it sat still for no visible reason (what the software saw)"><span class="xl">dead </span>${v("dead_s", 1)}<span class="xl"> s</span></span>
      <span class="xm" title="distance driven, match start to end"><span class="xl">dist </span>${f && fin(f.dist_m) ? fx(toFt(f.dist_m)) : "–"}<span class="xl"> ft</span></span>`
      : `<span class="xn dim">${esc(why)}</span>`}</div>`;
  } else {
    tail = "";
  }
  return `<div class="mrow${t ? "" : " untracked"}${mine ? ` mine-${mine}` : ""}">${name}${cells("red")}${cells("blue")}${score("red")}${score("blue")}${tail}</div>`;
}

function matchTable(rows, opts) {
  const head = `<div class="mrow mhead" aria-hidden="true"><div class="mc a-nm">Match</div><div class="mc h-red">Red alliance</div><div class="mc h-blue">Blue alliance</div>
    <div class="mc h-sc">Score${opts.team ? ` ${offTag("TBA")}` : ""}</div>
    ${opts.team ? `<div class="mc a-x mr-x"><span class="xr"></span><span class="xf" title="this team's fuel, estimate from video">Fuel <span class="est-tag">est.</span></span><span class="xp" title="passes toward its own alliance zone; the software does not see every pass">Passes</span><span class="xd" title="dead time: seconds sitting still for no visible reason">Dead s</span><span class="xm">Dist ft</span></div>`
      : ""}</div>`;
  return `<div class="mtable ${opts.team ? "tm" : "ev"}" role="list">${head}${rows.map((r) => matchRow(r, { ...opts, slot: opts.slotOf ? opts.slotOf.get(r.t && r.t.id) : null })).join("")}</div>`;
}

// ------------------------------------------------------------------ sub-tabs (real links, so Back and new tabs work)
function subTabs(items, on, label) {
  return `<nav class="subtabs" aria-label="${esc(label)}">${items.map(([id, text, href, off]) => off ? `<span class="st off" title="${esc(off)}">${esc(text)}</span>`
    : `<a class="st${id === on ? " on" : ""}" href="${href}"${id === on ? ` aria-current="page"` : ""}>${text}</a>`).join("")}</nav>`;
}

function eventName(ek, short = false) {
  const e = (TBA.events[ek] && TBA.events[ek].event) || (TBA.index && TBA.index.events && TBA.index.events[ek]) || {};
  return (short ? e.short_name || e.name : e.name || e.short_name) || ek || "No event";
}
function eventInfo(ek) { return (TBA.events[ek] && TBA.events[ek].event) || (TBA.index && TBA.index.events && TBA.index.events[ek]) || {}; }

// ------------------------------------------------------------------ event page
// Three tabs, one source of numbers each: Matches (official results), Scouting (this project's video tracking) and Rankings
// (official ranking, and ratings worked out from official scores). Until Dec 2026 there were Teams and Numbers tabs too.
const OLD_TABS = { teams: "rankings", numbers: "scouting" };
const SOURCE = { scouting: ["scout", "From our video tracking. Numbers for one robot are estimates."], rankings: ["rate", "From official results, not from our video."] };
export class EventView {
  constructor(app) { this.app = app; this.metric = "fuel"; this.zone = "own"; this.order = "rank"; }

  async show(ek, tab) {
    const app = this.app, el = $("view-event");
    const known = (app.index.events && app.index.events[ek]) || TBA.events[ek] || app.index.matches.some((m) => m.event_key === ek);
    if (!known) { el.innerHTML = `<p class="error">No event "${esc(ek)}" on this site. <a href="/events">All events</a></p>`; return; }
    const [season, figs] = await Promise.all([loadSeason(app.index).catch(() => null), loadFigures(app.index)]);
    const e = eventInfo(ek), rows = eventRows(app, ek), week = seasonWeek(ek, e.start_date);
    const nT = rows.filter((r) => r.t).length, nOff = officialCount(ek);
    const where = [e.city, e.state_prov].filter(Boolean).join(", ");
    const base = `/event/${encodeURIComponent(ek)}`;
    tab = OLD_TABS[tab] || (["matches", "scouting", "rankings"].includes(tab) ? tab : "matches");
    if (ek !== this.ek) { this.ek = ek; this.open = new Set(); }
    el.innerHTML = `
      <nav class="crumbs" aria-label="Breadcrumb"><a href="/events">Events</a><span aria-hidden="true">›</span><span>${esc(eventName(ek, true))}</span></nav>
      <div class="page-head">
        <h1>${esc(eventName(ek))}</h1>
        <p class="dim">${esc([week ? `Week ${week}` : "", fmtDates(e), where].filter(Boolean).join(", "))}. <span class="nb">${int(nT)}${nOff ? ` of ${int(nOff)}` : ""} matches tracked.</span></p>
      </div>
      ${subTabs([["matches", "Matches", base], ["scouting", "Scouting", `${base}/scouting`], ["rankings", "Rankings", `${base}/rankings`]], tab, "Event pages")}
      ${SOURCE[tab] ? `<p class="ec-src ${SOURCE[tab][0]}">${SOURCE[tab][1]}</p>` : ""}
      <div id="eventBody"></div>`;
    const body = $("eventBody");
    if (tab === "matches") this.matches(body, ek, rows, figs);
    else if (!season) body.innerHTML = `<p class="error">Season numbers not available. Build them with <code>uv run python -m frc_vision_scout.dashboard_season</code>.</p>`;
    else if (tab === "scouting") this.scouting(body, ek, rows, figs, season);
    else this.rankings(body, ek, season);
  }

  matches(body, ek, rows, figs) {
    if (!rows.length) { body.innerHTML = `<p class="dim">No matches for this event.</p>`; return; }
    const ev = TBA.events[ek], opts = { ek, figs }, sky = C.skyline(rows), B = C.bracket(rows, { seeds: !ek.endsWith("cmptx") });
    const q = rows.filter((r) => !r.playoff), p = rows.filter((r) => r.playoff);
    // two columns side by side on a wide screen, each reading downwards
    const table = (list) => { const h = Math.ceil(list.length / 2); return `<div class="ec-two">${[list.slice(0, h), list.slice(h)].filter((l) => l.length).map((l) => matchTable(l, opts)).join("")}</div>`; };
    body.innerHTML = `${!ev || !ev.matches ? `<p class="note">No official match list for this event here (${esc((TBA.index.events[ek] || {}).status || "no TBA file")}); only the tracked matches are listed.</p>` : ""}
      ${sky.length >= C.SKY_MIN ? `<h2>Every score</h2>${C.skylineHtml(sky)}` : ""}
      ${p.length ? `<h2>Playoffs</h2>${C.championHtml(B)}${C.bracketHtml(B) || table(p)}` : ""}
      ${q.length ? `<h2>Qualification matches</h2>${q.some((r) => bonusRp(r.o, "red") !== null) ? `<p class="ec-dots"><span class="rps"><i class="on"></i></span> A yellow dot is a bonus ranking point. A win is worth 3 more.</p>` : ""}${table(q)}` : ""}
      <p class="note small">Results from <a class="tba" href="${esc(eventUrl(ek))}" target="_blank" rel="noopener">The Blue Alliance</a>. Greyed matches have no replay here.</p>`;
    C.bindSkyline(body, sky);
    C.bindBracket(body);
  }

  scouting(body, ek, rows, figs, season) {
    const s = season.events[ek], games = C.teamGames(rows, figs);
    if (!s || !games.size) { body.innerHTML = `<p class="dim">No tracked matches at this event.</p>`; return; }
    const metrics = C.metricsOf(games), metric = metrics.some((m) => m.id === this.metric) ? this.metric : "fuel";
    const first = window.matchMedia("(max-width: 700px)").matches ? 12 : 16, shown = (k) => (this.open.has(k) ? Infinity : first);
    const R = C.ratings(season, ek), agree = C.agreementHtml(C.agreement(season, ek, R), R.kind), trend = C.trendsHtml(C.trends(games));
    body.innerHTML = `<div class="ec-grid">
        <section><h2>Each robot, match by match</h2>
          <div class="ec-seg" id="ecMetric" role="group" aria-label="What to show">${metrics.map((m) => `<button type="button" data-m="${m.id}">${m.label}</button>`).join("")}</div>
          <div id="ecStrips"></div>
          <p class="note small"><span id="ecNote"></span> A dot is one match, a white dot a playoff match. The band holds the middle half of the robot's matches.</p></section>
        <section><h2>Where they spend the match</h2><div id="ecZones"></div></section>
        ${trend ? `<section><h2>As the event went on</h2>${trend}<p class="note small">Average fuel per match in the first and second half of a robot's qualification matches. A bar is one match.</p></section>` : ""}
        ${agree ? `<section><h2>Does it match the ratings?</h2>${agree}<p class="note small">Fuel per match, one dot per team. On the line, our estimate and the ${R.kind} agree. Both share out the same alliance scores: ours by the shots seen on video, the ${R.kind} by comparing results across matches.</p></section>` : ""}
      </div>
      <details class="more" id="ecTable"><summary><h2>All scouting numbers</h2></summary><div></div></details>
      ${seasonFigures(s)}`;
    const drawStrips = (m) => { this.metric = m; $("ecNote").textContent = metrics.find((k) => k.id === m).note; for (const b of $("ecMetric").children) { b.classList.toggle("on", b.dataset.m === m); b.setAttribute("aria-pressed", String(b.dataset.m === m)); } $("ecStrips").innerHTML = C.stripsHtml(C.strips(games, m), m, shown("strips")); };
    const drawZones = () => { $("ecZones").innerHTML = C.zonesHtml(C.zones(season, ek, this.zone), this.zone, shown("zones")); };
    $("ecMetric").onclick = (e) => { const b = e.target.closest("[data-m]"); if (b) drawStrips(b.dataset.m); };
    $("ecStrips").onclick = (e) => { if (e.target.closest("[data-more]")) { this.open.add("strips"); drawStrips(this.metric); } };
    $("ecZones").onclick = (e) => { const b = e.target.closest("[data-zone]"); if (b) this.zone = b.dataset.zone; else if (e.target.closest("[data-more]")) this.open.add("zones"); else return; drawZones(); };
    drawStrips(metric);
    drawZones();
    this.table($("ecTable"), season, ek, ["team", "trk", "id"]);
  }

  rankings(body, ek, season) {
    const R = C.ratings(season, ek), sb = `<a class="tba" href="${SB_SITE}/event/${encodeURIComponent(ek)}" target="_blank" rel="noopener">Statbotics</a>`, tba = `<a class="tba" href="${esc(eventUrl(ek))}" target="_blank" rel="noopener">The Blue Alliance</a>`;
    if (!R.ranked && !R.kind) { body.innerHTML = `<p class="dim">This event has no qualification ranking and no ratings: only playoff matches were played.</p>`; return; }
    const both = R.ranked && R.kind, by = !R.ranked ? "rating" : !R.kind ? "rank" : this.order;
    body.innerHTML = `<p class="ec-lead">${R.ranked ? `<b>Rank</b> is the official qualification ranking. ` : ""}${R.kind === "EPA" ? `<b>EPA</b> is the rating from ${sb}, its version of Elo: the points a robot adds to its alliance's score.` : R.kind ? `<b>OPR</b> is the rating of ${tba}: the points a robot adds to its alliance's score. ${sb} has no ratings for this event here.` : ""}</p>
      ${both ? `<div class="ec-seg" id="ecOrder" role="group" aria-label="Order by"><button type="button" data-o="rank">By rank</button><button type="button" data-o="rating">By ${R.kind}</button></div>` : ""}
      <div id="ecRate"></div>
      <p class="note small">${R.kind ? `The lighter part of a bar is auto. ` : ""}${both ? `▲ or ▼: rated at least ${C.farOf(R)} places above or below its rank, often down to its schedule and partners. ` : ""}Ranks from ${tba}.</p>
      <details class="more" id="ecTable"><summary><h2>All ranking numbers</h2></summary><div></div></details>`;
    const draw = (o) => { $("ecRate").innerHTML = C.ratingsHtml(R, o); if (both) for (const b of $("ecOrder").children) { b.classList.toggle("on", b.dataset.o === o); b.setAttribute("aria-pressed", String(b.dataset.o === o)); } };
    if (both) $("ecOrder").onclick = (e) => { const b = e.target.closest("[data-o]"); if (b) draw((this.order = b.dataset.o)); };
    draw(by);
    if (season.events[ek]) this.table($("ecTable"), season, ek, ["team", "off", "sb"]); else $("ecTable").remove();
  }

  // the full table of one kind of number, made when it is first opened
  table(box, season, ek, groups) {
    box.addEventListener("toggle", () => { if (box.open && !box.dataset.made) { box.dataset.made = "1"; new RankTable(this.app, box.querySelector("div"), { groups }).render(season, ek); } });
  }
}

// ------------------------------------------------------------------ match page header (above Playback / Robots / Auto)
// ranking points beside the official score (qualification matches only; playoffs have none).
// The three dots are the bonus points in The Blue Alliance's order, filled when earned; they are
// drawn by matchHeaderBonus once the match's own file, which names the bonuses, has loaded.
const RP_BONUS = ["Energized", "Supercharged", "Traversal"];
const hasRp = (rp) => rp !== null && rp !== undefined;
const rpHtml = (a, rp) => !hasRp(rp) ? "" :
  `<span class="sb-rp" data-rp="${a}" title="${rp} ranking points"><span class="rp-dots" aria-hidden="true"></span><b>${rp}</b> RP<span class="sr rp-sr"></span></span>`;

export function matchHeaderBonus(meta) {
  // teams that may not have played (possible no-show, meta.robots[slot].doubtful): dotted underline and a tooltip
  for (const r of Object.values((meta && meta.robots) || {})) {
    if (!r || !r.doubtful || r.absent || !r.team) continue;
    for (const el of document.querySelectorAll("#matchHead .sb-teams a")) {
      if (el.textContent.trim() !== String(r.team) || el.classList.contains("maybe-team")) continue;
      el.classList.add("maybe-team");
      el.title = `${r.team} may not have played this match. ${r.doubt_note || ""}`.trim();
    }
  }
  // teams that did not play (tracker no-show rule, meta.robots[slot].absent): number crossed out plus "DNP"
  for (const r of Object.values((meta && meta.robots) || {})) {
    if (!r || !r.absent || !r.team) continue;
    for (const el of document.querySelectorAll("#matchHead .sb-teams a")) {
      if (el.textContent.trim() !== String(r.team) || el.classList.contains("dnp-team")) continue;
      el.classList.add("dnp-team");
      const why = `${r.team} did not play this match. ${r.absent_note || "Not on the field."}`;   // short; the long reason is on the Robots card
      el.title = why;
      el.insertAdjacentHTML("afterend", `<sup class="dnp-sup" title="${esc(why)}">DNP</sup>`);
    }
  }
  const t = meta && meta.tba;
  for (const a of ["red", "blue"]) {
    const el = document.querySelector(`#matchHead .sb-rp[data-rp="${a}"]`), x = t && t[a];
    if (!el || !x || !hasRp(x.rp) || !Array.isArray(x.bonus_rp)) continue;
    const got = RP_BONUS.filter((b) => x.bonus_rp.includes(b));
    const words = got.length ? `Bonus earned: ${got.join(", ")}.` : "No bonus earned.";
    el.querySelector(".rp-dots").innerHTML = RP_BONUS.map((b) => `<i class="rp-dot${got.includes(b) ? " on" : ""}"></i>`).join("");
    el.title = `${x.rp} ranking points. ${words} Dots: ${RP_BONUS.join(", ")}.`;
    el.querySelector(".rp-sr").textContent = `. ${words}`;
  }
}

export function matchHeader(app, id, tab) {
  const m = app.matchById.get(id), el = $("matchHead");
  if (!m) { el.innerHTML = ""; return; }
  const ek = m.event_key || "";
  const evRows = eventRows(app, ek), row = evRows.find((r) => r.t && r.t.id === id) || { o: null, t: m, label: m.tba_label || m.id };
  const tracked = evRows.filter((r) => r.t), i = tracked.findIndex((r) => r.t.id === id);
  const prev = i > 0 ? tracked[i - 1] : null, next = i >= 0 && i < tracked.length - 1 ? tracked[i + 1] : null;
  const label = longLabel(row.label || m.id), o = row.o, isPlayed = played(o);
  const base = `/match/${encodeURIComponent(id)}`;
  const side = (a) => {
    const w = isPlayed && o.winner === a;
    return `<div class="sb-row ${a}${w ? " w" : ""}"><span class="sb-teams">${allianceOf(row, a).map((x) => x.team ? teamLink(x.team, ek) : `<span class="team-unknown">${esc(x.slot)}</span>`).join("")}</span>
      ${w ? `<span class="win">win</span>` : ""}<span class="sb-score">${isPlayed ? o[a].score : "–"}</span>${isPlayed ? rpHtml(a, o[a].rp) : ""}</div>`;
  };
  const result = !o ? `<span class="dim">no official result here</span>` : !isPlayed ? `<span class="dim">not played</span>`
    : o.winner ? `<b class="res-${o.winner[0]}">${o.winner === "red" ? "Red" : "Blue"} wins</b>` : `<b>Tie</b>`;
  const pn = (r, dir) => r ? `<a class="pn" href="/match/${encodeURIComponent(r.t.id)}${tab !== "play" ? `/${tab}` : ""}" rel="${dir}" title="${dir === "prev" ? "Previous" : "Next"} tracked match at this event">${dir === "prev" ? "‹ " : ""}<span class="pn-l">${esc(r.label)}</span>${dir === "next" ? " ›" : ""}</a>`
    : `<span class="pn off">${dir === "prev" ? "‹ first" : "last ›"}</span>`;
  el.innerHTML = `
    <nav class="crumbs" aria-label="Breadcrumb"><a href="/events">Events</a><span aria-hidden="true">›</span>${ek ? `<a href="/event/${encodeURIComponent(ek)}">${esc(eventName(ek, true))}</a><span aria-hidden="true">›</span>` : ""}<span>${esc(label)}</span></nav>
    <div class="mh-grid">
      <div class="mh-title"><h1>${esc(label)}</h1>
        <div class="mh-nav">${pn(prev, "prev")}${pn(next, "next")}</div></div>
      <div class="scorebox">${side("red")}${side("blue")}
        <div class="sb-foot">${result} ${o ? offTag("TBA") : ""}${m.tba_match_key ? ` · ${matchKeyLink(m.tba_match_key, "The Blue Alliance")}` : ""}</div></div>
    </div>
    ${subTabs([["play", "Playback", base], ["robots", "Robots", `${base}/robots`], ["auto", "Auto", `${base}/auto`]], tab, "Match views")}`;
}

// ------------------------------------------------------------------ team header (above Matches / Compare / Auto)
export function teamHeader(app, team, tab) {
  const el = $("teamHead"), has = !!app.index.teams[team];
  const info = teamInfo(team) || {}, nick = nickname(team);
  const where = [info.city, info.state_prov, info.country].filter(Boolean).join(", ");
  const base = `/team/${encodeURIComponent(team)}`;
  const noData = has ? null : "no tracked matches for this team";
  el.innerHTML = `
    <nav class="crumbs" aria-label="Breadcrumb"><a href="/teams">Teams</a><span aria-hidden="true">›</span><span>${esc(team)}</span></nav>
    <div class="page-head">
      <h1>Team ${esc(team)}${nick ? ` <span class="t-nick">${esc(nick)}</span>` : ""}</h1>
      <p class="dim">${where ? `${esc(where)} · ` : ""}${tbaTeamLink(team, Object.keys(TBA.events)[0] || null, { text: "The Blue Alliance" })}
        · <a class="tba" href="${SB_SITE}/team/${encodeURIComponent(team)}" target="_blank" rel="noopener">Statbotics</a></p>
    </div>
    ${subTabs([["matches", "Matches", base], ["compare", "Compare matches", `${base}/compare`, noData], ["auto", "Auto routines", `${base}/auto`, noData]], tab, "Team pages")}`;
}

// ------------------------------------------------------------------ team page: Matches tab
export class TeamView {
  constructor(app) { this.app = app; }

  async show(team) {
    const app = this.app, el = $("view-team"), index = app.index;
    const [season, figs] = await Promise.all([loadSeason(index).catch(() => null), loadFigures(index)]);
    const entries = index.teams[team] || [];
    const slotOf = new Map(entries.map((e) => [e.match, e.slot]));
    // events: where it has a tracked match, plus every event whose official team list has it
    const eks = new Set(entries.map((e) => (app.matchById.get(e.match) || {}).event_key).filter((k) => k !== undefined && k !== null));
    for (const [ek, ev] of Object.entries(TBA.events)) if (ev.teams && ev.teams[team]) eks.add(ek);
    const order = [...eks].sort((a, b) => (eventInfo(a).start_date || "9999").localeCompare(eventInfo(b).start_date || "9999") || a.localeCompare(b));
    if (!order.length) { el.innerHTML = `<p class="dim">No matches for team ${esc(team)} on this site. ${tbaTeamLink(team, null, { text: "The Blue Alliance" })}</p>`; return; }
    const st = season && season.teams[team];
    let W = 0, L = 0, T = 0, nOff = 0;
    const sections = order.map((ek) => {
      const rows = eventRows(this.app, ek).filter((r) => (r.t && slotOf.has(r.t.id)) || (r.o && ["red", "blue"].some((a) => r.o[a].teams.includes(+team) || r.o[a].surrogates.includes(+team))));
      for (const r of rows) {
        if (!r.o || !played(r.o)) continue;
        nOff++;
        const a = ["red", "blue"].find((x) => r.o[x].teams.includes(+team) || r.o[x].surrogates.includes(+team));
        if (!a) continue;
        if (r.o.winner === a) W++; else if (r.o.winner) L++; else T++;
      }
      return this.eventSection(ek, team, rows, st && st.events[ek], figs, slotOf);
    });
    const s = st ? st.season : null, o = official(team, null);
    const tile = (lab, num, sub = "") => `<div class="tile"><div class="lab">${lab}</div><div class="num">${num}</div>${sub ? `<div class="sub dim">${sub}</div>` : ""}</div>`;
    const part = (k) => (s && fin(s[k]) && fin(s.extras_n) && s.extras_n < s.n ? `from ${s.extras_n} of ${s.n} tracked matches` : "");
    const sb = s && s.sb;
    el.innerHTML = `
      <div class="home-tiles team-tiles">
        ${tile("Matches tracked", s ? int(s.n) : "0", [nOff ? `of ${int(nOff)} official matches played` : "", s && s.dnp ? `did not play in ${int(s.dnp)} (not counted)` : "", s && s.doubt ? `may not have played in ${int(s.doubt)} (not counted)` : ""].filter(Boolean).join(" · "))}
        ${tile(`Record ${offTag("TBA")}`, nOff ? `${W}–${L}–${T}` : "–", o.events ? `qualifications ${o.w}–${o.l}–${o.t}; best rank ${o.best.rank}/${o.best.count}` : "W–L–T, all official matches")}
        ${tile(`Fuel / match <span class="est-tag">est.</span>`, s ? `~${fx(s.fuel)}` : "–", s ? `range ${fx(s.fuel_lo)}–${fx(s.fuel_hi)} · auto ${fx(s.auto, 1)}` : "")}
        ${tile("Passes / match", s && fin(s.pass_own) ? `${fx(s.pass_own, 1)}${part("pass_own") ? "*" : ""}` : "–", s && fin(s.pass_own) ? [`${fx(s.pass_own_land, 1)} seen landing in its zone`, part("pass_own")].filter(Boolean).join(" · ") : "not analysed yet")}
        ${tile("Dead time / match", s && fin(s.dead_s) ? `${fx(s.dead_s, 1)}<small> s</small>${part("dead_s") ? "*" : ""}` : "–", s && fin(s.dead_s) ? part("dead_s") || "sitting still for no visible reason" : "not analysed yet")}
        ${tile("Distance / match", s && fin(s.dist_m) ? `${fx(toFt(s.dist_m))}<small> ft</small>` : "–", s && fin(s.spd_p95) ? `top speed ${fx(toFt(s.spd_p95), 1)} ft/s` : "")}
        ${tile(`EPA <a class="tba" href="${SB_SITE}/team/${encodeURIComponent(team)}" target="_blank" rel="noopener">Statbotics</a>`, sb && fin(sb.epa) ? fx(sb.epa, 1) : "–", sb && fin(sb.rank_w) ? `world rank ${sb.rank_w} of ${sb.of_w}${fin(sb.rank_d) ? ` · district ${sb.rank_d}` : ""}` : "no season rating")}
      </div>
      <p class="note small">One section per event, by date. Every official match is listed; greyed rows were not tracked. The team's own number is
        outlined; W / L is its result. Fuel, passes, dead time and distance are this robot's numbers from the video (estimates; the software does not see every pass).
        * = from only some of its tracked matches. Team numbers in tracked matches were mostly read by software, not confirmed by a person.</p>
      ${sections.join("")}`;
  }

  eventSection(ek, team, rows, est, figs, slotOf) {
    const ev = TBA.events[ek], rk = ev && ev.rankings && ev.rankings.teams && ev.rankings.teams[team];
    const nT = rows.filter((r) => r.t).length;
    const facts = [
      rk ? `Rank <b>${rk.rank}</b> of ${ev.rankings.count}` : "",
      rk ? `record <b>${rk.wins}–${rk.losses}–${rk.ties}</b> <span class="dim">(quals)</span>` : "",
      `${nT - (est && est.dnp ? est.dnp : 0) - (est && est.doubt ? est.doubt : 0)} of ${rows.length} matches tracked`,
      est && est.dnp ? `did not play in ${est.dnp}` : "",
      est && est.doubt ? `may not have played in ${est.doubt} (not counted)` : "",
      est && fin(est.fuel) ? `fuel ~${fx(est.fuel)} / match <span class="est-tag">est.</span>` : "",
      est && est.sb && fin(est.sb.epa) ? `EPA ${fx(est.sb.epa, 1)}` : "",
    ].filter(Boolean).join(" · ");
    return `<section class="t-event">
      <h2><a href="/event/${encodeURIComponent(ek)}">${esc(eventName(ek))}</a> <span class="dim small">${esc(fmtDates(eventInfo(ek)))}</span></h2>
      <p class="t-facts">${facts}</p>
      ${rows.length ? matchTable(rows, { ek, figs, team, slotOf }) : `<p class="dim small">No matches listed.</p>`}</section>`;
  }
}

// ------------------------------------------------------------------ Teams page (/teams)
export class TeamListView {
  constructor(app) { this.app = app; this.q = ""; this.rank = null; }

  async show() {
    const app = this.app, el = $("view-teamlist");
    const season = await loadSeason(app.index).catch(() => null);
    const teams = Object.keys(app.index.teams).sort((a, b) => +a - +b);
    el.innerHTML = `
      <div class="page-head"><h1>Teams</h1>
        <p class="dim">${teams.length} teams with tracked matches. Pick one to see all its matches across the season.</p></div>
      <label class="filter"><span class="sr">Find a team</span><input type="search" id="teamFilter" placeholder="Team number or name" autocomplete="off" value="${esc(this.q)}"></label>
      <div class="team-list" id="teamList"></div>
      <h2>Season rankings <span class="dim small">all events</span></h2>
      <div id="teamsRank"></div>`;
    const list = $("teamList");
    const draw = () => {
      const f = this.match();
      const shown = teams.filter(f);
      list.innerHTML = shown.length ? shown.map((t) => {
        const n = (app.index.teams[t] || []).length, nk = nickname(t);
        return `<a class="team-item" href="/team/${encodeURIComponent(t)}"><b>${esc(t)}</b><span class="nk">${esc(nk)}</span><span class="dim small">${n} tracked</span></a>`;
      }).join("") : `<p class="dim">No team matches "${esc(this.q)}".</p>`;
      if (this.rank) { this.rank.filter = this.q ? f : null; this.rank.renderTable(); }
    };
    if (season) {
      if (!this.rank) this.rank = new RankTable(app, null, { eventSelect: true });
      this.rank.el = $("teamsRank");
      this.rank.filter = this.q ? this.match() : null;
      this.rank.render(season, null);
    } else $("teamsRank").innerHTML = `<p class="error">Season numbers not available.</p>`;
    draw();
    $("teamFilter").oninput = (e) => { this.q = e.target.value.trim(); draw(); };
  }

  // the search: digits match the start of the team number, words match the nickname
  match() {
    const q = this.q.toLowerCase();
    if (!q) return () => true;
    return (t) => (/^\d+$/.test(q) ? t.startsWith(q) : nickname(t).toLowerCase().includes(q) || t.startsWith(q));
  }
}

// ------------------------------------------------------------------ search box in the top bar
export class Search {
  constructor(app) {
    this.app = app; this.input = $("q"); this.list = $("qList"); this.items = [];
    this.input.addEventListener("input", () => this.update());
    this.input.addEventListener("focus", () => this.update());
    this.input.addEventListener("keydown", (e) => this.onKey(e));
    this.list.addEventListener("click", () => this.close());
    document.addEventListener("click", (e) => { if (!e.target.closest(".search")) this.close(); });
    this.bindList();
  }

  candidates() {
    if (this.all) return this.all;
    const idx = this.app.index, out = [];
    const evs = new Set([...Object.keys(idx.events || {}), ...Object.keys(TBA.events)]);
    for (const ek of evs) {
      const e = eventInfo(ek);
      out.push({ kind: "event", href: `/event/${encodeURIComponent(ek)}`, label: e.name || ek, sub: [fmtDates(e), e.short_name].filter(Boolean).join(" · "),
        text: `${e.name || ""} ${e.short_name || ""} ${ek} ${e.city || ""}`.toLowerCase(), date: e.start_date || "" });
    }
    for (const t of Object.keys(idx.teams)) out.push({ kind: "team", href: `/team/${encodeURIComponent(t)}`, label: t, sub: nickname(t), num: t, text: nickname(t).toLowerCase() });
    return (this.all = out);
  }

  results(q) {
    q = q.trim().toLowerCase();
    if (!q) return [];
    const c = this.candidates(), out = [];
    if (/^\d+$/.test(q)) {
      out.push(...c.filter((x) => x.kind === "team" && x.num === q), ...c.filter((x) => x.kind === "team" && x.num !== q && x.num.startsWith(q)).sort((a, b) => +a.num - +b.num));
    } else {
      const words = q.split(/\s+/);
      const hit = (x) => words.every((w) => x.text.includes(w));
      out.push(...c.filter((x) => x.kind === "team" && hit(x)), ...c.filter((x) => x.kind === "event" && hit(x)).sort((a, b) => a.date.localeCompare(b.date)));
    }
    return out.slice(0, 8);
  }

  update() {
    if (!this.full) this.full = loadTba(this.app.index).then(() => { this.all = null; if (document.activeElement === this.input) this.update(); });
    const r = this.items = this.results(this.input.value);
    this.list.innerHTML = r.map((x, i) => `<li><a href="${x.href}" data-i="${i}" aria-label="${esc(`${x.kind} ${x.label}${x.sub ? `, ${x.sub}` : ""}`)}"><span class="q-kind">${x.kind}</span> <b>${esc(x.label)}</b> <span class="dim">${esc(x.sub || "")}</span></a></li>`).join("")
      + (this.input.value.trim() && !r.length ? `<li class="q-none dim">Nothing found</li>` : "");
    this.list.classList.toggle("hidden", !this.input.value.trim());
    this.input.setAttribute("aria-expanded", String(!this.list.classList.contains("hidden")));
  }

  close() { this.list.classList.add("hidden"); this.input.setAttribute("aria-expanded", "false"); }

  onKey(e) {
    const links = [...this.list.querySelectorAll("a")];
    if (e.key === "Enter") { e.preventDefault(); if (this.items[0]) { go(this.items[0].href); this.input.value = ""; this.close(); this.input.blur(); } }
    else if (e.key === "ArrowDown" && links.length) { e.preventDefault(); links[0].focus(); }
    else if (e.key === "Escape") { this.close(); this.input.blur(); }
  }

  // arrow keys inside the result list
  bindList() {
    this.list.addEventListener("keydown", (e) => {
      const links = [...this.list.querySelectorAll("a")], i = links.indexOf(document.activeElement);
      if (e.key === "ArrowDown") { e.preventDefault(); (links[i + 1] || links[i]).focus(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); i > 0 ? links[i - 1].focus() : this.input.focus(); }
      else if (e.key === "Escape") { this.close(); this.input.focus(); }
    });
    this.list.addEventListener("click", (e) => { if (e.target.closest("a")) this.input.value = ""; });
  }
}
