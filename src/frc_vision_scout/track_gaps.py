"""Where was a robot while no camera saw it? (off by default; FRC_TRACK_GAPS=1 turns it on)

The places go into a file of their own, data/out/<match>/hidden_places.csv, beside the smoother's in tracks.csv, which stays as it is. Only what
shows or measures a hidden robot's place reads them (shown()): the replay, paths, heat maps, zones, distance. Names, robot angles, attempts
and fuel keep to tracks.csv, so nothing about a robot in sight changes through a guess.

The smoother (track.smooth_slot) fills such a gap with the smoothest drive between the last and the next sighting. It does not know that
most of the carpet is in plain view: a robot that had driven there would have been detected. fill() replaces the filled-in part of every
gap longer than MIN_GAP_S, and nothing else: a frame in which a robot was seen, and a shorter gap, keep their numbers.

1. seen_map: for every place on the carpet, how often a robot there is seen in this match. Counted from all robots: the frames in which
   they were seen, against the first and last frames of their gaps and all of their short gaps, where the place is still known.
2. A grid filter over place (CELL_M) and motion (parked, or driving in one of 8 directions, at one of 3 speeds) runs over the gap from both
   ends. How robots change their motion was counted on robots in sight (TURN). Each step makes places less likely where a robot would have
   been seen, places inside a wall or a hub, and places where another robot stands. Behind another robot's box a place counts as hidden.
3. The path is the mean place at each step. In a short gap the smoother's own path is better at momentum, so there only the change that
   the evidence of step 2 makes is added to it; from BLEND_S[0] to BLEND_S[1] seconds the filter takes over.

The numbers were chosen on 40 real matches, on robots that only an alliance view saw while the field camera's tracker had to guess.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np

ENV = "FRC_TRACK_GAPS"
FILE = "hidden_places.csv"
COLUMNS = ["x_m", "y_m", "vx_mps", "vy_mps", "speed_mps", "u_px", "v_px", "zone"]      # of tracks.csv, which the file replaces
VERSION = 1                 # goes up when the places change
MIN_GAP_S = 1.0             # up to a second the site draws the smoother's path as seen; it is right there
CELL_M = 0.25
STEP_S = 0.25
SPEEDS = (0.75, 2.0, 3.6)   # m/s of the slow, usual and fast modes
TURNS = 8
MODES = 1 + len(SPEEDS) * TURNS
SPREAD_M = (0.08, 0.16, 0.20, 0.26)     # per step: parked, slow, usual, fast
# share of robots in sight that go from one motion to the next within a step: TURN[from][to][steps of 45 degrees turned]; rows are scaled to 1
TURN = (((0.88269,), (0.01453, 0.01453, 0.01453, 0.01453, 0.01453), (0.00014, 0.00014, 0.00014, 0.00014, 0.00014), (0.00001, 0.00001, 0.00001, 0.00001, 0.00001)),
        ((0.12896,), (0.44456, 0.11524, 0.01891, 0.00868, 0.00993), (0.09018, 0.01926, 0.00088, 0.00014, 0.00008), (0.00005, 0.00001, 0.00001, 0.00001, 0.00001)),
        ((0.00243,), (0.14752, 0.03574, 0.00252, 0.00034, 0.00029), (0.53706, 0.08975, 0.00084, 0.00001, 0.00001), (0.0459, 0.00421, 0.00001, 0.00001, 0.00001)),
        ((0.00001,), (0.00194, 0.00048, 0.00001, 0.00001, 0.00001), (0.26199, 0.03596, 0.00001, 0.00001, 0.00001), (0.56877, 0.04722, 0.00001, 0.00001, 0.00001)))
STAY = 0.25                 # a parked robot out of sight is this much less likely to stay parked than one in sight
BLEND_S = (3.0, 6.0)
EVIDENCE = 0.2              # weight of one step's "not seen here": neighbouring frames are not independent
SEEN_MAX = 0.9              # a robot in plain view is missed now and then: no place counts as seen more often than this share of its map value
COVERED = 0.15              # a place behind another robot's box is seen this much as often
ROBOT_M, ON_ROBOT = 0.6, 0.1    # another robot in sight this near: this much as likely
WALL_M, SOLID = 0.3, 1e-4   # closer to a wall or inside a hub
MAP_EDGE, MAP_BLUR = 8, 1.6     # frames at each end of a long gap that count; blur in cells
MAP_PRIOR, MAP_FRAMES = 0.85, 0.2   # where no robot has been: seen this often, with the weight of so many frames
AWAY_FRAMES = 5
TWO_WAYS, ROUTES, HELD_SD = 0.3, 6, 0.5     # the mean is this much as likely as the best place, or there are two ways; so many choices at most; m
END_SD, SPEED_SD = 0.12, 0.5    # m, m/s: how well both ends are known


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in ("1", "on", "yes", "true")


def mark() -> str:
    """The setting for the tracker's fingerprint; "" when off."""
    return f"hidden_places={VERSION}" if enabled() else ""


def tracks_mark(data: bytes) -> str:
    """Name of the last column of hidden_places.csv (its cells are empty): the tracks.csv, by its bytes, that the places belong to."""
    return "of_tracks_" + hashlib.sha256(data).hexdigest()[:16]


def unseen(status, pos_state="c"):
    """Did no camera see the robot? Strings or columns of tracks.csv; only these rows may get another place, not a robot in sight and not one that did not play."""
    return (status == "coasted") & (pos_state != "d") & (pos_state != "v")


def write(folder, rows) -> None:
    """After tracks.csv, which the file names (tracks_mark): until then, and beside any other tracks, readers leave it alone.
    rows: tables with frame, slot and COLUMNS, or None when the setting is off; then a file left by an earlier run goes, because it describes other tracks.
    With the setting on there is always a file, also without a gap: it says how the match was made."""
    import pandas as pd

    p = Path(folder) / FILE
    if rows is None:
        p.unlink(missing_ok=True)
        return
    t = pd.concat([pd.DataFrame(columns=["frame", "slot", *COLUMNS]), *rows]) if not rows else pd.concat(rows)
    t = t.sort_values(["frame", "slot"], ascending=[True, True])
    t[COLUMNS[:5]] = t[COLUMNS[:5]].astype(float).round(3)
    t[COLUMNS[5:7]] = t[COLUMNS[5:7]].astype(float).round(1)
    t[tracks_mark((p.parent / "tracks.csv").read_bytes())] = ""
    tmp = p.with_name(f".{p.name}.tmp")
    t.to_csv(tmp, index=False)
    os.replace(tmp, p)


def shown(tracks, folder):
    """The rows of the folder's tracks.csv (a pandas table) with the places of its hidden_places.csv, for showing and measuring places. Without the file, or with
    one that belongs to other tracks: the same table."""
    import pandas as pd

    p = Path(folder) / FILE
    new = pd.read_csv(p).set_index(["frame", "slot"]) if p.exists() else ()
    if not len(new) or tracks_mark((p.parent / "tracks.csv").read_bytes()) not in new:
        return tracks
    at, out = new.index.get_indexer(pd.MultiIndex.from_frame(tracks[["frame", "slot"]])), tracks.copy()
    at = np.where(unseen(tracks.status, tracks.get("pos_state", "c")), at, -1)
    for c in (c for c in COLUMNS if c in out):
        out[c] = out[c].where(at < 0, new[c].to_numpy()[at])
    return out


def gaps(seen: np.ndarray, longer_than: int = 0) -> list[tuple[int, int]]:
    """[(i, j)]: frames i..j-1 without a sighting, with one on either side."""
    c = np.flatnonzero(np.diff(np.r_[0, (~np.asarray(seen, bool)).astype(int), 0]))
    return [(int(i), int(j)) for i, j in zip(c[::2], c[1::2]) if i > 0 and j < len(seen) and j - i > longer_than]


def _transitions(stay: float = STAY) -> np.ndarray:
    """(from, to) over the motion modes: 0 parked, then TURNS directions per speed."""
    A = np.zeros((MODES, MODES))
    kind = lambda q: 0 if q == 0 else 1 + (q - 1) // TURNS
    for a in range(MODES):
        for b in range(MODES):
            t = abs(a - b) % TURNS if a and b else 0
            A[a, b] = TURN[kind(a)][kind(b)][min(t, TURNS - t)]
    A[0, 0] *= stay
    return A / A.sum(1, keepdims=True)


class Filler:
    """All robots of a match on the same frames. X: slot -> (n, 4) smoothed x, y, vx, vy; seen: slot -> n bools; boxes: slot -> (n, 5) field
    camera box x0, y0, x1, y1 and bumper point's y, nan without one; to_image: field points (m, 2) -> pixels (m, 2); away: n bools, the
    pictures in which the field camera was not on the air (camera_away): they say nothing about where a robot was."""

    def __init__(self, X: dict, seen: dict, boxes: dict, to_image, fps: float, away=None):
        from .field import FIELD_LENGTH, FIELD_WIDTH
        from .track import hub_boxes

        self.X = {s: x for s, x in X.items() if np.isfinite(x).all()}     # a robot that did not play has no place
        self.seen, self.boxes, self.fps = seen, boxes, fps
        self.away = np.zeros(len(next(iter(seen.values()))), bool) if away is None else np.asarray(away, bool)
        self.nx, self.ny = int(np.ceil(FIELD_LENGTH / CELL_M)), int(np.ceil(FIELD_WIDTH / CELL_M))
        self.px, self.py = np.meshgrid((np.arange(self.nx) + .5) * CELL_M, (np.arange(self.ny) + .5) * CELL_M, indexing="ij")
        self.free = (self.px > WALL_M) & (self.px < FIELD_LENGTH - WALL_M) & (self.py > WALL_M) & (self.py < FIELD_WIDTH - WALL_M)
        for x0, x1, y0, y1, _, _ in hub_boxes():
            self.free &= ~((self.px > x0) & (self.px < x1) & (self.py > y0) & (self.py < y1))
        self.uv = np.asarray(to_image(np.c_[self.px.ravel(), self.py.ravel()]), float).reshape(self.nx, self.ny, 2)
        self.velocity = np.array([(0.0, 0.0)] + [(v * np.cos(2 * np.pi * t / TURNS), v * np.sin(2 * np.pi * t / TURNS))
                                                 for v in SPEEDS for t in range(TURNS)])
        self.turn = _transitions()
        r = np.arange(-7, 8) * CELL_M
        self.step = []
        for q, v in enumerate(self.velocity):
            sd = SPREAD_M[0 if q == 0 else 1 + (q - 1) // TURNS]
            k = [np.exp(-(r - c * STEP_S) ** 2 / (2 * sd * sd)) for c in v]
            self.step.append([x / x.sum() for x in k])
        self.map = self.seen_map()

    def cells(self, p):
        return (np.clip((p[:, 0] / CELL_M).astype(int), 0, self.nx - 1), np.clip((p[:, 1] / CELL_M).astype(int), 0, self.ny - 1))

    def seen_map(self) -> np.ndarray:
        from scipy.ndimage import gaussian_filter

        yes, no = np.zeros((self.nx, self.ny)), np.zeros((self.nx, self.ny))
        for s, x in self.X.items():
            np.add.at(yes, self.cells(x[self.seen[s], :2]), 1)
            for i, j in gaps(self.seen[s]):
                k = np.arange(i, j) if j - i <= MIN_GAP_S * self.fps else np.r_[i:i + MAP_EDGE, j - MAP_EDGE:j]
                np.add.at(no, self.cells(x[k[~self.away[k]], :2]), 1)
        yes, no = (gaussian_filter(a, MAP_BLUR, mode="nearest") for a in (yes, no))
        return (yes + MAP_FRAMES * MAP_PRIOR) / (yes + no + MAP_FRAMES)

    def likelihood(self, slot: str, k: int) -> np.ndarray:
        """how well "robot `slot` was not seen in frame k" fits each place"""
        if self.away[k]:
            return np.where(self.free, 1, SOLID)
        p, near = SEEN_MAX * self.map, np.zeros((self.nx, self.ny), bool)
        u, v = self.uv[..., 0], self.uv[..., 1]
        covered = np.zeros_like(near)
        for o, x in self.X.items():
            if o == slot or not self.seen[o][k]:
                continue
            near |= np.hypot(self.px - x[k, 0], self.py - x[k, 1]) < ROBOT_M
            x0, y0, x1, y1, by = self.boxes[o][k]
            covered |= (u > x0) & (u < x1) & (v > y0) & (v < y1) & (v < by - 4)      # False without a box
        p[covered] *= COVERED
        return np.maximum(1 - p, .01) ** EVIDENCE * np.where(self.free, 1, SOLID) * np.where(near, ON_ROBOT, 1)

    def _end(self, state) -> np.ndarray:
        g = np.exp(-((self.px - state[0]) ** 2 + (self.py - state[1]) ** 2) / (2 * END_SD ** 2)) + 1e-9
        w = np.exp(-((self.velocity - state[2:]) ** 2).sum(1) / (2 * SPEED_SD ** 2)) + 1e-4
        return (w / w.sum())[:, None, None] * (g / g.sum())

    def _move(self, p, back=False):
        import cv2

        out = np.empty_like(p)
        for q, (kx, ky) in enumerate(self.step):     # filter2D correlates, so the kernel is turned round for a step forward
            kx, ky = (kx, ky) if back else (kx[::-1], ky[::-1])
            out[q] = cv2.sepFilter2D(p[q], -1, ky.copy(), kx.copy(), borderType=cv2.BORDER_CONSTANT)
        return out

    def mean_path(self, a, b, like: list) -> np.ndarray:
        """(n + 1, 2): mean place at every step from state a to state b; like: the n - 1 likelihoods in between"""
        n = len(like) + 1
        fw = [self._end(a)]
        for L in like:
            x = self._move(np.tensordot(self.turn.T, fw[-1], 1)) * L
            fw.append(x / x.sum())
        out = np.empty((n + 1, 2))
        out[0], out[n] = a[:2], b[:2]
        self.places = [None] * (n + 1)
        bw = self._end(b)
        for t in range(n - 1, 0, -1):
            bw = np.tensordot(self.turn, self._move(bw * like[t] if t < n - 1 else bw, back=True), 1)
            bw /= bw.sum()
            z = (fw[t] * bw).sum(0)
            z /= max(z.sum(), 1e-300)
            self.places[t] = z
            out[t] = (z * self.px).sum(), (z * self.py).sum()
        return out

    def one_way(self, a, b, like: list) -> np.ndarray:
        """mean_path(), but one route where there are two: the mean of two ways round a hub lies inside it, and the mean of two hiding places on the open carpet
        between them. Where the mean is much less likely than the best place of that moment, the robot is held to that best place and the path made again."""
        from scipy.ndimage import gaussian_filter

        like = list(like)
        for _ in range(ROUTES + 1):
            new, worst = self.mean_path(a, b, like), (TWO_WAYS, None, None)
            for t in range(1, len(new) - 1):
                g = gaussian_filter(self.places[t], 1.0, mode="nearest")
                share = float(g[self.cells(new[t:t + 1])][0] / g.max())
                if share < worst[0]:
                    worst = share, t, np.unravel_index(g.argmax(), g.shape)
            if worst[1] is None:
                break
            _, t, k = worst
            like[t - 1] = like[t - 1] * (np.exp(-((self.px - self.px[k]) ** 2 + (self.py - self.py[k]) ** 2) / (2 * HELD_SD ** 2)) + 1e-9)
        return new

    def solid(self, p) -> np.ndarray:
        from .track import hub_boxes

        return np.any([(p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1) for x0, x1, y0, y1, _, _ in hub_boxes(0.0)], axis=0)

    def path(self, slot: str, i: int, j: int) -> np.ndarray:
        """(j - i, 2): places for the unseen frames i..j-1"""
        x, t = self.X[slot], (j - i) / self.fps
        n = max(2, round((j - i + 1) / self.fps / STEP_S))
        at, f = i - 1 + np.arange(n + 1) * (j - i + 1) / n, np.arange(i, j)
        a, b = x[i - 1], x[j]
        like = [self.likelihood(slot, int(round(k))) for k in at[1:-1]]
        every = lambda z: np.c_[np.interp(f, at, z[:, 0]), np.interp(f, at, z[:, 1])]
        w = float(np.clip((BLEND_S[1] - t) / (BLEND_S[1] - BLEND_S[0]), 0, 1))
        if w > 0:
            change = self.mean_path(a, b, like) - w * self.mean_path(a, b, [np.ones((self.nx, self.ny))] * (n - 1))
            for p in (every(change) + w * x[i:j, :2], x[i:j, :2])[:2 if w >= 0.5 else 1]:      # through a hub? the smoother's path if the gap is short and that one is clear
                if not self.solid(p).any():
                    return p
        return every(self.one_way(a, b, like))


def camera_away(frames, with_boxes, other=()) -> np.ndarray:
    """Per frame: was another camera on the air (`other`: those frames), or did the finder find nothing at all for AWAY_FRAMES pictures or more on end?"""
    none = ~np.isin(frames, list(with_boxes))
    out = np.isin(frames, list(other))
    c = np.flatnonzero(np.diff(np.r_[0, none.astype(int), 0]))
    for i, j in zip(c[::2], c[1::2]):
        out[i:j] |= j - i >= AWAY_FRAMES
    return out


def fill(X: dict, seen: dict, boxes: dict, to_image, fps: float, away=None) -> dict:
    """Changes the unseen frames of X in place (place and speed). Returns what was done, for the report."""
    F = Filler({s: x.copy() for s, x in X.items()}, seen, boxes, to_image, fps, away)
    log: dict = {"gaps": 0, "frames": 0, "frames_in_hub": 0}
    for s in F.X:
        for i, j in gaps(seen[s], int(MIN_GAP_S * fps)):
            p = F.path(s, i, j)
            X[s][i:j, :2] = p
            X[s][i:j, 2:] = np.gradient(np.r_[F.X[s][i - 1:i, :2], p, F.X[s][j:j + 1, :2]], axis=0)[1:-1] * fps
            log["gaps"] += 1
            log["frames"] += j - i
            log["frames_in_hub"] += int(F.solid(p).sum())
    return log
