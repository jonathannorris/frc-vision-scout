"""crops95.py <match> <step> <out.npz>: one small picture per detected robot (field and alliance views) at one physical scale, 64 px per metre, bumper centre at the same spot.
Boxes and bumper points: the 6-point model's (its corners are not used). CPU, one sequential decode."""
import sys, cv2; from lib95 import *
from frc_vision_scout.video import iter_frames_selected
cv2.setNumThreads(1); PXM, W, H, CX, CY = 64., 120, 84, 60, 58


def table(d, conf=.30):
    r = d["rows"]; r = r[r[:, 6] >= conf]; T = []
    for v, C in d["cams"].items():
        for band in ((0,) if v == "field" else (1, 2)):
            q = r[r[:, 1] == band]
            if v != "field": q = q[((q[:, 2] + q[:, 4]) / 2 < 960) == (v == "red")]
            if not len(q): continue
            uv = q[:, 8:10].astype(float); xy = C.to_plane(uv, Z_C); g = np.isfinite(xy).all(1); q, uv, xy = q[g], uv[g], xy[g]
            e = xy - C.C[:2]; rng = np.linalg.norm(e, axis=1); sd = np.c_[-e[:, 1], e[:, 0]] / rng[:, None]; P = lambda s: C.project(np.c_[xy + s * .5 * sd, np.full(len(xy), Z_C)]); ppm = np.linalg.norm(P(1) - P(-1), axis=1)
            T.append(pd.DataFrame(dict(frame=q[:, 0].astype(int), cam=v, band=band, al=np.where(q[:, 7] == 0, "red", "blue"), conf=q[:, 6], x0=q[:, 2], y0=q[:, 3], x1=q[:, 4], y1=q[:, 5], bu=uv[:, 0], bv=uv[:, 1], x=xy[:, 0], y=xy[:, 1], rng=rng,
                az=np.degrees(np.arctan2(e[:, 1], e[:, 0])), dep=np.degrees(np.arctan2(C.C[2] - Z_C, rng)), ppm=ppm, hid=hidden_share(q[:, 2:6]) if v != "field" else 0.)))
    T = pd.concat(T, ignore_index=True); T = T[np.isfinite(T.ppm) & (T.cam.eq("field") | (T.rng < 12))]
    # the two picture sizes of the alliance views see the same robots: small ones from the full-size pass, large ones from the half-size pass, no doubles
    T["pref"] = np.where(T.cam == "field", 1., np.where((T.ppm > 110) == (T.band == 2), 1., .5)) * T.conf; T = T.sort_values(["cam", "frame", "pref"], ascending=[True, True, False]).reset_index(drop=True); keep = np.ones(len(T), bool)
    B = T[["x0", "y0", "x1", "y1"]].to_numpy(float); al = T.al.to_numpy(); XY = T[["x", "y"]].to_numpy()
    for _, i in T.groupby(["cam", "frame"]).indices.items():
        if len(i) < 2: continue
        I = iou(B[i], B[i])
        for a in range(1, len(i)):
            if any(keep[i[b]] and I[a, b] > .5 for b in range(a)): keep[i[a]] = False
    return T[keep].reset_index(drop=True)


if __name__ == "__main__":
    m, step, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]; d = load(m); T = table(d); T = T[(T.frame % step == 0) & (T.frame >= d["start"] - 60) & (T.frame <= d["end"])].reset_index(drop=True)
    if d.get("truth"):
        D = truth_match(d, T.assign(a90=0., a90floor=0.)); T = D.drop(columns=["a90", "a90floor", "err", "errfloor", "pref"])
    by = T.groupby("frame").indices; J = [None] * len(T); t = T[["bu", "bv", "ppm"]].to_numpy(float); cam = T.cam.to_numpy()
    for f, im in iter_frames_selected(m, set(by)):
        g = im.copy()
        for a, b, c, e in GFX: g[b:e, a:c] = 90
        for i in by[f]:
            u, v, p = t[i]; k = p / PXM; x0, y0 = u - CX * k, v - CY * k; x1, y1 = x0 + W * k, y0 + H * k; src, lim = (im, (0, 0, 1920, 540)) if cam[i] == "field" else (g, (0, 542, 956, 1080) if cam[i] == "red" else (964, 542, 1920, 1080))
            X0, Y0, X1, Y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1)); a = np.full((Y1 - Y0, X1 - X0, 3), 90, np.uint8); cx0, cy0, cx1, cy1 = max(X0, lim[0]), max(Y0, lim[1]), min(X1, lim[2]), min(Y1, lim[3])
            if cx1 > cx0 and cy1 > cy0: a[cy0 - Y0:cy1 - Y0, cx0 - X0:cx1 - X0] = src[cy0:cy1, cx0:cx1]
            J[i] = cv2.imencode(".jpg", cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA if k > 1 else cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    ok = np.array([j is not None for j in J]); T = T[ok].reset_index(drop=True); J = [j for j in J if j is not None]; pickle.dump(dict(match=m, table=T, jpg=J, start=d["start"], end=d["end"]), open(out, "wb")); print(m, len(J), sum(map(len, J)) // 1000, "kB", T.cam.value_counts().to_dict(), flush=True)
