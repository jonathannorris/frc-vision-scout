// Generic robots: 27 x 27 in frame, 3.5 in alliance bumpers (2.0-7.0 in above the floor: covers the 2.5-5.75 in
// BUMPER ZONE, R405) with large white team numbers on all four sides, a front intake (orange roller), an open hopper
// showing the carried fuel, and a shooter hood on top at the back that fires forward.
// Two types (see sim.js ROBOT_TYPES): "tall", 29.5 in (under the 30 in limit, R107), and "low", 21.5 in, which fits
// under the 22.25 in TRENCH arm [manual 5.6; FE-2026 sheet 4]. Same footprint; the low one has a shallower hopper.
import * as THREE from "./three.js";
import { IN, ROBOT_FRAME, BUMPER_T, ROBOT_HALF, BALL_R, ROBOT_TYPES } from "./sim.js";
import { COLORS, mergeByMaterial } from "./field.js";

const BUMP_Z0 = 2.0 * IN, BUMP_Z1 = 7.0 * IN;
// the three looks of a robot (setLook): seen (as drawn always), estimated (faded, on the coasted estimate) and not seen
// (a faint ghost in a dashed outline, standing at its last seen position, see sim.js markNotSeen). Opacities of the
// model, its label and the clear hopper walls
export const LOOK = { seen: 0, est: 1, ns: 2 };
export const FADE = { est: { body: 0.42, label: 0.6, poly: 0.12 }, ns: { body: 0.3, label: 0.62, poly: 0.08 } };
export const HOPPERS = {
  tall: { x0: -0.20, x1: 0.32, y0: -0.32, y1: 0.32, z0: 7.5 * IN, z1: 0.66 },
  low: { x0: -0.20, x1: 0.32, y0: -0.32, y1: 0.32, z0: 7.5 * IN, z1: 0.47 },
};

function numberTexture(text, bg, w = 512, h = 72) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  g.fillStyle = bg; g.fillRect(0, 0, w, h);
  // subtle fabric shading
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, "rgba(255,255,255,0.10)"); gr.addColorStop(0.5, "rgba(0,0,0,0)"); gr.addColorStop(1, "rgba(0,0,0,0.25)");
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  g.fillStyle = "#ffffff";
  g.textAlign = "center"; g.textBaseline = "middle";
  g.font = `900 ${Math.round(h * 0.86)}px "Arial Black", "Helvetica Neue", Arial, sans-serif`;
  g.fillText(text, w / 2, h * 0.54, w * 0.92);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  // emissive copy: numerals only, so they stay bright white in shade
  const e = document.createElement("canvas");
  e.width = w; e.height = h;
  const ge = e.getContext("2d");
  ge.fillStyle = "#000"; ge.fillRect(0, 0, w, h);
  ge.fillStyle = "#fff"; ge.textAlign = "center"; ge.textBaseline = "middle"; ge.font = g.font;
  ge.fillText(text, w / 2, h * 0.54, w * 0.92);
  const te = new THREE.CanvasTexture(e);
  te.colorSpace = THREE.SRGBColorSpace;
  return [t, te];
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

export function buildRobot(slot, team, alliance, type = "tall", { shadows = true } = {}) {
  const HOPPER = HOPPERS[type] || HOPPERS.tall, TOP = ROBOT_TYPES[type].height;
  const col = alliance === "red" ? COLORS.red : COLORS.blue;
  const css = alliance === "red" ? "#c81d2b" : "#1d4fc4";
  const mats = [];
  const mk = (o) => { const m = new THREE.MeshStandardMaterial(o); mats.push(m); return m; };
  const M = {
    bumper: mk({ color: alliance === "red" ? 0xc81d2b : 0x1d4fc4, roughness: 0.85 }),
    frame: mk({ color: 0x8e959d, roughness: 0.45, metalness: 0.6 }),
    deck: mk({ color: 0x2b2f35, roughness: 0.7 }),
    poly: mk({ color: 0xd8ecff, roughness: 0.1, transparent: true, opacity: 0.28, depthWrite: false, side: THREE.DoubleSide }),
    intake: mk({ color: 0xff7a1a, roughness: 0.5 }),
    wheel: mk({ color: 0x2bd46a, roughness: 0.6 }),
    hood: mk({ color: 0x30343a, roughness: 0.5, metalness: 0.3 }),
    fly: mk({ color: 0x777d85, roughness: 0.3, metalness: 0.7, emissive: 0xffd21a, emissiveIntensity: 0 }),
  };
  const root = new THREE.Group();     // position + heading
  const body = new THREE.Group();     // tilt on bumps
  root.add(body);
  const add = (geom, mat, x, y, z, parent = body) => {
    const m = new THREE.Mesh(geom, mat);
    m.position.set(x, y, z);
    m.castShadow = shadows; m.receiveShadow = shadows;
    parent.add(m);
    return m;
  };
  const H = ROBOT_HALF, T = BUMPER_T, F = ROBOT_FRAME / 2;
  const bh = BUMP_Z1 - BUMP_Z0, bz = (BUMP_Z0 + BUMP_Z1) / 2;
  // bumpers: front/back full width, sides between them
  add(new THREE.BoxGeometry(T, 2 * H, bh), M.bumper, H - T / 2, 0, bz);
  add(new THREE.BoxGeometry(T, 2 * H, bh), M.bumper, -H + T / 2, 0, bz);
  add(new THREE.BoxGeometry(2 * H - 2 * T, T, bh), M.bumper, 0, H - T / 2, bz);
  add(new THREE.BoxGeometry(2 * H - 2 * T, T, bh), M.bumper, 0, -H + T / 2, bz);
  // team numbers on all four sides
  const [tex, etex] = numberTexture(String(team || slot), css);
  const numMat = mk({ map: tex, emissive: 0xffffff, emissiveMap: etex, emissiveIntensity: 0.55, roughness: 0.85 });
  const pg = new THREE.PlaneGeometry(2 * H - 0.02, bh * 0.98);
  for (const [nx, ny] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
    const m = new THREE.Mesh(pg, numMat);
    m.position.set(nx * (H + 0.002), ny * (H + 0.002), bz);
    m.up.set(0, 0, 1);
    m.lookAt(m.position.x + nx, m.position.y + ny, bz);
    body.add(m);
  }
  // frame and deck
  add(new THREE.BoxGeometry(2 * F, 2 * F, 1.5 * IN), M.frame, 0, 0, BUMP_Z0 + 0.75 * IN);
  add(new THREE.BoxGeometry(2 * F - 0.02, 2 * F - 0.02, 0.01), M.deck, 0, 0, HOPPER.z0 - 0.005);
  // swerve wheels peeking out below the bumpers
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) {
    const w = add(new THREE.CylinderGeometry(2 * IN, 2 * IN, 1.5 * IN, 14), M.deck, sx * (F - 0.07), sy * (F - 0.07), 2 * IN);
    w.castShadow = false;
  }
  // hopper: clear walls with aluminium corner posts
  const hx = (HOPPER.x0 + HOPPER.x1) / 2, hy = 0, hw = HOPPER.x1 - HOPPER.x0, hd = HOPPER.y1 - HOPPER.y0, hz = HOPPER.z1 - HOPPER.z0;
  for (const [x, y, w, d] of [[HOPPER.x0, hy, 0.01, hd], [HOPPER.x1, hy, 0.01, hd], [hx, HOPPER.y0, hw, 0.01], [hx, HOPPER.y1, hw, 0.01]]) {
    const m = add(new THREE.BoxGeometry(w, d, hz), M.poly, x, y, HOPPER.z0 + hz / 2);
    m.castShadow = false;
  }
  for (const x of [HOPPER.x0, HOPPER.x1]) for (const y of [HOPPER.y0, HOPPER.y1]) add(new THREE.BoxGeometry(1 * IN, 1 * IN, hz), M.frame, x, y, HOPPER.z0 + hz / 2);
  for (const y of [HOPPER.y0, HOPPER.y1]) add(new THREE.BoxGeometry(hw, 1 * IN, 1 * IN), M.frame, hx, y, HOPPER.z1);
  // intake at the front: side plates and an orange roller with green compliant wheels just outside the bumper
  const ix = H + 2.2 * IN;
  for (const y of [-(F - 0.02), F - 0.02]) add(new THREE.BoxGeometry(H - HOPPER.x1 + 3 * IN, 0.5 * IN, 4 * IN), M.frame, (HOPPER.x1 + ix) / 2, y, 6 * IN);
  const roller = new THREE.Group();
  roller.userData.dyn = true;
  roller.position.set(ix, 0, 4.2 * IN);
  body.add(roller);
  add(new THREE.CylinderGeometry(1 * IN, 1 * IN, 2 * F - 0.04, 12), M.intake, 0, 0, 0, roller);
  for (let k = -3; k <= 3; k++) add(new THREE.CylinderGeometry(2 * IN, 2 * IN, 0.8 * IN, 10), M.wheel, 0, k * 0.08, 0, roller);
  // shooter at the back: two side plates, a flywheel across the top and a hood curving forward (fires forward, up);
  // its top is the robot's height (29.5 in tall, 21.5 in low)
  const sh = new THREE.Group();
  sh.position.set(-0.275, 0, 0);
  body.add(sh);
  const plateH = TOP - 0.03 - HOPPER.z0;
  for (const y of [-0.24, 0.24]) add(new THREE.BoxGeometry(0.13, 0.012, plateH), M.hood, 0, y, HOPPER.z0 + plateH / 2, sh);
  const fly = add(new THREE.CylinderGeometry(2 * IN, 2 * IN, 0.46, 18), M.fly, 0.0, 0, TOP - 0.085, sh);
  fly.userData.dyn = true;
  const hood = add(new THREE.BoxGeometry(0.24, 0.5, 0.014), M.hood, 0.07, 0, TOP - 0.03, sh);
  hood.rotation.y = 0.28;
  add(new THREE.BoxGeometry(0.11, 0.5, 0.014), M.hood, -0.03, 0, HOPPER.z0 + plateH * 0.5, sh).rotation.y = -1.1;
  // shooting flash at the hood exit
  const flash = new THREE.Mesh(new THREE.RingGeometry(0.05, 0.12, 24), new THREE.MeshBasicMaterial({ color: 0xffe14a, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }));
  flash.position.set(0.2, 0, TOP - 0.03);
  flash.rotation.y = Math.PI / 2;
  sh.add(flash);
  flash.userData.dyn = true;
  mergeByMaterial(body);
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
  // it can be found on the field without selecting it and does not read as a live robot (lines are one pixel wide at
  // any size, so they stay crisp in a small view where the faint body alone blends into the field)
  const boxG = new THREE.BoxGeometry(2 * H, 2 * H, TOP - BUMP_Z0);
  const outline = new THREE.LineSegments(new THREE.EdgesGeometry(boxG),
    new THREE.LineDashedMaterial({ color: new THREE.Color(lighten(css, 0.5)), dashSize: 0.12, gapSize: 0.07, transparent: true, opacity: 0, depthWrite: false }));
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
  // the bumper's number follows the label: the team number, or the slot label while the name is unknown (never a team
  // number the label does not show). Both texture pairs [map, emissive map] are kept, the slot pair made on first use;
  // switching is two pointer changes, no texture is rebuilt per frame
  const bumpTex = { team: [tex, etex] };
  let bumpKey = "team";
  let lookKey = null, nameState = null, nameKey = "C";
  // the meshes that cast a shadow when seen (a ghost casts none: a full shadow under a faint model reads as solid)
  const casters = [];
  body.traverse((o) => { if (o.isMesh && o.castShadow) casters.push(o); });
  let casting = true;
  return {
    slot, team, alliance, type, root, body, roller, fly, flyMat: M.fly, label: lab, ring, flash,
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
      const poly0 = level === LOOK.est ? FADE.est.poly : level === LOOK.ns ? mix(0.28, FADE.ns.poly) : 0.28;
      const tr = body0 < 1;
      for (const m of mats) {
        if (m === M.poly) { m.opacity = poly0; continue; }
        if (m.transparent !== tr) { m.transparent = tr; m.depthWrite = !tr; m.needsUpdate = true; }
        m.opacity = body0;
      }
      lab.material.opacity = lab0;
      outline.visible = level === LOOK.ns;
      outline.material.opacity = k;
      const cast = level !== LOOK.ns || k < 0.5;
      if (cast !== casting) { casting = cast; for (const o of casters) o.castShadow = cast && shadows; }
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
        if (!bumpTex[bk]) bumpTex[bk] = numberTexture(slot, css);
        [numMat.map, numMat.emissiveMap] = bumpTex[bk];
      }
    },
    // what the label shows now: { state, text } (state null: as always); bumper: the text on the model's bumper
    nameShown() { return { state: nameState, text: labText[nameKey], bumper: bumpKey === "slot" ? slot : String(team || slot) }; },
    disposeLabels() {
      for (const t of Object.values(labTex)) if (t !== lab.material.map) t.dispose();
      for (const pair of Object.values(bumpTex)) for (const t of pair) if (t !== numMat.map && t !== numMat.emissiveMap) t.dispose();
    },
  };
}

// local hopper slots for carried fuel, bottom layer first (as many as the robot type carries)
export function hopperSlots(type = "tall", max = ROBOT_TYPES[type].cap) {
  const HOPPER = HOPPERS[type] || HOPPERS.tall;
  const out = [], d = BALL_R * 2 + 0.006;
  const nx = Math.floor((HOPPER.x1 - HOPPER.x0) / d), ny = Math.floor((HOPPER.y1 - HOPPER.y0) / d);
  for (let k = 0; out.length < max; k++) {
    const z = HOPPER.z0 + BALL_R + k * (d * 0.71);
    const sh = k % 2 ? d * 0.45 : 0;
    for (let i = 0; i < nx && out.length < max; i++) for (let j = 0; j < ny && out.length < max; j++) {
      out.push([HOPPER.x0 + d / 2 + i * d + sh, HOPPER.y0 + d / 2 + j * d + sh, z]);
    }
  }
  return out;
}
