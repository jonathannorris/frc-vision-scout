// The robots: a 27 x 27 in frame inside 3.5 in alliance bumpers (2.0-7.0 in above the floor: covers the 2.5-5.75 in
// BUMPER ZONE, R405) with white team numbers on all four sides, and on it a machine put together from one kit of parts:
// swerve modules, a dark mechanism tower with rollers, belts, motors and wires at the back, a shooter on top of it that
// fires forward, a hopper of clear sheet, net or black sheet over the front half showing the carried fuel, and an intake
// over the front bumper. Which parts, and their colours, come from the project's own short description of each team's
// robot (teamlooks.js, 67 teams): a resemblance to the team's kind of robot, not an exact model. Any other team gets a
// robot drawn from the same parts, always the same one for its number. While a robot's name is unknown it is drawn as
// one plain robot, the same for every team, so that the model never says more than the label does (setName).
// Two types (see sim.js ROBOT_TYPES): "tall", 29.5 in (under the 30 in limit, R107), and "low", 21.5 in, which fits
// under the 22.25 in TRENCH arm [manual 5.6; FE-2026 sheet 4]; the type wins over the description's own height.
// Cheap to draw: everything solid on a robot is one mesh with its colours (and how metallic each part is) per vertex.
import * as THREE from "./three.js";
import { IN, ROBOT_FRAME, BUMPER_T, ROBOT_HALF, BALL_R, ROBOT_TYPES } from "./sim.js";
import { rng, netTexture, clearMaterial, NET_CELL } from "./look.js";
import { TEAM_LOOKS } from "./teamlooks.js";

const BUMP_Z0 = 2.0 * IN, BUMP_Z1 = 7.0 * IN;
// the three looks of a robot (setLook): seen (as drawn always), estimated (faded, on the coasted estimate) and not seen
// (a faint ghost in a dashed outline, standing at its last seen position, see sim.js markNotSeen). Opacities of the
// model, its label and (as a share of their own) the clear and net hopper walls
export const LOOK = { seen: 0, est: 1, ns: 2 };
export const FADE = { est: { body: 0.42, label: 0.6, poly: 0.43 }, ns: { body: 0.3, label: 0.62, poly: 0.29 } };
export const HOPPERS = {
  tall: { x0: -0.12, x1: 0.40, y0: -0.32, y1: 0.32, z0: 7.5 * IN, z1: 0.66 },
  low: { x0: -0.12, x1: 0.40, y0: -0.32, y1: 0.32, z0: 7.5 * IN, z1: 0.47 },
};

// the bumper's number: heavy white numerals on nothing, laid over the bumper's flat side
function numberTexture(text, w = 512, h = 84) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  g.clearRect(0, 0, w, h);
  g.fillStyle = g.strokeStyle = "#ffffff"; g.lineWidth = 5; g.lineJoin = "round";
  g.textAlign = "center"; g.textBaseline = "middle";
  g.font = `900 ${Math.round(h * 0.94)}px "Arial Black", "Helvetica Neue", Arial, sans-serif`;
  g.fillText(text, w / 2, h * 0.55, w * 0.9); g.strokeText(text, w / 2, h * 0.55, w * 0.9);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

// "#rrggbb" moved toward white by k (0..1), as the site's draw.js lighten
function lighten(hex, k) {
  const n = parseInt(hex.slice(1), 16);
  const f = (v) => Math.round(v + k * (255 - v));
  return `rgb(${f((n >> 16) & 255)},${f((n >> 8) & 255)},${f(n & 255)})`;
}
// The floating label above a robot. style (how sure the name is, see sim.js nameAt; the site's 2D map, draw.js
// drawLabel, draws the same three):
//   undefined | null | "C"  the label as always: filled in the alliance colour, white border (bg: that colour)
//   "P"  probable: dark fill, a thick border in the alliance colour (slightly lightened), the number in a lighter shade
//   "U"  unknown: dark fill, grey border, grey text (the caller passes the slot label, never the team number)
// Same canvas and outer size for all three, so the sprite does not change size. The P / U borders are thick enough to
// stay visible when the label is about 40 px wide on screen (1 px there is about 6.4 px of this canvas).
export function labelTexture(text, bg, style = null) {
  const c = document.createElement("canvas");
  c.width = 256; c.height = 96;
  const g = c.getContext("2d");
  g.fillStyle = "rgba(0,0,0,0)"; g.clearRect(0, 0, 256, 96);
  if (style === "P" || style === "U") {
    // the outer edge where today's label's border ends (8 - 5 / 2 = 5.5 from the canvas edge); the stroke inside it
    const lw = style === "P" ? 16 : 11, o = 5.5 + lw / 2;
    g.fillStyle = style === "P" ? "rgba(28,29,32,0.9)" : "rgba(28,29,32,0.82)";
    g.beginPath(); g.roundRect(o, o, 256 - 2 * o, 96 - 2 * o, 24.5 - lw / 2); g.fill();
    // P border: the alliance colour a quarter of the way to white, so the dark bumper blue still stands out from the
    // dark fill and the carpet (the 2D map's slot colours are brighter than these)
    g.lineWidth = lw; g.strokeStyle = style === "P" ? lighten(bg, 0.25) : "rgba(160,164,172,0.8)"; g.stroke();
    g.fillStyle = style === "P" ? lighten(bg, 0.5) : "#a9adb5"; g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `800 54px "Helvetica Neue", Arial, sans-serif`;
    g.fillText(text, 128, 51, 256 - 2 * o - lw - 12);
  } else {
    const r = 22;
    g.fillStyle = bg;
    g.beginPath(); g.roundRect(8, 8, 240, 80, r); g.fill();
    g.lineWidth = 5; g.strokeStyle = "rgba(255,255,255,0.9)"; g.stroke();
    g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `800 58px "Helvetica Neue", Arial, sans-serif`;
    g.fillText(text, 128, 52, 220);
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// ------------------------------------------------------------------ the kit
// Triangles gathered straight into arrays (faster than one three.js geometry per part). Colours are linear [r, g, b];
// s is the surface: 0 cloth and rubber, about 0.4 plastic, 1 bare metal (see solidMaterial)
class Parts {
  constructor() { this.p = []; this.n = []; this.c = []; this.s = []; }
  get count() { return this.s.length; }
  v(a, n, c, s) { this.p.push(a[0], a[1], a[2]); this.n.push(n[0], n[1], n[2]); this.c.push(c[0], c[1], c[2]); this.s.push(s); }
  quad(a, b, c, d, col, s, two = false) {                 // corners anticlockwise seen from the front
    const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = d[0] - a[0], vy = d[1] - a[1], vz = d[2] - a[2];
    let n = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx];
    const k = 1 / (Math.hypot(...n) || 1); n = [n[0] * k, n[1] * k, n[2] * k];
    for (const q of [a, b, c, a, c, d]) this.v(q, n, col, s);
    if (two) this.quad(d, c, b, a, col, s);
  }
  box(x0, x1, y0, y1, z0, z1, col, s = 0.4) {             // no underside: never seen
    const A = [x0, y0, z0], B = [x1, y0, z0], C = [x1, y1, z0], D = [x0, y1, z0], E = [x0, y0, z1], F = [x1, y0, z1], G = [x1, y1, z1], H = [x0, y1, z1];
    this.quad(E, F, G, H, col, s); this.quad(A, B, F, E, col, s); this.quad(B, C, G, F, col, s); this.quad(C, D, H, G, col, s); this.quad(D, A, E, H, col, s);
  }
  frame(p, q) {                                           // two directions across the line p-q
    const d = [q[0] - p[0], q[1] - p[1], q[2] - p[2]], l = Math.hypot(...d) || 1; d[0] /= l; d[1] /= l; d[2] /= l;
    const r = Math.abs(d[2]) > 0.9 ? [1, 0, 0] : [0, 0, 1];
    let u = [d[1] * r[2] - d[2] * r[1], d[2] * r[0] - d[0] * r[2], d[0] * r[1] - d[1] * r[0]]; const k = Math.hypot(...u); u = u.map((x) => x / k);
    return [d, u, [u[1] * d[2] - u[2] * d[1], u[2] * d[0] - u[0] * d[2], u[0] * d[1] - u[1] * d[0]]];
  }
  tube(p, q, r, seg, col, s = 1, caps = true) {           // a round bar; seg 4 without smoothing is a square one (bar)
    const [d, u, w] = this.frame(p, q), at = (e, k) => { const t = (k * 2 * Math.PI) / seg, c = Math.cos(t), z = Math.sin(t), n = [u[0] * c + w[0] * z, u[1] * c + w[1] * z, u[2] * c + w[2] * z]; return [[e[0] + n[0] * r, e[1] + n[1] * r, e[2] + n[2] * r], n]; };
    const m = d.map((x) => -x);
    for (let k = 0; k < seg; k++) {
      const [a, na] = at(p, k), [b, nb] = at(p, k + 1), [c, nc] = at(q, k + 1), [e, ne] = at(q, k);
      this.v(a, na, col, s); this.v(c, nc, col, s); this.v(b, nb, col, s); this.v(a, na, col, s); this.v(e, ne, col, s); this.v(c, nc, col, s);
      if (caps) { this.v(p, m, col, s); this.v(a, m, col, s); this.v(b, m, col, s); this.v(q, d, col, s); this.v(c, d, col, s); this.v(e, d, col, s); }
    }
  }
  bar(p, q, w, col, s = 1, h = w) {                       // a square bar without end caps
    const [, u, t] = this.frame(p, q), o = [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([a, b]) => [0, 1, 2].map((i) => (u[i] * a * w + t[i] * b * h) / 2));
    const at = (e, k) => [e[0] + o[k % 4][0], e[1] + o[k % 4][1], e[2] + o[k % 4][2]];
    for (let k = 0; k < 4; k++) this.quad(at(p, k), at(q, k), at(q, k + 1), at(p, k + 1), col, s);
  }
  plate(pts, y, t, col, s = 0.4) {                        // a flat plate in the x-z plane, pts convex and anticlockwise in (x, z)
    const a = y - t / 2, b = y + t / 2, N = pts.length;
    for (let i = 1; i < N - 1; i++) {
      for (const k of [0, i, i + 1]) this.v([pts[k][0], a, pts[k][1]], [0, -1, 0], col, s);
      for (const k of [0, i + 1, i]) this.v([pts[k][0], b, pts[k][1]], [0, 1, 0], col, s);
    }
    for (let i = 0; i < N; i++) { const [x0, z0] = pts[i], [x1, z1] = pts[(i + 1) % N]; this.quad([x0, a, z0], [x0, b, z0], [x1, b, z1], [x1, a, z1], col, s); }
  }
  wire(p, q, sag, col, r = 0.005) {
    let a = p;
    for (let k = 1; k <= 3; k++) { const u = k / 3, b = [p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u, p[2] + (q[2] - p[2]) * u - sag * 4 * u * (1 - u)]; this.tube(a, b, r, 3, col, 0.2, false); a = b; }
  }
  // a row of wheels on a shaft along y, centred at (x, y, z)
  row(x, y, z, half, r, n, w, seg, col, shaft, s = 0) {
    this.tube([x, y - half, z], [x, y + half, z], Math.min(0.01, r * 0.5), 5, shaft, 1, false);
    for (let k = 0; k < n; k++) { const c = y + (n > 1 ? (-1 + (2 * k) / (n - 1)) * (half - w) : 0); this.tube([x, c - w / 2, z], [x, c + w / 2, z], r, seg, Array.isArray(col[0]) ? col[k % col.length] : col, s); }
  }
  geometry(shade = null) {
    const g = new THREE.BufferGeometry(), P = this.p, C = this.c;
    if (shade) for (let i = 0; i < this.count; i++) { const k = shade(P[3 * i], P[3 * i + 1], P[3 * i + 2]); C[3 * i] *= k; C[3 * i + 1] *= k; C[3 * i + 2] *= k; }
    g.setAttribute("position", new THREE.Float32BufferAttribute(P, 3));
    g.setAttribute("normal", new THREE.Float32BufferAttribute(this.n, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(C, 3));
    g.setAttribute("surf", new THREE.Float32BufferAttribute(this.s, 1));
    return g;
  }
}

// the one material of everything solid on a robot: colour per vertex, and roughness and metalness from surf
function solidMaterial(o = {}) {
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, ...o });
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nattribute float surf; varying float vSurf;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\n  vSurf = surf;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vSurf;")
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = mix(0.95, 0.36, vSurf);")
      .replace("#include <metalnessmap_fragment>", "float metalnessFactor = 0.65 * smoothstep(0.5, 1.0, vSurf);");
  };
  m.customProgramCacheKey = () => "r3d-robot";
  return m;
}

const lin = (hex) => new THREE.Color(hex).toArray();
const K = { tyre: lin(0x2c2d31), dark: lin(0x2f3136), core: lin(0x222428), alu: lin(0xc4c6ca), grey: lin(0x7f8287), motor: lin(0x27292d), white: lin(0xe4e4e0),
  belt: lin(0x2a2b2f), sheet: lin(0x36383d), rsl: [1.25, 0.3, 0.02], green: [0.1, 0.9, 0.35], wires: [0xb01a1a, 0x1b1c1e, 0xd0a81c, 0x1b1c1e, 0x2450a8, 0xb01a1a].map(lin) };

// ------------------------------------------------------------------ what a robot looks like
const unpack = (r) => {
  const [kind, spread, half, side, back, wall, rim, intake, ...c] = r;
  const [frame, trim, arm, roller, drive, drum, led] = c.map((h) => (h ? lin(`#${h}`).map((v) => 0.016 + 0.984 * v) : null));
  return { kind, spread: spread / 100, half: Math.min(0.31, Math.max(0.19, half / 100)), side, back, wall, rim: Math.min(1, Math.max(0.86, rim / 100)), intake, frame, trim, arm, roller, drive, drum, led };
};
// the plain robot, for a robot whose name is not known
const PLAIN = ["w", 10, 27, "l", "o", "c", 96, "a", "2a2c30", "a9acb1", "8d9095", "26272a", "7f8287", "8d9095", ""];
// a team without a description: a robot from the same parts, drawn from its number (always the same for that team)
function drawnLook(team) {
  const R = rng(0x5eed ^ (team * 2654435761)), pick = (...a) => a[Math.floor(R() * a.length)];
  const metal = ["d1cfd8", "e6e4ea", "97959b", "1d191f"], dark = ["1d191f", "1d191f", "242129", "636365", "97959b", "d1cfd8"];
  const accent = pick("cb3038", "d9702c", "d6b02c", "3f8f45", "2f62b0", "7a3f96", "97959b", "97959b", "1d191f", "1d191f");
  const kind = pick("w", "w", "w", "w", "t", "t", "t", "f", "f"), off = kind === "w" ? 8 + R() * 10 : 0;
  return [kind, off, 20 + R() * 11, pick("t", "l", "l", "p", "r"), pick("o", "o", "h", "x", "p"), pick("c", "c", "c", "c", "m", "m", "s", "b"), 86 + R() * 14,
    pick("a", "a", "o", "o", "h", "c", "i"), pick(...dark), pick(accent, ...metal), pick(...metal), pick("212121", "212121", "212121", accent), pick("97959b", accent), pick(accent, ...metal),
    R() < 0.2 ? pick("c8e7ff", "42ffcd", "ff5b35", "839bef") : ""];
}
const lookOf = (team) => unpack(team ? TEAM_LOOKS[team] || drawnLook(team) : PLAIN);

// ------------------------------------------------------------------ one machine: { group, body, roller, fly }
// L: its look; T: its height; hop: the hopper's box; fine: more round and more small parts (off in a phone-size view)
function buildMachine(L, T, hop, R, col, mats, fine, shadows) {
  const g = new Parts(), H = ROBOT_HALF, F = ROBOT_FRAME / 2, seg = fine ? 10 : 7, wheelSeg = fine ? 10 : 6;
  // ---- bumpers: one padded section swept round a square with rounded corners
  {
    const rc = 0.05, cr = 0.02, a = BUMPER_T / 2, h = (BUMP_Z1 - BUMP_Z0) / 2, hc = H - a, zc = BUMP_Z0 + h, nc = fine ? 4 : 2, path = [], prof = [];
    for (let i = 0; i < 4; i++) for (let k = 0; k <= nc; k++) {
      const t = ((k / nc + i) * Math.PI) / 2, sx = [1, -1, -1, 1][i], sy = [1, 1, -1, -1][i], n = [Math.cos(t), Math.sin(t)];
      path.push([sx * (hc - rc) + n[0] * rc, sy * (hc - rc) + n[1] * rc, n[0], n[1]]);
    }
    for (let i = 0; i < 4; i++) for (const t of fine ? [0, 0.5, 1] : [0, 1]) {
      const q = ((t + i) * Math.PI) / 2, su = [1, -1, -1, 1][i], sw = [1, 1, -1, -1][i];
      prof.push([su * (a - cr) + cr * Math.cos(q), sw * (h - cr) + cr * Math.sin(q), Math.cos(q), Math.sin(q)]);
    }
    const at = (i, j) => { const [x, y, nx, ny] = path[i % path.length], [u, w, nu, nw] = prof[j % prof.length]; return [[x + nx * u, y + ny * u, zc + w], [nx * nu, ny * nu, nw]]; };
    for (let i = 0; i < path.length; i++) for (let j = 0; j < prof.length; j++) {
      const A = at(i, j), B = at(i + 1, j), C = at(i + 1, j + 1), D = at(i, j + 1);
      for (const [q, n] of [A, B, C, A, C, D]) g.v(q, n, col, 0.05);
    }
  }
  // ---- drive base: rails, belly pan, four swerve modules (wheel, drive motors standing up at the back), battery, boards
  for (const s of [-1, 1]) {
    g.bar([-F, s * (F - 0.013), 0.105], [F, s * (F - 0.013), 0.105], 0.025, K.alu, 1, 0.05);
    g.bar([s * (F - 0.013), -F, 0.105], [s * (F - 0.013), F, 0.105], 0.025, K.alu, 1, 0.05);
    for (const t of [-1, 1]) {
      const x = s * 0.262, y = t * 0.262, a = R() * Math.PI, dx = -Math.sin(a) * 0.02, dy = Math.cos(a) * 0.02;
      g.tube([x - dx, y - dy, 0.05], [x + dx, y + dy, 0.05], 0.05, seg, K.tyre, 0);
      g.box(x - 0.06, x + 0.06, y - 0.06, y + 0.06, 0.075, 0.145, K.dark, 0.5);
      if (s < 0 || fine) { g.tube([x - 0.02, y, 0.145], [x - 0.02, y, s < 0 ? 0.215 : 0.178], 0.029, seg, K.motor, 0.7); }
      if (s < 0) g.tube([x - 0.02, y, 0.215], [x - 0.02, y, 0.226], 0.031, seg, L.drive, 1);
    }
  }
  g.box(-F + 0.03, F - 0.03, -F + 0.03, F - 0.03, 0.05, 0.06, K.dark, 0.3);
  g.box(-0.13, -0.05, -0.09, 0.09, 0.06, 0.15, K.motor, 0.4);
  // ---- the mechanism tower at the back: x0 to x1, its cheeks at +-w, their tops at zt
  const x0 = -0.335, x1 = -0.135, w = L.half, zt = T - 0.085, zm = 0.15 + (zt - 0.15) * 0.55, fx = -0.205, fz = T - 0.1;
  g.box(x0 + 0.035, x1 - 0.03, -w + 0.03, w - 0.03, 0.14, zm + 0.03, K.core, 0.3);
  for (const s of [-1, 1]) {
    const y = s * w;
    if (L.side === "p") {
      g.plate([[x0, 0.15], [x1, 0.15], [x1 + 0.012, zm], [x1 - 0.045, zt + 0.02], [x0 + 0.05, zt + 0.02], [x0, zt - 0.09]], y, 0.01, L.frame, 0.45);
      g.box(x0 + 0.05, x0 + 0.13, y + s * 0.007 - 0.001, y + s * 0.007 + 0.001, zm - 0.02, zm + 0.03, K.white, 0.2);
      g.box(x0 + 0.045, x0 + 0.10, y + s * 0.007 - 0.001, y + s * 0.007 + 0.001, zm - 0.07, zm - 0.04, K.grey, 0.2);
    } else {
      for (const x of [x0 + 0.01, x1]) g.bar([x, y, 0.13], [x, y, zt], 0.022, L.frame, 1);
      g.bar([x0, y, zt], [x1 + 0.012, y, zt], 0.022, L.trim, 1);
      if (L.side === "t") {
        const n = fine ? 3 : 2;
        for (let k = 0; k < n; k++) { const a = 0.17 + ((zt - 0.17) * k) / n, b = 0.17 + ((zt - 0.17) * (k + 1)) / n; g.bar([x0 + 0.01, y, a], [x1, y, b], 0.011, L.trim, 1); g.bar([x0 + 0.01, y, b], [x1, y, a], 0.011, L.trim, 1); }
      } else if (L.side === "r") {
        const c = (x0 + x1) / 2 + 0.005;
        g.tube([c, y - 0.005, zm - 0.02], [c, y + 0.005, zm - 0.02], 0.098, fine ? 16 : 10, L.trim, 0.8);
        g.tube([c, y - 0.009, zm - 0.02], [c, y + 0.009, zm - 0.02], 0.07, fine ? 16 : 10, K.core, 0.3);
        g.tube([c, y - 0.013, zm - 0.02], [c, y + 0.013, zm - 0.02], 0.028, seg, L.drum, 0.8);
      } else {
        g.bar([x0 + 0.01, y, 0.16], [x1 + 0.03, y, zt - 0.03], 0.026, L.trim, 1, 0.014);
        g.bar([x1, y, 0.16], [x0 + 0.01, y, zm + 0.04], 0.014, L.frame, 0.7);
      }
    }
    // pulleys with their belt outside the cheek, a motor with its gearbox, wires
    const o = y + s * 0.02, px = x0 + 0.055;
    for (const [z, r] of [[0.2, 0.026], [zm, 0.034], [zt - 0.05, 0.026]]) g.tube([px, o - 0.008, z], [px, o + 0.008, z], r, seg, z === zm ? L.drum : K.grey, 0.8);
    for (const d of [-1, 1]) g.bar([px + d * 0.027, o, 0.2], [px + d * 0.027, o, zt - 0.05], 0.005, K.belt, 0.1, 0.012);
    const my = w < 0.27 ? o + s * 0.062 : y - s * 0.06, mz = s > 0 ? zm - 0.06 : zm + 0.035;
    g.tube([x1 - 0.05, y, mz], [x1 - 0.05, my, mz], 0.029, seg, K.motor, 0.7);
    g.tube([x1 - 0.05, my, mz], [x1 - 0.05, my + s * 0.006, mz], 0.022, seg, L.drive, 1);
    for (let k = 0; k < (fine ? 4 : 1); k++) g.wire([x0 + 0.03 + R() * 0.1, y + s * 0.012, 0.18 + R() * 0.08], [x0 + 0.05 + R() * 0.13, y + s * (0.012 + R() * 0.02), zt - 0.03 - R() * 0.12], 0.02 + R() * 0.03, K.wires[Math.floor(R() * 6)]);
  }
  g.bar([x0 + 0.01, -w, zt], [x0 + 0.01, w, zt], 0.022, L.frame, 1);
  g.bar([x0 + 0.01, -w, 0.16], [x0 + 0.01, w, 0.16], 0.022, L.frame, 1);
  g.bar([x1, -w, zt - 0.02], [x1, w, zt - 0.02], 0.018, L.trim, 1);
  // the feed rollers that lift the fuel to the shooter, facing the hopper
  for (const [k, z] of [[0, 0.235], [1, zm + 0.045]]) g.row(x1 - 0.004, 0, z, w - 0.012, 0.026, fine ? 7 : 4, 0.03, wheelSeg, k ? [K.tyre, L.drum] : K.tyre, K.alu);
  // clutter, a little different on every robot: electronics on a plate, a radio, a camera on a bracket, cables
  {
    const s = R() < 0.5 ? -1 : 1, y = s * (w - 0.1), bx = x0 - 0.006;
    if (L.back !== "h") {
      g.box(bx - 0.004, bx + 0.004, y - 0.075, y + 0.075, 0.19, zm + 0.05, K.grey, 0.7);
      for (let k = 0; k < (fine ? 5 : 2); k++) { const a = y - 0.06 + R() * 0.07, z = 0.2 + R() * (zm - 0.2), c = [L.drive, K.motor, K.white, K.wires[0], K.dark][k]; g.box(bx - 0.018 - R() * 0.008, bx - 0.004, a, a + 0.03 + R() * 0.025, z, z + 0.02 + R() * 0.03, c, 0.35); }
    }
    g.box(x0 + 0.06, x0 + 0.13, -s * (w - 0.07) - 0.03, -s * (w - 0.07) + 0.03, zt - 0.0, zt + 0.016, K.white, 0.3);       // radio
    const cy = -s * Math.min(0.315, w + 0.05), cz = Math.min(zt - 0.02, T - 0.09);                                          // camera
    g.bar([x1 + 0.005, cy, 0.16], [x1 + 0.005, cy, cz], 0.014, K.alu, 1);
    g.box(x1 - 0.012, x1 + 0.024, cy - 0.036, cy + 0.036, cz, cz + 0.04, K.motor, 0.5);
    g.box(x1 + 0.024, x1 + 0.026, cy - 0.012, cy + 0.012, cz + 0.008, cz + 0.032, K.green, 0.2);
    for (let k = 0; k < (fine ? 6 : 2); k++) { const a = -w + R() * 2 * w, b = Math.max(-w, Math.min(w, a + (R() - 0.5) * 0.4)); g.wire([x0 + 0.02 + R() * 0.03, a, zt - 0.02 - R() * 0.06], [x1 - 0.02 - R() * 0.05, b, zm + R() * 0.08], 0.03 + R() * 0.03, K.wires[Math.floor(R() * 6)]); }
    for (const t of [-1, 1]) {                             // the turning motors beside the drive motors, a gearbox on each side
      g.tube([-0.225, t * 0.215, 0.14], [-0.225, t * 0.215, 0.195], 0.022, seg, K.motor, 0.7);
      if (w < 0.29) g.box(x0 + 0.03, x0 + 0.1, t * (w + 0.03) - 0.012, t * (w + 0.03) + 0.012, 0.23, 0.29, L.drive, 0.8);
    }
  }
  // ---- its back
  if (L.back === "h") {                                    // a wide sheet or belt up the back and over the top
    const q = [[x0 - 0.008, 0.165], [x0 - 0.012, zt - 0.09], [x0 + 0.004, zt - 0.03], [x0 + 0.045, zt + 0.012], [x0 + 0.1, zt + 0.02]], e = w - 0.012;
    for (let k = 0; k < 4; k++) {
      const [a, b] = q[k], [c, d] = q[k + 1];
      g.quad([a, e, b], [a, -e, b], [c, -e, d], [c, e, d], K.sheet, 0.25, true);
      for (const s of [-1, 1]) g.bar([a - 0.003, s * w, b], [c - 0.003, s * w, d], 0.02, L.trim, 1);
    }
    g.box(x0 - 0.0145, x0 - 0.013, -e * 0.55, e * 0.2, zm - 0.03, zm + 0.02, K.grey, 0.3);
  } else {
    const thick = L.back === "x", n = thick ? 3 : 3;
    for (let k = 0; k < n; k++) {
      const z = 0.2 + ((zt - 0.05 - 0.2) * k) / (n - 1), r = thick ? 0.034 : 0.024;
      if (thick && k) g.tube([x0 + 0.005, -w + 0.02, z], [x0 + 0.005, w - 0.02, z], r, seg, L.drum, 0.35);
      else g.row(x0 + 0.012, 0, z, w - 0.012, r, fine ? 6 : 4, thick ? 0.05 : 0.035, wheelSeg, k % 2 ? [L.drum, K.tyre] : K.tyre, K.alu);
    }
    if (thick) for (const s of [-0.45, 0.4]) g.tube([x0 + 0.005, s * w - 0.02, zt - 0.05], [x0 + 0.005, s * w + 0.02, zt - 0.05], 0.036, seg, K.tyre, 0);
    if (fine) g.box(x0 + 0.02, x0 + 0.03, -0.09, 0.06, 0.2, zm - 0.03, K.grey, 0.5);
  }
  if (L.back === "p") for (const s of [-1, 1]) {           // printed panels along both sides, with plain blocks on them
    const y = s * 0.338, z = Math.min(zt, hop.z1 + 0.02), o = y + s * 0.0045;
    g.plate([[-0.34, 0.185], [0.04, 0.185], [0.1, z - 0.12], [0.02, z], [-0.34, z]], y, 0.006, K.sheet, 0.35);
    for (const [a, b, c, d, m] of [[-0.31, -0.2, z - 0.05, z - 0.025, K.white], [-0.17, -0.09, z - 0.06, z - 0.025, K.grey], [-0.3, -0.24, z - 0.12, z - 0.075, L.drive], [-0.2, -0.06, z - 0.11, z - 0.085, K.white], [-0.31, -0.16, z - 0.17, z - 0.15, K.white]])
      if (c > 0.2) g.box(a, b, o - 0.0008, o + 0.0008, c, d, m, 0.2);
    if (L.led) g.bar([-0.34, y, z + 0.006], [0.02, y, z + 0.006], 0.014, L.led.map((v) => v * 1.7), 0);
  }
  if (L.led && L.back !== "p") for (const s of [-1, 1]) g.bar([x0 - 0.004, s * w, 0.18], [x0 - 0.004, s * w, zt - 0.02], 0.012, L.led.map((v) => v * 1.7), 0);
  g.tube([x0 + 0.05, w - 0.035, zt + 0.004], [x0 + 0.05, w - 0.035, zt + 0.016], 0.02, seg, K.motor, 0.4);        // the orange signal light
  g.tube([x0 + 0.05, w - 0.035, zt + 0.016], [x0 + 0.05, w - 0.035, zt + 0.05], 0.016, seg, K.rsl, 0);

  // ---- the shooter: launch wheels on a shaft (they turn: fly) under a curved hood, firing forward over the hopper
  const f = new Parts();
  const heads = L.kind === "2" ? [-Math.abs(L.spread), Math.abs(L.spread)] : L.kind === "w" ? [0] : [Math.max(-0.12, Math.min(0.12, L.spread))];
  if (L.kind === "n") g.box(x0 + 0.03, x1 + 0.02, -w + 0.02, w - 0.02, zt + 0.01, zt + 0.03, L.trim, 0.4);
  else for (const y of heads) {
    const wide = L.kind === "w", hw = wide ? w - 0.02 : 0.078, turret = L.kind === "t" || L.kind === "2", arc = [];
    if (turret) {                                          // the turret's ring and turntable
      g.tube([fx, y, zt - 0.075], [fx, y, zt - 0.06], 0.125, fine ? 20 : 12, L.frame, 0.8);
      g.tube([fx, y, zt - 0.06], [fx, y, zt - 0.048], 0.105, fine ? 20 : 12, L.drum, 0.8);
      g.tube([fx - 0.02, y + hw, fz], [fx - 0.02, y + hw + 0.055, fz], 0.027, seg, K.motor, 0.7);
      g.tube([fx - 0.02, y + hw + 0.055, fz], [fx - 0.02, y + hw + 0.062, fz], 0.02, seg, L.drive, 1);
    }
    const n = fine ? 6 : 4;
    for (let k = 0; k <= n; k++) { const t = ((205 - (145 * k) / n) * Math.PI) / 180; arc.push([fx + 0.093 * Math.cos(t), fz + 0.093 * Math.sin(t)]); }
    for (let k = 0; k < n; k++) {
      const [a, b] = arc[k], [c, d] = arc[k + 1];
      g.quad([a, y + hw, b], [a, y - hw, b], [c, y - hw, d], [c, y + hw, d], wide ? K.sheet : L.trim, 0.45, true);
      if (wide) for (const s of [-1, 0, 1]) g.bar([a, y + s * hw * 0.98, b], [c, y + s * hw * 0.98, d], 0.012, L.trim, 0.9);
    }
    const lo = turret ? zt - 0.05 : zt - 0.09;
    for (const s of [-1, 1]) g.plate([[fx - 0.075, lo], [fx + 0.06, lo], [fx + 0.085, fz + 0.01], [fx + 0.045, T - 0.012], [fx - 0.045, T - 0.012], [fx - 0.093, fz]], y + s * (hw + 0.006), 0.008, turret ? L.trim : L.frame, 0.6);
    g.tube([fx + 0.055, y - hw, fz + 0.052], [fx + 0.055, y + hw, fz + 0.052], 0.011, 6, K.alu, 1, false);
    const m = wide ? (fine ? 7 : 5) : 2;
    f.row(0, y, 0, hw - 0.006, 0.05, m, wide ? 0.034 : 0.045, seg + 2, wide ? [L.drum, K.tyre] : K.tyre, K.alu, 0.2);
  }

  // ---- the hopper over the front half: floor, posts, rim, and walls by kind
  const hx0 = hop.x0 + 0.005, hx1 = hop.x1 + 0.012, hy = hop.y1 + 0.014, hz0 = hop.z0 - 0.006, hz1 = hop.z0 + (hop.z1 - hop.z0) * L.rim;
  const cl = new Parts(), nt = new Parts(), uv = [];
  g.box(hx0, hx1, -hy, hy, hz0 - 0.006, hz0, K.dark, 0.35);
  for (const x of [0.02, 0.14, 0.26]) g.box(x - 0.012, x + 0.012, -hy + 0.02, hy - 0.02, hz0, hz0 + 0.002, K.grey, 0.4);
  const sag = L.wall === "s" ? 0.045 : 0, rail = L.wall === "b" ? K.dark : L.arm;
  const walls = [[[hx0, hy], [hx1, hy]], [[hx1, hy], [hx1, -hy]], [[hx1, -hy], [hx0, -hy]]];
  for (const [x, y] of [[hx0, hy], [hx1, hy], [hx1, -hy], [hx0, -hy]]) g.bar([x, y, hz0], [x, y, hz1], 0.017, rail, 1);
  for (const [[ax, ay], [bx, by]] of walls) {
    const N = sag ? 4 : 1, z = (u) => hz1 - sag * 4 * u * (1 - u), nx = Math.sign(ay === by ? 0 : 1), ny = ay === by ? Math.sign(ay) : 0;
    for (let k = 0; k < N; k++) {
      const u = k / N, v = (k + 1) / N, a = [ax + (bx - ax) * u, ay + (by - ay) * u], b = [ax + (bx - ax) * v, ay + (by - ay) * v];
      if (sag) g.tube([...a, z(u)], [...b, z(v)], 0.006, 4, K.belt, 0.1, false); else g.bar([...a, z(u)], [...b, z(v)], 0.017, rail, 1);
      if (L.wall === "b") g.quad([...b, hz0], [...a, hz0], [...a, hz1], [...b, hz1], K.sheet, 0.42, true);
      else {
        const q = L.wall === "m" || L.wall === "s" ? nt : cl, l0 = Math.hypot(bx - ax, by - ay) * u, l1 = Math.hypot(bx - ax, by - ay) * v;
        q.quad([...b, hz0], [...a, hz0], [...a, z(u)], [...b, z(v)], K.white, 0);
        if (q === nt) for (const [s, t] of [[l1, 0], [l0, 0], [l0, z(u) - hz0], [l1, 0], [l0, z(u) - hz0], [l1, z(v) - hz0]]) uv.push(s / NET_CELL * 1.15, t / NET_CELL * 1.15);
      }
    }
    g.bar([ax, ay, hz0 + 0.012], [bx, by, hz0 + 0.012], 0.02, rail, 1, 0.024);
    if (ny && L.wall !== "b") g.bar([ax, ay, ax < bx ? hz0 : hz0 + (hz1 - hz0) * 0.55], [bx, by, ax < bx ? hz0 + (hz1 - hz0) * 0.55 : hz0], 0.01, rail, 1);
    if (L.wall === "b" || (L.wall === "c" && ny && L.back !== "p" && fine)) {      // labels: plain blocks
      const m = L.wall === "b" ? 5 : 2;
      for (let k = 0; k < m; k++) {
        const len = Math.hypot(bx - ax, by - ay), c = (0.16 + (0.68 * k) / Math.max(1, m - 1)) * len, half = 0.018 + R() * 0.03, zz = hz0 + (hz1 - hz0) * (0.3 + R() * 0.45), hh = 0.008 + R() * 0.013, d = 0.004;
        const P = (t, h) => [ax + ((bx - ax) * t) / len + nx * d, ay + ((by - ay) * t) / len + ny * d, h];
        g.quad(P(c + half, zz - hh), P(c - half, zz - hh), P(c - half, zz + hh), P(c + half, zz + hh), k === 1 ? L.drive : K.white, 0.2);
      }
    }
  }
  if (L.wall === "s" || (L.wall === "m" && fine)) for (let k = 0; k < 5; k++) { const s = k % 2 ? 1 : -1, x = hx0 + 0.05 + R() * 0.3; g.wire([x, s * (hy + 0.004), hz1 - sag * 0.6], [x + 0.08 + R() * 0.08, s * (hy + 0.004), hz1 - 0.05 - R() * 0.08], 0.05, K.belt, 0.004); }

  // ---- the intake: arms from the hopper's sides to a roller over the front bumper (it turns)
  const inside = L.intake === "i", ix = inside ? 0.405 : 0.462, iz = inside ? 0.203 : 0.226, ro = new Parts(), rl = 0.318;
  if (L.intake === "c") ro.row(0, 0, 0, rl, 0.043, fine ? 13 : 8, 0.016, wheelSeg, L.roller, K.alu, 0.1);
  else if (inside) ro.row(0, 0, 0, rl - 0.02, 0.022, fine ? 7 : 4, 0.05, wheelSeg, L.roller, K.alu, 0.1);
  else if (L.intake === "a") { ro.tube([0, -rl, 0], [0, rl, 0], 0.03, seg, L.roller, 0.15); ro.row(0, 0, 0, rl, 0.034, 5, 0.014, wheelSeg, K.grey, K.alu, 0.3); }
  else ro.row(0, 0, 0, rl, 0.036, fine ? 9 : 6, 0.028, wheelSeg, [L.roller, K.tyre], K.alu, 0.05);
  if (!inside) for (const s of [-1, 1]) {
    const y = s * 0.352;
    if (L.intake === "w") g.plate([[0.13, hz0 + 0.03], [ix + 0.012, iz - 0.03], [ix + 0.03, iz + 0.02], [0.33, iz + 0.075], [0.14, hz0 + 0.12]], y, 0.01, L.arm, 0.5);
    else { g.bar([0.16, y, hz0 + 0.09], [ix, y, iz], 0.024, L.arm, 1, 0.014); g.bar([0.2, y, hz0 + 0.02], [ix, y, iz], 0.014, L.arm, 1); }
    g.tube([ix, y - s * 0.012, iz], [ix, y + s * 0.012, iz], 0.027, seg, K.grey, 0.8);
    if (L.intake === "o" && fine) g.wire([0.17, y, hz0 + 0.1], [ix - 0.03, y, iz + 0.02], 0.02, K.wires[Math.floor(R() * 6)]);
  }
  if (L.intake === "a") g.bar([ix + 0.03, -rl, iz - 0.02], [ix + 0.03, rl, iz - 0.02], 0.012, L.arm, 0.9, 0.034);
  if (L.intake === "h") {
    g.bar([ix + 0.034, -0.35, iz + 0.012], [ix + 0.034, 0.35, iz + 0.012], 0.014, K.alu, 1, 0.04);
    cl.quad([ix + 0.034, -0.35, iz + 0.03], [ix + 0.034, 0.35, iz + 0.03], [ix + 0.034, 0.35, iz + 0.14], [ix + 0.034, -0.35, iz + 0.14], K.white, 0);
  }

  // ---- shadow casters: a few plain boxes inside the machine, drawn instead of all its parts in the shadow pass
  const shown = g.count;
  g.box(-H + 0.03, H - 0.03, -H + 0.03, H - 0.03, 0.08, 0.16, K.core);
  g.box(x0 + 0.03, x1 - 0.02, -w + 0.02, w - 0.02, 0.15, zt - 0.04, K.core);
  if (L.wall === "b") g.box(hx0, hx1 - 0.01, -hy + 0.01, hy - 0.01, 0.16, 0.3, K.core);

  const group = new THREE.Group();
  // inner parts are darker the deeper they sit
  const geo = g.geometry((x, y, z) => (z < 0.13 ? 1 : 1 - 0.5 * Math.min(1, Math.max(0, (0.37 - Math.max(Math.abs(x), Math.abs(y))) / 0.1)) * Math.min(1, Math.max(0, (zt - 0.03 - z) / 0.22))));
  geo.setDrawRange(0, shown);
  const body = new THREE.Mesh(geo, mats.solid);
  body.castShadow = body.receiveShadow = shadows;
  body.onBeforeShadow = () => geo.setDrawRange(shown, Infinity);
  body.onAfterShadow = () => geo.setDrawRange(0, shown);
  group.add(body);
  const extra = (parts, mat, order) => {
    if (!parts.count) return null;
    const m = new THREE.Mesh(parts.geometry(), mat);
    m.renderOrder = order;
    group.add(m);
    return m;
  };
  extra(cl, L.wall === "r" ? mats.rose() : mats.clear(), 3);
  const net = extra(nt, nt.count ? mats.net() : null, 2);
  if (net) net.geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  const roller = extra(ro, mats.solid, 0), fly = extra(f, mats.fly, 0) || new THREE.Object3D();
  roller.position.set(ix, 0, iz);
  fly.position.set(fx, 0, fz);
  return { group, body, roller, fly };
}

// opts: shadows; fine: false for a phone-size view (fewer sides and small parts); netMap: the net's texture, shared by
// all robots of a replay (made here when not given)
export function buildRobot(slot, team, alliance, type = "tall", { shadows = true, fine = true, netMap = null } = {}) {
  const hop = HOPPERS[type] || HOPPERS.tall, TOP = ROBOT_TYPES[type].height, H = ROBOT_HALF;
  const col = lin(alliance === "red" ? 0xc01c28 : 0x1a4cbe);
  const css = alliance === "red" ? "#c81d2b" : "#1d4fc4";
  const root = new THREE.Group();     // position + heading
  const body = new THREE.Group();     // tilt on bumps
  root.add(body);
  // materials: one set per robot (each robot fades on its own), shared by its two machines
  const solid = solidMaterial(), flyMat = solidMaterial({ emissive: 0xffd21a, emissiveIntensity: 0 });
  const once = (make) => { let m = null; const f = () => m || (m = make()); f.peek = () => m; return f; };
  const mats = {
    solid, fly: flyMat,
    clear: once(() => clearMaterial({ color: 0xe2ecf5, face: 0.13, edge: 0.42 })),
    rose: once(() => clearMaterial({ color: 0xf08a94, face: 0.24, edge: 0.4 })),
    net: once(() => new THREE.MeshBasicMaterial({ map: netMap || (netMap = netTexture()), transparent: true, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true })),
  };
  const numTex = { team: numberTexture(String(team || slot)) };
  const numMat = new THREE.MeshLambertMaterial({ map: numTex.team, emissive: 0xffffff, emissiveIntensity: 0.28, transparent: true, depthWrite: false });
  // team numbers on all four sides
  {
    const w = H - 0.052, h = 0.061, z = (BUMP_Z0 + BUMP_Z1) / 2, pos = [], nor = [], uv = [], o = H + 0.0015;
    for (const [nx, ny] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const P = (u, v) => [nx * o - ny * u * w, ny * o + nx * u * w, z + v * h];
      for (const [u, v] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { pos.push(...P(u, v)); nor.push(nx, ny, 0); uv.push((u + 1) / 2, (v + 1) / 2); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    const m = new THREE.Mesh(g, numMat);
    m.renderOrder = 1;
    body.add(m);
  }
  // the machines: "team", its own look, and "plain", for as long as its name is unknown (made when first needed)
  const machines = {};
  const machine = (key) => {
    if (!machines[key]) {
      const t = key === "team" ? +team || 0 : 0;
      machines[key] = buildMachine(lookOf(t), TOP, hop, rng(77 + t), col, mats, fine, shadows);
      body.add(machines[key].group);
    }
    return machines[key];
  };
  let cur = machine("team"), casting = true;
  // shooting flash at the hood exit
  const flash = new THREE.Mesh(new THREE.RingGeometry(0.05, 0.12, 24), new THREE.MeshBasicMaterial({ color: 0xffe14a, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }));
  flash.position.set(-0.075, 0, TOP - 0.03);
  flash.rotation.y = Math.PI / 2;
  body.add(flash);
  // label above (sprite)
  const lab = new THREE.Sprite(new THREE.SpriteMaterial({ map: labelTexture(String(team || slot), css), depthTest: false, transparent: true }));
  lab.scale.set(0.5, 0.19, 1);
  lab.position.set(0, 0, TOP + 0.33);
  lab.renderOrder = 10;
  root.add(lab);
  // selection ring on the floor
  const ring = new THREE.Mesh(new THREE.RingGeometry(H * 1.38, H * 1.55, 48), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.85, depthWrite: false }));
  ring.position.z = 0.006;
  ring.visible = false;
  root.add(ring);
  // not seen: a dashed outline of the robot's box in a light shade of the alliance colour, shown only on the ghost, so
  // it can be found on the field without selecting it and does not read as a live robot (light enough to stand out on the
  // grey carpet; lines are one pixel wide at
  // any size, so they stay crisp in a small view where the faint body alone blends into the field)
  const boxG = new THREE.BoxGeometry(2 * H, 2 * H, TOP - BUMP_Z0);
  const outline = new THREE.LineSegments(new THREE.EdgesGeometry(boxG),
    new THREE.LineDashedMaterial({ color: new THREE.Color(lighten(css, 0.72)), dashSize: 0.13, gapSize: 0.05, transparent: true, opacity: 0, depthWrite: false, toneMapped: false, fog: false }));
  boxG.dispose();
  outline.computeLineDistances();
  outline.position.z = (TOP + BUMP_Z0) / 2;
  outline.renderOrder = 9;
  outline.visible = false;
  root.add(outline);

  // the label's textures by name state (sim.js nameAt): "C" is today's label (also for null: a match without name
  // states), "P" / "U" are made on first use and kept. The one on the sprite is freed with the scene (replay.js
  // disposeScene); disposeLabels() frees the others
  const labTex = { C: lab.material.map };
  const labText = { C: String(team || slot), P: String(team || slot), U: slot };
  // the bumper's number and the machine on it follow the label: the team number and the team's own robot, or the slot
  // label and the plain robot while the name is unknown (never a number, or a look, that the label does not show). Both
  // number textures and both machines are kept, the second ones made on first use; switching is a change of pointer and
  // of visibility, nothing is rebuilt
  let bumpKey = "team";
  let lookKey = null, nameState = null, nameKey = "C";
  return {
    slot, team, alliance, type, root, body, flyMat, label: lab, ring, flash,
    get roller() { return cur.roller; },
    get fly() { return cur.fly; },
    // level: LOOK.seen | LOOK.est (faded, on the coasted estimate) | LOOK.ns (not seen: a faint ghost at the last seen
    // position). u (0..1, not seen only): how far into the ghost look, for a short fade at the start of a not-seen run.
    // Opacity and depth writes only: a material's shader is rebuilt (needsUpdate) only when it turns transparent or
    // opaque, never per frame
    setLook(level, u = 1) {
      const k = level === LOOK.ns ? Math.min(1, Math.max(0, u)) : 0;
      const key = level === LOOK.ns ? `n${Math.round(k * 20)}` : level;
      if (key === lookKey) return;
      lookKey = key;
      const mix = (a, b) => a + (b - a) * k;
      const body0 = level === LOOK.est ? FADE.est.body : level === LOOK.ns ? mix(1, FADE.ns.body) : 1;
      const lab0 = level === LOOK.est ? FADE.est.label : level === LOOK.ns ? mix(1, FADE.ns.label) : 1;
      const poly0 = level === LOOK.est ? FADE.est.poly : level === LOOK.ns ? mix(1, FADE.ns.poly) : 1;
      const tr = body0 < 1;
      for (const m of [solid, flyMat]) {
        if (m.transparent !== tr) { m.transparent = tr; m.needsUpdate = true; }
        m.opacity = body0;
      }
      numMat.opacity = tr ? Math.min(1, body0 * 1.5) : 1;
      for (const q of [mats.clear, mats.rose]) if (q.peek()) q.peek().uniforms.uFade.value = poly0;
      if (mats.net.peek()) mats.net.peek().opacity = poly0;
      lab.material.opacity = lab0;
      outline.visible = level === LOOK.ns;
      outline.material.opacity = k;
      const cast = level !== LOOK.ns || k < 0.5;
      if (cast !== casting) { casting = cast; for (const m of Object.values(machines)) m.body.castShadow = cast && shadows; }
    },
    // state: "C" | "P" | "U" | null (null: the label as always)
    setName(state) {
      nameState = state === "C" || state === "P" || state === "U" ? state : null;
      const k = nameState === "P" || nameState === "U" ? nameState : "C";
      if (k === nameKey) return;
      nameKey = k;
      if (!labTex[k]) labTex[k] = labelTexture(labText[k], css, k);
      lab.material.map = labTex[k];
      const bk = k === "U" && String(team || slot) !== slot ? "slot" : "team";
      if (bk !== bumpKey) {
        bumpKey = bk;
        if (!numTex[bk]) numTex[bk] = numberTexture(slot);
        numMat.map = numTex[bk];
        cur.group.visible = false;
        cur = machine(bk === "slot" ? "plain" : "team");
        cur.group.visible = true;
        cur.body.castShadow = casting && shadows;
        lookKey = null;                       // a wall material made just now takes the robot's present look
      }
    },
    // what the label shows now: { state, text } (state null: as always); bumper: the text on the model's bumper
    nameShown() { return { state: nameState, text: labText[nameKey], bumper: bumpKey === "slot" ? slot : String(team || slot) }; },
    disposeLabels() {
      for (const t of Object.values(labTex)) if (t !== lab.material.map) t.dispose();
      for (const t of Object.values(numTex)) if (t !== numMat.map) t.dispose();
    },
  };
}

// local hopper slots for carried fuel, in the order they fill (as many as the robot type carries): a loose heap, fixed by
// the seed so that it never changes. Each layer starts as rows pushed about at random and is filled in a random order;
// then the balls settle: pushed apart where they overlap, kept inside the walls, pulled down
export function hopperSlots(type = "tall", seed = 1, max = ROBOT_TYPES[type].cap) {
  const h = HOPPERS[type] || HOPPERS.tall, R = rng(4242 + seed * 77), r = BALL_R, D = 2 * r * 0.96, out = [];   // foam gives a little
  const lx = h.x1 - h.x0 - 2 * r, ly = h.y1 - h.y0 - 2 * r, nx = 3, ny = 4;
  for (let k = 0; out.length < max; k++) {
    const layer = [], sx = k % 2 ? 0.14 : -0.14, sy = (k >> 1) % 2 ? -0.12 : 0.12;
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) layer.push([R(), h.x0 + r + lx * ((i + 0.5 + sx) / nx * 1.24 - 0.12) + (R() - 0.5) * 0.09,
      h.y0 + r + ly * ((j + 0.5 + sy) / ny * 1.2 - 0.1) + (R() - 0.5) * 0.09, h.z0 + r + k * 0.108 + R() * 0.035]);
    layer.sort((a, b) => a[0] - b[0]);
    for (const b of layer) if (out.length < max) out.push([b[1], b[2], b[3]]);
  }
  const keep = (v, a, b) => Math.max(a, Math.min(b, v));
  for (let it = 0; it < 60; it++) {
    for (const b of out) b[2] -= it < 45 ? 0.003 : 0;
    for (let i = 0; i < out.length; i++) for (let j = 0; j < i; j++) {
      const a = out[i], b = out[j], x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2], q = x * x + y * y + z * z;
      if (q >= D * D || q < 1e-9) continue;
      const d = Math.sqrt(q), m = (0.5 * (D - d)) / d;
      a[0] += x * m; a[1] += y * m; a[2] += z * m; b[0] -= x * m; b[1] -= y * m; b[2] -= z * m;
    }
    for (const b of out) { b[0] = keep(b[0], h.x0 + r, h.x1 - r); b[1] = keep(b[1], h.y0 + r, h.y1 - r); b[2] = Math.max(b[2], h.z0 + r); }
  }
  return out;
}
