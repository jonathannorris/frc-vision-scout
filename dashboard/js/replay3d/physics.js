// Simple ball physics for the fuel on the field (SIMULATED, not measured: the software does not track balls).
//
// Run once for the whole match inside simulate() (in a worker, sim-worker.js), on a fixed timestep (SUB steps per video
// frame), never during playback. Each ball keeps a list of keyframes [frame, x, y, z] written at every video frame while
// it moves; the view interpolates between them. So the ball state at time t is the same however the timeline gets there
// (play, jump, scrub back).
//
// What it does: gravity, bounces on the carpet and the bumps with energy loss, rolling with resistance until the ball
// rests (sleeps), the slope of the bump ramps, collisions with the perimeter, hub bodies, funnels and nets, trench
// posts and arms, tower uprights and depot barriers, kinematic robots (bumper box up to the robot's height: the robot
// follows its measured track; a ball takes the bumper's velocity at the contact point, turn rate included, and never
// moves the robot), and a cheap ball-to-ball separation with an equal-mass bounce.
// The constants are estimates for a 5.91 in foam ball on carpet. E_FLOOR, GRIP_FLOOR and the sideways spread out of a hub
// (OUT_SPREAD) follow five balls read off one broadcast by eye (2026onnob_sf7m1, behind the red hub), fitted with gravity
// through that camera: rough numbers, not a calibration. The others were chosen to look right.

export const PHYS = {
  SUB: 4,              // steps per video frame: 30 fps x 4 = 120 Hz
  E_FLOOR: 0.7,        // bounce on the carpet: share of vertical speed kept (0.47 to 1.0 in the video, 0.7 where clearest)
  GRIP_FLOOR: 0.62,    // share of horizontal speed kept at the first bounce on the carpet, which sets the ball spinning
  KEEP_FLOOR: 0.9,     // and at the ones after it, when it already rolls along (est.)
  MIN_BOUNCE: 0.35,    // m/s: slower vertical impacts do not bounce, the ball just rolls
  ROLL_DECEL: 0.35,    // m/s^2 rolling resistance of foam on carpet (the video: 0.15 to 0.6, the same from 0.3 to 2 m/s)
  ROLL_DAMP: 0,        // 1/s speed-proportional loss while rolling (none seen in the video)
  E_WALL: 0.5,         // guardrails, alliance walls (est.)
  E_FIELD: 0.4,        // hub body and funnel, trench, tower, depot barrier (est.)
  E_NET: 0.1,          // hub net (est.)
  E_BUMPER: 0.3,       // robot bumpers (est.)
  E_BALL: 0.5,         // ball on ball (est.)
  SLEEP_V: 0.06,       // m/s: a rolling ball slower than this on flat carpet comes to rest
  SLOP: 0.003,         // m: ball-on-ball overlap ignored when the balls are not closing in
  VMAX: 9,             // m/s cap on any ball
  ROBOT_VMAX: 6,       // m/s cap on the robot speed passed to a ball (measured tracks can jump)
  ROBOT_WMAX: 8,       // rad/s cap on the robot turn rate passed to a ball
};

const IN = 0.0254;
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);

// static colliders from the field model (same numbers as field.js)
function colliders(geo, R) {
  const { L, W } = geo;
  const boxes = [];
  const box = (x0, x1, y0, y1, z0, z1, e = PHYS.E_FIELD) =>
    boxes.push({ x0: Math.min(x0, x1), x1: Math.max(x0, x1), y0: Math.min(y0, y1), y1: Math.max(y0, y1), z0, z1, e });
  // trenches: base along the bump edge, the post, the arm across the lane (22.25 in clear underneath)
  const TR_CLR = 22.25 * IN, ARM_W = 5.8 * IN, ARM_D = 4 * IN, POST_W = 12 * IN, LANE = 50.34 * IN;
  for (const e of geo.field.elements.filter((q) => q.kind === "trench")) {
    const xs = e.poly.map((p) => p[0]), ys = e.poly.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), xc = (x0 + x1) / 2;
    const far = Math.min(...ys) < 0.1, gy = far ? 0 : W, dir = far ? 1 : -1;
    const yA = gy + dir * LANE, yB = gy + dir * (LANE + POST_W);
    box(x0, x1, yA, yB, 0, 6.5 * IN);
    box(xc - 5 * IN, xc + 5 * IN, yA, yB, 0, TR_CLR + ARM_D);
    box(xc - ARM_W / 2, xc + ARM_W / 2, gy, yA, TR_CLR, TR_CLR + ARM_D);
    box(xc - 2 * IN, xc + 2 * IN, gy, gy + dir * 2.5 * IN, 0, TR_CLR);
  }
  // tower uprights
  for (const a of ["blue", "red"]) for (const k of ["near", "far"]) {
    const [ux, uy] = geo.field.tower_uprights[a][k];
    box(ux - 1.75 * IN, ux + 1.75 * IN, uy - 0.75 * IN, uy + 0.75 * IN, 0, 72.1 * IN);
  }
  // depot barriers (1.125 in high: a fast ball hops over them)
  for (const a of ["blue", "red"]) {
    const b = geo.depotBox[a], h = 1.125 * IN, t = 3 * IN, inner = a === "blue" ? b.x1 : b.x0, o = a === "blue" ? -1 : 1;
    box(b.x0, b.x1, b.y0, b.y0 + t, 0, h);
    box(b.x0, b.x1, b.y1 - t, b.y1, 0, h);
    box(inner, inner + o * t, b.y0, b.y1, 0, h);
  }
  // hubs: body (47 in square up to the roof, 57 in), hexagonal funnel up to the 72 in opening (treated as a cylinder
  // through its corners), the net 10.26 in behind the neutral-zone face from 65 to 120.36 in, 58.41 in wide
  const hubs = ["red", "blue"].map((al) => {
    const [hx, hy] = geo.hub[al], sg = geo.toNeutral[al];
    return { al, hx, hy, H: (47 * IN) / 2, roof: 57 * IN, top: 72 * IN, rf: (41.93 * IN) / Math.sqrt(3),
      netX: hx + sg * ((47 * IN) / 2 + 10.26 * IN), netW: (58.41 * IN) / 2, net0: 65 * IN, net1: 120.36 * IN };
  });
  return { boxes, hubs, L, W, R };
}

export function createFloor(geo, { R, robotHalf, fps }) {
  const C = colliders(geo, R);
  const { boxes, hubs, L, W } = C;
  const SUB = PHYS.SUB, dtFull = 1 / (fps * SUB), G = 9.81;
  const CELL = 0.2, GX = Math.ceil((L + 4) / CELL), GY = Math.ceil((W + 4) / CELL);
  const grid = new Array(GX * GY);
  const cellOf = (x, y) => clamp(Math.floor((x + 2) / CELL), 0, GX - 1) + GX * clamp(Math.floor((y + 2) / CELL), 0, GY - 1);
  const lives = [];
  let awake = new Set();
  let touched = new Set();
  let id = 0;
  const st = { shoves: 0, bounced: 0, bounces: 0, clampWall: 0, clampFloor: 0, ballHits: 0, keyframes: 0, maxAwake: 0, clampAt: [] };
  let curF = 0;

  const kf = (b, f) => { b.kf.push(f, b.x, b.y, b.z); };
  const gz = geo.groundZ;
  const place = (b) => {
    const c = cellOf(b.x, b.y);
    if (c !== b.cell) { if (b.cell >= 0) grid[b.cell].delete(b); b.cell = c; (grid[c] || (grid[c] = new Set())).add(b); }
  };
  const wake = (b) => {
    if (b.awake) return;
    b.awake = true; awake.add(b); touched.add(b);
    const n = b.kf.length;
    if (b.kf[n - 4] < curF) kf(b, curF);
  };

  // f may lie inside a frame (a flight ends when it ends): the first step then covers only the rest of that frame
  function spawn(f, x, y, z, vx = 0, vy = 0, vz = 0, extra = {}) {
    const b = { id: id++, t0: f, t1: Infinity, x, y, z: z ?? R + gz(x, y), vx, vy, vz, awake: false, cell: -1, kf: [], end: 0, by: -1, bounces: 0, part: Math.floor(f) + 1 - f, ...extra };
    lives.push(b);
    place(b);
    kf(b, f);
    if (vx || vy || vz || b.z > R + gz(x, y) + 1e-3) { b.awake = true; awake.add(b); touched.add(b); }
    return b;
  }
  function end(b, f, how, by) {
    b.t1 = f; b.end = how; b.by = by;
    grid[b.cell].delete(b); b.cell = -1;
    if (b.awake) { b.awake = false; awake.delete(b); }
    touched.delete(b);
    const n = b.kf.length;
    if (b.kf[n - 4] < f) kf(b, f);
  }
  const grounded = (b) => b.z <= R + gz(b.x, b.y) + 0.01;
  // balls within r of (x, y) (resting or rolling on the carpet only when onlyGround)
  function near(x, y, r, onlyGround = true) {
    const out = [];
    for (let gx = Math.floor((x - r + 2) / CELL); gx <= Math.floor((x + r + 2) / CELL); gx++)
      for (let gy = Math.floor((y - r + 2) / CELL); gy <= Math.floor((y + r + 2) / CELL); gy++) {
        if (gx < 0 || gy < 0 || gx >= GX || gy >= GY) continue;
        const cell = grid[gx + GX * gy];
        if (!cell) continue;
        // (a ball that comes down later in this frame is not there yet)
        for (const b of cell) if (b.t0 <= curF + 1 && (!onlyGround || grounded(b))) out.push(b);
      }
    return out;
  }
  function nearest(x, y, Rmax) {
    let best = null, bd = Rmax;
    for (const b of near(x, y, Rmax)) { const d = Math.hypot(b.x - x, b.y - y); if (d < bd) { bd = d; best = b; } }
    return best;
  }

  // ---- contacts
  function bounceN(b, nx, ny, nz, e, ux = 0, uy = 0, uz = 0) {
    // relative normal velocity against a surface moving at (ux, uy, uz)
    const vn = (b.vx - ux) * nx + (b.vy - uy) * ny + (b.vz - uz) * nz;
    if (vn < 0) { const j = (1 + e) * vn; b.vx -= j * nx; b.vy -= j * ny; b.vz -= j * nz; }
  }
  // x bands that hold any box or hub (everything else is open carpet between the walls)
  const bands = [...boxes.map((q) => [q.x0 - 0.3, q.x1 + 0.3]), ...hubs.map((h) => [h.hx - 1.3, h.hx + 1.3])];
  const nearPieces = (x) => { for (let k = 0; k < bands.length; k++) if (x > bands[k][0] && x < bands[k][1]) return true; return false; };
  // a ball whose centre got past a wall (a robot track hugging or crossing the wall pushed it there): counted once per
  // ball and frame, then put back inside
  const clampW = (b) => { if (b.clampF !== curF) { b.clampF = curF; st.clampWall++; } };
  function staticHits(b) {
    // perimeter: guardrails and alliance walls (treated as tall enough to keep every ball in)
    if (b.x < R) { if (b.x < 0) clampW(b); b.x = R; if (b.vx < 0) b.vx = -b.vx * PHYS.E_WALL; }
    else if (b.x > L - R) { if (b.x > L) clampW(b); b.x = L - R; if (b.vx > 0) b.vx = -b.vx * PHYS.E_WALL; }
    if (b.y < R) { if (b.y < 0) clampW(b); b.y = R; if (b.vy < 0) b.vy = -b.vy * PHYS.E_WALL; }
    else if (b.y > W - R) { if (b.y > W) clampW(b); b.y = W - R; if (b.vy > 0) b.vy = -b.vy * PHYS.E_WALL; }
    // boxes: sphere against box, pushed out along the closest point's normal (only near the hubs, trenches and walls)
    if (!nearPieces(b.x)) return;
    for (let k = 0; k < boxes.length; k++) {
      const q = boxes[k];
      if (b.x < q.x0 - R || b.x > q.x1 + R || b.y < q.y0 - R || b.y > q.y1 + R || b.z < q.z0 - R || b.z > q.z1 + R) continue;
      const cx = clamp(b.x, q.x0, q.x1), cy = clamp(b.y, q.y0, q.y1), cz = clamp(b.z, q.z0, q.z1);
      let dx = b.x - cx, dy = b.y - cy, dz = b.z - cz, d = Math.hypot(dx, dy, dz);
      if (d >= R) continue;
      if (d < 1e-9) {
        // centre inside: out through the nearest face
        const p = [b.x - q.x0, q.x1 - b.x, b.y - q.y0, q.y1 - b.y, q.z0 <= 0.001 ? 1e9 : b.z - q.z0, q.z1 - b.z];
        let m = 0; for (let i = 1; i < 6; i++) if (p[i] < p[m]) m = i;
        dx = m === 0 ? -1 : m === 1 ? 1 : 0; dy = m === 2 ? -1 : m === 3 ? 1 : 0; dz = m === 4 ? -1 : m === 5 ? 1 : 0;
        b.x += dx * (p[m] + R); b.y += dy * (p[m] + R); b.z += dz * (p[m] + R);
        bounceN(b, dx, dy, dz, q.e);
        continue;
      }
      dx /= d; dy /= d; dz /= d;
      b.x = cx + dx * R; b.y = cy + dy * R; b.z = cz + dz * R;
      bounceN(b, dx, dy, dz, q.e);
    }
    // hubs: body and funnel push sideways (so nothing rests on a hub or hangs in its funnel); the net
    for (const h of hubs) {
      const dx = b.x - h.hx, dy = b.y - h.hy;
      if (Math.abs(dx) > 1.2 || Math.abs(dy) > 1.2) continue;
      if (b.z - R < h.roof) {
        const px = h.H + R - Math.abs(dx), py = h.H + R - Math.abs(dy);
        if (px > 0 && py > 0) {
          if (px < py) { const s = Math.sign(dx) || 1; b.x = h.hx + s * (h.H + R); if (b.vx * s < 0) b.vx = -b.vx * PHYS.E_FIELD; }
          else { const s = Math.sign(dy) || 1; b.y = h.hy + s * (h.H + R); if (b.vy * s < 0) b.vy = -b.vy * PHYS.E_FIELD; }
        }
      } else if (b.z - R < h.top) {
        const r = Math.hypot(dx, dy);
        if (r < h.rf + R) {
          const nx = r > 1e-6 ? dx / r : 1, ny = r > 1e-6 ? dy / r : 0;
          b.x = h.hx + nx * (h.rf + R); b.y = h.hy + ny * (h.rf + R);
          bounceN(b, nx, ny, 0, PHYS.E_FIELD);
        }
      }
      if (Math.abs(b.y - h.hy) < h.netW && b.z > h.net0 && b.z < h.net1 && Math.abs(b.x - h.netX) < R) {
        const s = b.vx > 0 ? -1 : 1;
        b.x = h.netX + s * R;
        bounceN(b, s, 0, 0, PHYS.E_NET);
      }
    }
  }
  // robots: kinematic boxes (bumper square, up to the robot's height) following the measured tracks
  function robotHit(b, r) {
    const ex = b.x - r.x, ey = b.y - r.y;
    if (ex > 0.75 || ex < -0.75 || ey > 0.75 || ey < -0.75 || b.z - R > r.zTop) return false;
    const c = r.c, s = r.s;
    const lx = ex * c + ey * s, ly = -ex * s + ey * c, hw = robotHalf;
    if (Math.abs(lx) > hw + R || Math.abs(ly) > hw + R) return false;
    const qx = clamp(lx, -hw, hw), qy = clamp(ly, -hw, hw);
    let nlx = lx - qx, nly = ly - qy, d = Math.hypot(nlx, nly), px, py;
    if (d >= R) return false;
    if (d < 1e-9) {
      // inside the footprint (the robot drove onto it): out through the nearest side
      if (hw - Math.abs(lx) < hw - Math.abs(ly)) { nlx = Math.sign(lx) || 1; nly = 0; px = nlx * (hw + R); py = ly; }
      else { nly = Math.sign(ly) || 1; nlx = 0; px = lx; py = nly * (hw + R); }
    } else { nlx /= d; nly /= d; px = qx + nlx * R; py = qy + nly * R; }
    b.x = r.x + px * c - py * s; b.y = r.y + px * s + py * c;
    const nx = nlx * c - nly * s, ny = nlx * s + nly * c;
    // the bumper's velocity at the contact point: robot velocity plus turn rate x lever arm
    const ax = qx * c - qy * s, ay = qx * s + qy * c;
    const ux = r.vx - r.w * ay, uy = r.vy + r.w * ax;
    bounceN(b, nx, ny, 0, PHYS.E_BUMPER, ux, uy, 0);
    // a little of the bumper's sideways motion is passed on (friction)
    const tx = -ny, ty = nx, vt = (b.vx - ux) * tx + (b.vy - uy) * ty;
    b.vx -= 0.3 * vt * tx; b.vy -= 0.3 * vt * ty;
    return true;
  }

  // one video frame: from time f to f + 1. robots: [{ x0, y0, h0, x1, y1, h1, zTop, slot, fresh }] (pose at f and f + 1;
  // fresh: the box has just appeared, see below)
  function step(f, robots) {
    curF = f;
    // a ball a robot is about to touch wakes up
    const rs = robots.map((r) => {
      let vx = (r.x1 - r.x0) * fps, vy = (r.y1 - r.y0) * fps, w = (r.h1 - r.h0) * fps;
      const v = Math.hypot(vx, vy);
      if (v > PHYS.ROBOT_VMAX) { vx *= PHYS.ROBOT_VMAX / v; vy *= PHYS.ROBOT_VMAX / v; }
      w = clamp(w, -PHYS.ROBOT_WMAX, PHYS.ROBOT_WMAX);
      // a box that has just appeared (the robot is seen again after it was not seen, sim.js): balls under it are pushed
      // out to its edge but given none of its speed in this first step, so they are not flung
      if (r.fresh) { vx = 0; vy = 0; w = 0; }
      return { ...r, vx, vy, w, x: r.x0, y: r.y0, c: 1, s: 0 };
    });
    for (const r of rs) {
      for (const b of near((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, robotHalf * 1.5 + R + Math.hypot(r.x1 - r.x0, r.y1 - r.y0), false)) {
        if (!b.awake && b.z - R <= r.zTop) {
          // only if the swept bumper box gets near it
          const ex = b.x - r.x0, ey = b.y - r.y0;
          if (Math.hypot(ex, ey) < robotHalf * 1.42 + R + Math.hypot(r.x1 - r.x0, r.y1 - r.y0) + 0.02) wake(b);
        }
      }
    }
    for (let k = 1; k <= SUB; k++) {
      const u = k / SUB;
      for (const r of rs) {
        r.x = r.x0 + (r.x1 - r.x0) * u; r.y = r.y0 + (r.y1 - r.y0) * u;
        const h = r.h0 + (r.h1 - r.h0) * u;
        r.c = Math.cos(h); r.s = Math.sin(h);
      }
      for (const b of awake) {
        const dt = b.part * dtFull;
        b.vz -= G * dt;
        b.x += b.vx * dt; b.y += b.vy * dt; b.z += b.vz * dt;
        let zg = R + gz(b.x, b.y);
        if (b.z < zg) {
          if (b.z < zg - R) { st.clampFloor++; if (st.clampAt.length < 40) st.clampAt.push([f, +b.x.toFixed(2), +b.y.toFixed(2), +b.z.toFixed(3), +zg.toFixed(3)]); }
          b.z = zg;
          if (b.vz < -PHYS.MIN_BOUNCE) {
            b.vz = -b.vz * PHYS.E_FLOOR; const k = b.bounces ? PHYS.KEEP_FLOOR : PHYS.GRIP_FLOOR; b.vx *= k; b.vy *= k;
            b.bounces++; st.bounces++;
            if (b.bounces === 1 && b.launched) st.bounced++;
          } else b.vz = 0;
        }
        if (b.z <= zg + 1e-4 && b.vz === 0) {
          // rolling: down the bump ramps, against the carpet's resistance
          const sx = (gz(b.x + 0.02, b.y) - gz(b.x - 0.02, b.y)) / 0.04, sy = (gz(b.x, b.y + 0.02) - gz(b.x, b.y - 0.02)) / 0.04;
          b.vx -= (5 / 7) * G * sx * dt; b.vy -= (5 / 7) * G * sy * dt;
          const v = Math.hypot(b.vx, b.vy), dec = (PHYS.ROLL_DECEL + PHYS.ROLL_DAMP * v) * dt;
          if (v <= dec) { b.vx = 0; b.vy = 0; } else { b.vx *= 1 - dec / v; b.vy *= 1 - dec / v; }
        }
        for (const r of rs) if (robotHit(b, r)) {
          if (b.lastBy !== r.slot || f - b.lastF > 15) st.shoves++;
          b.lastBy = r.slot; b.lastF = f;
        }
        staticHits(b);
        // a push may have moved it over a bump ramp: keep it on top of the carpet
        zg = R + gz(b.x, b.y);
        if (b.z < zg) { b.z = zg; if (b.vz < 0) b.vz = 0; }
        const v = Math.hypot(b.vx, b.vy, b.vz);
        if (v > PHYS.VMAX) { b.vx *= PHYS.VMAX / v; b.vy *= PHYS.VMAX / v; b.vz *= PHYS.VMAX / v; }
        place(b);
      }
      // ball on ball: separate overlapping pairs, equal-mass bounce; a touched resting ball wakes up
      const R2 = 4 * R * R;
      for (const b of [...awake]) {
        const gx0 = Math.floor((b.x - 2 * R + 2) / CELL), gx1 = Math.floor((b.x + 2 * R + 2) / CELL);
        const gy0 = Math.floor((b.y - 2 * R + 2) / CELL), gy1 = Math.floor((b.y + 2 * R + 2) / CELL);
        for (let gx = gx0; gx <= gx1; gx++) for (let gy = gy0; gy <= gy1; gy++) {
        if (gx < 0 || gy < 0 || gx >= GX || gy >= GY) continue;
        const cell = grid[gx + GX * gy];
        if (!cell) continue;
        for (const o of cell) {
          if (o === b || (o.awake && o.id < b.id)) continue;
          let dx = o.x - b.x, dy = o.y - b.y, dz = o.z - b.z;
          const d2 = dx * dx + dy * dy + dz * dz;
          if (d2 >= R2) continue;
          const d = Math.sqrt(d2) || 1e-6;
          dx /= d; dy /= d; dz /= d;
          const pen = 2 * R - d;
          const closing = (b.vx - o.vx) * dx + (b.vy - o.vy) * dy + (b.vz - o.vz) * dz;
          if (pen < PHYS.SLOP && closing < 0.02) continue;
          if (!o.awake) { wake(o); st.ballHits++; }
          b.x -= dx * pen / 2; b.y -= dy * pen / 2; b.z = Math.max(R + gz(b.x, b.y), b.z - dz * pen / 2);
          o.x += dx * pen / 2; o.y += dy * pen / 2; o.z = Math.max(R + gz(o.x, o.y), o.z + dz * pen / 2);
          const rel = (b.vx - o.vx) * dx + (b.vy - o.vy) * dy + (b.vz - o.vz) * dz;
          if (rel > 0) {
            const j = ((1 + PHYS.E_BALL) / 2) * rel;
            b.vx -= j * dx; b.vy -= j * dy; b.vz -= j * dz;
            o.vx += j * dx; o.vy += j * dy; o.vz += j * dz;
          }
          staticHits(b); staticHits(o);
          b.z = Math.max(b.z, R + gz(b.x, b.y)); o.z = Math.max(o.z, R + gz(o.x, o.y));
          place(b); place(o);
        }
        }
      }
    }
    st.maxAwake = Math.max(st.maxAwake, awake.size);
    // keyframe every ball that moved in this frame; rest the slow ones
    for (const b of touched) kf(b, f + 1);
    const moved = [...touched];
    touched = new Set();
    for (const b of awake) {
      touched.add(b);
      b.part = 1;
      const zg = R + gz(b.x, b.y);
      // flat enough that rolling resistance holds it (true everywhere except on the bump ramps)
      const sx = (gz(b.x + 0.02, b.y) - gz(b.x - 0.02, b.y)) / 0.04, sy = (gz(b.x, b.y + 0.02) - gz(b.x, b.y - 0.02)) / 0.04;
      const flat = (5 / 7) * G * Math.hypot(sx, sy) < PHYS.ROLL_DECEL;
      if (b.z <= zg + 1e-4 && b.vz === 0 && flat && Math.hypot(b.vx, b.vy) < PHYS.SLEEP_V) {
        // touched by a bumper in this frame: stay awake
        if (b.lastF !== f) { b.vx = 0; b.vy = 0; b.awake = false; awake.delete(b); }
      }
    }
    return moved;
  }

  function finish() {
    let n = 0;
    for (const b of lives) { b.kf = Float32Array.from(b.kf); n += b.kf.length / 4; }
    st.keyframes = n;
    return { keyframes: n, bytes: n * 16 };
  }
  return { spawn, end, near, nearest, step, finish, lives, stats: st, grounded, hubs };
}

// ---------------------------------------------------------------------------------------------- through a hub
// A ball that goes into a hub is followed the whole way (simulated, as the rest): over the rim, down the clear hexagonal
// funnel, through its throat, down the chute onto the sloping ramp, under the driven roller, along one of four lanes and
// over the lip on the neutral-zone side, where the floor physics above takes it on. Each hub is worked out in its own
// frame: u toward the neutral zone, v across, z up from the carpet. field.js draws the same shapes from HUB_IN.
// Funnel as drawn [GE-26300]; throat, chute, ramp, lid and lanes as the Blender work read them from the field CAD's part
// boxes (experiments/synthetic/shot_sim.py). The roller's speed, the bounces and the spread on leaving are estimates.
export const HUB_IN = {
  H: (47 * IN) / 2, RIM_Z: 72 * IN, RIM_A: (41.93 * IN) / 2,       // body half width; the rim's height and apothem
  THROAT_Z: 57 * IN, THROAT_A: 0.34, COLLAR_Z: 1.32,               // the throat, a short collar under it
  CHUTE: [-0.395, 0.385], CHUTE_Z: 1.14, SIDE: 0.53,               // the chute's two walls and where they end; the sides
  RAMP: [[-0.49, 1.182], [0.145, 0.933], [0.47, 0.778], [0.597, 0.762]],
  LID: [0.2, 1.06], LID_SLOPE: 0.4, GAP: 0.17,                     // the plate over the passage to the exits, the passage's height
  LANES: [-0.4, -0.135, 0.135, 0.4], ROLLER: [0.2, 0.5], ROLLER_V: 1.6,
};
const OUT_SPREAD = 1.8;                                             // sideways, as a share of the speed out of the hub: about half of it is common
const HUB_SUB = 8, E_FUNNEL = 0.35, E_INSIDE = 0.25, HUB_GUIDE_S = 2.5, HUB_MAX_S = 4;

// enter(al, t, x, y, z, vx, vy, vz): a ball reaches the opening at time t (frames, may lie inside a frame) with that
// position and velocity; step(f): from f to f + 1, returns the balls that have left [{ al, x, y, z, vx, vy, vz, life }]
export function createHubs(geo, { R, fps, random }) {
  const Q = HUB_IN, G = 9.81, lives = [], inside = { red: [], blue: [] };
  const st = { entered: 0, guided: 0, forced: 0, most: 0, times: [] };
  const slope = (Q.RIM_A - Q.THROAT_A) / (Q.RIM_Z - Q.THROAT_Z), cf = 1 / Math.hypot(1, slope), sf = slope * cf;
  const faces = [0, 1, 2, 3, 4, 5].map((k) => { const a = ((30 + 60 * k) * Math.PI) / 180; return [Math.cos(a), Math.sin(a)]; });
  const bell = () => random() + random() + random() - 1.5;         // roughly normal, sd 0.5
  const ramp = (u) => {
    const P = Q.RAMP;
    let k = 0;
    while (k < P.length - 2 && u > P[k + 1][0]) k++;
    const g = (P[k + 1][1] - P[k][1]) / (P[k + 1][0] - P[k][0]);
    return [P[k][1] + g * (u - P[k][0]), g];
  };
  function enter(al, t, x, y, z, vx, vy, vz) {
    const [hx, hy] = geo.hub[al], sg = geo.toNeutral[al];
    const life = { id: 1e6 + lives.length, t0: t, t1: Infinity, kf: [t, x, y, z], end: 5, by: -1, hub: al };
    lives.push(life);
    st.entered++;
    inside[al].push({ life, u: sg * (x - hx), v: y - hy, z, vu: sg * vx, vv: vy, vz, part: Math.floor(t) + 1 - t,
      roll: Q.ROLLER_V * (1 + 0.3 * bell()), out: OUT_SPREAD * bell(), lane: null });
    return life;
  }
  // bounce off a surface with unit normal (nu, nv, nz): e of the closing speed comes back; a real knock also costs some
  // of the sideways speed, a rolling contact does not
  function bounce(b, nu, nv, nz, e) {
    const c = b.vu * nu + b.vv * nv + b.vz * nz;
    if (c >= 0) return;
    const k = c < -0.4 ? e : 0, f = c < -0.4 ? 0.93 : 1;
    const tu = (b.vu - c * nu) * f, tv = (b.vv - c * nv) * f, tz = (b.vz - c * nz) * f;
    b.vu = tu - k * c * nu; b.vv = tv - k * c * nv; b.vz = tz - k * c * nz;
  }
  function walls(b, dt) {
    if (b.z > Q.THROAT_Z) {
      // the funnel's six panels; above the rim they are taken as going straight up, so that no counted ball hops out
      const over = b.z > Q.RIM_Z, a = over ? Q.RIM_A : Q.THROAT_A + (b.z - Q.THROAT_Z) * slope;
      for (const [mu, mv] of faces) {
        const gap = a - (b.u * mu + b.v * mv), d = over ? gap : gap * cf;
        if (d >= R) continue;
        const nu = over ? -mu : -mu * cf, nv = over ? -mv : -mv * cf, nz = over ? 0 : sf;
        b.u += nu * (R - d); b.v += nv * (R - d); b.z += nz * (R - d);
        bounce(b, nu, nv, nz, over ? 0.15 : E_FUNNEL);
      }
      return;
    }
    if (b.z > Q.COLLAR_Z) for (const [mu, mv] of faces) {
      const d = Q.THROAT_A - (b.u * mu + b.v * mv);
      if (d < R) { b.u -= mu * (R - d); b.v -= mv * (R - d); bounce(b, -mu, -mv, 0, E_INSIDE); }
    }
    // the chute's walls, the back of the ramp and the sides
    const lo = (b.z > Q.CHUTE_Z ? Q.CHUTE[0] : Q.RAMP[0][0]) + R, hi = Q.CHUTE[1] - R;
    if (b.u < lo) { b.u = lo; bounce(b, 1, 0, 0, E_INSIDE); }
    if (b.z > Q.CHUTE_Z && b.u > hi) { b.u = hi; bounce(b, -1, 0, 0, E_INSIDE); }
    if (Math.abs(b.v) > Q.SIDE - R) { const s = Math.sign(b.v); b.v = s * (Q.SIDE - R); bounce(b, 0, -s, 0, E_INSIDE); }
    if (b.u > Q.RAMP[3][0]) return;                                // past the lip: free
    const [zr, gr] = ramp(b.u), under = b.u > Q.LID[0] && b.z - R < zr + Q.GAP - 0.02;
    const onLid = b.u > Q.LID[0] && !under;
    const zs = onLid ? Q.LID[1] + Q.LID_SLOPE * (b.u - Q.LID[0]) : zr, g = onLid ? Q.LID_SLOPE : gr, k = 1 / Math.hypot(1, g);
    const d = (b.z - zs) * k;
    if (d < R) { b.u -= g * k * (R - d); b.z += k * (R - d); bounce(b, -g * k, 0, k, E_INSIDE); }
    if (under) {
      const top = zr + Q.GAP - R;
      if (b.z > top) { b.z = top; if (b.vz > 0) b.vz = 0; }
      if (b.u > Q.ROLLER[0] && b.u < Q.ROLLER[1]) b.vu += (b.roll - b.vu) * Math.min(1, 12 * dt);
      // into the nearest lane; past the lanes' dividers the ball keeps a little sideways speed of its own
      if (b.lane === null) b.lane = Q.LANES.reduce((p, c) => (Math.abs(c - b.v) < Math.abs(p - b.v) ? c : p));
      if (b.u < 0.55) b.vv += (-60 * (b.v - b.lane) - 12 * b.vv) * dt;
      else b.vv += (b.roll * b.out - b.vv) * Math.min(1, 25 * dt);
    }
  }
  function step(f) {
    const left = [];
    for (const al of ["red", "blue"]) {
      const S = inside[al];
      if (!S.length) continue;
      st.most = Math.max(st.most, S.length);
      for (let q = 0; q < HUB_SUB; q++) {
        for (const b of S) {
          const dt = b.part / (fps * HUB_SUB);
          b.vz -= G * dt;
          b.u += b.vu * dt; b.v += b.vv * dt; b.z += b.vz * dt;
          if (b.guide && b.z < Q.CHUTE_Z) { b.vu += (b.roll - b.vu) * Math.min(1, 12 * dt); }
          walls(b, dt);
        }
        // ball on ball: pushed apart (at most 1 cm a step, so nothing jumps), equal-mass bounce
        for (let i = 1; i < S.length; i++) for (let j = 0; j < i; j++) {
          const a = S[i], b = S[j];
          if (a.guide || b.guide) continue;
          let du = b.u - a.u, dv = b.v - a.v, dz = b.z - a.z;
          const d2 = du * du + dv * dv + dz * dz;
          if (d2 >= 4 * R * R) continue;
          const d = Math.sqrt(d2) || 1e-6, m = Math.min(0.01, (2 * R - d) / 2);
          du /= d; dv /= d; dz /= d;
          a.u -= du * m; a.v -= dv * m; a.z -= dz * m; b.u += du * m; b.v += dv * m; b.z += dz * m;
          const rel = (a.vu - b.vu) * du + (a.vv - b.vv) * dv + (a.vz - b.vz) * dz;
          if (rel > 0) { const p = 0.7 * rel; a.vu -= p * du; a.vv -= p * dv; a.vz -= p * dz; b.vu += p * du; b.vv += p * dv; b.vz += p * dz; }
          walls(a, 0); walls(b, 0);
        }
      }
      const [hx, hy] = geo.hub[al], sg = geo.toNeutral[al];
      for (let i = 0; i < S.length;) {
        const b = S[i], L = b.life, age = (f + 1 - L.t0) / fps;
        b.part = 1;
        // the safety net: a ball held up too long is driven down the ramp past the others, and in the end put outside
        if (age > HUB_GUIDE_S && !b.guide) { b.guide = true; st.guided++; }
        if (age > HUB_MAX_S) { b.u = Q.H + R + 0.01; b.v = b.lane ?? Q.LANES[1]; b.z = Q.RAMP[3][1] + R; b.vu = b.roll; b.vv = b.vz = 0; st.forced++; }
        const x = hx + sg * b.u, y = hy + b.v;
        L.kf.push(f + 1, x, y, b.z);
        if (b.u > Q.H + R + 0.002) {
          L.t1 = f + 1;
          st.times.push(age);
          left.push({ al, x, y, z: b.z, vx: sg * b.vu, vy: b.vv, vz: b.vz, life: L });
          S.splice(i, 1);
        } else i++;
      }
    }
    return left;
  }
  const finish = () => { let n = 0; for (const b of lives) { b.kf = Float32Array.from(b.kf); n += b.kf.length / 4; } return n; };
  return { enter, step, finish, lives, stats: st };
}

// position of a floor ball at fractional frame tt (between its keyframes; held after the last one)
export function ballAt(b, tt, out) {
  const k = b.kf, n = k.length / 4;
  let lo = 0, hi = n - 1;
  if (tt >= k[(n - 1) * 4]) { out[0] = k[(n - 1) * 4 + 1]; out[1] = k[(n - 1) * 4 + 2]; out[2] = k[(n - 1) * 4 + 3]; return out; }
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (k[m * 4] <= tt) lo = m; else hi = m; }
  const a = lo * 4, c = hi * 4, fa = k[a], fc = k[c];
  const u = fc > fa ? Math.min(1, Math.max(0, (tt - fa) / (fc - fa))) : 0;
  out[0] = k[a + 1] + (k[c + 1] - k[a + 1]) * u;
  out[1] = k[a + 2] + (k[c + 2] - k[a + 2]) * u;
  out[2] = k[a + 3] + (k[c + 3] - k[a + 3]) * u;
  return out;
}
