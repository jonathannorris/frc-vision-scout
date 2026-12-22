"""detcpu95.py <match> <view step> <out.npz>: robot boxes without the graphics card: field picture from the pipeline's stored detections (every 3rd frame), alliance pictures by the 6-point model on the CPU
at every <view step>-th frame (full and half size). Same row format as infer95.py; the corner columns are left at the bumper point (never used)."""
import json, os, sys, time; import cv2, numpy as np, pandas as pd, torch
from ultralytics import YOLO
from frc_vision_scout import config as cfg, views as V
from frc_vision_scout.video import iter_frames_selected
from calm95 import calm
cv2.setNumThreads(1); torch.set_num_threads(2); m, st, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]; t0 = time.time()
ev = json.loads((cfg.out_dir(m) / "overlay_summary.json").read_text())["events"]; a, b = int(ev["match_start"]), int(ev["match_end"])
D = pd.read_csv(cfg.out_dir(m) / "detections.csv"); D = D[(D.frame % 3 == 0) & (D.frame >= a - 90) & (D.frame <= b) & (D.conf >= .25)]; F = np.zeros((len(D), 26), np.float32); F[:, 0] = D.frame; F[:, 2:6] = D[["x0", "y0", "x1", "y1"]]; F[:, 6] = D.conf; F[:, 7] = (D.alliance == "blue").astype(int)
for k in range(6): F[:, 8 + 3 * k] = D.bx; F[:, 9 + 3 * k] = D.by
F[:, 10] = 1; R = [F]; net = YOLO(os.environ["X95_BOX_WEIGHTS"]); lay = V._SPLIT; n = 0
for i, fr in iter_frames_selected(m, {f for f in range(0, b + 1, st) if f >= a}):
    calm(); fr = fr.copy()
    for x0, y0, x1, y1 in lay["masks"]: fr[max(540, y0):y1, x0:x1] = 0
    g = np.zeros((544, 1920, 3), np.uint8); g[:540] = fr[540:1080]; h = np.zeros((288, 960, 3), np.uint8); h[:270] = cv2.resize(fr[540:1080], (960, 270), interpolation=cv2.INTER_AREA); n += 1
    for band, im, s, sz in ((1, g, 1, 1920), (2, h, 2, 960)):
        r = net.predict(im, imgsz=sz, conf=.05, iou=.6, device="cpu", verbose=False)[0]; k = r.keypoints.data.numpy().reshape(-1, 18); q = np.c_[np.full(len(k), i), np.full(len(k), band), r.boxes.xyxy.numpy() * s, r.boxes.conf.numpy(), r.boxes.cls.numpy(), k].astype(np.float32)
        q[:, 8::3] *= s; q[:, 9::3] *= s; q[:, [3, 5]] += 540; q[:, 9::3] += 540; R.append(q)
np.savez_compressed(out + ".tmp.npz", rows=np.concatenate(R), start=a, end=b, f0=a, step=3); os.replace(out + ".tmp.npz", out); print(m, "field rows", len(F), "view frames", n, round(time.time() - t0), "s", flush=True)
