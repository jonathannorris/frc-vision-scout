"""Score the project's own stages on finished synthetic frames against their exact truth.

    uv run python experiments/synthetic/score.py --frames data/work/synth_20261212/spike1/render_x/final [--skip-calibration]
        [--weights data/work/models/robot_pose.pt] [--picks none|truth]

Three checks, each written into <frames>/score.json:
  lens         AprilTags decoded in the frames (the pipeline's field_landmarks.detect_tags) against where the true
               camera puts their corners. Sub-pixel agreement shows the render reproduces the fitted lens.
  calibration  the pipeline's automatic first fit (field_landmarks.build_auto, then field.run) on the frames, with no
               knowledge of the true camera; reported as the camera's position error and the floor mapping error.
               --picks truth adds the six tower-upright picks the real Waterloo fit used, taken from the truth with
               1.5 px of noise (standing in for a person's clicks).
  detector     the live robot detector on each frame against the truth: recall and precision at confidence 0.3 with
               the project's own matching rule (detect_eval), bumper-point error in pixels and on the floor in feet.

The pipeline package is imported read-only; its outputs for the made-up match id go under <frames>/pipeline/.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FT = 3.28084


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--weights", default=str(ROOT / "data/work/models/robot_pose.pt"))
    ap.add_argument("--skip-calibration", action="store_true")
    ap.add_argument("--skip-detector", action="store_true")
    ap.add_argument("--picks", default="none", choices=["none", "truth"])
    ap.add_argument("--conf", type=float, default=0.3)
    a = ap.parse_args()

    fd = Path(a.frames).resolve()
    pd_ = fd / "pipeline"
    os.environ["FRC_OUT_DIR"] = str(pd_ / "out")
    os.environ["FRC_WORK_DIR"] = str(pd_ / "work")
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(HERE))
    import pandas as pd
    from frc_vision_scout import detect as D
    from frc_vision_scout import detect_eval as DE
    from frc_vision_scout import field as F
    from frc_vision_scout import field_geometry as G
    from frc_vision_scout import field_landmarks as FL
    from frc_vision_scout.config import out_dir, work_dir

    truth = json.loads((fd / "truth.json").read_text())
    cam_true = F.Camera.from_dict(truth["camera"])
    cal_true = F.Calibration("truth", cam_true, {})
    files = [fd / fr["file"] for fr in truth["frames"]]
    imgs = [cv2.imread(str(p)) for p in files]
    score = dict(frames=len(imgs), folder=str(fd.relative_to(ROOT)) if ROOT in fd.parents else str(fd))
    sp = fd / "score.json"
    if sp.exists():
        score = json.loads(sp.read_text()) | score

    # ---------------------------------------------------------------- lens: decoded tags vs true projection
    sub = imgs[:: max(1, len(imgs) // 24)]
    tags = FL.detect_tags(np.stack(sub))
    errs, per = [], {}
    for tid, t in tags.items():
        if tid not in G.TAGS:
            continue
        c3 = G.tag_corners(tid)
        e = [float(np.hypot(*(np.array(t[k]) - cam_true.project(c3[k][None])[0]))) for k in ("tl", "tr", "br", "bl")]
        per[tid] = dict(n=t["n_detections"], max_err_px=round(max(e), 3))
        errs += e
    score["lens"] = dict(tags_decoded=sorted(per), n_tags=len(per), corner_err_px=dict(
        median=round(float(np.median(errs)), 3), max=round(float(np.max(errs)), 3)) if errs else None, per_tag=per)
    print("lens:", json.dumps(score["lens"]["corner_err_px"]), "tags", sorted(per), flush=True)

    # ---------------------------------------------------------------- calibration: the pipeline's own first fit
    if not a.skip_calibration:
        mid = "synth_" + a.picks
        od, wd = out_dir(mid), work_dir(mid, "field")
        med = np.median(np.stack(sub), axis=0).astype(np.uint8)
        cv2.imwrite(str(od / "reference_field.png"), med)
        cv2.imwrite(str(od / "reference_prematch.png"), med)
        (wd / "tags.json").write_text(json.dumps({str(k): v for k, v in tags.items()}))
        if a.picks == "truth":
            rng = np.random.default_rng(0)
            keys = ["red_upright_near_top", "red_upright_near_bottom", "red_upright_far_top", "red_upright_far_bottom",
                    "blue_upright_far_bottom", "blue_upright_near_bottom"]
            pts = [[k, *(cam_true.project(G.landmark_xyz(k)[None])[0] + rng.normal(0, 1.5, 2)).round(1).tolist(), 3.0,
                    "from the truth with 1.5 px noise"] for k in keys]
            (od / "landmark_picks.json").write_text(json.dumps(dict(points=pts)))
        t0 = time.time()
        res = dict(picks=a.picks)
        try:
            FL.build_auto(mid, reuse_reference=True, verbose=False)
            cal = F.run(mid, loo=False)
            cam = F.Camera.from_dict(cal["camera"])
            gx, gy = np.meshgrid(np.linspace(0.5, G.FIELD_LENGTH - 0.5, 30), np.linspace(0.5, G.FIELD_WIDTH - 0.5, 15))
            P = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 0.10)]
            back = cam.to_plane_z(cam_true.project(P), 0.10)[:, :2]      # true pixel -> fitted camera -> floor
            d = np.hypot(*(back - P[:, :2]).T)
            res |= dict(ok=True, camera_position_error_ft=round(float(np.linalg.norm(cam.center - cam_true.center)) * FT, 2),
                        camera_m=np.round(cam.center, 2).tolist(), true_camera_m=np.round(cam_true.center, 2).tolist(),
                        fx=round(cam.fx, 1), true_fx=round(cam_true.fx, 1),
                        floor_error_ft=dict(median=round(float(np.median(d)) * FT, 3), p95=round(float(np.percentile(d, 95)) * FT, 3),
                                            max=round(float(d.max()) * FT, 3)),
                        fit_residual_px=cal["fit_summary"]["all"].get("residual_px"),
                        n_line_samples=cal["fit_summary"].get("n_fit_line_samples"))
        except Exception as e:  # noqa: BLE001
            res |= dict(ok=False, error=f"{type(e).__name__}: {e}"[:600])
        res["seconds"] = round(time.time() - t0, 1)
        score["calibration_" + a.picks] = res
        print("calibration:", json.dumps(res), flush=True)

    # ---------------------------------------------------------------- detector
    if not a.skip_detector:
        band = D.band_from_calibration(cal_true)
        det = D.YoloRobotDetector(weights=Path(a.weights), band=band)
        rows, t0 = [], time.time()
        for i in range(0, len(imgs), 4):
            for k, dets in enumerate(det.detect_batch(imgs[i:i + 4])):
                rows += [dict(frame=i + k, **d) for d in dets]
        dt = time.time() - t0
        df = pd.DataFrame(rows, columns=D.COLUMNS)
        df.to_csv(fd / "detections.csv", index=False)
        labels = {}
        for i, fr in enumerate(truth["frames"]):
            gts = []
            for r in fr["robots"]:
                if not r.get("in_view", True):
                    continue
                x0, y0, x1, y1 = r["box_visible"] or r["box_amodal"]
                ratio = r.get("visible_box_ratio")
                flag = "" if ratio is None or ratio > 0.6 else ("hidden" if ratio < 0.15 else "occ")
                gts.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, bx=r["bumper_uv"][0], by=r["bumper_uv"][1],
                                alliance=r["alliance"], flag=flag, slot=r["slot"], x=r["x"], y=r["y"]))
            labels[i] = gts
        out, R, Fp = DE.evaluate(df, labels, conf=a.conf)
        # floor error of matched bumper points, through the true camera, in feet
        d2 = df[df.conf >= a.conf]
        ferr = []
        for i, gts in labels.items():
            preds = d2[d2.frame == i].reset_index(drop=True)
            m, _ = DE.match_frame(gts, preds)
            for gi, pj in m:
                xy = cal_true.image_to_field([[preds.bx[pj], preds.by[pj]]], 0.10)[0]
                ferr.append(float(np.hypot(xy[0] - gts[gi]["x"], xy[1] - gts[gi]["y"])) * FT)
        res = {k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else int(v)) for k, v in out.items()}
        res |= dict(conf=a.conf, band=list(band) if band else None, weights=Path(a.weights).name,
                    floor_error_ft=dict(median=round(float(np.median(ferr)), 2), p90=round(float(np.percentile(ferr, 90)), 2)) if ferr else None,
                    seconds_per_frame=round(dt / max(1, len(imgs)), 3),
                    detections_any_conf=int(len(df)))
        score["detector"] = res
        print("detector:", json.dumps(res), flush=True)
        # contact sheet of the first frames with truth (white) and detections (alliance colour)
        for i in range(min(3, len(imgs))):
            im = imgs[i].copy()
            for g in labels[i]:
                cv2.rectangle(im, (int(g["x0"]), int(g["y0"])), (int(g["x1"]), int(g["y1"])), (255, 255, 255), 1)
                cv2.circle(im, (int(g["bx"]), int(g["by"])), 3, (255, 255, 255), -1)
            for _, p in d2[d2.frame == i].iterrows():
                c = (40, 40, 255) if p.alliance == "red" else (255, 120, 40)
                cv2.rectangle(im, (int(p.x0), int(p.y0)), (int(p.x1), int(p.y1)), c, 2)
                cv2.putText(im, f"{p.conf:.2f}", (int(p.x0), int(p.y0) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1)
            cv2.imwrite(str(fd / f"check_{i:05d}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 85])

    sp.write_text(json.dumps(score, indent=1, default=float))
    print("wrote", sp)


if __name__ == "__main__":
    main()
