"""Tests for experiment 72's low-camera settings in shots.py: FRC_SHOTS_ATTRIB (attribution margin and stream rule on
the championship's low camera), FRC_SHOTS_SEAM_MERGE (one ball's pieces meeting at the window's top edge joined) and
FRC_SHOTS_ABOVE_WINDOW=auto. All are off by default; unset keeps today's attribution and fragments. No video is read.
Run: python -m pytest tests"""
import numpy as np
import pytest

from frc_vision_scout import shots as S
from frc_vision_scout import shots_detect as SD


def _clear(monkeypatch):
    for k in (S.ATTRIB_ENV, "FRC_SHOTS_ATTRIB_DCHI2", "FRC_SHOTS_ATTRIB_STREAM", S.SEAM_ENV):
        monkeypatch.delenv(k, raising=False)


def test_attribution_unset_is_today(monkeypatch):
    _clear(monkeypatch)
    for v in (None, "", "off", "0"):
        if v is None:
            monkeypatch.delenv(S.ATTRIB_ENV, raising=False)
        else:
            monkeypatch.setenv(S.ATTRIB_ENV, v)
        ap = S.attrib_params("any_match")
        assert ap == {"dchi2_min": S.DCHI2_MIN, "stream": "on", "low_camera": None}


def test_attribution_low_and_overrides(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv(S.ATTRIB_ENV, "low")
    assert S.attrib_params() == {"dchi2_min": 4.0, "stream": "off", "low_camera": True}
    monkeypatch.setenv("FRC_SHOTS_ATTRIB_DCHI2", "3")
    monkeypatch.setenv("FRC_SHOTS_ATTRIB_STREAM", "same")
    assert S.attrib_params() == {"dchi2_min": 3.0, "stream": "same", "low_camera": True}
    monkeypatch.setenv("FRC_SHOTS_ATTRIB_STREAM", "sometimes")
    with pytest.raises(ValueError):
        S.attrib_params()
    monkeypatch.setenv(S.ATTRIB_ENV, "maybe")
    with pytest.raises(ValueError):
        S.attrib_params()


def test_attribution_auto_follows_the_camera_rule(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv(S.ATTRIB_ENV, "auto")
    caps = {"low_match": int(SD._AUTO["low_camera_cap"]), "high_match": SD.AREA_MAX}
    monkeypatch.setattr(SD, "auto_area_info", lambda m: {"cap": caps[m]})
    assert S.attrib_params("low_match") == {"dchi2_min": 4.0, "stream": "off", "low_camera": True}
    assert S.attrib_params("high_match") == {"dchi2_min": S.DCHI2_MIN, "stream": "on", "low_camera": False}
    with pytest.raises(ValueError):
        S.attrib_params()


def test_near_rivals_margin():
    score = {"R1": (10.0, "hub"), "B2": (14.5, "hub"), "R3": (30.0, "free")}
    order = ["R1", "B2", "R3"]
    assert S.near_rivals(score, order, S.DCHI2_MIN) == ["B2"]     # 4.5 < 6: ambiguous today
    assert S.near_rivals(score, order, 4.0) == []                 # 4.5 >= 4: R1 on the low camera


class _Cal:   # field -> image: 100 px per metre, enough for the stream paths
    @staticmethod
    def field_to_image(X):
        X = np.asarray(X, float)
        return np.c_[X[:, 0] * 100.0, X[:, 1] * 100.0]


def _stream_rows():
    def row(slot, reason, cands, f):
        return dict(slot=slot, unassigned_reason=reason, candidates=cands, launch_frame=f, end_frame=f + 10,
                    launch_x=1.0, launch_y=1.0, launch_z=0.5, vx=1.0, vy=0.0, vz=0.0, stream_px=np.nan)
    rows = [row("R1", "", "R1", 100), row("", "ambiguous", "R1;B2", 104), row("", "ambiguous", "R1;R2", 106)]
    tt = np.arange(0, 11) / 30.0
    pts = np.c_[(1.0 + tt) * 100.0, np.full(len(tt), 100.0)]
    flights = [{"uv": pts}, {"uv": pts}, {"uv": pts}]
    return rows, flights


def test_stream_modes():
    rows, flights = _stream_rows()
    S.resolve_by_stream(flights, rows, _Cal(), "on")
    assert [r["slot"] for r in rows] == ["R1", "R1", "R1"]       # today: both ambiguous launches go to R1
    rows, flights = _stream_rows()
    S.resolve_by_stream(flights, rows, _Cal(), "same")
    assert [r["slot"] for r in rows] == ["R1", "", "R1"]         # R1;B2 mixes alliances: left alone
    rows, flights = _stream_rows()
    S.resolve_by_stream(flights, rows, _Cal(), "off")
    assert [r["slot"] for r in rows] == ["R1", "", ""]


def _piece(f0, f1, v_of_f, du=0.0):
    f = np.arange(f0, f1 + 1)
    return {"f": f, "uv": np.c_[500.0 + 8.0 * f + du, v_of_f(f)]}


def test_seam_join_at_the_window_edge():
    v = lambda f: 2.0 * (f - 110.0)          # noqa: E731  crosses v = 0 (window top edge) at frame 110
    a = _piece(100, 110, v)                  # above the window (v < 0), coming down to the edge
    b = _piece(110, 120, v, du=14.0)         # in the window, first point 14 px off (the ball split at the edge)
    fr, uv = S.seam_join(a, b, "edge")
    assert list(fr) == list(range(100, 121))
    k = list(fr).index(110)
    assert uv[k, 0] == 500.0 + 8.0 * 110 + 7.0          # shared frame: the mean of the two points
    assert S.seam_join(a, _piece(110, 120, v, du=40.0), "edge") is None    # too far apart
    assert S.seam_join(a, _piece(112, 120, v), "edge") is None             # no shared frame: the old rule's case
    assert S.seam_join(a, _piece(108, 110, v), "edge") is None             # b does not end later
    mid = lambda f: 2.0 * (f - 110.0) + 200.0   # noqa: E731  the same meeting mid-window
    am, bm = _piece(100, 110, mid), _piece(110, 120, mid)
    assert S.seam_join(am, bm, "edge") is None and S.seam_join(am, bm, "any") is not None


def test_seam_rms_limit():
    assert S.seam_rms_limit({"rms_free": 0.5}, {"rms_free": 0.5}) == min(S._SEAM["rms"], S.ACC_RMS_FREE)
    assert S.seam_rms_limit({"rms_free": 0.2}, {"rms_free": 0.2}) >= min(S.MERGE_RMS, 0.8)


def test_seam_setting(monkeypatch):
    monkeypatch.delenv(S.SEAM_ENV, raising=False)
    assert S.seam_mode("m") == "off"
    monkeypatch.setenv(S.SEAM_ENV, "any")
    assert S.seam_mode("m") == "any"
    monkeypatch.setenv(S.SEAM_ENV, "sometimes")
    with pytest.raises(ValueError):
        S.seam_mode("m")
    monkeypatch.setenv(S.SEAM_ENV, "auto")
    monkeypatch.setattr(S, "above_window_rows", lambda m: 160 if m == "cmp" else 0)
    assert S.seam_mode("cmp") == "edge" and S.seam_mode("ont") == "off"


def test_above_window_auto(monkeypatch):
    import frc_vision_scout.layout as LY
    monkeypatch.setattr(LY, "match_spec", lambda m: m)
    monkeypatch.setattr(LY, "above_rows", lambda spec: 160)
    balls = {"close": SD._ABOVE_AUTO["min_ball_px"] + 1.0, "far": SD._ABOVE_AUTO["min_ball_px"] - 1.0, "nofit": None}
    monkeypatch.setattr(SD, "auto_area_info", lambda m: {"ball_area_px": balls[m]})
    monkeypatch.delenv(SD.ABOVE_ENV, raising=False)
    assert SD.above_window_rows("close") == 0                       # unset: off
    monkeypatch.setenv(SD.ABOVE_ENV, "1")
    assert SD.above_window_rows("far") == 160                       # on: every match of the layout
    monkeypatch.setenv(SD.ABOVE_ENV, "auto")
    assert [SD.above_window_rows(m) for m in ("close", "far", "nofit")] == [160, 0, 0]


def test_report_parameters_unchanged():
    # shots_report.json lists shots.py's upper-case numbers: the new settings live in dicts and strings
    names = {k for k, v in vars(S).items() if k.isupper() and isinstance(v, (int, float, tuple))}
    assert not any(k.startswith(("_ATTRIB", "_SEAM", "ATTRIB", "SEAM")) for k in names)
    names = {k for k, v in vars(SD).items() if k.isupper() and isinstance(v, (int, float, tuple))}
    assert "_ABOVE_AUTO" not in names
