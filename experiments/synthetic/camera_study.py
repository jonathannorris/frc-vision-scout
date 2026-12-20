"""Measure static camera alignment against single-frame, locally cached references.

Find 36h11 tags near the existing fit. Dictionary confirmation and repeated
detections provide correspondences. These are image observations in their
respective camera windows. Each corner belongs to the black square. A
separate optional point file can constrain parts of the view with no tags.
No image data is written into the render instructions.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

import field_model as FM
import hub_cams as HC
import synth_camera as SC


def world(tag):
    return np.array([FM.G.tag_corners(int(tag))[name] for name in ('tl','tr','br','bl')])


def detector():
    settings = cv2.aruco.DetectorParameters()
    settings.adaptiveThreshWinSizeMin = 5
    settings.adaptiveThreshWinSizeMax = 43
    settings.adaptiveThreshWinSizeStep = 8
    settings.minMarkerPerimeterRate = .008
    settings.maxMarkerPerimeterRate = 1.3
    settings.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    settings.cornerRefinementWinSize = 4
    settings.aprilTagQuadDecimate = 1.
    settings.errorCorrectionRate = .75
    return cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11),settings)


def candidates(cam, size):
    w,h = size
    for t in FM.G.TAGS:
        p = SC.project(cam,world(t))
        if not np.isfinite(p).all():
            continue
        u,v = p.mean(0)
        if not (-16 < u < w+16 and -16 < v < h+16):
            continue
        d = p[1]-p[0]
        e = p[3]-p[0]
        if d[0]*e[1]-d[1]*e[0] < 45.:
            continue
        yield t,p


def detections(image, near, finder):
    """Decode directly and on locally rectified, enlarged patches."""
    h,w = image.shape
    matches = defaultdict(list)
    # The broadcast border beside a tag at the edge of a view can be
    # thinner than the margin required by the decoder. Restore a margin.
    extended = cv2.copyMakeBorder(image,12,12,12,12,cv2.BORDER_CONSTANT,value=178)
    for scale in (1,2):
        whole = extended if scale == 1 else cv2.resize(extended,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
        corners,ids,_=finder.detectMarkers(whole)
        if ids is not None:
            for c,t in zip(corners,np.ravel(ids)):
                if t in near:
                    matches[t].append((c.reshape(4,2)+.5)/scale-.5-12.)
    for tag,p in near.items():
        # Rectify only the local neighbourhood and transform corners back.
        u,v = p.mean(0)
        i,j = max(0,int(u)-63), max(0,int(v)-49)
        roi = image[j:int(v)+49, i:int(u)+63]
        for scale in (2,4):
            p0 = cv2.resize(roi,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
            corners,ids,_ = finder.detectMarkers(p0)
            if ids is None:
                continue
            for c,t in zip(corners,np.ravel(ids)):
                if t!=tag:
                    continue
                q = (c.reshape(4,2)+.5)/scale-.5 + [i,j]
                matches[tag].append(q)
        # A 10 by 20 pixel tag near a corner can be too skew to decode raw.
        # Invert the local Jacobian without assuming the tag's exact centre.
        width = max(12.,np.linalg.norm(p[1]-p[0]))
        height = max(12.,np.linalg.norm(p[3]-p[0]))
        axes = np.column_stack([(p[1]+p[2]-p[0]-p[3])/2,(p[2]+p[3]-p[0]-p[1])/2])
        axes = axes/np.array([max(width,20.)*2.8,max(height,20.)*2.8])
        M = np.c_[axes,p.mean(0)-axes@np.array([175.5,151.5])]
        patch = cv2.warpAffine(image,M,(352,304),flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                               borderMode=cv2.BORDER_REPLICATE)
        corners,ids,_=finder.detectMarkers(patch)
        if ids is None:
            continue
        for c,t in zip(corners,np.ravel(ids)):
            if t != tag:
                continue
            matches[tag].append(c.reshape(4,2)@M[:,:2].T+M[:,2])
    return {tag:np.median(obs,0) for tag,obs in matches.items()}


def see(images,cameras):
    finder = detector()
    cm = {name:dict(candidates(item['fitted'],item['size'])) for name,item in cameras.items()}
    evidence = {name:defaultdict(list) for name in cameras}
    for path in images:
        gray = cv2.imread(str(path),0)
        if gray is None:
            raise OSError(path)
        for name,item in cameras.items():
            x,y = item['place']
            w,h = item['size']
            hits = detections(gray[y:y+h,x:x+w],cm[name],finder)
            for tag,obs in hits.items():
                evidence[name][str(tag)].append(obs)
    found = {}
    for name,group in evidence.items():
        found[name] = {}
        for t,obs in sorted(group.items(),key=lambda it:int(it[0])):
            # The decoder follows the printed bits. The field drawing's
            # corners follow the physical sheet. Compare cyclic orders,
            # retaining the observed orientation as a separate measurement.
            p = cm[name][int(t)]
            fit = np.array([np.median(np.linalg.norm(np.roll(obs,-k,axis=1)-p,axis=2),axis=0)
                            for k in range(4)])
            k = int(np.argmin(np.square(fit).sum(1)))
            obs = np.roll(obs,-k,axis=1)
            v = np.median(obs,axis=0)
            errors = np.linalg.norm(v-p,axis=1)
            found[name][t] = dict(n=len(obs),print_turn_deg=int((-k*90)%360),uv=v.round(4).tolist(),
                                  typical_scatter=round(float(np.median(np.linalg.norm(obs-v,axis=2))),3),
                                  original_error_px=round(float(np.sqrt(np.mean(errors**2))),3))
    return found


def corners(group,min_frames=2):
    return [(world(tag),np.asarray(rec['uv']),f'tag{tag}') for tag,rec in group.items()
            if rec['n'] >= min_frames and rec['typical_scatter'] < 1.0]


def sheet_centres(images, cam, turn=180, reach=22, size=(1920,540), place=(0,0)):
    """A weaker diagnostic for one view when even ArUco cannot read a tag.

    Try only the known print of each tag near its expected place. No ID
    inference. Record template score and spread so false matches are
    visible. Do not count these as detections or use them to fit by default.
    """
    from cv2 import aruco
    book = aruco.getPredefinedDictionary(aruco.DICT_APRILTAG_36h11)
    scale = 4
    groups = {}
    frames = []
    x,y = place
    w,h = size
    for path in images:
        im = cv2.imread(str(path),cv2.IMREAD_GRAYSCALE)
        if im is None or im.shape[0]<y+h or im.shape[1]<x+w:
            raise OSError(path)
        frames.append(im[y:y+h,x:x+w].copy())
    for tag,uv in candidates(cam,(w,h)):
        u,v = np.rint(uv.mean(0)).astype(int)
        d = np.ceil(np.max(abs(uv-[u,v]),axis=0)*1.31).astype(int)
        c = d+reach
        if np.any([u,v]-c<0) or np.any([u,v]+c>=[w,h]):
            continue
        src = aruco.generateImageMarker(book,tag,128,borderBits=1)
        square = np.array([[-.5,-.5],[127.5,-.5],[127.5,127.5],[-.5,127.5]],np.float32)
        levels = uv-[u,v]+d
        dest = (np.roll(levels,-(turn//90),axis=0)+.5)*scale-.5
        proj = cv2.getPerspectiveTransform(square,dest.astype(np.float32))
        tile_size = tuple((2*d+1)*scale)
        templ = cv2.warpPerspective(src,proj,tile_size,flags=cv2.INTER_LINEAR,borderValue=255)
        templ = cv2.GaussianBlur(templ,(0,0),scale*.70)
        wide = cv2.warpPerspective(src*0+255,proj,tile_size)
        wide = cv2.dilate(wide,np.ones((scale*3+1,scale*3+1),np.uint8))
        pts,scores = [],[]
        for im in frames:
            crop = im[v-c[1]:v+c[1]+1,u-c[0]:u+c[0]+1]
            photo = cv2.resize(crop,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
            match = cv2.matchTemplate(photo,templ,cv2.TM_CCOEFF_NORMED,mask=wide)
            match[~np.isfinite(match)] = -1
            _,peak,_,xy = cv2.minMaxLoc(match)
            if peak>.42:
                pts.append(np.array(xy)/scale-reach)
                scores.append(peak)
        if len(pts)>=2:
            offset = np.median(pts,0)
            groups[str(tag)]=dict(uv=(uv.mean(0)+offset).round(2).tolist(), offset=offset.tolist(),
                                  n=len(pts),score=round(float(np.median(scores)),3),
                                  scatter=round(float(np.median(np.linalg.norm(pts-offset,axis=1))),2))
    return groups


def rms(cam,groups):
    if not groups:
        return None
    errors = np.vstack([SC.project(cam,w)-uv for w,uv,key in groups])
    return float(np.sqrt(np.mean((errors**2).sum(1))))


def solve(base, groups, manual, lens):
    """Small regularised pose correction. Restrict centre to the original sensor centre."""
    eye = SC.blender_matrix_world(base)[:3,3]
    prior = np.array([*eye,*base['rvec'],base['fx'],base['k'][0]],float)
    sd = np.array([.115,.13,.086,.025,.025,.025,19.,.041])
    n = 8 if lens else 6
    def camera(x):
        p = prior.copy()
        p[:n] += x*sd[:n]
        r = SC.rodrigues(p[3:6])
        return dict(base,rvec=p[3:6].tolist(),tvec=(-r@p[:3]).tolist(),
                    fx=p[6],fy=p[6]*base['fy']/base['fx'],k=[p[7],*base['k'][1:]])
    def residual(x):
        cam = camera(x)
        return np.concatenate([x]+[(SC.project(cam,w)-uv).ravel()/1.2 for w,uv,_ in groups]
                              +[(SC.project(cam,w)-uv).ravel()/2.0 for w,uv,_ in manual])
    result = least_squares(residual,np.zeros(n),loss='soft_l1',f_scale=1.9,bounds=(-3,3))
    return camera(result.x)


def fit_main(cam,points,sd=None):
    """Refine an existing field fit with small pose and focal length corrections.

    Keep the optical centre and the high-order term from the event model.
    Points are (label, world XYZ in metres, measured pixel centre). Fiducial
    templates carry more weight than a hand click on a rail or post.
    """
    eye=SC.blender_matrix_world(cam)[:3,3]
    prior=np.array([*eye,*cam['rvec'],cam['fx'],cam['fy'],*cam['k']])
    if sd is None:
        sd=np.array([.078,.24,.07,.008,.008,.008,22.,21.,.12,.53,0.])
    def camera(x):
        p=prior+sd*x
        mat=SC.rodrigues(p[3:6])
        cs={k:cam[k] for k in ('cx','cy')}
        cs.update(rvec=p[3:6].tolist(),tvec=(-mat@p[:3]).tolist(),fx=float(p[6]),fy=float(p[7]),k=p[8:].tolist())
        return cs
    weights=np.array([.95 if label.startswith('tag') else (2.65 if label.endswith(('cap','post')) else 1.65) for label,_,_ in points])
    world=np.array([x for label,x,u in points])
    observed=np.array([u for label,x,u in points])
    def residual(x):
        c=camera(x)
        shift=((SC.project(c,world)-observed)/weights[:,None]).ravel()
        return np.r_[x,(x[6]-x[7])/.35,shift]
    res=least_squares(residual,np.zeros_like(prior),bounds=(-3.,3.),loss='soft_l1',f_scale=1.65)
    return camera(res.x)


def field_report(cam, marks):
    points = marks['fit']
    fit = fit_main(cam,points)
    if not SC.valid_mask(fit).all():
        raise ValueError('Lens model does not cover the whole field picture')
    groups = dict(tags=[q for q in points if q[0].startswith('tag')],
                  edges=[q for q in points if not q[0].startswith('tag')],
                  check=marks['check'])
    errors = {}
    for name, group in groups.items():
        delta = np.array([[SC.project(c,w)[0]-u for _,w,u in group] for c in (cam,fit)])
        errors[name] = dict(points=[q[0] for q in group], xy_error_px=delta.round(3).tolist(),
                            rms_px=np.sqrt((delta**2).sum(-1).mean(-1)).round(3).tolist())
    return dict(fitted=fit, errors=errors, size=[1920,540], source=marks['source'])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--match',default='2026oncmp2_qm75')
    ap.add_argument('--from-match',default='2026oncmp2_qm27')
    ap.add_argument('--real',type=Path)
    ap.add_argument('--final',type=Path)
    ap.add_argument('--indices',help='source frames with --real, job indices with --final')
    ap.add_argument('--field-marks',type=Path,help='fit the upper camera from field marks and exit')
    ap.add_argument('--observations',type=Path)
    ap.add_argument('--markers',type=Path,help='optional measured control points, keyed by camera name')
    ap.add_argument('--settings', type=Path,
                    help='camera name to intrinsics and pose, or an event_looks.json file')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--lens',action='store_true')
    ap.add_argument('--print-check',type=int,choices=(0,90,180,270),help='diagnose field-view offsets at a known rotation')
    a=ap.parse_args()
    cv2.setNumThreads(1)
    calibration = FM.ROOT/'data/out'/a.from_match/'calibration.json'
    cam = json.loads(calibration.read_bytes())['camera']
    if a.field_marks:
        result = field_report(cam,json.loads(a.field_marks.read_bytes()))
        a.out.write_text(json.dumps(result,indent=1,allow_nan=False))
        for k,v in result['errors'].items():
            print(k,'RMS px before and after',v['rms_px'])
        return
    c = dict(field=dict(fitted=cam,size=[1920,540],place=[0,0]))
    c.update({v['name']:v for v in HC.views(a.match)})
    if a.settings:
        specs = json.loads(a.settings.read_bytes())
        event = a.match.split('_',1)[0]
        if event in specs:
            venue = specs[event]
            specs = dict(venue.get('view_fits',{}))
            if 'field_fit' in venue:
                specs['field'] = venue['field_fit']
        for key,v in specs.items():
            c[key]['fitted'] = v.get('fitted',v)
    centres = {}
    if a.observations:
        obs=json.loads(a.observations.read_bytes())['observations']
    else:
        indices = list(map(int,a.indices.split(',')))
        files = ([a.real/f'real_f{t}.png' for t in indices] if a.real else
                 [a.final/f'full_{t:05d}.png' for t in indices])
        files = list(files)
        obs=see(files,c)
        if a.print_check is not None:
            centres = sheet_centres(files,c['field']['fitted'],a.print_check)
            for t,q in centres.items():
                print(t,q)
    manual = json.loads(a.markers.read_bytes()) if a.markers else {}
    test = {}
    for name,e in obs.items():
        print(name,[(t,o['n'],o['print_turn_deg'],o['original_error_px'],o['typical_scatter']) for t,o in e.items()])
        group=corners(e)
        marked=[(np.atleast_2d(x),np.atleast_2d(uv),tag) for tag,x,uv in manual.get(name,[])]
        if len(group)*4+len(marked)<9:
            continue
        base=c[name]['fitted']
        fit=solve(base,group,marked,a.lens)
        errors = {kind:[rms(model,rows) for model in (base,fit)] for kind,rows in (('tags',group),('manual',marked))}
        print('rms',errors,'pos',SC.blender_matrix_world(fit)[:3,3].round(3),'f,k',fit['fx'],fit['k'])
        test[name]=dict(fit=fit,errors=errors)
    a.out.write_text(json.dumps(dict(observations=obs,results=test,centres=centres),indent=1,allow_nan=False))


if __name__=='__main__':
    main()
