"""A no-training, three-way appearance check, separate from the production matcher.

One real, tracked field crop at a time. Infer scale from the calibrated
field and the centroid. Compare to each alliance partner's atlas, using
the same features, exposure, measured scale and local search for each.
No names, poses, time, launch data or simulated team locations enter the
scores. The tracker-supplied team is used for evaluation only. Repeat after
blanking the lower section of both the real and the reference images.

Use heading_study.py --atlas for the new machines. Repeat with the same
--job and add --original-bots to make the old machines in the same light.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import cv2
import numpy as np

import heading_study as HS
import synth_camera as SC
from realism_refs import crop, caption, grid


def examples(real, measurements, camera):
    """Return tiles with no location-dependent orientation or team metadata."""
    eye = SC.blender_matrix_world(camera)[:3,3]
    tiles, labels = [], []
    for fr in measurements['moments']:
        img = cv2.imread(str(real/f"real_f{fr['source']}.png"))
        if img is None:
            raise FileNotFoundError(fr['source'])
        for r in fr["robots"]:
            centre = np.array(r["real"])
            ray = SC.cam_rays(camera,[centre]) @ SC.rodrigues(camera['rvec'])
            p = eye + ray[0] * ((.265 - eye[2]) / ray[0,2])
            tangent = np.cross([0,0,1],eye-p)
            tangent /= np.linalg.norm(tangent)
            l,u = SC.project(camera,[p-.5*tangent,p+.5*tangent])
            ppm = np.linalg.norm(l-u)
            tile = crop(img[:540],centre,(round(ppm*1.76),round(ppm*1.24)))
            tiles.append(cv2.resize(tile,(176,124),interpolation=cv2.INTER_LINEAR))
            labels.append(dict(index=fr["index"],team=str(r["team"]),width=r["size"][0],height=r["size"][1],
                               speed_ft_s=round(r["speed"],2)))
    return tiles,labels


def vectors(tiles, upper):
    """Nine alignments, three scales. Blank the lower region before extracting features."""
    vals=[]
    for im in tiles:
        q = im.copy()
        if upper:
            # The image centre is the middle of the real detection. Hide
            # everything below that centre plus 4 px, even when aligning.
            q[66:] = (155,137,143)
        vals.append(HS.features(q,True))
    planes=[]
    for w,h in ((136,94),(146,99),(128,87)):
        p,q=(124-h)//2,(176-w)//2
        planes.extend([np.stack([HS.pool(v[p+dy:p+h+dy,q+dx:q+w+dx]) for v in vals])
                       for dy in (-8,0,8) for dx in (-10,0,10)])
    return np.stack(planes)


def normalise(x,upper):
    xx,yy=np.meshgrid(np.linspace(-1,1,HS.PW),np.linspace(-1,1,HS.PH))
    weight=np.clip(1.4-.59*xx**2-.48*yy**2,.23,1.)[...,None].astype('float32')
    if upper:
        weight[11:] = 0.
    z=(x*weight).reshape(-1,weight.shape[0]*weight.shape[1]*x.shape[-1])
    return z / np.maximum(.01,np.linalg.norm(z,axis=1))[:,None]


def compare(tiles,labels,models,upper):
    vec = normalise(vectors(tiles,upper),upper)
    results = []
    for templates, meta in models:
        names = [str(b['team']) for b in meta['bots']]
        sides = {str(b['team']):b['alliance'] for b in meta['bots']}
        if set(names) != set(templates):
            raise ValueError('Profile/label mismatch')
        bank = normalise(np.stack([templates[k] for k in names]),upper)
        # A single opinion per candidate regardless of the atlas stride.
        sims = (vec @ bank.T).reshape(27,len(labels),len(names),-1)
        sims[4::9] += .012
        answer = []
        for i,row in enumerate(labels):
            allowed=[k for k in names if sides[k]==sides[row['team']]]
            votes={k:float(sims[:,i,names.index(k)].max()) for k in allowed}
            pred=max(votes,key=votes.get)
            alt=max(v for k,v in votes.items() if k!=row['team'])
            margin = votes[row['team']]-alt
            answer.append(dict(votes={k:round(v,5) for k,v in votes.items()},winner=pred,
                               correct=pred==row['team'],margin=round(margin,5)))
        results.append(answer)
    return results


def summarize(labels,result):
    groups=defaultdict(list)
    for i,row in enumerate(labels):
        for group in ('all',row['team'],'slow' if row['speed_ft_s']<2 else 'fast' if row['speed_ft_s']>5 else 'middle'):
            groups[group].append(i)
    out={}
    for g,ids in groups.items():
        previous,current=[sum(r[i]['correct'] for i in ids) for r in result]
        won=sum(not result[0][i]['correct'] and result[1][i]['correct'] for i in ids)
        lost=sum(result[0][i]['correct'] and not result[1][i]['correct'] for i in ids)
        gap=[round(float(np.median([r[i]['margin'] for i in ids])),4) for r in result]
        out[g]=dict(n=len(ids),before=previous,trial=current,gained=won,lost=lost,median_margin=gap)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',type=Path,required=True,help='render folder of original robot atlas')
    p.add_argument('--trial',type=Path,required=True)
    p.add_argument('--pairs',type=Path,required=True,help='original set from realism_score')
    p.add_argument('--real',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--one-fill', type=float, help='single fraction to use for all variable-load examples')
    a=p.parse_args()
    cv2.setNumThreads(1)
    rec=json.loads(a.pairs.read_bytes())
    cam=json.loads((Path(rec['final'][-1])/'truth.json').read_bytes())['camera']
    tiles,labels=examples(a.real,rec,cam)
    models=[]
    for folder in (a.before,a.trial):
        meta=json.loads((folder.parent/'atlas.json').read_bytes())
        bank,poses,_=HS.bank(folder)
        if a.one_fill is not None and not meta.get('original'):
            select=np.isclose(poses[:,1],a.one_fill)
            if len(np.unique(poses[:,0])) != select.sum():
                p.error('--one-fill must specify an available load for every angle')
            bank={k:v[select] for k,v in bank.items()}
        models.append((bank,meta))
    counts=[len(next(iter(bank.values()))) for bank,_ in models]
    if a.one_fill is not None and counts[0]!=counts[1]:
        p.error('unequal numbers of templates')
    report=dict(match=rec["match"],labels=labels,folders=[str(a.before),str(a.trial)],
                views_each=counts,one_fill=a.one_fill)
    for name,upper in (('whole',False),('upper',True)):
        result=compare(tiles,labels,models,upper)
        sums=summarize(labels,result)
        print(name,sums['all'])
        print({k:(s['before'],s['trial'],s['n']) for k,s in sums.items() if k.isdigit()})
        report[name]=dict(summary=sums,before=result[0],trial=result[1])
    a.out.write_text(json.dumps(report,indent=1))
    # Same ordering as the fixed sample. Include failures and successes.
    for start in range(0,len(labels),36):
        examples_shown=[]
        for i,tile in enumerate(tiles[start:start+36],start):
            r=labels[i]
            top=caption(tile,f"{r['team']}   i{r['index']}",scale=.4)
            for title in ('whole','upper'):
                old,new=(report[title][j][i] for j in ('before','trial'))
                line=f"{title}  {old['winner']} > {new['winner']}"
                top=caption(top,line,(93,224,129) if new['correct'] else (121,132,255),scale=.38)
            examples_shown.append(top)
        out=grid(examples_shown,6)
        if not cv2.imwrite(str(a.out.with_name(f"{a.out.stem}_{start//36+1}.jpg")),out,[1,95]):
            raise OSError(a.out)


if __name__=='__main__':
    main()
