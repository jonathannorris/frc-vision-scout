"""The review video's name labels (render.py: name_label, smooth_states, NameStates, draw_label): how sure each
robot's name is (experiment 71's id_state), drawn per frame; matches without that data drawn exactly as before.
Light: no video, no model.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_render_names.py
"""
import json

import numpy as np
import pandas as pd

from frc_vision_scout import render as R


# ------------------------------------------------------------------ label choice
def test_label_choice():
    assert R.name_label("R2", "2056", "C") == ("2056", "C")
    assert R.name_label("R2", "2056", "P") == ("2056", "P")
    assert R.name_label("R2", "2056", "U") == ("R2", "U")      # unknown: the slot, never the number
    assert R.name_label("R2", "2056", None) == ("2056", None)   # no certainty data: as before
    assert R.name_label("R2", "2056", "-") == ("2056", None)
    assert R.name_label("B1", "B1", "U") == ("B1", "U")
    for st in ("C", "P", "U", None):
        assert "?" not in R.name_label("R1", "1114", st)[0]


# ------------------------------------------------------------------ smoothing (same cases as the site's node test)
def test_smoothing():
    S = R.smooth_states
    assert S("CCCCCUUCCCCC", 5) == "CCCCCCCCCCCC"
    assert S("UUUUUUCUUUUUU", 5) == "UUUUUUUUUUUUU"
    assert S("CCCCCUUUUUCCCCC", 5) == "CCCCCUUUUUCCCCC"
    assert S("CCCCCUPPPPP", 5) == "CCCCCPPPPPP"
    assert S("CCCCCCPPUUUUUU", 5) == "CCCCCCUUUUUUUU"
    assert S("UUUUUUCCPPPPPP", 5) == "UUUUUUPPPPPPPP"
    assert S("UUCCCCCCC", 5) == "UUCCCCCCC"
    assert S("CCCCC--UUCCCCC", 5) == "CCCCC--UUCCCCC"
    assert S("CCCCCCCCPUPUPUPCCCCCCCC", 6) == "CCCCCCCCUUUUUUUCCCCCCCC"
    assert S("CCCCCCCCPUPUPUPCCCCCCCC", 8) == "C" * 23
    assert S("", 5) == "" and S("----", 5) == "----"
    s = "CCCPUPCCCCCCUUUUUUUPPCUUUUUCCCCCC-CPC"
    assert len(S(s, 15)) == len(s) and S(s, 1) == s


# ------------------------------------------------------------------ drawing
def test_draw_label_styles():
    def draw(name, coasted=False):
        img = np.zeros((60, 160, 3), np.uint8)
        R.draw_label(img, "R3" if name == "U" else "1114", (10, 10), "R1", coasted, 0.75, name=name)
        return img

    plain, plain_c = draw(None), draw(None, True)
    c, p, u = draw("C"), draw("P"), draw("U")
    # confirmed and seen: the same filled label as before
    assert np.array_equal(c, plain)
    # probable: not filled (dark inside), shade border
    assert c[20:30, 40:45].mean() > p[20:30, 40:45].mean() + 40
    assert tuple(p[11, 60]) == R.SHADE["R1"]
    # unknown: grey, no colour
    assert np.abs(u.astype(int)[..., 0] - u.astype(int)[..., 2]).max() < 30
    # estimated: dashed border, different from seen, for every state
    for name in ("C", "P", "U"):
        assert not np.array_equal(draw(name), draw(name, True))
    assert not np.array_equal(plain, plain_c)


def _tracks(n=60, f0=100):
    rows = []
    for s in R.SLOTS:
        for k in range(n):
            rows.append(dict(frame=f0 + k, slot=s, team=1000 + R.SLOTS.index(s), x_m=2.0 + R.SLOTS.index(s), y_m=4.0,
                             u_px=200.0 + 250 * R.SLOTS.index(s), v_px=300.0, x0=np.nan, y0=np.nan, x1=np.nan,
                             y1=np.nan, speed_mps=1.0, status="detected" if k % 10 else "coasted",
                             zone="neutral_zone"))
    return pd.DataFrame(rows)


def test_no_data_draws_exactly_as_before():
    tr = _tracks()
    sa = R.SlotArrays(tr, 100, 159)
    teams = R.slot_teams(tr)
    mm = np.full((R.MM_H, R.MM_W, 3), 200, np.uint8)
    img = np.full((1080, 1920, 3), 60, np.uint8)
    plain = R.compose_frame(img, 120, sa, teams, mm, None)
    # no name state at this frame ("-" everywhere): labels as before; only the panel's key is added
    empty = R.NameStates({s: "-" * 60 for s in R.SLOTS}, 100, "test")
    a = R.compose_frame(img, 120, sa, teams, mm, None, None, empty)
    assert np.array_equal(a[:R.TOP_H], plain[:R.TOP_H])                    # camera view identical
    assert np.array_equal(a[:, :R.PANEL_X0], plain[:, :R.PANEL_X0])        # minimap identical
    # with states: R2 unknown shows "R2", not 1001
    st = R.NameStates({s: ("U" if s == "R2" else "C") * 60 for s in R.SLOTS}, 100, "test")
    b = R.compose_frame(img, 120, sa, teams, mm, None, None, st)
    assert not np.array_equal(b[:R.TOP_H], plain[:R.TOP_H])


def test_load_from_export_and_guards(tmp_path, monkeypatch):
    tr = _tracks()
    monkeypatch.setenv("FRC_DASH_DIR", str(tmp_path))
    monkeypatch.setattr(R, "out_dir", lambda m: tmp_path / "out" / m)   # no pipeline output: no joins
    # no export: None (as before)
    assert R.NameStates.load("t_qm1", tr, 100, 159, fps=10) is None
    d = tmp_path / "t_qm1"
    d.mkdir()

    def export(states, status=None):
        st = status or "".join("c" if k % 10 == 0 else "d" for k in range(60))
        fr = {"tracks_f0": 100, "tracks": {s: {"status": st, "id_state": states.get(s, "C" * 60)} for s in R.SLOTS}}
        (d / "frames.json").write_text(json.dumps(fr))

    # an export without the field: None
    (d / "frames.json").write_text(json.dumps({"tracks_f0": 100, "tracks": {s: {"status": "d" * 60} for s in R.SLOTS}}))
    assert R.NameStates.load("t_qm1", tr, 100, 159, fps=10) is None
    # with the field: read, smoothed at 0.5 s (5 frames at 10 fps)
    export({"R1": "C" * 20 + "UU" + "C" * 18 + "U" * 20})
    ns = R.NameStates.load("t_qm1", tr, 100, 159, fps=10)
    assert ns is not None and ns.source.startswith("export")
    assert ns.at("R1", 121) == "C"            # the 2-frame U was smoothed away
    assert ns.at("R1", 150) == "U"
    assert ns.at("R1", 99) is None and ns.at("R1", 160) is None
    # an export whose detected / estimated status does not match these tracks is not used
    export({}, status="d" * 60)
    assert R.NameStates.load("t_qm1", tr, 100, 159, fps=10) is None
