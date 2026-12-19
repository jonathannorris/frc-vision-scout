"""Exactness tests for the matching and tracking speed-ups of 19 Dec 2026 (experiment 74, from an outside review).
Every kept change must give the same output as before, bit for bit: these tests compare against the code it replaced.
"""
from __future__ import annotations

import cv2
import numpy as np

from frc_vision_scout import video as V


# ---------------------------------------------------------------------------- video.iter_frames_selected
def test_iter_frames_selected_matches_iter_frames(tmp_path, monkeypatch):
    vp = tmp_path / "m.avi"
    w, h = 64, 48
    out = cv2.VideoWriter(str(vp), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (w, h))
    for i in range(25):
        out.write(np.full((h, w, 3), i * 10, dtype=np.uint8))
    out.release()
    from frc_vision_scout import layout
    monkeypatch.setattr(V, "video_path", lambda m: vp)
    monkeypatch.setattr(V, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(V, "match_spec", lambda m: layout.STANDARD)

    want = {0, 3, 7, 15, 22, 24}
    for start in (0, 3, 5):
        ref = [(i, fr) for i, fr in V.iter_frames("m", start=start, stop=25) if i in want]
        got = list(V.iter_frames_selected("m", want, start=start, stop=25))
        assert [i for i, _ in got] == [i for i, _ in ref]
        for (_, a), (_, b) in zip(got, ref):
            assert np.array_equal(a, b)
