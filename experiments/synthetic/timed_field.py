"""Per-interval camera aims for a fixed optical centre. Both passes sample the same raw pinhole."""
import numpy as np
import synth_camera as sc

def select(base, ranges, source):
    for row in ranges:
        if row['first'] <= source < row['end']:
            return row['camera']
    return base

def directions(base, adjusted, pixels, y0):
    a=sc.rodrigues(base['rvec']);b=sc.rodrigues(adjusted['rvec'])
    if not np.allclose(a.T@base['tvec'],b.T@adjusted['tvec'],atol=1e-7,rtol=0):
        raise ValueError('A moving optical centre requires another physical camera')
    d=sc.cam_rays(dict(adjusted,cy=adjusted['cy']+y0),pixels) @ b @ a.T
    if np.min(d[:,2])<=0:raise ValueError('Ray behind the eye')
    return d[:,:2]/d[:,2:3]

def include(plan,screen,ranges):
    w,h=screen['size']
    u,v=np.meshgrid(np.arange(w),[0,h-1])
    x,y=np.meshgrid([0,w-1],np.arange(h))
    pixels=np.r_[np.c_[u.ravel(),v.ravel()],np.c_[x.ravel(),y.ravel()]]
    for r in ranges:
        uv=directions(screen['fitted'],r['camera'],pixels,screen['window_y0'])
        wx,hy=2*np.ceil(plan.f_px*np.max(abs(uv),axis=0)).astype(int)+34
        plan.width=max(plan.width,int(wx));plan.height=max(plan.height,int(hy))
    return plan

def maps(plan,screen,cam):
    w,h=screen['size']
    x,y=np.meshgrid(np.arange(w),np.arange(h))
    d=directions(screen['fitted'],cam,np.c_[x.ravel(),y.ravel()],screen['window_y0'])
    return tuple((p+plan.f_px*t).reshape(h,w).astype('float32') for t,p in zip(d.T,[plan.cx,plan.cy]))

def expand(camera,plan,border):
    w,h=border['raster_px'];rect=border['border_px'];pad=border['guard']
    for row in camera['source_ranges']:
        mx,my=maps(plan,camera['screen'],row['camera'])
        x,y=sc.raster_maps(mx,my,plan,(w,h))
        rect[2]=max(rect[2],w-max(0,(w-int(np.ceil(x.max()))-1-pad)//32)*32)
        rect[3]=max(rect[3],h-max(0,(h-int(np.ceil(y.max()))-1-pad)//32)*32)
        sc.raster_maps(mx,my,plan,(w,h),rect)
    return border
