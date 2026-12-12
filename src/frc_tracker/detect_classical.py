"""Classical bumper-colour detector (bootstrap / fallback).

Per frame: foreground = |frame - temporal-median background| ; saturated red / blue pixels that
are also foreground form bumper blobs; blobs of one colour are merged into robots using an
expected-robot-width model that grows with image y (perspective); the robot box is extended
upward over foreground pixels above the bumper.
"""
from __future__ import annotations

import cv2
import numpy as np

# Field-floor polygon for the qm31 camera (full-frame px). Bumper points must lie inside.
FIELD_POLY = np.array([(150, 232), (1770, 232), (1920, 420), (1920, 500), (0, 500), (0, 400)],
                      np.int32)

P = dict(
    fg_thr=32,
    red_s=110, red_v=55, red_h_lo=7, red_h_hi=168,
    blue_s=100, blue_v=40, blue_h=(98, 128),
    min_area_frac=0.012,   # blob area / w(y)^2
    merge_gap_frac=0.45,   # merge same-colour blobs closer than this * w(y)
    min_width_frac=0.22,
    max_h_over_w=1.4,
)


def width_at(y):
    """Expected robot width in px at bumper image row y (rough perspective model)."""
    return 70.0 + np.clip(y - 240, 0, None) * 0.28


def field_mask(shape):
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(m, [FIELD_POLY], 1)
    return m.astype(bool)


class ClassicalDetector:
    def __init__(self, bg: np.ndarray, params: dict | None = None):
        self.p = dict(P, **(params or {}))
        self.bg = cv2.GaussianBlur(bg, (5, 5), 0).astype(np.int16)
        self.field = field_mask(bg.shape)

    def masks(self, img):
        p = self.p
        bl = cv2.GaussianBlur(img, (5, 5), 0)
        diff = np.abs(bl.astype(np.int16) - self.bg).max(axis=2)
        fg = diff > p["fg_thr"]
        hsv = cv2.cvtColor(bl, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        red = ((H <= p["red_h_lo"]) | (H >= p["red_h_hi"])) & (S >= p["red_s"]) & (V >= p["red_v"])
        blue = (H >= p["blue_h"][0]) & (H <= p["blue_h"][1]) & (S >= p["blue_s"]) & (V >= p["blue_v"])
        return fg, red & fg, blue & fg

    def detect(self, img):
        """img: field-view BGR (540 x 1920). Returns list of dicts."""
        p = self.p
        fg, red, blue = self.masks(img)
        out = []
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 5))
        fgc = cv2.morphologyEx(fg.astype(np.uint8), cv2.MORPH_CLOSE, k)
        for name, m in (("red", red), ("blue", blue)):
            m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
            n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
            blobs = []
            for i in range(1, n):
                x, y, w, h, a = st[i]
                yb = y + h
                W = width_at(yb)
                if a < p["min_area_frac"] * W * W * 0.25:
                    continue
                blobs.append([x, y, x + w, y + h, a])
            # merge blobs into robots
            blobs.sort(key=lambda b: -b[4])
            groups = []
            for b in blobs:
                W = width_at(b[3])
                g_hit = None
                for g in groups:
                    gx0, gy0, gx1, gy1 = g["box"]
                    dx = max(0, max(gx0, b[0]) - min(gx1, b[2]))
                    dy = max(0, max(gy0, b[1]) - min(gy1, b[3]))
                    nx0, nx1 = min(gx0, b[0]), max(gx1, b[2])
                    if dx < p["merge_gap_frac"] * W and dy < p["merge_gap_frac"] * W * 0.6 \
                            and (nx1 - nx0) < 1.25 * width_at(max(gy1, b[3])):
                        g_hit = g
                        break
                if g_hit is None:
                    groups.append({"box": list(b[:4]), "area": b[4]})
                else:
                    gb = g_hit["box"]
                    g_hit["box"] = [min(gb[0], b[0]), min(gb[1], b[1]), max(gb[2], b[2]), max(gb[3], b[3])]
                    g_hit["area"] += b[4]
            for g in groups:
                x0, y0, x1, y1 = g["box"]
                W = width_at(y1)
                bw = x1 - x0
                if bw < p["min_width_frac"] * W:
                    continue
                if (y1 - y0) > p["max_h_over_w"] * max(bw, 0.5 * W):
                    continue  # tall thin red/blue thing: person, ladder
                bx = 0.5 * (x0 + x1)
                by = y1 - 0.3 * max(bw, 0.6 * W)
                by = max(by, 0.5 * (y0 + y1))
                if not self.field[int(np.clip(y1 - 2, 0, 539)), int(np.clip(bx, 0, 1919))]:
                    continue
                # extend box up over foreground
                cx0, cx1 = int(max(0, x0)), int(min(1920, x1))
                top = int(max(0, y1 - 1.3 * W))
                col = fgc[top:int(y1), cx0:cx1].mean(axis=1) if cx1 > cx0 else np.zeros(1)
                rows = np.where(col > 0.25)[0]
                ry0 = top + rows[0] if len(rows) else y0
                ry0 = min(ry0, y0)
                fill = g["area"] / max(1, bw * (y1 - y0))
                conf = float(np.clip(0.25 + 0.5 * min(1, bw / W) + 0.25 * min(1, g["area"] / (0.08 * W * W)), 0, 1))
                out.append(dict(x0=float(x0 - 3), y0=float(ry0), x1=float(x1 + 3), y1=float(y1 + 2),
                                alliance=name, conf=conf, bx=float(bx), by=float(by)))
        return out
