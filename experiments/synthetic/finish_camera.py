"""Stationary image formation for event cameras.

The geometry is finished before this step. Colour response, light spread,
symmetric exposures at shutter centre, noise and a local block encode all
keep the same output raster. Only Cycles sees the true 3D motion. The
line response is a centred approximation to field-camera combing. It
deliberately has zero shift even on individual scan lines.
"""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np


def velocities(frames, i):
    """Shutter displacement in field pixels per video frame, including tilt.

    A still has the same neighbours as that moment in a long sequence.
    Include flying balls tagged by the job. Resting balls have no streaks.
    """
    fr = frames[i]
    a = frames[max(0,i-1)]
    b = frames[min(i+1,len(frames)-1)]
    dt = b["source_frame"]-a["source_frame"]
    if dt <= 0:
        return []

    def motion(slot, box, pa, pb):
        dx,dy = (np.asarray(pb)-pa)/dt
        if np.isfinite(dx+dy) and dx*dx+dy*dy >= 2.56:
            return [(slot,tuple(map(round,box)),float(dx),float(dy))]
        return []

    pa = {r["slot"]:r["bumper_uv"] for r in a["robots"]}
    pb = {r["slot"]:r["bumper_uv"] for r in b["robots"]}
    rows = []
    for r in fr["robots"]:
        s = r["slot"]
        if s in pa and s in pb:
            rows += motion("robot_"+s,r["box_amodal"],pa[s],pb[s])
    pa = {q["flight"]:q["uv"] for q in a.get("flight_balls",[]) if q["state"]=="flight"}
    pb = {q["flight"]:q["uv"] for q in b.get("flight_balls",[]) if q["state"]=="flight"}
    for q in fr.get("flight_balls",[]):
        k = q["flight"]
        if k in pa and k in pb and q["state"]=="flight":
            x,y = q["uv"]
            rows += motion("ball",(x-14,y-14,x+14,y+14),pa[k],pb[k])
    return rows


def line_kernel(dx,dy):
    """A pair of finite lobes at equal distances either side of the exposure centre."""
    w,h = int(np.ceil(abs(dx))), int(np.ceil(abs(dy)))
    kernel = np.zeros((h*2+1,w*2+1),np.float32)
    for a,v in ((.76,.18),(.91,.53),(1.,.29)):
        x,y = w+dx*a,h+dy*a
        x0,y0 = int(x),int(y)
        for i in (x0,x0+1):
            for j in (y0,y0+1):
                if 0 <= j <= 2*h and 0 <= i <= 2*w:
                    kernel[j,i] += v*(1-abs(x-i))*(1-abs(y-j))
    kernel = kernel + kernel[::-1,::-1]
    return kernel / kernel.sum()


def scan_response(img, ids, colors, tracks, style):
    """Two centred shutter profiles for alternating rows.

    The object ID restricts the local response to the visible moving body,
    with a short feather at its silhouette. This is a convolution, never a
    translation or a mixture of frames. A hidden robot cannot paint over
    a referee. Only the motion axis and speed come from adjacent frames.
    """
    if ids is None or not tracks or not style.get("line_mix"):
        return img
    h,w = img.shape[:2]
    out = img.copy()
    for key,box,dx,dy in tracks:
        speed = np.hypot(dx,dy)
        k = min(style.get("reach",.48),style.get("max_lobe",8.)/speed)
        strength = np.clip((speed-1.6)/3.8,0.,1.) * style["line_mix"]
        if key not in colors or strength < .01:
            continue
        rx,ry = dx*k,dy*k
        margin = int(max(abs(rx),abs(ry)))+6
        x0,y0,x1,y1 = box
        x,y = max(0,x0-margin), max(0,y0-margin)
        x1,y1 = min(w,x1+margin),min(h,y1+margin)
        if x>=x1 or y>=y1:
            continue
        window = np.s_[y:y1,x:x1]
        # Workbench uses well separated flat codes. Keep only visible pixels.
        col = colors[key].astype(float)
        m = cv2.inRange(ids[window],tuple(col-40),tuple(col+40))
        if key=="ball":
            m[:max(0,box[1]-y)] = 0
            m[max(0,box[3]-y):] = 0
            m[:,:max(0,box[0]-x)] = 0
            m[:,max(0,box[2]-x):] = 0
        if cv2.countNonZero(m)<16:
            continue
        weight = cv2.GaussianBlur(cv2.dilate(m,np.ones((5,5),np.uint8)),(9,9),1.3)
        mix = weight.astype(np.float32)*np.float32(strength/255)
        mix[y%2::2] *= style.get("line_floor",.05)
        source = img[window]
        other = cv2.filter2D(source,-1,line_kernel(rx,ry),borderType=cv2.BORDER_REFLECT_101)
        out[window] = cv2.blendLinear(out[window],other,1-mix,mix)
    return out


@lru_cache(maxsize=24)
def response(curve,gain,offset):
    x,y = np.array(curve).T
    table = np.interp(np.arange(256),x,y)[:,None]*np.array(gain[::-1])+np.array(offset[::-1])
    return np.clip(np.rint(table),0,255).astype(np.uint8)[None,:,:]


@lru_cache(maxsize=4)
def falloff(width, height, cx, cy, rx, ry, strength):
    """Smooth off-axis light loss in a cropped camera image. No pixel motion."""
    if min(rx, ry) <= 0 or not 0 <= strength < 1:
        raise ValueError("Bad camera falloff")
    x = ((np.arange(width,dtype=np.float32)+.5)/width-cx)/rx
    y = ((np.arange(height,dtype=np.float32)+.5)/height-cy)/ry
    d = (x[None,:]**2+y[:,None]**2)**3
    return cv2.cvtColor(1.-strength*d/(1.+d), cv2.COLOR_GRAY2BGR)


def fixture_scatter(img, lights):
    """Light scattered by a lens when a bright stage lamp is in view.

    Its projected face only defines a search area. Use the energy and
    centroid of the actual clipped pixels, so a hidden lamp adds nothing.
    The very broad secondary component is much weaker than the core.
    """
    h, w = img.shape[:2]
    for u, v, radius, sigma, rgb in lights:
        r = int(np.ceil(5*sigma + radius))
        x, y = max(0,round(u)-r), max(0,round(v)-r)
        area = img[y:min(h,round(v)+r+1), x:min(w,round(u)+r+1)]
        if not area.size:
            continue
        yy, xx = np.ogrid[y:y+area.shape[0], x:x+area.shape[1]]
        near = (xx-u)**2 + (yy-v)**2 <= (radius*1.4)**2
        core = cv2.cvtColor(area,cv2.COLOR_BGR2GRAY).astype(np.float32)
        light = np.clip((core-204)/46,0,1) * near
        weight = light.sum()
        if weight < 1:
            continue
        a,b = (light*xx).sum()/weight, (light*yy).sum()/weight
        scale = min(1.,weight/(np.pi*radius**2*.71))
        d = ((xx-a)**2 + (yy-b)**2).astype(np.float32) / sigma**2
        fall = (.86*np.exp(-.5*d) + .14*np.exp(-.116*d)) * scale
        spill = fall[:,:,None]*np.asarray(rgb[::-1],np.float32)
        cv2.add(area,spill,dst=area,dtype=cv2.CV_8U)


def finish_view(img, spec, name, source, ids=None, colors=None, motion=None):
    """Per-camera response on BGR 8-bit values, before the graphic bars."""
    row = spec.get(name)
    if not row:
        return img
    style = dict(spec.get("common",{}),**row)
    curve = tuple(map(tuple,style.get("curve",[[0,0],[255,255]])))
    lut = response(curve,tuple(style.get("gain",[1.,1.,1.])),tuple(style.get("offset",[0.,0.,0.])))
    out = cv2.LUT(img,lut)
    if style.get("falloff"):
        h,w = out.shape[:2]
        out = cv2.multiply(out,falloff(w,h,*style["falloff"]),dtype=cv2.CV_8U)
    if style.get("glow"):
        # Add a soft veil over clipped lamp cores. Do the large filter on
        # a half-resolution copy, resampled about pixel centres.
        h,w = out.shape[:2]
        Y = cv2.cvtColor(out,cv2.COLOR_BGR2GRAY)
        bright = cv2.subtract(Y,style.get("knee",203))
        small = cv2.resize(bright, (w//2,h//2),interpolation=cv2.INTER_AREA)
        halo = cv2.GaussianBlur(small,(0,0),style.get("radius",3.1))
        halo = cv2.resize(halo,(w,h),interpolation=cv2.INTER_LINEAR)
        out = cv2.addWeighted(out,1.,cv2.cvtColor(halo,cv2.COLOR_GRAY2BGR),style["glow"],0)
    if style.get("flare"):
        # Narrow cores of clipped lamps spread farther than diffuse whites.
        # Estimate the lost light only at clipped *local peaks*. Subtract
        # their surroundings to avoid veiling a whole light-coloured floor.
        gain, radius, clip = style["flare"]
        y = cv2.cvtColor(out,cv2.COLOR_BGR2GRAY)
        h,w = y.shape
        small = cv2.resize(y,(w//2,h//2),interpolation=cv2.INTER_AREA)
        surround = cv2.GaussianBlur(small,(0,0),radius*.5)
        bright = cv2.subtract(small,surround)
        bright[small<clip] = 0
        bleed = cv2.GaussianBlur(bright,(0,0),radius*.5)
        bleed = cv2.resize(bleed,(w,h),interpolation=cv2.INTER_LINEAR)
        out = cv2.addWeighted(out,1.,cv2.cvtColor(bleed,cv2.COLOR_GRAY2BGR),gain,0)
    if style.get("fixture_scatter"):
        fixture_scatter(out, style["fixture_scatter"])
    if style.get("soft",0)>0:
        out = cv2.GaussianBlur(out,(0,0),style["soft"])
    if style.get("sharp",0)>0:
        sharp = style["sharp"]
        low = cv2.GaussianBlur(out,(0,0),style.get("sharp_radius",1.2))
        out = cv2.addWeighted(out,1.+sharp,low,-sharp,0)
    if style.get("far_focus"):
        # On a low fixed camera the high rows mostly see the distant
        # stands. Fade out this approximation above the playable area.
        start, end, sigma, gain, bias = style["far_focus"]
        h, w = out.shape[:2]
        if not 0 <= start < end <= 1 or sigma <= 0:
            raise ValueError("Bad focus transition")
        cut = int(np.ceil(end*h))
        rows = np.arange(cut,dtype=np.float32)
        u = np.clip((end-(rows+.5)/h)/(end-start),0,1)
        weight = np.broadcast_to((u*u*(3-2*u))[:,None],(cut,w)).copy()
        distant = cv2.GaussianBlur(out[:cut+int(4*sigma+1)],(0,0),sigma)[:cut]
        if gain != 1. or bias:
            distant = cv2.addWeighted(distant,gain,distant,0.,bias)
        out[:cut] = cv2.blendLinear(out[:cut],distant,1-weight,weight)
    out = scan_response(out,ids,colors,motion,style)
    if style.get("grain",0)>0:
        # A stable seed per source and camera keeps sparse and parallel runs identical.
        rng = np.random.default_rng([int(source),sum(map(ord,name))])
        z = rng.standard_normal(out.shape[:2],dtype=np.float32)*style["grain"]
        out = cv2.add(out,cv2.cvtColor(z,cv2.COLOR_GRAY2BGR),dtype=cv2.CV_8U)
    if style.get("quality"):
        ok, enc = cv2.imencode(".jpg",out,[cv2.IMWRITE_JPEG_QUALITY,style["quality"]])
        if not ok:
            raise OSError("Local block encode failed")
        out = cv2.imdecode(enc,cv2.IMREAD_COLOR)
    return out
