"""view_right.py <venue/out> <event> [match ...]: on the PC. Where in the match does the screen NOT show the fitted view: the field picture is set against the median of the match's own middle, every 6 frames in the first 30 s and every 45 after,
as the correlation of the edge pictures (320 wide). A run of low values = another camera, a zoom, another screen. Prints first right frame and later holes. Reads only."""
import cv2, json, sys, numpy as np
from pathlib import Path
from frc_vision_scout.batch import match_order_key
from frc_vision_scout.layout import FieldMap, spec_from
cv2.setNumThreads(1); O, e = Path(sys.argv[1]), sys.argv[2]; W = sys.argv[3:]; root = Path.home() / "nas/Backup/FRC Match Tracker Data/videos_r2_2026"
def edge(i): g = cv2.GaussianBlur(cv2.cvtColor(i, cv2.COLOR_BGR2GRAY), (3, 3), 0).astype(np.float32); m = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)); return np.minimum(m, 120)
def ncc(a, b): a = a - a.mean(); b = b - b.mean(); return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))
for d in sorted(O.glob(e + "_*"), key=lambda p: match_order_key(p.name)):
    m = d.name.split("_")[1]
    if (W and m not in W) or not (d / "calibration.json").exists(): continue
    ev = json.loads((d / "overlay_summary.json").read_text())["events"]; a, b = ev["match_start"], ev["match_end"]
    pixels = FieldMap(spec_from(json.loads((d / "match.json").read_text()).get("broadcast")))
    h = pixels.last - pixels.first if pixels.scale != 1 else json.loads((d / "calibration.json").read_text())["image_size"][1]
    c = cv2.VideoCapture(str(next(root.glob(f"{e} -*/{d.name}.mp4")))); st = max(1, round(c.get(5) / 30)); G = lambda i: cv2.resize(i[pixels.first:pixels.first + h], (640, round(640 * h / i.shape[1])), interpolation=cv2.INTER_AREA)
    want = sorted(set(range(a, a + 900, 6)) | set(range(a + 900, b, 45))); V = {}; n = -1; c.set(1, a * st); n = a * st - 1
    for f in want:
        while n < f * st - 1: c.grab(); n += 1
        ok, i = c.read(); n += 1
        if not ok: break
        V[f] = G(i)
    mid = [V[f] for f in V if f > a + 1200][::3]; M = edge(np.median(np.array(mid), 0).astype(np.uint8)); S = {f: ncc(edge(i), M) for f, i in V.items()}; ref = float(np.median([S[f] for f in S if f > a + 900])); bad = [f for f in S if S[f] < .72 * ref]; R = []
    for f in bad:
        if R and f - R[-1][1] <= 46: R[-1][1] = f
        else: R.append([f, f])
    print(m, "start", a, "end", b, "ref %.2f" % ref, "min after start %.2f" % min(S.values()), "NOT RIGHT" if R else "right all match", [(x, y, round((y - a) / 30, 1)) for x, y in R], flush=True)
