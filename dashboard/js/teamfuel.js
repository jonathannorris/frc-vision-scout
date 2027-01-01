// Fuel per match on Scouting. The video belongs to a slot in our export, the rating to a team in an official match.
import { helpHtml } from "./help.js";
import { esc } from "./data.js";
import { fin, fx, official } from "./home.js";
import { niceMax } from "./eventcharts.js";
import { played } from "./pages.js";

// Our line is the mean of the last matches with a count, not of the season so far: that would trail behind a robot that gets better, which EPA does not
export const LAST = 10;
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
    events.push({ name, start: points.length, n: rows.length, opr });
    for (const r of rows) {
      const g = games.get(r.t?.id), fuel = g?.fuel ?? null, epa = ev.fuelEpa?.[r.key]?.[team];
      if (fin(fuel)) { last.push(+fuel); if (last.length > LAST) last.shift(); }
      points.push({ name, label: r.label, fuel, lo: g?.lo, hi: g?.hi, avg: last.length ? last.reduce((a, v) => a + v, 0) / last.length : null,
        epa: fin(epa) ? +epa : null, opr, tracked: !!r.t, replayed: g?.replayed });
    }
  }
  // Leave room for a short name even when the finals are an event of just two matches.
  const weight = (e) => Math.max(e.n, points.length * 0.16), total = events.reduce((v, e) => v + weight(e), 0);
  let left = 0;
  for (const e of events) {
    e.left = left;
    e.width = 100 * weight(e) / total;
    for (let i = 0; i < e.n; i++) points[e.start + i].x = left + e.width * (i + 0.5) / e.n;
    left += e.width;
  }
  return { points, events, outOfOrder };
}

// Percent coordinates keep the plot and pointer targets together at any width. The outer SVG keeps the dots round.
const pct = (v) => +v.toFixed(3);
const shortName = (name) => name.replace(/^(.+ champs, |Provincials, |University of )/, "")
  .replace(/ University$| College$| @ .*/, "").replace(/^Technology$/, "Tech");
export function fuelHistoryHtml({ points, events, outOfOrder }) {
  const values = points.flatMap((p) => [p.fuel, p.lo, p.hi, p.epa, p.opr]).filter(fin);
  if (!values.length) return "";
  const min = Math.min(0, ...values), max = Math.max(0, ...values);
  const step = niceMax((max - min) / 4);
  const low = Math.floor(min / step), high = Math.ceil(max / step) || (low ? 0 : 1);
  const y = (v) => pct(100 * (high - v / step) / (high - low));
  const grid = Array.from({ length: high - low + 1 }, (_, i) => {
    const v = (low + i) * step;
    return `<span class="tf-tick${v === 0 ? " zero" : ""}" style="top:${y(v)}%"><span>${pct(v)}</span></span>`;
  }).join("");
  // A missing rating breaks the line. A single rating between gaps still gets a mark.
  const line = (k) => points.map((p, i) => {
    if (!fin(p[k])) return "";
    const start = !fin(points[i - 1]?.[k]), alone = start && !fin(points[i + 1]?.[k]);
    return `${start ? "M" : "L"}${pct(p.x)} ${y(p[k])}${alone ? "h0" : ""}`;
  }).join("");
  const opr = events.map((e, i) => !fin(e.opr) ? "" :
    `${fin(events[i - 1]?.opr) ? "V" : `M${pct(e.left)} `}${y(e.opr)}H${pct(e.left + e.width)}`).join("");
  const dots = points.filter((p) => fin(p.fuel)).map((p) => {
    const x = pct(p.x);
    return `${fin(p.lo) && fin(p.hi) ? `<line x1="${x}%" x2="${x}%" y1="${y(p.lo)}%" y2="${y(p.hi)}%"/>` : ""}
      <circle cx="${x}%" cy="${y(p.fuel)}%" r="3"/>`;
  }).join("");
  const epa = line("epa"), avg = line("avg");
  const key = (k, label) => `<span class="${k}"><span>${label}</span><b data-value="${k}"></b></span>`;
  return `<section class="tf" aria-labelledby="tfTitle">
    <div class="h-help"><h2 id="tfTitle">Fuel per match over the season</h2>${helpHtml("fuel per match over the season", `${dots ? `Each dot shows our estimate of fuel scored, with a thin line for its range. The solid line is the average of the last ${LAST} matches we could count. ` : ""}${epa ? "We calculate fuel EPA after each match from official scores using Statbotics’ method. " : ""}${opr ? "The Blue Alliance gives one fuel OPR per event." : ""}${epa ? " EPA starts from earlier seasons and changes slowly, so early gaps can be large." : ""}${epa && outOfOrder ? " Some matches were played out of order. The chart follows play order. EPA follows the schedule." : ""}`)}</div>
    <div class="tf-chart">
      <div class="tf-plot ec-plot" role="slider" tabindex="0" aria-label="Fuel scored by match" aria-valuemin="1" aria-valuemax="${points.length}">
        ${grid}${events.slice(1).map((e) => `<i style="left:${pct(e.left)}%"></i>`).join("")}
        <svg aria-hidden="true">
          ${dots}
          <svg viewBox="0 0 100 100" preserveAspectRatio="none">
            ${avg ? `<path class="avg" d="${avg}"/>` : ""}
            ${epa ? `<path class="epa" d="${epa}"/>` : ""}
            ${opr ? `<path class="opr" d="${opr}"/>` : ""}
          </svg>
        </svg>
        <span class="ec-at"></span>
      </div>
      <div class="tf-events" aria-hidden="true">${events.map((e) => `<span style="width:${pct(e.width)}%">${esc(shortName(e.name))}</span>`).join("")}</div>
    </div>
    <div class="tf-read ec-read" aria-live="polite" aria-atomic="true">
      <div class="tf-match">
        <button type="button" class="ec-more" aria-label="Previous match">‹</button>
        <strong></strong>
        <button type="button" class="ec-more" aria-label="Next match">›</button>
      </div>
      <div class="tf-key">${dots ? key("fuel", "Video estimate") + key("avg", `Average of last ${LAST}`) : ""}${epa ? key("epa", "Fuel EPA") : ""}${opr ? key("opr", "Fuel OPR") : ""}</div>
    </div>
  </section>`;
}

export function bindFuelHistory(root, { points, events }) {
  const chart = root.querySelector(".tf");
  if (!chart) return;
  const plot = chart.querySelector(".tf-plot"), at = plot.querySelector(".ec-at"), match = chart.querySelector("strong");
  const [prev, next] = chart.querySelectorAll("button"), values = chart.querySelectorAll("[data-value]");
  let cur = -1;
  function show(i) {
    if (i === cur || !points[i]) return;
    cur = i;
    const p = points[i];
    at.style.left = `${p.x}%`;
    prev.disabled = i === 0;
    next.disabled = i === points.length - 1;
    match.textContent = `${p.name}, ${p.label}${p.replayed ? ". Video from the first play, ratings from the replay." : ""}`;
    const text = [match.textContent];
    for (const el of values) {
      const k = el.dataset.value;
      const range = k === "fuel" && fin(p.lo) && fin(p.hi) ? ` (${fx(p.lo)} to ${fx(p.hi)})` : "";
      el.textContent = fin(p[k]) ? fx(p[k], k === "fuel" ? 0 : 1) + range : k === "fuel" && !p.tracked ? "Not tracked" : "–";
      text.push(`${el.previousElementSibling.textContent} ${el.textContent === "–" ? "unavailable" : el.textContent}`);
    }
    plot.setAttribute("aria-valuenow", i + 1);
    plot.setAttribute("aria-valuetext", text.join(". "));
  }
  const pick = (e) => {
    const box = plot.getBoundingClientRect(), x = Math.max(0, 100 * (e.clientX - box.left) / box.width);
    const ev = events.find((a) => x < a.left + a.width) || events.at(-1);
    show(ev.start + Math.min(ev.n - 1, Math.floor((x - ev.left) / ev.width * ev.n)));
  };
  plot.addEventListener("pointermove", pick);
  plot.addEventListener("pointerdown", pick);
  plot.addEventListener("keydown", (e) => {
    const keys = { ArrowLeft: cur - 1, ArrowDown: cur - 1, ArrowRight: cur + 1, ArrowUp: cur + 1, Home: 0, End: points.length - 1 };
    if (Object.hasOwn(keys, e.key)) { e.preventDefault(); show(keys[e.key]); }
  });
  prev.onclick = () => show(cur - 1);
  next.onclick = () => show(cur + 1);
  show(points.length - 1);
}
