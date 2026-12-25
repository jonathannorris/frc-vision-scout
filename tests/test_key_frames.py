"""The check sheet's pictures from the video's key frames (video.read_key_frames) and the frames picked for it."""
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import interlace, layout, video
from frc_vision_scout import track as T
from frc_vision_scout import track_appearance as TA


@pytest.fixture
def clip(tmp_path, monkeypatch):
    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg here")
    p = tmp_path / "v.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=60:d=2", "-c:v", "libx264", "-preset", "ultrafast", "-bf", "2",
                        "-g", "15", "-pix_fmt", "yuv420p", str(p)], capture_output=True)
    if r.returncode:
        pytest.skip("this ffmpeg has no libx264")
    monkeypatch.setattr(video, "video_path", lambda m: p)
    monkeypatch.setattr(video, "video_frame_step", lambda m: 2)
    monkeypatch.setattr(video, "match_spec", lambda m: layout.STANDARD)
    monkeypatch.setattr(interlace, "parts", lambda m: ())
    return p


def test_key_frames_are_the_same_pictures_as_opencvs(clip):
    keys = video.key_frames("m")
    assert sorted(keys) == [0, 15, 30, 45] and list(keys.values()) == [0, 2, 4, 6]      # file frames 0, 30, 60, 90; those between are no analysis frames
    want = dict(video.iter_frames_selected("m", [15, 45]))
    got = video.read_key_frames("m", [15, 45])
    assert sorted(got) == [15, 45] and all(np.abs(got[f].astype(int) - want[f]).max() <= 2 for f in got)


def test_a_broken_video_raises(clip):
    clip.write_bytes(clip.read_bytes()[:3000])
    with pytest.raises(Exception):
        video.read_key_frames("m", [0])


def table():
    n = 600
    row = lambda s, y: pd.DataFrame(dict(frame=range(n), slot=s, status="detected", det_conf=.9, x_m=np.linspace(1, 9, n), y_m=y, x0=10., x1=60., y0=10., y1=60.))      # noqa: E731
    return pd.concat([row("R1", 1.0), row("R2", 5.0)], ignore_index=True)


def test_the_sheet_takes_any_frame_when_the_key_frames_fail_or_are_few(monkeypatch):
    tr = table()
    monkeypatch.setattr(TA, "grab_frames", lambda m, f: {i: "video" for i in f})
    monkeypatch.setattr(video, "key_frames", lambda m: {i: i // 20 for i in range(0, 600, 20)})
    monkeypatch.setattr(video, "read_key_frames", lambda m, f: {i: np.zeros((1080, 4, 3)) for i in f})
    monkeypatch.delenv("FRC_SHEET_FRAMES", raising=False)
    picks, img = TA.sheet_pictures("m", tr, ["R1", "R2"], 10)
    assert all(len(v) == 10 and not any(f % 20 for f in v) for v in picks.values()) and set(img) == {f for v in picks.values() for f in v}
    full = {s: TA.pick_sheet_frames(tr, s, 10) for s in ("R1", "R2")}
    monkeypatch.setenv("FRC_SHEET_FRAMES", "all")
    assert TA.sheet_pictures("m", tr, ["R1", "R2"], 10)[0] == full
    monkeypatch.delenv("FRC_SHEET_FRAMES")
    monkeypatch.setattr(video, "read_key_frames", lambda m, f: 1 / 0)
    picks, img = TA.sheet_pictures("m", tr, ["R1", "R2"], 10)
    assert picks == full and set(img.values()) == {"video"}
    monkeypatch.setattr(video, "key_frames", lambda m: {i: 0 for i in range(0, 600, 60)})
    assert TA.sheet_pictures("m", tr, ["R1", "R2"], 10)[0] == full


def test_the_passes_of_a_run_share_what_is_alike_and_no_more(monkeypatch):
    made = []

    def passes(m, *a, **k):
        x = [T._once("start", lambda: made.append(m) or {"d": [1]}) for _ in range(3)]
        x[0]["d"].append(2)      # a pass may change what it got
        assert [len(y["d"]) for y in x] == [2, 1, 1]
        if m == "bad":
            raise RuntimeError
        return m

    monkeypatch.setattr(T, "run_passes", passes)
    assert T.run("a") == "a" and T.run("b") == "b"
    with pytest.raises(RuntimeError):
        T.run("bad")
    assert made == ["a", "b", "bad"] and T._SAME is None
    assert T._once("x", lambda: 5) == 5 and T._SAME is None
