"""Tests for the position offset correction (track.py: POSITION_OFFSET_M, FRC_POSITION_OFFSET_M): every detection's
floor position is moved a fixed distance directly away from the camera, and with the setting at 0 nothing changes.
Run: python tests/test_position_offset.py (prints ok) or with pytest."""
import os

import numpy as np
import pandas as pd

from frc_vision_scout import track
from frc_vision_scout.field import Calibration, Camera

ENV = track.POSITION_OFFSET_ENV


def _camera() -> Camera:
    """A plain camera 19 m behind the near side of the field, 5.5 m up, looking at the field centre."""
    import cv2

    C = np.array([8.3, 27.0, 5.5])
    z = np.array([8.27, 4.03, 0.0]) - C
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    rvec, _ = cv2.Rodrigues(R)
    return Camera(rvec.ravel(), -R @ C, 2000.0, 2000.0, 960.0, 270.0, np.zeros(4))


def _with_env(value, fn):
    old = os.environ.get(ENV)
    try:
        if value is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = value
        return fn()
    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old


def test_setting_default_off_and_bad_values():
    assert _with_env(None, track.position_offset_m) == track.POSITION_OFFSET_M
    assert _with_env("", track.position_offset_m) == track.POSITION_OFFSET_M
    for off in ("0", "0.0", "off", "OFF", "no", "false"):
        assert _with_env(off, track.position_offset_m) == 0.0
    assert _with_env("0.2", track.position_offset_m) == 0.2
    for bad in ("abc", "-0.1", "3", "nan"):
        try:
            _with_env(bad, track.position_offset_m)
        except ValueError as e:
            assert ENV in str(e)
        else:
            raise AssertionError(f"{bad!r} was accepted")
    assert 0.0 <= track.POSITION_OFFSET_M <= 0.3     # never beyond what simulation measured


def test_shift_is_a_fixed_distance_straight_away_from_the_camera():
    cam = np.array([8.3, 27.0, 5.5])
    xy = np.array([[8.3, 4.0], [1.0, 7.5], [15.5, 0.5], [3.0, 2.0]])
    out = track.shift_from_camera(xy, cam, 0.15)
    moved = out - xy
    assert np.allclose(np.linalg.norm(moved, axis=1), 0.15)
    away = xy - cam[:2]
    away /= np.linalg.norm(away, axis=1)[:, None]
    assert np.allclose(moved / 0.15, away)                       # along the camera-to-robot line
    assert np.allclose(out[0], [8.3, 3.85])                      # straight in front of the camera: only y changes
    assert np.all(np.linalg.norm(out - cam[:2], axis=1) > np.linalg.norm(xy - cam[:2], axis=1))   # farther, never nearer
    assert track.shift_from_camera(xy, cam, 0.0) is xy           # off: the very same array, untouched


def _detections(cal, pts):
    uv = cal.field_to_image(np.c_[pts, np.full(len(pts), track.BUMPER_H)])
    rows = []
    for f in range(3):
        for (u, v) in uv:
            rows.append(dict(frame=f, x0=u - 40, y0=v - 45, x1=u + 40, y1=v + 12, alliance="red", conf=0.9, bx=u, by=v))
    return pd.DataFrame(rows)


def test_prepare_detections_off_is_unchanged_and_on_moves_only_the_floor_position():
    cam = _camera()
    cal = Calibration("t", cam, {})
    pts = np.array([[4.0, 2.0], [8.0, 4.0], [12.0, 6.5]])
    det = _detections(cal, pts)
    old = track.load_detections
    track.load_detections = lambda m: det.copy()
    try:
        log0, log1 = {}, {}
        d0 = track.prepare_detections("t", 0, 2, cal, log0, offset_m=0.0)
        d1 = track.prepare_detections("t", 0, 2, cal, log1, offset_m=0.15)
        dd = _with_env("0", lambda: track.prepare_detections("t", 0, 2, cal, {}))          # the setting, off
        de = _with_env("0.15", lambda: track.prepare_detections("t", 0, 2, cal, {}))       # the setting, on
    finally:
        track.load_detections = old
    assert len(d0) == len(d1) == 9
    # off: the plain projection of the bumper point, and no trace of the correction in the log
    assert np.allclose(d0[["fx", "fy"]].to_numpy(), np.tile(pts, (3, 1)), atol=1e-6)
    assert "position_offset_m" not in log0 and log1["position_offset_m"] == 0.15
    pd.testing.assert_frame_equal(d0, dd)
    pd.testing.assert_frame_equal(d1, de)
    # on: 0.15 m farther from the camera, on the same line; pixels, boxes and the noise model are not touched
    c = cam.center[:2]
    r0 = np.linalg.norm(d0[["fx", "fy"]].to_numpy() - c, axis=1)
    r1 = np.linalg.norm(d1[["fx", "fy"]].to_numpy() - c, axis=1)
    assert np.allclose(r1 - r0, 0.15, atol=1e-9)
    same = [k for k in d0.columns if k not in ("fx", "fy")]
    pd.testing.assert_frame_equal(d0[same], d1[same])


def test_points_pushed_off_the_far_side_are_dropped_and_near_side_points_come_back():
    cam = _camera()
    cal = Calibration("t", cam, {})
    # 0.05 m from the far rail: on the carpet uncorrected, off it once moved 0.15 m away from the camera;
    # 0.03 m inside the near limit's wrong side (y just over Y_MAX): dropped uncorrected, kept once moved
    pts = np.array([[8.0, 0.05], [8.0, track.Y_MAX + 0.03]])
    det = _detections(cal, pts)
    old = track.load_detections
    track.load_detections = lambda m: det.copy()
    try:
        d0 = track.prepare_detections("t", 0, 2, cal, {}, offset_m=0.0)
        d1 = track.prepare_detections("t", 0, 2, cal, {}, offset_m=0.15)
    finally:
        track.load_detections = old
    assert set(np.round(d0.fy, 2)) == {0.05} and len(d0) == 3
    assert len(d1) == 3 and np.all(d1.fy > track.Y_MAX - 0.15) and np.all(d1.fy <= track.Y_MAX)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("ok")
