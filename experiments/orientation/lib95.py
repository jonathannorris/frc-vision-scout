"""lib95: loading one match's packs, corner-model rows and cameras; corner rows -> per-robot angle measurements linked to the pipeline's tracks"""
import json, os, pickle
import numpy as np, pandas as pd
from orient95 import *
E = os.environ.get("E", "."); PC = E + ("/pc" if os.path.isdir(E + "/pc") else "")
SL = ["R1", "R2", "R3", "B1", "B2", "B3"]; OFF = {"red": (0, 540), "blue": (964, 540)}
GFX = [(450, 905, 1470, 1080), (20, 960, 240, 1022), (1680, 960, 1900, 1022), (290, 955, 362, 1022), (1558, 955, 1632, 1022)]
SIM_DEV = ["2026simham_qm47", "2026simnob_qm2", "2026simwat_qm10", "2026simcmp1_qm60"]
SIM_HELD = ["2026simtor_qm48", "2026simosh_qm55", "2026simwin_qm61", "2026simbar_qm46", "2026simwel_qm7", "2026simcmp_f1m1", "2026simdal_qm45", "2026simcmptx_sf5m1"]
REAL_DEV = ["2026onnob_qm19", "2026oncmp1_qm48"]
REAL_HELD = ["2026oncmp1_qm81", "2026oncmp1_sf7m1", "2026oncmp2_qm59", "2026onwat_sf8m1", "2026onwel_qm37", "2026onwel_qm5", "2026oncmp1_qm60", "2026oncmp_f1m1", "2026onwin_qm61", "2026onbar_qm46", "2026onham_qm47", "2026ontor_qm48", "2026onosh_qm9", "2026onnob_qm2", "2026onwat_qm10", "2026onwel_qm7"]


def load(m, corners=True):
    d = pickle.load(open(f"{PC}/packs/{m}.pkl", "rb")); vc = json.load(open(PC + "/viewcams.json")).get(m, {}).get("cams", {})
    C = dict(field=Cam(d["cal"])); C.update({v: Cam(vc[v], OFF[v]) for v in ("red", "blue") if vc.get(v, {}).get("ok")}); d["cams"] = C
    if corners: z = np.load(f"{PC}/corners/{m}.npz"); d["rows"], d["start"], d["end"] = z["rows"], int(z["start"]), int(z["end"])
    return d


def hidden_share(b):
    """share of each box under the score graphics (alliance views)"""
    a = np.maximum((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]), 1); h = np.zeros(len(b))
    for g in GFX: h += np.clip(np.minimum(b[:, 2], g[2]) - np.maximum(b[:, 0], g[0]), 0, None) * np.clip(np.minimum(b[:, 3], g[3]) - np.maximum(b[:, 1], g[1]), 0, None)
    return h / a


def measure(d, conf=.25, side=SIDE):
    """every corner-model robot of the match: -> table (frame, cam, scale, al, conf, box, bx, by, kc (mean corner confidence), a90, cost0, sig, margin, floor x y, ppm, hid) and the cost table (n, 120)"""
    R, K, FR = [], [], []; r = d["rows"]; r = r[r[:, 6] >= conf]
    for v, C in d["cams"].items():
        for band in ((0,) if v == "field" else (1, 2)):
            q = r[r[:, 1] == band]
            if v != "field": q = q[(q[:, 2] + q[:, 4]) / 2 < 960] if v == "red" else q[(q[:, 2] + q[:, 4]) / 2 >= 960]
            if not len(q): continue
            kp = q[:, 8:].reshape(-1, 6, 3); uv, w = kp[:, 1:5, :2].astype(float), np.clip(kp[:, 1:5, 2].astype(float), .02, 1); ok = np.isfinite(C.to_plane(uv.mean(1), Z_TOP)).all(1)
            q, kp, uv, w = q[ok], kp[ok], uv[ok], w[ok]; f = square_fit(C, uv, w, side); c30 = fold90(f["cost"]); a, c0, sg, mg = best90(c30); i360 = f["cost"].argmin(1); xy = f["xy"][np.arange(len(q)), i360]
            g = C.to_plane(kp[:, 1:5, :2].astype(float), Z_TOP); g -= g.mean(1, keepdims=True); z = -np.exp(4j * np.arctan2(g[..., 1], g[..., 0])).sum(1)
            fp = C.to_plane(kp[:, 5, :2].astype(float), Z_TOP); cc = C.to_plane(kp[:, 0, :2].astype(float), Z_C)
            R.append(pd.DataFrame(dict(frame=q[:, 0].astype(int), cam=v, scale=band, al=np.where(q[:, 7] == 0, "red", "blue"), conf=q[:, 6], x0=q[:, 2], y0=q[:, 3], x1=q[:, 4], y1=q[:, 5], kc=w.mean(1), kmin=w.min(1), a90=a, cost0=c0, sig=sg, margin=mg,
                a90floor=np.degrees(np.angle(z)) / 4 % 90, x=xy[:, 0], y=xy[:, 1], bx=cc[:, 0], by=cc[:, 1], ppm=f["ppm"], fdx=fp[:, 0] - xy[:, 0], fdy=fp[:, 1] - xy[:, 1], fc=kp[:, 5, 2], hid=hidden_share(q[:, 2:6]) if v != "field" else 0.))); K.append(f["cost"].astype(np.float32))
    D = pd.concat(R, ignore_index=True); return D, np.concatenate(K)


def truth_match(d, D, min_iou=.35):
    """grading only: which simulated robot each measurement is (box overlap with its visible box, same colour) and its true state"""
    T = d["truth"]; al = np.array([T["robots"][s]["alliance"] for s in SL]); vs = T.get("views"); idx = np.full(len(D), -1); io = np.zeros(len(D))
    pl = {c["name"][5:]: c["place"] for c in vs["cams"]}; gb = D.groupby(["cam", "frame"]).indices; n = len(T["robots"]["R1"]["x"])
    B = dict(field=(np.stack([T["robots"][s]["box_visible"] for s in SL], 1), np.stack([T["robots"][s]["visible_px"] for s in SL], 1)))
    for v, p in pl.items(): B[v] = (vs["V"]["view_" + v]["box"] + np.array([p[0], p[1], p[0], p[1]]), vs["V"]["view_" + v]["px"])
    bx = D[["x0", "y0", "x1", "y1"]].to_numpy(float); da = D.al.to_numpy()
    for (v, f), i in gb.items():
        if f >= n: continue
        I = iou(bx[i], np.nan_to_num(B[v][0][f], nan=-9)); I[da[i][:, None] != al[None]] = 0; k = I.argmax(1); io[i] = I[np.arange(len(i)), k]; idx[i] = np.where(io[i] >= min_iou, k, -1)
    D["ti"] = idx; D["iou"] = io; g = idx >= 0; F = D.frame.to_numpy().clip(0, n - 1)
    A = {c: np.stack([T["robots"][s][c] for s in SL], 1) for c in ("x", "y", "z", "yaw", "pitch", "roll", "speed")}
    for c, z in A.items(): D["t_" + c] = np.where(g, z[F, np.maximum(idx, 0)], np.nan)
    D["t_yaw"] = np.degrees(D.t_yaw); D["px"] = [B[v][1][f, max(k, 0)] for v, f, k in zip(D.cam, F, idx)]
    X = np.stack([A["x"], A["y"]], -1); dd = np.linalg.norm(X[:, :, None] - X[:, None], axis=-1) + 99 * np.eye(6); D["near_m"] = np.where(g, dd.min(2)[F, np.maximum(idx, 0)], np.nan)
    am = np.stack([T["robots"][s]["box_amodal"] for s in SL], 1); area = (am[..., 2] - am[..., 0]) * (am[..., 3] - am[..., 1]); D["fill"] = np.where(g & (D.cam == "field"), D.px / np.maximum(area[F, np.maximum(idx, 0)], 1), np.nan)
    D["err"] = wrap90(D.a90 - D.t_yaw); D["errfloor"] = wrap90(D.a90floor - D.t_yaw); D["sqoff"] = wrap90(D.t_yaw)
    return D
