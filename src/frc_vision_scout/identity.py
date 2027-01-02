"""Automatic team reads from bumper numbers (OPT-IN; inference only, a pretrained model, no training).

    FRC_IDENTITY_AUTO=1 uv run frc-vision-scout run <match>        # identify runs before track, track uses the reads
    uv run frc-vision-scout identify <match> [--force]             # this stage alone (needs `transformers`, see below)
    uv run python -m frc_vision_scout.identity --match <match> [--step 10] [--windows all|few5|few4|band] ...

Off by default: without FRC_IDENTITY_AUTO the pipeline never imports this module's model code and `run` /
`track` behave exactly as before (bumper_reads.json, typed by a person, is the only identity source).

What it does (method of the identity prototype, data/work/identity/, made a pipeline stage):
  1. Crops: every detection with conf >= min_conf (0.3) on every `step`-th match frame ((frame - match_start) %
     step == 0, match_start..match_end), box padded by 15 %. Optional skips (off by default): boxes narrower
     than min_box_w px, boxes overlapping another detection of the frame with IoU > max_overlap.
  2. Windows of the bumper band (lower part of the box: from 45 % of its height to 8 % below it, 5 % wider each
     side), each upscaled 3x: "all" = the band + 5 windows of 45 % width (x = 0, .12, .24, .36, .48) + 3 of 65 %
     (x = 0, .12, .24) = 9 images per crop; "few5" = the band + 45 % at 0/.24/.48 + 65 % at .12; "few4" = few5
     without the band (the prototype's CPU set); "band" = the band alone.
  3. Closed-set scoring with microsoft/trocr-large-str (scene-text recogniser, FP16 on a CUDA/ROCm GPU): for each
     window, log P(team number + end-of-text | image) for each of the match's six team numbers (teacher forcing).
     Per team number, its median over every window of the match is subtracted (removes the recogniser's prior
     for that string: PMI). Per crop, best over its windows; the crop's alliance gives its three candidates;
     margin = best - second best (nats).
  4. Reads: crops with margin >= read_margin (10) become AUTOMATIC reads (frame, u, v = bumper point, team,
     margin), written to data/out/<match>/auto_reads.json, never to bumper_reads.json. Every scored crop goes to
     auto_read_scores.csv (the tracker's vote fill uses it); raw per-window scores to
     data/work/<match>/identity/window_scores.npz (re-thresholding / cheaper-variant studies without the GPU).
The tracker (track.py, track_identity.py) uses the reads only when FRC_IDENTITY_AUTO is set; hand reads win where
both exist, a "vote fill" names slots still unnamed, and identity.json records how each slot was named and whether
the alliance needs a person (flag rule in track_identity.py).

Measured on the home matches (prototype, 2026-12-04): reads with margin >= 10 were wrong 1 of 289; the end-to-end
worst-robot agreement with the hand-read tracks was 0.91 (qm27) and 0.944 (qm31). See README "Automatic team
identification".

Settings (CLI flag > environment > default): FRC_IDENTITY_STEP (10), FRC_IDENTITY_WINDOWS (all),
FRC_IDENTITY_MIN_CONF (0.3), FRC_IDENTITY_MIN_BOX_W (0 = off), FRC_IDENTITY_MAX_OVERLAP (1 = off),
FRC_IDENTITY_MARGIN (10, read threshold; the tracker applies it too), FRC_IDENTITY_FILL_MARGIN (4, crops voting in
the fill), FRC_IDENTITY_DEVICE (auto: cuda if available, else cpu; mps is not tried), FRC_IDENTITY_BATCH (48),
FRC_IDENTITY_MODEL (microsoft/trocr-large-str), FRC_IDENTITY_THREADS (CPU threads for preprocessing; 4).
Speed settings (off by default; see README "Automatic team identification", speed study 2026-12-04):
FRC_IDENTITY_FAST=1 shares each image's encoder states among its candidates in the decoder's cross-attention
(same reads; ~1.4x); FRC_IDENTITY_CASCADE=P:T reads every P-th frame first (P a multiple of step) and then only
the step-frames' crops next to a pass-1 crop with margin >= T (same alliance, box IoU >= FRC_IDENTITY_CASCADE_IOU,
default 0.2, in the nearest pass-1 frame before or after); e.g. 30:4.
The model comes from the Hugging Face cache (HF_HOME); `transformers` is an optional dependency
(`uv sync --extra identity`, or a venv that has it) and is imported only when a match is read.

Reader "version C" switches (added 2026-12-09; all off by default = everything above, unchanged; experiments 4/10,
data/work/exp4_reader_20261208 and exp10_teams_610_2056_20261208). Same pattern as config.FRC_INCLUDE_OFFSEASON:
  FRC_IDENTITY_ADAPTER=<file>  low-rank adapter weights for the recogniser (a training checkpoint of experiment 4:
                               {"config": {"lora": {...}}, "trainable": {...}}), e.g.
                               data/work/identity_models/ft_legible_r8_ckpt_step003200.pt; '' = the pretrained model.
  FRC_IDENTITY_ENDVIEW=1       also read the broadcast's two end-camera views (identity_endview.py): robots detected in
                               the bottom half, scored like the field crops (per-match medians of their own), tied to
                               a tracked robot by the end camera's pose; confident reads (margin >= FRC_IDENTITY_END_MARGIN,
                               default the read margin) are added to auto_reads.json at that robot's field position.
                               The tie needs a previous run's tracks: FRC_IDENTITY_ENDVIEW_TRACKS=<out root> holding
                               <match>/tracks.csv[.gz] (default: the match's own data/out tracks.csv, before track
                               re-runs); without tracks the end views are skipped (recorded in auto_reads.json).
Version C as measured in experiment 10 = both on, FRC_IDENTITY_MARGIN 10, windows few4, FRC_IDENTITY_FAST=0.

Reader speed switches (added 2026-12-13, experiment 23, data/work/exp23_reader_fast_20261213; each off in the code,
so with all three at their old values the outputs are byte-identical to the code before them):
  FRC_IDENTITY_STEP=20         (existing switch) main view on every 20th match frame instead of every 10th.
  FRC_IDENTITY_MERGE_ADAPTER=1 fold the adapter's low-rank updates into the recogniser's weights once at load
                               (W += scale * B @ A in float32, rounded to the model's dtype) instead of running them
                               as extra layers; used with FRC_IDENTITY_FAST=1. Same maths up to FP16 rounding.
  FRC_IDENTITY_END_TIED=1      end views: decide the tie to a tracked robot (identity_endview.assign, geometry only)
                               before reading and read only the crops that tie; the per-team medians are then taken
                               over the tied crops' windows.
  FRC_IDENTITY_END_PRETRACK    end views on a match without earlier tracks: 'auto' = when no tracks are found, run
                               the tracker on this run's main-view reads first (inside the stage, no identity sheet)
                               and tie the end-view crops to those tracks; 'always' = do that even when earlier
                               tracks exist; '' or 0 = off (end views skipped without tracks, as before).
Doubted crops (experiment 87, 21 Dec 2026; on by default, FRC_IDENTITY_DOUBT=0 = as before): drive-team members at the
near rail can carry their team number on a dark shirt, and the reader takes it for the number of the robot behind them.
Each field crop's best window is measured (bumper_colour): `strip` = the largest share of pixels in the alliance's
bumper colour in any horizontal strip 0.18 box heights tall, `dark` = the share of pixels with brightness (HSV V) under
60. strip < 0.30 and dark >= 0.30 together = doubt. On real video most doubted crops are true dark navy or shaded
bumpers, so NOTHING changes for the tracker: reads and vote fill use them as before. Only the certainty grades
(identity_certainty, rules 2) count them as weak votes instead of reads. auto_read_scores.csv gets the columns strip,
dark and doubt, a doubted read in auto_reads.json carries "doubt": 1. End views are not measured.
Robots of the other alliance (experiment 106, 26 Dec 2026; small reader only, on by default, FRC_IDENTITY_OTHER=0 = off): a dark blue bumper that
the detector called red has its number read as the least bad of the three red ones. mark_other_alliance() takes such a read away; column `other`.
Two scorings of a number (experiment 93, 22 Dec 2026; FRC_IDENTITY_SPLITS=either, the default): step 3 scores a number
as the tokenizer cuts it (9584 = 9 + 584), but the recogniser writes some numbers in other pieces (95 + 84), so 9584 was
almost never read. "either" also scores each number by the summed probability of all its splits into up to SPLIT_PIECES
pieces, on the same encoder states, and a crop is a read when either margin reaches read_margin (read_scores). The first
scoring is bit for bit the old one, so in the field view no old read disappears. "own" = only the old scoring, as before
(byte-identical outputs); "all" = only the summed one (tested first, failed its pass rule). About 16 % more model time.
auto_read_scores.csv gets the column by_splits, window_scores.npz and end_scores.npz the array scores_splits.
Fewer slices (experiment 106, 24 Dec 2026; FRC_IDENTITY_SHORT): see identity_short.py. Off in the code, a default of the batch
runner and the single-match command since 24 Dec 2026 (0 = every slice, as before). About half the model time; the
scores of the slices that are read are the same, a few crops fewer are reads. Timing key "short", settings key "short".
Weak reads that agree (experiment 111, 24 Dec 2026; FRC_IDENTITY_WEAK): see identity_weak.py; applied to this stage's files by the track stage.
PIPELINE_DEFAULTS below are what the batch runner (`batch run` with identity on) and the single-match command
(`frc-vision-scout run|identify` with identity on) put in the environment when a variable is not set at all
(apply_pipeline_defaults). Set a variable explicitly to keep an old value, e.g. FRC_IDENTITY_STEP=10.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg
from . import offseason
from . import timing as TM
from .config import out_dir, work_dir

ENV_ENABLE = "FRC_IDENTITY_AUTO"
MODEL = "microsoft/trocr-large-str"
READS_FILE = "auto_reads.json"
SCORES_FILE = "auto_read_scores.csv"
OUTPUTS = (READS_FILE, SCORES_FILE)
DEFAULTS = {"step": 10, "windows": "all", "min_conf": 0.3, "min_box_w": 0.0, "max_overlap": 1.0,
            "read_margin": 10.0, "fill_margin": 4.0, "device": "auto", "batch": 48, "model": MODEL, "threads": 4,
            "fast": 0, "cascade": "", "cascade_iou": 0.2,
            "adapter": "", "endview": 0, "end_margin": None, "endview_tracks": "",
            "merge_adapter": 0, "end_tied": 0, "end_pretrack": "", "doubt": 1, "other": 1, "splits": "either", "short": "", "small": ""}
# Defaults of the batch runner and the single-match command when identity is on (apply_pipeline_defaults); the
# code's own defaults above stay the old values. Experiment 23 (2026-12-13) measured MERGE_ADAPTER, STEP and END_TIED
# on real runs; experiment 24 (2026-12-13) added END_PRETRACK=auto after a fresh-match check through the batch runner
# (end views on a brand-new match; nothing changes on a match that already has tracks).
PIPELINE_DEFAULTS = {"FRC_IDENTITY_WINDOWS": "few4", "FRC_IDENTITY_FAST": "1", "FRC_IDENTITY_THREADS": "4",
                     "FRC_IDENTITY_MERGE_ADAPTER": "1", "FRC_IDENTITY_STEP": "20", "FRC_IDENTITY_END_TIED": "1",
                     "FRC_IDENTITY_END_PRETRACK": "auto", "FRC_IDENTITY_SHORT": "1", "FRC_IDENTITY_WEAK": "1"}


def _flag(v: str) -> int:
    """'1/true/yes/on' -> 1, anything else -> 0 (as config.include_offseason)."""
    return int(str(v).strip().lower() in ("1", "true", "yes", "on"))


def _file(v: str) -> str:
    """A path; 0, off, no and false: none."""
    return "" if str(v).strip().lower() in ("", "0", "off", "no", "false") else str(v).strip()


_ENV = {"adapter": ("FRC_IDENTITY_ADAPTER", str), "endview": ("FRC_IDENTITY_ENDVIEW", _flag),
        "end_margin": ("FRC_IDENTITY_END_MARGIN", float), "endview_tracks": ("FRC_IDENTITY_ENDVIEW_TRACKS", str),
"step": ("FRC_IDENTITY_STEP", int), "windows": ("FRC_IDENTITY_WINDOWS", str),
        "min_conf": ("FRC_IDENTITY_MIN_CONF", float), "min_box_w": ("FRC_IDENTITY_MIN_BOX_W", float),
        "max_overlap": ("FRC_IDENTITY_MAX_OVERLAP", float), "read_margin": ("FRC_IDENTITY_MARGIN", float),
        "fill_margin": ("FRC_IDENTITY_FILL_MARGIN", float), "device": ("FRC_IDENTITY_DEVICE", str),
        "batch": ("FRC_IDENTITY_BATCH", int), "model": ("FRC_IDENTITY_MODEL", str),
        "threads": ("FRC_IDENTITY_THREADS", int), "fast": ("FRC_IDENTITY_FAST", int),
        "cascade": ("FRC_IDENTITY_CASCADE", str), "cascade_iou": ("FRC_IDENTITY_CASCADE_IOU", float),
        "merge_adapter": ("FRC_IDENTITY_MERGE_ADAPTER", _flag), "end_tied": ("FRC_IDENTITY_END_TIED", _flag),
        "end_pretrack": ("FRC_IDENTITY_END_PRETRACK", str),
        "short": ("FRC_IDENTITY_SHORT", str), "small": ("FRC_IDENTITY_SMALL", _file),
        "splits": ("FRC_IDENTITY_SPLITS", lambda v: v.strip().lower()),
        "doubt": ("FRC_IDENTITY_DOUBT", lambda v: int(str(v).strip().lower() not in ("0", "off", "false", "no"))),
        "other": ("FRC_IDENTITY_OTHER", lambda v: int(str(v).strip().lower() not in ("0", "off", "false", "no")))}
# window sets: name -> list of (window name, width fraction or None for the whole band, x start fraction)
_W45 = [round(x, 2) for x in np.arange(0, 1 - 0.45 + 1e-6, 0.12)]   # 0, .12, .24, .36, .48
_W65 = [round(x, 2) for x in np.arange(0, 1 - 0.65 + 1e-6, 0.12)]   # 0, .12, .24
SPLITS = ("all", "own", "either")   # FRC_IDENTITY_SPLITS
TREE_ROWS = 8             # nodes of the tree of splits whose vocabulary is looked at together (card memory only)
SPLIT_PIECES = 3          # "all": splits of at most this many pieces
WINDOW_SETS = {
    "all": [("band", None, 0.0)] + [(f"w0.45_{x:.2f}", 0.45, x) for x in _W45] + [(f"w0.65_{x:.2f}", 0.65, x) for x in _W65],
    "few5": [("band", None, 0.0), ("w0.45_0.00", 0.45, 0.0), ("w0.45_0.24", 0.45, 0.24), ("w0.45_0.48", 0.45, 0.48),
             ("w0.65_0.12", 0.65, 0.12)],
    "few4": [("w0.45_0.00", 0.45, 0.0), ("w0.45_0.24", 0.45, 0.24), ("w0.45_0.48", 0.45, 0.48),
             ("w0.65_0.12", 0.65, 0.12)],
    "band": [("band", None, 0.0)],
}


def enabled() -> bool:
    """True when FRC_IDENTITY_AUTO is set to 1/true/yes/on (the whole feature is off otherwise)."""
    return os.environ.get(ENV_ENABLE, "").strip().lower() in ("1", "true", "yes", "on")


def apply_pipeline_defaults() -> dict:
    """Put PIPELINE_DEFAULTS into the environment where a variable is not set at all (an empty value counts as set
    and means the code default). Returns what was added. Called by batch.main and cli.main when identity is on."""
    added = {}
    for k, v in PIPELINE_DEFAULTS.items():
        if k in ("FRC_IDENTITY_SHORT", "FRC_IDENTITY_WEAK") and (os.environ.get("FRC_IDENTITY_WINDOWS") != "few4" or os.environ.get("FRC_IDENTITY_CASCADE")):
            continue        # the short reading is a rule for the four slices of few4, weak reads were only tested with them
        if k not in os.environ:
            os.environ[k] = v
            added[k] = v
    if "FRC_IDENTITY_SMALL" not in os.environ and not any(os.environ.get(k) for k in ("FRC_IDENTITY_MODEL", "FRC_IDENTITY_CASCADE")) and small_weights().is_file():
        os.environ["FRC_IDENTITY_SMALL"] = added["FRC_IDENTITY_SMALL"] = str(small_weights())
    if "FRC_IDENTITY_LONE" not in os.environ and _file(os.environ.get("FRC_IDENTITY_SMALL") or ""):      # a rule for the small reader: 20 of 30 such reads were wrong
        os.environ["FRC_IDENTITY_LONE"] = added["FRC_IDENTITY_LONE"] = "1"
    return added


def small_weights() -> Path:
    """The small bumper reader's file (identity_small.py). Where it lies here the batch runner and the single-match command read with it."""
    from .config import WORK_DIR

    return WORK_DIR / "models" / "small_bumper_reader.pt"


def which_reader(s: dict) -> str:
    """For the log: the reader these settings mean, and why it is not the small one."""
    if s.get("small"):
        import hashlib

        return f"the small bumper reader, {s['small']} (sha256 {hashlib.sha256(Path(s['small']).read_bytes()).hexdigest()[:8]})"
    v = os.environ.get("FRC_IDENTITY_SMALL")
    why = ("switched off" if v is not None and not _file(v) else f"{small_weights()} is missing" if not small_weights().is_file() else
           "another model or the cascade is asked for" if any(os.environ.get(k) for k in ("FRC_IDENTITY_MODEL", "FRC_IDENTITY_CASCADE")) else "not asked for")
    return f"the big text model, {s['model']}{' with ' + Path(s['adapter']).name if s.get('adapter') else ''} (the small one: {why})"


def settings(**over) -> dict:
    """DEFAULTS, overridden by the FRC_IDENTITY_* variables, overridden by non-None keyword arguments."""
    s = dict(DEFAULTS)
    for k, (var, typ) in _ENV.items():
        v = os.environ.get(var)
        if v not in (None, ""):
            s[k] = typ(v)
    s.update({k: v for k, v in over.items() if v is not None})
    if s["windows"] not in WINDOW_SETS:
        raise ValueError(f"windows must be one of {sorted(WINDOW_SETS)}, not {s['windows']!r}")
    if s["splits"] not in SPLITS:
        raise ValueError(f"FRC_IDENTITY_SPLITS must be one of {SPLITS}, not {s['splits']!r}")
    from .identity_short import parse
    if s["small"]:           # identity_small.py: one look at the whole strip, so no slices to save and no splits to try
        if not Path(s["small"]).is_file():
            raise RuntimeError(f"FRC_IDENTITY_SMALL: no such file {s['small']}")
        s.update(short="", cascade="", splits="own", adapter="", model=f"small bumper reader ({Path(s['small']).name})")
    s["short"] = parse(s["short"])
    if s["short"] and (s["windows"] != "few4" or s["cascade"]):
        raise ValueError("FRC_IDENTITY_SHORT needs FRC_IDENTITY_WINDOWS=few4 and no FRC_IDENTITY_CASCADE")
    if s["cascade"]:
        ps, t = cascade_params(s)
        if ps % int(s["step"]) or ps <= int(s["step"]):
            raise ValueError(f"FRC_IDENTITY_CASCADE pass-1 step {ps} must be a multiple of step {s['step']} and larger")
    if s["end_margin"] is None:
        s["end_margin"] = s["read_margin"]
    ep = str(s["end_pretrack"]).strip().lower()
    s["end_pretrack"] = "" if ep in ("", "0", "off", "no", "false") else ep
    if s["end_pretrack"] not in ("", "auto", "always"):
        raise ValueError(f"FRC_IDENTITY_END_PRETRACK must be auto, always or empty, not {s['end_pretrack']!r}")
    if s["adapter"] and not Path(s["adapter"]).is_file():
        raise RuntimeError(f"FRC_IDENTITY_ADAPTER: no such file {s['adapter']}")
    return s


def cascade_params(s: dict) -> tuple[int, float]:
    """FRC_IDENTITY_CASCADE 'P:T' -> (pass-1 frame step P, pass-1 margin threshold T)."""
    a, b = str(s["cascade"]).split(":")
    return int(a), float(b)


def cascade_select(d: pd.DataFrame, off: np.ndarray, p1: pd.DataFrame, t: float, ps: int, iou_min: float) -> np.ndarray:
    """Crops to read in the cascade (bool per row of d): the pass-1 crops ((frame - start) % ps == 0) and every other
    crop of the same alliance that overlaps (IoU >= iou_min) a pass-1 crop with margin >= t in the nearest pass-1
    frame before or after it. p1 = summarise() of pass 1."""
    k1 = (off % ps) == 0
    keep = k1.copy()
    good = p1[p1.margin >= t]
    if not len(good):
        return keep
    B = d[["x0", "y0", "x1", "y1"]].to_numpy(float)
    gb = {f: g[["x0", "y0", "x1", "y1"]].to_numpy(float) for f, g in good.groupby(["frame", "alliance"])}
    fr, al = d.frame.to_numpy(), d.alliance.to_numpy()
    for i in np.where(~k1)[0]:
        o = off[i] % ps
        for ff in (fr[i] - o, fr[i] - o + ps):
            bb = gb.get((ff, al[i]))
            if bb is None:
                continue
            b = B[i]
            ix = np.clip(np.minimum(bb[:, 2], b[2]) - np.maximum(bb[:, 0], b[0]), 0, None)
            iy = np.clip(np.minimum(bb[:, 3], b[3]) - np.maximum(bb[:, 1], b[1]), 0, None)
            inter = ix * iy
            iou = inter / ((bb[:, 2] - bb[:, 0]) * (bb[:, 3] - bb[:, 1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)
            if (iou >= iou_min).any():
                keep[i] = True
                break
    return keep


def match_teams(match_id: str) -> dict:
    """{"red": [3 ints], "blue": [3 ints]}: the teams the tracker uses (overlay_summary.json "teams", which is the
    schedule from match.json when given, else the score-bar read); match.json "teams" when the summary is missing."""
    p = out_dir(match_id) / "overlay_summary.json"
    t = json.loads(p.read_text()).get("teams") if p.exists() else None
    if not t:
        t = cfg.load_match_info(match_id).get("teams")
    if not t or any(len(t.get(al) or []) != 3 for al in ("red", "blue")):
        raise RuntimeError(f"{match_id}: no team numbers (overlay_summary.json / match.json 'teams'); automatic "
                           f"reading needs the six teams of the match")
    return {al: [int(x) for x in t[al]] for al in ("red", "blue")}


# ============================================================================ crops
def select_crops(match_id: str, s: dict) -> tuple[pd.DataFrame, dict]:
    """Detections to read (see module doc, step 1). Returns the rows (with 'overlap' = largest IoU with another
    detection of the frame at conf >= min_conf) and counts of what was skipped. None from a broadcast stall: a frozen or replayed picture is no
    evidence, and the short reading would take it for one of the robot's looks."""
    from .detect import load_detections
    from .stalls import frame_map

    ev = json.loads((out_dir(match_id) / "overlay_summary.json").read_text())["events"]
    a, b = ev.get("match_start"), ev.get("match_end")
    if a is None or b is None:
        raise RuntimeError(f"{match_id}: the score bar gave no match period; nothing to read")
    d = load_detections(match_id)
    d = d[(d.frame >= a) & (d.frame <= b) & (d.conf >= s["min_conf"])]
    d = frame_map(match_id).drop_rows(d[((d.frame - a) % int(s["step"])) == 0]).reset_index(drop=True)
    ov = np.zeros(len(d))
    B = d[["x0", "y0", "x1", "y1"]].to_numpy(float)
    for _, idx in d.groupby("frame").indices.items():
        if len(idx) < 2:
            continue
        bb = B[idx]
        ix = np.clip(np.minimum(bb[:, None, 2], bb[None, :, 2]) - np.maximum(bb[:, None, 0], bb[None, :, 0]), 0, None)
        iy = np.clip(np.minimum(bb[:, None, 3], bb[None, :, 3]) - np.maximum(bb[:, None, 1], bb[None, :, 1]), 0, None)
        inter = ix * iy
        ar = (bb[:, 2] - bb[:, 0]) * (bb[:, 3] - bb[:, 1])
        iou = inter / np.maximum(1e-6, ar[:, None] + ar[None, :] - inter)
        np.fill_diagonal(iou, 0)
        ov[idx] = iou.max(1)
    d["overlap"] = ov.round(3)
    n0 = len(d)
    tiny = (d.x1 - d.x0) < float(s["min_box_w"])
    over = d.overlap > float(s["max_overlap"])
    d = d[~tiny & ~over].reset_index(drop=True)
    return d, {"candidates": n0, "skipped_tiny": int(tiny.sum()), "skipped_overlap": int((over & ~tiny).sum()),
               "match_start": int(a), "match_end": int(b)}


def cut_crops(match_id: str, d: pd.DataFrame) -> list[np.ndarray]:
    """Box padded by 15 % (clipped to the field view), native pixels, BGR; one sequential decode of the match.
    Adds columns cx0, cy0 (crop origin) to d."""
    from .video import iter_frames_selected

    crops: list = [None] * len(d)
    if not len(d):
        return crops
    byf = d.groupby("frame").indices
    want = sorted(byf)
    X0, Y0, X1, Y1 = (d[c].to_numpy(float) for c in ("x0", "y0", "x1", "y1"))
    cx0 = np.zeros(len(d), int)
    cy0 = np.zeros(len(d), int)
    W, H = cfg.FIELD_VIEW[2], cfg.FIELD_VIEW[3]
    for fi, fr in iter_frames_selected(match_id, byf, start=want[0], stop=want[-1] + 1):
        for j in byf[fi]:
            w, h = X1[j] - X0[j], Y1[j] - Y0[j]
            xa, xb = int(max(0, X0[j] - .15 * w)), int(min(W, X1[j] + .15 * w))
            ya, yb = int(max(0, Y0[j] - .15 * h)), int(min(H, Y1[j] + .15 * h))
            crops[j] = fr[ya:yb, xa:xb].copy()
            cx0[j], cy0[j] = xa, ya
    d["cx0"], d["cy0"] = cx0, cy0
    return crops


def window_images(c: np.ndarray, r, wset: list) -> list[tuple[str, np.ndarray]]:
    """The bumper-band windows of one crop (module doc, step 2), 3x upscaled, RGB."""
    import cv2

    bx0, by0 = int(r.x0 - r.cx0), int(r.y0 - r.cy0)
    bx1, by1 = int(r.x1 - r.cx0), int(r.y1 - r.cy0)
    h, w = by1 - by0, bx1 - bx0
    band = c[max(0, by0 + int(0.45 * h)):min(c.shape[0], by1 + int(0.08 * h)), max(0, bx0 - int(.05 * w)):bx1 + int(.05 * w)]
    BW = band.shape[1]
    out = []
    for name, wf, x in wset:
        v = band if wf is None else band[:, int(x * BW):int((x + wf) * BW)]
        if v.shape[0] >= 4 and v.shape[1] >= 4:
            out.append((name, cv2.cvtColor(cv2.resize(v, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC),
                                           cv2.COLOR_BGR2RGB)))
    return out


# ============================================================================ recogniser
class Reader:
    """trocr closed-set scorer: log P(candidate + EOS | image) for a fixed list of team numbers."""

    def __init__(self, model: str = MODEL, device: str = "auto", threads: int = 4, fast: bool = False,
                 adapter: str = "", merge: bool = False):
        try:
            import torch
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        except ImportError as e:  # optional dependency
            raise RuntimeError("automatic team reading needs the optional dependency `transformers` "
                               "(uv sync --extra identity, or a venv that has it): " + str(e)) from e
        torch.set_num_threads(max(1, int(threads)))
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.torch, self.device = torch, device
        self.dtype = torch.float16 if device.startswith("cuda") else torch.float32
        if device.startswith("cuda"):
            torch.backends.cudnn.enabled = True
        t = time.time()
        self.proc = TrOCRProcessor.from_pretrained(model)
        self.adapter, self.adapter_info = adapter or "", None
        if adapter:   # FRC_IDENTITY_ADAPTER: low-rank adapters added and loaded before the move to the device
            m = VisionEncoderDecoderModel.from_pretrained(model, dtype=self.dtype)
            self.adapter_info = load_adapter(m, adapter)
            self.model = m.to(device).eval()
            if merge:   # FRC_IDENTITY_MERGE_ADAPTER: fold the updates into the weights (on the device)
                self.adapter_info["merged_layers"] = merge_adapter(self.model)
        else:
            self.model = VisionEncoderDecoderModel.from_pretrained(model, dtype=self.dtype).to(device).eval()
        self.load_s = round(time.time() - t, 1)
        tok, gc = self.proc.tokenizer, self.model.generation_config
        start = gc.decoder_start_token_id
        if start is None:
            start = getattr(self.model.config.decoder, "decoder_start_token_id", None)
        if start is None:
            start = tok.cls_token_id if tok.cls_token_id is not None else tok.bos_token_id
        eos = gc.eos_token_id if gc.eos_token_id is not None else tok.eos_token_id
        self.start, self.eos = start, (eos[0] if isinstance(eos, list) else eos)
        self.pad = gc.pad_token_id if gc.pad_token_id is not None else tok.pad_token_id
        self.tok, self.model_name = tok, model
        self.candidates: list[int] = []
        self.splits = "own"
        self._dec_cache: dict[int, tuple] = {}
        self.merged = bool(merge and adapter)
        self.fast = bool(fast)
        if self.fast:
            self._share_cross_attention()

    def _share_cross_attention(self) -> None:
        """FRC_IDENTITY_FAST=1: the decoder's cross-attention reads each image's encoder states once for all its
        candidates (the candidates' queries are stacked along the sequence; attention over the encoder has no mask,
        so every query sees exactly what it saw before) instead of the states being repeated per candidate. Same
        weights and maths; differences are FP16 rounding only (see README for the check).
        With splits "either" the decoder also reads the tree of splits on the same states: each layer does so right after its
        own pass and uses that pass's keys and values (experiment 105: 5 % less card time, the same numbers)."""
        import types

        F = self.torch.nn.functional
        dec = self.model.decoder
        layers = dec.model.decoder.layers if hasattr(dec, "model") else dec.layers

        def fwd(att, hidden_states, key_value_states=None, attention_mask=None, **kw):
            nK, L, D = hidden_states.shape
            kv = key_value_states
            n, H, hd = kv.shape[0], att.num_heads, att.head_dim
            q = (att.q_proj(hidden_states) * att.scaling).reshape(n, (nK // n) * L, H, hd).transpose(1, 2)
            had = att.__dict__.pop("_seen", None)
            if had is not None and had[0] is kv:
                k, v = had[1:]
            else:
                k = att.k_proj(kv).view(n, -1, H, hd).transpose(1, 2)
                v = att.v_proj(kv).view(n, -1, H, hd).transpose(1, 2)
                if self._beside is not None:
                    att.__dict__["_seen"] = (kv, k, v)
            o = F.scaled_dot_product_attention(q, k, v, scale=1.0)   # q is already scaled, as in TrOCRAttention
            return att.out_proj(o.transpose(1, 2).reshape(nK, L, D)), None

        def tree_too(layer, _args, _out):
            if self._beside is None or self._beside["busy"]:
                return
            b = self._beside
            b["busy"] = True
            h = layer(b["h"], b["mask"], b["enc"], use_cache=False)
            b["h"], b["busy"] = h[0] if isinstance(h, tuple) else h, False

        self._cross, self._beside = [layer.encoder_attn for layer in layers], None
        for layer, x in zip(layers, self._cross):
            x.forward = types.MethodType(fwd, x)
            layer.register_forward_hook(tree_too)

    def set_candidates(self, teams: list[int], splits: str = "own") -> None:
        """splits (FRC_IDENTITY_SPLITS): "own" = each number as the tokenizer's own pieces; "all" = every way to cut it
        into at most SPLIT_PIECES pieces of the vocabulary (number_splits); "either" = both, score() gives the own
        splits' columns first, then the same teams by all splits."""
        torch = self.torch
        self.splits = splits
        if splits != "own":
            self._set_splits(teams)
            if splits == "all":
                return
        ids = [self.tok(str(t), add_special_tokens=False).input_ids for t in teams]
        L = max(len(x) for x in ids) + 1
        dec_in = torch.full((len(teams), L), self.pad, dtype=torch.long)
        tgt = torch.full((len(teams), L), -100, dtype=torch.long)
        for k, x in enumerate(ids):
            seq, t = [self.start] + x, x + [self.eos]
            dec_in[k, :len(seq)] = torch.tensor(seq)
            tgt[k, :len(t)] = torch.tensor(t)
        self.dec_in, self.tgt = dec_in.to(self.device), tgt.to(self.device)
        self.dec_mask = (self.tgt != -100).long()
        self.L, self.candidates = L, list(teams)
        self._dec_cache = {}

    def _set_splits(self, teams: list[int]) -> None:
        """All splits of all numbers as one tree of pieces: a node = one beginning ("9" of 9+584 and of 9+58+4 is one
        node, the start is the root of all). The decoder reads the tree in one row per image; a node sees only its own
        beginning (self._tree's mask), so every split scores exactly as it would in a row of its own."""
        torch, dec = self.torch, self.model.decoder.model.decoder
        if not dec.config.use_learned_position_embeddings:
            raise RuntimeError(f"FRC_IDENTITY_SPLITS=all does not know the position embedding of {self.model_name}")
        t = split_tree([str(x) for x in teams], self.tok.get_vocab(), self.start, self.eos)
        put = lambda v: torch.tensor(v, dtype=torch.long, device=self.device)   # noqa: E731
        mask = torch.zeros(t["sees"].shape, dtype=self.dtype, device=self.device)
        mask.masked_fill_(torch.tensor(~t["sees"], device=self.device), torch.finfo(self.dtype).min)
        self._tree = (put(t["token"]), put(t["depth"]), mask)
        self._steps = (put(t["step_node"]), put(t["step_token"]), put(t["step_split"]))
        self._split_team, self.candidates, self._dec_cache = put(t["split_team"]), list(teams), {}
        node, tok = np.array(t["step_node"]), np.array(t["step_token"])
        self._tree_rows = [(c, put(i), put(node[i] - c), put(tok[i])) for c in range(0, len(t["token"]), TREE_ROWS)
                           if len(i := np.flatnonzero((node >= c) & (node < c + TREE_ROWS)))]

    def _tree_start(self, n: int):
        """The tree's embedded tokens and its mask, for n images."""
        dec = self.model.decoder.model.decoder
        token, depth, mask = self._tree
        h = dec.embed_tokens(token)[None] + dec.embed_positions(token[None], position_ids=depth)
        if dec.layernorm_embedding is not None:
            h = dec.layernorm_embedding(h)
        return h.expand(n, -1, -1), mask[None, None].expand(n, 1, -1, -1)

    def _score_splits(self, enc) -> np.ndarray:
        """(n, K) log P of each number = log of the summed probability of its splits, given the encoder states."""
        h, mask = self._tree_start(enc.shape[0])
        for layer in self.model.decoder.model.decoder.layers:
            h = layer(h, mask, enc, use_cache=False)
            h = h[0] if isinstance(h, tuple) else h
        return self._tree_end(h)

    def _tree_end(self, h) -> np.ndarray:
        torch, n = self.torch, h.shape[0]
        raw = self.model.decoder.output_projection(h)
        split = self._steps[2]
        # log P of the whole vocabulary, a few tree nodes at a time: all at once took 1.4 GB of the card for a few hundred numbers
        # (experiment 105); every row is its own softmax, so the numbers are the same
        steps = torch.empty(n, len(split), device=self.device)
        for c, here, row, tok in self._tree_rows:
            steps[:, here] = raw[:, c:c + TREE_ROWS].float().log_softmax(-1)[:, row, tok]
        per_split = torch.zeros(n, len(self._split_team), device=self.device).index_add_(1, split, steps)
        return torch.stack([per_split[:, self._split_team == k].logsumexp(1) for k in range(len(self.candidates))],
                           1).cpu().numpy()

    def pixels(self, images: list[np.ndarray]):
        from PIL import Image

        return self.proc(images=[Image.fromarray(x) for x in images], return_tensors="pt").pixel_values

    def score(self, pv) -> np.ndarray:
        """(n, K) log P of each candidate for a batch of preprocessed images."""
        try:
            return self._score(pv)
        finally:      # nothing stays on the card, also when it was full half way
            if self.fast:
                self._beside = None
                for x in self._cross:
                    x.__dict__.pop("_seen", None)

    def _score(self, pv) -> np.ndarray:
        torch, dev = self.torch, self.device
        with torch.inference_mode():
            pv = pv.to(dev, self.dtype, non_blocking=True)
            enc = self.model.encoder(pixel_values=pv).last_hidden_state
            if getattr(self.model, "enc_to_dec_proj", None) is not None:
                enc = self.model.enc_to_dec_proj(enc)
            if self.splits == "all":
                return self._score_splits(enc)
            n, K = enc.shape[0], len(self.candidates)
            cached = self._dec_cache.get(n)
            if cached is None:
                di = self.dec_in.repeat(n, 1)
                tg = self.tgt.repeat(n, 1)
                dm = self.dec_mask.repeat(n, 1)
                am = (di != self.pad).long() | (torch.arange(self.L, device=dev)[None] == 0).long()
                tg_c = tg.clamp(min=0)[..., None]
                cached = (di, tg_c, dm, am)
                self._dec_cache[n] = cached
            di, tg_c, dm, am = cached
            if self.fast:   # encoder states once per image (see _share_cross_attention)
                if self.splits == "either":
                    h, mask = self._tree_start(n)
                    self._beside = {"h": h, "mask": mask, "enc": enc, "busy": False}
                out = self.model.decoder(input_ids=di, attention_mask=am, encoder_hidden_states=enc, use_cache=False)
            else:
                e2 = enc.repeat_interleave(K, 0)
                out = self.model.decoder(input_ids=di, attention_mask=am, encoder_hidden_states=e2)
            lp = out.logits.float().log_softmax(-1)
            g = lp.gather(-1, tg_c)[..., 0] * dm
            own = g.sum(-1).view(n, K).cpu().numpy()   # with "either" too: the very same pass as "own", bit for bit
            if self.splits == "own":
                return own
            del out, lp, g
            return np.concatenate([own, self._tree_end(self._beside["h"]) if self.fast else self._score_splits(enc)], 1)


def number_splits(number: str, vocab, pieces: int = SPLIT_PIECES) -> list[list[str]]:
    """Every way to cut a number into at most `pieces` pieces that the vocabulary has: 9584 -> 9+584, 95+84, 9+5+84 ...
    A number that cannot be cut that short gets its shortest splits."""
    def cut(t: str) -> list[list[str]]:
        return [[t[:k]] + rest for k in range(1, len(t) + 1) if t[:k] in vocab for rest in (cut(t[k:]) if t[k:] else [[]])]

    every = cut(number)
    return [x for x in every if len(x) <= max(pieces, min(map(len, every)))]


def split_tree(numbers: list[str], vocab, start: int, eos: int) -> dict:
    """The splits of several numbers as a tree of token beginnings (Reader._set_splits). token, depth: per node, node 0 =
    the start; sees[i, j]: node j is node i or one of its beginnings; steps: split step_split goes on from node
    step_node with token step_token (its last one = the end of the text); split_team: number index per split."""
    nodes: dict[tuple, int] = {(): 0}
    token, depth, step_node, step_token, step_split, split_team = [start], [0], [], [], [], []
    for k, number in enumerate(numbers):
        for pieces in number_splits(number, vocab):
            ids = [vocab[p] for p in pieces]
            for c, t in enumerate(ids + [eos]):
                here = tuple(ids[:c])
                if here not in nodes:
                    nodes[here] = len(token)
                    token.append(ids[c - 1])
                    depth.append(c)
                step_node.append(nodes[here])
                step_token.append(t)
                step_split.append(len(split_team))
            split_team.append(k)
    sees = np.zeros((len(token), len(token)), bool)
    for path, i in nodes.items():
        sees[i, [nodes[path[:c]] for c in range(len(path) + 1)]] = True
    return dict(token=token, depth=depth, sees=sees, step_node=step_node, step_token=step_token, step_split=step_split,
                split_team=split_team)


def load_adapter(model, path: str) -> dict:
    """FRC_IDENTITY_ADAPTER: wrap the q/v projections named by the checkpoint's LoRA config (experiment 4,
    exp4lib.lora_targets / add_lora) in low-rank adapters and load the trained weights (exp4lib.load_model)."""
    import hashlib
    import math
    import re

    import torch
    import torch.nn as nn

    class LoRALinear(nn.Module):   # = exp4lib.LoRALinear
        def __init__(self, base: nn.Linear, r: int = 8, alpha: float = 16.0, dropout: float = 0.05):
            super().__init__()
            self.base, self.r, self.scale = base, r, alpha / r
            self.A = nn.Parameter(torch.zeros(r, base.in_features))
            self.B = nn.Parameter(torch.zeros(base.out_features, r))
            nn.init.kaiming_uniform_(self.A, a=math.sqrt(5))
            self.drop = nn.Dropout(dropout)

        def forward(self, x):
            return self.base(x) + (self.drop(x) @ self.A.t().to(x.dtype) @ self.B.t().to(x.dtype)) * self.scale

    st = torch.load(path, map_location="cpu", weights_only=False)   # the project's own training checkpoint
    lora = (st.get("config") or {}).get("lora")
    if not lora:
        raise RuntimeError(f"FRC_IDENTITY_ADAPTER {path}: no LoRA config in the checkpoint")
    ne, nd = model.encoder.config.num_hidden_layers, model.decoder.config.decoder_layers
    targets = []
    for n, mod in model.named_modules():
        if not isinstance(mod, nn.Linear):
            continue
        a = re.match(r"encoder\.layers\.(\d+)\.attention\.(q_proj|v_proj)$", n)
        if a and int(a.group(1)) >= ne - lora["enc_layers"]:
            targets.append(n)
        b = re.match(r"decoder\.model\.decoder\.layers\.(\d+)\.(self_attn|encoder_attn)\.(q_proj|v_proj)$", n)
        if b and int(b.group(1)) >= nd - lora["dec_layers"]:
            targets.append(n)
    for n in targets:
        parent = model.get_submodule(n.rsplit(".", 1)[0])
        leaf = n.rsplit(".", 1)[1]
        setattr(parent, leaf, LoRALinear(getattr(parent, leaf), lora["r"], lora["alpha"], lora.get("dropout", 0.0)))
    res = model.load_state_dict(st["trainable"], strict=False)
    bad = [k for k in st["trainable"] if k in res.unexpected_keys]
    if bad:
        raise RuntimeError(f"FRC_IDENTITY_ADAPTER {path}: checkpoint keys not in the model: {bad[:5]}")
    return {"file": str(path), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(), "step": st.get("step"),
            "lora": {k: lora.get(k) for k in ("r", "alpha", "enc_layers", "dec_layers")}, "targets": len(targets),
            "loaded_tensors": len(st["trainable"])}


def merge_adapter(model) -> int:
    """FRC_IDENTITY_MERGE_ADAPTER: replace every low-rank adapter layer (load_adapter) by its base Linear with the
    update folded into the weight: W += (B @ A) * scale, computed in float32 and rounded to the weight's dtype
    (experiment 22, scripts/gpu_profile.py merge_lora). Returns the number of layers merged."""
    import torch

    n = 0
    for name, mod in list(model.named_modules()):
        if type(mod).__name__ == "LoRALinear":
            with torch.no_grad():
                upd = (mod.B.float() @ mod.A.float()) * mod.scale
                mod.base.weight += upd.to(mod.base.weight.dtype)
            head, _, leaf = name.rpartition(".")
            setattr(model.get_submodule(head), leaf, mod.base)
            n += 1
    return n


_READER: Reader | None = None


def get_reader(s: dict) -> Reader:
    """One model per process (the batch runner can call run() for many matches)."""
    global _READER
    print(f"[identify] read with {which_reader(s)}", flush=True)
    if s.get("small"):
        from . import identity_small
        _READER = identity_small.get(s["small"], s["device"])
        return _READER
    merge = bool(s.get("merge_adapter")) and bool(s.get("adapter"))
    if (_READER is None or _READER.model_name != s["model"] or _READER.fast != bool(s["fast"])
            or _READER.adapter != (s.get("adapter") or "") or _READER.merged != merge):
        _READER = Reader(s["model"], s["device"], s["threads"], fast=bool(s["fast"]), adapter=s.get("adapter") or "",
                         merge=merge)
    return _READER


def score_windows(reader: Reader, d: pd.DataFrame, crops: list, wset: list, batch: int) -> tuple[np.ndarray, list, dict]:
    """Raw scores for every window of every crop. Returns (scores (N, 6), [(crop row, window name)], timing).
    Preprocessing (cropping, resizing, the processor) runs in a background thread while the GPU scores."""
    from .shots_fastfit import prefetch

    if hasattr(reader, "score_strips"):      # FRC_IDENTITY_SMALL
        return reader.score_strips(d, crops)
    items = []
    t_prep = [0.0]

    def batches():   # t_prep counts only the CPU work (windows, processor), not the waits for a free queue slot
        buf, keys = [], []
        for j, r in enumerate(d.itertuples()):
            t = time.time()
            for name, im in window_images(crops[j], r, wset):
                buf.append(im)
                keys.append((j, name))
                if len(buf) == batch:
                    pv = reader.pixels(buf)
                    t_prep[0] += time.time() - t
                    yield pv, keys
                    t = time.time()
                    buf, keys = [], []
            t_prep[0] += time.time() - t
        if buf:
            t = time.time()
            pv = reader.pixels(buf)
            t_prep[0] += time.time() - t
            yield pv, keys

    t0 = time.time()
    out, t_gpu = [], 0.0
    # prefetch's thread ends with this loop, also when the card is full: before 23 Dec 2026 every failed try left a thread behind that kept
    # all crops in memory
    for pv, keys in prefetch(batches(), depth=3):
        t = time.time()
        out.append(reader.score(pv))
        if reader.device.startswith("cuda"):
            reader.torch.cuda.synchronize()
        t_gpu += time.time() - t
        items += keys
    S = np.concatenate(out) if out else np.zeros((0, len(reader.candidates) * (1 + (getattr(reader, "splits", "own") == "either"))))
    return S, items, {"score_wall_s": round(time.time() - t0, 1), "model_calls_s": round(t_gpu, 1),
                      "preprocess_cpu_s": round(t_prep[0], 1)}


def summarise(d: pd.DataFrame, S: np.ndarray, items: list, teams: dict, window_names: list | None = None,
              short: str = "") -> pd.DataFrame:
    """Per crop: PMI scores (raw minus the per-team median over all windows used), best over windows, the
    alliance's three candidates, pred / margin. window_names restricts to a subset of windows (studies). short
    (FRC_IDENTITY_SHORT): the medians of the wide slices (identity_short.medians)."""
    from .identity_short import SMALL, medians

    six = teams["red"] + teams["blue"]
    W = pd.DataFrame(S, columns=[f"s{t}" for t in six])
    W["i"] = [j for j, _ in items]
    W["window"] = [w for _, w in items]
    if window_names is not None:
        W = W[W.window.isin(window_names)]
    cols = [f"s{t}" for t in six]
    W[cols] = W[cols] - (medians(S, items, short) if short or items and items[0][1] == SMALL else W[cols].median())
    best = W.groupby("i")[cols].max()
    out = d.loc[best.index].copy()
    out["n_windows"] = W.groupby("i").size().loc[best.index].to_numpy()
    red = (out.alliance == "red").to_numpy()
    Sc = np.where(red[:, None], best[[f"s{t}" for t in teams["red"]]].to_numpy(),
                  best[[f"s{t}" for t in teams["blue"]]].to_numpy())
    order = np.argsort(-Sc, 1)
    cand = np.where(red[:, None], np.array(teams["red"])[None], np.array(teams["blue"])[None])
    out["pred"] = cand[np.arange(len(out)), order[:, 0]]
    out["second"] = cand[np.arange(len(out)), order[:, 1]]
    out["margin"] = (Sc[np.arange(len(out)), order[:, 0]] - Sc[np.arange(len(out)), order[:, 1]]).round(3)
    for k in range(3):
        out[f"cand{k + 1}_score"] = Sc[:, k].round(3)
    for t in six:
        out[f"s{t}"] = best[f"s{t}"].round(3).to_numpy()
    return out


def score_arrays(S: np.ndarray) -> dict:
    """The raw scores as saved: scores (6 columns, as ever) and, with FRC_IDENTITY_SPLITS=either, scores_splits."""
    S = S.astype(np.float32)
    return {"scores": S} if S.shape[1] <= 6 else {"scores": S[:, :6], "scores_splits": S[:, 6:]}


def read_scores(d: pd.DataFrame, S: np.ndarray, items: list, teams: dict, read_margin: float = 10.0,
                short: str = "") -> pd.DataFrame:
    """summarise(), and with FRC_IDENTITY_SPLITS=either (two sets of columns in S, Reader.set_candidates) the two
    scorings of each crop put together: each has its own medians, and the crop's row is that of the scoring with the
    larger margin (column by_splits: 1 = all splits), so a crop is a read when either margin reaches the threshold.
    An old read never disappears: when both name a team at read_margin or more and not the same one, the own splits' row
    stays and is marked (contradicted; mark_contradicted makes it a doubted read)."""
    six = teams["red"] + teams["blue"]
    if S.shape[1] == len(six):
        return summarise(d, S, items, teams, short=short)
    a = summarise(d, S[:, :len(six)], items, teams, short=short)
    b = summarise(d, S[:, len(six):], items, teams, short=short)
    against = (a.margin >= read_margin) & (b.margin >= read_margin) & (a.pred != b.pred)
    new = (b.margin > a.margin) & ~against
    out = a.copy()
    out.loc[new] = b.loc[new]
    out["by_splits"], out["contradicted"] = new.astype(int), against.astype(int)
    return out


def mark_contradicted(sc: pd.DataFrame) -> pd.DataFrame:
    """read_scores' contradicted crops count as doubted ones: a read for the tracker, one weak vote for the certainty."""
    if "contradicted" in sc and (sc.contradicted == 1).any():
        sc = sc.copy()
        sc["doubt"] = ((sc.contradicted == 1) | (sc.doubt == 1 if "doubt" in sc else False)).astype(int)
    return sc


# ============================================================================ is the number on a bumper? doubted crops (experiment 87)
BUMPER_STRIP_H, DOUBT_STRIP, DOUBT_DARK = 0.18, 0.30, 0.30   # strip height / box height; the two thresholds
_WINDOW_XW = {n: (x, wf or 1.0) for ws in WINDOW_SETS.values() for n, wf, x in ws}


def bumper_pixels(hsv: np.ndarray, alliance: str) -> np.ndarray:
    """Pixels (OpenCV HSV, uint8) in the alliance's bumper colour, dark and washed-out bumpers included."""
    H, S, V = hsv[..., 0].astype(int), hsv[..., 1], hsv[..., 2]
    if alliance == "blue":
        return (H >= 95) & (H <= 135) & (S >= 70) & (V >= 35)
    return ((H <= 10) | (H >= 160)) & (S >= 80) & (V >= 45)


def bumper_colour(c: np.ndarray, r, window: str) -> tuple[float, float]:
    """(strip, dark) of one crop in the window the reader read best (module doc). r: x0 y0 x1 y1 cx0 cy0 alliance.
    (nan, nan) when the window is too small to measure: such a crop is not doubted."""
    import cv2

    w, h = r.x1 - r.x0, r.y1 - r.y0
    xs, wf = _WINDOW_XW.get(window, (0.0, 1.0))
    xa = r.x0 - .05 * w + xs * 1.1 * w - r.cx0
    ya, yb = r.y0 + .45 * h - r.cy0, r.y1 + .08 * h - r.cy0
    v = c[int(round(max(ya, 0))):int(round(min(yb, c.shape[0]))),
          int(round(max(xa, 0))):int(round(min(xa + wf * 1.1 * w, c.shape[1])))]
    if v.shape[0] < 6 or v.shape[1] < 6:
        return float("nan"), float("nan")
    hsv = cv2.cvtColor(v, cv2.COLOR_BGR2HSV)
    rows = bumper_pixels(hsv, r.alliance).mean(1)
    k = min(len(rows), max(4, int(round(BUMPER_STRIP_H * h))))
    return float(np.convolve(rows, np.ones(k) / k, "valid").max()), float((hsv[..., 2] < 60).mean())


def mark_doubt(sc: pd.DataFrame, crops: list, S: np.ndarray, items: list, teams: dict, min_margin: float,
               short: str = "") -> pd.DataFrame:
    """Adds strip, dark and doubt to summarise()'s rows with margin >= min_margin (sc.index = crop rows)."""
    from .identity_short import medians

    six = teams["red"] + teams["blue"]
    A = S - medians(S, items, short)
    best: dict = {}
    want = sc[sc.margin >= min_margin]
    side = want.by_splits if "by_splits" in want else [0] * len(want)   # the scoring this row came from (read_scores)
    pred = {i: six.index(int(t)) + len(six) * int(b) for i, t, b in zip(want.index, want.pred, side)}
    for row, (i, name) in zip(A, items):
        if i in pred and (i not in best or row[pred[i]] > best[i][0]):
            best[i] = (row[pred[i]], name)
    m = {r.Index: bumper_colour(crops[r.Index], r, best[r.Index][1]) for r in want.itertuples()}
    sc = sc.copy()
    sc["strip"] = [round(m[i][0], 3) if i in m else np.nan for i in sc.index]
    sc["dark"] = [round(m[i][1], 3) if i in m else np.nan for i in sc.index]
    sc["doubt"] = ((sc.strip < DOUBT_STRIP) & (sc.dark >= DOUBT_DARK)).astype(int)
    return sc


OTHER_LEAD, OTHER_LEAD_COLOUR, OTHER_STRIP = 7.0, 3.0, 0.30   # the small reader's scale, where a margin of 10 is a read


def mark_other_alliance(sc: pd.DataFrame, teams: dict) -> pd.DataFrame:
    """A robot of the other alliance that the detector gave this alliance's colour (a dark blue bumper taken for red): its number is not among the
    three on offer, and the reader picks the least bad of them. No read (margin 0, other = 1) where the best number of the OTHER alliance beats the
    best of this one by OTHER_LEAD, or by OTHER_LEAD_COLOUR when little of the strip is in this alliance's bumper colour (mark_doubt's strip; the end
    views have none). Small reader only: its scores are probabilities, so that numbers of both alliances can be compared."""
    red = (sc.alliance == "red").to_numpy()
    r, b = (sc[[f"s{t}" for t in teams[a]]].max(axis=1).to_numpy() for a in ("red", "blue"))
    over = np.where(red, b - r, r - b)
    pale = (sc["strip"] < OTHER_STRIP).to_numpy() if "strip" in sc else np.zeros(len(sc), bool)
    hit = (over >= OTHER_LEAD) | ((over >= OTHER_LEAD_COLOUR) & pale)
    sc = sc.copy()
    sc["other"] = hit.astype(int)
    sc.loc[hit, "margin"] = 0.0
    return sc


def mark_unlikely(sc: pd.DataFrame, teams: dict, floor: float | None) -> pd.DataFrame:
    """No read (margin 0, unlikely = 1) where even the best of the alliance's three numbers is less likely than floor (SmallReader.floor, the scale of
    the scores). The scores stay as they are."""
    if floor is None:
        return sc
    red = (sc.alliance == "red").to_numpy()
    r, b = (sc[[f"s{t}" for t in teams[a]]].max(axis=1).to_numpy() for a in ("red", "blue"))
    low = np.where(red, r, b) < floor
    sc = sc.copy()
    sc["unlikely"] = low.astype(int)
    sc.loc[low, "margin"] = 0.0
    return sc


def reads_from_scores(sc: pd.DataFrame, read_margin: float) -> list[dict]:
    s = sc[sc.margin >= read_margin]
    return [{"frame": int(r.frame), "u": round(float(r.bx), 1), "v": round(float(r.by), 1), "team": int(r.pred),
             "margin": round(float(r.margin), 2), "alliance": r.alliance, "det_conf": round(float(r.conf), 3),
             "box": [round(float(r.x0), 1), round(float(r.y0), 1), round(float(r.x1), 1), round(float(r.y1), 1)],
             "source": "automatic", **({"doubt": 1} if getattr(r, "doubt", 0) == 1 else {})} for r in s.itertuples()]


SCORE_COLS = ["frame", "alliance", "conf", "x0", "y0", "x1", "y1", "bx", "by", "overlap", "n_windows", "pred",
              "second", "margin", "cand1_score", "cand2_score", "cand3_score"]


def write_outputs(match_id: str, sc: pd.DataFrame, teams: dict, s: dict, meta: dict,
                  end_reads: list | None = None) -> dict:
    """end_reads (FRC_IDENTITY_ENDVIEW): end-camera reads, appended after the field reads; the settings then give
    read_margin = the lower of the two margins (load_auto filters by it) plus field_read_margin / end_read_margin."""
    from .identity_weak import replace

    od = out_dir(match_id)
    reads = reads_from_scores(sc, s["read_margin"])
    if end_reads is not None:
        reads = reads + end_reads
    cols = SCORE_COLS + [c for c in ("strip", "dark", "doubt", "other", "unlikely", "by_splits", "free", "free_score", "worn_number", "unlisted") if c in sc] \
        + [c for c in sc.columns if c.startswith("s") and c[1:].isdigit()]
    (od / READS_FILE).unlink(missing_ok=True)      # written last: both files there = both of this reading
    replace(od / SCORES_FILE, lambda p: sc[cols].to_csv(p, index=False))
    per_team = {str(t): int(sum(r["team"] == t for r in reads)) for al in ("red", "blue") for t in teams[al]}
    st = {k: s[k] for k in ("step", "windows", "min_conf", "min_box_w", "max_overlap", "read_margin", "fill_margin")}
    if s.get("splits", "own") != "own":
        st["splits"] = s["splits"]
    if s.get("short"):
        st["short"] = s["short"]
    if s.get("endview"):
        st.update(read_margin=min(float(s["read_margin"]), float(s["end_margin"])),
                  field_read_margin=float(s["read_margin"]), end_read_margin=float(s["end_margin"]))
    worn = offseason.also_worn(match_id) if cfg.offseason_match(match_id) else {}      # which entry this reading used (offseason.worn_when_read)
    doc = {"_doc": ("AUTOMATIC team reads made by frc_vision_scout.identity (pretrained text recogniser, closed set of "
                    "the match's six team numbers), NOT by a person. Used by the tracker only when "
                    "FRC_IDENTITY_AUTO=1; hand reads in bumper_reads.json always take precedence. Do not edit; "
                    "re-run `frc-vision-scout identify <match> --force`. margin = log-probability gap (nats) between the "
                    "read team and the alliance's next best; reads are the crops with margin >= read_margin; every "
                    f"scored crop is in {SCORES_FILE}."),
           "automatic": True, "model": s["model"], "teams": teams, "settings": st,
           **({"also_worn": {str(k): v for k, v in worn.items()}} if worn else {}), **meta, "n_reads": len(reads), "reads_per_team": per_team, "reads": reads}
    replace(od / READS_FILE, lambda p: p.write_text(json.dumps(doc, indent=1)))
    return doc


def read_whole(match_id: str) -> bool:
    """Both files of a reading are there, and not only the main view's reads, written for the tracker pass inside the reading (a run stopped there leaves them)."""
    od = out_dir(match_id)
    return all((od / f).exists() for f in OUTPUTS) and "pretrack_interim" not in json.loads((od / READS_FILE).read_text())


@TM.part("choosing the pictures")
def run(match_id: str, force: bool = False, split: bool = False, **over) -> dict:
    """Read one match; writes data/out/<match>/auto_reads.json + auto_read_scores.csv and
    data/work/<match>/identity/window_scores.npz. Returns the auto_reads.json content (without the read list).

    split=True (the batch runner with FRC_BATCH_PRETRACK_CPU): when the in-stage tracker pass is needed, stop after
    the main view (split_main) and return {"pending_end_view": True, ...}; pretrack_cpu and run_end finish the match."""
    cfg.use_match(match_id)
    s = settings(**over)
    end_skipped = None
    if s["endview"]:
        from .layout import has_end_views
        if not has_end_views(match_id):   # a full-frame camera layout (layout.py): no hub close-ups to read
            s, end_skipped = dict(s, endview=0), "this broadcast layout has no end-camera views (match.json broadcast)"
    od = out_dir(match_id)
    if not force and read_whole(match_id):
        print(f"[identify] skipped: {READS_FILE} exists (use --force)", flush=True)
        return json.loads((od / READS_FILE).read_text())
    t0 = time.time()
    teams = match_teams(match_id)
    d, sel = select_crops(match_id, s)
    prev_reader = _READER
    with TM.part("loading the reader"):
        reader = get_reader(s)   # first: fails fast when transformers / the model is missing
    load_s = reader.load_s if reader is not prev_reader else 0.0   # 0 when the model was already loaded
    TM.mark("bumper pictures (kept ones, else from the video)")
    t = time.time()
    end_data = None
    if s["endview"]:
        from . import identity_endview

        has_tracks = (s["end_pretrack"] in ("auto", "always")
                      or identity_endview.tracks_path(match_id, s) is not None)
    else:
        has_tracks = False
    from . import kept_crops

    kept = kept_crops.take(match_id, d, s, sel, has_tracks)   # left by the detector's pass (FRC_KEEP_CROPS)
    if kept:
        crops, end_data = kept
    elif has_tracks:
        d_ev, crops_ev, pose_ev, tm_ev, crops = identity_endview.detect_and_pose(
            match_id, int(sel["match_start"]), int(sel["match_end"]), main_d=d)
        end_data = (d_ev, crops_ev, pose_ev, tm_ev)
    else:
        crops = cut_crops(match_id, d)
    t_crop = time.time() - t
    TM.mark("reading the numbers")
    reader.set_candidates(teams["red"] + teams["blue"], s.get("splits", "own"))
    loose = offseason.arm(reader, match_id)
    wset = WINDOW_SETS[s["windows"]]
    casc = None
    if s["cascade"]:   # pass 1 on every P-th frame, pass 2 only next to promising pass-1 crops (cascade_select)
        ps, ct = cascade_params(s)
        off = (d.frame - sel["match_start"]).to_numpy()
        i1 = np.where((off % ps) == 0)[0]
        S1, it1, tm1 = score_windows(reader, d.iloc[i1], [crops[i] for i in i1], wset, int(s["batch"]))
        it1 = [(int(i1[j]), w) for j, w in it1]
        p1 = read_scores(d, S1, it1, teams) if len(it1) else d.iloc[:0].assign(margin=[], pred=[])
        keep = cascade_select(d, off, p1, ct, ps, float(s["cascade_iou"]))
        i2 = np.where(keep & ((off % ps) != 0))[0]
        S2, it2, tm2 = score_windows(reader, d.iloc[i2], [crops[i] for i in i2], wset, int(s["batch"]))
        it2 = [(int(i2[j]), w) for j, w in it2]
        S, items = np.concatenate([S1, S2]), it1 + it2
        timing = {k: round(tm1[k] + tm2[k], 1) for k in tm1}
        casc = {"pass1_step": ps, "pass1_margin": ct, "iou": float(s["cascade_iou"]), "pass1_crops": int(len(i1)),
                "pass2_crops": int(len(i2)), "skipped_crops": int(len(d) - len(i1) - len(i2))}
    elif s["short"]:
        from . import identity_short as SH
        from .identity_match import pass_tracks_path

        gr = SH.track_groups(d, pass_tracks_path(match_id, "track_noreads"), cfg.FPS, float(s["short"].split(":")[2]))
        S, items, timing = SH.score(reader, d, crops, wset, int(s["batch"]), gr, s["short"])
    else:
        S, items, timing = score_windows(reader, d, crops, wset, int(s["batch"]))
    TM.mark("weighing the reads")
    free = reader.free if loose else None      # off-season only: the number each crop says by itself
    np.savez_compressed(work_dir(match_id, "identity") / "window_scores.npz", **score_arrays(S),
                        **(dict(zip(("free_crop", "free", "free_score"), free)) if free is not None else {}),
                        crop=np.array([j for j, _ in items], np.int32), window=np.array([w for _, w in items]),
                        teams=np.array(teams["red"] + teams["blue"]), frame=d.frame.to_numpy(),
                        box=d[["x0", "y0", "x1", "y1"]].to_numpy(float), bpt=d[["bx", "by"]].to_numpy(float),
                        alliance=d.alliance.to_numpy().astype(str), conf=d.conf.to_numpy(float), overlap=d.overlap.to_numpy(float))
    sc = read_scores(d, S, items, teams, float(s["read_margin"]), s["short"]) if len(items) \
        else d.iloc[:0].reindex(columns=[*d.columns, *(c for c in SCORE_COLS if c not in d)])      # no crop to read: every column, no row
    if len(items):
        sc = mark_unlikely(sc, teams, getattr(reader, "floor", None))
    if loose and len(items):
        sc = offseason.mark_unlisted(offseason.count_worn(offseason.add_free(sc, free), teams, offseason.also_worn(match_id), getattr(reader, "floor", None)), teams)
    if s["doubt"] and len(items):
        sc = mark_doubt(sc, crops, S, items, teams, min(float(s["fill_margin"]), float(s["read_margin"])), s["short"])
    if s["small"] and s["other"] and len(items):
        sc = mark_other_alliance(sc, teams)
    sc = mark_contradicted(sc)
    from .identity_endview import clear_outputs

    clear_outputs(match_id)      # before the tracker pass inside this stage, which reads them too
    end_reads, end_meta, pre = None, None, None
    if s["endview"]:   # FRC_IDENTITY_ENDVIEW: end-camera reads, same reader (candidates already set)
        from . import identity_endview

        tracks = None
        if s["end_pretrack"] == "always" or (s["end_pretrack"] == "auto"
                                             and identity_endview.tracks_path(match_id, s) is None):
            if split:   # FRC_BATCH_PRETRACK_CPU: the tracker pass runs on a CPU worker of the batch
                return split_main(match_id, sc, teams, s, sel, dict(
                    casc=casc, timing=timing, t_crop=t_crop, load_s=load_s, n_crops=int(len(d)),
                    n_items=int(len(items)), main_s=time.time() - t0, end_data=end_data))
            tracks, pre = pretrack(match_id, sc, teams, s, sel)
        kw = {"end_data": end_data} if end_data is not None else {}
        end_reads, end_meta = identity_endview.run(match_id, reader, teams, s, sel, tracks=tracks, **kw)
        if pre is not None:
            end_meta["pretrack"] = pre
    return _finish(match_id, reader, sc, teams, s, sel, casc, timing, t_crop, load_s, int(len(d)), int(len(items)),
                   end_reads, end_meta, pre, time.time() - t0, end_skipped)


@TM.part("writing the reads")
def _finish(match_id, reader, sc, teams, s, sel, casc, timing, t_crop, load_s, n_crops, n_items, end_reads, end_meta,
            pre, total_s, end_skipped=None) -> dict:
    """The end of run(): meta, write_outputs, the summary line (its own function so run_end can share it)."""
    vram = None
    if reader.device.startswith("cuda"):
        vram = round(reader.torch.cuda.max_memory_allocated() / 2 ** 30, 2)
    meta = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "device": reader.device,
            "dtype": str(reader.dtype).replace("torch.", ""), "crops": n_crops, "windows_scored": n_items,
            "selection": sel, **({"cascade": casc} if casc else {}), **({"fast": True} if s["fast"] else {}),
            **({"end_view_skipped": end_skipped} if end_skipped else {}),
            **({"adapter": reader.adapter_info} if reader.adapter_info else {}),
            **({"end_view": end_meta} if end_meta is not None else {}),
            "timing_s": {"total": round(total_s, 1), "decode_and_crop": round(t_crop, 1),
                         "model_load_s": load_s, **timing,
                         **({"end_view_s": end_meta.get("timing_s", {}).get("total")} if end_meta else {}),
                         **({"pretrack_s": pre.get("seconds")} if pre else {})},
            "peak_vram_gib": vram, **({"floor": reader.floor} if getattr(reader, "floor", None) is not None else {})}
    doc = write_outputs(match_id, sc, teams, s, meta, end_reads=end_reads)
    nread = f" ({casc['pass1_crops'] + casc['pass2_crops']} read, cascade)" if casc else ""
    if end_meta is not None:
        nread += f" (+ {end_meta.get('end_reads', 0)} end-view reads)"
    print(f"[identify] {match_id}: {n_crops} crops{nread}, {n_items} windows, {doc['n_reads']} reads >= margin "
          f"{s['read_margin']:g} {doc['reads_per_team']} ({meta['timing_s']['total']:.0f} s, model "
          f"{timing['model_calls_s']:.0f} s)", flush=True)
    out = {k: v for k, v in doc.items() if k != "reads"}
    if cfg.offseason_match(match_id):      # robots in the other alliance's colour: every later step goes by the team
        out["colours"] = offseason.colours(match_id)
    return out


# ============================================================================ tracker pass off the GPU process
# FRC_BATCH_PRETRACK_CPU (batch runner only, experiment 29): identify in three tasks. The steps and their inputs are
# those of run() with the in-stage tracker pass; only the process that runs the tracker differs.
SPLIT_STATE = "split_state.pkl"      # data/work/<match>/identity/: the main-view part of run() for run_end
SPLIT_PRETRACK = "split_pretrack.json"


def split_enabled() -> bool:
    """FRC_BATCH_PRETRACK_CPU=1 (off by default): the batch runner reads the main view on the GPU
    (run(split=True)), runs the in-stage tracker pass (END_PRETRACK) on a CPU worker (pretrack_cpu) and then the end
    views on the GPU (run_end). Same steps on the same inputs as run() without it."""
    return bool(_flag(os.environ.get("FRC_BATCH_PRETRACK_CPU", "")))


@TM.part("writing the reads")
def split_main(match_id: str, sc: pd.DataFrame, teams: dict, s: dict, sel: dict, part: dict) -> dict:
    """First half of a split run: the interim main-view outputs exactly as pretrack() writes them before its tracker
    pass, and the state run_end needs. Returns {"pending_end_view": True, ...}."""
    import pickle

    write_outputs(match_id, sc, teams, dict(s, endview=0), {"created": time.strftime("%Y-%m-%d %H:%M:%S"),
                                                            "pretrack_interim": "main-view reads only; end views follow"})
    wd = work_dir(match_id, "identity")
    (wd / SPLIT_PRETRACK).unlink(missing_ok=True)
    with open(wd / SPLIT_STATE, "wb") as fh:
        pickle.dump({"sc": sc, "teams": teams, "s": s, "sel": sel, **part}, fh, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"[identify] {match_id}: main view read ({part['n_crops']} crops, {part['main_s']:.0f} s); tracker pass "
          f"and end views follow (split)", flush=True)
    return {"pending_end_view": True, "main_s": round(part["main_s"], 1), "crops": part["n_crops"],
            "windows_scored": part["n_items"], "timing_s": {"main": round(part["main_s"], 1),
                                                            "model_calls_s": part["timing"].get("model_calls_s")}}


def pretrack_cpu(match_id: str) -> dict:
    """The tracker pass of pretrack() alone (on a CPU worker; the interim reads were written by split_main)."""
    import contextlib
    import io

    from . import track

    cfg.use_match(match_id)
    t = time.time()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        if cfg.offseason_match(match_id):
            offseason.colours(match_id)
        track.run(match_id, sheet=False, auto_identity=True)
    tr = pd.read_csv(out_dir(match_id) / "tracks.csv")
    meta = {"seconds": round(time.time() - t, 1), "source": "tracker run inside identify on this run's "
            "main-view reads", "detected_rows": int((tr.status == "detected").sum())}
    (work_dir(match_id, "identity") / SPLIT_PRETRACK).write_text(json.dumps(meta))
    return meta


@TM.part("end views: the main view's results")
def run_end(match_id: str) -> dict:
    """Second half of a split run (GPU process): end views tied to pretrack_cpu's tracks, then the outputs as run()."""
    import pickle

    from . import identity_endview

    cfg.use_match(match_id)
    t0 = time.time()
    wd = work_dir(match_id, "identity")
    with open(wd / SPLIT_STATE, "rb") as fh:
        st = pickle.load(fh)
    pre = json.loads((wd / SPLIT_PRETRACK).read_text())
    s, teams = st["s"], st["teams"]
    prev_reader = _READER
    with TM.part("loading the reader"):
        reader = get_reader(s)
    load_s = st["load_s"] + (reader.load_s if reader is not prev_reader else 0.0)
    reader.set_candidates(teams["red"] + teams["blue"], s.get("splits", "own"))
    tracks = pd.read_csv(out_dir(match_id) / "tracks.csv")
    end_data = st.get("end_data")
    kw = {"end_data": end_data} if end_data is not None else {}
    end_reads, end_meta = identity_endview.run(match_id, reader, teams, s, st["sel"], tracks=tracks, **kw)
    end_meta["pretrack"] = pre
    doc = _finish(match_id, reader, st["sc"], teams, s, st["sel"], st["casc"], st["timing"], st["t_crop"], load_s,
                  st["n_crops"], st["n_items"], end_reads, end_meta, pre, st["main_s"] + (time.time() - t0))
    (wd / SPLIT_STATE).unlink(missing_ok=True)
    return doc


@TM.part("writing the reads")
def pretrack(match_id: str, sc: pd.DataFrame, teams: dict, s: dict, sel: dict) -> tuple[pd.DataFrame, dict]:
    """FRC_IDENTITY_END_PRETRACK: tracks to tie end-view crops to on a match without earlier tracks. Writes this
    run's main-view reads (auto_reads.json, auto_read_scores.csv, end views not yet added) and runs the tracker on
    them (track.run, no identity sheet), then returns its tracks.csv rows. The tracker's files in data/out are
    overwritten when the track stage runs after identify, as it always does. Returns (tracks, meta)."""
    import contextlib
    import io

    from . import track

    t = time.time()
    s1 = dict(s, endview=0)
    write_outputs(match_id, sc, teams, s1, {"created": time.strftime("%Y-%m-%d %H:%M:%S"),
                                            "pretrack_interim": "main-view reads only; end views follow"})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        if cfg.offseason_match(match_id):
            offseason.colours(match_id)
        track.run(match_id, sheet=False, auto_identity=True)
    tr = pd.read_csv(out_dir(match_id) / "tracks.csv")
    return tr, {"seconds": round(time.time() - t, 1), "source": "tracker run inside identify on this run's "
                "main-view reads", "detected_rows": int((tr.status == "detected").sum())}


# ============================================================================ used by the tracker
def load_auto(match_id: str, read_margin: float | None = None) -> dict | None:
    """The automatic reads for the tracker: {"reads": [...], "scores": DataFrame | None, "settings", "file"};
    None when auto_reads.json is missing. read_margin (default: FRC_IDENTITY_MARGIN, else the file's) filters
    the reads (from the scores file when it is lower than the file's threshold)."""
    od = out_dir(match_id)
    p = od / READS_FILE
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    st = dict(doc.get("settings") or {})
    if read_margin is None:
        v = os.environ.get("FRC_IDENTITY_MARGIN")
        read_margin = float(v) if v not in (None, "") else float(st.get("read_margin", DEFAULTS["read_margin"]))
    v = os.environ.get("FRC_IDENTITY_FILL_MARGIN")
    st["fill_margin"] = float(v) if v not in (None, "") else float(st.get("fill_margin", DEFAULTS["fill_margin"]))
    from .identity_weak import effective

    scores = effective(pd.read_csv(od / SCORES_FILE)) if (od / SCORES_FILE).exists() else None
    if read_margin < float(st.get("read_margin", read_margin)) and scores is not None:
        # the scores file holds the field view alone: the end views' reads are only in the list
        seen = {(r["frame"], r["team"], r["u"], r["v"]) for r in doc["reads"]}
        reads = [r for r in doc["reads"] if r["margin"] >= read_margin] \
            + [r for r in reads_from_scores(scores, read_margin) if (r["frame"], r["team"], r["u"], r["v"]) not in seen]
    else:
        reads = [r for r in doc["reads"] if r["margin"] >= read_margin]
    st["read_margin_used"] = read_margin
    return {"reads": reads, "scores": scores, "settings": st, "file": str(p), "model": doc.get("model")}


def chain_votes(scores: pd.DataFrame, tr: pd.DataFrame, min_margin: float, iou_min: float = 0.6) -> dict:
    """Votes of scored crops along each slot: a crop with margin >= min_margin votes for its team on the slot
    whose assigned detection box (status detected) overlaps it best (IoU >= iou_min, same alliance).
    Returns {slot: {team: votes}}."""
    from collections import Counter

    votes = {s: Counter() for s in tr.slot.unique()}
    if scores is None or not len(scores):
        return votes
    sc = scores[scores.margin >= min_margin]
    trd = tr[tr.status == "detected"]
    at, slots, box = trd.groupby("frame").indices, trd.slot.to_numpy(), trd[["x0", "y0", "x1", "y1"]].to_numpy(float)
    for r in sc.itertuples():
        if r.frame not in at:
            continue
        rows = at[r.frame]
        x0, y0, x1, y1 = box[rows].T
        ix = np.clip(np.minimum(x1, r.x1) - np.maximum(x0, r.x0), 0, None) * \
            np.clip(np.minimum(y1, r.y1) - np.maximum(y0, r.y0), 0, None)
        iou = ix / ((x1 - x0) * (y1 - y0) + (r.x1 - r.x0) * (r.y1 - r.y0) - ix)
        k = int(np.argmax(iou))
        if iou[k] < iou_min:
            continue
        slot = slots[rows[k]]
        if (slot[0] == "R") != (r.alliance == "red"):
            continue
        votes[slot][int(r.pred)] += 1
    return votes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="match id, or several separated by commas (one model load)")
    ap.add_argument("--force", action="store_true")
    for k in ("step", "windows", "min_conf", "min_box_w", "max_overlap", "read_margin", "device", "batch", "model",
              "threads"):
        ap.add_argument("--" + k.replace("_", "-"), dest=k, type=type(DEFAULTS[k]), default=None)
    a = ap.parse_args()
    over = {k: getattr(a, k) for k in ("step", "windows", "min_conf", "min_box_w", "max_overlap", "read_margin",
                                       "device", "batch", "model", "threads")}
    for m in a.match.split(","):
        run(m, force=a.force, **over)


if __name__ == "__main__":
    main()
