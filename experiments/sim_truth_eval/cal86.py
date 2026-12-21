"""Calibration against the true camera (experiment 86).

Field camera: a grid of floor points (every 0.25 m of the carpet, z = 0) is projected with the TRUE camera into the
1920 x 540 field picture; points that land inside the picture are taken back to the floor with the FITTED camera
(data/out/<m>/calibration.json). The distance between where the point is and where the fit puts it is the floor error
of the fit at that spot. Reported in feet over the whole field and for the half nearer the camera / farther from it,
plus the camera centre difference and the pixel difference of the two projections. Also at bumper height (z = 0.10 m).

The two alliance cameras are scored in views86.py (at the places robots truly are in each view).

    python cal86.py [sim key ...]   -> tables/calibration.csv
"""
import json
import sys

import numpy as np
import pandas as pd

import lib86 as L

FT = L.FT


def grid(step=0.25):
    xs = np.arange(step / 2, L.FIELD_L, step)
    ys = np.arange(step / 2, L.FIELD_W, step)
    g = np.array([(x, y) for x in xs for y in ys])
    return g


def floor_error(true_cam, fit_cam, w, h, z=0.0, max_range=None):
    g = grid()
    p3 = np.c_[g, np.full(len(g), z)]
    uv = true_cam.project(p3)
    ok = np.isfinite(uv).all(1) & (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    if max_range is not None:
        ok &= np.linalg.norm(p3 - true_cam.center, axis=1) <= max_range
    back = fit_cam.to_plane_z(uv[ok], z)[:, :2]
    err = np.linalg.norm(back - g[ok], axis=1)
    uv_fit = fit_cam.project(p3[ok])
    px = np.linalg.norm(uv_fit - uv[ok], axis=1)
    return g[ok], err, px


def main():
    rows = []
    for m in L.matches():
        pt = L.positions(m)
        tc = L.camera_from(pt["camera"])
        cp = L.OUT / m / "calibration.json"
        if not cp.exists():
            rows.append({"match": m, "fit": "none"})
            continue
        cj = L.jload(cp)
        fc = L.camera_from(cj["camera"])
        for z in (0.0, 0.10):
            g, err, px = floor_error(tc, fc, 1920, 540, z)
            near = g[:, 1] > L.FIELD_W / 2 if tc.center[1] > L.FIELD_W / 2 else g[:, 1] < L.FIELD_W / 2
            fin = np.isfinite(err)
            r = {"match": m, "event": L.MATCHES[m][1], "layout": L.MATCHES[m][2], "z_m": z, "grid_points_in_view": int(len(g)),
                 "back_projection_failed": int((~fin).sum()),
                 "floor_err_median_ft": round(L.q(err, 50) * FT, 2), "floor_err_p90_ft": round(L.q(err, 90) * FT, 2),
                 "floor_err_max_ft": round(float(np.nanmax(err)) * FT, 2),
                 "near_half_median_ft": round(L.q(err[near], 50) * FT, 2), "far_half_median_ft": round(L.q(err[~near], 50) * FT, 2),
                 "near_half_p90_ft": round(L.q(err[near], 90) * FT, 2), "far_half_p90_ft": round(L.q(err[~near], 90) * FT, 2),
                 "floor_err_median_m": round(L.q(err, 50), 3), "floor_err_p90_m": round(L.q(err, 90), 3),
                 "pixel_diff_median": round(L.q(px, 50), 2), "pixel_diff_p90": round(L.q(px, 90), 2),
                 "camera_centre_diff_ft": round(float(np.linalg.norm(tc.center - fc.center)) * FT, 2),
                 "true_camera_xyz_m": [round(float(v), 2) for v in tc.center], "fit_camera_xyz_m": [round(float(v), 2) for v in fc.center],
                 "true_fx": round(tc.fx, 1), "fit_fx": round(fc.fx, 1),
                 "fit_residual_rms_px": (cj.get("residual") or {}).get("rms_px") if isinstance(cj.get("residual"), dict) else cj.get("residual_rms_px"),
                 "fit_kind": cj.get("source") or cj.get("kind") or ("pinned" if cj.get("pinned_to") else "")}
            # where on the field the error is worst: thirds along x (blue end, middle, red end)
            for lab, lo, hi in (("blue_third", 0, L.FIELD_L / 3), ("middle_third", L.FIELD_L / 3, 2 * L.FIELD_L / 3), ("red_third", 2 * L.FIELD_L / 3, L.FIELD_L)):
                k = (g[:, 0] >= lo) & (g[:, 0] < hi)
                r[f"{lab}_median_ft"] = round(L.q(err[k], 50) * FT, 2)
            rows.append(r)
    L.TABLES.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(L.TABLES / "calibration.csv", index=False)
    print(pd.DataFrame(rows).to_string())


if __name__ == "__main__":
    main()
