"""Tests for experiment 105: the decoder's thread cap, the detector's frame window, one pass over the video for several stages
(one_pass.py) and the balls looked for early in the batch. Synthetic frames only.

    PYTHONPATH=src .venv/bin/python data/work/exp70_low_camera_rerun_20261219/scripts/run_tests_nopytest.py tests/test_one_pass.py
"""
import json
import types

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import batch, batch_matcher, detect, headings, one_pass, shots_detect, track_appearance, video


def _summary(tmp_path, monkeypatch, start=500, end=5000, total=6430):
    monkeypatch.setattr(detect, "out_dir", lambda m: tmp_path)
    (tmp_path / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": start, "match_end": end}, "frames_total": total}))


def test_same_pictures_with_any_number_of_threads(tmp_path, monkeypatch):
    import cv2

    p = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 180))
    rng = np.random.default_rng(1)
    for i in range(40):
        w.write(cv2.resize(rng.integers(0, 255, (18, 32, 3), np.uint8), (320, 180)))
    w.release()
    got = {}
    for n in ("0", "1", "4"):
        monkeypatch.setenv("FRC_DECODE_THREADS", n)
        cap, fr = video.open_video(p), []
        while (x := cap.read())[0]:
            fr.append(x[1])
        got[n] = np.array(fr)
    assert len(got["0"]) == 40 and np.array_equal(got["0"], got["1"]) and np.array_equal(got["0"], got["4"])


def test_detector_window_is_whole_batches_around_the_match(tmp_path, monkeypatch):
    _summary(tmp_path, monkeypatch)
    monkeypatch.delenv("FRC_DETECT_WHOLE_VIDEO", raising=False)
    a, b = detect.frames_to_read("m", 6430, 16)
    assert a % 16 == 0 and b % 16 == 0 and 500 - 300 - 16 < a <= 200 and 5300 <= b < 5316
    assert detect.frames_to_read("m", 5100, 16)[1] == 5100                  # the video ends first: its last batch is as short as before
    _summary(tmp_path, monkeypatch, start=100)
    assert detect.frames_to_read("m", 6430, 16)[0] == 0
    monkeypatch.setenv("FRC_DETECT_WHOLE_VIDEO", "1")
    assert detect.frames_to_read("m", 6430, 16) == (0, 6430)
    monkeypatch.delenv("FRC_DETECT_WHOLE_VIDEO")
    (tmp_path / "overlay_summary.json").unlink()
    assert detect.frames_to_read("m", 6430, 16) == (0, 6430)


@pytest.mark.parametrize("fps", [25.0, 30000 / 1001, 30.0, 45.0])
def test_enough_is_read_after_the_buzzer_for_everybody(tmp_path, monkeypatch, fps):
    """The fuel's searches are the last to need a picture: the attempts' (shots.stream_window) and that of the fuel in flight (view_balls.Pass)."""
    from frc_vision_scout import config, stalls
    from frc_vision_scout.seasons.y2026 import shots, view_balls

    monkeypatch.delenv("FRC_DETECT_AFTER", raising=False)
    monkeypatch.setattr(config, "FPS", fps)
    _summary(tmp_path, monkeypatch, start=500, end=5000, total=10 ** 5)
    monkeypatch.setattr(shots, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(shots, "video_frames", lambda m: 10 ** 5)
    mac, card = types.SimpleNamespace(fast=False, device="mps"), types.SimpleNamespace(fast=True, device="cuda:0")
    last = detect.frames_to_read("m", 10 ** 5, 8, detect.after_end(mac))[1]
    assert last >= shots.stream_window("m")[1] + shots_detect.H                     # the frames Balls takes
    assert last >= view_balls.Pass(500, 5000, []).hi                                # those Fuel takes
    assert detect.after_end(mac) >= 60 + stalls.SPLIT_RUN and last < 5000 + 260     # the replay compared by the stall rule; and not the 300 of before
    assert detect.frames_to_read("m", 10 ** 5, 8)[0] == detect.frames_to_read("m", 10 ** 5, 8, detect.after_end(mac))[0]
    assert detect.after_end(card) == detect.AROUND == 300                           # the home PC's path reads what it read
    monkeypatch.setenv("FRC_DETECT_AFTER", "300")
    assert detect.after_end(mac) == 300


class _Det:
    """One box per frame, from the frame's own first pixel."""
    fast = False

    def default_batch(self):
        return 16

    def detect_batch(self, frames):
        return [[dict(x0=100.04 + f[0, 0, 0], y0=200.0, x1=190.06 + f[0, 0, 0], y1=290.0, alliance="red", conf=0.91239, bx=140.0, by=280.0)] for f in frames]


def _frames(n):
    rng = np.random.default_rng(0)
    for i in range(n):
        f = np.zeros((1080, 1920, 3), np.uint8)
        f[180:300, 90:460] = np.repeat(np.repeat(rng.integers(0, 255, (6, 37, 3), np.uint8), 20, 0), 10, 1)
        f[0, 0, 0] = i
        yield i, f


def _selected(m, want, start, stop, side_views=False, seen=None):
    for i, f in _frames(60):
        if i in set(want):
            if seen:
                seen(i, f, f)
            yield i, f


def test_detect_run_hands_on_every_frame_and_row(tmp_path, monkeypatch):
    _summary(tmp_path, monkeypatch, start=0, end=20)
    monkeypatch.setattr(detect, "AROUND", 10)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": 60})
    monkeypatch.setattr(detect, "detect_band", lambda m: (0, 540))
    monkeypatch.setattr(detect, "iter_frames_selected", _selected)
    seen, rows, early = [], [], []
    taps = types.SimpleNamespace(add=lambda i, fr: seen.append(i), seen=lambda i, raw, fr: early.append(i), flushed=lambda idx, fr, r: rows.append((idx, len(fr), r)))
    p = detect.run("m", det=_Det(), taps=taps)
    d = pd.read_csv(p)
    assert seen == early == list(range(32)) == d.frame.tolist()                      # 20 + 10, up to a whole batch
    assert [len(x[0]) for x in rows] == [16, 16] == [x[1] for x in rows]
    pd.testing.assert_frame_equal(detect.table([r for x in rows for r in x[2]]), d)


def test_colours_batch_by_batch_equal_one_pass_over_the_file():
    fr = list(_frames(40))
    det = _Det().detect_batch([f for _, f in fr])
    raw = detect.table([dict(frame=i, **d) for (i, _), ds in zip(fr, det) for d in ds])
    k, f = track_appearance.features_of(iter(fr), raw)
    parts = [track_appearance.features_of(fr[a:a + 16], raw[(raw.frame >= a) & (raw.frame < a + 16)]) for a in (0, 16, 32)]
    assert len(k) == 40 and k == [x for p in parts for x in p[0]] and np.array_equal(np.array(f), np.array([x for p in parts for x in p[1]]))


def test_headings_cut_live_equal_cut_from_the_file(tmp_path, monkeypatch):
    def boxes(m, step=6, views=True, det=None):
        d = det if det is not None else whole
        d = d[(d.frame % step == 0) & (d.conf >= .3)]
        return (pd.DataFrame(dict(frame=d.frame.to_numpy(int), cam=0, bu=d.bx.to_numpy(float), bv=d.by.to_numpy(float), ppm=70.0)),
                {"phase": 0, "start": 0, "end": 60, "step": step})
    monkeypatch.setattr(headings, "boxes", boxes)
    monkeypatch.setattr("frc_vision_scout.views.match_views", lambda m: None)
    monkeypatch.setattr(headings.LiveTap, "GROUP", 4)
    fr = list(_frames(60))
    rows = [dict(frame=i, **d) for (i, _), ds in zip(fr, _Det().detect_batch([f for _, f in fr])) for d in ds]
    whole = detect.table(rows)
    T = boxes("m")[0]
    c = headings.Cutter("m", T)
    for i, f in fr:
        c.add(i, f)
    tap = headings.LiveTap("m", None, None)
    for a in range(0, 60, 16):
        tap.flushed([i for i, _ in fr[a:a + 16]], [f for _, f in fr[a:a + 16]], rows[a:a + 16])
    assert len(T) == 10 and np.array_equal(tap.field_tiles(T), c.tiles) and c.tiles.std() > 10


def _live_and_whole(monkeypatch, change=lambda d: d, live=lambda d: d):
    """field_tiles() of a pass over 60 frames, its scales changed by live(), against a table of the whole file changed by change(); and the pictures cut with that table."""
    rng = np.random.default_rng(3)
    ppm = rng.uniform(40, 160, 60)

    def boxes(m, step=6, views=True, det=None):
        d = det if det is not None else whole
        d = d[(d.frame % step == 0) & (d.conf >= .3)]
        t = pd.DataFrame(dict(frame=d.frame.to_numpy(int), cam=0, bu=d.bx.to_numpy(float) + 300, bv=d.by.to_numpy(float) - 40, ppm=ppm[d.frame.to_numpy(int)]))
        return (live if det is not None else change)(t), {"phase": 0, "start": 0, "end": 60, "step": step}
    monkeypatch.setattr(headings, "boxes", boxes)
    monkeypatch.setattr("frc_vision_scout.views.match_views", lambda m: None)
    monkeypatch.setattr(headings.LiveTap, "GROUP", 4)
    fr = list(_frames(60))
    rows = [dict(frame=i, **d) for (i, _), ds in zip(fr, _Det().detect_batch([f for _, f in fr])) for d in ds]
    whole = detect.table(rows)
    T = boxes("m")[0]
    c = headings.Cutter("m", T)
    for i, f in fr:
        c.add(i, f)
    tap = headings.LiveTap("m", None, None)
    for a in range(0, 60, 16):
        tap.flushed([i for i, _ in fr[a:a + 16]], [f for _, f in fr[a:a + 16]], rows[a:a + 16])
    return tap, T, c.tiles


def test_headings_from_the_pass_are_taken_when_only_the_last_digits_differ(monkeypatch):
    """The scale is the length of a product over all rows of a table, whose last digits depend on their number: 1e-13 between the pass's groups and the whole file."""
    def off(t):
        return t.assign(ppm=t.ppm + 2.6e-13 * np.where(np.arange(len(t)) % 2, 1, -1))
    tap, T, tiles = _live_and_whole(monkeypatch, live=off)
    got = tap.field_tiles(T)
    assert any((d[0].ppm.to_numpy() != T.ppm[T.frame.isin(d[0].frame)].to_numpy()).any() for d in tap.done)
    assert len(got) == 10 and got.tobytes() == tiles.tobytes() and tiles.std() > 10


@pytest.mark.parametrize("change", [
    lambda t: t.assign(bu=t.bu + .1 * (t.frame == 30)),            # another box: they are rounded to 0.1
    lambda t: t.assign(bv=t.bv - .1 * (t.frame == 54)),
    lambda t: t.assign(ppm=t.ppm + 1e-3 * (t.frame == 0)),         # another camera fit
    lambda t: t.assign(ppm=np.where(t.frame == 12, np.nan, t.ppm)),
    lambda t: t.assign(frame=t.frame + 6 * (t.frame == 54)),
    lambda t: t[t.frame != 24].reset_index(drop=True),
])
def test_headings_of_other_robots_than_the_files_are_refused(monkeypatch, change):
    tap, T, _ = _live_and_whole(monkeypatch)
    with pytest.raises(RuntimeError, match="not those of detections.csv"):
        tap.field_tiles(change(T))


def test_a_last_digit_that_moves_the_cut_by_a_pixel_is_a_difference():
    k = 1.5
    t = pd.DataFrame(dict(frame=[6], bu=[headings.TILE_CX * k + 400.5], bv=[300.0], ppm=[k * headings.PX_PER_M]))      # its left edge lies between two pixels
    up = t.assign(bu=t.bu + 1e-12)
    assert headings.place(*t[["bu", "bv", "ppm"]].to_numpy()[0]) != headings.place(*up[["bu", "bv", "ppm"]].to_numpy()[0])
    assert headings.same_cuts(t, t.copy()) and not headings.same_cuts(t, up)
    assert headings.same_cuts(t.assign(bu=t.bu + .2), up.assign(bu=up.bu + .2))


def test_a_part_that_fails_is_left_out_and_a_full_card_is_not(monkeypatch):
    class Part:
        def __init__(self, name, err=None):
            self.name, self.err, self.n, self.dropped = name, err, 0, False

        def add(self, i, fr):
            self.n += 1
            if self.err and i == 2:
                raise self.err

        def finish(self):
            return "ok"

        def drop(self):
            self.dropped = True
    t = one_pass.Taps.__new__(one_pass.Taps)
    good, bad = Part("views"), Part("colours", ValueError("no"))
    t.m, t.parts, t.out, t.after = "m", [good, bad], {}, one_pass.Inline()
    for i in range(5):
        t.add(i, None)
    assert good.n == 5 and bad.n == 3 and bad.dropped
    out = t.finish()
    assert out["views"] == "ok" and out["colours"].startswith("left to its own stage: ValueError")
    full = Part("views", RuntimeError("CUDA out of memory"))
    t.parts, t.out = [good, full], {}
    try:
        for i in range(5):
            t.add(i, None)
        raise AssertionError("a full card has to stop the pass")
    except RuntimeError as e:
        assert "out of memory" in str(e) and full.dropped and not good.dropped      # the thread that reads the video may still feed it; the caller drops the pass
    t.parts, t.out, t.after = [good, Part("colours", RuntimeError("CUDA out of memory"))], {}, one_pass.Behind()
    t.parts[1].flushed = lambda *a: t.parts[1].add(2, None)      # in the helper: it cannot wait for itself, the owner gets the error and ends the pass
    good.flushed = lambda *a: None
    t.flushed([0], [None], [])
    try:
        t.finish()
        raise AssertionError("a full card has to stop the pass")
    except RuntimeError as e:
        assert "out of memory" in str(e) and not good.dropped
    t.drop()
    assert good.dropped and not t.parts


def test_one_pass_is_the_queues_switch(monkeypatch):
    from frc_vision_scout import season_queue

    monkeypatch.delenv(one_pass.ENV, raising=False)
    assert not one_pass.enabled() and season_queue.DEFAULTS["one_pass"] is True


def _runner(monkeypatch, early=True):
    monkeypatch.setattr(batch, "balls_early", lambda m, w: early)
    r = types.SimpleNamespace(balls={}, cpu_q=[], phase={}, logs=[], a=types.SimpleNamespace(workers=2, trim="light", no_export=False), wanted=lambda s: True)
    r.push = lambda prio, kind, args: r.cpu_q.append((prio, len(r.cpu_q), kind, args))
    r.needs = lambda m, s, planned=(): s in ("shots", "fuel")
    r.log = r.logs.append
    M = batch_matcher.MatcherFirstMixin
    for f in ("balls_start", "balls_done", "mf_post"):
        setattr(r, f, types.MethodType(getattr(M, f), r))
    return r


def test_balls_early_never_beside_the_fuel_stage(monkeypatch):
    r = _runner(monkeypatch)
    r.balls_start("m")
    r.balls_start("m")
    assert [q[2] for q in r.cpu_q] == ["balls"]
    r.cpu_q.clear()                                # it runs
    r.mf_post("m")
    assert not r.cpu_q and r.phase["m"] == "post"      # the post task waits
    r.balls_done("m", {"seconds": 20.0})
    assert [q[2] for q in r.cpu_q] == ["post"] and not r.balls
    r = _runner(monkeypatch)                       # not begun when the match gets there: taken out again
    r.balls_start("m")
    r.mf_post("m")
    assert [q[2] for q in r.cpu_q] == ["post"] and not r.balls
    r = _runner(monkeypatch)                       # failed or finished before: nothing waits
    r.balls_start("m")
    r.cpu_q.clear()
    r.balls_done("m", {"stages": {}})
    r.mf_post("m")
    assert [q[2] for q in r.cpu_q] == ["post"]
    r = _runner(monkeypatch, early=False)
    r.balls_start("m")
    assert not r.cpu_q and not r.balls


def test_balls_early_only_where_they_are_kept(monkeypatch):
    from frc_vision_scout import layout, views

    has = [True]
    monkeypatch.setattr(views, "match_views", lambda m: {} if has[0] else None)
    monkeypatch.setattr(layout, "match_spec", lambda m: layout.STANDARD)
    monkeypatch.setenv("FRC_FUEL_FROM_VIEWS", "1")
    monkeypatch.delenv("FRC_BALLS_EARLY", raising=False)
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS", raising=False)
    assert not batch.balls_early("m", 2)
    monkeypatch.setenv("FRC_KEEP_SIGHTINGS", "1")
    assert batch.balls_early("m", 2) and not batch.balls_early("m", 1)
    has[0] = False                                  # one camera, nothing to count in yet: kept for a later counter
    assert batch.balls_early("m", 2)
    has[0] = True
    monkeypatch.setenv("FRC_BALLS_EARLY", "0")
    assert not batch.balls_early("m", 2)


def test_kept_blobs_from_the_pass_equal_the_stages_own(tmp_path, monkeypatch):
    H = shots_detect.H
    fr = [(i, f[:540]) for i, f in _frames(60)]
    for i, f in fr:
        f[200:207, 200 + 9 * i:207 + 9 * i] = (0, 220, 230)
    own = [(i, b) for i, b in shots_detect._blobs_from_frames(((i, f) for i, f in fr if 12 - H <= i < 40 + H), 12, amax=360) if i < 40]
    monkeypatch.setattr(shots_detect, "area_max", lambda m=None: 360)
    col = shots_detect.BlobCollector("m", threads=2)
    for i, f in fr:
        if max(0, 12 - H) <= i < 40 + H:
            col.give(i, f)
    assert [(i, b) for i, b in col.end() if 12 <= i < 40] == own and any(b for _, b in own)


def test_another_cameras_frames_reach_no_part_of_the_pass(tmp_path, monkeypatch):
    _summary(tmp_path, monkeypatch, start=0, end=20)
    (tmp_path / "other_camera.json").write_text(json.dumps({"frames": [[4, 6]]}))
    monkeypatch.setattr(detect, "AROUND", 10)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": 60})
    monkeypatch.setattr(detect, "detect_band", lambda m: (0, 540))
    monkeypatch.setattr(detect, "iter_frames_selected", _selected)
    rows = []
    d = pd.read_csv(detect.run("m", det=_Det(), taps=types.SimpleNamespace(add=lambda i, fr: None, flushed=lambda idx, fr, r: rows.extend(r))))
    assert not d.frame.isin([4, 5, 6]).any() and len(d) == 29 and [r["frame"] for r in rows] == d.frame.tolist()


def test_the_helper_holds_cut_outs_and_no_more_than_its_bound(monkeypatch):
    """What waits behind the detector owns its pixels (a view would keep the whole frame), and the detector waits when WAIT batches are behind."""
    import threading
    import time

    from frc_vision_scout import one_pass as OP

    monkeypatch.setattr(OP.Behind, "WAIT", 3)
    go, w = threading.Event(), OP.Behind()
    given = []

    def feed():
        for i in range(8):
            w.give(lambda i=i: (go.wait(10), i)[1])
            given.append(i)

    t = threading.Thread(target=feed)
    t.start()
    time.sleep(.3)
    assert len(given) == 3                  # one at work and two waiting; the fourth is held back
    go.set()
    t.join(10)
    assert w.results() == list(range(8))


def test_the_first_error_of_a_helper_ends_its_work():
    """Astra's case of 27 Dec 2026: every failed job kept its frame until the end of the match. Now the first error reaches the next give(), what waits is not begun, and one
    frame at most is kept."""
    import threading
    import weakref

    from frc_vision_scout import one_pass as OP

    class Frame:
        pass

    w, go, done, alive, given = OP.Behind(8), threading.Event(), [], [], 0

    def job(i, fr):
        go.wait(10)
        if i >= 3:
            raise ValueError(f"frame {i}")
        done.append(i)

    try:
        for i in range(120):
            fr = Frame()
            alive.append(weakref.ref(fr))
            if i == 7:
                go.set()
            w.give(job, i, fr)
            given += 1
            del fr
            if i > 7:
                w.jobs[-1].result(10)          # the helper is faster than the video
        raise AssertionError("no error")
    except ValueError as e:
        assert str(e) == "frame 3" and given <= 9
    assert done == [0, 1, 2]
    w.pool.shutdown()
    assert sum(r() is not None for r in alive) <= 2      # the one it failed with, and the one that was refused (this function's own)
    for again in (w.results, lambda: w.give(int)):
        try:
            again()
            raise AssertionError("no error")
        except ValueError as e:
            assert str(e) == "frame 3"


def test_an_error_after_the_last_frame_comes_out_at_the_end():
    from frc_vision_scout import one_pass as OP

    w = OP.Behind()
    w.give(lambda: 1 / 0)
    try:
        w.results()
        raise AssertionError("no error")
    except ZeroDivisionError:
        pass


def test_a_helper_that_drops_itself_does_not_wait_for_itself():
    from frc_vision_scout import one_pass as OP

    w = OP.Behind()
    w.give(w.drop)
    w.jobs[0].result(10)
    w.drop()
    assert w.error is None


@pytest.mark.parametrize("who", ["after", "files", "tags", "side views", "end views", "colours", "fuel 0", "fuel 1"])
def test_opencvs_settings_come_back_after_the_last_helper_has_ended(monkeypatch, who):
    """A pass that ends early while one of its helpers is in the middle of a call; one at a time, so that no other wait hides a missing one."""
    import threading
    import time

    import cv2

    from frc_vision_scout import identity_endview as EV, kept_crops as KC, one_pass as OP, side_views as SV, view_tags as VT, views as V

    monkeypatch.delenv("FRC_DETECT_OFFLOAD", raising=False)
    now, at_work, seen = [6], threading.Event(), []
    monkeypatch.setattr(cv2, "getNumThreads", lambda: now[0])      # a stand-in: on a Mac the real one does not follow the setting
    monkeypatch.setattr(cv2, "setNumThreads", lambda n: now.__setitem__(0, n))

    def slow(*a, **k):
        at_work.set()
        for _ in range(10):
            time.sleep(.01)
            seen.append(now[0])

    monkeypatch.setattr(VT, "scan", slow)
    monkeypatch.setattr(SV.TagReader, "_read", staticmethod(slow))
    t = object.__new__(OP.Taps)
    t.m, t.out, t.after, t.files, t.search = "m", {}, OP.Behind(), OP.Behind(), VT.Search()
    views, crops, colours, fuel = (object.__new__(c) for c in (OP.Views, KC.Crops, OP.Colours, OP.Fuel))
    views.vp, views.tap, crops.ev = object.__new__(V.ViewPass), None, object.__new__(EV.EndViews)
    views.vp.tags, crops.ev.tags, colours.work, fuel.behind = SV.TagReader(), SV.TagReader(), OP.Behind(), [OP.Behind(), OP.Behind()]
    t.parts = [views, crops, colours, fuel]
    t._hold_cv(1)
    picture = np.zeros((1080, 1920, 3), np.uint8)
    {"after": lambda: t.after.give(slow), "files": lambda: t.files.give(slow), "tags": lambda: t.search.add(3, (0, 0, 4, 4), picture),
     "side views": lambda: views.vp.tags.add(3, picture), "end views": lambda: crops.ev.tags.add(3, picture), "colours": lambda: colours.work.give(slow),
     "fuel 0": lambda: fuel.behind[0].give(slow), "fuel 1": lambda: fuel.behind[1].give(slow)}[who]()
    assert at_work.wait(10)
    t.drop()
    assert now == [6]
    time.sleep(.15)
    assert len(seen) >= 10 and set(seen) == {1}


def test_a_search_for_tags_that_failed_once_is_not_quietly_done_again(monkeypatch):
    from frc_vision_scout import view_tags as VT

    for v in ("", "off"):
        monkeypatch.setenv("FRC_DETECT_OFFLOAD", v)
        calls = []

        def scan(*a, **k):
            calls.append(1)
            if len(calls) == 1:
                raise MemoryError("once")
            return {"reads": [], "squares": []}

        monkeypatch.setattr(VT, "scan", scan)
        s = VT.Search()
        pic = s.add(3, (0, 0, 4, 4), np.zeros((8, 8, 3), np.uint8))
        for _ in range(2):                      # the tracker's cameras and the reader's
            try:
                pic.look()
                raise AssertionError("no error")
            except MemoryError as e:
                assert str(e) == "once"
        assert calls == [1] and s.add(4, (0, 0, 4, 4), np.zeros((8, 8, 3), np.uint8)).look() == {"reads": [], "squares": []}
        s.drop()


def test_the_parts_hand_on_no_view_of_a_frame(monkeypatch, tmp_path):
    from frc_vision_scout import identity_match_model as MM, one_pass as OP, track_appearance as TA

    fr = np.random.default_rng(5).integers(0, 255, (1080, 1920, 3), np.uint8)
    col, held = object.__new__(OP.Colours), []
    col.lo, col.hi, col.step = 0, 100, 1
    col.work = types.SimpleNamespace(give=lambda fn, parts: held.append((fn, parts)))
    boxes = [(100., 200., 180., 260.), (-6.4, -3.2, 40.5, 44.1), (1880.2, 500.3, 1931., 548.8), (50., 60., 58., 90.)]
    rows = [dict(frame=7, conf=.9, x0=a, y0=b, x1=c, y1=d, bx=a, by=d) for a, b, c, d in boxes]
    monkeypatch.setattr("frc_vision_scout.detect.table", pd.DataFrame)
    col.flushed([7], [fr], rows)
    (fn, parts), = held
    assert len(parts) == 3 and all(p.base is None and p.flags.owndata for _, two in parts for p in two)
    k, f = fn(parts)
    want = [TA.crop_feature(fr, *b) for b in boxes[:3]]
    assert len(f) == 3 and all(a.tobytes() == b.tobytes() for a, b in zip(f, want))
    assert all(not np.shares_memory(MM.cut_square(fr, b)[0], fr) for b in boxes)


def test_boxes_to_rows_equal_one_by_one():
    import numpy as np

    from frc_vision_scout.detect import NAMES, YoloRobotDetector as Y

    r = np.random.default_rng(3)
    b = (r.random((400, 4)) * 900).astype(np.float32)
    b[:, 2:] += b[:, :2]
    c, k = r.random(400).astype(np.float32), r.integers(0, 2, 400)
    kp = (r.random((400, 2)) * 1900 - 200).astype(np.float32)
    for q in (kp, None):
        want = []
        for i in range(400):
            x0, y0, x1, y1 = b[i]
            bx, by = q[i] if q is not None and q[i, 0] > 0 else ((x0 + x1) / 2, y1 - 0.3 * (x1 - x0))
            want.append(dict(x0=float(x0), y0=float(y0) + 160, x1=float(x1), y1=float(y1) + 160, alliance=NAMES[int(k[i])], conf=float(c[i]),
                             bx=float(np.clip(bx, x0, x1)), by=float(np.clip(by, y0, y1)) + 160))
        assert Y._to_dicts(b, c, k, q, 160) == want
    assert Y._to_dicts(b[:0], c[:0], k[:0], kp[:0], 0) == []


def test_batch_for_the_card_is_the_same_from_the_fixed_buffer(monkeypatch):
    import numpy as np
    import torch

    from frc_vision_scout.detect import YoloRobotDetector as Y

    d, r = object.__new__(Y), np.random.default_rng(1)
    d.dev = torch.device("cpu")
    for n, h in ((16, 64), (5, 64), (16, 32), (16, 96)):        # a short last batch, another band, a band that needs a larger buffer
        crops = [r.integers(0, 255, (h, 48, 3), np.uint8) for _ in range(n)]
        monkeypatch.setenv("FRC_DETECT_OFFLOAD", "off")
        want = d.to_card(crops, torch).numpy()
        monkeypatch.delenv("FRC_DETECT_OFFLOAD")
        assert np.array_equal(d.to_card(crops, torch).numpy(), want) and np.array_equal(want, np.stack(crops))


def test_finish_keeps_the_card_in_one_thread(monkeypatch):
    import threading

    from frc_vision_scout import one_pass

    class Part:
        def __init__(self, name):
            self.name, self.seen, self.at = name, [], None

        def flushed(self, idx, frames, rows):
            self.seen += idx
            if self.name == "looks":
                raise ValueError("no")

        def finish(self):
            self.at = threading.current_thread()
            return "ok"

    for v in ("off", ""):
        monkeypatch.setenv("FRC_DETECT_OFFLOAD", v)
        t = object.__new__(one_pass.Taps)
        parts = [Part(n) for n in ("views", "colours", "balls", "crops", "looks")]
        t.m, t.parts, t.out, t.after = "m", list(parts), {}, one_pass.helper("after", 2)
        for k in range(6):
            t.flushed([2 * k, 2 * k + 1], [None, None], [])
        out = t.finish()
        assert [p.seen for p in parts[:4]] == [list(range(12))] * 4 and parts[4].seen == [0, 1]
        assert list(out)[0] == "looks" and "ValueError" in out["looks"] and [out[p.name] for p in parts[:4]] == ["ok"] * 4
        here = threading.current_thread()
        assert [p.at is here for p in parts[:4]] == ([True] * 4 if v == "off" else [True, False, False, True])


def test_the_search_for_fuel_rides_along_and_its_failure_is_its_own(monkeypatch):
    """seen() of a part that has it gets every frame as broadcast and in place; a search that fails is left to its own stage, the others go on."""
    import threading
    import time

    from frc_vision_scout.seasons.y2026 import view_launches as VL

    got = []

    class Found:
        def __init__(self, bad=None, raw=False):
            self.bad, self.raw, self.lists, self.at, self.asked = bad, raw, ([], []), ({}, {}), 0

        def add(self, i, raw, fr, to=0):
            self.at[to][threading.current_thread()] = self.asked = i
            if self.bad is not None and i >= self.bad:
                raise ValueError("no")
            self.lists[to].append((i, int((raw if self.raw else fr)[0, 0, 0])))

        def feeds(self):
            return [self.add, lambda *a: self.add(*a, to=1)]

        def finish(self):
            got.extend([*self.lists, "kept"])
            me, (a, b) = threading.current_thread(), self.at
            if offload:                         # neither helps itself
                assert set(a) == {me} and not b
            else:                               # each search has a thread of its own
                assert len(a) == len(b) == 1 and set(a) != set(b) and me not in {*a, *b}

    monkeypatch.setattr(one_pass, "fuel_wanted", lambda m: True)
    monkeypatch.setattr(one_pass.cfg, "use_match", lambda m: None)
    monkeypatch.setattr(one_pass, "Views", lambda *a: 1 / 0)
    monkeypatch.setattr(one_pass, "Colours", lambda *a: 1 / 0)
    monkeypatch.delenv("FRC_KEEP_SIGHTINGS", raising=False)
    monkeypatch.delenv("FRC_KEEP_CROPS", raising=False)
    for offload in ("", "off"):
        monkeypatch.setenv("FRC_DETECT_OFFLOAD", offload)
        got.clear()
        for raw in (True, False):              # the picture as broadcast, or in place; in the split layout two searches get it, each in order
            got.clear()
            monkeypatch.setattr(VL, "sightings", lambda m, raw=raw: Found(raw=raw))
            t = one_pass.Taps("m", None)
            for i, f in _frames(30):
                t.seen(i, f, f + 1)
            want = [(i, i + (not raw)) for i in range(30)]
            assert t.finish()["fuel"] == "ok" and got == [want, [] if offload else want, "kept"]
        got.clear()
        found = Found(bad=7)
        monkeypatch.setattr(VL, "sightings", lambda m: found)
        t = one_pass.Taps("m", None)
        for i, f in _frames(30):
            t.seen(i, f, f)
            time.sleep(.002)
        assert "fuel" in t.out and found.asked == 7      # the first failure ends it, long before the last frame
        assert "ValueError: no" in t.finish()["fuel"] and not got
        t.drop()


def test_little_memory_keeps_the_short_queue(monkeypatch):
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    found = types.SimpleNamespace(raw=False, feeds=lambda: [lambda *a: None], add=None)
    monkeypatch.setattr(VL, "sightings", lambda m: found)
    monkeypatch.delenv("FRC_DETECT_OFFLOAD", raising=False)
    for free, want in ((None, 40), (12.0, 40), (3.5, 8)):
        monkeypatch.setattr(one_pass, "memory_free", lambda free=free: free)
        f = one_pass.Fuel("m")
        assert f.behind[0].room._value == want
        f.drop()


def test_the_search_rides_along_only_with_the_kernels(monkeypatch):
    from frc_vision_scout import native

    monkeypatch.setattr(batch, "balls_early", lambda m, w: True)
    monkeypatch.delenv("FRC_ONE_PASS_FUEL", raising=False)
    monkeypatch.setattr(native, "enabled", lambda: False)
    assert not one_pass.fuel_wanted("m")
    monkeypatch.setattr(native, "enabled", lambda: True)
    assert one_pass.fuel_wanted("m")
    monkeypatch.setenv("FRC_ONE_PASS_FUEL", "0")
    assert not one_pass.fuel_wanted("m")


@pytest.mark.parametrize("late", [False, True])
def test_a_search_that_fails_never_leaves_the_pass_waiting(monkeypatch, late):
    """An error while frames still come, and one after the last frame was taken (end() used to wait for ever); the first error is kept, end() may be called again."""
    import threading

    def broken(frames, *a, **k):
        for n, (i, _) in enumerate(frames):
            if not late and n == 3:
                raise ValueError("early")
            yield i, []
        raise ValueError("late")

    monkeypatch.setattr(shots_detect, "_blobs_from_frames", broken)
    monkeypatch.setattr(shots_detect, "area_max", lambda m=None: 360)
    col = shots_detect.BlobCollector("m", threads=2)
    f = np.zeros((540, 8, 3), np.uint8)

    def feed():
        for i in range(200):               # more than the queue holds
            col.give(i, f)
        col.end()
        col.end()
        for i in range(200):               # what comes too late is not kept, and nobody waits for it
            col.give(i, f)

    t = threading.Thread(target=feed, daemon=True)
    t.start()
    t.join(20)
    assert not t.is_alive() and not col.th.is_alive()
    assert [str(e) for e in col.err] == ["late" if late else "early"]


def test_opencvs_threads_are_set_once_by_the_pass(monkeypatch):
    """Before the first helper starts, never again until drop(); the collector on its own holds OpenCV to one thread and gives it back."""
    import cv2

    from frc_vision_scout.seasons.y2026 import shots

    before, calls, real = cv2.getNumThreads(), [], cv2.setNumThreads
    monkeypatch.setattr(cv2, "setNumThreads", lambda n: (calls.append(n), real(n))[1])
    monkeypatch.setattr(shots_detect, "area_max", lambda m=None: 360)
    fr = [(i, f[:540]) for i, f in _frames(40)]
    try:
        col = shots_detect.BlobCollector("m", threads=2)
        assert calls == [1]
        for i, f in fr:
            col.give(i, f)
        want = col.end()
        assert calls == [1, before] and any(b is not None for _, b in want)
        calls.clear()
        monkeypatch.setattr(one_pass, "fuel_wanted", lambda m: False)
        monkeypatch.setattr(one_pass.cfg, "use_match", lambda m: None)
        monkeypatch.setattr(one_pass, "Views", lambda *a: calls.append("a part starts") or 1 / 0)
        monkeypatch.setattr(one_pass, "Colours", lambda *a: 1 / 0)
        monkeypatch.setattr(shots_detect, "above_window_rows", lambda m: 0)
        monkeypatch.setattr(shots, "stream_window", lambda m: (10, 30))
        kept = []
        monkeypatch.setattr(shots_detect, "save_kept", lambda m, a, b, items: kept.extend(items))
        monkeypatch.setenv("FRC_KEEP_SIGHTINGS", "1")
        monkeypatch.delenv("FRC_KEEP_CROPS", raising=False)
        monkeypatch.setenv(one_pass.CV_ENV, "3")
        t = one_pass.Taps("m", None)
        t.flushed([i for i, _ in fr], [f for _, f in fr], [])
        assert t.finish()["balls"] == "ok" and calls == [3, "a part starts"]
        t.drop()
        t.drop()
        assert calls == [3, "a part starts", before] and cv2.getNumThreads() == before
        assert kept == [(i, b) for i, b in want if 10 <= i < 30] and len(kept) > 10
    finally:
        real(before)


def test_more_opencv_threads_only_for_an_enlarged_video(monkeypatch):
    import cv2

    monkeypatch.setattr(one_pass.cfg, "video_path", lambda m: m)
    monkeypatch.setattr(video, "video_info", lambda p: {"native_size": [1280, 720]} if p == "small" else {})
    monkeypatch.delenv(one_pass.CV_ENV, raising=False)
    assert one_pass.cv_threads("m") == 1 and one_pass.cv_threads("small") == min(4, cv2.getNumThreads())
    monkeypatch.setenv(one_pass.CV_ENV, "6")
    assert one_pass.cv_threads("m") == 6


def test_the_pass_says_where_its_time_went(tmp_path, monkeypatch):
    import time

    class Part:
        name = "views"

        def add(self, i, fr):
            time.sleep(.001)

        def flushed(self, idx, frames, rows):
            time.sleep(.05)

        def finish(self):
            time.sleep(.02)
            return "ok"

        def spent(self):
            return {"network": {"views": 1.234, "views_half": 0.0}, "waited": 0.5, "finish": {"views_headings": 0.25}}

    _summary(tmp_path, monkeypatch, start=0, end=20)
    monkeypatch.setattr(detect, "AROUND", 10)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": 60})
    monkeypatch.setattr(detect, "detect_band", lambda m: (0, 540))
    monkeypatch.setattr(detect, "iter_frames_selected", _selected)
    other = types.SimpleNamespace(name="colours", add=Part().add, flushed=Part().flushed, finish=Part().finish)      # a part that keeps no time
    t = one_pass.Taps.__new__(one_pass.Taps)
    t.m, t.parts, t.out, t.after = "m", [Part(), other], {}, one_pass.Behind(1)
    t0 = time.perf_counter()
    detect.run("m", det=_Det(), taps=t)
    t.finish()
    t.drop()
    whole, own, more = time.perf_counter() - t0, detect.LAST_RUN["spent"], t.split
    assert set(own) == {"decoder_wait", "network_field", "hand_on", "table"} and set(more) == {"add", "network_views", "helper_wait", "finish"}
    assert more["network_views"] == {"views": 1.23, "views_half": 0.0} and more["helper_wait"]["views"] == .5
    assert more["add"] >= .06 and more["helper_wait"]["after"] >= .04 and own["hand_on"] >= more["helper_wait"]["after"] - .02
    assert set(more["finish"]) == {"waiting", "views", "views_headings", "colours", "all"} and more["finish"]["all"] >= more["finish"]["waiting"] >= .04
    assert sum(own.values()) + more["add"] + more["finish"]["all"] <= whole + .06
    json.dumps({**own, **more})


def test_a_full_card_while_the_pass_is_set_up_leaves_nothing_behind(monkeypatch):
    """Nobody else has the pass yet: its helper ends and the parts begun before are dropped."""
    from frc_vision_scout.seasons.y2026 import shots_detect

    class Colours:
        name, dropped = "colours", []

        def __init__(self, m):
            pass

        def drop(self):
            self.dropped.append(1)

    helpers = []
    monkeypatch.setattr(one_pass.cfg, "use_match", lambda m: None)
    monkeypatch.setattr(shots_detect, "keep_enabled", lambda: False)
    monkeypatch.setattr(one_pass, "fuel_wanted", lambda m: True)
    monkeypatch.setattr(one_pass, "helper", lambda *a: helpers.append(one_pass.Behind()) or helpers[-1])
    monkeypatch.setattr(one_pass, "Views", lambda *a: 1 / 0)
    monkeypatch.setattr(one_pass, "Colours", Colours)
    monkeypatch.setattr(one_pass, "Fuel", lambda m: (_ for _ in ()).throw(RuntimeError("CUDA out of memory")))
    with pytest.raises(RuntimeError, match="out of memory"):
        one_pass.Taps("m", None)
    assert Colours.dropped == [1] and len(helpers) == 1 and helpers[0].pool._shutdown


def test_a_full_card_does_not_drop_the_pass_under_the_thread_that_feeds_it(monkeypatch):
    """detect.run ends the thread that reads the video first; batch.task_detect drops the pass then."""
    class Part:
        dropped = False

        def __init__(self, name):
            self.name = name

        def add(self, i, frame):
            if self.name == "fuel":
                raise RuntimeError("CUDA out of memory")

        def drop(self):
            self.dropped = True

    monkeypatch.setattr(one_pass.cfg, "use_match", lambda m: None)
    for n in ("Views", "Colours", "Fuel"):
        monkeypatch.setattr(one_pass, n, lambda *a, n=n: Part(n.lower()))
    monkeypatch.setattr(one_pass, "fuel_wanted", lambda m: True)
    monkeypatch.setattr("frc_vision_scout.kept_crops.enabled", lambda: False)
    t = one_pass.Taps("m", None)
    first = t.parts[0]
    with pytest.raises(RuntimeError, match="out of memory"):
        for i in range(5):
            t.add(i, None)
    assert t.parts and not first.dropped
    t.drop()
    assert first.dropped and not t.parts
