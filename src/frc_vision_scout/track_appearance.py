"""Appearance features and image crops for the robot tracker (see track.py).

Appearance feature of a detection: a colour histogram of the part of the box ABOVE the bumper band
(robot body, mechanisms), with the yellow game pieces (FUEL) and the grey carpet masked out:
18 hue bins weighted by saturation for coloured pixels + 6 value bins for unsaturated pixels,
L1-normalised. Compared with the Hellinger distance. Computed once in a single sequential decode
pass (no video kept in memory) and cached in data/work/<match>/track/appearance.npz.
"""
from __future__ import annotations

import os

import cv2
import numpy as np
import pandas as pd

from .config import out_dir, video_path, work_dir
from . import config as cfg
from .detect import load_detections
from .video import iter_frames, iter_frames_selected

APP_CONF = 0.15
APP_STEP = 2


FEATURE_VERSION = 2


def _hsv(c):
    return cv2.cvtColor(c, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float32)


def crop_parts(frame: np.ndarray, x0, y0, x1, y1) -> tuple[np.ndarray, np.ndarray] | None:
    """The two parts of the picture crop_feature looks at (views into the frame), or None for a box without a feature."""
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    w, h = x1 - x0, y1 - y0
    if w < 12 or h < 12:
        return None
    xa, xb, ym = max(0, x0 + int(0.1 * w)), x1 - int(0.1 * w), y0 + int(0.62 * h)
    up, lo = frame[max(0, y0):ym, xa:xb], frame[max(0, ym):y1, xa:xb]
    return (up, lo) if up.size and lo.size else None


def crop_feature(frame: np.ndarray, x0, y0, x1, y1) -> np.ndarray | None:
    p = crop_parts(frame, x0, y0, x1, y1)
    return None if p is None else parts_feature(*p)


def parts_feature(up: np.ndarray, lo: np.ndarray) -> np.ndarray | None:
    """42-dim colour descriptor: 0.65 x body histogram (upper 62% of the box; 18 saturation-weighted
    hue bins + 6 value bins for grey pixels; FUEL yellow and carpet grey removed) and 0.35 x bumper
    histogram (lower 38%: value x saturation of bumper-coloured pixels, 6 x 3 bins; separates e.g. a
    navy bumper from a bright blue one)."""
    up, lo = _hsv(up), _hsv(lo)
    H, S, V = up[:, 0], up[:, 1], up[:, 2]
    yellow = (H >= 18) & (H <= 38) & (S > 90) & (V > 90)
    carpet = (S < 45) & (V > 40) & (V < 110)
    keep = ~(yellow | carpet)
    if keep.sum() < 20:
        return None
    H, S, V = H[keep], S[keep], V[keep]
    col = S >= 60
    hh = np.histogram(H[col], bins=18, range=(0, 180), weights=S[col] / 255.0)[0]
    vv = np.histogram(V[~col], bins=6, range=(0, 256))[0] * 0.5
    fu = np.r_[hh, vv].astype(np.float32)
    H, S, V = lo[:, 0], lo[:, 1], lo[:, 2]
    bump = (S >= 70) & ((H <= 10) | (H >= 165) | ((H >= 95) & (H <= 135)))
    if bump.sum() >= 10:
        fl = np.histogram2d(V[bump], S[bump], bins=[6, 3], range=[[0, 256], [70, 256]])[0].ravel().astype(np.float32)
    else:
        fl = np.full(18, 1.0, np.float32)
    if fu.sum() <= 0:
        return None
    return np.r_[0.65 * fu / fu.sum(), 0.35 * fl / fl.sum()].astype(np.float32)


def cache_misnumbered(rng) -> bool:
    """True for an appearance cache whose decode started before frame 0. Until 18 Dec 2026 video.iter_frames numbered
    such a decode from the negative start, so every feature in it belongs to a frame -start frames later than its
    key (experiment 61). Caches written since never start below 0 (track.py clamps its lead-in)."""
    return int(rng[0]) < 0


def parts_of(frames, raw: pd.DataFrame):
    """(key, crop_parts) of the detections raw (rows of detections.csv) on frames (pairs of number and picture), frame by frame."""
    byf = raw.groupby("frame").indices
    R = raw[["x0", "y0", "x1", "y1", "bx", "by"]].to_numpy(float)
    Fr = raw.frame.to_numpy()
    for i, fr in frames:
        for j in byf.get(i, ()):
            p = crop_parts(fr, *R[j, :4])
            if p is not None:
                yield [Fr[j], round(R[j, 4] * 10), round(R[j, 5] * 10)], p


def features_of_parts(parts) -> tuple[list, list]:
    """(keys, features) of what parts_of gives."""
    out_k, out_f = [], []
    for k, p in parts:
        ft = parts_feature(*p)
        if ft is not None:
            out_k.append(k)
            out_f.append(ft)
    return out_k, out_f


def features_of(frames, raw: pd.DataFrame) -> tuple[list, list]:
    """(keys, features) of the detections raw on frames."""
    return features_of_parts(parts_of(frames, raw))


def save_features(match_id: str, keys: list, feats: list, f_lo: int, f_hi: int) -> tuple[np.ndarray, np.ndarray]:
    K, F = np.array(keys, np.int64), np.array(feats, np.float32)
    p = work_dir(match_id, "track") / "appearance.npz"
    tmp = p.with_name(f".{p.stem}.{os.getpid()}.npz")      # whole or not at all: an older file stays until the new one is ready
    np.savez_compressed(tmp, keys=K, feat=F, range=np.array([f_lo, f_hi]), version=FEATURE_VERSION)
    tmp.replace(p)
    return K, F


def load_or_compute_features(match_id: str, d: pd.DataFrame, f_lo: int, f_hi: int) -> dict[int, np.ndarray]:
    """Features for prepared detections d (keyed by d.det_id). A cache is reused when it covers f_lo..f_hi with the
    current feature version and was not decoded from before frame 0 (cache_misnumbered)."""
    path = work_dir(match_id, "track") / "appearance.npz"

    def compute():
        raw = load_detections(match_id)
        raw = raw[(raw.conf >= APP_CONF) & (raw.frame >= f_lo) & (raw.frame <= f_hi)]
        raw = raw[(raw.frame - f_lo) % APP_STEP == 0]
        if len(raw) and not video_path(match_id).exists():      # reading on would give no frame, and save an empty file over the one there is
            raise RuntimeError(f"{match_id}: no video, and the kept colours of the robots ({path}) are missing or do not fit the detections or frames")
        print(f"appearance: decoding frames {f_lo}..{f_hi} for {len(raw)} detections", flush=True)
        return save_features(match_id, *features_of(iter_frames(match_id, step=APP_STEP, start=f_lo, stop=f_hi + 1), raw), f_lo, f_hi)

    if path.exists():
        with np.load(path) as f:
            z = dict(f)
        keys, F = z["keys"], z["feat"]
        if ("range" not in z or z["range"][0] > f_lo or z["range"][1] < f_hi
                or "version" not in z or int(z["version"]) != FEATURE_VERSION):
            keys = None
        elif cache_misnumbered(z["range"]):
            print(f"appearance cache decoded from frame {int(z['range'][0])}, before the video: its features were cut "
                  f"from misnumbered frames (video.iter_frames before 18 Dec 2026); recomputing", flush=True)
            keys = None
    else:
        keys = None
    kept = keys is not None
    if not kept:
        keys, F = compute()
    lut = {tuple(k): n for n, k in enumerate(keys.tolist())}
    # the cache is keyed by (frame, bumper point): if detections.csv was regenerated (e.g. new detector
    # weights) most keys no longer match, so recompute instead of silently running without appearance
    s = d[(d.conf >= APP_CONF) & ((d.frame - f_lo) % APP_STEP == 0)]
    if len(s) and kept and len(keys):
        hit = sum((int(r.frame), int(round(r.bx * 10)), int(round(r.by * 10))) in lut
                  for r in s[["frame", "bx", "by"]].itertuples(index=False))
        if hit < 0.8 * len(s):
            print(f"appearance cache matches {hit}/{len(s)} detections (stale): recomputing", flush=True)
            keys, F = compute()
            lut = {tuple(k): n for n, k in enumerate(keys.tolist())}
    feats = {}
    for r in d[["det_id", "frame", "bx", "by"]].itertuples(index=False):
        n = lut.get((int(r.frame), int(round(r.bx * 10)), int(round(r.by * 10))))
        if n is not None:
            feats[int(r.det_id)] = F[n]
    return feats


# ============================================================================ crops
def grab_frames(match_id: str, frames) -> dict[int, np.ndarray]:
    """Decode the requested frames (top half only) in one sequential pass."""
    want = sorted(set(int(f) for f in frames))
    out = {}
    if not want:
        return out
    for i, fr in iter_frames_selected(match_id, want, start=want[0], stop=want[-1] + 1):
        out[i] = fr[:540].copy()
    return out


def crop_box(img, x0, y0, x1, y1, pad=0.25, scale=3, out_hw=(270, 330)):
    w, h = x1 - x0, y1 - y0
    xa, xb = int(max(0, x0 - pad * w)), int(min(img.shape[1], x1 + pad * w))
    ya, yb = int(max(0, y0 - pad * h)), int(min(img.shape[0], y1 + pad * h))
    c = img[ya:yb, xa:xb]
    c = cv2.resize(c, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    H, W = out_hw
    s = min(H / c.shape[0], W / c.shape[1], 1.0)
    if s < 1.0:
        c = cv2.resize(c, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    canvas = np.full((H, W, 3), 30, np.uint8)
    oy, ox = (H - c.shape[0]) // 2, (W - c.shape[1]) // 2
    canvas[oy:oy + c.shape[0], ox:ox + c.shape[1]] = c
    return canvas


def pick_sheet_frames(tr: pd.DataFrame, slot: str, n: int = 10, min_sep_m: float = 1.5,
                      min_conf: float = 0.5, among=None) -> list[int]:
    """n frames spread across the match where the slot is confidently detected and isolated. among: only these frames; a part of the match in which
    none of them is isolated then takes one that is not."""
    s = tr[tr.slot == slot].set_index("frame")
    pos = tr.pivot(index="frame", columns="slot", values=["x_m", "y_m"])
    others = [o for o in tr.slot.unique() if o != slot]
    dx = np.stack([pos["x_m"][o] - pos["x_m"][slot] for o in others], 1)
    dy = np.stack([pos["y_m"][o] - pos["y_m"][slot] for o in others], 1)
    nearest = pd.Series(np.nanmin(np.sqrt(dx ** 2 + dy ** 2), 1), index=pos.index)  # NaN: a no-show slot
    ok = s[(s.status == "detected") & (s.det_conf >= min_conf) & (nearest.reindex(s.index) >= min_sep_m)]
    if len(ok) < n:
        ok = s[(s.status == "detected")].copy()
    if not len(ok):
        return []
    f0, f1 = s.index.min(), s.index.max()
    edges = np.linspace(f0, f1 + 1, n + 1)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        c = ok[(ok.index >= a) & (ok.index < b)]
        if among is not None:
            c = c[c.index.isin(among)]
            if not len(c):
                c = s[(s.index >= a) & (s.index < b) & (s.status == "detected") & s.index.isin(among)]
        if len(c):
            # prefer large (near-side) boxes with high confidence
            score = c.det_conf + 0.004 * (c.x1 - c.x0)
            out.append(int(score.idxmax()))
    return out


SHEET_KEYS = 25      # key frames in the match from which the sheet makes do with them


def sheet_pictures(match_id: str, tr: pd.DataFrame, slots: list[str], n: int) -> tuple[dict, dict]:
    """({slot: frames}, {frame: picture}). From the video's key frames, which can be decoded alone (a second instead of the whole match); from any
    frame, in one pass over the video, with FRC_SHEET_FRAMES=all, with too few key frames, or when that fails."""
    from .video import key_frames, read_key_frames

    if os.environ.get("FRC_SHEET_FRAMES", "").strip().lower() != "all":
        try:
            keys = sorted(set(key_frames(match_id)) & set(tr.frame))
            if len(keys) >= SHEET_KEYS:
                picks = {s: pick_sheet_frames(tr, s, n, among=keys) for s in slots}
                return picks, {f: x[:540] for f, x in read_key_frames(match_id, {f for v in picks.values() for f in v}).items()}
        except Exception as e:  # noqa: BLE001 - the video has every frame
            print(f"identity sheet: key frames not used ({type(e).__name__}: {e})"[:300], flush=True)
    picks = {s: pick_sheet_frames(tr, s, n) for s in slots}
    return picks, grab_frames(match_id, [f for v in picks.values() for f in v])


def identity_sheet(match_id: str, tr: pd.DataFrame, ident: dict, n: int = 10):
    if not cfg.video_path(match_id).exists():      # a later run from the kept results (docs/vast-rematch.md)
        print("identity sheet: no video, not drawn", flush=True)
        return
    slots = ["R1", "R2", "R3", "B1", "B2", "B3"]
    picks, imgs = sheet_pictures(match_id, tr, slots, n)
    CH, CW = 270, 330
    LW = 170
    sheet = np.full((len(slots) * (CH + 24), LW + n * CW, 3), 255, np.uint8)
    t = tr.set_index(["frame", "slot"])
    for r, s in enumerate(slots):
        y = r * (CH + 24)
        team = ident[s]["team"]
        col = (40, 40, 200) if s[0] == "R" else (200, 80, 30)
        cv2.putText(sheet, s, (10, y + 60), cv2.FONT_HERSHEY_SIMPLEX, 1.6, col, 3)
        cv2.putText(sheet, str(team) if team else "team ?", (10, y + 110), cv2.FONT_HERSHEY_SIMPLEX, 0.9, col, 2)
        cv2.putText(sheet, ident[s]["method"], (10, y + 145), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 60, 60), 1)
        for c, f in enumerate(picks[s]):
            row = t.loc[(f, s)]
            cr = crop_box(imgs[f], row.x0, row.y0, row.x1, row.y1, out_hw=(CH, CW))
            x = LW + c * CW
            sheet[y:y + CH, x:x + CW - 4] = cr[:, :CW - 4]
            lab = f"{s} f{f} t={f / cfg.FPS:.0f}s c={row.det_conf:.2f}"
            cv2.putText(sheet, lab, (x + 2, y + CH + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 1)
    cv2.imwrite(str(out_dir(match_id) / "identity_sheet.png"), sheet)
    return picks
