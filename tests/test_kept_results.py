"""Kept results (FRC_KEEP_SIGHTINGS, docs/vast-rematch.md): the shots stage's ball sightings are stored whole and read back the same, also without the video;
the frame rate of a match whose video is gone comes from its status.json."""
import json
import threading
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


def test_no_video_and_sightings_that_do_not_fit_is_an_error(match, monkeypatch):
    """It used to go on with no frame at all, and wrote a match without a single scoring attempt over the good tables."""
    root, calls = match
    list(SD.detect_blobs(M, 10, 40))
    (root / "videos" / f"{M}.mp4").unlink()
    for keep in ("", "1"):
        monkeypatch.setenv("FRC_KEEP_SIGHTINGS", keep)
        assert list(SD.detect_blobs(M, 10, 40)) == BLOBS
        with pytest.raises(RuntimeError, match="do not fit"):      # more frames than were kept
            list(SD.detect_blobs(M, 5, 40))
        monkeypatch.setenv("FRC_SHOTS_AREA_MAX", "900")            # another setting
        with pytest.raises(RuntimeError, match="do not fit"):
            list(SD.detect_blobs(M, 10, 40))
        monkeypatch.setenv("FRC_SHOTS_AREA_MAX", "0")
    (root / "work" / M / "shots" / SD.KEPT_FILE).unlink()
    with pytest.raises(RuntimeError, match="no kept sightings"):
        list(SD.detect_blobs(M, 10, 40))
    assert len(calls) == 1


def test_the_counter_does_not_count_a_missing_picture(drawn, monkeypatch):
    from frc_vision_scout import view_balls as VB

    root, reads = drawn
    VB.search(M, 100, 300)
    (root / "videos" / f"{M}.mp4").unlink()
    for area in (VB.SPLIT, VB.FIELD):
        assert len(VB.search(M, 100, 300, area=area)[0])
        with pytest.raises(RuntimeError, match="do not fit"):
            VB.search(M, 50, 300, area=area)
    assert len(reads) == 1


def test_two_runs_do_not_share_a_temporary_file(match, monkeypatch):
    import os

    import numpy as np

    seen, real = [], np.savez
    monkeypatch.setattr(np, "savez", lambda p, **k: (seen.append(p.name), real(p, **k)))
    col = SD.BlobCollector(M, threads=0)
    assert col.close(True).endswith(SD.SHARED_FILE) and str(os.getpid()) in seen[0]
    assert [f.name for f in (match[0] / "work" / M / "shots").iterdir()] == [SD.SHARED_FILE]


def test_pictures_need_no_video_but_the_review_video_does(match, monkeypatch):
    """The batch only draws pictures; its check asked for the video, and the export behind it never ran."""
    from frc_vision_scout import cli

    root, _ = match
    monkeypatch.setattr(cli, "_od", lambda m: root / "out" / m)
    (root / "videos" / f"{M}.mp4").unlink()
    for f in ("overlay.csv", "overlay_summary.json", "tracks.csv"):
        (root / "out" / M / f).write_text("")
    cli.check_inputs("render", M, video=False)
    with pytest.raises(SystemExit, match="put the match video"):
        cli.check_inputs("render", M)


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


@pytest.mark.parametrize("tall", [False, True])
def test_raw_field_camera_is_kept_too(match, monkeypatch, tall):
    import numpy as np

    from frc_vision_scout import layout, video
    from frc_vision_scout import view_balls as VB

    root, _ = match
    reads = []
    monkeypatch.setattr(video, "_iter_raw", lambda m, step, start, stop: (reads.append(start), ((f, _frame(f)) for f in range(start, min(stop, 400))))[1])
    monkeypatch.setattr(VB, "woven", lambda *a: False)
    if tall:
        (root / "out" / M / "match.json").write_text(json.dumps({"video_frame_step": 1, "broadcast": {"field_tall": [0, 541]}}))
    area = VB.field_area(layout.match_spec(M) if tall else None)
    got = VB.search(M, 0, 339, area=area, raw=True)
    assert len(got[0]) > 300 and len(reads) == 1
    (root / "videos" / f"{M}.mp4").unlink()
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    again = VB.search(M, 20, 99, area=area, raw=True)
    assert np.array_equal(again[0], got[0][(got[0][:, 0] >= 20) & (got[0][:, 0] <= 99)]) and np.array_equal(again[1], got[1][20:100])
    assert len(reads) == 1 and not (root / "work" / M / "shots" / VB.KEPT_FILE).exists()


def test_without_keeping_the_field_picture_rides_along_when_asked(drawn, monkeypatch):
    from frc_vision_scout import view_balls as VB

    _, reads = drawn
    split, field = (VB.find(((f, _frame(f)) for f in range(700)), 0, 639, a) for a in (VB.SPLIT, VB.FIELD))
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS")
    monkeypatch.setattr(VB, "_HELD", {})
    assert _same(VB.search(M, 0, 639, field_too=True), split) and _same(VB.search(M, 0, 639, area=VB.FIELD), field)
    assert len(reads) == 1 and (VB.kept_grey(M)[20:60, 410:1490] == 255).all()


def _content(f):
    """A kept file's arrays, the packed yellow unpacked: how hard it was packed does not matter."""
    import zlib

    import numpy as np

    with np.load(f, allow_pickle=False) as z:
        got = {k: (z[k].dtype.str, z[k].shape, z[k].tobytes()) for k in z.files if k not in ("yellow", "ends")}
        if "yellow" in z.files:
            y, e = z["yellow"].tobytes(), np.r_[0, z["ends"]]
            got["yellow"] = [zlib.decompress(y[a:b]) if b > a else b"" for a, b in zip(e, e[1:])]
    return got


@pytest.mark.parametrize("raw", [False, True])
def test_frames_that_another_reads_give_the_same_files(drawn, monkeypatch, raw):
    from frc_vision_scout import video
    from frc_vision_scout import view_balls as VB

    root, _ = drawn
    monkeypatch.setattr(video, "_iter_raw", lambda m, step, start, stop: ((f, _frame(f)) for f in range(start, min(stop, 700))))
    monkeypatch.setattr(VB, "woven", lambda *a: False)
    area, shots = VB.field_area() if raw else VB.SPLIT, root / "work" / M / "shots"
    VB.search(M, 200, 500, area=area, raw=raw)
    want = {f.name: _content(f) for f in shots.glob("*_sightings.npz")}
    assert len(want) == (1 if raw else 2)
    for f in shots.glob("*_sightings.npz"):
        f.unlink()
    s = VB.Sightings(M, 200, 500, area, raw)
    for i in range(16, 690):
        f = _frame(i)
        s.add(i, f if raw else None, None if raw else f)
    s.finish()
    assert {f.name: _content(f) for f in shots.glob("*_sightings.npz")} == want
    for f in shots.glob("*_sightings.npz"):
        f.unlink()
    s = VB.Sightings(M, 200, 500, area, raw)                      # each part in a thread of its own, one well ahead of the other
    feeds = s.feeds()
    assert len(feeds) == (1 if raw else 2)

    def feed(k):
        for i in range(16, 690):
            f = _frame(i)
            feeds[k](i, f if raw else None, None if raw else f)
        done.append(k)

    done: list = []
    threads = [threading.Thread(target=feed, args=(k,)) for k in range(len(feeds))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    assert len(done) == len(feeds)
    s.finish()
    assert {f.name: _content(f) for f in shots.glob("*_sightings.npz")} == want
    if not raw:                                                    # one of the two did not get to the end of the match
        s = VB.Sightings(M, 200, 500, area, raw)
        for i in range(16, 690):
            s.feeds()[0](i, None, _frame(i))
        with pytest.raises(ValueError):
            s.finish()
    s = VB.Sightings(M, 200, 500, area, raw)                      # not all of the match, or not from its beginning
    for i in range(16, 480):
        s.add(i, _frame(i), _frame(i))
    with pytest.raises(ValueError):
        s.finish()
    with pytest.raises(ValueError):
        VB.Sightings(M, 200, 500, area, raw).add(90, _frame(90), _frame(90))


def test_what_is_kept_is_not_looked_for_again(drawn, monkeypatch):
    from frc_vision_scout import batch, layout, views
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    monkeypatch.setattr(VL, "_match_frames", lambda m: (0, 639))
    monkeypatch.setattr(layout, "match_spec", lambda m: layout.STANDARD)
    monkeypatch.setattr(views, "match_views", lambda m: {})
    monkeypatch.setenv("FRC_VIEW_LAUNCHES_WORKERS", "1")
    assert batch.balls_early(M, 2)
    VL.find_balls(M)
    assert not batch.balls_early(M, 2)


def test_the_field_picture_is_left_out_when_nobody_reads_it(drawn, monkeypatch):
    """FRC_KEEP_FIELD_SIGHTINGS=0: the views' file is the same, nothing reads the video again for the other one, and passes still get theirs."""
    from frc_vision_scout import batch, layout, views
    from frc_vision_scout.seasons.y2026 import view_balls as VB, view_launches as VL

    root, reads = drawn
    shots = root / "work" / M / "shots"
    monkeypatch.delenv("FRC_VIEW_PASSES", raising=False)
    monkeypatch.setattr(VL, "_match_frames", lambda m: (0, 639))
    monkeypatch.setattr(layout, "match_spec", lambda m: layout.STANDARD)
    monkeypatch.setattr(views, "match_views", lambda m: {})
    monkeypatch.setenv("FRC_VIEW_LAUNCHES_WORKERS", "1")

    def tapped():
        s = VL.sightings(M)
        for i in range(700):
            s.add(i, None, _frame(i))
        s.finish()
        got = {f.name: f.read_bytes() for f in shots.glob("*_sightings.npz")}
        return got

    both = tapped()
    assert set(both) == {VB.KEPT_FILE, VB.KEPT_FIELD} and not batch.balls_early(M, 2)
    for f in shots.glob("*_sightings.npz"):
        f.unlink()
    monkeypatch.setenv(VB.FIELD_ENV, "0")
    alone = tapped()
    assert set(alone) == {VB.KEPT_FILE} and _content(shots / VB.KEPT_FILE) and alone[VB.KEPT_FILE] == both[VB.KEPT_FILE]
    assert not batch.balls_early(M, 2)                            # nothing left to do
    VB.search(M, 0, 639)
    assert not reads and not (shots / VB.KEPT_FIELD).exists()      # and the counter does not go to the video either
    (shots / VB.KEPT_FILE).unlink()
    VL.find_balls(M)
    assert len(reads) == 1 and {f.name for f in shots.glob("*_sightings.npz")} == {VB.KEPT_FILE}
    monkeypatch.setenv("FRC_VIEW_PASSES", "1")
    assert batch.balls_early(M, 2)
    VB.search(M, 0, 639)
    assert len(reads) == 2 and (shots / VB.KEPT_FIELD).read_bytes() == both[VB.KEPT_FIELD]
