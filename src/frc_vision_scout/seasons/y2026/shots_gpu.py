"""GPU (torch) version of shots_detect.detect_blobs: same masks, bit for bit, so the same blobs (opt-in).

Turned on by FRC_SHOTS_FAST containing "blobs" (or 1/all) together with FRC_SHOTS_DEVICE=<torch device> (e.g. cuda on
the PC's ROCm GPU); otherwise shots_detect.detect_blobs runs its original OpenCV code.

Per frame, as shots_detect (see its docstring), with these implementations:
  yellow mask   a 2^24-entry lookup table (BGR -> in fuel colour range) built per saturation limit with cv2.cvtColor +
                cv2.inRange on every possible colour, so it is exactly OpenCV's HSV conversion on this machine;
  morphology    2x2 open (OpenCV's anchor (1,1): erode and dilate both over offsets {-1, 0}) and the 3x3 dilation as
                max-pooling with neutral borders, as OpenCV's default constant border;
  background    count of yellow frames in the 2H+1 window (integers);
  components    cv2.connectedComponentsWithStats on the CPU on the downloaded final mask (unchanged).
Frames are decoded by OpenCV in a prefetch thread (the same frames as video.iter_frames) and processed in batches.
Equivalence is checked by data/work/gpuport/test_blobs_gpu.py (masks and blobs identical).
"""
from __future__ import annotations

import os
from functools import lru_cache

import cv2
import numpy as np

from . import shots_detect as SD
from .shots_fastfit import prefetch as _prefetch
from ...video import iter_frames

BATCH = int(os.environ.get("FRC_SHOTS_GPU_BATCH", 32))


@lru_cache(maxsize=2)
def yellow_lut(s_min: int = SD.S_MIN) -> np.ndarray:
    """bool[2^24] indexed by (b << 16) | (g << 8) | r: True where shots_detect.yellow_mask would be 255."""
    # A few blue levels at a time, so a new limit needs only a small temporary image.
    lut = np.empty((256, 256, 256), bool)
    img = np.empty((16, 256, 256, 3), np.uint8)
    values = np.arange(256, dtype=np.uint8)
    img[..., 1], img[..., 2] = values[:, None], values
    for b in range(0, 256, len(img)):
        img[..., 0] = values[b:b + len(img), None, None]
        m = SD.yellow_mask(img.reshape(-1, 4096, 3), None, s_min)
        lut[b:b + len(img)] = m.reshape(img.shape[:-1]) > 0
    return lut.ravel()


class _Morph:
    def __init__(self, torch):
        self.t = torch
        self.F = torch.nn.functional

    def dil2(self, x):
        """x (B,H,W) uint8/float 0/1 -> max over offsets {-1,0} in y and x (OpenCV 2x2 kernel, anchor (1,1))."""
        y = self.F.pad(x[:, None].float(), (1, 0, 1, 0), value=0.0)
        return self.F.max_pool2d(y, 2, stride=1)[:, 0]

    def ero2(self, x):
        y = self.F.pad(x[:, None].float(), (1, 0, 1, 0), value=1.0)
        return -self.F.max_pool2d(-y, 2, stride=1)[:, 0]

    def open2(self, x):
        return self.dil2(self.ero2(x))

    def dil3(self, x):
        y = self.F.pad(x[:, None].float(), (1, 1, 1, 1), value=0.0)
        return self.F.max_pool2d(y, 3, stride=1)[:, 0]


def detect_blobs_gpu(match_id: str, f_start: int, f_stop: int, progress: int = 0, device: str = "cuda",
                     amax: int | None = None, s_min: int | None = None):
    """Same output as shots_detect.detect_blobs (frame, [(u, v, area, w, h), ...]), computed on a torch device.
    amax: largest blob area in px (None = shots_detect.area_max(match_id))."""
    amax = SD.area_max(match_id) if amax is None else amax
    import torch
    dev = torch.device(device)
    mo = _Morph(torch)
    lut = torch.as_tensor(yellow_lut(SD.s_min(match_id) if s_min is None else s_min), device=dev)
    keep = torch.ones((SD.TOP, 1920), dtype=torch.bool, device=dev)
    for x0, y0, x1, y1 in SD.MASK_RECTS:
        keep[y0:y1, x0:x1] = False
    W = 2 * SD.H + 1
    hist = None           # (k,H,W) opened masks of the last frames (float 0/1), k <= 2H
    hist_idx: list[int] = []
    src = _prefetch(iter_frames(match_id, start=max(0, f_start - SD.H), stop=f_stop + SD.H))
    done = False
    pinned = None
    while not done:
        idxs, frames = [], []
        for i, fr in src:
            idxs.append(i)
            frames.append(fr[:SD.TOP])
            if len(idxs) == BATCH:
                break
        else:
            done = True
        if not idxs:
            break
        B = len(idxs)
        arr = np.stack(frames)
        if pinned is None or pinned.shape[0] < B:
            pinned = torch.empty(arr.shape, dtype=torch.uint8).pin_memory() if dev.type == "cuda" else None
        if pinned is not None:
            pinned[:B].copy_(torch.from_numpy(arr))
            x = pinned[:B].to(dev, non_blocking=True)
        else:
            x = torch.from_numpy(arr).to(dev)
        x = x.long()
        code = (x[..., 0] << 16) | (x[..., 1] << 8) | x[..., 2]
        y = lut[code] & keep                                          # (B,H,W) yellow mask
        m = mo.open2(y)                                               # opened, float 0/1
        allm = m if hist is None else torch.cat([hist, m], 0)
        all_idx = hist_idx + idxs
        # window counts for every centre frame that has its full window inside allm
        cs = torch.cat([torch.zeros_like(allm[:1]), allm.cumsum(0)], 0)
        n_ctr = allm.shape[0] - (W - 1)
        if n_ctr > 0:
            count = cs[W:W + n_ctr] - cs[:n_ctr]                       # (n_ctr,H,W), exact small integers
            ctr = allm[SD.H:SD.H + n_ctr]
            bg = (count >= SD.BG_MIN).float()
            mv = ctr * (1.0 - mo.dil3(bg))
            mv = mo.open2(mv)
            out = (mv > 0.5).to(torch.uint8).mul_(255).cpu().numpy()
            for k in range(n_ctr):
                ci = all_idx[SD.H + k]
                if ci < f_start:
                    continue
                yield ci, _components(out[k], amax)
                if progress and ci % progress == 0:
                    print(f"  blobs: frame {ci}", flush=True)
        hist = allm[-(W - 1):]
        hist_idx = all_idx[-(W - 1):]


def _components(mv: np.ndarray, amax: int | None = None):
    n, lab, st, cen = cv2.connectedComponentsWithStats(mv, connectivity=8)
    return SD.components_list(st, cen, SD.area_max() if amax is None else amax)
