"""lost_look.py: robots of one-camera matches whose name was "confirmed" in the first pass and no longer in the pass with the whole event's photos: enlarged pictures from exactly those stretches,
the largest seen boxes, spread over the time. One sheet per match; the team written on it is the name BOTH passes gave. On the PC."""
import cv2, json, sys
import numpy as np
from pathlib import Path
R = Path.home() / "frc-rematch"; V = next((Path.home() / "nas/Backup/FRC 2026 Match Videos").glob("2026onosh -*")); O = R / "first/lost"; O.mkdir(exist_ok=True); LEAST = 15; tot = {}
for d in sorted((R / "first/second/2026onosh-more").iterdir()):
    m = d.name; a = R / "first/before/2026onosh-more" / m
    A, B = (json.loads((p / "frames.json").read_text()) for p in (a, d)); T, U = (json.loads((p / "meta.json").read_text())["robots"] for p in (a, d)); rows = []
    p = next(z for z in V.glob(f"{m}.*") if z.suffix in (".mp4", ".webm")); v = None
    for s, t in A["tracks"].items():
        z = next((k for k in U if str(U[k]["team"]) == str(T[s]["team"])), None); u = B["tracks"][z]; x, y = t.get("id_state") or "", u.get("id_state") or ""
        L = [i for i in range(min(len(x), len(y))) if x[i] == "C" and y[i] != "C"]; G = sum(1 for i in range(min(len(x), len(y))) if x[i] != "C" and y[i] == "C")
        if L or G: tot[(m.split("_")[1], T[s]["team"], T[s].get("identity_method"))] = (round(len(L) / 30, 1), round(G / 30, 1))
        if len(L) / 30 < LEAST: continue
        c = [i for i in L if t["status"][i] == "d" and t["b0"][i] is not None]; parts = np.array_split(np.array(c), 8); im = []
        if v is None: v = cv2.VideoCapture(str(p)); st = max(1, round(v.get(5) / 30)); W = v.get(3) / 1920
        for q in parts:
            if not len(q): continue
            i = int(max(q, key=lambda i: (t["b2"][i] - t["b0"][i]) * (t["b3"][i] - t["b1"][i]))); f = i + A["tracks_f0"]; v.set(1, f * st); ok, fr = v.read()
            if not ok: continue
            b = [t[k][i] * W for k in ("b0", "b1", "b2", "b3")]; cx, cy, r = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, max(b[2] - b[0], b[3] - b[1]) * .62; H, WW = fr.shape[:2]
            g = fr[max(0, int(cy - r)):min(H, int(cy + r)), max(0, int(cx - r)):min(WW, int(cx + r))]; g = cv2.resize(g, (300, 300), interpolation=cv2.INTER_CUBIC); cv2.putText(g, f"f{f} {int(b[2]-b[0])}px", (4, 294), 0, .5, (0, 255, 255), 1); im.append(g)
        while len(im) < 8: im.append(np.zeros((300, 300, 3), np.uint8))
        bar = np.zeros((26, 1200, 3), np.uint8); cv2.putText(bar, f"{m} {s} {T[s]['team']}: {len(L)/30:.0f} s confirmed lost", (6, 19), 0, .6, (255, 255, 255), 1); rows += [bar, np.hstack(im[:4]), np.hstack(im[4:])]
    if rows: cv2.imwrite(str(O / f"{m}.jpg"), np.vstack(rows), [1, 88])
for k, w in sorted(tot.items(), key=lambda z: -z[1][0]): print(*k, "lost s", w[0], "won s", w[1])
print("lost", round(sum(w[0] for w in tot.values())), "won", round(sum(w[1] for w in tot.values())))
