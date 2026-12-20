"""Show the replay at the end cameras, using each camera's own calibration.

The side studies in realism_study.py isolate a design on an empty carpet.
This is a stricter visual check. Use actual play, shutter, occluders, full
graphics, trajectories, simulated fuel and end cameras. Never use these
unverified tracker projections for labels. Every window has the same pixel
size across the three pictures. Use --pick to save only visually confirmed
examples from a first run. For the Ontario broadcast layout.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import cv2
import numpy as np

import hub_cams
from realism_refs import caption, crop, grid, load_match
from realism_score import read, write
import synth_camera as SC


def cameras(record, default):
    fits = record.get('event_look', {}).get('view_fits', {})
    return {s:fits.get('view_'+s,{}).get('fitted',v) for s,v in default.items()}


def examine(real, before, trial, out, label, indices, dashboard=None, pick=None):
    t = [json.loads((p/'truth.json').read_bytes()) for p in (before,trial)]
    match = t[0]['match']
    if match!=t[1]['match'] or t[0]['teams']!=t[1]['teams']:
        raise ValueError('Lineup mismatch')
    fr,meta = load_match(match,dashboard) if dashboard else load_match(match)
    default={v['alliance']:v['fitted'] for v in hub_cams.views(match)}
    old,new=[cameras(v,default) for v in t]
    cams=[new,old,new]
    frames=[]
    for rec in t:
        at={r['blender_frame']:r['index'] for r in rec['render']['timing']['frames']}
        frames.append({at[r['blender_frame']]:r for r in rec['frames']})
    result=defaultdict(list)
    boxes=defaultdict(list)
    for i in indices:
        one,two=[v[i] for v in frames]
        source=one['source_frame']
        assert source==two['source_frame']
        u=source-fr['tracks_f0']
        images=[read(real/f'real_f{source}.png')]+[read(p/f'full_{i:05d}.png') for p in (before,trial)]
        for a,b in zip(one['robots'],two['robots'],strict=True):
            team,side,slot=str(a['team']),a['alliance'],a['slot']
            assert slot==b['slot'] and team==str(b['team'])==str(meta['robots'][slot]['team'])
            if pick is not None and i not in pick.get(team,[]):
                continue
            tr=fr['tracks'][slot]
            if tr['status'][u]!='d':
                continue
            loc=[tr['x'][u],tr['y'][u],a['z']+.268]
            pts=[loc]+[[r['x'],r['y'],r['z']+.268] for r in (a,b)]
            c=new[side]
            centres=[SC.project(cm[side],[p])[0] for cm,p in zip(cams,pts)]
            x,y=centres[0]
            dist=np.linalg.norm(SC.blender_matrix_world(c)[:3,3]-loc)
            if not (dist<6.6 and 25<x<930 and 145<y<439):
                continue
            w=int(np.clip(c['fx']*1.77/dist,178,615))
            size=(w,round(w*.63))
            if pick is None and 435<x+(965 if side=='blue' else 0)<1480 and y+w*.123>380:
                continue
            centres=[p+hub_cams.PLACE[side] for p in centres]
            row=[]
            texts=[f'REAL   {team}    f{source}', f'BEFORE    i{i}',f'{label}    i{i}    {b["speed"]/.3048:.1f} ft/s']
            for im,p,text in zip(images,centres,texts):
                tile=crop(im,p,size)
                row.append(caption(cv2.resize(tile,(440,277),interpolation=cv2.INTER_CUBIC if w<440
                                             else cv2.INTER_AREA),text))
            result[team].append(grid(row,3))
            boxes[team].append(dict(index=i, source=source, width=w, centres=np.round(centres,3).tolist()))
    out.mkdir(exist_ok=True,parents=True)
    if pick is not None:
        for team,ids in pick.items():
            if sorted(ids)!=[r['index'] for r in boxes[team]]:
                raise ValueError(f'Check requested crops for {team}')
    for team,rows in result.items():
        for k in range(0,len(rows),4):
            write(out/f'{label}_end_{team}_{1+k//4}.jpg',np.vstack(rows[k:k+4]))
    (out/f'{label}_ends.json').write_text(json.dumps(boxes,indent=1))
    print({s:[r['index'] for r in z] for s,z in boxes.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for stem in ('real','before','trial','out'):
        p.add_argument('--'+stem,type=Path,required=True)
    p.add_argument('--dashboard',type=Path)
    p.add_argument('--label',required=True)
    p.add_argument('--indices',required=True)
    p.add_argument('--pick',type=Path,help='JSON team to list of verified indices')
    a=p.parse_args()
    examine(a.real,a.before,a.trial,a.out,a.label,sorted(map(int,a.indices.split(','))),
            a.dashboard,json.loads(a.pick.read_bytes()) if a.pick else None)
