// Review page for the bumper reader against visual matcher comparison videos. Plain JavaScript, no libraries.
// Loaded by index.html; the site allows no inline script.
{
// ---------------------------------------------------------------------------------------------------------------
// Settings.
//   storage "auto": comments go to the site's notes API when the page has an access key, else stay on this device.
//   storage "local": always on this device only (localStorage), for a copy of the page served without the API.
const SETTINGS = {
  storage: "auto",
  data: "./data.json",             // the match list made by build_data.py
};
// The notes API, same origin under ./api/. The contract is the site's (hosting/README.md, "Review page and comments
// API"); every request and answer shape the page relies on is here and nowhere else. The key goes in
// "Authorization: Bearer <key>" on every call.
const API = {
  list:   { method: "GET",    url: () => "./api/notes",                        parse: j => j.records },
  save:   { method: "POST",   url: () => "./api/notes", body: rec => rec,      parse: j => j.record },
  remove: { method: "DELETE", url: id => "./api/notes/" + encodeURIComponent(id), gone: [404] },   // 204; 404 = no live record
  error:  j => (j && typeof j.error === "string" ? j.error : ""),                // a refusal's reason: {"error": "..."}
  refused: [400, 413, 415, 507],     // this record was refused (bad field, too big, store full): keep it on the device
  MAX_TEXT: 4000,
};
// A record exactly as the server takes it: only these fields, each checked or mended, so that nothing the page (or
// an older copy of it on a device) produces is refused.
const CTRL = /[\x00-\x08\x0b-\x1f\x7f]/g;
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/;
function cleanRec(r) {
  const nowIso = new Date().toISOString();
  const int = x => (typeof x === "number" && Number.isFinite(x) && x >= 0) ? Math.round(x)
    : (typeof x === "string" && /^\d+$/.test(x)) ? +x : null;
  const t = typeof r.time_s === "number" && Number.isFinite(r.time_s) && r.time_s >= 0 ? Math.round(r.time_s * 1000) / 1000 : null;
  return {
    id: String(r.id || "").replace(/[^A-Za-z0-9_:.-]/g, "_").slice(0, 120),
    kind: r.kind === "verdict" ? "verdict" : "comment",
    match_key: String(r.match_key || "").replace(/[^A-Za-z0-9_]/g, "_").slice(0, 64),
    video: typeof r.video === "string" && /^[A-Za-z0-9_.-]{1,160}$/.test(r.video) ? r.video : null,
    stretch: int(r.stretch),
    stretch_frames: typeof r.stretch_frames === "string" && /^\d{1,7}-\d{1,7}$/.test(r.stretch_frames) ? r.stretch_frames : null,
    stretch_robot: typeof r.stretch_robot === "string" ? r.stretch_robot.replace(CTRL, " ").slice(0, 120) : null,
    verdict: ["bumper", "visual", "both_wrong", "unsure"].includes(r.verdict) ? r.verdict : null,
    text: String(r.text ?? "").replace(/\r\n?/g, "\n").replace(CTRL, " "),   // never cut: a too-long one is refused and kept
    time_s: t,
    frame: int(r.frame),
    created: ISO.test(r.created || "") ? r.created : nowIso,
    updated: ISO.test(r.updated || "") ? r.updated : nowIso,
  };
}
// ---------------------------------------------------------------------------------------------------------------

const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const SPEEDS = [0.1, 0.25, 0.5, 1, 2];
const VERDICTS = [["bumper","B right"],["visual","V right"],["both_wrong","Both wrong"],["unsure","Unsure"]];
const VWORD = Object.fromEntries(VERDICTS);
const TRUTH = {bumper:"by truth: B right, V wrong", visual:"by truth: V right, B wrong", neither:"by truth: both wrong"};
const CHECK = {visual:"visual right", bumper:"bumper right", cannot_tell:"could not tell"};

// ---- access key: read once from the address (#k=...), kept on the device, removed from the address bar ----
const KEY = (() => {
  const K = "frcReview.key.v1"; let k = null;
  const m = location.hash.match(/^#k=([^&]*)/);
  if (m) {
    try { k = decodeURIComponent(m[1]); } catch (e) { k = m[1]; }
    try { localStorage.setItem(K, k); } catch (e) {}
    history.replaceState(null, "", location.pathname + location.search);
  }
  if (!k) { try { k = localStorage.getItem(K); } catch (e) {} }
  return k || null;
})();

// ---- storage: one interface (list, save, remove, exportAll), on the device or through the notes API ----
class ApiError extends Error { constructor(status, msg, why) { super(msg); this.status = status; this.why = why || ""; } }
const device = (() => {
  const LK = "frcReview.records.v1"; let mem = [];
  const read = () => { try { const j = JSON.parse(localStorage.getItem(LK) || "[]"); return Array.isArray(j) ? j.filter(r => r && r.id) : []; } catch (e) { return mem.slice(); } };
  const write = all => { mem = all; try { localStorage.setItem(LK, JSON.stringify(all)); } catch (e) { throw new Error("This browser would not keep the comment (storage blocked or full)."); } };
  return {
    async list() { return read(); },
    async save(rec) { const all = read(), i = all.findIndex(r => r.id === rec.id); if (i >= 0) all[i] = rec; else all.push(rec); write(all); return rec; },
    async remove(id) { write(read().filter(r => r.id !== id)); },
    async exportAll() { return read(); },
  };
})();
const server = {
  async call(op, arg) {
    const d = API[op];
    let r;
    try {
      r = await fetch(d.url(arg), { method: d.method, credentials: "same-origin", cache: "no-store",
        headers: Object.assign({ "Accept": "application/json", "Authorization": "Bearer " + KEY },
          d.body ? { "Content-Type": "application/json" } : {}),
        body: d.body ? JSON.stringify(d.body(arg)) : undefined });
    } catch (e) { throw new ApiError(0, "the comment server could not be reached"); }
    if (!r.ok) {
      if (d.gone && d.gone.includes(r.status)) return null;            // delete of a record the server no longer has
      let why = ""; try { why = API.error(await r.json()); } catch (e) {}
      throw new ApiError(r.status, "the comment server answered " + r.status + (why ? " (" + why + ")" : ""), why);
    }
    if (!d.parse || r.status === 204) return null;
    let j; try { j = await r.json(); } catch (e) { throw new ApiError(r.status, "the comment server's answer was not JSON"); }
    return d.parse(j);
  },
  async list() { return ((await this.call("list")) || []).filter(r => r && r.id && !r.deleted && !r.deleted_at); },
  async save(rec) { return (await this.call("save", cleanRec(rec))) || rec; },
  async remove(id) { await this.call("remove", id); },
};
const store = (() => {
  let mode = SETTINGS.storage === "auto" && KEY ? "server" : "device", why = "", refusal = "";
  const local = new Set();           // with the server in use: ids of records kept on this device only
  if (mode === "device") why = SETTINGS.storage === "local" ? "" : "Comments are kept on this device only: the page was opened without an access key.";
  const fall = err => {
    mode = "device";
    why = err.status === 401 ? "The server refused the access key (401). Comments are kept on this device only until the page is opened with a valid key link."
      : err.status === 403 ? "The server refused the request (403" + (err.why ? ": " + err.why : "") + "). Comments are kept on this device only for now."
      : "The comment server is not answering (" + err.message + "). Comments are kept on this device only for now.";
    showNotice();
    setTimeout(async () => { recs = await device.list(); if (M) { renderComments(); renderStretches(); renderSummary(); renderVbox(); buildList(); } }, 0);
  };
  const refused = e => API.refused.includes(e.status);
  return {
    get mode() { return mode; }, get why() { return why; }, get refusal() { return refusal; },
    get name() { return mode === "server" ? "the site's comment server" + (local.size ? " (" + local.size + " on this device only)" : "") : "this device only (browser storage)"; },
    async list() {
      if (mode === "server") {
        try {
          const srv = await server.list(), loc = await device.list();
          local.clear(); for (const r of loc) local.add(r.id);
          return srv.filter(r => !local.has(r.id)).concat(loc);
        } catch (e) { if (!(e instanceof ApiError)) throw e; fall(e); }
      }
      return device.list();
    },
    async save(rec) {
      rec = cleanRec(rec);
      if (mode === "server") {
        try { const out = await server.save(rec); if (local.has(rec.id)) { await device.remove(rec.id); local.delete(rec.id); if (!local.size) refusal = ""; showNotice(); } return out; }
        catch (e) {
          if (!(e instanceof ApiError)) throw e;
          if (refused(e)) {
            refusal = "The server refused this comment: " + (e.why || "status " + e.status) + ". It is kept on this device.";
            await device.save(rec); local.add(rec.id); showNotice(); return rec;
          }
          fall(e);
        }
      }
      return device.save(rec);
    },
    async remove(id) {
      if (mode === "server") {
        try { await server.remove(id); if (local.has(id)) { await device.remove(id); local.delete(id); if (!local.size) refusal = ""; showNotice(); } return; }
        catch (e) { if (!(e instanceof ApiError)) throw e; fall(e); }
      }
      return device.remove(id);
    },
    async exportAll() { return this.list(); },
    async sendDevice() {           // move records kept on the device to the server, one by one
      const loc = await device.list(); let n = 0, kept = 0;
      let long = 0;
      for (const r of loc) {
        if (String(r.text ?? "").length > API.MAX_TEXT) { long++; local.add(r.id); continue; }   // would be refused: keep it
        try { await server.save(r); await device.remove(r.id); local.delete(r.id); n++; }
        catch (e) {
          if (!(e instanceof ApiError)) throw e;
          if (refused(e)) { kept++; local.add(r.id); refusal = "The server refused " + (kept === 1 ? "a comment" : kept + " comments") + ": " + (e.why || "status " + e.status) + ". Kept on this device."; continue; }
          fall(e); break;
        }
      }
      if (!kept) refusal = "";
      if (long) refusal += (refusal ? " " : "") + (long === 1 ? "A comment is" : long + " comments are") + ` over ${API.MAX_TEXT.toLocaleString()} characters and stay${long === 1 ? "s" : ""} on this device: open ${long === 1 ? "it" : "each"} with Edit, shorten it and save.`;
      return n;
    },
    deviceCount: async () => (await device.list()).length,
    onDevice: id => mode === "device" || local.has(id),
  };
})();
async function showNotice() {
  const el = $("notice");
  if (store.mode === "device") { el.hidden = !store.why; el.textContent = store.why; return; }
  const n = await store.deviceCount();
  if (!n && !store.refusal) { el.hidden = true; el.textContent = ""; return; }
  el.hidden = false; el.textContent = "";
  if (store.refusal) { const p = document.createElement("span"); p.textContent = store.refusal + " "; el.appendChild(p); }
  if (n) {
    const p = document.createElement("span");
    p.textContent = `${n} comment${n === 1 ? " or verdict is" : "s or verdicts are"} kept on this device only.`;
    const b = document.createElement("button"); b.id = "sendDev"; b.textContent = "Send to the server";
    el.append(p, " ", b);
    b.onclick = async () => {
      const k = await store.sendDevice(); toast(k + " sent to the server");
      recs = await store.list(); if (M) { renderComments(); renderStretches(); renderSummary(); renderVbox(); buildList(); } showNotice();
    };
  }
}
const prefs = (() => {
  const K = "frcReview.prefs.v1"; let p = {};
  try { p = JSON.parse(localStorage.getItem(K) || "{}") || {}; } catch (e) {}
  return { get: (k, d) => (k in p ? p[k] : d), set: (k, v) => { p[k] = v; try { localStorage.setItem(K, JSON.stringify(p)); } catch (e) {} } };
})();

// ---- state ----
const v = $("v"), stage = $("stage"), zoomer = $("zoomer"), bar = $("bar");
let DATA = null, M = null, list = [], recs = [], sel = null, loopOn = false, editId = null;
let speed = prefs.get("speed", 1); if (!SPEEDS.includes(speed)) speed = 1;
let shownT = 0;                       // media time of the frame on screen (requestVideoFrameCallback when present)
const fps = () => M ? M.fps[0] / M.fps[1] : 30;
const frameOf = t => Math.max(0, Math.floor(t * fps() + 0.01));
const tOf = f => (f + 0.5) / fps();   // middle of frame f: seeking there shows frame f
const fmt = (t, d = 1) => { const m = Math.floor(t / 60), s = t - m * 60; return m + ":" + (s < 10 ? "0" : "") + s.toFixed(d); };
const dur = () => (M ? M.frames / fps() : 0);
const curT = () => (v.paused || v.seeking) ? v.currentTime : (shownT || v.currentTime);   // time of the frame on screen
const jumpT = s => Math.max(0, s.f0 / fps() - 1.0);
let toastT = 0;
function toast(t) { const e = $("toast"); e.textContent = t; e.classList.add("show"); clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove("show"), 1800); }

// ---- match list, filters ----
function recsFor(key) { return recs.filter(r => r.match_key === key); }
function buildList() {
  const kind = $("kindf").value, unc = $("uncom").checked, sort = $("sort").value;
  list = DATA.matches.filter(m => (kind === "all" || m.kind === kind) && (!unc || !recsFor(m.key).length));
  if (sort === "most") list.sort((a, b) => b.diff_s - a.diff_s || b.stretches.length - a.stretches.length || a.order - b.order);
  else list.sort((a, b) => a.order - b.order);
  const opts = list.map(m => `<option value="${esc(m.key)}">${esc(short(m))} · ${m.stretches.length} · ${m.diff_s.toFixed(1)} s${recsFor(m.key).length ? " · noted" : ""}</option>`);
  if (M && !list.includes(M)) opts.unshift(`<option value="${esc(M.key)}">${esc(short(M))} (outside the filter)</option>`);
  $("pick").innerHTML = opts.join("");
  if (M) $("pick").value = M.key;
  $("fcount").textContent = `${list.length} of ${DATA.matches.length} matches shown.`;
  const i = M ? list.indexOf(M) : -1;
  for (const id of ["prevM", "prevM2"]) $(id).disabled = !list.length || i === 0;
  for (const id of ["nextM", "nextM2"]) $(id).disabled = !list.length || (i >= 0 && i === list.length - 1);
}
function head(m) {
  return m.kind === "sim" ? m.label.replace(/\s*\((render \d+|Championship layout)\)$/, "").replace(/ camera, qualification /, " qm ")
    .replace(/ camera, final /, " ").replace(/ camera, semifinal (\d+) match (\d+)$/, " sf $1 m $2")
    .replace(/^Daly division /, "Daly ").replace(/^Championship /, "Champ. ").replace("division ", "div ") : m.label;
}
function short(m) {
  const lab = m.label.replace("Qualification ", "qm ").replace("Playoff match ", "playoff ");
  if (m.kind === "sim") return "Sim " + head(m) + (m.tag !== "r1" ? " (render " + m.tag.slice(1) + ")" : "");
  return (m.event.startsWith("Championship") ? "Daly " : "Prov. champ. ") + lab;
}
function stepMatch(d) {
  if (!list.length) return;
  let i = list.indexOf(M);
  i = i < 0 ? (d > 0 ? 0 : list.length - 1) : i + d;
  if (i < 0 || i >= list.length) { toast(d > 0 ? "Last match in the list" : "First match in the list"); return; }
  openMatch(list[i]);
  toast(`Match ${i + 1} of ${list.length}`);
}

// ---- open a match: load only its video ----
function openMatch(m, keepHash) {
  if (!m) return;
  M = m; sel = null; editId = null;
  try { v.pause(); } catch (e) {}
  v.removeAttribute("src"); v.load();                     // release the old video
  setMsg("Loading video…");
  v.src = m.url; v.preload = "metadata";
  v.playbackRate = v.defaultPlaybackRate = speed;
  shownT = 0; resetZoom();
  prefs.set("last", m.key);
  if (!keepHash && location.hash !== "#" + m.key) history.replaceState(null, "", "#" + m.key);
  const hd = head(m);
  $("ttl").innerHTML = `<span class="kind ${m.kind}">${m.kind === "sim" ? "Sim" : "Real"}</span>${esc(hd)}`;
  $("sub").textContent = m.kind === "sim" ? `${m.event} · render ${m.tag.slice(1)} · ${m.job}` : m.event;
  document.title = short(m) + " · bumper vs visual review";
  $("tdur").textContent = "/ " + fmt(dur(), 2); $("fdur").textContent = "/ " + (m.frames - 1);
  $("cstr").value = ""; $("copybox").hidden = true;
  renderSummary(); renderMarks(); renderStretches(); renderComments(); renderCStr(); buildList(); tick(true);
  if (!document.body.classList.contains("big") && !document.fullscreenElement) window.scrollTo(0, 0);
  $("ctext").value = ""; $("ccancel").hidden = true; $("csave").textContent = "Save comment";
}
function setMsg(t) { $("msg").textContent = t; }

// ---- summary ----
function renderSummary() {
  const m = M, st = m.stretches, mine = recsFor(m.key);
  const nv = mine.filter(r => r.kind === "verdict").length, nc = mine.filter(r => r.kind === "comment").length;
  const figs = [[st.length, st.length === 1 ? "disagreement listed" : "disagreements listed"],
                [m.listed_s.toFixed(1) + " s", "length of the listed ones"],
                [m.diff_s.toFixed(1) + " s", "robot-seconds named differently (panel's whole-match total)"]];
  figs.push([nv + " / " + st.length, "your verdicts · " + nc + (nc === 1 ? " comment" : " comments")]);
  $("sum").innerHTML = figs.map(([a, b]) => `<div class="fig"><b>${esc(a)}</b><span>${esc(b)}</span></div>`).join("");
  let h = "";
  if (m.kind === "sim") {
    const mx = Math.max(1, ...DATA.matches.filter(x => x.kind === "sim").map(x => Math.max(x.b_wrong, x.v_wrong)));
    h = `<p class="muted" style="margin:0">Wrong by truth, whole match (robot-seconds); scale is the worst simulated match</p><div class="bars">` +
      [["Bumper (B)", m.b_wrong], ["Visual (V)", m.v_wrong]].map(([l, x]) =>
        `<div class="brow"><span>${l}</span><span><i style="width:${(x / mx * 100).toFixed(1)}%"></i></span><em>${x.toFixed(1)} s</em></div>`).join("") + `</div>` +
      `<p class="muted">Listed stretches by truth: B right ${m.truth.bumper}, V right ${m.truth.visual}, both wrong ${m.truth.neither}.</p>`;
  } else {
    h = `<p class="muted">Claude agent's check of the listed stretches (from three stills each, not a person's): visual right ${m.checks.visual}, bumper right ${m.checks.bumper}, could not tell ${m.checks.cannot_tell}.</p>`;
  }
  $("bars").innerHTML = h;
  $("vlink").innerHTML = `Video: <a href="${esc(m.url)}" rel="noopener">${esc(m.video)}</a> (${m.mb} MB, ${(fps()).toFixed(3).replace(/\.?0+$/, "")} frames a second, ${m.frames} frames).`;
}

// ---- time bar ----
function renderMarks() {
  const n = M.frames;
  $("marks").innerHTML = M.stretches.map(s => `<div class="mk${sel === s.k ? " sel" : ""}" style="left:${(s.f0 / n * 100).toFixed(3)}%;width:${((s.f1 - s.f0 + 1) / n * 100).toFixed(3)}%"></div>`).join("");
}
let scrub = null, seekPending = null;
function barSeek(e) {
  const r = bar.getBoundingClientRect();
  const x = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
  const t = x * dur();
  seekPending = t; shownT = t; drawBar(t);
  if (!scrub || !scrub.raf) { const go = () => { if (seekPending != null) { v.currentTime = seekPending; seekPending = null; } if (scrub) scrub.raf = 0; };
    if (scrub) scrub.raf = requestAnimationFrame(go); else go(); }
}
bar.addEventListener("pointerdown", e => { e.preventDefault(); bar.setPointerCapture(e.pointerId); scrub = { raf: 0 }; barSeek(e); });
bar.addEventListener("pointermove", e => { if (scrub) barSeek(e); });
const endScrub = e => { if (!scrub) return; barSeek(e); const t = seekPending; scrub = null; if (t != null) { v.currentTime = t; seekPending = null; } };
bar.addEventListener("pointerup", endScrub); bar.addEventListener("pointercancel", () => { scrub = null; });
bar.addEventListener("keydown", e => {
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); e.stopPropagation(); seekBy((e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 5 : 1)); }
});
function drawBar(t) {
  const p = Math.min(100, Math.max(0, t / dur() * 100));
  $("played").style.width = p + "%"; $("head").style.left = p + "%";
  bar.setAttribute("aria-valuetext", fmt(t, 1));
}

// ---- readout and per-frame work ----
let lastF = -1, lastAct = "";
function tick(force) {
  if (!M) return;
  const t = curT();
  const f = frameOf(t);
  if (f !== lastF || force) {
    lastF = f;
    $("tread").textContent = fmt(t, 2); $("fread").textContent = f;
    if (!scrub) drawBar(t);
    const act = M.stretches.filter(s => s.f0 <= f && f <= s.f1).map(s => s.k);
    const a = act.join(",");
    if (a !== lastAct || force) {
      lastAct = a;
      $("actv").textContent = act.length ? "now: " + act.map(k => "#" + k).join(" ") : "";
      for (const li of document.querySelectorAll("#stl li")) li.classList.toggle("on", act.includes(+li.dataset.k));
      if (sel == null) renderVbox();
    }
    $("ctimel").textContent = `At ${fmt(t, 1)} · frame ${f}`;
    updDpos();
  }
  if (loopOn && sel != null && !v.paused) {
    const s = M.stretches.find(x => x.k === sel);
    if (s && v.currentTime > (s.f1 + 1) / fps() + 0.5) v.currentTime = jumpT(s);
  }
}
function loopRAF() { tick(); requestAnimationFrame(loopRAF); }
requestAnimationFrame(loopRAF);
let rvfcGen = 0;                     // one chain of frame callbacks per loaded video
function armFrames() {
  if (!("requestVideoFrameCallback" in v)) return;
  const g = ++rvfcGen;
  const cb = (now, md) => { if (g !== rvfcGen) return; shownT = md.mediaTime; v.requestVideoFrameCallback(cb); };
  v.requestVideoFrameCallback(cb);
}
v.addEventListener("seeked", () => { shownT = v.currentTime; tick(true); });
v.addEventListener("loadedmetadata", () => { setMsg(""); v.playbackRate = v.defaultPlaybackRate = speed; armFrames(); tick(true); });
v.addEventListener("waiting", () => setMsg("Loading…"));
v.addEventListener("playing", () => setMsg(""));
v.addEventListener("canplay", () => setMsg(""));
v.addEventListener("error", () => { if (v.getAttribute("src")) setMsg("The video did not load. Check the connection, or open the video link below."); });
v.addEventListener("play", () => { v.playbackRate = speed; playIcon(); });
v.addEventListener("pause", playIcon);
v.addEventListener("ratechange", () => { if (Math.abs(v.playbackRate - speed) > 1e-6 && v.playbackRate > 0) { /* keep ours */ v.playbackRate = speed; } });
function playIcon() {
  $("ico").innerHTML = v.paused ? '<path d="M5 3l12 7-12 7z"/>' : '<path d="M4 3h4v14H4zM12 3h4v14h-4z"/>';
  $("play").setAttribute("aria-label", v.paused ? "Play" : "Pause");
}

// ---- transport ----
function playPause() { if (v.paused) v.play().catch(() => setMsg("Tap play again to start the video.")); else v.pause(); }
function seekTo(t) { t = Math.min(Math.max(0, t), Math.max(0, dur() - 0.5 / fps())); v.currentTime = t; shownT = t; tick(true); }
function seekBy(d) { seekTo(v.currentTime + d); }
function stepFrame(d) { v.pause(); const f = frameOf(curT()); seekTo(tOf(Math.min(M.frames - 1, Math.max(0, f + d)))); }
$("play").onclick = playPause;
$("b5").onclick = () => seekBy(-5); $("b1").onclick = () => seekBy(-1);
$("f5").onclick = () => seekBy(5); $("f1").onclick = () => seekBy(1);
$("bf").onclick = () => stepFrame(-1); $("ff").onclick = () => stepFrame(1);
$("spd").insertAdjacentHTML("beforeend", SPEEDS.map(s => `<button data-s="${s}" aria-pressed="${s === speed}">${s}×</button>`).join(""));
$("spd").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; setSpeed(+b.dataset.s); });
function setSpeed(s) {
  speed = s; prefs.set("speed", s); v.defaultPlaybackRate = s; v.playbackRate = s;
  for (const b of $("spd").querySelectorAll("button")) b.setAttribute("aria-pressed", String(+b.dataset.s === s));
}

// ---- disagreements ----
function near(s) { const t = v.currentTime; return t >= jumpT(s) - 0.3 && t <= (s.f1 + 1) / fps() + 1; }
function goStretch(k, play = true) {
  const s = M.stretches.find(x => x.k === k); if (!s) return;
  sel = k; seekTo(jumpT(s));
  renderMarks(); markSel(); renderVbox(); renderCStr(true);
  if (play) v.play().catch(() => {});
}
function stepStretch(d) {
  const st = M.stretches; if (!st.length) { toast("No disagreements in this match"); return; }
  const cur = sel != null ? st.find(s => s.k === sel) : null;
  let i;
  if (cur && near(cur)) i = st.indexOf(cur) + d;
  else if (d > 0) i = st.findIndex(s => jumpT(s) > v.currentTime + 0.05);
  else { i = -1; st.forEach((s, j) => { if (jumpT(s) < v.currentTime - 0.5) i = j; }); }
  if (i < 0 || i >= st.length) { toast(d > 0 ? "No later disagreement" : "No earlier disagreement"); return; }
  goStretch(st[i].k);
}
function updDpos() {
  const n = M.stretches.length;
  $("dpos").textContent = n ? (sel != null ? `#${sel} of ${n}` : `${n} listed`) : "none";
  $("prevD").disabled = $("nextD").disabled = !n; $("loop").disabled = !n;
}
$("prevD").onclick = () => stepStretch(-1); $("nextD").onclick = () => stepStretch(1);
$("loop").onclick = () => {
  loopOn = !loopOn; $("loop").setAttribute("aria-pressed", String(loopOn));
  if (loopOn && sel == null) { const a = M.stretches.find(s => s.f0 <= lastF && lastF <= s.f1) || M.stretches.find(s => jumpT(s) > v.currentTime); if (a) goStretch(a.k); }
  toast(loopOn ? "Looping over the chosen stretch" : "Loop off");
};
function outcome(s) {
  return M.kind === "sim" ? `<span class="out ${esc(s.judged)}">${esc(TRUTH[s.judged] || "by truth: unknown")}</span>`
    : `<span class="out ${esc(s.judged)}">Claude check: ${esc(CHECK[s.judged] || "not judged")}${s.certainty && s.judged !== "cannot_tell" ? " (" + esc(s.certainty) + ")" : ""}</span>`;
}
function verdictOf(k) { return recs.find(r => r.kind === "verdict" && r.match_key === M.key && r.stretch === k); }
function renderStretches() {
  const st = M.stretches;
  $("lsth").textContent = st.length ? `Disagreements (${st.length})` : "Disagreements";
  if (!st.length) {
    $("stl").innerHTML = `<div class="empty">No disagreement listed in this match: the video's panel lists no stretch of half a second or more where the bumper reader and the visual matcher name a robot differently${M.diff_s > 0 ? ` (the panel's total is ${M.diff_s.toFixed(1)} robot-seconds, all in shorter moments)` : ""}.</div>`;
    return;
  }
  $("stl").innerHTML = `<ol class="st">` + st.map(s => {
    const vd = verdictOf(s.k), nc = recs.filter(r => r.kind === "comment" && r.match_key === M.key && r.stretch === s.k).length;
    return `<li data-k="${s.k}" tabindex="0" role="button" aria-label="Jump to disagreement ${s.k}">
      <div class="l1"><span class="k">#${s.k}</span><span>${fmt(s.f0 / fps())}</span><span class="muted">${s.s.toFixed(1)} s · frames ${s.f0}–${s.f1}</span>
        <span class="al ${esc(s.alliance)}">${esc(s.alliance)} ${esc(s.slot)}</span>
        ${vd ? `<span class="mine">you: ${esc(VWORD[vd.verdict] || vd.verdict)}</span>` : ""}${nc ? `<span class="mine">${nc} comment${nc > 1 ? "s" : ""}</span>` : ""}</div>
      <div class="l2">B <b>${esc(s.bt)}</b> | V <b>${esc(s.vt)}</b>${s.truth ? ` <span class="muted">truth ${esc(s.truth)}</span>` : ""} · ${outcome(s)}</div>
      ${s.note ? `<div class="note">${M.kind === "sim" ? "Claude note" : "Claude note"}: ${esc(s.note)}</div>` : ""}</li>`;
  }).join("") + `</ol>`;
  markSel(); lastAct = null;            // the next frame marks the stretches active now
}
function markSel() { for (const li of document.querySelectorAll("#stl li")) li.classList.toggle("sel", +li.dataset.k === sel); }
$("stl").addEventListener("click", e => { const li = e.target.closest("li[data-k]"); if (li) { goStretch(+li.dataset.k); $("player").scrollIntoView({ block: "start", behavior: "smooth" }); } });
$("stl").addEventListener("keydown", e => { const li = e.target.closest("li[data-k]"); if (li && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); goStretch(+li.dataset.k); } });
function renderVbox() {
  const box = $("vbox");
  const k = sel != null ? sel : (M.stretches.find(s => s.f0 <= lastF && lastF <= s.f1) || {}).k;
  const s = M.stretches.find(x => x.k === k);
  if (!s) { box.className = "vbox none"; box.innerHTML = `<p>${M.stretches.length ? "Pick a disagreement (Next, or the list) to give a verdict." : "No disagreement listed in this match."}</p>`; return; }
  const vd = verdictOf(s.k);
  box.className = "vbox";
  box.innerHTML = `<p><b>#${s.k}</b> ${esc(s.alliance)} ${esc(s.slot)}: B <b>${esc(s.bt)}</b> | V <b>${esc(s.vt)}</b> · ${s.s.toFixed(1)} s · ${outcome(s)}</p>
    <div class="vb" data-k="${s.k}">${VERDICTS.map(([id, w]) => `<button data-v="${id}" aria-pressed="${vd && vd.verdict === id ? "true" : "false"}">${w}</button>`).join("")}</div>`;
}
$("vbox").addEventListener("click", async e => {
  const b = e.target.closest("button[data-v]"); if (!b) return;
  const k = +b.closest(".vb").dataset.k, s = M.stretches.find(x => x.k === k), old = verdictOf(k);
  try {
    if (old && old.verdict === b.dataset.v) { await store.remove(old.id); recs = recs.filter(r => r.id !== old.id); toast("Verdict cleared"); }
    else {
      const now = new Date().toISOString();
      const rec = Object.assign(old ? { ...old } : { id: `verdict:${M.key}:${k}`, kind: "verdict", created: now, text: "" },
        baseRec(s), { verdict: b.dataset.v, updated: now, time_s: +(s.f0 / fps()).toFixed(3), frame: s.f0 });
      const saved = await store.save(rec); recs = recs.filter(r => r.id !== rec.id).concat([saved]); toast("Verdict saved: " + VWORD[rec.verdict]);
    }
  } catch (err) { toast(err.message || "Not saved"); }
  renderVbox(); renderStretches(); renderSummary(); buildList(); storeLine();
});
function baseRec(s) {
  return { match_key: M.key, video: M.video, stretch: s ? s.k : null,
    stretch_frames: s ? `${s.f0}-${s.f1}` : null, stretch_robot: s ? `${s.alliance} ${s.slot}: B ${s.bt} | V ${s.vt}` : null };
}

// ---- comments ----
function renderCStr(follow) {
  const c = $("cstr"), keep = c.value;
  c.innerHTML = `<option value="">Not tied to a disagreement</option>` + M.stretches.map(s => `<option value="${s.k}">#${s.k} ${esc(s.alliance)} ${esc(s.slot)}: B ${esc(s.bt)} | V ${esc(s.vt)}</option>`).join("");
  c.value = follow && sel != null && !editId ? String(sel) : (M.stretches.some(s => String(s.k) === keep) ? keep : "");
}
function renderComments() {
  const cs = recs.filter(r => r.kind === "comment" && r.match_key === M.key)
    .sort((a, b) => (a.time_s ?? 1e9) - (b.time_s ?? 1e9) || a.created.localeCompare(b.created));
  $("cl").innerHTML = cs.length ? cs.map(r => `<li data-id="${esc(r.id)}">
      <div class="meta">${r.time_s != null ? `<button data-go="t" aria-label="Jump to ${fmt(r.time_s, 1)}, frame ${esc(r.frame)}">${fmt(r.time_s, 1)} · frame ${esc(r.frame)}</button>` : ""}
        ${r.stretch != null ? `<button data-go="s" aria-label="Jump to disagreement ${esc(r.stretch)}">#${esc(r.stretch)}</button>` : ""}
        <span>${esc(new Date(r.updated || r.created).toLocaleString())}${r.updated && r.updated !== r.created ? " (edited)" : ""}</span></div>
      <div class="txt">${esc(r.text)}</div>
      <div class="act"><button data-act="edit">Edit</button><button data-act="del">Delete</button></div></li>`).join("")
    : `<li class="muted" style="border-style:dashed">No comments on this match yet.</li>`;
  storeLine();
}
function storeLine() {
  const n = recs.filter(r => r.kind === "comment").length, nv = recs.filter(r => r.kind === "verdict").length;
  $("store").textContent = `${n} comment${n === 1 ? "" : "s"} and ${nv} verdict${nv === 1 ? "" : "s"} over all matches, kept in ${store.name}.`;
}
$("csave").onclick = async () => {
  const text = $("ctext").value.trim(); if (!text) { toast("Write something first"); return; }
  if (text.length > API.MAX_TEXT) { $("cstate").textContent = `Too long: ${text.length.toLocaleString()} characters, the limit is ${API.MAX_TEXT.toLocaleString()}.`; return; }
  const now = new Date().toISOString(), k = $("cstr").value ? +$("cstr").value : null;
  const s = k != null ? M.stretches.find(x => x.k === k) : null;
  const old = editId ? recs.find(r => r.id === editId) : null;
  const f = frameOf(curT());
  const rec = Object.assign(old ? { ...old } : { id: "c_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 7), kind: "comment", created: now, verdict: null },
    baseRec(s), { text, updated: now });
  if ($("ctime").checked) { rec.time_s = +(f / fps()).toFixed(3); rec.frame = f; }
  else { rec.time_s = null; rec.frame = null; }
  $("cstate").textContent = "Saving…";
  try {
    const saved = await store.save(rec);
    recs = recs.filter(r => r.id !== rec.id).concat([saved]);
    $("ctext").value = ""; editId = null; $("ccancel").hidden = true; $("csave").textContent = "Save comment";
    $("cstate").textContent = ""; toast(store.mode === "server" && store.onDevice(rec.id) ? "Kept on this device: see the notice at the top" : old ? "Comment updated" : "Comment saved");
    ccount();
  } catch (err) { $("cstate").textContent = err.message || "Not saved"; return; }
  renderComments(); renderStretches(); renderSummary(); buildList();
};
function ccount() {
  const n = $("ctext").value.length, max = API.MAX_TEXT, el = $("ccount");
  el.textContent = n > max - 500 ? `${n.toLocaleString()} / ${max.toLocaleString()} characters${n > max ? ": too long, shorten it to save" : n === max ? ": the limit" : ""}` : "";
}
$("ctext").maxLength = API.MAX_TEXT;
$("ctext").addEventListener("input", ccount);
$("ccancel").onclick = () => { editId = null; $("ctext").value = ""; $("ccancel").hidden = true; $("csave").textContent = "Save comment"; };
$("cl").addEventListener("click", async e => {
  const li = e.target.closest("li[data-id]"); if (!li) return;
  const r = recs.find(x => x.id === li.dataset.id); if (!r) return;
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.go === "t") { seekTo(tOf(r.frame)); v.pause(); $("player").scrollIntoView({ block: "start", behavior: "smooth" }); }
  else if (b.dataset.go === "s") { goStretch(r.stretch); $("player").scrollIntoView({ block: "start", behavior: "smooth" }); }
  else if (b.dataset.act === "edit") {
    editId = r.id; $("ctext").value = r.text; $("ctime").checked = r.time_s != null;
    $("cstr").value = r.stretch != null ? String(r.stretch) : "";
    if (r.time_s != null) seekTo(tOf(r.frame));
    $("ccancel").hidden = false; $("csave").textContent = "Update comment"; $("ctext").focus(); ccount();
  } else if (b.dataset.act === "del") {
    if (b.dataset.armed !== "1") { b.dataset.armed = "1"; b.textContent = "Tap again to delete"; setTimeout(() => { if (b.isConnected) { b.dataset.armed = ""; b.textContent = "Delete"; } }, 3500); return; }
    try { await store.remove(r.id); recs = recs.filter(x => x.id !== r.id); toast("Comment deleted"); }
    catch (err) { toast(err.message || "Not deleted"); }
    renderComments(); renderStretches(); renderSummary(); buildList();
  }
});
function allText(all) {
  const by = new Map(); for (const r of all) { if (!by.has(r.match_key)) by.set(r.match_key, []); by.get(r.match_key).push(r); }
  const out = [`Bumper reader vs visual matcher: review comments (${new Date().toLocaleString()})`, ""];
  for (const m of DATA.matches) {
    const rs = by.get(m.key); if (!rs) continue; by.delete(m.key);
    out.push(`${m.key} · ${m.kind === "sim" ? "simulated" : "real"} · ${m.event}, ${m.label} · ${m.video}`);
    const fr = m.fps[0] / m.fps[1];
    for (const r of rs.filter(x => x.kind === "comment").sort((a, b) => (a.time_s ?? 1e9) - (b.time_s ?? 1e9)))
      out.push(`  - ${r.time_s != null ? `[${fmt(r.time_s, 1)}, frame ${r.frame}] ` : ""}${r.stretch != null ? `[#${r.stretch} ${r.stretch_robot || ""}] ` : ""}${r.text.replace(/\n/g, "\n    ")}`);
    const vs = rs.filter(x => x.kind === "verdict").sort((a, b) => a.stretch - b.stretch);
    if (vs.length) out.push("  Verdicts: " + vs.map(r => `#${r.stretch} ${VWORD[r.verdict] || r.verdict}`).join("; "));
    out.push("");
  }
  for (const [k, rs] of by) { out.push(`${k} (not in the current match list)`); for (const r of rs) out.push(`  - ${r.kind}: ${r.verdict || ""} ${r.text || ""}`); out.push(""); }
  return out.join("\n");
}
$("copy").onclick = async () => {
  const txt = allText(await store.exportAll().catch(() => recs));
  try { await navigator.clipboard.writeText(txt); toast("All comments copied"); $("copybox").hidden = true; }
  catch (e) {
    const box = $("copybox"); box.hidden = false; box.value = txt; box.focus(); box.select();
    let ok = false; try { ok = document.execCommand("copy"); } catch (e2) {}
    toast(ok ? "All comments copied" : "Select all and copy from the box below");
  }
};
$("dl").onclick = async () => {
  const all = await store.exportAll().catch(() => recs);
  const blob = new Blob([JSON.stringify({ exported: new Date().toISOString(), source: "bumper vs visual review page", records: all }, null, 2)], { type: "application/json" });
  const a = document.createElement("a"), d = new Date();
  a.href = URL.createObjectURL(blob); a.download = `review_comments_${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}.json`;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
};

// ---- zoom and pan (pinch, double-tap, wheel, drag) ----
const Z = { s: 1, x: 0, y: 0, bw: 0, bh: 0, ox: 0, oy: 0 };
function layout() {
  const W = stage.clientWidth, H = stage.clientHeight; if (!W || !H) return;
  const bw = Math.min(W, H * 16 / 9), bh = bw * 9 / 16;
  Z.bw = bw; Z.bh = bh; Z.ox = (W - bw) / 2; Z.oy = (H - bh) / 2;
  zoomer.style.width = bw + "px"; zoomer.style.height = bh + "px"; zoomer.style.left = Z.ox + "px"; zoomer.style.top = Z.oy + "px";
  applyZ();
}
function applyZ() {
  Z.s = Math.min(6, Math.max(1, Z.s));
  Z.x = Math.min(0, Math.max(Z.bw - Z.bw * Z.s, Z.x)); Z.y = Math.min(0, Math.max(Z.bh - Z.bh * Z.s, Z.y));
  if (Z.s === 1) { Z.x = 0; Z.y = 0; }
  zoomer.style.transform = `translate(${Z.x}px,${Z.y}px) scale(${Z.s})`;
  stage.classList.toggle("zoomed", Z.s > 1.001);
  $("zreset").hidden = Z.s <= 1.001; $("zreset").textContent = Z.s.toFixed(1) + "× ✕";
}
function zoomAt(ns, px, py) {   // px, py: point in stage coordinates that stays put
  const lx = px - Z.ox, ly = py - Z.oy, r = Math.min(6, Math.max(1, ns)) / Z.s;
  Z.x = lx - (lx - Z.x) * r; Z.y = ly - (ly - Z.y) * r; Z.s *= r; applyZ();
}
function resetZoom() { Z.s = 1; Z.x = 0; Z.y = 0; applyZ(); }
const ro = new ResizeObserver(layout); ro.observe(stage);
$("zreset").onclick = e => { e.stopPropagation(); resetZoom(); };
const sp = (e, t) => { const r = stage.getBoundingClientRect(); return [t.clientX - r.left, t.clientY - r.top]; };
let G = null, lastTap = null;
stage.addEventListener("touchstart", e => {
  if (e.target.closest(".badge")) return;
  if (e.touches.length === 2) {
    const [a, b] = [sp(e, e.touches[0]), sp(e, e.touches[1])];
    G = { pinch: true, d0: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, s0: Z.s, x0: Z.x, y0: Z.y, c0: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] };
    e.preventDefault();
  } else if (e.touches.length === 1) {
    const p = sp(e, e.touches[0]);
    G = { pinch: false, p0: p, x0: Z.x, y0: Z.y, t0: Date.now(), moved: false };
  }
}, { passive: false });
stage.addEventListener("touchmove", e => {
  if (!G) return;
  if (G.pinch && e.touches.length >= 2) {
    e.preventDefault();
    const [a, b] = [sp(e, e.touches[0]), sp(e, e.touches[1])];
    const d = Math.hypot(a[0] - b[0], a[1] - b[1]), c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const ns = Math.min(6, Math.max(1, G.s0 * d / G.d0)), r = ns / G.s0;
    const lx = G.c0[0] - Z.ox, ly = G.c0[1] - Z.oy;
    Z.s = ns; Z.x = lx - (lx - G.x0) * r + (c[0] - G.c0[0]); Z.y = ly - (ly - G.y0) * r + (c[1] - G.c0[1]); applyZ();
  } else if (!G.pinch && e.touches.length === 1) {
    const p = sp(e, e.touches[0]), dx = p[0] - G.p0[0], dy = p[1] - G.p0[1];
    if (Math.hypot(dx, dy) > 8) G.moved = true;
    if (Z.s > 1.001) { e.preventDefault(); Z.x = G.x0 + dx; Z.y = G.y0 + dy; applyZ(); }
  }
}, { passive: false });
stage.addEventListener("touchend", e => {
  if (!G) return;
  if (G.pinch) { if (e.touches.length === 0) G = null; return; }
  const quick = Date.now() - G.t0 < 300 && !G.moved;
  if (quick) {
    const p = G.p0, now = Date.now();
    if (lastTap && now - lastTap.t < 320 && Math.hypot(p[0] - lastTap.p[0], p[1] - lastTap.p[1]) < 40) {
      e.preventDefault(); lastTap = null;
      if (Z.s > 1.001) resetZoom(); else zoomAt(3, p[0], p[1]);
    } else lastTap = { t: now, p };
  }
  G = null;
}, { passive: false });
stage.addEventListener("gesturestart", e => e.preventDefault());   // Safari's own pinch on this element
stage.addEventListener("wheel", e => { e.preventDefault(); const p = sp(e, e); zoomAt(Z.s * Math.exp(-e.deltaY * 0.0025), p[0], p[1]); }, { passive: false });
stage.addEventListener("dblclick", e => { if (e.target.closest(".badge")) return; const p = sp(e, e); if (Z.s > 1.001) resetZoom(); else zoomAt(3, p[0], p[1]); });
let MD = null;
stage.addEventListener("pointerdown", e => { if (e.pointerType !== "mouse" || Z.s <= 1.001 || e.target.closest(".badge")) return; MD = { x: e.clientX, y: e.clientY, x0: Z.x, y0: Z.y }; stage.setPointerCapture(e.pointerId); });
stage.addEventListener("pointermove", e => { if (!MD) return; Z.x = MD.x0 + e.clientX - MD.x; Z.y = MD.y0 + e.clientY - MD.y; applyZ(); });
stage.addEventListener("pointerup", () => { MD = null; });

// ---- big view ----
$("big").onclick = async e => {
  e.stopPropagation();
  const p = $("player");
  if (document.fullscreenElement) { await document.exitFullscreen().catch(() => {}); return; }
  if (document.body.classList.contains("big")) { document.body.classList.remove("big"); $("big").textContent = "Full"; layout(); return; }
  if (p.requestFullscreen && document.fullscreenEnabled) {
    // some browsers never answer the request: wait at most 0.7 s
    try { await Promise.race([p.requestFullscreen({ navigationUI: "hide" }), new Promise(r => setTimeout(r, 700))]); } catch (err) {}
    if (document.fullscreenElement) return;          // else the browser said no: use the full-window view
  }
  document.body.classList.add("big"); $("big").textContent = "Close"; layout();
};
document.addEventListener("fullscreenchange", () => { $("big").textContent = document.fullscreenElement ? "Close" : "Full"; setTimeout(layout, 50); });

// ---- swipe between matches (not on the time bar, not while zoomed in, not in fields) ----
let SW = null;
document.addEventListener("touchstart", e => {
  if (e.touches.length !== 1) { SW = null; return; }
  const t = e.target;
  if (t.closest("[data-noswipe],input,textarea,select,.badge") || (t.closest("#stage") && Z.s > 1.001) || document.body.classList.contains("big") || document.fullscreenElement) { SW = null; return; }
  SW = { x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now() };
}, { passive: true });
document.addEventListener("touchmove", e => { if (SW && e.touches.length > 1) SW = null; }, { passive: true });
document.addEventListener("touchend", e => {
  if (!SW) return;
  const c = e.changedTouches[0], dx = c.clientX - SW.x, dy = c.clientY - SW.y, dt = Date.now() - SW.t; SW = null;
  if (Math.abs(dx) > 70 && Math.abs(dx) > 2 * Math.abs(dy) && dt < 800 && Z.s <= 1.001) stepMatch(dx < 0 ? 1 : -1);
}, { passive: true });

// ---- keys (desktop) ----
document.addEventListener("keydown", e => {
  if (e.target.closest("input,textarea,select") || e.metaKey || e.ctrlKey || e.altKey || !M) return;
  const k = e.key;
  if (k === " " && !e.target.closest("button")) { e.preventDefault(); playPause(); }
  else if (k === ",") stepFrame(-1); else if (k === ".") stepFrame(1);
  else if (k === "ArrowLeft" && !e.target.closest("#bar")) { e.preventDefault(); seekBy(e.shiftKey ? -5 : -1); }
  else if (k === "ArrowRight" && !e.target.closest("#bar")) { e.preventDefault(); seekBy(e.shiftKey ? 5 : 1); }
  else if (k === "n") stepStretch(1); else if (k === "p") stepStretch(-1);
  else if (k === "[") stepMatch(-1); else if (k === "]") stepMatch(1);
  else if (k === "l") $("loop").click(); else if (k === "0") resetZoom();
  else if (k === "Escape" && document.body.classList.contains("big")) $("big").click();
});

// ---- navigation wiring ----
for (const [id, d] of [["prevM", -1], ["prevM2", -1], ["nextM", 1], ["nextM2", 1]]) $(id).onclick = () => stepMatch(d);
$("pick").onchange = () => openMatch(DATA.matches.find(m => m.key === $("pick").value));
for (const id of ["sort", "kindf", "uncom"]) $(id).onchange = () => {
  prefs.set("filters", { sort: $("sort").value, kind: $("kindf").value, unc: $("uncom").checked }); buildList();
};
addEventListener("hashchange", () => {
  if (/^#k=/.test(location.hash)) { location.reload(); return; } const m = DATA && DATA.matches.find(x => "#" + x.key === location.hash); if (m && m !== M) openMatch(m, true); });

// ---- start ----
(async () => {
  const f = prefs.get("filters", null);
  if (f) { $("sort").value = f.sort || "event"; $("kindf").value = f.kind || "all"; $("uncom").checked = !!f.unc; }
  try { DATA = await (await fetch(SETTINGS.data, { cache: "no-cache" })).json(); }
  catch (e) { $("ttl").textContent = "Could not load the match list (data.json)"; return; }
  try { recs = await store.list(); } catch (e) { recs = []; toast("Comments could not be loaded: " + (e.message || e)); }
  showNotice();
  const want = location.hash.slice(1) || prefs.get("last", "");
  buildList();
  openMatch(DATA.matches.find(m => m.key === want) || list[0] || DATA.matches[0], !location.hash);
  layout(); playIcon();
})();
}
