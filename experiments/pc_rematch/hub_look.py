"""hub_look.py <event> <out folder> <qm:colour> ...: on the PC, in ~/frc-rematch. Neutral pictures round one hub, no boxes, no names: every second before the start, and up to four drives of other robots through the lane behind
that hub (on the far side from the camera), each as three pictures: before, behind, after. Prints how many drives there were."""
import csv, json, sys, cv2, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path.home() / "frc-rematch/code_first/src")); from frc_vision_scout import field, video
E, out = sys.argv[1], Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True); V = next(d for r in ("FRC 2026 Match Videos", "FRC Match Tracker Data/videos_r2_2026") for d in (Path.home() / "nas/Backup" / r).glob(E + " -*")); HX = {"red": 11.916, "blue": 4.625}
for a in sys.argv[3:]:
    q, c = a.split(":"); m = f"{E}_{q}"; O = Path("data/out") / m; mj = json.loads((O / "match.json").read_text()); y0 = (mj.get("broadcast") or {}).get("field_y0") or 0
    cam = field.Camera.from_dict(json.loads((O / "calibration.json").read_text())["camera"]); far = cam.center[1] > 4.03; hx = HX[c]; a0 = json.loads((O / "overlay_summary.json").read_text())["events"]["match_start"]
    lane = (.3, 3.3) if far else (4.75, 7.8); g = np.array([[hx + dx, y, z] for dx in (-2.6, 2.6) for y in (0, 8.07) for z in (0, 1.9)], float); p = cam.project(g); x1, x2 = int(max(0, p[:, 0].min())), int(min(1920, p[:, 0].max())); y1, y2 = int(max(0, p[:, 1].min())), int(min(540, cam.project(np.array([[hx, 6.6 if far else 1.5, 0]], float))[0][1]))
    if (mj.get("broadcast") or {}).get("field_tall"):
        from frc_vision_scout.layout import FieldMap, spec_from

        pixels = FieldMap(spec_from(mj["broadcast"]))
        x1, y1 = map(round, pixels.to_frame(x1, y1))
        x2, y2 = map(round, pixels.to_frame(x2, y2))
        x1, x2 = max(0, x1), min(1920, x2)
    T = {}
    for r in csv.DictReader(open(O / "tracks.csv")):
        if r["x_m"] not in ("", "nan") and int(r["frame"]) >= a0: T.setdefault(r["slot"], []).append((int(r["frame"]), float(r["x_m"]), float(r["y_m"]), r["status"]))
    D = []
    for s, L in T.items():
        side, last = 0, None
        for f, x, y, st in L:
            k = 1 if x > hx + 1.1 else -1 if x < hx - 1.1 else 0; inl = lane[0] < y < lane[1]
            if k and inl:
                if side == -k and last and f - last[0] < 120 and mid is not None: D.append((last[0], mid[0], f, mid[1], s))
                side, last, mid = k, (f, y), None
            elif not inl: side, last, mid = 0, None, None
            elif side: mid = min([z for z in (mid, (f, y, abs(x - hx))) if z], key=lambda z: z[2])
    D.sort(key=lambda d: d[3]); pick = [D[int(i)] for i in np.unique(np.linspace(0, len(D) - 1, min(4, len(D))).round())] if D else []
    v = video.open_video(next(z for z in V.glob(m + ".*") if z.suffix in (".mp4", ".webm", ".mkv"))); st = max(1, round(v.get(5) / 30)); hz = v.get(5) / st
    def cut(f, t):
        v.set(1, max(0, f) * st); ok, im = v.read(); im = im[y0 + y1:y0 + y2, x1:x2]; k = 780 / im.shape[1]; im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC); cv2.putText(im, t, (8, 26), 0, .8, (0, 255, 255), 2); return im
    n = int(a0 / hz); W = [cut(round(a0 - hz * i), f"{i} s before the start") for i in np.unique(np.linspace(n, 0, 6).astype(int))[::-1]]
    for i, (f0, f1, f2, y, s) in enumerate(pick): W += [cut(f0, f"drive {i+1}: before, {(f0-a0)/hz:.0f} s"), cut(f1, "behind the hub"), cut(f2, "after")]
    h = min(w.shape[0] for w in W); W = [w[:h] for w in W]; W += [np.zeros_like(W[0])] * (-len(W) % 3); b = np.zeros((50, 2340, 3), np.uint8); cv2.putText(b, f"{q}  {c}  teams {mj['teams'][c]}", (10, 36), 0, 1.1, (0, 255, 255), 2)
    cv2.imwrite(str(out / f"{q}_{c}.jpg"), np.vstack([b] + [np.hstack(W[i:i + 3]) for i in range(0, len(W), 3)]), [1, 90]); print(a, "drives behind the hub", len(D), "at y", [round(d[3], 1) for d in D][:12], "seconds before the start", n)
