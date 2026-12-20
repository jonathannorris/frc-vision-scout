"""Optional field-colour sensor for wide layouts. Workbench keeps the pinhole.

The Cycles polynomial controls sampling density. Invert the coefficients
actually sent to Blender at each fitted pixel, including its principal
point. Keep the plan with the render so finish.py needs no new flags.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import synth_camera as SC


def _rays(cam, size):
    w, h = size
    x = (np.arange(w) - cam["cx"]) / cam["fx"]
    y = (np.arange(h)[:, None] - cam["cy"]) / cam["fy"]
    radius = np.hypot(x, y)
    if radius.max() > SC.kb_distort(SC.kb_valid_theta(cam["k"]), cam["k"]):
        raise ValueError("Output includes rays outside the fitted lens's increasing branch")
    return x, y, radius, SC.kb_undistort(radius, cam["k"])


def _inverse(theta, coeff, extent):
    r = np.linspace(0, extent, 65537)
    angles = np.polynomial.polynomial.polyval(r, coeff)
    end = np.flatnonzero(angles >= theta.max())
    if not len(end) or not (np.diff(angles[:end[0]+1]) > 0).all():
        raise ValueError("Cannot invert the render polynomial for all output pixels")
    n = end[0]+1
    return np.interp(theta, angles[:n], r[:n])


def raw_size(plan):
    left, top, right, bottom = plan["border"]
    return right-left, bottom-top


def maps(cam, size, plan):
    """Return OpenCV source coordinates for every integer broadcast pixel."""
    w, h = plan["size"]
    left, top = plan["border"][:2]
    pose = SC.blender_matrix_world(cam)
    pose[:, :2] = pose[:, [1,0]] * [1,-1]
    if not np.allclose(plan["matrix"], pose, rtol=0, atol=1e-9):
        raise ValueError("The render camera does not match the fitted field pose")
    x, y, radius, theta = _rays(cam, size)
    if plan["type"] != "PANO" or theta.max()*2 >= plan["fov"]:
        raise ValueError("Expected a polynomial fisheye covering the fitted field")
    mm = _inverse(theta, -np.asarray(plan["polynomial"]), 18*np.hypot(1, h/w))
    scale = (w/36) * mm / np.maximum(radius, 1e-15)
    mx = (-y*scale + (w-1)/2 - left).astype(np.float32)
    my = (x*scale + (h-1)/2 - top).astype(np.float32)
    rw, rh = raw_size(plan)
    if not (1 <= mx.min() <= mx.max() <= rw-2 and 1 <= my.min() <= my.max() <= rh-2):
        raise ValueError("Render raster does not enclose every sample")
    return mx, my


def ray_error(cam, size, plan, mx, my):
    """Forward check from the turned sensor back to fitted pixels."""
    w, h = plan["size"]
    left, top = plan["border"][:2]
    x = (my.astype(float) + top - (h-1)/2) / w
    y = ((w-1)/2 - left - mx.astype(float)) / w
    r = np.hypot(x,y)
    theta = -sum(k * (36*r)**i for i,k in enumerate(plan["polynomial"]))
    scale = SC.kb_distort(theta, cam["k"]) / np.maximum(1e-15, r)
    dx = x * scale * cam["fx"] + cam["cx"] - np.arange(size[0])
    dy = y * scale * cam["fy"] + cam["cy"] - np.arange(size[1])[:, None]
    return float(np.hypot(dx,dy).max())


def plan_job(job, guard=14):
    """Only replace the colour sensor if it saves pixels over a cropped pinhole."""
    camera = job["camera"]
    screen = camera.get("screen")
    if not screen:
        return {}
    cam, size = screen["fitted"], screen["size"]
    x, y, radius, theta = _rays(cam, size)
    rad = np.linspace(0, radius.max(), 2048)
    angles = SC.kb_undistort(rad, cam["k"])
    powers = np.arange(1, 5)
    coeff = np.linalg.lstsq(rad[:, None] ** powers, angles, rcond=None)[0]
    focal = max(cam["fx"], cam["fy"])
    scale = focal * _inverse(theta, np.r_[0.,coeff], radius.max()*1.06) / np.maximum(radius,1e-15)

    # Turn the sensor a quarter turn, keeping the long axis odd. This
    # reduces Cycles' angular rounding error near the centre line. Camera
    # coordinates are right/up/back. Image coordinates are right/down.
    pose = np.array(camera["matrix_world"], dtype=float)
    pose[:, :2] = pose[:, [1,0]] * [1,-1]
    u, v = -y*scale, x*scale
    w = 2 * int(np.max(abs(u)) + guard)
    h = 2 * int(np.max(abs(v)) + guard) + 1
    left = max(0, int(u.min() + (w-1)/2) - guard)
    top = max(0, int(v.min() + (h-1)/2) - guard)
    right = min(w, int(u.max() + (w-1)/2) + guard + 1)
    bottom = min(h, int(v.max() + (h-1)/2) + guard + 1)
    # Blender stores the lens coefficients in single precision.
    k = np.r_[0., -coeff / (36*focal/w)**powers].astype(np.float32).tolist()
    plan = dict(type="PANO", size=[w,h], polynomial=k, fov=float(2*theta.max()+.10),
                border=[left,top,right,bottom], matrix=pose.tolist())
    base = job.get("border_plan") or SC.render_border(camera,67)
    a, b, c, d = base["border_px"]
    if (right-left)*(bottom-top) >= (c-a)*(d-b):
        return {}
    mx, my = maps(cam,size,plan)
    err = ray_error(cam,size,plan,mx,my)
    if not err < .001:
        raise ValueError(f"Field registration error {err} px")
    grid = ray_error(cam,size,plan,np.rint(mx*32)/32,np.rint(my*32)/32)
    print(f"{mx.size} rays, {raw_size(plan)}, maximum {err:.8f} px, on 1/32 grid {grid:.8f} px")
    return {"beauty":plan}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--job", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="JSON for Baku's ray_plan parameter")
    args = ap.parse_args()
    plans = plan_job(json.loads((args.job/"job.json").read_bytes()))
    if not plans:
        ap.error("Keep the pinhole for this layout")
    with args.out.open("x") as f:
        json.dump(plans,f,indent=2,allow_nan=False)
