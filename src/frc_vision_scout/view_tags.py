"""Placing an alliance-view camera when few of its AprilTags can be read (experiment 92, 22 Dec 2026).

Both places that fit the two alliance views (identity_endview for the bumper reader, views for the tracker) read the
tags on 24 frames of the normal picture and need 3 tags with 3 reads each. When that fails (`place`):

1. Darkened copy (`pooled_tags`): the same frames are read again after a gamma curve (GAMMA) that pulls glare and
   over-bright white back from the tag's black squares. A frame that read a tag in the normal picture is not counted
   again for its darkened copy; a tag that is usable without the copy keeps its corners exactly; otherwise a tag is
   usable when it was read in MIN_READS different frames.
2. Lens of the other events (`soft_fit`): the same camera model stands at every Ontario event (focal, lens and place of
   the well-measured fits in view_camera_library.json agree to a few per cent), so a fit from few tags is held near that
   lens and focal instead of inventing its own (fits from 3-4 tags alone gave folding lenses and focals of 450-860 px).
   The camera's place is never held.
3. Location (`locate`), only when fewer than MIN_TAGS tags are readable but at least one is: the readable tags and that
   lens place the camera roughly; large near tags (hub, trench) that must be in view are then matched with unread dark
   squares found at the same spot in several frames, the camera is fitted again, and so on. No readable tag: refused,
   because the field looks the same from both ends.

4. Overexposed views (`scan_glare`, 2026chcmp's blue view): only when all of that gave no camera. The white of the tags has run over their black squares, in the red channel least; that
   channel, darkened more (GLARE_GAMMA), is read with the tag code's error correction used in full. The reads join the others and steps 2 and 3 are done once more.

5. The event's own camera places (`held_fit`): when even that leaves fewer than three tags. At some events the cameras stand in one place all event and are only turned between matches; the places are
   then written into match.json ("view_places": {"blue": [x, y, z], "red": ...}, the middle of the matches with four tags or more) and one or two tags give the direction. Checked on 20 matches of
   2026chcmp that show four tags and more: floor points move by 0.02-0.18 m (median of a match) with two tags, 0.07-0.28 m with one.

A fit made this way is refused unless every tag lies close to its place (`check`), the camera stands where such cameras
stand, and robots seen by the view and by the field camera agree (`agrees`, called by the users once positions exist).
Library cameras of the match's own event are never used (`library`), so a match cannot help itself through its event.

FRC_VIEWS_TAGS: auto (default) as above; normal = the normal picture only, as before experiment 92.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

import numpy as np

from .seasons import game

ENV = "FRC_VIEWS_TAGS"
GAMMA = 2.0
GLARE_GAMMA = 3.0
SCALES = (2, 3)
MIN_READS, MIN_TAGS = 3, 3
MIN_SQUARE_PX = 5.0
SAME_PX = 2.5                       # squares of different frames are the same one when all corners are this close
LOCATE_MIN_PX, LOCATE_MAX_M = 11.0, 7.0          # located tags: at least this large and at most this far away
LOCATE_TOL_PX = (30.0, 12.0, 5.0, 3.0)           # mean corner distance allowed in successive rounds
LOCATE_WORST_PX = 3.0
MAX_RMS_PX, MAX_WORST_PX = 1.5, 3.5              # check: the tags of an accepted fit
MAX_PLACE_M, MAX_FOCAL_SHARE = 1.0, 0.12         # ... and its camera against the library's
AGREE_RANGE_M, AGREE_PAIR_M = 12.0, 2.0          # agreement with the field camera, as track_views' check of borrowed fits
AGREE_MED_M, AGREE_PAIRED = 0.65, 0.60
KEEP_MED_M, KEEP_PAIRED = 0.05, 0.05
ACROSS_MAX_M = 0.35                              # known_lens cameras (side_views.py): median error across the line of sight
FOLDS = "lens folds inside the view"
CORNERS = ("tl", "tr", "br", "bl")
LIBRARY = Path(__file__).parent / (game.VIEW_CAMERAS or "none")
# a season whose views cannot be measured that well says so beside its cameras: max_rms_px, max_worst_px, min_reads, tags (the only ones used), pp
LIMITS = {k: v for k, v in (json.loads(LIBRARY.read_text()) if LIBRARY.exists() else {}).items() if k != "cameras" and not k.startswith("_")}
SIGMA_PX = 1.0                                   # corner noise of a tag's median corners
SIGMA_F, SIGMA_K1, SIGMA_K2 = 20.0, 0.02, 0.02   # spread allowed around the other events' focal and lens


def enabled() -> bool:
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "auto"):
        return True
    if v == "normal":
        return False
    raise ValueError(f"{ENV}={v!r}: use auto or normal")


# ------------------------------------------------------------------------------------------------ reading
def order(q: np.ndarray) -> np.ndarray:
    """Corners by image position: tl, tr, br, bl. For squares whose code was not read; a decoded tag's corners are named by its pattern
    (field_landmarks.named_corners), which also holds where the tag leans so much that a lower corner stands above an upper one."""
    o = np.argsort(q[:, 1])
    t, b = q[o[:2]], q[o[2:]]
    tl, tr = t[np.argsort(t[:, 0])]
    bl, br = b[np.argsort(b[:, 0])]
    return np.array([tl, tr, br, bl])


def scan(frames, gammas=(1.0, GAMMA), scales=SCALES) -> dict:
    """Every tag read and every unread square of the frames: {"reads": [(frame, gamma, scale, tag, corners)],
    "squares": [(frame, corners)]} in view pixels."""
    import cv2

    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), p)
    lut = {g: (255 * (np.arange(256) / 255) ** g + 0.5).astype(np.uint8) for g in gammas if g != 1.0}
    reads, squares = [], []
    for k, fr in enumerate(frames):
        g0 = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        for s in scales:
            big = cv2.resize(g0, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
            for g in gammas:
                c, ids, rej = det.detectMarkers(cv2.LUT(big, lut[g]) if g in lut else big)
                for i, q in zip([] if ids is None else ids.ravel(), c):
                    reads.append((k, g, s, int(i), (q[0] + 0.5) / s - 0.5))
                for q in rej:
                    q = (q[0] + 0.5) / s - 0.5
                    if min(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[1])) > MIN_SQUARE_PX:
                        squares.append((k, q))
    return {"reads": reads, "squares": squares}


def scan_glare(frames, scales=SCALES) -> dict:
    """scan() for an overexposed view: the red channel, darkened, with a tolerant reader. Only field tags count; a misread has to stand still in MIN_READS frames and fit the other tags' camera like any other."""
    import cv2

    from . import field_geometry as G

    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    p.adaptiveThreshWinSizeMin, p.adaptiveThreshWinSizeMax, p.adaptiveThreshWinSizeStep, p.minMarkerPerimeterRate = 3, 53, 8, 0.01
    p.errorCorrectionRate, p.maxErroneousBitsInBorderRate = 1.0, 0.6
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), p)
    lut = (255 * (np.arange(256) / 255) ** GLARE_GAMMA + 0.5).astype(np.uint8)
    reads, squares = [], []
    for k, fr in enumerate(frames):
        dark = cv2.LUT(fr[:, :, 2], lut)
        for s in scales:
            c, ids, rej = det.detectMarkers(cv2.resize(dark, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC))
            reads += [(k, GLARE_GAMMA, s, int(i), (q[0] + 0.5) / s - 0.5) for i, q in zip([] if ids is None else ids.ravel(), c) if int(i) in G.TAGS]
            squares += [(k, q) for q in ((r[0] + 0.5) / s - 0.5 for r in rej) if min(np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[2] - q[1])) > MIN_SQUARE_PX]
    return {"reads": reads, "squares": squares}


class Picture:
    """One view on one frame, searched for tags at most once, whoever asks first (Search). A search that failed is not tried again: everybody who asks gets its error."""

    def __init__(self, image: np.ndarray):
        self.image, self.lock, self.found = image, threading.Lock(), {}

    def _once(self, what: str, find) -> dict:
        with self.lock:
            if what not in self.found:
                try:
                    self.found[what] = find(), None
                except Exception as e:  # noqa: BLE001 - raised below, each time
                    self.found[what] = None, e
            got, error = self.found[what]
        if error is not None:
            raise error
        return got

    def look(self) -> dict:
        """scan() of this picture; without the darkened copy when only the normal picture counts"""
        return self._once("look", lambda: scan([self.image]) if enabled() else scan([self.image], gammas=(1.0,)))

    def glare(self) -> dict:
        return self._once("glare", lambda: scan_glare([self.image]))


class Search:
    """The pictures of the alliance views a pass over the video keeps for the cameras, and the tags in them. Every picture is searched by a helper thread while the
    pass goes on (parallel.offload "tags"; else when `place` asks). The alliance views and the reader's end views want the same parts of the same frames: given
    the same Search (one_pass.Taps) they share pictures and reads. One for each pass: it knows frames, not matches."""

    def __init__(self):
        from concurrent.futures import ThreadPoolExecutor

        from .parallel import offload

        self.pool, self.pics = ThreadPoolExecutor(1) if offload("tags") else None, {}

    def add(self, i: int, rect: tuple, frame: np.ndarray) -> Picture:
        """The part rect (x0, y0, x1, y1) of frame i."""
        key = (int(i), tuple(rect))
        if key not in self.pics:
            x0, y0, x1, y1 = rect
            self.pics[key] = Picture(frame[y0:y1, x0:x1].copy())
            if self.pool is not None:
                self.pool.submit(self.pics[key].look)      # its error is kept in the picture and raised when place looks
        return self.pics[key]

    def drop(self) -> None:
        """The picture being searched is waited for (one_pass.Behind.drop)."""
        if self.pool is not None:
            self.pool.shutdown(wait=True, cancel_futures=True)


def joined(found: list[dict]) -> dict:
    """scan()'s answer for several pictures from the answers for each."""
    return {"reads": [(k, *r[1:]) for k, f in enumerate(found) for r in f["reads"]], "squares": [(k, q) for k, f in enumerate(found) for _, q in f["squares"]]}


def pooled_tags(reads: list) -> dict[int, dict]:
    """Tags of the normal and the darkened pictures together, shaped like field_landmarks.detect_tags' output.
    n_detections: the normal picture's own reads when they are enough (then the corners are exactly those of the normal
    picture), else the number of different FRAMES that read the tag in either picture."""
    from .field_landmarks import named_corners

    by: dict = {}
    for k, g, _, t, q in reads:
        by.setdefault(t, {}).setdefault(k, {}).setdefault(g, []).append(np.asarray(q, float))
    out = {}
    for t, fr in sorted(by.items()):
        normal = [q for f in fr.values() for q in f.get(1.0, [])]
        if len(normal) >= MIN_READS:
            q, n, how = np.median(normal, axis=0), len(normal), "normal"
        else:
            per = [np.mean(f[1.0] if 1.0 in f else next(iter(f.values())), axis=0) for f in fr.values()]
            q, n, how = np.median(per, axis=0), len(per), "darkened"
        out[t] = dict(zip(CORNERS, named_corners(q).tolist())) | {"n_detections": n, "how": how}
    return out


def usable(tags: dict) -> dict[int, np.ndarray]:
    from . import field_geometry as G

    return {int(i): np.array([t[k] for k in CORNERS], float) for i, t in sorted(tags.items())
            if int(i) in LIMITS.get("tags", G.TAGS) and t["n_detections"] >= LIMITS.get("min_reads", MIN_READS)}


# ------------------------------------------------------------------------------------------------ cameras of other events
def venue(match_or_event: str) -> str:
    """Event code without year and "on"/"sim" (simulated matches); the provincials' fields count as one event."""
    e = re.sub(r"^\d{4}", "", match_or_event.split("_", 1)[0])
    e = re.sub(r"^(sim|on)", "", e)
    return re.sub(r"^cmp\d?$", "cmp", e)


def library(match_id: str) -> list[dict]:
    """Well-measured alliance-view cameras of the OTHER events (split layout, 956 x 540 px views)."""
    own = venue(match_id)
    return [c for c in json.loads(LIBRARY.read_text())["cameras"] if venue(c["event"]) != own]


# ------------------------------------------------------------------------------------------------ fitting
def object_points(tag: int) -> np.ndarray:
    from . import field_geometry as G

    c = G.tag_corners(tag)
    return np.array([c[k] for k in CORNERS], float)


def middle(size) -> tuple[float, float]:
    """Where the lens looks straight ahead, in view pixels: the middle of the view, or the season's "pp" for views that show a part of the camera's picture."""
    return tuple(LIMITS.get("pp") or (size[0] / 2, size[1] / 2))


def _project(p: np.ndarray, X: np.ndarray, size) -> np.ndarray:
    import cv2

    cx, cy = middle(size)
    K = np.array([[p[0], 0, cx], [0, p[0], cy], [0, 0, 1]])
    return cv2.projectPoints(X, p[3:6], p[6:9], K, np.array([p[1], p[2], 0, 0, 0]))[0].reshape(-1, 2)


def soft_fit(quads: dict[int, np.ndarray], lib: list[dict], size=(956, 540), hold: float = 1.0) -> dict | None:
    """Camera from tag corners with focal and lens held softly near the other events' (median of lib), started from
    every library place; None when nothing converges. hold < 1 holds the lens that much more tightly."""
    from scipy.optimize import least_squares

    good = [c for c in lib if c["n_tags"] >= 6] or lib
    f0, k10, k20 = (float(np.median([c[k] for c in good])) for k in ("focal_px", "k1", "k2"))
    X = np.concatenate([object_points(t) for t in quads])
    U = np.concatenate(list(quads.values()))

    def res(p):
        return np.r_[((_project(p, X, size) - U) / SIGMA_PX).ravel(), (p[0] - f0) / SIGMA_F,
                     (p[1] - k10) / (SIGMA_K1 * hold), (p[2] - k20) / (SIGMA_K2 * hold)]

    best = None
    for c in lib:
        p0 = np.r_[f0, k10, k20, c["rvec"], c["tvec"]]
        try:
            s = least_squares(res, p0, x_scale=np.r_[50, 0.1, 0.1, 0.2, 0.2, 0.2, 1, 1, 1], loss="huber", f_scale=3.0,
                              max_nfev=60)
        except ValueError:
            continue
        if np.isfinite(s.cost) and (best is None or s.cost < best.cost - 1e-6):
            best = s
    return None if best is None else as_fit(best.x, quads, size)


PLACE_SIGMA_M = 0.04


def view_places(match_id: str) -> list[list[float]]:
    """match.json "view_places": where the event's alliance cameras stand, all matches (step 5 above). [] when nothing is written there."""
    from .config import load_match_info

    try:
        return [list(map(float, p)) for p in (load_match_info(match_id).get("view_places") or {}).values()]
    except (OSError, ValueError, AttributeError):
        return []


def held_fit(quads: dict[int, np.ndarray], lib: list[dict], places: list, size=(956, 540)) -> dict | None:
    """Camera from one or two tags with its place held at one of `places`, focal and lens near the other events'; the best over places and starting directions."""
    import cv2
    from scipy.optimize import least_squares

    good = [c for c in lib if c["n_tags"] >= 6] or lib
    f0, k10, k20 = (float(np.median([c[k] for c in good])) for k in ("focal_px", "k1", "k2"))
    X, U, best = np.concatenate([object_points(t) for t in quads]), np.concatenate(list(quads.values())), None
    for at in places:
        for c in lib:
            if np.linalg.norm(np.subtract(c["camera_xyz_m"], at)) > 2 * MAX_PLACE_M:
                continue
            R0 = cv2.Rodrigues(np.array(c["rvec"], float))[0]

            def res(p):
                R = cv2.Rodrigues(p[3:6])[0]
                return np.r_[((_project(p, X, size) - U) / SIGMA_PX).ravel(), (p[0] - f0) / SIGMA_F, (p[1] - k10) / SIGMA_K1, (p[2] - k20) / SIGMA_K2,
                             ((-R.T @ p[6:9]).ravel() - at) / PLACE_SIGMA_M]

            try:
                s = least_squares(res, np.r_[f0, k10, k20, c["rvec"], -R0 @ np.array(at, float)], x_scale=np.r_[50, 0.1, 0.1, 0.2, 0.2, 0.2, 1, 1, 1], loss="huber", f_scale=3.0, max_nfev=60)
            except ValueError:
                continue
            if np.isfinite(s.cost) and (best is None or s.cost < best.cost - 1e-6):
                best = s
    return None if best is None else as_fit(best.x, quads, size)


def as_fit(p: np.ndarray, quads: dict, size) -> dict:
    import cv2

    R, _ = cv2.Rodrigues(p[3:6])
    cam = (-R.T @ p[6:9]).ravel()
    e = {t: np.linalg.norm(_project(p, object_points(t), size) - q, axis=1) for t, q in quads.items()}
    rms = float(np.sqrt(np.mean(np.concatenate(list(e.values())) ** 2)))
    return {"rms_px": round(rms, 2), "K": [[float(p[0]), 0.0, middle(size)[0]], [0.0, float(p[0]), middle(size)[1]], [0.0, 0.0, 1.0]],
            "dist": [float(p[1]), float(p[2]), 0.0, 0.0, 0.0], "rvec": p[3:6].tolist(), "tvec": p[6:9].tolist(),
            "camera_xyz_m": cam.round(2).tolist(), "focal_px": round(float(p[0]), 1), "tags": list(quads),
            "n_points": 4 * len(quads), "worst_tag_px": round(float(max(x.max() for x in e.values())), 2)}


# ------------------------------------------------------------------------------------------------ location matching
def steady_squares(squares: list) -> list[np.ndarray]:
    """Unread squares found at the same spot (corners within SAME_PX) in MIN_READS different frames: median corners."""
    cl: list = []
    for k, q in squares:
        q = order(np.asarray(q, float))
        for c in cl:
            if np.abs(c[0] - q).max() < SAME_PX:
                c[1].append(q)
                c[2].add(k)
                c[0] = np.median(c[1][-15:], axis=0)
                break
        else:
            cl.append([q, [q], {k}])
    return [np.median(c[1], axis=0) for c in cl if len(c[2]) >= MIN_READS]


def _sides(q: np.ndarray) -> np.ndarray:
    return np.array([np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3]),
                     np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])]) / 2


def expected(p: np.ndarray, size) -> dict[int, np.ndarray]:
    """Hub and trench tags that face the camera, lie whole inside the view and are at least LOCATE_MIN_PX on both sides."""
    import cv2

    from . import field_geometry as G

    R, _ = cv2.Rodrigues(p[3:6])
    cam = (-R.T @ p[6:9]).ravel()
    out = {}
    for t, (x, y, z, yaw, *_) in G.TAGS.items():
        if z < 0.7:      # outpost and tower tags on the alliance walls: behind or beside these cameras
            continue
        d = cam - [x, y, z]
        a = np.radians(yaw)
        if (d[0] * np.cos(a) + d[1] * np.sin(a)) / np.linalg.norm(d) < 0.17 or np.linalg.norm(d) > LOCATE_MAX_M:
            continue
        X = object_points(t)
        if (R @ X.T + p[6:9].reshape(3, 1))[2].min() < 0.5:
            continue
        q = _project(p, X, size)
        if q.min() < 2 or q[:, 0].max() > size[0] - 3 or q[:, 1].max() > size[1] - 3 or _sides(q).min() < LOCATE_MIN_PX:
            continue
        out[t] = q
    return out


def _vec(fit: dict) -> np.ndarray:
    return np.r_[fit["K"][0][0], fit["dist"][0], fit["dist"][1], fit["rvec"], fit["tvec"]].astype(float)


def locate(quads: dict[int, np.ndarray], squares: list, lib: list[dict], size=(956, 540)) -> dict[int, np.ndarray]:
    """Tags that could not be read, found by their place: {tag: corners}. Needs at least one readable tag."""
    if not quads:
        return {}
    fit = soft_fit(quads, lib, size)
    if fit is None:
        return {}
    cand = steady_squares(squares)
    found: dict = {}
    for tol in LOCATE_TOL_PX:
        pairs = []
        for t, q in expected(_vec(fit), size).items():
            if t in quads:
                continue
            for j, c in enumerate(cand):
                r = _sides(c) / _sides(q)
                e = float(np.linalg.norm(c - q, axis=1).mean())
                if e < tol and 0.8 < r.min() and r.max() < 1.25:
                    pairs.append((e, t, j))
        found, taken = {}, set()
        for e, t, j in sorted(pairs):
            if t not in found and j not in taken:
                found[t] = cand[j]
                taken.add(j)
        nxt = soft_fit({**quads, **found}, lib, size)
        if nxt is None:
            return {}
        fit = nxt
    p = _vec(fit)
    return {t: q for t, q in found.items()
            if np.linalg.norm(_project(p, object_points(t), size) - q, axis=1).max() < LOCATE_WORST_PX}


# ------------------------------------------------------------------------------------------------ checks and the whole step
def check(fit: dict | None, lib: list[dict], size=(956, 540), min_tags: int = MIN_TAGS) -> str | None:
    """None when a fit is believable, else the reason."""
    from .views import distortion_ok

    if fit is None:
        return "no fit"
    if len(fit["tags"]) < min_tags:
        return f"{len(fit['tags'])} tags"
    lim = LIMITS
    if fit["rms_px"] > lim.get("max_rms_px", MAX_RMS_PX) or fit["worst_tag_px"] > lim.get("max_worst_px", MAX_WORST_PX):
        return f"tags off their place: rms {fit['rms_px']} px, worst corner {fit['worst_tag_px']} px"
    d = min(float(np.linalg.norm(np.subtract(fit["camera_xyz_m"], c["camera_xyz_m"]))) for c in lib)
    if d > MAX_PLACE_M:
        return f"camera {d:.1f} m from where these cameras stand"
    f0 = float(np.median([c["focal_px"] for c in lib]))
    if abs(fit["focal_px"] / f0 - 1) > MAX_FOCAL_SHARE:
        return f"focal {fit['focal_px']:.0f} px, other events {f0:.0f}"
    if not distortion_ok(fit["K"], fit["dist"], size):
        return FOLDS
    return None


def fit_quads(quads: dict, lib: list[dict], size) -> tuple[dict | None, str | None]:
    """soft_fit and check. A lens that bends back inside the view is held tightly to the other events' instead. With
    four tags or more, one tag that is off its place (a misread) may be left out."""
    fit = soft_fit(quads, lib, size)
    why = check(fit, lib, size)
    if why == FOLDS:
        fit = soft_fit(quads, lib, size, hold=0.1)
        why = check(fit, lib, size)
    if why and fit is not None and len(quads) > MIN_TAGS:
        p = _vec(fit)
        bad = max(quads, key=lambda t: np.linalg.norm(_project(p, object_points(t), size) - quads[t], axis=1).max())
        again = soft_fit({t: q for t, q in quads.items() if t != bad}, lib, size)
        if check(again, lib, size) is None:
            return {**again, "tag_left_out": bad}, None
    return fit, why


def place(frames, match_id: str, solve, layout: str | None = "split", size=(956, 540)) -> tuple[dict, dict]:
    """Camera of one view from its pose frames (pictures, or a Search's): (fit, tags of the normal picture). solve(tags) is the caller's own
    solver and makes the fit of the normal picture exactly as before experiment 92.
    The returned fit says how it was made: "method" normal (that fit) | tags (3+ tags readable in the normal picture,
    other events' lens) | darkened (at least one tag only readable in the darkened copy) | location (at least one tag
    placed by its position), with "tags_normal", "tags_darkened", "tags_located". A fit that is not "normal" carries
    the usable normal fit, if there is one, as "normal_fit"; `settle` decides between them. If nothing new passes,
    the normal result is returned with "tried"."""
    from .field_landmarks import tags_of

    if not len(frames):
        return solve({}), {}
    pics = [f if isinstance(f, Picture) else Picture(f) for f in frames]
    sc = joined([p.look() for p in pics])
    seen = tags_of([(k, t, q) for k, g, _, t, q in sc["reads"] if g == 1.0], len(pics))      # as detect_tags reads them
    normal = solve(seen)
    if not enabled():
        return normal, seen
    fit = decide(normal, sc["reads"], sc["squares"], match_id, solve, layout, size)
    if not fit.get("ok") and layout == "split" and game.VIEW_CAMERAS is not None:
        gl = joined([p.glare() for p in pics])
        again = decide(normal, sc["reads"] + gl["reads"], sc["squares"] + gl["squares"], match_id, solve, layout, size)
        if again.get("ok"):
            return {**again, "glare": True}, seen
        if places := view_places(match_id):
            quads = usable(pooled_tags(sc["reads"] + gl["reads"]))
            held = held_fit(quads, library(match_id), places, size) if quads else None
            why = check(held, library(match_id), size, min_tags=1)
            if why is None:
                return {"ok": True, **held, "method": "place", "tags_normal": [], "tags_darkened": sorted(quads), "tags_located": [], "pp": list(middle(size)), "free_pp": False,
                        "dist_mode": "other_events", "dist_ok": True, "glare": True}, seen
            fit["tried"] = f"{fit.get('tried', '')}; place: {why}"
    return fit, seen


def decide(normal: dict, reads: list, squares: list, match_id: str, solve, layout, size) -> dict:
    """place without the reading: normal = the normal picture's own fit, reads and squares as scan returns them."""
    tags = pooled_tags(reads)
    quads = usable(tags)
    how = {k: [t for t in quads if tags[t]["how"] == k] for k in ("normal", "darkened")}
    info = {"tags_normal": how["normal"], "tags_darkened": how["darkened"], "tags_located": []}
    if layout != "split" or tuple(size) != (956, 540) or game.VIEW_CAMERAS is None:   # no library for other layouts: the caller's solver, more tags
        if not normal.get("ok") and how["darkened"] and len(quads) >= MIN_TAGS:
            fit = solve({t: tags[t] for t in quads})
            if fit.get("ok") and fit.get("dist_ok", True):
                return {**fit, "method": "darkened", **info}
        return {**normal, "method": "normal"}
    lib = library(match_id)
    if len(quads) >= MIN_TAGS:
        method = "darkened" if how["darkened"] else "tags"
    elif quads:
        method = "location"
        left = list(squares) + [(k, q) for k, _, _, t, q in reads if t not in quads]
        found = locate(quads, left, lib, size)
        info["tags_located"] = sorted(found)
        quads = {**quads, **found}
    else:
        return {**normal, "method": "normal", "tried": "no readable tag"}
    fit, why = fit_quads(quads, lib, size)
    if why:
        return {**normal, "method": "normal", "tried": f"{method}: {why}"}
    out = {"ok": True, **fit, "method": method, **info, "pp": list(middle(size)), "free_pp": False,
           "dist_mode": "other_events", "dist_ok": True}
    if normal.get("ok"):
        out["normal_fit"] = normal
    return out


# ------------------------------------------------------------------------------------------------ against the field camera
def agreement(fit: dict, frames: np.ndarray, uv: np.ndarray, field: dict[int, np.ndarray], offset_m: float = 0.0) -> dict:
    """How well a fit puts the view's robots where the field camera sees robots: every bumper point (view pixels) within
    AGREE_RANGE_M of the view camera, in a frame with field detections, against the nearest of them (field: frame ->
    (n, 2) field positions). n points, paired = share within AGREE_PAIR_M, med_m = median distance of those."""
    from . import views
    from .track import shift_from_camera

    if not len(uv):
        return {"n": 0, "paired": 0.0, "med_m": None}
    xy, cam = views.to_field(fit, uv, 0.10), views.camera_xy(fit)
    near = np.hypot(*(xy - cam).T) <= AGREE_RANGE_M
    if offset_m:
        xy = shift_from_camera(xy, cam, offset_m)
    e = np.array([np.hypot(*(field[int(f)] - p).T).min() for f, p, k in zip(frames, xy, near)
                  if k and int(f) in field and len(field[int(f)])])
    pe = e[e <= AGREE_PAIR_M]
    return {"n": int(len(e)), "paired": round(float(len(pe) / len(e)), 3) if len(e) else 0.0,
            "med_m": round(float(np.median(pe)), 3) if len(pe) else None}


def across(fit: dict, frames: np.ndarray, uv: np.ndarray, field: dict[int, np.ndarray], offset_m: float = 0.0) -> tuple:
    """(n, median error in metres ACROSS the view camera's line of sight) of the view's robots within AGREE_PAIR_M of one
    the field camera sees. Along the line of sight a low camera is a metre off for a few pixels, and a robot that only the
    view sees has no partner; neither says anything against the camera."""
    from . import views
    from .track import shift_from_camera

    if not len(uv):
        return 0, None
    xy, cam = views.to_field(fit, uv, 0.10), views.camera_xy(fit)
    if offset_m:
        xy = shift_from_camera(xy, cam, offset_m)
    out = []
    for f, p in zip(frames, xy):
        q = field.get(int(f))
        if q is None or not len(q) or not np.isfinite(p).all():
            continue
        e = q[int(np.argmin(np.hypot(*(q - p).T)))] - p
        if np.hypot(*e) <= AGREE_PAIR_M:
            u = (p - cam) / max(float(np.hypot(*(p - cam))), 1e-6)
            out.append(abs(float(e[1] * u[0] - e[0] * u[1])))
    return len(out), (round(float(np.median(out)), 3) if out else None)


def settle(fits: dict, points: dict, field: dict, n_min: int, offset_m: float = 0.0) -> dict:
    """The fits a match uses, decided with its own robots. points: view -> (frames, bumper points in view pixels) of
    whole boxes. A fit of the normal picture alone (method "normal", or made before experiment 92) is never touched.
    - With a normal fit to fall back on, that one is used when the new one agrees with the field camera worse than it
      by more than KEEP_MED_M or KEEP_PAIRED.
    - Without one, the new fit is refused when it fails the check borrowed fits have to pass (AGREE_MED_M,
      AGREE_PAIRED), or when it was placed by location and fewer than n_min robots can be compared."""
    out = {}
    for v, c in fits.items():
        if not c or not c.get("ok") or c.get("method", "normal") == "normal":
            out[v] = c
            continue
        fr, uv = points.get(v, (np.zeros(0, int), np.zeros((0, 2))))
        a = agreement(c, fr, uv, field, offset_m)
        c = {**c, "agreement": a}
        if c["method"] == "known_lens":   # cmp2026's side views, placed from three tags or more (side_views.solve)
            n, x = across(c, fr, uv, field, offset_m)
            c["agreement"] = {**a, "n_across": n, "across_m": x}
            if n >= n_min and x > ACROSS_MAX_M:
                c = {**c, "ok": False, "why": "known_lens fit disagrees with the field camera sideways"}
            out[v] = c
            continue
        old = c.pop("normal_fit", None)
        if old is not None:
            b = agreement(old, fr, uv, field, offset_m)
            c["agreement_normal"] = b
            if b["n"] >= n_min and b["med_m"] is not None and (
                    a["med_m"] is None or a["med_m"] > b["med_m"] + KEEP_MED_M or a["paired"] < b["paired"] - KEEP_PAIRED):
                out[v] = {**old, "method": "normal", "tried": f"{c['method']}: agrees worse with the field camera",
                          "agreement": b, "agreement_new": a}
                continue
        elif a["n"] >= n_min and (a["med_m"] is None or a["med_m"] > AGREE_MED_M or a["paired"] < AGREE_PAIRED):
            out[v] = {**c, "ok": False, "why": f"{c['method']} fit disagrees with the field camera"}
            continue
        elif a["n"] < n_min and c["method"] in ("location", "two_tags", "tolerant", "place"):
            out[v] = {**c, "ok": False, "why": f"{c['method'].replace('_', ' ')} fit with only {a['n']} robots to compare"}
            continue
        out[v] = c
    return out
