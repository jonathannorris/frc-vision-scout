"""Compare the distribution of yellow on the floor of the wide camera.

These are areas of visible yellow, not ball counts. Keep just rays that
hit the playing area at the height of a resting ball. Omit robot boxes
in all three pictures, freeze the zone boundaries, and normalise by each
picture's total to separate differences of shape from differences of hue.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import field_model as FM
from realism_score import real_box, read, write
from realism_refs import caption, grid
import synth_camera as SC


def measurements(cam):
    j,i = np.mgrid[138:353,45:1883]
    rays = SC.cam_rays(cam,np.column_stack([i.ravel(),j.ravel()]))@SC.rodrigues(cam['rvec'])
    eye = SC.blender_matrix_world(cam)[:3,3]
    x,y,_ = (eye + rays*(FM.BALL_R-eye[2])/rays[:,2:3]).T
    inside = (x>0)&(x<FM.L)&(y>0)&(y<FM.W)
    # Tilted plates, players, the hub and off-field material along
    # the far side cannot serve as open floor.
    usable = inside.copy()
    for k in (FM.G.HUB_BLUE,FM.G.HUB_RED):
        usable &= (abs(x-k[0])>.77)|(abs(y-FM.CY)>1.12)
    ends = np.minimum(x,FM.L-x)
    side = np.minimum(y,FM.W-y)
    zones = {'blue': x<4.,'red':x>FM.L-4.,'middle':ends>=4.,
             'by_end_wall':ends<1.12,'by_guardrail':side<.75,
             'along_seam':(ends>5.26)&(abs(y-FM.CY)<.6),
             'bump_foot':(ends>5.26)&(ends<6.38)&(side>1.15),
             'central_block':(abs(x-FM.CX)<1.14)&(abs(y-FM.CY)<2.39)}
    u=np.minimum((x/FM.L*12).astype(int),11)
    v=np.minimum((y/FM.W*4).astype(int),3)
    return i[usable.reshape(i.shape)],j[usable.reshape(j.shape)],{k:z[usable] for k,z in zones.items()},(v*12+u)[usable]


def mask(im):
    h,s,v = cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV))
    return (h>=14)&(h<=38)&(s>75)&(v>126)


def pict(files):
    return {row['job_index']:row for row in json.loads((files/'truth.json').read_bytes())['frames']}


def evaluate(real,before,after,indices,cam,tracks,out,label):
    u,v,zones,cell = measurements(cam)
    names = ['recording','before','after']
    poses = [pict(p) for p in (before,after)]
    out.mkdir(exist_ok=True,parents=True)
    reviews = []
    measurements_by_frame = {}
    for index in indices:
        origin = poses[0][index]['source_frame']
        if origin != poses[1][index]['source_frame']:
            raise ValueError('Mismatched replay timing')
        j = origin-tracks['tracks_f0']
        background=np.ones((540,1920),np.uint8)
        actual=[real_box(t,j) for t in tracks['tracks'].values() if t['status'][j]=='d']
        for box in actual+[r['box_amodal'] for d in poses for r in d[index]['robots'] if r.get('box_amodal')]:
            x0,y0,x1,y1 = np.rint(box).astype(int)
            cv2.rectangle(background,(x0-1,y0-1),(x1+1,y1+1),0,-1)
        ims = [read(real/f'real_f{origin}.png')[:540]]+[read(p/f'full_{index:05d}.png')[:540] for p in [before,after]]
        floor = background[v,u].astype(bool)
        hit = np.array([mask(im)[v,u]&floor for im in ims])
        n = hit.sum(1)
        if np.min(n)<100:
            continue
        values={k:(100*hit[:,z].sum(1)/n).round(3).tolist() for k,z in zones.items()}
        hist=np.array([np.bincount(cell[m],minlength=48) for m in hit])/n[:,None]
        values['half_L1_pct']=(50*abs(hist-hist[0]).sum(1)).round(3).tolist()
        values['yellow_px']=n.tolist()
        measurements_by_frame[index]=values
        if index in indices[:4]:
            for im,name in zip(ims,names):
                cut=im[130:349,72:1848].copy()
                reviews.append(caption(cut,f'{name}   f{origin}'))
    if not measurements_by_frame:
        raise ValueError('No measurable floor')
    summary = {}
    for k in next(iter(measurements_by_frame.values())):
        arr=np.array([row[k] for row in measurements_by_frame.values()])
        values=dict(mean=arr.mean(0).round(3).tolist(),mae=abs(arr-arr[:,:1]).mean(0).round(3).tolist())
        summary[k]=values
        print(k,values)
    for k in range(0,len(reviews),6):
        write(out/f'{label}_floor_fuel_{1+k//6}.jpg',grid(reviews[k:k+6],1))
    (out/f'{label}_piles.json').write_text(json.dumps(dict(order=names,summary=summary,frames=measurements_by_frame),indent=1)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ['real','before','after','out','tracks']:
        p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--indices',required=True)
    p.add_argument('--label',required=True)
    a=p.parse_args()
    camera=json.loads((a.before/'truth.json').read_bytes())['camera']
    evaluate(a.real,a.before,a.after,[int(v) for v in a.indices.split(',')],camera,
             json.loads(a.tracks.read_bytes()),a.out,a.label)
