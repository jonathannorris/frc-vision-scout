"""three_seen.py <event> <qm:colour> ...: on the PC, in ~/frc-rematch: moments with three robots of one colour detected at once, at places on the field at least 1 m apart (a sign that nobody was absent). out=<folder>: the pictures of the longest such moments, the three boxes drawn."""
import sys, json, cv2, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, str(Path.home() / "frc-rematch/code_first/src")); from frc_vision_scout import field, video
E = sys.argv[1]; C = float(sys.argv[2]) if sys.argv[2][0] in "0." else .45
for a in [x for x in sys.argv[2:] if ":" in x]:
    q, c = a.split(":"); O = Path("data/out") / f"{E}_{q}"; d = pd.read_csv(O / "detections.csv"); S = json.loads((O / "overlay_summary.json").read_text()); s = S["events"]["match_start"]; hz = S["events"]["match_end"] / S["events_t"]["match_end"]
    cam = field.Camera.from_dict(json.loads((O / "calibration.json").read_text())["camera"]); g = np.array([[x, y, .1] for x in np.arange(0, 16.6, .5) for y in np.arange(0, 8.1, .5)]); u = cam.project(g)
    d = d[(d.alliance == c) & (d.conf >= C) & (d.frame >= s) & (d.frame <= s + 160 * hz)]; P = []
    for f, h in d.groupby("frame"):
        if len(h) < 3: continue
        K = []
        for r in h.sort_values("conf", ascending=False).itertuples():
            e = np.hypot(*(u - [(r.x0 + r.x1) / 2, r.y1 - 6]).T); i = int(np.nanargmin(e))
            if e[i] > 40: continue
            if all(np.hypot(*(g[i, :2] - k[0])) >= 1 for k in K): K.append((g[i, :2], r.conf, (r.x0, r.y0, r.x1, r.y1)))
        if len(K) >= 3: P.append((f, [(*map(float, k[0]), round(k[1], 2)) for k in K], [k[2] for k in K], min(k[1] for k in K)))
    R = []
    for f, p, b, w in P:
        t = (f - s) / hz
        if not R or t - R[-1][1] > 1: R.append([t, t, 1, p, f, b, w])
        else:
            R[-1][1] = t; R[-1][2] += 1
            if w > R[-1][6]: R[-1][3:] = [p, f, b, w]
    R.sort(key=lambda r: -r[2]); print(a, len(P), "frames with three;", [(round(r[0], 1), round(r[1], 1), r[2], r[3]) for r in R[:3]])
    o = next((x[4:] for x in sys.argv if x.startswith("out=")), None)
    if not o: continue
    Path(o).mkdir(parents=True, exist_ok=True); y0 = (json.loads((O / "match.json").read_text()).get("broadcast") or {}).get("field_y0") or 0; B = Path.home() / "nas/Backup"; T = []
    V = next(x for r in ("FRC 2026 Match Videos", "FRC Match Tracker Data/videos_r2_2026") for x in (B / r).glob(E + " -*")); v = video.open_video(next(z for z in V.glob(O.name + ".*") if z.suffix in (".mp4", ".webm", ".mkv"))); st = max(1, round(v.get(5) / 30))
    from frc_vision_scout.layout import normalise, spec_from
    spec = spec_from(json.loads((O / "match.json").read_text()).get("broadcast"))
    for r in R[:3]:
        v.set(1, int(r[4]) * st); ok, im = v.read()
        if not ok: print("no picture of frame", r[4]); continue
        if spec.field_tall:
            im = normalise(im, spec)
        for b in r[5]: cv2.rectangle(im, (int(b[0]) - 4, int(b[1] + y0) - 4), (int(b[2]) + 4, int(b[3] + y0) + 4), (255, 0, 255), 2)
        im = im[y0 + 140:y0 + 560]; cv2.putText(im, f"{q} {c} {(r[4] - s) / hz:.1f} s, {r[2]} frames", (8, 30), 0, .9, (0, 255, 255), 2); T.append(im)
    if T: cv2.imwrite(f"{o}/{q}_{c}.jpg", np.vstack(T), [1, 88])
