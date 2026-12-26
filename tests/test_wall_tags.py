"""A fit that misses the tags on the alliance walls must not go through unseen (2026arc_qm38, 26 Dec 2026)."""
import cv2
import numpy as np
import pytest

from frc_vision_scout import field as F
from frc_vision_scout import field_geometry as G
from frc_vision_scout import wall_plates as P

CORNERS = ("tl", "tr", "br", "bl")


def camera(k=(-0.10, 0.05, -0.04), fx=1120.0):
    """A field camera like the ones in Houston: 3.6 m up, 4.9 m outside the far rail, looking at the middle."""
    c = F._look_at_camera([8.4, -4.9, 3.6], [G.CENTER_X, G.CENTER_Y, 0.0], fx)
    return F.Camera(c.rvec, c.tvec, fx, fx, 960.0, 270.0, np.array(k))


def landmarks(cam, tags, corners=CORNERS):
    return [dict(key=f"tag{t}_{n}", uv=cam.project(G.tag_corners(t)[n][None])[0].tolist()) for t in tags for n in corners]


def test_the_right_camera_hits_the_walls():
    cam = camera()
    problems, num = F.check_walls(cam, landmarks(cam, (15, 16, 29, 30, 18)))
    assert problems == [] and num["walls_to_look_at"] == {}
    assert set(num["tags"]) == {15, 16, 29, 30} and max(v["px"] for v in num["tags"].values()) < 0.5      # tag 18 hangs on a hub


def test_a_lens_wrong_at_the_edge_is_stopped():
    pts, wrong = landmarks(camera(), (18, 27, 29, 30)), camera(k=(0.35, 0.2, 0.0))
    (why,), num = F.check_walls(wrong, pts)
    assert "29" in why and "30" in why and min(v["floor_in"] for v in num["tags"].values()) > F.WALL_MISS_MAX_IN
    problems, num = F.check_walls(wrong, pts, misread=[29, 30])            # somebody looked: the tags were misread
    assert problems == [] and set(num["walls_to_look_at"]) == {"red", "blue"}


def test_the_miss_is_measured_on_the_floor():
    cam = camera()
    c, foot = G.tag_corners(30)["c"], np.array([[0.0, G.tag_corners(30)["c"][1], 0.10]])
    near = foot + [0.0, 0.254, 0.0]                                        # ten inches along the wall
    uv = cam.project(c[None])[0] + cam.project(near)[0] - cam.project(foot)[0]
    assert F.wall_miss(cam, 30, uv)[1] == pytest.approx(10.0, abs=0.7)


def test_between_the_two_limits_the_wall_is_named(monkeypatch):
    cam = camera()
    pts = landmarks(cam, (29, 30))
    for p in pts:
        p["uv"][0] += 6.0
    inches = [v["floor_in"] for v in F.check_walls(cam, pts)[1]["tags"].values()]
    monkeypatch.setattr(F, "WALL_MISS_LOOK_IN", np.mean(inches) - 0.5)
    monkeypatch.setattr(F, "WALL_MISS_MAX_IN", np.mean(inches) + 0.5)
    problems, num = F.check_walls(cam, pts)
    assert problems == [] and "in off" in num["walls_to_look_at"]["blue"]


def test_a_wall_nobody_saw_is_named_not_passed():
    cam = camera()
    dark = np.full((540, 1920, 3), 45, np.uint8)
    problems, num = F.check_walls(cam, [], dark)
    assert problems == [] and set(num["walls_to_look_at"]) == {"red", "blue"}
    far = picture(cam, (15, 16, 31, 32), (90.0, 0.0))                      # plates far from their place: perhaps something else
    problems, num = F.check_walls(cam, [], far)
    assert problems == [] and set(num["walls_to_look_at"]) == {"red", "blue"}
    assert {v["how"] for v in num["tags"].values()} == {"far plate"}


def test_corners_in_the_wrong_order_and_single_corners():
    cam = camera()
    pts = landmarks(cam, (29,))
    turned = [dict(p, key=f"tag29_{CORNERS[(i + 1) % 4]}") for i, p in enumerate(pts)]
    assert F.wall_miss(cam, 29, F.wall_tag_points(turned)[29])[0] < 0.5
    assert F.wall_tag_points(pts[:3]) == {}
    assert F.wall_tag_points([dict(key="tag30_c", uv=[5.0, 7.0])]) == {30: (5.0, 7.0)}


def picture(cam, tags, shift=(0.0, 0.0)):
    im = np.full((540, 1920, 3), 45, np.uint8)
    for t in tags:
        q = np.array([G.tag_corners(t)[n] for n in CORNERS])
        mid = q.mean(0)
        for scale, grey in ((1.6, 235), (1.0, 30)):
            uv = cam.project(mid + (q - mid) * scale) + shift
            cv2.fillPoly(im, [np.round(uv * 16).astype(np.int32)], (grey,) * 3, cv2.LINE_AA, 4)
    return im


@pytest.mark.parametrize("shift", [(0.0, 0.0), (25.0, -3.0)])
def test_plates_are_measured_without_reading_the_tag(shift):
    cam = camera()
    problems, num = F.check_walls(cam, [], picture(cam, (15, 16, 31, 32), shift))
    assert set(num["tags"]) == {15, 16, 31, 32} and num["walls_to_look_at"] == {}
    assert all(abs(v["px"] - np.hypot(*shift)) < 1.0 and v["how"] == "plate" for v in num["tags"].values())
    assert bool(problems) == (shift[0] > 0)


def test_one_plate_alone_is_not_enough():
    cam = camera()
    assert P.find(picture(cam, (15,)), cam) == {}


def test_the_event_check_names_the_match(tmp_path):
    import json
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
    import check_event

    assert check_event.walls(tmp_path) == []
    w = {"camera_check": {"walls": {"walls_to_look_at": {"blue": "no tag read"}}}, "reused_from": "2026x_qm1"}
    (tmp_path / "calibration.json").write_text(json.dumps(w))
    assert check_event.walls(tmp_path) == ["look camera fit of 2026x_qm1 not proven at the blue wall: no tag read"]
