"""Audit the full, continuous replay underneath a sparse or continuous render.

Report frame populations, carrying, release to flight, changes to the input
path and optional eye-read bearings. No images, Blender or models required.
Use --job on the new render job, --dashboard on the same snapshot as the
build and optionally --before on the new control copy and --angles on the
hand-read slot -> {replay index: degrees} observations. The angle is measured
from the roller end, positive around field +Z.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

from realism_refs import load_match
from ride_sim import rotation
from synth_camera import blender_matrix_world


def read(p):
    return json.loads(p.read_bytes())


def summary(values):
    if not len(values):
        return None
    return dict(zip(('min','p50','p90','p99','max'),
                    np.percentile(values,[0,50,90,99,100]).round(6).tolist()))


def bearings(truth, readings):
    eye = blender_matrix_world(truth['camera'])[:2,3]
    result, total = {}, []
    for s,t in truth['teams'].items():
        errors = []
        for i,angle in readings.get(s,{}).items():
            r = next(r for r in truth['frames'][int(i)]['robots'] if r['slot']==s)
            dx,dy = eye-[r['x'],r['y']]
            got = np.degrees(np.arctan2(dy,dx)-r['yaw'])
            errors.append(abs((got-angle+180)%360-180))
        total.extend(errors)
        result[str(t)] = dict(n=len(errors),degrees=summary(errors),over_90=sum(int(e>90) for e in errors))
    result['all'] = dict(n=len(total),degrees=summary(total),within_30=sum(int(e<=30) for e in total),
                         over_90=sum(int(e>90) for e in total))
    return result


def paths(truth, frames):
    result = {}
    origin = frames['tracks_f0']
    times = np.array([f['source_frame'] for f in truth['frames']])-origin
    for k,row in enumerate(truth['frames'][0]['robots']):
        s = row['slot']
        t = frames['tracks'][s]
        good = (times>=0)&(times<len(t['x']))
        ticks = times[good]
        raw = np.array([t['x'],t['y']],float).T[ticks]
        pred = np.array([[r['x'],r['y']] for f in truth['frames'] for r in [f['robots'][k]]])
        valid = (np.asarray(list(t['status']))[ticks]=='d') & np.isfinite(raw).all(axis=1)
        delta = np.linalg.norm((pred[good]-raw)[valid],axis=1)/.3048
        speed = np.linalg.norm(np.diff(pred,axis=0),axis=1)*truth['fps']/.3048
        result[str(row['team'])] = dict(detections=len(delta),offset_ft=summary(delta),
                                       over_2ft=int((delta>2).sum()),speed_fps=summary(speed))
    return result


def check(d, dashboard, before=None, angles=None):
    job = read(d/'job.json')
    truth = read(d/'truth3d.json')
    events = read(d/'pickups.json')
    specs = read(d/'robot_profiles.json')
    assert truth['match']==events['match']==job['match'] and events['balanced']
    times = job['source_frames']
    assert times==list(range(events['first'],events['last']+1))
    stamps = job['blender_frames']
    assert [f['source_frame'] for f in truth['frames']]==times
    assert [f['blender_frame'] for f in truth['frames']]==stamps
    spots = {r['slot']:r for r in job['robots']}
    cap = events['capacity']
    launches = {r['flight']:r for r in truth['launches']}
    assert read(d/'scoring_truth.json')['launches']==truth['launches']
    held = {s:events['preload'] for s in spots}
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for f,s,i in events['pickups']:
        incoming[f].append((s,i))
    for f,s,i in events['launches']:
        outgoing[f].append((s,i))
    assert {i for f,s,i in events['launches']}=={i for i,r in launches.items() if not r['human_player']}
    ledger = defaultdict(list)
    collected = set()
    checks = Counter()
    muzzle = defaultdict(list)
    tip_error, joint_speed = [], []
    key_positions = {}
    for f,s,i in events['launches']:
        key_positions[i] = {k[0]:k[1:4] for k in job['keys']['flight_'+str(i)]}
    for ix,row in enumerate(truth['frames']):
        f,bf = times[ix],stamps[ix]
        poses = {q['slot']:q for q in row['robots']}
        assert set(poses)==set(spots)
        for s,i in incoming[f]:
            assert i not in collected
            collected.add(i)
            if i < events['staged']:
                assert job['floor_balls']['gone_at'][i]==bf
            else:
                ident = i-events['staged']
                assert launches[ident]['launch_frame']<f
                assert job['visible']['flight_'+str(ident)][-1]<bf
            held[s]+=1
            assert held[s]<=cap[s]
        for s,i in outgoing[f]:
            r,q = launches[i],poses[s]
            assert r['launch_frame']==f and r['slot']==s and str(r['team'])==str(q['team'])
            assert held[s]>0 and bf==job['visible']['flight_'+str(i)][0]
            held[s]-=1
            spec = specs[str(q['team'])]['outlet']
            local = np.array(spec['xyz'],float)
            if spec.get('turret_radius'):
                a = q['joint_yaw']['head']
                local[:2] += spec['turret_radius']*np.array([np.cos(a),np.sin(a)])
            origin = rotation(q['yaw'],q['pitch'],q['roll']) @ local + [q['x'],q['y'],q['z']]
            muzzle[str(q['team'])].append(np.linalg.norm(origin-r['release_xyz'])/.0254)
            keys = key_positions[i]
            if bf in keys:
                first = keys[bf]
            else:
                grid = sorted(keys)
                first = [np.interp(bf,grid,[keys[t][c] for t in grid]) for c in range(3)]
            tip_error.append(np.linalg.norm(origin-first)/.0254)
            checks[r['kind']]+=1
        for s,q in poses.items():
            bot = spots[s]
            assert str(q['team'])==events['teams'][s]==str(bot['team'])
            assert bot['alliance']==q['alliance']
            assert q['held_fuel']==held[s]==bot['load'][ix]
            ledger[s].append(held[s])
            checks['poses']+=1
            if 'head' in q.get('joint_yaw',{}):
                joint_speed.append(q['joint_yaw']['head'])
    obs,meta = load_match(job['match'],**({'dashboard':dashboard} if dashboard else {}))
    results = dict(match=job['match'],frames=len(times),checks=dict(checks),pickups=len(collected),
                   tip_to_key_in=summary(tip_error),muzzle_error_in={t:summary(v) for t,v in muzzle.items()},
                   head_deg_per_s=summary(np.abs(np.degrees(np.diff(joint_speed)))*truth['fps']),
                   load={events['teams'][s]:summary(a) for s,a in ledger.items()},paths=paths(truth,obs))
    readings = read(angles) if angles else {}
    if readings:
        results['heading']=bearings(truth,readings)
    if before:
        base = read(before/'truth3d.json')
        assert base['teams']==truth['teams'] and [f['source_frame'] for f in base['frames']]==times
        results['original_paths']=paths(base,obs)
        if readings:
            results['original_heading']=bearings(base,readings)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('job','out','before','dashboard','angles'):
        p.add_argument('--'+k, type=Path,required=k in ('job','out'))
    a=p.parse_args()
    data=check(a.job,a.dashboard,a.before,a.angles)
    a.out.write_text(json.dumps(data,indent=1,allow_nan=False))
    for k in ('checks','tip_to_key_in','muzzle_error_in','head_deg_per_s'):
        print(k,data[k])
    if data.get('tip_to_key_in') and data['tip_to_key_in']['max']>.01:
        raise ValueError('Check release points against Blender flight keys')
