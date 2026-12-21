"""A still of one simulated-match frame with truth and pipeline drawn on it (experiment 86).

    python still86.py <sim key> <frame> <out.jpg> [x0 y0 x1 y1 [zoom]]

Field picture rows 0-539 (canonical frame). Green = truth visible box with the truth team and share visible; yellow =
detector box with confidence (>= 0.05); white dot and label = the pipeline's track position (projected through the
pipeline's own camera fit is not needed: tracks.csv carries u_px, v_px) with the team it shows and its state
(d detection, v alliance camera, c estimated).
"""
import sys

import cv2
import numpy as np
import pandas as pd

import lib86 as L
import score86 as S86


def main():
    m, f, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    crop = [int(v) for v in sys.argv[4:8]] if len(sys.argv) >= 8 else None
    zoom = float(sys.argv[8]) if len(sys.argv) >= 9 else 1.0
    from frc_vision_scout.video import iter_frames

    img = None
    for i, fr in iter_frames(m, start=f, stop=f + 1):
        img = fr[:540].copy()
    pt, sc, R, E, ev, cam, nh = S86.load_truth(m)
    od = L.OUT / m
    if zoom != 1.0 and crop:
        x0, y0, x1, y1 = crop
        img = cv2.resize(img[y0:y1, x0:x1], None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
        ox, oy = x0, y0
    else:
        ox = oy = 0
        zoom = 1.0

    def P(x, y):
        return int(round((x - ox) * zoom)), int(round((y - oy) * zoom))
    det = pd.read_csv(od / "detections.csv")
    for d in det[(det.frame == f) & (det.conf >= 0.05)].itertuples():
        cv2.rectangle(img, P(d.x0, d.y0), P(d.x1, d.y1), (0, 230, 255), 1)
        cv2.putText(img, f"{d.conf:.2f}", P(d.x0, d.y1 + 11), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 230, 255), 1, cv2.LINE_AA)
    for s in L.SLOTS:
        b = R[s]["bv"][f]
        if np.isfinite(b[0]):
            cv2.rectangle(img, P(b[0], b[1]), P(b[2], b[3]), (60, 220, 60), 1)
            cv2.putText(img, f"{R[s]['team']} {R[s]['vis_frac'][f]:.2f}", P(b[0], b[1] - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (60, 220, 60), 1, cv2.LINE_AA)
    if (od / "tracks.csv").exists():
        tr = pd.read_csv(od / "tracks.csv", low_memory=False)
        for t in tr[tr.frame == f].itertuples():
            if not np.isfinite(t.u_px):
                continue
            st = getattr(t, "pos_state", "") or t.status[:1]
            cv2.circle(img, P(t.u_px, t.v_px), 3, (255, 255, 255), -1)
            cv2.putText(img, f"{'' if pd.isna(t.team) else int(t.team)} {st}", P(t.u_px + 5, t.v_px + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(out, img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(out, img.shape)


if __name__ == "__main__":
    main()
