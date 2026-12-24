"""Tests for FRC_SHOTS_AREA_MAX=auto (experiment 69): the match's camera fit picks the blob finder's largest blob area.
The cap grows with the ball's size from AREA_MAX (360 px, small balls) to the 900 px of the championship's low, close camera (experiment 109). Since experiment 70 unset means auto; 0 / off is the fixed cap of before; an
explicit number still works. The cameras below are real
stored fits (numbers copied from their calibration.json). No video is read.
Run: python -m pytest tests"""
import json

import numpy as np
import pytest

from frc_vision_scout import shots_detect as SD
from frc_vision_scout.field import Camera

FITS = {
    # Ontario, Waterloo qualification 22 (camera of the simulated wat_qm10): median ball area at 2 m about 155 px
    "2026onwat_qm22": {"rvec": [0.028942995542709366, -2.5062387891189912, 1.876887211252103],
                       "tvec": [8.194511089509056, 0.592929775367438, 27.109371954798863],
                       "fx": 2181.3321784894974, "fy": 2180.0280836746197, "cx": 981.4990142257967,
                       "cy": 202.75676446842073, "k": [0.34257540707028494, 0.14519617457427716, 0.06194414653729629]},
    # championship day 1: Daly qualification 45 (the simulated dal_qm45's camera) and Curie qualification 3, the
    # day-1 fit closest to the threshold (318 px)
    "2026dal_qm45": {"rvec": [1.9278654620590567, -0.00033217311619164957, 0.0240291486769844],
                     "tvec": [-8.253288620684934, 1.6281876750231035, 5.916003700312804],
                     "fx": 1133.6224548564198, "fy": 1169.9226119968453, "cx": 954.5135778404672,
                     "cy": 286.35498303555505, "k": [-0.1517573103038148, 0.14215100900593367, -0.09157878919624164]},
    "2026cur_qm3": {"rvec": [2.042874985036786, 0.0146913136803618, -0.019003085866292155],
                    "tvec": [-8.28922736810528, 0.5226304245029229, 6.500032477306186],
                    "fx": 1275.415432877522, "fy": 1281.8917244326249, "cx": 959.3914722823084,
                    "cy": 470.83513844039555, "k": [0.2996059051965522, -0.9671886509251197, 1.3639811944512816]},
    # championship low camera: Einstein semifinal 5 match 1 (the simulated Einstein match's camera) and Newton
    # qualification 124, the low-camera fit closest to the threshold (354 px)
    "2026cmptx_sf5m1": {"rvec": [1.9585706715358873, 0.02709942283557932, -0.03670480118575325],
                        "tvec": [-8.033825245998333, 1.017646125182254, 6.148958090626393],
                        "fx": 1274.0169944586353, "fy": 1287.7037473311127, "cx": 923.1452397658823,
                        "cy": 358.7285439875034, "k": [0.03111569897580495, 0.6262913646561097, -0.4514040348883431]},
    "2026new_qm124": {"rvec": [1.918766575093717, 0.0022038729384650383, -0.022485853530919284],
                      "tvec": [-8.191065484508444, 1.9496422401098172, 5.687884381149059],
                      "fx": 1187.075615791628, "fy": 1171.534214358648, "cx": 968.8069418202929,
                      "cy": 199.78198603934925, "k": [0.3775929457585493, -0.7840311511907131, 0.27963744872685675]},
}
HIGH = ["2026onwat_qm22", "2026dal_qm45", "2026cur_qm3"]
LOW = ["2026cmptx_sf5m1", "2026new_qm124"]


def cam(m):
    return Camera.from_dict(FITS[m])


CAPS = {"2026onwat_qm22": 442, "2026dal_qm45": 526, "2026cur_qm3": 854}      # high cameras: 900 / 335 times the ball's area


def test_the_cap_grows_with_the_ball_and_low_cameras_get_the_highest():
    for m in HIGH:
        assert abs(SD.auto_area_cap(cam(m)) - CAPS[m]) <= 2 and not SD.low_camera({"cap": 0, "ball_area_px": SD.ball_area_median(cam(m))}), m
    for m in LOW:
        assert SD.auto_area_cap(cam(m)) == SD._AUTO["low_camera_cap"] and SD.low_camera({"cap": 0, "ball_area_px": SD.ball_area_median(cam(m))}), m


def test_the_cap_has_no_jump_and_small_balls_keep_360(monkeypatch):
    size = lambda a: monkeypatch.setattr(SD, "ball_area_median", lambda c: a) or SD.auto_area_cap(None)      # noqa: E731
    assert [size(a) for a in (60, 116, 134)] == [360] * 3                       # Hemlock, Israel, Apollo, Cabarrus: as before
    assert [size(a) for a in (335, 336, 600)] == [900] * 3
    c = [size(a) for a in range(100, 400)]
    assert max(np.diff(c)) <= 3 and min(np.diff(c)) >= 0
    assert SD.low_camera({"cap": 900, "ball_area_px": None}) and not SD.low_camera({"cap": 360, "ball_area_px": None})


def test_ball_area_measure_and_margin():
    a = {m: SD.ball_area_median(cam(m)) for m in FITS}
    assert 130 < a["2026onwat_qm22"] < 220
    assert abs(a["2026cur_qm3"] - 317.7) < 1.0
    assert abs(a["2026new_qm124"] - 353.7) < 1.0
    assert a["2026cmptx_sf5m1"] > 400
    assert max(a[m] for m in HIGH) < SD._AUTO["threshold_px"] < min(a[m] for m in LOW)


def test_a_camera_that_sees_no_field_keeps_360():
    c = cam("2026cmptx_sf5m1")
    c.rvec = c.rvec + np.array([0.0, 3.0, 0.0])          # turned away from the field
    assert np.isnan(SD.ball_area_median(c))
    assert SD.auto_area_cap(c) == SD.AREA_MAX


def _fits(tmp_path, monkeypatch):
    for m in FITS:   # each match's calibration.json in a temporary out folder
        (tmp_path / m).mkdir()
        (tmp_path / m / "calibration.json").write_text(json.dumps({"camera": dict(FITS[m], model="kannala_brandt_fisheye")}))
    from frc_vision_scout import field
    monkeypatch.setattr(field, "calibration_path", lambda mid: tmp_path / mid / "calibration.json")


def test_off_is_the_fixed_cap_of_before(tmp_path, monkeypatch):
    _fits(tmp_path, monkeypatch)
    for off in ("0", "off", " OFF ", "fixed"):
        monkeypatch.setenv(SD.AREA_ENV, off)
        for m in FITS:
            assert SD.area_max(m) == 360, (off, m)       # off: AREA_MAX, the fit is not used
        assert SD.area_max() == 360
        assert not SD.area_auto()


@pytest.mark.parametrize("setting", [None, "", "auto", " AUTO "])
def test_unset_and_auto_read_the_match_fit(tmp_path, monkeypatch, setting):
    _fits(tmp_path, monkeypatch)
    if setting is None:
        monkeypatch.delenv(SD.AREA_ENV, raising=False)   # the default since experiment 70
    else:
        monkeypatch.setenv(SD.AREA_ENV, setting)
    assert SD.area_auto()
    for m in HIGH:
        assert abs(SD.area_max(m) - CAPS[m]) <= 2, m
        assert SD.auto_area_info(m)["cap"] == SD.area_max(m)
    for m in LOW:
        assert SD.area_max(m) == SD._AUTO["low_camera_cap"], m
    info = SD.auto_area_info("2026cmptx_sf5m1")
    assert info["ball_area_px"] > info["threshold_px"]
    assert SD.area_max("no_such_match") == 360            # no camera fit: the fixed cap
    assert SD.auto_area_info("no_such_match")["note"] == "no camera fit"
    if setting in ("auto", " AUTO "):
        with pytest.raises(ValueError):
            SD.area_max()                                 # an explicit auto needs the match
    else:
        assert SD.area_max() == 360                       # default without a match id: the fixed cap


def test_an_explicit_number_still_wins(monkeypatch):
    monkeypatch.setenv(SD.AREA_ENV, "1200")
    assert SD.area_max("2026onwat_qm22") == 1200
    assert SD.area_max() == 1200
    monkeypatch.setenv(SD.AREA_ENV, "3")
    with pytest.raises(ValueError):
        SD.area_max()
    monkeypatch.setenv(SD.AREA_ENV, "-5")
    with pytest.raises(ValueError):
        SD.area_max()


def test_report_parameters_unchanged():
    # shots_report.json lists shots_detect's upper-case numbers: the rule's numbers live in a dict, not among them
    names = {k for k, v in vars(SD).items() if k.isupper() and isinstance(v, (int, float, tuple, list))}
    assert not any("AUTO" in k for k in names)
