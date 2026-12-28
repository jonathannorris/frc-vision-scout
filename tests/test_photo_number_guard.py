"""A crop the number reader itself read as another team of the match becomes no photo of the event's library (identity_library.number_guard). Drawn boxes, no video."""
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import identity_library as IL

BOX = (100.0, 100.0, 180.0, 160.0)


def _crops(frames):
    return pd.DataFrame([dict(frame=f, slot="R1", x0=BOX[0], y0=BOX[1], x1=BOX[2], y1=BOX[3], gate_pass=True, stretch=0) for f in frames])


def _rows(C, team=9771):
    return [dict(crop=i, team=team, source="read", slot0="R1", frame=int(f)) for i, f in enumerate(C.frame)]


def _scores(p, reads):
    """reads: (frame, team read, margin, pixels the box is moved)"""
    pd.DataFrame([dict(frame=f, alliance="red", x0=BOX[0] + dx, y0=BOX[1], x1=BOX[2] + dx, y1=BOX[3], pred=t, margin=g) for f, t, g, dx in reads],
                 columns=["frame", "alliance", "x0", "y0", "x1", "y1", "pred", "margin"]).to_csv(p, index=False)
    return p


def test_only_a_clear_near_read_of_another_team_refuses(tmp_path):
    C = _crops(range(0, 300, 15))
    reads = [(40, 67, 8.7, 4), (100, 67, 2.0, 0), (140, 67, 20.0, 60), (160, 9771, 6.0, 0), (170, 67, 9.0, 0), (285, 67, np.nan, 0)]
    rows, rec = IL.number_guard(_rows(C), C, _scores(tmp_path / "s.csv", reads))
    gone = sorted(set(C.frame) - {r["frame"] for r in rows})
    # 40: clear, frames 30 and 45 beside it; 100: not clear; 140: another robot's box; 165: 160 and 170 are equally near, the reads tie, its own team counts; 180: only 170 is near
    assert gone == [30, 45, 180] and rec == {"refused": 3, "kept_marked": 0, "refused_by_team": {"9771": 3}}
    assert not any("reads_as" in r for r in rows)


def test_a_team_with_few_photos_keeps_them_marked(tmp_path):
    C = _crops(range(0, 90, 15))
    s = _scores(tmp_path / "s.csv", [(30, 67, 9.0, 0), (45, 67, 9.0, 0)])
    rows, rec = IL.number_guard(_rows(C), C, s)
    assert rec == {"refused": 0, "kept_marked": 2, "refused_by_team": {}}
    assert [r["crop"] for r in rows] == list(range(6)) and {r.get("reads_as") for r in rows} == {None, 67}
    rows, rec = IL.number_guard(_rows(C), C, s, {9771: 20})                 # photos of earlier matches count
    assert rec["kept_marked"] == 0 and rec["refused"] == 2 and len(rows) == 4


@pytest.mark.parametrize("how", ["off", "no file"])
def test_off_or_without_the_reads_nothing_changes(tmp_path, monkeypatch, how):
    C = _crops(range(0, 300, 15))
    s = _scores(tmp_path / "s.csv", [(30, 67, 9.0, 0)])
    if how == "off":
        monkeypatch.setenv("FRC_PHOTO_NUMBER_GUARD", "0")
    else:
        s = tmp_path / "none.csv"
    r = _rows(C)
    assert IL.number_guard(r, C, s) == (r, None)


def test_another_crop_takes_the_place_and_the_mark_is_stored(tmp_path):
    C = _crops(range(0, 600, 15))
    e = np.arange(len(C) * 2, dtype=np.float32).reshape(-1, 2)
    st = IL.Store("2026xx", "m1", tmp_path)
    pos = pd.DataFrame(columns=["slot", "frame", "x_m", "y_m"]).set_index(["slot", "frame"])
    rows, _ = IL.number_guard(_rows(C), C, _scores(tmp_path / "s.csv", [(300, 67, 9.0, 0)]))
    assert IL._write_photos("2026xx_qm1", st, C, e, rows, pos, 10, {"source": "read"})["photos"] == 10
    P, _ = st.load("2026xx_qm1")
    assert "reads_as" not in P and 300 not in set(P.frame) and IL._own_counts(st, "2026xx_qm2") == {9771: 10} and IL._own_counts(st, "2026xx_qm1") == {}
    few = _crops(range(0, 60, 15))
    rows, _ = IL.number_guard(_rows(few), few, _scores(tmp_path / "t.csv", [(30, 67, 9.0, 0)]))
    IL._write_photos("2026xx_qm2", st, few, e, rows, pos, 10, {"source": "read"})
    P, _ = st.load("2026xx_qm2")
    assert len(P) == 4 and set(P.reads_as.dropna()) == {67}


def test_what_was_read_in_a_broadcast_stall_refuses_nothing(tmp_path):
    """Frames 100 to 199 show a replay: the crop at 90 lies beside a read of another robot in it."""
    from frc_vision_scout.stalls import FrameMap

    C = _crops([90, 300])
    s = _scores(tmp_path / "s.csv", [(100, 67, 9.0, 0), (300, 67, 9.0, 0)])
    rows, rec = IL.number_guard(_rows(C), C, s, {9771: 20}, FrameMap([(100, 200)]))
    assert [r["frame"] for r in rows] == [90] and rec["refused"] == 1
