"""Passes per robot in the split layout: the field camera and both alliance views as witnesses (experiment 94, part 4).

view_launches.py counts a robot's shots in its own alliance view. A pass starts anywhere outside the own side, so no single
camera shows them all: the field camera sees most of them whole, but the event's title banner hides the top of its picture
and at some events most of a flight with it; the alliance views see those, often from the far end.

  1. The field picture (canonical rows 0-539) is searched for balls like the alliance views, and the same counter runs on it.
     The banner is found as a steady dark grey box and counts as hidden, not as "no ball there". A flight that does not come
     down at a hub is followed to the floor.
  2. What can be a pass by the owner's rule and by physics: launched outside the own side, down at least 10 ft
     (shots.PASS_GAIN_M) nearer the own wall, on the field, and not at the opponents' hub. A flight the field camera saw
     clearly needs only 5 ft (SURE_GAIN): some robots pass from beside their hub.
  3. The lists are joined ball by ball: each view's passes are matched one to one with the field picture's, what is left of the
     two views with each other. A pass only one view saw needs more evidence (ONE_VIEW) and starts at its robot (AT_ROBOT).
  4. Balls that hop are taken out, and names are settled (burst(), settle()): a low flight counts only in a burst of the same
     robot whose launches are alike; a flight that two partners explain nearly as well goes to the one with sure passes in the
     same stream, not to one without any (version 3.1, experiment 94, part 6).
  5. A robot's own passes vouch for its weaker ones (version 3.2): a flight like two of them within a second counts with less
     evidence when one alliance view saw it (join()), or with a longer hidden stretch when the field camera did (patchy()).
  6. What the misses of the second sealed test showed (version 3.3, part 8): a bar over the field picture hides balls (field_picture()); a passer in a
     stream throws low too (decide()); an interlaced and enlarged field camera is read a second time, by half pictures (second_reading(), half_pictures.py).
  7. The range (passes_low, passes_high) says how much of such a flight the field camera could show from where the robot
     passed (open_share): behind the banner balls are missed, not absent.
  8. What the third sealed test showed (version 3.4, part 9): an alliance view's flight counts on less when the field camera could not have shown
     it (well_seen()); in an alliance view every robot may be the source of a pass, however far from it (EVERYWHERE); but a flight of a far robot
     that only one view saw is no pass if the field camera should have seen it too (join()).
  9. What the fourth sealed test showed (version 3.5, part 10): most missed balls lie in series the counter knows already. Three counted passes of the
     robot vouch for a refused flight like them (vouched()): one that comes down past a side wall, or one of an alliance view with a hidden start or
     stretch where the field camera could hardly show it. And who throws in series over the opponents' hub may come nearer to it (could_be()).
 10. What the fifth sealed test showed (version 3.6, part 11): fuel that falls out of the opponents' hub onto a robot parked at its exit bounces off homeward,
     ball after ball, as alike as a series of passes. It never rises higher than that robot. An alliance view's flight counts only when it rises as
     high as the field camera's flights always had to (OVER, thrown()), and a lower one vouches for nothing.
 11. A ball can leave the field picture above the banner and come back on the way down (version 3.7, part 12). Judge the visible stretch from its
     first sighting. The descent alone may fit two partners. Count it only when two sure passes in the same stream support one name and no such
     pass supports a rival (returned()). These additions cannot vouch for one another.
 12. A long pass can be clearest in the camera it approaches (version 3.8). Revisit those flights after joining the cameras.
     If the tracker lost the passer, require a similar counted pass nearby (approaching()).
Switch: FRC_VIEW_PASSES=1; off (the default) the counter runs without this and the passes of the export stay empty.
Afterwards, without the video: `python -m frc_vision_scout.view_passes --match <id>` adds the passes to a match counted
before, from the kept sightings (FRC_KEEP_SIGHTINGS); the shots stay as they are. Then export the match again.
Only the split layout. Houston's and California's one field camera ("cmp2026") was never tested for passes.
"""
from __future__ import annotations

import argparse
import json
import os

import cv2
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from ... import config as cfg
from ... import field_geometry as GEO
from . import half_pictures as HP
from . import view_balls as VB
from . import view_launches as VL
from .shots import PASS_GAIN_M

ENV = "FRC_VIEW_PASSES"
AREA = VB.FIELD                      # the field camera's window in a canonical frame
OVER = 1.3                           # m: a pass rises at least this high, whichever camera saw it (thrown())
FLOOR, LONGEST = 0.3, 2.1            # m, s: a flight that meets no hub is followed down to here, at most this long
SURE_GAIN, SURE_P, SURE_N = 1.5, 0.97, 18       # m, evidence, sightings: the homeward line for a flight clearly seen
SPARE, HUB_FAR = 1.5, 4.0            # m: a pass comes down on the field with this to spare, this far from the opponents' hub
CUT = 4                              # px, a usual ball's radius: where a bar covers the picture (layout.window_covered), a ball it cuts in half is still found
OWN_WALL = 2.5                       # m: the same behind the robot's own wall, which stops long passes
EVIDENCE, ONE_VIEW = 0.5, 0.9        # least evidence; the same for a pass only one alliance view saw, unless it is alike (TWIN) to the robot's others
AT_ROBOT = 1.5                       # m: a pass only one view saw starts this near its robot. A robot the tracker lost fits a partner's scoring attempts
# seen from the far side; no second camera and no other robot in that view contradicts
TWIN = 1.5                           # m/s: so near in speed to two passes of the robot within STREAM, a weaker flight counts too
PATCHY, UNTAKEN, APART = 0.5, 0.8, 1.5          # such a flight in the field camera: least share seen of what should be, share of its balls that no
# counted flight has, frames from any other pass of the robot
SEEN_N, SEEN_RMS, SHOWN = 15, 2.0, 25             # sightings, px, frames: a flight an alliance view saw so often and so well counts though its start or a stretch of it was
# hidden, if the field camera could show at most so many frames of it (at 30 a second). Where that camera should have shown more, it is somebody else's ball or none
EVERYWHERE = np.inf                  # m: in the alliance views a pass may come from any robot, not only from those within view_launches.REACH of the wall
VOUCHERS, ALIKE_OUT, VOUCHED_N, CLEAR_OF = 3, 3.0, 8, 3.0      # a refused flight counts when so many passes of its robot within BUSY are ALIKE (m/s; ALIKE_OUT for one that comes
# down past a side wall); its sightings at least; frames from any other pass of the robot at least
HUB_ALIKE = 2.5                      # m from the opponents' hub (HUB_FAR), when BESIDES others of the robot within BUSY are ALIKE: who stands behind that hub throws over it
BUSY, MANY = 5.0, 8                  # s, passes: a low flight counts too when the robot has so many passes so near in time: passers in a stream throw flat
LOW, HIGH, HIDDEN = ((3.0, 0.05), (2.0, 0.10)), (3.0, 0.15), 1.5   # range: passes -/+ (balls, share; of the lows the smaller), and + share of the hidden part
NONE_HIGH = 1.0                      # passes: the same for a robot with nothing counted
SAME_WAY, WAY = 20.0, 20             # px, frames: two flights of one camera whose balls stay so near each other in the picture are one ball read twice
SAME = 4.0                           # frames: two cameras' launch frames of one ball
LOW_TOP = 1.8                        # m: a flight that rises less may be a hop (those of one match looked at, 2026onnob_sf7m1, rise up to 1.7)
STREAM, BESIDES, ALIKE = 1.0, 2, 2.0            # s, passes, m/s: a burst: this many others of the robot as near in time and speed
SURE_LEAD, PAUSE = 12.0, 2.0         # chi2 the next partner fits worse (as view_launches._verdict asks): a sure name; s without a pass that end an alliance's stream
COLUMNS = ["f", "i", "al", "p", "n", "view", "ax", "ay", "az", "vx", "vy", "vz"]


METHOD = "view_passes_v8 (version 3.8: experiment 94, part 13)"


def enabled() -> bool:
    """FRC_VIEW_PASSES: 1/on/true/yes = on; unset, empty or 0/off/false/no = off (the default)."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{ENV}={v!r}: use 1/on or 0/off")


def possible(match_id: str) -> bool:
    """The split layout with a field calibration."""
    from ...config import out_dir
    from ...layout import is_cmp2026, match_spec

    return not is_cmp2026(match_spec(match_id)) and (out_dir(match_id) / "calibration.json").exists()


# ------------------------------------------------------------------------------------------------ the field picture
def banner_in(share: np.ndarray) -> tuple:
    """Boxes (x0, y0, x1, y1) of a title banner over the field picture: dark grey in nearly every frame. share: how often
    (0-255) each pixel of the top rows was (view_balls.banner_grey)."""
    k = cv2.morphologyEx((share >= 0.85 * 255).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 60), np.uint8))
    k = cv2.morphologyEx(k, cv2.MORPH_CLOSE, np.ones((41, 41), np.uint8))
    _, _, boxes, _ = cv2.connectedComponentsWithStats(k)
    return tuple((int(x), int(y), int(x + w), int(y + h)) for x, y, w, h, a in boxes[1:]
                 if w >= 300 and 24 <= h <= 110 and a >= 0.8 * w * h)


def banner(match_id: str, start: int, end: int, n: int = 40) -> tuple:
    """From the kept field sightings, else from n frames of the video."""
    grey = VB.kept_grey(match_id)
    if grey is None:
        from ...video import read_frame

        total, got = np.zeros((VB.GREY_ROWS, 1920), np.int64), 0
        for f in np.linspace(start, end - 1, n).astype(int):
            try:
                total, got = total + VB.banner_grey(read_frame(match_id, int(f))), got + 1
            except IndexError:
                continue
        grey = total * 255 // max(got, 1)
    return banner_in(grey)


class FieldPicture(VL.Picture):
    """The field camera's picture; a flight that does not come down at a hub is followed to the floor."""

    def on_path(self, A, V, f0):
        if any(VL._into_hub(A, V, h) for h in VL.HUBS):
            return super().on_path(A, V, f0)
        root = V[2] ** 2 + 2 * VL.G * (FLOOR - A[2])
        dur = (V[2] + np.sqrt(root)) / -VL.G if root > 0 else 0.0
        t = np.arange(np.ceil(f0) + 1, min(np.floor(f0 + min(dur, LONGEST) * VL.fps()), self.last) + 1)
        return self.found_at(A, V, f0, t)


def field_picture(match_id: str, start: int, end: int, n: int) -> FieldPicture:
    from ...field import load_calibration
    from ...layout import match_spec, window_covered

    d, masks = VB.search(match_id, start, end, n, AREA)
    covered = [(x0, y0 + CUT * (y0 > 0), x1, y1 - CUT * (y1 < AREA.rows[1])) for x0, y0, x1, y1 in window_covered(match_spec(match_id))]
    hidden = banner(match_id, start, end) + tuple(covered)
    pane = VL.Pane(cols=960, right=1917, bottom=538, low=535, hidden=hidden, low_row=np.inf, over=OVER)
    return FieldPicture(0, VL.FieldViewCamera(load_calibration(match_id).camera), d, masks, start, pane, AREA.mask)


# ------------------------------------------------------------------------------------------------ what can be a pass
def flights(c: VL.Counter) -> pd.DataFrame:
    """The flights a counter gave to a robot outside its own side."""
    rows = [(x["f0"], x["i"], x["al"], x["evidence"], x["n"], x["view"], *x["flight"]["A"], *x["flight"]["V"]) for x in c.rows
            if x["target"] == "pass" and x["i"] >= 0 and x["flight"] is not None]
    return pd.DataFrame(rows, columns=COLUMNS)


class Weighed(VL.Counter):
    """A counter that keeps the robots' flights with a long unseen stretch (for patchy()) and those seen often and well (for well_seen())."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.unseen, self.clear, self.weighed = [], [], []

    def take(self, cand: list, how: str, *a, **k) -> None:
        self.unseen += [r for _, r in cand if r["k"] < VL.HUMAN and PATCHY <= r["cover"] < VL.MIN_COVER]
        self.weighed += [(p, r) for p, r in cand if r["k"] < VL.HUMAN]
        self.clear += [(p, r) for p, r in cand if r["k"] < VL.HUMAN and r["n"] >= SEEN_N and r["rms"] <= SEEN_RMS]
        super().take(cand, how, *a, **k)


def partners(pic: VL.Picture, balls, src: VL.Sources, i: int, later: float = 0.0) -> dict:
    """How each robot of i's alliance explains these balls: {robot: (chi2, launch frame, position, velocity)}."""
    r, own = pic.fit(balls, src), {}
    for k in range(i // 3 * 3, i // 3 * 3 + 3):
        f, A, V = float(r["f0"][k]), r["A"][k], r["V"][k]
        if k == i or r["chi"][k] < 1e5 and not src.own_side(k, f):
            hub = len(pic.cam.ends) == 2 and VL._into_hub(A, V, VL.HUBS[i // 3]) and not src.scoring(k, f, A, V)
            own[k] = (float(r["chi"][k]) - VL.NOT_THEIRS * hub, f + later, A, V)      # (that cost tells a pass from a score, not partners apart)
    return own


def with_fits(c: VL.Counter, later: float = 0.0) -> pd.DataFrame:
    """flights(), and in `fits` how each of the alliance's robots explains the ball (partners()). later: frames the pictures were taken after their
    number (half_pictures)."""
    d = flights(c)
    rows = [x for x in c.rows if x["target"] == "pass" and x["i"] >= 0 and x["flight"] is not None]
    fits = [partners(x["pic"], x["flight"]["det"], c.src, x["i"], later) for x in rows]
    return d.assign(f=d.f + later, fits=pd.Series(fits, index=d.index, dtype=object))


def down_at(d: pd.DataFrame, z: float) -> tuple:
    """Where the flights come down to this height: x, y, and whether they get there."""
    root = d.vz ** 2 + 2 * VL.G * (z - d.az)
    s = (d.vz + np.sqrt(root.clip(lower=0))) / -VL.G
    return d.ax + d.vx * s, d.ay + d.vy * s, root > 0


def top(d: pd.DataFrame) -> pd.Series:
    """How high the flights rise (m)."""
    return d.az - d.vz.clip(lower=0) ** 2 / (2 * VL.G)


def thrown(d: pd.DataFrame) -> np.ndarray:
    """Does it rise as high as a throw (OVER)? The field camera's flights all do (Pane.over). An alliance view also follows lower ones: fuel that falls out of
    a hub and bounces off a robot parked at its exit starts at the floor and stays under that robot's top."""
    return (top(d) >= OVER).to_numpy()


def homeward(d: pd.DataFrame) -> np.ndarray:
    """How much nearer the own wall the flights come down (m)."""
    x = down_at(d, ON_FLOOR)[0]
    return np.where(d.i < 3, x - d.ax, d.ax - x)


def can_be(d: pd.DataFrame, field: bool = False, side: float = SPARE, hub: float = HUB_FAR) -> np.ndarray:
    """Does this flight go where a pass can go? field: seen by the field camera. side, hub: m past a side wall at most, from the opponents' hub at least."""
    red = (d.i < 3).to_numpy()
    x, y, _ = down_at(d, ON_FLOOR)
    gain = homeward(d)
    on = x.between(-np.where(red, SPARE, OWN_WALL), GEO.FIELD_LENGTH + np.where(red, OWN_WALL, SPARE)) & y.between(-side, GEO.FIELD_WIDTH + side)
    hx, hy, over = down_at(d, VL.HUB_Z)
    theirs = VL.HUBS[np.where(red, 1, 0)]
    far = ~over | (np.hypot(hx - theirs[:, 0], hy - theirs[:, 1]) >= hub)
    line = np.where(field & (d.p >= SURE_P) & (d.n >= SURE_N), SURE_GAIN, PASS_GAIN_M)
    return ((d.p >= EVIDENCE) & (gain >= line) & on & far).to_numpy()


def could_be(d: pd.DataFrame, field: bool = False) -> np.ndarray:
    """can_be(), or nearer the opponents' hub (HUB_ALIKE) in a series: BESIDES others of the robot go there too, alike."""
    near = can_be(d, field, hub=HUB_ALIKE) & thrown(d)
    return can_be(d, field) | near & (twins(d, d[near], BUSY, ALIKE) > BESIDES)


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


def ways(d: pd.DataFrame, cam) -> tuple[np.ndarray, np.ndarray]:
    """Where each flight's ball is in the picture (u, v) at the WAY whole frames from 3 after its launch on; NaN once it is down. And the first of them."""
    f = d.f.to_numpy(float)
    first = np.ceil(f + 3)
    t = (first - f)[:, None] + np.arange(WAY)
    s = t / VL.fps()
    X = d[["ax", "ay", "az"]].to_numpy(float)[:, None] + s[..., None] * d[["vx", "vy", "vz"]].to_numpy(float)[:, None]
    X[..., 2] += 0.5 * VL.G * s ** 2
    uv = cam.project(X.reshape(-1, 3)).reshape(len(d), WAY, 2)
    uv[X[..., 2] < VL.BALL_R] = np.nan
    return first.astype(int), uv


def counted_there(a: pd.DataFrame, b: pd.DataFrame, cam) -> np.ndarray:
    """Per flight of b: is it a ball of a? They stay near each other in this camera's picture."""
    (fa, ua), (fb, ub), out = ways(a, cam), ways(b, cam), np.zeros(len(b), bool)
    for k in range(len(b)):
        for r in np.flatnonzero((abs(fa - fb[k]) <= WAY // 2) & (a.al.to_numpy() == b.al.iloc[k])):
            s = fb[k] - fa[r]
            p, q = (ua[r, s:], ub[k, :WAY - s]) if s >= 0 else (ua[r, :WAY + s], ub[k, -s:])
            e = np.linalg.norm(p - q, axis=1)
            e = e[np.isfinite(e)]
            out[k] |= len(e) >= 4 and np.median(e) <= SAME_WAY
    return out


def read_again(a: pd.DataFrame, b: pd.DataFrame, cam) -> pd.DataFrame:
    """The flights of a, and those of b (the same camera, read another way) that are no ball of a: nowhere near one of them in the picture."""
    if not len(a) or not len(b):
        return pd.concat([x for x in (a, b) if len(x)] or [a], ignore_index=True)
    return pd.concat([a, b[~counted_there(a, b, cam)]], ignore_index=True)


def second_reading(match_id: str, pic: FieldPicture, src: VL.Sources, field: list[dict], start: int, end: int, n: int) -> list[pd.DataFrame]:
    """The passes in each half picture of an interlaced and enlarged field camera; [] for any other, or without the video."""
    s = HP.stripes(match_id, start, end)
    if s is None:
        print(f"{match_id}: no video: whether the field camera is interlaced is not known, it is read once", flush=True)
        return []
    if not s.shown:
        return []
    print(f"{match_id}: the field camera is interlaced and enlarged (a line of a half picture every {s.rows:.2f} rows): both half pictures are read too", flush=True)
    out = []
    for d, masks, later in HP.search(match_id, start, end, s):
        a = with_fits(VL.count([FieldPicture(0, pic.cam, d, masks, start, pic.pane, AREA.mask)], src, field, n), later)
        out.append(a[could_be(a, field=True)].reset_index(drop=True))
    return out


def twins(d: pd.DataFrame, sure: pd.DataFrame, within: float = STREAM, alike: float = TWIN) -> np.ndarray:
    """How many passes of `sure` by the same robot each flight of d is like (s, m/s)."""
    a, b = (x[["vx", "vy", "vz"]].to_numpy(float) for x in (d, sure))
    dt = abs(d.f.to_numpy(float)[:, None] - sure.f.to_numpy(float))
    return ((dt <= within * VL.fps()) & (d.i.to_numpy()[:, None] == sure.i.to_numpy()) & (np.linalg.norm(a[:, None] - b, axis=2) <= alike)).sum(1)


def shown(pic: VL.Picture, d: pd.DataFrame) -> np.ndarray:
    """Frames (at 30 a second, as SHOWN) of each flight, down to the floor, that this camera could show: in its picture and under no graphic."""
    out = []
    for f, A, V in zip(d.f.to_numpy(float), d[["ax", "ay", "az"]].to_numpy(float), d[["vx", "vy", "vz"]].to_numpy(float)):
        down = f + (V[2] + np.sqrt(max(V[2] ** 2 - 2 * VL.G * A[2], 0.0))) / -VL.G * VL.fps()
        X = VL.path(A, V, f, np.arange(np.ceil(f) + 1, np.floor(down) + 1))
        out.append(int(pic.pane.shows(pic.cam.project(X), np.nan_to_num(pic.cam.radius(X), nan=9.0)).sum()) if len(X) else 0)
    return np.array(out, float) * VL.USUAL_FPS / VL.fps()


def far(d: pd.DataFrame, src: VL.Sources) -> np.ndarray:
    """Did the robot stand farther from the wall of the alliance view that saw the flight than the scoring attempts look (view_launches.REACH)?"""
    x = src.at(d.f.to_numpy(float))[np.arange(len(d)), d.i.to_numpy(int), 0]
    return np.where(d["view"] == 0, GEO.FIELD_LENGTH - x, x) > VL.REACH


def off_robot(d: pd.DataFrame, src: VL.Sources) -> np.ndarray:
    """m from the robot's track to where the flight starts."""
    at = src.at(d.f.to_numpy(float))[np.arange(len(d)), d.i.to_numpy(int)]
    return np.hypot(at[:, 0] - d.ax, at[:, 1] - d.ay).to_numpy()


def join(field: pd.DataFrame, views: pd.DataFrame, src: "VL.Sources | None" = None, pic: "VL.Picture | None" = None) -> pd.DataFrame:
    """The passes of a match: f, i, al, p, n and seen_by. src: where the robots were (AT_ROBOT). pic: the field camera's picture. A flight that only
    one view saw, of a robot far from it, is nobody's pass when that picture should have shown it. views may have a column `well` (well_seen())."""
    views = views if "well" in views else views.assign(well=False)
    left = []
    for v in (0, 1):
        x = views[views["view"] == v].reset_index(drop=True)
        left.append(x.drop(index=match(field, x)[1]).reset_index(drop=True))
    r, c = match(*left)
    two, other = left[0].loc[r].reset_index(drop=True), left[1].loc[c].reset_index(drop=True)
    two = two.where(two.p >= other.p, other)
    one = pd.concat([left[0].drop(index=r), left[1].drop(index=c)], ignore_index=True)
    two, one = (x[thrown(x)].reset_index(drop=True) for x in (two, one))      # (after the pairing: a low flight still takes its own ball out)
    if src is not None and len(one):
        one = one[~(off_robot(one, src) > AT_ROBOT)].reset_index(drop=True)
    if pic is not None and len(one):
        away = far(one, src)
        one = one[~away | (shown(pic, one) <= SHOWN)].reset_index(drop=True)
    well = one.well.to_numpy(bool)
    sure = pd.concat([x[COLUMNS] for x in (field, two, one[(one.p >= ONE_VIEW) & ~well]) if len(x)] or [field[COLUMNS]], ignore_index=True)
    parts = [field.assign(seen_by="field camera"), two.assign(seen_by="both alliance views"),
             one[(one.p >= ONE_VIEW) | well | (twins(one, sure) >= BESIDES)].assign(seen_by="one alliance view")]
    out = pd.concat([p.drop(columns="well", errors="ignore") for p in parts if len(p)] or parts[:1], ignore_index=True)
    return out.sort_values(["f", "i"], ignore_index=True).astype({"i": int, "al": int, "n": int})


def patchy(c: "Weighed", joined: pd.DataFrame) -> pd.DataFrame:
    """Flights of the field camera with a long unseen stretch (behind a hub, among other balls) that are like two of the robot's passes, on
    balls of their own."""
    pic, r = c.pics[0], c.unseen
    d = pd.DataFrame([(x["f0"], x["k"], x["k"] // 3, VL.evidence(x["n"], x["expected"], x["rms"], x["cover"], x["late"], x["lead"], x["r"]), x["n"],
                       pic.view, *x["A"], *x["V"]) for x in r], columns=COLUMNS).assign(seen_by="field camera")
    if not len(d) or not len(joined):
        return d.iloc[:0]
    d = d[can_be(d, field=True) & (d.n >= VL.MIN_NEW).to_numpy() & (twins(d, joined) >= BESIDES)]
    taken, out = {int(b) for x in c.rows if x["flight"] is not None for b in x["flight"]["det"]}, []
    for x in d.sort_values("n", ascending=False, kind="stable").itertuples():
        balls = r[x.Index]["det"]
        new = [int(b) for b in balls if int(b) not in taken]
        if (r[x.Index]["missed"] > VL.MAX_MISSED or len(new) < UNTAKEN * len(balls) or VL.rolls(pic.cam, pic.d[balls], r[x.Index]["rms"])
                or c.src.scoring(x.i, x.f, r[x.Index]["A"], r[x.Index]["V"]) or (abs(joined.f[joined.i == x.i] - x.f) <= APART).any()):
            continue
        taken.update(new)
        out.append(x.Index)
    return d.loc[out]


def well_seen(c: "Weighed", field: VL.Picture, *, distant: bool = False) -> pd.DataFrame:
    """Flights an alliance view saw often and well (SEEN_N, SEEN_RMS), though not from their start or not for a long stretch: another robot, a hub or
    other balls were before them. Require fresh sightings where the field camera could hardly show the flight. Normally the robot
    must be within REACH. Beyond it, consider only clear source fits in the robot's own alliance view for approaching()."""
    src, rows, seen = c.src, [], set()
    for p, r in sorted(c.clear, key=lambda x: (-x[1]["n"], x[1]["rms"])):
        if distant and (p.view != r["k"] // 3 or r["lead"] < SURE_LEAD):
            continue
        key = p.view, r["k"], tuple(r["det"])
        if key in seen or src.scoring(r["k"], r["f0"], r["A"], r["V"]):
            continue
        seen.add(key)
        rows.append((p, r))
    d = pd.DataFrame([(r["f0"], r["k"], r["k"] // 3, VL.evidence(r["n"], r["expected"], r["rms"], r["cover"], r["late"], r["lead"], r["r"]), r["n"],
                       p.view, *r["A"], *r["V"]) for p, r in rows], columns=COLUMNS).assign(well=True)
    if not len(d):
        return d.assign(fits=pd.Series(dtype=object))
    d = d[can_be(d.assign(p=1.0)) & (off_robot(d, src) <= AT_ROBOT) & (far(d, src) == distant)]
    d = d[shown(field, d) <= SHOWN]
    taken, out, fits = {(x["view"], int(b)) for x in c.rows if x["flight"] is not None for b in x["flight"]["det"]}, [], []
    for n in d.index:
        p, r = rows[n]
        new = [b for b in r["det"].tolist() if (p.view, b) not in taken]
        if len(new) >= UNTAKEN * len(r["det"]):
            taken.update((p.view, b) for b in new)
            out.append(n)
            fits.append(partners(p, r["det"], src, r["k"]))
    return d.loc[out].assign(fits=pd.Series(fits, index=out, dtype=object))


def vouched(c: "Weighed", v: "Weighed", sure: pd.DataFrame) -> pd.DataFrame:
    """Refused flights that VOUCHERS counted passes (sure) of the same robot are like: who throws a series throws one ball like the other. Of the field
    camera (c) those the counter took but that come down past a side wall; of the alliance views (v) also those with a hidden start or stretch, where the
    field camera could hardly show them. Begun at the robot, on balls of their own, CLEAR_OF frames from its other passes."""
    parts, src, field = [], c.src, c.pics[0]
    for w, by in ((c, "field camera"), (v, "one alliance view")):
        rows = [(x["pic"].view, x["flight"]["det"]) for x in w.rows if x["flight"] is not None]
        whole, taken = {(p, tuple(b)) for p, b in rows}, {(p, int(b)) for p, balls in rows for b in balls}
        d = pd.DataFrame([(r["f0"], r["k"], r["k"] // 3, VL.evidence(r["n"], r["expected"], r["rms"], r["cover"], r["late"], r["lead"], r["r"]), r["n"],
                           p.view, *r["A"], *r["V"], r["rms"], n) for n, (p, r) in enumerate(w.weighed)], columns=[*COLUMNS, "rms", "no"])
        if not len(d) or not len(sure):
            continue
        any_p = d.assign(p=1.0)
        inside = can_be(any_p)
        like = np.where(inside, twins(d, sure, BUSY, ALIKE), twins(d, sure, BUSY, ALIKE_OUT)) >= VOUCHERS
        d = d[like & can_be(any_p, side=np.inf) & thrown(d) & (d.n >= VOUCHED_N).to_numpy() & (w is v or ~inside)]
        d = d[off_robot(d, src) <= AT_ROBOT]
        d = d[shown(field, d) <= SHOWN] if w is v else d
        keep = []
        for n in d.no:
            pic, r = w.weighed[n]
            own = (pic.view, tuple(r["det"])) in whole or w is v and np.mean([(pic.view, int(b)) not in taken for b in r["det"]]) >= UNTAKEN
            keep.append(own and not src.scoring(r["k"], r["f0"], r["A"], r["V"]))
        d = d[np.array(keep, bool)]
        parts.append(d.assign(seen_by=by, cam=[w.weighed[n][0].cam for n in d.no]))
    out = sure.iloc[:0]
    d = pd.concat(parts, ignore_index=True).sort_values(["n", "rms"], ascending=[False, True], kind="stable") if parts else out
    for k in range(len(d)):                                       # the best seen first
        x = d.iloc[[k]]
        there = pd.concat([q[COLUMNS] for q in (sure, out) if len(q)], ignore_index=True)
        if (abs(there.f[there.i == x.i.iloc[0]] - x.f.iloc[0]) >= CLEAR_OF).all() and not counted_there(there, x, x.cam.iloc[0])[0]:
            out = pd.concat([q for q in (out, x[[*COLUMNS, "seen_by"]]) if len(q)], ignore_index=True)
    return out


def in_company(d: pd.DataFrame, passes: pd.DataFrame, least: int) -> np.ndarray:
    """Has the robot this many counted passes within BUSY of each flight of d?"""
    near = (abs(d.f.to_numpy(float)[:, None] - passes.f.to_numpy(float)) <= BUSY * VL.fps()) & (d.i.to_numpy()[:, None] == passes.i.to_numpy())
    return near.sum(1) >= least


def burst(d: pd.DataFrame) -> np.ndarray:
    """Is it no hop? A ball that hops on the floor or in a robot, or bounces after somebody's pass, rises little and comes alone or unlike the others."""
    f, i, V = d.f.to_numpy(float), d.i.to_numpy(), d[["vx", "vy", "vz"]].to_numpy(float)
    like = (abs(f[:, None] - f) <= STREAM * VL.fps()) & (i[:, None] == i) & (np.linalg.norm(V[:, None] - V, axis=2) <= ALIKE)
    return (top(d) >= LOW_TOP).to_numpy() | (like.sum(1) > BESIDES)


def sure_names(d: pd.DataFrame) -> np.ndarray:
    """Which flights place every other partner at least SURE_LEAD behind the named robot?"""
    return np.array([all(v[0] >= fits[i][0] + SURE_LEAD for k, v in fits.items() if k != i)
                     for i, fits in zip(d.i, d.fits)], bool)


def settle(d: pd.DataFrame) -> pd.DataFrame:
    """Names between partners who stand close together: where another one fits nearly as well (SURE_LEAD) and the named robot has no sure pass in
    the alliance's unbroken stream (PAUSE), the ball is of the partner with the most sure passes in it, if there are BESIDES."""
    f, i, out, stream = d.f.to_numpy(float), d.i.to_numpy(int), d.copy(), np.zeros(len(d), int)
    for al in (0, 1):
        q = np.flatnonzero(i // 3 == al)
        q = q[np.argsort(f[q], kind="stable")]
        stream[q] = np.cumsum(np.diff(f[q], prepend=f[q[:1]]) > PAUSE * VL.fps()) * 2 + al
    chi = [{k: v[0] for k, v in x.items()} for x in d.fits]
    sure = sure_names(d)
    for n in np.flatnonzero(~sure):
        c, k = chi[n], i[n]
        there = {j: int((sure & (i == j) & (stream == stream[n])).sum()) for j in c}
        new = max((j for j in c if c[j] < c[k] + SURE_LEAD), key=lambda j: (there[j], j == k))
        if not there[k] and there[new] >= BESIDES:
            _, f0, A, V = d.fits.iloc[n][new]
            out.loc[d.index[n], ["f", "i", "ax", "ay", "az", "vx", "vy", "vz"]] = [f0, new, *A, *V]
    return out.astype({"i": int})


def returned(c: Weighed, joined: pd.DataFrame, passes: pd.DataFrame) -> pd.DataFrame:
    """Field flights first seen late. Only the stretch from the first ball must have normal coverage. Keep the original evidence.
    Require two independently named passes alike in time and velocity. Even one like pass of a plausible partner leaves the name open."""
    counted = set(zip(passes.i, passes.f))
    sure = joined[sure_names(joined) & burst(joined) & np.array([(i, f) in counted for i, f in zip(joined.i, joined.f)], bool)]
    if len(sure) < BESIDES:
        return passes
    taken = {int(b) for x in c.rows if x["flight"] is not None for b in x["flight"]["det"]}
    rows = []
    for no, (pic, r) in enumerate(c.weighed):
        if (r["late"] <= VL.MAX_MISSED or r["rms"] > SEEN_RMS or r["n"] < VOUCHED_N
                or r["n"] < VL.MIN_COVER * (r["expected"] - r["missed"])):
            continue
        balls = r["det"]
        if sum(b not in taken for b in balls) < UNTAKEN * len(balls) or VL.rolls(pic.cam, pic.d[balls], r["rms"]):
            continue
        fits = partners(pic, balls, c.src, r["k"])
        best = min(v[0] for v in fits.values())
        p = VL.evidence(r["n"], r["expected"], r["rms"], r["cover"], r["late"], r["lead"], r["r"])
        for i, (chi, f, A, V) in fits.items():
            if chi <= best + SURE_LEAD and pic.flies(A, V) and not c.src.scoring(i, f, A, V):
                rows.append((f, i, i // 3, p, r["n"], pic.view, *A, *V, no, r["rms"]))
    if not rows:
        return passes
    d = pd.DataFrame(rows, columns=[*COLUMNS, "no", "rms"])
    d["like"] = twins(d, sure, PAUSE, ALIKE)
    d = d[d.like > 0]
    d = d[(d.like >= BESIDES) & ~d.no.duplicated(keep=False)]
    d = d[can_be(d.assign(p=1.0)) & (off_robot(d, c.src) <= AT_ROBOT)]
    # Exclude earlier readings in any camera. Two new balls in this one picture can leave together on distinct sightings.
    d = d[~counted_there(passes, d, c.pics[0].cam)]
    keep = []
    for x in d.sort_values(["n", "rms"], ascending=[False, True], kind="stable").itertuples():
        balls = c.weighed[x.no][1]["det"]
        if (abs(passes.f[passes.al == x.al] - x.f) < CLEAR_OF).any() or sum(b not in taken for b in balls) < UNTAKEN * len(balls):
            continue
        taken.update(balls)
        keep.append(x.Index)
    return pd.concat([passes, d.loc[keep, COLUMNS].assign(seen_by="field camera")], ignore_index=True) if keep else passes


def approaching(views: Weighed, field: VL.Picture, passes: pd.DataFrame) -> pd.DataFrame:
    """Long flights towards the robot's own camera. Keep the original pairings and use only earlier decisions as witnesses."""
    d = well_seen(views, field, distant=True)
    if not len(d):
        return passes
    src = views.src
    frames = np.clip(d.f.round().to_numpy(int) - src.f0, 0, len(src.carried) - 1)
    carried = src.carried[frames, d.i.to_numpy(int)]
    d = d[sure_names(d) & (top(d) >= LOW_TOP) & (~carried | (twins(d, passes, PAUSE, ALIKE) > 0))]
    d = d[~counted_there(passes, d, field.cam)]
    clear = [(abs(passes.f[passes.i == i] - f) >= CLEAR_OF).all() for i, f in zip(d.i, d.f)]
    more = d.loc[clear, COLUMNS].assign(seen_by="one alliance view")
    return pd.concat([passes, more], ignore_index=True) if len(more) else passes


def open_share(pic: VL.Picture, passes: pd.DataFrame) -> np.ndarray:
    """Per robot: how much of an expected pass the field camera can show from where this robot passed (1 = all of it); NaN
    for a robot without a pass."""
    out = np.full(6, np.nan)
    for i, g in passes.groupby("i"):
        P = np.c_[g.ax, g.ay, np.full(len(g), VL.ROBOT[1])]
        seen = []
        for p, v in zip(P, VL.toward_hub(P, np.full(len(g), i))[0]):
            t = np.arange(1, int((v[2] + np.sqrt(v[2] ** 2 - 2 * VL.G * p[2])) / -VL.G * VL.fps()))
            X = VL.path(p, v, 0, t)
            seen.append(pic.pane.shows(pic.cam.project(X), np.nan_to_num(pic.cam.radius(X), nan=9.0)).mean())
        out[int(i)] = float(np.mean(seen))
    return out


def span(n: int, open_: float) -> tuple[int, int]:
    """Low and high of a robot's passes: n counted, open_ = the share of such a flight the field camera can show (NaN: not known)."""
    open_ = open_ if np.isfinite(open_) else 1.0
    if n == 0:
        return 0, int(round(NONE_HIGH + HIDDEN * (1 - open_)))
    return max(0, min(int(np.floor(n * (1 - b) - a)) for a, b in LOW)), int(np.ceil(n * (1 + HIGH[1] + HIDDEN * (1 - open_)) + HIGH[0]))


def decide(joined: pd.DataFrame, more: pd.DataFrame) -> pd.DataFrame:
    """The passes among the joined flights (join()) and the patchy ones: hops out, names settled, a busy passer's low ones back in."""
    b = burst(joined)
    out = settle(joined[b].reset_index(drop=True)).drop(columns="fits")    # (hops first: they would make a passer of a robot that never passes)
    out = pd.concat([out, more], ignore_index=True) if len(more) else out
    b2 = burst(out)
    low = pd.concat([joined[~b].drop(columns="fits"), out[~b2]], ignore_index=True)
    out = out[b2]
    low = low[in_company(low, out, MANY) & (homeward(low) >= PASS_GAIN_M)]
    return pd.concat([out, low], ignore_index=True) if len(low) else out


def count(match_id: str, views: VL.Counter, src: VL.Sources, field: list[dict], start: int, end: int, n: int) -> tuple[pd.DataFrame, FieldPicture]:
    """(the passes of a match whose alliance views are counted already, the field camera's picture)."""
    pic = field_picture(match_id, start, end, n)
    c = VL.count([pic], src, field, n, Weighed)
    a, b = with_fits(c), with_fits(views)
    seen = a[could_be(a, field=True)].reset_index(drop=True)
    for again in second_reading(match_id, pic, src, field, start, end, n):
        seen = read_again(seen, again, pic.cam)
    b = b[could_be(b)].assign(well=False)
    more = well_seen(views, pic)
    joined = join(seen, (pd.concat([b, more]) if len(more) else b).reset_index(drop=True), src, pic)
    more = patchy(c, joined)
    out = decide(joined, more)
    again = vouched(c, views, out)
    if len(again):                                                # (the names and the hops are settled once more with them)
        out = decide(joined, pd.concat([x for x in (more, again) if len(x)], ignore_index=True))
    out = returned(c, joined, out)
    out = approaching(views, pic, out)
    out = out.sort_values(["f", "i"], ignore_index=True)
    return out[(out.f.round() >= start) & (out.f.round() < end)].reset_index(drop=True), pic


def without_scoring(passes: pd.DataFrame, ev: pd.DataFrame, src: VL.Sources) -> pd.DataFrame:
    """Where only the flight says whether a lost robot scored or passed (Sources.scoring), two cameras may say both of one ball: it scored."""
    shots = {s: g.launch_frame.to_numpy(float) for s, g in ev[ev.target == "own_hub"].groupby("slot")}
    twice = [src.maybe_home(i, f) and (abs(shots.get(VL.SLOTS[i], np.array([np.inf])) - f) <= SAME).any() for i, f in zip(passes.i, passes.f)]
    return passes[~np.array(twice, bool)].reset_index(drop=True)


def into_tables(ev: pd.DataFrame, robots: pd.DataFrame, passes: pd.DataFrame, open_: np.ndarray, teams: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """view_launches' tables with these passes in place of the alliance views' own."""
    from .shots import SLOTS

    new = pd.DataFrame(dict(launch_frame=passes.f.round().astype(int), t=(passes.f.round() / VL.fps()).round(3),
                            slot=[SLOTS[i] for i in passes.i], team=[teams.get(SLOTS[i], "") for i in passes.i],
                            alliance=[("red", "blue")[a] for a in passes.al], target="pass", evidence=passes.p.round(3),
                            seen_by=passes.seen_by, points=passes.n, maybe_two=0))
    keep = ev[ev.target != "pass"]
    ev = pd.concat([x for x in (keep, new) if len(x)] or [keep], ignore_index=True).sort_values(["launch_frame", "slot"], ignore_index=True)
    n = [int((new.slot == s).sum()) for s in robots.slot]
    other = np.median(open_[np.isfinite(open_)]) if np.isfinite(open_).any() else np.nan      # a robot without a pass: the match's
    share = [open_[SLOTS.index(s)] if np.isfinite(open_[SLOTS.index(s)]) else other for s in robots.slot]
    r = [span(k, o) for k, o in zip(n, share)]
    return ev, robots.assign(passes=n, passes_low=[lo for lo, _ in r], passes_high=[hi for _, hi in r], passes_open=share)


def add(match_id: str, m: "VL.Scene", ev: pd.DataFrame, robots: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The counter's tables with this match's passes. The alliance views are counted again for them: passers are expected to throw homeward, and
    every robot may be the source (the scoring attempts' own count stays as it is)."""
    src = m.sources(homeward=True, reach=EVERYWHERE)
    views = VL.count([p.again() for p in m.pics], src, m.seen_before, m.n, Weighed)
    passes, pic = count(match_id, views, src, m.seen_before, m.start, m.end, m.n)
    if m.stalls is not None and len(passes):      # a stretch the broadcast showed twice is no match time (as for the attempts, view_launches.finish)
        passes = passes[~m.stalls.dropped(passes.f.round().to_numpy(int))].reset_index(drop=True)
    passes = without_scoring(passes, ev, src)
    out = into_tables(ev, robots, passes, open_share(pic, passes), m.teams)      # (the share of the passes that stay: how far the range reaches up hangs on it)
    VB._HELD.clear()
    return out


def report(robots: pd.DataFrame) -> dict:
    return {"method": METHOD, "robots": {s: int(k) for s, k in zip(robots.slot, robots.passes)}}


def run(match_id: str) -> dict | None:
    """The passes of a match counted before (view_launches.csv), added to its files; every other row stays as it is. None for
    a match they cannot be counted in."""
    from ...config import out_dir

    od = out_dir(match_id)
    files = [od / f for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE)]
    if not all(f.exists() for f in files) or not possible(match_id):
        print(f"{match_id}: not counted before, or no split layout with a field calibration: no passes", flush=True)
        return None
    cfg.use_match(match_id)
    m = VL.scene(match_id, passes=True)
    if m is None:
        return None
    ev, robots = (pd.read_csv(f, dtype=str, keep_default_na=False) for f in files[:2])      # text: rows go back as they were
    ev, robots = add(match_id, m, ev.astype({"launch_frame": int}), robots)
    rep = json.loads(files[2].read_text()) | {"passes": report(robots)}
    ev.to_csv(files[0], index=False)
    robots.to_csv(files[1], index=False)
    files[2].write_text(json.dumps(rep, indent=1))
    print(f"{match_id}: passes {rep['passes']['robots']}", flush=True)
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="one match or several, separated by commas")
    for m in ap.parse_args().match.split(","):
        run(m)


if __name__ == "__main__":
    main()
