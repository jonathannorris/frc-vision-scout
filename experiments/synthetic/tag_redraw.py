"""Redraw the field's AprilTags crisply in a finished field frame.

The match is rendered at two-thirds size and then bent to the broadcast lens. A hub tag ends up about 14 pixels
across, 1.2 rendered pixels to a tag cell, and no decoder can read that: the pipeline found four hub tags in every
real frame from the same camera and none in the fifth simulated match. Rendering at full size would cost twice the
time for the sake of a few hundred pixels.

The tags do not move and the camera is known exactly, so each tag's place in the finished frame is known to a
fraction of a pixel. plan() projects every tag that faces the camera and draws its printed pattern at that place from
the tag's own image, area-sampled. apply() puts the pattern into a frame: black and white are taken from the rendered
tag's own darkest and lightest pixels, so the lighting stays the render's, and only pixels the ID mask marks as tag
are touched, so a robot, ball or person in front of a tag still hides it. A job whose mask has no tag colour (built
before 14 December 2026) is left alone unless finish.py is told `--tags always`; then a tag is redrawn wherever the
mask shows no robot and no ball, which lets it show through a person standing in front of it.
"""
from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

import field_model as FM
import synth_camera as SC

SS = 4          # sub-pixels per pixel, each way
MIN_SIDE = 6.0  # pixels: a tag smaller than this is left as rendered


def true_corners(quad: dict) -> np.ndarray:
    """The printed tag's corners where the field drawings put them. The rendered quad stands a few millimetres proud
    of its surface so that it shows; seen at a slant from a close camera that is most of a pixel (North Bay: every
    tag 0.7 px off the camera model, one way for tags facing one way, the other for the rest)."""
    c = np.array(quad["corners"], float)                                     # tl, tr, br, bl
    tid = int(quad["name"][3:])
    if tid not in FM.G.TAGS:
        return c
    x, y, z, _yaw = FM.G.TAGS[tid]
    return c + (np.array([x, y, z]) - c.mean(axis=0))


def plan(job: dict, job_dir: Path, cam: dict, size) -> list[dict]:
    """One entry per tag worth redrawing: where its patch sits, its pattern (1 white, 0 black) and its cover."""
    W, H = size
    out = []
    for s in job["static"]:
        if s.get("kind") != "quad" or not s.get("image") or not re.fullmatch(r"tag\d+", s.get("name", "")):
            continue                                                         # the printed graphics are quads too
        uv = SC.project(cam, true_corners(s))                               # tl, tr, br, bl as seen from the front
        if not np.isfinite(uv).all():
            continue
        area2 = sum(uv[i, 0] * uv[(i + 1) % 4, 1] - uv[(i + 1) % 4, 0] * uv[i, 1] for i in range(4))
        side = min(np.hypot(*(uv[i] - uv[(i + 1) % 4])) for i in range(4))
        if area2 <= 0 or side < MIN_SIDE:                                    # seen from behind, or too small to matter
            continue
        x0, y0 = int(np.floor(uv[:, 0].min())) - 1, int(np.floor(uv[:, 1].min())) - 1
        x1, y1 = int(np.ceil(uv[:, 0].max())) + 2, int(np.ceil(uv[:, 1].max())) + 2
        if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
            continue
        img = cv2.imread(str(job_dir / "tags" / s["image"]), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        h, w = img.shape
        src = np.array([[-0.5, -0.5], [w - 0.5, -0.5], [w - 0.5, h - 0.5], [-0.5, h - 0.5]], np.float32)
        dst = ((uv - [x0, y0] + 0.5) * SS - 0.5).astype(np.float32)          # into the patch's sub-pixel grid
        M = cv2.getPerspectiveTransform(src, dst)
        big = ((x1 - x0) * SS, (y1 - y0) * SS)
        pat = cv2.warpPerspective(img.astype(np.float32) / 255, M, big, flags=cv2.INTER_LINEAR, borderValue=0)
        cov = cv2.warpPerspective(np.ones((h, w), np.float32), M, big, flags=cv2.INTER_LINEAR, borderValue=0)
        small = (x1 - x0, y1 - y0)
        pat, cov = cv2.resize(pat, small, interpolation=cv2.INTER_AREA), cv2.resize(cov, small, interpolation=cv2.INTER_AREA)
        out.append(dict(name=s["name"], box=(x0, y0, x1, y1), pattern=pat / np.maximum(cov, 1e-6), cover=cov, side_px=float(side)))
    return out


def tag_pixels(idimg: np.ndarray) -> np.ndarray:
    """Mask pixels drawn in the tags' colour: a mid grey, which nothing else in the mask is."""
    i = idimg.astype(int)
    return (i.min(axis=2) > 60) & (i.max(axis=2) < 215) & (i.max(axis=2) - i.min(axis=2) < 30)


def apply(img: np.ndarray, tags: list[dict], idimg: np.ndarray | None, tag_colour: bool = True,
          strict_cover: bool = False) -> int:
    """Redraw the tags into img (changed in place). idimg: the frame's ID mask, or None to redraw every tag whole.
    tag_colour: the mask marks tags (jobs built from 14 December 2026); if not, a tag counts as visible wherever the
    mask is black. Returns how many tags were redrawn."""
    n = 0
    for t in tags:
        x0, y0, x1, y1 = t["box"]
        vis = t["cover"]
        if idimg is not None:
            if tag_colour:
                m = tag_pixels(idimg[y0:y1, x0:x1]).astype(np.uint8)
                if not strict_cover:
                    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
            else:                                                            # the mask is coarser than the picture
                m = cv2.erode((idimg[y0:y1, x0:x1].max(axis=2) < 60).astype(np.uint8), np.ones((3, 3), np.uint8))
            vis = vis * m
        white, black = (vis > 0.9) & (t["pattern"] > 0.9), (vis > 0.9) & (t["pattern"] < 0.1)
        if white.sum() < 6:
            continue                                                         # hidden, or nearly
        region = img[y0:y1, x0:x1].astype(np.float32)
        wl = np.percentile(region[white], 80, axis=0)
        bl = np.percentile(region[black], 20, axis=0) if black.sum() >= 6 else 0.15 * wl
        bl = np.minimum(bl, 0.3 * wl)
        new = bl + (wl - bl) * t["pattern"][:, :, None]
        img[y0:y1, x0:x1] = np.clip(region * (1 - vis[:, :, None]) + new * vis[:, :, None], 0, 255).astype(np.uint8)
        n += 1
    return n
