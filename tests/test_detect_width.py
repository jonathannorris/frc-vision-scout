"""FRC_DETECT_WIDTH: the network sees a smaller picture, boxes and bumper points come back in the picture's own pixels. No video, no weights."""
import numpy as np
import pytest

from frc_vision_scout import detect

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")


def test_only_wide_pictures_are_shrunk_and_both_directions_alike():
    assert detect.shrunk(416, 1920, 1920) == (416, 1920, 416)
    assert detect.shrunk(416, 1920, 1280) == (277, 1280, 288)
    assert detect.shrunk(544, 1920, 1280) == (363, 1280, 384)
    assert detect.shrunk(288, 960, 1280) == (288, 960, 288)       # the alliance views at half size stay as they are


def test_the_setting_is_checked(monkeypatch):
    monkeypatch.delenv("FRC_DETECT_WIDTH", raising=False)
    assert detect.net_width() == 1920
    monkeypatch.setenv("FRC_DETECT_WIDTH", "1280")
    assert detect.net_width() == 1280
    for bad in ("1300", "2048", "100"):
        monkeypatch.setenv("FRC_DETECT_WIDTH", bad)
        with pytest.raises(ValueError):
            detect.net_width()


class _Net:
    """Finds the one white square of a black picture: its box and centre, in the pixels of the picture it is given."""

    def __call__(self, x):
        self.seen = tuple(x.shape)
        out = []
        for p in x[:, 0]:
            r, c = (p > 0.5).nonzero(as_tuple=True)
            y0, y1, x0, x1 = float(r.min()), float(r.max()) + 1, float(c.min()), float(c.max()) + 1
            out.append([(x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, 0.9, 0.1, (x0 + x1) / 2, (y0 + y1) / 2, 1.0])
        return torch.tensor(out)[:, :, None]


@pytest.mark.parametrize("width", [1920, 1440, 1280])
def test_boxes_come_back_in_the_pictures_own_pixels(width):
    d = detect.YoloRobotDetector.__new__(detect.YoloRobotDetector)
    d.net, d.dev, d.half, d.conf, d.iou, d.nc, d.kpt_shape, d.width = _Net(), torch.device("cpu"), False, 0.01, 0.5, 2, (1, 3), width
    crop = np.zeros((416, 1920, 3), np.uint8)
    crop[300:360, 1500:1590] = 255
    (rows,), fine = d._batch_once([crop])
    assert fine and d.net.seen[3] == width and d.net.seen[2] % 32 == 0
    assert np.allclose(rows[0, :4], [1500, 300, 1590, 360], atol=1.6) and np.allclose(rows[0, 6:8], [1545, 330], atol=1.0)
