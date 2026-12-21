"""Reproject each in-flight and recycled ball directly from its prepared keys.

Run before finishing a new continuous job. The compact truth writer rounds
world coordinates to 0.1 mm. Use the animation instead for pixel-level tests.
No changes to the replay, visible intervals, release ledger or score.
"""
from pathlib import Path
import argparse
import json

import numpy as np

import synth_camera as SC


def write(job_dir):
    job = json.loads((job_dir/'job.json').read_bytes())
    ticks = job['blender_frames']
    start = ticks[0]
    assert ticks==list(range(start,start+len(ticks)))
    data = (job_dir/'truth3d.json').read_text()
    decoder = json.JSONDecoder()
    paths = {}
    for item in job['flight_balls']:
        key = item['name']
        flight = int(key.split('_')[-1])
        times = np.asarray(job['visible'][key])
        knots = np.array(job['keys'][key])
        assert np.all(np.diff(times)==1) and np.all(np.diff(knots[:,0])>0)
        xyz = np.array([np.interp(times,knots[:,0],a) for a in knots[:,1:4].T]).T
        assert len(times)>0
        paths[flight] = (times[0], xyz, SC.project(job['camera']['fitted'],xyz))
    token = '"frames":['
    p = data.index(token)+len(token)
    error = count = 0
    tmp = job_dir/'flight_precision.partial'
    with tmp.open('w') as f:
        f.write(data[:p])
        for j,bf in enumerate(ticks):
            if j:
                assert data[p]==','
                f.write(',')
                p += 1
            fr,p = decoder.raw_decode(data,p)
            assert fr['blender_frame']==bf and fr['source_frame']==job['source_frames'][j]
            for ball in fr['flight_balls']:
                t,xyz,uv = paths[ball['flight']]
                idx = bf-t
                assert 0 <= idx < len(xyz)
                error = max(error,max(abs(a-b) for a,b in zip(xyz[idx],ball['xyz'])))
                ball['xyz'] = xyz[idx].tolist()
                ball['uv'] = uv[idx].tolist()
                count += 1
            f.write(json.dumps(fr,separators=(',',':'),allow_nan=False))
        assert data[p]==']' and count==sum(len(a) for _,a,_ in paths.values())
        assert error<.000051
        f.write(data[p:])
    tmp.replace(job_dir/'truth3d.json')
    print(count, 'samples keyed, max previous rounding per axis', error)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--job',required=True,type=Path)
    write(cli.parse_args().job)
