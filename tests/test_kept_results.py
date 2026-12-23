"""Kept results (FRC_KEEP_SIGHTINGS, docs/vast-rematch.md): the shots stage's ball sightings are stored whole and read back the same, also without the video;
the frame rate of a match whose video is gone comes from its status.json."""
import json
from fractions import Fraction

import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import shots_detect as SD

M = "2026zzz_qm1"
BLOBS = [(f, [(f + 0.1234567890123, 200.5, 30 + f, 6, 7)] * (f % 3)) for f in range(10, 40)]


@pytest.fixture
def match(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "VIDEO_DIR", tmp_path / "videos")
    monkeypatch.delenv("FRC_NAS_DIR", raising=False)
    monkeypatch.setenv("FRC_KEEP_SIGHTINGS", "1")
    monkeypatch.setenv("FRC_SHOTS_AREA_MAX", "0")
    for c in (cfg._FPS_CACHE, cfg._STEP_CACHE):
        c.clear()
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / f"{M}.mp4").write_bytes(b"video")
    (tmp_path / "out" / M).mkdir(parents=True)
    (tmp_path / "out" / M / "match.json").write_text('{"video_frame_step": 1}')
    calls = []

    def finder(match_id, a, b, progress=0):
        calls.append((a, b))
        yield from ((f, bl) for f, bl in BLOBS if a <= f < b)
    monkeypatch.setattr(SD, "_detect_blobs", finder)
    return tmp_path, calls


def test_kept_once_and_the_same(match):
    root, calls = match
    assert list(SD.detect_blobs(M, 10, 40)) == BLOBS
    assert (root / "work" / M / "shots" / SD.KEPT_FILE).exists()
    assert list(SD.detect_blobs(M, 12, 30)) == [x for x in BLOBS if 12 <= x[0] < 30] and len(calls) == 1
    list(SD.detect_blobs(M, 5, 40))                       # a longer range than kept: searched again
    assert len(calls) == 2


def test_without_the_video(match, monkeypatch):
    root, calls = match
    list(SD.detect_blobs(M, 10, 40))
    (root / "videos" / f"{M}.mp4").unlink()
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    assert list(SD.detect_blobs(M, 10, 40)) == BLOBS and len(calls) == 1


def test_another_video_or_setting_is_not_used(match, monkeypatch):
    root, calls = match
    list(SD.detect_blobs(M, 10, 40))
    monkeypatch.setenv("FRC_SHOTS_AREA_MAX", "900")
    list(SD.detect_blobs(M, 10, 40))
    (root / "videos" / f"{M}.mp4").write_bytes(b"another video")
    list(SD.detect_blobs(M, 10, 40))
    assert len(calls) == 3


def test_off_by_default(match, monkeypatch):
    root, calls = match
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    assert list(SD.detect_blobs(M, 10, 40)) == BLOBS
    assert not (root / "work" / M / "shots" / SD.KEPT_FILE).exists()


@pytest.mark.parametrize("noted, want", [(29.97, Fraction(30000, 1001)), (60.0, Fraction(60)), (59.9401, Fraction(60000, 1001)), (29.75, Fraction(119, 4))])
def test_frame_rate_without_the_video(match, noted, want):
    root, _ = match
    (root / "videos" / f"{M}.mp4").unlink()
    (root / "out" / M / "status.json").write_text(json.dumps({"info": {"video": {"native_fps": noted}}}))
    assert cfg.native_fps_fraction(M) == want


def test_alliance_view_sightings_are_kept_whole(match, monkeypatch):
    import numpy as np

    from frc_vision_scout import view_balls as VB

    root, _ = match
    rng, calls = np.random.default_rng(1), []
    D = np.c_[np.repeat(np.arange(10, 40), 3), rng.random((90, 11))].astype(np.float32)
    K = rng.integers(0, 256, (30, VB.MASK_SHAPE[0] * VB.MASK_SHAPE[1] // 8), dtype=np.uint8)

    def finder(m, a, b, workers=1, *area):
        calls.append((a, b))
        return D[(D[:, 0] >= a) & (D[:, 0] <= b)], K[a - 10:b - 9]
    monkeypatch.setattr(VB, "_search", finder)
    same = lambda got, a, b: np.array_equal(got[0], finder(M, a, b)[0]) and np.array_equal(got[1], K[a - 10:b - 9])      # noqa: E731
    assert same(VB.search(M, 10, 39), 10, 39)
    calls.clear()
    assert same(VB.search(M, 10, 39), 10, 39) and same(VB.search(M, 15, 30), 15, 30) and len(calls) == 2      # both calls are same()'s own
    (root / "videos" / f"{M}.mp4").unlink()
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    calls.clear()
    d, k = VB.search(M, 10, 39)
    assert np.array_equal(d, D) and np.array_equal(k, K) and not calls
    monkeypatch.setattr(VB, "PIECE_MIN", 21)              # other settings: searched again
    VB.search(M, 10, 39)
    assert calls == [(10, 39)]


def test_the_field_cameras_balls_are_kept_apart_from_the_alliance_views(match, monkeypatch):
    import numpy as np

    from frc_vision_scout import view_balls as VB

    root, _ = match
    calls = []

    def fake(match_id, first, last, workers=1, area=VB.SPLIT, raw=False):
        calls.append(area)
        d = np.zeros((last - first + 1, len(VB.COLUMNS)), np.float32)
        d[:, 0], d[:, 4] = np.arange(first, last + 1), area.mask[0]
        return d, np.zeros((len(d), area.mask[0] * area.mask[1] // 8), np.uint8)

    monkeypatch.setattr(VB, "_search", fake)
    a, b = VB.search(M, 10, 40), VB.search(M, 10, 40, area=VB.field_area(), raw=True)
    again = VB.search(M, 12, 30, area=VB.field_area(), raw=True)
    assert len(calls) == 2 and a[0][0, 4] != b[0][0, 4]
    assert np.array_equal(again[0], b[0][2:21]) and np.array_equal(again[1], b[1][2:21])
    assert {p.name for p in (root / "work" / M / "shots").glob("*.npz")} == {VB.KEPT_FILE, VB.KEPT_FIELD}
