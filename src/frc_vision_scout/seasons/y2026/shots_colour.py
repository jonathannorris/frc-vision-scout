"""Measure the field camera's fuel colour before the launch finder starts its pass."""
from __future__ import annotations

import hashlib
import json

import cv2
import numpy as np

from ... import config as cfg, field, layout, video
from .shots_fit import BALL_R


# The loose bounds are inclusive in OpenCV. Only the resulting limit belongs in the sightings' key.
RULE = dict(seconds=[0, 5, 14, 26, 60, 110], gap_s=0.5, low=[17, 30, 150], high=[36, 255, 255],
            inset_px=8, open_px=3, min_area=0.2, max_aspect=2.5, min_radius=0.4, max_radius=2.5,
            min_fill=0.3, heap_area=2, heap_max_fill=0.92,
            min_pixels=1000, percentiles=[5, 10, 25, 50, 75, 90], use="p25", fade=2.5, minimum=20)


def _floor(cal: field.Calibration, top: int, ignore: list) -> np.ndarray:
    """The projected carpet in a canonical frame. Stay clear of the rails and broadcast graphics."""
    mask = np.zeros((top, cfg.FRAME_W), np.uint8)
    edge = field.field_floor_polygon(cal=cal)
    if len(edge) >= 3:
        cv2.fillPoly(mask, [np.rint(edge).astype(np.int32)], 255)
    for x0, y0, x1, y1 in ignore:
        mask[max(0, y0):max(0, y1), x0:x1] = 0
    n = 2 * RULE["inset_px"] + 1
    return cv2.erode(mask, np.ones((n, n), np.uint8))


def _spots(still: np.ndarray, cam: field.Camera) -> np.ndarray:
    """Keep compact spots and heaps. A heap can be long, but a broad solid patch could be the floor itself."""
    k = RULE["open_px"]
    m = cv2.morphologyEx(still, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, labels, stats, centres = cv2.connectedComponentsWithStats(m)
    if n == 1:
        return m > 0
    # Approximate radius in pixels at each spot's depth, allowing for shadows and touching pieces of fuel.
    xyz = cam.to_plane_z(centres[1:], BALL_R)
    r = BALL_R * (cam.fx + cam.fy) / (2 * np.linalg.norm(xyz - cam.center, axis=1))
    w, h, area = stats[1:, 2:].T
    single = np.pi * r**2
    fill = area / (w * h)
    keep = (area >= RULE["min_area"] * single) & (fill >= RULE["min_fill"])
    # Long heaps have gaps along their sides. Solid rectangular strips are often tape or floorboards.
    compact = np.maximum(w, h) <= RULE["max_aspect"] * np.minimum(w, h)
    keep &= np.where(area > RULE["heap_area"] * single, fill <= RULE["heap_max_fill"], compact)
    # Distance to the nearest edge distinguishes touching round spots from a sheet of one colour.
    inside = m != 0
    d = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    thick = np.zeros(n, np.float32)
    np.maximum.at(thick, labels[inside], d[inside])
    keep &= (thick[1:] >= RULE["min_radius"] * r) & (thick[1:] <= RULE["max_radius"] * r)
    return np.r_[False, keep][labels]


def _summary(samples: list[np.ndarray], default: int) -> dict:
    pixels = sum(x.size for x in samples)
    pct = {}
    if pixels:
        values = np.percentile(np.concatenate(samples), RULE["percentiles"])
        pct = {f"p{q}": float(v) for q, v in zip(RULE["percentiles"], values)}
    limit = default
    if pixels >= RULE["min_pixels"]:
        # fuel in the air is smeared and loses more colour than fuel at rest: 25 points of the limit for 10 the resting fuel lacks (2026inmis: resting 46, best at 20)
        limit = min(default, max(RULE["minimum"], int(default - RULE["fade"] * (default - pct[RULE["use"]]))))
    return {"s_min": limit, "pixels": pixels, "percentiles": pct}


def _measure(match_id: str, pairs: list, cal: field.Calibration, floor: np.ndarray, default: int) -> dict:
    def picture(i):
        hsv = cv2.cvtColor(video.read_frame(match_id, i)[:len(floor)], cv2.COLOR_BGR2HSV)
        yellow = cv2.inRange(hsv, tuple(RULE["low"]), tuple(RULE["high"]))
        return hsv[..., 1], yellow & floor

    samples = []
    for i, j in pairs:
        try:
            a, first = picture(i)
            b, second = picture(j)
        except IndexError:  # the video ended early
            continue
        spots = _spots(first & second, cal.camera)
        samples.extend((a[spots], b[spots]))
    return _summary(samples, default)


def info(match_id: str, hsv: list[int], top: int, rects: list) -> dict:
    """The limit, sample size and percentiles. Kept sightings can outlive the video."""
    from ... import interlace, picture_times
    from ...detect import match_events, other_camera_frames

    default = hsv[2]
    fallback = _summary([], default)
    events = match_events(match_id)
    start, end = events.get("match_start"), events.get("match_end")
    if start is None or not (cal_path := field.calibration_path(match_id)).is_file():
        return fallback
    spec = layout.match_spec(match_id)
    ignore = [list(r) for r in rects]
    for x0, y0, x1, y1 in layout.bar_boxes(spec, match_id):
        ignore.append([x0, y0 - spec.field_y0, x1, y1 - spec.field_y0])
    skip = other_camera_frames(match_id)
    key = dict(rule=RULE, hsv=hsv, field=[field.FIELD_LENGTH, field.FIELD_WIDTH, BALL_R, cfg.FRAME_W, top],
               calibration=hashlib.sha256(cal_path.read_bytes()).hexdigest(), layout=spec.as_dict(),
               ignore=ignore, start=start, end=end, skip=sorted(skip))
    path = cfg.work_dir(match_id, "shots") / "s_min.json"
    try:
        saved = json.loads(path.read_text())
    except (OSError, ValueError):
        saved = {}
    v = cfg.video_path(match_id)
    have_video = v.is_file()
    if have_video:
        st = v.stat()
        key["video"] = dict(name=v.name, size=st.st_size, mtime_ns=st.st_mtime_ns, k=cfg.video_frame_step(match_id),
                            interlace=[list(p) for p in interlace.parts(match_id)], **picture_times.mark(match_id))
    else:
        key["video"] = saved.get("signature", {}).get("video")
    if saved.get("signature") == key:
        return saved["measurement"]
    if not have_video:
        return fallback

    fps = float(cfg.match_fps_fraction(match_id))
    pairs = []
    for s in RULE["seconds"]:
        i = max(0, start) + round(s * fps)
        j = i + round(RULE["gap_s"] * fps)
        if i not in skip and j not in skip and (end is None or j < end):
            pairs.append((i, j))
    cal = field.load_calibration(match_id)
    result = _measure(match_id, pairs, cal, _floor(cal, top, ignore), default)
    cfg.write_atomic(path, json.dumps({"signature": key, "measurement": result}, indent=2))
    return result
