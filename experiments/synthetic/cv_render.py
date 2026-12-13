"""A plain stand-in renderer: draws a job's boxes, quads, balls, tags and bumper numbers with OpenCV and a depth
buffer. No Blender needed.

    uv run python experiments/synthetic/cv_render.py --job data/work/synth_20261212/spike1 [--mode full|composite]

One fixed light with simple face shading; no shadows, reflections, transparency (clear panels are left out) or motion
blur. It exists to test the warp, truth and scoring code without Blender, and as the cheapest baseline for "how plain
can a synthetic frame be and still be useful". Writes the same files as blender_render.py into
<job>/render_cvflat_<mode>/: beauty_<i>.png (RGBA in composite mode, where only robots and balls are opaque) and
id_<i>.png.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

FACES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
UNIT = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
LIGHT = np.array([0.25, 0.45, 1.0]) / np.linalg.norm([0.25, 0.45, 1.0])


def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.img = np.empty((h, w, 3), np.uint8)
        self.img[:] = bg
        self.ids = np.zeros((h, w, 3), np.uint8)
        self.invz = np.zeros((h, w), np.float32)

    def roi(self, uv, pad=1):
        x0, y0 = np.floor(uv.min(0)).astype(int) - pad
        x1, y1 = np.ceil(uv.max(0)).astype(int) + pad + 1
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, self.w), min(y1, self.h)
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None

    def poly(self, uv, z, color, idc, patch=None, patch_alpha=None):
        """Convex planar polygon with per-pixel depth (1/z is linear across a plane in the picture)."""
        r = self.roi(uv)
        if r is None:
            return
        x0, y0, x1, y1 = r
        m = np.zeros((y1 - y0, x1 - x0), np.uint8)
        cv2.fillConvexPoly(m, np.round(uv - [x0, y0]).astype(np.int32), 255)
        A = np.c_[uv, np.ones(len(uv))]
        co, *_ = np.linalg.lstsq(A, 1.0 / z, rcond=None)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        iz = (co[0] * xx + co[1] * yy + co[2]).astype(np.float32)
        sel = (m > 0) & (iz > self.invz[y0:y1, x0:x1])
        if patch is not None:              # a picture mapped onto the polygon (tags), or text with its own alpha
            Hm = cv2.getPerspectiveTransform(patch[0], np.float32(uv - [x0, y0]))
            warped = cv2.warpPerspective(patch[1], Hm, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA)
            if patch_alpha is not None:
                al = cv2.warpPerspective(patch_alpha, Hm, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
                sel &= al > 100
            self.img[y0:y1, x0:x1][sel] = warped[sel]
        else:
            self.img[y0:y1, x0:x1][sel] = color
        self.ids[y0:y1, x0:x1][sel] = idc
        if patch_alpha is None:
            self.invz[y0:y1, x0:x1][sel] = iz[sel]

    def disc(self, c, rad, z, color, idc):
        r = self.roi(np.array([c - rad, c + rad]))
        if r is None:
            return
        x0, y0, x1, y1 = r
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d2 = ((xx - c[0]) ** 2 + (yy - c[1]) ** 2) / max(rad * rad, 1e-6)
        sel = (d2 <= 1.0) & (1.0 / z > self.invz[y0:y1, x0:x1])
        shade = (0.55 + 0.45 * np.sqrt(np.clip(1 - d2, 0, 1)))[:, :, None]       # a little roundness
        self.img[y0:y1, x0:x1][sel] = (np.array(color) * shade)[sel].astype(np.uint8)
        self.ids[y0:y1, x0:x1][sel] = idc
        self.invz[y0:y1, x0:x1][sel] = 1.0 / z


def text_patch(body, cache={}):
    if body not in cache:
        (tw, th), _ = cv2.getTextSize(body, cv2.FONT_HERSHEY_DUPLEX, 1.6, 4)
        al = np.zeros((th + 8, tw + 8), np.uint8)
        cv2.putText(al, body, (4, th + 4), cv2.FONT_HERSHEY_DUPLEX, 1.6, 255, 4, cv2.LINE_AA)
        cache[body] = al
    return cache[body]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--frames", default=None)
    ap.add_argument("--mode", default="full", choices=["full", "composite"])
    ap.add_argument("--no-numbers", action="store_true")
    a = ap.parse_args()
    jd = Path(a.job)
    job = json.loads((jd / "job.json").read_text())
    out = jd / f"render_cvflat_{a.mode}"
    out.mkdir(exist_ok=True)
    p = job["camera"]["pinhole"]
    Wp, Hp, f = p["width"], p["height"], p["f_px"]
    M = np.array(job["camera"]["matrix_world"])
    Rwc = (M[:3, :3] @ np.diag([1.0, -1.0, -1.0])).T        # world -> camera (x right, y down, z forward)
    C = M[:3, 3]
    mats = job["materials"]

    def col(name, shade=1.0):
        c = np.clip(np.array(mats[name]["color"]) * shade, 0, 1) ** (1 / 2.2) * 255      # linear -> display, roughly
        return c[::-1]

    def proj(P):
        Xc = (np.asarray(P, float) - C) @ Rwc.T
        return np.c_[f * Xc[:, 0] / Xc[:, 2] + (Wp - 1) / 2, f * Xc[:, 1] / Xc[:, 2] + (Hp - 1) / 2], Xc[:, 2]

    tag_imgs = {}

    def draw(cv, kind, o, pose=None, idc=(0, 0, 0)):
        if kind == "box":
            if mats[o["mat"]].get("alpha", 1.0) < 0.6:
                return                                          # clear panels are not drawn
            V = (UNIT * o["size"]) @ rotz(o.get("yaw", 0.0)).T + o["loc"]
            if pose is not None:
                V = V @ rotz(pose[3]).T + pose[:3]
            cen = V.mean(0)
            uv, z = proj(V)
            if (z <= 0.5).any():
                return
            for fc in FACES:
                P = V[list(fc)]
                n = np.cross(P[1] - P[0], P[2] - P[0])
                n /= np.linalg.norm(n)
                if n @ (P.mean(0) - cen) < 0:
                    n = -n
                if n @ (C - P.mean(0)) <= 0:
                    continue                                    # facing away from the camera
                cv.poly(uv[list(fc)], z[list(fc)], col(o["mat"], 0.35 + 0.75 * max(0.0, n @ LIGHT)), idc)
        elif kind == "quad":
            P = np.array(o["corners"], float)                   # tl, tr, br, bl seen from the front
            if -np.cross(P[1] - P[0], P[3] - P[0]) @ (C - P.mean(0)) <= 0:
                return
            uv, z = proj(P)
            if o.get("image"):
                if o["image"] not in tag_imgs:
                    tag_imgs[o["image"]] = cv2.imread(str(jd / "tags" / o["image"]))
                t = tag_imgs[o["image"]]
                n = t.shape[0]
                cv.poly(uv, z - 0.01, None, idc, patch=(np.float32([[0, 0], [n, 0], [n, n], [0, n]]) - 0.5, t))
            else:
                cv.poly(uv, z - 0.005, col(o["mat"]), idc)
        elif kind == "ball":
            c = np.array(o["loc"], float)
            if pose is not None:
                c = c @ rotz(pose[3]).T + pose[:3]
            uv, z = proj([c])
            cv.disc(uv[0], f * o["r"] / z[0], z[0] - o["r"], col(o["mat"]), idc)
        elif kind == "text" and not a.no_numbers:
            Ml = np.array(o["matrix"])
            al = text_patch(o["body"])
            h = o["height"]
            w = h * al.shape[1] / al.shape[0]
            Q = np.array([[-w / 2, h / 2, 0, 1], [w / 2, h / 2, 0, 1], [w / 2, -h / 2, 0, 1], [-w / 2, -h / 2, 0, 1]]) @ Ml.T
            Pw = Q[:, :3] @ rotz(pose[3]).T + pose[:3]
            nrm = Ml[:3, 2] @ rotz(pose[3]).T
            if nrm @ (C - Pw.mean(0)) <= 0:
                return
            uv, z = proj(Pw)
            src = np.float32([[0, 0], [al.shape[1], 0], [al.shape[1], al.shape[0]], [0, al.shape[0]]]) - 0.5
            white = np.full((*al.shape, 3), col(o["mat"]), np.uint8)
            cv.poly(uv, z - 0.01, None, idc, patch=(src, white), patch_alpha=al)

    frames = job["blender_frames"]
    todo = [int(i) for i in a.frames.split(",")] if a.frames else range(len(frames))
    keys = {n: {k[0]: k[1:] for k in ks} for n, ks in job["keys"].items()}
    vis = {n: set(v) for n, v in job["visible"].items()}
    idc = {k: tuple(int(c * 255) for c in v[::-1]) for k, v in job["id_colors"].items()}
    times = []
    for i in todo:
        t0 = time.time()
        bf = frames[i]
        cv = Canvas(Wp, Hp, (12, 10, 10))
        for s in job["static"]:
            if s["kind"] != "text":                 # words on the field's signs are left out of this stand-in
                draw(cv, s["kind"], s)
        for pt in job["floor_balls"]["points"]:
            draw(cv, "ball", dict(loc=pt, r=job["floor_balls"]["r"], mat="fuel"), idc=idc["ball"])
        for r in job["robots"]:
            pose = np.array(keys[r["name"]][bf])
            for part in r["parts"]:
                draw(cv, part["kind"], part, pose, idc[r["name"]])
        for b in job["flight_balls"]:
            if bf in vis.get(b["name"], ()):
                x, y, z, _ = keys[b["name"]][bf]
                draw(cv, "ball", dict(loc=[x, y, z], r=b["r"], mat="fuel"), idc=idc["ball"])
        img = cv.img
        if a.mode == "composite":
            img = np.dstack([img, np.where(cv.ids.any(2), 255, 0).astype(np.uint8)])
        cv2.imwrite(str(out / f"beauty_{i:05d}.png"), img)
        cv2.imwrite(str(out / f"id_{i:05d}.png"), cv.ids)
        times.append(dict(index=i, blender_frame=bf, beauty_s=round(time.time() - t0, 3)))
    info = dict(tag=out.name, engine="OpenCV flat polygons with a depth buffer", device="cpu", lens="pinhole",
                mode=a.mode, samples=0, motion_blur=False, scale=1.0, resolution=[Wp, Hp], crop=None, frames=times)
    (out / "timing.json").write_text(json.dumps(info, indent=1))
    print(f"{len(times)} frames -> {out}; mean {np.mean([t['beauty_s'] for t in times]):.2f} s/frame")


if __name__ == "__main__":
    main()
