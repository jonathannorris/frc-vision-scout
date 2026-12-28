"""interlace.py: a picture woven from two instants is found per part and undone; every other frame stays the same array."""
import json

import cv2
import numpy as np
import pytest

from frc_vision_scout import config, interlace, video

FIELD, VIEWS = (0, 540), (540, 1080)


def scene(t: float) -> np.ndarray:
    """A picture at time t (frames): a still board of fine lines and three moving blocks, field and views alike."""
    im = np.full((1080, 1920, 3), 60, np.uint8)
    im[100:200, 100:300] = 60 + 90 * (np.arange(200)[None, :, None] // 3 % 2)
    for y in (260, 420, 640, 780):
        x = int(300 + 24 * t) % 1500
        cv2.rectangle(im, (x, y), (x + 260, y + 90), (30, 30, 220), -1)
        cv2.putText(im, "1114", (x + 20, y + 70), cv2.FONT_HERSHEY_SIMPLEX, 2.2, (255, 255, 255), 8)
    return im


def woven(i: int, rows=((0, 1080),)) -> np.ndarray:
    a, b = scene(i), scene(i + 0.5)
    for y0, y1 in rows:
        a[y0 + 1:y1:2] = b[y0 + 1:y1:2]
    return a


def undo(i: int, rows=(FIELD, VIEWS), of=((0, 1080),)) -> np.ndarray:
    return interlace.undo(woven(i - 1, of), woven(i, of), woven(i + 1, of), rows)


def test_undo_takes_the_stripes_away_and_keeps_what_stands_still():
    f, u = woven(7), undo(7)
    assert (u[0::2] == f[0::2]).all()                                  # the even rows are never touched
    assert (u[100:200, 100:300] == f[100:200, 100:300]).all()          # a still board keeps its full height
    true = scene(7)[240:530].astype(int)
    assert abs(u[240:530].astype(int) - true).mean() < 0.25 * abs(f[240:530].astype(int) - true).mean()


def test_only_the_named_rows_change_and_none_means_the_same_array():
    f, u = woven(7), undo(7, (FIELD,))
    assert (u[540:] == f[540:]).all() and (u[:540] != f[:540]).any()
    assert interlace.undo(f, f, f, ()) is f


@pytest.fixture
def match(tmp_path, monkeypatch):
    def make(frames, name="2099test_qm1"):
        (tmp_path / "out" / name).mkdir(parents=True, exist_ok=True)
        (tmp_path / "out" / name / "match.json").write_text(json.dumps({"tba_match_key": name}))
        v = tmp_path / f"{name}.avi"
        w = cv2.VideoWriter(str(v), cv2.VideoWriter_fourcc(*"MJPG"), 30, (1920, 1080))
        for f in frames:
            w.write(f)
        w.release()
        monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
        monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
        for m in (config, video):
            monkeypatch.setattr(m, "video_path", lambda _m: v)
            monkeypatch.setattr(m, "video_frame_step", lambda _m: 1)
        interlace._known.cache_clear()
        return name, v
    return make


@pytest.mark.parametrize("rows, want", [((), ()), (((0, 1080),), (FIELD, VIEWS)), (((0, 540),), (FIELD,))])
def test_the_woven_parts_are_found_kept_and_undone(match, tmp_path, monkeypatch, rows, want):
    name, v = match([woven(i, rows) for i in range(40)])
    assert interlace.parts(name) == want
    kept = json.loads((tmp_path / "work" / name / "interlace.json").read_text())
    assert kept["video"] == v.name and kept["bytes"] == v.stat().st_size and len(kept["woven"]) == len(want)
    raw = [f for _, f in video._iter_raw(name, 1, 0, 6)]
    monkeypatch.setenv("FRC_DEINTERLACE", "0")
    plain = [f for _, f in video._iter_raw(name, 1, 0, 6)]
    assert interlace.parts(name) == () and all((a == b).all() == (not want) for a, b in zip(raw, plain))
    monkeypatch.delenv("FRC_DEINTERLACE")
    assert (video.read_frame(name, 4) == raw[4]).all()                 # a seek gives the same picture as reading in passing
    some = dict(video._iter_raw(name, 1, 0, 6, want=frozenset({1, 4})))
    assert sorted(some) == [1, 4] and all((some[i] == raw[i]).all() for i in some)
    assert [i for i, _ in video._iter_raw(name, 3, 0, None)] == list(range(0, 40, 3))


def test_every_second_file_frame_is_undone_with_the_files_own_neighbours(match, monkeypatch):
    name, _ = match([woven(i) for i in range(40)])
    raw = dict(video._iter_raw(name, 1, 0, None))
    for m in (config, video):
        monkeypatch.setattr(m, "video_frame_step", lambda _m: 2)
    half = dict(video._iter_raw(name, 1, 0, None))
    assert sorted(half) == list(range(20)) and all((half[i] == raw[2 * i]).all() for i in half)
    assert (video.read_frame(name, 19) == raw[38]).all()


def test_a_kept_answer_of_another_file_is_not_used(match, tmp_path):
    name, _ = match([woven(i) for i in range(40)])
    f = tmp_path / "work" / name / "interlace.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"video": "other.mp4", "bytes": 1, "comb": {}, "woven": []}))
    assert interlace.parts(name) == (FIELD, VIEWS)
    d = json.loads(f.read_text())
    del d["rows"]                                              # from before 27 Dec 2026: of which rows it was is not known
    f.write_text(json.dumps({**d, "woven": []}))
    interlace._known.cache_clear()
    assert interlace.parts(name) == (FIELD, VIEWS)


def test_a_corrected_layout_is_measured_again(match, tmp_path):
    """interlace.json measured on the split layout's rows says nothing about another layout's; the rows undone follow the layout in the same process, too"""
    name, _ = match([woven(i) for i in range(40)])
    assert interlace.parts(name) == (FIELD, VIEWS)
    out = tmp_path / "out" / name
    out.mkdir(parents=True, exist_ok=True)
    f = tmp_path / "work" / name / "interlace.json"
    d = json.loads(f.read_text())
    f.write_text(json.dumps({**d, "woven": [], "comb": dict.fromkeys(d["comb"], 0.5)}))      # as if the wrong rows had looked normal
    (out / "match.json").write_text(json.dumps({"broadcast": {"field_y0": 160, "bar": "small_top", "bar_swap": True, "end_views": False}}))
    assert interlace.parts(name) == ((0, 704), (704, 1080)) and not interlace.plain(name)
    assert json.loads(f.read_text())["rows"]["field"][0] == [0, 704]


def test_a_picture_known_to_be_normal_is_not_measured_again(match, tmp_path, monkeypatch):
    from frc_vision_scout.seasons.y2026 import view_balls as V

    name, _ = match([scene(i) for i in range(40)])
    assert interlace.parts(name) == () and interlace.plain(name) and interlace.plain(name, "views")
    monkeypatch.setattr(V, "row_comb", lambda a, b: 1 / 0)
    assert not V.woven(name, 0, 39, V.field_area())
    f = tmp_path / "work" / name / "interlace.json"
    d = json.loads(f.read_text())
    for comb, video_ in ((0.9, d["video"]), (None, d["video"]), (0.5, "other.mp4")):      # not sure, not known, another file
        f.write_text(json.dumps({**d, "comb": {"field": comb, "views": 0.5}, "video": video_}))
        assert not interlace.plain(name)
    monkeypatch.setenv("FRC_DEINTERLACE", "0")
    assert not interlace.plain(name)
