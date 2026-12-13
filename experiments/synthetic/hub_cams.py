"""The two bottom views of the broadcast: a wide-angle camera by each alliance wall, looking at that alliance's hub.

The broadcast frame is 1920 x 1080: the field view on top (1920 x 540), and under it the red hub's view on the left
and the blue hub's on the right, each 955 x 535 inside a 5-pixel border in its alliance's colour.

Each camera was fitted by Claude to one real frame of the Ontario championship's Technology division (qualification
75, 9 s in) from hand-picked points: the corners of the hub's body and band, the tops and feet of the tower's
uprights, one corner of the near trench. Same lens model as the pipeline's field camera (Kannala-Brandt), one
distortion term, both cameras sharing it. Fit error on those points: red 5 px, blue 10 px (root mean square), so the
views are look-alikes, not a calibration. Both cameras came out just outside the near guardrail, about 0.9 m from
their alliance wall and 0.8 m up.

Events nobody has fitted get the championship's cameras: the views are then plausible, not matched.

    views(match_key) -> list of job["views"] entries, each with the fitted camera, its Blender world matrix and the
                        Cycles lens settings (the renderer draws these views with Cycles' polynomial fisheye, at
                        their final size, with no warp afterwards)
"""
from __future__ import annotations

import numpy as np

import synth_camera as SC

VIEW_W, VIEW_H = 955, 535
PLACE = {"red": (0, 545), "blue": (965, 545)}          # top-left corner of each view in the 1920 x 1080 frame

# position (m, field frame), heading of the optical axis in the floor plane, tilt down and roll (degrees)
FITS = {
    "2026oncmp2": dict(
        lens=dict(f=683.0, k=[-0.2169, 0.0, 0.0]),
        red=dict(pos=[15.741, 8.358, 0.804], yaw=-118.27, pitch=1.91, roll=-1.13),
        blue=dict(pos=[1.114, 8.604, 0.858], yaw=-61.02, pitch=3.75, roll=0.20),
    ),
}
DEFAULT = "2026oncmp2"


def _rotation(yaw, pitch, roll):
    """World -> camera (x right, y down, z forward)."""
    f = np.array([np.cos(yaw) * np.cos(pitch), np.sin(yaw) * np.cos(pitch), -np.sin(pitch)])
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    R0 = np.vstack([r, np.cross(f, r), f])
    c, s = np.cos(roll), np.sin(roll)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]]) @ R0


def _rvec(R):
    """Rotation matrix -> rotation vector (the inverse of synth_camera.rodrigues)."""
    th = np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))
    if th < 1e-9:
        return np.zeros(3)
    w = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * np.sin(th))
    return w * th


def camera(fit: dict, al: str) -> dict:
    """The pipeline-style camera of one view, for a picture VIEW_W x VIEW_H."""
    p = fit[al]
    R = _rotation(*np.radians([p["yaw"], p["pitch"], p["roll"]]))
    f = fit["lens"]["f"]
    return dict(fx=f, fy=f, cx=(VIEW_W - 1) / 2, cy=(VIEW_H - 1) / 2, k=list(fit["lens"]["k"]),
                rvec=_rvec(R).tolist(), tvec=(-R @ np.array(p["pos"], float)).tolist())


def fitted_for(match_key: str) -> str | None:
    return next((k for k in FITS if match_key.startswith(k)), None)


def views(match_key: str) -> list[dict]:
    key = fitted_for(match_key)
    fit = FITS[key or DEFAULT]
    out = []
    for al in ("red", "blue"):
        cam = camera(fit, al)
        out.append(dict(name=f"view_{al}", alliance=al, size=[VIEW_W, VIEW_H], place=list(PLACE[al]), fitted=cam,
                        fitted_from=key or f"{DEFAULT} (this event has no fit of its own)",
                        matrix_world=SC.blender_matrix_world(cam).tolist(),
                        lens=SC.cycles_polynomial(cam, out_size=(VIEW_W, VIEW_H))))
    return out


if __name__ == "__main__":
    for v in views("2026oncmp2_qm75"):
        ln = v["lens"]
        print(v["name"], "render", ln["render_size"], "crop", ln["crop"], "fov", round(float(np.degrees(ln["fisheye_fov_rad"])), 1),
              "poly err px", round(ln["polynomial_max_error_px"], 3), "check rodrigues", np.abs(SC.rodrigues(v["fitted"]["rvec"]) @ np.array(FITS[DEFAULT][v["alliance"]]["pos"]) + v["fitted"]["tvec"]).max().round(9))
