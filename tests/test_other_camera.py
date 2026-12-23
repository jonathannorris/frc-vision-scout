"""detect.run() keeps no box from frames in which the broadcast showed another camera (other_camera.json). No video, no network."""
import json

import numpy as np

from frc_vision_scout import detect


class _Det:
    fast, band = False, None

    def default_batch(self):
        return 4

    def detect_batch(self, frames):
        return [[dict(x0=1.0, y0=2.0, x1=3.0, y1=4.0, alliance="red", conf=0.9, bx=2.0, by=3.0)] for _ in frames]


def _run(tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": 12})
    monkeypatch.setattr(detect, "detect_band", lambda m: None)
    frames = [(i, np.zeros((4, 4, 3), np.uint8)) for i in range(12)]
    for name in ("iter_frames", "iter_frames_selected"):
        monkeypatch.setattr(detect, name, lambda *a, **k: iter(frames), raising=False)
    if hasattr(detect, "frames_to_read"):
        monkeypatch.setattr(detect, "frames_to_read", lambda *a: (0, 12))
    detect.run("2026zzz_qm1", det=_Det(), prefetch=False)
    return list(detect.load_detections("2026zzz_qm1").frame)


def test_boxes_of_the_entered_frames_are_left_out(tmp_path, monkeypatch):
    (tmp_path / "other_camera.json").write_text(json.dumps({"frames": [[3, 5], [9, 9]]}))
    assert _run(tmp_path, monkeypatch) == [0, 1, 2, 6, 7, 8, 10, 11]


def test_without_the_file_nothing_changes(tmp_path, monkeypatch):
    assert _run(tmp_path, monkeypatch) == list(range(12))
