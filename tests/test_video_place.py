"""The detector's pass reads the video in one thread and puts the pictures in place in a second one (video.iter_frames_selected with seen, FRC_DETECT_OFFLOAD part
"place"): same frames, same order, errors reach the caller, and no thread stays behind."""
import hashlib
import threading
import time

import cv2
import numpy as np
import pytest

from frc_vision_scout import detect, layout, video

M = "2099tst_qm1"
WAYS = ("", "off")


@pytest.fixture
def made(monkeypatch):
    """Frames 0 to 199 from a stand-in for the decoder; `video.state` says how far it came and whether it was closed."""
    state = {"read": -1, "closed": False, "bad": None, "names": set(), "ids": set()}

    def raw(m, step, start, stop, want=None, as_broadcast=False):
        state["names"].add(threading.current_thread().name)
        state["ids"].add(threading.current_thread())
        try:
            for i in range(start, min(stop, 200)):
                if i == state["bad"]:
                    raise OSError("broken video")
                state["read"] = i
                if want is None or i in want:
                    yield i, np.full((4, 6, 3), i, np.uint8)
        finally:
            state["closed"] = True

    monkeypatch.setattr(video, "_iter_raw", raw)
    monkeypatch.setattr(video, "match_spec", lambda m: layout.COMPOSITES["cmp2026"])
    monkeypatch.setattr(video, "normalise", lambda f, spec, side: f + (2 if side else 1))
    return state


def _two_threads(way, decoder: set, place: set) -> bool:
    """The part "place" is what it says: on, the decoder and the placing have a thread each; off, they share one. Neither is the caller's."""
    me = threading.current_thread()
    return len(decoder) == len(place) == 1 and me not in decoder | place and (decoder != place) == (way == "")


def _alone(before):
    end = time.time() + 10
    while set(threading.enumerate()) - before and time.time() < end:
        time.sleep(0.01)
    return not set(threading.enumerate()) - before


@pytest.mark.parametrize("way", WAYS)
def test_every_frame_once_in_order_and_seen_before_it_is_given(made, monkeypatch, way):
    monkeypatch.setenv("FRC_DETECT_OFFLOAD", way)
    before, seen, got, at = set(threading.enumerate()), [], [], set()
    want = [i for i in range(10, 190) if i % 7]

    def look(i, raw, fr):
        time.sleep(0.002 if i % 40 == 0 else 0)            # now this side is slower, now the other
        assert made["read"] - i <= video.PLACE_AHEAD + 4     # the decoder does not run away
        at.add(threading.current_thread())
        seen.append((i, int(raw[0, 0, 0]), int(fr[0, 0, 0])))

    for i, fr in detect._prefetched(video.iter_frames_selected(M, want, 10, 190, side_views=True, seen=look)):
        assert seen[len(got)][0] == i
        got.append((i, int(fr[0, 0, 0])))
    assert got == [(i, i + 2) for i in want] and seen == [(i, i, i + 2) for i in want]
    assert _two_threads(way, made["ids"], at) and _alone(before) and made["closed"]


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("where", ["decoder", "place", "seen"])
def test_an_error_in_any_thread_reaches_the_caller(made, monkeypatch, way, where):
    monkeypatch.setenv("FRC_DETECT_OFFLOAD", way)
    before, got = set(threading.enumerate()), []

    def broken(at):
        def f(*a):
            i = a[0] if isinstance(a[0], int) else int(a[0][0, 0, 0])
            if i == at:
                raise OSError("broken video")
            return a[0]
        return f

    if where == "decoder":
        made["bad"] = 50
    elif where == "place":
        monkeypatch.setattr(video, "normalise", broken(50))
    with pytest.raises(OSError, match="broken video"):
        for i, _ in detect._prefetched(video.iter_frames_selected(M, range(200), 0, 200, seen=broken(50) if where == "seen" else lambda *a: None)):
            got.append(i)
    assert got == list(range(50)) and _alone(before) and made["closed"]


@pytest.mark.parametrize("way", WAYS)
def test_a_reader_that_stops_early_leaves_no_thread(made, monkeypatch, way):
    monkeypatch.setenv("FRC_DETECT_OFFLOAD", way)
    before = set(threading.enumerate())
    it = detect._prefetched(video.iter_frames_selected(M, range(200), 0, 200, seen=lambda *a: None))
    assert next(it)[0] == 0
    it.close()
    assert _alone(before) and made["closed"] and made["read"] < 100


def test_without_a_pass_there_is_no_second_thread(made, monkeypatch):
    monkeypatch.delenv("FRC_DETECT_OFFLOAD", raising=False)
    assert [i for i, _ in video.iter_frames_selected(M, range(20), 0, 20)] == list(range(20))
    assert made["names"] == {threading.current_thread().name}


def test_a_broken_video_ends_the_same_way_in_both(tmp_path, monkeypatch):
    """A file cut off in the middle: the same frames to the byte, then a clean end, which detect.check_read judges."""
    p, rng = tmp_path / "v.mkv", np.random.default_rng(1)
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"MJPG"), 30, (1920, 1080))
    if not w.isOpened():
        pytest.skip("this OpenCV writes no mkv")
    for _ in range(40):
        w.write(cv2.resize(rng.integers(0, 255, (18, 32, 3), np.uint8), (1920, 1080)))
    w.release()
    b = p.read_bytes()
    p.write_bytes(b[:len(b) * 3 // 5])
    monkeypatch.setattr(video, "video_path", lambda m: p)
    monkeypatch.setattr(video, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(video, "match_spec", lambda m: layout.COMPOSITES["cmp2026"])
    monkeypatch.setattr("frc_vision_scout.interlace.parts", lambda m: ())
    from frc_vision_scout.layout import normalise

    got, before = {}, set(threading.enumerate())
    whole = lambda a: (a.shape, hashlib.sha256(a.tobytes()).hexdigest())      # noqa: E731
    cap, plain = cv2.VideoCapture(str(p)), []                                 # what OpenCV gives by itself, without any thread of ours
    while (x := cap.read())[0]:
        plain.append((whole(x[1]), whole(normalise(x[1], layout.COMPOSITES["cmp2026"], True))))
    cap.release()
    for way in WAYS:
        monkeypatch.setenv("FRC_DETECT_OFFLOAD", way)
        seen, given, at = [], [], set()
        for i, fr in detect._prefetched(video.iter_frames_selected(M, range(40), 0, 40, side_views=True,
                                                                   seen=lambda i, raw, fr: (at.add(threading.current_thread()), seen.append((i, whole(raw), whole(fr)))))):
            given.append((i, whole(fr)))
        assert [(i, f) for i, _, f in seen] == given and len(at) == 1
        got[way] = seen
        assert _alone(before)
    assert got[""] == got["off"] == [(i, *two) for i, two in enumerate(plain)] and 5 < len(plain) < 40 and len({r for _, r, _ in got[""]}) == len(plain)
    monkeypatch.setattr(detect, "bar_until", lambda m: None)
    with pytest.raises(RuntimeError, match="ends early"):
        detect.check_read(M, 0, len(got[""]), 400, 400)


@pytest.mark.parametrize("way", WAYS)
def test_a_failing_pass_ends_the_reading_before_it_goes_on(made, monkeypatch, way):
    """The caller changes OpenCV's settings next: no thread may still be decoding or placing then, however long its call takes."""
    monkeypatch.setenv("FRC_DETECT_OFFLOAD", way)
    busy, before = [0], set(threading.enumerate())

    def slow(f, spec, side):
        busy[0] += 1
        time.sleep(0.05)
        busy[0] -= 1
        return f

    monkeypatch.setattr(video, "normalise", slow)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": 200})
    monkeypatch.setattr(detect, "detect_band", lambda m: (0, 4))
    monkeypatch.setattr(detect, "other_camera_frames", lambda m: set())
    monkeypatch.setattr(detect, "frames_to_read", lambda m, n, b: (0, 200))
    monkeypatch.setattr(detect, "drawn_twice", lambda *a: set())

    class Taps:
        seen = staticmethod(lambda *a: None)

        def add(self, i, fr):
            if i == 5:
                raise OSError("a part of the pass")

    try:
        detect.run(M, det=type("D", (), {"fast": True, "default_batch": lambda s: 16})(), taps=Taps())
        raise AssertionError("no error")
    except OSError:                    # looked at here, while the error still holds the pass's variables
        assert set(threading.enumerate()) == before and busy == [0] and made["closed"]
