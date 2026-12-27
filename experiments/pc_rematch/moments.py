"""moments.py <event> <out folder> <qm:colour> ...: on the PC, in ~/frc-rematch. Neutral pictures for a look at a possible no-show: eight whole broadcast frames spread over the match, no boxes, no names but the schedule's three teams."""
import json, sys, cv2, numpy as np
from pathlib import Path
E, out = sys.argv[1], Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True); B = Path.home() / "nas/Backup"
V = next(d for r in ("FRC 2026 Match Videos", "FRC Match Tracker Data/videos_r2_2026") for d in (B / r).glob(E + " -*"))
for a in sys.argv[3:]:
    q, c = a.split(":"); m = f"{E}_{q}"; O = Path("data/out") / m; a0 = json.loads((O / "overlay_summary.json").read_text())["events"]["match_start"]; v = cv2.VideoCapture(str(next(z for z in V.glob(m + ".*") if z.suffix in (".mp4", ".webm", ".mkv")))); st = max(1, round(v.get(5) / 30)); hz = v.get(5) / st; T = []
    for s in (.5, 10, 24, 42, 68, 95, 125, 160):
        v.set(1, int(a0 + s * hz) * st); ok, im = v.read(); im = cv2.resize(im if ok else np.zeros((1080, 1920, 3), np.uint8), (1190, 669), interpolation=cv2.INTER_AREA); cv2.putText(im, f"{s:.0f} s", (8, 330), 0, .9, (0, 255, 255), 2); T.append(im)
    q2 = np.vstack([np.hstack(T[i:i + 2]) for i in range(0, 8, 2)]); b = np.zeros((56, q2.shape[1], 3), np.uint8); cv2.putText(b, f"{E[4:]} {q}  {c}  teams {json.loads((O / 'match.json').read_text())['teams'][c]}", (10, 40), 0, 1.2, (0, 255, 255), 2)
    cv2.imwrite(str(out / f"{E}_{q}_{c}.jpg"), np.vstack([b, q2]), [1, 88])
