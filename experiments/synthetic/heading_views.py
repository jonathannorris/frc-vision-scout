"""Optional second opinion for robot headings using Ontario's two lower views.

Run heading_study.py --estimate first, with field-camera atlas images.
Use the same robots to make a second atlas with --elevation 6. Compare
lower images to this bank at the same sampled times, ignoring score
artwork, clips and likely hub occlusions. The final path is smoothed
in physical field coordinates. Save only local diagnostics and headings.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from collections import defaultdict
import heading_study as HS
import synth_camera as SC
import field_model as FM
import hub_cams
from realism_refs import load_match, caption, grid

def under_rail(views, xyz, alliance):
    # Centre a sample plane at the robot, normal to this view, with the same
    # pixels per metre as the scoreboard-independent field observation.
    for item in views:
        if item['alliance']!=alliance:
            continue
        cam = item['fitted']
        eye = SC.blender_matrix_world(cam)[:3,3]
        vec = eye-xyz
        distance = np.linalg.norm(vec)
        if not 1.82 < distance < 9.5:
            continue
        az = np.arctan2(vec[1],vec[0])
        lateral = np.array([-np.sin(az),np.cos(az),0.])
        up = np.cross(vec/distance,lateral)
        plane = np.array([xyz + x*lateral + y*up for x in [-.57,0,.57] for y in [.34,0,-.34]])
        w,h = item['size']
        uv = SC.project(cam,plane)
        if not np.isfinite(uv).all():
            continue
        x,y = uv.T
        valid = (x>0)&(x<w)&(y>0)&(y<h)
        if not valid[4] or valid.sum()<6:
            continue
        u,v = (uv + item['place']).T
        valid &= ~(((u>=450)&(u<1470)&(v>=916)&(v<1027)) | ((v>=967)&(v<1014)&((u<303)|(u>1585))))
        if not valid[4] or valid.sum()<4:
            continue
        alphas = np.clip((10.-distance)/3.4,.34,1.)*np.mean(valid)
        # The floor-to-track registration is less certain when driving up the ramp.
        alphas *= max(.51,1.-3.2*abs(xyz[2]-.265))
        # Downweight a probable occlusion by the hub, including its low tag strip.
        hub = np.array(FM.G.HUB_RED if alliance=='red' else FM.G.HUB_BLUE)
        ax = (eye[:2]-xyz[:2])
        t = np.clip(np.dot(hub-xyz[:2],ax)/np.dot(ax,ax),0.,1.)
        d = np.linalg.norm(hub-xyz[:2]-ax*t)
        if d<1.21:
            alphas *= np.clip((d-.44)/.72,0,1.)
        if alphas>.08:
            yield item,az,lateral,up,alphas

def read_low(fr,match,inputs,views,ref):
    targets = defaultdict(list)
    tiles, angles, weights, indices = [defaultdict(list) for _ in range(4)]
    for s,rec in inputs.items():
        q=fr['tracks'][s]
        al='red' if s[0]=='R' else 'blue'
        xy=np.array([q['x'],q['y']],float).T
        for j,(f,_) in enumerate(rec['angles']):
            f=int(f)
            x,y=xy[f]
            p=np.array([x,y,.265+FM.bump_surface(x,y)])
            for v,az,u,w,c in under_rail(views,p,al):
                targets[f].append((s,j,v,az,u,w,c,p))
    gx,gy=np.meshgrid((np.arange(176)-87.5)/100,(61.5-np.arange(124))/100)
    for f,items in sorted(targets.items()):
        path=ref/f"real_f{fr['tracks_f0']+f}.png"
        im=cv2.imread(str(path))
        if im is None:
            raise OSError(path)
        for s,j,v,az,u,w,c,p in items:
            sample=(p + gx.ravel()[:,None]*u + gy.ravel()[:,None]*w)
            pix=(SC.project(v['fitted'],sample)+v['place']).reshape(124,176,2).astype('float32')
            tile=cv2.remap(im,pix,None,cv2.INTER_LINEAR,borderValue=(85,85,85))
            u,d=pix.transpose(2,0,1)
            keep=(u>=v['place'][0])&(u<v['place'][0]+v['size'][0])&(d>=v['place'][1])&(d<v['place'][1]+v['size'][1])
            keep &= ~(((u>=449)&(u<1471)&(d>=915)&(d<1028)) | ((d>=966)&(d<1015)&((u<350)|(u>1570))))
            # Remove score graphics before testing the fraction of bumper
            # colour. Low-confidence views should be allowed to abstain.
            tile[~keep]=(144,133,135)
            left,right=keep[61:93,43:87],keep[61:93,87:131]
            c*=np.clip((left.mean()+right.mean())/2,0.,1.)**1.5
            if c<.15: continue
            # Weak test for the expected strip of bumper cloth. A large
            # solid structure between the camera and robot often fails this.
            b,g,r=cv2.split(tile.astype('float32'))
            cloth=(r-np.maximum(g,b)>37) if s[0]=='R' else (b-r>30)&(b-g>16)
            # A broad horizontal stripe near the assumed front bumper
            # can correct a few inches of range error. Reject poles.
            score = cv2.boxFilter(cloth.astype('float32'),-1,(84,18))
            off=score[65:96,72:105].copy()
            y,x=np.mgrid[-15:16,-16:17]
            off*=np.exp(-(x*x+y*y)/(2*20**2))
            val,shift=cv2.minMaxLoc(off)[1::2]
            support=np.clip(val/.42,.025,1.)
            dx,dy=shift[0]-16,shift[1]-15
            if support>.42:
                tile=cv2.warpAffine(tile,np.float32([[1,0,-.78*dx],[0,1,-.74*dy]]),(176,124),borderValue=(144,133,135))
            tiles[s].append(tile)
            angles[s].append([f,az])
            weights[s].append(c*support)
            indices[s].append(j)
    return tiles, angles, weights, indices

def run(root,out,bank,view_fits,ref,dashboard=None):
    heads=json.loads((root/'headings.json').read_bytes())
    match=heads['match']
    fr,m=load_match(match,dashboard)
    views=hub_cams.views(match)
    for v in views:
        v['fitted']=view_fits[v['name']]['fitted']
    low,poses,crops=HS.bank(bank)
    inputs={s:np.load(root/f"fit_{rec['team']}.npz") for s,rec in heads['tracks'].items()}
    out.mkdir(exist_ok=True)
    tiles,angles,weights,indices=read_low(fr,match,inputs,views,ref/match)
    for s,rec in heads['tracks'].items():
        if not tiles[s]:
            continue
        t=rec['team']
        cand=HS.similarities(low[t],tiles[s])
        a=np.array(angles[s]); wt=np.array(weights[s]); ids=np.array(indices[s])
        val,q,bins = HS.evidence(a,poses,cand,wt)
        base=inputs[s]
        new=np.zeros((len(base['angles']),len(bins)))
        new[ids] = val
        np.savez(out/f"low_{t}.npz",scores=cand,angles=a,wt=wt,indices=ids,unary=new,samples=poses)
        picks=[]
        for j in np.linspace(0,len(ids)-1,min(len(ids),24)).astype(int):
            i,az=a[j]
            k=np.argmax(cand[j])
            real=cv2.resize(tiles[s][j][15:109,20:156],(160,110),interpolation=cv2.INTER_AREA)
            picks.append(caption(np.hstack([real,crops[t][k]]),f'{t}  i{int(i)}   {int(poses[k,0])} deg   wt {q[j]:.2f}'))
        cv2.imwrite(str(out/f'low_{t}.jpg'),grid(picks,4),[cv2.IMWRITE_JPEG_QUALITY,96])
        print(s,len(q),'weights',np.percentile(q,[10,50,90]).round(3),flush=True)


def merge(primary, aux, out, profiles, alternate=None, low_weight=.65, gather=0., shoot=0., dashboard=None):
    """Sum evidence on a shared field-angle grid before the temporal fit."""
    heads = json.loads((primary/'headings.json').read_bytes())
    fr, meta = load_match(heads['match'],dashboard)
    if heads['first'] != fr['tracks_f0'] or heads['fps'] != fr['fps']:
        raise ValueError('Tracker clock has changed')
    if alternate:
        more = json.loads((alternate/'headings.json').read_bytes())
        if any(more[k]!=heads[k] for k in ('first','fps','match')):
            raise ValueError('Field passes do not share a clock')
    for slot, row in heads['tracks'].items():
        team = row['team']
        if team != str(meta['robots'][slot]['team']):
            raise ValueError(f'Wrong team in slot {slot}')
        track = fr['tracks'][slot]
        own = FM.G.HUB_BLUE if meta['robots'][slot]['alliance']=='blue' else FM.G.HUB_RED
        outlet = profiles[team]['outlet']
        photo = np.load(primary/f"fit_{team}.npz")
        extra = None
        if (aux/f"low_{team}.npz").is_file():
            side = np.load(aux/f"low_{team}.npz")
            # A side view may be missing on any particular frame.
            if not np.array_equal(photo['angles'][side['indices'],0],side['angles'][:,0]):
                raise ValueError('Side observations are from other frames')
            extra = side['unary']*low_weight
        if alternate:
            alt = np.load(alternate/f"fit_{team}.npz")
            if not np.array_equal(photo['angles'],alt['angles']):
                raise ValueError('Angle banks must see the same tracked crops')
            difference = (HS.evidence(alt['angles'],alt['samples'],alt['scores'],alt['wt'])[0]
                          - HS.evidence(photo['angles'],photo['samples'],photo['scores'],photo['wt'])[0])
            extra = .5*difference if extra is None else extra + .5*difference
        activity = None
        if gather or shoot:
            shot = fr.get('shooting',{}).get(slot,'')
            i = fr['tracks_f0']
            firing = [int(v=='1') for v in shot[i:i+len(track['x'])]]
            activity = dict(gather=gather,shoot=shoot,firing=firing if len(firing)==len(track['x']) else None)
        yaw,_ = HS.orient(track,photo['angles'],photo['samples'],photo['scores'],photo['wt'],
                          fr['fps'],None,own,'turret_radius' in outlet,extra,
                          fire_through_front=(outlet.get('bearing_deg',180)==0),activity=activity)
        row['yaw'] = yaw.round(7).tolist()
    out.mkdir(exist_ok=True,parents=True)
    (out/'headings.json').write_text(json.dumps(heads,separators=(',',':'),allow_nan=False))


def main():
    ag = argparse.ArgumentParser(description=__doc__)
    ag.add_argument('--field',type=Path,required=True,help='directory of field observations from heading_study')
    ag.add_argument('--other-field',type=Path,help='optional second bank, e.g. another exposure of the same teams')
    ag.add_argument('--bank',type=Path,help='render folder for the low camera bank')
    ag.add_argument('--ref',type=Path,help='parent of the cached real match folder')
    ag.add_argument('--dashboard',type=Path,help='optional frozen dashboard export root')
    ag.add_argument('--settings',type=Path,default=Path(__file__).with_name('event_looks.json'))
    ag.add_argument('--profiles',type=Path,default=Path(__file__).with_name('robot_profiles.json'))
    ag.add_argument('--out',type=Path,required=True)
    ag.add_argument('--observations',type=Path,help='reuse previously computed auxiliary evidence')
    ag.add_argument('--low-weight',type=float,default=.65)
    ag.add_argument('--gather',type=float,default=0.,help='weight for intake on approach to starting pile')
    ag.add_argument('--shoot',type=float,default=0.,help='weight for rough shooting windows in export')
    a = ag.parse_args()
    cv2.setNumThreads(1)
    if not a.observations:
        if not a.bank or not a.ref:
            ag.error('Supply --bank and --ref or an existing --observations folder')
        match = json.loads((a.field/'headings.json').read_bytes())['match']
        views = json.loads(a.settings.read_bytes())[match.split('_',1)[0]]['view_fits']
        a.out.mkdir(parents=True,exist_ok=False)
        run(a.field,a.out,a.bank,views,a.ref,a.dashboard)
    merge(a.field,a.observations or a.out,a.out,json.loads(a.profiles.read_bytes()),a.other_field,
          a.low_weight,a.gather,a.shoot,a.dashboard)


if __name__ == '__main__':
    main()
