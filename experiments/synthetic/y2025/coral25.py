"""Coral that obeys physics: from the moment a robot lets go of it to where it comes to rest on the reef.

    python y2025/coral25.py <match.json> --out <match.json> [--report <file.json>]

Every scored coral is let go in the pose its robot's claw really has, flies with a speed the rollers could have given it, meets the pipes and the
trough of FIRST's drawings (coral_sim.c: hard contact, friction, tubes against tubes) and rests where that leaves it. The speed is searched: a few dozen
ways of letting go are tried for each coral, and the gentlest one that ends on its branch (or in the trough) is kept. A later coral can knock an earlier
one. The path goes into the piece's last step as {"sim": [[frame, x, y, z, qw, qx, qy, qz], ...]}, which clip25.py draws and which is also the truth.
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
SPOT_L1 = (.70, .53)
REACH = {"3683": 1.66, "1285": 1.66}                                  # lifts that go higher in the video than the robot file allows: the claw stands over the pipe's end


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
        _LIB.run.argtypes = [ctypes.c_int, D, ctypes.POINTER(ctypes.c_int), ctypes.c_double, ctypes.c_int, ctypes.c_int, D, D, ctypes.c_int, D]
    return _LIB


def run(state, awake, pictures, hand=None):
    """Let the tubes move for some pictures; hand: places and turns, one a picture, along which a robot leads the last tube before it lets go.
    Returns state, awake, the path [picture, body, place + turn], the deepest overlap."""
    hand = np.zeros((1, 7)) if hand is None else np.ascontiguousarray(hand, float)
    s, w = np.array(state, float).reshape(-1, 13), np.array(awake, np.int32)
    out, deep = np.zeros((pictures + 1, len(s), 7)), ctypes.c_double()
    D = ctypes.POINTER(ctypes.c_double)
    n = lib().run(len(s), s.ctypes.data_as(D), w.ctypes.data_as(ctypes.POINTER(ctypes.c_int)), DT, pictures * EVERY, EVERY, out.ctypes.data_as(D), ctypes.byref(deep), len(hand), hand.ctypes.data_as(D))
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


def qmul(a, b):
    return np.array([a[0] * b[0] - a[1:] @ b[1:], *(a[0] * b[1:] + b[0] * a[1:] + np.cross(a[1:], b[1:]))])


def turned(q, w, t):
    n = np.linalg.norm(w)
    if n < 1e-9:
        return q
    h = n * t / 2
    return qmul(np.r_[np.cos(h), np.sin(h) * w / n], q)


def on_pipe(tip, way, u, depth):
    """Middle of a tube that points along u with `depth` of the pipe inside it (less than 0: still short of the pipe's end)."""
    return tip - way * depth / 2 + u * (F25.CORAL_L / 2 - depth / 2) if depth > 0 else tip - way * depth + u * F25.CORAL_L / 2


def tries_low(p, q, v, spot, rng):
    out = []
    for t in (.10, .14, .18, .23, .28, .34, .42):
        for dx in (-.05, 0, .05):
            for w in ([0, 0, 0], rng.normal(size=3) * 1.5, rng.normal(size=3) * 1.5):
                o = spot / np.linalg.norm(spot[:2]) * [1, 1, 0]
                v0 = (spot + o * dx - p) / t + np.array([0, 0, 4.905 * t])
                sp = np.linalg.norm(v0 - v)
                if sp < 4.5:
                    out.append((v0, np.array(w, float), sp + .12 * np.linalg.norm(w)))
    return sorted(out, key=lambda r: r[2])


RISE, STAY, FALL = 14, 3, 16                                        # pictures in which a robot takes up its corrected pose, keeps it after letting go, and leaves it
TAKE_, PUSH = (3, 6), 7                                              # pictures from the claw's own hold to the pipe's end (the second when the first does not work), and along the pipe


def smooth(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def settle(state, awake, p, q, v0, w0, ok, hand=None):
    """Let one more tube go among those near it. Returns its last state and the deepest overlap, or None when it ends elsewhere."""
    near = np.linalg.norm(state[:, :3] - p, axis=1) < .9 if len(state) else np.zeros(0, bool)
    s, w = np.vstack([state[near], np.r_[p, q, v0, w0]]), np.r_[awake[near] * 0, 1].astype(np.int32)
    if hand is not None:
        s, w, _, deep = run(s, w, len(hand) - 1, hand)
        if deep > .012:
            return None
    for _ in range(8):
        s, w, _, deep = run(s, w, 18)
        if not ok(s[-1], False) or deep > .012:
            return None
        if not w.any():
            break
    if w[-1] and s[-1, 2] < .8:                                      # still creeping about in the trough
        return None
    if ((state[near][:, 2] > .42) & (s[:-1, 2] < .42)).any():        # it may not knock another one out of the trough
        return None
    return (s[-1], deep) if ok(s[-1], True) else None


def spilled(state, awake, rows):
    """How many tubes lie outside the trough that lay in it, when one more is laid down along these rows (its own fall counts too)."""
    near = np.linalg.norm(state[:, :3] - rows[-1, :3], axis=1) < 1.1 if len(state) else np.zeros(0, bool)
    s, w, _, deep = run(np.vstack([state[near], np.r_[rows[0], np.zeros(6)]]), np.r_[awake[near] * 0, 1], len(rows) - 1, rows)
    s, w, _, _ = run(s, w, 75)
    return int(((state[near][:, 2] > .42) & (s[:-1, 2] < .42)).sum()) + .5 * float(s[-1, 2] < .42) + 9 * float(deep > .012)


class Hands:
    """A robot's claw through the match, with the small corrections of lift, arm and place that bring its coral to a branch as real robots do."""

    def __init__(self, team, R, F):
        self.team, self.R, self.F = team, R, F
        self.loc = {j["name"]: j["loc"] for j in R.model["joints"]}
        self.add = np.zeros((len(F), 5))                             # x, y, turn (degrees), lift, arm
        lim = getattr(C.R25, "LIMITS", {}).get(team, {})
        self.arm = tuple(lim["arm"]) if "arm" in lim else (-88., 132.)
        self.top = REACH.get(team, C.R25.TOP_LIFT[team])
        self.L, self.A = np.linspace(0, self.top, 36), np.arange(self.arm[0], self.arm[1] + .1, 4.)
        rows = [[C.held(team, [0, 0, 0, 0], C.R25.pose(team, h, b, 0, self.loc), "coral") for b in self.A] for h in self.L]
        self.x, self.z = (np.array([[c[0][k] for c in r] for r in rows]) for k in (0, 2))
        e = axis(np.array([[c[1] for c in r] for r in rows]))
        self.way = np.arctan2(e[..., 2], -e[..., 0])                 # its rise when the robot looks at the reef, 0 to 180 degrees

    def pose(self, i, extra=(0, 0, 0, 0, 0)):
        d = self.add[i] + extra
        at = self.R.at[i] + [d[0], d[1], d[2], 0]
        lift, arm = np.clip(self.R.v["lift"][i] + d[3], 0, self.top), np.clip(self.R.v["arm"][i] + d[4], *self.arm)
        return C.held(self.team, at, C.R25.pose(self.team, lift, arm, self.R.v["intake"][i], self.loc), "coral")

    def reach(self, i, c, rise, o, side, room=1.):
        """The correction at row i that brings the held coral's middle to c, rising by `rise` radians away from the reef, and what it lacks. room: how much of the way to its best place the robot may move (1: all of it, 0: it stays where it is)."""
        x, y, h = (self.R.at[i] + np.r_[self.add[i, :3], 0])[:3]
        turn = float((np.degrees(np.arctan2(-o[1], -o[0])) - h + 180) % 360 - 180)
        turn = float(np.clip(turn, -15, 15)) * room if abs(turn) < 40 else 0.
        skew = np.radians((h + turn - np.degrees(np.arctan2(-o[1], -o[0]))) % 90)
        near = apart25.APOTHEM + .015 + apart25.HALF * (np.cos(skew) + np.sin(skew))
        a = np.radians(h + turn)
        fwd = np.array([np.cos(a), np.sin(a)])
        look = -(fwd @ o[:2])
        want, base = c[:2] @ o[:2], np.array([x, y])
        dr = want - (base @ o[:2] - self.x * look)
        now_ = base @ o[:2]
        back = np.clip(dr, min(0., near - now_) if room else 0., max(.28 * room, near - now_))   # not nearer than its bumpers allow
        bend = abs((self.way - rise + np.pi / 2) % np.pi - np.pi / 2)
        l0, a0 = self.R.v["lift"][i] + self.add[i, 3], self.R.v["arm"][i] + self.add[i, 4]
        gx, gz = dr - back, c[2] - self.z                              # what is missing: across the tube it must be small, along it the rollers push
        ju, jv = gx * np.cos(rise) + gz * np.sin(rise), -gx * np.sin(rise) + gz * np.cos(rise)
        cost = np.hypot(.35 * ju, jv) + .14 * bend + .45 * abs(back) + .0006 * abs(self.A[None] - a0) + .02 * abs(self.L[:, None] - l0)
        j, k = np.unravel_index(cost.argmin(), cost.shape)
        off = (c[:2] - base - fwd * self.x[j, k]) @ side[:2]
        slip = np.clip(off, -.22 * room, .22 * room)
        return float(cost[j, k] + 1.5 * abs(off - slip) + .1 * abs(slip)), np.r_[o[:2] * back[j, k] + side[:2] * slip, turn, self.L[j] - self.R.v["lift"][i], self.A[k] - self.R.v["arm"][i]] - np.r_[0, 0, 0, self.add[i, 3:]]


def clash(hands, team, rows, extras):
    """How deep a robot's outline would stand in another robot, a wall or a reef (metres), over some rows, with these corrections."""
    H, worst = hands[team], 0.
    for i, e in zip(rows, extras):
        if not 0 <= i < len(H.F):
            continue
        S = apart25.square(H.R.at[i, :3] + H.add[i, :3] + e[:3])
        for p, v in _WALLS:
            worst = max(worst, -((S - p) @ v).min())
        others = [apart25.square(h.R.at[i, :3] + h.add[i, :3]) for t, h in hands.items() if t != team and np.abs(h.R.at[i, :2] - H.R.at[i, :2]).max() < 1.9]
        for q in [*_HEXES, *others]:
            m = apart25.push(S, q)
            if m is not None:
                worst = max(worst, float(np.linalg.norm(m)))
    return worst


def plan(hands, team, F, al, n, level, gs, TAKE=3, look=False):
    """Every way of coming to a branch from picture gs on, best first."""
    H, c0, out = hands[team], np.r_[F25.REEF[al], 0.], []
    (tip, way), (o, side, _) = branch(al, n, level), frame(al, n)
    ga, gb = gs + TAKE, gs + TAKE + PUSH
    for deg in range(50, 131, 10) if level == 4 else range(15, 66, 10):
        r = np.radians(deg)
        u = o * np.cos(r) + np.array([0, 0, np.sin(r)])
        skew = abs(np.sin(r - (np.pi / 2 if level == 4 else np.radians(35))))
        depth = min(.13 if level == 4 else .17, .045 / max(skew, 1e-6))
        lift = np.array([0, 0, .012 * (level != 4)])
        wa, wb = on_pipe(tip, way, u, -.035) + lift, on_pipe(tip, way, u, depth) + lift * .5
        for room in (1., .5, .2, 0.) if look else (1.,):
            ca, xa = H.reach(ga - F[0], wa + c0, r, o, side, room)
            cb, xb = H.reach(gb - F[0], wb + c0, r, o, side, room)
            cost = ca + cb + .15 * skew
            if look:                                                 # no robot may be pushed into another, or into the field
                n_ = [g - F[0] for g in (ga - 7, ga, ga + 3, gb, gb + STAY + 3, gb + STAY + 9)]
                e_ = [(xa + (xb - xa) * smooth((i + F[0] - ga) / PUSH)) * lead(i + F[0], ga, gb) for i in n_]
                cost += 8 * max(0., clash(hands, team, n_, e_) - max(clash(hands, team, n_, np.zeros((6, 5))), .015))
            out.append((cost, deg, u, wa, wb, xa, xb))
    return sorted(out, key=lambda q: q[0])


def lead(g, ga, gb):
    """How much of its correction a robot has taken up at picture g."""
    return smooth((g - (ga - RISE)) / RISE) * smooth((gb + STAY + FALL - g) / FALL)


def when_to(hands, team, F, al, n, level, f, soon, stop):
    """The pictures at which it could start for a branch, best first."""
    lo = max(soon, f - 3 - PUSH - 5)
    return sorted((plan(hands, team, F, al, n, level, g)[0][0] + .012 * abs(g + 3 + PUSH - 1 - f), g) for g in range(lo, max(lo, min(f - 3 - PUSH + 6, stop - 6 - PUSH - 1)) + 1))


def line_up(hands, F, todo, first, end):
    """Bring every robot to where its claw reaches the branch it scores on; the others give way, so that no two stand in each other."""
    firm = {t: np.ones(len(F)) for t in hands}
    for f, al, piece in sorted(((f, al, p) for al, j in todo.items() for f, p in j), key=lambda q: q[0]):
        level = int(piece["note"].split()[-1])
        if level == 1:
            continue
        last, before = piece["steps"][-1], piece["steps"][-2]
        team, n = before["held"], last["node"][1]
        gs = when_to(hands, team, F, al, n, level, f, max(before["f"][0] + 1, first), min(last["f"][1], end) - 2)[0][1]
        ga, gb = gs + 3, gs + 3 + PUSH
        _, _, _, _, _, xa, xb = plan(hands, team, F, al, n, level, gs)[0]
        w = lead(F, ga, gb)
        hands[team].add[:, :3] += ((xa + (xb - xa) * smooth((F - ga) / PUSH)[:, None]) * w[:, None])[:, :3]
        firm[team] = np.maximum(firm[team], 1 + 40 * w)
    X, worst = apart25.apart({t: H.R.at[:, :3] + H.add[:, :3] for t, H in hands.items()}, firm=firm)
    for t, H in hands.items():
        H.add[:, :2] = X[t][:, :2] - H.R.at[:, :2]
    return worst


_WALLS, _HEXES = apart25.planes(), [apart25.hexagon(c) for c in apart25.REEF]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("motion")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report")
    a = ap.parse_args()
    spec = json.loads(Path(a.motion).read_text())
    if any("sim" in s for p in spec["pieces"] for s in p["steps"]):
        raise SystemExit("this file already has physics in it")
    B.screen(spec["layout"])
    C.R25 = B.robots(spec.get("robots_from"))
    first, end = spec["clip"]
    F = np.arange(first - C.PAD, end + C.PAD)
    hands = {t: Hands(t, C.Robot(t, r, F), F) for t, r in spec["robots"].items()}
    rng = np.random.default_rng(25)
    report, todo = [], dict(blue=[], red=[])
    for piece in spec["pieces"]:
        if piece["kind"] == "coral" and "scores it on level" in piece.get("note", ""):
            last = piece["steps"][-1]
            todo[last["node"][0] if "node" in last else ("blue" if last["at"][0] < F25.CX else "red")].append((piece["steps"][-2]["f"][1], piece))
    print("robots lined up; what still overlaps:", round(line_up(hands, F, todo, first, end), 3), "m", flush=True)
    for al, jobs in todo.items():
        c0 = np.r_[F25.REEF[al], 0.]
        jobs.sort(key=lambda j: j[0])
        state, awake, paths, now = np.zeros((0, 13)), np.zeros(0, np.int32), [], None

        def on(to, hand=None):                                       # let what still moves go on until picture `to`
            nonlocal state, awake, now
            if now is not None and to > now and awake.any():
                s, w, out, _ = run(state, awake, to - now, hand)
                for i, k in enumerate(paths):
                    k += [[now + j, *out[j, i]] for j in range(1, to - now + 1)]
                state, awake = s, w
            now = to if now is None else max(now, to)

        for f, piece in jobs:
            last, before = piece["steps"][-1], piece["steps"][-2]
            team, level = before["held"], int(piece["note"].split()[-1])
            H = hands[team]
            soon = max(before["f"][0] + 1, now if now is not None else first)
            stop = min(last["f"][1], end) - 2
            row = dict(team=team, level=level, frame=f, alliance=al)
            if level > 1:
                n = last["node"][1]
                tip, way = branch(al, n, level)
                o, side, _ = frame(al, n)
                row["branch"] = n

                def ok(e, done):
                    if e[2] < tip[2] - .40:
                        return False
                    return not done or (seated(e[:3], e[3:7], tip, way, level, o) and np.linalg.norm(e[7:10]) < .05)

                starts = when_to(hands, team, F, al, n, level, f, soon, stop)
                found = None
                for TAKE, (_, gs) in [(t, g) for t in TAKE_ for g in starts[:3]]:
                    if now is not None and gs < now:
                        continue
                    on(gs)
                    ga, gb = gs + TAKE, gs + TAKE + PUSH
                    for cost, deg, u, wa, wb, xa, xb in plan(hands, team, F, al, n, level, gs, TAKE, True)[:8]:
                        g_ = np.arange(gs, gb + 1)
                        ramp = smooth((g_ - (ga - RISE)) / RISE)[:, None]
                        along = smooth((g_ - ga) / PUSH)[:, None]
                        extra = (xa + (xb - xa) * along) * ramp
                        C_ = [H.pose(g - F[0], e) for g, e in zip(g_, extra)]
                        q1 = F25.quat([1, 0, 0], u)
                        turn = axis(C_[0][1])
                        if turn @ u < 0:
                            q1 = F25.quat([1, 0, 0], -u)
                        q1 = q1 if q1 @ C_[0][1] >= 0 else -q1
                        rows = []
                        for j, (p, q) in enumerate(C_):
                            t = smooth(j / TAKE)
                            rows.append(np.r_[(p - c0) * (1 - t) + (wa + (wb - wa) * along[j]) * t, C.slerp(q if q @ q1 >= 0 else -q, q1, t)])
                        rows = np.array(rows)
                        p, q = rows[0, :3], rows[0, 3:]
                        v = (rows[1, :3] - rows[0, :3]) * 30
                        r = settle(state, awake, p, q, v, np.zeros(3), ok, rows)
                        if r:
                            found = (gs, cost, deg, xa, xb, rows, p, q, v, r, TAKE)
                            break
                    if found:
                        break
                row["ok"] = found is not None
                if found:
                    gs, cost, deg, xa, xb, rows, p, q, v, r, TAKE = found
                    ga, gb = gs + TAKE, gs + TAKE + PUSH
                    H.add += (xa + (xb - xa) * smooth((F - ga) / PUSH)[:, None]) * lead(F, ga, gb)[:, None]
                    miss = [np.linalg.norm(H.pose(g - F[0])[0] - c0 - w_) for g, w_ in ((ga, rows[TAKE, :3]), (gb, rows[-1, :3]))]
                    row.update(from_=gs, let_go=gb, rises_deg=deg, claw_off_m=np.round(miss, 3).tolist(), moved_m=round(float(np.linalg.norm(xb[:2])), 3), turned_deg=round(float(xb[2]), 1),
                               lift_m=round(float(xb[3]), 2), arm_deg=round(float(xb[4])))
                else:
                    gs, rows = max(now if now is not None else soon, soon), None
            else:
                h = np.array(last["at"]) - c0
                k = round(np.degrees(np.arctan2(h[1], h[0])) / 60)
                o = np.array([np.cos(k * np.pi / 3), np.sin(k * np.pi / 3), 0])
                side = np.array([-o[1], o[0], 0])

                def ok(e, done):
                    return e[2] > .42 and (not done or (np.linalg.norm(e[7:10]) < .05 and in_trough(e)))

                when = []
                for g in range(max(soon, f - 8), max(soon, min(f + 5, stop)) + 1):
                    p, v = H.pose(g - F[0])[0] - c0, H.pose(g - F[0])[0] - H.pose(g - F[0] - 1)[0]
                    when.append((abs(p @ o - .74) + .5 * max(0, abs(p @ side) - .28) + 3 * np.linalg.norm(v) + .012 * abs(g - f), g))
                found, rows, left = None, None, 60
                for _, gs in sorted(when)[:3]:
                    if now is not None and gs < now:
                        continue
                    on(gs)
                    i = gs - F[0]
                    v = (H.pose(i)[0] - H.pose(i - 1)[0]) * 30
                    for up in (0, .05, .10, .16, .24):
                        extra = np.r_[0, 0, 0, up, 0]
                        p, q = H.pose(i, extra)
                        p = p - c0
                        if overlap(p, q) > .002:
                            continue
                        T = []                                       # the emptiest stretch of the trough within its reach, and not on top of a heap
                        for y in np.clip(p @ side, -.34, .34) + np.arange(-.45, .46, .15):
                            if abs(y) > .36:
                                continue
                            at = o * SPOT_L1[0] + side * (y + rng.normal() * .02)
                            d = np.linalg.norm(state[:, :2] - at[:2], axis=1) if len(state) else np.zeros(0)
                            heap = d[(d < .30) & (state[:, 2] < .85)] if len(state) else d
                            T += [(v0, w0, c_ + 4 * float((.30 - heap).sum()) + .5 * abs(y - p @ side)) for v0, w0, c_ in tries_low(p, q, v * .4, at + [0, 0, SPOT_L1[1] + .06 + (.05 if len(heap) else 0)], rng)]
                        for v0, w0, _c in sorted(T, key=lambda t_: t_[2])[:20]:
                            left -= 1
                            if left < 0:
                                break
                            r = settle(state, awake, p, q, v0, w0, ok)
                            if r:
                                found = (gs, p, q, v0, w0, r)
                                break
                        if found:
                            break
                    if found:
                        break
                row["ok"] = found is not None
                if found:
                    gs, p, q, v, w0, r = found
                    H.add += (smooth((F - (gs - RISE)) / RISE) * smooth(((gs + STAY + FALL) - F) / FALL))[:, None] * extra
                    row.update(from_=gs, let_go=gs, speed_ft_s=round(float(np.linalg.norm(v)) / .3048, 1), lift_m=up)
            report.append(row)
            if not found:                                            # its robot is nowhere near: it drops from just above its place
                gs = max(now if now is not None else soon, min(f, stop - 30))
                on(gs)
                p, q = H.pose(gs - F[0])
                p = p - c0

                def carry(p1, u):
                    """Led from the claw to p1, where it lies along u."""
                    q1 = F25.quat([1, 0, 0], u)
                    q1 = q1 if q1 @ q >= 0 else -q1
                    m = int(np.clip(np.linalg.norm(p1 - p) / .12, 5, 14))
                    return np.array([np.r_[p + (p1 - p) * smooth(j / m), C.slerp(q, q1, smooth(j / m))] for j in range(m + 1)])

                if level > 1:
                    rows = carry(on_pipe(tip, way, way, .05 if level < 4 else .02) + [0, 0, .012], way)
                else:                                                # laid down in the trough, where there is most room
                    ways = []
                    for z in (.60, .68, .76, .84):
                        for y in (0, -.12, .12, -.24, .24, -.34, .34, -.42, .42):
                            for u in (side, o):
                                p1 = o * SPOT_L1[0] + side * y + [0, 0, z]
                                if overlap(p1, F25.quat([1, 0, 0], u)) < .001:
                                    d = np.linalg.norm(state[:, :3] - p1, axis=1) if len(state) else np.zeros(0)
                                    ways.append((float((.24 - d[d < .24]).sum()) * 4 + z + .3 * abs(y - np.clip(p @ side, -.34, .34)), len(ways), p1, u))
                    ways = [w_[2:] for w_ in sorted(ways, key=lambda t_: t_[:2])[:24]]
                    for p1, u in ways:
                        rows = carry(p1, u)
                        if settle(state, awake, rows[0, :3], rows[0, 3:], np.zeros(3), np.zeros(3), ok, rows):
                            row["laid"] = True
                            break
                    else:
                        ways = [carry(p1, u) for p1, u in ways] or [carry(o * SPOT_L1[0] + [0, 0, .84], side)]
                        lost = [spilled(state, awake, w_) for w_ in ways]          # a full trough: where it costs least
                        rows, row["spills"] = ways[int(np.argmin(lost))], min(lost)
                m = len(rows) - 1
                if "laid" not in row:
                    print("  no clean way:", row, flush=True)
                on(gs + m)                                           # the others go on while it is on its way
                paths.append([[gs + j, *r_] for j, r_ in enumerate(rows)])
                state, awake = np.vstack([state, np.r_[rows[-1], np.zeros(6)]]), np.r_[awake, 1].astype(np.int32)
                piece["_path"] = len(paths) - 1
                continue
            state, awake = np.vstack([state, np.r_[p, q, v, w0 if level == 1 else np.zeros(3)]]), np.r_[awake, 1].astype(np.int32)
            paths.append([[gs, *p, *q]])
            piece["_path"] = len(paths) - 1
            if rows is not None:
                on(gs + len(rows) - 1, rows)
        on(end + C.PAD)
        for r_, i_ in zip([r for r in report if r["alliance"] == al], range(len(paths))):   # where each of them is at the end
            e = np.array(paths[i_][-1][1:])
            if r_["level"] > 1:
                tip, way = branch(al, r_["branch"], r_["level"])
                r_["seated"] = bool(seated(e[:3], e[3:], tip, way, r_["level"], frame(al, r_["branch"])[0]))
            else:
                r_["seated"] = in_trough(e)
        for _, piece in jobs:
            P = np.array(paths[piece.pop("_path")])
            P[:, 1:4] += c0
            step = np.r_[0, abs(np.diff(P[:, 1:], axis=0)).max(1)] > 1e-5
            keep = [i for i in range(len(P)) if i == 0 or step[i] or (i + 1 < len(P) and step[i + 1])]
            g, old = int(P[0, 0]), piece["steps"][-1]
            piece["steps"][-2]["f"][1] = g
            piece["steps"][-1] = dict(f=[g + 1, old["f"][1]], sim=[[int(r[0]), *np.round(r[1:4], 4).tolist(), *np.round(r[4:], 5).tolist()] for r in P[keep]],
                                      **({"node": old["node"]} if "node" in old else {"level": 1}))
    for t, H in hands.items():                                       # the corrected robots, in the motion file's own terms
        r, d = spec["robots"][t], H.add
        if not np.abs(d).max() > 0:
            continue
        for row in r["path"]:
            j = int(np.clip(int(row[0]) - F[0], 0, len(F) - 1))
            row[1], row[2], row[3] = (round(row[1 + q] + float(d[j, q]), 4) for q in range(3))
        for name, col, lim, places in (("lift", 3, (0, H.top), 3), ("arm", 4, H.arm, 2)):
            if np.abs(d[:, col]).max() > 0:
                y = np.clip(H.R.v[name] + d[:, col], *lim)
                r[name] = [[int(F[j]), round(float(y[j]), places)] for j in C.thinned(F, y[:, None], .002 if name == "lift" else .25)]
    good = [r for r in report if r["ok"]]
    print(len(good), "of", len(report), "coral placed cleanly;", sum(r["seated"] for r in report), "where they belong at the end")
    Path(a.out).write_text(json.dumps(spec))
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=0))


if __name__ == "__main__":
    main()
