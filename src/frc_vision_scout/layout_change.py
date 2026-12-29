"""Does the broadcast change its layout during the match? A warning for whoever sets up a new season or event.

In 2025 the two lower pictures showed other cameras for the last 20 seconds of every match, and in half of the Technology Division's matches the field
picture sat 90 rows higher then: every position after that was wrong, and nothing said so. look() compares the median picture of the match's first
minutes with that of its last seconds: how far the field picture has moved, and whether the lower half still shows the same places. It reads 24 frames, so it
runs only for a match whose camera is fitted (a few per event). What it finds is entered by hand as "later" in match.json's "broadcast" (layout.as_before).

    python -m frc_vision_scout.layout_change <match> ...
"""
from __future__ import annotations

import json
import sys

import cv2
import numpy as np

N = 12                      # frames of each part
LAST_S = 14.0               # the last part begins this long before the buzzer
MOVED_PX, SURE = 3.0, 0.15  # a move of the field picture counts from here; phase correlation's own measure of how sure it is
SAME = 0.86                 # correlation of the lower half's median pictures; under it other places are shown (2025: 0.57-0.81 with the change; 0.90-1.00 in 12 matches without)


def _edges(g: np.ndarray) -> np.ndarray:
    g = g.astype(np.float32)
    return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))


def compare(first: np.ndarray, last: np.ndarray, lower: int | None, scale: float = 1.0) -> dict:
    """first, last: grey median pictures of the canonical frame's field rows with the lower half below; lower: the row the lower half begins at, None without one."""
    top = min(lower or 540, 540)
    a, b = _edges(first[60:top]), _edges(last[60:top])
    (dx, dy), sure = cv2.phaseCorrelate(a, b, cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F))
    dx, dy = dx / scale, dy / scale      # report the displacement in broadcast pixels
    out: dict = {"field_moved_px": [round(dx, 1), round(dy, 1)], "sure": round(sure, 2)}
    warn = []
    if sure >= SURE and max(abs(dx), abs(dy)) >= MOVED_PX:
        warn.append(f"the field picture sits {dy:+.0f} rows and {dx:+.0f} columns off at the end")
    if lower is not None:
        small = [cv2.GaussianBlur(cv2.resize(x[lower:lower + 330], (96, 33), interpolation=cv2.INTER_AREA), (3, 3), 0).ravel() for x in (first, last)]
        flat = [x.std() < 1.0 for x in small]            # one grey: no picture there, and nothing to correlate
        out["lower_same"] = None if any(flat) else round(float(np.corrcoef(*small)[0, 1]), 2)
        if flat[0] != flat[1]:
            warn.append(f"the lower half shows no picture {'in the first minutes' if flat[0] else 'at the end'}")
        elif out["lower_same"] is not None and out["lower_same"] < SAME:
            warn.append("the lower half shows other cameras at the end")
    out["warning"] = "; ".join(warn) or None
    return out


def look(match_id: str) -> dict:
    """compare() for a match whose clock has been read."""
    from . import config as cfg
    from .layout import FieldMap, has_end_views, match_spec
    from .video import iter_frames_selected

    fps = cfg.use_match(match_id)
    ev = json.loads((cfg.OUT_DIR / match_id / "overlay_summary.json").read_text())["events"]
    a, b = int(ev["match_start"]), int(ev["match_end"])
    parts = [np.linspace(a + 5 * fps, a + 0.6 * (b - a), N).astype(int), np.linspace(b - LAST_S * fps, b - fps, N).astype(int)]
    med = []
    for p in parts:
        got = []
        for f in p:                      # one short read each: the frames lie far apart
            got += [cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for _, im in iter_frames_selected(match_id, {int(f)})]
        if not got:                      # the video ends before the match's last seconds
            return {"warning": None, "note": "not looked at: the video lacks the last seconds of the match" if med else "not looked at: no frame could be read"}
        med.append(np.median(got, 0).astype(np.uint8))
    spec = match_spec(match_id)
    if spec.field_tall:
        field = FieldMap(spec)
        # The stationary edges of the black margins would favour a shift of zero.
        left, right = field.x_off, field.x_off + field.width
        return compare(med[0][:, left:right], med[1][:, left:right], None, field.scale)
    return compare(med[0], med[1], 540 if has_end_views(match_id) and spec.later is None else None)      # "later" entered: put back and masked already


def main(argv: list[str]) -> None:
    for m in argv:
        r = look(m)
        print(m, r["warning"] or "no change", r, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
