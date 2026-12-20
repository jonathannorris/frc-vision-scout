"""The review video's "not seen" rule (render.py: not_seen_frames, coast_run_length, not_seen_mask, SlotArrays,
compose_frame): a robot is not seen for the whole of any unbroken coasted run longer than round(1.0 * fps) frames;
nothing is drawn for it on the camera view, the minimap keeps a faint marker at the last detected position, and
its panel row says "not seen N s". Same cases as the site's tests/dashboard/not_seen.test.mjs. Light: no video.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_render_not_seen.py
"""
import numpy as np
import pandas as pd

from frc_vision_scout import render as R


def _mask(s, fps):
    return [int(v) for v in R.not_seen_mask([c == "c" for c in s], fps)]


def test_limit_and_mask():
    assert R.NOT_SEEN_S == 1.0
    assert R.not_seen_frames(30) == 30 and R.not_seen_frames(29.97) == 30 and R.not_seen_frames(59.94) == 60
    assert R.not_seen_frames(2.5) == 3          # halves round up, as JavaScript's Math.round
    assert list(R.coast_depth([c == "c" for c in "dcccd"])) == [0, 1, 2, 3, 0]
    assert list(R.coast_run_length([c == "c" for c in "dccccd-cc"])) == [0, 4, 4, 4, 4, 0, 0, 2, 2]
    assert _mask("dcccd", 3) == [0, 0, 0, 0, 0]              # at the limit: estimated
    assert _mask("dccccd", 3) == [0, 1, 1, 1, 1, 0]          # longer: the whole run, from its first frame
    assert _mask("cccc-ccd-cc", 3) == [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]
    assert _mask("ddcccc", 3) == [0, 0, 1, 1, 1, 1]
    assert _mask("", 3) == []
    assert sum(_mask("d" + "c" * 30 + "d", 30)) == 0
    assert sum(_mask("d" + "c" * 31 + "d", 30)) == 31


def _tracks(status_by_slot, f0=100):
    rows = []
    for s in R.SLOTS:
        st = status_by_slot.get(s, "d" * 60)
        for k, c in enumerate(st):
            if c == "-":
                continue
            j = R.SLOTS.index(s)
            rows.append(dict(frame=f0 + k, slot=s, team=1000 + j, x_m=2.0 + 2 * j + 0.02 * k, y_m=4.0,
                             u_px=200.0 + 250 * j + k, v_px=300.0, x0=150.0 + 250 * j + k, y0=250.0,
                             x1=250.0 + 250 * j + k, y1=350.0, speed_mps=1.0,
                             status="detected" if c == "d" else "coasted", zone="neutral_zone"))
    return pd.DataFrame(rows)


def test_slot_arrays_window_and_last_seen():
    st = "d" * 10 + "c" * 25 + "d" * 25      # a 25-frame gap at 10 fps: not seen (limit 10)
    tr = _tracks({"R1": st, "R2": "d" * 20 + "c" * 10 + "d" * 30})
    sa = R.SlotArrays(tr, 100, 159, fps=10)
    a = sa.d["R1"]
    assert not a["not_seen"][9] and a["not_seen"][10] and a["not_seen"][34] and not a["not_seen"][35]
    assert a["ns_depth"][34] == 25
    assert abs(a["last_x_m"][20] - (2.0 + 0.02 * 9)) < 1e-9     # the position at the last detected frame
    assert not sa.d["R2"]["not_seen"].any()                    # 10 frames = the limit: estimated
    # a window that starts inside the gap agrees with the whole track
    sb = R.SlotArrays(tr, 120, 159, fps=10)
    assert sb.d["R1"]["not_seen"][0] and sb.d["R1"]["ns_depth"][0] == 11
    assert abs(sb.d["R1"]["last_x_m"][0] - (2.0 + 0.02 * 9)) < 1e-9
    # and one that ends inside it (looks ahead to the run's length)
    sc = R.SlotArrays(tr, 100, 112, fps=10)
    assert sc.d["R1"]["not_seen"][10]


def _frame(sa, tr, f, monkeypatch):
    monkeypatch.setattr(R.cfg, "FPS", 10.0)
    teams = R.slot_teams(tr)
    mm = np.full((R.MM_H, R.MM_W, 3), 200, np.uint8)
    img = np.full((1080, 1920, 3), 60, np.uint8)
    legend = []
    real = R.draw_panel
    monkeypatch.setattr(R, "draw_panel", lambda out, ov, fr, lg, *a, **k: (legend.extend(lg), real(out, ov, fr, lg, *a, **k)))
    return R.compose_frame(img, f, sa, teams, mm, None), legend


def test_compose_not_seen(monkeypatch):
    st = "d" * 10 + "c" * 25 + "d" * 25
    tr = _tracks({"R1": st})
    sa = R.SlotArrays(tr, 100, 159, fps=10)
    base_tr = _tracks({"R1": "-" * 60})       # the same match without R1: what the camera view must look like
    base = R.SlotArrays(base_tr, 100, 159, fps=10)
    for f in (110, 120, 134):                 # first frame of the gap, middle, last
        out, legend = _frame(sa, tr, f, monkeypatch)
        ref, _ = _frame(base, base_tr, f, monkeypatch)
        # camera view: nothing at all for R1 (no box, marker, label, trail)
        assert np.array_equal(out[:R.TOP_H], ref[:R.TOP_H]), f
        # minimap: something faint for R1 (its marker at the last seen position)
        assert not np.array_equal(out[R.MM_Y0:R.MM_Y0 + R.MM_H, R.MM_X0:R.MM_X0 + R.MM_W],
                                  ref[R.MM_Y0:R.MM_Y0 + R.MM_H, R.MM_X0:R.MM_X0 + R.MM_W]), f
        row = [r for r in legend if r[0] == "R1"][0]
        k = (f - 109) // 10
        assert row[2] == f"not seen {k if k >= 1 else '<1'} s" and row[4] == "", row
    # seen again: drawn as before
    out, legend = _frame(sa, tr, 135, monkeypatch)
    row = [r for r in legend if r[0] == "R1"][0]
    assert row[2] == "neutral" and row[3] is False


def test_no_long_gap_draws_exactly_as_before(monkeypatch):
    """Tracks with gaps of at most a second: the same pixels as the renderer without the rule (frozen copy of the
    old per-robot drawing: not_seen all False gives the old code path)."""
    tr = _tracks({s: "".join("c" if k % 10 == 0 else "d" for k in range(60)) for s in R.SLOTS})
    sa = R.SlotArrays(tr, 100, 159, fps=10)
    assert not any(sa.d[s]["not_seen"].any() for s in R.SLOTS)
    out, _ = _frame(sa, tr, 130, monkeypatch)
    for s in R.SLOTS:
        for k in ("not_seen", "ns_depth", "last_x_m", "last_y_m"):
            sa.d[s].pop(k)                    # without the fields compose_frame takes the old path
    sa.d["R1"]["not_seen"] = None
    old, _ = _frame(sa, tr, 130, monkeypatch)
    assert np.array_equal(out, old)
