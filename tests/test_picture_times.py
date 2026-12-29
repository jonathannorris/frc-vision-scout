"""picture_times.py: a recording with repeated and left-out pictures is read at its true times; an even one exactly as before."""
import json
import shutil

import cv2
import numpy as np
import pytest

from frc_vision_scout import config, picture_times as PT, video


def recorded(n: int, seed: int = 0) -> np.ndarray:
    """The source picture in each of n file frames: one in seven repeated, as many left out, never more than two away from the clock."""
    rng, out, at = np.random.default_rng(seed), [], 0
    for i in range(n):
        out.append(at)
        lead = at - i
        u = rng.random()
        at += 0 if u < 0.15 and lead > -2 else 2 if u > 0.85 and lead < 2 else 1
    return np.array(out)


def change_of(source: np.ndarray, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    d = np.diff(source, prepend=source[0])
    return np.where(d == 0, rng.uniform(0, 0.05, len(d)), d * rng.uniform(0.8, 1.2, len(d)))


def test_the_steps_of_an_uneven_recording_are_found():
    src = recorded(2400)
    true = PT.times(change_of(src), 60.0)
    assert (np.diff(true) == np.diff(src)).mean() > 0.97
    pk = PT.choose(true, 2)
    want = np.arange(0, 2400, 2)
    assert (src[want] - want).std() > 1.4 * (src[pk] - want).std()             # nearer to an even clock than every second frame
    wrong = lambda at: (np.abs(np.diff(src[at]) - 2) > 0.5).mean()            # noqa: E731
    assert wrong(want) > 0.3 and wrong(pk) < 0.75 * wrong(want)
    assert (np.diff(pk) >= 0).all() and len(pk) == 1200


@pytest.mark.parametrize("rate, k, source", [(60.0, 2, np.arange(1200)), (60.0, 2, np.arange(1200) // 2), (30.0, 1, np.arange(900))])
def test_even_recordings_are_called_even(rate, k, source):
    assert PT.uneven(PT.times(change_of(source), rate), k) < 0.02


@pytest.fixture
def match(tmp_path, monkeypatch):
    name = "2099test_qm1"
    monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(config, "video_path", lambda m: tmp_path / f"{m}.avi")
    monkeypatch.setattr(video, "video_path", lambda m: tmp_path / f"{m}.avi")
    (tmp_path / "out" / name).mkdir(parents=True)
    (tmp_path / "out" / name / "match.json").write_text(json.dumps({"tba_match_key": name}))
    for c in (config._FPS_CACHE, config._STEP_CACHE):
        monkeypatch.setattr(config, "_FPS_CACHE" if c is config._FPS_CACHE else "_STEP_CACHE", {})
    PT._known.cache_clear()

    def make(source, rate=30, size=(1920, 1080)):
        w = cv2.VideoWriter(str(tmp_path / f"{name}.avi"), cv2.VideoWriter_fourcc(*"MJPG"), rate, size)
        for s in source:
            im = np.full((size[1], size[0], 3), 60, np.uint8)
            x = int(size[0] * (0.05 + 0.004 * (int(s) % 200)))
            cv2.rectangle(im, (x, int(0.3 * size[1])), (x + size[0] // 6, int(0.45 * size[1])), (40, 40, 220), -1)
            w.write(im)
        w.release()
        return name
    yield make
    PT._known.cache_clear()


def place(frame: np.ndarray) -> int:
    return int(round((np.flatnonzero(frame[400, :, 2] > 150)[0] / 1920 - 0.05) / 0.004))


def test_every_reader_gets_the_picture_of_the_true_time(match, monkeypatch):
    src = np.array([0, 1, 1, 3, 4, 5, 5, 5, 8, 9, 10, 11])
    m = match(src)
    pk = np.array([0, 1, 3, 3, 4, 5, 5, 8, 8, 9, 10, 11])
    monkeypatch.setattr(PT, "measure", lambda *a: {"uneven": [0.4], "picks": pk.tolist(), "wrong_steps": 0.4})
    want = {i: int(src[p]) for i, p in enumerate(pk)}
    assert {i: place(f) for i, f in video.iter_frames(m)} == want
    assert {i: place(f) for i, f in video.iter_frames(m, start=6, stop=9)} == {i: want[i] for i in (6, 7, 8)}
    assert {i: place(f) for i, f in video.iter_frames_selected(m, {2, 3, 7, 11})} == {i: want[i] for i in (2, 3, 7, 11)}
    assert all(place(video.read_frame(m, i)) == w for i, w in want.items())
    with pytest.raises(IndexError):
        video.read_frame(m, len(pk))
    assert PT.mark(m)
    config.video_path(m).unlink()                          # archived: the mark stays, so what was kept with it is still found
    assert PT.mark(m)


def test_a_match_detected_before_is_read_as_it_was(match, tmp_path, monkeypatch):
    m = match(np.array([0, 1, 1, 3]))
    (tmp_path / "out" / m / "detections.csv").write_text("frame\n")
    monkeypatch.setattr(PT, "measure", lambda *a: pytest.fail("measured"))
    assert PT.picks(m) is None and PT.mark(m) == {}
    assert [i for i, _ in video.iter_frames(m)] == [0, 1, 2, 3]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="no ffmpeg")
def test_measured_on_a_real_file(match, monkeypatch):
    monkeypatch.setattr(PT, "PIECE_S", 4.0)
    size = (480, 270)
    m = match(recorded(1200), 60, size)
    got = PT.measure(config.video_path(m), 60.0, 1200, 2)
    assert min(got["uneven"]) > PT.UNEVEN and len(got["picks"]) == 600
    m = match(np.arange(1200), 60, size)
    got = PT.measure(config.video_path(m), 60.0, 1200, 2)
    assert max(got["uneven"]) < 0.03 and "picks" not in got
