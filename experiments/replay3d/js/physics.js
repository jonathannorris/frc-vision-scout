// Simple ball physics for the fuel on the field (SIMULATED, not measured: the software does not track balls).
//
// Run once at load inside simulate(), on a fixed timestep (SUB steps per video frame), never during playback. Each
// ball keeps a list of keyframes [frame, x, y, z] written at every video frame while it moves; the view interpolates
// between them. So the ball state at time t is the same however the timeline gets there (play, jump, scrub back).
//
// What it does: gravity, bounces on the carpet and the bumps with energy loss, rolling with resistance until the ball
// rests (sleeps), the slope of the bump ramps, collisions with the perimeter, hub bodies, funnels and nets, trench
// posts and arms, tower uprights and depot barriers, kinematic robots (bumper box up to the robot's height: the robot
// follows its measured track; a ball takes the bumper's velocity at the contact point, turn rate included, and never
// moves the robot), and a cheap ball-to-ball separation with an equal-mass bounce.
// All constants are estimates chosen to look right for a 5.91 in foam ball on carpet; none is measured.

export const PHYS = {
  SUB: 4,              // steps per video frame: 30 fps x 4 = 120 Hz
  E_FLOOR: 0.45,       // bounce on the carpet: share of vertical speed kept (est.)
  KEEP_FLOOR: 0.5,     // share of horizontal speed kept at each bounce on the carpet (est.)
  MIN_BOUNCE: 0.35,    // m/s: slower vertical impacts do not bounce, the ball just rolls
  ROLL_DECEL: 1.5,     // m/s^2 rolling resistance of foam on carpet (est.)
  ROLL_DAMP: 0.8,      // 1/s speed-proportional loss while rolling (est.)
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
  const SUB = PHYS.SUB, dt = 1 / (fps * SUB), G = 9.81;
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

  function spawn(f, x, y, z, vx = 0, vy = 0, vz = 0, extra = {}) {
    const b = { id: id++, t0: f, t1: Infinity, x, y, z: z ?? R + gz(x, y), vx, vy, vz, awake: false, cell: -1, kf: [], end: 0, by: -1, bounces: 0, ...extra };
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
        for (const b of cell) if (!onlyGround || grounded(b)) out.push(b);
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
        b.vz -= G * dt;
        b.x += b.vx * dt; b.y += b.vy * dt; b.z += b.vz * dt;
        let zg = R + gz(b.x, b.y);
        if (b.z < zg) {
          if (b.z < zg - R) { st.clampFloor++; if (st.clampAt.length < 40) st.clampAt.push([f, +b.x.toFixed(2), +b.y.toFixed(2), +b.z.toFixed(3), +zg.toFixed(3)]); }
          b.z = zg;
          if (b.vz < -PHYS.MIN_BOUNCE) {
            b.vz = -b.vz * PHYS.E_FLOOR; b.vx *= PHYS.KEEP_FLOOR; b.vy *= PHYS.KEEP_FLOOR;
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
