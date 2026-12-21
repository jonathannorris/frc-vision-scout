"""A passive roof rack. The preload rolls off the back when the base drives away.

A row travels one pitch in the measured interval between spills. Loose fuel
inherits the velocity of the chassis less that rolling speed. The ordinary
flight, bounce, inventory and pickup integrators take over at the rear edge.
"""
import numpy as np

import shot_plan as plan


def validate(spec, diameter, fps):
    bank = spec['shooter']
    outlets = np.asarray(list(bank['outlets'].values()), float)
    rows, pitch, dt = bank['rows'], bank['pitch_m'], bank['row_frames']
    deck = spec['mount']
    if (not isinstance(rows, int) or not isinstance(dt, int) or dt < 1 or rows < 1
            or len(outlets) * rows != plan.PRELOAD or spec['hopper']['capacity'] != plan.PRELOAD
            or spec['launcher'] != 'enclosed' or bank['rate_per_s'] != 0
            or not 0 < bank['trigger_mps'] < 6 or not diameter < pitch < .25):
        raise ValueError('Invalid passive load')
    x, y, z = outlets.T
    if (not np.all(np.isfinite(outlets)) or not np.allclose(x, -deck['half_width'])
            or not np.allclose(z, deck['deck']+.014+diameter/2, atol=.001)
            or np.any(np.abs(y)+diameter/2 > deck['half_width'])
            or np.any(np.diff(np.sort(y)) < diameter) or rows*pitch/2 > deck['half_width']
            or pitch*fps/dt > 5):
        raise ValueError('Check spacing, drop height and speed')
    return bank


def parts(bank, radius):
    rack = []
    for row in reversed(range(bank['rows'])):
        x = (row-(bank['rows']-1)/2)*bank['pitch_m']
        for _, y, z in bank['outlets'].values():
            rack.append(dict(kind='ball', mat='held_foam', r=radius, loc=[x, y, z],
                             joint='rack', load_from=len(rack)+1))
    return rack, [dict(name='rack', loc=[0.,0.,0.], motion='spill')]


def displacement(frames, bank, releases):
    start = min((r['launch_frame'] for r in releases), default=None)
    if start is None:
        return np.zeros(len(frames))
    first = next(iter(bank['outlets'].values()))[0]+.5*(bank['rows']-1)*bank['pitch_m']
    pitch = bank['pitch_m']
    return np.clip(first-(np.array(frames)-start)*pitch/bank['row_frames'],
                   first-(bank['rows']-1)*pitch, 0.)


def drops(track, ride, slot, meta, bank, f0, last, fps):
    x, y, yaw, speed = track
    z, pitch, roll = ride
    velocities = np.gradient(np.array([x, y]), axis=1).T*fps
    forward = np.column_stack((np.cos(yaw), np.sin(yaw)))
    starts = np.flatnonzero((velocities*forward).sum(1) >= bank['trigger_mps'])
    if not len(starts):
        return
    for row in range(bank['rows']):
        i = int(starts[0])+row*bank['row_frames']
        f = f0+i
        if f > last or i >= len(x):
            return
        pose = ([x[i], y[i], z[i]], yaw[i], pitch[i], roll[i])
        v = velocities[i]-forward[i]*bank['pitch_m']*fps/bank['row_frames']
        for name in bank['outlets']:
            p = list(plan.release(plan.bank_outlet(bank, name), *pose, None))
            T = float(np.sqrt(2*(p[2]-.075)/9.81))
            shot = dict(frame=f, p0=p, target=[*(p[:2]+v*T), .075], T=T)
            info = dict(launch_frame=f, slot=slot, best_slot=slot, team=meta['team'], alliance=meta['alliance'],
                        kind='spill', target='floor', aimed_at_hub=False, human_player=False,
                        launch_xy=[round(x[i], 3), round(y[i], 3)], distance_m=float(np.linalg.norm(v)*T),
                        robot_speed=round(speed[i], 3), aim_scatter_m=0., aim_bias_m=0., wild=False,
                        flight_time_s=T, release_xyz=p, outlet=name, turret_angle_rad=None,
                        axis_bearing_rad=float(yaw[i]+np.pi), volley_id=f'{slot}_{f}', shooter_kind='spill')
            yield shot, info
