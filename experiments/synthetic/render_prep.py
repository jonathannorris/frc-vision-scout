"""Make a new render variant from an already built replay, without altering truth.

Use --thin-flight for a lossless reduction of stationary flight keys.
Use --merge-rigid to combine rigid, opaque mesh parts by joint. Exclude
moving loads, clear panels, accessories with independent shading switches
and meshes that are already packed. The device launcher must use bulk_keys.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil


def thin_flight(job):
    total,kept,zero = 0,0,0
    for b in job['flight_balls']:
        rows = job['keys'][b['name']]
        if any(a[0]>=z[0] for a,z in zip(rows,rows[1:])):
            raise ValueError('Need sorted distinct motion keys')
        # Preserve BOTH ends of every constant stretch. All linear
        # interpolants at real times (including shutter samples) stay put.
        take = [q for j,q in enumerate(rows)
                if j==0 or j==len(rows)-1 or q[1:]!=rows[j-1][1:] or q[1:]!=rows[j+1][1:]]
        total += len(rows)
        kept += len(take)
        zero += 3*int(all(not any(k[4:]) for k in rows))
        job['keys'][b['name']] = take
    job['compact_flight'] = dict(old_rows=total,kept_rows=kept,zero_curves=zero)
    return job['compact_flight']


def merge_rigid(job):
    total,kept=0,0
    for bot in job['robots']:
        parts,groups = [],{}
        for p in bot['parts']:
            if (p['kind']!='mesh' or 'load_from' in p or p.get('through') or p.get('smooth')
                or 'mats' in p or job['materials'][p['mat']].get('alpha',1.) < .999):
                parts.append(p)
                continue
            joint = p.get('joint')
            groups.setdefault(joint,[]).append(p)
        total += sum(len(v) for v in groups.values())
        kept += len(groups)
        for joint,batch in groups.items():
            q=dict(kind='mesh',mat=batch[0]['mat'],mats=[],verts=[],faces=[],fmat=[])
            if joint:
                q['joint'] = joint
            for part in batch:
                mat=part['mat']
                if mat not in q['mats']:
                    q['mats'].append(mat)
                offset = len(q['verts'])
                q['verts'].extend(part['verts'])
                q['faces'].extend([[i+offset for i in face] for face in part['faces']])
                q['fmat'].extend([q['mats'].index(mat)]*len(part['faces']))
            parts.append(q)
        bot['parts'] = parts
    job['packed_robots']=dict(old_rigid=total,new_rigid=kept)
    return job['packed_robots']


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--job',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--thin-flight',action='store_true')
    ap.add_argument('--merge-rigid',action='store_true')
    ap.add_argument('--border',type=int,metavar='PERCENT',help='use only the field rays needed at this scale')
    ap.add_argument('--fisheye',action='store_true',help='opt in to a faster, differently sampled field picture '
                    'on wide layouts. Keep the pinhole ID and hub cameras')
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    job=json.loads((a.job/'job.json').read_bytes())
    if a.thin_flight:
        print(thin_flight(job))
    if a.merge_rigid:
        print(merge_rigid(job))
    if a.border:
        from synth_camera import render_border
        job['border_plan'] = render_border(job['camera'],a.border)
        print(job['border_plan'])
    if a.fisheye:
        from render_camera import plan_job
        plan = plan_job(job)
        if plan:
            job['ray_plan'] = plan
        else:
            print('Keeping the pinhole for this layout')
    for name in ['truth3d.json','pickups.json','floor_fuel.npz','look.json',
                 'robot_profiles.json','event_looks.json','scoring_truth.json']:
        if (a.job/name).exists():
            shutil.copy2(a.job/name,a.out/name)
    shutil.copytree(a.job/'tags',a.out/'tags')
    if (a.job/'surfaces').is_dir():
        shutil.copytree(a.job/'surfaces', a.out/'surfaces')
    with (a.out/'job.json').open('x') as f:
        json.dump(job,f,separators=(',',':'),allow_nan=False)
    print('job.json bytes',(a.job/'job.json').stat().st_size,'to',(a.out/'job.json').stat().st_size)


if __name__=='__main__':
    main()
