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


# Cameras of other layouts' bottom views (broadcast.LAYOUTS[...]["view_fit"]), each fitted by Claude on 18 Dec 2026
# to the field's AprilTags seen in that view on eight real frames of one match (the pipeline's tag finder, corners
# taken as the median over the frames; experiment 58's method), at the view's measured size with its principal point
# at the view's centre. The views show too few tags to pin down lens distortion (free terms came out wild), so the
# lens is held distortion-free in this model (k = 0) and only the focal length and the pose are fitted. Look-alikes,
# not calibrations: fit error on the tag corners in pixels (root mean square). Script and drawings:
# data/work/synth_20261212/champs_layout_20261218/ (scripts/fit_views.py, hubcam_fits/).
VIEW_CAMERAS = {
    "2026dal": dict(
        note="Daly qualification 45, tags 18 25 26 27 (blue, 0.42 px, its height held at 0.60 m; tag 30 left out: 10 px "
             "off) and 5 9 10 19 (red, 0.66 px)",
        # blue: the free fit put the camera at the guardrail's height (0.50 m), so the rail's top crossed the whole
        # view; in the real view it shows only at the bottom right corner. Held at 0.60 m (the tags barely mind:
        # 0.38 to 0.42 px) it does the same. Einstein's free fit (0.68 m) already does.
        blue=dict(f=665.66, k=[0.0, 0.0, 0.0], rvec=[1.588197, -0.332816, 0.287816], tvec=[-0.628096, 0.61398, -0.014917]),
        red=dict(f=598.47, k=[0.0, 0.0, 0.0], rvec=[1.570014, 0.443844, -0.414412], tvec=[-13.32196, 0.3639, 7.96853]),
    ),
    "2026cmptx": dict(
        note="Einstein semifinal 5, tags 18 25 26 27 (blue, 0.43 px) and 9 10 (red, 0.30 px)",
        blue=dict(f=651.34, k=[0.0, 0.0, 0.0], rvec=[1.621062, -0.359653, 0.291471], tvec=[-0.55695, 0.68298, 0.14135]),
        red=dict(f=697.58, k=[0.0, 0.0, 0.0], rvec=[1.623255, 0.311522, -0.236071], tvec=[-15.0106, -0.35786, 5.82702]),
    ),
}


def views_for_layout(layout: dict) -> list[dict]:
    """job["views"] entries for a layout of broadcast.LAYOUTS: its places and sizes, its fitted view cameras."""
    fit = VIEW_CAMERAS[layout["view_fit"]]
    out = []
    for al in ("red", "blue"):
        w, h = layout["views"][al]["size"]
        c = fit[al]
        cam = dict(fx=c["f"], fy=c["f"], cx=(w - 1) / 2, cy=(h - 1) / 2, k=list(c["k"]), rvec=list(c["rvec"]), tvec=list(c["tvec"]))
        out.append(dict(name=f"view_{al}", alliance=al, size=[w, h], place=list(layout["views"][al]["place"]), fitted=cam,
                        fitted_from=f"{layout['view_fit']} ({fit['note']})",
                        matrix_world=SC.blender_matrix_world(cam).tolist(),
                        lens=SC.cycles_polynomial(cam, out_size=(w, h))))
    return out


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
