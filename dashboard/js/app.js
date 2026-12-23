// Entry point: routing, robot selection, keyboard shortcuts and the selected-robot detail panel.
// Pages (laid out like The Blue Alliance: an event lists its matches, a match opens its replay, a team lists its
// matches across the season):
//   /events                         every event (js/events.js EventsView)
//   /event/<event>[/<tab>]          event page: matches (default), scouting, rankings (js/pages.js EventView)
//   /match/<match>[/<tab>][/<frame>]  match page: play (default), robots, auto; a frame opens Playback or Auto there
//   /teams                          all teams and the season rankings (js/pages.js TeamListView)
//   /team/<team>[/<tab>]            team page: scouting (default), auto, matches (js/teampage.js)
//   /training[/<event>]             "Training data: robot photos" (js/training.js; linked from the footer only)
// Old "#/..." links are turned into these by js/route.js.
import { SLOTS, loadIndex, loadField, loadMeta, loadMatch, trackAt, fuelAt, fuelActionAt, teamLabel, teamHtml, isAbsent, absentWhy, isDoubtful, doubtWhy, scoutRow, summaryRow, esc, ftNum, fmtFt, rangeNote, gradeTip, fuelCaveat,
  nameAt, nameBarHtml, NAME_STATE_TEXT, notSeenAt, notSeenText, seenBarHtml, seenWord } from "./data.js";
import { setStyle, STYLE } from "./draw.js";
import { Playback, shapeSvg } from "./playback.js";
import { AutoView } from "./autoview.js";
import { robotCard, fuelScale, zoneScale, zoneLegend, drawMiniFields, fieldKey, scoutingTable, allianceTable } from "./stats.js";
import { installTapTips } from "./touch.js";
import { EventsView } from "./events.js";
import { go, startRouting, fromHash, partsOf } from "./route.js";
import { EventView, TeamListView, Search, matchHeader, matchHeaderBonus } from "./pages.js";
import { TeamView, teamHeader, tabOf } from "./teampage.js";
import { loadTba, teamLink, tbaMark, nickSpan, officialResult, periodComparison } from "./tba.js";
import { TrainingView } from "./training.js";
import { FieldView } from "./field3d.js";

const $ = (id) => document.getElementById(id);
// view -> the section that shows it; the header shown above it; the top-bar tab that is lit
// (training = "Training data: robot photos", /training[/<event>], linked only from the footer; no top-bar tab)
const SECTION = { events: "events", event: "event", teamlist: "teamlist", team: "team", play: "play", robots: "robots", auto: "auto", training: "training" };
const HEAD = { play: "matchHead", robots: "matchHead", auto: "matchHead", team: "teamHead" };
const NAV = { events: "events", event: "events", play: "events", robots: "events", auto: "events", teamlist: "teams", team: "teams" };

class App {
  constructor() {
    this.view = null; this.matchId = null; this.team = null; this.selected = null;
    this.match = null; this.index = null; this.field = null; this.mapMode = "path"; this.pageKey = null;
  }

  async init() {
    try {
      [this.index, this.field] = await Promise.all([loadIndex(), loadField()]);
    } catch (e) {
      return this.fail(`Could not load data/index.json or data/field.json (${e.message}). Run the exporter first:\n` +
        "uv run python -m frc_vision_scout.dashboard_export");
    }
    setStyle(this.field);
    if (!this.index.matches.length) return this.fail("No exported matches. Run: uv run python -m frc_vision_scout.dashboard_export");
    this.matchById = new Map(this.index.matches.map((m) => [m.id, m]));
    await loadTba(this.index, []); // TBA data written by the exporter (our own server): none yet, route() loads what each page needs
    for (const h of document.querySelectorAll("[data-help]")) h.onclick = () => $("help").showModal();
    $("warnBtn").onclick = () => { const p = $("warnPanel"); p.classList.toggle("hidden"); $("warnBtn").setAttribute("aria-expanded", String(!p.classList.contains("hidden"))); };
    $("mapModeSeg").onclick = (e) => { const b = e.target.closest("[data-mode]"); if (b) this.setMapMode(b.dataset.mode); };
    document.addEventListener("click", (e) => { const b = e.target.closest("[data-play]"); if (b) { this.selected = b.dataset.slot; this.go("play", b.dataset.play); } });
    this.pb = new Playback(this);
    this.field3d = new FieldView(this); // Playback's field: 3D replay (default) or the 2D map (js/field3d.js)
    this.av = new AutoView(this);
    this.eventsView = new EventsView(this);
    this.eventView = new EventView(this);
    this.teamView = new TeamView(this);
    this.teamList = new TeamListView(this);
    this.search = new Search(this);
    this.training = new TrainingView(this);
    installTapTips();
    document.addEventListener("keydown", (e) => this.onKey(e));
    startRouting(() => this.route());
    let rt = 0;
    window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { if (this.view === "robots") this.redrawMiniFields(); }, 150); });
    await this.route();
  }

  fail(msg) { $("loading").classList.add("hidden"); const el = $("error"); el.textContent = msg; el.classList.remove("hidden"); }

  // used by the views: go("play" | "robots" | "auto", matchId), go("teams", team), go("home", event or "")
  go(view, arg) {
    const e = encodeURIComponent(arg ?? "");
    go(view === "play" ? `/match/${e}` : view === "robots" || view === "auto" ? `/match/${e}/${view}`
      : view === "teams" ? `/team/${e}` : view === "home" ? (arg ? `/event/${e}` : "/events") : `/${view}/${e}`);
  }

  async route() {
    const old = fromHash(location.hash);
    if (old !== null) { go(old, { replace: true }); return; }
    let [page, arg, tab, at] = partsOf(location.pathname);
    $("error").classList.add("hidden");
    try {
      // a match or event page needs one event's TBA file; every other page reads across events (missing files are tolerated)
      const mEv = page === "match" ? (this.matchById.get(arg) || {}).event_key : null;
      await loadTba(this.index, page === "match" ? (mEv ? [mEv] : []) : page === "event" ? [arg] : null);
      if (page === "events") await this.page("events", "", () => this.showEventsHome());
      else if (page === "event") await this.page("event", arg, () => this.showEvent(arg, tab));
      else if (page === "teams") await this.page("teamlist", "", () => this.showTeamList());
      else if (page === "team") {
        await this.page(`team-${tabOf(tab)}`, arg, () => this.showTeamPage(arg, tabOf(tab)));
      } else if (page === "match") {
        // /match/<id>, /match/<id>/<tab>, /match/<id>/<tab>/<frame>, /match/<id>/<frame> (= Playback at that frame)
        if (/^\d{1,6}$/.test(tab || "")) { at = tab; tab = "play"; }
        tab = ["play", "robots", "auto"].includes(tab) ? tab : "play";
        const frame = /^\d{1,6}$/.test(at || "") ? +at : null;
        await this.page(tab, arg, () => this.showMatchPage(arg, tab, frame));
      } else if (page === "training") await this.page("training", arg || "", () => this.showTraining(arg));
      else { go("/events", { replace: true }); return; } // app.html by its own name
    } catch (e) {
      console.error(e);
      this.fail(`Could not load the data: ${e.message}. If the exporter is running, wait for it to finish and reload.`);
    }
    $("loading").classList.add("hidden");
  }

  // a new page (not just another frame of the same one) starts at the top, as following a link does
  async page(view, arg, show) {
    const key = `${view}/${arg}`;
    if (key !== this.pageKey) { this.pageKey = key; window.scrollTo(0, 0); }
    await show();
  }

  setView(v) {
    this.view = v;
    document.body.dataset.view = v;
    const section = SECTION[v];
    for (const s of new Set(Object.values(SECTION))) $(`view-${s}`).classList.toggle("hidden", s !== section);
    for (const h of ["matchHead", "teamHead"]) $(h).classList.toggle("hidden", HEAD[v] !== h);
    for (const a of document.querySelectorAll(".tabs a[data-nav]")) { const on = a.dataset.nav === NAV[v]; a.classList.toggle("on", on); if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); }
    if (v !== "play") { this.pb.pause(); this.field3d.leave(); }
    if (v !== "auto") { this.av.pause(); this.av.fv.leave(); } // the Auto page's 3D view too
    if (!HEAD[v] || HEAD[v] !== "matchHead") this.showWarnings([]);
  }

  // ---------------------------------------------------------------- list pages (light files only)
  async showEventsHome() { this.setView("events"); document.title = "Events · FRC Vision Scout"; await this.eventsView.show(); }
  async showEvent(ek, tab) { this.setView("event"); await this.eventView.show(ek, tab); document.title = `${$("view-event").querySelector("h1")?.textContent || ek} · FRC Vision Scout`; }
  async showTeamList() { this.setView("teamlist"); document.title = "Teams · FRC Vision Scout"; await this.teamList.show(); }
  async showTraining(ek) { this.setView("training"); document.title = "Training data: robot photos · FRC Vision Scout"; await this.training.show(ek); }

  async showTeamPage(team, tab) {
    const has = !!(team && this.index.teams[team]);
    if (!team) { go("/teams", { replace: true }); return; }
    this.team = team;
    document.title = `Team ${team} · FRC Vision Scout`;
    if (tab !== "matches" && !has) tab = "matches";
    this.setView("team");
    teamHeader(this, team, tab);
    await this.teamView.show(team, tab);
  }

  async showMatchPage(id, tab, frame) {
    if (!this.matchById.has(id)) {
      this.setView("event"); // an empty page with the message
      $("view-event").innerHTML = `<p class="error">No tracked match "${esc(id || "")}" on this site. <a href="/events">All events</a></p>`;
      return;
    }
    const m = this.matchById.get(id);
    document.title = `${m.tba_label || id} · FRC Vision Scout`;
    matchHeader(this, id, tab); // light (index + TBA file); shown by setView once the match's files have loaded
    if (tab === "robots") await this.showRobots(id);
    else if (tab === "auto") await this.showAuto(id, frame);
    else await this.showPlay(id, frame);
    if (this.matchById.has(id)) loadMeta(id).then((meta) => { if (this.matchId === id) matchHeaderBonus(meta); }).catch(() => {});
  }

  showWarnings(metas) {
    const items = [];
    for (const m of metas) for (const w of m.warnings || []) items.push(`<li><b>${esc(m.id)}</b>: ${esc(w)}</li>`);
    const b = $("warnBtn");
    b.classList.toggle("hidden", !items.length);
    b.textContent = `${items.length} data warning${items.length === 1 ? "" : "s"}`;
    $("warnPanel").innerHTML = items.length ? `<ul>${items.join("")}</ul><p class="note small">From the exporter's checks of data/out. Re-run the pipeline stages, then <code>uv run python -m frc_vision_scout.dashboard_export</code> and reload.</p>` : "";
    if (!items.length) $("warnPanel").classList.add("hidden");
  }

  // ---------------------------------------------------------------- playback
  async showPlay(id, frame = null) {
    $("loading").classList.remove("hidden");
    const m = await loadMatch(id);
    this.setView("play");
    if (this.matchId !== id || this.pb.m !== m) {
      this.matchId = id; this.match = m;
      if (this.selected && !SLOTS.includes(this.selected)) this.selected = null;
      this.pb.setMatch(m, frame);
    } else {
      this.pb.layout();
      if (frame !== null) this.pb.seekFrame(frame);
    }
    $("playOfficial").innerHTML = officialResult(m.meta);
    this.showWarnings([m.meta]);
    this.renderDetail();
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
        el.innerHTML = `<div class="d-head"><svg width="20" height="20">${shapeSvg(s, 10, 10, 8)}</svg><h2>${teamHtml(m.meta, s, (t) => teamLink(t, m.meta.event_key))}</h2><span class="dim">${m.meta.robots[s].alliance}</span></div>
          <p class="dnp-note" title="${esc(absentWhy(m.meta, s).detail)}">Did not play this match. ${esc(absentWhy(m.meta, s).note)} No track, shots or fuel share.</p>`;
      }
      return;
    }
    if (isDoubtful(m.meta, s)) {   // possible no-show: the track is drawn (dashed), but no live numbers
      if (el.dataset.slot !== s || el.dataset.match !== m.id) {
        el.dataset.slot = s; el.dataset.match = m.id;
        el.innerHTML = `<div class="d-head"><svg width="20" height="20">${shapeSvg(s, 10, 10, 8)}</svg><h2>${teamHtml(m.meta, s, (t) => teamLink(t, m.meta.event_key))}</h2><span class="dim">${m.meta.robots[s].alliance}</span></div>
          <p class="dnp-note" title="${esc(doubtWhy(m.meta, s).detail)}">${esc(doubtWhy(m.meta, s).note)} Its track is drawn dashed.</p>`;
      }
      return;
    }
    const f = this.pb.frame, t = trackAt(m, s, f), fu = fuelAt(m, s, f), sh = fuelActionAt(m, s, f);
    const sc = scoutRow(m.meta, s) || {}, sm = summaryRow(m.meta, s) || {};
    if (el.dataset.slot !== s || el.dataset.match !== m.id) {
      el.dataset.slot = s; el.dataset.match = m.id;
      el.innerHTML = `<div class="d-head"><svg width="20" height="20">${shapeSvg(s, 10, 10, 8)}</svg><h2>${teamHtml(m.meta, s, (t) => teamLink(t, m.meta.event_key))}</h2>${m.meta.robots[s].team ? nickSpan(teamLabel(m.meta, s), m.meta.event_key) + " " + tbaMark(teamLabel(m.meta, s), m.meta.event_key) : ""}
          <span class="dim">${m.meta.robots[s].alliance}</span>${sc.confidence ? `<span class="grade g${esc(sc.confidence)}" title="${esc(gradeTip(m.meta, "fuel-estimate confidence"))}">${esc(sc.confidence)}</span>` : ""}
          <button type="button" class="link" id="dStats">Stats ▸</button></div>
        <div class="d-live"></div>
        ${nameBarHtml(m.meta, s, { long: true })}
        ${seenBarHtml(m, s)}
        <div class="d-match dim small">Match: ${fmtFt(sm.distance_m ?? sc.distance_m, 0)} driven · detected ${pct(sm.detected_frac ?? sc.detected_frac)} ·
          scoring and passing ${fmt(sc.seconds_shooting, 1)} s · fuel ~${fmt(sc.total_fuel_est, 0)} (${fmt(sc.total_fuel_low, 0)}–${fmt(sc.total_fuel_high, 0)}) <span class="est-tag">estimate</span></div>
        ${fuelCaveat(m.meta, sc.notes) ? `<details class="notes"><summary>Caveats</summary><p>${esc(fuelCaveat(m.meta, sc.notes))}</p></details>` : ""}`;
      $("dStats").onclick = () => this.go("robots", m.id);
    }
    const ns = t && t.notSeen ? notSeenAt(m, s, f) : null;   // not seen (a gap over a second): no speed or zone
    const zone = ns ? "–" : t ? (STYLE.zone_label[t.zone] || t.zone) : "no track";
    el.querySelector(".d-live").innerHTML = `
      <div class="kv"><span class="k">Speed</span><span class="v">${t && !ns && Number.isFinite(t.sp) ? ftNum(t.sp, 1) : "–"}<small> ft/s</small></span></div>
      <div class="kv"><span class="k">Zone</span><span class="v sm">${esc(zone)}</span></div>
      <div class="kv"><span class="k">Position</span><span class="v sm ${ns ? "ns" : t && t.inView ? "vw" : t && t.coasted ? "est" : ""}">${ns ? `${notSeenText(ns)} (shown where last seen)` : t ? seenWord(t, true) : "–"}</span></div>
      ${m.hasNames ? (() => { const nm = t ? nameAt(m, s, f) : null; return `<div class="kv"><span class="k">Name</span><span class="v sm ${nm === "U" ? "nm-U" : nm === "P" ? "nm-P" : ""}" title="How sure the name is at this moment (graded by software from bumper reads and the visual match; not checked by a person)">${nm ? (nm === "U" ? `unknown (shown as ${s})` : NAME_STATE_TEXT[nm]) : "–"}</span></div>`; })() : ""}
      <div class="kv"><span class="k">Now</span><span class="v sm ${sh ? "shoot" : ""}">${sh ? (m.falseSlots.has(s) ? "shots detected (treated as false)" : sh) : "not scoring"}</span></div>
      <div class="kv wide"><span class="k">Fuel so far <span class="est-tag">estimate</span></span><span class="v">${fu ? `~${fu.est}` : "–"}<small>${fu ? ` range ${fu.low}–${fu.high}` : ""}</small></span>
        <span class="dim small">counted by the score bar ~2.7 s after the shot</span></div>`;
  }

  // ---------------------------------------------------------------- robots (one match)
  async showRobots(id) {
    const meta = await loadMeta(id);
    this.setView("robots");
    this.matchId = id;
    $("robotsTitle").textContent = "Robots";
    $("robotsRangeNote").textContent = rangeNote(meta);   // old wording for matches made with the old ranges
    $("robotsOfficial").innerHTML = officialResult(meta);
    const list = SLOTS.map((s) => [meta, s]);
    const ymax = fuelScale(list), smax = zoneScale(list);
    $("robotsGrid").innerHTML = `<div class="grid-key">${zoneLegend()}<div id="fieldKey1">${fieldKey(this.mapMode)}</div></div>` +
      SLOTS.map((s) => robotCard(meta, s, { ymax, smax })).join("");
    $("robotsTable").innerHTML = scoutingTable(meta);
    $("periodWrap").classList.toggle("hidden", !meta.tba_match_key);
    $("periodTable").innerHTML = periodComparison(meta);
    $("allianceTable").innerHTML = allianceTable(meta);
    this.showWarnings([meta]);
    this.miniMetas = { [id]: meta };
    this.redrawMiniFields();
    if (this.selected) { const c = document.querySelector(`.scard[data-slot="${this.selected}"]`); if (c) c.classList.add("is-sel"); }
  }

  // ---------------------------------------------------------------- auto (one match)
  async showAuto(id, frame = null) {
    $("loading").classList.remove("hidden");
    const m = await loadMatch(id);
    this.setView("auto");
    this.matchId = id;
    if (this.selected && !SLOTS.includes(this.selected)) this.selected = null;
    await this.av.showMatch(id, frame);
    this.showWarnings([m.meta]);
  }

  setMapMode(mode) {
    this.mapMode = mode;
    for (const b of $("mapModeSeg").querySelectorAll("[data-mode]")) b.classList.toggle("on", b.dataset.mode === mode);
    const k = $("fieldKey1"); if (k) k.innerHTML = fieldKey(mode);
    this.redrawMiniFields();
  }
  redrawMiniFields() {
    const root = $("view-robots");
    if (this.miniMetas) drawMiniFields(root, this.field, this.miniMetas, this.mapMode);
  }

  // ---------------------------------------------------------------- keyboard
  onKey(e) {
    // the element that has the key: inside the 3D view's shadow root, e.target is only the view's host element
    const tgt = (e.composedPath && e.composedPath()[0]) || e.target;
    if (tgt.closest && tgt.closest("input, select, textarea")) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key === "/" && e.shiftKey ? "?" : e.key, pb = this.pb;
    if ($("help").open && k !== "?") return;
    if (k === "?") { e.preventDefault(); $("help").open ? $("help").close() : $("help").showModal(); return; }
    if (this.view === "auto") { if (!this.av.onKey(e, k) && k === "Escape") this.select(null); return; }
    if (this.view !== "play" || !pb.m) { if (k === "Escape") this.select(null); return; }
    const slotKeys = { 1: "R1", 2: "R2", 3: "R3", 4: "B1", 5: "B2", 6: "B3" };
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

const app = new App();
window.__frcDashboard = app; // for debugging from the console
app.init();
