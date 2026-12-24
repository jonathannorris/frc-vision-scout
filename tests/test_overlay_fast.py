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
