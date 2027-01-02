// Entry point: routing, robot selection, keyboard shortcuts and the selected-robot detail panel.
// Pages (laid out like The Blue Alliance: an event lists its matches, a match opens its replay, a team lists its
// matches across the season):
//   /events[/<year>]                every official event of one season (js/events.js EventsView)
//   /event/<event>[/<tab>]          event page: scouting (default), matches, rankings (js/pages.js EventView)
//   /match/<match>[/<tab>][/<frame>]  match page: play (default), robots, auto; a frame opens Playback or Auto there;
//                                   /match/<match>/auto?team=610 opens with that team's robot picked
//   /teams[/<year>]                 all teams and the season rankings (js/teamlist.js TeamListView; a season without tracking: js/seasonteams.js)
//   /team/<team>[/<tab>]            team page: scouting (default), auto, matches (js/teampage.js)
//   /compare[/<red>[/<blue>]]        up to three teams a side, split by commas (js/comparepage.js)
//   /queue[?q=177]                  what is processed next, and when an event's turn comes (js/queuepage.js)
//   anything else, and an event, team or match that is not here: js/missing.js
//   /training[/<event>]             "Training data: robot photos" (js/training.js; linked from the footer only)
// Old "#/..." links are turned into these by js/route.js.
import { countsHtml, isReplayed, REPLAYED, skippedNote } from "./fuelcount.js";
import { SLOTS, slotOrder, loadIndex, loadLists, teamEventKeys, unofficialEvents, loadField, loadMeta, loadMatch, trackAt, teamLabel, isAbsent, absentWhy, isDoubtful, doubtWhy, esc, notSeenAt } from "./data.js";
import { loadFailed, loadHelpHtml, mailTo } from "./datahome.js";
import { setStyle } from "./draw.js";
import { Playback, shapeSvg, liveRow, fuelSoFar } from "./playback.js";
import { AutoView, slotOfTeam } from "./autoview.js";
import { loadStartRule } from "./startrule.js";
import { bumpersHtml, mapsHtml, compareHtml, compareNote, cameraNote, robotDetail, drawRobotMap, topRobot, sureText, shortNote, teamOf, scoutingTable, allianceTable } from "./stats.js";
import { loadFigures, figuresFailed, seasonFailed } from "./home.js";
import { installTapTips } from "./touch.js";
import { bumperNotes } from "./offseason.js";
import { EventsView } from "./events.js";
import { go, startRouting, fromHash, partsOf, eventsYear } from "./route.js";
import { officialName } from "./eventnames.js";
import { GAMES, loadSeasons, loadCalendar, daysUntil } from "./seasons.js";
import { cueRows } from "./scrollcue.js";
import { EventView, matchHeader, matchHeaderBonus } from "./pages.js";
import { Search } from "./search.js";
import { showMissing } from "./missing.js";
import { TeamListView } from "./teamlist.js";
import { SeasonTeamsView } from "./seasonteams.js";
import { DataView } from "./datapage.js";
import { QueueView } from "./queuepage.js";
import { loadQueue, waiting } from "./queue.js";
import { showSoon, calendarEvent } from "./soonpage.js";
import { TeamView, teamHeader, tabOf } from "./teampage.js";
import { CompareView } from "./comparepage.js";
import { loadTba, loadTeams, loadTeamEvents, nickSpan, officialResult, teamInfo, periodComparison } from "./tba.js";
import { TrainingView } from "./training.js";
import { FieldView } from "./field3d.js";

const $ = (id) => document.getElementById(id);
// view -> the section that shows it; the header shown above it; the top-bar tab that is lit
// (training = "Training data: robot photos", /training[/<event>], linked only from the footer; no top-bar tab)
const SECTION = { events: "events", event: "event", teamlist: "teamlist", team: "team", play: "play", robots: "robots", auto: "auto", compare: "compare", training: "training", data: "data", queue: "queue", missing: "missing" };
const HEAD = { play: "matchHead", robots: "matchHead", auto: "matchHead", team: "teamHead" };
const NAV = { events: "events", event: "events", play: "events", robots: "events", auto: "events", queue: "events", teamlist: "teams", team: "teams", compare: "teams" };

const isTeam = (key) => /^team-/.test(key || "");
export class App {
  constructor() {
    this.view = null; this.matchId = null; this.team = null; this.selected = null;
    this.match = null; this.index = null; this.field = null; this.mapMode = "heat"; this.pageKey = null;
  }

  async init() {
    $("view-robots").addEventListener("click", (e) => {
      const m = e.target.closest("[data-mode]"), r = e.target.closest(".rb-cmp [data-slot], .rb-maps [data-slot]");
      if (m) { this.mapMode = m.dataset.mode; this.drawRobots(); }
      if (r) { this.selected = r.dataset.slot; this.drawRobots(); }
    });
    document.addEventListener("click", (e) => { const b = e.target.closest("[data-play]"); if (b) { this.selected = b.dataset.slot; this.go("play", b.dataset.play); } });
    this.pb = new Playback(this);
    this.field3d = new FieldView(this); // Playback's field: 3D replay (default) or the 2D map (js/field3d.js)
    this.av = new AutoView(this);
    this.eventsView = new EventsView(this);
    this.eventView = new EventView(this);
    this.teamView = new TeamView(this);
    this.teamList = new TeamListView(this);
    this.seasonTeams = new SeasonTeamsView(this);
    this.search = new Search(this);
    this.compare = new CompareView(this);
    this.training = new TrainingView(this);
    this.dataView = new DataView(this);
    this.queueView = new QueueView(this);
    installTapTips();
    document.addEventListener("keydown", (e) => this.onKey(e));
    startRouting(() => this.route());
    window.addEventListener("online", () => {
      // Only revisit a page missing data. Let fetchJson finish its own waits first.
      if (this.shownTurn !== this.turn) return;
      const season = seasonFailed() && ["events", "event", "team", "teamlist", "compare", "data"].includes(this.view);
      const figures = figuresFailed() && (["robots", "event", "team", "compare", "data"].includes(this.view) || (this.view === "teamlist" && this.teamsView === this.teamList && this.teamList.place !== "all"));
      if (this.missingCalendar || this.missingTba || season || figures) return this.route(true);
    });
    let rt = 0;
    window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { if (this.view === "robots") { this.drawRobotMaps(); this.drawRobotMap(); } }, 150); });
    await this.route();
  }

  // the data did not load; when the connection broke, also how to help us find out why
  failLoad(e) {
    this.fail(loadFailed(e));
    if (!e.offline || location.hostname !== "frcscout.app") return;
    const el = $("error"), mail = (trace) => { const a = el.querySelector("[data-mail]"); if (a) a.href = mailTo(trace, location.href); };
    el.insertAdjacentHTML("beforeend", loadHelpHtml());
    mail("");
    fetch("/cdn-cgi/trace").then((r) => (r.ok ? r.text() : "")).then(mail).catch(() => {});
  }
  fail(msg) {
    $("loading").classList.add("hidden");
    const el = $("error"), reload = document.createElement("button");
    reload.type = "button"; reload.textContent = "Reload"; reload.onclick = () => location.reload();
    el.textContent = msg; el.append("\n", reload); el.classList.remove("hidden");
  }

  // Calendars need neither the match export nor the field. Search can ask for the index independently.
  async ensureIndex() {
    if (!this.start) this.start = loadIndex().catch((e) => { this.start = null; throw e; });
    this.index = await this.start;
    this.matchById = this.index.byId;
    return this.index;
  }

  // used by the views: go("play" | "robots" | "auto", matchId), go("teams", team), go("home", event or "")
  go(view, arg) {
    const e = encodeURIComponent(arg ?? "");
    go(view === "play" ? `/match/${e}` : view === "robots" || view === "auto" ? `/match/${e}/${view}`
      : view === "teams" ? `/team/${e}` : view === "home" ? (arg ? `/event/${e}` : "/events") : `/${view}/${e}`);
  }

  // Every address change is a new turn: files that arrive for a page the visitor has already left must not bring it back.
  async route(refresh = false) {
    const turn = (this.turn = (this.turn || 0) + 1);
    this.missingCalendar = this.missingTba = false;
    const old = fromHash(location.hash);
    if (old !== null) { go(old, { replace: true }); return; }
    let [page, arg, tab, at] = partsOf(location.pathname);
    const chosen = !tab && Object.hasOwn(GAMES, arg ?? "") ? +arg : null; // /events/2025 and /teams/2025: the top bar keeps the year between the two
    for (const a of document.querySelectorAll(".tabs a[data-nav]")) a.href = `/${a.dataset.nav}${chosen && ["events", "teams"].includes(page) ? `/${chosen}` : ""}`;
    $("error").classList.add("hidden");
    try {
      if (page === "events") {
        const seasons = await loadSeasons(), year = eventsYear(arg, tab, seasons);
        if (turn !== this.turn) return;
        this.missingCalendar = !!seasons.missing;
        if (!year) this.showMissing("page", "");
        else await this.page("events", year, () => this.eventsView.show(year, seasons));
        return;
      }
      if (page === "teams") {
        // easily typed instead of /team/610. The four seasons are years, never teams: team 2027 is at /team/2027
        if (!chosen && /^\d{1,5}$/.test(arg || "")) { go(`/team/${arg}${tab ? `/${tab}` : ""}`, { replace: true }); return; }
        if (!chosen) this.ensureIndex().catch(() => {}); // the newest tracked season needs it: no wait for the list of seasons first
        const seasons = await loadSeasons(), year = chosen ?? eventsYear(undefined, null, seasons), meta = seasons.years[year];
        if (turn !== this.turn) return;
        this.missingCalendar = !!seasons.missing;
        if (!meta) { this.showMissing("page", ""); return; }
        if (meta.tracked) {
          const complete = await loadTeams(await this.ensureIndex());
          if (turn !== this.turn) return;
          this.missingTba = !complete;
          if (this.search?.all) this.search.all = null; // a retry may have filled in names
        }
        await this.page("teamlist", chosen ?? "", () => this.showTeamList(year, seasons));
        return;
      }
      if (page === "event" && arg) {
        await this.page(`event-${tab || ""}`, arg, () => this.showEvent(arg, tab));
        return;
      }
      await this.ensureIndex();
      if (turn !== this.turn) return;
      if (["match", "team", "compare"].includes(page)) {
        const field = await loadField(page === "match" ? arg?.slice(0, 4) : 2026);
        if (turn !== this.turn) return;
        this.field = field;
        if (field) setStyle(field);
      }
      // A match page needs one event’s TBA file.
      const mEv = page === "match" ? String(arg || "").split("_")[0] : null;
      // Compare asks for its selected teams once it has parsed both sides.
      const lists = page === "match" ? [mEv] : page === "team" ? teamEventKeys(this.index, arg) : [];
      const teams = ["team", "compare", "training"].includes(page);
      const official = teams ? loadTeams(this.index) : loadTba(this.index, mEv ? [mEv] : []);
      const [, complete] = await Promise.all([loadLists(this.index, lists), official]);
      if (turn !== this.turn) return;
      this.missingTba = !complete;
      if (page === "team" && arg && complete) {
        const details = await loadTeamEvents(this.index, [arg]);
        if (turn !== this.turn) return;
        this.missingTba = !details;
      }
      if (this.search?.all) this.search.all = null; // a retry may have filled in names
      if ((page === "event" || page === "match") && !arg) this.showMissing("page", "");
      else if (page === "team") {
        await this.page(`team-${tabOf(tab)}`, arg, () => this.showTeamPage(arg, tabOf(tab)));
      } else if (page === "match") {
        // /match/<id>, /match/<id>/<tab>, /match/<id>/<tab>/<frame>, /match/<id>/<frame> (= Playback at that frame)
        if (/^\d{1,6}$/.test(tab || "")) { at = tab; tab = "play"; }
        tab = ["play", "robots", "auto"].includes(tab) ? tab : "play";
        const frame = !refresh && /^\d{1,6}$/.test(at || "") ? +at : null;
        const team = new URLSearchParams(location.search).get("team"); // /match/<id>/auto?team=610
        await this.page(tab, arg, () => this.showMatchPage(arg, tab, frame, team));
      } else if (page === "compare") await this.page("compare", "", () => this.showCompare(arg, tab));
      else if (page === "training") await this.page("training", arg || "", () => this.showTraining(arg));
      else if (page === "queue") await this.page("queue", "", () => this.showQueue());
      else if (page === "data") await this.page("data", "", () => this.showData());
      else if (!page || page === "app" || page === "app.html") { go("/events", { replace: true }); return; } // app.html by its own name
      else this.showMissing("page", ""); // no page of ours: the host sends app.html for these too
    } catch (e) {
      if (turn !== this.turn) return;
      console.error(e);
      this.failLoad(e);
    } finally {
      if (turn === this.turn) { this.shownTurn = turn; $("loading").classList.add("hidden"); }
    }
  }

  // arrived: it was not just another tab of the same team's page
  // a new page (not just another frame of the same one) starts at the top, as following a link does
  async page(view, arg, show) {
    const key = `${view}/${arg}`;
    if (key !== this.pageKey) { this.arrived = !(isTeam(key) && isTeam(this.pageKey) && this.pageKey.endsWith(`/${arg}`)); this.pageKey = key; window.scrollTo(0, 0); }
    await show();
  }

  setView(v) {
    this.view = v;
    document.body.dataset.view = v;
    const section = SECTION[v];
    for (const s of new Set(Object.values(SECTION))) $(`view-${s}`).classList.toggle("hidden", s !== section);
    for (const h of ["matchHead", "teamHead"]) $(h).classList.toggle("hidden", HEAD[v] !== h);
    for (const a of document.querySelectorAll(".tabs a[data-nav]")) { const on = a.dataset.nav === NAV[v]; a.classList.toggle("on", on); if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); }
    if (v !== "data") this.dataView.stopFilm?.();
    if (v !== "play") { this.pb.pause(); this.field3d.leave(); }
    if (v !== "auto") { this.av.pause(); this.av.fv.leave(); } // the Auto page's 3D view too
  }

  // ---------------------------------------------------------------- list pages (light files only)
  async calendar(year) {
    const turn = this.turn;
    try { return await loadCalendar(year); }
    catch (e) { if (turn === this.turn) this.missingCalendar = true; throw e; }
  }

  async showEvent(ek, tab) {
    const turn = this.turn, year = ek.slice(0, 4);
    if (!/^\d{4}[a-z0-9]{2,12}$/.test(ek)) return this.showMissing("event", ek);
    const seasons = await loadSeasons(), meta = seasons.years[year];
    if (turn !== this.turn) return;
    this.missingCalendar = !!seasons.missing;
    const index = meta?.tracked ? await this.ensureIndex() : null;
    if (turn !== this.turn) return;
    const known = index && (index.events[ek]?.n || index.matches.some((m) => m.event_key === ek));
    if (!known) {
      const info = meta?.events && (await this.calendar(year))[ek];
      if (turn !== this.turn) return;
      const future = info && daysUntil(info.start_date) > 0;
      const soon = !future && (await this.waiting()).find((e) => e.key === ek);
      if (turn !== this.turn) return;
      if (!soon && !info) { this.showMissing("event", ek); return; }
      this.setView("event");
      document.title = `${officialName(ek, info || soon)} · ${year} · FRC Vision Scout`;
      if (soon) showSoon(this, $("view-event"), soon, info);
      else $("view-event").innerHTML = calendarEvent(ek, info);
      return;
    }
    const [, complete] = await Promise.all([loadLists(index, [ek]), loadTba(index, [ek])]);
    if (turn !== this.turn) return;
    this.missingTba = !complete;
    this.setView("event"); await this.eventView.show(ek, tab);
    if (turn === this.turn) document.title = `${$("view-event").querySelector("h1")?.textContent || ek} · FRC Vision Scout`;
  }
  // the events that are not on the site yet, with their places in line (js/queue.js); none when there is no queue.json
  async waiting() { return waiting(await loadQueue(), this.index || {}); }
  // an address with nothing behind it; kind: event, team, match or page
  showMissing(kind, id, soon = []) {
    if (this.pageKey !== location.pathname) { this.pageKey = location.pathname; window.scrollTo(0, 0); }
    this.setView("missing");
    document.title = `${showMissing(this, $("view-missing"), kind, id, soon)} · FRC Vision Scout`;
  }
  async showTeamList(year, seasons) {
    const tracked = seasons.years[year].tracked;
    this.teamsView = tracked ? this.teamList : this.seasonTeams;
    this.setView("teamlist"); document.title = `${tracked ? "Teams" : `${year} teams`} · FRC Vision Scout`;
    await this.teamsView.show(year, seasons);
  }
  async showData() { this.setView("data"); document.title = "Data · FRC Vision Scout"; await this.dataView.show(); }
  async showQueue() { this.setView("queue"); document.title = "Processing queue · FRC Vision Scout"; await this.queueView.show(); }
  async showCompare(red, blue) { this.setView("compare"); document.title = "Compare teams · FRC Vision Scout"; await this.compare.show(red, blue); }
  async showTraining(ek) { this.setView("training"); document.title = "Training data: robot photos · FRC Vision Scout"; await this.training.show(ek); }

  async showTeamPage(team, tab) {
    const has = !!(team && this.index.teams[team]);
    if (!team) { go("/teams", { replace: true }); return; }
    if (has && unofficialEvents(this.index, team).length) { this.showMissing("team", team); return; }
    if (!has && !teamInfo(team)) {
      const turn = this.turn, soon = (await this.waiting()).filter((e) => e.teams.includes(team));
      if (turn === this.turn) this.showMissing("team", team, soon);
      return;
    }
    this.team = team;
    document.title = `Team ${team} · FRC Vision Scout`;
    if (tab !== "matches" && !has) tab = "matches";
    this.setView("team");
    teamHeader(this, team, tab);
    await this.teamView.show(team, tab);
  }

  async showMatchPage(id, tab, frame, team = null) {
    if (!this.matchById.has(id)) {
      this.showMissing("match", id);
      return;
    }
    const m = this.matchById.get(id);
    document.title = `${m.tba_label || id} · FRC Vision Scout`;
    matchHeader(this, id, tab); // light (index + TBA file); shown by setView once the match's files have loaded
    if (tab === "robots") await this.showRobots(id);
    else if (tab === "auto") await this.showAuto(id, frame, team);
    else await this.showPlay(id, frame);
    if (this.matchById.has(id)) loadMeta(id).then((meta) => { if (this.matchId === id) matchHeaderBonus(meta); }).catch(() => {});
  }

  // ---------------------------------------------------------------- playback
  async showPlay(id, frame = null) {
    $("loading").classList.remove("hidden");
    const turn = this.turn;
    const m = await loadMatch(id);
    if (turn !== this.turn) return;
    this.setView("play");
    if (this.matchId !== id || this.pb.m !== m) {
      this.matchId = id; this.match = m;
      if (this.selected && !SLOTS.includes(this.selected)) this.selected = null;
      this.pb.setMatch(m, frame);
    } else {
      this.pb.layout();
      if (frame !== null) this.pb.seekFrame(frame);
    }
    $("playOfficial").innerHTML = `${officialResult(m.meta)}${bumpersHtml(m.meta)}${isReplayed(m.meta) ? `<p class="note small">${REPLAYED}</p>` : ""}${skippedNote(m.meta) ? `<p class="note small">${esc(skippedNote(m.meta))}</p>` : ""}<p class="play-data"><a href="/data?match=${encodeURIComponent(m.id)}">Download this match's data</a></p>`;
    this.renderDetail();
    loadStartRule(this.index).then((ok) => { if (ok && this.view === "play" && this.pb.m === m) this.pb.render(true); }); // the 2D map's starts (startrule.js)
    this.field3d.showMatch(m); // mounts the 3D view (or keeps it) unless the visitor chose 2D
  }

  select(s) {
    this.selected = s;
    if (this.pb.m) { this.pb.tlStatic = null; this.pb.render(true); this.pb.renderPickState(); }
    if (this.view === "auto") this.av.render(true);
    this.renderDetail();
    this.field3d.onPageSelect(s); // the 3D field view shows the same robot (no-op when it is not mounted)
    this.av.fv.onPageSelect(s);   // and the Auto page's
  }

  renderDetail() {
    const el = $("robotDetail"), m = this.match;
    if (!m || this.view !== "play") return;
    const s = this.selected;
    if (!s) {
      el.innerHTML = "";
      el.classList.add("hidden");   // nothing selected: no box at all
      el.dataset.slot = "";
      return;
    }
    el.classList.remove("hidden");
    if (isAbsent(m.meta, s)) {   // no-show: a short note, no live values
      if (el.dataset.slot !== s || el.dataset.match !== m.id) {
        el.dataset.slot = s; el.dataset.match = m.id;
        el.innerHTML = `<div class="d-head"><svg width="20" height="20">${shapeSvg(s, 10, 10, 8)}</svg><h2>${teamOf(m.meta, s)}</h2><span class="dim">${m.meta.robots[s].alliance}</span></div>
          <p class="dnp-note" title="${esc(absentWhy(m.meta, s).detail)}">Did not play this match. ${esc(shortNote(absentWhy(m.meta, s).note))}</p>`;
      }
      return;
    }
    if (isDoubtful(m.meta, s)) {   // possible no-show: the track is drawn (dashed), but no live numbers
      if (el.dataset.slot !== s || el.dataset.match !== m.id) {
        el.dataset.slot = s; el.dataset.match = m.id;
        el.innerHTML = `<div class="d-head"><svg width="20" height="20">${shapeSvg(s, 10, 10, 8)}</svg><h2>${teamOf(m.meta, s)}</h2><span class="dim">${m.meta.robots[s].alliance}</span></div>
          <p class="dnp-note" title="${esc(doubtWhy(m.meta, s).detail)}">${esc(doubtWhy(m.meta, s).note)}${m.tracks[s] && [...m.tracks[s].status].some((c) => c !== "-") ? " Its track is drawn dashed." : ""}</p>`;
      }
      return;
    }
    const f = this.pb.frame, t = trackAt(m, s, f), L = liveRow(m, s, f), fu = fuelSoFar(m, s, f), lost = t && t.notSeen ? notSeenAt(m, s, f) : null;
    if (el.dataset.slot !== s || el.dataset.match !== m.id) {
      el.dataset.slot = s; el.dataset.match = m.id;
      el.innerHTML = `<div class="d-head"><svg width="20" height="20">${shapeSvg(s, 10, 10, 8)}</svg><h2>${teamOf(m.meta, s)}</h2>${m.meta.robots[s].team ? nickSpan(teamLabel(m.meta, s), m.meta.event_key) : ""}</div>
        <div class="d-live"></div>
        <p class="note small">${esc([...bumperNotes(m.meta.robots[s]), sureText(m.meta, s)].filter(Boolean).join(" "))}</p>
        <p class="d-do"><button type="button" class="ec-more" id="dStats">All its numbers</button><button type="button" class="ec-more" id="dHide"></button></p>`;
      $("dStats").onclick = () => this.go("robots", m.id);
      $("dHide").onclick = () => this.pb.toggleSlot(s);
    }
    $("dHide").textContent = this.pb.visible(s) ? "Hide on the field" : "Show on the field";
    const kv = (k, v) => `<div class="kv"><span class="k">${k}</span><span class="v">${v}</span></div>`;
    el.querySelector(".d-live").innerHTML = kv("Now", L.kind && L.kind !== "lost" ? `<span class="shoot">${L.now}</span>` : lost ? "–" : esc(L.now || "–")) +
      kv("Speed", L.speed || "–") + kv("Fuel so far", !fu ? "–" : fu.low === undefined ? "0" : `${fu.est} <small>could be ${fu.low} to ${fu.high}</small>`) +
      kv("Position", lost ? `out of view, ${Math.floor(lost.secs)} s` : t ? (t.inView || !t.coasted ? "seen" : "estimated") : "–");
  }

  // ---------------------------------------------------------------- robots (one match)
  async showRobots(id) {
    const turn = this.turn, [meta, figs] = await Promise.all([loadMeta(id), loadFigures(this.index)]);
    if (turn !== this.turn) return;
    if (this.selected && !SLOTS.includes(this.selected)) this.selected = null;
    this.setView("robots");
    this.matchId = id; this.robotsMeta = meta; this.robotsFigs = figs;
    $("robotsTables").innerHTML = `<h3>Each robot</h3><div class="table-wrap">${scoutingTable(meta, figs)}</div><h3>Who scored the fuel, shift by shift</h3><div class="table-wrap">${allianceTable(meta)}</div>${meta.tba && meta.tba.periods && !isReplayed(meta) ? `<h3>Shift by shift, official and the score bar</h3><div class="table-wrap">${periodComparison(meta)}</div>` : ""}`;
    $("robotsMaps").innerHTML = mapsHtml(meta);
    $("robotsCount").innerHTML = countsHtml(meta);
    const missing = [skippedNote(meta), cameraNote(meta)].filter(Boolean).join(" ");
    $("robotsCamera").textContent = missing; $("robotsCamera").hidden = !missing;
    this.drawRobots(); this.drawRobotMaps();
  }
  drawRobots() {
    const meta = this.robotsMeta, s = this.selected || topRobot(meta);
    $("robotsCompare").innerHTML = compareHtml(meta, this.robotsFigs, s) + bumpersHtml(meta);
    $("robotsNote").textContent = compareNote(meta, this.robotsFigs);
    $("robotOne").innerHTML = robotDetail(meta, s, this.mapMode);
    cueRows($("robotOne"));
    this.robotShown = s;
    for (const b of $("robotsMaps").querySelectorAll("[data-slot]")) { b.classList.toggle("on", b.dataset.slot === s); b.setAttribute("aria-pressed", String(b.dataset.slot === s)); }
    this.drawRobotMap();
  }
  drawRobotMaps() { for (const c of $("robotsMaps").querySelectorAll("canvas")) drawRobotMap(c, this.field, this.robotsMeta, c.dataset.heat, "heat"); }
  drawRobotMap() { const c = $("rbMap"); if (c) drawRobotMap(c, this.field, this.robotsMeta, this.robotShown, this.mapMode); }

  // ---------------------------------------------------------------- auto (one match)
  async showAuto(id, frame = null, team = null) {
    $("loading").classList.remove("hidden");
    const turn = this.turn;
    const m = await loadMatch(id);
    if (turn !== this.turn) return;
    this.setView("auto");
    this.matchId = id;
    if (this.selected && !SLOTS.includes(this.selected)) this.selected = null;
    const slot = slotOfTeam(m.meta, team);
    if (slot) this.selected = slot; // a link from a team's page opens with that robot picked
    await this.av.showMatch(id, frame);
    if (slot && turn === this.turn) this.av.fv.onPageSelect(slot);
  }

  // ---------------------------------------------------------------- keyboard
  onKey(e) {
    // the element that has the key: inside the 3D view's shadow root, e.target is only the view's host element
    const tgt = (e.composedPath && e.composedPath()[0]) || e.target;
    if (tgt.closest && tgt.closest("input, select, textarea")) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key, pb = this.pb;
    if (this.view === "auto") { if (!this.av.onKey(e, k) && k === "Escape") this.select(null); return; }
    if (this.view !== "play" || !pb.m) { if (k === "Escape") this.select(null); return; }
    const slotKeys = Object.fromEntries(slotOrder(pb.m.meta).map((s, i) => [i + 1, s])); // 1-6: the robots in the order of their buttons
    const handled = () => e.preventDefault();
    if (k === " " || k === "k" || k === "K") { handled(); pb.togglePlay(); }
    else if (k === "ArrowLeft") { handled(); e.shiftKey ? pb.seekSeconds(-1) : pb.step(-1); }
    else if (k === "ArrowRight") { handled(); e.shiftKey ? pb.seekSeconds(1) : pb.step(1); }
    else if (k === ",") { handled(); pb.step(-1); }
    else if (k === ".") { handled(); pb.step(1); }
    else if (k === "j" || k === "J") { handled(); pb.seekSeconds(-5); }
    else if (k === "l" || k === "L") { handled(); pb.seekSeconds(5); }
    else if (k === "PageUp") { handled(); pb.jumpBoundary(-1); }
    else if (k === "PageDown") { handled(); pb.jumpBoundary(1); }
    else if (k === "Home") { handled(); pb.seekFrame(pb.m.meta.events.match_start ?? pb.m.f0); }
    else if (k === "End") { handled(); pb.seekFrame(pb.m.meta.events.match_end ?? pb.m.f1); }
    else if (k === "[") { handled(); pb.bumpRate(-1); }
    else if (k === "]") { handled(); pb.bumpRate(1); }
    else if (slotKeys[k]) { handled(); this.select(this.selected === slotKeys[k] ? null : slotKeys[k]); }
    else if (k === "Escape" || k === "0") { handled(); this.select(null); }
    else if ("bBtTnNsSfF".includes(k) && k.length === 1) {
      handled();
      pb.toggleLayer({ b: "boxes", t: "trails", n: "labels", s: "shooting", f: "flights" }[k.toLowerCase()]);
    }
    else if (k === "v" || k === "V") { handled(); pb.toggleCrop(); }
    else if (k === "o" || k === "O") { handled(); pb.toggleOverlay(); }
    else if (k === "m" || k === "M") { handled(); pb.toggleMute(); }
  }
}

function fmt(v, d = 0) { return v === null || v === undefined || !Number.isFinite(+v) ? "–" : (+v).toFixed(d); }
function pct(v) { return v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`; }

if (typeof window !== "undefined") {
  const app = new App();
  window.__frcDashboard = app; // for debugging from the console
  app.init().catch((e) => { console.error(e); app.fail("The app could not start. Reload the page."); });
}
