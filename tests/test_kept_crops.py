"""Tests for FRC_KEEP_CROPS (kept_crops.py, experiment 106): the bumper reader's crops from the detector's pass equal those from the video, and
anything that does not fit leaves the work to the video. Synthetic frames only."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import detect, video, view_tags
from frc_vision_scout import identity as I
from frc_vision_scout import identity_endview as EV
from frc_vision_scout import kept_crops as KC

A, B = 100, 400


def picture(i):
    return np.random.default_rng(i).integers(0, 255, (1080, 1920, 3), np.uint8)


class Det:
    fast = True

    def __init__(self):
        self.settings = {"weights": str(detect.DEFAULT_WEIGHTS)}

    def _detect_batch_fast(self, fs):
        return [np.array([[100, 80, 200, 180, .9, 0, 150, 160], [1200, 90, 1320.5, 200, .85, 1, 1260, 180]], np.float32) for _ in fs]


def rows_of(i):
    x = 50.04 + i % 7
    return [dict(frame=i, x0=x, y0=100.06, x1=x + 90.33, y1=180.0, alliance="red", conf=.9, bx=x + 40, by=170.0),
            dict(frame=i, x0=1850.0, y0=470.0, x1=1919.96, y1=539.9, alliance="blue", conf=.8, bx=1880.0, by=530.0),      # at the picture's edge
            dict(frame=i, x0=700.0, y0=50.0, x1=760.0, y1=99.0, alliance="red", conf=.05, bx=730.0, by=90.0)]              # not sure enough


@pytest.fixture
def match(tmp_path, monkeypatch):
    out, work = tmp_path / "out", tmp_path / "work"
    (out / "m").mkdir(parents=True)
    (out / "m/overlay_summary.json").write_text(json.dumps({"events": {"match_start": A, "match_end": B}}))
    (tmp_path / "v.mp4").write_bytes(b"x")
    w = tmp_path / "robot_pose.pt"
    w.write_bytes(b"w")
    from frc_vision_scout import interlace, layout, overlay

    for mod in (cfg, I, detect, EV):
        monkeypatch.setattr(mod, "out_dir", lambda m: out / m, raising=False)
    monkeypatch.setattr(cfg, "WORK_DIR", work)
    monkeypatch.setattr(cfg, "video_path", lambda m: tmp_path / "v.mp4")
    monkeypatch.setattr(detect, "DEFAULT_WEIGHTS", w)
    monkeypatch.setattr(detect, "weights_for", lambda m, default=None: w)
    monkeypatch.setattr(overlay, "require_events", lambda m: {"match_start": A, "match_end": B})
    monkeypatch.setattr(layout, "match_spec", lambda m: layout.STANDARD)
    monkeypatch.setattr(layout, "has_end_views", lambda m: True)
    monkeypatch.setattr(interlace, "parts", lambda m: ())
    monkeypatch.setattr(video, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(video, "iter_frames_selected", lambda m, want, start=None, stop=None, **k: ((i, picture(i)) for i in sorted(want)))
    monkeypatch.setattr(view_tags, "scan", lambda frames, **k: {"reads": [], "squares": []})
    monkeypatch.setattr(EV, "detector", lambda *a: Det())
    for k in ("FRC_IDENTITY_STEP", "FRC_IDENTITY_MIN_CONF", "FRC_IDENTITY_MIN_BOX_W"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FRC_IDENTITY_ENDVIEW", "1")
    monkeypatch.setenv("FRC_VIEWS_TAGS", "normal")
    detect.table([r for i in range(A - 20, B + 20) for r in rows_of(i)]).to_csv(out / "m/detections.csv", index=False)
    return "m"


def keep(m):
    p, det = None, Det()
    p = KC.Crops(m, det)
    for lo in range(A - 20, B + 20, 16):
        idx = list(range(lo, min(lo + 16, B + 20)))
        fr = [picture(i) for i in idx]
        for i, f in zip(idx, fr):
            p.add(i, f)
        p.flushed(idx, fr, [r for i in idx for r in rows_of(i)])
    return p.finish()


def test_kept_crops_equal_the_videos_and_are_used_once(match):
    assert keep(match).startswith("ok") and KC.path(match).exists()
    s = I.settings()
    d, sel = I.select_crops(match, s)
    a, b = d.copy(), d.copy()
    crops, (df, ec, pose, tm) = KC.take(match, a, s, sel, True)
    df2, ec2, pose2, _, crops2 = EV.detect_and_pose(match, A, B, main_d=b)
    assert len(crops) == len(d) > 50 and all(np.array_equal(x, y) for x, y in zip(crops, crops2, strict=True))
    assert len(ec) > 50 and all(np.array_equal(x, y) for x, y in zip(ec, ec2, strict=True))
    pd.testing.assert_frame_equal(a, b)
    pd.testing.assert_frame_equal(df, df2)
    assert pose == pose2 and tm["kept"]
    assert not KC.path(match).exists() and KC.take(match, a, s, sel, True) is None


@pytest.mark.parametrize("what", ["step", "period", "video", "box", "broken"])
def test_what_does_not_fit_is_left_to_the_video(match, monkeypatch, what):
    keep(match)
    s = I.settings()
    d, sel = I.select_crops(match, s)
    if what == "step":
        s = dict(s, step=5)
    elif what == "period":
        sel = dict(sel, match_end=B + 1)
    elif what == "video":
        cfg.video_path(match).write_bytes(b"another")
    elif what == "box":
        d.loc[0, "x0"] -= 40
    else:
        KC.path(match).write_bytes(b"no pickle")
    assert KC.take(match, d, s, sel, True) is None and not KC.path(match).exists() and "cx0" not in d


def test_off_by_default_and_an_old_file_goes(match, monkeypatch):
    monkeypatch.delenv(KC.ENV, raising=False)
    assert not KC.enabled()
    keep(match)
    d = Det()
    d.fast = False
    with pytest.raises(RuntimeError, match="another detector"):
        KC.Crops(match, d)
    assert not KC.path(match).exists()


# ------------------------------------------------------------------ the matcher's pictures
def look(m, tap=True):
    from frc_vision_scout import identity_match_model as MM

    p = KC.Looks(m)
    for lo in range(A - 20, B + 20, 16):
        idx = list(range(lo, min(lo + 16, B + 20)))
        p.flushed(idx, [picture(i) for i in idx], [r for i in idx for r in rows_of(i)])
    assert p.finish().startswith("ok")
    d = pd.read_csv(cfg.WORK_DIR.parent / "out/m/detections.csv")
    d = d[d.frame.between(A, B) & ((d.frame - A) % 15 == 0)]
    return [dict(frame=int(r.frame), box=(r.x0, r.y0, r.x1, r.y1)) for r in d.itertuples()], MM


def test_the_matchers_pictures_are_those_from_the_video(match):
    rows, MM = look(match)
    got = KC.take_looks(match, A, B, 2.0, rows)
    assert len(got) == len(rows) > 50 and not KC.looks_path(match).exists()
    for r, g in zip(rows, got):
        assert (MM.jpeg(g) == MM.jpeg(MM.cut(picture(r["frame"])[:540], r["box"])[0])).all()


@pytest.mark.parametrize("what", ["period", "rate", "box", "broken", "missing"])
def test_a_picture_that_does_not_fit_is_left_to_the_video(match, what, capsys):
    rows, _ = look(match)
    a, rate = A, 2.0
    if what == "period":
        a += 15
    elif what == "rate":
        rate = 3.0
    elif what == "box":
        rows[7]["box"] = (rows[7]["box"][0] + .1, *rows[7]["box"][1:])
    elif what == "broken":
        KC.looks_path(match).write_bytes(b"nonsense")
    else:
        KC.looks_path(match).unlink()
    assert KC.take_looks(match, a, B, rate, rows) is None and not KC.looks_path(match).exists()
    assert ("not used" in capsys.readouterr().out) == (what != "missing")
