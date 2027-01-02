"""The same-robot matcher pass (GPU part of "matcher first, reader as fallback"; identity_match.py has the rest).

Crops every detected slot box twice a second on the no-reads tracker pass (boxes of 8 px or more), embeds each crop
with the fine-tuned DINOv2-base matcher (196 px, flip-averaged, bfloat16), runs the "robot clearly in the box" gate
(frozen DINOv2 features -> PCA 64 + box geometry -> logistic regression) and cuts each slot's track into stretches at
box overlaps and long coasts. Writes, per match, in data/work/<match>/matcher/: crops.csv.gz, emb.npz,
stretch_frames.csv.gz, timing.json.

This is experiment 28's m28.py (data/work/exp28_matcher_first_20261214/scripts/), itself a verbatim copy of the
experiment 19/22 code, with the file locations turned into settings (identity_match.matcher_files):
  to_tensor, MEAN, STD                  exp19 lib19.py
  Backbone, Embedder, load_model        exp19 round3 lib_r3.py (load_model takes the run folder and checkpoint)
  Gate, geo, load_gate                  exp19 round3 gate_r3.py
  square, cut, iou_many, constants      exp19 build_crops.py
  others_of, geometry                   exp19 round2 build_r2.py
  jpeg, iou_rows, stretches, emb        exp19 round4 offline_r4.py
  one_match                             exp22 mat22.py (inputs as arguments)
One change from experiments 19/22, kept from experiment 28: cuDNN (MIOpen on an AMD card) is switched off only around
the matcher's own model calls and only on ROCm builds of torch, so detection in the same GPU process keeps MIOpen.
Imports torch: used only in the batch's GPU process.
"""
from __future__ import annotations

import contextlib
import json
import os
import queue
import threading
import time

import cv2
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F

from . import timing as TM

FPS = 30

# ------------------------------------------------------------------ lib19
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
INPUT = {"dino": 196}


def to_tensor(img_bgr, arm, size=None):
    size = size or INPUT[arm]
    if img_bgr.shape[0] != size:
        img_bgr = cv2.resize(img_bgr, (size, size), interpolation=cv2.INTER_AREA if img_bgr.shape[0] > size
                             else cv2.INTER_CUBIC)
    x = img_bgr[..., ::-1].astype(np.float32) / 255.0
    if arm == "dino":
        x = (x - MEAN) / STD
    return torch.from_numpy(np.ascontiguousarray(x.transpose(2, 0, 1)))


def batch_u8(imgs, size):
    """The crops and their mirror images resized as to_tensor resizes them: (2n, size, size, 3) BGR uint8, originals
    first (the same cv2.resize calls, so the same pixels)."""
    n = len(imgs)
    u8 = np.empty((2 * n, size, size, 3), np.uint8)
    for i, img in enumerate(imgs):
        fl = np.ascontiguousarray(img[:, ::-1])
        if img.shape[0] != size:
            interp = cv2.INTER_AREA if img.shape[0] > size else cv2.INTER_CUBIC
            u8[i] = cv2.resize(img, (size, size), interpolation=interp)
            u8[n + i] = cv2.resize(fl, (size, size), interpolation=interp)
        else:
            u8[i], u8[n + i] = img, fl
    return u8


def u8_tensor(u8):
    """to_tensor's float32 steps for a whole batch_u8 batch: equal to torch.cat([stack(to_tensor(x)),
    stack(to_tensor(mirrored x))]) bit for bit."""
    x = u8[..., ::-1].astype(np.float32)
    x /= 255.0   # in place: the same operations as to_tensor, without whole-batch temporaries
    x -= MEAN
    x /= STD
    return torch.from_numpy(np.ascontiguousarray(x.transpose(0, 3, 1, 2)))


def batch_tensor(imgs, size):
    return u8_tensor(batch_u8(imgs, size))


# ------------------------------------------------------------------ lib_r3
REPOS = {"base": "facebook/dinov2-base"}


class Backbone(nn.Module):
    def __init__(self, kind="base", freeze_blocks=6):
        super().__init__()
        os.environ["HF_HUB_OFFLINE"] = "1"   # the DINOv2 weights come from the Hugging Face cache (HF_HOME) only
        from transformers import AutoModel
        self.m = AutoModel.from_pretrained(REPOS[kind], torch_dtype=torch.float32)
        cfg = self.m.config
        self.nreg = int(getattr(cfg, "num_register_tokens", 0) or 0)
        self.out_dim = 2 * cfg.hidden_size
        for p in self.m.embeddings.parameters():
            p.requires_grad = False
        for blk in self.m.encoder.layer[:freeze_blocks]:
            for p in blk.parameters():
                p.requires_grad = False

    def forward(self, x):
        h = self.m(pixel_values=x).last_hidden_state
        return torch.cat([h[:, 0], h[:, 1 + self.nreg:].mean(1)], 1)


class Embedder(nn.Module):
    def __init__(self, kind="base", freeze_blocks=6, dim=256, head=True):
        super().__init__()
        self.backbone = Backbone(kind, freeze_blocks)
        self.head = nn.Sequential(nn.Linear(self.backbone.out_dim, dim), nn.BatchNorm1d(dim)) if head else None

    def forward(self, x):
        f = self.backbone(x)
        if self.head is not None:
            f = self.head(f)
        return F.normalize(f.float(), dim=1)


def load_model(run_dir, ckpt):
    """The fine-tuned matcher: run_dir holds the training config.json and the checkpoint file `ckpt`."""
    cfg = json.load(open(os.path.join(run_dir, "config.json")))
    model = Embedder(cfg["backbone"], cfg["freeze_blocks"])
    sd = torch.load(os.path.join(run_dir, ckpt), map_location="cpu")
    missing, unexpected = model.load_state_dict(sd["model"], strict=False)
    assert not unexpected, unexpected
    trainable = {k for k in sd["model"]}
    assert not [k for k in missing if k in trainable]
    return model, cfg, ckpt


# ------------------------------------------------------------------ gate_r3
class Gate:
    """PCA(64) of frozen DINOv2 features + geometry -> logistic regression (numpy, L2)."""

    def __init__(self, k=64):
        self.k = k

    def _x(self, F_, G):
        Z = (F_ - self.mu) @ self.P
        X = np.column_stack([Z, G])
        return (X - self.xm) / self.xs

    def prob(self, F_, G):
        return 1 / (1 + np.exp(-(self._x(F_, G) @ self.w + self.b)))


def geo(df):
    return np.column_stack([np.log(df.box_px.astype(float).clip(lower=8)), df.cover.fillna(0).astype(float),
                            df.edge.fillna(False).astype(float), df.crowd_share.fillna(0).astype(float),
                            df.crowded.fillna(False).astype(float)])


def load_gate(path):
    z = np.load(path)
    g = Gate()
    g.mu, g.P, g.xm, g.xs, g.w, g.b = z["mu"], z["P"], z["xm"], z["xs"], z["w"], float(z["b"])
    return g, float(z["thr"])


# ------------------------------------------------------------------ build_crops
PX = 192
SIDE_K, SIDE_MIN, FW, FH = 1.8, 90, 1920, 540
CROWD_SHARE, DET_CONF = 0.35, 0.3


def square(b):
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    s = max(SIDE_K * max(b[2] - b[0], b[3] - b[1]), SIDE_MIN)
    return cx - s / 2, cy - s / 2, s


def cut(img, b):
    c, cb = cut_square(img, b)
    return shrink(c), cb, len(c)


def cut_square(img, b):
    """The square around the box as it is in the picture (a copy, grey where the picture ends), and the box in the shrunk one."""
    x0f, y0f, s = square(b)
    x0, y0, si = int(round(x0f)), int(round(y0f)), int(round(s))
    canvas = np.full((si, si, 3), 110, np.uint8)
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(FW, x0 + si), min(FH, y0 + si)
    if ax1 > ax0 and ay1 > ay0:
        canvas[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = img[ay0:ay1, ax0:ax1]
    k = PX / si
    return canvas, [(b[0] - x0) * k, (b[1] - y0) * k, (b[2] - x0) * k, (b[3] - y0) * k]


def shrink(canvas):
    return cv2.resize(canvas, (PX, PX), interpolation=cv2.INTER_AREA if len(canvas) > PX else cv2.INTER_CUBIC)


def iou_many(a, b):
    ix = np.maximum(0, np.minimum(a[:, 2], b[2]) - np.maximum(a[:, 0], b[0]))
    iy = np.maximum(0, np.minimum(a[:, 3], b[3]) - np.maximum(a[:, 1], b[1]))
    i = ix * iy
    u = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / np.maximum(u, 1e-6)


# ------------------------------------------------------------------ build_r2
EDGE = 4


def others_of(b, slot, g, d):
    oth = []
    if isinstance(g, tuple):   # one_match's (slots, boxes) of the frame: the same boxes in the same order
        oth += [x for s_, x in zip(g[0], g[1]) if s_ != slot]
    elif g is not None:
        oth += [x for x in g[g.slot != slot][["x0", "y0", "x1", "y1"]].to_numpy(float)]
    bb = np.array(b, float)
    if d is not None and len(d):
        for x in d[iou_many(d, bb) < 0.4]:
            if not oth or iou_many(np.array(oth), x).max() < 0.6:
                oth.append(x)
    return oth


def geometry(b, oth):
    x0f, y0f, s = square(b)
    si = int(round(s))
    x0, y0 = int(round(x0f)), int(round(y0f))
    k = PX / si
    sq = (x0f, y0f, x0f + s, y0f + s)
    sh, cov, ob = 0.0, 0.0, []
    ta = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
    for o in oth:
        ix = max(0, min(o[2], sq[2]) - max(o[0], sq[0]))
        iy = max(0, min(o[3], sq[3]) - max(o[1], sq[1]))
        if ix * iy <= 0:
            continue
        sh = max(sh, ix * iy / max(1e-6, (o[2] - o[0]) * (o[3] - o[1])))
        jx = max(0, min(o[2], b[2]) - max(o[0], b[0]))
        jy = max(0, min(o[3], b[3]) - max(o[1], b[1]))
        cov = max(cov, jx * jy / ta)
        ob.append([round((o[0] - x0) * k, 1), round((o[1] - y0) * k, 1), round((o[2] - x0) * k, 1),
                   round((o[3] - y0) * k, 1)])
    edge = bool(b[0] < EDGE or b[1] < EDGE or b[2] > FW - EDGE or b[3] > FH - EDGE)
    return dict(crowd_share=round(sh, 3), crowded=bool(sh >= CROWD_SHARE), cover=round(cov, 3), edge=edge,
                others=json.dumps(ob))


# ------------------------------------------------------------------ offline_r4
COAST_BREAK, IOU_BREAK = 15, 0.05


def encoded(img):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1]


def jpeg(img):
    """The picture after a trip through a JPEG; one kept by the detector's pass (kept_crops.Looks) has the first half behind it."""
    return cv2.imdecode(img if img.ndim < 3 else encoded(img), cv2.IMREAD_COLOR)


def iou_rows(a, b):
    ix = np.clip(np.minimum(a[:, 2], b[:, 2]) - np.maximum(a[:, 0], b[:, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, 3], b[:, 3]) - np.maximum(a[:, 1], b[:, 1]), 0, None)
    i = ix * iy
    ua = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - i
    return np.where(ua > 0, i / np.maximum(ua, 1e-9), 0)


def stretches(tr, m0, m1):
    """Per slot: stretch id per frame (-1 at break frames)."""
    out = {}
    for s, g in tr.groupby("slot"):
        g = g[g.frame.between(m0, m1)].sort_values("frame")
        fr = g.frame.to_numpy()
        co = (g.status != "detected").to_numpy() | g.x0.isna().to_numpy()
        brk = np.zeros(len(g), bool)
        i = 0
        while i < len(g):
            if co[i]:
                j = i
                while j < len(g) and co[j]:
                    j += 1
                if j - i >= COAST_BREAK:
                    brk[i:j] = True
                i = j
            else:
                i += 1
        oth = tr[(tr.slot.str[0] == s[0]) & (tr.slot != s) & tr.x0.notna()]
        me = g[g.x0.notna()][["frame", "x0", "y0", "x1", "y1"]]
        j = me.merge(oth[["frame", "x0", "y0", "x1", "y1"]], on="frame", suffixes=("", "_o"))
        if len(j):
            io = iou_rows(j[["x0", "y0", "x1", "y1"]].to_numpy(float), j[["x0_o", "y0_o", "x1_o", "y1_o"]].to_numpy(float))
            brk |= np.isin(fr, j.frame[io >= IOU_BREAK].to_numpy())
        sid = np.full(len(g), -1)
        k = -1
        prev = True
        for i in range(len(g)):
            if brk[i]:
                prev = True
                continue
            if prev:
                k += 1
            sid[i] = k
            prev = False
        out[s] = pd.Series(sid, index=fr)
    return out


def _cudnn_scope():
    """MIOpen off around the matcher's calls on ROCm only (as experiments 19/22 ran it); a no-op on NVIDIA."""
    if getattr(torch.version, "hip", None):
        return torch.backends.cudnn.flags(enabled=False)
    return contextlib.nullcontext()


MPS_BATCH = 32      # crops, 64 pictures with their mirror images: a Mac shares its memory between the graphics and everything else


def pick_device(setting: str = "auto") -> str:
    """Auto prefers CUDA, then MPS, else CPU."""
    s = (setting or "auto").strip().lower()
    if s == "auto":
        return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    return s


class Models:
    """The fine-tuned matcher, the frozen DINOv2 for the gate, and the gate; loaded once per GPU process.
    files: identity_match.matcher_files() (run_dir, ckpt, gate, model_id)."""

    def __init__(self, files: dict, device: str = "auto"):
        t = time.time()
        self.dev = pick_device(device)
        with _cudnn_scope():
            self.m, cfg, self.ckpt = load_model(files["run_dir"], files["ckpt"])
            self.size = int(cfg.get("size") or 196)
            self.m = self.m.to(self.dev).eval()
            self.fz = Embedder("base", 12, head=False).to(self.dev).eval()
        self.shared_blocks = self._detect_shared_blocks()
        self.gate, self.thr = load_gate(files["gate"])
        self.tag = os.path.basename(os.path.normpath(files["run_dir"]))
        self.model_id = files["model_id"]
        if self.dev == "mps":
            from .identity_match import neural_requested

            if neural_requested(self.dev):
                from .identity_neural import Network

                self.neural = (Network("matcher", self.m, self.size), Network("gate", self.fz, 196))
        self.load_s = round(time.time() - t, 2)

    def _detect_shared_blocks(self) -> int:
        """Count leading DINOv2 encoder blocks whose weights (along with embeddings) are bitwise identical between
        self.m and self.fz when both run at 196 px. Verified with torch.equal at load time so shared-prefix execution
        is guaranteed bit-for-bit identical to running both backbones independently."""
        if self.size != 196 or not (hasattr(self.m, "backbone") and hasattr(self.fz, "backbone")):
            return 0
        bm = getattr(self.m.backbone, "m", None)
        bf = getattr(self.fz.backbone, "m", None)
        if bm is None or bf is None or not (hasattr(bm, "embeddings") and hasattr(bm, "encoder")):
            return 0
        if not all(torch.equal(p1, p2) for p1, p2 in zip(bm.embeddings.parameters(), bf.embeddings.parameters())):
            return 0
        k = 0
        for b1, b2 in zip(bm.encoder.layer, bf.encoder.layer):
            if all(torch.equal(p1, p2) for p1, p2 in zip(b1.parameters(), b2.parameters())):
                k += 1
            else:
                break
        return k

    @torch.inference_mode()
    def emb(self, model, imgs, size, bs=256):
        out, bs = [], min(bs, MPS_BATCH) if self.dev == "mps" else bs
        with _cudnn_scope():
            for i in range(0, len(imgs), bs):
                a = torch.stack([to_tensor(x, "dino", size) for x in imgs[i:i + bs]])
                b = torch.stack([to_tensor(np.ascontiguousarray(x[:, ::-1]), "dino", size) for x in imgs[i:i + bs]])
                x = torch.cat([a, b]).to(self.dev, non_blocking=True)
                with torch.autocast(self.dev, dtype=torch.bfloat16):
                    e = model(x).float()
                e = torch.nn.functional.normalize(e, dim=1)
                n = len(a)
                out.append(torch.nn.functional.normalize(e[:n] + e[n:], dim=1).cpu())
        return torch.cat(out).numpy().astype(np.float32) if out else np.zeros((0, 1), np.float32)

    @torch.inference_mode()
    def emb_batch(self, model, x):
        """emb() of one batch already made by batch_tensor (originals then flips): the same calls, the same result."""
        with _cudnn_scope():
            x = x.to(self.dev, non_blocking=True)
            with torch.autocast(self.dev, dtype=torch.bfloat16):
                e = model(x).float()
            e = torch.nn.functional.normalize(e, dim=1)
            n = len(x) // 2
            return torch.nn.functional.normalize(e[:n] + e[n:], dim=1).cpu()

    @torch.inference_mode()
    def emb_both_batch(self, xs, xf):
        """Embed one batch with both self.m (matcher) and self.fz (frozen gate backbone).
        Core ML checks and retries each network separately. In PyTorch when xf is xs and self.shared_blocks > 0
        (verified bitwise-identical embeddings + leading encoder blocks),
        runs the frozen prefix once and branches into each model's remaining blocks: bit-for-bit identical to calling
        emb_batch(self.m, xs) and emb_batch(self.fz, xf)."""
        if getattr(self, "neural", None):
            matcher, gate = self.neural
            return matcher.run(xs, self.emb_batch), gate.run(xf, self.emb_batch)
        sb = getattr(self, "shared_blocks", 0)
        if xf is not xs or sb <= 0:
            return self.emb_batch(self.m, xs), self.emb_batch(self.fz, xf)
        bm = self.m.backbone.m
        bf = self.fz.backbone.m
        nreg_m = self.m.backbone.nreg
        nreg_f = self.fz.backbone.nreg
        with _cudnn_scope():
            x = xs.to(self.dev, non_blocking=True)
            n = len(x) // 2
            with torch.autocast(self.dev, dtype=torch.bfloat16):
                h = bm.embeddings(x)
                for blk in bm.encoder.layer[:sb]:
                    h = blk(h)
                    if isinstance(h, tuple):
                        h = h[0]
                hm = h
                for blk in bm.encoder.layer[sb:]:
                    hm = blk(hm)
                    if isinstance(hm, tuple):
                        hm = hm[0]
                hm = bm.layernorm(hm)
                fm = torch.cat([hm[:, 0], hm[:, 1 + nreg_m:].mean(1)], 1)
                if self.m.head is not None:
                    fm = self.m.head(fm)
                e = F.normalize(fm.float(), dim=1)

                hf = h
                for blk in bf.encoder.layer[sb:]:
                    hf = blk(hf)
                    if isinstance(hf, tuple):
                        hf = hf[0]
                hf = bf.layernorm(hf)
                ff = torch.cat([hf[:, 0], hf[:, 1 + nreg_f:].mean(1)], 1)
                f = F.normalize(ff.float(), dim=1)
            e = F.normalize(e, dim=1)
            f = F.normalize(f, dim=1)
            return (F.normalize(e[:n] + e[n:], dim=1).cpu(),
                    F.normalize(f[:n] + f[n:], dim=1).cpu())

    def sync(self):
        if self.dev == "cuda":
            torch.cuda.synchronize()


def all_there(m: str, got: int, want: int) -> None:
    """The boxes were found in these frames, so a picture that does not come means that the video could not be read to its end."""
    if got != want:
        raise RuntimeError(f"{m}: the matcher got {got} of {want} pictures: the video gave out")


# ------------------------------------------------------------------ mat22.one_match, inputs as arguments
def cut_match(m, tracks_path, det_path, events, rate=2.0):
    """The crop half of one_match: crops of every detected slot box every 1/rate s on the given tracks, with their
    geometry. Returns (C without p_gate/gate_pass/stretch, list of crop images, tracks, timing dict)."""
    from .video import iter_frames_selected

    T = {}
    t = time.time()
    m0, m1 = int(events[0]), int(events[1])
    tr = pd.read_csv(tracks_path, low_memory=False)
    tr = tr[tr.slot.notna()].copy()
    dt = pd.read_csv(det_path)
    T["load"] = time.time() - t
    t = time.time()
    det = tr[(tr.status == "detected") & tr.x0.notna() & tr.frame.between(m0, m1)]
    step = int(round(FPS / rate))
    want = det[(det.frame - m0) % step == 0]
    want = want[np.maximum(want.x1 - want.x0, want.y1 - want.y0) >= 8]
    rows = [dict(kind="q", slot=r.slot, frame=int(r.frame), box=(r.x0, r.y0, r.x1, r.y1)) for r in want.itertuples()]
    need = {}
    for i, r in enumerate(rows):
        need.setdefault(r["frame"], []).append(i)
    frames = sorted(need)
    fs = set(frames)
    dw = det[det.frame.isin(fs)]
    trf = {f: (tuple(g.slot), g[["x0", "y0", "x1", "y1"]].to_numpy(float)) for f, g in dw.groupby("frame")}
    dd = dt[(dt.conf >= DET_CONF) & dt.frame.isin(fs)]
    dtf = {f: g[["x0", "y0", "x1", "y1"]].to_numpy(float) for f, g in dd.groupby("frame")}
    T["plan"] = time.time() - t
    t_dec = t_cut = 0.0
    imgs = [None] * len(rows)
    n_dec = 0
    if frames:
        it = iter_frames_selected(m, fs, start=frames[0], stop=frames[-1] + 1)
        while True:
            t0 = time.time()
            try:
                fi, fr = next(it)
            except StopIteration:
                break
            t_dec += time.time() - t0
            n_dec += 1
            t0 = time.time()
            img = fr[:FH]
            for i in need[fi]:
                r = rows[i]
                b = r["box"]
                crop, cb, si = cut(img, b)
                imgs[i] = jpeg(crop)
                oth = others_of(b, r["slot"], trf.get(fi), dtf.get(fi))
                r.update(box_px=max(b[2] - b[0], b[3] - b[1]), x0=b[0], y0=b[1], x1=b[2], y1=b[3], **geometry(b, oth))
            t_cut += time.time() - t0
    T["decode"], T["cut"], T["frames_decoded"] = t_dec, t_cut, n_dec
    all_there(m, sum(x is not None for x in imgs), len(rows))
    C = pd.DataFrame(rows).drop(columns=["box", "others"], errors="ignore")
    return C, imgs, tr, T


def gate_match(M, C, imgs, T):
    """The robot-in-box gate on the crops (frozen DINOv2 features + geometry); adds p_gate, gate_pass to C."""
    t = time.time()
    fz = M.emb(M.fz, imgs, 196)
    M.sync()
    T["gate_features"] = time.time() - t
    t = time.time()
    C["p_gate"] = M.gate.prob(fz, geo(C)) if len(C) else []
    C["gate_pass"] = C.p_gate >= M.thr
    T["gate"] = time.time() - t
    return C


@TM.part("choosing the pictures")
def one_match(M, m, tracks_path, det_path, events, od, rate=2.0, *, batch_size=256):
    """Crops of every detected slot box every 1/rate s on the given tracks, matcher embedding, gate, stretches.
    events = (match_start, match_end). Writes od/crops.csv.gz, emb.npz, stretch_frames.csv.gz, timing.json."""
    from .video import iter_frames_selected

    T = {}
    t = time.time()
    os.makedirs(od, exist_ok=True)
    m0, m1 = int(events[0]), int(events[1])
    tr = pd.read_csv(tracks_path, low_memory=False)
    tr = tr[tr.slot.notna()].copy()
    dt = pd.read_csv(det_path)
    T["load"] = time.time() - t
    t = time.time()
    det = tr[(tr.status == "detected") & tr.x0.notna() & tr.frame.between(m0, m1)]
    step = int(round(FPS / rate))
    want = det[(det.frame - m0) % step == 0]
    want = want[np.maximum(want.x1 - want.x0, want.y1 - want.y0) >= 8]
    rows = [dict(kind="q", slot=r.slot, frame=int(r.frame), box=(r.x0, r.y0, r.x1, r.y1)) for r in want.itertuples()]
    need = {}
    for i, r in enumerate(rows):
        need.setdefault(r["frame"], []).append(i)
    frames = sorted(need)
    fs = set(frames)   # the other boxes of a crop are only ever looked up on the cropped frames
    dw = det[det.frame.isin(fs)]
    trf = {f: (tuple(g.slot), g[["x0", "y0", "x1", "y1"]].to_numpy(float)) for f, g in dw.groupby("frame")}
    dd = dt[(dt.conf >= DET_CONF) & dt.frame.isin(fs)]
    dtf = {f: g[["x0", "y0", "x1", "y1"]].to_numpy(float) for f, g in dd.groupby("frame")}
    from . import kept_crops

    looks = kept_crops.take_looks(m, m0, m1, rate, rows)      # left by the detector's pass (FRC_KEEP_CROPS); None: from the video
    T["plan"] = time.time() - t
    BS = min(batch_size, MPS_BATCH) if M.dev == "mps" else batch_size      # original crops. The network also sees their mirror images.
    if getattr(M, "neural", None):
        BS = min(BS, 16)  # keep the batch small enough to redo on MPS
        T["neural_matcher"] = {net.name: net.start(m) for net in M.neural}
    if BS < 1:
        raise ValueError("batch_size must be positive")
    # 3-stage pipeline:
    #   1. reader thread: iter_frames_selected + cut + geometry (keeps video decode uninterrupted)
    #   2. prep thread:   jpeg + batch_u8 + u8_tensor (keeps ~2.4 s of CPU work off both decode and GPU)
    #   3. main thread:   emb_both_batch (shared DINOv2 frozen prefix when verified bitwise equal)
    # Batches are the kept crops in row order, BS at a time, so every model call sees the exact same input as before.
    in_order = all(rows[i]["frame"] <= rows[i + 1]["frame"] for i in range(len(rows) - 1))
    stats = {"decode": 0.0, "cut": 0.0, "prep": 0.0, "to_float": 0.0, "frames_decoded": 0}
    kept, stop, err = [], threading.Event(), []
    q_raw: queue.Queue = queue.Queue(maxsize=1)
    q_ready: queue.Queue = queue.Queue(maxsize=1)
    DONE = object()

    def put_q(q_, item):
        while not stop.is_set():
            try:
                q_.put(item, timeout=0.2)
                return True
            except queue.Full:
                pass
        return False

    def reader():
        try:
            buf, bidx = [], []

            def send_raw():
                ok = put_q(q_raw, (list(bidx), list(buf)))
                buf.clear()
                bidx.clear()
                return ok

            if frames:
                it = iter_frames_selected(m, fs, start=frames[0], stop=frames[-1] + 1) if looks is None else ((f, None) for f in frames)
                while not stop.is_set():
                    t0 = time.time()
                    try:
                        fi, fr = next(it)
                    except StopIteration:
                        break
                    stats["decode"] += time.time() - t0
                    stats["frames_decoded"] += looks is None
                    t0 = time.time()
                    for i in need[fi]:
                        r = rows[i]
                        b = r["box"]
                        buf.append(cut(fr[:FH], b)[0] if looks is None else looks[i])
                        bidx.append(i)
                        oth = others_of(b, r["slot"], trf.get(fi), dtf.get(fi))
                        r.update(box_px=max(b[2] - b[0], b[3] - b[1]), x0=b[0], y0=b[1], x1=b[2], y1=b[3],
                                 **geometry(b, oth))
                    stats["cut"] += time.time() - t0
                    if len(buf) >= BS and in_order:
                        while len(buf) > BS:   # a frame's crops may straddle a batch boundary
                            extra, extra_i = buf[BS:], bidx[BS:]
                            del buf[BS:], bidx[BS:]
                            if not send_raw():
                                return
                            buf.extend(extra)
                            bidx.extend(extra_i)
                        if len(buf) == BS and not send_raw():
                            return
            if not in_order and buf:   # emb()'s order: row order
                o = np.argsort(bidx, kind="stable")
                allb, alli = [buf[j] for j in o], [bidx[j] for j in o]
                buf.clear()
                bidx.clear()
                for k0 in range(0, len(allb), BS):
                    buf.extend(allb[k0:k0 + BS])
                    bidx.extend(alli[k0:k0 + BS])
                    if not send_raw():
                        return
            while len(buf) > BS:
                extra, extra_i = buf[BS:], bidx[BS:]
                del buf[BS:], bidx[BS:]
                if not send_raw():
                    return
                buf.extend(extra)
                bidx.extend(extra_i)
            if buf:
                send_raw()
        except BaseException as ex:  # noqa: BLE001 - raised again by the caller
            err.append(ex)
            stop.set()
        finally:
            while True:
                try:
                    q_raw.put(DONE, timeout=0.2)
                    break
                except queue.Full:
                    if stop.is_set():
                        break

    def prep():
        try:
            while not stop.is_set():
                try:
                    item = q_raw.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item is DONE:
                    break
                bidx, crops_b = item
                t0 = time.time()
                jpegs = [jpeg(c) for c in crops_b]
                us = batch_u8(jpegs, M.size)
                uf = us if M.size == 196 else batch_u8(jpegs, 196)
                stats["prep"] += time.time() - t0
                t0 = time.time()
                xs = u8_tensor(us)
                xf = xs if uf is us else u8_tensor(uf)
                stats["to_float"] += time.time() - t0
                if not put_q(q_ready, (bidx, xs, xf)):
                    break
        except BaseException as ex:  # noqa: BLE001 - raised again by the caller
            err.append(ex)
            stop.set()
        finally:
            while True:
                try:
                    q_ready.put(DONE, timeout=0.2)
                    break
                except queue.Full:
                    if stop.is_set():
                        break

    th_r = threading.Thread(target=reader, daemon=True, name=f"matcher-reader-{m}")
    th_p = threading.Thread(target=prep, daemon=True, name=f"matcher-prep-{m}")
    t_wall = time.time()
    TM.mark("waiting for pictures")
    th_r.start()
    th_p.start()
    e_parts, f_parts, t_gpu = [], [], 0.0
    try:
        while True:
            try:
                item = q_ready.get(timeout=0.2)
            except queue.Empty:
                if stop.is_set():
                    break
                continue
            if item is DONE:
                break
            bidx, xs, xf = item
            kept.extend(bidx)
            t0 = time.time()
            eb, fb = M.emb_both_batch(xs, xf)
            e_parts.append(eb)
            f_parts.append(fb)
            t_gpu += time.time() - t0
    finally:
        stop.set()   # on an error here both threads stop promptly instead of blocking on a full queue
        for q_ in (q_raw, q_ready):
            while True:
                try:
                    q_.get_nowait()
                except queue.Empty:
                    break
        th_r.join()
        th_p.join()
    if err:
        raise err[0]
    TM.add("network", t_gpu)
    for name, k in (("reading the video", "decode"), ("cutting pictures", "cut"), ("resizing", "prep"), ("filling batches", "to_float")):      # in the two threads
        TM.beside(name, stats[k])
    TM.mark("judging and writing the numbers")
    T["decode"], T["cut"], T["frames_decoded"] = stats["decode"], stats["cut"], stats["frames_decoded"]
    T["resize"], T["to_float"], T["pipe_wall"] = stats["prep"], stats["to_float"], time.time() - t_wall
    all_there(m, len(kept), len(rows))
    rows = [rows[i] for i in kept]
    C = pd.DataFrame(rows).drop(columns=["box", "others"], errors="ignore")
    e = torch.cat(e_parts).numpy().astype(np.float32) if e_parts else np.zeros((0, 1), np.float32)
    fz = torch.cat(f_parts).numpy().astype(np.float32) if f_parts else np.zeros((0, 1), np.float32)
    T["embed"], T["gate_features"] = t_gpu, 0.0
    t = time.time()
    C["p_gate"] = M.gate.prob(fz, geo(C)) if len(C) else []
    C["gate_pass"] = C.p_gate >= M.thr
    T["gate"] = time.time() - t
    t = time.time()
    st = stretches(tr, m0, m1)
    C["stretch"] = [int(st[s].get(f, -1)) if s in st else -1 for s, f in zip(C.slot, C.frame)]
    T["stretches"] = time.time() - t
    C.to_csv(f"{od}/crops.csv.gz", index=False)
    np.savez_compressed(f"{od}/emb.npz", e=e.astype(np.float16))
    pd.concat([pd.DataFrame(dict(slot=s, frame=v.index, stretch=v.values)) for s, v in st.items()]).to_csv(
        f"{od}/stretch_frames.csv.gz", index=False)
    T = {k_: (round(v, 3) if isinstance(v, float) else v) for k_, v in T.items()}
    T.update(match=m, rate=rate, n_q=len(C), match_s=round((m1 - m0) / FPS, 1), ckpt=M.ckpt, model=M.tag,
             model_id=M.model_id, gpu=torch.cuda.get_device_name(0) if M.dev == "cuda" else M.dev,
             torch=str(torch.__version__), hip=getattr(torch.version, "hip", None),
             cudnn_in_matcher=not bool(getattr(torch.version, "hip", None)))
    json.dump(T, open(f"{od}/timing.json", "w"), indent=1)
    return T


# ------------------------------------------------------------------ experiment 56: base library and store seeding
class Embedders:
    """One or more fine-tuned matchers (each with its files from identity_match.matcher_files-style dicts) sharing one
    frozen DINOv2 for the gate. models[i] is a Models-like object with .m, .size, .model_id."""

    def __init__(self, files_list: list[dict], device: str = "auto"):
        self.models = [Models(f, device) for f in files_list[:1]]
        for f in files_list[1:]:
            x = Models.__new__(Models)
            x.dev = self.models[0].dev
            with _cudnn_scope():
                x.m, cfg, x.ckpt = load_model(f["run_dir"], f["ckpt"])
                x.size = int(cfg.get("size") or 196)
                x.m = x.m.to(x.dev).eval()
            x.fz, x.gate, x.thr = self.models[0].fz, self.models[0].gate, self.models[0].thr
            x.shared_blocks = x._detect_shared_blocks()
            x.tag = os.path.basename(os.path.normpath(f["run_dir"]))
            x.model_id = f["model_id"]
            self.models.append(x)


def library_photos(lib_dir) -> pd.DataFrame:
    """Approved photos of the site's published robot photo library export (data/dashboard/library: <event>.json with
    teams -> photos; the image files beside them), one row each: file, team, event, match, alliance, path."""
    from pathlib import Path

    rows = []
    for p in sorted(Path(lib_dir).glob("*.json")):
        if p.name == "index.json":
            continue
        d = json.loads(p.read_text())
        for t in d.get("teams", []):
            for ph in t.get("photos", []):
                if ph.get("status") != "approved":
                    continue
                rows.append(dict(file=ph["file"], team=int(t["team"]), event=d["event"], match=ph["match"],
                                 alliance=ph.get("bumper"), path=str(Path(lib_dir) / ph["img"])))
    return pd.DataFrame(rows)


def embed_library(M, lib_dir, out_dir) -> dict:
    """`library embed`: the published photo library embedded with one matcher -> out_dir/library.csv + library.npz
    (the FRC_MATCHER_BASE_LIBRARY layout). Each photo is resized to 192 px as experiment 19 resized its library crops
    (area when shrinking, bicubic when enlarging), then embedded image + mirror averaged as the matcher pass does."""
    t = time.time()
    G = library_photos(lib_dir)
    imgs = []
    for p in G.path:
        img = cv2.imread(p)
        if img is None:
            raise FileNotFoundError(p)
        n = img.shape[0]
        imgs.append(cv2.resize(img, (PX, PX), interpolation=cv2.INTER_AREA if n > PX else cv2.INTER_CUBIC))
    e = M.emb(M.m, imgs, M.size)
    os.makedirs(out_dir, exist_ok=True)
    G[["file", "team", "event", "match", "alliance"]].to_csv(f"{out_dir}/library.csv", index=False)
    np.savez_compressed(f"{out_dir}/library.npz", e=e.astype(np.float16))
    return {"photos": len(G), "teams": int(G.team.nunique()), "events": sorted(G.event.unique()),
            "model_id": M.model_id, "seconds": round(time.time() - t, 1)}


def _files_for(run_dir, ckpt, gate, base="-"):
    """matcher_files()'s dict for an explicit model (the batch reads the same from the environment)."""
    from pathlib import Path

    from .identity_match import _sha_file

    rd = Path(run_dir)
    sha = _sha_file(rd / ckpt, 12)
    return {"run_dir": str(rd), "ckpt": ckpt, "gate": gate, "base_library": base,
            "model_id": f"{rd.name}__{Path(ckpt).stem}__{sha}", "ckpt_sha": sha}


def main(argv=None):
    """python -m frc_vision_scout.identity_match_model library-embed --model RUN:CKPT --gate G --library DIR --out DIR
       python -m frc_vision_scout.identity_match_model seed --event EV --stored DIR --store-root DIR
                 --model RUN:CKPT [--model ...] --gate G MATCH [MATCH ...]
    seed: for each match (stored reader outputs in DIR/<match>: tracks.csv, identities.json, auto_reads.json,
    detections.csv, overlay_summary.json, match.json; read only), crop it on the stored tracks, embed with every
    model, and write its store record (identity_library.seed_from_reads) into <store-root>/<event>/<model id>/.
    Set FRC_OUT_DIR=DIR and FRC_NAS_DIR for the video."""
    import argparse
    from pathlib import Path

    from . import identity_library as IL

    ap = argparse.ArgumentParser(prog="identity_match_model")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("library-embed")
    a2 = sub.add_parser("seed")
    for a_ in (a1, a2):
        a_.add_argument("--model", action="append", required=True, help="run folder:checkpoint")
        a_.add_argument("--gate", required=True)
        a_.add_argument("--device", default="auto")
    a1.add_argument("--library", required=True)
    a1.add_argument("--out", required=True, help="output folder; with several models, one sub-folder per model id")
    a2.add_argument("--event", required=True)
    a2.add_argument("--stored", required=True)
    a2.add_argument("--store-root", required=True)
    a2.add_argument("--rate", type=float, default=2.0)
    a2.add_argument("--per-match", type=int, default=10)
    a2.add_argument("matches", nargs="+")
    a = ap.parse_args(argv)
    files = [_files_for(*x.split(":", 1), a.gate) for x in a.model]
    E = Embedders(files, a.device)
    if a.cmd == "library-embed":
        for M in E.models:
            od = a.out if len(E.models) == 1 else f"{a.out}/{M.model_id}"
            print(json.dumps(embed_library(M, a.library, od)), flush=True)
        return 0
    M0 = E.models[0]
    for m in a.matches:
        t = time.time()
        od = Path(a.stored) / m
        ev = json.loads((od / "overlay_summary.json").read_text())["events"]
        C, imgs, tr, T = cut_match(m, od / "tracks.csv", od / "detections.csv",
                                   (ev["match_start"], ev["match_end"]), a.rate)
        C = gate_match(M0, C, imgs, T)
        out = {"match": m, "crops": len(C), "cut_s": round(T["decode"] + T["cut"], 1)}
        for M in E.models:
            e = M.emb(M.m, imgs, M.size).astype(np.float16)
            st = IL.Store(a.event, M.model_id, Path(a.store_root))
            r = IL.seed_from_reads(m, st, C, e, od, a.per_match, extra={"seed_tracks": "stored final tracks"})
            out[M.tag] = r["photos"]
        out["s"] = round(time.time() - t, 1)
        print(json.dumps(out), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
