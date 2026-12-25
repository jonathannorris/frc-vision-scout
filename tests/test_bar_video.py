"""Tests for experiment 106's score bar: the Blood reader (native.read_bar) against overlay.py's Python, and the bar's rows alone
(bar_video.py) against whole frames. Drawn pictures; a small video made with OpenCV where ffmpeg is there."""
import shutil

import cv2
import numpy as np
import pytest

from frc_vision_scout import bar_video as BV
from frc_vision_scout import layout as LY
from frc_vision_scout import native
from frc_vision_scout import overlay as O

COLOUR = {"red": (40, 30, 200), "blue": (190, 70, 20)}
need = pytest.mark.skipif(not native.enabled(), reason="no Blood library here")


def drawn(clf, rng, text, bar=True, arrow=None, noise=0):
    """A canonical picture whose fields are drawn with the templates' own digits."""
    f = rng.integers(0, 90, (1080, 1920, 3), np.uint8)
    if bar:
        for name, (x0, y0, x1, y1) in LY.CANON.items():
            f[y0:y1, x0:x1] = 245 if name in ("timer", "shift", "timer_bg") else COLOUR[name.split("_")[0]]
        for name, ((x0, y0, x1, y1), mode, kind) in O.REGIONS.items():
            X, y = clf.kinds[kind]
            x = x0 + 4
            for c in text.get(name, ""):
                t = X[rng.choice(np.flatnonzero(y == c))]
                h = int(round(t[601] * (y1 - y0)))
                w = max(2, int(round(t[600] * h)))
                top = int(round(t[602] * (y1 - y0) - h / 2))
                m = cv2.resize(t[:600].reshape(30, 20), (w, h), interpolation=cv2.INTER_AREA)[..., None]
                p = f[y0 + top:y0 + top + h, x:x + w].astype(float)
                m = m[:p.shape[0], :p.shape[1]]
                f[y0 + top:y0 + top + h, x:x + w] = (p + ((255 if mode == "w" else 20) - p) * m).astype(np.uint8)
                x += w + 4
    if arrow:
        x0, y0, x1, y1 = O.ARROW_BOXES[arrow]
        f[y0:y1, x0:x1] = (20, 210, 250)
        f[y0 + 9:y1 - 9, x0 + 9:x1 - 9] = 10
    return np.clip(f.astype(int) + rng.integers(-noise, noise + 1, f.shape), 0, 255).astype(np.uint8) if noise else f


@need
def test_blood_reads_what_python_reads(monkeypatch):
    monkeypatch.delenv("FRC_OVERLAY_FAST", raising=False)
    new, old, rng = O.GlyphClassifier(), O.GlyphClassifier(), np.random.default_rng(5)
    monkeypatch.setattr(old, "quick", lambda f: None)
    read = 0
    for i in range(120):
        d = lambda n: "".join(rng.choice(list("0123456789"), n))      # noqa: E731, B023
        text = dict(red_score=d(rng.integers(1, 4)), blue_score=d(2), timer=f"{d(1)}:{d(2)}", red_fuel=f"{d(2)}/{d(3)}", blue_fuel=d(3), shift=f"{d(1)}/6:{d(2)}")
        if i % 5 == 4:
            text = {}
        f = drawn(new, rng, text, bar=i % 7 != 6, arrow=[None, "red", "blue"][i % 3], noise=[0, 6, 25, 60][i % 4])
        a, b = O.read_frame_values(f, new), O.read_frame_values(f, old)
        assert repr(a) == repr(b), (i, text)
        read += sum(v == v for k, v in b.items() if k in O.VALUE_COLS)
        assert repr(O.read_frame_values(f, new)) == repr(b)                 # the same picture again: remembered
    assert read > 150


@need
def test_off_and_unsure_go_to_python(monkeypatch):
    clf, rng = O.GlyphClassifier(), np.random.default_rng(1)
    f = drawn(clf, rng, {"red_score": "42", "timer": "1:23"})
    assert clf.quick(f)[2]["red_score"] == "42"
    monkeypatch.setattr(native, "read_bar", lambda b, fr: (True, (0.0, 0.0), {n: ... for n in O.REGIONS}))
    assert O.read_frame_values(f, clf)["red_score"] == 42
    monkeypatch.setenv("FRC_NATIVE", "off")
    assert clf.quick(f) is None and O.read_frame_values(f, clf)["timer_s"] == 83


@pytest.mark.parametrize("name", ["small", *[k for k, s in LY.COMPOSITES.items() if s.bar in LY.SOURCE], "large_top", "swapped"])
def test_the_bar_from_its_rows_equals_normalise(name):
    spec = {"small": LY.STANDARD, "large_top": LY.Spec(bar="large_top"), "swapped": LY.Spec(bar_swap=True)}.get(name) or LY.COMPOSITES[name]
    f = np.random.default_rng(3).integers(0, 255, (1080, 1920, 3), np.uint8)
    y0, y1, paste = BV.plan(spec)
    out, want = np.zeros_like(f), LY.normalise(f, spec)
    if paste:
        BV.canvas(f[y0:y1], y0, paste, out)
    else:
        out[y0:y1] = f[y0:y1]
    for x0, a, x1, b in LY.CANON.values():
        assert np.array_equal(out[a:b, x0:x1], want[a:b, x0:x1])
    assert y0 % 2 == y1 % 2 == 0 and 0 <= y0 < y1 <= 1080


@pytest.fixture
def match(tmp_path, monkeypatch):
    p, rng = tmp_path / "v.mp4", np.random.default_rng(2)
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30, (1920, 1080))
    for _ in range(25):
        w.write(cv2.resize(rng.integers(0, 255, (27, 48, 3), np.uint8), (1920, 1080)))
    w.release()
    from frc_vision_scout import config as cfg
    from frc_vision_scout import video

    monkeypatch.setattr(cfg, "video_path", lambda m: p)
    monkeypatch.setattr(LY, "match_spec", lambda m: LY.STANDARD)
    monkeypatch.setattr(video, "video_frame_step", lambda m: 2)
    monkeypatch.delenv("FRC_BAR_DECODE", raising=False)
    return p


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="no ffmpeg here")
def test_rows_from_ffmpeg_equal_opencv(match):
    cap, want = cv2.VideoCapture(str(match)), []
    while (x := cap.read())[0]:
        want.append(x[1])
    got = [(i, f[BV.ROWS[0]:BV.ROWS[1]].copy()) for i, f in BV.frames("m")]
    assert [i for i, _ in got] == list(range(13))
    assert all(np.array_equal(f, want[2 * i][BV.ROWS[0]:BV.ROWS[1]]) for i, f in got)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="no ffmpeg here")
def test_a_black_start_is_not_enough_of_a_check(tmp_path, match, monkeypatch):
    def video(p, black, pictures):
        w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30, (1920, 1080))
        for i in range(black + pictures):
            w.write(np.zeros((1080, 1920, 3), np.uint8) if i < black else cv2.resize(np.random.default_rng(i).integers(0, 255, (27, 48, 3), np.uint8), (1920, 1080)))
        w.release()

    video(match, 30, 6)
    real = BV.command
    assert len(list(BV.frames("m"))) == 18
    monkeypatch.setattr(BV, "command", lambda *a: [x.replace("format=bgr24", "format=rgb24") for x in real(*a)])      # another conversion
    with pytest.raises(BV.Unusable, match="not the picture"):
        list(BV.frames("m"))
    monkeypatch.setattr(BV, "command", real)
    video(match, 20, 0)
    with pytest.raises(BV.Unusable, match="no picture"):
        list(BV.frames("m"))


@pytest.mark.parametrize("what", ["missing", "ends early", "other pixels"])
def test_what_cannot_be_promised_is_said(match, monkeypatch, what):
    n = 1920 * 120 * 3
    cmd = {"missing": ["/no/such/ffmpeg"], "ends early": ["false"], "other pixels": ["head", "-c", str(20 * n), "/dev/zero"]}[what]
    monkeypatch.setattr(BV, "command", lambda *a: cmd)
    with pytest.raises(BV.Unusable):
        list(BV.frames("m"))
