// The Queue page (/queue, /queue?q=177): how much of the season is processed, what is being worked on, and when an event's turn comes. Everything on it
// is from /data/queue.json (queue.js), made anew every hour; index.json only says which events are on the site by now.
// While the events are gone through again (`redo` in the file) the page is about that, with what is not on the site yet as a short list at its end.
import { esc, teamCount, teamEventKeys, unofficialEvents } from "./data.js";
import { int, plural } from "./home.js";
import { setAddress } from "./route.js";
import { eventInfo } from "./pages.js";
import { isOffseason, NOT_OFFICIAL, OFFSEASON, offTagHtml } from "./offseason.js";
import { searchEvent, findEvents } from "./eventnames.js";
import { about, findQueued, isAside, isInLine, isWorking, loadQueue, reasonOf, REDO_SAY, redoGroups, redoSay, redoWork, STAGE, STEPS, stageSay, stageWords, stepsDone, teamIn, waiting, WEAK, whereWhen } from "./queue.js";

const $ = (id) => document.getElementById(id);
const NO_DATES = "The order can change, and we promise no dates.";
const FIRST = 20, OLD = 3 * 3600000;
const href = (key) => `/event/${encodeURIComponent(key)}`;

// "2 hours ago"; from a day on the date itself
export function ago(at, now = Date.now()) {
  const min = Math.max(0, Math.round((now - at) / 60000));
  if (min < 1) return "just now";
  if (min < 60) return `${plural(min, "minute")} ago`;
  if (min < 24 * 60) return `${plural(Math.round(min / 60), "hour")} ago`;
  return new Date(at).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
const clock = (at) => new Date(at).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
const hourOf = (at) => new Date(at).toLocaleString(undefined, { weekday: "short", hour: "numeric" });
// when the file was made, in the visitor's own time, and a word of warning when that is long ago
export function updatedSay(at, now = Date.now()) {
  if (!at) return "";
  const day = new Date(at).toDateString() === new Date(now).toDateString() ? "" : `${new Date(at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}, `;
  return now - at > OLD ? `Last updated ${day}${clock(at)}. That is a while ago, so things may have moved on since.` : `Updated ${day}${clock(at)}. A new version comes every hour.`;
}

// matches processed in each hour: a bar an hour, hours without any included. The last hour is not over yet, so it is fainter
export function hoursHtml(hours) {
  if (hours.length < 3) return "";
  const H = 3600000, a = hours[0].at, n = Math.min(72, Math.round((hours[hours.length - 1].at - a) / H) + 1), by = new Map(hours.map((h) => [Math.round((h.at - a) / H), h.n]));
  const all = Array.from({ length: n }, (_, i) => by.get(i) || 0), top = Math.max(1, ...all), sum = all.reduce((x, y) => x + y, 0);
  return `<figure class="qp-hours"><figcaption>Matches processed each hour</figcaption>
    <div class="plot"><span class="top">${int(top)}</span><svg viewBox="0 0 ${n * 10} 100" preserveAspectRatio="none" role="img" aria-label="${int(sum)} matches in ${plural(n, "hour")}, at most ${int(top)} in one hour">${all.map((v, i) => (v ? `<rect x="${i * 10 + 1}" y="${(100 - (v / top) * 100).toFixed(1)}" width="8" height="${((v / top) * 100).toFixed(1)}"${i === n - 1 ? ` class="now"` : ""}/>` : "")).join("")}</svg></div>
    <div class="axis"><span>${hourOf(a)}</span><span>${hourOf(a + (n - 1) * H)}</span></div></figure>`;
}

const sub = (e) => [whereWhen(e), e.matches ? plural(e.matches, "match", "matches") : ""].filter(Boolean).join(", ");
const weak = (e) => (e.weak && !isAside(e) ? `<small class="weak">${WEAK}</small>` : "");
function workRow(e) {
  const at = STEPS.indexOf(e.stage), n = e.stage === "finding" ? e.found : e.stage === "naming" ? e.named : null, count = n !== null && e.total ? `, ${int(n)} of ${plural(e.total, "match", "matches")}` : "";
  return `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${STAGE[e.stage].word}${count}</span>
    <span class="steps" role="img" aria-label="Step ${at + 1} of ${STEPS.length}">${stepsDone(e).map((v) => `<i${v === null ? ` class="on"` : ""}><i style="width:${v === null ? 100 : Math.round(v * 100)}%"></i></i>`).join("")}</span>${weak(e)}</a></li>`;
}
const lineRow = (e) => `<li><a href="${href(e.key)}"><span class="n">${e.at}</span><span class="what"><b>${esc(e.name)}</b><span class="sub">${esc(sub(e))}</span>${weak(e)}</span></a></li>`;
const asideRow = (e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${esc(STAGE[e.stage].word)}</span><span class="say">${esc(reasonOf(e))}.</span></a></li>`;
const foundRow = (e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${esc(sub(e))}</span><span class="say">${esc(stageSay(e))}</span>${weak(e)}</a></li>`;

// ------------------------------------------------------------------ the redo
const bar = (share) => `<div class="qp-bar" aria-hidden="true"><i style="width:${(Math.min(1, share) * 100).toFixed(1)}%"></i></div>`;
export function redoHead(r) {
  return `<p>${REDO_SAY}</p>
      <p class="qp-lead"><b>${int(r.live.length)}</b> of ${plural(r.events.length, "event")} ${r.live.length === 1 ? "has its" : "have their"} new version live.</p>
      ${bar(r.matches ? r.done / r.matches : 0)}
      <p class="qp-count">${int(r.done)} of ${plural(r.matches, "match", "matches")} processed again</p>`;
}
const againRow = (e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${redoWork(e)}</span><span class="steps one" aria-hidden="true"><i><i style="width:${e.matches ? Math.round((e.done / e.matches) * 100) : 0}%"></i></i></span></a></li>`;
const turnRow = (e) => `<li><a href="${href(e.key)}"><span class="n">${e.at}</span><span class="what"><b>${esc(e.name)}</b><span class="sub">${plural(e.matches, "match", "matches")}</span></span></a></li>`;
const liveRow = (e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${plural(e.matches, "match", "matches")}${e.when ? `, ${ago(e.when)}` : ""}</span></a></li>`;
const newRow = (e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${esc(stageWords(e))}</span>${reasonOf(e) ? `<span class="say">${esc(reasonOf(e))}.</span>` : ""}</a></li>`;
const LATELY = 10;
// what is done now, the line by group with the first one open, what went live, and at the end what is not on the site yet
export function redoLists(r, all) {
  return `${r.now.length ? `<h2>Being processed again now</h2><ul class="qp-list qp-work">${r.now.map(againRow).join("")}</ul>` : ""}
        ${r.line.length ? `<h2>In line <span>${plural(r.line.length, "event")}</span></h2><p class="note">${NO_DATES}</p>${redoGroups(r.line).map(([name, list], i) => `<details class="qp-group"${i ? "" : " open"}><summary><h3>${esc(name)}</h3><span>${plural(list.length, "event")}</span></summary>
          <ol class="qp-list qp-line">${list.slice(0, FIRST).map(turnRow).join("")}</ol>${list.length > FIRST ? `<button type="button" class="ec-more" data-group="${i}">Show all ${int(list.length)}</button>` : ""}</details>`).join("")}` : ""}
        ${r.live.length ? `<h2>New versions, latest first</h2><ul class="qp-list">${r.live.slice(0, LATELY).map(liveRow).join("")}</ul>` : ""}
        ${all.length ? `<h2>Not on the site yet <span>${plural(all.length, "event")}</span></h2><ul class="qp-list qp-small">${all.map(newRow).join("")}</ul>` : ""}`;
}

export class QueueView {
  constructor(app) { this.app = app; }

  async show() {
    const el = $("view-queue"), turn = this.app.turn, q = await loadQueue();
    if (turn !== this.app.turn) return;
    const head = `<div class="page-head"><h1>Processing queue</h1></div>`;
    if (!q) { el.innerHTML = `<div class="qp">${head}<p>The queue is not available at the moment. <a href="/events">The events that are ready</a> are all here.</p></div>`; return; }
    const index = this.app.index, all = (this.all = waiting(q, index)), now = all.filter(isWorking), line = all.filter(isInLine), aside = all.filter(isAside), share = q.expected ? Math.min(1, q.processed / q.expected) : 0;
    const redo = (this.redo = q.redo);
    const added = q.added.filter((e) => (index.events || {})[e.key]);
    el.innerHTML = `<div class="qp">${head}
      ${redo ? redoHead(redo) : share ? `<p class="qp-lead"><b>${Math.round(share * 100)}%</b> of the 2026 season is processed: ${int(q.processed)} of about ${about(q.expected)} matches.</p>
      <div class="qp-bar" aria-hidden="true"><i style="width:${(share * 100).toFixed(1)}%"></i></div>` : ""}
      <p class="qp-pace">${!redo && q.perDay && now.length + line.length ? `About ${about(q.perDay)} matches a day at the present pace. ` : ""}${updatedSay(q.updated)}</p>
      ${redo ? "" : hoursHtml(q.hours)}
      <form class="qp-find" role="search"><label for="queueQ">${redo ? "When is an event’s turn?" : "When does an event come?"}</label><input type="search" id="queueQ" placeholder="Team number or event" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search"></form>
      <div id="queueFound" aria-live="polite"></div>
      <div id="queueAll">${redo ? redoLists(redo, all) : `
        ${now.length ? `<h2>Being worked on now</h2><ul class="qp-list qp-work">${now.map(workRow).join("")}</ul>` : ""}
        ${line.length ? `<h2>In line <span>${plural(line.length, "event")}</span></h2><p class="note">${NO_DATES}</p><ol class="qp-list qp-line">${line.slice(0, FIRST).map(lineRow).join("")}</ol>
        ${line.length > FIRST ? `<button type="button" class="ec-more" id="queueMore">Show all ${int(line.length)}</button>` : ""}` : ""}
        ${aside.length ? `<h2>Not processed</h2><ul class="qp-list">${aside.map(asideRow).join("")}</ul>` : ""}
        ${added.length ? `<h2>Added lately</h2><ul class="qp-list">${added.map((e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b><span class="sub">${plural(e.matches, "match", "matches")}${e.at ? `, ${ago(e.at)}` : ""}</span></a></li>`).join("")}</ul><p><a href="/events">All events on the site</a></p>` : ""}`}
      </div></div>`;
    const more = $("queueMore"), box = $("queueQ");
    if (more) more.onclick = () => { el.querySelector(".qp-line").insertAdjacentHTML("beforeend", line.slice(FIRST).map(lineRow).join("")); more.remove(); el.querySelectorAll(".qp-line a")[FIRST].focus({ preventScroll: true }); };
    for (const b of el.querySelectorAll("[data-group]")) b.onclick = () => {
      const ol = b.previousElementSibling, rest = redoGroups(redo.line)[b.dataset.group][1].slice(FIRST);
      ol.insertAdjacentHTML("beforeend", rest.map(turnRow).join("")); b.remove(); ol.querySelectorAll("a")[FIRST].focus({ preventScroll: true });
    };
    el.querySelector("form").onsubmit = (e) => { e.preventDefault(); box.blur(); };
    box.value = new URLSearchParams(location.search).get("q") || "";
    box.oninput = () => { const v = box.value.trim(); setAddress(v ? `/queue?q=${encodeURIComponent(v)}` : "/queue"); this.find(v); };
    this.find(box.value.trim());
  }

  // what was typed, answered in place of the lists
  find(typed) {
    $("queueAll").classList.toggle("hidden", !!typed);
    $("queueFound").innerHTML = typed ? foundHtml(typed, this.all, this.app.index, this.redo) : "";
  }
}

// the answer to a search: the waiting events first, then what is on the site already, each with its turn in the redo (r, or null)
export function foundHtml(typed, all, index, r = null) {
  const again = new Map((r?.events || []).map((e) => [e.key, e])), say = (key) => (again.has(key) ? `<span class="say">${esc(redoSay(again.get(key), ago))}</span>` : "");
  const found = findQueued(all, typed), team = teamIn(typed), lists = found.length ? `<ul class="qp-list">${found.map(foundRow).join("")}</ul>` : "";
  if (team) {
    const n = unofficialEvents(index, team).length ? 0 : teamCount(index, team), page = n ? `<p><a href="/team/${team}">Team ${team}'s page</a> has ${plural(n, "match", "matches")} already.</p>` : "";
    // its events on the site, in the order of the redo
    const played = new Set(teamEventKeys(index, team)), redone = (r?.events || []).filter((e) => played.has(e.key));
    const turns = n && redone.length ? `<h2>${found.length ? "On the site already" : `Team ${team}`}</h2>${page}<ul class="qp-list">${redone.map((e) => `<li><a href="${href(e.key)}"><b>${esc(e.name)}</b>${isOffseason(index.events?.[e.key]) ? `<span class="sub">${offTagHtml}</span>` : ""}${say(e.key)}</a></li>`).join("")}</ul>` : "";
    if (found.length) return `<h2>Team ${team}: ${plural(found.length, "event")} to come</h2>${turns ? "" : page}${lists}${turns}<p class="note">${NO_DATES}</p>`;
    if (turns) return `${turns}<p class="note">${NO_DATES}</p>`;
    // off-season events are not of the season, but it did play there
    const odd = unofficialEvents(index, team).length, offs = n ? [] : teamEventKeys(index, team).filter((ek) => isOffseason(index.events?.[ek]));
    if (offs.length) return `<h2>Team ${team}</h2><p>${odd ? `${NOT_OFFICIAL}, a number that off-season events give to an extra robot.` : `We have <a href="/team/${team}">team ${team}</a> at off-season events only, and know of no official 2026 event of it that is still to come.`}</p><ul class="qp-list">${offs.map((ek) => `<li><a href="${href(ek)}"><b>${esc(index.events[ek].name.trim())}</b><span class="sub">${offTagHtml}</span>${say(ek)}</a></li>`).join("")}</ul>${r ? `<p class="note">${NO_DATES}</p>` : ""}`;
    return n ? `<h2>Team ${team}</h2>${page}<p>We know of no other event of team ${team} that is still to come.</p>` : `<h2>Team ${team}</h2><p>We know of no 2026 event of team ${team}, on the site or in the queue.</p>`;
  }
  const eks = Object.keys(index.events || {}), here = findEvents(eks.map((k) => searchEvent(k, { ...index.events[k], ...eventInfo(k) }, eks)), typed);
  const ready = here.length ? `<h2>On the site already</h2><ul class="qp-list">${here.slice(0, r ? 50 : 10).map((e) => `<li><a href="${href(e.key)}"><b>${esc(e.full === OFFSEASON ? e.name : e.full)}</b><span class="sub">${e.full === OFFSEASON ? `${offTagHtml} ` : ""}${esc(e.dates)}</span>${say(e.key)}</a></li>`).join("")}</ul>` : "";
  return `${found.length ? `<h2>${plural(found.length, "event")} to come</h2>${lists}<p class="note">${NO_DATES}</p>` : ""}${ready}` || `<p>No 2026 event fits “${esc(typed)}”. Try a team number, a place or a part of the event's name.</p>`;
}

