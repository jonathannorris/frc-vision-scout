"""The white plates of the AprilTags on the two alliance walls, found in the match's usual picture without reading the tag.

Why: these tags are the only fixed points at the left and right edge of the picture, where a wrong lens shows first, and
in most broadcasts they are too small to be read. The plate is a white square with a dark middle and stands at a known
place, so its middle can still be measured: 0.1 to 0.5 px from the middle of the read tag where both exist (26 Dec
2026). The tags hang in pairs; a pair counts only when its two plates lie as far apart as the camera says."""
from __future__ import annotations

import itertools

import cv2
import numpy as np

from . import field_geometry as G

PAIRS = ((13, 14), (15, 16), (29, 30), (31, 32))
RADIUS_PX = 60          # how far from the camera's own place a plate is looked for
THRESHOLDS = (90, 105, 120, 135, 150, 170, 190, 210)   # brightness: dim halls and bright ones
AREA_PX = (90, 2500)    # of the plate in the 1920 px wide picture
SPREAD_PX = 2.5         # a middle that moves more than this over the thresholds is not one plate


def _blobs(im: np.ndarray, x: float, y: float, r: float) -> list[tuple[float, float, float]]:
    x0, y0 = int(max(0, x - r)), int(max(0, y - r))
    q = im[y0:int(max(0, y + r)), x0:int(max(0, x + r))]
    if min(q.shape[:2]) < 20:
        return []
    q = cv2.resize(q, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    grey, sat = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), cv2.cvtColor(q, cv2.COLOR_BGR2HSV)[..., 1]
    out = []
    for th in THRESHOLDS:
        b = ((grey > th) & (sat < 100)).astype(np.uint8)
        contours, tree = cv2.findContours(b, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        for i, c in enumerate(contours):
            if tree[0][i][3] != -1 or len(c) < 20:
                continue
            hull = cv2.convexHull(c)
            area, (bx, by, bw, bh) = cv2.contourArea(hull) / 16, cv2.boundingRect(hull)
            cut = bx <= 1 or by <= 1 or bx + bw >= b.shape[1] - 1 or by + bh >= b.shape[0] - 1
            if cut or not AREA_PX[0] < area < AREA_PX[1] or not 0.8 < bh / bw < 3.2:
                continue
            box = cv2.minAreaRect(hull)[1]
            mask = np.zeros_like(b)
            cv2.drawContours(mask, [hull], -1, 1, -1)
            m = cv2.moments(hull)
            cx, cy, w = m["m10"] / m["m00"], m["m01"] / m["m00"], max(3, bw // 6)
            dark = grey[int(cy) - w:int(cy) + w, int(cx) - w:int(cx) + w].mean() < th
            if dark and area * 16 / max(1.0, box[0] * box[1]) > 0.7 and 0.35 < b[mask > 0].mean() < 0.95:
                out.append((cx / 4 - 0.375 + x0, cy / 4 - 0.375 + y0, area))
    return out


def _plates(blobs, tol: float = 1.5) -> list[tuple[float, float, float, int, float]]:
    """(u, v, area, number of thresholds, spread) of the blobs that are one plate at several thresholds."""
    groups: list[list] = []
    for b in blobs:
        for g in groups:
            if np.hypot(g[-1][0] - b[0], g[-1][1] - b[1]) < tol:
                g.append(b)
                break
        else:
            groups.append([b])
    return [(*(float(v) for v in np.median(g, axis=0)), len(g), float(np.ptp([b[0] for b in g]) + np.ptp([b[1] for b in g])))
            for g in groups]


def find(im: np.ndarray, cam, radius: float = RADIUS_PX) -> dict[int, tuple[float, float]]:
    """{tag: (u, v)}: the middles of the wall tags' plates in the usual picture `im` (BGR, the field view)."""
    out: dict[int, tuple[float, float]] = {}
    h, w = im.shape[:2]
    for a, b in PAIRS:
        p = cam.project(np.array([G.tag_corners(a)["c"], G.tag_corners(b)["c"]]))
        if not np.isfinite(p).all() or (p[:, 0] < -radius).any() or (p[:, 0] > w + radius).any() or \
                (p[:, 1] < 0).any() or (p[:, 1] > h).any():
            continue
        d, best = p[1] - p[0], None
        for i, j in itertools.product(_plates(_blobs(im, *p[0], radius)), _plates(_blobs(im, *p[1], radius))):
            off = np.hypot(*(np.array(j[:2]) - i[:2] - d))
            if off > max(2.5, 0.2 * np.hypot(*d)) or not 0.6 < i[2] / j[2] < 1.67 or max(i[4], j[4]) > SPREAD_PX:
                continue
            away = np.hypot(*((np.array(i[:2]) + j[:2] - p[0] - p[1]) / 2))
            score = off + 0.06 * away - 0.3 * min(i[3], j[3], 4)
            if best is None or score < best[0]:
                best = (score, i, j)
        if best:
            out[a], out[b] = best[1][:2], best[2][:2]
    return out


def misses(im: np.ndarray, cam) -> dict[int, float]:
    """{tag: px} between each plate found and where the camera puts the tag."""
    return {t: round(float(np.hypot(*(np.array(uv) - cam.project(G.tag_corners(t)["c"][None])[0]))), 1)
            for t, uv in find(im, cam).items()}
