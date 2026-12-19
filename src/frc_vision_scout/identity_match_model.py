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
    x0f, y0f, s = square(b)
    x0, y0, si = int(round(x0f)), int(round(y0f)), int(round(s))
    canvas = np.full((si, si, 3), 110, np.uint8)
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(FW, x0 + si), min(FH, y0 + si)
    if ax1 > ax0 and ay1 > ay0:
        canvas[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = img[ay0:ay1, ax0:ax1]
    out = cv2.resize(canvas, (PX, PX), interpolation=cv2.INTER_AREA if si > PX else cv2.INTER_CUBIC)
    k = PX / si
    cb = [(b[0] - x0) * k, (b[1] - y0) * k, (b[2] - x0) * k, (b[3] - y0) * k]
    return out, cb, si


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


def jpeg(img):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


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


def pick_device(setting: str = "auto") -> str:
    """FRC_MATCHER_DEVICE: auto = cuda (NVIDIA or ROCm) when available, else cpu."""
    s = (setting or "auto").strip().lower()
    if s == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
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
        self.gate, self.thr = load_gate(files["gate"])
        self.tag = os.path.basename(os.path.normpath(files["run_dir"]))
        self.model_id = files["model_id"]
        self.load_s = round(time.time() - t, 2)

    @torch.no_grad()
    def emb(self, model, imgs, size, bs=256):
        out = []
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

    @torch.no_grad()
    def emb_batch(self, model, x):
        """emb() of one batch already made by batch_tensor (originals then flips): the same calls, the same result."""
        with _cudnn_scope():
            x = x.to(self.dev, non_blocking=True)
            with torch.autocast(self.dev, dtype=torch.bfloat16):
                e = model(x).float()
            e = torch.nn.functional.normalize(e, dim=1)
            n = len(x) // 2
            return torch.nn.functional.normalize(e[:n] + e[n:], dim=1).cpu()

    def sync(self):
        if self.dev == "cuda":
            torch.cuda.synchronize()


# ------------------------------------------------------------------ mat22.one_match, inputs as arguments
def one_match(M, m, tracks_path, det_path, events, od, rate=2.0):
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
    T["plan"] = time.time() - t
    BS = 256
    # Decode, cut and the CPU half of the embedding run in a reader thread while the GPU embeds the batch before.
    # The batches are emb()'s: the kept crops in row order, BS at a time, so every model call sees the same input as
    # before. Rows are in frame order (tracks.csv is), so decode order is row order; otherwise run one after another.
    in_order = all(rows[i]["frame"] <= rows[i + 1]["frame"] for i in range(len(rows) - 1))
    stats = {"decode": 0.0, "cut": 0.0, "prep": 0.0, "frames_decoded": 0}
    kept, q, stop, err = [], queue.Queue(maxsize=1), threading.Event(), []
    DONE = object()

    def put(item):
        while not stop.is_set():
            try:
                q.put(item, timeout=0.5)
                return True
            except queue.Full:
                pass
        return False

    def reader():
        try:
            buf, bidx = [], []

            def send():   # resized uint8 crops travel (a quarter of the float tensor's memory)
                t0 = time.time()
                us = batch_u8(buf, M.size)
                uf = us if M.size == 196 else batch_u8(buf, 196)
                stats["prep"] += time.time() - t0
                ok = put((list(bidx), us, uf))
                buf.clear()
                bidx.clear()
                return ok

            if frames:
                it = iter_frames_selected(m, fs, start=frames[0], stop=frames[-1] + 1)
                while not stop.is_set():
                    t0 = time.time()
                    try:
                        fi, fr = next(it)
                    except StopIteration:
                        break
                    stats["decode"] += time.time() - t0
                    stats["frames_decoded"] += 1
                    t0 = time.time()
                    img = fr[:FH]
                    for i in need[fi]:
                        r = rows[i]
                        b = r["box"]
                        crop, cb, si = cut(img, b)
                        buf.append(jpeg(crop))
                        bidx.append(i)
                        oth = others_of(b, r["slot"], trf.get(fi), dtf.get(fi))
                        r.update(box_px=max(b[2] - b[0], b[3] - b[1]), x0=b[0], y0=b[1], x1=b[2], y1=b[3],
                                 **geometry(b, oth))
                    stats["cut"] += time.time() - t0
                    if len(buf) >= BS and in_order:
                        while len(buf) > BS:   # a frame's crops may straddle a batch boundary
                            extra, extra_i = buf[BS:], bidx[BS:]
                            del buf[BS:], bidx[BS:]
                            if not send():
                                return
                            buf.extend(extra)
                            bidx.extend(extra_i)
                        if len(buf) == BS and not send():
                            return
            if not in_order and buf:   # emb()'s order: row order
                o = np.argsort(bidx, kind="stable")
                allb, alli = [buf[j] for j in o], [bidx[j] for j in o]
                buf.clear()
                bidx.clear()
                for k0 in range(0, len(allb), BS):
                    buf.extend(allb[k0:k0 + BS])
                    bidx.extend(alli[k0:k0 + BS])
                    if not send():
                        return
            while len(buf) > BS:
                extra, extra_i = buf[BS:], bidx[BS:]
                del buf[BS:], bidx[BS:]
                if not send():
                    return
                buf.extend(extra)
                bidx.extend(extra_i)
            if buf:
                send()
        except BaseException as ex:  # noqa: BLE001 - raised again by the caller
            err.append(ex)
        finally:
            put(DONE)

    th = threading.Thread(target=reader, daemon=True, name=f"matcher-reader-{m}")
    t_wall = time.time()
    th.start()
    e_parts, f_parts, t_m, t_f, t_prep = [], [], 0.0, 0.0, 0.0
    try:
        while True:
            item = q.get()
            if item is DONE:
                break
            bidx, us, uf = item
            kept.extend(bidx)
            t0 = time.time()
            xs = u8_tensor(us)
            xf = xs if uf is us else u8_tensor(uf)
            t_prep += time.time() - t0
            M.sync()
            t0 = time.time()
            e_parts.append(M.emb_batch(M.m, xs))
            M.sync()
            t_m += time.time() - t0
            t0 = time.time()
            f_parts.append(M.emb_batch(M.fz, xf))
            M.sync()
            t_f += time.time() - t0
    finally:
        stop.set()   # on an error here the reader stops at its next frame instead of waiting on a full queue
        th.join()
    if err:
        raise err[0]
    T["decode"], T["cut"], T["frames_decoded"] = stats["decode"], stats["cut"], stats["frames_decoded"]
    T["resize"], T["to_float"], T["pipe_wall"] = stats["prep"], t_prep, time.time() - t_wall
    rows = [rows[i] for i in kept]
    C = pd.DataFrame(rows).drop(columns=["box", "others"], errors="ignore")
    e = torch.cat(e_parts).numpy().astype(np.float32) if e_parts else np.zeros((0, 1), np.float32)
    fz = torch.cat(f_parts).numpy().astype(np.float32) if f_parts else np.zeros((0, 1), np.float32)
    T["embed"], T["gate_features"] = t_m, t_f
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
             torch=torch.__version__, hip=getattr(torch.version, "hip", None),
             cudnn_in_matcher=not bool(getattr(torch.version, "hip", None)))
    json.dump(T, open(f"{od}/timing.json", "w"), indent=1)
    return T
