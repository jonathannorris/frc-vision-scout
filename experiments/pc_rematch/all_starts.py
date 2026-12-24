"""all_starts.py <event> <out.jpg> [seconds]: on the PC: one small frame of every match (90 s into the video unless told otherwise), to find where the camera changes."""
import re, sys, cv2, numpy as np
from pathlib import Path
B = Path.home() / "nas/Backup"; e, out = sys.argv[1:3]; t = float(sys.argv[3]) if len(sys.argv) > 3 else 90; d = next(x for r in ("FRC Match Tracker Data/videos_r2_2026", "FRC 2026 Match Videos") for x in (B / r).glob(e + " -*")); T = []
for p in sorted((p for p in d.iterdir() if p.suffix in (".mp4", ".webm", ".mkv")), key=lambda p: (0 if "_qm" in p.name else 1, "_f" in p.name, *map(int, re.findall(r"\d+", p.stem.split("_")[1])))):
    v = cv2.VideoCapture(str(p)); v.set(1, int(t * (v.get(5) or 30))); ok, im = v.read(); im = cv2.resize(im, (320, 180), interpolation=cv2.INTER_AREA) if ok else np.zeros((180, 320, 3), np.uint8); cv2.putText(im, p.stem.split("_")[1], (6, 170), 0, .7, (0, 255, 255), 2); T.append(im)
while len(T) % 8: T.append(T[0] * 0)
cv2.imwrite(out, np.vstack([np.hstack(T[i:i + 8]) for i in range(0, len(T), 8)]), [1, 85])
