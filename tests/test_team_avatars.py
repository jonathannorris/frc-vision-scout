"""dashboard/team_avatars.py: the newest usable picture of every team, as a small PNG with the same pixels. No network."""
import base64
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
import team_avatars as ta  # noqa: E402

spec = importlib.util.spec_from_file_location("hosting_sync", ROOT / "hosting" / "sync.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


def im(seed, colours=5, alpha=255):
    px = [((seed * 7 + i % colours) % 256, (i % colours) * 3 % 256, seed, 255 if i % 3 else alpha) for i in range(1600)]
    return Image.frombytes("RGBA", (40, 40), bytes(v for p in px for v in p))


def code(picture, **how):
    out = io.BytesIO()
    picture.save(out, "PNG", **how)
    return base64.b64encode(out.getvalue()).decode()


def test_the_newest_picture_that_is_not_flat(tmp_path):
    flat = Image.new("RGBA", (40, 40), "#123456")
    raw = {"2024": {"1": code(im(1)), "2": code(im(2)), "3": code(flat), "9985": code(im(9))}, "2026": {"1": code(im(3)), "2": code(im(4))}, "2027": {"1": code(im(5)), "2": code(flat)}}
    assert ta.make(raw, tmp_path) == {"1": "2027", "2": "2026"}
    for team, seed in (("1", 5), ("2", 4)):
        assert Image.open(tmp_path / f"{team}.png").convert("RGBA").tobytes() == im(seed).tobytes()


@pytest.mark.parametrize("picture", [im(1), im(1, alpha=0), im(2, colours=250, alpha=90), Image.effect_noise((40, 40), 90).convert("RGBA"),
                                     Image.merge("RGB", [Image.effect_noise((40, 40), 90) for _ in range(3)]).convert("RGBA")])
def test_same_pixels_and_fit_to_publish(picture, tmp_path):
    ta.make({"2026": {"610": code(picture, icc_profile=b"profile", dpi=(72, 72))}}, tmp_path)
    body = (tmp_path / "610.png").read_bytes()
    assert Image.open(io.BytesIO(body)).convert("RGBA").tobytes() == picture.tobytes()
    assert sync.png_problem(body, ["0123456789abcdefSECRET"]) is None
    assert json.loads((tmp_path / "index.json").read_text())["icons"]["610"] == hashlib.sha1(body).hexdigest()[:8]


def test_only_what_changed_is_written_and_a_lost_icon_goes(tmp_path):
    ta.make({"2026": {"1": code(im(1)), "2": code(im(2))}}, tmp_path)
    before = (tmp_path / "1.png").stat().st_mtime_ns
    ta.make({"2026": {"1": code(im(1)), "3": code(im(3))}}, tmp_path)
    assert (tmp_path / "1.png").stat().st_mtime_ns == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1.png", "3.png", "index.json"]
    with pytest.raises(SystemExit):
        ta.make({}, tmp_path)
    assert (tmp_path / "1.png").exists()


def test_a_dark_drawing_on_a_see_through_ground_is_marked(tmp_path):
    ink = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    ink.paste((20, 20, 20, 255), (10, 10, 30, 30))
    ink.putpixel((15, 15), (30, 30, 30, 255))
    ta.make({"2026": {"7": code(ink), "8": code(im(200))}}, tmp_path)
    assert json.loads((tmp_path / "index.json").read_text())["light"] == [7]
