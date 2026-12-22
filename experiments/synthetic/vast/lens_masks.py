"""Turn the straight Workbench masks of the end cameras (baku_render.js, view_id_engine) into masks through their own lens.

Run on the render machine in /root/blender after a part has finished: python3 lens_masks.py jobs/JOB/render_TAG0 ...
Every pixel centre of the lens picture is followed out through the lens polynomial Cycles uses and looked up in the
straight picture, nearest pixel, never blended: a mask holds codes, not colours. The straight pictures are removed once
their mask is written. Needs only NumPy and Pillow.
"""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


def lookup(rec):
    """Row and column in the straight picture for each pixel of the lens picture."""
    lens = rec["lens"]
    w, h = lens["render_size"]
    W, H = rec["size"]
    x, y = np.meshgrid(np.arange(w) + .5 - w/2, np.arange(h) + .5 - h/2)
    d = np.hypot(x, y)
    theta = -np.polynomial.polynomial.polyval(d*lens["sensor_width_mm"]/w, np.float32(lens["fisheye_polynomial"]).astype(float))
    if theta.max() >= lens["fisheye_fov_rad"]/2:
        raise ValueError("the lens picture has corners beyond its field of view")
    k = rec["f_px"]*np.tan(theta)/np.maximum(d, 1e-9)
    col, row = np.floor(W/2 + x*k).astype(int), np.floor(H/2 + y*k).astype(int)
    if col.min() < 0 or row.min() < 0 or col.max() >= W or row.max() >= H:
        raise ValueError("the straight picture does not cover the lens")
    return row, col


def one(row, col, size, out, src):
    with Image.open(src) as im:
        if im.mode != "RGB" or list(im.size) != size:
            raise ValueError(f"{src}: {im.mode} {im.size}, expected RGB {size}")
        a = np.asarray(im)[row, col]
    part = out/(src.name + ".partial")
    Image.fromarray(a).save(part, "PNG", compress_level=2)
    part.replace(out/src.name)
    src.unlink()


def main(folder):
    timing = json.loads((folder/"timing.json").read_bytes())
    for name, rec in timing.get("wide_ids", {}).items():
        out = folder/name
        out.mkdir(exist_ok=True)
        files = sorted((folder/rec["from"]).glob("frame_*.png"))
        row, col = lookup(rec)
        with ProcessPoolExecutor(12) as pool:
            for _ in pool.map(partial(one, row, col, rec["size"], out), files, chunksize=4):
                pass
        n = sum(1 for _ in out.glob("frame_*.png"))
        if n != len(timing["frames"]):
            raise SystemExit(f"{out}: {n} masks for {len(timing['frames'])} frames")
        print(out, n, "masks")


if __name__ == "__main__":
    for f in sys.argv[1:]:
        main(Path(f))
