"""A moving clip of a 2025 match: robots on their paths with working lifts, arms and intakes, and every piece followed frame by frame.

    python y2025/clip25.py --motion <motion.json> --cameras <cameras.json> --cages <cages.json> --cad <field glb> --people <kit> --out <job>

The motion file (written from the match's tracks and a reading of the video):
    clip      [first, end) in the real video's frames
    bar       [[frame, {what the score bar shows}], ...], each until the next; clock: [[frame, "0:55"], ...]
    robots    team -> path [[frame, x, y, yaw], ...] and lift, arm, intake [[frame, value], ...], joined by smooth curves
    reef      what hangs on the reefs all through; staged, net, coral, algae: pieces that lie still, as in the stills
    pieces    things that move: {kind, steps}. A step holds from "f" [first, last]:
                 {"held": team} ("out": metres further out of the claw)  {"stow": team}, inside the robot  {"node": [alliance, branch, level]}  {"at": [x, y, z], "axis": [..]}  {"roll": [[frame, x, y], ...]}
                 {"sim": [[frame, place, turn], ...]}: a coral let go by a robot, worked out by coral25.py
              and between two steps the piece travels, in an arc of height "hop" (metres) if the later step says so.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import apart25  # noqa: E402
import build25 as B  # noqa: E402
import field25 as F25  # noqa: E402
import scoring25 as S
import robots25 as R25  # noqa: E402
import people_kit  # noqa: E402
import synth_camera as SC  # noqa: E402

PAD = 2                                                              # keys either side of the clip, so the first and last pictures blur too


def curve(rows, F):
    q = np.array(rows, float)
    if len(q) == 1:
        return np.repeat(q[:, 1:], len(F), 0)
    return PchipInterpolator(q[:, 0], q[:, 1:], axis=0)(np.clip(F, q[0, 0], q[-1, 0]))


def steps(rows, F):
    """The value of a [[frame, value], ...] list at each frame, each value holding until the next."""
    at = np.array([r[0] for r in rows])
    return [rows[max(0, int(np.searchsorted(at, f, "right")) - 1)][1] for f in F]


def qmul(a, b):
    return np.array([a[0] * b[0] - a[1:] @ b[1:], *(a[0] * b[1:] + b[0] * a[1:] + np.cross(a[1:], b[1:]))])


def slerp(a, b, u):
    d = a @ b
    if d < 0:
        b, d = -b, -d
    if d > .9995:
        q = a + (b - a) * u
        return q / np.linalg.norm(q)
    w = np.arccos(d)
    return (np.sin((1 - u) * w) * a + np.sin(u * w) * b) / np.sin(w)


STOWED = np.array([-.08, 0, .32])                                    # a coral lying across the inside of a robot


def held(team, at, joints, kind, out=0., grip=None):
    """Place and turn of a piece in a robot's claw. at: x, y, yaw (degrees), z."""
    j, p0, ax = grip or R25.HOLD[team]
    px, py, pz, _, ry, _ = joints[j]
    c, s = np.cos(ry), np.sin(ry)
    R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    p, d = R @ p0 + [px, py, pz], R @ np.asarray(ax, float)
    a = np.radians(at[2])
    Z = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    if kind == "algae":
        p = p + d * (F25.ALGAE_R - .05)
    p = p + d * out
    return Z @ p + [at[0], at[1], at[3]], F25.quat([1, 0, 0], Z @ d)


class Robot:
    def __init__(self, team, spec, F):
        self.scoring = "coral_pitch" in spec
        self.team, self.F = team, F
        passive = self.scoring and spec.get("passive", False)
        head = "passive" if passive else True
        self.model = R25.build(team, scoring=head) if self.scoring else R25.build(team)
        loc = {j["name"]: j["loc"] for j in self.model["joints"]}
        p = curve(spec["path"], F)
        self.at = np.c_[p[:, :3], p[:, 3] if p.shape[1] > 3 else np.zeros(len(F))]
        self.v = {k: curve(spec.get(k, [[0, 0.]]), F)[:, 0] for k in ("lift", "arm", "intake")}
        make = (lambda *v: S.pose(R25, *v, passive=passive)) if self.scoring else R25.pose
        self.joints = [make(team, *(self.v[k][i] for k in ("lift", "arm", "intake")), loc) for i in range(len(F))]

        if self.scoring:
            self.v["coral_pitch"] = curve(spec["coral_pitch"], F)[:, 0]
            for joints, pitch in zip(self.joints, self.v["coral_pitch"]):
                S.articulate(team, joints, pitch)

    def vertices(self, i):
        if not self.scoring:
            return np.vstack([np.asarray(p["verts"]) for p in R25.posed(self.model, self.joints[i]) if p["kind"] == "mesh"])
        # Avoid a round trip through Python lists for every moving vertex
        # in every frame of a full match. Only extrema are used below.
        if not hasattr(self, "groups"):
            parts = {}
            for p in self.model["parts"]:
                if p["kind"] == "mesh":
                    parts.setdefault(p.get("joint"), []).append(p["verts"])
            self.groups = {k: np.unique(np.vstack(v), axis=0) for k, v in parts.items()}
        out = []
        for name, v in self.groups.items():
            q = self.joints[i].get(name)
            if q is not None:
                c, s = np.cos(q[4]), np.sin(q[4])
                v = v @ np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]]) + q[:3]
            out.append(v)
        return np.vstack(out)

    def carry(self, i, st, kind):
        if not self.scoring or kind != "coral":
            return held(self.team, self.at[i], self.joints[i], kind, st.get("out", 0.))
        # The last few held pictures may advance through the pinch wheels.
        across = st.get("across", False)
        slide = st.get("feed", [0.])
        x = slide[max(0, self.F[i] - st["f"][1] + len(slide) - 1)]
        if "grip" in st:
            grip = S.HEAD[self.team][0], (st["grip"]+x, 0., 0.), (1., 0., 0.)
            return held(self.team, self.at[i], self.joints[i], kind, grip=grip)
        return held(self.team, self.at[i], self.joints[i], kind, 0., S.grip_at(self.team, across, x + st.get("out", 0.)))


def travel(piece, F, bots, rng):
    """Place and turn of one piece at every frame."""
    P, Q = np.full((len(F), 3), np.nan), np.full((len(F), 4), np.nan)
    f0 = F[0]
    turn = B.turned(rng) if piece["kind"] == "algae" else None
    spans = []
    for st in piece["steps"]:
        if "roll" in st:
            r = np.array(st["roll"], float)
            a, b = max(int(r[0, 0]), f0), min(int(r[-1, 0]), F[-1])
            g = np.arange(a, b + 1)
            xy = curve(st["roll"], g)
            q = turn if turn is not None else np.array([1., 0, 0, 0])
            for i, f in enumerate(g):
                if i:
                    d = xy[i, :2] - xy[i - 1, :2]
                    n = np.linalg.norm(d)
                    if n > 1e-6:
                        w = n / F25.ALGAE_R / 2
                        q = qmul(np.r_[np.cos(w), np.sin(w) * np.array([-d[1], d[0], 0]) / n], q)
                P[f - f0], Q[f - f0] = [*xy[i, :2], xy[i, 2] if xy.shape[1] > 2 else F25.ALGAE_R], q
            turn = q
        elif "sim" in st:                                             # physics begins at capture for passive forks, at exit for driven rollers
            r = np.array(st["sim"], float)
            a, b = max(st["f"][0], f0), min(st["f"][1], F[-1])
            g = np.clip(np.arange(a, b + 1), r[0, 0], r[-1, 0])
            k = np.clip(np.searchsorted(r[:, 0], g, "right") - 1, 0, len(r) - 2)
            for f, u, j in zip(range(a, b + 1), g, k):
                w = (u - r[j, 0]) / (r[j + 1, 0] - r[j, 0])
                P[f - f0], Q[f - f0] = r[j, 1:4] + (r[j + 1, 1:4] - r[j, 1:4]) * w, slerp(r[j, 4:], r[j + 1, 4:], w)
        else:
            a, b = max(st["f"][0], f0), min(st["f"][1], F[-1])
            for f in range(a, b + 1):
                i = f - f0
                if "held" in st:
                    R = bots[st["held"]]
                    P[i], Q[i] = R.carry(i, st, piece["kind"])
                elif "stow" in st:
                    x, y, h, z = bots[st["stow"]].at[i]
                    c, s = np.cos(np.radians(h)), np.sin(np.radians(h))
                    P[i] = [x + c * STOWED[0], y + s * STOWED[0], z + STOWED[2]]
                    Q[i] = F25.quat([1, 0, 0], [-s, c, 0])
                elif "node" in st:
                    P[i], ax = F25.node(*st["node"])
                    Q[i] = F25.quat([1, 0, 0], ax)
                else:
                    P[i] = st["at"]
                    Q[i] = F25.quat([1, 0, 0], np.array(st["axis"], float) / np.linalg.norm(st["axis"])) if "axis" in st else turn if turn is not None else [1, 0, 0, 0]
        if a > b:
            continue
        if spans and a - spans[-1][1] > 1:                            # the way from the last step to this one
            i, j = spans[-1][1] - f0, a - f0
            for k in range(i + 1, j):
                u = (k - i) / (j - i)
                s = u * u * (3 - 2 * u) if not st.get("hop") else u
                P[k] = P[i] + (P[j] - P[i]) * s + [0, 0, 4 * st.get("hop", 0.) * u * (1 - u)]
                Q[k] = slerp(Q[i], Q[j], s)
        spans.append((a, b))
    P[np.isnan(P[:, 0])] = B.AWAY
    Q[np.isnan(Q[:, 0])] = [1, 0, 0, 0]
    return P, Q


def shoved(P, kind, bots, skip=()):
    """A piece lying on the floor gives way to the bumpers, and stays where it was pushed until its own path moves on.
    skip: (robot, first row, last row) while that robot picks this piece up or drops it."""
    r, low = (F25.ALGAE_R, F25.ALGAE_R + .05) if kind == "algae" else (.11, F25.CORAL_R + .05)
    P, off, own = P.copy(), np.zeros(2), P.copy()
    near = np.min([abs(R.at[:, :2] - P[:, :2]).max(1) for R in bots.values()], 0)
    for i in range(len(P)):
        if P[i, 2] < -1:
            continue
        if P[i, 2] > low:                                             # picked up or in the air: ease back to its own path
            off = off * .85
            P[i, :2] += off
            continue
        if i and own[i - 1, 2] > -1:                                  # on its way again: back to its own path
            off = off * max(0., 1 - 1.5 * np.linalg.norm(own[i, :2] - own[i - 1, :2]))
        if not off.any() and near[i] > 1.:
            continue
        q = P[i, :2] + off
        for _ in range(4):
            for t, R in bots.items():
                if any(t == k and a <= i <= b for k, a, b in skip):
                    continue
                x, y, h = R.at[i, :3]
                c, s = np.cos(np.radians(h)), np.sin(np.radians(h))
                d = q - [x, y]
                u = np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]])
                m = np.clip(u, -.44, .44)
                gap = np.linalg.norm(u - m)
                if gap >= r:
                    continue
                if gap > 1e-6:
                    u = m + (u - m) / gap * r
                else:
                    k = int(np.argmax(abs(u)))
                    u[k] = np.sign(u[k] or 1) * (.44 + r)
                q = np.array([x + c * u[0] - s * u[1], y + s * u[0] + c * u[1]])
            for p, n in apart25.planes():
                q = q - n * min((q - p) @ n - r, 0) if (q - p) @ n > -.5 else q
        off = q - P[i, :2]
        P[i, :2] = q
    return P


def thinned(f, X, tol):
    """Frames whose keys are needed for straight lines to stay within tol of every row."""
    keep, i, n = [0], 0, len(f)
    while i < n - 1:
        j = i + 1
        while j + 1 < n and j + 1 - i <= 60:
            t = ((f[i:j + 2] - f[i]) / (f[j + 1] - f[i]))[:, None]
            if (abs(X[i] + (X[j + 1] - X[i]) * t - X[i:j + 2]) > tol).any():
                break
            j += 1
        keep.append(j)
        i = j
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--motion", required=True)
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--cages", required=True)
    ap.add_argument("--cad", required=True)
    ap.add_argument("--people")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--late-from", type=float, default=139.5, help="video second at which the end views change to the cage cameras")
    a = ap.parse_args()
    spec, cams = json.loads(Path(a.motion).read_text()), json.loads(Path(a.cameras).read_text())
    global R25
    B.screen(spec["layout"])                                          # another broadcast's screen, hall and robots, when the motion file names them
    R25 = B.robots(spec.get("robots_from"))
    a.out.mkdir(parents=True, exist_ok=True)
    if a.people:
        people_kit.use(a.people)
    first, end = spec["clip"]
    if end / 30 <= a.late_from:                                       # the cage cameras are not on the air yet
        cams = {k: v for k, v in cams.items() if not k.endswith("_late")}
    F = np.arange(first - PAD, end + PAD)
    bf = (F - first + 1 + PAD).astype(int)                            # the first picture is render frame 1 + PAD
    frames = list(range(1 + PAD, 1 + PAD + end - first))
    cages = json.loads(Path(a.cages).read_text())
    for c, top in zip(cages, spec["cage_tops"]):
        c["drop_top"] = top
    rng = np.random.default_rng(spec.get("seed", 1))
    still = B.Pieces(1)
    B.place_scene(still, 0, spec, cages, rng)
    shapes = B.shapes(cages)
    moving = []

    def mover(kind, n, f, loc, quat):
        s = shapes[kind]
        moving.append(dict(name=f"{kind}_{n}", verts=s["verts"], faces=s["faces"], fmat=s["fmat"], mats=s["mats"], flat=[], role="piece", size=1.0,
                           frames=[int(v) for v in f], loc=np.round(loc, 4).tolist(), quat=np.round(quat, 5).tolist(), **({"uv": s["uv"]} if "uv" in s else {})))

    order = {f"{al[0].upper()}{i + 1}": t for al in ("red", "blue") for i, t in enumerate(spec["bar_teams"][al])}
    bots = {t: Robot(t, spec["robots"][t], F) for t in order.values()}
    count, tracks = {}, []
    for kind, rows in still.items.items():
        for p, q in rows[0]:
            P = np.repeat([p], len(F), 0)
            if kind in ("coral", "algae"):
                P = shoved(P, kind, bots)
            k = thinned(F, P, .002) if abs(P - P[0]).max() > .002 else [0]
            mover(kind, count.setdefault(kind, 0), bf[k], P[k], [q] * len(k))
            count[kind] += 1
            if len(k) > 1:
                tracks.append(dict(kind=kind, note="pushed", xyz=np.round(P[PAD:-PAD], 3).tolist()))
    for piece in spec["pieces"]:
        P, Q = travel(piece, F, bots, rng)
        original = P
        P = shoved(P, piece["kind"], bots, [(st.get("held", st.get("stow")), st["f"][0] - F[0] - 30, st["f"][1] - F[0] + 25) for st in piece["steps"] if "held" in st or "stow" in st])
        # A floor push ends at pickup. Preserve every held key, including
        # the accelerating feed and the boundary with free motion.
        held_keys = []
        for st in piece["steps"]:
            if "feed" in st or "grip" in st:
                held_keys = np.flatnonzero((F >= st["f"][0]) & (F <= st["f"][1]))
                P[F >= st["f"][0]] = original[F >= st["f"][0]]
        for i in range(1, len(Q)):
            if Q[i] @ Q[i - 1] < 0:
                Q[i] = -Q[i]
        k = thinned(F, np.c_[P, Q * .3], .002)
        if len(held_keys):
            k = np.union1d(k, held_keys)
        mover(piece["kind"], count.setdefault(piece["kind"], 0), bf[k], P[k], Q[k])
        count[piece["kind"]] += 1
        tracks.append(dict(kind=piece["kind"], note=piece.get("note", ""), xyz=np.round(P[PAD:-PAD], 3).tolist()))
    keys = {}
    for s, t in order.items():
        R = bots[t]
        keys[f"robot_{s}"] = [[int(b), *np.round([x, y, z, np.radians(h)], 5).tolist(), 0., 0.] for b, (x, y, h, z) in zip(bf, R.at)]
        for j in R.joints[0]:
            keys[f"robot_{s}_{j}"] = [[int(b), *np.round(J[j], 5).tolist()] for b, J in zip(bf, R.joints)]
    cam = B.shifted(cams["field"], 0, B.FIELD["window_y0"])
    truth = []
    for n, f in enumerate(range(first, end)):
        row, i = [], n + PAD
        for s, t in order.items():
            R = bots[t]
            x, y, h, z = R.at[i]
            c, q = np.cos(np.radians(h)), np.sin(np.radians(h))
            V = R.vertices(i) @ np.array([[c, q, 0], [-q, c, 0], [0, 0, 1]]) + [x, y, z]
            uv = SC.project(cam, V)
            has = [p["kind"] for p in spec["pieces"] for st in p["steps"] if t in (st.get("held"), st.get("stow")) and st["f"][0] <= f <= st["f"][1]]
            row.append(dict(slot=s, team=t, alliance=R.model["alliance"], x=float(x), y=float(y), yaw=float(np.radians(h)), lift_m=float(R.v["lift"][i]), arm_deg=float(R.v["arm"][i]),
                            intake_deg=float(R.v["intake"][i]), holds=has[0] if has else None, bumper_uv=SC.project(cam, [[x, y, z + .10]])[0].tolist(),
                            box_amodal=[float(v) for v in (*np.nanmin(uv, 0), *np.nanmax(uv, 0))]))
        truth.append(dict(index=n, source_frame=f, video_time=f / 30, robots=row))
    source = list(range(first, end))
    wall = steps(spec["clock"], source)
    texts = {f"{al}_timer_{side}": {str(b): w for b, w in zip(frames, wall)} for al in ("red", "blue") for side in (1, -1)}
    bar = [dict(v, clock=w, t=f / 30) for v, w, f in zip(steps(spec["bar"], source), wall, source)]
    spec["bar"] = spec["bar_teams"]                                   # write_job reads the teams' order there, as in the stills' file
    B.write_job(a, spec, cams, {s: bots[t].model for s, t in order.items()}, keys, moving, frames, source, truth, texts, bar,
                dict(bf=[int(b) for b in bf], t=[float(f / 30) for f in F], step=3))
    (a.out / "pieces.json").write_text(json.dumps(tracks))
    print(len(frames), "pictures,", len(spec["pieces"]), "pieces in play")


if __name__ == "__main__":
    main()
