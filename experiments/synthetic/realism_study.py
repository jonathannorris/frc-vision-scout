"""Same-side robot studies, separate from all timed comparisons and training truth.

The local pose manifest maps team -> rows of [match suffix, absolute source
frame, camera, estimated azimuth in degrees from intake towards +Y, staged
load, side description, x/y crop shifts, size multiplier, optional joint
settings (head_deg and/or slide_fraction)]. Shifts are in
units of the candidate width. Never writes any real reference into job.json.
At a given angle every model sees the same camera. Pose trials have no
match timing or ground truth and must not be used as replay frames.
"""
import argparse
from pathlib import Path
import json

import cv2
import numpy as np

import synth_camera as SC
from realism_refs import caption, crop, grid


def rows(poses):
    return [(t,*q[:9],q[9] if len(q)>9 else {}) for t, views in poses.items() for q in views]


def build(src, poses, dst, original):
    data = json.loads((src/'job.json').read_bytes())
    r = rows(poses)
    times = [1+3*i for i in range(len(r))]
    dst.mkdir(parents=True,exist_ok=False)
    X,Y = 8.27,4.03
    distance, el = 3.15, np.radians(10.)
    centre = np.array([X,Y,.276])
    back = np.array([0., np.cos(el), np.sin(el)])
    right = np.array([-1.,0.,0.])
    mw = np.eye(4)
    mw[:3,:3] = np.column_stack([right,np.cross(back,right),back])
    mw[:3,3] = centre+distance*back
    pin = SC.PinholePlan(840,512,840*distance/1.68,1)
    deck = [dict(kind='box',name='study_carpet',role='field',mat='carpet',
                 loc=[X,Y,-.018],size=[21.,15.,.036])]
    job = dict(match=data['match'],fps=data['fps'],camera=dict(matrix_world=mw.tolist(),pinhole=pin.to_dict()),
               materials=data['materials'],lights=data['lights'],world=data['world'],views=[],
               static=deck,keys={},floor_balls=dict(points=[]),flight_balls=[],visible={},
               source_frames=[None]*len(r),blender_frames=times,robots=data['robots'],id_colors=data['id_colors'],
               study='Staged viewing angles only. No match motion or ground truth.')
    for bot in job['robots']:
        root, number = bot['name'], str(bot['team'])
        # The original 610 puts the intake card at -X, and 10554 puts the box there.
        correction = 180 if original and number in ('610','10554') else 0
        if any('load_from' in p for p in bot['parts']):
            bot['load'] = [v[5] if v[0]==number else 0 for v in r]
        job['keys'][root]=[]
        for f, row in zip(times,r):
            yaw = np.radians(90 - row[4]+correction)
            for df in (-1,0,1):
                job['keys'][root].append([f+df, X,Y,0 if row[0]==number else -40, yaw])
        for j in bot.get('joints',[]):
            if j['motion']=='slide':
                job['keys'][root+'_'+j['name']] = [[f,j['travel']*row[-1].get('slide_fraction',min(1.,.55+row[5]/50))-.041,0.,0.,0.]
                                                   for f,row in zip(times,r)]
            else:
                job['keys'][root+'_'+j['name']] = [[f,*j['loc'],np.radians(row[-1].get('head_deg',[0,18,-15,22][i%4]))]
                                                   for i,(f,row) in enumerate(zip(times,r))]
    (dst/'job.json').write_text(json.dumps(job,separators=(',',':')))
    print('frames',','.join(map(str,range(len(r)))))


def save(path, img):
    if not cv2.imwrite(str(path),img,[cv2.IMWRITE_JPEG_QUALITY,97]):
        raise OSError(path)


def render_sheet(ref, poses, before, trial, out, label, event):
    out.mkdir(parents=True,exist_ok=True)
    tiles = {}
    small = []
    for i, (team,m,src,view,deg,load,side,dx,dy,zoom,settings) in enumerate(rows(poses)):
        d = ref/f'{event}_{m}'
        records = json.loads((d/'candidates.json').read_bytes())['crops']
        item = next(q for q in records if (q['source'],q['view'],q['team'])==(src,view,team))
        w = int(round(item['width']*zoom))
        centre = np.array(item['centre']) + item['width']*np.array([dx,dy])
        image = cv2.imread(str(d/f'real_f{src}.png'))
        tile = crop(image,centre,(w,round(w*512/840)))
        scene = [caption(cv2.resize(tile,(480,293),interpolation=cv2.INTER_CUBIC),
                         f"REAL   {team}    {m} f{src}   {view}    {side}",(216,239,249))]
        small.append(cv2.resize(scene[0],(360,240),interpolation=cv2.INTER_AREA))
        for where,title in [(before,'BEFORE'),(trial,label)]:
            if not where:
                continue
            img = cv2.imread(str(where/f'beauty_{i:05d}.png'))
            text = f"{title}   {team}    staged {deg} deg    "
            text += f"{load} balls" if where==trial else 'original load'
            if where==trial and 'head_deg' in settings:
                text += f"   head {settings['head_deg']} deg"
            scene.append(caption(cv2.resize(img,(480,293),interpolation=cv2.INTER_AREA),text))
        if before and trial:
            tiles.setdefault(team,[]).append(grid(scene,3))
    for team,pictures in tiles.items():
        save(out/f'{label}_sides_{team}.jpg',np.vstack(pictures))
    if not tiles:
        save(out/f'{label}_angles.jpg',grid(small,4))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--poses',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--job',type=Path)
    ap.add_argument('--original',action='store_true')
    ap.add_argument('--before',type=Path)
    ap.add_argument('--trial',type=Path)
    ap.add_argument('--ref',type=Path)
    ap.add_argument('--label',default='study')
    ap.add_argument('--event',default='2026oncmp2')
    a=ap.parse_args()
    poses=json.loads(a.poses.read_text())
    if a.job:
        build(a.job,poses,a.out,a.original)
    else:
        render_sheet(a.ref,poses,a.before,a.trial,a.out,a.label,a.event)


if __name__=='__main__':
    main()
