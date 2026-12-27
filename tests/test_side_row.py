"""experiments/pc_rematch/side_row.py: the centre row of an event's side views, from tags and from the field camera's robots."""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

from frc_vision_scout import side_views as SV

sp = importlib.util.spec_from_file_location("side_row", Path(__file__).resolve().parents[1] / "experiments/pc_rematch/side_row.py")
R = importlib.util.module_from_spec(sp)
sp.loader.exec_module(R)
TRUE = 880


def _view(P, w="red"):
    """Tags of a camera near the red wall, drawn with the centre row TRUE."""
    import cv2

    from frc_vision_scout.view_tags import object_points

    at, eye = P[TRUE], np.array([16.0, 7.6, 0.75])
    z = np.array([13.0, 3.6, 0.55]) - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    M = np.array([x, np.cross(z, x), z])
    x0, y0, x1, y1 = at.rects[w]
    p = np.r_[SV.FOCAL, at.half[w] - x0, at.centre[w] - y0, SV.K1, SV.K2, cv2.Rodrigues(M)[0].ravel(), -M @ eye]
    q = {}
    for t in range(1, 33):
        X = object_points(t)
        if ((X - eye) @ z).min() < 0.5:
            continue
        u = SV._project(p, X)
        if (u > 0).all() and (u < [x1 - x0, y1 - y0]).all():
            q[t] = u
    return q, p


def test_the_tags_find_the_row():
    P = R.places(argparse.Namespace(place=""))
    q, _ = _view(P)
    assert len(q) >= 4, sorted(q)
    e, n = R.tag_errors(q, "red", P)
    assert abs(list(R.ROWS)[int(e.argmin())] - TRUE) <= 20 and n == 4 * len(q)


def test_floor_points_come_back():
    P = R.places(argparse.Namespace(place=""))
    _, p = _view(P)
    spots = np.array([[13.0, 4.0, 0.10], [12.0, 3.0, 0.10], [14.0, 5.0, 0.10]])
    cam = {"K": [[p[0], 0, p[1]], [0, p[0], p[2]], [0, 0, 1]], "dist": [p[3], p[4], 0, 0, 0], "rvec": p[5:8], "tvec": p[8:]}
    xy, front = R.on_floor(cam, SV._project(p, spots))
    assert front.all() and np.abs(xy - spots[:, :2]).max() < 0.01


def test_the_answer_needs_both_ways():
    near = {"tags": {"blue": 880, "red": 900}, "field": {"blue": 900, "red": 900}}
    assert R.answer(near) == {"side_place": {"rows": [752, 1080], "centre": {"blue": 890, "red": 900}}}
    assert R.answer(near, {"rows": [752, 1080], "swap": True})["side_place"]["swap"] is True
    far = R.answer({"tags": {"blue": 840, "red": 800}, "field": {"blue": 900, "red": 820}})
    assert "off" in far and "blue" in far["off"]
    assert R.answer({"tags": {"blue": 880, "red": 800}, "field": {"blue": 920, "red": 840}})["side_place"]["centre"] == {"blue": 900, "red": 820}      # just within
    assert "off" in R.answer({"tags": {"blue": 880, "red": 900}, "field": {"blue": 880}})
    json.dumps(R.answer(near))
