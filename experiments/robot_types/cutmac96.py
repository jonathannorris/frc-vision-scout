"""cutmac96.py <jobs.pkl> <out dir> <order.txt>: the cutting half of cut96.py for the Mac: one process, one decoder thread, seeks to each window, no model. Heading crops are kept as small PNGs; the PC's CPU reads them (net96.py)."""
import os, sys, pickle, time, subprocess, re
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "threads;1"; os.nice(19)
import numpy as np, cv2
WORK = os.environ.get("FVS_WORK") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../data/work"); sys.path.insert(0, WORK + "/exp95_orientation_20261222/scripts"); from orient95 import Cam, Z_C
cv2.setNumThreads(1); PXM, W, H, CX, CY = 64., 120, 84, 60, 58; J = pickle.load(open(sys.argv[1], "rb")); OUT = sys.argv[2]; os.makedirs(OUT, exist_ok=True)
def calm():
    while True:
        f = int(re.search(r"(\d+)%", subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True).stdout).group(1)); l = os.getloadavg()[0]; s = os.statvfs(WORK); g = s.f_bavail * s.f_frsize / 2**30
        if f >= 30 and l <= 7 and g > 6: return
        print("pause", f, "% free, load", round(l, 1), "disk", round(g), "GB", flush=True); time.sleep(20)
def crop(im, x0, y0, x1, y1, lim):
    X0, Y0, X1, Y1 = (int(round(q)) for q in (x0, y0, x1, y1)); a = np.full((Y1 - Y0, X1 - X0, 3), 90, np.uint8); a0, b0, a1, b1 = max(X0, lim[0]), max(Y0, lim[1]), min(X1, lim[2]), min(Y1, lim[3])
    if a1 > a0 and b1 > b0: a[b0 - Y0:b1 - Y0, a0 - X0:a1 - X0] = im[b0:b1, a0:a1]
    return a
SHARE = os.environ.get("FRC_SHARE_DIR") or os.path.expanduser("~/nas/Backup")      # the paths in the jobs file were written on the PC
PANE = dict(split={1: (0, 540, 956, 1080), 2: (964, 540, 1920, 1080)}, cmp2026={2: (0, 752, 935, 1080), 1: (990, 752, 1920, 1080)})
for m in open(sys.argv[3]).read().split():
    out = f"{OUT}/{m}.pkl"
    if os.path.exists(out) or m not in J: continue
    calm(); t0 = time.time(); j = J[m]; fc = Cam(j["cal"]); dy = int((j["broadcast"] or {}).get("field_y0", 0) or 0); h, V = j["H"], j["V"]; lay = PANE.get(j["layout"], {}); FL = (0, dy, 1920, 700 if dy == 160 else dy + 540)
    xyz = np.c_[h[:, 3:5], np.full(len(h), Z_C)].astype(float); uv = fc.project(xyz) + [0, dy]; e = xyz[:, :2] - fc.C[:2]; rg = np.linalg.norm(e, axis=1); sd = np.c_[-e[:, 1], e[:, 0]] / rg[:, None]; P = lambda s: fc.project(np.c_[xyz[:, :2] + s * .5 * sd, np.full(len(h), Z_C)]); ppm = np.linalg.norm(P(1) - P(-1), axis=1); az, dep = np.degrees(np.arctan2(e[:, 1], e[:, 0])), np.degrees(np.arctan2(fc.C[2] - Z_C, rg))
    field = None
    if (j["broadcast"] or {}).get("field_tall"):
        from frc_vision_scout.layout import FieldMap, spec_from

        field = FieldMap(spec_from(j["broadcast"]))
        FL = (0, field.first, 1920, field.last)
        uv = np.column_stack(field.to_frame(*uv.T))
        ppm = ppm / field.scale
    want = {}
    for i, f in enumerate(h[:, 0].astype(int)): want.setdefault(f, []).append(("H", i))
    for i, f in enumerate(V[:, 0].astype(int)): want.setdefault(f, []).append(("V", i))
    cap = cv2.VideoCapture(re.sub(r"^/home/[^/]+/nas/Backup(?=/)", lambda _: SHARE, j["video"]), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    if not cap.isOpened(): print(m, "NOT OPENED", flush=True); continue
    k = 2 if cap.get(5) > 45 else 1; pos = 0; hc = [None] * len(h); vj = [None] * len(V)
    for f in sorted(want):
        g = f * k
        if g - pos > (150 if k == 1 else 300): cap.set(cv2.CAP_PROP_POS_FRAMES, g); pos = g
        while pos < g: cap.grab(); pos += 1
        ok, im = cap.read(); pos += 1
        if not ok: break
        for c, i in want[f]:
            if c == "H":
                if not np.isfinite([*uv[i], ppm[i]]).all(): continue
                q = ppm[i] / PXM; x0, y0 = uv[i, 0] - CX * q, uv[i, 1] - CY * q; hc[i] = cv2.imencode(".png", cv2.resize(crop(im, x0, y0, x0 + W * q, y0 + H * q, FL), (W, H), interpolation=cv2.INTER_AREA if q > 1 else cv2.INTER_CUBIC))[1].tobytes()
            else:
                _, s, vw, a, b, c_, d = V[i][:7]
                if not vw:
                    if field:
                        a, b = field.to_frame(a, b)
                        c_, d = field.to_frame(c_, d)
                    else:
                        b, d = b + dy, d + dy
                w, hh = c_ - a, d - b
                lim = lay[int(vw)] if vw else FL
                if not (20 < w < 900 and 10 < hh < 900): continue
                p = crop(im, a - .12 * w, b - .22 * hh, c_ + .12 * w, d + .12 * hh, lim); z = min(1.6 if not vw else 1., 340 / max(p.shape[:2])); p = cv2.resize(p, None, fx=z, fy=z, interpolation=cv2.INTER_AREA if z < 1 else cv2.INTER_CUBIC); vj[i] = cv2.imencode(".jpg", p, [cv2.IMWRITE_JPEG_QUALITY, 84])[1].tobytes()
    cap.release(); pickle.dump(dict(match=m, H=h, A=np.full((len(h), 4), np.nan, np.float32), hc=hc, az=az, dep=dep, ppm=ppm, V=V, jpg=vj, teams=j["teams"], slots=j["slots"]), open(out + ".tmp", "wb")); os.rename(out + ".tmp", out); print(m, len(h), sum(v is not None for v in vj), round(time.time() - t0, 1), "s", os.path.getsize(out) >> 10, "kB", flush=True)
print("DONE", flush=True)
