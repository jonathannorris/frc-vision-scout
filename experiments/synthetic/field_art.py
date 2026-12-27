"""Printed graphics on the field, made from FIRST's own files: the game graphic on the tower wall and on the hub's
side panels, and the sponsor band under each driver station's clear sheet.

FIRST's files are not stored in the repo. The sources are read from the folder FIRST's downloads are kept in (on the
NAS: field_assets_2026 under FRC_SHARE_DIR, or build_job.py --art) and the finished textures go into the job's own tags/ folder under data/work:

    logos/unpacked/Digital RGB/first_age_frc_rebuilt_wordmark_rgb_black.png     the word and "presented by"
        from FIRST's "Game Logos" pack, https://firstfrc.blob.core.windows.net/frc2026/rebuilt-logos.zip
    ../field-images/red-alliance-wall.jpg                                       the block icon and the sponsor band
        from FIRST's field photo album; both are flattened out of the photo

The word is FIRST's file as it is. The block icon is cut from the photo because the field's print shows the block at
a different angle from the one in the logo pack. The panel around them (the aqua field, the dashed border, where the
icon and word sit) is drawn here to the layout measured on FIRST's photos: red-alliance-wall.jpg for the tower
panel, full-field-high4.jpg for the hub's side panel (flattened with its two tags as the ruler; the word came out at
the logo file's own proportions to the millimetre, which is the check on that measurement).

FIRST shows no licence for these files and its brand rules limit how the logos are used: keep the textures
private. Finished videos and their stills show them by the owner's choice (README.md in this folder).
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

import field_model as FM

ASSETS = Path(os.environ.get("FRC_SHARE_DIR") or Path.home() / "nas/Backup") / "FRC Match Tracker Data/field_assets_2026"
PX = 1200.0                                   # texture pixels per metre
AQUA = (205, 193, 116)                        # BGR, the panel colour in FIRST's photo of the red tower wall
BLACK = (12, 12, 12)
# the sponsor band's corners in red-alliance-wall.jpg (6192 x 4128): top-left, top-right, bottom-right, bottom-left
# the tower graphic's outer corners in the same photo, same order
TOWER_CORNERS = [(3574, 510), (4438, 670), (4350, 1671), (3512, 1760)]
BAND_CORNERS = [(543, 1930), (3432, 1675), (3432, 1893), (585, 2285)]


def _rgba(path):
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None or img.shape[2] != 4:
        raise SystemExit(f"cannot read {path} as an image with transparency")
    return img


def _crop(img):
    ys, xs = np.nonzero(img[:, :, 3] > 8)
    return img[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def block_icon(photo: Path):
    """The block mark as it is printed on the field, cut out of FIRST's photo of the red tower wall. (The logo pack's
    own block is drawn at a different angle from the one on the field panels, so it is not used.)"""
    img = cv2.imread(str(photo))
    if img is None:
        raise SystemExit(f"cannot read {photo}")
    w, h = 1100, 1000
    H = cv2.getPerspectiveTransform(np.float32(TOWER_CORNERS), np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    flat = cv2.warpPerspective(img, H, (w, h), flags=cv2.INTER_AREA)[60:600, 290:790]      # the block with aqua all round
    mask = np.zeros((flat.shape[0] + 2, flat.shape[1] + 2), np.uint8)
    for seed in ((2, 2), (flat.shape[1] - 3, 2), (2, flat.shape[0] - 3), (flat.shape[1] - 3, flat.shape[0] - 3)):
        cv2.floodFill(flat.copy(), mask, seed, 0, (7, 7, 7), (7, 7, 7), 4 | (255 << 8) | cv2.FLOODFILL_MASK_ONLY)
    body = (mask[1:-1, 1:-1] == 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(body)
    body = (lab == 1 + int(np.argmax(st[1:, 4]))).astype(np.uint8) * 255
    alpha = cv2.GaussianBlur(body, (0, 0), 0.8)
    # the print is flat colour; a true vertical stretch of the flattened view is undone by the caller's box (height only)
    return _crop(np.dstack([flat, alpha]))


def wordmark(logos: Path):
    return _crop(_rgba(logos / "first_age_frc_rebuilt_wordmark_rgb_black.png"))


def _paste(canvas, rgba, x, y, w):
    """Lay an image with transparency on the canvas, w pixels wide with its top-left corner at (x, y)."""
    h = int(round(rgba.shape[0] * w / rgba.shape[1]))
    r = cv2.resize(rgba, (int(round(w)), h), interpolation=cv2.INTER_AREA)
    x, y = int(round(x)), int(round(y))
    a = r[:, :, 3:4].astype(float) / 255.0
    canvas[y:y + h, x:x + r.shape[1]] = (r[:, :, :3] * a + canvas[y:y + h, x:x + r.shape[1]] * (1 - a)).astype(np.uint8)


def _chamfer(poly, c):
    out = []
    n = len(poly)
    for i in range(n):
        p, a, b = np.array(poly[i], float), np.array(poly[i - 1], float), np.array(poly[(i + 1) % n], float)
        out += [p + (a - p) / np.linalg.norm(a - p) * c, p + (b - p) / np.linalg.norm(b - p) * c]
    return np.array(out)


def _dashed(canvas, poly, color, t, dash, gap, cut):
    """A dashed line along a closed outline, with the corners cut off, as on the printed panels."""
    n = len(poly)
    for i in range(n):
        a, b, p = np.array(poly[i], float), np.array(poly[(i + 1) % n], float), np.array(poly[i - 1], float)
        d, dp = (b - a) / np.linalg.norm(b - a), (a - p) / np.linalg.norm(a - p)
        corner = np.int32([a - dp * cut * 1.6, a - dp * cut, a + d * cut, a + d * cut * 1.6]).reshape(-1, 1, 2)
        cv2.polylines(canvas, [corner], False, color, t, cv2.LINE_AA)
        s0, s1 = cut * 1.6 + gap, np.linalg.norm(b - a) - cut * 1.6 - gap
        k = max(int(round((s1 - s0 + gap) / (dash + gap))), 1)
        step = (s1 - s0 + gap) / k
        for j in range(k):
            q0, q1 = a + d * (s0 + j * step), a + d * (s0 + j * step + step - gap)
            cv2.line(canvas, tuple(np.int32(q0)), tuple(np.int32(q1)), color, t, cv2.LINE_AA)


def _panel(size, border, fill, icon, icon_box, word, word_box):
    """size (w, h) m; border and fill: outlines in metres from the top-left; icon_box (cx, cy, h): centre and height;
    word_box (x, y, w): top-left corner and width of the word. Returns the texture, BGR."""
    canvas = np.full((int(round(size[1] * PX)), int(round(size[0] * PX)), 3), BLACK, np.uint8)
    px = lambda pts: [(x * PX, y * PX) for x, y in pts]                              # noqa: E731
    _dashed(canvas, px(border), AQUA, int(0.010 * PX), 0.066 * PX, 0.015 * PX, 0.018 * PX)
    cv2.fillPoly(canvas, [np.int32(_chamfer(px(fill), 0.010 * PX))], AQUA, cv2.LINE_AA)
    cx, cy, h = icon_box
    w = h * icon.shape[1] / icon.shape[0]
    _paste(canvas, icon, (cx - w / 2) * PX, (cy - h / 2) * PX, w * PX)
    _paste(canvas, word, word_box[0] * PX, word_box[1] * PX, word_box[2] * PX)
    return canvas


def tower_texture(icon, word):
    w, h = FM.TOWER_ART[:2]
    b, f = 0.008, 0.034                                       # the dashed line and the aqua field, in from the edge
    rect = lambda m: [(m, m), (w - m, m), (w - m, h - m), (m, h - m)]                # noqa: E731
    fw, fh = w - 2 * f, h - 2 * f
    return _panel((w, h), rect(b), rect(f), icon, (w / 2, f + 0.31 * fh, 0.49 * fh),
                  word, (f + 0.177 * fw, f + 0.585 * fh, 0.654 * fw))


def hub_texture(icon, word):
    u0, u1, z0, z1 = FM.HUB_ART                               # along the panel from its left edge, and height, metres
    P = lambda u, z: (u - u0, z1 - z)                         # noqa: E731
    border = [P(0.125, 0.882), P(1.037, 0.882), P(1.037, 0.312), P(0.58, 0.428), P(0.125, 0.312)]
    fill = [P(0.147, 0.865), P(1.018, 0.865), P(1.018, 0.335), P(0.58, 0.442), P(0.147, 0.335)]
    return _panel((u1 - u0, z1 - z0), border, fill, icon, (*P(0.3375, 0.650), 0.225), word, (*P(0.495, 0.718), 0.445))


def sponsor_texture(photo: Path):
    img = cv2.imread(str(photo))
    if img is None:
        raise SystemExit(f"cannot read {photo}")
    w, h = 2800, 240                                          # 70 x 6 in
    H = cv2.getPerspectiveTransform(np.float32(BAND_CORNERS), np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    return cv2.warpPerspective(img, H, (w, h), flags=cv2.INTER_AREA)


def write(folder: Path, assets: Path = ASSETS):
    """Write the three textures into folder; returns {"tower": name, "hub": name, "sponsor": name}, or None when
    FIRST's files are not there (the scene then falls back to its plain stand-ins)."""
    logos = assets / "download/logos/unpacked/Digital RGB"
    photo = assets / "field-images/red-alliance-wall.jpg"
    if not logos.is_dir() or not photo.exists():
        return None
    icon, word = block_icon(photo), wordmark(logos)
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for key, tex in (("tower", tower_texture(icon, word)), ("hub", hub_texture(icon, word)), ("sponsor", sponsor_texture(photo))):
        out[key] = f"art_{key}.png"
        cv2.imwrite(str(folder / out[key]), tex)
    return out


if __name__ == "__main__":
    import sys
    print(write(Path(sys.argv[1])))
