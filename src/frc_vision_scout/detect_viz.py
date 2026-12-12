"""Debug helpers for the detector: zoomed crops with a labelled pixel grid."""
from __future__ import annotations

import sys

import cv2
import numpy as np

from .config import work_dir
from .video import read_frame


def grid_crop(frame: np.ndarray, x0: int, y0: int, x1: int, y1: int, scale: float = 2.0,
              step: int = 50) -> np.ndarray:
    """Crop full-frame rect, upscale, and draw a grid labelled in full-frame pixel coordinates."""
    c = frame[y0:y1, x0:x1].copy()
    c = cv2.resize(c, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    for gx in range((x0 // step + 1) * step, x1, step):
        X = int((gx - x0) * scale)
        cv2.line(c, (X, 0), (X, c.shape[0]), (0, 255, 255) if gx % (step * 2) == 0 else (0, 160, 160), 1)
        cv2.putText(c, str(gx), (X + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    for gy in range((y0 // step + 1) * step, y1, step):
        Y = int((gy - y0) * scale)
        cv2.line(c, (0, Y), (c.shape[1], Y), (0, 255, 255) if gy % (step * 2) == 0 else (0, 160, 160), 1)
        cv2.putText(c, str(gy), (2, Y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    return c


if __name__ == "__main__":
    # usage: python -m frc_vision_scout.detect_viz FRAME x0 y0 x1 y1 [scale] [step]
    f, x0, y0, x1, y1 = map(int, sys.argv[1:6])
    scale = float(sys.argv[6]) if len(sys.argv) > 6 else 2.0
    step = int(sys.argv[7]) if len(sys.argv) > 7 else 50
    out = work_dir("qm31", "detect/zoom") / f"z{f:05d}_{x0}_{y0}.png"
    cv2.imwrite(str(out), grid_crop(read_frame("qm31", f), x0, y0, x1, y1, scale, step))
    print(out)
