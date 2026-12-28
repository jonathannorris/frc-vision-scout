"""The score-bar stage's speed settings (overlay.py): the FRC_OVERLAY_FAST switch, the repeated-crop memo against
the original read, and the OpenCV thread count being put back.

Real-match equivalence (byte-identical overlay.csv and overlay_summary.json) was measured on the PC in experiment
26; these tests guard the pieces on synthetic data. They run with pytest or as a plain script.
"""
import cv2
import numpy as np

from frc_vision_scout import overlay


def test_switch(monkeypatch):
    monkeypatch.delenv("FRC_OVERLAY_FAST", raising=False)
    assert overlay.fast_enabled()
    for v, on in (("", True), ("1", True), ("on", True), ("0", False), ("off", False), (" OFF ", False),
                  ("no", False), ("false", False)):
        monkeypatch.setenv("FRC_OVERLAY_FAST", v)
        assert overlay.fast_enabled() is on, v
        assert overlay.GlyphClassifier().memo_on is on, v


def _crops():
    """Score-bar-like crops: white digits-ish strokes on a red box, repeated and changed, in a fixed order."""
    rng = np.random.default_rng(7)
    base = np.zeros((38, 142, 3), np.uint8)
    base[:] = (40, 40, 200)
    out = []
    for k in range(12):
        img = base.copy()
        for j in range(1 + k % 4):
            x = 10 + 30 * j
            cv2.rectangle(img, (x, 8), (x + 6 + (k % 3) * 4, 30), (255, 255, 255), -1)
        if k % 5 == 4:
            img = (img.astype(np.int16) + rng.integers(-3, 4, img.shape)).clip(0, 255).astype(np.uint8)
        out += [img, img.copy()] if k % 2 else [img]
    return out


def test_memo_same_as_original(monkeypatch):
    monkeypatch.setenv("FRC_OVERLAY_FAST", "0")
    slow = overlay.GlyphClassifier()
    monkeypatch.delenv("FRC_OVERLAY_FAST", raising=False)
    fast = overlay.GlyphClassifier()
    assert fast.memo_on and not slow.memo_on
    for img in _crops():
        for mode, kind in (("w", "fuel"), ("w", "score"), ("d", "timer")):
            assert fast.read(img, mode, kind) == slow.read(img, mode, kind)
    assert fast.memo and not slow.memo


def test_threads_put_back(monkeypatch):
    def boom(match_id, step=1, **kw):
        raise RuntimeError("no video")
        yield  # pragma: no cover

    monkeypatch.setattr(overlay, "iter_frames", boom)
    monkeypatch.setattr(overlay.cfg, "use_match", lambda m: 30.0)
    before = cv2.getNumThreads()
    cv2.setNumThreads(3)
    if cv2.getNumThreads() != 3:   # e.g. OpenCV built with GCD (macOS wheels): the count is fixed, nothing to check
        cv2.setNumThreads(before)
        return
    try:
        for v in ("1", "0", ""):
            monkeypatch.setenv("FRC_OVERLAY_THREADS", v)
            try:
                overlay.run("2026test_qm1", verbose=False)
            except RuntimeError:
                pass
            assert cv2.getNumThreads() == 3, v
    finally:
        cv2.setNumThreads(before)


def _run(monkeypatch, tmp_path, step):
    from frc_vision_scout import bar_video
    from frc_vision_scout.seasons.y2026 import results_screen

    monkeypatch.setattr(results_screen, "enabled", lambda: False)
    monkeypatch.setattr(overlay, "iter_frames", lambda m, step=1, **kw: ((i, np.zeros((1080, 1920, 3), np.uint8)) for i in range(0, 12, step)))
    monkeypatch.setattr(overlay.cfg, "use_match", lambda m: 30.0)
    monkeypatch.setattr(bar_video, "enabled", lambda: False)
    monkeypatch.setattr(overlay, "out_dir", lambda m: tmp_path)
    return overlay.run("2026test_qm1", step=step, verbose=False)


def test_a_sampled_read_leaves_the_real_one(monkeypatch, tmp_path):
    """every later stage takes overlay.csv for one row per frame: --step 5 over it moved the clock's frames in the fuel count and the stalls"""
    _run(monkeypatch, tmp_path, 1)
    kept = {f: (tmp_path / f).read_bytes() for f in ("overlay.csv", "overlay_summary.json")}
    _run(monkeypatch, tmp_path, 5)
    assert {f: (tmp_path / f).read_bytes() for f in kept} == kept
    assert sorted(p.name for p in tmp_path.iterdir()) == ["overlay.csv", "overlay_step5.csv", "overlay_summary.json", "overlay_summary_step5.json"]


def test_the_files_are_put_in_place_whole(monkeypatch, tmp_path):
    """other processes read them meanwhile: one that has the old file open reads it to its end"""
    files = [tmp_path / f for f in ("overlay.csv", "overlay_summary.json")]
    for p in files:
        p.write_text("the old one")
    opened = [p.open() for p in files]
    _run(monkeypatch, tmp_path, 1)
    assert [f.read() for f in opened] == ["the old one"] * 2 and all(p.read_text() != "the old one" for p in files)


def test_the_time_of_a_frame_is_written_in_full(monkeypatch, tmp_path):
    """%.4g wrote 160.2 for 160.16 s: the frame rate taken from it was up to 0.03 % off"""
    import pandas as pd

    from frc_vision_scout.seasons.y2026 import results_screen

    monkeypatch.setattr(results_screen, "enabled", lambda: False)
    monkeypatch.setattr(overlay, "iter_frames", lambda m, step=1, **kw: ((i, np.zeros((1080, 1920, 3), np.uint8)) for i in range(4788, 4800)))
    monkeypatch.setattr(overlay.cfg, "use_match", lambda m: monkeypatch.setattr(overlay.cfg, "FPS", 30000 / 1001))
    monkeypatch.setenv("FRC_OVERLAY_FAST", "0")
    monkeypatch.setattr(overlay, "out_dir", lambda m: tmp_path)
    overlay.run("2026test_qm1", verbose=False)
    d = pd.read_csv(tmp_path / "overlay.csv")
    assert np.abs(d.t - d.frame * 1001 / 30000).max() < 1e-4 and d.frame.tolist() == list(range(4788, 4800))


def test_no_shared_blobs_of_a_striped_picture(monkeypatch, tmp_path):
    """the bar's pass hands out the frames as broadcast; the ball finder must see an interlaced picture without its stripes, so it reads the video itself"""
    from frc_vision_scout import interlace
    from frc_vision_scout.seasons.y2026 import shots_detect

    made = []
    monkeypatch.setenv("FRC_SHARE_BLOBS", "1")
    monkeypatch.setattr(shots_detect, "BlobCollector", lambda m: made.append(m) or (_ for _ in ()).throw(KeyError(m)))
    monkeypatch.setattr(interlace, "parts", lambda m: ((0, 540),))
    _run(monkeypatch, tmp_path, 1)
    assert not made
    monkeypatch.setattr(interlace, "parts", lambda m: ())
    try:
        _run(monkeypatch, tmp_path, 1)
    except KeyError:
        pass
    assert made == ["2026test_qm1"]


if __name__ == "__main__":
    import os

    class _P:
        def __init__(self):
            self.undo = []

        def setenv(self, k, v):
            self.undo.append(("env", k, os.environ.get(k)))
            os.environ[k] = v

        def delenv(self, k, raising=False):
            self.undo.append(("env", k, os.environ.get(k)))
            os.environ.pop(k, None)

        def setattr(self, obj, name, v):
            self.undo.append(("attr", (obj, name), getattr(obj, name)))
            setattr(obj, name, v)

        def close(self):
            for kind, k, old in reversed(self.undo):
                if kind == "attr":
                    setattr(k[0], k[1], old)
                elif old is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old

    for t in (test_switch, test_memo_same_as_original, test_threads_put_back):
        p = _P()
        try:
            t(p)
        finally:
            p.close()
        print("ok", t.__name__)
