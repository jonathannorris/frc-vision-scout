"""Corners of field AprilTags are named from the decoded pattern, not from their height in the picture."""
import cv2
import numpy as np

from frc_vision_scout.field_landmarks import detect_tags


def _picture(quad, tag=17):
    """A 36h11 tag, upright for somebody facing it, drawn so that its tl, tr, br, bl corners lie on `quad`."""
    m = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), tag, 160)
    m = cv2.copyMakeBorder(cv2.rotate(m, cv2.ROTATE_180), 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
    src = np.array([[40, 40], [200, 40], [200, 200], [40, 200]], np.float32) - 0.5
    H = cv2.getPerspectiveTransform(src, np.asarray(quad, np.float32))
    im = cv2.warpPerspective(m, H, (200, 200), flags=cv2.INTER_AREA, borderValue=90)
    return cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)


QUADS = {     # tl, tr, br, bl in the picture
    "facing the camera": [(70, 70), (110, 70), (110, 110), (70, 110)],
    "slanted": [(70, 60), (100, 80), (100, 120), (70, 100)],
    "steep, near end on the right": [(70, 40), (100, 85), (100, 125), (70, 80)],
    "steep, near end on the left": [(70, 85), (100, 40), (100, 80), (70, 125)],
}


def test_corners_are_named_from_the_pattern():
    for name, quad in QUADS.items():
        got = detect_tags(np.array([_picture(quad)] * 4))
        assert list(got) == [17], name
        for k, want in zip(("tl", "tr", "br", "bl"), quad):
            assert np.hypot(*(np.array(got[17][k]) - want)) < 2.0, (name, k, got[17][k])
