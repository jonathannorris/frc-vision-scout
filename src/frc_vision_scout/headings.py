"""Robot headings: which way each robot's chassis points, from single pictures of it (OPT-IN: FRC_HEADINGS=1; off =
nothing is read, run or written, and the export is unchanged).

    python -m frc_vision_scout.headings --match <id>[,<id>...]            # look (video, GPU or CPU) + track (CPU)
    python -m frc_vision_scout.headings --match <id> --only look|track|cut
    python -m frc_vision_scout.headings --match <id> --crops <folder>     # look at stored pictures: no video needed

Experiment 95 (experiments/orientation): a small network trained on simulated matches gives the angle of the chassis on
the floor to within a quarter turn (a square robot looks the same every 90 degrees), with a certainty, and a guess of
which side is the front. On 16 real matches the field camera and an alliance camera, measured separately, were 5.3
degrees apart (median).

Needs a finished detection stage (detections.csv, calibration.json, overlay_summary.json; view_detections.csv and
view_cameras.json when the match has alliance views); track also needs tracks.csv.

1. look (GPU process, about the cost of one decode; needs no tracks, so it can run any time after detection):
   every LOOK_STEP-th frame of the match, one picture of PX_PER_M pixels per metre around each detected robot's bumper
   point -> the network's 120 headings (3 degrees each) relative to the line of sight
   -> work/<match>/headings/looks.npz
2. track (CPU): each look goes to the tracker's robot of the same colour standing there (LINK_M, clearly the nearest),
   and each robot gets one heading through time (forward-backward over 120 field headings; TURN: turning mostly slow,
   sometimes fast) -> out/<match>/headings.csv (one row per robot and looked-at frame that has a heading)
   and out/<match>/headings.json (settings, weights, counts).
   Nothing is invented: a frame farther than GAP_S from the robot's nearest look has no row.
3. export (dashboard_export): `export_fields`, one added key "headings" in frames.json (docs/headings.md: the format).

In the pipeline (FRC_HEADINGS=1): look rides on the alliance-view pass (`views.run` feeds `Tap` the frames it decodes),
track runs in the batch's export stage, just before the export (`run_extra`).

headings.csv: frame, slot, angle (0-90, chassis angle modulo a quarter turn), sure (1: ANGLE_SURE or more of the
probability within 9 degrees, and a usable look within GAP_S), cams (letters: f field, r red view, b blue view within
GAP_S), quarter (0-3: heading of the front = angle + 90 * quarter), front_sure (1: the quarter turn is FRONT_SURE sure in
this match AND the team's front is settled in the fronts file), front_p. Field frame of tracks.csv: 0 = along +x (away
from the blue wall), 90 = along +y (toward the main camera).

Front: the network was taught fronts on simulated robots (the intake side), and on some real teams it calls another side
the front, the same one every time. The fronts file (WORK_DIR/models/headings/team_fronts.json, FRC_HEADINGS_FRONTS)
gives each team the quarter turns to add and whether that is settled; a team not in it keeps the network's side, never
"sure". Built by experiments/orientation/fronts95.py.

FRC_HEADINGS_CROPS: a folder of stored pictures (--only cut); the batch looks at those when the view pass made no looks.

Weights: WORK_DIR/models/headings/headings_d12.pt (FRC_HEADINGS_WEIGHTS overrides; not in the repository, sha256 in
docs/headings.md). A missing file is an error when the option is on.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd

ENV = "FRC_HEADINGS"
LOOKS_FILE, CSV_FILE, REPORT_FILE = "looks.npz", "headings.csv", "headings.json"
LOOK_STEP = 6            # analysis frames between looks (5 per second)
MIN_CONF = 0.30          # detector confidence
PX_PER_M, TILE_W, TILE_H, TILE_CX, TILE_CY = 64.0, 120, 84, 60, 58    # stored picture; bumper point at (60, 58)
NET_W, NET_H, NET_X, NET_Y = 104, 72, 8, 9                            # the part the network sees
NB = 120                 # headings of 3 degrees
Z_POINT = 0.10           # height of the detector's bumper point (track.BUMPER_H)
VIEW_RANGE_M = 12.0      # alliance view: robots farther than this are not looked at
HIDDEN_MAX = 0.5         # alliance view: share of the box under the score graphics
LINK_M, LINK_CLEAR_M = 1.2, 0.5    # look -> track: same colour, nearest shown position, clearly nearer than the next
TEMPER, FLOOR = 0.35, 0.10         # looks 0.1 s apart are not independent; a look can be plain wrong
TEMPER_STEP = 3                    # TEMPER is for looks this many frames apart
TURN = (60.0, 260.0, 0.12)         # deg/s: one sigma of slow and of fast turning, share of fast turning
GAP_S = 0.35             # farther than this from a look: no heading
ANGLE_SURE, FRONT_SURE = 0.60, 0.95      # 0.60: 89 % within 15 deg just above it, 95 % over all (real video)
DRIVE_MPS, AIM_MPS, BURST_S = 1.8, 1.6, 1.5     # evidence()
CAM_CODE = {"field": 0, "red": 1, "blue": 2}
CAM_LETTER = "frb"
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
CROPS_SUFFIX = "_crops.pkl"


def enabled() -> bool:
    """FRC_HEADINGS: 1/on/true/yes = on; unset, empty or 0/off/false/no = off (the default)."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{ENV}={v!r}: use 1/on or 0/off")


def weights_path() -> Path:
    from .config import WORK_DIR

    return Path(os.environ.get("FRC_HEADINGS_WEIGHTS") or WORK_DIR / "models" / "headings" / "headings_d12.pt")


def fronts_path() -> Path:
    from .config import WORK_DIR

    return Path(os.environ.get("FRC_HEADINGS_FRONTS") or WORK_DIR / "models" / "headings" / "team_fronts.json")


def require_weights() -> Path:
    p = weights_path()
    if not p.exists():
        raise FileNotFoundError(f"{ENV} is on but the weights are missing: {p} (docs/headings.md)")
    return p


# ------------------------------------------------------------------------------------------------ cameras
class Cam:
    """The field camera (calibration.json "camera", Kannala-Brandt) or an alliance camera (view_cameras.json, K and
    dist, offset by its view's corner), both in canonical-frame pixels. numpy only."""

    def __init__(self, d: dict, off=(0.0, 0.0)):
        self.off = np.asarray(off, float)
        self.R, self.t = _rodrigues(d["rvec"]), np.asarray(d["tvec"], float).reshape(3)
        self.kb = "K" not in d
        if self.kb:
            self.fx, self.fy, self.cx, self.cy = (float(d[a]) for a in ("fx", "fy", "cx", "cy"))
            self.k = np.asarray(d.get("k", [0, 0, 0]), float)
        else:
            K = np.asarray(d["K"], float)
            self.fx, self.fy, self.cx, self.cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
            self.k = np.asarray(d["dist"], float).ravel()[:2]
        self.C = -self.R.T @ self.t
        r = np.linspace(0, 6 if self.kb else 2.5, 6000)   # undistorted slope -> distorted, its rising part only
        a = np.arctan(r) if self.kb else r
        s, p = np.ones_like(a), np.ones_like(a)
        for c in self.k:
            p = p * a * a
            s = s + c * p
        q = a * s
        n = len(q) if (np.diff(q) > 0).all() else int(np.argmax(np.diff(q) <= 0))
        self.r, self.q = r[:n], q[:n]

    def project(self, X):
        P = np.asarray(X, float) @ self.R.T + self.t
        z = P[..., 2]
        with np.errstate(all="ignore"):
            a, b = P[..., 0] / z, P[..., 1] / z
            r = np.hypot(a, b)
            s = np.interp(r, self.r, self.q, right=np.nan) / np.maximum(r, 1e-9)
        uv = np.stack([self.fx * a * s + self.cx + self.off[0], self.fy * b * s + self.cy + self.off[1]], -1)
        uv[~(z > .05)] = np.nan
        return uv

    def to_plane(self, uv, z):
        uv = np.asarray(uv, float)
        x, y = (uv[..., 0] - self.off[0] - self.cx) / self.fx, (uv[..., 1] - self.off[1] - self.cy) / self.fy
        q = np.hypot(x, y)
        r = np.interp(q, self.q, self.r, right=np.nan)
        s = np.where(q > 1e-9, r / np.maximum(q, 1e-9), 1.0)
        d = np.stack([x * s, y * s, np.ones_like(x)], -1) @ self.R
        with np.errstate(all="ignore"):
            t = (z - self.C[2]) / d[..., 2]
        p = self.C + t[..., None] * d
        p[~(t > 0)] = np.nan
        return p[..., :2]


def _rodrigues(r):
    r = np.asarray(r, float).reshape(3)
    th = np.linalg.norm(r)
    if th < 1e-12:
        return np.eye(3)
    k = r / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def wrap90(a):
    return (np.asarray(a, float) + 45.0) % 90.0 - 45.0


def wrap180(a):
    return (np.asarray(a, float) + 180.0) % 360.0 - 180.0


# ------------------------------------------------------------------------------------------------ which robots to look at
def _hidden(b: np.ndarray, masks) -> np.ndarray:
    """share of each box under the graphics drawn over the views"""
    a = np.maximum((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]), 1)
    h = np.zeros(len(b))
    for g in masks:
        h += (np.clip(np.minimum(b[:, 2], g[2]) - np.maximum(b[:, 0], g[0]), 0, None)
              * np.clip(np.minimum(b[:, 3], g[3]) - np.maximum(b[:, 1], g[1]), 0, None))
    return h / a


def _no_doubles(T: pd.DataFrame) -> pd.DataFrame:
    """of two boxes of one camera and frame that overlap by more than half (IoU), the more confident one"""
    T = T.sort_values(["cam", "frame", "conf"], ascending=[True, True, False]).reset_index(drop=True)
    B, keep = T[["x0", "y0", "x1", "y1"]].to_numpy(float), np.ones(len(T), bool)
    for i in T.groupby(["cam", "frame"]).indices.values():
        if len(i) < 2:
            continue
        b = B[i]
        x0, y0 = np.maximum(b[:, None, 0], b[None, :, 0]), np.maximum(b[:, None, 1], b[None, :, 1])
        x1, y1 = np.minimum(b[:, None, 2], b[None, :, 2]), np.minimum(b[:, None, 3], b[None, :, 3])
        inter = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
        area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
        iou = inter / np.maximum(area[:, None] + area[None] - inter, 1e-9)
        for a in range(1, len(i)):
            keep[i[a]] = not any(keep[i[c]] and iou[a, c] > .5 for c in range(a))
    return T[keep]


def boxes(match_id: str, step: int = LOOK_STEP, views: bool = True) -> tuple[pd.DataFrame, dict]:
    """The robots to look at: one row per detection of every `step`-th frame of the match, field picture and (views)
    alliance views, with the geometry the network and the tracker need; and the match's window. The looked-at frames
    are those with (frame - phase) % step == 0: the alliance-view pass has detections only on every VIEW_STEP-th frame
    counted from its own start, so the grid has to be a part of that one."""
    from . import side_views as SV, views as V      # SV.base: "blue2" is the blue view after its camera moved
    from .config import out_dir
    from .overlay import require_events

    od, ev = out_dir(match_id), require_events(match_id)
    a, b = max(0, int(ev["match_start"])), int(ev["match_end"])     # half-open: nothing at or after the buzzer
    phase = V.window(int(ev["match_start"]), b)[0] % V.VIEW_STEP
    if step % V.VIEW_STEP:
        raise ValueError(f"headings: the step must be a multiple of {V.VIEW_STEP}, not {step}")
    src = [("field", Cam(json.loads((od / "calibration.json").read_text())["camera"]), od / "detections.csv", None, ())]
    lay, cams = V.match_views(match_id), V.load_cameras(match_id)
    if views and lay and cams and (od / V.DETECTIONS_FILE).exists():
        for v, r in lay["views"].items():
            c = (cams.get("cameras") or {}).get(v) or {}
            if c.get("ok"):
                src.append((v, Cam(c, r[:2]), od / V.DETECTIONS_FILE, r, lay["masks"]))
    out = []
    for v, C, path, rect, masks in src:
        d = pd.read_csv(path)
        d = d[((d.frame - phase) % step == 0) & (d.frame >= a) & (d.frame < b) & (d.conf >= MIN_CONF)]
        if rect is not None:
            d = d[d["view"] == v]
        xy = C.to_plane(d[["bx", "by"]].to_numpy(float), Z_POINT).reshape(-1, 2)
        g = np.isfinite(xy).all(1)
        d, xy = d[g], xy[g]
        e = xy - C.C[:2]
        rng = np.linalg.norm(e, axis=1)
        side = np.c_[-e[:, 1], e[:, 0]] / np.maximum(rng, 1e-6)[:, None]
        p = [C.project(np.c_[xy + s * .5 * side, np.full(len(xy), Z_POINT)]) for s in (1, -1)]
        T = pd.DataFrame(dict(frame=d.frame.to_numpy(int), cam=CAM_CODE[SV.base(v)], al=(d.alliance == "blue").to_numpy(int),
                              conf=d.conf.to_numpy(float), x0=d.x0.to_numpy(float), y0=d.y0.to_numpy(float),
                              x1=d.x1.to_numpy(float), y1=d.y1.to_numpy(float), bu=d.bx.to_numpy(float),
                              bv=d.by.to_numpy(float), x=xy[:, 0], y=xy[:, 1],
                              az=np.degrees(np.arctan2(e[:, 1], e[:, 0])),
                              dep=np.degrees(np.arctan2(C.C[2] - Z_POINT, rng)),
                              ppm=np.linalg.norm(p[0] - p[1], axis=1)))
        ok = np.isfinite(T.ppm)
        if rect is not None:
            hid = _hidden(T[["x0", "y0", "x1", "y1"]].to_numpy(float), masks)
            cut_off = (T.x0 < rect[0] + 6) | (T.x1 > rect[2] - 6) | (T.y1 > rect[3] - 6)
            ok &= (rng < VIEW_RANGE_M) & (hid < HIDDEN_MAX) & ~cut_off
        out.append(T[ok])
    return (_no_doubles(pd.concat(out, ignore_index=True)).sort_values(["frame", "cam"]).reset_index(drop=True),
            {"match": match_id, "start": a, "end": b, "step": step, "phase": phase,
             "detections_bytes": (od / "detections.csv").stat().st_size})


class Cutter:
    """Cuts the robots of `boxes` out of the canonical frames, all at PX_PER_M, bumper point at (TILE_CX, TILE_CY)."""

    def __init__(self, match_id: str, T: pd.DataFrame):
        from . import side_views as SV, views as V

        lay = V.match_views(match_id)
        self.rect = {0: (0, 0, 1920, 540)}
        self.masks = list(lay["masks"]) if lay else []
        for v, (x0, y0, x1, y1) in (lay["views"] if lay else {}).items():
            self.rect[CAM_CODE[SV.base(v)]] = (x0, y0 + 2, x1, y1)       # the views' coloured border line
        self.t, self.cam = T[["bu", "bv", "ppm"]].to_numpy(float), T.cam.to_numpy()
        self.by = T.groupby("frame").indices
        self.tiles = np.full((len(T), TILE_H, TILE_W, 3), 90, np.uint8)

    def add(self, frame: int, im: np.ndarray) -> None:
        import cv2

        rows = self.by.get(frame)
        if rows is None:
            return
        g = None
        for i in rows:
            c = self.cam[i]
            if c and g is None:
                g = im.copy()
                for x0, y0, x1, y1 in self.masks:
                    g[y0:y1, x0:x1] = 90
            src, lim = (g if c else im), self.rect[c]
            u, v, p = self.t[i]
            k = p / PX_PER_M
            x0, y0 = int(round(u - TILE_CX * k)), int(round(v - TILE_CY * k))
            x1, y1 = int(round(u - TILE_CX * k + TILE_W * k)), int(round(v - TILE_CY * k + TILE_H * k))
            cx0, cy0, cx1, cy1 = max(x0, lim[0]), max(y0, lim[1]), min(x1, lim[2]), min(y1, lim[3])
            if cx1 <= cx0 or cy1 <= cy0 or x1 - x0 < 2 or y1 - y0 < 2:
                continue
            a = src[cy0:cy1, cx0:cx1]
            if (cx0, cy0, cx1, cy1) != (x0, y0, x1, y1):
                a = cv2.copyMakeBorder(a, cy0 - y0, y1 - cy1, cx0 - x0, x1 - cx1, cv2.BORDER_CONSTANT, value=(90,) * 3)
            self.tiles[i] = cv2.resize(a, (TILE_W, TILE_H), interpolation=cv2.INTER_AREA if k > 1 else cv2.INTER_CUBIC)


def cut(match_id: str, step: int = LOOK_STEP) -> tuple[pd.DataFrame, np.ndarray, dict]:
    """boxes + their pictures from the video (its own decode, only the looked-at frames converted)"""
    from .video import iter_frames_selected

    T, info = boxes(match_id, step)
    c = Cutter(match_id, T)
    for i, im in iter_frames_selected(match_id, set(c.by), side_views=True):
        c.add(i, im)
    return T, c.tiles, info


def save_crops(match_id: str, folder: Path, step: int) -> dict:
    """The robots' pictures as JPEG in one file, so that a match can be looked at after its video is gone."""
    import cv2

    T, X, info = cut(match_id, step)
    jpg = [cv2.imencode(".jpg", x, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes() for x in X]
    Path(folder).mkdir(parents=True, exist_ok=True)
    p = Path(folder) / f"{match_id}{CROPS_SUFFIX}"
    tmp = p.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        pickle.dump({"format": 1, "info": info, "table": {c: T[c].to_numpy() for c in T}, "jpg": jpg}, f)
    os.replace(tmp, p)
    return {"crops": len(jpg), "bytes": p.stat().st_size, **info}


def load_crops(match_id: str, folder: Path, step: int) -> tuple[pd.DataFrame, np.ndarray, dict]:
    import cv2

    with open(Path(folder) / f"{match_id}{CROPS_SUFFIX}", "rb") as f:
        d = pickle.load(f)
    T, info = pd.DataFrame(d["table"]), dict(d["info"])
    if step % info["step"]:
        raise ValueError(f"{match_id}: stored pictures are {info['step']} frames apart, {step} asked for")
    g = ((T.frame - info.get("phase", 0)) % step == 0).to_numpy()
    X = [cv2.imdecode(np.frombuffer(d["jpg"][i], np.uint8), 1) for i in np.where(g)[0]]
    info["step"] = step
    return T[g].reset_index(drop=True), np.array(X, np.uint8).reshape(-1, TILE_H, TILE_W, 3), info


# ------------------------------------------------------------------------------------------------ the network
def build_net():
    """277,520 weights: picture 3 x 72 x 104 + (viewing angle down, log size) -> 120 headings to the line of sight"""
    import torch
    import torch.nn as nn

    class Net(nn.Module):
        def __init__(self, c=(24, 40, 72, 112)):
            super().__init__()
            layers, i = [], 3
            for k, o in enumerate(c):
                layers += [nn.Conv2d(i, o, 5 if k == 0 else 3, 2 if k == 0 else 1, 2 if k == 0 else 1, bias=False),
                           nn.BatchNorm2d(o), nn.ReLU(True)]
                if k:
                    layers += [nn.Conv2d(o, o, 3, 1, 1, groups=o, bias=False), nn.Conv2d(o, o, 1, bias=False),
                               nn.BatchNorm2d(o), nn.ReLU(True)]
                if 0 < k < 3:
                    layers += [nn.MaxPool2d(2)]
                i = o
            self.f = nn.Sequential(*layers, nn.MaxPool2d(2))
            self.sq = nn.Conv2d(i, 32, 1)
            self.h = nn.Sequential(nn.Dropout(.3), nn.Linear(32 * 4 * 6 + 2, 160), nn.ReLU(True), nn.Dropout(.3),
                                   nn.Linear(160, NB))

        def forward(self, x, e):
            return self.h(torch.cat([torch.relu(self.sq(self.f(x))).flatten(1), e], 1))

    return Net()


def _fuse(net):
    """BatchNorm folded into the convolution before it: the same numbers to rounding, and no BatchNorm kernels, which
    do not build on SteamOS (detect.py)"""
    import torch.nn as nn
    from torch.nn.utils.fusion import fuse_conv_bn_eval

    out = []
    for m in net.f:
        if isinstance(m, nn.BatchNorm2d):
            out[-1] = fuse_conv_bn_eval(out[-1], m)
        else:
            out.append(m)
    net.f = nn.Sequential(*out)
    return net


class Looker:
    """The two networks (field picture, alliance views) on one device; look(table, pictures) -> (n, 120) uint8."""

    def __init__(self, device: str | None = None, batch: int | None = None):
        import torch

        from .detect import resolve_device

        p = require_weights()
        self.device = resolve_device(device or os.environ.get("FRC_DETECT_DEVICE") or "cpu")
        self.sha256, self.weights = hashlib.sha256(p.read_bytes()).hexdigest(), p.name
        d = torch.load(p, map_location="cpu", weights_only=True)
        self.nets = {}
        for k in ("field", "view"):
            n = build_net()
            n.load_state_dict(d[k])
            self.nets[k] = _fuse(n.eval()).to(self.device)
        self.batch = batch or (256 if self.device == "cpu" else 512)

    def look(self, T: pd.DataFrame, X: np.ndarray) -> np.ndarray:
        import torch

        out = np.zeros((len(T), NB), np.uint8)
        e = np.c_[(T.dep.to_numpy(float) - 12) / 8, np.log(T.ppm.to_numpy(float) / 100)].astype(np.float32)
        flip = torch.from_numpy((-np.arange(NB)) % NB).to(self.device)
        with torch.inference_mode():
            for k, g in (("field", T.cam.to_numpy() == 0), ("view", T.cam.to_numpy() != 0)):
                idx = np.where(g)[0]
                for s in range(0, len(idx), self.batch):
                    j = idx[s:s + self.batch]
                    # a GPU gets every batch filled up to one size: a new size costs seconds of kernel building (ROCm)
                    full = np.resize(j, self.batch) if self.device != "cpu" else j
                    x = torch.from_numpy(X[full][:, NET_Y:NET_Y + NET_H, NET_X:NET_X + NET_W]).to(self.device)
                    x = x.permute(0, 3, 1, 2).float().div_(255).sub_(.42).div_(.25)
                    ee = torch.from_numpy(e[full]).to(self.device)
                    p = torch.softmax(self.nets[k](x, ee), 1)
                    q = torch.softmax(self.nets[k](x.flip(-1), ee), 1)[:, flip]   # mirrored picture = mirrored angle
                    out[j] = torch.sqrt((p + q) / 2).mul_(255).round_().to(torch.uint8).cpu().numpy()[:len(j)]
        return out


def looks_path(match_id: str) -> Path:
    from .config import work_dir

    return work_dir(match_id) / "headings" / LOOKS_FILE


def _finish(match_id: str, T: pd.DataFrame, X: np.ndarray, info: dict, looker: Looker, t0: float, how: str) -> dict:
    t1 = time.time()
    P, p = looker.look(T, X), looks_path(match_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("looks.tmp.npz")
    np.savez_compressed(tmp, p=P, meta=json.dumps({**info, "weights": looker.weights, "sha256": looker.sha256}),
                        **{c: T[c].to_numpy(np.int32 if c == "frame" else np.uint8 if c in ("cam", "al") else np.float32)
                           for c in ("frame", "cam", "al", "x", "y", "az", "ppm", "conf")})
    os.replace(tmp, p)
    out = {"looks": len(T), "by_camera": {k: int((T.cam == c).sum()) for k, c in CAM_CODE.items()},
           "step": info["step"], "from": how, "device": looker.device, "network_s": round(time.time() - t1, 1),
           "seconds": round(time.time() - t0, 1)}
    print(f"{match_id}: headings look {out}", flush=True)
    return out


def look(match_id: str, looker: "Looker | None" = None, step: int = LOOK_STEP, crops: Path | None = None) -> dict:
    """Pictures of every robot -> work/<match>/headings/looks.npz"""
    t0 = time.time()
    looker = looker or Looker()
    if crops:
        T, X, info = load_crops(match_id, crops, step)
        F, f = boxes(match_id, step, views=False)[0], T[T.cam == 0].sort_values(["frame", "bu"])
        F = F.sort_values(["frame", "bu"])
        if len(F) != len(f) or np.abs(F[["frame", "bu", "bv"]].to_numpy(float) - f[["frame", "bu", "bv"]].to_numpy(float)
                                      ).max(initial=0) > .5:
            raise ValueError("the stored pictures were cut with other detections")
    else:
        T, X, info = cut(match_id, step)
    return _finish(match_id, T, X, info, looker, t0, "stored pictures" if crops else "video")


def looks_current(match_id: str, step: int = LOOK_STEP) -> bool:
    """looks.npz exists and belongs to these detections, this window and these weights"""
    from . import views as V
    from .config import out_dir
    from .overlay import require_events

    p = looks_path(match_id)
    if not p.exists():
        return False
    i, ev = json.loads(str(np.load(p)["meta"])), require_events(match_id)
    size = (out_dir(match_id) / "detections.csv").stat().st_size
    return (i["start"], i["end"], i["step"], i.get("phase", 0), i["weights"]) == (
        max(0, int(ev["match_start"])), int(ev["match_end"]), step,
        V.window(int(ev["match_start"]), int(ev["match_end"]))[0] % V.VIEW_STEP, weights_path().name
    ) and i.get("detections_bytes", size) == size


class Tap:
    """look() without a decode of its own: fed the frames of the alliance-view pass (views.run). The field picture's
    robots are cut as the frames pass; of the views, the frames in which the detector found a robot are kept (JPEG)
    until the camera fits are there, which come last."""

    def __init__(self, match_id: str, lay: dict, looker: Looker, step: int = LOOK_STEP):
        self.t0, self.busy = time.time(), 0.0
        self.match_id, self.looker, self.step = match_id, looker, step
        self.F, self.info = boxes(match_id, step, views=False)
        self.cutter, self.y0 = Cutter(match_id, self.F), lay["band"][0]
        self.pending: list = []
        self.kept: dict[int, np.ndarray] = {}

    def add(self, i: int, fr: np.ndarray, vp) -> None:
        """vp: the ViewPass, after it was fed the same frame"""
        t = time.time()
        if (i - self.info["phase"]) % self.step == 0 and self.info["start"] <= i < self.info["end"]:
            self.cutter.add(i, fr)
            self.pending.append((i, fr[self.y0:].copy()))
        if self.pending and not vp.buf_i:       # its detections are through
            self._keep(vp)
        self.busy += time.time() - t

    def _keep(self, vp) -> None:
        import cv2

        seen, first = set(), self.pending[0][0]
        for r in reversed(vp.rows):
            if r["frame"] < first:
                break
            if r["conf"] >= MIN_CONF:
                seen.add(r["frame"])
        for i, im in self.pending:
            if i in seen:
                self.kept[i] = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 95])[1]
        self.pending.clear()

    def finish(self, vp) -> dict:
        """after ViewPass.finish (view_detections.csv and view_cameras.json are written)"""
        import cv2

        t = time.time()
        self._keep(vp) if self.pending else None
        T, info = boxes(self.match_id, self.step)
        c = Cutter(self.match_id, T)
        c.tiles[(T.cam == 0).to_numpy()] = self.cutter.tiles
        views_only = {f: i[c.cam[i] > 0] for f, i in c.by.items() if (c.cam[i] > 0).any()}
        c.by = views_only
        im = np.zeros((1080, 1920, 3), np.uint8)
        for f in views_only:
            if f in self.kept:
                im[self.y0:] = cv2.imdecode(self.kept[f], 1)
                c.add(f, im)
        out = _finish(self.match_id, T, c.tiles, info, self.looker, self.t0, "the view pass")
        out["added_s"] = round(self.busy + time.time() - t, 1)
        print(f"{self.match_id}: headings added {out['added_s']} s to the view pass", flush=True)
        return out


# ------------------------------------------------------------------------------------------------ through time
def _evidence(p: np.ndarray, az: np.ndarray, step: int) -> np.ndarray:
    """(n, 120) profiles relative to the line of sight -> log evidence over field headings 0, 3 .. 357"""
    p = p / np.maximum(p.sum(1, keepdims=True), 1e-9)
    b = np.arange(NB)[None] - np.asarray(az, float)[:, None] / 3.0
    f = np.floor(b).astype(int)
    w, i = b - f, np.arange(len(p))[:, None]
    q = (1 - w) * p[i, f % NB] + w * p[i, (f + 1) % NB]
    return TEMPER * math.sqrt(step / TEMPER_STEP) * np.log((1 - FLOOR) * q + FLOOR / NB)


def _kernel(dt: float) -> np.ndarray:
    d = wrap180(np.arange(NB) * 3.0)
    s1, s2, w2 = TURN

    def g(s):
        x = np.exp(-.5 * (d / max(s * dt, 1.2)) ** 2)
        return x / x.sum()

    return np.fft.rfft((1 - w2) * g(s1) + w2 * g(s2))


def smooth(E: np.ndarray, dt: float) -> np.ndarray:
    """log evidence on an even time grid (n, 120; zeros where nothing was seen) -> probabilities (n, 120)"""
    n, K = len(E), _kernel(dt)
    e = np.exp(E - E.max(1, keepdims=True))

    def turn(x):
        return np.maximum(np.fft.irfft(np.fft.rfft(x) * K, NB), 1e-12)

    A, a = np.zeros((n, NB)), np.full(NB, 1 / NB)
    for t in range(n):
        a = (turn(a) if t else a) * e[t]
        a /= a.sum()
        A[t] = a
    P, b = np.zeros_like(A), np.ones(NB)
    for t in range(n - 1, -1, -1):
        P[t] = A[t] * b
        P[t] /= P[t].sum()
        b = turn(b * e[t])
        b /= b.sum()
    return P


def summary(P: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """probabilities -> angle [0, 90), its certainty (within 9 deg), quarter 0-3, the quarter's certainty"""
    q, i, w = P.reshape(len(P), 4, 30).sum(1), np.arange(len(P)), np.arange(-3, 4)
    k = q.argmax(1)
    m = np.stack([q[i, (k + j) % 30] for j in w], 1)
    raw = 3 * k + 3 * (m * w).sum(1) / np.maximum(m.sum(1), 1e-9)
    s = np.stack([sum(P[i, (k + 30 * z + j) % NB] for j in w) for z in range(4)], 1)
    z = (s.argmax(1) + np.floor(raw / 90).astype(int)) % 4
    return raw % 90, m.sum(1), z, s.max(1) / np.maximum(s.sum(1), 1e-9)


def link(frame, al, cam, xy, tracks: pd.DataFrame) -> np.ndarray:
    """slot index (0-5, -1 none) of each look: the tracker's robot of that colour standing there"""
    t = tracks[np.isfinite(tracks.x_m) & np.isfinite(tracks.y_m)]
    by, X = t.groupby(["frame", "alliance"]).indices, t[["x_m", "y_m"]].to_numpy(float)
    S = t.slot.map({s: i for i, s in enumerate(SLOTS)}).to_numpy()
    out, dist = np.full(len(frame), -1), np.full(len(frame), 9.0)
    L = pd.DataFrame(dict(frame=frame, al=al))
    for (f, a), i in L.groupby(["frame", "al"]).indices.items():
        j = by.get((f, "blue" if a else "red"))
        if j is None:
            continue
        D = np.linalg.norm(xy[i][:, None] - X[j][None], axis=-1)
        s = np.sort(D, 1)
        ok = s[:, 0] < LINK_M
        if D.shape[1] > 1:
            ok &= s[:, 1] > s[:, 0] + LINK_CLEAR_M
        out[i[ok]], dist[i] = S[j[D.argmin(1)]][ok], s[:, 0]
    # one look per robot, camera and frame: the nearest
    o = pd.DataFrame(dict(s=out, c=cam, f=frame, d=dist))
    best = o[o.s >= 0].sort_values("d").groupby(["s", "c", "f"]).head(1).index
    out[~o.index.isin(best)] = -1
    return out


def load_fronts() -> dict:
    """{"version": .., "teams": {team: {"turn": 0-3, "settled": bool, ...}}} or {} when there is no file"""
    p = fronts_path()
    return json.loads(p.read_text()) if p.exists() else {}


def evidence(match_id: str, D: pd.DataFrame, turns: dict) -> dict:
    """What a match says about each robot's front, counted in the network's own quarters (0 = the side it calls the
    front, counter-clockwise), for the fronts file: {slot: {"drive": [4], "launch": [4]}}.
    drive: looks at which the robot drives faster than DRIVE_MPS, by the side that leads (the intake usually does).
    launch: bursts of launches at the own hub (BURST_S apart, robot slower than AIM_MPS), by the side facing the hub,
    counted only when a side does (within 20 degrees); a turret spreads them, a fixed shooter does not."""
    from .config import out_dir
    from .field_geometry import HUB_BLUE, HUB_RED

    od, out = out_dir(match_id), {}
    tr = pd.read_csv(od / "tracks.csv", usecols=["frame", "slot", "x_m", "y_m"])
    la = pd.read_csv(od / "launches.csv") if (od / "launches.csv").exists() else None
    for s, g in D[(D.sure == 1) & (D.front_p >= .8)].groupby("slot"):
        t = tr[tr.slot == s].drop_duplicates("frame").set_index("frame").sort_index()
        t = t.reindex(range(int(t.index.min()), int(t.index.max()) + 1))
        v = (t.shift(-6)[["x_m", "y_m"]] - t.shift(6)[["x_m", "y_m"]]) * 2.5         # m/s over 0.4 s
        head = (g.angle + 90 * ((g.quarter - turns.get(s, 0)) % 4)).to_numpy(float)
        x, vx = t.reindex(g.frame)[["x_m", "y_m"]].to_numpy(float), v.reindex(g.frame).to_numpy(float)
        sp = np.hypot(vx[:, 0], vx[:, 1])

        def side(direction):
            return ((wrap180(direction - head) + 45) // 90 % 4).astype(int)

        k = sp > DRIVE_MPS
        drive = np.bincount(side(np.degrees(np.arctan2(vx[:, 1], vx[:, 0])))[k], minlength=4)
        launch = np.zeros(4, int)
        if la is not None and "target" in la:
            f = np.sort(la[(la.slot == s) & (la.target == "own_hub")].launch_frame.to_numpy(int))
            hub = np.asarray(HUB_BLUE if s[0] == "B" else HUB_RED, float)[:2] - x
            brg = np.degrees(np.arctan2(hub[:, 1], hub[:, 0]))
            ok = (sp < AIM_MPS) & (np.hypot(hub[:, 0], hub[:, 1]) > 1) & (np.abs(wrap90(brg - head)) <= 20)
            q, fr = side(brg), g.frame.to_numpy(int)
            for b in np.split(f, np.where(np.diff(f) > BURST_S * 30)[0] + 1) if len(f) else []:
                j = np.where(ok & (fr >= b[0] - LOOK_STEP) & (fr <= b[-1] + LOOK_STEP))[0]
                if len(j):
                    launch[np.bincount(q[j], minlength=4).argmax()] += 1
        out[s] = {"drive": drive.tolist(), "launch": launch.tolist()}
    return out


def track(match_id: str, write: bool = True) -> tuple[pd.DataFrame, dict]:
    """looks.npz + tracks.csv -> out/<match>/headings.csv and headings.json"""
    from . import config as cfg
    from . import stalls as ST

    z = np.load(looks_path(match_id))
    info, od = json.loads(str(z["meta"])), cfg.out_dir(match_id)
    a, b, step = info["start"], info["end"], info["step"]
    tr = pd.read_csv(od / "tracks.csv", usecols=["frame", "t", "slot", "team", "alliance", "x_m", "y_m"])
    last = tr.iloc[-1]
    fps = float(last.frame) / float(last.t) if last.t > 0 else 30.0     # from the tracks: the video may be gone
    frame, cam, xy = z["frame"].astype(int), z["cam"].astype(int), np.c_[z["x"], z["y"]].astype(float)
    slot = link(frame, z["al"].astype(int), cam, xy, tr[tr.frame.isin(set(frame.tolist()))])
    P = (z["p"].astype(np.float32) / 255.0) ** 2
    E = _evidence(P, z["az"], step)
    f0 = a + (info.get("phase", 0) - a) % step
    n = max(0, (b - 1 - f0) // step + 1)
    grid, near = f0 + step * np.arange(n), max(1, int(round(GAP_S * fps / step)))
    cuts, fronts = ST.frame_map(match_id, od), load_fronts()
    teams = tr.dropna(subset=["team"]).groupby("slot").team.agg(lambda t: t.mode().iloc[0])
    rows, counts = [], {}
    for s, name in enumerate(SLOTS):
        g = (slot == s) & (frame >= f0)
        if g.sum() < 3 or not n:
            continue
        e = np.zeros((n, NB))
        k = (frame[g] - f0) // step
        np.add.at(e, k, E[g])
        ang, sure, quarter, fp = summary(smooth(e, step / fps))
        seen = np.zeros((3, n))
        np.add.at(seen, (cam[g], k), 1)
        w = np.array([[c[max(0, i - near):i + near + 1].any() for i in range(n)] for c in seen])   # a look within GAP_S
        has = w.any(0) & np.isin(grid, tr[(tr.slot == name) & np.isfinite(tr.x_m)].frame.to_numpy())
        if not cuts.empty:                                         # a broadcast stall is not match time
            has &= ~np.array([bool(cuts.in_cut(int(f))) for f in grid])
        try:
            team = str(int(float(teams.get(name))))
        except (TypeError, ValueError):
            team = ""
        fr = (fronts.get("teams") or {}).get(team) or {}
        turn, settled = int(fr.get("turn", 0)), bool(fr.get("settled"))
        ok = sure >= ANGLE_SURE
        rows.append(pd.DataFrame(dict(
            frame=grid, slot=name, angle=np.floor(ang * 10) / 10, sure=ok.astype(int),
            cams=["".join(CAM_LETTER[c] for c in range(3) if w[c, i]) for i in range(n)], quarter=(quarter + turn) % 4,
            front_sure=(ok & (fp >= FRONT_SURE) & settled).astype(int), front_p=np.round(fp, 3)))[has])
        counts[name] = {"team": team, "looks": int(g.sum()), "with_heading": int(has.sum()), "sure": int((has & ok).sum()),
                        "of": n, "front_turn": turn, "front_settled": settled}
    cols = ["frame", "slot", "angle", "sure", "cams", "quarter", "front_sure", "front_p"]
    D = pd.concat(rows, ignore_index=True).sort_values(["frame", "slot"]) if rows else pd.DataFrame(columns=cols)
    rep = {"rule": "headings_v1", "step": step, "first_frame": f0, "weights": info["weights"],
           "sha256": info["sha256"], "fronts": fronts.get("version"), "looks": int(len(frame)),
           "looks_on_a_robot": int((slot >= 0).sum()), "robots": counts}
    if len(D):
        for name, e in evidence(match_id, D, {k: c["front_turn"] for k, c in counts.items()}).items():
            counts[name]["evidence"] = e
    if write:
        for name, text in ((CSV_FILE, D.to_csv(index=False)), (REPORT_FILE, json.dumps(rep, indent=1))):
            tmp = od / (name + ".tmp")
            tmp.write_text(text)
            os.replace(tmp, od / name)
        np.save(looks_path(match_id).with_name("slots.npy"), slot.astype(np.int8))      # which robot each look was
        tot = 6 * n or 1
        print(f"{match_id}: headings track, sure angle {sum(c['sure'] for c in counts.values()) / tot:.0%} of robot "
              f"time, {len(D)} rows", flush=True)
    return D, rep


# ------------------------------------------------------------------------------------------------ export
def export_fields(slots, od: Path) -> dict | None:
    """The "headings" key of frames.json (docs/headings.md): {"f0", "step", "robots": {slot: {"deg", "sure"}}}, or
    None when the match has no headings. A key of its own, not part of tracks: it has its own time grid, so the trim
    to the match window (match_window.slice_track cuts per-frame arrays) leaves it alone; it holds match time only."""
    p, r = od / CSV_FILE, od / REPORT_FILE
    if not p.exists() or not r.exists():
        return None
    rep, D = json.loads(r.read_text()), pd.read_csv(p, dtype={"cams": str}, keep_default_na=False)
    if not len(D):
        return None
    f0, step = int(rep["first_frame"]), int(rep["step"])
    n = (int(D.frame.max()) - f0) // step + 1
    out = {}
    for s in slots:
        g = D[D.slot == s]
        if not len(g):
            continue
        k = ((g.frame - f0) // step).to_numpy(int)
        deg, flag = np.full(n, -1), np.full(n, "-", object)
        deg[k] = np.rint(g.angle.to_numpy(float) + 90 * g.quarter.to_numpy(int)).astype(int) % 360
        flag[k] = np.where(g.sure == 1, np.where(g.front_sure == 1, "f", "a"), "u")
        out[s] = {"deg": [int(v) if v >= 0 else None for v in deg], "sure": "".join(flag)}
    return {"f0": f0, "step": step, "robots": out}


# ------------------------------------------------------------------------------------------------ command line
def run_extra(match_id: str) -> bool:
    """FRC_HEADINGS=1, inside the batch: before the export. Uses the looks the view pass made; when there are none (no
    alliance views, or older detections) it looks now, on FRC_DETECT_DEVICE or the CPU. False when the option is off.
    Missing weights are an error; any other failure is printed and the match goes on without headings."""
    if not enabled():
        return False
    from .config import out_dir

    require_weights()
    try:
        if not looks_current(match_id):
            c = os.environ.get("FRC_HEADINGS_CROPS")       # stored pictures, for a match whose video is gone
            look(match_id, crops=Path(c) if c and (Path(c) / f"{match_id}{CROPS_SUFFIX}").exists() else None)
        track(match_id)
    except Exception as e:  # noqa: BLE001 - an optional extra must not stop a match, nor leave an older result behind
        for f in (CSV_FILE, REPORT_FILE):
            (out_dir(match_id) / f).unlink(missing_ok=True)
        print(f"  headings: skipped ({type(e).__name__}: {e})", flush=True)
    return True


def run(match_id: str, looker=None, only: str | None = None, step: int = LOOK_STEP, crops: Path | None = None) -> None:
    if only in (None, "look"):
        look(match_id, looker, step, crops)
    if only in (None, "track"):
        track(match_id)


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="match id, or several separated by commas (one network)")
    ap.add_argument("--only", choices=["look", "track", "cut"], default=None,
                    help="cut: only store the pictures of every robot in --crops")
    ap.add_argument("--crops", type=Path, default=None, help="folder of stored pictures (read; written by --only cut)")
    ap.add_argument("--step", type=int, default=None, help=f"frames between looks (default {LOOK_STEP}; cut 3)")
    ap.add_argument("--device", default=None, help="cpu | cuda:0 | auto (default FRC_DETECT_DEVICE, else cpu)")
    a = ap.parse_args()
    ms, bad = [m for m in a.match.split(",") if m], 0
    if a.only == "cut" and a.crops is None:
        ap.error("--only cut needs --crops <folder>")
    looker = Looker(a.device) if a.only in (None, "look") else None
    for m in ms:
        try:
            if a.only == "cut":
                print(f"{m}: headings cut {save_crops(m, a.crops, a.step or 3)}", flush=True)
            else:
                run(m, looker, a.only, a.step or LOOK_STEP, a.crops)
        except Exception as e:      # one match never stops the others
            bad += 1
            print(f"{m}: headings failed: {type(e).__name__}: {e}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
