// Landing page (index.html, the site's front door; the app is app.html). Everything here is optional: the page
// reads fine if any request fails.
//  1. The flat field in the hero: one published match replayed from img/landing/hero-match.json (written by
//     dashboard/landing_hero.py from that match's exported tracks; nothing here is made up). It is on screen first.
//  2. The 3D replay of the same match, the component the match page embeds (js/replay3d/, never edited here),
//     loaded after the page has painted and swapped in over the flat field at the same moment of the match. It is
//     skipped (the flat field stays) without WebGL 2, with reduced motion or data saver on, or on any error.
//     Its only outside request is the one pinned three.js file the match page already loads.
//  3. The counts, the event list and the team finder, from the site's own data/index.json.
// Speeds are shown in ft/s; the data files are in metres.

const APP = "app.html"; // where the app lives, relative to this page
const HERO_URL = "img/landing/hero-match.json";
const INDEX_URL = "data/index.json";
const SPEED = 4; // match seconds per second of replay (the caption in index.html says so)
const TRAIL_S = 8; // seconds of path kept behind each robot
const FT_PER_M = 3.28084;
const $ = (id) => document.getElementById(id);
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

// ------------------------------------------------------------------------------------------------ hero field
const RED = "#e12828", BLUE = "#1969e1", FUEL = "#ffe100", TAPE = "#e8e8ea";

function shapePath(ctx, shape, x, y, r) {
  ctx.beginPath();
  if (shape === "square") ctx.rect(x - r * 0.9, y - r * 0.9, r * 1.8, r * 1.8);
  else if (shape === "triangle") {
    ctx.moveTo(x, y - r * 1.15); ctx.lineTo(x + r * 1.05, y + r * 0.8); ctx.lineTo(x - r * 1.05, y + r * 0.8); ctx.closePath();
  } else ctx.arc(x, y, r, 0, Math.PI * 2);
}

function shapeSvg(shape, color) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 14 14");
  svg.setAttribute("aria-hidden", "true");
  const el = document.createElementNS(NS, shape === "square" ? "rect" : shape === "triangle" ? "path" : "circle");
  if (shape === "square") { el.setAttribute("x", "1.5"); el.setAttribute("y", "1.5"); el.setAttribute("width", "11"); el.setAttribute("height", "11"); }
  else if (shape === "triangle") el.setAttribute("d", "M7 1 13.5 12.5H.5Z");
  else { el.setAttribute("cx", "7"); el.setAttribute("cy", "7"); el.setAttribute("r", "6"); }
  el.setAttribute("fill", color);
  svg.appendChild(el);
  return svg;
}

// last keyframe [frame, value] at or before f
function keyAt(rows, f) {
  let lo = 0, hi = rows.length - 1, out = rows.length ? rows[0][1] : null;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (rows[mid][0] <= f) { out = rows[mid][1]; lo = mid + 1; } else hi = mid - 1;
  }
  return out;
}

function startHero(hero) {
  const canvas = $("field"), board = $("stage"), LOW = 36; // px kept clear at the bottom for the score strip
  const F = hero.field, L = F.length, W = F.width, MARGIN = 0.35;
  const slots = Object.keys(hero.tracks);
  const nSamples = hero.tracks[slots[0]].x.length;
  const lastT = (nSamples - 1) * hero.step; // in frames after f0
  const launches = hero.launches.map(([f, slot, hub]) => ({ t: f - hero.f0, slot, hub })).sort((a, b) => a.t - b.t);
  const state = { t: 0, playing: false, visible: true, selected: null, fullTrail: false, hold: 0, last: 0, raf: 0, shown: {}, r3: null };
  const matchStart = hero.events.match_start ?? hero.f0;
  const toSec = (t) => (hero.f0 + t - matchStart) / hero.fps; // the 3D replay counts seconds from the match start
  const fromSec = (sec) => Math.max(0, Math.min(lastT, matchStart + sec * hero.fps - hero.f0));
  let ctx = null, cw = 0, ch = 0, s = 1, ox = 0, oy = 0;

  const px = (x, y) => [ox + (L + MARGIN - x) * s, oy + (y + MARGIN) * s]; // red end on the left, as the camera sees it

  function fit() {
    const r = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(r.width * dpr)), h = Math.max(1, Math.round(r.height * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cw = r.width; ch = r.height;
    s = Math.min(cw / (L + 2 * MARGIN), (ch - LOW) / (W + 2 * MARGIN));
    ox = (cw - (L + 2 * MARGIN) * s) / 2; oy = (ch - LOW - (W + 2 * MARGIN) * s) / 2;
  }

  // position (metres), speed and status of one robot at time t (frames after f0), interpolated between samples
  function at(tr, t) {
    const q = Math.max(0, Math.min(nSamples - 1, t / hero.step));
    const i = Math.min(nSamples - 2, Math.floor(q)), k = q - i;
    const x0 = tr.x[i], x1 = tr.x[i + 1], y0 = tr.y[i], y1 = tr.y[i + 1];
    if (x0 == null || x1 == null) return null;
    return { x: (x0 + (x1 - x0) * k) / 100, y: (y0 + (y1 - y0) * k) / 100, sp: tr.sp[i], est: tr.status[i] === "c" };
  }

  function rectM(x0, y0, x1, y1) {
    const [a, b] = px(x0, y0), [c, d] = px(x1, y1);
    return [Math.min(a, c), Math.min(b, d), Math.abs(c - a), Math.abs(d - b)];
  }
  function polyM(pts) {
    ctx.beginPath();
    pts.forEach(([x, y], i) => { const [a, b] = px(x, y); if (i) ctx.lineTo(a, b); else ctx.moveTo(a, b); });
    ctx.closePath();
  }
  function vline(x, color, width, dash) {
    const [a, b] = px(x, 0), [, d] = px(x, W);
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.setLineDash(dash || []);
    ctx.beginPath(); ctx.moveTo(a, b); ctx.lineTo(a, d); ctx.stroke(); ctx.setLineDash([]);
  }

  function drawField() {
    ctx.clearRect(0, 0, cw, ch);
    ctx.fillStyle = "#24272c"; ctx.fillRect(...rectM(0, 0, L, W)); // carpet
    const zb = F.zone_bounds;
    ctx.fillStyle = "rgba(25,105,225,0.20)"; ctx.fillRect(...rectM(0, 0, zb.blue_alliance_zone[1], W));
    ctx.fillStyle = "rgba(225,40,40,0.17)"; ctx.fillRect(...rectM(zb.red_alliance_zone[0], 0, L, W));
    vline(zb.blue_alliance_zone[1], "rgba(141,184,255,0.5)", 1, [4, 4]);
    vline(zb.neutral_zone[0], "rgba(141,184,255,0.5)", 1, [4, 4]);
    vline(zb.neutral_zone[1], "rgba(255,138,132,0.5)", 1, [4, 4]);
    vline(zb.red_alliance_zone[0], "rgba(255,138,132,0.5)", 1, [4, 4]);
    vline(F.center_x, "rgba(232,232,234,0.55)", 1);
    for (const e of F.elements) {
      const c = e.alliance === "blue" ? BLUE : RED;
      polyM(e.poly);
      ctx.lineWidth = 1;
      if (e.kind === "hub") { ctx.fillStyle = c; ctx.fill(); ctx.strokeStyle = "rgba(255,255,255,0.75)"; ctx.stroke(); }
      else if (e.kind === "bump") { ctx.globalAlpha = 0.42; ctx.fillStyle = c; ctx.fill(); ctx.globalAlpha = 1; }
      else if (e.kind === "trench") { ctx.fillStyle = "#15171a"; ctx.fill(); ctx.strokeStyle = "#4a4f58"; ctx.stroke(); }
      else { ctx.globalAlpha = 0.8; ctx.strokeStyle = c; ctx.stroke(); ctx.globalAlpha = 1; }
    }
    ctx.strokeStyle = "rgba(232,232,234,0.7)"; ctx.lineWidth = 1.25; ctx.strokeRect(...rectM(0, 0, L, W));
    vline(0, BLUE, Math.max(3, s * 0.14));
    vline(L, RED, Math.max(3, s * 0.14));
  }

  function drawTrail(tr, color, from, to, alphaMax) {
    // one short stroke per sample so the trail can fade and switch to dashes where the position was estimated
    const i0 = Math.max(0, Math.ceil(from / hero.step)), i1 = Math.min(nSamples - 1, Math.floor(to / hero.step));
    if (i1 < i0) return;
    const fade = !state.fullTrail && state.selected == null;
    ctx.strokeStyle = color; ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.lineWidth = Math.max(1.6, s * 0.11);
    let prev = null;
    for (let i = i0; i <= i1 + 1; i++) {
      let p;
      if (i <= i1) { if (tr.x[i] == null) { prev = null; continue; } p = px(tr.x[i] / 100, tr.y[i] / 100); }
      else { const now = at(tr, to); if (!now) break; p = px(now.x, now.y); }
      if (prev) {
        const est = tr.status[Math.min(i, i1)] === "c";
        const age = fade ? (to - Math.min(i, i1) * hero.step) / Math.max(1, to - from) : 0;
        ctx.globalAlpha = alphaMax * (est ? 0.6 : 1) * (1 - 0.85 * Math.max(0, Math.min(1, age)));
        ctx.setLineDash(est ? [3, 4] : []);
        ctx.beginPath(); ctx.moveTo(prev[0], prev[1]); ctx.lineTo(p[0], p[1]); ctx.stroke();
      }
      prev = p;
    }
    ctx.setLineDash([]); ctx.globalAlpha = 1;
  }

  function draw() {
    if (!ctx) fit();
    drawField();
    const t = state.t, trailFrames = TRAIL_S * hero.fps;
    const r = Math.max(5, s * 0.36), labels = cw >= 620;
    for (const slot of slots) {
      const tr = hero.tracks[slot], sel = state.selected === slot, dim = state.selected != null && !sel;
      const whole = state.fullTrail || sel;
      drawTrail(tr, F.slot_color[slot], whole ? 0 : t - trailFrames, t, dim ? 0.25 : 0.95);
    }
    // launches: a ball leaves the robot toward its own hub (or a ring when the target is not the hub)
    const flight = 0.4 * SPEED * hero.fps; // frames of match time the mark stays on screen (0.4 s of replay)
    ctx.fillStyle = FUEL; ctx.strokeStyle = FUEL;
    for (const ln of launches) {
      const age = t - ln.t;
      if (age < 0) break;
      if (age > flight) continue;
      const tr = hero.tracks[ln.slot], p = tr && at(tr, ln.t);
      if (!p) continue;
      const k = age / flight, [ax, ay] = px(p.x, p.y);
      if (state.selected != null && state.selected !== ln.slot) ctx.globalAlpha = 0.3;
      if (ln.hub) {
        const [hx, hy] = px(...F.hub[tr.alliance]);
        ctx.beginPath(); ctx.arc(ax + (hx - ax) * k, ay + (hy - ay) * k - Math.sin(k * Math.PI) * s * 0.5, Math.max(2, s * 0.1), 0, Math.PI * 2); ctx.fill();
      } else {
        ctx.globalAlpha *= 1 - k; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(ax, ay, r * (1.2 + k), 0, Math.PI * 2); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `700 ${Math.round(Math.max(10, Math.min(13, s * 0.3)))}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`;
    for (const slot of slots) {
      const tr = hero.tracks[slot], p = at(tr, t);
      if (!p) continue;
      const [x, y] = px(p.x, p.y), color = F.slot_color[slot], dim = state.selected != null && state.selected !== slot;
      ctx.globalAlpha = dim ? 0.4 : 1;
      shapePath(ctx, F.shapes[slot[1]] || "circle", x, y, r);
      if (p.est) { // hidden robot: hollow dashed marker, as on the site's map
        ctx.fillStyle = "#17191c"; ctx.fill();
        ctx.setLineDash([3, 3]); ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.stroke(); ctx.setLineDash([]);
      } else {
        ctx.fillStyle = color; ctx.fill();
        ctx.strokeStyle = "rgba(0,0,0,0.65)"; ctx.lineWidth = 1.25; ctx.stroke();
      }
      if (labels) {
        const text = tr.team, tw = ctx.measureText(text).width + 10, ty = y - r - 12 < 4 ? y + r + 12 : y - r - 12;
        ctx.fillStyle = "rgba(18,19,22,0.82)";
        ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x - tw / 2, ty - 9, tw, 18, 4) : ctx.rect(x - tw / 2, ty - 9, tw, 18); ctx.fill();
        ctx.fillStyle = TAPE; ctx.fillText(text, x, ty + 0.5);
      }
      ctx.globalAlpha = 1;
    }
    strip();
  }

  // score strip and the "following" line: touch the DOM only when a value changes
  function put(id, text) { if (state.shown[id] !== text) { state.shown[id] = text; $(id).textContent = text; } }
  function strip() {
    const f = hero.f0 + state.t, ov = hero.overlay;
    const secs = Math.max(0, keyAt(ov.timer_s, f) ?? 0);
    put("clock", `${Math.floor(secs / 60)}:${String(Math.floor(secs % 60)).padStart(2, "0")}`);
    put("redScore", String(keyAt(ov.red_score, f) ?? 0));
    put("blueScore", String(keyAt(ov.blue_score, f) ?? 0));
    const ph = keyAt(ov.phase, f);
    put("phase", ph === "auto" ? "Auto" : ph === "post" ? "Final" : ph === "pre" ? "" : "Teleop");
    if (state.selected) {
      const tr = hero.tracks[state.selected], p = at(tr, Math.floor(state.t / 15) * 15); // refreshed twice a match second
      const sp = p && p.sp != null ? `${(p.sp * FT_PER_M).toFixed(1)} ft/s` : "no position";
      put("live", `Team ${tr.team}, ${tr.alliance} alliance: ${sp}${p && p.est ? ", position estimated (robot hidden)" : ""}`);
    }
  }

  function frame(now) {
    state.raf = 0;
    const dt = Math.min(0.1, (now - state.last) / 1000);
    state.last = now;
    if (state.hold > 0) { state.hold -= dt; if (state.hold <= 0) state.t = 0; }
    else {
      state.t += dt * SPEED * hero.fps;
      if (state.t >= lastT) { state.t = lastT; state.hold = 2.5; } // rest on the final score, then start again
    }
    draw();
    schedule();
  }
  function schedule() {
    if (state.r3) { // the 3D replay keeps its own time; it is only told to stop while nobody can see it
      const on = state.playing && state.visible && !document.hidden && state.hold <= 0;
      if (on !== state.r3.isPlaying()) { if (on) state.r3.play(); else state.r3.pause(); }
      return;
    }
    if (state.playing && state.visible && !document.hidden && !state.raf) {
      state.last = performance.now();
      state.raf = requestAnimationFrame(frame);
    }
  }
  function setPlaying(on) {
    state.playing = on;
    if (on) state.fullTrail = false;
    const b = $("pauseBtn");
    b.textContent = on ? "Pause" : "Play";
    b.setAttribute("aria-pressed", String(!on));
    schedule();
  }

  // robot chips
  const chips = $("chips");
  for (const slot of slots) {
    const tr = hero.tracks[slot], b = document.createElement("button");
    b.type = "button"; b.className = "chip"; b.dataset.slot = slot;
    b.setAttribute("aria-pressed", "false");
    b.setAttribute("aria-label", `Follow team ${tr.team}, ${tr.alliance} alliance`);
    b.append(shapeSvg(F.shapes[slot[1]] || "circle", F.slot_color[slot]), document.createTextNode(tr.team));
    chips.appendChild(b);
  }
  function setSelected(slot, fromReplay) {
    state.selected = slots.includes(slot) ? slot : null;
    for (const c of chips.children) c.setAttribute("aria-pressed", String(c.dataset.slot === state.selected));
    $("live").hidden = state.selected == null;
    if (state.r3) { if (!fromReplay) state.r3.select(state.selected); strip(); } else draw();
  }
  chips.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (b) setSelected(state.selected === b.dataset.slot ? null : b.dataset.slot, false);
  });
  $("pauseBtn").addEventListener("click", () => setPlaying(!state.playing));

  // caption and the link to this match come from the file, so a regenerated file keeps them right
  const label = String(hero.label || "").replace(/^Qual /, "Qualification ");
  const event = String(hero.event || "").replace(/^FIRST /, "").replace(" - ", ", ");
  if (label && event) $("matchName").textContent = `${label}, ${event}`;
  for (const a of document.querySelectorAll("[data-match-link]")) a.href = `${APP}#/match/${encodeURIComponent(hero.match)}/play`;

  new ResizeObserver(() => { if (!state.r3) { fit(); draw(); } }).observe(canvas);
  if ("IntersectionObserver" in window) {
    new IntersectionObserver((es) => { state.visible = es[0].isIntersecting; schedule(); }, { threshold: 0.05 }).observe(board);
  }
  document.addEventListener("visibilitychange", schedule);

  fit();
  if (reducedMotion.matches) { // no motion unless asked: show the autonomous period as a still, paths drawn in full
    state.t = Math.max(0, Math.min(lastT, hero.events.auto_end - hero.f0 - 2)); // the last moment of auto
    state.fullTrail = true;
    setPlaying(false);
    draw();
  } else setPlaying(true);

  // ---- hand-over to the 3D replay (start3d below): same moment of the match, same chips, same Pause button
  return {
    hero, seconds: () => toSec(state.t), selected: () => state.selected, playing: () => state.playing,
    adopt(handle) {
      state.r3 = handle;
      if (state.raf) { cancelAnimationFrame(state.raf); state.raf = 0; }
      state.hold = 0;
      $("hero").classList.add("is-3d");
      schedule();
    },
    // from the replay: its time (at most every 100 ms while playing), and what was changed inside it
    onTime(sec, st) {
      state.t = fromSec(sec);
      strip();
      if (st && !st.playing && state.playing && state.hold <= 0 && sec >= state.r3.range.end - 0.2) {
        state.hold = 1; // the match is over: rest on the final score, then start again
        setTimeout(() => { state.hold = 0; if (state.r3) { state.r3.seek(0); schedule(); } }, 2500);
      }
    },
    onSelect(slot) { setSelected(slot, true); },
    onState(st) { // paused or started from the replay's own controls (they show in full screen)
      if (!st || state.hold > 0 || !state.visible || document.hidden) return;
      if (st.playing !== state.playing && !(state.r3 && state.r3.getTime() >= state.r3.range.end - 0.2)) setPlaying(st.playing);
    },
  };
}

// ------------------------------------------------------------------------------------------------ hero in 3D
function webgl2() {
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    if (!gl) return false;
    const lose = gl.getExtension("WEBGL_lose_context");
    if (lose) lose.loseContext();
    return true;
  } catch { return false; }
}

// The broadcast angle, framed for this page: the replay's own "broadcast" preset keeps room for its control bar, which
// is hidden here, so the field would sit high with an empty band under it. Same direction and tilt, aimed a little
// further across the field and a little closer. [target x, y, z, distance, turn, tilt] in field metres and radians.
function heroLook(field, box) {
  const asp = Math.min(1.9, (box.clientWidth || 16) / (box.clientHeight || 9)); // a very wide box: keep the far rail in view
  const across = Math.tan((20 * Math.PI) / 180) * asp; // half the view's width per metre of distance (40 degree lens)
  const r = Math.min(42, Math.max(9, ((field.length / 2 + 0.8) / across) * LOOK.fill));
  return [field.length / 2, field.width / 2 + LOOK.dy, 0, r, Math.PI / 2, LOOK.tilt];
}
const LOOK = { fill: 0.92, dy: -1.1, tilt: 0.98 };

async function start3d(flat, index) {
  const hero = flat.hero, root = $("view3d");
  const conn = navigator.connection;
  if (reducedMotion.matches || (conn && conn.saveData) || !webgl2()) return;
  const entry = (index.matches || []).find((m) => m.id === hero.match);
  if (!entry) return; // the featured match is not on this site: nothing to replay
  const v = (ver) => (ver ? `?v=${encodeURIComponent(ver)}` : "");
  const base = `data/${encodeURIComponent(hero.match)}`; // the same addresses the match page asks for, so they are cached for it
  const types = index.team_types && index.team_types.file ? `data/${index.team_types.file}${v(index.team_types.version)}` : undefined;
  const t0 = performance.now();
  let live = false; // true once the replay is on screen
  try {
    const mod = await import("./replay3d/replay.js");
    const handle = await mod.mount(root, {
      matchId: hero.match,
      siteData: { frames: `${base}/frames.json${v(entry.exported_at)}`, meta: `${base}/meta.json${v(entry.exported_at)}` },
      field: "data/field.json",
      teamTypes: types,
      autoplay: false, rate: SPEED, camera: "broadcast", look: heroLook(hero.field, root), keyboard: "none", touch: "auto",
      // the page has its own score strip, team chips and Pause button; the replay's own controls show in full screen
      ui: { scoreBar: "fullscreen", timeline: "fullscreen", chips: "fullscreen", camera: "fullscreen", labels: "fullscreen" },
      onTime: (sec, st) => { if (live) flat.onTime(sec, st); },
      onSelect: (slot) => { if (live) flat.onSelect(slot); },
      onState: (st) => { if (live) flat.onState(st); },
    });
    const level = handle.status && handle.status.level;
    if (level === "none" || (level === undefined && !handle.status.ok)) { handle.destroy(); root.textContent = ""; return; }
    // let the replay draw before it is shown, then take over from the flat field at the moment it has reached
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    handle.seek(flat.seconds());
    if (flat.selected()) handle.select(flat.selected());
    live = true;
    flat.adopt(handle);
    console.debug(`landing: 3D replay on screen ${Math.round(performance.now() - t0)} ms after it was asked for`);
  } catch (e) {
    root.textContent = ""; // the flat field simply stays
    console.debug("landing: 3D replay not started, the flat field stays", e);
  }
}

// ------------------------------------------------------------------------------------------------ site numbers
function eventName(ev) {
  const name = String(ev.name || ""), short = String(ev.short_name || "");
  if (/championship/i.test(name) || !short) return name.replace(/^FIRST /, "").replace(" - ", ", ") || short;
  return short;
}
function eventDates(ev) {
  if (!ev.start_date) return "";
  const d = new Date(`${ev.start_date}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("en-CA", { month: "short", day: "numeric", timeZone: "UTC" });
}

function fillSite(index) {
  const matches = Array.isArray(index.matches) ? index.matches : [];
  const teams = index.teams && typeof index.teams === "object" ? Object.keys(index.teams) : [];
  const perEvent = new Map();
  for (const m of matches) if (m.event_key) perEvent.set(m.event_key, (perEvent.get(m.event_key) || 0) + 1);
  const events = Object.entries(index.events || {}).filter(([key]) => perEvent.has(key));
  const n = (v) => v.toLocaleString("en-CA");
  if (matches.length) $("nMatches").textContent = n(matches.length);
  if (teams.length) $("nTeams").textContent = n(teams.length);
  if (events.length) {
    $("nEvents").textContent = n(events.length);
    if (!events.every(([key]) => /^\d{4}on/.test(key))) $("region").textContent = ""; // say "Ontario" only while it is true
    events.sort((a, b) => String(a[1].start_date || "").localeCompare(String(b[1].start_date || "")) || a[0].localeCompare(b[0]));
    const list = $("eventList");
    list.textContent = "";
    for (const [key, ev] of events) {
      const li = document.createElement("li"), a = document.createElement("a");
      a.href = `${APP}#/event/${encodeURIComponent(key)}`;
      const span = (cls, text) => { const el = document.createElement("span"); el.className = cls; el.textContent = text; return el; };
      const count = perEvent.get(key);
      a.append(span("ev-date", eventDates(ev)), span("ev-name", eventName(ev)), span("ev-n", `${n(count)} ${count === 1 ? "match" : "matches"}`));
      li.appendChild(a); list.appendChild(li);
    }
  }
  return new Set(teams);
}

function teamFinder(getTeams) {
  const input = $("teamNo"), msg = $("teamMsg");
  const go = () => {
    const raw = input.value.trim();
    if (!/^\d{1,5}$/.test(raw)) { msg.textContent = "Type a team number, for example 610."; input.focus(); return; }
    const team = String(Number(raw)), known = getTeams();
    if (known && !known.has(team)) {
      msg.textContent = `No tracked matches for team ${team} yet. The team list shows who is on the site.`;
      return;
    }
    msg.textContent = `Opening team ${team}.`;
    window.location.href = `${APP}#/team/${team}`;
  };
  $("teamGo").addEventListener("click", go);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  input.addEventListener("input", () => { msg.textContent = ""; });
}

async function getJson(url) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

let knownTeams = null;
teamFinder(() => knownTeams);
const flatHero = getJson(HERO_URL).then(startHero).catch(() => {
  // without the replay file the board would be an empty box: take it away and leave the words and the links
  $("board").hidden = true; $("boardFoot").hidden = true;
  return null;
});
const siteIndex = getJson(INDEX_URL).then((index) => { knownTeams = fillSite(index); return index; })
  .catch(() => null); // the numbers in the page stay as written
// 3D last: after the page has loaded and painted, and only when both files above arrived
const afterLoad = new Promise((r) => { if (document.readyState === "complete") r(); else window.addEventListener("load", r, { once: true }); });
Promise.all([flatHero, siteIndex, afterLoad]).then(([flat, index]) => {
  if (flat && index) requestAnimationFrame(() => setTimeout(() => start3d(flat, index), 0));
});
