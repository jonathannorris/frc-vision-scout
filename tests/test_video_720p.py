"""A 1280x720 video is read as 1920x1080 frames, through every way a frame is read; a 1920x1080 one is left exactly as it is."""
import cv2
import numpy as np
import pytest

from frc_vision_scout import video as V


def make(path, w, h, n=12):
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
    for i in range(n):
        f = np.zeros((h, w, 3), np.uint8)
        f[h // 3: h // 2, w // 4: w // 2] = (0, 40 + 15 * i, 200)
        out.write(f)
    out.release()
    return path


def test_720p_is_enlarged(tmp_path, monkeypatch):
    p = make(tmp_path / "a.mp4", 1280, 720)
    c = V.open_video(p)
    assert (c.get(cv2.CAP_PROP_FRAME_WIDTH), c.get(cv2.CAP_PROP_FRAME_HEIGHT), c.native) == (1920, 1080, (1280, 720))
    assert int(c.get(cv2.CAP_PROP_FRAME_COUNT)) == 12 and c.isOpened()
    ok, f = c.read()
    assert ok and f.shape == (1080, 1920, 3) and f[450, 700, 2] > 150 and f[450, 1100].max() < 40       # the box, enlarged in place
    assert V.video_info(p)["native_size"] == [1280, 720] and V.video_info(p)["width"] == 1920
    monkeypatch.setattr(V, "video_path", lambda m: p)
    monkeypatch.setattr(V, "video_frame_step", lambda m: 1)
    all_ = dict(V.iter_frames("x_qm1"))
    assert len(all_) == 12 and all(g.shape == (1080, 1920, 3) for g in all_.values())
    assert np.array_equal(dict(V.iter_frames_selected("x_qm1", [5]))[5], all_[5]) and np.array_equal(V.read_frame("x_qm1", 5), all_[5])


def test_other_sizes(tmp_path):
    full, small, odd = make(tmp_path / "f.mp4", 1920, 1080), make(tmp_path / "s.mp4", 640, 360), make(tmp_path / "o.mp4", 960, 720)
    assert isinstance(V.open_video(full), cv2.VideoCapture) and "native_size" not in V.video_info(full)
    assert V.video_info(small)["width"] == 640 and V.video_info(odd)["width"] == 960      # the precheck refuses these, as before
    assert not V.open_video(tmp_path / "none.mp4").isOpened()


def test_a_video_that_is_gone_stops_the_reader(tmp_path, monkeypatch):
    """its frames are not "none": the views' pass and the results screen, run again after the video was archived, would write empty results over the good ones"""
    monkeypatch.setattr(V, "video_path", lambda m: tmp_path / "x_qm1.webm")
    monkeypatch.setattr(V, "video_frame_step", lambda m: 1)
    for read in (V.iter_frames("x_qm1"), V.iter_frames_selected("x_qm1", [3])):
        with pytest.raises(RuntimeError, match="x_qm1.webm"):
            next(read)


def test_a_reader_that_stops_early_closes_the_file(tmp_path, monkeypatch):
    p, shut = make(tmp_path / "a.mp4", 1920, 1080), []

    class Cap:                  # around it, not a subclass: Python's garbage collector crashes on one of an OpenCV class
        def __init__(self):
            self.c = cv2.VideoCapture(str(p))

        def __getattr__(self, k):
            return getattr(self.c, k)

        def release(self):
            shut.append(1)
            self.c.release()

    monkeypatch.setattr(V, "open_video", lambda *a, **k: Cap())
    monkeypatch.setattr(V, "video_path", lambda m: p)
    monkeypatch.setattr(V, "video_frame_step", lambda m: 1)
    for it in (V._iter_raw("x_qm1", 1, 0, None), V._iter_woven("x_qm1", 1, 0, None, None, ((0, 540),))):
        shut.clear()
        next(it)
        assert not shut
        it.close()                      # the loop over it was left, or stopped with an error
        assert shut == [1]
