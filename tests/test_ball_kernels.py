"""The Blood kernels of view_balls (native.BallFinder, ball_open, ball_pieces) against its Python: the same balls and masks, to the byte."""
import cv2
import numpy as np
import pytest

from frc_vision_scout import native
from frc_vision_scout.seasons.y2026 import view_balls as V

pytestmark = pytest.mark.skipif(native._lib() is None, reason="no kernels for this machine")
RNG = np.random.default_rng(7)
AREAS = {"views": V.SPLIT, "field": V.FIELD, "other rows": V.Area(rows=(256, 700), left=(0,), blank=((10, 20, 333, 90),), mask=(222, 960)),
         "odd rows": V.Area(rows=(100, 547), left=(0,), blank=(), mask=(223, 960))}


def clip(n):
    """Noise, a yellowish wall, still and flying balls, two of them touching, a large yellow patch."""
    base = cv2.GaussianBlur(RNG.integers(0, 255, (1080, 1920, 3), np.uint8), (0, 0), 3)
    base[200:700, 900:1000] = (60, 150, 170)
    spots = RNG.integers([20, 20], [1900, 1060], (60, 2))
    out = []
    for i in range(n):
        f = base.copy()
        for k, (x, y) in enumerate(spots):
            dx = 0 if k < 15 else (i * (3 + k % 17)) % 1900
            c = int(x + dx) % 1920, int(y + (0 if k < 15 else 9 * i)) % 1080
            cv2.circle(f, c, 4 + k % 14, (30, 200 + k % 40, 220), -1)
            if k % 5 == 0:
                cv2.circle(f, (c[0] + 12, c[1] + 5), 9, (20, 210, 230), -1)
            if k % 7 == 0:
                cv2.line(f, c, (c[0] + 40, c[1] + 11 * (k % 3)), (30, 210, 225), 9)
        cv2.rectangle(f, (300 + 8 * i, 600), (420 + 8 * i, 700), (25, 190, 215), -1)
        out.append(cv2.add(f, RNG.integers(0, 9, f.shape, np.uint8)))
    return out


@pytest.mark.parametrize("name", list(AREAS))
def test_the_kernels_find_the_same_balls(name, monkeypatch):
    fr, got = clip(130), {}
    for how in ("off", "blood"):
        monkeypatch.setenv(native.ENV, how)
        for later in (False, True):
            s = V.Finder(5, 120, AREAS[name], later)
            assert (s.fast is None) == (how == "off")
            for i, f in enumerate(fr):
                s.add(i, f)
            got[how, later] = s.done()
    (a, ma), (b, mb) = got["off", False], got["blood", False]
    assert len(a) > 300 and a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes() and np.array_equal(ma, mb)
    assert got["off", True] == got["blood", True]


def test_pieces_of_every_shape(monkeypatch):
    monkeypatch.setenv(native.ENV, "blood")
    for sd, t in ((1.0, .52), (2.0, .505), (4.0, .5), (7.0, .497)):
        fg = (cv2.GaussianBlur(RNG.random((540, 1920)).astype(np.float32), (0, 0), sd) > t).astype(np.uint8)
        m1, b1 = V._frame_balls(3, fg, V.FIELD)
        m2, b2 = V._packed_balls(3, np.packbits(fg), V.FIELD)
        assert len(b1) > 20 and np.array_equal(m1, m2) and b1.tobytes() == b2.tobytes()
    fg = np.zeros((540, 1920), np.uint8)                    # large and thick: Intel's library rounds these otherwise
    for k in range(9):
        cv2.ellipse(fg, (150 + 200 * k, 270), (20 + 14 * k, 30 + 12 * k), 17 * k, 0, 360, 1, -1)
        cv2.circle(fg, (190 + 200 * k, 200), 12 + 5 * k, 1, -1)
    m1, b1 = V._frame_balls(3, fg, V.FIELD)
    m2, b2 = V._packed_balls(3, np.packbits(fg), V.FIELD)
    assert b1[:, 4].max() > 40 and np.array_equal(m1, m2) and b1.tobytes() == b2.tobytes()
    m, b = V._packed_balls(3, np.zeros(540 * 240, np.uint8), V.FIELD)
    assert not m.any() and b.shape == (0, len(V.COLUMNS))


def test_an_error_goes_on_in_python(monkeypatch):
    monkeypatch.setenv(native.ENV, "blood")
    monkeypatch.setattr(native, "ball_tables", lambda *a: (_ for _ in ()).throw(native.KernelError("another OpenCV")))
    assert V.Finder(0, 9, V.FIELD).fast is None
