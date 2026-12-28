"""Per-frame robot detector for the wide-angle field view.

    python -m frc_vision_scout.detect --match qm31            # -> data/out/qm31/detections.csv
    python -m frc_vision_scout.detect --match qm31 --method classical   # colour/background fallback
    python -m frc_vision_scout.detect --match a,b,c --device 0          # several matches, one process, model loaded once

Output: one row per detection, columns
    frame, x0, y0, x1, y1, alliance, conf, bx, by
full-frame pixel coordinates; alliance in {red, blue}; (bx, by) = estimated image point of the
centre of the robot's bumper ring (predicted directly as a keypoint by the pose model).

Default method "yolo": a YOLO11n-pose model fine-tuned on hand-labelled frames
(see detect_train.py for the reproducible procedure) run on the band y in [176, 496) of the field
view at imgsz 1920 (native pixel scale, same as the 640x320 training tiles). Low confidence threshold (0.01) on purpose: the downstream tracker knows there
are exactly 3 red + 3 blue robots, so recall is favoured over precision.

Band: rows [176, 496) by default (the home camera). A camera that shows the field higher or lower in the frame sets
"detect_band": [y0, y1] (full-frame rows, 0 <= y0 < y1 <= 540) in data/out/<match>/match.json; the band is fed
at the same native pixel scale whatever its height (detect_band()). Matches without the key are unchanged, unless
FRC_DETECT_BAND=calibration (or --band-from-calibration; the batch runner sets it): then a match without the key but
with a calibration gets band_rows(), the rule the eight v3 training venues' bands were made with.

Runtime options. Unset = on MPS / CPU the boxes of the time before they existed (MPS if available else CPU, ultralytics
predict(), FP32, batch 8, torch's cuDNN default). Environment variables, or the flags of this module's CLI:
    FRC_DETECT_DEVICE    --device   mps, cpu, 0 / cuda / cuda:0 (CUDA or ROCm GPU), or auto (GPU if available, else
                                    MPS, else CPU)
    FRC_DETECT_FAST      --fast     on a CUDA/ROCm GPU: the fast path (default on; off = ultralytics predict()). Fast
                                    path = fused model, FP16 with the pose head in FP32, preprocessing and one batched
                                    torchvision NMS on the GPU, batch 16, decoding in a background thread. Tuned on the
                                    SteamOS PC (tuning_results.txt of its speed test): qm31 in
                                    15.3 s vs 81 s, detections matching the FP32 baseline (median 0.0 px). Never used on
                                    MPS / CPU.
    FRC_DETECT_CUDNN     --cudnn    on|off: torch.backends.cudnn.enabled (MIOpen on ROCm). Default: torch's default, and
                                    on with the fast path. Off makes convolutions ~6x slower; only BatchNorm kernel
                                    builds fail on SteamOS, which inference (fused) never needs. Kept as an option.
    FRC_DETECT_HALF      --half     on|off: FP16 (CUDA/ROCm only). Default on with the fast path, off with predict()
    FRC_DETECT_BATCH     --batch    frames per network call (default 16 on the fast path, 8 otherwise)
    FRC_DETECT_PREFETCH  --prefetch on|off: decode in a background thread (default on with the fast path and on MPS, off on the CPU). The same
                                    pictures in the same order, so the same boxes
    FRC_DETECT_AHEAD     how many frames that thread may keep ready, 6 MB each at 1080p (default 40). Fewer save memory where two finders share a machine
    FRC_DETECT_AFTER     frames read after the end of the match (default 300 on the fast path, 160 on MPS and the CPU: after_end())
    FRC_DETECT_TWICE     batches of a match that go through the network twice and must come out the same (10 on the fast path)
    FRC_DETECT_FILL      on: a short last batch is filled up to the usual size and the answers for the filling are dropped, so that the card
                                    never meets a new size (fast path; default off, and not for a run that must give the same bytes: other last digits, and with them now
                                    and then another one of two equal boxes, or its key point)
    FRC_DETECT_HEAD_HALF on: the pose head's convolutions in FP16 too, only its decoding in FP32 (fast path with FP16; default off, and not for a run that must give
                                    the same bytes: other last digits, and with them now and then another one of two equal boxes, or its key point)
    FRC_DETECT_COMPILED  a folder with compiled programs of the network for AMD cards (detect_compiled.py; fast path with FP16). Default: none, the network runs in
                                    PyTorch; also for every picture size the folder has no program for
    FRC_DETECT_BAND      --band-from-calibration   calibration: see Band above
    FRC_DETECT_SKIP_BLACK on: rows of the band that the layout blacks out above and below a field picture of fewer rows are not given to the network (picture_band; MPS and CPU
                                    only, default off: the boxes are not quite the same)

Weights: data/work/models/robot_pose.pt (override with --weights), except for a composite layout with its own weights
(LAYOUT_WEIGHTS, weights_for(): the 2026 Championship's "cmp2026" uses robot_pose_cmp2026.pt when that file exists).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from . import config as cfg
from . import timing as TM
from .config import WORK_DIR, load_match_info, out_dir, work_dir
from .video import iter_frames, iter_frames_selected, match_video_info

COLUMNS = ["frame", "x0", "y0", "x1", "y1", "alliance", "conf", "bx", "by"]
CROP_Y0, CROP_Y1 = 176, 496
DEFAULT_WEIGHTS = WORK_DIR / "models" / "robot_pose.pt"
NAMES = {0: "red", 1: "blue"}
DEFAULT_BATCH = 8      # predict path (MPS / CPU), as before
FAST_BATCH = 16        # CUDA/ROCm fast path (best measured on the SteamOS PC)


def _env_flag(name: str) -> bool | None:
    """True / False for 1/on/true/yes and 0/off/false/no; None when unset or empty."""
    v = os.environ.get(name, "").strip().lower()
    if not v:
        return None
    if v in ("1", "on", "true", "yes"):
        return True
    if v in ("0", "off", "false", "no"):
        return False
    raise ValueError(f"{name}={v!r}: use 1/on or 0/off")


def band_from_env() -> bool:
    return os.environ.get("FRC_DETECT_BAND", "").strip().lower() in ("calibration", "cal", "auto", "1")


# ---------------------------------------------------------------------------- band from the calibration
BAND_FAR_Z_M = 0.8     # the far field edge is taken 0.8 m above the floor (robots and their tall parts over it)
BAND_MARGIN_PX = 10


def band_from_calibration(cal) -> tuple[int, int] | None:
    """Detector rows [y0, y1) from a calibration: from the far field edge 0.8 m above the floor - 10 px to the near
    field edge on the floor + 10 px; y1 rounded up to a multiple of 8 and clipped to the field view (540), the height
    rounded up to a multiple of 32 by moving y0 up (at most 512 rows; at the top, y0 = 0 and the band grows down).
    This is the rule the eight v3 training venues' match.json detect_band values were made with (it reproduces 7 of
    them exactly; 2026oncmp2_qm27's [40, 360] was set 32 rows higher by hand). None if the edges do not project."""
    from . import field_geometry as G

    xs = np.linspace(0.0, G.FIELD_LENGTH, 2001)
    # the far edge is the guardrail away from the camera: y = 0 for the usual side, y = FIELD_WIDTH for a camera on the
    # other long side (the 2026 Championship, experiment 48)
    y_far, y_near = (0.0, G.FIELD_WIDTH) if cal.camera.center[1] >= G.CENTER_Y else (G.FIELD_WIDTH, 0.0)
    far = cal.field_to_image(np.c_[xs, np.full_like(xs, y_far), np.full_like(xs, BAND_FAR_Z_M)])
    near = cal.field_to_image(np.c_[xs, np.full_like(xs, y_near), np.zeros_like(xs)])

    def inside(uv):
        ok = np.isfinite(uv).all(1)
        ok[ok] &= (uv[ok, 0] >= 0) & (uv[ok, 0] < 1920)
        return uv[ok]

    far, near = inside(far), inside(near)
    if not len(far) or not len(near):
        return None
    top = max(0.0, float(far[:, 1].min()) - BAND_MARGIN_PX)
    bottom = float(near[:, 1].max()) + BAND_MARGIN_PX
    y1 = min(540, math.ceil(bottom / 8.0) * 8)
    if y1 <= top:
        return None
    h = min(512, math.ceil((y1 - top) / 32.0) * 32)
    y0 = y1 - h
    if y0 < 0:
        y0, y1 = 0, h
    return int(y0), int(y1)


def band_rows(match_id: str) -> tuple[int, int] | None:
    """band_from_calibration of the match's calibration.json; None when it has none."""
    from .field import calibration_path, load_calibration

    if not calibration_path(match_id).exists():
        return None
    return band_from_calibration(load_calibration(match_id))


def detect_band(match_id: str, from_calibration: bool | None = None) -> tuple[int, int]:
    """Rows [y0, y1) of the field view fed to the detector: match.json "detect_band"; else, when from_calibration
    (default: FRC_DETECT_BAND=calibration) and the match has a calibration, band_rows(); else (CROP_Y0, CROP_Y1)."""
    b = load_match_info(match_id).get("detect_band")
    if b is None:
        if from_calibration is None:
            from_calibration = band_from_env()
        if from_calibration:
            r = band_rows(match_id)
            if r is not None:
                return r
        return CROP_Y0, CROP_Y1
    y0, y1 = int(b[0]), int(b[1])
    if not (0 <= y0 < y1 <= 540):
        raise ValueError(f"{match_id}: detect_band {b} must satisfy 0 <= y0 < y1 <= 540")
    return y0, y1


def picture_band(band: tuple[int, int], spec) -> tuple[int, int]:
    """The band without the rows that layout.normalise blacks out above and below the field picture of a layout with field_rows (layout.Spec): whole steps of 32 rows, the
    network's coarsest cell, counted from the band's first row, so that every cell left looks at the same pixels. The same band for any other layout."""
    if spec.field_rows is None:
        return band
    (y0, y1), (top, bottom) = band, (r - spec.field_y0 for r in spec.field_rows)
    if not y0 < bottom or not top < y1:      # nothing of the picture in it: a band set by hand
        return band
    y0 += max(0, top - y0) // 32 * 32
    return y0, min(y1, y0 - (y0 - bottom) // 32 * 32)


def network_band(match_id: str, fast: bool) -> tuple[int, int]:
    """The rows given to the network: detect_band(), and with FRC_DETECT_SKIP_BLACK=1 picture_band() of it. Never on the fast path: its compiled programs hold for fixed sizes."""
    band = detect_band(match_id)
    if fast or not _env_flag("FRC_DETECT_SKIP_BLACK"):
        return band
    from .layout import match_spec

    return picture_band(band, match_spec(match_id))


# ---------------------------------------------------------------------------- weights per broadcast layout
# A composite broadcast layout (layout.COMPOSITES) may have its own detector weights, in the same models folder as
# robot_pose.pt. Experiment 49: "cmp2026" (2026 Championship, Houston) uses weights fine-tuned on Houston frames
# labelled by a Claude agent. Every other match (the standard layout, the Ontario variants) keeps robot_pose.pt.
# "cmp2026_full" is the same broadcast and field camera with the two side views switched off.
# FRC_DETECT_LAYOUT_WEIGHTS=off turns this off (every match uses robot_pose.pt / --weights); =require makes a missing
# file an error instead of a printed note (the season queue sets it, so an event is never detected with the wrong one).
LAYOUT_WEIGHTS = {"cmp2026": "robot_pose_cmp2026.pt", "cmp2026_full": "robot_pose_cmp2026.pt"}
LAYOUT_WEIGHTS_ENV = "FRC_DETECT_LAYOUT_WEIGHTS"


def layout_name(match_id: str) -> str | None:
    """Name of the match's composite layout (layout.COMPOSITES key), None for any other layout."""
    from .layout import COMPOSITES, match_spec, plain

    spec = plain(match_spec(match_id))
    return next((name for name, s in COMPOSITES.items() if s == spec), None)


def weights_for(match_id: str, default: Path | None = None) -> Path:
    """Detector weights for a match: LAYOUT_WEIGHTS of its composite layout when that file exists (and
    FRC_DETECT_LAYOUT_WEIGHTS is not off), else `default` (DEFAULT_WEIGHTS)."""
    default = Path(default) if default is not None else DEFAULT_WEIGHTS
    require = os.environ.get(LAYOUT_WEIGHTS_ENV, "").strip().lower() == "require"
    if not require and _env_flag(LAYOUT_WEIGHTS_ENV) is False:
        return default
    f = LAYOUT_WEIGHTS.get(layout_name(match_id) or "")
    if f is None:
        return default
    p = DEFAULT_WEIGHTS.parent / f
    if not p.exists():
        if require:
            raise FileNotFoundError(f"layout weights required but missing: {p.name} ({match_id})")
        print(f"{match_id}: layout weights {p} missing; using {default}", flush=True)
        return default
    return p


def resolve_device(spec: str | None) -> str:
    """None/"" -> MPS if available, else CPU (the behaviour before devices were configurable); "auto" -> CUDA/ROCm
    GPU 0 if available, else MPS, else CPU; "0" -> "cuda:0"; anything else is passed to torch / ultralytics as is."""
    import torch

    spec = (spec or "").strip()
    if not spec:
        return "mps" if torch.backends.mps.is_available() else "cpu"
    if spec == "auto":
        if torch.cuda.is_available():
            return "cuda:0"
        return "mps" if torch.backends.mps.is_available() else "cpu"
    return f"cuda:{spec}" if spec.isdigit() else spec      # ultralytics takes "0", torch (the headings' networks) does not


def _no_gpu_queries(torch) -> None:
    """device "cpu": make this process's torch report no CUDA/ROCm device, so nothing (ultralytics included) asks the
    GPU driver; on ROCm even torch.cuda.is_available() opens /dev/kfd. Detection on the CPU is unchanged."""
    torch.cuda.is_available = lambda: False
    torch.cuda.device_count = lambda: 0


FILLERS = 3


def _fill(a: np.ndarray, crops: list, k: int) -> None:
    for i in range(k, len(crops), FILLERS):
        np.copyto(a[i], crops[i])


def _half_head(head) -> None:
    """The pose head's convolutions in FP16 like the rest of the network; what they give goes on in FP32: the softmax over the box bins, boxes, scores, key points (FP16
    there would round positions beyond 1024 px to whole pixels)."""
    head.half()
    head.dfl.float()
    plain = head.forward_head

    def forward_head(x, **heads):
        return {k: [t.float() for t in v] if isinstance(v, list) else v.float() for k, v in plain(x, **heads).items()}

    head.forward_head = forward_head


class YoloRobotDetector:
    def __init__(self, weights: Path = DEFAULT_WEIGHTS, conf: float = 0.01, imgsz: int = 1920,
                 device: str | None = None, iou: float = 0.5, band: tuple[int, int] | None = None,
                 half: bool | None = None, cudnn: bool | None = None, fast: bool | None = None):
        """band: rows (y0, y1) fed to the network; None = the module's CROP_Y0/CROP_Y1 read at call time.
        device / half / cudnn / fast: None = FRC_DETECT_DEVICE / _HALF / _CUDNN / _FAST (module docstring)."""
        import torch
        from ultralytics import YOLO

        if cudnn is None:
            cudnn = _env_flag("FRC_DETECT_CUDNN")
        if cudnn is not None:
            torch.backends.cudnn.enabled = bool(cudnn)
        from . import detect_compiled

        where = detect_compiled.folder()
        sha = detect_compiled.digest(weights) if where is not None and Path(weights).exists() else None      # before the weights are read: a file replaced meanwhile is noticed
        self.model = YOLO(str(weights))
        self.conf, self.imgsz, self.iou, self.band = conf, imgsz, iou, band
        self.device = resolve_device(device if device is not None else os.environ.get("FRC_DETECT_DEVICE"))
        if self.device == "cpu":
            _no_gpu_queries(torch)
        gpu = self.device not in ("cpu", "mps") and torch.cuda.is_available()
        if fast is None:
            fast = _env_flag("FRC_DETECT_FAST")
        # CUDA/ROCm fast path (measured on the SteamOS PC): fused model,
        # preprocessing and one batched NMS on the GPU, one copy each way per batch. MPS / CPU always keep the
        # ultralytics predict() path, unchanged.
        self.fast = bool(gpu and (fast is None or fast))
        if half is None:
            half = _env_flag("FRC_DETECT_HALF")
        self.half = bool(gpu and (half if half is not None else self.fast))   # fast path default FP16, predict FP32
        if self.fast:
            import torchvision  # noqa: F401  (batched_nms)

            if cudnn is None:
                # MIOpen on: with it off convolutions fall back to slow generic kernels (11.4 vs 1.9 ms/frame). Only
                # BatchNorm kernel builds fail on SteamOS, and the fused inference model has no BatchNorm.
                torch.backends.cudnn.enabled = True
            d = str(self.device)
            self.dev = torch.device(f"cuda:{d}" if d.isdigit() else d)
            m = self.model.model.fuse().to(self.dev).eval()
            self.kpt_shape, self.nc = m.kpt_shape, len(m.names)
            if self.half:
                # FP16 backbone/neck, FP32 pose head: the head decodes boxes to pixels, and FP16 there rounds x > 1024
                # px to whole pixels (measured: median box difference vs FP32 0.3 px with an FP16 head, 0.0 with FP32).
                m = m.half()
                self.head_half = bool(_env_flag("FRC_DETECT_HEAD_HALF"))
                if self.head_half:
                    _half_head(m.model[-1])
                else:
                    m.model[-1].float()
                    m.model[-1].register_forward_pre_hook(lambda _m, args: ([t.float() for t in args[0]],))
            self.net, self.weights = m, Path(weights)
            if where is not None and self.half:
                self.compiled = detect_compiled.Compiled(self, where, sha)
        self.settings = dict(device=self.device, fast_path=self.fast, half=self.half,
                             cudnn_enabled=bool(torch.backends.cudnn.enabled), torch=str(torch.__version__),      # torch's own type would make the batch's main process load all of torch to read a worker's answer: 0.4 GB
                             # not asked on CPU/MPS: on ROCm the query alone opens /dev/kfd (GPU kept untouched)
                             cuda_available=None if self.device in ("cpu", "mps") else bool(torch.cuda.is_available()),
                             torch_threads=torch.get_num_threads(),
                             gpu_name=torch.cuda.get_device_name(0) if gpu else None, weights=str(weights),
                             conf=conf, imgsz=imgsz, iou=iou, default_batch=self.default_batch())
        if getattr(self, "head_half", False):
            self.settings["head_half"] = True
        if getattr(self, "compiled", None) is not None:
            self.settings["compiled"] = self.compiled.why or f"{self.compiled.where}, MIGraphX {self.compiled.version}"

    def default_batch(self) -> int:
        """FRC_DETECT_BATCH, else 16 on the fast path (best measured) and 8 on the predict path (as before)."""
        v = os.environ.get("FRC_DETECT_BATCH")
        return int(v) if v else (FAST_BATCH if self.fast else DEFAULT_BATCH)

    def to_card(self, crops: list[np.ndarray], torch):
        """The batch on the card. One fixed (pinned) buffer, filled by helper threads: a fresh array was filled here and then copied a second time by
        the driver, together a third of this thread's time (experiment 106). The copy to the card is waited for, so the buffer is free again."""
        from .parallel import offload

        if not offload("card"):
            return torch.from_numpy(np.stack(crops)).to(self.dev)
        n, shape = crops[0].size, crops[0].shape
        if any(c.shape != shape for c in crops):
            raise ValueError("the pictures of a batch have different sizes")
        if getattr(self, "_buffer", None) is None or self._buffer.numel() < n * len(crops):
            self._buffer = torch.empty(n * len(crops), dtype=torch.uint8, pin_memory=self.dev.type == "cuda")
            self._fillers = getattr(self, "_fillers", None) or ThreadPoolExecutor(FILLERS)
        t = self._buffer[:n * len(crops)].view(len(crops), *shape)
        a = t.numpy()
        for j in [self._fillers.submit(_fill, a, crops, k) for k in range(FILLERS)]:
            j.result()
        return t.to(self.dev)

    def _detect_batch_fast(self, crops: list[np.ndarray]) -> list[np.ndarray]:
        """_batch_once, and the same batch again when the network's answer holds a number that is none (NaN, infinite). On 26 Dec 2026 the card gave
        one robot of 2026miken_qm29 no position in one picture, without any error and not when asked again; as one box without a position keeps
        batched_nms from removing any double, all 16 pictures of the batch had about 70 boxes instead of 7."""
        n, crops = len(crops), self._filled(crops)
        for _ in range(3):
            out, fine = self._batch_once(crops)
            if fine:
                return out if n == len(crops) else out[:n]
            self.computed_again = getattr(self, "computed_again", 0) + 1
            print("detector: a number that is none in a batch, computed again", flush=True)
        raise ArithmeticError("the detector's network gives numbers that are none, three times for the same pictures")

    def _filled(self, crops: list) -> list:
        """FRC_DETECT_FILL: the last picture again and again up to whole batches. A match ends with up to four odd sizes (field picture, alliance views, the
        same at half size, end views), and ROCm prepares its kernels anew for every size it has not met. Every picture is judged alone, but a batch of
        another size may take another kernel, which rounds otherwise."""
        if not _env_flag("FRC_DETECT_FILL"):
            return crops
        return crops + crops[-1:] * (-len(crops) % self.default_batch())

    def _batch_once(self, crops: list[np.ndarray]) -> tuple[list[np.ndarray], bool]:
        """Per frame an (n, 8) float32 array x0, y0, x1, y1, conf, cls, kx, ky (band coordinates). Same selection as
        ultralytics non_max_suppression (best class, conf > self.conf, class-aware NMS at self.iou, max_det 300),
        done for the whole batch in one torchvision batched_nms call in FP32."""
        import torch
        import torchvision

        h, w = crops[0].shape[:2]
        with torch.inference_mode():
            x = self.to_card(crops, torch)
            x = x.flip(-1).permute(0, 3, 1, 2).contiguous()  # BGR->RGB, BCHW
            x = (x.half() if self.half else x.float()).div_(255)
            c = getattr(self, "compiled", None)
            p = c.run(x) if c is not None and c.ready(h, w, len(x)) else self.net(x)
            p = (p[0] if isinstance(p, (list, tuple)) else p).transpose(1, 2).float()  # (B, N, 4+nc+kpt)
            fine = torch.isfinite(p).all()
            conf, cls = p[..., 4:4 + self.nc].max(-1)
            bi, ni = (conf > self.conf).nonzero(as_tuple=True)
            q = p[bi, ni]
            box = torch.cat((q[:, :2] - q[:, 2:4] / 2, q[:, :2] + q[:, 2:4] / 2), 1)
            cf, cl = conf[bi, ni], cls[bi, ni]
            keep = torchvision.ops.batched_nms(box, cf, bi * self.nc + cl, self.iou)  # descending score
            kp = q[:, 4 + self.nc:].view(-1, *self.kpt_shape)[:, 0, :2]
            rows = torch.cat((box, cf[:, None], cl[:, None].float(), kp), 1)[keep]
            for c, lim in ((0, w), (1, h), (2, w), (3, h), (6, w), (7, h)):  # clip to the band, as ultralytics does
                rows[:, c] = rows[:, c].clamp(0, lim)
            bk = bi[keep]
            order = torch.argsort(bk, stable=True)
            counts = torch.bincount(bk, minlength=len(crops)).tolist()
            rows = rows[order].cpu().numpy()
            fine = bool(fine)
        out, o = [], 0
        for n in counts:
            out.append(rows[o:o + min(n, 300)])
            o += n
        return out, fine

    def detect_batch(self, frames: list[np.ndarray]) -> list[list[dict]]:
        CROP_Y0, CROP_Y1 = self.band or (globals()["CROP_Y0"], globals()["CROP_Y1"])
        return self.detect_crops([f[CROP_Y0:CROP_Y1] for f in frames], CROP_Y0)

    def detect_crops(self, crops: list[np.ndarray], CROP_Y0: int) -> list[list[dict]]:
        """Detections on full-width crops whose first row is frame row CROP_Y0 (frame pixels out)."""
        h, w = crops[0].shape[:2]
        if self.fast and w == self.imgsz:
            if h % 32:      # a band set by hand: black rows below it. The predict path cannot take the half-precision network prepared here
                crops = [np.vstack([c, np.zeros((-h % 32, *c.shape[1:]), c.dtype)]) for c in crops]
            got = self._detect_batch_fast(crops)
            for a in got if h % 32 else ():
                np.minimum(a[:, 1:8:2], [h, h, np.inf, h], out=a[:, 1:8:2], casting="same_kind")      # y0, y1, (class), ky: no box in the black rows
            return [self._to_dicts(a[:, :4], a[:, 4], a[:, 5].astype(int), a[:, 6:8], CROP_Y0) for a in got]
        kw = dict(half=True) if self.half else {}
        res = self.model.predict(crops, imgsz=self.imgsz, conf=self.conf, iou=self.iou,
                                 device=self.device, verbose=False, agnostic_nms=False, **kw)
        out = []
        for r in res:
            dets = []
            if r.boxes is not None and len(r.boxes):
                b = r.boxes.xyxy.cpu().numpy()
                c = r.boxes.conf.cpu().numpy()
                k = r.boxes.cls.cpu().numpy().astype(int)
                kp = r.keypoints.xy.cpu().numpy()[:, 0] if r.keypoints is not None else None
                dets = self._to_dicts(b, c, k, kp, CROP_Y0)
            out.append(dets)
        return out

    @staticmethod
    def _to_dicts(b, c, k, kp, CROP_Y0: int) -> list[dict]:
        if not len(b):
            return []
        x0, y0, x1, y1 = b.T
        bx, by = (x0 + x1) / 2, y1 - 0.3 * (x1 - x0)
        if kp is not None:
            has = kp[:, 0] > 0
            bx, by = np.where(has, kp[:, 0], bx), np.where(has, kp[:, 1], by)
        bx, by = np.clip(bx, x0, x1), np.clip(by, y0, y1)      # keep the bumper point inside the box
        return [dict(x0=a, y0=e + CROP_Y0, x1=f, y1=g + CROP_Y0, alliance=NAMES[int(q)], conf=p, bx=u, by=v + CROP_Y0)
                for a, e, f, g, q, p, u, v in zip(*(z.tolist() for z in (x0, y0, x1, y1, k, c, bx, by)))]


AHEAD = 40      # frames kept ready for the network


def ahead() -> int:
    """FRC_DETECT_AHEAD, else AHEAD. The boxes do not depend on it."""
    v = os.environ.get("FRC_DETECT_AHEAD", "").strip()
    return max(1, int(v)) if v else AHEAD


def reads_ahead(det) -> bool:
    """Decode ahead of the network by default? On the fast path, and since 28 Dec 2026 on Apple's graphics part (MPS): there too the decoder stood still while the network
    ran. Not on the CPU, where the network needs the processor itself."""
    return bool(det.fast or str(getattr(det, "device", "")).split(":")[0] == "mps")


def _prefetched(it, depth: int | None = None):
    """Run a frame iterator in a background thread (OpenCV decoding releases the GIL), so decoding overlaps the
    network, depth frames ahead (None: ahead()). Yields the same items in the same order. The thread ends with its reader, also when that fails: one left waiting
    keeps its frames in memory (experiment 105)."""
    from .parallel import prefetch

    yield from prefetch(it, depth or ahead(), "pictures on their way to the network (processor time of its thread)")


def other_camera_frames(match_id: str) -> set[int]:
    """Frames in which the broadcast showed another camera in the field picture: data/out/<match>/other_camera.json, entered after
    looking at the video, {"frames": [[first, last], ...]} (analysis frames, both ends included). run() keeps no box of them."""
    p = out_dir(match_id) / "other_camera.json"
    if not p.exists():
        return set()
    return {i for a, b in json.loads(p.read_text())["frames"] for i in range(int(a), int(b) + 1)}


AROUND = 300              # analysis frames (10 s) kept before the match and after it
AFTER, AFTER_S = 160, 5.4      # frames, and seconds, that are enough after it (after_end)


def after_end(det) -> int:
    """How many frames are read after the buzzer. FRC_DETECT_AFTER, else AROUND on the fast path and just what somebody needs elsewhere. The boxes there are looked at by the
    stall rule only (stalls.py, up to 2 s), but the search for fuel rides on this pass: a ball in the air at the buzzer is followed for 5 s, with 7 frames of background
    (shots.FLIGHT_TAIL_S, shots_detect.H), and every frame of the match is compared with the 5 s that follow it (view_balls.LONG + SHORT, 158 frames). With fewer frames the
    fuel of the last seconds comes out otherwise. Tracks, names, headings, colours and pictures end at the buzzer; the score bar and the results screen have a pass of their own."""
    v = os.environ.get("FRC_DETECT_AFTER", "").strip()
    if v:
        return max(0, int(v))
    return AROUND if getattr(det, "fast", False) else min(AROUND, max(AFTER, math.ceil(AFTER_S * cfg.FPS)))


ENDS_EARLY = 30           # frames that may be missing: a file's own count can be off by a few


def match_events(match_id: str) -> dict:
    """What the score bar gave (match_start, match_end ...); {} without."""
    p = out_dir(match_id) / "overlay_summary.json"
    return (json.loads(p.read_text()).get("events") or {}) if p.exists() else {}


def bar_until(match_id: str) -> int | None:
    """The frame up to which the score bar was read, or reckoned to go on: the buzzer, or the last change of its clock when the bar was gone before 0:00 and match_end is only
    reckoned from there (the recording may end sooner)."""
    p = out_dir(match_id) / "overlay_summary.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    end = (d.get("events") or {}).get("match_end")
    if end is None:
        return None
    left, t = re.search(r"at timer 0:(\d+); match_end extrapolated", d.get("match_end_note") or ""), (d.get("events_t") or {}).get("match_end")
    return int(end) if left is None or not t else int(end - int(left[1]) * end / t)


def check_read(match_id: str, first: int, end: int, last: int, n_total: int, stop: int | None = None) -> None:
    """Raises when the video gave out before the match was over: [first, end) = the frames read, last = where reading was to stop, stop = --stop. A damaged or cut-off file (or
    a disk that went away) looks to OpenCV like the end of the video, and the rest of the match would count as empty. The file's own length (n_total) counts for nothing against
    the score bar: it can be damaged too (0, or too short), and the bar was read from these frames. What is missing only after the buzzer is said: nothing uses it. Without a
    score bar the file's own count is all there is to go by, with more room for it."""
    if stop is not None and stop <= first:
        return
    want, buzzer = min(last, n_total), bar_until(match_id)
    need = want if buzzer is None else min(buzzer + 1, stop if stop is not None else buzzer + 1)
    room = ENDS_EARLY if buzzer is not None else max(ENDS_EARLY, want // 100)
    if end <= first or need - end > room:
        what = "the end of the match" if buzzer is not None and need == buzzer + 1 else "its end"
        raise RuntimeError(f"the video ends early: no picture after frame {end - 1}, {max(0, need - end)} missing up to {what} (frame {need - 1}; the file says {n_total} frames)")
    if want - end > ENDS_EARLY:
        print(f"{match_id}: the video ends {want - end} frames earlier than its file says, after the match", flush=True)


def frames_to_read(match_id: str, n_total: int, batch: int, after: int | None = None) -> tuple[int, int]:
    """[first, stop) of the frames the detector looks at: the match, AROUND frames before it and `after` (None: AROUND) behind it; nobody uses the others (experiment 105: a
    fifth of a Houston or California video). In whole batches counted from frame 0, so that every batch, and with it every row, is
    the one a pass over the whole video gives. The whole video without a score bar or with FRC_DETECT_WHOLE_VIDEO=1."""
    ev = {} if _env_flag("FRC_DETECT_WHOLE_VIDEO") else match_events(match_id)
    a, b = ev.get("match_start"), ev.get("match_end")
    if a is None or b is None:
        return 0, n_total
    first, last = max(0, int(a) - AROUND) // batch * batch, -(-(int(b) + (AROUND if after is None else after)) // batch) * batch
    return first, min(n_total, last) if n_total > b else last      # a file that says it ends before the buzzer is wrong: the bar was read from its frames


def drawn_twice(match_id: str, first: int, last: int, batch: int, fast: bool) -> set[int]:
    """First frames of the batches that run() gives to the network a second time: FRC_DETECT_TWICE of them (10 on the fast path, else none), drawn
    by chance but the same ones for a match every time. The same pictures give the same numbers to the last digit on a sound card (26 Dec 2026)."""
    n = int(os.environ.get("FRC_DETECT_TWICE") or (10 if fast else 0))
    whole = range(first, last - batch + 1, batch)
    return set(random.Random(match_id).sample(whole, min(n, len(whole))))


def table(rows: list[dict]) -> pd.DataFrame:
    """The detector's rows as detections.csv has them."""
    df = pd.DataFrame(rows, columns=COLUMNS)
    for c in ("x0", "y0", "x1", "y1", "bx", "by"):
        df[c] = df[c].round(1)
    df["conf"] = df["conf"].round(4)
    return df


def _timed(it, spent: dict, what: str):
    """The items of `it`; the seconds waited for them are added to spent[what]."""
    it = iter(it)
    while True:
        t = time.perf_counter()
        try:
            x = next(it)
        except StopIteration:
            return
        finally:
            spent[what] += time.perf_counter() - t
        yield x


LAST_RUN: dict = {}   # frames read and timing of the last run() in this process (read by batch.task_detect)


@TM.part("detector's pass, the rest of its loop")
def run(match_id: str, method: str = "yolo", weights: Path | None = None, conf: float = 0.01,
        batch: int | None = None, stop: int | None = None, out_csv: Path | None = None,
        det: YoloRobotDetector | None = None, prefetch: bool | None = None, taps=None) -> Path:
    """batch: None = FRC_DETECT_BATCH, else 16 on the CUDA/ROCm fast path and 8 otherwise. det: an existing detector
    to reuse (one long-lived process over many matches, model loaded once); its band is set to this match's
    detect_band(). prefetch: None = FRC_DETECT_PREFETCH, else on where a graphics part runs the network (reads_ahead). weights: None = weights_for()
    (the layout's own weights when it has them, else robot_pose.pt); ignored when det is given. taps: one_pass.Taps, fed
    with this pass's frames and rows."""
    t0 = time.time()
    n_total = match_video_info(match_id)["frames"]
    rows = []
    other = other_camera_frames(match_id)
    n_read, spent = 0, dict.fromkeys(("decoder_wait", "network_field", "hand_on", "table"), 0.0)      # seconds of this thread
    if method == "yolo":
        if det is None:
            det = YoloRobotDetector(weights or weights_for(match_id), conf=conf)
        det.band = network_band(match_id, getattr(det, "fast", False))
        if getattr(det, "compiled", None) is not None:
            det.compiled.used.clear()
        batch = batch or det.default_batch()
        if prefetch is None:
            prefetch = _env_flag("FRC_DETECT_PREFETCH")
            prefetch = reads_ahead(det) if prefetch is None else prefetch
        buf_i, buf_f = [], []

        def flush():
            n, t = len(rows), time.perf_counter()
            got = det.detect_batch(buf_f)
            if buf_i[0] in twice and det.detect_batch(buf_f) != got:
                raise ArithmeticError(f"the detector gives other numbers for the same pictures: {match_id}, frames {buf_i[0]} to {buf_i[-1]}")
            spent["network_field"] += time.perf_counter() - t
            for i, ds in zip(buf_i, got):
                for d in () if i in other else ds:
                    rows.append(dict(frame=i, **d))
            if taps is not None:
                t = time.perf_counter()
                taps.flushed(list(buf_i), list(buf_f), rows[n:])
                spent["hand_on"] += time.perf_counter() - t
            buf_i.clear()
            buf_f.clear()

        after = after_end(det)
        first, last = frames_to_read(match_id, n_total, batch, after) if stop is None else (0, stop)
        twice, again = drawn_twice(match_id, first, last, batch, getattr(det, "fast", False)), getattr(det, "computed_again", 0)
        frames = iter_frames_selected(match_id, range(first, last), start=0, stop=last, side_views=taps is not None,
                                      seen=getattr(taps, "seen", None))
        end, source = first, _prefetched(frames) if prefetch else frames
        with closing(source) if hasattr(source, "close") else nullcontext():      # after an error too the threads that read the video have ended before the caller changes OpenCV's settings
            for i, fr in _timed(source, spent, "decoder_wait"):
                n_read, end = n_read + 1, i + 1
                if taps is not None:
                    taps.add(i, fr)
                buf_i.append(i)
                buf_f.append(fr)
                if len(buf_f) == batch:
                    flush()
                if i % 500 == 0:
                    print(f"frame {i}/{n_total}  {time.time() - t0:.0f}s", flush=True)
        check_read(match_id, first, end, last, n_total, stop)
        if buf_f:
            flush()
    elif method == "classical":
        from .detect_classical import ClassicalDetector

        bgp = work_dir(match_id, "detect") / "bg_full.png"
        if not bgp.exists():
            from .detect_train import compute_background

            compute_background(match_id)
        cd = ClassicalDetector(cv2.imread(str(bgp)))
        for i, fr in iter_frames(match_id, stop=stop):
            n_read += 1
            for d in cd.detect(fr[:540]):
                rows.append(dict(frame=i, **d))
    else:
        raise ValueError(method)
    t = time.perf_counter()
    df = table(rows)
    out = out_csv or out_dir(match_id) / "detections.csv"
    out = Path(out)
    part = out.with_name(f".{out.name}.part-{os.getpid()}")      # never half a file under its name: the batch takes a file that is there for a finished one
    with open(part, "w", newline="") as fh:
        df.to_csv(fh, index=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(part, out)
    spent["table"] = time.perf_counter() - t
    for name, k in (("waiting for the next picture", "decoder_wait"), ("network on the field picture", "network_field"), ("handing batches to the helpers", "hand_on"),
                    ("writing the detections", "table")):
        TM.add(name, spent[k])
    for name, s in getattr(taps, "clocked", dict)().items():
        TM.add(name, s)
    sec = time.time() - t0
    LAST_RUN.clear()
    if method == "yolo":
        LAST_RUN["band"] = det.band
        if getattr(det, "compiled", None) is not None:
            LAST_RUN["compiled"] = [f"{h}x{w}" for h, w in sorted(det.compiled.used)]
            LAST_RUN["compiled_refused"] = dict(det.compiled.refused)
        LAST_RUN.update(frames_after=after, batches_twice=len(twice), batches_again=getattr(det, "computed_again", 0) - again, spent={k: round(v, 2) for k, v in spent.items()})
    LAST_RUN.update(match=match_id, frames=n_read, seconds=round(sec, 2),
                    ms_per_frame=round(1000 * sec / n_read, 2) if n_read else None)
    print(f"{len(df)} detections, {df.frame.nunique() if len(df) else 0} frames with detections, "
          f"{time.time() - t0:.0f}s -> {out}")
    return out


def load_detections(match_id: str) -> pd.DataFrame:
    """Read data/out/<match>/detections.csv (columns: COLUMNS), with the alliance colours that count (box_colours.py)."""
    from .box_colours import correct

    od = out_dir(match_id)
    return correct(pd.read_csv(od / "detections.csv"), od)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", default="qm31", help="match id, or several separated by commas (one process, one "
                    "detector; --out is then ignored)")
    ap.add_argument("--method", default="yolo", choices=["yolo", "classical"])
    ap.add_argument("--weights", type=Path, default=None, help="default: per match, weights_for() (robot_pose.pt, or "
                    "the composite layout's own weights)")
    ap.add_argument("--conf", type=float, default=0.01)
    ap.add_argument("--batch", type=int, default=None, help=f"frames per network call (default FRC_DETECT_BATCH, else "
                    f"{FAST_BATCH} on the CUDA/ROCm fast path, {DEFAULT_BATCH} otherwise)")
    ap.add_argument("--device", default=None, help="mps, cpu, 0 / cuda:0 (CUDA/ROCm), auto (default FRC_DETECT_DEVICE, "
                    "else MPS if available, else CPU)")
    ap.add_argument("--half", choices=["on", "off"], default=None, help="FP16 inference (CUDA/ROCm only; default "
                    "FRC_DETECT_HALF, else on with the fast path and off with predict)")
    ap.add_argument("--fast", choices=["on", "off"], default=None, help="CUDA/ROCm fast path (default FRC_DETECT_FAST, "
                    "else on whenever the device is a CUDA/ROCm GPU)")
    ap.add_argument("--cudnn", choices=["on", "off"], default=None, help="torch.backends.cudnn.enabled "
                    "(MIOpen on ROCm); default FRC_DETECT_CUDNN, else torch's default")
    ap.add_argument("--band-from-calibration", action="store_true", default=None,
                    help="matches without match.json detect_band use band_rows() of their calibration")
    ap.add_argument("--prefetch", choices=["on", "off"], default=None, help="decode frames in a background thread "
                    "(default FRC_DETECT_PREFETCH, else on with the fast path and on MPS)")
    ap.add_argument("--stop", type=int, default=None, help="process frames < stop only (debug)")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    if a.band_from_calibration:
        os.environ["FRC_DETECT_BAND"] = "calibration"
    matches = [m for m in a.match.split(",") if m]
    if a.stop is not None and (a.out is None or len(matches) > 1):
        ap.error("--stop needs --out and one match: a part of a match must not take the place of its detections.csv")
    dets: dict[Path, YoloRobotDetector] = {}   # one detector per weights file, each loaded once
    onoff = lambda v: None if v is None else v == "on"
    for m in matches:
        det = None
        if a.method == "yolo":
            w = a.weights or weights_for(m)
            if w not in dets:
                dets[w] = YoloRobotDetector(w, conf=a.conf, device=a.device, half=onoff(a.half), cudnn=onoff(a.cudnn),
                                            fast=onoff(a.fast))
                print("detector:", dets[w].settings, flush=True)
            det = dets[w]
        run(m, a.method, a.weights, a.conf, a.batch, a.stop, a.out if len(matches) == 1 else None, det=det,
            prefetch=None if a.prefetch is None else a.prefetch == "on")


if __name__ == "__main__":
    main()
