"""Resample the cropped polynomial end view at the observed orientation, on the source clock."""
import json, functools
import cv2
import numpy as np
import timed_field
import synth_camera as sc

def sensor(view):
    fit=view['fitted'];lens=view['lens']
    W,H=lens['render_size'];x,y,w,h=lens['crop']
    return np.array([W/2-x-.5,H/2-y-.5]),lens['sensor_width_mm']/W*np.array(lens['pixel_aspect']),-np.array(lens['fisheye_polynomial'])

def coordinates(view,cam,pixels):
    uv=timed_field.directions(view['fitted'],cam,pixels,0)
    radius=np.linalg.norm(uv,axis=1)
    angle=np.arctan(radius)
    centre,step,poly=sensor(view)
    length=angle/poly[1]
    for _ in range(6):
        length-=(np.polyval(poly[::-1],length)-angle)/np.polyval(np.polyder(poly[::-1]),length)
    if np.max(abs(np.polyval(poly[::-1],length)-angle))>1e-7:raise ValueError('Non-invertible end lens')
    return centre+uv*(length/np.maximum(radius,1e-16))[:,None]/step

@functools.lru_cache(maxsize=2)
def maps(spec):
    view,cam=json.loads(spec);w,h=view['size']
    y,x=np.mgrid[:h,:w]
    px=coordinates(view,cam,np.c_[x.ravel(),y.ravel()])
    if not (np.isfinite(px).all() and (px>=1).all() and (px<np.array([w,h])-2).all()):
        raise ValueError('Enlarge end guard band')
    return px.reshape(h,w,2).astype(np.float32)
def aim(pic,view,source,ids=False):
    cam=timed_field.select(None,view['aim_ranges'],source)
    if cam is None:raise ValueError('Gap in end timeline')
    key=json.dumps([{k:view[k] for k in ('size','fitted','lens')},cam])
    return cv2.remap(pic,maps(key),None,cv2.INTER_NEAREST if ids else cv2.INTER_CUBIC)
