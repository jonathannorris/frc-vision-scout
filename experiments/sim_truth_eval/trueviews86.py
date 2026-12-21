"""WHAT-IF helper (experiment 86): write view_cameras.json from the TRUE alliance cameras of a simulated package.

    python trueviews86.py <out root> [sim key ...]

The pipeline fits each alliance camera from AprilTags it decodes in the view and needs three; in most simulated
matches it decodes none to two, so the views give the tracker nothing. To see what the views would add with a camera
fit, this writes the package's own view cameras into <out root>/<m>/view_cameras.json in the pipeline's lens model
(pinhole, k1 k2, fixed principal point): points on the floor and up to 1.2 m above it are drawn with the true camera
(the package's fisheye model) and cv2.calibrateCamera is fitted to them. This puts truth INTO the pipeline: any
result made with these files is a what-if and must be labelled so. The file keeps the pipeline's own fit under
"pipeline_fit" and says "source": "truth".
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

import lib86 as L


def convert(fitted, size, shift):
    """true camera (view-local pixels of the package) -> pipeline dict in the pipeline's view pixels (shift added)."""
    cam = L.camera_from(fitted)
    w, h = size
    gx, gy, gz = np.meshgrid(np.arange(-1, L.FIELD_L + 1.01, 0.5), np.arange(-1, L.FIELD_W + 1.01, 0.5), [0.0, 0.3, 0.6, 1.2])
    P = np.c_[gx.ravel(), gy.ravel(), gz.ravel()]
    uv = cam.project(P)
    R, _ = cv2.Rodrigues(np.array(fitted["rvec"], float))
    zc = (R @ P.T).T[:, 2] + np.array(fitted["tvec"], float)[2]
    k = np.isfinite(uv).all(axis=1) & (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h) & (zc > 0.5)
    obj, img = P[k].astype(np.float32), (uv[k] + np.array(shift)).astype(np.float32)
    flags = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K3
             | cv2.CALIB_FIX_PRINCIPAL_POINT)
    best = None
    for f0 in (350, 500, 700, 950):
        K = np.array([[f0, 0, fitted["cx"] + shift[0]], [0, f0, fitted["cy"] + shift[1]], [0, 0, 1]], np.float64)
        try:
            rms, K2, dist, rv, tv = cv2.calibrateCamera([obj], [img], (w, h), K, np.zeros(5), flags=flags)
        except cv2.error:
            continue
        if np.isfinite(rms) and (best is None or rms < best[0]):
            best = (rms, K2, dist, rv[0], tv[0])
    rms, K, dist, rv, tv = best
    Rm, _ = cv2.Rodrigues(rv)
    c = (-Rm.T @ tv).ravel()
    from frc_vision_scout import views as V

    return {"ok": True, "rms_px": round(float(rms), 2), "K": K.tolist(), "dist": dist.ravel().tolist(), "rvec": rv.ravel().tolist(),
            "tvec": tv.ravel().tolist(), "camera_xyz_m": c.round(2).tolist(), "focal_px": round(float(K[0, 0]), 1),
            "pp": [round(float(K[0, 2]), 1), round(float(K[1, 2]), 1)], "tags": [], "n_points": int(len(obj)), "free_pp": False,
            "dist_mode": "k1k2", "dist_ok": bool(V.distortion_ok(K, dist.ravel(), (w, h))), "source": "truth",
            "true_camera_xyz_m": np.round(cam.center, 2).tolist()}


def main():
    root = Path(sys.argv[1])
    for m in L.matches(sys.argv[2:]):
        p = root / m / "view_cameras.json"
        if not p.exists():
            print(m, "no view_cameras.json (layout without views): left alone"); continue
        doc = json.loads(p.read_text())
        if doc.get("source") == "truth":
            print(m, "already written from truth"); continue
        d = L.TRUTH / m
        kind = next(k for k in ("views", "ends", "alliance") if (d / f"{k}__index.json").exists())
        j = L.jload(d / f"{kind}__index.json")
        new = {}
        for c in (j.get("views") or j.get("cameras")):
            v = c["alliance"]
            x0, y0 = doc["views"][v][:2]
            shift = (c["place"][0] - x0, c["place"][1] - y0)
            new[v] = convert(c["fitted"], tuple(c["size"]), shift)
            new[v]["pipeline_fit"] = {k: doc["cameras"].get(v, {}).get(k) for k in ("ok", "why", "rms_px", "camera_xyz_m")}
        doc["pipeline_cameras"] = doc["cameras"]
        doc["cameras"] = new
        doc["source"] = "truth"
        doc["_doc"] = "WHAT-IF (experiment 86): the package's TRUE view cameras in the pipeline's lens model; " + doc.get("_doc", "")
        p.write_text(json.dumps(doc, indent=1))
        print(m, {v: (c["rms_px"], c["camera_xyz_m"], c["true_camera_xyz_m"], c["dist_ok"], [round(x, 3) for x in c["dist"][:2]]) for v, c in new.items()}, flush=True)


if __name__ == "__main__":
    main()
