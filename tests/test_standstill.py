"""The broadcast's score bar stands still while the match goes on, and then catches up (standstill.py). A drawn match, no video."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import standstill as SS

F, MS, TS = 30, 60, 60 + 23 * 30                    # match starts at frame 60; teleop 23 s later
EV = dict(match_start=MS, auto_end=MS + 600, teleop_start=TS, match_end=TS + 4200)
N = EV["match_end"] + 150


def _bar(red_shots=(), freeze=(), video_freeze=()):
    """overlay rows per frame of a match in which red's balls are counted at these frames; freeze: [(a, b)] the graphic holds"""
    f = np.arange(N)
    s = (f - MS) / F
    clock = np.where(f < MS, 20, np.where(f < EV["auto_end"], 20 - np.floor(s), np.where(f < TS, 0, 140 - np.floor((f - TS) / F))))
    k = np.r_[np.zeros(6, int), SS.shift_at(np.maximum(clock, 0), f, EV)[:-6]]
    o = pd.DataFrame(dict(timer_s=np.maximum(clock, 0).astype(float), shift_num=np.where(k > 0, k, np.nan), shift_timer_s=np.nan,
                          red_fuel=np.bincount(np.asarray(red_shots, int), minlength=N)[:N].cumsum().astype(float), blue_fuel=0.0,
                          red_arrow=np.isin(k, (0, 1, 2, 4, 6)), blue_arrow=np.isin(k, (0, 1, 3, 5, 6))), index=f)
    o["red_score"], o["blue_score"] = o.red_fuel + 5, 0.0
    for a, b in freeze:
        o.iloc[a:b] = o.iloc[a].to_numpy()
    ch = [dict(shift=int(q), frame=int(np.flatnonzero(o.shift_num == q)[0])) for q in range(1, 7) if (o.shift_num == q).any()]
    return o, ch


def test_a_held_clock_that_has_lost_the_time_is_the_graphic():
    o, _ = _bar(freeze=[(TS + 1500, TS + 1950)])
    s = SS.find(o.timer_s, EV, F)
    assert len(s) == 1 and s[0]["from"] == TS + 1500 and s[0]["to"] == TS + 1950 and s[0]["clock"] == [90.0, 75.0]


def test_a_steady_clock_a_frozen_video_and_the_pause_are_none():
    o, _ = _bar()
    assert SS.find(o.timer_s, EV, F) == []
    t = o.timer_s.to_numpy().copy()
    held = np.r_[t[:TS + 1500], np.full(300, t[TS + 1500]), t[TS + 1500:]][:N]             # ten seconds of still video, then on from there
    assert SS.find(pd.Series(held), EV, F) == []


def test_held_from_auto_into_teleop_and_to_the_buzzer():
    o, _ = _bar(freeze=[(MS + 300, TS + 150), (EV["match_end"] - 300, EV["match_end"] + 40)])
    s = SS.find(o.timer_s, EV, F)
    assert [x["clock"] for x in s] == [[10.0, 135.0], [10.0, None]]


def test_the_bar_is_mended():
    a, b = TS + 900, TS + 1500                                 # shift 2 ends at 1050 + 6
    shots = np.arange(TS + 400, TS + 1050, 10)
    truth, right = _bar(shots)
    o, ch = _bar(shots, [(a, b)])
    assert next(c for c in ch if c["shift"] == 3)["frame"] == b                              # shift 3 seems to begin at the thaw
    s = SS.find(o.timer_s, EV, F)
    m, changes = SS.mend(o, ch, EV, F, s)
    assert [(c["shift"], c["frame"]) for c in changes] == [(c["shift"], c["frame"]) for c in right]
    assert (m.timer_s - truth.timer_s).abs().max() <= 1 and (m.shift_num.fillna(0) == truth.shift_num.fillna(0)).all()
    assert (m.red_arrow == truth.red_arrow).all() and (m.blue_arrow == truth.blue_arrow).all()
    assert m.red_fuel.iloc[-1] == len(shots) and (m.red_fuel.diff().fillna(0) >= 0).all()
    assert (m.red_fuel - truth.red_fuel).abs().max() <= 5 and (m.red_score - m.red_fuel == 5).all()
    out = [c for c in o if not m[c].drop(range(a, b + 1)).equals(o[c].drop(range(a, b + 1)))]
    assert not out                                                                        # nothing else changes


def test_a_shift_nobody_saw_is_put_in():
    o, ch = _bar(freeze=[(TS + 1700, TS + 2600)])              # shift 4 (1800 to 2550) whole
    assert [c["shift"] for c in ch] == [1, 2, 3, 5, 6]
    m, changes = SS.mend(o, ch, EV, F, SS.find(o.timer_s, EV, F))
    assert [(c["shift"], c["frame"] - TS) for c in changes] == [(k, 30 * s + 6) for k, s in zip(range(1, 7), SS.SHIFTS)]
    assert m.red_arrow[TS + 2000] and not m.blue_arrow[TS + 2000]


def test_a_false_reading_before_teleop_and_a_piece_of_missing_video():
    o, ch = _bar()
    gap = 240                                                  # eight seconds of video are missing in shift 3
    o = pd.concat([o[:TS + 1200], o[TS + 1200 + gap:]]).reset_index(drop=True)
    ev = EV | dict(match_end=EV["match_end"] - gap)
    ch = [dict(shift=4, frame=TS - 1)] + [c if c["frame"] < TS + 1200 else c | dict(frame=c["frame"] - gap) for c in ch]
    a, b = TS + 2000, TS + 2400                                # shift 5 begins at 2550 - 240 + 6 meanwhile
    o.iloc[a:b] = o.iloc[a].to_numpy()
    shown = [c if c["shift"] != 5 else c | dict(frame=b) for c in ch]
    s = SS.find(o.timer_s, ev, F)
    assert len(s) == 1
    _, changes = SS.mend(o, shown, ev, F, s)
    assert [(c["shift"], c["frame"]) for c in changes] == [(c["shift"], c["frame"]) for c in ch]


def test_the_catch_up_goes_to_the_attempts_of_the_stretch():
    a, b = TS + 1900, TS + 2350
    shots = np.r_[np.arange(a - 60, a + 60, 6), np.arange(a + 300, a + 360, 6)]
    o, ch = _bar(shots + 83, [(a, b)])
    raw = np.diff(o.red_fuel, prepend=0).astype(int)
    s = SS.find(o.timer_s, EV, F)
    m, _ = SS.mend(o, ch, EV, F, s)
    e = np.bincount(shots, minlength=N).astype(float)
    inc = SS.by_attempts(np.diff(m.red_fuel, prepend=0).astype(int), raw, 0, e, m.red_arrow.to_numpy(float), F, s)
    assert inc.sum() == len(shots) and inc.max() <= 2
    assert inc[:a + 200].sum() == pytest.approx(20, abs=2) and inc[a + 230:a + 330].sum() <= 1


def test_attempts_after_the_hub_went_off_draw_nothing():
    a, b = TS + 2400, TS + 2800                                # shift 4 ends at 2550 + 6
    o, ch = _bar(np.arange(a - 100, a + 130, 10), [(a, b)])
    s = SS.find(o.timer_s, EV, F)
    m, _ = SS.mend(o, ch, EV, F, s)
    e = np.bincount(np.arange(a - 180, b, 10), minlength=N).astype(float)                 # fires on into shift 5
    inc = SS.by_attempts(np.diff(m.red_fuel, prepend=0).astype(int), np.diff(o.red_fuel, prepend=0).astype(int), 0, e, m.red_arrow.to_numpy(float), F, s)
    assert inc.sum() == 23 and inc[TS + 2556 + 62:].sum() == 0


def test_a_count_that_went_on_is_left_alone():
    o, ch = _bar(np.arange(TS + 1800, TS + 2500, 20))
    live = o.red_fuel.copy()
    o.iloc[TS + 1900:TS + 2350] = o.iloc[TS + 1900].to_numpy()
    o["red_fuel"] = live                                       # only the clock hung
    m, _ = SS.mend(o, ch, EV, F, SS.find(o.timer_s, EV, F))
    assert m.red_fuel.equals(live)


def test_the_export_reads_the_same_bar(tmp_path):
    a, b = TS + 900, TS + 1500
    o, ch = _bar(np.arange(TS + 400, TS + 1050, 10), [(a, b)])
    s = SS.find(o.timer_s, EV, F)
    m, changes = SS.mend(o, ch, EV, F, s)
    SS.write(tmp_path, m, changes, [x | {"last": b} for x in s], {"red": 1, "blue": 0}, lambda f: f)
    doc = json.loads((tmp_path / SS.FILE).read_text())
    ovd = {c: [None if v != v else int(v) for v in o[c].astype(float)] for c in ("timer_s", "shift_num", "red_fuel", "red_arrow")}
    got, osum = SS.apply(ovd, {"shift_changes": ch, "final": 1}, doc)
    for c in ovd:
        assert got[c] == [None if v != v else int(v) for v in m[c].astype(float)]
    assert osum["final"] == 1 and [c["frame"] for c in osum["shift_changes"]] == [c["frame"] for c in changes]


def test_the_export_shows_no_step_back_between_two_stretches(tmp_path):
    """the clock moves for a moment, the fuel perhaps not: one catch-up over both stretches, so the frames between them are mended as well (2026onham_qm33: 94, then 68)"""
    a, b, c = TS + 900, TS + 1200, TS + 1500
    shots = np.arange(TS + 400, TS + 1050, 10)
    o, ch = _bar(shots, [(a, c)])
    o.loc[b:c - 1, "timer_s"] = np.r_[100, np.full(c - b - 1, 99)].repeat([30] + [1] * (c - b - 1))[:c - b].astype(float)      # 1:40 for a second, then 1:39 held
    s = SS.find(o.timer_s, EV, F)
    assert len(s) == 2 and s[1]["since"] == s[0]["from"] == a
    m, changes = SS.mend(o, ch, EV, F, s)
    SS.write(tmp_path, m, changes, [x | {"last": x["to"]} for x in s], {"red": 1, "blue": 0}, lambda f: f)
    got, _ = SS.apply({"red_fuel": [int(v) for v in o.red_fuel]}, {}, json.loads((tmp_path / SS.FILE).read_text()))
    assert np.diff(got["red_fuel"]).min() >= 0 and got["red_fuel"] == [int(v) for v in m.red_fuel]


def test_switch(monkeypatch):
    monkeypatch.delenv("FRC_BAR_STANDSTILL", raising=False)
    assert SS.enabled()
    monkeypatch.setenv("FRC_BAR_STANDSTILL", "0")
    assert not SS.enabled()


def test_the_results_screen_settles_how_much_was_auto():
    inc = np.zeros(1000, int)
    inc[100], inc[700] = 30, 36                                 # held from 200 to 700, 36 caught up; teleop starts at 450
    at, arrow, s = np.zeros(1000), np.ones(1000, bool), [{"from": 200, "to": 700}]
    at[210:300], at[500:560] = 1.0, 1.0
    out = SS.by_attempts(inc, inc, 0, at, arrow, F, s, 450, 50)
    assert out[:450].sum() == 50 and out.sum() == 66 and out[450:].sum() == 16
    assert SS.by_attempts(inc, inc, 0, at, arrow, F, s)[:450].sum() != 50                    # without it the attempts alone say


def test_shifts_from_the_clock_only_where_none_is_shown():
    o, ch = _bar()
    f = o.index.to_numpy()
    d = o.assign(frame=f, phase=np.where(f < MS, "pre", np.where(f < EV["auto_end"], "auto", np.where(f < TS, "transition", np.where(f < EV["match_end"], "teleop", "post")))),
                 shift_total=np.nan, shift_num=np.nan, shift_num_raw=np.nan)
    d.loc[d.frame.between(TS + 1000, TS + 1040), "timer_s"] = np.nan                      # the bar hidden for a moment
    g = SS.from_clock(d, EV, F)
    r = (g.phase == "teleop") & g.timer_s.notna()
    assert g.shift_num[r].notna().all() and g.shift_num[~r].isna().all() and g.shift_num_raw.isna().all()
    got = {q: int(g.frame[g.shift_num == q].iloc[0]) for q in range(1, 7)}
    assert got == {q: TS + F * s for q, s in zip(range(1, 7), SS.SHIFTS)} and all(0 <= c["frame"] - got[c["shift"]] <= 6 for c in ch)
    at = g.set_index("frame")
    assert at.shift_timer_s[TS] == 10 and at.shift_timer_s[TS + F * 10] == 25 and at.shift_timer_s[TS + F * 111] == 29 and (at.shift_total[r.to_numpy()] == 6).all()
    assert d.shift_num.isna().all()                                                      # the table given is not changed
    one = d.copy()
    one.loc[TS + 5, "shift_num_raw"] = 1.0
    assert SS.from_clock(one, EV, F) is None and SS.from_clock(d.assign(timer_s=np.nan), EV, F) is None
    held = d.copy()                                                                      # the graphic holds second 9 of autonomous until 2:04 (Durham qm41)
    held.loc[EV["auto_end"] - 270:TS + 16 * F - 1, "timer_s"] = 9.0
    h = SS.from_clock(held, EV, F)
    assert {q: int(h.frame[h.shift_num == q].iloc[0]) for q in range(1, 7)} == got and h.shift_num.dropna().is_monotonic_increasing


def _late(jump, n, start, to):
    """The graphic holds from start to `to`; the clock thaws then, red's fuel jumps only at `jump`."""
    o, ch = _bar(freeze=[(start, to)])
    o.loc[jump:, "red_fuel"] += n
    o.loc[jump:, "red_score"] += n
    return o, ch


def test_fuel_that_comes_after_the_thaw_while_the_hub_is_off_belongs_to_the_last_active_shift():
    # shift 4 (red on) is held from 1:15 on, shift 5 (red off) begins at 0:55 inside the stretch; thaw at 0:50, the 40 come 4 s later
    a, b, j = TS + 1950, TS + 2700, TS + 2820
    o, ch = _late(j, 40, a, b)
    s = SS.find(o.timer_s, EV, F)
    assert len(s) == 1 and s[0]["from"] == a and s[0]["to"] == b
    raw = np.diff(o.red_fuel.to_numpy(), prepend=0.0).astype(int)
    m, _ = SS.mend(o, ch, EV, F, s)
    on = SS.counts(SS._true(m.red_arrow), F)
    assert not on[j] and SS.catch_up(raw, 0, s[0], F) is None and SS.catch_up(raw, 0, s[0], F, on)[1:] == (j, 40)
    off5 = TS + 2550                                                      # shift 5 begins
    got = m.red_fuel.to_numpy()
    assert got[off5 + int(SS.TAIL_S * F)] == 40 and got[a - 1] == 0 and got[-1] == 40 and (np.diff(got) >= 0).all() and (np.diff(got) <= 1).all()
    inc = np.diff(m.red_fuel.to_numpy(), prepend=0.0).round().astype(int)
    none = SS.by_attempts(inc, raw, 0, np.zeros(N), SS._true(m.red_arrow).astype(float), F, s)
    assert none.sum() == 40 and none[off5 + int(SS.TAIL_S * F) + 1:].sum() == 0 and none[:a].sum() == 0
    shots = np.zeros(N)
    shots[TS + 2100] = 5                                                  # with attempts it goes where they would have counted
    some = SS.by_attempts(inc, raw, 0, shots, SS._true(m.red_arrow).astype(float), F, s)
    assert some.sum() == 40 and some[TS + 2100:TS + 2100 + 8 * F].sum() == 40


def test_late_fuel_of_an_active_hub_or_much_later_is_left_where_it_is():
    a, b = TS + 1950, TS + 2700
    for al, j in (("red", b + int(SS.LATE_S * F) + 30), ("blue", TS + 2820)):        # too late; blue's hub counts in shift 5
        o, ch = _bar(freeze=[(a, b)])
        o.loc[j:, f"{al}_fuel"] += 40
        s = SS.find(o.timer_s, EV, F)
        m, _ = SS.mend(o, ch, EV, F, s)
        assert (m[f"{al}_fuel"] == o[f"{al}_fuel"]).all()
