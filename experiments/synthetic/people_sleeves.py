"""Give the figure Sports_Female_02 a plain T-shirt.

    python experiments/synthetic/people_sleeves.py <people kit folder, or a job's surfaces/people> [...]

The figure wears a pale vest top that no dye reached (its cloth mask came out empty), so from the far side of a hall it
read as bare skin. This turns the shoulders and the upper arms of its body picture into cloth, levels the cloth like
the other figures' and marks all of it as cloth (the picture's fourth channel), so it takes the dyes like any shirt.
people_kit_build.py does it for a new kit; run this on an older kit or job. A picture that already has its sleeves is left alone."""
import sys
from pathlib import Path

import cv2
import numpy as np

NAME = "Sports_Female_02_body.png"
SLEEVE = 118 / 512                                       # how much of the arm's strip, from the shoulder, is sleeve


def sleeves(im):
    """The body picture (BGRA) with its T-shirt."""
    n = im.shape[0]
    bgr = im[..., :3].astype(np.float32)
    hi, lo = bgr.max(2), bgr.min(2)
    skin = (hi > 60) & (hi - lo > 0.18 * hi) & (bgr[..., 2] > bgr[..., 0])
    y, x = np.mgrid[:n, :n] / n
    torso = (x > 0.33) & (x < 0.68) & (y < 0.80)
    # the arms' strips meet the torso at x = 0.42 and 0.58
    arm = (y > 0.22) & (y < 0.56) & (x > 0.42 - SLEEVE) & (x < 0.58 + SLEEVE)
    neck = ((x - 0.5) / 0.062) ** 2 + ((y - 0.435) / 0.085) ** 2 < 1
    vest = torso & (hi - lo < 0.12 * hi + 6) & (hi > 70)
    cloth = (vest | (skin & (arm | torso))) & ~(neck & (skin | (hi < 70)))
    cloth = cv2.morphologyEx(cloth.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
    grey = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2GRAY).astype(np.float32)
    soft = cloth.astype(np.float32)
    local = cv2.GaussianBlur(grey * soft, (0, 0), n / 40) / np.maximum(cv2.GaussianBlur(soft, (0, 0), n / 40), 1e-3)
    folds = np.clip(188 * grey / np.maximum(local, 1), 120, 225)
    out = im.copy()
    a = cv2.GaussianBlur(soft, (0, 0), 0.8)
    out[..., :3] = np.where(cloth[..., None], folds[..., None], bgr).round().astype(np.uint8)
    out[..., 3] = np.maximum(im[..., 3], (a * 255).round()).astype(np.uint8)
    return out


def dress(folder):
    path = Path(folder) / NAME
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if im is None or im.shape[2] < 4 or (im[..., 3] > 127).mean() > 0.05:
        return print(path, "left alone")
    cv2.imwrite(str(path), sleeves(im), [cv2.IMWRITE_PNG_COMPRESSION, 7])
    print(path, "T-shirt")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        dress(arg)
