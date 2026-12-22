"""fitall96.py <cams.json> <matches.txt> <out.json> <i/n>: side-view cameras of every listed Houston match from its own tags (10 frames); a camera moves a little between days"""
import sys, json, time, os, numpy as np, cv2
from frc_vision_scout import views as V, view_tags as VT
cv2.setNumThreads(1); C = json.load(open(sys.argv[1])); P = dict(blue=(0, 752, 935, 1080), red=(990, 752, 1920, 1080)); out = sys.argv[3]; O = json.load(open(out)) if os.path.exists(out) else {}; a, b = map(int, sys.argv[4].split("/"))
for q, m in enumerate(open(sys.argv[2]).read().split()[a::b]):
    if (m in O and any(f.get("ok") or f.get("rms_px") for f in O[m].values())) or m not in C: continue
    t0 = time.time(); cap = cv2.VideoCapture(C[m]["video"]); n = int(cap.get(7)); pic = {v: [] for v in P}; O[m] = {}
    for f in np.linspace(.1 * n, .88 * n, 6).astype(int):
        cap.set(1, int(f)); ok, im = cap.read()
        if ok:
            for v, (x0, y0, x1, y1) in P.items(): pic[v].append(im[y0:y1, x0:x1].copy())
    cap.release()
    for v, (x0, y0, x1, y1) in P.items():
        z = (x1 - x0, y1 - y0)
        try: f, _ = VT.place(pic[v], m, lambda t: V.fit_view(t, z, True, "cmp2026"), "cmp2026", z)
        except Exception as e: f = dict(ok=False, reason=repr(e)[:80])
        O[m][v] = {k: f.get(k) for k in ("ok", "dist_ok", "K", "dist", "rvec", "tvec", "camera_xyz_m", "rms_px")}
    print(m, {v: (f["ok"], f["rms_px"], f["camera_xyz_m"]) for v, f in O[m].items()}, round(time.time() - t0, 1), "s", flush=True)
    if q % 10 == 9: json.dump(O, open(out + ".tmp", "w"), default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)); os.rename(out + ".tmp", out)
json.dump(O, open(out + ".tmp", "w"), default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)); os.rename(out + ".tmp", out); print("DONE", len(O))
