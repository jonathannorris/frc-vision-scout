"""Build the robot-detector training set and fine-tune a YOLO pose model (box + bumper-centre keypoint).

Procedure (repeat per event/camera; run from the project root):

1. Background:  `python -m frc_vision_scout.detect_train background --match qm31`
   Temporal median of ~280 frames over the match -> data/work/<match>/detect/bg_full.png.
   Used to paint out "ignore" regions in training images and by the classical fallback detector.

2. Hand labels: render gridded crops of frames that are NOT in the evaluation set
   (`python -m frc_vision_scout.detect_viz FRAME x0 y0 x1 y1 scale step` or the batch renderer used for
   qm31, frames 262 + 125k) and write robots into data/work/<match>/detect/train_labels_src.py as
   (alliance, x0, y0, x1, y1, bx, by, flag) in full-frame px. (bx,by) = bumper-ring centre.
   flag "" / "occ" / "blur" / "noall" -> trained as a robot of the given alliance;
   flag "ign" -> region painted with the background image (ambiguous; not trained either way).
   For qm31 the classical colour detector (detect_classical.py) reached only ~78% recall / 55%
   precision on the eval set, too noisy to use as pseudo-labels, so all labels are hand-marked
   (33 frames, ~170 robots).

3. Dataset:     `python -m frc_vision_scout.detect_train dataset --match qm31`
   Each labelled frame f contributes frames f-2, f, f+2 with the same labels (robots move a few
   px in 2 frames), giving extra blur/ball/person variation. The field-view band
   y in [CROP_Y0, CROP_Y1) is cut into 4 overlapping 640x320 tiles at native resolution (training
   on the whole 1920-wide band at imgsz 1280 was too slow / memory-bound on MPS). At inference the
   whole 1920x320 band is fed at imgsz 1920 (same pixel scale). YOLO-pose format, 2 classes
   (0 red, 1 blue), 1 keypoint (bumper centre; visibility 0 if it lies outside the tile).
   -> data/work/<match>/detect/yolo/

4. Train:       `python -m frc_vision_scout.detect_train train --match qm31 [--epochs 100] [--device cpu|mps]`
   Fine-tunes yolo11n-pose.pt (COCO weights, downloaded once into data/work/models/) on the CPU
   (~25 s/epoch on the M4; MPS training hung / crawled under memory pressure here), imgsz 640, with
   hue augmentation nearly off (alliance colour is the class) and left-right flips.
   Best weights copied to data/work/models/robot_pose_<match>.pt; detect.py loads
   data/work/models/robot_pose.pt (copy/symlink the one to use).

Steps 3-4 together: `python -m frc_vision_scout.detect_train all --match qm31`.

Combined training over several matches (what the installed v2 detector is; README "Detector"):

    python -m frc_vision_scout.detect_train dataset --match qm31,qm27 --name detect
    python -m frc_vision_scout.detect_train train --match qm31,qm27 --name detect \
        --base data/work/models/robot_pose_v1.pt --epochs 40 --close-mosaic 10 --no-install
    python -m frc_vision_scout.detect_eval --match qm27 --labels eval_labels_ext.json \
        --compare data/work/models/robot_pose.pt data/work/models/robot_pose_detect.pt

`dataset` with several matches refuses to build (check_eval_separation) if any training frame, with its
+-2 offsets, is within MIN_EVAL_GAP frames of a frame in that match's eval_labels*.json. The set goes to
data/work/combined/<name>/yolo (val = every 10th labelled frame), the weights to
data/work/models/robot_pose_<name>.pt; --no-install leaves robot_pose.pt alone until the comparison
says the new weights are better on every match.
"""
from __future__ import annotations

import argparse
import runpy
import shutil

import cv2
import numpy as np

from .config import WORK_DIR, work_dir
from .video import iter_frames

CROP_Y0, CROP_Y1 = 176, 496  # band of the field view that contains every robot (320 px)
CLASSES = ["red", "blue"]
TILE_W = 640                       # training tiles: 640 x 320 at native resolution
TILE_X = (0, 427, 853, 1280)       # overlapping tile offsets covering the 1920-px width
MODELS_DIR = WORK_DIR / "models"


def compute_background(match_id: str, step: int = 18) -> np.ndarray:
    frames = [f[:540] for _, f in iter_frames(match_id, step=step, start=200)]
    A = np.stack(frames)
    bg = np.empty(A.shape[1:], np.uint8)
    for y in range(0, A.shape[1], 60):
        bg[y:y + 60] = np.median(A[:, y:y + 60], axis=0)
    out = work_dir(match_id, "detect") / "bg_full.png"
    cv2.imwrite(str(out), bg)
    return bg


def load_src_labels(path) -> dict[int, list[dict]]:
    L = runpy.run_path(str(path))["L"]
    return {int(f): [dict(alliance=a, x0=x0, y0=y0, x1=x1, y1=y1, bx=bx, by=by, flag=fl)
                     for a, x0, y0, x1, y1, bx, by, fl in rs] for f, rs in L.items()}


EVAL_FILES = ("eval_labels.json", "eval_labels2.json", "eval_labels_ext.json")
MIN_EVAL_GAP = 45   # frames: no training image may be this close to an eval frame of the same match
# Blind test frames of the generalisation study (data/work/generalisation/detect/<match>/frames.json): no training
# image may lie within +-MIN_TEST_GAP_S seconds of one (analysis frames, the match's own frame rate).
TEST_FRAMES_DIR = WORK_DIR / "generalisation" / "detect"
MIN_TEST_GAP_S = 5.0


def eval_frames(match_id: str) -> set[int]:
    import json

    d = work_dir(match_id, "detect")
    out = set()
    for name in EVAL_FILES:
        if (d / name).exists():
            out |= {int(k) for k in json.loads((d / name).read_text())}
    return out


def test_frames(match_id: str) -> set[int]:
    """Frames of the match in the generalisation study's blind test set (empty if the match is not in it)."""
    import json

    p = TEST_FRAMES_DIR / match_id / "frames.json"
    return {int(f) for f in json.loads(p.read_text())["frames"]} if p.exists() else set()


def min_test_gap_frames(match_id: str) -> int:
    """Smallest allowed |training image - test frame| in analysis frames: strictly more than MIN_TEST_GAP_S s."""
    import math

    from .config import match_fps_fraction

    return math.floor(MIN_TEST_GAP_S * float(match_fps_fraction(match_id))) + 1


def check_eval_separation(match_id: str, frames, offsets=(-2, 0, 2)) -> int:
    """Raise if any training image (frame + offset) is within MIN_EVAL_GAP of an eval frame, or within
    MIN_TEST_GAP_S seconds of a generalisation test frame. Returns the smallest gap to an eval frame."""
    imgs = [f + o for f in frames for o in offsets]
    T = sorted(test_frames(match_id))
    if T and imgs:
        need = min_test_gap_frames(match_id)
        tgap = min(abs(i - t) for i in imgs for t in T)
        if tgap < need:
            raise ValueError(f"{match_id}: a training image is {tgap} frames from a test frame (< {need}, "
                             f"{MIN_TEST_GAP_S} s)")
    E = sorted(eval_frames(match_id))
    if not E:
        return 10 ** 9
    gap = min(abs(i - e) for i in imgs for e in E)
    if gap < MIN_EVAL_GAP:
        raise ValueError(f"{match_id}: a training image is {gap} frames from an eval frame (< {MIN_EVAL_GAP})")
    return gap


def build_dataset(match_id: str, offsets=(-2, 0, 2), val_every: int = 6, root=None, clear: bool = True):
    """Write the tiles of one match into root (default data/work/<match>/detect/yolo).
    Several matches can share one root (clear=False after the first); see build_combined.
    The label file may set OFFSETS (tuple, overrides `offsets`) and VAL (frames that go to the validation split
    instead of every val_every-th frame). The band is the match's detect_band() (match.json, default 176-496);
    tiles are 640 x band height at native resolution."""
    from .detect import detect_band

    d = work_dir(match_id, "detect")
    bg = cv2.imread(str(d / "bg_full.png"))
    if bg is None:
        bg = compute_background(match_id, step=36)
    src = runpy.run_path(str(d / "train_labels_src.py"))
    labels = load_src_labels(d / "train_labels_src.py")
    offsets = tuple(src.get("OFFSETS", offsets))
    gap = check_eval_separation(match_id, labels, offsets)
    print(f"{match_id}: {len(labels)} labelled frames, offsets {offsets}, nearest eval frame {gap} frames away")
    root = root or d / "yolo"
    if clear and root.exists():
        shutil.rmtree(root)
    for s in ("train", "val"):
        (root / "images" / s).mkdir(parents=True, exist_ok=True)
        (root / "labels" / s).mkdir(parents=True, exist_ok=True)
    val = src.get("VAL")
    want = {}
    for k, f in enumerate(sorted(labels)):
        if val is not None:
            split = "val" if f in val else "train"
        else:
            split = "val" if k % val_every == val_every - 1 else "train"
        for o in offsets:
            want[f + o] = (f, split)
    CROP_Y0, CROP_Y1 = detect_band(match_id)
    H, W = CROP_Y1 - CROP_Y0, 1920
    n = 0
    for i, fr in iter_frames(match_id, start=min(want), stop=max(want) + 1):
        if i not in want:
            continue
        f, split = want[i]
        img = fr[:540].copy()
        for r in labels[f]:
            if r["flag"] == "ign":
                x0, y0, x1, y1 = r["x0"], r["y0"], r["x1"], r["y1"]
                img[y0:y1, x0:x1] = bg[y0:y1, x0:x1]
        img = img[CROP_Y0:CROP_Y1]
        for tx in TILE_X:
            lines = []
            for r in labels[f]:
                if r["flag"] == "ign":
                    continue
                x0, y0 = max(r["x0"], tx), max(r["y0"], CROP_Y0)
                x1, y1 = min(r["x1"], tx + TILE_W), min(r["y1"], CROP_Y1)
                if x1 - x0 < 0.4 * (r["x1"] - r["x0"]) or x1 - x0 < 12:
                    continue  # mostly outside this tile
                if y1 - y0 < 0.4 * (r["y1"] - r["y0"]) or y1 - y0 < 12:
                    continue  # mostly above / below the band
                cx, cy = ((x0 + x1) / 2 - tx) / TILE_W, ((y0 + y1) / 2 - CROP_Y0) / H
                bw, bh = (x1 - x0) / TILE_W, (y1 - y0) / H
                if tx <= r["bx"] < tx + TILE_W and CROP_Y0 <= r["by"] < CROP_Y1:
                    kp = f"{(r['bx'] - tx) / TILE_W:.6f} {(r['by'] - CROP_Y0) / H:.6f} 2"
                else:
                    kp = "0 0 0"
                c = CLASSES.index(r["alliance"])
                lines.append(f"{c} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f} {kp}")
            name = f"{match_id}_{i:05d}_x{tx}"
            cv2.imwrite(str(root / "images" / split / f"{name}.jpg"), img[:, tx:tx + TILE_W],
                        [cv2.IMWRITE_JPEG_QUALITY, 95])
            (root / "labels" / split / f"{name}.txt").write_text("\n".join(lines) + "\n")
            n += 1
    yaml = root / "data.yaml"
    yaml.write_text(
        f"path: {root}\ntrain: images/train\nval: images/val\n"
        f"kpt_shape: [1, 3]\nflip_idx: [0]\nnames:\n  0: red\n  1: blue\n")
    print(f"wrote {n} images to {root}")
    return yaml


def combined_dir(name: str):
    if not name or name in (".", "..") or "/" in name or "\\" in name:      # build_combined empties the folder
        raise ValueError(f"the set's name must be one plain folder name, not {name!r}")
    return WORK_DIR / "combined" / name


def build_combined(matches: list[str], name: str = "detect", offsets=(-2, 0, 2), val_every: int = 10):
    """One YOLO dataset from several matches' train_labels_src.py -> data/work/combined/<name>/yolo."""
    root = combined_dir(name) / "yolo"
    if root.exists():
        shutil.rmtree(root)
    yaml = None
    for k, m in enumerate(matches):
        yaml = build_dataset(m, offsets, val_every, root=root, clear=False)
    return yaml


def train(match_id: str, epochs: int = 100, base: str = "yolo11n-pose.pt", imgsz: int = 640,
          batch: int = 16, device: str = "cpu", install: bool = True, workers: int = 2,
          data_root=None, close_mosaic: int = 15, out_name: str | None = None, hyp: dict | None = None):
    """Fine-tune `base` (a file name in data/work/models/ or a path, e.g. the current robot_pose.pt)
    on data_root/yolo/data.yaml (default data/work/<match>/detect). With install=False the result is
    only saved as robot_pose_<out_name>.pt, so it can be evaluated before detect.py uses it.
    hyp: ultralytics train() overrides of the augmentation settings below (e.g. {"scale": 0.5})."""
    from pathlib import Path

    from .detect import LAYOUT_WEIGHTS

    dst = MODELS_DIR / f"robot_pose_{out_name or match_id}.pt"
    if not install and dst.name in LAYOUT_WEIGHTS.values() and dst.exists():      # before the hours of training
        raise ValueError(f"{dst.name} is in use for its broadcast layout; give the new weights another --name")
    from ultralytics import YOLO

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    base_path = Path(base) if Path(base).exists() else MODELS_DIR / base
    model = YOLO(str(base_path) if base_path.exists() else base)
    if not base_path.exists() and isinstance(model.ckpt_path, str):
        shutil.copy(model.ckpt_path, base_path)
    data_root = Path(data_root) if data_root else work_dir(match_id, "detect")
    yaml = data_root / "yolo" / "data.yaml"
    args = dict(hsv_h=0.005, hsv_s=0.4, hsv_v=0.35, fliplr=0.5, degrees=0.0, translate=0.1, scale=0.35,
                mosaic=1.0, close_mosaic=close_mosaic, mixup=0.0, patience=0, seed=0, deterministic=False,
                plots=False, verbose=False)
    args.update(hyp or {})
    res = model.train(
        data=str(yaml), epochs=epochs, imgsz=imgsz, batch=batch, device=device, workers=workers,
        project=str(data_root / "runs"), name="pose", exist_ok=True, **args)
    best = data_root / "runs" / "pose" / "weights" / "best.pt"
    last = best.with_name("last.pt")
    src = last  # tiny val set -> best.pt selection is noisy; ship last epoch
    shutil.copy(src, dst)
    if install:
        shutil.copy(src, MODELS_DIR / "robot_pose.pt")
    print("saved", dst, "(installed as robot_pose.pt)" if install else "(not installed)")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["background", "dataset", "train", "all"])
    ap.add_argument("--match", default="qm31", help="one match, or several comma-separated (combined set)")
    ap.add_argument("--name", default="detect", help="combined set name -> data/work/combined/<name>/")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--base", default="yolo11n-pose.pt", help="file in data/work/models/ or a path")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--close-mosaic", type=int, default=15)
    ap.add_argument("--no-install", action="store_true", help="do not overwrite robot_pose.pt")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--hyp", nargs="*", default=[], metavar="KEY=VALUE",
                    help="ultralytics train overrides, e.g. scale=0.5 lr0=0.002 (numbers parsed as float)")
    a = ap.parse_args()
    matches = a.match.split(",")
    multi = len(matches) > 1
    if a.step == "background":
        for m in matches:
            compute_background(m, step=36)
    if a.step in ("dataset", "all"):
        build_combined(matches, a.name) if multi else build_dataset(a.match)
    if a.step in ("train", "all"):
        hyp = {}
        for kv in a.hyp:
            k, v = kv.split("=", 1)
            try:
                v = float(v) if "." in v or "e" in v else int(v)
            except ValueError:
                pass
            hyp[k] = v
        train(matches[0], a.epochs, a.base, device=a.device, install=not a.no_install, workers=a.workers,
              data_root=combined_dir(a.name) if multi else None, close_mosaic=a.close_mosaic,
              out_name=f"{a.name}" if multi else None, batch=a.batch, hyp=hyp)


if __name__ == "__main__":
    main()
