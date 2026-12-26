"""Fit a robot's score to the film and run the free tube against the reef.

    python y2025/coral25.py <match.json> --out <match.json> [--report <file.json>] [--reference <accepted.json>]

For a paired base/ and round1/ replay, keep the accepted neighbours.
Passive forks hand off at capture with moving tyre contacts. Driven
rollers hand off when the trailing edge clears the nip.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import scoring25 as S
import apart25  # noqa: E402
import build25 as B  # noqa: E402
import clip25 as C  # noqa: E402
import field25 as F25  # noqa: E402

DT = 1 / 6000
EVERY = 200                                                          # steps a picture
PIPE_R = .0211
ALONG = .1643                                                        # the pipes stand this far either side of a face's middle
POST = .5257                                                         # their distance from the reef's middle
# the fourth level's pipe bends out and up again: (out, height) of its middle, from the CAD
BEND = [(.5257, .02), (.5257, 1.36), (.5312, 1.400), (.5440, 1.425), (.5687, 1.450), (.6009, 1.475), (.6366, 1.500), (.6723, 1.525), (.7080, 1.550), (.7395, 1.575),
        (.7634, 1.600), (.7751, 1.625), (.7794, 1.650), (.7797, 1.829)]
STUBS = {2: (.7772, .7925), 3: (.7772, 1.1955)}                      # the ends of the two straight branches, which rise at 35 degrees
# the trough as a solid turned round the hexagon: (out, height), anticlockwise
OUTLINE = [(0, 0), (.832, 0), (.832, .457), (.8195, .457), (.8195, .409), (.584, .471), (.584, .518), (.478, .518), (.478, .527), (.400, .573), (.013, .794), (0, .794)]
EDGE_R = .00625


def chain(line, step=.008):
    """Balls along a pipe, its flat end kept flat."""
    p = np.array(line, float)
    out = []
    for a, b in zip(p[:-1], p[1:]):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
        out += [a + (b - a) * i / n for i in range(n)]
    d = p[-1] - p[-2]
    d /= np.linalg.norm(d)
    keep = [q for q in out if (p[-1] - q) @ d > PIPE_R]
    u = np.cross(d, [0, 1., 0])
    w = np.cross(d, u)
    rim = [np.r_[p[-1] - d * .003 + (PIPE_R - .003) * (np.cos(a) * u + np.sin(a) * w), .003] for a in np.arange(12) * np.pi / 6]
    return [np.r_[q, PIPE_R] for q in [*keep, p[-1] - d * PIPE_R]] + rim


def pipes():
    one = chain([(x, 0, z) for x, z in BEND])
    for x, z in STUBS.values():
        t = np.tan(np.radians(35))
        one += chain([(POST, 0, z - (x - POST) * t), (x, 0, z)])
    one = np.array(one)
    out = []
    for k in range(6):
        a = k * np.pi / 3
        for s in (-1, 1):
            y = one[:, 1] + s * ALONG
            out.append(np.c_[one[:, 0] * np.cos(a) - y * np.sin(a), one[:, 0] * np.sin(a) + y * np.cos(a), one[:, 2:]])
    a = np.arange(6) * np.pi / 3                                     # the edges a tube can lie across: the trough's thin lip and the deck's edge
    for x, z in ((.832 - EDGE_R, .457 - EDGE_R), (.584 - EDGE_R, .518 - EDGE_R)):
        y = np.linspace(-1, 1, int(x * np.tan(np.pi / 6) * 2 / .009) + 1) * x * np.tan(np.pi / 6)
        out += [np.c_[x * np.cos(b) - y * np.sin(b), x * np.sin(b) + y * np.cos(b), np.full(len(y), z), np.full(len(y), EDGE_R)] for b in a]
    return np.vstack(out)


_LIB = None


def lib():
    global _LIB, _BALLS, _LINE
    if _LIB is None:
        src = HERE / "coral_sim.c"
        so = Path(tempfile.gettempdir()) / f"coral_sim_{hashlib.sha1(src.read_bytes()).hexdigest()[:12]}.so"
        if not so.exists():
            tmp = so.with_suffix(f".{os.getpid()}")
            subprocess.run(["cc", "-O3", "-ffast-math", "-shared", "-fPIC", "-o", str(tmp), str(src), "-lm"], check=True)
            tmp.rename(so)
        _LIB = ctypes.CDLL(str(so))
        _BALLS, _LINE = np.ascontiguousarray(pipes()), np.array(OUTLINE, float)
        D = ctypes.POINTER(ctypes.c_double)
        _LIB.setup.argtypes = [ctypes.c_double] * 3 + [ctypes.c_int, D, ctypes.c_int, D]
        _LIB.setup(F25.CORAL_L, F25.CORAL_R, F25.CORAL_HOLE, len(_BALLS), _BALLS.ctypes.data_as(D), len(_LINE), _LINE.ctypes.data_as(D))
        _LIB.overlap.argtypes, _LIB.overlap.restype = [D], ctypes.c_double
        _LIB.run.argtypes = [ctypes.c_int, D, ctypes.POINTER(ctypes.c_int), ctypes.c_double, ctypes.c_int, ctypes.c_int, D, D, ctypes.c_int, D, D]
    return _LIB


def run(state, awake, pictures, fork=None, trace=None):
    """Advance all bodies together, including any earlier coral they wake."""
    s, w = np.array(state, float).reshape(-1, 13), np.array(awake, np.int32)
    out, deep = np.zeros((pictures + 1, len(s), 7)), ctypes.c_double()
    D = ctypes.POINTER(ctypes.c_double)
    steps, centres, log = 0, None, None
    if fork is not None:
        assert fork.shape[1:] == (4, 3) and fork.flags.c_contiguous and fork.dtype == float
        assert trace.shape == ((len(fork)-1)*EVERY, 2) and trace.flags.c_contiguous and trace.dtype == float
        steps, centres, log = len(fork)-1, fork.ctypes.data_as(D), trace.ctypes.data_as(D)
    n = lib().run(len(s), s.ctypes.data_as(D), w.ctypes.data_as(ctypes.POINTER(ctypes.c_int)), DT, pictures * EVERY, EVERY, out.ctypes.data_as(D), ctypes.byref(deep), steps, centres, log)
    out[n:] = s[:, :7]
    if n > pictures or not w.any():
        out[min(n, pictures)] = s[:, :7]
    return s, w, out, deep.value


def overlap(p, q):
    s = np.r_[p, q].astype(float)
    return lib().overlap(s.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))


def axis(q):
    w, x, y, z = np.moveaxis(np.asarray(q), -1, 0)
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)], -1)


def frame(al, n):
    """Out and along of the face that branch n is on (n None: later), and the pipe's side."""
    a = (np.pi if al == "blue" else 0.) + (n // 2) * np.pi / 3
    return np.array([np.cos(a), np.sin(a), 0]), np.array([-np.sin(a), np.cos(a), 0]), (1 if n % 2 else -1)


def branch(al, n, level):
    """The end of a branch and the way it points, in the reef's frame."""
    o, s, side = frame(al, n)
    if level == 4:
        return o * .7797 + s * side * ALONG + [0, 0, 1.829], np.array([0, 0, 1.])
    x, z = STUBS[level]
    return o * x + s * side * ALONG + [0, 0, z], o * np.cos(np.radians(35)) + np.array([0, 0, np.sin(np.radians(35))])


def threaded(p, q, tip, way, below=.004):
    """How far a point of a pipe, `below` its end, stands inside a tube (metres from its nearer mouth), or -1."""
    a = axis(q)
    d = tip - way * below - p
    x = d @ a
    return F25.CORAL_L / 2 - abs(x) if np.linalg.norm(d - x * a) < F25.CORAL_HOLE else -1.


def seated(p, q, tip, way, level, o):
    """All the way down its branch, as every coral in the real video: in line with a straight branch, on the bend of the fourth level's."""
    if threaded(p, q, tip, way, .06 if level == 4 else .004) < .01:
        return False
    a = axis(q)
    rise = np.degrees(np.arctan2(a[2], a @ o)) % 180
    return (58 < rise < 82 and abs(p[2] - tip[2] + .166) < .03) if level == 4 else (24 < rise < 46 and abs((p - tip) @ way + .108) < .03)


def in_trough(p):
    return bool(.45 < p[2] < .80 and max(p[0] * np.cos(b) + p[1] * np.sin(b) for b in np.arange(6) * np.pi / 3) < .835)


L2 = F25.CORAL_L / 2
Z = np.array([0., 0., 1.])
NORMALS = np.array([frame("red", k*2)[0] for k in range(6)])
CLEAR = apart25.APOTHEM + apart25.HALF + .012


def smooth(u):
    u = np.clip(u, 0, 1)
    return u*u*(3 - 2*u)


class Driver:
    """Tabulate the wrist pivot, not the game piece. At fixed shoulder
    angle the slides are straight, so height gives travel directly."""

    def __init__(self, team, r, F):
        self.team, self.F = team, F
        self.R = R = C.Robot(team, r, F)
        self.loc = {j["name"]: j["loc"] for j in R.model["joints"]}
        self.top = S.TOP.get(team, C.R25.TOP_LIFT[team])
        self.name = S.HEAD[team][0]
        self.simple = self.name == "claw" or team == "4272"
        if team == "3683":
            pitch = np.full(len(F), 24.)
        elif team == "2056":
            pitch = np.clip(38 + R.v["arm"]*.7, -30, 78)
        else:
            pitch = np.array([np.degrees(j[self.name][4]) for j in R.joints])
        self.base = np.c_[R.at[:, :3], R.v["lift"], R.v["arm"], pitch]
        self.path = self.base.copy()
        self.lock = np.zeros(len(F), bool)
        lo, hi = getattr(C.R25, "LIMITS", {}).get(team, {}).get("arm", (-60, 82))
        self.angles = np.arange(lo, hi+.1, .5) if not self.simple and team != "3683" else np.array([0.])
        p = np.array([[self.joint(h, a, 0)[:3] for a in self.angles] for h in (0, self.top)])
        self.x, self.z = p[0, :, 0], p[0, :, 2]
        self.dx, self.dz = (p[1, :, 0]-self.x)/self.top, (p[1, :, 2]-self.z)/self.top

    def joint(self, lift, arm, pitch):
        j = S.pose(C.R25, self.team, lift, arm, 0, self.loc)
        S.articulate(self.team, j, pitch)
        return j[self.name]

    def pose(self, row, across, feed):
        x, y, yaw, lift, arm, pitch = row
        return C.held(self.team, [x, y, yaw, 0], {self.name: self.joint(lift, arm, pitch)},
                      "coral", grip=S.grip_at(self.team, across, feed))

    def solve(self, job, p, angle):
        """Solve at the last instant of contact. Keep the chassis outside
        the face and choose the shoulder nearest the filmed approach."""
        t = self.team
        b = self.base[job.i]
        pitch = angle - 90 if t == "1690" and not job.across else angle
        x = S.grip_at(t, job.across, job.stroke)[1][0]
        a = np.radians(pitch)
        want = p[2] + x*np.sin(a) - self.R.at[job.i, 3]
        h = (want - self.z)/np.where(self.dz > .05, self.dz, 1.)
        kx = self.x + self.dx*h + x*np.cos(a)
        if t == "4272":
            kx = self.x + .144*np.clip((h-.185)/.43, 0, 1) + x*np.cos(a)
        out = p @ job.o + kx
        legal = (h >= 0) & (h <= self.top) & (out >= CLEAR) & (self.dz > .05)
        if not legal.any():
            return
        dr = out - (b[:2] - job.c[:2]) @ job.o[:2]
        cost = abs(dr) + .003*abs(self.angles-b[4]) + .08*abs(h-b[3])
        k = np.argmin(np.where(legal, cost, np.inf))
        yaw = np.degrees(np.arctan2(-job.o[1], -job.o[0]))
        arm = -pitch if self.simple else self.angles[k]
        return np.r_[(job.c+p+job.o*kx[k])[:2], b[2]+(yaw-b[2]+180)%360-180, h[k], arm, pitch]


class Score:
    def __init__(self, piece, driver, al, rng, lanes):
        self.last, self.st = piece["steps"][-1], piece["steps"][-2]
        self.piece, self.driver, self.al = piece, driver, al
        self.level, self.team = lv, t = int(piece["note"][-1]), driver.team
        self.c = np.r_[F25.REEF[al], 0]
        self.f = self.st["f"][1]
        self.lane = lanes.get((t, self.f))
        self.angle, self.speed, self.depth, self.pause, self.fall = S.SCORES[t][lv-1]
        self.across = lv == 1 and t in ("2910", "1690")
        self.stroke = S.feed(t, self.across)
        self.g = max(self.f - (4 if lv == 4 and self.depth < .05 else 3 if lv == 1 or self.depth < .05 else 1), self.st["f"][0]+3)
        self.i = self.g - driver.F[0]
        self.rng = rng
        self.row = dict(team=t, level=lv, frame=self.f, alliance=al, let_go=self.g)
        if lv > 1:
            n = self.last["node"][1]
            self.tip, self.way = branch(al, n, lv)
            self.o, self.side, _ = frame(al, n)
            self.row["branch"] = n
        else:
            at = self.last["at"]-self.c
            self.o, self.side, _ = frame("red", round(np.arctan2(at[1], at[0])*3/np.pi)*2)

    def seated(self, r):
        if self.level == 1:
            return in_trough(r)
        return seated(r[:3], r[3:7], self.tip, self.way, self.level, self.o)

    def shots(self):
        """Aim the bore over the cap. At a shallow angle the free
        leading lip catches the cap and tips the tube up."""
        for k in range(240):
            r = self.rng.normal(size=5) * min(2., .45+k/45)
            deg = np.clip(self.angle+3*r[0], 15, 88)
            speed = np.clip(self.speed+.22*r[1], .5, 3.6)
            depth = self.depth+.018*r[2]
            u = self.o*np.cos(np.radians(deg)) + Z*np.sin(np.radians(deg))
            p = self.tip + u*(L2-depth) + .5*max(depth, 0)*(u-self.way)
            # Allow for gravity on a stand-off shot.
            p += self.side*(.004*r[3]) + Z*(.005*r[4] + .004 + 4.905*(min(depth, 0)/speed)**2)
            yield p, deg, speed, depth

    def low(self, state):
        """Prefer the nearest open lane, including the corners on a full face."""
        y0 = np.clip((self.driver.base[self.i, :2]-self.c[:2]) @ self.side[:2], -.34, .34)
        near = state[(state[:, 2] < .79) & (state[:, :3] @ self.o > .4)]
        slots = []
        for y in np.linspace(-.386, .386, 29):
            dy = abs(near[:, :3] @ self.side-y)
            span = abs(axis(near[:, 3:7]) @ self.side)*.145
            busy = np.maximum(0, (.23 if self.across else .145)+span-dy)
            slots.append((busy.sum()*3 + abs(y-y0)*.35, y))
        slots.sort()
        for k in range(1200):
            # Turn the wand to slip between two end-on pieces in a full trough.
            if k == 160 and self.team == "1690":
                self.across = False
            r = self.rng.normal(size=5)
            y = np.clip(slots[k % min(29, 4+k//3)][1] + .012*r[0], -.41, .41)
            speed = np.clip(self.speed + r[1]*.24, .32, 2.25)
            deg = np.clip(self.angle + r[2]*min(19, 6+k*.3), 2, 76)
            x = (.813 if self.across else .865) + r[3]*.038
            z = (.637 if self.across else .685) + r[4]*.038
            if k > 30:
                z += .032
            if k >= 160:
                y = self.rng.uniform(-.46, .46)
                if self.team == "1690":
                    x = self.rng.uniform(.74, .88)
                    deg = self.rng.uniform(45, 86)
                    z = self.rng.uniform(.705, .84)
                    speed = self.rng.uniform(.4, 1.15)
                else:
                    z = self.rng.uniform(.65, .835)
                    deg = self.rng.uniform(15, 70)
            yield self.o*x+self.side*y+Z*z, deg, speed, 0.

    def releases(self, state, stats):
        if self.level > 1:
            yield from self.shots()
            return
        # L1 has no assigned pipe. When the face is full, try the
        # nearest corner of the next trough before risking a spill.
        origin = self.o.copy()
        side = self.side.copy()
        order = sorted((-1, 1), key=lambda sign: sum((state[:, 2] < .74) & (state[:, :3] @ (.5*origin+sign*.866*side) > .58)))
        for sign in [0, *order]:
            if sign:
                self.o = .5*origin+sign*np.sqrt(.75)*side
                self.side = .5*side-sign*np.sqrt(.75)*origin
            self.row["trough_turn_deg"] = sign*60
            before = stats[4]
            attempts = self.low(state)
            if self.lane and not sign:
                # Replay the best previous fit first, then search from
                # the beginning if this heap has settled differently.
                seed = self.rng.bit_generator.state
                across = self.across
                lane, *trim = self.lane
                for _ in range(lane):
                    candidate = next(attempts)
                if trim:
                    dx, dy, dz, da, dv = trim
                    p, deg, speed, depth = candidate
                    candidate = p+self.o*dx+self.side*dy+Z*dz, deg+da, speed+dv, depth
                self.row["lane"] = lane
                yield candidate
                del self.row["lane"]
                self.rng.bit_generator.state = seed
                self.across = across
                attempts = self.low(state)
            for candidate in attempts:
                if stats[4]-before >= (18 if self.team == '1690' else 95):
                    break
                yield candidate

    def motion(self, final, speed, depth):
        """Joint samples through release. Accelerate then run at wheel
        speed. Cup and dunk scores move the head down onto the branch."""
        d, t = self.driver, self.team
        sweep = t == "1690" or depth > self.stroke+.012
        n = min(self.g-self.st["f"][0], max(2, int(np.ceil(1.32*self.stroke*30/speed))))
        # Integral of a linear rise to speed followed by constant feed.
        duration = 1.32*self.stroke*30/speed
        j = np.arange(-n, 1)
        u = np.maximum(0, 1+j/max(duration, 1.e-8))
        feed = self.stroke*np.where(u < .485, u*u/.97, u-.2425)/.7575
        if duration > n:
            return
        lead = 6 if sweep else 3
        rows = np.tile(final, (n+lead+1, 1))
        if sweep:
            # A short stroke along the branch. Only the cup is still
            # travelling at vent. The roller head brakes as the nip clears.
            a = np.radians(final[-1] + (90 if t == "1690" and not self.across else 0))
            u = self.o*np.cos(a)+Z*np.sin(a)
            if t == "1690":
                back = np.minimum(np.arange(n+lead, -1, -1)*speed/30, .218)
            else:
                back = (.10 if self.level < 4 else .148)*smooth((-np.arange(-n-lead, 1)-1)/(n+lead-1))
            # At a fixed shoulder angle, lift translates the pivot in
            # a known direction. Subtract that travel from the drive.
            k = np.argmin(abs(d.angles-final[4]))
            dh = back*u[2]/d.dz[k]
            rows[:, 3] += dh
            rows[:, :2] += (back*np.cos(a)+dh*d.dx[k])[:, None]*self.o[:2]
            if np.max(rows[:, 3]) > d.top+.0001 or np.min(rows[:, 3]) < 0:
                return
        samples = []
        for row, x in zip(rows, np.r_[np.zeros(lead), feed]):
            p, q = d.pose(row, self.across, x)
            samples.append(np.r_[p-self.c, q])
        samples = np.array(samples)
        p, q = samples[-1, :3], samples[-1, 3:]
        v = 30*(p-samples[-2, :3]) if t == "1690" else -speed*(self.o*np.cos(np.radians(final[-1]))+Z*np.sin(np.radians(final[-1])))
        return rows, feed, samples, np.r_[p, q, v, 0., 0., 0.]

    def set_path(self, rows, feed):
        d, i = self.driver, self.i
        start = i-len(rows)+1
        # Match the tracked path outside the approach and exit windows.
        # Keep the scoring frames exact even when two pickups are very close.
        j = np.arange(len(d.F))
        dist = np.linalg.norm(rows[0, :2]-d.base[start, :2])
        rise = int(np.clip(13 + dist*15, 15, 29))
        fall = max(self.fall, int(np.clip(dist*18, 0, 26)))
        # Finish turning the wrist before crossing the lip. A straight
        # interpolation of shoulder and lift can sweep through a lower stub.
        w = smooth(1+(j-start+4)/rise)*smooth(1+(i+self.pause-j)/fall)
        w[d.lock] = 0
        aim = rows[np.clip(j-start, 0, len(rows)-1)]
        # Peel the cup off sideways. The dunk head has to clear the
        # trailing lip before swinging past it on the return.
        if self.team == "1690":
            pull = 1 - np.clip(1-(j-i)/4, 0, 1)**2
            aim[:, :2] += (.180*pull)[:, None]*self.o[:2]
            aim[:, 3] = np.maximum(0, aim[:, 3]-.052*pull)
        elif self.team == "2056" or (self.team in ("2910", "1323", "4414") and self.level < 4):
            # Back out along the mouth to leave room for the first bounce.
            pitch = np.radians(rows[-1, 5])
            pull = .21*(1 - np.clip(1-(j-i)/5, 0, 1)**2)
            k = np.argmin(abs(d.angles-rows[-1, 4]))
            dh = np.minimum(d.top-aim[:, 3], pull*np.sin(pitch)/d.dz[k])
            aim[:, 3] += dh
            aim[:, :2] += (pull*np.cos(pitch)+dh*d.dx[k])[:, None]*self.o[:2]
        aim[:, 2] = d.path[:, 2] + (aim[:, 2]-d.path[:, 2]+180)%360-180
        drive = smooth(1+(j-start)/rise)*smooth(1+(i+self.pause-j)/fall)
        drive[d.lock] = 0
        d.path[:, :3] += drive[:, None]*(aim[:, :3]-d.path[:, :3])
        d.path[:, 3:] += w[:, None]*(aim[:, 3:]-d.path[:, 3:])
        for k in range(max(0, start-rise, self.st["f"][0]-d.F[0]), start):
            if d.lock[k]:
                continue
            p, q = d.pose(d.path[k], self.across, 0.)
            side = np.argmax(NORMALS @ (p-self.c))
            out = NORMALS[side]
            a = abs(axis(q) @ out)
            nose = (p-self.c) @ out - L2*a - F25.CORAL_R*np.sqrt(max(0., 1-a*a))
            back = max(0., .844-nose)*smooth((start-k)/4)
            d.path[k, :2] += back*out[:2]
        d.lock[start:i+1] = True
        self.st["f"][1] = self.g
        self.st["feed"] = feed.tolist()
        if self.across:
            self.st["across"] = True
        self.row["from_"] = self.g-len(feed)+1
        self.row["aligned"] = int(d.F[start])


def cuts(samples, state):
    """Conservative check of the guided stroke against neighbouring coral.
    Closest approach of the two finite centre lines, sampled every 8 mm."""
    if not len(state):
        return False
    near = state[np.linalg.norm(state[:, :3]-samples[-1, :3], axis=1) < .72]
    if not len(near):
        return False
    points = samples[:, None, :3] + np.linspace(-L2, L2, 39)[None, :, None]*axis(samples[:, 3:])[:, None]
    for r in near:
        d = points-r[:3]
        a = axis(r[3:7])
        along = d @ a
        rad = np.sqrt(np.maximum(0, (d*d).sum(-1)-along**2))
        if ((rad < 2*F25.CORAL_R-.005) & (abs(along) < L2-.004)).any():
            return True
    return False


def simulate(jobs, end):
    """Try from the same state each time. Commit only up to the next
    release so even simultaneous shots fall in the same physics world."""
    state, awake = np.empty((0, 13)), np.zeros(0, np.int32)
    for k, job in enumerate(jobs):
        wait = (jobs[k+1].g if k+1 < len(jobs) else end) - job.g
        stats = [0]*5
        trials = job.releases(state, stats)
        for p, angle, speed, depth in trials:
            stats[0] += 1
            row = job.driver.solve(job, p, angle)
            if row is None:
                continue
            stats[1] += 1
            motion = job.motion(row, speed, depth)
            if motion is None:
                continue
            rows, feed, samples, release = motion
            stats[2] += 1
            # A parked neighbour cannot yield while it too is feeding.
            if job.level == 1:
                conflict = False
                for other in jobs[:k][::-1]:
                    if other.g < job.g-len(rows):
                        break
                    if other.team == job.team:
                        continue
                    first = job.i-len(rows)+1
                    for h in range(first, other.i+1):
                        if apart25.push(apart25.square(rows[h-first], .46), apart25.square(other.driver.path[h], .46)) is not None:
                            conflict = True
                if conflict:
                    continue
            if any(overlap(r[:3], r[3:]) > .001 for r in samples[::-1]):
                continue
            stats[3] += 1
            if cuts(samples, state):
                continue
            stats[4] += 1
            if stats[4] % 10 == 0:
                print("  trying", job.team, job.f, stats, flush=True)
            s, w = np.vstack([state, release]), np.r_[awake, 1]
            # Predict to rest, but keep the state right before any other
            # shot. This also checks the entire pile for late spills.
            # Quickly discard a miss before waiting for an unrelated
            # heap to settle. The accepted trajectory always starts afresh.
            if stats[4] > 2:
                near = np.linalg.norm(s[:, :3]-p, axis=1) < .75
                early = run(s[near], w[near], 15)[0][-1]
                if early[2] < .41 or (job.level > 1 and early[2] < job.tip[2]-.4):
                    continue
            span = min(wait, 90)
            mid, on, path, deep = run(s, w, span)
            test, moving = mid, on
            if span < 90 and on.any():
                test, moving, _, deep = run(mid, on, 90-span)
            if job.level == 1 and moving.any() and all(j.seated(r) for j,r in zip(jobs, test)):
                later, _, _, _ = run(test, moving, 180)
                if not all(j.seated(r) for j,r in zip(jobs, later)):
                    continue
            if deep > .006 or not all(j.seated(r) for j, r in zip(jobs, test)):
                continue
            if moving[-1] and np.linalg.norm(test[-1, 7:10]) > .1:
                continue
            if wait > span and on.any():
                mid, on, rest, deep = run(mid, on, wait-span)
                if not all(j.seated(r) for j, r in zip(jobs, mid)):
                    continue
                path = np.vstack([path, rest[1:]])
            break
        else:
            raise ValueError((job.row, "no release", stats))
        job.set_path(rows, feed)
        job.row.update(across=job.across, ok=True, rises_deg=round(float(angle), 2), speed_m_s=round(float(np.linalg.norm(release[7:10])), 4),
                       stroke_m=round(job.stroke, 5), trials=stats[0], shots=stats[4])
        print(job.team, job.level, job.f, stats, flush=True)
        job.path = [[job.g, *release[:7]]]
        for j, a in enumerate(jobs[:k+1]):
            if len(path) > 1:
                changed = np.max(abs(np.diff(path[:, j], axis=0)), axis=1) > 1.e-7
                for index in np.flatnonzero(changed):
                    if a.path[-1][0] < job.g+index:
                        a.path.append([job.g+index, *path[index, j]])
                    a.path.append([job.g+index+1, *path[index+1, j]])
        state, awake = mid, on
    for job, r in zip(jobs, state):
        job.row["seated"] = bool(job.seated(r))
        p = np.array(job.path)
        job.row["first_seated"] = next((int(a[0]) for a in p if job.seated(a[1:])), None)
        p[:, 1:4] += job.c
        target = dict(node=job.last["node"]) if job.level > 1 else dict(level=1)
        job.piece["steps"][-1] = dict(f=[job.g+1, job.last["f"][1]], sim=[[int(r[0]), *r[1:].round(8).tolist()] for r in p], **target)


def process(spec):
    B.screen(spec["layout"])
    C.R25 = B.robots(spec.get("robots_from", "robots25"))
    first, end = spec["clip"]
    F = np.arange(first-C.PAD, end+C.PAD)
    drivers = {t: Driver(t, r, F) for t, r in spec["robots"].items()}
    todo = []
    for piece in spec["pieces"]:
        if piece["kind"] == "coral" and "scores it on level" in piece.get("note", ""):
            before, last = piece["steps"][-2:]
            al = last["node"][0] if "node" in last else ("blue" if last["at"][0] < F25.CX else "red")
            if before["held"] in S.HOOK and "node" in last:
                continue
            rng = np.random.default_rng([25, before["f"][1], int(before["held"])])
            todo.append(Score(piece, drivers[before["held"]], al, rng, S.LANES.get(spec.get("match"), {})))
    # A pair sharing the same face needs room to trade places. Use
    # a little of the uncertainty in the score-bar reading on each side.
    last = {}
    for j in sorted(todo, key=lambda j: j.f):
        if j.level == 1:
            continue
        face = (j.al, j.row["branch"]//2)
        prev = last.get(face)
        if prev and prev.team != j.team and j.f-prev.f < 25:
            for job, shift in ((prev, -1), (j, 2)):
                job.g += shift
                job.i += shift
                job.row["let_go"] = job.g
        last[face] = j
    todo.sort(key=lambda j: j.g)
    for al in ("blue", "red"):
        simulate([j for j in todo if j.al == al], end+C.PAD)
    return drivers, todo


def measure(job, robot, retreat):
    """Re-read the output at the grip, including the rendered head mesh.
    Negative gap is compression into the tube's outer envelope."""
    st, d, row = job.st, job.driver, job.row
    names = [d.name] + (["intake"] if job.team == "2073" else [])
    verts = []
    for part in robot.model["parts"]:
        if part["kind"] != "mesh" or part.get("joint") not in names:
            continue
        v = np.asarray(part["verts"])
        verts.append(v)
        # Midpoints catch the centre of the roller tread and long shafts.
        for size in set(map(len, part["faces"])):
            f = np.array([f for f in part["faces"] if len(f) == size])
            verts.append(.5*(v[f]+v[np.roll(f, 1, axis=1)]).reshape(-1, 3))
    pts = np.vstack(verts)
    worst, gap, opening, insert, compression, mismatch, held = 0., 0., None, 0., 0., 0., 0.
    times = [sample[0] for sample in job.path]
    for f in range(row["aligned"], min(d.F[-1]+1, job.g+18)):
        i = f-d.F[0]
        x, y, h, z = robot.at[i]
        a = np.radians(h)
        c, s = np.cos(a), np.sin(a)
        base = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
        j = robot.joints[i][d.name]
        c, s = np.cos(j[4]), np.sin(j[4])
        R = base @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        pivot = base @ j[:3]+[x, y, z]
        if f <= job.g:
            p, q = robot.carry(i, st, "coral")
            if f == job.g:
                mismatch = np.linalg.norm(p-job.c-job.path[0][1:4])
            worst = max(worst, overlap(p-job.c, q))
            if job.level > 1:
                deep = threaded(p-job.c, q, job.tip, job.way)
                if deep > 0 and opening is None:
                    opening = f
                if f == job.g:
                    insert = max(0, deep)
        else:
            sample = job.path[np.searchsorted(times, f, side="right")-1]
            p, q = sample[1:4]+job.c, sample[4:]
        centre = R.T @ (p-pivot)
        ax = R.T @ axis(q)
        def distance(v):
            r = pts-v
            along = r @ ax
            radial = np.linalg.norm(r-along[:, None]*ax, axis=1)
            return np.maximum(abs(along)-L2, radial-F25.CORAL_R).min()
        margin = distance(centre)
        compression = max(compression, -margin)
        if f > job.g and margin < -.0045 and retreat is not None:
            # When a folding arm would sweep back through a scored
            # tube, reverse a little earlier, leaving the tube alone.
            for step in np.arange(.025, .46, .025):
                if distance(centre-step*(R.T @ job.o)) > .008:
                    break
            for k in range(max(job.i+1, i-6), min(len(d.F), i+7)):
                dist = step*smooth(1-abs(k-i)/7)
                if not d.lock[k] and dist > np.linalg.norm(retreat[k]):
                    retreat[k] = dist*job.o[:2]
        if f <= job.g:
            gap = max(gap, margin)
            held = compression
        if f == job.g:
            if job.level > 1:
                target = job.tip
            else:
                target = .832*job.o+job.side*((p-job.c) @ job.side)+.457*Z
            row["claw_to_tip_m"] = round(float(np.linalg.norm(pts-R.T @ (target+job.c-pivot), axis=1).min()), 5)
    correction = np.linalg.norm(d.path[:, :2]-d.base[:, :2], axis=1)
    row.update(held_compression_m=round(float(held), 6), claw_off_m=round(float(gap), 6), claw_overlap_m=round(float(compression), 6),
               join_error_m=round(float(mismatch), 8), guided_reef_overlap_m=round(float(worst), 6),
               first_hook=opening, insertion_m=round(float(insert), 4),
               moved_m=round(float(correction[job.i]), 4), max_move_m=round(float(max(correction[job.i-14:job.i+13])), 4))


def save(spec, drivers, todo, passes=3):
    retreat = {t: np.zeros_like(d.path[:, :2]) for t, d in drivers.items()}
    xy, error = apart25.locked_apart({t: d.path for t, d in drivers.items()}, {t: d.lock for t, d in drivers.items()})
    print("clearance residual", error)
    for t, d in drivers.items():
        r, F = spec["robots"][t], d.F
        d.path[:, :2] = xy[t]
        # The original tracks can be sampled every other picture. Preserve
        # the in-between poses too, including simultaneous scores.
        p = np.c_[d.path[:, :3], d.R.at[:, 3]]
        p[:, 2] = np.degrees(np.unwrap(np.radians(p[:, 2])))
        r["path"] = [[int(f), *v] for f, v in zip(F, p.round(7).tolist())]
        for k, name in enumerate(("lift", "arm", "coral_pitch"), 3):
            r[name] = [[int(f), v] for f, v in zip(F, d.path[:, k].round(7).tolist())]
        R = C.Robot(t, r, F)
        for j in todo:
            if j.team == t:
                measure(j, R, retreat[t] if passes else None)
    if passes and any(p.any() for p in retreat.values()):
        for t, d in drivers.items():
            d.path[:, :2] += retreat[t]
        return save(spec, drivers, todo, passes-1)
    return [j.row for j in todo]


def accepted(base, src):
    spec = json.loads(src.read_text())
    report = json.loads(src.with_suffix(".report.json").read_text())
    same = ("match", "clip", "layout", "teams")
    if any(base.get(k) != spec.get(k) for k in same) or base["robots"].keys() != spec["robots"].keys():
        raise ValueError("wrong reference match")
    if any(r.get("passive") for r in spec["robots"].values()):
        raise ValueError("expected the accepted motion before the passive fork update")
    markers = set()
    for p, q in zip(base["pieces"], spec["pieces"], strict=True):
        if p["kind"] != q["kind"] or p.get("note") != q.get("note"):
            raise ValueError("reference pieces in different order")
        if p["kind"] == "coral" and "scores it on level" in p.get("note", ""):
            st, last = p["steps"][-2:]
            old, sim = q["steps"][-2:]
            if st["held"] != old["held"] or last.get("node") != sim.get("node") or "sim" not in sim:
                raise ValueError("different reference placement")
            markers.add((st["held"], st["f"][1], int(p["note"][-1])))
    if markers != {(r["team"], r["frame"], r["level"]) for r in report}:
        raise ValueError("different reference score markers")
    print("keeping accepted neighbours from", src)
    return spec, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("motion")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report")
    ap.add_argument("--reference", type=Path, help="accepted tracks, defaults to the matching round1/ file beside base/")
    args = ap.parse_args()
    spec = json.loads(Path(args.motion).read_text())
    if any("sim" in s for p in spec["pieces"] for s in p["steps"]):
        raise SystemExit("this file already has physics in it")
    import copy
    import passive25
    base = spec
    src = args.reference
    motion = Path(args.motion).resolve()
    if src is None and motion.parent.name == "base" and S.HOOK.keys() & base["robots"].keys():
        # The exact surrounding traffic and growing L1 pile are part of
        # the input to a revision. Don't accidentally refit them all.
        paired = motion.parent.parent / "round1" / motion.name
        if paired.is_file():
            src = paired
    if src:
        spec, report = accepted(base, src)
    else:
        spec = copy.deepcopy(base)
        drivers, todo = process(spec)
        report = save(spec, drivers, todo)
        for p in spec["pieces"]:
            if "scores it on level" in p.get("note", "") and "node" in p["steps"][-1]:
                st, last = p["steps"][-2:]
                if st["held"] in S.HOOK:
                    al, n, lv = last["node"]
                    report.append(dict(team=st["held"], frame=st["f"][1], alliance=al, level=lv, branch=n))
        report.sort(key=lambda r: r["frame"])
    passive25.apply(base, spec, report)
    print(sum(r["seated"] for r in report), "of", len(report), "seated")
    Path(args.out).write_text(json.dumps(spec, separators=(",", ":")))
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    sys.modules["coral25"] = sys.modules[__name__]
    main()
