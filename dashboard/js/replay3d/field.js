// The REBUILT (FRC 2026) field built from primitives. Field frame (metres) is used directly as the world frame:
// x from the blue alliance wall (0) to the red wall (16.541), y across the field (0 = far guardrail as the broadcast
// camera sees it), z up. Footprints come from the project's field.json (= src/frc_vision_scout/field_geometry.py);
// heights and shapes from the 2026 game manual section 5 and the official field drawings (2026 Field Dimension
// Drawings: FE-2026 rev B sheets 4-6, HUB GE-26300 sheets 1-4, TRENCH GE-26200); anything marked "est." is estimated.
import * as THREE from "./three.js";
import { IN } from "./sim.js";

export const COLORS = { red: 0xd0202e, blue: 0x1d56d6, redDark: 0x6e1a22, blueDark: 0x1a2f6e, fuel: 0xf3c614 };

// AprilTags [WPILib 2026-rebuilt-welded.json, as field_geometry.TAGS]: id: [x, y, z, yaw deg]
const TAGS = {
  1: [11.87798, 7.424776, 0.889, 180], 2: [11.915419, 4.63804, 1.12395, 90], 3: [11.311865, 4.390238, 1.12395, 180],
  4: [11.311865, 4.034638, 1.12395, 180], 5: [11.915419, 3.431235, 1.12395, 270], 6: [11.87798, 0.6445, 0.889, 180],
  7: [11.952884, 0.6445, 0.889, 0], 8: [12.271019, 3.431235, 1.12395, 270], 9: [12.519177, 3.679038, 1.12395, 0],
  10: [12.519177, 4.034638, 1.12395, 0], 11: [12.271019, 4.63804, 1.12395, 90], 12: [11.952884, 7.424776, 0.889, 0],
  13: [16.533317, 7.403313, 0.55245, 180], 14: [16.533317, 6.971513, 0.55245, 180], 15: [16.532962, 4.323563, 0.55245, 180],
  16: [16.532962, 3.891763, 0.55245, 180], 17: [4.663084, 0.6445, 0.889, 0], 18: [4.625619, 3.431235, 1.12395, 270],
  19: [5.229174, 3.679038, 1.12395, 0], 20: [5.229174, 4.034638, 1.12395, 0], 21: [4.625619, 4.63804, 1.12395, 90],
  22: [4.663084, 7.424776, 0.889, 0], 23: [4.58818, 7.424776, 0.889, 180], 24: [4.270019, 4.63804, 1.12395, 90],
  25: [4.021861, 4.390238, 1.12395, 180], 26: [4.021861, 4.034638, 1.12395, 180], 27: [4.270019, 3.431235, 1.12395, 270],
  28: [4.58818, 0.6445, 0.889, 180], 29: [0.007747, 0.665963, 0.55245, 0], 30: [0.007747, 1.097763, 0.55245, 0],
  31: [0.008077, 3.745713, 0.55245, 0], 32: [0.008077, 4.177513, 0.55245, 0],
};

function canvasTex(w, h, draw, { repeat = null, srgb = true } = {}) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); }
  t.anisotropy = 4;
  return t;
}

export function buildField(geo, opts = {}) {
  const { L, W } = geo;
  const root = new THREE.Group();
  const refs = { hubRim: {}, hubGlow: {}, hubPanels: {} };
  const shadow = opts.shadows !== false;

  const add = (geom, mat, x, y, z, parent = root, cast = true) => {
    const m = new THREE.Mesh(geom, mat);
    m.position.set(x, y, z);
    m.castShadow = cast && shadow; m.receiveShadow = shadow;
    parent.add(m);
    return m;
  };
  // box by extents
  const boxX = (x0, x1, y0, y1, z0, z1, mat, parent = root, cast = true) =>
    add(new THREE.BoxGeometry(Math.abs(x1 - x0), Math.abs(y1 - y0), Math.abs(z1 - z0)), mat,
      (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, parent, cast);

  // ---------------------------------------------------------------- materials
  const M = {
    arena: new THREE.MeshStandardMaterial({ color: 0x14171c, roughness: 0.95 }),
    carpet: new THREE.MeshStandardMaterial({
      color: 0xffffff, roughness: 1,
      map: canvasTex(256, 256, (g, w, h) => {
        g.fillStyle = "#4e545b"; g.fillRect(0, 0, w, h);
        for (let k = 0; k < 9000; k++) {
          const v = 70 + Math.floor(Math.random() * 30);
          g.fillStyle = `rgba(${v},${v + 4},${v + 8},0.35)`;
          g.fillRect(Math.random() * w, Math.random() * h, 1.5, 1.5);
        }
      }, { repeat: [24, 12] }),
    }),
    alu: new THREE.MeshStandardMaterial({ color: 0xa9b0b8, roughness: 0.45, metalness: 0.6 }),
    steel: new THREE.MeshStandardMaterial({ color: 0x5d636b, roughness: 0.6, metalness: 0.5 }),
    dark: new THREE.MeshStandardMaterial({ color: 0x24272d, roughness: 0.8, metalness: 0.2 }),
    black: new THREE.MeshStandardMaterial({ color: 0x0b0c0e, roughness: 0.9 }),
    poly: new THREE.MeshStandardMaterial({ color: 0xcfe3ff, roughness: 0.1, metalness: 0, transparent: true, opacity: 0.13, depthWrite: false, side: THREE.DoubleSide }),
    diamond: new THREE.MeshStandardMaterial({
      color: 0xffffff, roughness: 0.4, metalness: 0.7,
      map: canvasTex(64, 64, (g, w, h) => {
        g.fillStyle = "#8d939b"; g.fillRect(0, 0, w, h);
        g.strokeStyle = "#b8bec6"; g.lineWidth = 3;
        for (const [x, y] of [[16, 16], [48, 48]]) { g.beginPath(); g.moveTo(x - 7, y + 7); g.lineTo(x + 7, y - 7); g.stroke(); }
        g.strokeStyle = "#6c727a";
        for (const [x, y] of [[48, 16], [16, 48]]) { g.beginPath(); g.moveTo(x - 7, y - 7); g.lineTo(x + 7, y + 7); g.stroke(); }
      }, { repeat: [30, 2] }),
    }),
    white: new THREE.MeshStandardMaterial({ color: 0xf2f2f2, roughness: 0.6 }),
    hdpe: new THREE.MeshStandardMaterial({ color: 0xa9aca8, roughness: 0.75 }),
  };
  // shared alliance materials (shared so the static field can be merged into few draw calls); unique when animated
  const alNew = (a, k = 1) => new THREE.MeshStandardMaterial({ color: a === "red" ? COLORS.red : COLORS.blue, roughness: 0.55, metalness: 0.1, ...(k < 1 ? { transparent: true, opacity: k } : {}) });
  const alCache = { red: alNew("red"), blue: alNew("blue") };
  const al = (a, k = 1) => (k < 1 ? alNew(a, k) : alCache[a]);
  const darkCache = {
    red: new THREE.MeshStandardMaterial({ color: COLORS.redDark, roughness: 0.7 }),
    blue: new THREE.MeshStandardMaterial({ color: COLORS.blueDark, roughness: 0.7 }),
  };
  const alDark = (a) => darkCache[a];

  // ---------------------------------------------------------------- floor, carpet, tape
  add(new THREE.PlaneGeometry(80, 60), M.arena, L / 2, W / 2, -0.01, root, false);
  add(new THREE.PlaneGeometry(L, W), M.carpet, L / 2, W / 2, 0, root, false);
  const tape = (x0, x1, y0, y1, color) => {
    const m = add(new THREE.PlaneGeometry(x1 - x0, y1 - y0), new THREE.MeshStandardMaterial({ color, roughness: 0.7 }),
      (x0 + x1) / 2, (y0 + y1) / 2, 0.002, root, false);
    return m;
  };
  const tw = 2 * IN;
  tape(geo.cx - tw / 2, geo.cx + tw / 2, 0, W, 0xf4f4f4);                       // CENTER LINE [5.3]
  const zb = geo.zb;
  tape(zb.blue_alliance_zone[1] - tw, zb.blue_alliance_zone[1], 0, W, COLORS.blue); // ALLIANCE ZONE / starting line
  tape(zb.red_alliance_zone[0], zb.red_alliance_zone[0] + tw, 0, W, COLORS.red);

  // ---------------------------------------------------------------- guardrails (20 in polycarbonate) [5.2]
  const GR = 20 * IN;
  for (const y of [0, W]) {
    const o = y === 0 ? -1 : 1;
    boxX(0, L, y + o * 0.005, y + o * 0.03, 0, 1.2 * IN, M.alu);
    boxX(0, L, y + o * 0.005, y + o * 0.04, GR - 1.5 * IN, GR, M.alu);
    const p = add(new THREE.PlaneGeometry(L, GR), M.poly, L / 2, y + o * 0.02, GR / 2, root, false);
    p.rotation.x = Math.PI / 2;
    for (let x = 0; x <= L + 0.01; x += L / 8) boxX(x - 0.02, x + 0.02, y + o * 0.005, y + o * 0.05, 0, GR, M.alu);
  }

  // ---------------------------------------------------------------- alliance walls and driver stations [5.9]
  // Along each wall, from the OUTPOST end: OUTPOST, DRIVER STATION 3, TOWER WALL, DRIVER STATION 2, DRIVER STATION 1
  // (manual Figure 5-14; spans from FE-2026 sheets 3 and 7, see geo.stations in sim.js). Each station [5.9.1, Figure
  // 5-15]: a 36.8 in diamond plate base, a 42 in clear sheet and a top rail, 78 in overall; a 6 in sponsor panel with its
  // top at 42.9 in; on the drivers' side a 69 x 12.25 in aluminium shelf; a team sign (team number in the alliance
  // colour on the FIELD side) and a team LED stack centred at the top; the timer in station 2 only. Supports stand at
  // the station edges (FE-2026-02: 4 Driver Station Support Assy + 1 corner support per wall).
  // Estimated (no dimension given): shelf top at the top of the diamond plate, support and rail sections, the sign,
  // LED stack and timer sizes, the OUTPOST's face above its base.
  const DS_BASE = 36.8 * IN, DS_TOP = 78 * IN, SPON0 = 36.9 * IN, SPON1 = 42.9 * IN, SHELF_W = 69 * IN, SHELF_D = 12.25 * IN;
  const SHELF_Z = DS_BASE, SIGN_W = 28 * IN, SIGN_H = 10 * IN;
  refs.dsSign = { red: {}, blue: {} };
  for (const a of ["blue", "red"]) {
    const x = a === "blue" ? 0 : L, o = a === "blue" ? -1 : 1, S = geo.stations[a];
    const g = new THREE.Group();
    root.add(g);
    const post = (y, z1 = DS_TOP) => boxX(x, x + o * 0.06, y - 0.025, y + 0.025, 0, z1, M.alu, g);
    for (const n of [1, 2, 3]) {
      const { y0, y1, yc } = S[n], wd = y1 - y0;
      boxX(x, x + o * 0.05, y0, y1, 0, DS_BASE, M.diamond, g);
      boxX(x, x - o * 0.008, y0 + 0.04, y1 - 0.04, SPON0, SPON1, M.white, g, false);          // sponsor panel (field side)
      const p = add(new THREE.PlaneGeometry(wd, DS_TOP - DS_BASE), M.poly, x + o * 0.03, yc, (DS_BASE + DS_TOP) / 2, g, false);
      p.rotation.set(Math.PI / 2, Math.PI / 2, 0);
      boxX(x, x + o * 0.06, y0, y1, DS_TOP - 1.5 * IN, DS_TOP, M.alu, g);                      // top rail
      post(y0); post(y1);
      // shelf and its two supports, on the drivers' side
      boxX(x + o * 0.05, x + o * (0.05 + SHELF_D), yc - SHELF_W / 2, yc + SHELF_W / 2, SHELF_Z - 1 * IN, SHELF_Z, M.steel, g);
      for (const dy of [-1, 1]) boxX(x + o * 0.05, x + o * (0.05 + SHELF_D), yc + dy * (SHELF_W / 2 - 3 * IN) - 0.6 * IN, yc + dy * (SHELF_W / 2 - 3 * IN) + 0.6 * IN, 4 * IN, SHELF_Z - 1 * IN, M.alu, g);
      // team sign on the top rail: the FIELD-facing side shows the team number (texture set by the page)
      boxX(x, x + o * 0.06, yc - SIGN_W / 2, yc + SIGN_W / 2, DS_TOP, DS_TOP + SIGN_H, M.black, g);
      const signMat = new THREE.MeshBasicMaterial({ color: 0x111111 });
      const sign = add(new THREE.PlaneGeometry(SIGN_W - 1 * IN, SIGN_H - 1 * IN), signMat, x - o * 0.002, yc, DS_TOP + SIGN_H / 2, g, false);
      sign.up.set(0, 0, 1); sign.lookAt(x - o * 1, yc, DS_TOP + SIGN_H / 2);
      refs.dsSign[a][n] = signMat;
      // team LED stack (2 alliance-coloured, 1 amber) centred on top of the sign
      for (let k = 0; k < 3; k++) add(new THREE.CylinderGeometry(1.2 * IN, 1.2 * IN, 2 * IN, 12), k < 2 ? al(a) : new THREE.MeshStandardMaterial({ color: 0xffb000, emissive: 0x4a3000 }), x + o * 0.03, yc, DS_TOP + SIGN_H + (5 - 2 * k) * IN, g).rotation.x = Math.PI / 2;
      if (n === 2) boxX(x, x + o * 0.06, yc + SIGN_W / 2 + 2 * IN, yc + SIGN_W / 2 + 20 * IN, DS_TOP, DS_TOP + 8 * IN, M.black, g); // timer
      // a dark silhouette for each driver, standing behind the shelf (scenery)
      for (const dy of [-0.45, 0.45]) {
        const body = add(new THREE.CylinderGeometry(0.17, 0.2, 1.1, 10), M.black, x + o * 0.75, yc + dy, 0.55, g);
        body.rotation.x = Math.PI / 2;
        add(new THREE.SphereGeometry(0.11, 12, 8), M.black, x + o * 0.75, yc + dy, 1.22, g);
      }
    }
    // the OUTPOST's face on the wall line (its openings and box: outposts section below); corner support
    const op = S.outpost;
    boxX(x, x + o * 0.05, op.y0, op.y1, 0, DS_BASE, M.diamond, g);
    const pp = add(new THREE.PlaneGeometry(op.y1 - op.y0, 1.6 - DS_BASE), M.poly, x + o * 0.03, (op.y0 + op.y1) / 2, (DS_BASE + 1.6) / 2, g, false);
    pp.rotation.set(Math.PI / 2, Math.PI / 2, 0);
    post(op.y0 < 0.01 ? op.y0 + 0.025 : op.y1 - 0.025, 1.6);
    // a floor behind the wall
    add(new THREE.PlaneGeometry(3.2, W + 2), M.dark, x + o * 1.6, W / 2, -0.005, g, false);
  }

  // ---------------------------------------------------------------- hubs [5.4; drawing GE-26300 sheets 1-4]
  // Body 47 x 47 x 49.75 in; hexagonal opening, top edge 72.000 in, 41.93 in across the flats (outside), corners toward
  // the alliance wall and the neutral zone; net frame 58.41 in wide, top bar 120.36 in high and 10.26 in behind the
  // neutral-zone face; AprilTags at 44.25 in (WPILib poses below). Sides (facing the guardrails): black panels with the
  // teal game graphic; alliance-wall face and neutral-zone face: black band with the tags over clear polycarbonate.
  // Estimated (scaled from the drawings, no dimension given): roof (47 -> 40 in square, 49.75 -> 57 in), funnel
  // bottom (32 in across the flats at 57 in), inner opening 23.3 in, net loop at 65 in, exits (four 8.5 x 7 in
  // openings in a band 30-39.5 in high on the neutral-zone face), the internal ramp and the poles' exact ends.
  const HUB = 47 * IN, BODY_H = 49.75 * IN, TOP_H = 72 * IN, FLATS = 41.93 * IN, FLATS_BOT = 32 * IN, FLATS_IN = 23.3 * IN;
  const ROOF_H = 57 * IN, ROOF_TOP = 40 * IN, NET_W = 58.41 * IN, NET_TOP = 120.36 * IN, NET_BACK = 10.26 * IN, LOOP_Z = 65 * IN;
  const EXIT_Z0 = 30 * IN, EXIT_Z1 = 39.5 * IN, SKIRT = 4 * IN;
  const hexR = (flats) => flats / Math.sqrt(3);          // circumradius of a hexagon from its across-flats size
  const netTex = canvasTex(128, 128, (g, w, h) => {
    g.fillStyle = "rgba(60,62,66,0.28)"; g.fillRect(0, 0, w, h);
    g.strokeStyle = "rgba(20,20,22,0.9)"; g.lineWidth = 2;
    for (let k = 0; k <= w; k += 16) { g.beginPath(); g.moveTo(k, 0); g.lineTo(k, h); g.stroke(); g.beginPath(); g.moveTo(0, k); g.lineTo(w, k); g.stroke(); }
  }, { repeat: [6, 7] });
  const netMat = new THREE.MeshStandardMaterial({ map: netTex, transparent: true, depthWrite: false, side: THREE.DoubleSide, roughness: 1 });
  const tealTex = canvasTex(256, 192, (g, w, h) => {
    g.fillStyle = "#3d7f8c"; g.fillRect(0, 0, w, h);
    g.strokeStyle = "#9fd3dc"; g.setLineDash([10, 7]); g.lineWidth = 4; g.strokeRect(10, 10, w - 20, h - 20);
    g.fillStyle = "rgba(0,0,0,0.18)"; g.beginPath(); g.moveTo(0, h); g.lineTo(w * 0.5, h * 0.72); g.lineTo(w, h); g.fill();
  });
  const tealMat = new THREE.MeshStandardMaterial({ map: tealTex, roughness: 0.6 });
  const holeMat = new THREE.MeshStandardMaterial({ color: 0x050506, roughness: 1 });
  const pole = (p, q, r, mat, parent) => {          // a round tube between two points
    const a = new THREE.Vector3(...p), b = new THREE.Vector3(...q), len = a.distanceTo(b);
    const m = add(new THREE.CylinderGeometry(r, r, len, 10), mat, (a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2, parent);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
    return m;
  };
  const plane = (w, h, mat, x, y, z, nx, ny, parent) => {   // a w x h panel at (x, y, z) facing (nx, ny, 0)
    const m = add(new THREE.PlaneGeometry(w, h), mat, x, y, z, parent, false);
    m.up.set(0, 0, 1);
    m.lookAt(x + nx, y + ny, z);
    return m;
  };
  refs.hubEdges = [];
  for (const a of ["blue", "red"]) {
    const [hx, hy] = geo.hub[a], sg = geo.toNeutral[a], H2 = HUB / 2;
    const g = new THREE.Group();
    root.add(g);
    // base skirt and corner posts
    boxX(hx - H2, hx + H2, hy - H2, hy + H2, 0, SKIRT, M.black, g);
    for (const dx of [-1, 1]) for (const dy of [-1, 1]) {
      const px = hx + dx * (H2 - 0.75 * IN), py = hy + dy * (H2 - 0.75 * IN);
      boxX(px - 0.75 * IN, px + 0.75 * IN, py - 0.75 * IN, py + 0.75 * IN, 0, BODY_H, M.alu, g);
    }
    // sides (guardrail-facing): black walls with the teal graphic
    for (const dy of [-1, 1]) {
      boxX(hx - H2, hx + H2, hy + dy * (H2 - 0.4 * IN), hy + dy * H2, SKIRT, BODY_H, M.black, g);
      plane(40 * IN, 28 * IN, tealMat, hx, hy + dy * (H2 + 0.003), 8 * IN + 14 * IN, 0, dy, g);
    }
    // alliance-wall face and neutral-zone face: black band (tags) over clear polycarbonate
    for (const dx of [-1, 1]) {
      const fx = hx + dx * H2, back = dx === sg;
      boxX(fx - dx * 0.4 * IN, fx, hy - H2, hy + H2, EXIT_Z1, BODY_H, M.black, g);
      if (back) {
        // the four exits: dark openings in a black strip, each with a white ramp lip
        boxX(fx - dx * 0.4 * IN, fx, hy - H2, hy + H2, EXIT_Z0 - 1 * IN, EXIT_Z0, M.black, g);
        for (let k = 0; k < 4; k++) {
          const ey = hy + (k - 1.5) * 10.5 * IN;
          boxX(fx - dx * 3 * IN, fx - dx * 0.2 * IN, ey - 4.25 * IN, ey + 4.25 * IN, EXIT_Z0, EXIT_Z1, holeMat, g, false);
          const lip = add(new THREE.BoxGeometry(3.5 * IN, 8.5 * IN, 0.3 * IN), M.white, fx + dx * 1.4 * IN, ey, EXIT_Z0 - 0.2 * IN, g);
          lip.rotation.y = dx * 0.35;
          if (k < 3) boxX(fx - dx * 0.4 * IN, fx, ey + 4.25 * IN, ey + 6.25 * IN, EXIT_Z0, EXIT_Z1, M.black, g);
        }
        boxX(fx - dx * 0.4 * IN, fx, hy - H2, hy - 15.25 * IN, EXIT_Z0, EXIT_Z1, M.black, g);
        boxX(fx - dx * 0.4 * IN, fx, hy + 15.25 * IN, hy + H2, EXIT_Z0, EXIT_Z1, M.black, g);
      }
      const z1 = back ? EXIT_Z0 - 1 * IN : EXIT_Z1;
      plane(HUB - 2 * IN, z1 - SKIRT, M.poly, fx + dx * 0.002, hy, (SKIRT + z1) / 2, dx, 0, g);
      // internal frame seen through the clear panel
      for (const z of [14 * IN, 26 * IN]) boxX(fx - dx * 2 * IN, fx - dx * 1 * IN, hy - H2, hy + H2, z, z + 1.2 * IN, M.alu, g);
    }
    // internal ramp: from the funnel bottom down to the exits on the neutral-zone side (est.)
    {
      const run = HUB - 4 * IN, drop = 47 * IN - EXIT_Z0, len = Math.hypot(run, drop);
      const r = add(new THREE.BoxGeometry(len, HUB - 3 * IN, 0.4 * IN), M.hdpe, hx, hy, (47 * IN + EXIT_Z0) / 2, g, false);
      r.rotation.y = sg * Math.atan2(drop, run);
    }
    // roof: four sloped panels up to the alliance-coloured top plate
    const roof = new THREE.CylinderGeometry(ROOF_TOP / Math.SQRT2, HUB / Math.SQRT2, ROOF_H - BODY_H, 4, 1, true);
    roof.rotateX(Math.PI / 2); roof.rotateZ(Math.PI / 4);
    add(roof, M.white, hx, hy, (BODY_H + ROOF_H) / 2, g).material.side = THREE.DoubleSide;
    const plateShape = new THREE.Shape();
    plateShape.moveTo(-ROOF_TOP / 2, -ROOF_TOP / 2); plateShape.lineTo(ROOF_TOP / 2, -ROOF_TOP / 2); plateShape.lineTo(ROOF_TOP / 2, ROOF_TOP / 2); plateShape.lineTo(-ROOF_TOP / 2, ROOF_TOP / 2);
    const hole = new THREE.Path(), ri = hexR(FLATS_IN);
    for (let k = 0; k <= 6; k++) { const t = (k * Math.PI) / 3; k ? hole.lineTo(ri * Math.cos(t), ri * Math.sin(t)) : hole.moveTo(ri * Math.cos(t), ri * Math.sin(t)); }
    plateShape.holes.push(hole);
    const panel = alNew(a);
    refs.hubPanels[a] = panel;
    add(new THREE.ShapeGeometry(plateShape), panel, hx, hy, ROOF_H + 0.003, g, false);
    add(new THREE.CircleGeometry(ri, 6), M.black, hx, hy, ROOF_H - 0.03, g, false);   // looking into the hub: dark
    // the clear hexagonal funnel up to the opening (corners toward the walls)
    const fun = new THREE.CylinderGeometry(hexR(FLATS), hexR(FLATS_BOT), TOP_H - ROOF_H, 6, 1, true);
    fun.rotateX(Math.PI / 2); fun.rotateZ(Math.PI / 6);
    const fm = add(fun, new THREE.MeshStandardMaterial({ color: 0xd6e6f5, roughness: 0.1, transparent: true, opacity: 0.3, depthWrite: false, side: THREE.DoubleSide }), hx, hy, (ROOF_H + TOP_H) / 2, g, false);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(fun), new THREE.LineBasicMaterial({ color: 0x9aa3ad }));
    edges.position.copy(fm.position);
    g.add(edges);
    // rim (lights up while this hub counts) and a glow above it
    const rimMat = new THREE.MeshStandardMaterial({ color: 0xb8c0c8, emissive: a === "red" ? 0xff2030 : 0x2a6bff, emissiveIntensity: 0.0, roughness: 0.4, metalness: 0.5 });
    add(new THREE.TorusGeometry(hexR(FLATS), 0.6 * IN, 6, 6), rimMat, hx, hy, TOP_H, g, false);
    refs.hubRim[a] = rimMat;
    const glow = add(new THREE.CircleGeometry(hexR(FLATS) + 0.2, 6), new THREE.MeshBasicMaterial({ color: a === "red" ? 0xff3344 : 0x3377ff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }), hx, hy, TOP_H + 0.01, g, false);
    refs.hubGlow[a] = glow.material;
    // net frame on the neutral-zone side: long poles from the body's sides to the top bar, short braces, the loop
    const xr = hx + sg * (H2 + NET_BACK), yN = NET_W / 2, R = 0.75 * IN, x7 = hx + sg * 7.3 * IN;
    for (const dy of [-1, 1]) {
      const y = hy + dy * yN;
      boxX(hx - sg * 12 * IN, hx + sg * H2, y - dy * 5.7 * IN, y, BODY_H, BODY_H + 2 * IN, M.steel, g);    // side frame
      pole([hx + sg * 1 * IN, y, BODY_H + 1 * IN], [xr, y, NET_TOP], R, M.steel, g);                     // long pole
      pole([hx + sg * 19.5 * IN, y, BODY_H + 1 * IN], [hx + sg * 28 * IN, y, 103 * IN], R, M.steel, g);   // short pole
      pole([x7, y, LOOP_Z], [xr, y, LOOP_Z], R, M.steel, g);                                             // loop arm
    }
    pole([xr, hy - yN, NET_TOP], [xr, hy + yN, NET_TOP], R, M.steel, g);                                 // top bar
    pole([xr, hy - yN, LOOP_Z], [xr, hy + yN, LOOP_Z], R, M.steel, g);                                   // loop, back
    const back = add(new THREE.PlaneGeometry(NET_W, NET_TOP - LOOP_Z), netMat, xr, hy, (NET_TOP + LOOP_Z) / 2, g, false);
    back.rotation.set(Math.PI / 2, Math.PI / 2, 0);
    for (const dy of [-1, 1]) {
      const y = hy + dy * yN, tri = new THREE.BufferGeometry();
      tri.setAttribute("position", new THREE.Float32BufferAttribute([x7, y, LOOP_Z, xr, y, LOOP_Z, xr, y, NET_TOP], 3));
      tri.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, 0.5, 0, 0.5, 1.2], 2));
      tri.computeVertexNormals();
      add(tri, netMat, 0, 0, 0, g, false);
    }
  }

  // ---------------------------------------------------------------- bumps [5.5]: 73 x 44.4 x 6.513 in, 15 deg ramps
  for (const b of geo.bumps) {
    const d = b.x1 - b.x0, h = geo.BUMP_H, r = geo.BUMP_RUN;
    const s = new THREE.Shape();
    s.moveTo(0, 0); s.lineTo(r, h); s.lineTo(d - r, h); s.lineTo(d, 0); s.lineTo(0, 0);
    const eg = new THREE.ExtrudeGeometry(s, { depth: b.y1 - b.y0, bevelEnabled: false });
    eg.rotateX(Math.PI / 2);
    const m = add(eg, M.hdpe, b.x0, b.y1, 0, root, true);
    m.castShadow = false;
    // alliance-coloured flat top and side caps
    boxX(b.x0 + r, b.x1 - r, b.y0 + 0.01, b.y1 - 0.01, h, h + 0.004, al(b.alliance), root, false);
    for (const y of [b.y0, b.y1]) boxX(b.x0 + 0.05, b.x1 - 0.05, y - 0.01, y + 0.01, 0, h * 0.8, alDark(b.alliance), root, false);
  }

  // ---------------------------------------------------------------- trenches [5.6; FE-2026 sheets 4-6, GE-26200]
  // One arm across the lane from the guardrail to a post at the bump: 22.25 in clear underneath, 50.34 in (welded
  // field; 50.67 in on sheet 4) from the guardrail to the post, the post 12.00 in wide, the AprilTag panel on top of the
  // arm (tag centre 35.00 in high, 24.97 in from the post; the panel's top is the 40.25 in overall height).
  // Estimated (scaled from the plan and section views): arm 5.8 in wide and 4 in deep, the post's base, gussets and
  // hinge block, the guardrail support.
  const TR_CLR = 22.25 * IN, ARM_W = 5.8 * IN, ARM_D = 4 * IN, POST_W = 12 * IN, LANE = 50.34 * IN, TAG_Z = 35 * IN;
  for (const e of geo.field.elements.filter((q) => q.kind === "trench")) {
    const xs = e.poly.map((p) => p[0]), ys = e.poly.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), xc = (x0 + x1) / 2;
    const far = Math.min(...ys) < 0.1, gy = far ? 0 : W, dir = far ? 1 : -1;
    const yA = gy + dir * LANE, yB = gy + dir * (LANE + POST_W);
    const mat = al(e.alliance), dk = alDark(e.alliance);
    // post: low base along the bump edge, two sloped gussets, the centre post and the hinge block on top
    boxX(x0, x1, yA, yB, 0, 6.5 * IN, mat);
    for (const sx of [-1, 1]) {
      const xa = xc + sx * 21 * IN, xb = xc + sx * 5 * IN, za = 6.5 * IN, zb2 = 19 * IN;
      const len = Math.hypot(xb - xa, zb2 - za);
      const gu = add(new THREE.BoxGeometry(len, POST_W - 1 * IN, 1.5 * IN), dk, (xa + xb) / 2, (yA + yB) / 2, (za + zb2) / 2);
      gu.rotation.y = -Math.atan2(zb2 - za, xb - xa);
    }
    boxX(xc - 5 * IN, xc + 5 * IN, yA, yB, 6.5 * IN, 18.7 * IN, mat);
    boxX(xc - 5 * IN, xc + 5 * IN, yA, yB, 18.7 * IN, TR_CLR + ARM_D, M.dark);
    // the arm robots drive under, resting on a support at the guardrail
    boxX(xc - ARM_W / 2, xc + ARM_W / 2, gy - dir * 1 * IN, yA, TR_CLR, TR_CLR + ARM_D, mat);
    boxX(xc - 2 * IN, xc + 2 * IN, gy + dir * 0.3 * IN, gy + dir * 2.5 * IN, 0, TR_CLR, M.alu);
    boxX(xc - 3 * IN, xc + 3 * IN, gy + dir * 0.3 * IN, gy + dir * 6 * IN, 0, 0.5 * IN, M.alu, root, false);
    // AprilTag panel on the arm (tags themselves: WPILib poses below)
    const ty = gy + dir * (LANE - 24.97 * IN);
    boxX(xc - 1.4 * IN, xc + 1.4 * IN, ty - 5.25 * IN, ty + 5.25 * IN, TAG_Z - 5.25 * IN, TAG_Z + 5.25 * IN, M.white);
    for (const dy of [-1, 1]) boxX(xc - 1 * IN, xc + 1 * IN, ty + dy * 4 * IN - 0.5 * IN, ty + dy * 4 * IN + 0.5 * IN, TR_CLR + ARM_D, TAG_Z - 5.25 * IN, M.alu);
  }

  // ---------------------------------------------------------------- towers [5.8] (scenery only)
  const UPR_H = 72.1 * IN, RUNGS = [27, 45, 63].map((v) => v * IN), RUNG_R = 1.66 / 2 * IN;
  for (const a of ["blue", "red"]) {
    const tb = geo.towerBox[a], o = a === "blue" ? 1 : -1, wallX = a === "blue" ? 0 : L;
    const up = geo.field.tower_uprights[a], yc = (tb.y0 + tb.y1) / 2;
    boxX(wallX, wallX + o * 45.18 * IN, yc - 19.5 * IN, yc + 19.5 * IN, 0, 0.5 * IN, M.diamond);  // tower base
    // back frame against the wall
    boxX(wallX + o * 0.01, wallX + o * 0.06, tb.y0, tb.y1, 0.01, 78.25 * IN, M.black, root, false);   // TOWER WALL (black, Figure 5-14)
    for (const y of [tb.y0 + 0.03, tb.y1 - 0.03]) boxX(wallX + o * 0.01, wallX + o * 0.07, y - 0.03, y + 0.03, 0, 78.25 * IN, al(a));
    boxX(wallX + o * 0.01, wallX + o * 0.07, tb.y0, tb.y1, 78.25 * IN - 0.06, 78.25 * IN, al(a));
    for (const k of ["near", "far"]) {
      const [ux, uy] = up[k];
      boxX(ux - 1.75 * IN, ux + 1.75 * IN, uy - 0.75 * IN, uy + 0.75 * IN, 0.25 * IN, UPR_H, M.alu);
      boxX(wallX + o * 0.06, ux, uy - 0.75 * IN, uy + 0.75 * IN, UPR_H - 2 * IN, UPR_H, M.alu);   // top beam (est.)
    }
    const span = Math.abs(up.near[1] - up.far[1]) + 1.5 * IN + 2 * 5.875 * IN;
    for (const z of RUNGS) {
      const rg = add(new THREE.CylinderGeometry(RUNG_R, RUNG_R, span, 12), M.steel, up.near[0], (up.near[1] + up.far[1]) / 2, z);
      rg.castShadow = false;
    }
  }

  // ---------------------------------------------------------------- depots [5.7]: 42 x 27 in, 3 x 1.125 in barriers
  for (const a of ["blue", "red"]) {
    const b = geo.depotBox[a], h = 1.125 * IN, t = 3 * IN, inner = a === "blue" ? b.x1 : b.x0, o = a === "blue" ? -1 : 1;
    const mat = alDark(a);
    boxX(b.x0, b.x1, b.y0, b.y0 + t, 0, h, mat, root, false);
    boxX(b.x0, b.x1, b.y1 - t, b.y1, 0, h, mat, root, false);
    boxX(inner, inner + o * t, b.y0, b.y1, 0, h, mat, root, false);
  }

  // ---------------------------------------------------------------- outposts [5.9.2]: floor opening + chute behind the wall
  refs.chute = {};
  for (const a of ["blue", "red"]) {
    const o = geo.outpost[a], out = a === "blue" ? -1 : 1, x = o.x, yc = o.y, w = 36 * IN, depth = 1.1, hgt = 1.6;
    const g = new THREE.Group(); root.add(g);
    // floor opening (32 x 7 in) and feed opening (31.8 x 7 in, bottom at 28.1 in) in the wall: dark slots
    boxX(x + out * 0.0, x + out * 0.065, yc - 16 * IN, yc + 16 * IN, 0.005, 7 * IN, M.black, g, false);
    boxX(x + out * 0.0, x + out * 0.065, yc - 15.9 * IN, yc + 15.9 * IN, 28.1 * IN, 35.1 * IN, M.black, g, false);
    // the outpost box behind the wall (size est.)
    for (const y of [yc - w / 2, yc + w / 2]) boxX(x + out * 0.06, x + out * depth, y - 0.02, y + 0.02, 0, hgt, al(a), g);
    boxX(x + out * (depth - 0.04), x + out * depth, yc - w / 2, yc + w / 2, 0, hgt, M.poly, g, false);
    boxX(x + out * 0.06, x + out * depth, yc - w / 2, yc + w / 2, hgt - 0.04, hgt, al(a), g);
    // the chute: a 15 degree ramp rising away from the field, its low end at the feed opening
    const len = 0.95, ang = (15 * Math.PI) / 180;
    const ramp = add(new THREE.BoxGeometry(len, 31.8 * IN, 0.012), M.steel, x + out * (0.07 + (len / 2) * Math.cos(ang)), yc, 28.1 * IN + (len / 2) * Math.sin(ang) - 0.01, g, false);
    ramp.rotation.y = -out * ang;
    refs.chute[a] = { x, y: yc, out, ang, z0: 28.1 * IN };
    // human player silhouette
    const body = add(new THREE.CylinderGeometry(0.17, 0.2, 1.1, 10), M.black, x + out * (depth + 0.35), yc, 0.55, g);
    body.rotation.x = Math.PI / 2;
    add(new THREE.SphereGeometry(0.11, 12, 8), M.black, x + out * (depth + 0.35), yc, 1.22, g);
  }

  // ---------------------------------------------------------------- AprilTags (white panel + black square; pattern not real)
  const tagTex = canvasTex(64, 64, (g) => {
    g.fillStyle = "#fff"; g.fillRect(0, 0, 64, 64);
    g.fillStyle = "#000"; g.fillRect(6, 6, 52, 52);
    g.fillStyle = "#fff";
    let s = 7;
    for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) { s = (s * 9301 + 49297) % 233280; if (s / 233280 > 0.5) g.fillRect(12 + i * 6.7, 12 + j * 6.7, 6.7, 6.7); }
  });
  const tagMat = new THREE.MeshStandardMaterial({ map: tagTex, roughness: 0.7 });
  const tagGeom = new THREE.PlaneGeometry(8.125 * IN, 8.125 * IN);
  const backGeom = new THREE.PlaneGeometry(10.5 * IN, 10.5 * IN);
  for (const [x, y, z, yaw] of Object.values(TAGS)) {
    const nx = Math.cos((yaw * Math.PI) / 180), ny = Math.sin((yaw * Math.PI) / 180);
    const bk = new THREE.Mesh(backGeom, M.white);
    bk.position.set(x + nx * 0.004, y + ny * 0.004, z);
    bk.up.set(0, 0, 1);
    bk.lookAt(bk.position.x + nx, bk.position.y + ny, z);
    root.add(bk);
    const m = new THREE.Mesh(tagGeom, tagMat);
    m.position.set(x + nx * 0.007, y + ny * 0.007, z);
    m.up.set(0, 0, 1);
    m.lookAt(m.position.x + nx, m.position.y + ny, z);
    root.add(m);
  }
  mergeByMaterial(root);
  return { root, refs };
}

// Merge the static meshes under `root` into one mesh per material (and shadow flags), in root's local frame.
// Meshes (or groups) with userData.dyn are left alone.
export function mergeByMaterial(root) {
  root.updateMatrixWorld(true);
  const inv = new THREE.Matrix4().copy(root.matrixWorld).invert();
  const groups = new Map(), remove = [];
  root.traverse((o) => {
    if (!o.isMesh || o === root) return;
    for (let p = o; p && p !== root; p = p.parent) if (p.userData.dyn) return;
    const key = `${o.material.uuid}|${o.castShadow}|${o.receiveShadow}|${o.renderOrder}`;
    if (!groups.has(key)) groups.set(key, { mat: o.material, cast: o.castShadow, recv: o.receiveShadow, ro: o.renderOrder, geoms: [] });
    const g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
    g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld));
    groups.get(key).geoms.push(g);
    remove.push(o);
  });
  for (const o of remove) o.parent.remove(o);
  for (const { mat, cast, recv, ro, geoms } of groups.values()) {
    const names = ["position", "normal", "uv"];
    const n = geoms.reduce((s, g) => s + g.attributes.position.count, 0);
    const out = new THREE.BufferGeometry();
    for (const nm of names) {
      const size = nm === "uv" ? 2 : 3, arr = new Float32Array(n * size);
      let off = 0;
      for (const g of geoms) {
        const a = g.attributes[nm];
        if (a) arr.set(a.array.subarray(0, a.count * size), off);
        off += g.attributes.position.count * size;
      }
      out.setAttribute(nm, new THREE.BufferAttribute(arr, size));
    }
    out.computeBoundingSphere();
    const m = new THREE.Mesh(out, mat);
    m.castShadow = cast; m.receiveShadow = recv; m.renderOrder = ro;
    root.add(m);
  }
}
