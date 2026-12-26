"""A moving clip or a whole match of the 2024 game: robots on their paths with working arms, and every note followed frame by frame.

    python y2024/clip24.py --motion <motion.json> --cameras <cameras.json> --cad <field glb> --people <kit> --out <job>

The motion file (written from the match's tracks and a reading of the video):
    clip      [first, end) in the real video's frames; fps
    bar       [[frame, {what the score bar shows}], ...], each until the next; clock: [[frame, "0:55"], ...]
    auto_until  the frame up to which the bar shows the autonomous period's mark
    amp       alliance -> [[first, last], ...]: the "Amplified!" flag, which counts down from ten seconds
    robots    team -> path [[frame, x, y, yaw(, z, pitch, roll)], ...] and lift, arm, intake [[frame, value], ...], joined by smooth curves
    notes     one list of steps a note, in time order. A step holds over "f" [first, last]:
                 {"at": [x, y(, z)]} lies there ("tilt": radians)   {"held": team}   {"gone": 1}
              and between two steps the note travels: in an arc of height "hop" (metres) if the later step says so, spinning if it is "fly".
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "y2025")]
import people_kit  # noqa: E402
import synth_camera as SC  # noqa: E402
import y2024.build24 as B  # noqa: E402
import y2024.field24 as F24  # noqa: E402
from y2025.clip25 import PAD, curve, slerp, steps, thinned  # noqa: E402

BUMPER = .44


def turned(pitch, roll, yaw):
    """Rotation of a robot, as Blender's XYZ order: roll about its own x, then pitch about y, then yaw."""
    cx, sx, cy, sy, cz, sz = (f(v) for v in (roll, pitch, yaw) for f in (np.cos, np.sin))
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Z @ Y @ X


class Robot:
    def __init__(self, team, spec, F):
        self.team, self.model = team, B.R24.build(team)
        loc = {j["name"]: j["loc"] for j in self.model["joints"]}
        p = curve(spec["path"], F)
        self.at = np.c_[p, np.zeros((len(F), 6 - p.shape[1]))]                                   # x, y, yaw, z, pitch, roll (degrees)
        self.v = {k: curve(spec.get(k, [[0, 0.]]), F)[:, 0] for k in ("lift", "arm", "intake")}
        self.joints = [B.R24.pose(team, *(self.v[k][i] for k in ("lift", "arm", "intake")), loc) for i in range(len(F))]

    def held(self, i):
        j, at, ax = B.R24.HOLD[self.team]
        p, d = np.asarray(at, float), np.asarray(ax, float)
        if j:
            px, py, pz, _, ry, _ = self.joints[i][j]
            c, s = np.cos(ry), np.sin(ry)
            R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
            p, d = R @ p + [px, py, pz], R @ d
        x, y, h, z, a, b = self.at[i]
        R = turned(*np.radians([a, b, h]))
        d = R @ d
        return R @ p + [x, y, z], F24.quat([0, 0, 1], d if d[2] >= 0 else -d)


def flat(tilt, turn=0.):
    return F24.quat([0, 0, 1], [np.sin(tilt) * np.cos(turn), np.sin(tilt) * np.sin(turn), np.cos(tilt)])


def travel(rows, F, bots):
    P, Q = np.full((len(F), 3), np.nan), np.full((len(F), 4), np.nan)
    f0, spans = F[0], []
    for st in rows:
        a, b = max(st["f"][0], f0), min(st["f"][1], F[-1])
        for f in range(a, b + 1):
            i = f - f0
            if "held" in st:
                P[i], Q[i] = bots[st["held"]].held(i)
            elif "gone" in st:
                P[i], Q[i] = B.AWAY, [1, 0, 0, 0]
            else:
                q = st["at"]
                P[i] = [q[0], q[1], q[2] if len(q) > 2 else F24.NOTE_T + st.get("tilt", 0.) * F24.NOTE_R]
                Q[i] = flat(st.get("tilt", 0.), st.get("turn", 0.))
        if a > b:
            continue
        if spans and a - spans[-1] > 1:
            i, j = spans[-1] - f0, a - f0
            if P[i, 2] > -5 and P[j, 2] > -5:
                for k in range(i + 1, j):
                    u = (k - i) / (j - i)
                    s = u if st.get("fly") or st.get("hop") else u * u * (3 - 2 * u)
                    P[k] = P[i] + (P[j] - P[i]) * s + [0, 0, 4 * st.get("hop", 0.) * u * (1 - u)]
                    Q[k] = slerp(Q[i], Q[j], s)
        spans.append(b)
    P[np.isnan(P[:, 0])] = B.AWAY
    Q[np.isnan(Q[:, 0])] = [1, 0, 0, 0]
    return P, Q


def shoved(P, bots, skip, size):
    """A note on the carpet gives way to the bumpers and stays where it was pushed. skip: (robot, first row, last row) of its own pick-ups."""
    P, off = P.copy(), np.zeros(2)
    own = P.copy()
    near = np.min([abs(R.at[:, :2] - P[:, :2]).max(1) for R in bots.values()], 0)
    r = F24.NOTE_R
    for i in range(len(P)):
        if P[i, 2] < -1:
            off[:] = 0
            continue
        if P[i, 2] > .12:
            off = off * .8
            P[i, :2] += off
            continue
        if i and own[i - 1, 2] > -1:
            off = off * max(0., 1 - 1.5 * np.linalg.norm(own[i, :2] - own[i - 1, :2]))
        if not off.any() and near[i] > 1.:
            continue
        q = P[i, :2] + off
        for _ in range(3):
            for t, R in bots.items():
                if R.at[i, 3] > .05 or any(t == k and a <= i <= b for k, a, b in skip):
                    continue
                x, y, h = R.at[i, :3]
                c, s = np.cos(np.radians(h)), np.sin(np.radians(h))
                d = q - [x, y]
                u = np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]])
                m = np.clip(u, -BUMPER, BUMPER)
                gap = np.linalg.norm(u - m)
                if gap >= r:
                    continue
                if gap > 1e-6:
                    u = m + (u - m) / gap * r
                else:
                    k = int(np.argmax(abs(u)))
                    u[k] = np.sign(u[k] or 1) * (BUMPER + r)
                q = np.array([x + c * u[0] - s * u[1], y + s * u[0] + c * u[1]])
            q = np.clip(q, r + .02, np.array(size) - r - .02)
        off = q - P[i, :2]
        P[i, :2] = q
    return P


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--motion", required=True)
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--cad", required=True)
    ap.add_argument("--people")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--only", type=int, nargs=2, help="[first, end) of the clip, in place of the motion file's own")
    a = ap.parse_args()
    spec, cams = json.loads(Path(a.motion).read_text()), json.loads(Path(a.cameras).read_text())
    if spec.get("robots_from"):                                       # another match's machines: a module beside robots24.py with the same interface
        B.R24 = importlib.import_module(f"y2024.{spec['robots_from']}")
    a.out.mkdir(parents=True, exist_ok=True)
    if a.people:
        people_kit.use(a.people)
    first, end = a.only or spec["clip"]
    fps = spec.get("fps", 30)
    F = np.arange(first - PAD, end + PAD)
    bf = (F - first + 1 + PAD).astype(int)
    frames = list(range(1 + PAD, 1 + PAD + end - first))
    order = {f"{al[0].upper()}{i + 1}": t for al in ("red", "blue") for i, t in enumerate(spec["bar_teams"][al])}
    bots = {t: Robot(t, spec["robots"][t], F) for t in order.values()}
    tracks, moving = [], {}
    size = (F24.L, F24.W)
    for n, rows in enumerate(spec["notes"]):
        P, Q = travel(rows, F, bots)
        if (P[:, 2] < -5).all():
            continue
        P = shoved(P, bots, [(st["held"], st["f"][0] - F[0] - 24, st["f"][1] - F[0] + 20) for st in rows if "held" in st], size)
        for i in range(1, len(Q)):
            if Q[i] @ Q[i - 1] < 0:
                Q[i] = -Q[i]
        k = thinned(F, np.c_[P, Q * .15], .002)
        moving[f"note_{n}"] = (bf[k].tolist(), P[k], Q[k])
        tracks.append(dict(kind="note", name=f"note_{n}", xyz=np.round(P[PAD:-PAD], 3).tolist()))
    keys = {}
    for s, t in order.items():
        R = bots[t]
        keys[f"robot_{s}"] = [[int(b), *np.round([x, y, z, *np.radians([h, p, r])], 5).tolist()] for b, (x, y, h, z, p, r) in zip(bf, R.at)]
        for j in R.joints[0]:
            keys[f"robot_{s}_{j}"] = [[int(b), *np.round(J[j], 5).tolist()] for b, J in zip(bf, R.joints)]
    truth = []
    for n, f in enumerate(range(first, end)):
        row, i = [], n + PAD
        for s, t in order.items():
            R = bots[t]
            x, y, h, z, p, r = R.at[i]
            V = np.vstack([np.asarray(q["verts"]) for q in B.R24.posed(R.model, R.joints[i]) if q["kind"] == "mesh"]) @ turned(*np.radians([p, r, h])).T + [x, y, z]
            uv = SC.project(cams["field"], V)
            has = any(st.get("held") == t and st["f"][0] <= f <= st["f"][1] for rows in spec["notes"] for st in rows)
            row.append(dict(slot=s, team=t, alliance=R.model["alliance"], x=float(x), y=float(y), z=float(z), yaw=float(np.radians(h)), pitch=float(np.radians(p)), roll=float(np.radians(r)),
                            lift_m=float(R.v["lift"][i]), arm_deg=float(R.v["arm"][i]), intake_deg=float(R.v["intake"][i]), holds="note" if has else None,
                            bumper_uv=SC.project(cams["field"], [[x, y, z + .10]])[0].tolist(), box_amodal=[float(v) for v in (*np.nanmin(uv, 0), *np.nanmax(uv, 0))]))
        truth.append(dict(index=n, source_frame=f, video_time=f / fps, robots=row))
    source = list(range(first, end))
    clock = steps(spec["clock"], source)
    texts = {f"{al}_timer_{side}": {str(b): f"0{w}" if len(w) == 4 else w for b, w in zip(frames, clock)} for al in ("red", "blue") for side in (1, -1)}
    bar = []
    for v, w, f in zip(steps(spec["bar"], source), clock, source):
        q = dict(v, clock=w, t=f / fps)
        if f < spec.get("auto_until", 0):
            q["auto"] = True
        for al, spans in spec.get("amp", {}).items():
            for f0, f1 in spans:
                if f0 <= f <= f1:
                    q[f"{al}_amp"] = max(.05, 10. * (1 - (f - f0) / (f1 - f0)))
        bar.append(q)
    spec["bar"] = spec["bar_teams"]
    B.write_job(a, spec, cams, {s: bots[t].model for s, t in order.items()}, keys, B.note_movers(moving), frames, source, truth, texts, bar,
                dict(bf=[int(b) for b in bf], t=[float(f / fps) for f in F], step=3))
    (a.out / "pieces.json").write_text(json.dumps(tracks))
    print(len(frames), "pictures,", len(moving), "notes")


if __name__ == "__main__":
    main()
