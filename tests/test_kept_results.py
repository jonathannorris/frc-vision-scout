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


def _frame(f):
    """Balls flying over the field picture and the alliance views, under a title banner."""
    import cv2
    import numpy as np

    im = np.full((1080, 1920, 3), 90, np.uint8)
    im[15:68, 400:1500] = 32
    for x, y in ((200 + 9 * (f % 150), 300), (300 + 7 * (f % 90), 700), (1100 + 6 * (f % 120), 650)):
        cv2.circle(im, (x, y), 9, (40, 210, 230), -1)
    return im


@pytest.fixture
def drawn(match, monkeypatch):
    """The match with a drawn video of 700 frames; counts how often it is read."""
    from frc_vision_scout import video

    root, _ = match
    reads = []
    monkeypatch.setattr(video, "iter_frames",
                        lambda m, start=0, stop=None: (reads.append(start), ((f, _frame(f)) for f in range(start, min(stop, 700))))[1])
    return root, reads


def _same(a, b):
    import numpy as np

    return all(np.array_equal(x, y) for x, y in zip(a, b))


def test_alliance_views_and_field_picture_are_kept_from_one_pass(drawn, monkeypatch):
    from frc_vision_scout import view_balls as VB

    root, reads = drawn
    split, field = (VB.find(((f, _frame(f)) for f in range(700)), 0, 639, a) for a in (VB.SPLIT, VB.FIELD))
    assert len(split[0]) > 600 and len(field[0]) > 300
    assert _same(VB.search(M, 0, 639), split) and len(reads) == 1           # one pass for both pictures
    (root / "videos" / f"{M}.mp4").unlink()                                 # now everything comes from the files
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    assert _same(VB.search(M, 0, 639), split) and _same(VB.search(M, 0, 639, area=VB.FIELD), field)
    part = VB.search(M, 100, 199, area=VB.FIELD)
    assert _same(part, (field[0][(field[0][:, 0] >= 100) & (field[0][:, 0] <= 199)], field[1][100:200])) and len(reads) == 1
    grey = VB.kept_grey(M)
    assert (grey[20:60, 410:1490] == 255).all() and (grey[90:] == 0).all()


def test_two_halves_keep_the_same_field_picture(drawn):
    import numpy as np

    from frc_vision_scout import view_balls as VB

    whole, half = (VB._search(M, 0, 639, w, [VB.SPLIT], field=True) for w in (1, 2))
    assert _same(whole[0][0], half[0][0]) and whole[1] == half[1] and np.array_equal(whole[2], half[2])


def test_the_field_picture_is_added_to_older_kept_results(drawn):
    from frc_vision_scout import view_balls as VB

    root, reads = drawn
    want = VB.search(M, 0, 639)
    f = root / "work" / M / "shots" / VB.KEPT_FIELD
    f.unlink()
    assert _same(VB.search(M, 0, 639), want) and f.exists() and len(reads) == 2
    assert _same(VB.search(M, 0, 639), want) and len(reads) == 2
    assert VB._field_kept(M, 0, 639) and not VB._field_kept(M, 0, 700)


def test_without_the_switch_nothing_is_kept_and_only_the_alliance_views_are_searched(drawn, monkeypatch):
    from frc_vision_scout import view_balls as VB

    root, reads = drawn
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    made = []
    plain = VB.Finder
    monkeypatch.setattr(VB, "Finder", lambda *a, **k: (made.append((a[2], k)), plain(*a, **k))[1])
    want = plain(0, 639)
    for i in range(700):
        want.add(i, _frame(i))
    assert _same(VB.search(M, 0, 639), want.done()) and made == [(VB.SPLIT, {})]
    assert not list((root / "work").rglob("*sightings.npz"))


def test_houstons_field_camera_is_kept_as_finished_balls(match, monkeypatch):
    """The "cmp2026" layout searches its field camera in raw frames: another area, kept as balls and masks."""
    import numpy as np

    from frc_vision_scout import view_balls as VB

    root, _ = match
    area, rng, calls = VB.field_area(), np.random.default_rng(1), []
    D = np.c_[np.repeat(np.arange(10, 40), 3), rng.random((90, 11))].astype(np.float32)
    K = rng.integers(0, 256, (30, area.mask[0] * area.mask[1] // 8), dtype=np.uint8)

    def finder(m, a, b, workers, areas, raw=False, field=False):
        calls.append((tuple(areas), raw, field))
        return [(D[(D[:, 0] >= a) & (D[:, 0] <= b)], K[a - 10:b - 9])], [], None
    monkeypatch.setattr(VB, "_search", finder)
    assert _same(VB.search(M, 10, 39, area=area, raw=True), (D, K)) and calls == [((area,), True, False)]
    (root / "videos" / f"{M}.mp4").unlink()
    assert _same(VB.search(M, 10, 39, area=area, raw=True), (D, K)) and len(calls) == 1
    assert (root / "work" / M / "shots" / VB.KEPT_FIELD).exists() and not (root / "work" / M / "shots" / VB.KEPT_FILE).exists()


def test_without_keeping_the_field_picture_rides_along_when_asked(drawn, monkeypatch):
    from frc_vision_scout import view_balls as VB

    _, reads = drawn
    split, field = (VB.find(((f, _frame(f)) for f in range(700)), 0, 639, a) for a in (VB.SPLIT, VB.FIELD))
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    monkeypatch.setattr(VB, "_HELD", {})
    assert _same(VB.search(M, 0, 639, field_too=True), split) and _same(VB.search(M, 0, 639, area=VB.FIELD), field)
    assert len(reads) == 1 and (VB.kept_grey(M)[20:60, 410:1490] == 255).all()
