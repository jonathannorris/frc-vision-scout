// The team page: /team/<team> (Scouting), /team/<team>/auto (Autos) and /team/<team>/matches (Matches). As on the event
// page, Scouting and Autos show our video tracking. Scouting also compares fuel with the ratings. Matches shows official results
// with Statbotics' rating. Matches reads season.json and season_matches.json only; Scouting (its maps, js/heat.js) and Autos also
// the meta.json of the matches they show, one event at a time. (Until 22 Dec 2026 there were Matches, Compare matches and Auto routines.)
import { pinHead, stickName } from "./pinhead.js";
import { soonLinks } from "./queue.js";
import { hasCounts, countSeg, countKey, isReplayed } from "./fuelcount.js";
import { esc, toFt, loadMeta, loadLists, inSeason, PASS_NOTE } from "./data.js";
import { TBA, tbaTeamLink, teamMark, nickname, teamInfo, offseasonAt, unofficialAt } from "./tba.js";
import { OFFSEASON, offTagHtml } from "./offseason.js";
import { loadSeason, loadFigures, official, fin, fx, int, ownEpa } from "./home.js";
import { eventLine, isHouston } from "./eventnames.js";
import { drawAutos, LANES, startUnknown, quality } from "./autoview.js";
import { startRuleSoon, startsOfMeta, startLane, startCounts, seenLate, SEEN_BY_S } from "./startrule.js";
import { teleopHeat, drawTeamHeat, GAP_S } from "./heat.js";
import { eventRows, matchTable, subTabs, eventInfo, played, SB_SITE, ESTIMATES } from "./pages.js";
import { setAddress } from "./route.js";
import { cueRows, cueEdges } from "./scrollcue.js";
import * as C from "./eventcharts.js";
import { num } from "./eventcharts.js";
import { seasonWords, eventWords } from "./teamsummary.js";
import { helpHtml, bindHelp } from "./help.js";
import { save, teamMatchesCsv, teamMatchesFile } from "./datapage.js";
import { fuelHistory, fuelChartHtml, fuelRatingsHtml, fuelLinesSay, bindFuelChart } from "./teamfuel.js";
import { loadIcons, iconHtml } from "./teamicons.js";

const $ = (id) => document.getElementById(id);
const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
export { num } from "./eventcharts.js";
const TABS = [["scouting", "Scouting", ""], ["auto", "Autos", "/auto"], ["matches", "Matches", "/matches"]];
const NO_DISTRICT = ["Regionals", "Other events"], isChamps = (ek) => /^\d{4}[a-z]{2}s?cmp\d?$|^\d{4}cancmp$/.test(ek);
export const tabOf = (t) => (t === "auto" || t === "matches" ? t : "scouting"); // "compare", an old tab, opens Scouting

export function teamHeader(app, team, tab) {
  const has = !!app.index.teams[team], info = teamInfo(team) || {}, nick = nickname(team), base = `/team/${encodeURIComponent(team)}`;
  const where = [info.city, info.state_prov, info.country].filter(Boolean).join(", ");
  $("teamHead").innerHTML = `${has && inSeason(app.index, team) ? `<a class="cmp-link" href="/compare/${encodeURIComponent(team)}">Compare</a>` : ""}
    <nav class="crumbs" aria-label="Breadcrumb"><a href="/teams">Teams</a><span aria-hidden="true">›</span><span>${esc(team)}</span></nav>
    <div class="page-head"><span id="tIcon"></span><h1>${esc(team)}${nick ? ` <span class="t-nick">${esc(nick)}</span>` : ""}</h1> ${teamMark(team)}${where ? `<p class="dim">${esc(where)}</p>` : ""}<p id="tSoon" class="dim" hidden></p></div>
    ${subTabs(TABS.map(([id, name, path]) => [id, name, base + path, has || id === "matches" ? null : "no tracked matches for this team"]), tab, "Team pages").replace("</nav>", `${stickName(`<span id="tIcon2"></span><b>${esc(team)}</b>${nick ? ` <span>${esc(nick)}</span>` : ""}`)}</nav>`)}`;
  pinHead($("teamHead"));
  // its events that are still in the queue: added when the queue is here, the page does not wait for it
  app.waiting().then((all) => { const el = $("tSoon"), soon = all.filter((e) => e.teams.includes(String(team))); if (el && app.team === team && soon.length) { el.innerHTML = `Not processed yet: ${soonLinks(soon)}.`; el.hidden = false; } });
  loadIcons().then((I) => { if (app.team === team) for (const id of ["tIcon", "tIcon2"]) if ($(id)) $(id).outerHTML = iconHtml(I, team); });
}

// ------------------------------------------------------------------ the numbers
// a team's events in order of date: [{ek, name, rows (its matches there), games (the tracked ones, eventcharts.teamGames)}]. Off-season
// events come after the official ones and are marked `off`: no number of the season may have them in it (seasonOf, offsOf)
export const seasonOf = (evs) => evs.filter((e) => !e.off), offsOf = (evs) => evs.filter((e) => e.off);
export function teamEvents(app, team, figs) {
  const slots = new Map((app.index.teams[team] || []).map((e) => [e.match, e.slot])), eks = new Set();
  for (const id of slots.keys()) { const m = app.matchById.get(id); if (m && m.event_key) eks.add(m.event_key); }
  for (const [ek, ev] of Object.entries(TBA.events)) if (ev.teams && ev.teams[team]) eks.add(ek);
  for (const ek of eks) if (unofficialAt(team, ek)) eks.delete(ek); // the same number, but not this team
  const sideOf = (o) => ["red", "blue"].find((a) => o[a].teams.includes(+team) || o[a].surrogates.includes(+team));
  return [...eks].sort((a, b) => offseasonAt(a) - offseasonAt(b) || (eventInfo(a).start_date || "9999").localeCompare(eventInfo(b).start_date || "9999") || a.localeCompare(b)).map((ek) => {
    const all = eventRows(app, ek), rows = all.filter((r) => (r.t && slots.has(r.t.id)) || (r.o && sideOf(r.o))), byId = new Map(rows.filter((r) => r.t).map((r) => [r.t.id, r]));
    const games = (C.teamGames(rows, figs).get(String(team)) || []).map((g) => {
      const o = byId.get(g.id).o, replayed = isReplayed(figs.matches[g.id]), a = played(o) && !replayed ? sideOf(o) : null, f = figs.get(g.id, slots.get(g.id)) || {};
      return { ...g, slot: slots.get(g.id), lo: f.fuel_lo, hi: f.fuel_hi, replayed, res: a ? (o.winner === a ? "won" : o.winner ? "lost" : "tied") : null, score: a ? `${o[a].score}–${o[a === "red" ? "blue" : "red"].score}` : "" };
    });
    return { ek, name: eventLine(ek, eventInfo(ek)).name, rows, games, all, fuelEpa: app.index.events?.[ek]?.fuel_epa, ...(offseasonAt(ek) ? { off: true } : {}) };
  });
}

// how many of a team's matches have no camera on its own human player's throws (index.json human_throws_not_shown), in words, else "".
// The camera can change during an event, so a rise from one day to the next is partly this
export function throwsWords(games, matchById) {
  const n = games.filter((g) => ((matchById.get(g.id) || {}).human_throws_not_shown || []).includes(String(g.slot)[0] === "R" ? "red" : "blue")).length;
  return n ? `In ${n === games.length ? (n === 1 ? "this match" : "these matches") : `${n} of ${games.length} matches`} no camera shows its human player's throws, so its auto fuel there is probably 1 to 3 too high.` : "";
}

// the groups a team can be compared in, each a set of events: every official event, its district's, its district's championship
// (Ontario's provincials, a state championship) and the championship in Houston; only those it played in
export function groupsOf(season, team) {
  const mine = new Set(Object.keys((season.teams[team] || { events: {} }).events)), lines = Object.keys(season.events).filter((ek) => ek && !offseasonAt(ek)).map((ek) => eventLine(ek, { ...season.events[ek], ...eventInfo(ek) }));
  const home = (lines.find((l) => mine.has(l.key) && !isHouston(l) && !NO_DISTRICT.includes(l.district)) || {}).district, champs = lines.filter((l) => l.district === home && isChamps(l.key));
  const out = [{ id: "all", name: "All", where: "over the season", eks: null },
    { id: "district", name: home, where: `at ${home} events`, eks: lines.filter((l) => home && l.district === home).map((l) => l.key) },
    { id: "champs", name: home === "Ontario" ? "Provincials" : champs.some((l) => /State/.test(season.events[l.key].name || "")) ? "State championship" : "District championship", where: `at the ${home === "Ontario" ? "provincials" : `${home} championship`}`, eks: champs.map((l) => l.key) },
    { id: "houston", name: "Championship", where: "at the championship in Houston", eks: lines.filter(isHouston).map((l) => l.key) }];
  return out.filter((g) => !g.eks || g.eks.some((k) => mine.has(k)));
}
// the matches behind a number; the older name is in season files from before 23 Dec 2026
const COUNTED = { att: ["att_n"], pass_own: ["pass_n", "extras_n"], dead_s: ["dead_n", "extras_n"], def_s: ["def_n"], defd_s: ["defd_n"], dist_m: ["dist_n"], spd_p95: ["spd_n"] };
export const countOf = (e, k) => { for (const c of COUNTED[k] || []) if (fin(e[c])) return e[c]; return e.n; };
// every team's tracked matches with their numbers (season_matches.json), from which averages over some events are made: team -> [{ek, fuel, ...}].
// The matches season.json counts too: not one the team did not play, or may not have
export function matchNumbers(index, figs) {
  const out = new Map();
  if (!figs) return out;
  for (const m of index.matches) {
    const x = figs.matches[m.id];
    for (const [slot, team] of Object.entries((x && m.teams) || {})) {
      const f = team && ![...(x.dnp || []), ...(x.doubt || [])].includes(slot) ? figs.get(m.id, slot) : null;
      if (!f) continue;
      if (!out.has(String(team))) out.set(String(team), []);
      out.get(String(team)).push({ ek: m.event_key || "", ...f });
    }
  }
  return out;
}
const median = (a) => { const s = [...a].sort((x, y) => x - y), i = s.length >> 1; return s.length % 2 ? s[i] : (s[i - 1] + s[i]) / 2; };
// Keep the low bits as Python 3.12's sum does. A small error adding times or distances can change a tie.
function seasonMean(values) {
  let sum = 0, correction = 0;
  for (const v of values) {
    const next = sum + v;
    correction += Math.abs(sum) >= Math.abs(v) ? (sum - next) + v : (v - next) + sum;
    sum = next;
  }
  return (sum + correction) / values.length;
}

// Python round: toFixed uses the binary value but rounds exact halves up. Test for a half with just
// the power of two in 10^digits (the factor of five is odd), then pick the nearest even last digit.
function seasonValue(k, v) {
  const digits = k === "spd_p95" ? 2 : 1;
  if (Math.abs(v * 2 ** digits) % 1 !== 0.5) return +v.toFixed(digits);
  const scale = 10 ** digits / 2;
  return Math.round(v * scale) / scale;
}

// a team's averages over some events; its season's own numbers when those are all it played. With its matches (rows, matchNumbers) they are made
// as season.json's are (dashboard_season.py team_stats): the mean of the matches in which a number is known, the median for the speed, attempts from
// min matches on. Without them, or for a number the file does not have, from the events' own averages, which is close
export function averageAt(t, eks, rows = null, min = 3) {
  const all = Object.keys(t.events).filter((k) => !offseasonAt(k)), at = eks ? all.filter((k) => eks.includes(k)) : all;
  if (at.length === all.length) return t.season;
  if (!at.length) return null;
  const out = { n: at.reduce((a, k) => a + t.events[k].n, 0) }, there = (rows || []).filter((r) => at.includes(r.ek));
  for (const [k] of STAND) { // passes, stopped time and defence are weighed by the matches they were counted in
    if (there.length && k in there[0]) {
      const l = there.filter((r) => fin(r[k]) && !(k === "att" && r.att_few)).map((r) => +r[k]);
      out[k] = !l.length || (k === "att" && l.length < min) ? null : seasonValue(k, k === "spd_p95" ? median(l) : seasonMean(l));
      if (COUNTED[k]) out[COUNTED[k][0]] = l.length;
      continue;
    }
    let w = 0, v = 0;
    for (const e of at.map((ek) => t.events[ek])) if (fin(e[k])) { const n = countOf(e, k); w += n; v += n * e[k]; }
    out[k] = w ? seasonValue(k, v / w) : null;
    if (COUNTED[k]) out[COUNTED[k][0]] = w;
  }
  return out;
}

// what each line of the comparison is, in a sentence (shown on pointing at it, or a tap)
export const STAND_ABOUT = {
  auto: "Fuel that went in during auto. An estimate from the video.",
  fuel: "Fuel that went in over the whole match, auto included. An estimate from the video.",
  att: "All the fuel it sent at the hub, in or not. Not counted at every event yet.",
  def_s: "Time it spent within 5 ft of an opponent, in the opponents' zone.",
  defd_s: "Time an opponent spent within 5 ft of it, in its own zone.",
  dist_m: "How far it drove in a match.",
  spd_p95: "The speed it stays under for 95% of a match, so one short burst does not count.",
  dead_s: "Time it stood still for no visible reason. Less is better.",
};
// numbers missing in so many matches that a team needs enough matches with the number itself to be compared
export const ASKS_MATCHES = ["def_s", "defd_s", "att", "dist_m", "spd_p95"];
// where the team stands among the teams with enough tracked matches at those events (eks null: all):
// [{label, value, unit, rank, of, all (sorted values)}]
const STAND = [["auto", "Auto fuel scored"], ["fuel", "Fuel scored"], ["att", "Fuel attempted"], ["pass_own", "Passes"], ["def_s", "Defence", "s"], ["defd_s", "Defended", "s"], ["dist_m", "Distance", "ft", toFt], ["spd_p95", "Top speed", "ft/s", toFt], ["dead_s", "Stopped", "s", null, true]];
export function standing(season, team, eks = null, numbers = new Map()) {
  const min = season.min_matches || 3, out = [], avg = ([n, t]) => averageAt(t, eks, numbers.get(n), min);
  if (!season.teams[team]) return out;
  const me = avg([String(team), season.teams[team]]), others = Object.entries(season.teams).map(avg).filter((s) => s && s.n >= min);
  if (!me || me.n < min) return out;
  for (const [k, label, unit = "", conv, less] of STAND) {
    if (k === "pass_own") continue; // no ranking by passes for now (data.js PASS_NOTE)
    const enough = (s) => fin(s[k]) && !(ASKS_MATCHES.includes(k) && countOf(s, k) < min); // defence asks for that many matches where it was counted
    if (!enough(me)) continue;
    const c = conv || ((v) => v), all = others.filter(enough).map((s) => c(+s[k])).sort((a, b) => a - b), v = c(+me[k]);
    out.push({ k, label, unit, less: !!less, v, n: countOf(me, k), games: me.n, all, of: all.length, rank: 1 + all.filter((x) => (less ? x < v : x > v)).length });
  }
  return out;
}

// how far a team got in an event's playoffs, from the matches it played: "Won the event", "Finalist", "Out in the playoffs" or ""
export function playoffResult(ev, team) {
  const own = ev.rows.filter((r) => r.playoff && r.o && played(r.o));
  if (!own.length) return "";
  const f = own.find((r) => r.o.comp_level === "f");
  if (!f) return "Out in the playoffs";
  const mates = f.o[f.o.red.teams.includes(+team) ? "red" : "blue"].teams, sides = C.bracket(ev.all, { seeds: false }).final.sides;
  return !sides.some((x) => x.won) ? "In the final" : sides.find((x) => x.won).teams.filter((t) => mates.includes(t)).length >= 2 ? "Won the event" : "Finalist";
}

// ------------------------------------------------------------------ the pictures
function barsHtml(evs, metric) {
  const val = (g) => g[metric], list = evs.map((e) => ({ ...e, games: e.games.filter((g) => val(g) !== null) })).filter((e) => e.games.length);
  const top = C.niceMax(Math.max(1, ...list.flatMap((e) => e.games.map(val)))), h = (v) => `${Math.min(100, (v / top) * 100).toFixed(1)}%`;
  let i = 0;
  const games = list.flatMap((e) => e.games.map((g) => ({ ...g, ev: e.name })));
  return { games, html: `<div class="tp-box"><span class="tp-top">${num(top)}</span><div class="tp-plot${list.length > 3 ? " many" : ""}">${list.map((e) => `<div class="ev" data-ek="${esc(e.ek)}" style="--n:${e.games.length};flex-grow:${Math.max(4, e.games.length)}"><div class="pl">${e.games.map((g) => `<span class="c${g.playoff ? " po" : ""}" data-i="${i++}"><i style="height:${h(val(g))}"></i></span>`).join("")}<s style="bottom:${h(mean(e.games.map(val)))}"></s></div>
      <p>${esc(e.name)}<b>${num(mean(e.games.map(val)))}</b></p></div>`).join("")}</div></div><p class="ec-read" id="tpRead" aria-live="polite"></p>` };
}
// onPick(game, event key, by a mouse that only points): a bar was chosen; onLeave(): the mouse left the chart.
// sel: the match that was chosen before the chart was drawn again; left: how far it was scrolled then
function bindBars(root, B, k, { onPick, onLeave, sel = null, left = null }) {
  const plot = root.querySelector(".tp-plot"), read = root.querySelector("#tpRead"), cols = [...plot.querySelectorAll(".c")];
  read.innerHTML = `Average <b>${num(mean(B.games.map((g) => g[k.id])))}</b> ${k.unit} a match`;
  const mark = (c) => {
    for (const x of cols) x.classList.toggle("on", x === c);
    const g = B.games[+c.dataset.i];
    read.innerHTML = `<a href="/match/${encodeURIComponent(g.id)}">${esc(g.ev)}, ${esc(g.label)}</a>: <b>${num(g[k.id])}</b> ${k.unit}${g.res ? `, ${g.res} ${g.score}` : ""}`;
    return g;
  };
  let last = null;
  const pick = (e) => {
    let best = null, d = Infinity;
    for (const c of cols) { const r = c.getBoundingClientRect(), x = Math.abs(e.clientX - (r.left + r.right) / 2); if (x < d) { d = x; best = c; } }
    if (!best || (best === last && e.type === "pointermove")) return; // a press opens its event again, and so does coming back
    last = best;
    onPick(mark(best), best.closest(".ev").dataset.ek, e.pointerType === "mouse" && e.type === "pointermove");
  };
  // many events scroll sideways on a phone: there a touch picks by a tap, as dragging scrolls; the newest event is in view first
  plot.scrollLeft = left ?? plot.scrollWidth;
  const scrolls = plot.scrollWidth > plot.clientWidth + 1;
  plot.addEventListener("pointermove", (e) => { if (!scrolls || e.pointerType === "mouse") pick(e); });
  plot.addEventListener(scrolls ? "click" : "pointerdown", pick);
  plot.addEventListener("pointerleave", () => { last = null; onLeave(); });
  const was = sel && cols.find((c) => B.games[+c.dataset.i].id === sel);
  if (!was) return;
  mark(was);
  if (left === null) { const r = was.getBoundingClientRect(), b = plot.getBoundingClientRect(); plot.scrollLeft += r.left - b.left - b.width / 2; } // it comes from the fuel chart, which scrolls by itself
}

// "Distance and top speed are from 5 of its 18 matches.": the numbers that are missing in some of the matches
export function behindSay(list) {
  const by = new Map();
  for (const m of list) if (m.n < m.games) by.set(m.n, [...(by.get(m.n) || []), m.label.toLowerCase()]);
  const all = list.length ? list[0].games : 0;
  return [...by].sort((a, b) => a[0] - b[0]).map(([n, names]) => { const l = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0]; return ` ${l[0].toUpperCase()}${l.slice(1)}: from ${n} of its ${all} matches.`; }).join("");
}
function standingHtml(list) {
  return `<div class="ec-rows tp-stand${list.some((m) => m.rank >= 1000) ? " far" : ""}">${list.map((m) => {
    const lo = m.all[0], hi = m.all[m.all.length - 1], X = (v) => ((v - lo) / (hi - lo || 1)) * 1000;
    return `<div class="r"><span class="tl"><button type="button" aria-describedby="tpAbout-${m.k}">${m.label}</button><span class="tt" role="tooltip" id="tpAbout-${m.k}">${STAND_ABOUT[m.k]}</span></span><span class="tr"><svg viewBox="0 0 1000 10" preserveAspectRatio="none" aria-hidden="true"><path d="${m.all.map((v) => `M${X(v).toFixed(0)} 0V10`).join("")}"/></svg><i style="left:${(X(m.v) / 10).toFixed(1)}%"></i></span><span class="v">${num(m.v)}${m.unit ? `<small> ${m.unit}</small>` : ""}</span><span class="pos"><b>${C.nth(m.rank)}</b> of ${int(m.of)}</span></div>`; }).join("")}</div>`;
}

function zonesHtml(season, team, evs) {
  const row = (name, s, cls = "") => { const z = { own: s.z_own, mid: (s.z_mid || 0) + (s.z_bump || 0), opp: s.z_opp || 0 }; return `<div class="r ${cls}" title="${C.ZONES.map(([id, n]) => `${n}: ${Math.round(z[id] * 100)}%`).join(", ")}"><span class="nm">${esc(name)}</span><span class="bar">${C.ZONES.map(([id]) => `<i class="z-${id}" style="flex-grow:${(z[id] * 1000).toFixed(0)}">${z[id] >= 0.1 ? `${Math.round(z[id] * 100)}%` : ""}</i>`).join("")}</span></div>`; };
  const t = season.teams[team], all = Object.values(season.teams).map((x) => x.season).filter((s) => s && fin(s.z_own)), avg = Object.fromEntries(["z_own", "z_mid", "z_bump", "z_opp"].map((k) => [k, mean(all.map((s) => s[k] || 0))]));
  return `<div class="by-opp"><p class="ec-bars tp-zkey">${C.ZONES.map(([id, n]) => `<span class="z-${id}">${n}</span>`).join("")}</p>
    <div class="ec-rows ec-zones tp-zones">${evs.filter((e) => t.events[e.ek] && fin(t.events[e.ek].z_own)).map((e) => row(e.name, t.events[e.ek])).join("")}${row("Average robot", avg, "all")}</div></div>`;
}

// the share of robots that play defence in a match, over every event
const typicalDefence = (season) => { const d = (season.season || {}).defence; return d ? (d.qm[0] + d.playoff[0]) / (d.qm[1] + d.playoff[1]) : null; };
const typicalDefended = (season) => { const d = (season.season || {}).defended; return d ? (d.qm[0] + d.playoff[0]) / (d.qm[1] + d.playoff[1]) : null; };
// how often it plays defence: a square per match, filled when it did
function defenceHtml(evs, season) {
  const list = evs.map((e) => ({ name: e.name, g: e.games.filter((g) => g.def_s !== null) })).filter((e) => e.g.length), all = list.flatMap((e) => e.g), n = all.filter(C.defended).length;
  const d = (season.season || {}).defence;
  if (!all.length || !d) return "";
  const typical = typicalDefence(season);
  return `<p class="ec-say">Played defence in <b>${n} of ${all.length}</b> matches. The average robot does in ${C.oneIn(typical)}.</p>
    <div class="ec-rows tp-def">${list.map((e) => `<div class="r"><span class="nm">${esc(e.name)}</span><span class="sq">${e.g.map((g) => `<i class="${C.defended(g) ? "on" : ""}${g.playoff ? " po" : ""}" title="${esc(g.label)}: ${Math.round(g.def_s)} seconds"></i>`).join("")}</span><span class="v">${e.g.filter(C.defended).length} of ${e.g.length}</span></div>`).join("")}</div>`;
}
// how often it was defended itself: the same squares, filled with ten seconds or more of it
function defendedHtml(evs, season) {
  const list = evs.map((e) => ({ name: e.name, g: e.games.filter((g) => fin(g.defd_s)) })).filter((e) => e.g.length), all = list.flatMap((e) => e.g), n = all.filter(C.wasDefended).length;
  if (!all.length) return "";
  const typical = typicalDefended(season);
  return `<p class="ec-say">Was defended in <b>${n} of ${all.length}</b> matches, ${num(mean(all.map((g) => g.defd_s)))} seconds a match on average.${typical ? ` The average robot is in ${C.oneIn(typical)}.` : ""}</p>
    <div class="ec-rows tp-def">${list.map((e) => `<div class="r"><span class="nm">${esc(e.name)}</span><span class="sq">${e.g.map((g) => `<i class="${C.wasDefended(g) ? "on" : ""}${g.playoff ? " po" : ""}" title="${esc(g.label)}: ${Math.round(g.defd_s)} seconds"></i>`).join("")}</span><span class="v">${e.g.filter(C.wasDefended).length} of ${e.g.length}</span></div>`).join("")}</div>`;
}

// shape: the events that decide which columns there are, so that the tables of one team are alike; k: the measure that stands out
// how far off the fuel of a match could be, as one number: the larger side where the range is not even
export const offBy = (g) => (fin(g.fuel) && fin(g.lo) && fin(g.hi) ? ` <small class="off-by">±${Math.round(Math.max(g.fuel - g.lo, g.hi - g.fuel))}</small>` : "");
export function numbersTable(evs, shape = evs, k = "") {
  const c = (v, unit = "") => (v === null || v === undefined ? `<span class="dim">–</span>` : num(+v) + (unit && `<small>${unit}</small>`));
  const some = (is) => shape.some((e) => e.games.some(is)), att = some((g) => g.att !== null || g.attMin), dfd = some((g) => fin(g.defd_s)), pas = some((g) => fin(g.pass_own)), on = (id, cls = "n") => ` class="${cls}${id === k ? " on" : ""}"`;
  return `<div class="table-wrap tp-nums"><table class="data"><thead><tr><th>Match</th><th>Result</th><th${on("fuel")}>Fuel</th><th${on("auto")}>Auto</th>${att ? `<th${on("att")}>Attempts</th>` : ""}${pas ? `<th${on("pass_own")}>Passes</th>` : ""}<th${on("def_s")}>Defence</th>${dfd ? `<th${on("defd_s")}>Defended</th>` : ""}<th${on("dist_m")}>Distance</th><th${on("dead_s")}>Stopped</th></tr></thead><tbody>
    ${evs.filter((e) => e.games.length).map((e) => `${evs.length > 1 ? `<tr><th colspan="${7 + !!att + !!dfd + !!pas}">${esc(e.name)}</th></tr>` : ""}${e.games.map((g) => `<tr data-id="${esc(g.id)}"${g.playoff ? ` class="po"` : ""}><td><a class="mlink" href="/match/${encodeURIComponent(g.id)}">${esc(g.label)}</a></td><td>${g.res ? `${g.res} ${g.score}` : ""}</td><td${on("fuel")}${fin(g.lo) ? ` title="could be ${g.lo} to ${g.hi}"` : ""}>${c(g.fuel)}${offBy(g)}</td><td${on("auto")}>${c(g.auto)}</td>${att ? `<td${on("att")}>${g.attMin ? `<span title="at least; too little was seen">${Math.round(g.attMin)}+</span>` : c(g.att)}</td>` : ""}${pas ? `<td${on("pass_own")}>${c(g.pass_own)}</td>` : ""}<td${on("def_s")}>${c(g.def_s, " s")}</td>${dfd ? `<td${on("defd_s")}>${c(g.defd_s, " s")}</td>` : ""}<td${on("dist_m")}>${c(g.dist_m, " ft")}</td><td${on("dead_s")}>${c(g.dead_s, " s")}</td></tr>`).join("")}`).join("")}</tbody></table></div>`;
}

// ------------------------------------------------------------------ autos
// the event shown first: the newest with a fair number of matches, else the one with the most; an off-season one only if there is no other
export function firstEvent(all, enough = 6) { const evs = seasonOf(all).length ? seasonOf(all) : all; return ([...evs].reverse().find((e) => e.games.length >= enough) || [...evs].sort((a, b) => b.games.length - a.games.length)[0]).ek; }
// the event the address asks for (?event=<key>, or "all"): only one the team has tracked matches at, else null
export const askedEvent = (search, has) => { const ek = new URLSearchParams(search).get("event"); return has.some((e) => e.ek === ek) || (ek === "all" && seasonOf(has).length > 1) ? ek : null; };
const DEEP = 11; // metres of field shown from the own wall: autos seldom go further
// the autos of the shown matches by where the robot started, the most used first (left out where the start is not known, or the robot was first seen too late to tell)
export function byStart(autos) {
  const m = new Map();
  for (const a of autos) { if (!startCounts(a.r)) continue; const k = startLane(a.r, a.st); if (!m.has(k)) m.set(k, []); m.get(k).push(a); }
  return [...m].map(([lane, list]) => { const f = list.map((a) => a.fuel).filter((v) => v !== null); return { lane, name: LANES[lane], list, fuel: f.length ? mean(f) : null }; }).sort((a, b) => b.list.length - a.list.length);
}
// how the starts are known, in words: how many are estimates of the start rule (startrule.js), how many of those are in another place than the robot was first seen in, how many are left out because the robot was first seen too late, and how many are not known
export function startsSay(autos) {
  const known = autos.filter((a) => startCounts(a.r)), est = known.filter((a) => a.st), moved = est.filter((a) => a.st.lane !== ((a.r.start && a.r.start.lane) || "hub")).length;
  const late = autos.filter((a) => seenLate(a.r)).length, no = autos.length - known.length - late, n = (k) => `${k} ${k === 1 ? "auto" : "autos"}`;
  return [est.length ? `${est.length} of ${known.length} starts ${est.length === 1 ? "is an estimate" : "are estimates"} (open ring): the recorded path began a moment late, or the robot was hidden or stood a little off its line. It is then put at its starting line, where the rules have every robot start.${moved ? ` ${moved} of them ${moved === 1 ? "is" : "are"} counted at another place than where the robot was first seen.` : ""}` : "",
    late ? `${known.length ? `${n(late)} ${late === 1 ? "is" : "are"} left out of these counts` : `In ${n(late)} the start is not counted`}: the robot was first seen ${SEEN_BY_S} seconds or more after the start, too late to tell well enough where it began.` : "",
    no ? `In ${n(no)} the start is not known.` : ""].filter(Boolean).join(" ");
}
// the tracked autos of some matches, with the match's file of each
// the meta.json of a team's matches; null where it did not load, or is a newer export with another team in the slot
export const metasOf = (games, team) => Promise.all(games.map((g) => loadMeta(g.id).then((m) => (String(m.robots[g.slot].team) === String(team) ? m : null)).catch(() => null)));
// under the chart: the matches of each event with their numbers, one event open at a time (ek), in the order of the chart.
// As bars of the chosen measure, or as a table of all the numbers
export function eventFolds(evs, k, ek, table = false) {
  const has = evs.filter((e) => e.games.length), top = C.niceMax(Math.max(1, ...has.flatMap((e) => e.games.map((g) => g[k.id] || 0))));
  return has.map((e) => { const v = e.games.map((g) => g[k.id]).filter((x) => x !== null);
    return `<details class="tp-ev" data-ek="${esc(e.ek)}"${e.ek === ek ? " open" : ""}><summary><h3>${esc(e.name)}</h3><span>${e.games.length} ${e.games.length === 1 ? "match" : "matches"}${v.length ? `, average <b>${num(mean(v))}</b>${v.length < e.games.length ? ` from ${v.length}` : ""}` : ""}</span></summary>${table ? numbersTable([e], has, k.id) : barList(e, k, top)}</details>`; }).join("");
}
// on a phone the number stands on its bar, at the end: after a bar too short for it ("out"), dark where only the yellow of auto is under it ("au")
export function onBar(v, auto, top) {
  const all = Math.min(100, (v / top) * 100), room = all - (auto / top) * 100;
  return room >= 24 ? "" : all < 76 ? " out" : " au";
}
// one measure as a list: a bar, the number with its range, and the result
function barList(e, k, top) {
  const w = (v) => `${Math.min(100, (v / top) * 100).toFixed(1)}%`, fuel = k.id === "fuel";
  return `<div class="tp-list">${e.games.map((g) => { const v = g[k.id], said = v !== null ? num(v) : k.id === "att" && g.attMin ? `<span title="at least; too little was seen">${Math.round(g.attMin)}+</span>` : "–"; return `<a class="r${g.playoff ? " po" : ""}" data-id="${esc(g.id)}" href="/match/${encodeURIComponent(g.id)}"><span class="m">${esc(g.label)}</span><span class="tr">${v === null ? `<span class="ov out">${said}</span>` : `<i style="width:${w(v)}"></i>${fuel && fin(g.auto) ? `<em style="width:${w(Math.min(v, g.auto))}"></em>` : ""}${fuel && fin(g.lo) ? `<u style="left:${w(g.lo)};width:calc(${w(g.hi)} - ${w(g.lo)})"></u>` : ""}<span class="ov${onBar(v, fuel && fin(g.auto) ? Math.min(v, g.auto) : 0, top)}" style="left:${w(v)}">${num(v)}</span>`}</span><span class="v"><b>${said}</b>${fuel && fin(g.lo) ? `<small>${g.lo}–${g.hi}</small>` : ""}</span><span class="res">${g.res ? `<b class="${g.res}">${({ won: "W", lost: "L" })[g.res] || "T"}</b> ${g.score}` : ""}</span></a>`; }).join("")}</div>`;
}
// st: the start as the start rule fills it in, where it does (the rule loaded: startRuleSoon)
export const autosOf = (games, metas, field = null) => games.map((g, i) => { const A = metas[i] && metas[i].auto, r = A && A.robots[g.slot]; return r && r.has_track ? { ...g, A, r, st: (field && startsOfMeta(metas[i], field)[g.slot]) || null, fuel: r.fuel && fin(r.fuel.fuel_est) ? r.fuel.fuel_est : null } : null; }).filter(Boolean);
// { d, n }: matches in which it played defence, or was defended, of those it was counted in (also on the Compare page)
export function defenceCount(evs) { const g = evs.flatMap((e) => e.games).filter((x) => x.def_s !== null); return { d: g.filter(C.defended).length, n: g.length }; }
export function defendedCount(evs) { const g = evs.flatMap((e) => e.games).filter((x) => fin(x.defd_s)); return { d: g.filter(C.wasDefended).length, n: g.length }; }
const shownAt = (has, ek) => (ek === "all" ? seasonOf(has) : has.filter((e) => e.ek === ek));
// ------------------------------------------------------------------ off-season events: on their own, in no number of the season
const OFF_SAY = "Off-season events are not official, so they are not in the season's numbers, record or ratings.";
export function offHtml(season, team, offs) {
  if (!offs.length) return "";
  return `<section class="tp-off"><h2>${OFFSEASON}</h2><p class="note small">${OFF_SAY}</p>
    ${offs.map((e) => {
    const s = season?.teams[team]?.events[e.ek], ev = TBA.events[e.ek], rk = ev?.rankings?.teams?.[team], n = e.games.length;
    const facts = [`${int(n)} ${n === 1 ? "match" : "matches"} tracked`, s && fin(s.fuel) ? `<b>${num(s.fuel)}</b> fuel a match${fin(s.auto) ? `, <b>${num(s.auto)}</b> of it in auto` : ""}` : "",
      rk ? `Rank <b>${rk.rank}</b> of ${ev.rankings.count}, ${rk.wins}–${rk.losses}${rk.ties ? `–${rk.ties}` : ""} in qualifications` : "", playoffResult(e, team)].filter(Boolean);
    return `<h3><a href="/event/${encodeURIComponent(e.ek)}">${esc(e.name)}</a> ${offTagHtml}</h3><p class="t-facts">${facts.join(". ")}.</p>`; }).join("")}
    <details class="more"><summary><h3>Off-season numbers, match by match</h3></summary>${numbersTable(offs)}</details></section>`;
}
// ------------------------------------------------------------------ the page
export class TeamView {
  constructor(app) {
    this.app = app; this.metric = "fuel"; this.lines = {}; this.group = "all"; this.open = false; this.draw = null;
    let t = null;
    window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => { if (this.draw && this.app.view === "team") this.draw(); }, 150); });
  }

  async show(team, tab) {
    const el = $("view-team"), index = this.app.index;
    const season = await loadSeason(index).catch(() => null);
    // its own events are loaded (app.js route); its place among a district's teams needs the district's other events too
    if (tab === "scouting") {
      // Include events at which none of this team's matches were tracked.
      const officialEvents = Object.keys(TBA.events).filter((ek) => TBA.events[ek].teams?.[team]);
      const groups = season ? groupsOf(season, team) : [];
      await loadLists(index, [...officialEvents, ...groups.flatMap((g) => g.eks || [])]);
    }
    const figs = await loadFigures(index);
    if (this.app.view !== "team" || this.app.team !== team) return;
    const evs = teamEvents(this.app, team, figs);
    this.draw = null;
    const asked = askedEvent(location.search, evs.filter((e) => e.games.length));
    if (team !== this.team || (asked && asked !== this.ek)) this.open = false;
    this.team = team; this.ek = asked; this.segAt = 0;
    this.keepEvent();
    if (!evs.length) { el.innerHTML = `<p class="dim">No matches for team ${esc(team)} on this site. ${tbaTeamLink(team, null, { text: "The Blue Alliance" })}</p>`; return; }
    const arrived = this.app.arrived; this.app.arrived = false;
    if (tab === "matches") {
      this.matches(el, team, evs, season, figs);
      // from an event's page: at its matches. Not when only the tab was changed, which keeps the event in the address
      const from = new URLSearchParams(location.search).get("event"), to = arrived && evs.some((e) => e.ek === from) && $(`tpEv-${from}`);
      if (to) to.scrollIntoView({ block: "start" });
    }
    else if (tab === "auto") await this.autos(el, team, evs);
    else this.scouting(el, team, evs, season, matchNumbers(index, figs), () => teamMatchesCsv(index, figs, team, seasonOf(evs).map((e) => e.ek)));
  }

  // csv(): the text of the file with its matches
  scouting(el, team, evs, season, numbers, csv) {
    const every = evs, offs = offsOf(every).filter((e) => e.games.length);
    evs = seasonOf(every);
    const games = evs.flatMap((e) => e.games), st = season && season.teams[team];
    const history = fuelHistory(evs, team);
    if (!games.length || !st?.season) {
      const why = games.length ? "The season summary is unavailable." : offs.length ? "No numbers from official events for this team yet." : "No numbers from video for this team yet.";
      el.innerHTML = `<p class="dim">${why} See the results under <a href="/team/${encodeURIComponent(team)}/matches">Matches</a>.</p>${fuelRatingsHtml(history)}${offs.length ? `<section id="tpMaps"></section>${offHtml(season, team, offs)}` : ""}`;
      bindFuelChart(el, history); bindHelp(el);
      if (offs.length) this.maps($("tpMaps"), team, every);
      return;
    }
    const metrics = C.metricsOf(new Map([[team, games]])), counted = metrics.some((m) => m.id === "fuel"), groups = groupsOf(season, team).filter((g) => standing(season, team, g.eks, numbers).length), s = st.season, defence = defenceHtml(evs, season), defended = defendedHtml(evs, season);
    const left = [s.dnp ? `${int(s.dnp)} it did not play` : "", s.doubt ? `${int(s.doubt)} where it may not have played, was out of sight, or its fuel could not be counted or told from a partner's` : ""].filter(Boolean).join(" and ");
    el.innerHTML = `<p class="ec-src scout"><span>From our video tracking, ${int(games.length)} ${games.length === 1 ? "match" : "matches"}. ${ESTIMATES}</span></p>
      <div class="tp-sum"><p>${seasonWords(team, s, standing(season, team), this.defence(evs), typicalDefence(season), this.wasDefended(evs), typicalDefended(season), { n: games.length, missed: s.dnp || 0 })}</p><p id="tpSumEv"></p></div>
      <section id="tpMaps"></section>
      <div class="h-help"><h2 id="tpMatch">Match by match</h2>${helpHtml("match by match", `<span id="ecNote"></span> A bar is one match, a light bar a playoff match; the <span id="tpMean">line and number are</span> the event's average.<span id="tpRange"> The thin line on a bar shows how far off the estimate could be, as the ± does in the table. ${fuelLinesSay(history)}</span><span id="tpThrows"> ${throwsWords(games, this.app.matchById)}</span>${left ? ` Left out: ${left}.` : ""}<span id="tpPass">${games.some((g) => g.pass_own !== null) ? ` ${PASS_NOTE}` : ""}</span>`)}</div>
      <div class="ec-seg" id="ecMetric" role="group" aria-label="What to show">${metrics.map((m) => `<button type="button" data-m="${m.id}">${m.label}</button>`).join("")}</div>
      <div id="tpBars"></div>
      <div class="tp-as"><div class="ec-seg" id="tpAs" role="group" aria-label="Show the matches as"><button type="button" data-as="bars">Bars</button><button type="button" data-as="table">Table</button></div><button type="button" class="dt-get" id="tpCsv" aria-label="Download ${esc(team)}'s matches, CSV"><span>Download </span>CSV</button></div>
      <div id="tpFolds"></div>
      ${counted ? "" : fuelRatingsHtml(history)}
      <div class="ec-grid tp-two">
        ${groups.length ? `<section id="tpAgainst"><div class="h-help"><h2>Against other robots</h2>${helpHtml("against other robots", `<span id="tpStandNote"></span>`)}</div>${groups.length > 1 ? `<div class="ec-seg" id="tpGroup" role="group" aria-label="Compare with">${groups.map((g) => `<button type="button" data-g="${g.id}">${esc(g.name)}</button>`).join("")}</div>` : ""}<div id="tpStand"></div></section>` : ""}
        <section><h2 id="tpZones">Time in each zone</h2>${zonesHtml(season, team, evs)}${defence ? `<div class="h-help"><h2 id="tpDefence">How often it plays defence</h2>${helpHtml("how often it plays defence", `A square is one match, filled when it played defence; playoff matches have a white edge. ${C.DEF_NOTE}`)}</div>${defence}` : ""}${defended ? `<div class="h-help"><h2 id="tpDefended">How often it is defended</h2>${helpHtml("how often it is defended", `A square is one match, filled with at least ${C.DEF_MIN} seconds in its own zone with an opponent within 5 ft.`)}</div>${defended}` : ""}</section>
      </div>${offHtml(season, team, offs)}`;
    // looked up in this page: the event page, hidden before it in the document, has buttons of the same names
    const seg = el.querySelector("#ecMetric"), note = el.querySelector("#ecNote");
    const folds = el.querySelector("#tpFolds"), has = evs.filter((e) => e.games.length);
    let at = has.some((e) => e.ek === this.ek) ? this.ek : firstEvent(has), wait = null, sel = null; // the open event, the timer, the chosen match
    const openFold = (ek) => { at = ek; for (const d of folds.children) d.open = d.dataset.ek === ek; };
    const markRow = () => { for (const r of folds.querySelectorAll("tr[data-id], .tp-list [data-id]")) r.classList.toggle("on", r.dataset.id === sel); };
    // the event under the pointer opens; a mouse that only passes over one does not open it
    const picked = (g, ek, mouse) => {
      if (![...folds.children].some((d) => d.dataset.ek === ek)) { clearTimeout(wait); sel = null; markRow(); return; } // no match there has numbers
      const show = () => { if (ek !== at || !folds.querySelector(`details[open][data-ek="${ek}"]`)) openFold(ek); sel = g.id ?? null; markRow(); };
      clearTimeout(wait);
      if (mouse && ek !== at) wait = setTimeout(show, 160); else show();
    };
    const list = (k) => {
      const open = [...folds.children].filter((d) => d.open).map((d) => d.dataset.ek), drawn = folds.children.length;
      folds.innerHTML = eventFolds(evs, k, at, this.asTable);
      if (drawn) for (const d of folds.children) d.open = open.includes(d.dataset.ek); // as the visitor left them
      markRow();
    };
    const draw = (id) => {
      clearTimeout(wait);
      const k = metrics.find((m) => m.id === id) || metrics[0], fuel = k.id === "fuel", left = el.querySelector(".tp-plot")?.scrollLeft ?? null, B = fuel ? null : barsHtml(evs, k.id);
      this.metric = k.id;
      for (const b of seg.children) { b.classList.toggle("on", b.dataset.m === k.id); b.setAttribute("aria-pressed", String(b.dataset.m === k.id)); }
      $("tpBars").innerHTML = fuel ? fuelChartHtml(history, this.lines) : B.html; $("tpMean").textContent = fuel ? "number under an event is" : "line and number are"; note.textContent = k.note; $("tpRange").classList.toggle("hidden", k.id !== "fuel"); $("tpPass").classList.toggle("hidden", k.id === "pass_own"); $("tpThrows").classList.toggle("hidden", k.id !== "fuel" && k.id !== "auto");
      list(k);
      const onLeave = () => clearTimeout(wait);
      if (fuel) bindFuelChart($("tpBars"), history, { onPick: (p, mouse) => picked(p, p.ek, mouse), onLeave, sel, on: this.lines });
      else bindBars($("tpBars"), B, k, { onPick: picked, onLeave, sel, left });
    };
    seg.onclick = (e) => { const b = e.target.closest("[data-m]"); if (b) draw(b.dataset.m); };
    draw(this.metric);
    const as = () => { for (const b of $("tpAs").children) { const on = (b.dataset.as === "table") === !!this.asTable; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } };
    $("tpAs").onclick = (e) => { const b = e.target.closest("[data-as]"); if (b) { this.asTable = b.dataset.as === "table"; as(); list(metrics.find((m) => m.id === this.metric)); } };
    as();
    $("tpCsv").onclick = () => save(teamMatchesFile(team), csv());
    bindHelp(el);
    if (!counted) bindFuelChart(el, history);
    this.maps($("tpMaps"), team, every);
    // the summary's links: to the numbers behind the words, with the measure they are about
    el.querySelector(".tp-sum").onclick = (e) => {
      const b = e.target.closest("[data-jump]"), to = b && $(b.dataset.jump);
      if (!to) return;
      e.preventDefault(); e.stopPropagation(); // stays on the page, without a "#" in its address
      if (b.dataset.metric) draw(b.dataset.metric);
      if (b.dataset.jump === "tpAgainst" && $("tpGroup")) compare((this.group = "all"));
      to.scrollIntoView({ block: "start", behavior: C.glide() });
    };
    const compare = (id) => {
      const g = groups.find((x) => x.id === id) || groups[0], list = standing(season, team, g.eks, numbers), few = new Set(list.map((m) => m.of)).size > 1;
      if ($("tpGroup")) for (const b of $("tpGroup").children) { b.classList.toggle("on", b.dataset.g === g.id); b.setAttribute("aria-pressed", String(b.dataset.g === g.id)); }
      $("tpStand").innerHTML = standingHtml(list);
      $("tpStandNote").innerHTML = `Average per match ${esc(g.where)}, for robots with at least ${season.min_matches || 3} matches${g.eks ? " there" : ""}. Each line is a team, the yellow one is ${esc(team)}.${list.some((m) => m.k === "att") ? " Fuel attempted is all it sent at the hub, in or not." : ""}${list.some((m) => m.less) ? " For time stopped, less is better." : ""}${behindSay(list)}${few ? " Some numbers are not counted at every event yet, so they compare fewer teams." : ""}`;
    };
    if ($("tpStand")) $("tpStand").onclick = (e) => { const r = e.target.closest(".r"); for (const x of $("tpStand").querySelectorAll(".r")) x.classList.toggle("open", x === r && !x.classList.contains("open")); };
    if ($("tpGroup")) $("tpGroup").onclick = (e) => { const b = e.target.closest("[data-g]"); if (b) compare((this.group = b.dataset.g)); };
    if (groups.length) compare(this.group);
    cueRows(el);
  }

  wasDefended(evs) { return defendedCount(evs); }
  defence(evs) { return defenceCount(evs); }

  // the event the maps and the autos are of: one choice for both tabs
  eventSeg(has) {
    if (this.ek !== "all" && !has.some((e) => e.ek === this.ek)) this.ek = firstEvent(has);
    const b = (id, name) => `<button type="button" data-e="${esc(id)}"${id === this.ek ? ` class="on"` : ""} aria-pressed="${id === this.ek}">${esc(name)}</button>`;
    const own = seasonOf(has), offs = offsOf(has); // "All" is the season: the off-season events stand after it
    return has.length > 1 ? `<div class="ec-seg" id="tpEv" role="group" aria-label="Event">${own.map((e) => b(e.ek, e.name)).join("")}${own.length > 1 ? b("all", "All") : ""}${offs.length ? offTagHtml : ""}${offs.map((e) => b(e.ek, e.name)).join("")}</div>` : offs.length ? `<p class="tp-one">${esc(offs[0].name)} ${offTagHtml}</p>` : "";
  }
  bindEventSeg(change) {
    const s = $("tpEv");
    s.scrollLeft = this.segAt; // drawn again by a choice: where it was
    cueRows(s.parentElement);
    s.onclick = (e) => {
      const b = e.target.closest("[data-e]");
      if (!b || b.dataset.e === this.ek) return;
      this.ek = b.dataset.e; this.segAt = s.scrollLeft;
      setAddress(location.pathname + this.query()); this.keepEvent();
      change();
      $("tpEv").querySelector(".on").focus({ preventScroll: true });
    };
  }
  // the chosen event in the address, and in the links to the team's other tabs
  query() { return this.ek ? `?event=${encodeURIComponent(this.ek)}` : ""; }
  keepEvent() { for (const a of $("teamHead").querySelectorAll(".subtabs a")) a.href = a.pathname + this.query(); }

  // where it plays: teleop as a heat map, the autos as paths, added up over the chosen event's matches
  async maps(box, team, evs) {
    const has = evs.filter((e) => e.games.length), seg = this.eventSeg(has), ek = this.ek, field = this.app.field;
    box.innerHTML = `<div class="h-help"><h2>Where it plays</h2>${helpHtml("where it plays", `Its own wall is on the left and the outpost at the bottom, whichever alliance it was on. Time out of the camera's sight for more than ${GAP_S} seconds is left out of the teleop map.`)}</div>${seg}<div class="tp-maps">${[["teleop", "Teleop"], ["auto", "Auto"]].map(([id, name]) => `<figure><canvas data-map="${id}" role="img" aria-label="${name}: where the robot was, its own wall on the left"></canvas><figcaption><b>${name}</b><span id="tpCap-${id}">Loading.</span></figcaption></figure>`).join("")}</div>`;
    bindHelp(box);
    if ($("tpEv")) this.bindEventSeg(() => this.maps(box, team, evs));
    const games = shownAt(has, ek).flatMap((e) => e.games), [metas] = await Promise.all([metasOf(games, team), startRuleSoon(this.app.index)]);
    if (!box.isConnected || this.ek !== ek) return; // the visitor moved on while loading
    const heat = teleopHeat(field, games.map((g, i) => ({ meta: metas[i], slot: g.slot })).filter((x) => x.meta)), autos = autosOf(games, metas, field), of = (n) => `${n} ${n === 1 ? "match" : "matches"}`;
    $("tpCap-teleop").textContent = heat.matches ? `${of(heat.matches)}. Yellow is where it spent the most time.` : "Not tracked in these matches.";
    $("tpCap-auto").innerHTML = autos.length ? `${of(autos.length)}. Green is a start${autos.some((a) => a.st && !startUnknown(a.r)) ? " (a ring: estimated)" : ""}, yellow where it scored, grey where it passed. <a href="/team/${encodeURIComponent(team)}/auto${this.query()}">See every auto</a>` : "Not tracked in these matches.";
    if ($("tpSumEv")) $("tpSumEv").innerHTML = eventWords(team, ek === "all" ? "Over the season" : `At ${esc(has.find((e) => e.ek === ek).name)}${offseasonAt(ek) ? " (off-season)" : ""}`, field, { starts: byStart(autos), autos: autos.filter((a) => startCounts(a.r)).length, left: autos.filter((a) => !startCounts(a.r)).length, heat, query: this.query() });
    this.draw = () => { drawTeamHeat(box.querySelector("[data-map=teleop]"), field, heat); drawAutos(box.querySelector("[data-map=auto]"), field, autos, "own"); };
    this.draw();
  }

  async autos(el, team, evs) {
    const has = evs.filter((e) => e.games.length);
    if (!has.length) { el.innerHTML = `<p class="dim">No tracked autos for this team.</p>`; return; }
    const seg = this.eventSeg(has);
    el.innerHTML = `<p class="ec-src scout">From our video tracking. Fuel for one robot is an estimate.</p>${seg}<div id="tpAutos"><p class="dim">Loading the autos.</p></div>`;
    if ($("tpEv")) this.bindEventSeg(() => { this.open = false; this.autos(el, team, evs); });
    const ek = this.ek, shown = shownAt(has, ek);
    const games = shown.flatMap((e) => e.games.map((g) => ({ ...g, ev: e.name }))), [metas] = await Promise.all([metasOf(games, team), startRuleSoon(this.app.index)]);
    if (this.app.view !== "team" || this.app.team !== team || this.ek !== ek || !$("tpAutos")) return; // the visitor moved on while loading
    const autos = autosOf(games, metas, this.app.field);
    if (!autos.length) { $("tpAutos").innerHTML = `<p class="dim">No tracked autos here.</p>`; return; }
    const starts = byStart(autos), known = autos.filter((a) => startCounts(a.r)).length, first = window.matchMedia("(max-width: 700px)").matches ? 6 : 12, field = this.app.field;
    const paint = () => {
      const list = this.open ? autos : autos.slice(0, first);
      $("tpAutos").innerHTML = `${known ? "<h2>Where it starts</h2>" : ""}
        <div class="tp-starts">${starts.map((s, i) => `<figure><div class="fld"><canvas data-s="${i}" role="img" aria-label="${s.list.length} auto paths starting at: ${esc(s.name)}"></canvas></div><figcaption><b>${esc(s.name)}</b><span>${s.list.length} of ${known} autos${s.fuel === null ? "" : `, <b>${num(s.fuel)}</b> fuel on average`}</span></figcaption></figure>`).join("")}</div>
        <p class="tp-key"><span class="st">Start</span>${autos.some((a) => a.st) ? `<span class="se">Start, estimated</span>` : ""}<span class="sc">Scoring</span><span class="ps">Passing</span><span class="pa">Path</span><span class="hi">Path not seen, estimated</span></p>${startsSay(autos) ? `
        <p class="note small">${startsSay(autos)}</p>` : ""}
        <h2>Every auto</h2>
        <div class="tp-grid">${list.map((a, i) => `<a href="/match/${encodeURIComponent(a.id)}/auto?team=${encodeURIComponent(team)}"><div class="fld"><canvas data-a="${i}"></canvas></div><span class="cp"><b>${esc(a.label)}</b><span>${a.fuel === null ? "" : `${a.fuel} fuel`}</span></span>${ek === "all" ? `<small>${esc(a.ev)}</small>` : ""}${quality(a.r) === "uncertain" ? `<small>mostly hidden from the camera</small>` : ""}</a>`).join("")}</div>
        ${list.length < autos.length ? `<button type="button" class="ec-more" id="tpMore">Show all ${autos.length} autos</button>` : ""}
        <p class="note small">The robot's own wall is on the left and the outpost at the bottom, whichever alliance it was on. ${throwsWords(autos, this.app.matchById)}</p>`;
      if ($("tpMore")) $("tpMore").onclick = () => { this.open = true; paint(); };
      this.draw = () => { for (const c of $("tpAutos").querySelectorAll("canvas")) drawAutos(c, field, c.dataset.s ? starts[+c.dataset.s].list : [list[+c.dataset.a]]); };
      this.draw();
    };
    paint();
  }

  matches(el, team, evs, season, figs) {
    let W = 0, L = 0, T = 0;
    for (const e of seasonOf(evs)) for (const r of e.rows) if (r.o && played(r.o)) { const a = ["red", "blue"].find((x) => r.o[x].teams.includes(+team) || r.o[x].surrogates.includes(+team)); if (!a) continue; if (r.o.winner === a) W++; else if (r.o.winner) L++; else T++; }
    const newest = [...seasonOf(evs).reverse(), ...offsOf(evs).reverse()], rows = evs.flatMap((e) => e.rows), can = hasCounts(rows, figs), fuel = can && this.count === "fuel";
    const sb = season && season.teams[team] && season.teams[team].season?.sb, yr = Object.keys(TBA.events)[0] || null, sbLink = `<a class="tba" href="${SB_SITE}/team/${encodeURIComponent(team)}" target="_blank" rel="noopener">Statbotics</a>`;
    el.innerHTML = `<p class="ec-src rate">${fuel ? "Official results, with our own fuel count beside them." : "From official results, not from our video."}</p>
      <p class="ec-lead">${W + L + T ? `<b>${W}–${L}${T ? `–${T}` : ""}</b> over the season. ` : ""}${sb && fin(sb.epa) ? `Its <b>EPA</b> is <b>${fx(sb.epa)}</b>: ${ownEpa(season) ? `the points it adds to its alliance's score, worked out the way ${sbLink} does it.` : `the points ${sbLink} says it adds to its alliance's score.`}${fin(sb.rank_w) ? ` That is ${C.nth(sb.rank_w)} of ${int(sb.of_w)} in the world${fin(sb.rank_d) ? ` and ${C.nth(sb.rank_d)} of ${sb.of_d} in its district` : ""}.` : ""} ` : ""}See it on ${tbaTeamLink(team, yr, { text: "The Blue Alliance" })}.</p>
      ${can ? countSeg(fuel ? "fuel" : "score") : ""}${fuel ? countKey(rows, figs) : ""}
      ${newest.length > 1 ? `<div class="jumps tp-jumps" role="group" aria-label="Go to an event">${newest.map((e) => `<button type="button" class="ec-more" data-to="tpEv-${esc(e.ek)}">${esc(e.name)}</button>`).join("")}</div>` : ""}
      ${newest.map((e, i) => {
        const ev = TBA.events[e.ek], rk = ev && ev.rankings && ev.rankings.teams && ev.rankings.teams[team], est = season && season.teams[team] && season.teams[team].events[e.ek], opr = official(team, e.ek).opr, h = Math.ceil(e.rows.length / 2);
        const facts = [rk ? `Rank <b>${rk.rank}</b> of ${ev.rankings.count}, ${rk.wins}–${rk.losses}${rk.ties ? `–${rk.ties}` : ""} in qualifications` : "", playoffResult(e, team), est && est.sb && fin(est.sb.epa) ? `EPA <b>${fx(est.sb.epa)}</b>` : fin(opr) ? `OPR for fuel <b>${fx(opr)}</b>` : ""].filter(Boolean);
        return `${e.off && !newest[i - 1]?.off ? `<h2 class="tp-offh">${OFFSEASON}</h2><p class="note small">${OFF_SAY}</p>` : ""}<section class="t-event" id="tpEv-${esc(e.ek)}"><h2 tabindex="-1"><a href="/event/${encodeURIComponent(e.ek)}">${esc(e.name)}</a>${e.off ? ` ${offTagHtml}` : ""}</h2><p class="t-facts">${facts.join(". ")}${facts.length ? "." : ""}</p>
          ${e.rows.length ? `<div class="ec-two">${[e.rows.slice(0, h), e.rows.slice(h)].filter((l) => l.length).map((l) => matchTable(l, { ek: e.ek, figs, team, fuel })).join("")}</div>` : `<p class="dim">No matches listed.</p>`}</section>`; }).join("")}
      <p class="ec-dots tp-dots">${fuel ? "" : `<span class="rps"><i class="on"></i></span> A yellow dot is a bonus ranking point. `}Greyed matches have no replay here.</p>`;
    if (can) el.querySelector("[data-seg=count]").onclick = (x) => { const b = x.target.closest("[data-c]"); if (b) { this.count = b.dataset.c; this.matches(el, team, evs, season, figs); } };
    cueRows(el);
    const jumps = el.querySelector(".tp-jumps");
    if (!jumps) return;
    cueEdges(jumps);
    jumps.onclick = (x) => { const b = x.target.closest("[data-to]"), to = b && $(b.dataset.to); if (to) { to.scrollIntoView({ block: "start", behavior: C.glide() }); to.querySelector("h2").focus({ preventScroll: true }); } };
  }
}
