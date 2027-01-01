"""Frame and spec hashes captured before field_tall, with each season loaded in its own process."""
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from frc_vision_scout import layout as L


# Layouts added after the first hashes were taken: they have hashes of their own.
NEWER = ("cmp2026_red_left", "cmp2026_red_left_full")
OFFSEASON = ("chezy_split",)      # 2026's own screen of an off-season event, with a bar of its own (tests/test_chezy_bar.py)


def old_specs():
    specs = {name: spec for name, spec in L.COMPOSITES.items() if name not in (*NEWER, *OFFSEASON)}
    for y in (0, 250):
        for bar in [b for b in L.BAR_STYLES if b != "chezy"]:
            for swap in (False, True):
                specs[f"{bar}-{y}-{swap}"] = L.Spec(y, bar, swap, y == 0)
    specs["placed"] = L.Spec(2, "large", False, False, field_rows=(2, 356), side_place=L.SidePlace(376, 825, 650, 650))
    specs["later"] = L.Spec(90, "large_top", views_y0=646, later=(100, 90, False))
    return specs


def layout_bytes(specs):
    frame = np.random.default_rng(139).integers(0, 256, (1080, 1920, 3), np.uint8)
    pixels, settings = hashlib.sha256(), hashlib.sha256()
    for _, spec in sorted(specs.items()):
        assert L.spec_from(spec.as_dict()) == spec
        settings.update(json.dumps(spec.as_dict()).encode())
        for views in (False, True):
            pixels.update(L.normalise(frame, spec, side_views=views))
    return pixels.hexdigest(), settings.hexdigest()


def both():
    return layout_bytes(old_specs()) + layout_bytes({name: L.COMPOSITES[name] for name in NEWER if name in L.COMPOSITES})


# SHA-256 of the serialised layouts: the older ones, then the newer.
SETTINGS = {
    2026: ("bc52adac2491478799a670b04eac490065abc621063d6d7dcb1fa8b6d08bc3a7",
           "d455dc706afafa7ae308902be63019fc8c8cb49212b5b6faeca0cd26baffcab7"),
    2025: ("8d02d1d91516bd6d7210f7e5614be2e7edb255e3b83cff079fc613753858315b",
           "d455dc706afafa7ae308902be63019fc8c8cb49212b5b6faeca0cd26baffcab7"),
    2024: ("3ad1e0778a42d850b4ff8d4748f8f963a11d66b582d551646798e76ac7c94d20",
           "d455dc706afafa7ae308902be63019fc8c8cb49212b5b6faeca0cd26baffcab7"),
}
# SHA-256 of the complete normalised frames in both view modes, the same two. OpenCV rounds a resized picture differently on each kind of processor,
# so the hashes hold for one kind only; on any other the pictures are not compared.
PIXELS = {
    ("arm64", 2026): ("f8c8e2c9a446f4e2e3af1f196b1e18edf88c9682fb531a67a26fc28a8809eac9",
                     "850de9e7ab0ce58f6d88bef9f3c81c9ec968db4b2260771156be65bb16275da8"),
    ("arm64", 2025): ("af71af45aa61fa5b94359200c1bcdd0411c39117b9546f0701c541933e8c7d2d",
                     "850de9e7ab0ce58f6d88bef9f3c81c9ec968db4b2260771156be65bb16275da8"),
    ("arm64", 2024): ("664439b9c919a3e240e20b04c90b2bbe07bd73beb7cf09021678745e893435e9",
                     "850de9e7ab0ce58f6d88bef9f3c81c9ec968db4b2260771156be65bb16275da8"),
    ("x86_64", 2026): ("51a60e483d4e2aa0791c5f455f33b27ad747e87aa8d6a3071378fad82ce1add6",
                     "850de9e7ab0ce58f6d88bef9f3c81c9ec968db4b2260771156be65bb16275da8"),
    ("x86_64", 2025): ("ee6e6a85e72a6c0044f9cecb12c1fa32e8a3c8737272aa20b06540384aa05346",
                     "850de9e7ab0ce58f6d88bef9f3c81c9ec968db4b2260771156be65bb16275da8"),
    ("x86_64", 2024): ("a429ac8e7f57fe16401627b3bc04dd5151484a40b647922c5d0ac35d4a37f416",
                     "850de9e7ab0ce58f6d88bef9f3c81c9ec968db4b2260771156be65bb16275da8"),
}


@pytest.mark.parametrize("year", SETTINGS)
def test_existing_layouts_are_byte_identical(year):
    result = subprocess.check_output([sys.executable, str(Path(__file__))], text=True,
                                     env={**os.environ, "FRC_SEASON": str(year)}).split()
    assert tuple(result[1::2]) == SETTINGS[year]
    if (platform.machine().lower(), year) not in PIXELS:
        pytest.skip(f"no picture hashes for {platform.machine()}")
    assert tuple(result[0::2]) == PIXELS[platform.machine().lower(), year]


if __name__ == "__main__":
    print(*both())
