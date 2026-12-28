"""side_median.py <event> <out.jpg> <qm[,qm...]>: on the PC, in ~/frc-rematch: the side views (rows 750-1080) as the median over the whole match: whoever drives disappears, a robot standing still all match stays, often with a readable number."""
import cv2, json, sys, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path.home() / "frc-rematch/code_first/src")); from frc_vision_scout.video import open_video
E, out = sys.argv[1:3]; B = Path.home() / "nas/Backup"; V = next(d for r in ("FRC 2026 Match Videos", "FRC Match Tracker Data/videos_r2_2026") for d in (B / r).glob(E + " -*")); T = []
for q in sys.argv[3].split(","):
    m = f"{E}_{q}"; p = next(z for z in V.glob(m + ".*") if z.suffix in (".mp4", ".webm", ".mkv")); v = open_video(p); a = json.load(open(f"data/out/{m}/overlay_summary.json"))["events"]["match_start"]; st = max(1, round(v.get(5) / 30)); hz = v.get(5) / st; F = []
    for s in np.linspace(2, 160, 31):
        v.set(1, int(a + s * hz) * st); ok, im = v.read()
        if ok: F.append(im[750:1080])
    if not F: print(m, "no frame could be read"); continue
    med = np.median(np.stack(F), 0).astype(np.uint8); t = json.load(open(f"data/out/{m}/match.json"))["teams"]; cv2.putText(med, f"{q}  blue {t['blue']}  red {t['red']}", (8, 26), 0, .8, (0, 255, 255), 2); T.append(med)
if T: cv2.imwrite(out, np.vstack(T), [1, 90])
