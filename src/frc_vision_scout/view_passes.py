"""Passes per robot in the split layout: the field camera and both alliance views as witnesses (experiment 94, part 4).

view_launches.py counts a robot's shots in its own alliance view. A pass starts anywhere outside the own side, so no single
camera shows them all: the field camera sees most of them whole, but the event's title banner hides the top of its picture
and at some events most of a flight with it; the alliance views see those, often from the far end.

  1. The field picture (canonical rows 0-539) is searched for balls like the alliance views, and the same counter runs on it.
     The banner is found as a steady dark grey box and counts as hidden, not as "no ball there". A flight that does not come
     down at a hub is followed to the floor.
  2. What can be a pass by the owner's rule and by physics: launched outside the own side, down at least 10 ft
     (shots.PASS_GAIN_M) nearer the own wall, on the field, and not at the opponents' hub.
  3. The lists are joined ball by ball: each view's passes are matched one to one with the field picture's, what is left of the
     two views with each other. A pass only one view saw needs more evidence (ONE_VIEW).
Switch: FRC_VIEW_PASSES=0 leaves the passes to the alliance views alone (a few clear ones, no count).
"""
from __future__ import annotations

import os

import cv2
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from . import field_geometry as GEO
from . import view_balls as VB
from . import view_launches as VL
from .shots import PASS_GAIN_M

ENV = "FRC_VIEW_PASSES"
AREA = VB.Area(rows=(0, 540), left=(0,), blank=(), mask=(270, 960))      # the field camera's window in a canonical frame
OVER = 1.3                           # m: a pass rises at least this high
FLOOR, LONGEST = 0.3, 2.1            # m, s: a flight that meets no hub is followed down to here, at most this long
SPARE, HUB_FAR = 1.5, 4.0            # m: a pass comes down on the field with this to spare, this far from the opponents' hub
EVIDENCE, ONE_VIEW = 0.5, 0.9        # least evidence; the same for a pass only one alliance view saw
SAME = 4.0                           # frames: two cameras' launch frames of one ball
COLUMNS = ["f", "i", "al", "p", "n", "view", "ax", "ay", "az", "vx", "vy", "vz"]


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() not in ("0", "off", "false", "no")


# ------------------------------------------------------------------------------------------------ the field picture
def banner_in(frames) -> tuple:
    """Boxes (x0, y0, x1, y1) of a title banner over the field picture: dark grey, the same in nearly every frame given."""
    share, n = np.zeros((150, 1920), np.float32), 0
    for im in frames:
        im = im[:150].astype(np.int16)
        hi, lo = im.max(2), im.min(2)
        share += (hi <= 46) & (lo >= 18) & (hi - lo <= 9)
        n += 1
    k = cv2.morphologyEx((share >= 0.85 * max(n, 1)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 60), np.uint8))
    k = cv2.morphologyEx(k, cv2.MORPH_CLOSE, np.ones((41, 41), np.uint8))
    _, _, boxes, _ = cv2.connectedComponentsWithStats(k)
    return tuple((int(x), int(y), int(x + w), int(y + h)) for x, y, w, h, a in boxes[1:]
                 if w >= 300 and 24 <= h <= 110 and a >= 0.8 * w * h)


def banner(match_id: str, start: int, end: int, n: int = 40) -> tuple:
    from .video import read_frame

    def frames():
        for f in np.linspace(start, end - 1, n).astype(int):
            try:
                yield read_frame(match_id, int(f))
            except IndexError:
                continue
    return banner_in(frames())


class FieldPicture(VL.Picture):
    """The field camera's picture; a flight that does not come down at a hub is followed to the floor."""

    def on_path(self, A, V, f0):
        if any(VL._into_hub(A, V, h) for h in VL.HUBS):
            return super().on_path(A, V, f0)
        root = V[2] ** 2 + 2 * VL.G * (FLOOR - A[2])
        dur = (V[2] + np.sqrt(root)) / -VL.G if root > 0 else 0.0
        t = np.arange(np.ceil(f0) + 1, min(np.floor(f0 + min(dur, LONGEST) * VL.FPS), self.last) + 1)
        return self.found_at(A, V, f0, t)


def field_picture(match_id: str, start: int, end: int, n: int) -> FieldPicture:
    from .field import load_calibration

    d, masks = VB.search(match_id, start, end, n, AREA)
    pane = VL.Pane(cols=960, right=1917, bottom=538, low=535, hidden=banner(match_id, start, end), low_row=np.inf, over=OVER)
    return FieldPicture(0, VL.FieldViewCamera(load_calibration(match_id).camera), d, masks, start, pane, AREA.mask)


# ------------------------------------------------------------------------------------------------ what can be a pass
def flights(c: VL.Counter) -> pd.DataFrame:
    """The flights a counter gave to a robot outside its own side."""
    rows = [(x["f0"], x["i"], x["al"], x["evidence"], x["n"], x["view"], *x["flight"]["A"], *x["flight"]["V"]) for x in c.rows
            if x["target"] == "pass" and x["i"] >= 0 and x["flight"] is not None]
    return pd.DataFrame(rows, columns=COLUMNS)


def can_be(d: pd.DataFrame) -> np.ndarray:
    """Does this flight go where a pass can go?"""
    def down_at(z):
        root = d.vz ** 2 + 2 * VL.G * (z - d.az)
        s = (d.vz + np.sqrt(root.clip(lower=0))) / -VL.G
        return d.ax + d.vx * s, d.ay + d.vy * s, root > 0

    red = (d.i < 3).to_numpy()
    x, y, _ = down_at(ON_FLOOR)
    gain = np.where(red, x - d.ax, d.ax - x)
    on = x.between(-SPARE, GEO.FIELD_LENGTH + SPARE) & y.between(-SPARE, GEO.FIELD_WIDTH + SPARE)
    hx, hy, over = down_at(VL.HUB_Z)
    theirs = VL.HUBS[np.where(red, 1, 0)]
    far = ~over | (np.hypot(hx - theirs[:, 0], hy - theirs[:, 1]) >= HUB_FAR)
    return ((d.p >= EVIDENCE) & (gain >= PASS_GAIN_M) & on & far).to_numpy()


ON_FLOOR = 0.05                      # m: a ball on the floor


def match(a: pd.DataFrame, b: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """One to one: the same ball in two lists (same alliance, launch frames at most SAME apart, the same robot preferred)."""
    if not len(a) or not len(b):
        return np.zeros(0, int), np.zeros(0, int)
    dt = abs(a.f.to_numpy()[:, None] - b.f.to_numpy())
    cost = np.where((dt <= SAME) & (a.al.to_numpy()[:, None] == b.al.to_numpy()),
                    dt / 100 + 0.3 * (a.i.to_numpy()[:, None] != b.i.to_numpy()) - 10, 0.0)
    r, c = linear_sum_assignment(cost)
    ok = cost[r, c] < 0
    return r[ok], c[ok]


def join(field: pd.DataFrame, views: pd.DataFrame) -> pd.DataFrame:
    """The passes of a match: f, i, al, p, n and seen_by."""
    left = []
    for v in (0, 1):
        x = views[views["view"] == v].reset_index(drop=True)
        left.append(x.drop(index=match(field, x)[1]).reset_index(drop=True))
    r, c = match(*left)
    two, other = left[0].loc[r].reset_index(drop=True), left[1].loc[c].reset_index(drop=True)
    two = two.where(two.p >= other.p, other)
    one = pd.concat([left[0].drop(index=r), left[1].drop(index=c)])
    parts = [field.assign(seen_by="field camera"), two.assign(seen_by="both alliance views"),
             one[one.p >= ONE_VIEW].assign(seen_by="one alliance view")]
    out = pd.concat([p for p in parts if len(p)] or parts[:1], ignore_index=True)
    return out.sort_values(["f", "i"], ignore_index=True).astype({"i": int, "al": int, "n": int})


def count(match_id: str, views: VL.Counter, src: VL.Sources, field: list[dict], start: int, end: int, n: int) -> pd.DataFrame:
    """The passes of a match whose alliance views are counted already."""
    c = VL.count([field_picture(match_id, start, end, n)], src, field, n)
    a, b = flights(c), flights(views)
    out = join(a[can_be(a)].reset_index(drop=True), b[can_be(b)].reset_index(drop=True))
    return out[(out.f.round() >= start) & (out.f.round() < end)].reset_index(drop=True)


def into_tables(ev: pd.DataFrame, robots: pd.DataFrame, passes: pd.DataFrame, teams: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """view_launches' tables with these passes in place of the alliance views' own."""
    from .shots import SLOTS

    new = pd.DataFrame(dict(launch_frame=passes.f.round().astype(int), t=(passes.f.round() / VL.FPS).round(3),
                            slot=[SLOTS[i] for i in passes.i], team=[teams.get(SLOTS[i], "") for i in passes.i],
                            alliance=[("red", "blue")[a] for a in passes.al], target="pass", evidence=passes.p.round(3),
                            seen_by=passes.seen_by, points=passes.n, maybe_two=0))
    keep = ev[ev.target != "pass"]
    ev = pd.concat([x for x in (keep, new) if len(x)] or [ev], ignore_index=True).sort_values(["launch_frame", "slot"], ignore_index=True)
    return ev, robots.assign(passes=[int((new.slot == s).sum()) for s in robots.slot])
