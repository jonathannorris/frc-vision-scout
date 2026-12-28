"""Placing the two side views of the Houston and California layout ("cmp2026", experiment 97, 22 Dec 2026).

The layout's two side views are the same cameras, with the same lens, as Ontario's alliance cameras: each view is the
960 x 540 picture of the split layout cut to the 328 rows below the stone strip, so the picture's centre lies near row
1002 of the frame and the lower third of the picture is missing. Measured on 78 steady stretches of Central Valley:
with that lens every one fits its AprilTags within 0.8 px. Two things differ from Ontario:

  * the cameras are moved between matches and, in about one match in three, during a match. So the tags are read on
    many frames, a match is cut into stretches in which the tags stand still (`stretches`), and every stretch gets a
    camera of its own (`solve`). Frames outside a placed stretch give nothing: no reads, no positions;
  * the crowd sits right behind the field wall and the detectors box it. With a placed camera a box is kept only when
    it can be a robot (`robot_like`): its bumper point meets the floor inside the field, and its width is that of a
    robot at that distance.

A stretch's camera is used under a view name of its own ("blue", then "blue2", "blue3" ... in time order), so everything
that ties a box to a camera by its view name keeps working (views, track_views, identity_endview).

FRC_SIDE_VIEWS: on (default) | off (the views of this layout are not read, as before experiment 97).
"""
from __future__ import annotations

import os
from typing import NamedTuple

import numpy as np

ENV = "FRC_SIDE_VIEWS"
LAYOUT = "cmp2026"
RECTS = {"blue": (0, 752, 935, 1080), "red": (990, 752, 1920, 1080)}   # x0, y0, x1, y1 in the frame
HALF = {"blue": 480.0, "red": 1440.0}   # centre column of each 960-px half of the frame
CENTRE_ROW = 1002.0
FOCAL, K1, K2 = 680.0, -0.364, 0.094    # view_camera_library.json's cameras, the same lens
SIGMA_F, SIGMA_K, SIGMA_C = 8.0, 0.004, 6.0   # chosen on 234 scanned views, before any whole match was run
TAG_STEP_S = 1.5                     # seconds between frames whose tags are read
MOVED_PX = 2.5                       # a stretch ends when its tags move by more than this
MIN_READS = 3                        # frames of a stretch that read a tag
MAX_RMS_PX, MAX_WORST_PX = 1.5, 3.5
ROBOT_W_M = 0.87                     # as track_views.SEEN2_W_M
SIZE_MIN, SIZE_MAX = 0.55, 1.75      # box width / the width of a robot at that distance
WALL_M = 0.35                        # a bumper point may lie this far outside the walls (fit and key point error)


class Place(NamedTuple):
    """The views' places in the canonical frame (layout.normalise with side_views)."""
    rects: dict                # {"blue" / "red": x0, y0, x1, y1}
    half: dict                 # {...: centre column of its half of the frame}
    centre: dict               # {...: centre row of its picture}
    band: tuple                # rows given to the detector
    name_box: bool             # the event's name lies over the views
    left: str                  # whose view is the left one


USUAL = Place(RECTS, HALF, dict.fromkeys(RECTS, CENTRE_ROW), (704, 1080), True, "blue")


def place_of(spec) -> Place | None:
    """Where a layout (layout.Spec) draws its side views; None when it has none that can be read. Another layout's views have the usual lens, columns and size,
    at rows of their own (layout.SidePlace)."""
    from .layout import USUAL_SIDE_PLACE, side_band, side_place, side_shift

    pl = side_place(spec)
    if pl is None or pl == USUAL_SIDE_PLACE and not spec.field_rows:
        return None if pl is None else USUAL
    dy, (a, b) = side_shift(pl), side_band(spec, pl)
    names = ("red", "blue") if pl.swap else ("blue", "red")
    boxes = {n: (RECTS[k][0], pl.top + dy, RECTS[k][2], pl.bottom + dy) for n, k in zip(names, ("blue", "red"))}
    return Place({v: boxes[v] for v in RECTS}, {n: HALF[k] for n, k in zip(names, ("blue", "red"))}, {"blue": float(pl.blue + dy), "red": float(pl.red + dy)}, (a + dy, b + dy), pl.name_box, names[0])


def enabled() -> bool:
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "1", "on", "true", "yes"):
        return True
    if v in ("0", "off", "false", "no"):
        return False
    raise ValueError(f"{ENV}={v!r}: use on or off")


def base(view: str) -> str:
    """"blue2" -> "blue"."""
    return view.rstrip("0123456789")


# ------------------------------------------------------------------------------------------------ tags
def _detector():
    import cv2

    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), p)


def read_tags(pic: np.ndarray, det=None) -> dict[int, np.ndarray]:
    """{tag: corners tl, tr, br, bl in view pixels} of one view picture: the picture at twice its size, and when that
    reads fewer than four tags also its darkened copy (view_tags.GAMMA)."""
    import cv2

    from .field_landmarks import named_corners
    from .view_tags import GAMMA

    det = det or _detector()
    big = cv2.resize(cv2.cvtColor(pic, cv2.COLOR_BGR2GRAY), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    out: dict = {}
    for g in (1.0, GAMMA):
        if len(out) >= 4:
            break
        im = big if g == 1.0 else cv2.LUT(big, (255 * (np.arange(256) / 255) ** g + 0.5).astype(np.uint8))
        c, ids, _ = det.detectMarkers(im)
        for t, q in zip([] if ids is None else ids.ravel(), c):
            out.setdefault(int(t), named_corners((q[0].astype(float) + 0.5) / 2 - 0.5))
    return out


def read_tags_tolerant(pic: np.ndarray) -> dict[int, np.ndarray]:
    """read_tags for blurred or glaring tags: three darkenings, two enlargements, and the tag code's own error correction
    used in full. Only field tags count. A misread is caught later: it has to stand still in MIN_READS frames and fit the
    other tags' camera, and a camera made this way is used only when robots agree with the field camera (view_tags.settle)."""
    import cv2

    from . import field_geometry as G
    from .field_landmarks import named_corners

    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    p.errorCorrectionRate, p.maxErroneousBitsInBorderRate = 1.0, 0.6
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), p)
    g0 = cv2.cvtColor(pic, cv2.COLOR_BGR2GRAY)
    seen: dict = {}
    for s in (2, 3):
        big = cv2.resize(g0, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        for g in (1.0, 2.0, 3.0):
            c, ids, _ = det.detectMarkers(cv2.LUT(big, (255 * (np.arange(256) / 255) ** g + 0.5).astype(np.uint8)))
            for t, q in zip([] if ids is None else ids.ravel(), c):
                if int(t) in G.TAGS:
                    seen.setdefault(int(t), []).append(named_corners((q[0].astype(float) + 0.5) / s - 0.5))
    return {t: np.median(q, axis=0) for t, q in seen.items()}


def stretches(reads: list[tuple[int, dict]]) -> list[dict]:
    """The parts of a match in which a view stands still. reads: (frame, read_tags' output) in time order. A frame
    joins the running stretch when the tags they share have not moved (median corner move <= MOVED_PX against the
    stretch's own median); a frame without a tag decides nothing. A frame that shares no tag with a stretch starts a
    new one. Returns [{"f0", "f1" (first and last frame that belongs to it), "n", "quads": {tag: median corners}}],
    only stretches with MIN_READS frames."""
    out, cur = [], None
    for f, tags in reads:
        if not tags:
            continue
        if cur is not None:
            shared = [t for t in tags if t in cur["q"]]
            moved = [float(np.linalg.norm(tags[t] - np.median(cur["q"][t][-9:], axis=0), axis=1).mean()) for t in shared]
            if not shared or np.median(moved) > MOVED_PX:
                cur = None
        if cur is None:
            cur = {"f0": int(f), "f1": int(f), "n": 0, "q": {}}
            out.append(cur)
        cur["f1"], cur["n"] = int(f), cur["n"] + 1
        for t, q in tags.items():
            cur["q"].setdefault(t, []).append(q)
    return [{"f0": s["f0"], "f1": s["f1"], "n": s["n"],
             "quads": {t: np.median(q, axis=0) for t, q in sorted(s["q"].items()) if len(q) >= MIN_READS}}
            for s in out if s["n"] >= MIN_READS]


# ------------------------------------------------------------------------------------------------ camera
def _project(p: np.ndarray, X: np.ndarray) -> np.ndarray:
    import cv2

    K = np.array([[p[0], 0, p[1]], [0, p[0], p[2]], [0, 0, 1.0]])
    return cv2.projectPoints(X, p[5:8], p[8:11], K, np.array([p[3], p[4], 0, 0, 0.0]))[0].reshape(-1, 2)


def rect(name: str, at: Place = USUAL) -> tuple[int, int, int, int]:
    return at.rects[base(name)]


def solve(quads: dict[int, np.ndarray], view: str, at: Place = USUAL) -> dict:
    """Camera of one stretch from its tags (view pixels), the lens held near the known one: a dict shaped like
    views.fit_view's, "ok" False with the reason when it cannot be trusted."""
    import cv2
    from scipy.optimize import least_squares

    from . import field_geometry as G
    from .view_tags import object_points
    from .views import distortion_ok, sanity

    x0, y0, x1, y1 = at.rects[view]
    quads = {int(t): np.asarray(q, float) for t, q in quads.items() if int(t) in G.TAGS}
    if len(quads) < 2:
        return {"ok": False, "why": f"{len(quads)} tags", "tags": sorted(quads)}
    prior = np.array([FOCAL, at.half[view] - x0, at.centre[view] - y0, K1, K2])
    sigma = np.array([SIGMA_F, SIGMA_C, SIGMA_C, SIGMA_K, SIGMA_K])

    def fit(q):
        X = np.concatenate([object_points(t) for t in q])
        U = np.concatenate(list(q.values()))
        K = np.array([[prior[0], 0, prior[1]], [0, prior[0], prior[2]], [0, 0, 1.0]])
        un = cv2.undistortPoints(U.reshape(-1, 1, 2), K, np.array([K1, K2, 0, 0, 0.0]), P=K).reshape(-1, 2)
        best = None
        try:
            _, rvs, tvs, _ = cv2.solvePnPGeneric(X, un, K, None, flags=cv2.SOLVEPNP_SQPNP)
        except cv2.error:
            return None
        for rv, tv in zip(rvs, tvs):
            s = least_squares(lambda p: np.r_[(_project(p, X) - U).ravel(), (p[:5] - prior) / sigma],
                              np.r_[prior, rv.ravel(), tv.ravel()], x_scale=np.r_[50, 50, 50, .1, .1, .2, .2, .2, 1, 1, 1],
                              loss="huber", f_scale=3.0, max_nfev=100)
            if np.isfinite(s.cost) and (best is None or s.cost < best.cost):
                best = s
        return None if best is None else best.x

    def errors(p, q):
        return {t: np.linalg.norm(_project(p, object_points(t)) - u, axis=1) for t, u in q.items()}

    left = None
    p = fit(quads)
    if p is not None and len(quads) >= 4:   # one misread or moved tag may be left out
        e = errors(p, quads)
        bad = max(e, key=lambda t: e[t].max())
        if e[bad].max() > MAX_WORST_PX:
            q2 = {t: q for t, q in quads.items() if t != bad}
            p2 = fit(q2)
            if p2 is not None and max(x.max() for x in errors(p2, q2).values()) <= MAX_WORST_PX:
                p, quads, left = p2, q2, bad
    if p is None:
        return {"ok": False, "why": "no fit", "tags": sorted(quads)}
    e = np.concatenate(list(errors(p, quads).values()))
    rms, worst = float(np.sqrt((e ** 2).mean())), float(e.max())
    R, _ = cv2.Rodrigues(p[5:8])
    cam = (-R.T @ p[8:11]).ravel()
    K = [[float(p[0]), 0.0, float(p[1])], [0.0, float(p[0]), float(p[2])], [0.0, 0.0, 1.0]]
    dist = [float(p[3]), float(p[4]), 0.0, 0.0, 0.0]
    why = sanity(cam, float(p[0]), rms)
    if why is None and (rms > MAX_RMS_PX or worst > MAX_WORST_PX):
        why = f"tags off their place: rms {rms:.2f} px, worst corner {worst:.2f} px"
    dist_ok = distortion_ok(K, dist, (x1 - x0, y1 - y0))
    if why is None and not dist_ok:
        why = "lens folds inside the view"
    return {"ok": why is None, **({"why": why} if why else {}), "rms_px": round(rms, 2), "worst_tag_px": round(worst, 2),
            "K": K, "dist": dist, "rvec": p[5:8].tolist(), "tvec": p[8:11].tolist(), "camera_xyz_m": cam.round(2).tolist(),
            "focal_px": round(float(p[0]), 1), "pp": [round(float(p[1]), 1), round(float(p[2]), 1)],
            "tags": sorted(quads), "n_points": 4 * len(quads), "free_pp": True, "dist_mode": "known_lens",
            "dist_ok": dist_ok, "method": "known_lens" if len(quads) >= 3 else "two_tags", **({"tag_left_out": left} if left is not None else {})}


class TagReader:
    """Reads the tags of both views on the frames given to it, two pictures at a time in threads."""

    def __init__(self, at: Place = USUAL):
        from concurrent.futures import ThreadPoolExecutor

        self.at = at
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.strips: list = []
        self.jobs: dict = {v: [] for v in RECTS}

    def add(self, i: int, frame: np.ndarray) -> None:
        from .layout import BANNER_ROWS

        if not len(self.jobs["blue"]) % 6:
            self.strips.append(frame[BANNER_ROWS[0]:BANNER_ROWS[1]].copy())
        for v, (x0, y0, x1, y1) in self.at.rects.items():
            self.jobs[v].append((int(i), self.pool.submit(self._read, frame[y0:y1, x0:x1].copy())))

    @staticmethod
    def _read(pic) -> tuple[dict, dict | None]:
        """(read_tags, read_tags_tolerant when that found fewer than two tags)"""
        tags = read_tags(pic)
        return tags, (read_tags_tolerant(pic) if len(tags) < 2 else None)

    def banner(self) -> tuple[int, int, int, int] | None:
        """The box with the event's name; None in a layout that draws none over the views."""
        from .layout import SIDE_VIEW_BANNER, side_views_banner

        if not self.at.name_box:
            return None
        return side_views_banner(self.strips) or SIDE_VIEW_BANNER

    def reads(self) -> dict:
        """{view: [(frame, tags)]} for `place`; the tolerant readings are kept in self.tolerant."""
        got = {v: [(i, *j.result()) for i, j in sorted(js, key=lambda a: a[0])] for v, js in self.jobs.items()}
        self.pool.shutdown()
        self.tolerant = {v: [(i, {**(t2 or {}), **t}) for i, t, t2 in g] for v, g in got.items()}
        return {v: [(i, t) for i, t, _ in g] for v, g in got.items()}

    def cameras(self) -> dict[str, dict]:
        return place(self.reads(), self.tolerant, self.at)


def tag_frames(lo: int, hi: int, fps: float) -> list[int]:
    return list(range(int(lo), int(hi) + 1, max(1, int(round(TAG_STEP_S * fps)))))


def place(reads: dict[str, list], tolerant: dict[str, list] | None = None, at: Place = USUAL) -> dict[str, dict]:
    """Cameras of a match: {name: camera with "f0", "f1" and "rect"}, one per steady stretch that could be placed. A
    view with none is tried again with its tolerant readings (method "tolerant"); one that still has none keeps one entry
    with "ok" False and the reason."""
    out: dict = {}
    for v in at.rects:
        n, bad = 0, None
        for r in (reads, tolerant or {}):
            for s in stretches(r.get(v, [])):
                c = {**solve(s["quads"], v, at), "f0": s["f0"], "f1": s["f1"], "tag_frames": s["n"], "rect": list(at.rects[v])}
                if r is not reads:
                    c["method"] = "tolerant"
                if c["ok"]:
                    n += 1
                    out[v if n == 1 else f"{v}{n}"] = c
                elif bad is None or c["tag_frames"] > bad["tag_frames"]:
                    bad = c
            if n:
                break
        if not n:
            out[v] = bad or {"ok": False, "why": "no steady stretch with readable tags", "tags": [], "rect": list(at.rects[v])}
    return out


def names_at(frames, views, cams: dict) -> np.ndarray:
    """The camera name of each (frame, "red" / "blue"), "" where the view was not placed at that moment."""
    frames, views = np.asarray(frames, int), np.asarray(views, object)
    out = np.full(len(frames), "", object)
    for name, c in cams.items():
        if c.get("ok"):
            out[(views == base(name)) & (frames >= c["f0"]) & (frames <= c["f1"])] = name
    return out


def robot_like(c: dict, box: np.ndarray, bpt: np.ndarray) -> np.ndarray:
    """Which boxes (n, 4; frame pixels) with bumper points bpt (n, 2) can be a robot on the field under camera c."""
    from . import field_geometry as G
    from . import views

    if not len(box):
        return np.zeros(0, bool)
    x0, y0 = c["rect"][:2]
    xy = views.to_field(c, np.asarray(bpt, float) - [x0, y0], 0.10)
    r = np.hypot(*(xy - views.camera_xy(c)).T)
    with np.errstate(invalid="ignore"):
        k = (box[:, 2] - box[:, 0]) * r / (c["K"][0][0] * ROBOT_W_M)
        return (np.isfinite(xy).all(1) & (xy[:, 0] > -WALL_M) & (xy[:, 0] < G.FIELD_LENGTH + WALL_M)
                & (xy[:, 1] > -WALL_M) & (xy[:, 1] < G.FIELD_WIDTH + WALL_M) & (k > SIZE_MIN) & (k < SIZE_MAX))


def sift(d, cams: dict):
    """(rows kept, their camera names) of view boxes d (frame, view, x0, y0, x1, y1, bx, by): the view was placed at that
    moment and the box can be a robot."""
    name = names_at(d["frame"], d["view"], cams)
    keep = np.zeros(len(d), bool)
    box, bpt = d[["x0", "y0", "x1", "y1"]].to_numpy(float), d[["bx", "by"]].to_numpy(float)
    for n in set(name) - {""}:
        m = name == n
        keep[m] = robot_like(cams[n], box[m], bpt[m])
    return keep, name
