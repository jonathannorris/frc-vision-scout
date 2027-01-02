// Fuel per match on Scouting. The video belongs to a slot in our export, the rating to a team in an official match.
import { helpHtml } from "./help.js";
import { esc } from "./data.js";
import { fin, official } from "./home.js";
import { niceMax, num } from "./eventcharts.js";
import { played } from "./pages.js";

// Our line is the mean of the last matches with a count, not of the season so far: that would trail behind a robot that gets better, which EPA does not
export const LAST = 10;
const ROOM = 5;
export function fuelHistory(evs, team) {
  const points = [], events = [];
  const last = [];
  let outOfOrder = false;
  for (const ev of evs) {
    const games = new Map(ev.games.map((g) => [g.id, g]));
    const rows = ev.rows.filter(({ o, t }) => (played(o) && o.red.score >= 0 && o.blue.score >= 0) || games.has(t?.id));
    if (!rows.length) continue;
    // TBA has times of play, including matches played late. Without them keep the page's match order.
    if (rows.every((r) => fin(r.o?.time))) {
      if (ev.fuelEpa && rows.some((r, i) => i && r.o.time < rows[i - 1].o.time)) outOfOrder = true;
      rows.sort((a, b) => a.o.time - b.o.time);
    }
    const { name } = ev, opr = official(team, ev.ek).opr;
    events.push({ name, ek: ev.ek, start: points.length, n: rows.length, opr });
    for (const r of rows) {
      const g = games.get(r.t?.id), fuel = g?.fuel ?? null, epa = ev.fuelEpa?.[r.key]?.[team];
      if (fin(fuel)) { last.push(+fuel); if (last.length > LAST) last.shift(); }
      points.push({ name, ek: ev.ek, id: r.t?.id, auto: g?.auto, playoff: r.playoff, res: g?.res, score: g?.score, label: r.label, fuel, lo: g?.lo, hi: g?.hi, avg: last.length ? last.reduce((a, v) => a + v, 0) / last.length : null,
        epa: fin(epa) ? +epa : null, opr, tracked: !!r.t, replayed: g?.replayed });
    }
  }
  // Leave room for a short name even when the finals are an event of just two matches: a match is at least 12 px wide (.tf-in)
  const weight = (e) => Math.max(e.n, Math.min(ROOM, points.length * 0.16)), total = events.reduce((v, e) => v + weight(e), 0);
  let left = 0;
  for (const e of events) {
    e.left = left;
    e.width = 100 * weight(e) / total;
    for (let i = 0; i < e.n; i++) points[e.start + i].x = left + e.width * (i + 0.5) / e.n;
    left += e.width;
  }
  return { points, events, outOfOrder, total };
}

// Percent coordinates keep the plot and pointer targets together at any width.
const pct = (v) => +v.toFixed(3);
const shortName = (name) => name.replace(/^(.+ champs, |Provincials, |University of )/, "")
  .replace(/ University$| College$| @ .*/, "").replace(/^Technology$/, "Tech").replace(/^Ontario Provincial Championship$/, "Provincials");
// on: which lines show, {avg, epa, opr}: the buttons change it. Many matches scroll sideways on a phone; the scale stays
export function fuelChartHtml({ points, events, total }, on = {}) {
  const values = points.flatMap((p) => [p.fuel, p.lo, p.hi, p.epa, p.opr]).filter(fin);
  if (!values.length) return "";
  const min = Math.min(0, ...values), max = Math.max(0, ...values), counted = points.some((p) => fin(p.fuel));
  const step = niceMax((max - min) / 4);
  // a rating can be below 0: a whole step for it, or, when it is just below, only the room it needs
  const just = min / step > -0.3, low = just ? 0 : Math.floor(min / step), high = Math.ceil(max / step) || (min < 0 ? 0 : 1), foot = just ? 1.2 * min / step : low;
  const y = (v) => pct(100 * (high - v / step) / (high - foot));
  const ticks = Array.from({ length: high - low + 1 }, (_, i) => (low + i) * step);
  // A missing rating breaks the line. A single rating between gaps still gets a mark.
  const line = (k) => points.map((p, i) => {
    if (!fin(p[k])) return "";
    const start = !fin(points[i - 1]?.[k]), alone = start && !fin(points[i + 1]?.[k]);
    return `${start ? "M" : "L"}${pct(p.x)} ${y(p[k])}${alone ? "h0" : ""}`;
  }).join("");
  const opr = events.map((e, i) => !fin(e.opr) ? "" :
    `${fin(events[i - 1]?.opr) ? "V" : `M${pct(e.left)} `}${y(e.opr)}H${pct(e.left + e.width)}`).join("");
  // an event of two matches has room for a name, not two huge bars
  const thin = Math.min(...events.map((e) => e.width / e.n)), zero = y(0);
  const bars = events.map((e) => {
    const w = 0.82 * Math.min(e.width / e.n, thin * 2, 5);
    return points.slice(e.start, e.start + e.n).filter((p) => fin(p.fuel)).map((p) => {
      const bar = (c, v) => `<rect class="${c}" x="${pct(p.x - w / 2)}%" width="${pct(w)}%" y="${y(v)}%" height="${pct(zero - y(v))}%"/>`, x = pct(p.x);
      return bar(p.playoff ? "po" : "ba", p.fuel) + (fin(p.auto) ? bar("au", Math.min(p.auto, p.fuel)) : "") + (fin(p.lo) && fin(p.hi) ? `<line x1="${x}%" x2="${x}%" y1="${y(p.lo)}%" y2="${y(p.hi)}%"/>` : "");
    }).join("");
  }).join("");
  const mean = (e) => { const v = points.slice(e.start, e.start + e.n).map((p) => p.fuel).filter(fin); return v.length ? num(v.reduce((a, b) => a + b, 0) / v.length) : "–"; };
  const lines = [["avg", counted ? line("avg") : "", "Average of last " + LAST, `<span class="wide">Average of last ${LAST}</span><span class="slim">Last ${LAST} avg</span>`], ["epa", line("epa"), "Fuel EPA", "EPA"], ["opr", opr, "Fuel OPR", "OPR"]].filter((l) => l[1]);
  const shows = (k) => on[k] !== false;
  return `<div class="tf${lines.map(([k]) => (shows(k) ? "" : ` no-${k}`)).join("")}">
    ${counted ? `<p class="ec-bars tp-bkey"><span class="au">Auto</span><span>Rest of the match</span><span class="po">In the playoffs</span></p>` : ""}
    <div class="tf-chart"><div class="tf-axis" aria-hidden="true">${ticks.map((v) => `<span style="top:${y(v)}%">${pct(v)}</span>`).join("")}</div><div class="tf-scroll"><div class="tf-in" style="--n:${pct(total)}">
      <div class="tf-plot ec-plot" role="slider" tabindex="0" aria-label="Fuel scored by match" aria-valuemin="1" aria-valuemax="${points.length}">
        ${ticks.map((v) => `<span class="tf-tick${v === 0 ? " zero" : ""}" style="top:${y(v)}%"></span>`).join("")}${events.slice(1).map((e) => `<i style="left:${pct(e.left)}%"></i>`).join("")}
        <svg aria-hidden="true">${bars}<svg viewBox="0 0 100 100" preserveAspectRatio="none">${lines.map(([k, d]) => `<path class="${k} under" d="${d}"/>`).join("")}${lines.map(([k, d]) => `<path class="${k}" d="${d}"/>`).join("")}</svg></svg>
        <span class="ec-at"></span>
      </div>
      <div class="tf-events" aria-hidden="true">${events.map((e) => `<span style="width:${pct(e.width)}%">${esc(shortName(e.name))}${counted ? `<b>${mean(e)}</b>` : ""}</span>`).join("")}</div>
    </div></div></div>
    <p class="ec-read"></p>
    <div class="tf-key" role="group" aria-label="Lines in the chart">${lines.map(([k, , name, label]) => `<button type="button" class="${k}" data-line="${k}" aria-label="${name}" aria-pressed="${shows(k)}">${label}<b data-value="${k}"></b></button>`).join("")}</div>
  </div>`;
}

// what the lines are, for the "?" beside the title
export function fuelLinesSay({ points, events, outOfOrder }) {
  const has = (k) => points.some((p) => fin(p[k])), epa = has("epa"), opr = events.some((e) => fin(e.opr));
  return [has("fuel") && `The white line is the average of the last ${LAST} matches we could count.`,
    (epa || opr) && `${[epa && "EPA", opr && "OPR"].filter(Boolean).join(" and ")} here ${epa && opr ? "are ratings" : "is a rating"} for fuel alone, from official scores and not from our video.`,
    epa && "We calculate fuel EPA after each match using Statbotics’ method. It starts from earlier seasons and changes slowly, so early gaps can be large.",
    opr && "The Blue Alliance gives one fuel OPR per event.",
    epa && outOfOrder && "Some matches were played out of order. The chart follows play order. EPA follows the schedule."].filter(Boolean).join(" ");
}

// with a title of its own: for a team without a fuel count (its ratings are all there is) or without season numbers
export function fuelRatingsHtml(history) {
  const chart = fuelChartHtml(history), title = history.points.some((p) => fin(p.fuel)) ? "Fuel per match" : "Fuel ratings over the season";
  return chart && `<section aria-labelledby="tfTitle"><div class="h-help"><h2 id="tfTitle">${title}</h2>${helpHtml(title.toLowerCase(), fuelLinesSay(history))}</div>${chart}</section>`;
}

// onPick(match, by a mouse that only points): one was chosen; onLeave(): the mouse left the chart. sel: the match that was chosen before
// the chart was drawn again. on: as in fuelChartHtml, kept up to date here
export function bindFuelChart(root, { points, events }, { onPick = () => {}, onLeave = () => {}, sel = null, on = {} } = {}) {
  const chart = root.querySelector(".tf");
  if (!chart) return;
  const plot = chart.querySelector(".tf-plot"), box = chart.querySelector(".tf-scroll"), at = plot.querySelector(".ec-at"), read = chart.querySelector(".ec-read"), values = chart.querySelectorAll("[data-value]");
  let cur = -1, last = -1;
  const show = (i) => {
    const p = points[cur = i], name = `${p.name}, ${p.label}`, range = fin(p.lo) && fin(p.hi) ? `(${num(p.lo)} to ${num(p.hi)})` : "";
    const fuel = fin(p.fuel) ? `<b>${num(p.fuel)}</b> fuel${range ? ` <span class="dim">${range}</span>` : ""}${fin(p.auto) ? `, ${num(p.auto)} in auto` : ""}` : p.tracked ? "fuel not counted" : "not tracked";
    at.style.left = `${p.x}%`;
    read.innerHTML = `${p.id ? `<a href="/match/${encodeURIComponent(p.id)}">${esc(name)}</a>` : esc(name)}: ${fuel}${p.res ? `, ${p.res} ${p.score}` : ""}${p.replayed ? ". Video from the first play, ratings from the replay" : ""}`;
    for (const el of values) el.textContent = fin(p[el.dataset.value]) ? num(p[el.dataset.value]) : "–";
    plot.setAttribute("aria-valuenow", i + 1);
    plot.setAttribute("aria-valuetext", [read.textContent, ...[["avg", "Average of last " + LAST], ["epa", "Fuel EPA"], ["opr", "Fuel OPR"]].filter(([k]) => fin(p[k])).map(([k, l]) => `${l} ${num(p[k])}`)].join(". "));
  };
  const pick = (e) => {
    const b = plot.getBoundingClientRect(), x = Math.max(0, 100 * (e.clientX - b.left) / b.width);
    const ev = events.find((a) => x < a.left + a.width) || events.at(-1), i = ev.start + Math.min(ev.n - 1, Math.max(0, Math.floor((x - ev.left) / ev.width * ev.n)));
    if (i === last && e.type === "pointermove") return; // a press opens its event again, and so does coming back
    show(last = i);
    onPick(points[i], e.pointerType === "mouse" && e.type === "pointermove");
  };
  // A tap picks. A finger that slides reads the matches too, but not where the chart scrolls: there it scrolls
  const scrolls = () => box.scrollWidth > box.clientWidth + 1;
  let from = 0; // a finger that scrolls the page up or down has not moved sideways
  plot.addEventListener("pointerdown", (e) => { from = e.clientX; });
  plot.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" || (!scrolls() && Math.abs(e.clientX - from) > 8)) pick(e); });
  plot.addEventListener("click", pick);
  const touch = () => { plot.style.touchAction = scrolls() ? "pan-x pan-y" : "pan-y"; };
  touch();
  if (globalThis.ResizeObserver) new ResizeObserver(touch).observe(box);
  const center = () => { box.scrollLeft = points[cur].x / 100 * plot.offsetWidth - box.clientWidth / 2; };
  plot.addEventListener("pointerleave", () => { last = -1; onLeave(); });
  plot.addEventListener("keydown", (e) => {
    const to = { ArrowLeft: cur - 1, ArrowDown: cur - 1, ArrowRight: cur + 1, ArrowUp: cur + 1, Home: 0, End: points.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    if (points[to] && to !== cur) { show(to); center(); onPick(points[to], false); }
  });
  chart.querySelector(".tf-key").onclick = (e) => {
    const b = e.target.closest("[data-line]"), k = b?.dataset.line;
    if (!k) return;
    const now = b.getAttribute("aria-pressed") !== "true";
    on[k] = now; b.setAttribute("aria-pressed", String(now)); chart.classList.toggle(`no-${k}`, !now);
  };
  const was = sel ? points.findIndex((p) => p.id === sel) : -1, counted = points.findLastIndex((p) => fin(p.fuel));
  show(was >= 0 ? was : counted >= 0 ? counted : points.length - 1);
  center(); // the newest match is in view first
}
