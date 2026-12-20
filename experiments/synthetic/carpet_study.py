"""Paired colour, pile, compression and ball contact tests for the Ontario composite.

Example: python carpet_study.py --real refs --before previous/optical --after new/optical \
    --label study --out sheets --indices 40,96,400

Restrict candidates to the floor in the fitted cameras. Keep quiet carpet
samples on both sides of a comparison and save the coordinates for reuse.
Use --patches study_carpet.json for a subsequent material trial on exactly
the same trajectories. All numbers are estimated from finished pixels.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import cv2
import numpy as np

from matcher_crops import frame
from realism_refs import caption, grid
from realism_score import gray, read, write
import synth_camera as SC

ORIGIN = {'wide': (0,0), 'red': (0,545), 'blue': (965,545)}
SIZE = 16
MEASURES = ('R','G','B','light','contrast','fine','medium','broad','across','down','blocks')


def cameras(spec):
    return dict(wide=spec['field_fit']['fitted'],
                **{s: spec['view_fits']['view_'+s]['fitted'] for s in ('red','blue')})


def samples(cam, view):
    """Grid in image pixels. Back-project its central ray to the floor."""
    ox, oy = ORIGIN[view]
    if view == 'wide':
        ranges = [(162,1730,169,275)]
    else:
        ranges = [(67,892,294,369), (66,443,370,421), (240,443,421,480),
                  (60,880,483,534)]
        if view == 'blue':
            ranges = [(955-x1,955-x0,y0,y1) for x0,x1,y0,y1 in ranges]
    px = np.array([(x,y) for x0,x1,y0,y1 in ranges
                   for x in range(x0,x1-SIZE+1,SIZE) for y in range(y0,y1-SIZE+1,SIZE)])
    rays = SC.cam_rays(cam, px+(SIZE-1)*.5) @ SC.rodrigues(cam['rvec'])
    eye = SC.blender_matrix_world(cam)[:3,3]
    floor = eye - rays*eye[2]/rays[:,2:3]
    x, y = floor[:,:2].T
    ok = (x>.15)&(x<16.39)&(y>.15)&(y<7.95)&(rays[:,2]<0)
    # Hubs, bump plates, starting tape, tower feet, and the centre tape.
    for centre in (4.626,11.915):
        ok &= (abs(x-centre)>.97) | (abs(y-4.035)>2.98)
    for centre in (4.0,7.25,8.27,9.29,12.54):
        ok &= abs(x-centre)>.103
    ok &= (abs(x-8.27)<4.85) | (abs(y-4.035)>.12)
    return px[ok]+[ox,oy], floor[ok,:2]


def texture(im, coords):
    # Centre the filters on full-image patches. Cropping before blurring
    # reflects the edges and understates high-frequency grain.
    a, b = np.indices((SIZE, SIZE))
    y = coords[:,1,None,None] + a
    x = coords[:,0,None,None] + b
    samples = im[y,x].astype('f')
    rgb = samples.mean((1,2))[:,::-1]
    luma = gray(im)
    shape = luma[y,x]
    light = shape.mean((1,2))
    sd = shape.std((1,2))
    quiet = ((light > 49) & (light < 200) & (sd < 12.) &
             (np.ptp(rgb,axis=1)<42.) & (np.ptp(shape,axis=(1,2))<69.) &
             (np.ptp(samples,axis=3).max((1,2)) < 71))
    smooth = [cv2.GaussianBlur(luma,(0,0),s)[y,x] for s in (1.,2.35)]
    fine = (shape-smooth[0]).std((1,2))
    mid = (smooth[0]-smooth[1]).std((1,2))
    broad = smooth[1].std((1,2))
    horiz = np.abs(np.diff(shape,axis=2))
    vert = np.abs(np.diff(shape,axis=1))
    edge = np.concatenate([horiz.reshape(len(coords),-1),vert.reshape(len(coords),-1)],axis=1)
    blocks = np.concatenate([(x[:,:,1:]%8==0).reshape(len(coords),-1),
                             (y[:,1:,:]%8==0).reshape(len(coords),-1)],axis=1)
    boundary = (edge*blocks).sum(1)/blocks.sum(1)
    other = (edge*~blocks).sum(1)/(~blocks).sum(1)
    return np.column_stack([rgb, light, sd, fine, mid, broad, horiz.mean((1,2)),
                            vert.mean((1,2)), boundary/np.maximum(other,.2)]), quiet


def contact(im):
    """Quiet floor next to a roughly round, isolated ball in the wide shot.
    Compare a narrow strip below the ball with its flanks. Ignore crowds,
    mid-air streaks, coloured lines, dark objects and clipped circles.
    """
    roi = im[162:287,165:1760]
    h,s,v = cv2.split(cv2.cvtColor(roi,cv2.COLOR_BGR2HSV))
    mask = ((h>=16)&(h<=38)&(s>82)&(v>120)).astype('uint8')
    _,labels,stats,points = cv2.connectedComponentsWithStats(mask,8)
    rows = []
    for i, (x,y,w,h,area) in enumerate(stats[1:],1):
        if not (8<=w<=20 and .81<h/w<1.23 and .59<area/(w*h)<.95):
            continue
        u,t = np.rint(points[i]).astype(int)
        if u-w<0 or u+w>=roi.shape[1] or t-h<0 or t+h>=roi.shape[0]:
            continue
        cut = roi[t-h:t+h+1,u-w:u+w+1]
        others = labels[t-h:t+h+1,u-w:u+w+1]
        if np.any((others!=i)&(others>0)):
            continue
        b,a = np.indices(cut.shape[:2])
        a,b = (a-w)/w,(b-h)/h
        side = (abs(a)>.68)&(abs(b)<.56)
        below = (abs(a)<.40)&(b>.48)&(b<.81)&(others==0)
        if below.sum()<6:
            continue
        g = gray(cut)
        ref = g[side]
        tint = cut[side].mean(0)
        if not (65<ref.mean()<197 and ref.std()<15 and np.ptp(tint)<44):
            continue
        rows.append([float(ref.mean()-g[below].mean()),float(g[others==i].mean()-ref.mean()),
                     float(cut[below,2].mean()-cut[below,0].mean()-(tint[2]-tint[0]))])
    return rows


def under_bumper(im):
    """Shadow and colour below strongly coloured strips in the upper view.

    Walk down from the actual edge to a neutral reference on nearby
    carpet. Ignore the coloured ramps and the bottom rail. These estimates
    only apply to clear contacts, not to every robot in a frame.
    """
    roi = im[150:293,188:1735]
    h,s,v = cv2.split(cv2.cvtColor(roi,cv2.COLOR_BGR2HSV))
    g = gray(roi)
    rows = []
    for side, hue in [(1,(h<11)|(h>169)),(-1,(h>100)&(h<131))]:
        ok = (hue & (s>94)&(v>64)).astype('uint8')
        ok = cv2.morphologyEx(ok, cv2.MORPH_CLOSE, np.ones((3,6),'uint8'))
        _,labels,stats,_ = cv2.connectedComponentsWithStats(ok,8)
        for i, (x,y,w,ht,area) in enumerate(stats[1:],1):
            if not (31<w<126 and 6<=ht<=35 and area/(w*ht)>.21 and y+ht<125):
                continue
            if (x<555 and x+w>374) or (x<1205 and x+w>1023):
                continue
            # A few disjoint runs near the bottom of the bumper. Use
            # the median of a component, so a long side has one vote.
            pix = []
            for u in range(x+2,x+w-2):
                edges = np.flatnonzero(labels[y:y+ht,u]==i)
                if len(edges)<5 or edges[-1]<ht*.41:
                    continue
                b = y+edges[-1]+1
                local = roi[b:b+15,u].astype('f')
                if np.ptp(local[7:].mean(0))>44 or np.ptp(local[7:])>87:
                    continue
                shade = local[1:5].mean(0)
                clear = local[9:15].mean(0)
                foot = g[b+1:b+5,u].mean()
                ref = g[b+9:b+15,u].mean()
                if ref<65 or ref>201 or np.ptp(shade)>70:
                    continue
                pix.append([ref-foot,side*((shade[2]-shade[0])-(clear[2]-clear[0]))])
            if len(pix)>=10:
                rows.append(np.median(pix,0))
    return rows


def tally(vals):
    v = np.asarray(vals)
    return dict(n=len(vals), **dict(zip(MEASURES,np.round(np.median(v,axis=0),3).tolist())))


def read_image(path, index, start, video):
    if video:
        return frame(path/'broadcast.mp4',index-start,30)
    return read(path/f'full_{index:05d}.png')


def study(real, before, after, indices, label, out, cams, patches=None, video=False, source0=248):
    out.mkdir(exist_ok=True,parents=True)
    names = ['real', 'before'] + (['after'] if after else [])
    grids = {view:samples(cam,view) for view,cam in cams.items()}
    chosen = {}
    targets = {}
    boxes = defaultdict(list)
    shadows = defaultdict(list)
    bumpers = defaultdict(list)
    if patches:
        frozen = json.loads(patches.read_bytes())['patches']
    starts = {}
    for path in [before]+([after] if after else []):
        if video:
            starts[path] = json.loads((path/'truth.json').read_bytes())['frames'][0]['job_index']
    for j,i in enumerate(indices):
        ims = [read(real/f'real_f{i+source0}.png'),read_image(before,i,starts.get(before),video)]
        if after:
            ims.append(read_image(after,i,starts.get(after),video))
        if not all(v.shape==(1080,1920,3) for v in ims):
            raise ValueError('Use the full, uncropped 1080p composite')
        for name,im in zip(names,ims):
            shadows[name].extend(contact(im))
            bumpers[name].extend(under_bumper(im))
        for view,(coords,xy) in grids.items():
            metrics, ok = zip(*(texture(im,coords) for im in ims))
            key = f'{view}_{i}'
            ids = np.asarray(frozen[key],int) if patches else np.flatnonzero(np.all(ok,axis=0))
            chosen[key] = ids.tolist()
            for k in ids:
                x,y = xy[k]
                if view=='wide':
                    zone = 'red' if x>11.915 else 'blue' if x<4.626 else 'middle'
                    region = f'{view}_{zone}_'+('back' if y<3.75 else 'front')
                else:
                    region = view+('_front' if coords[k,1]>968 else '_back')
                for key0 in (view,region):
                    boxes[key0].append(np.array([m[k] for m in metrics]))
            if j < 4:
                regions = {'wide': (748,161,462,127), 'red': (103,861,462,214), 'blue': (1361,861,462,214)}
                x,y,w,h = regions[view]
                targets.setdefault(view,[]).append(grid([caption(im[y:y+h,x:x+w].copy(),f'{name}   f{i+source0}')
                                                          for im,name in zip(ims,names)],len(names)))
    result = dict(label=label,indices=indices,source0=source0,encoded=video,patches=chosen,summary={},contact={})
    for k, group in boxes.items():
        v = np.asarray(group)
        result['summary'][k] = {n:tally(v[:,j]) for j,n in enumerate(names)}
        result['summary'][k]['light_mae'] = np.mean(abs(v[:,:,3]-v[:,0:1,3]),axis=0).round(3).tolist()
        result['summary'][k]['fine_mae'] = np.mean(abs(v[:,:,5]-v[:,0:1,5]),axis=0).round(3).tolist()
        result['summary'][k]['rgb_mae'] = np.mean(abs(v[:,:,:3]-v[:,0:1,:3]),axis=(0,2)).round(3).tolist()
        if k in ORIGIN:
            print(k, len(group), {n:[round(m[t],2) for t in ['light','contrast','fine','medium','broad']]
                                  for n in names for m in [result['summary'][k][n]]})
    for key, rows in shadows.items():
        if rows:
            result['contact'][key] = dict(n=len(rows),**dict(zip(('shadow','ball_light','warmth'),
                                                               np.median(rows,0).round(3).tolist())))
    print('isolated balls',result['contact'])
    result['bumpers'] = {k:dict(n=len(rows),**dict(zip(('shadow','tint'),
                               np.median(rows,0).round(3).tolist()))) for k,rows in bumpers.items() if rows}
    print('isolated bumpers',result['bumpers'])
    for view,rows in targets.items():
        write(out/f'{label}_carpet_{view}.jpg',np.vstack(rows))
    (out/f'{label}_carpet.json').write_text(json.dumps(result,indent=1,allow_nan=False)+'\n')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before',type=Path,required=True)
    parser.add_argument('--after',type=Path)
    parser.add_argument('--real',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--label',required=True)
    parser.add_argument('--indices',required=True)
    parser.add_argument('--event',default='2026oncmp2')
    parser.add_argument('--settings',type=Path,default=Path(__file__).with_name('event_looks.json'))
    parser.add_argument('--source0',type=int,default=248)
    parser.add_argument('--patches',type=Path,help='reuse coordinates saved on this camera and time set')
    parser.add_argument('--video',action='store_true',help='seek matching frames in both finished movies')
    args=parser.parse_args()
    cv2.setNumThreads(1)
    study(args.real,args.before,args.after,list(map(int,args.indices.split(','))),args.label,args.out,
          cameras(json.loads(args.settings.read_bytes())[args.event]),args.patches,args.video,args.source0)
