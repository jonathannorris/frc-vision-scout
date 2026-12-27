"""The detector's two guards against a card that miscalculates without an error (2026miken_qm29, 26 Dec 2026): a batch with numbers that are none is
computed again, and ten batches of every match are given to the network twice and must come out the same. No video, no network."""
import json

import numpy as np
import pytest

from frc_vision_scout import detect

FRAMES = 160


def _bare(answers):
    d = detect.YoloRobotDetector.__new__(detect.YoloRobotDetector)
    d._batch_once = lambda crops: answers.pop(0)
    return d


def test_a_batch_with_impossible_numbers_is_computed_again():
    good = [np.zeros((1, 8), np.float32)]
    d = _bare([([], False), (good, True)])
    assert d._detect_batch_fast(["picture"]) is good and d.computed_again == 1
    d = _bare([(good, True)])
    assert d._detect_batch_fast(["picture"]) is good and not hasattr(d, "computed_again")
    with pytest.raises(ArithmeticError, match="three times"):
        _bare([([], False)] * 3)._detect_batch_fast(["picture"])


def test_the_batches_drawn_are_whole_and_the_same_every_time():
    a = detect.drawn_twice("2026miken_qm29", 32, 5000, 16, True)
    assert len(a) == 10 and a == detect.drawn_twice("2026miken_qm29", 32, 5000, 16, True)
    assert all(f % 16 == 0 and 32 <= f <= 4984 for f in a) and a != detect.drawn_twice("2026miken_qm30", 32, 5000, 16, True)
    assert detect.drawn_twice("m", 0, 40, 16, True) == {0, 16}            # the last one is not full: 32 is never drawn
    assert detect.drawn_twice("m", 0, 5000, 16, False) == set()


class _Det:
    band, fast = None, True

    def __init__(self, wrong=()):
        self.calls, self.wrong = [], set(wrong)

    def default_batch(self):
        return 16

    def detect_batch(self, frames):
        f = [int(x[0, 0, 0]) for x in frames]
        self.calls.append(f[0])
        off = 0.0001 if f[0] in self.wrong and self.calls.count(f[0]) == 2 else 0.0
        return [[dict(x0=1.0, y0=1.0, x1=5.0, y1=5.0, alliance="red", conf=0.5 + off, bx=3.0, by=4.0)] for _ in f]


@pytest.fixture
def video(tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": FRAMES})
    monkeypatch.setattr(detect, "other_camera_frames", lambda m: set())
    monkeypatch.setattr(detect, "detect_band", lambda m: (92, 540))
    monkeypatch.setattr(detect, "iter_frames_selected", lambda m, want, **k: ((i, np.full((2, 2, 3), i, np.uint8)) for i in want))
    return tmp_path


def test_the_second_answer_is_compared_and_not_written(video, monkeypatch):
    monkeypatch.setenv("FRC_DETECT_TWICE", "3")
    det = _Det()
    p = detect.run("m", det=det, prefetch=False)
    twice = detect.drawn_twice("m", 0, FRAMES, 16, True)
    assert len(p.read_text().splitlines()) == FRAMES + 1 and len(det.calls) == 13 and {f for f in det.calls if det.calls.count(f) == 2} == twice
    assert detect.LAST_RUN["batches_twice"] == 3 and detect.LAST_RUN["batches_again"] == 0
    p.unlink()
    f = max(twice)
    with pytest.raises(ArithmeticError, match=f"m, frames {f} to {f + 15}"):
        detect.run("m", det=_Det(wrong=[f]), prefetch=False)
    assert not p.exists()


def test_a_short_batch_is_filled_up_only_on_request(monkeypatch):
    seen = []

    def bare():
        d = detect.YoloRobotDetector.__new__(detect.YoloRobotDetector)
        d.fast = True
        d._batch_once = lambda crops: (seen.append(list(crops)), ([np.full((1, 8), c, np.float32) for c in crops], True))[1]
        return d

    monkeypatch.delenv("FRC_DETECT_FILL", raising=False)
    monkeypatch.delenv("FRC_DETECT_BATCH", raising=False)
    want = bare()._detect_batch_fast([1, 2, 3])
    assert seen.pop() == [1, 2, 3]
    monkeypatch.setenv("FRC_DETECT_FILL", "1")
    crops = [1, 2, 3]
    got = bare()._detect_batch_fast(crops)
    assert seen.pop() == [1, 2] + [3] * 14 and crops == [1, 2, 3]
    assert len(got) == 3 and all(np.array_equal(a, b) for a, b in zip(got, want))
    assert len(bare()._detect_batch_fast(list(range(16)))) == 16 and len(seen.pop()) == 16
    monkeypatch.setenv("FRC_DETECT_BATCH", "8")            # the end views always collect 16
    assert len(bare()._detect_batch_fast(list(range(9)))) == 9 and len(seen.pop()) == 16


def _ends_at(monkeypatch, tmp_path, n, says=100, events=(10, 60)):
    monkeypatch.setattr(detect, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(detect, "AROUND", 30)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": says})
    monkeypatch.setattr(detect, "detect_band", lambda m: (92, 540))
    monkeypatch.setattr(detect, "iter_frames_selected", lambda m, want, **k: ((i, np.full((2, 2, 3), i % 256, np.uint8)) for i in want if i < n))
    if events:
        (tmp_path / "overlay_summary.json").write_text('{"events": {"match_start": %d, "match_end": %d}}' % events)


@pytest.mark.parametrize("n, fine", [(100, True), (62, True), (31, True), (30, False), (0, False)])
def test_a_video_that_gives_out_during_the_match_fails(monkeypatch, tmp_path, n, fine):
    _ends_at(monkeypatch, tmp_path, n)
    if fine:                                               # up to 30 frames may be missing at the buzzer (frame 60), any number after it
        assert detect.run("m", det=_Det(), prefetch=False).exists()
        return
    with pytest.raises(RuntimeError, match=f"the video ends early: no picture after frame {n - 1}, {61 - n} missing up to the end of the match"):
        detect.run("m", det=_Det(), prefetch=False)
    assert not (tmp_path / "detections.csv").exists()


def test_the_files_own_count_may_be_a_little_off(monkeypatch, tmp_path):
    _ends_at(monkeypatch, tmp_path, 4000, says=4035, events=None)            # no score bar: one per cent
    assert detect.run("m", det=_Det(), prefetch=False).exists()
    _ends_at(monkeypatch, tmp_path, 3900, says=4035, events=None)
    with pytest.raises(RuntimeError, match="135 missing up to its end"):
        detect.run("m", det=_Det(), prefetch=False)
    _ends_at(monkeypatch, tmp_path, 60, says=60)                              # a file that says itself that it ends at the buzzer
    assert detect.run("m", det=_Det(), prefetch=False).exists()
    _ends_at(monkeypatch, tmp_path, 64, events=None)                          # --stop: only what was asked for
    assert detect.run("m", det=_Det(), prefetch=False, stop=64).exists()


@pytest.mark.parametrize("says", [0, 3000])
def test_a_file_that_gives_a_wrong_length_does_not_hide_the_missing_match(monkeypatch, tmp_path, says):
    """Astra's case of 27 Dec 2026: the score bar was read up to frame 5000, the file now says it has no frames, or 3000."""
    _ends_at(monkeypatch, tmp_path, says, says=says, events=(10, 5000))
    with pytest.raises(RuntimeError, match="missing up to the end of the match"):
        detect.run("m", det=_Det(), prefetch=False)
    assert not (tmp_path / "detections.csv").exists()
    if says:                                                                   # --stop: only what was asked for, but that
        assert detect.run("m", det=_Det(), prefetch=False, stop=1000).exists()
        with pytest.raises(RuntimeError, match="999 missing up to its end|1000 missing up to its end"):
            detect.run("m", det=_Det(), prefetch=False, stop=4000)


def test_no_picture_at_all_fails_without_a_score_bar_too(monkeypatch, tmp_path):
    _ends_at(monkeypatch, tmp_path, 0, says=0, events=None)
    with pytest.raises(RuntimeError, match="the video ends early"):
        detect.run("m", det=_Det(), prefetch=False)
    assert not (tmp_path / "detections.csv").exists()


@pytest.mark.parametrize("n, fine", [(900, True), (600, False)])
def test_a_recording_that_ends_before_the_reckoned_buzzer(monkeypatch, tmp_path, n, fine):
    """The bar left at 0:10 and match_end is only reckoned: 1200 at 30 frames a second. The bar itself was read up to frame 900."""
    _ends_at(monkeypatch, tmp_path, n, says=n)
    (tmp_path / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 10, "match_end": 1200}, "events_t": {"match_end": 40.0},
                                                               "match_end_note": "score bar leaves the video at timer 0:10; match_end extrapolated from the last timer change"}))
    if fine:
        assert detect.run("m", det=_Det(), prefetch=False).exists()
        return
    with pytest.raises(RuntimeError, match="301 missing up to the end of the match"):
        detect.run("m", det=_Det(), prefetch=False)


def test_a_file_that_says_it_ends_before_the_buzzer_is_read_on(monkeypatch, tmp_path):
    """The header of a joined recording counts its first part alone; the score bar was read from all of its frames."""
    _ends_at(monkeypatch, tmp_path, 100, says=40)
    det = _Det()
    assert detect.run("m", det=det, prefetch=False).exists() and max(det.calls) + 16 > 60


def test_a_card_given_by_its_number_is_named_for_torch():
    assert [detect.resolve_device(x) for x in ("0", " 1 ", "cuda:0", "cpu")] == ["cuda:0", "cuda:1", "cuda:0", "cpu"]


def test_a_band_of_any_height_stays_on_the_fast_path():
    """The predict path cannot take the fast path's network, whose head is FP32 under an FP16 body."""
    d = detect.YoloRobotDetector.__new__(detect.YoloRobotDetector)
    d.fast, d.imgsz, seen = True, 64, []

    def net(crops):
        seen.append(np.stack(crops))
        return [np.array([[1, 30, 9, 47, 0.9, 1, 5, 44], [1, 2, 9, 12, 0.8, 0, 5, 8]], np.float32) for _ in crops]

    d._detect_batch_fast = net
    got = d.detect_crops([np.full((40, 64, 3), 7, np.uint8)] * 2, 100)
    assert seen[0].shape == (2, 64, 64, 3) and (seen[0][:, :40] == 7).all() and not seen[0][:, 40:].any()
    assert [(b["y0"], b["y1"], b["by"], b["alliance"], round(b["conf"], 3)) for b in got[1]] == [(130, 140, 140, detect.NAMES[1], 0.9), (102, 112, 108, detect.NAMES[0], 0.8)]
