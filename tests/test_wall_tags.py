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
    miss = F.wall_tag_misses(cam, landmarks(cam, (15, 16, 29, 30, 18)))
    assert set(miss) == {15, 16, 29, 30} and max(miss.values()) < 0.5      # tag 18 hangs on a hub, not on a wall
    assert F.wall_tag_problems(miss) == []


def test_a_lens_wrong_at_the_edge_is_stopped():
    pts = landmarks(camera(), (18, 27, 29, 30))
    miss = F.wall_tag_misses(camera(k=(0.35, 0.2, 0.0)), pts)
    assert min(miss.values()) > F.WALL_TAG_MAX_PX
    (why,) = F.wall_tag_problems(miss)
    assert "wall tags 29" in why and "30" in why
    assert F.wall_tag_problems(miss, misread=[29, 30]) == []               # somebody looked: the tags were misread


def test_corners_in_the_wrong_order_and_single_corners():
    cam = camera()
    pts = landmarks(cam, (29,))
    turned = [dict(p, key=f"tag29_{CORNERS[(i + 1) % 4]}") for i, p in enumerate(pts)]
    assert F.wall_tag_misses(cam, turned)[29] < 0.5
    assert F.wall_tag_misses(cam, pts[:2]) == {}
    assert F.wall_tag_misses(cam, [dict(key="tag30_c", uv=(cam.project(G.tag_corners(30)["c"][None])[0] + [12, 0]).tolist())]) == {30: 12.0}


def picture(cam, tags, shift=(0.0, 0.0)):
    im = np.full((540, 1920, 3), 45, np.uint8)
    for t in tags:
        q = np.array([G.tag_corners(t)[n] for n in CORNERS])
        mid = q.mean(0)
        for scale, grey in ((1.6, 235), (1.0, 30)):
            uv = cam.project(mid + (q - mid) * scale) + shift
            cv2.fillPoly(im, [np.round(uv * 16).astype(np.int32)], (grey,) * 3, cv2.LINE_AA, 4)
    return im


@pytest.mark.parametrize("shift", [(0.0, 0.0), (14.0, -3.0)])
def test_plates_are_measured_without_reading_the_tag(shift):
    cam = camera()
    miss = P.misses(picture(cam, (15, 16, 31, 32), shift), cam)
    assert set(miss) == {15, 16, 31, 32}
    assert all(abs(px - np.hypot(*shift)) < 1.0 for px in miss.values())
    assert bool(F.wall_tag_problems(miss)) == (shift[0] > 0)


def test_no_plates_no_answer():
    cam = camera()
    assert P.misses(np.full((540, 1920, 3), 45, np.uint8), cam) == {}
    assert P.misses(picture(cam, (15,)), cam) == {}                        # one plate alone is not enough
