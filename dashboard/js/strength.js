// How strong the robots of an event were: fuel per match of its best, 8th best, 24th best and average robot, by our count, by the
// rating EPA and by OPR. The Events page ranks the events by it (js/events.js), an event's Rankings tab draws its robots (js/pages.js).
// Our count and EPA are in season.json. OPR is in each event's official file, too many to load for a list: lists/scores.json has
// the four numbers of every event (dashboard/site_lists.py, field_strength, which must work them out as strengthOf does).
import { esc } from "./data.js";
import { fin, plural } from "./home.js";
import { eventLine, isOff, whenOf } from "./eventnames.js";
import { helpHtml } from "./help.js";
import { offseasonAt, unofficialAt } from "./tba.js";

export const FEWEST = 24; // robots with a number: a last final of six, or an event with few counted robots, is not comparable
export const MEASURES = [{ id: "fuel", label: "Our count", head: "Fuel" }, { id: "epa", label: "EPA", head: "EPA" }, { id: "opr", label: "OPR", head: "OPR" }];
export const RANKS = [{ id: "best", label: "Best", head: "Best", say: "the best robot" }, { id: "8th", label: "8th best", head: "8th", say: "the 8th best robot" },
  { id: "24th", label: "24th", head: "24th", say: "the 24th best robot" }, { id: "avg", label: "Average", head: "Average", say: "the average robot" }];
const PART = 0.6; // below this share of its matches tracked an event says so beside our count
const SHOWN = 25;

// [best, 8th, 24th, average], or null with too few robots
export function strengthOf(values) {
  const l = values.filter(fin).map((v) => Math.max(0, +v)).sort((a, b) => b - a);
  return l.length < FEWEST ? null : [l[0], l[7], l[23], l.reduce((a, v) => a + v, 0) / l.length];
}
const oprOf = (ev) => ev?.opr ?? (ev?.coprs ? strengthOf(Object.values(ev.coprs).map((c) => c.fuel_total)) : null);

// Map(event key -> {fuel, epa, opr}) of the official events. official: TBA.events or loadScores().events
export function strengths(season, official = {}) {
  const by = new Map(Object.keys(season.events).filter((ek) => !offseasonAt(ek)).map((ek) => [ek, { fuel: [], epa: [] }]));
  for (const t of Object.values(season.teams)) for (const [ek, e] of Object.entries(t.events || {})) {
    const at = by.get(ek);
    if (at) { at.fuel.push(e.fuel); at.epa.push(e.sb?.fuel); }
  }
  for (const [ek, v] of by) by.set(ek, { fuel: strengthOf(v.fuel), epa: strengthOf(v.epa), opr: oprOf(official[ek]) });
  return by;
}
// what any event has: OPR is missing until the lists are made again
export const measuresOf = (S) => MEASURES.filter((m) => [...S.values()].some((s) => s[m.id]));

// [{ek, pos}] the strongest first; pos is null and the event last when it has no such number. Equal (rounded) numbers share a place
export function rankEvents(S, measure, rank) {
  const r = RANKS.findIndex((x) => x.id === rank), v = (ek) => Math.round(S.get(ek)[measure][r]);
  const all = [...S.keys()].filter((ek) => MEASURES.some((m) => S.get(ek)[m.id])), has = all.filter((ek) => S.get(ek)[measure]);
  has.sort((a, b) => S.get(b)[measure][r] - S.get(a)[measure][r] || a.localeCompare(b));
  let pos = 0;
  return [...has.map((ek, i) => ({ ek, pos: (pos = i && v(ek) === v(has[i - 1]) ? pos : i + 1) })), ...all.filter((ek) => !S.get(ek)[measure]).map((ek) => ({ ek, pos: null }))];
}
export const nth = (n) => n + (n % 100 > 10 && n % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th");

const seg = (attr, list, on, label) => `<div class="ec-seg" role="group" aria-label="${label}">${list.map((x) => `<button type="button" data-${attr}="${x.id}" class="${x.id === on ? "on" : ""}" aria-pressed="${x.id === on}"${x.off ? " disabled" : ""}>${x.label}</button>`).join("")}</div>`;
const shown = (v) => (fin(v) ? String(Math.round(v)) : "–");

// ------------------------------------------------------------------ the Events page
// lines: the page's events by key (eventLine with n and official); o: {measure, rank, district, all}
export function strengthList(S, lines, o) {
  const ms = measuresOf(S), m = ms.find((x) => x.id === o.measure) || ms[0], r = RANKS.findIndex((x) => x.id === o.rank), rank = RANKS[r];
  const order = rankEvents(S, m.id, rank.id).filter((e) => lines.has(e.ek)), districts = [...new Set(order.map((e) => lines.get(e.ek).district))].sort((a, b) => a.localeCompare(b));
  const district = districts.includes(o.district) ? o.district : "", rows = order.filter((e) => !district || lines.get(e.ek).district === district);
  const top = Math.max(1, ...[...S.values()].map((s) => s[m.id]?.[0] || 0)), at = (v) => `${(100 * v / top).toFixed(1)}%`;
  const row = ({ ek, pos }) => {
    const l = lines.get(ek), s = S.get(ek), v = s[m.id], sub = [...new Set([l.district, whenOf(l)])].filter((x) => x && x !== l.name);
    if (m.id === "fuel" && v && l.official && l.n < PART * l.official) sub.push(`${l.n} of ${l.official} matches`);
    return `<li><a class="sr-row" href="/event/${encodeURIComponent(ek)}/rankings"><span class="p">${pos ?? ""}</span><span class="nm"><b>${esc(l.name)}</b> <small>${esc(sub.join(", "))}</small></span><span class="tr" aria-hidden="true">${v ? `<i class="w" style="left:${at(v[2])};width:${at(v[0] - v[2])}"></i><i class="m" style="left:${at(v[r])}"></i>` : ""}</span>${ms.map((x) => `<span class="v ${x.id}${x === m ? " on" : ""}"><span class="sr">${x.label} </span>${shown(s[x.id]?.[r])}</span>`).join("")}</a></li>`;
  };
  const cut = o.all ? rows : rows.slice(0, SHOWN), none = rows.filter((e) => e.pos === null).length, left = [...lines.values()].filter((l) => !district || l.district === district).length - rows.length, rated = ms.filter((x) => x.id !== "fuel").map((x) => x.label), names = ms.map((x) => (x.id === "fuel" ? "our count from the video" : x.label));
  const note = `The grey bar runs from the 24th best robot to the best, the yellow mark is ${rank.say}.${none ? ` ${plural(none, "event")} without enough robots ${m.id === "fuel" ? "in our count" : `with ${m.label}`} ${none === 1 ? "is" : "are"} at the end.` : ""}${left > 0 ? ` ${plural(left, "event")} with numbers for fewer than ${FEWEST} robots ${left === 1 ? "is" : "are"} not listed.` : ""}${o.offs ? " Off-season events are left out." : ""}${rated.length ? ` ${rated.join(" and ")} here ${rated.length > 1 ? "are" : "is"} for fuel alone, from official scores.` : ""}`;
  return `<p class="ec-lead">Fuel per match of <b>${rank.say}</b> at each event, by ${names.length > 1 ? `${names.slice(0, -1).join(", ")} and ` : ""}<span class="sr-last">${names.at(-1)}.${helpHtml("this list", note)}</span></p>
    <div class="sr-by">${seg("rank", RANKS, rank.id, "Which robot")}<select id="srDistrict" aria-label="District"><option value="">All districts</option>${districts.map((d) => `<option${d === district ? " selected" : ""}>${esc(d)}</option>`).join("")}</select></div>
    <div class="sr-list" style="--ms:${ms.length}"><div class="sr-row head"><span></span><span>Event</span><span class="tr"></span>${ms.map((x) => `<button type="button" data-measure="${x.id}" class="${x.id}${x === m ? " on" : ""}" aria-pressed="${x === m}" aria-label="Sort by ${x.label}">${x.head}${x === m ? " ↓" : ""}</button>`).join("")}</div>
    <ul>${cut.map(row).join("")}</ul></div>
    ${rows.length > cut.length ? `<button type="button" class="ec-more" data-all>Show all ${rows.length} events</button>` : ""}`;
}

// ------------------------------------------------------------------ an event's Rankings tab
// the robots of one event: [{team, fuel, epa, opr}]
export function robotsAt(season, ek, ev) {
  const teams = new Map(), put = (team, k, v) => { if (fin(v)) teams.set(team, { team, ...teams.get(team), [k]: Math.max(0, +v) }); };
  for (const [team, t] of Object.entries(season.teams)) { const e = t.events?.[ek]; if (e) { put(team, "fuel", e.fuel); put(team, "epa", e.sb?.fuel); } }
  for (const [team, c] of Object.entries(ev?.coprs || {})) put(team, "opr", c.fuel_total);
  return [...teams.values()];
}
const MARKS = [0, 7, 23];

// S: strengths() of the season, for the event's place in it; null for an off-season event. o: {measure, team}
export function fieldHtml(robots, S, ek, o) {
  const have = MEASURES.filter((m) => strengthOf(robots.map((t) => t[m.id])));
  if (!have.length) return "";
  const m = have.find((x) => x.id === o.measure) || have[0], list = robots.filter((t) => fin(t[m.id])).sort((a, b) => b[m.id] - a[m.id] || a.team.localeCompare(b.team, "en", { numeric: true })), top = list[0][m.id] || 1;
  const ranked = S ? rankEvents(S, m.id, "8th").filter((e) => e.pos) : [], pos = ranked.find((e) => e.ek === ek)?.pos, cur = list.findIndex((t) => t.team === o.team), t = list[cur];
  const by = m.id === "fuel" ? "our fuel count" : `the fuel ${m.label}`;
  const name = (x) => (unofficialAt(x.team, ek) ? `<b>${esc(x.team)}</b>` : `<a href="/team/${encodeURIComponent(x.team)}/matches?event=${encodeURIComponent(ek)}"><b>Team ${esc(x.team)}</b></a>`);
  const read = t ? `${name(t)}, ${nth(cur + 1)} here: ${MEASURES.filter((x) => fin(t[x.id])).map((x) => `${x.label} <b>${shown(t[x.id])}</b>`).join(", ")} fuel a match.` : "A bar is one robot, the strongest first. Tap one to see its team.";
  const say = t ? `Team ${t.team}, ${shown(t[m.id])} fuel a match` : "No robot chosen";
  return `<h2 id="fsTitle">How strong the field was</h2>
    <p class="ec-lead">${pos ? `<b>${nth(pos)} strongest</b> of ${plural(ranked.length, "event")}, by ${by} of its 8th best robot.` : `Fuel per match of each robot, by ${by}.`}</p>
    ${seg("measure", MEASURES.map((x) => ({ ...x, off: !have.includes(x) })), m.id, "Measure")}
    <div class="fs-plot" tabindex="0" role="slider" aria-label="Robots, the strongest first" aria-valuemin="1" aria-valuemax="${list.length}" aria-valuenow="${cur + 1 || 1}" aria-valuetext="${esc(say)}">${list.map((x, i) => `<i class="${i === cur ? "cur" : MARKS.includes(i) ? "k" : ""}" style="height:${(100 * x[m.id] / top).toFixed(1)}%"></i>`).join("")}${MARKS.map((i, n) => `<span style="${i / list.length > 0.85 ? "right:0" : `left:${(100 * i / list.length).toFixed(1)}%`};bottom:${(100 * list[i][m.id] / top).toFixed(1)}%"><b>${shown(list[i][m.id])}</b> ${["best", "8th", "24th"][n]}</span>`).join("")}</div>
    <p class="fs-read" aria-live="polite">${read}</p>
    <table class="fs-table"><thead><tr><th scope="col">Fuel a match</th>${RANKS.map((x) => `<th scope="col">${x.head}</th>`).join("")}</tr></thead><tbody>${have.map((x) => `<tr><th scope="row" class="${x.id}">${x.label}</th>${strengthOf(robots.map((y) => y[x.id])).map((v) => `<td>${shown(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

// draws into box and draws again on a choice; o keeps {measure, team} between visits
export function bindField(box, robots, S, ek, o) {
  const draw = (focus) => {
    box.innerHTML = fieldHtml(robots, S, ek, o);
    const plot = box.querySelector(".fs-plot");
    if (!plot) return;
    const m = box.querySelector("[data-measure].on").dataset.measure, list = robots.filter((t) => fin(t[m])).sort((a, b) => b[m] - a[m] || a.team.localeCompare(b.team, "en", { numeric: true }));
    const go = (i) => { o.team = list[Math.max(0, Math.min(list.length - 1, i))].team; draw(".fs-plot"); };
    plot.onclick = (e) => { const b = plot.getBoundingClientRect(); go(Math.floor((e.clientX - b.left) / b.width * list.length)); };
    plot.onkeydown = (e) => {
      const cur = list.findIndex((t) => t.team === o.team), to = { ArrowLeft: cur - 1, ArrowDown: cur - 1, ArrowRight: cur + 1, ArrowUp: cur + 1, Home: 0, End: list.length - 1 }[e.key];
      if (to !== undefined) { e.preventDefault(); go(to); }
    };
    for (const b of box.querySelectorAll("[data-measure]")) b.onclick = () => { o.measure = b.dataset.measure; draw(`[data-measure="${b.dataset.measure}"]`); };
    if (focus) box.querySelector(focus)?.focus({ preventScroll: true });
  };
  draw();
}
