// The pictures on an event's page (pages.js EventView), in three groups that never share a chart, except the last one:
//   official results (The Blue Alliance): skyline, playoffRuns
//   scouting (this project's video tracking): strips, zones, trends
//   ratings (Statbotics' EPA, or The Blue Alliance's OPR when Statbotics has none): ratings
//   both, to check one against the other: agreement
// Each has a plain function that works the numbers out (tested in tests/dashboard/event_charts.test.mjs) and one that draws.
import { esc, toFt } from "./data.js";
import { TBA, nickname } from "./tba.js";
import { fin, fx } from "./home.js";

const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
const quantile = (sorted, q) => { const p = (sorted.length - 1) * q, i = Math.floor(p); return sorted[i] + (sorted[Math.min(i + 1, sorted.length - 1)] - sorted[i]) * (p - i); };
// the end of an axis: the first round number at or above v
export function niceMax(v) {
  if (!(v > 0)) return 1;
  const e = 10 ** Math.floor(Math.log10(v));
  return [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((k) => k * e).find((x) => x >= v * 0.999);
}
const teamHref = (t) => `/team/${encodeURIComponent(t)}`;
const matchHref = (r) => (r.t ? `/match/${encodeURIComponent(r.t.id)}` : null);
const isPlayed = (o) => !!o && fin(o.red.score) && fin(o.blue.score) && o.red.score >= 0 && o.blue.score >= 0;

// ------------------------------------------------------------------ official: every match, red up and blue down
export function skyline(rows) {
  return rows.filter((r) => isPlayed(r.o)).map((r) => ({ label: r.label, red: r.o.red.score, blue: r.o.blue.score, winner: r.o.winner || "", playoff: r.playoff, href: matchHref(r) }));
}
export const SKY_MIN = 6; // fewer matches than this make no picture
export function skylineHtml(list) {
  if (list.length < SKY_MIN) return "";
  const n = list.length, top = Math.max(1, ...list.flatMap((m) => [m.red, m.blue])), d = {};
  const add = (c, i, y0, y1) => { (d[c] = d[c] || []).push(`M${i} ${y0}V${y1.toFixed(1)}h.78V${y0}`); };
  list.forEach((m, i) => { add(`red${m.winner === "red" ? " w" : ""}`, i, 99, 99 - (m.red / top) * 99); add(`blue${m.winner === "blue" ? " w" : ""}`, i, 101, 101 + (m.blue / top) * 99); });
  const po = list.findIndex((m) => m.playoff), best = list.reduce((a, m, i) => (Math.max(m.red, m.blue) > Math.max(list[a].red, list[a].blue) ? i : a), 0);
  return `<section class="ec-sky" data-best="${best}">
    <div class="ec-plot"><svg viewBox="0 0 ${n} 200" preserveAspectRatio="none" aria-hidden="true">${Object.entries(d).map(([c, v]) => `<path class="${c}" d="${v.join("")}"/>`).join("")}</svg><span class="ec-at"></span></div>
    <div class="ec-ends" aria-hidden="true">${po > 0 ? `<span style="width:${((po / n) * 100).toFixed(2)}%">Qualifications</span><span>Playoffs</span>` : `<span>${po === 0 ? "Playoffs" : "Qualifications"}</span>`}</div>
    <p class="ec-read" aria-live="polite"></p></section>`;
}
export function bindSkyline(root, list) {
  const sec = root.querySelector(".ec-sky");
  if (!sec) return;
  const plot = sec.querySelector(".ec-plot"), at = sec.querySelector(".ec-at"), read = sec.querySelector(".ec-read"), best = +sec.dataset.best;
  let cur = -1;
  const show = (i, first = false) => {
    if (i === cur) return;
    cur = i;
    const m = list[i], s = (a) => `<span class="${a}${m.winner === a ? " w" : ""}">${m[a]}</span>`;
    at.style.left = `${((i + 0.39) / list.length) * 100}%`;
    read.innerHTML = `${first ? "Highest score: " : ""}${m.href ? `<a href="${m.href}">${esc(m.label)}</a>` : `<b>${esc(m.label)}</b>`} ${s("red")} ${s("blue")}${m.href ? "" : ` <span class="dim">not tracked</span>`}`;
  };
  const pick = (e) => { const b = plot.getBoundingClientRect(); show(Math.max(0, Math.min(list.length - 1, Math.floor(((e.clientX - b.left) / b.width) * list.length)))); };
  plot.addEventListener("pointermove", pick);
  plot.addEventListener("pointerdown", pick);
  show(best, true);
}

// ------------------------------------------------------------------ official: each playoff alliance's way through
// who meets whom in round 1 of the eight-alliance double elimination bracket: match -> [red alliance, blue alliance]
const ROUND1 = { 1: [1, 8], 2: [4, 5], 3: [2, 7], 4: [3, 6] };
const OUT = { 13: "Third", 12: "Fourth", 10: "Out in round 3", 9: "Out in round 3", 6: "Out in round 2", 5: "Out in round 2" };
export function playoffRuns(rows, { seeds = true } = {}) {
  const po = rows.filter((r) => r.playoff && isPlayed(r.o)), all = [];
  const find = (teams) => all.find((a) => teams.filter((t) => a.teams.includes(t)).length >= 2); // a backup robot may stand in for one
  const wins = new Map();
  po.forEach((r, i) => {
    for (const [side, c] of ["red", "blue"].entries()) {
      const o = r.o[c], first = r.o.comp_level === "sf" && ROUND1[r.o.set];
      let a = find(o.teams);
      if (!a) all.push(a = { teams: [...o.teams], seed: seeds && first ? first[side] : null, games: [], last: 0 });
      for (const t of o.teams) if (!a.teams.includes(t)) a.teams.push(t);
      const won = r.o.winner === c;
      a.games.push({ label: r.label, short: r.label.replace(/^Playoff /, "P").replace(/^Final /, "F"), own: o.score, opp: r.o[c === "red" ? "blue" : "red"].score, won, color: c, href: matchHref(r) });
      a.last = i;
      if (r.o.comp_level === "f") { a.final = true; if (won) wins.set(a, (wins.get(a) || 0) + 1); }
      else if (!won) a.outAt = r.o.set;
    }
  });
  const decided = [...wins.values()].some((n) => n >= 2);
  for (const a of all) a.place = a.final ? (decided ? (wins.get(a) >= 2 ? "Winner" : "Finalist") : "In the final") : OUT[a.outAt] || "";
  const rank = (a) => (a.place === "Winner" ? 1e6 : a.final ? 1e5 : 0) + a.last;
  return all.sort((a, b) => rank(b) - rank(a) || (a.seed || 9) - (b.seed || 9));
}
export function playoffHtml(runs) {
  if (runs.length < 2) return "";
  return `<ol class="ec-runs">${runs.map((a) => `<li class="${a.place === "Winner" ? "first" : ""}">
    <span class="who"><b>${esc(a.place)}</b>${a.seed ? `<span class="dim">Alliance ${a.seed}</span>` : ""}</span>
    <span class="tms">${a.teams.map((t) => `<a class="teamlink" href="${teamHref(t)}">${esc(t)}</a>`).join(" ")}</span>
    <span class="gms">${a.games.map((g) => { const tip = `${g.label}: ${g.won ? "won" : g.own === g.opp ? "tied" : "lost"} ${g.own}–${g.opp}`, inner = `<small>${esc(g.short)}</small>${g.own}`, cls = `g ${g.color}${g.won ? " w" : ""}`;
    return g.href ? `<a class="${cls}" href="${g.href}" title="${esc(tip)}" aria-label="${esc(tip)}">${inner}</a>` : `<span class="${cls} off" title="${esc(tip)}, not tracked">${inner}</span>`; }).join("")}</span></li>`).join("")}</ol>`;
}

// ------------------------------------------------------------------ scouting: each robot's matches
export const METRICS = [
  { id: "fuel", label: "Fuel", unit: "fuel", note: "Fuel scored in a match." },
  { id: "auto", label: "Auto fuel", unit: "fuel", note: "Fuel scored in auto." },
  { id: "pass_own", label: "Passes", unit: "passes", note: "Fuel sent towards its own zone. Some passes are not seen." },
  { id: "dist_m", label: "Distance", unit: "ft", conv: toFt, note: "Feet driven in a match." },
  { id: "dead_s", label: "Stopped", unit: "seconds", note: "Seconds standing still for no visible reason." },
];
// team -> its tracked matches in order: [{id, label, playoff, <metric>: value or null}]; no-shows and doubtful slots left out
export function teamGames(rows, figs) {
  const out = new Map();
  if (!figs || !figs.get) return out;
  for (const r of rows) {
    if (!r.t) continue;
    const m = (figs.matches || {})[r.t.id] || {}, skip = new Set([...(m.dnp || []), ...(m.doubt || [])]);
    for (const [slot, team] of Object.entries(r.t.teams || {})) {
      const f = team && !skip.has(slot) ? figs.get(r.t.id, slot) : null;
      if (!f) continue;
      const g = { id: r.t.id, label: r.label, playoff: r.playoff };
      for (const k of METRICS) g[k.id] = fin(f[k.id]) ? (k.conv ? k.conv(+f[k.id]) : +f[k.id]) : null;
      if (!out.has(String(team))) out.set(String(team), []);
      out.get(String(team)).push(g);
    }
  }
  return out;
}
export const metricsOf = (games) => METRICS.filter((k) => [...games.values()].some((l) => l.some((g) => g[k.id] !== null)));
export function strips(games, metric) {
  const list = [];
  for (const [team, all] of games) {
    const pts = all.filter((g) => g[metric] !== null).map((g) => ({ v: g[metric], label: g.label, playoff: g.playoff }));
    if (!pts.length) continue;
    const s = pts.map((p) => p.v).sort((a, b) => a - b);
    list.push({ team, pts, avg: mean(s), lo: quantile(s, 0.25), hi: quantile(s, 0.75) });
  }
  return { max: niceMax(Math.max(0, ...list.flatMap((t) => t.pts.map((p) => p.v)))), list: list.sort((a, b) => b.avg - a.avg || a.team - b.team) };
}
const who = (t) => { const n = nickname(t); return `<span class="t"><b>${esc(t)}</b><span class="nk">${esc(n)}</span></span>`; };
const more = (n, shown, key) => (n > shown ? `<button type="button" class="ec-more" data-more="${key}">Show all ${n} teams</button>` : "");
export function stripsHtml(S, metric, shown) {
  const k = METRICS.find((m) => m.id === metric), x = (v) => `${((v / S.max) * 100).toFixed(1)}%`;
  return `<div class="ec-rows ec-strips"><div class="r ax" aria-hidden="true"><span></span><span class="tr">${[0, S.max / 2, S.max].map((v) => `<i style="left:${x(v)}">${+v.toFixed(1)}</i>`).join("")}</span><span class="v">average</span></div>
    ${S.list.slice(0, shown).map((t) => `<a class="r" href="${teamHref(t.team)}">${who(t.team)}<span class="tr"><i class="bd" style="left:${x(t.lo)};right:${(100 - (t.hi / S.max) * 100).toFixed(1)}%"></i>${t.pts.map((p) => `<i class="d${p.playoff ? " po" : ""}" style="left:${x(p.v)}" title="${esc(p.label)}: ${Math.round(p.v)} ${k.unit}"></i>`).join("")}<i class="av" style="left:${x(t.avg)}"></i></span><span class="v">${t.avg < 10 ? t.avg.toFixed(1) : Math.round(t.avg)}</span></a>`).join("")}
    </div>${more(S.list.length, shown, "strips")}`;
}

// ------------------------------------------------------------------ scouting: where each robot spends the match
export const ZONES = [["own", "Own zone"], ["mid", "Middle"], ["opp", "Opponents' zone"]];
export function zones(season, ek, by) {
  const list = [];
  for (const [team, t] of Object.entries(season.teams)) {
    const s = t.events[ek];
    if (!s || !fin(s.z_own)) continue;
    list.push({ team, n: s.n, own: s.z_own, mid: (s.z_mid || 0) + (s.z_bump || 0), opp: s.z_opp || 0 }); // the bumps lie between the own zone and the middle
  }
  return list.sort((a, b) => b[by] - a[by] || a.team - b.team);
}
export function zonesHtml(list, by, shown) {
  return `<div class="ec-key" role="group" aria-label="Order the teams by">${ZONES.map(([id, name]) => `<button type="button" data-zone="${id}" class="z-${id}${id === by ? " on" : ""}" aria-pressed="${id === by}">${name}</button>`).join("")}</div>
    <div class="ec-rows ec-zones">${list.slice(0, shown).map((t) => `<a class="r" href="${teamHref(t.team)}" title="${esc(t.team)}: ${ZONES.map(([id, n]) => `${n.toLowerCase()} ${Math.round(t[id] * 100)}%`).join(", ")}">${who(t.team)}<span class="bar">${ZONES.map(([id]) => `<i class="z-${id}" style="flex-grow:${(t[id] * 1000).toFixed(0)}"></i>`).join("")}</span><span class="v">${Math.round(t[by] * 100)}%</span></a>`).join("")}</div>${more(list.length, shown, "zones")}`;
}

// ------------------------------------------------------------------ scouting: who scored more, or less, as the event went on
export const TREND_MIN = 6, TREND_DIFF = 10; // matches needed, and the change in fuel per match worth showing
// first half of a team's tracked qualification matches against the second half (the middle one of an odd number is in neither)
export function trends(games) {
  const list = [];
  for (const [team, all] of games) {
    const v = all.filter((g) => !g.playoff && g.fuel !== null).map((g) => g.fuel);
    if (v.length < TREND_MIN) continue;
    const h = Math.floor(v.length / 2), a = mean(v.slice(0, h)), b = mean(v.slice(-h));
    list.push({ team, v, a, b, diff: b - a });
  }
  list.sort((p, q) => q.diff - p.diff);
  return { up: list.filter((t) => t.diff >= TREND_DIFF).slice(0, 5), down: list.filter((t) => t.diff <= -TREND_DIFF).slice(-5).reverse() };
}
export function trendsHtml(T) {
  if (!T.up.length && !T.down.length) return "";
  const top = Math.max(1, ...[...T.up, ...T.down].flatMap((t) => t.v));
  const row = (t) => `<a class="r" href="${teamHref(t.team)}">${who(t.team)}<span class="sp" aria-hidden="true">${t.v.map((v) => `<i style="height:${Math.max(2, (v / top) * 100).toFixed(0)}%"></i>`).join("")}</span><span class="v">${Math.round(t.a)} to <b>${Math.round(t.b)}</b></span></a>`;
  return `<div class="ec-trends">${[["Scoring more", T.up], ["Scoring less", T.down]].filter(([, l]) => l.length).map(([h, l]) => `<div><h3>${h}</h3><div class="ec-rows">${l.map(row).join("")}</div></div>`).join("")}</div>`;
}

// ------------------------------------------------------------------ ratings: official rank beside the rating
// kind: "EPA" when Statbotics has the event, else "OPR" (The Blue Alliance); null when neither has it
export function ratings(season, ek) {
  const ev = TBA.events[ek] || {}, rk = (ev.rankings && ev.rankings.teams) || {}, co = ev.coprs || {};
  const teams = new Set([...Object.keys(rk), ...Object.keys(co), ...Object.keys(season.teams).filter((t) => season.teams[t].events[ek])]);
  const list = [...teams].map((team) => {
    const sb = ((season.teams[team] || { events: {} }).events[ek] || {}).sb || {}, c = co[team] || {}, r = rk[team];
    return { team, rank: r ? r.rank : null, rec: r ? `${r.wins}–${r.losses}${r.ties ? `–${r.ties}` : ""}` : "", rp: r && r.sort && fin(r.sort[0]) ? r.sort[0] : null, epa: fin(sb.epa) ? sb.epa : null, epaAuto: fin(sb.auto) ? sb.auto : null, opr: fin(c.points) ? c.points : null, oprAuto: fin(c.fuel_auto) ? c.fuel_auto : null };
  });
  const kind = list.some((t) => t.epa !== null) ? "EPA" : list.some((t) => t.opr !== null) ? "OPR" : null, k = kind === "EPA" ? "epa" : "opr";
  for (const t of list) { t.val = kind ? t[k] : null; t.auto = kind ? t[`${k}Auto`] : null; }
  list.filter((t) => t.val !== null).sort((a, b) => b.val - a.val).forEach((t, i) => { t.pos = i + 1; });
  return { kind, ranked: list.some((t) => t.rank !== null), list };
}
// places between the two ranks before a mark is shown: a sixth of the teams, at least five
export const farOf = (R) => Math.max(5, Math.round(R.list.length / 6));
export function ratingsHtml(R, by) {
  const none = 1e9, key = by === "rank" ? (t) => t.rank ?? none : (t) => t.pos ?? none, list = [...R.list].sort((a, b) => key(a) - key(b) || a.team - b.team);
  const far = farOf(R), top = Math.max(1, ...list.map((t) => t.val || 0)), w = (v) => `${((Math.max(0, v) / top) * 100).toFixed(1)}%`;
  return `<div class="ec-rows ec-rate"><div class="r ax"><span class="rk">Rank</span><span></span><span class="rec">Record</span><span class="rp">RP per match</span><span class="eb">${R.kind || ""}</span><span class="v"></span><span class="pos">${R.kind ? `By ${R.kind}` : ""}</span></div>
    ${list.map((t) => { const d = t.rank && t.pos ? t.rank - t.pos : 0, auto = Math.min(Math.max(0, t.auto || 0), Math.max(0, t.val || 0));
    return `<a class="r" href="${teamHref(t.team)}"><span class="rk">${t.rank ?? "–"}</span>${who(t.team)}<span class="rec">${t.rec}</span><span class="rp">${fx(t.rp, 2)}</span><span class="eb"><i class="au" style="width:${w(auto)}"></i><i style="width:${w((t.val || 0) - auto)}"></i></span><span class="v">${fx(t.val)}</span><span class="pos">${t.pos ?? "–"}${Math.abs(d) >= far ? `<em class="${d > 0 ? "up" : "dn"}" title="rated ${Math.abs(d)} places ${d > 0 ? "above" : "below"} its rank">${d > 0 ? "▲" : "▼"}</em>` : ""}</span></a>`; }).join("")}</div>`;
}

// ------------------------------------------------------------------ our fuel estimate against the rating's
export function agreement(season, ek, R) {
  const co = (TBA.events[ek] || {}).coprs || {}, min = season.min_matches || 3, pts = [];
  for (const [team, t] of Object.entries(season.teams)) {
    const s = t.events[ek];
    if (!s || s.n < min || !fin(s.fuel)) continue;
    const x = R.kind === "EPA" ? (s.sb || {}).fuel : (co[team] || {}).fuel_total;
    if (fin(x)) pts.push({ team, x: Math.max(0, +x), y: +s.fuel });
  }
  return pts.sort((a, b) => b.x + b.y - a.x - a.y);
}
export function agreementHtml(pts, kind) {
  if (pts.length < 5) return "";
  const W = 360, H = 300, L = 34, B = 34, top = niceMax(Math.max(...pts.flatMap((p) => [p.x, p.y]))), X = (v) => L + (v / top) * (W - L - 12), Y = (v) => H - B - (v / top) * (H - B - 10);
  // names: the highest first, then those furthest from the line; one that would cover another name or a dot is left out
  const boxes = pts.map((p) => [X(p.x) - 4, Y(p.y) - 4, X(p.x) + 4, Y(p.y) + 4]), off = [...pts].sort((a, b) => Math.abs(b.y - b.x) - Math.abs(a.y - a.x));
  let names = "";
  for (const p of new Set([...pts.slice(0, 8), ...off.slice(0, 8), ...pts])) {
    const w = String(p.team).length * 6.6, x = X(p.x), y = Y(p.y);
    const at = [[x + 6, y + 4], [x - 6 - w, y + 4], [x - w / 2, y - 7], [x - w / 2, y + 15]].find(([a, b]) => a > L && a + w < W && b < H - B && !boxes.some((q) => a < q[2] && a + w > q[0] && b - 9 < q[3] && b + 1 > q[1]));
    if (!at) continue;
    boxes.push([at[0], at[1] - 9, at[0] + w, at[1] + 1]);
    names += `<text x="${at[0].toFixed(1)}" y="${at[1].toFixed(1)}">${esc(p.team)}</text>`;
  }
  const ticks = [0, top / 2, top];
  return `<svg class="ec-agree" viewBox="0 0 ${W} ${H}" role="img" aria-label="Each team's fuel per match, our estimate from video against the ${kind} for fuel. Most teams lie near the line where the two are equal.">
    ${ticks.map((v) => `<path class="gr" d="M${X(v).toFixed(1)} ${Y(0)}V${Y(top)}M${X(0)} ${Y(v).toFixed(1)}H${X(top)}"/><text class="tk" x="${X(v).toFixed(1)}" y="${H - B + 14}" text-anchor="middle">${v}</text>${v ? `<text class="tk" x="${L - 5}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${v}</text>` : ""}`).join("")}
    <path class="eq" d="M${X(0)} ${Y(0)}L${X(top)} ${Y(top)}"/>
    <text class="tk rt" x="${X(top)}" y="${H - 4}" text-anchor="end">${kind} for fuel</text><text class="tk sc" x="${L + 5}" y="20">Our estimate</text>
    ${pts.map((p) => `<circle cx="${X(p.x).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="3.6"><title>${esc(p.team)}: ours ${Math.round(p.y)}, ${kind} ${Math.round(p.x)}</title></circle>`).join("")}${names}</svg>`;
}
