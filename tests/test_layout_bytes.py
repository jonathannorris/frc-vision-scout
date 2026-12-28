"""Frame and spec hashes captured before field_tall, with each season loaded in its own process."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from frc_vision_scout import layout as L


# Layouts added after the hashes were taken.
NEWER = ("cmp2026_red_left", "cmp2026_red_left_full")


def old_layout_bytes():
    specs = {name: spec for name, spec in L.COMPOSITES.items() if name not in NEWER}
    for y in (0, 250):
        for bar in L.BAR_STYLES:
            for swap in (False, True):
                specs[f"{bar}-{y}-{swap}"] = L.Spec(y, bar, swap, y == 0)
    specs["placed"] = L.Spec(2, "large", False, False, field_rows=(2, 356), side_place=L.SidePlace(376, 825, 650, 650))
    specs["later"] = L.Spec(90, "large_top", views_y0=646, later=(100, 90, False))
    frame = np.random.default_rng(139).integers(0, 256, (1080, 1920, 3), np.uint8)
    pixels, settings = hashlib.sha256(), hashlib.sha256()
    for _, spec in sorted(specs.items()):
        assert L.spec_from(spec.as_dict()) == spec
        settings.update(json.dumps(spec.as_dict()).encode())
        for views in (False, True):
            pixels.update(L.normalise(frame, spec, side_views=views))
    return pixels.hexdigest(), settings.hexdigest()


# SHA-256 of the complete normalised frames in both view modes, then of the serialised layouts.
EXPECTED = {
    2026: ("f8c8e2c9a446f4e2e3af1f196b1e18edf88c9682fb531a67a26fc28a8809eac9",
           "bc52adac2491478799a670b04eac490065abc621063d6d7dcb1fa8b6d08bc3a7"),
    2025: ("af71af45aa61fa5b94359200c1bcdd0411c39117b9546f0701c541933e8c7d2d",
           "8d02d1d91516bd6d7210f7e5614be2e7edb255e3b83cff079fc613753858315b"),
    2024: ("664439b9c919a3e240e20b04c90b2bbe07bd73beb7cf09021678745e893435e9",
           "3ad1e0778a42d850b4ff8d4748f8f963a11d66b582d551646798e76ac7c94d20"),
}


@pytest.mark.parametrize("year", EXPECTED)
def test_existing_layouts_are_byte_identical(year):
    result = subprocess.check_output([sys.executable, str(Path(__file__))], text=True,
                                     env={**os.environ, "FRC_SEASON": str(year)})
    assert tuple(result.split()) == EXPECTED[year]


if __name__ == "__main__":
    print(*old_layout_bytes())
