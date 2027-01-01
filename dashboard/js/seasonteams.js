// /teams/<year> for a season without tracking (lists/teams-<year>.json, made by dashboard/season_teams.py). One that was played: the Teams page's own
// form with EPA from official results (SeasonTeamsView over TeamListView). One to come: the teams registered so far. A team opens its page of
// that year on The Blue Alliance, as our team pages are of the tracked season.
import { esc } from "./data.js";
import { loadIcons, iconHtml } from "./teamicons.js";
import { int, plural } from "./home.js";
import { teamUrl } from "./tba.js";
import { districtName } from "./eventnames.js";
import { loadSeasonTeams, placed } from "./seasons.js";
import { TeamListView, meant, teamsHead } from "./teamlist.js";

const $ = (id) => document.getElementById(id);
const PAGE = 50;
export const record = (t) => `${t.wins}–${t.losses}–${t.ties}`;
const winShare = (t) => (t.wins + t.ties / 2) / (t.wins + t.losses + t.ties);

// where to look: every team, Ontario's, those that played in Houston, then the other districts and the teams without one
export function seasonPlaces(teams) {
  const rest = [...new Set(teams.map((t) => t.district).filter((d) => d && d !== "ont"))].map((d) => ({ id: d, name: districtName(d), has: (t) => t.district === d })).sort((a, b) => a.name.localeCompare(b.name));
  return [{ id: "all", name: "All events", has: () => true }, { id: "ont", name: districtName("ont"), has: (t) => t.district === "ont" }, { id: "houston", name: "Championship", has: (t) => t.houston },
    ...rest, { id: "regionals", name: "Regionals", has: (t) => !t.district }].filter((p) => teams.some(p.has));
}
// each team's place in the world and in its district
export function withPlaces(teams) {
  placed(teams, "world");
  for (const d of new Set(teams.map((t) => t.district).filter(Boolean))) placed(teams.filter((t) => t.district === d), "inDistrict");
  return teams;
}

// the full table's columns; get: the number to sort by (null: last), asc: the lowest first
const COLS = [
  { id: "world", label: "World", get: (t) => t.world, asc: true, html: (t) => int(t.world) },
  { id: "team", label: "Team", get: (t) => +t.team, asc: true },
  { id: "place", label: "Place", get: (t) => t.place, asc: true, html: (t) => esc(t.place) },
  { id: "epa", label: "EPA", get: (t) => t.epa, html: (t) => t.epa.toFixed(1).replace("-", "−") },
  { id: "inDistrict", label: "In its district", get: (t) => t.inDistrict ?? null, asc: true, html: (t) => (t.district ? `${t.inDistrict} <span class="dim">${esc(districtName(t.district))}</span>` : `<span class="dim">–</span>`) },
  { id: "record", label: "W–L–T", get: winShare, html: record },
  { id: "events", label: "Events", get: (t) => t.events, html: (t) => t.events },
];
export function sorted(teams, { id, asc }) {
  const { get } = COLS.find((c) => c.id === id), sign = asc ? 1 : -1;
  return [...teams].sort((a, b) => {
    const x = get(a), y = get(b);
    return (x === null) - (y === null) || (typeof x === "string" ? x.localeCompare(y) : x - y) * sign || a.team - b.team;
  });
}

export class SeasonTeamsView extends TeamListView {
  get measures() { return [{ id: "epa", label: "EPA", unit: "EPA", zero: true, dp: 1 }]; }
  nameOf(t) { return this.byTeam.get(t)?.name || ""; }
  link(t) { return `href="${teamUrl(t, this.year)}" target="_blank" rel="noopener"`; }
  open(t) { window.open(teamUrl(t, this.year), "_blank", "noopener"); }
  notHere() {}
  facts(t) { const x = this.byTeam.get(t); return `<span class="tl-facts">${esc(x.place)}${x.place ? " · " : ""}<span class="nb">${record(x)} at ${plural(x.events, "event")}</span></span>`; }

  async show(year, seasons) {
    const app = this.app, turn = app.turn;
    const [data, icons] = await Promise.all([loadSeasonTeams(year).catch((e) => { if (turn === app.turn) app.missingCalendar = true; throw e; }), loadIcons()]);
    if (turn !== app.turn) return;
    if (year !== this.year) { this.pick = null; this.wall = false; this.top = 10; this.fresh = false; }
    this.year = year; this.icons = icons; this.measure = "epa"; this.rows = this.rank = null; this.most = PAGE; this.sort = { id: "world", asc: true };
    this.list = data.teams; this.byTeam = new Map(data.teams.map((t) => [t.team, t])); this.teams = data.teams.map((t) => t.team);
    const meta = seasons.years[year], game = meta.game ? `${meta.game[0]}${meta.game.slice(1).toLowerCase()} · ` : "", head = teamsHead(year, seasons);
    if (!data.fields.includes("epa")) return this.registered(head);
    withPlaces(this.list);
    const spots = seasonPlaces(this.list);
    if (!spots.some((p) => p.id === this.place)) this.place = "all";
    this.layout($("view-teamlist"), spots, { measures: this.measures, top: `${head}
      <p class="ec-src rate"><span>${esc(game)}${plural(this.teams.length, "team")}, from official results. We haven’t tracked these matches.</span></p>
      <p class="note small">EPA is the points a team adds to its alliance’s score, at the end of the season, worked out by us the way <a class="tba" href="https://www.statbotics.io" target="_blank" rel="noopener">Statbotics</a> does it. Teams open on The Blue Alliance, in a new tab.</p>`,
    note: "A dot is one team; tap one to see who it is. A district shows its own teams, Championship those that played in Houston.", table: "" });
    await this.start(spots);
  }

  async compute(spots) {
    this.spot = spots.find((p) => p.id === this.place) || spots[0];
    this.rows = placed(this.list.filter(this.spot.has)).map((t) => ({ team: t.team, v: t.epa, pos: t.pos }));
    if ($("tlTable").open) this.table();
  }

  // search() of the page asks this for the rows that fit
  table() { this.rank = { renderTable: () => this.renderTable() }; this.renderTable(); }
  renderTable() {
    const all = sorted(this.list.filter((t) => this.spot.has(t) && (!this.q || this.found.has(t.team))), this.sort), rows = all.slice(0, this.most), left = all.length - rows.length;
    const head = COLS.map((c) => { const on = c.id === this.sort.id; return `<th${/team|place/.test(c.id) ? "" : ' class="n"'}${on ? ` aria-sort="${this.sort.asc ? "ascending" : "descending"}"` : ""}><button type="button" class="sort${on ? " on" : ""}" data-sort="${c.id}">${c.label}${on ? (this.sort.asc ? " ▴" : " ▾") : ""}</button></th>`; }).join("");
    const cell = (c, t) => (c.id === "team" ? `<td class="tm"><a class="tba" ${this.link(t.team)}><b>${t.team}</b></a> <span class="nick">${esc(t.name)}</span></td>` : `<td${c.id === "place" ? "" : ' class="n"'}>${c.html(t)}</td>`);
    $("teamsRank").innerHTML = !all.length ? `<p class="dim">No team here matches the search.</p>` : `<div class="table-wrap tall" tabindex="0" role="region" aria-label="All numbers, a table that scrolls"><table class="data rank"><thead><tr>${head}</tr></thead><tbody>${rows.map((t) => `<tr>${COLS.map((c) => cell(c, t)).join("")}</tr>`).join("")}</tbody></table></div>
      ${left ? `<button type="button" class="ec-more" data-more>Show ${int(Math.min(PAGE, left))} more</button> <span class="note small">${int(rows.length)} of ${int(all.length)} teams</span>` : ""}
      <p class="note small">Wins, losses and ties count every official match, playoffs too. Equal EPA shares a place.</p>`;
    $("teamsRank").onclick = (e) => {
      const b = e.target.closest("[data-sort]"), at = this.sort;
      if (b) { const c = COLS.find((x) => x.id === b.dataset.sort); this.sort = { id: c.id, asc: at.id === c.id ? !at.asc : !!c.asc }; }
      else if (e.target.closest("[data-more]")) this.most += PAGE;
      else return;
      this.renderTable();
      $("teamsRank").querySelector(b ? `[data-sort="${this.sort.id}"]` : "[data-more], .table-wrap").focus({ preventScroll: true });
    };
  }

  // ---------------------------------------------------------------- a season to come: who has registered so far
  registered(head) {
    const rookies = this.list.filter((t) => t.rookie === this.year).length;
    $("view-teamlist").innerHTML = `${head}
      <p class="ec-src rate"><span>${plural(this.teams.length, "team")} registered so far. The list will grow.</span></p>
      <p class="note small">Teams open on The Blue Alliance, in a new tab.</p>
      <label class="tl-q"><span class="sr">Find a team in this list</span><input type="search" id="teamFilter" placeholder="Find a team in this list" autocomplete="off" enterkeyhint="go" value="${esc(this.q)}"></label>
      <div class="tl-newhead"><div class="ec-seg" id="tlFresh" role="group" aria-label="Which teams"><button type="button" data-v="">All teams</button><button type="button" data-v="1">New in ${this.year} (${int(rookies)})</button></div><span>Rookie year</span></div>
      <ul class="tl-new" id="tlNew"></ul><div id="tlNewMore"></div>`;
    $("tlFresh").onclick = (e) => { const b = e.target.closest("[data-v]"); if (b) { this.fresh = !!b.dataset.v; this.most = PAGE; this.paintRegistered(); } };
    $("teamFilter").oninput = (e) => { this.q = e.target.value.trim(); this.most = PAGE; this.paintRegistered(); };
    $("teamFilter").onkeydown = (e) => { const t = e.key === "Enter" && meant(this.hits(), this.q, (x) => this.nameOf(x)); if (t) { e.preventDefault(); this.open(t); } };
    $("tlNewMore").onclick = (e) => { const b = e.target.closest("button"); if (b) { this.most = b.dataset.all ? Infinity : this.most + PAGE; this.paintRegistered(); } };
    this.paintRegistered();
  }
  paintRegistered() {
    for (const b of $("tlFresh").children) { const on = !!b.dataset.v === !!this.fresh; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }
    const hits = this.q ? new Set(this.hits()) : null, all = this.list.filter((t) => (!hits || hits.has(t.team)) && (!this.fresh || t.rookie === this.year)), rows = all.slice(0, this.most);
    $("tlNew").innerHTML = rows.map((t) => `<li><a ${this.link(t.team)}>${iconHtml(this.icons, t.team, true)}<span class="t"><b>${t.team}</b>${esc(t.name)}</span><span class="p">${esc(t.place)}</span><span class="r">${t.rookie ?? "–"}</span></a></li>`).join("") || `<li><p class="dim">No team here matches.</p></li>`;
    $("tlNewMore").innerHTML = all.length > rows.length ? `<button type="button" class="ec-more">Show ${int(Math.min(PAGE, all.length - rows.length))} more</button> <button type="button" class="ec-more" data-all="1">Show all ${int(all.length)}</button>` : "";
  }
}
