"""viewstill86.py <sim key> <frame> <out.jpg>: the two alliance views of one frame with truth visible boxes (green,
team and visible pixels) and the view detections (yellow, confidence). Experiment 86."""
import sys

import cv2
import numpy as np
import pandas as pd

import lib86 as L
import score86 as S86
import views86 as V

m, f, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
from frc_vision_scout.video import iter_frames

for i, fr in iter_frames(m, start=f, stop=f + 1):
    img = fr.copy()
pt, sc, R, E, ev, cam, nh = S86.load_truth(m)
kind, VT = V.load_view_truth(m, E)
y0 = min(o["place"][1] for o in VT.values()) - 6
d = pd.read_csv(L.OUT / m / "view_detections.csv")
for r in d[(d.frame == f) & (d.conf >= 0.05)].itertuples():
    cv2.rectangle(img, (int(r.x0), int(r.y0)), (int(r.x1), int(r.y1)), (0, 230, 255), 2)
    cv2.putText(img, f"{r.conf:.2f}", (int(r.x0), int(r.y1) + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 230, 255), 1, cv2.LINE_AA)
for v, o in VT.items():
    for s in L.SLOTS:
        b = o["robots"][s]["box"][f]
        if np.isfinite(b[0]):
            team, px = R[s]["team"], int(o["robots"][s]["px"][f])
            cv2.rectangle(img, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (60, 220, 60), 1)
            cv2.putText(img, f"{team} {px}", (int(b[0]), int(b[1]) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (60, 220, 60), 1, cv2.LINE_AA)
cv2.imwrite(out, img[y0:], [cv2.IMWRITE_JPEG_QUALITY, 85])
print(out)
