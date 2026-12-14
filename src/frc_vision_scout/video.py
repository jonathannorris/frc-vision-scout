"""Frame access helpers shared by every module.

Frame numbers are ANALYSIS frames: for a video read at every k-th frame (config.video_frame_step, e.g. k = 2 for
60 fps files) analysis frame i is file frame i * k, and time = i / cfg.FPS. Every stage reads frames through
iter_frames / read_frame, so they all agree; for k = 1 (30 fps files) analysis and file frames are the same.

Frames are CANONICAL frames: for a match whose match.json names another broadcast layout ("broadcast", see layout.py:
a full-frame camera, a large or top score bar) both functions return layout.normalise(frame), the frame redrawn in the
standard layout (field window in rows 0-539, score-bar elements where the small bar draws them). Without that key
they return the decoded frame unchanged.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .config import DEFAULT_MATCH_ID, video_frame_step, video_path
from .layout import match_spec, normalise


def crop(frame: np.ndarray, rect: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = rect
    return frame[y0:y1, x0:x1]


def video_info(path: Path) -> dict:
    """Properties of the video FILE (native frame rate and frame count)."""
    cap = cv2.VideoCapture(str(path))
    info = {
        "fps": cap.get(cv2.CAP_PROP_FPS),
        "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    }
    cap.release()
    return info


def match_video_info(match_id: str) -> dict:
    """video_info of the match's file plus the analysis view: frame_step k, analysis fps and frame count."""
    info = video_info(video_path(match_id))
    k = video_frame_step(match_id)
    info.update(native_fps=info["fps"], native_frames=info["frames"], frame_step=k,
                fps=info["fps"] / k, frames=-(-info["frames"] // k))
    return info


def iter_frames(
    match_id: str = DEFAULT_MATCH_ID, step: int = 1, start: int = 0, stop: int | None = None
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (frame_index, BGR frame) decoding sequentially (never seeks per frame).

    frame_index is the 0-based analysis frame index (see module docstring); time in seconds = frame_index / FPS.
    start / stop / step are in analysis frames.
    """
    k = video_frame_step(match_id)
    spec = match_spec(match_id)
    cap = cv2.VideoCapture(str(video_path(match_id)))
    if start:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start * k)
    idx = start
    sub = 0  # file frames grabbed since the last analysis frame (0 = this grab is an analysis frame)
    while True:
        if stop is not None and idx >= stop:
            break
        ok = cap.grab()
        if not ok:
            break
        if sub == 0 and (idx - start) % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            yield idx, (frame if spec.standard else normalise(frame, spec))
        sub += 1
        if sub == k:
            sub = 0
            idx += 1
    cap.release()


def read_frame(match_id: str, frame_index: int) -> np.ndarray:
    cap = cv2.VideoCapture(str(video_path(match_id)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index * video_frame_step(match_id))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise IndexError(f"frame {frame_index} not readable")
    spec = match_spec(match_id)
    return frame if spec.standard else normalise(frame, spec)
