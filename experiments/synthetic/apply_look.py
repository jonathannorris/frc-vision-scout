"""Reskin a *new* scripted replay without repeating physics and contact resolution.

Run build_job.py with --hopper-profiles path/to/robot_profiles.json first.
Then apply_look.py --job <fresh physics job> --out <fresh look job>
--profiles path/to/robot_profiles.json. Jobs with unrecognised teams keep
their existing kit. Existing output folders are never overwritten.

Robot root transforms, ID keys, ball trajectories, scoring and overlay stay
with the replay. When changing the upper camera, update every projection.
The renderer and finish.py measure visible pixels independently.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import time

import numpy as np
from scipy.spatial import ConvexHull

import competition_kit as CK
import field_model as FM
import ride_sim as RS
import synth_camera as SC


def load_json(path):
    return json.loads(path.read_bytes())


def field_camera(job, truth, fit):
    """Install a fitted lens and pose. Call reskin next to recompute all boxes."""
    if 'screen' in job['camera'] or tuple(fit['size']) != (SC.OUT_W,SC.OUT_H):
        raise ValueError('For a cropped field view pass --calibration to build_job and --keep-field-camera here')
    cam = fit['fitted']
    if not SC.valid_mask(cam).all():
        raise ValueError('Incomplete field lens coverage')
    plan = SC.pinhole_plan(cam,supersample=fit.get('supersample',1.3))
    job['camera'].update(fitted=cam,pinhole=plan.to_dict(),fitted_from=fit['source'],
                         matrix_world=SC.blender_matrix_world(cam).tolist(),
                         cycles_polynomial=SC.cycles_polynomial(cam))
    truth.update(camera=cam,fitted_from=fit['source'])
    # Robot points use the same raised, tilted bumper as build_job. The
    # reskin pass independently verifies the projections before writing.
    for i in range(0,len(truth['frames']),150):
        section = truth['frames'][i:i+150]
        robots = [q for f in section for q in f['robots']]
        centres = [RS.rotation(q['yaw'],q['pitch'],q['roll']) @ [0,0,.10]
                   + [q['x'],q['y'],q['z']] for q in robots]
        for q,uv in zip(robots,SC.project(cam,centres),strict=True):
            q['bumper_uv'] = uv.tolist()
        flights = [b for f in section for b in f['flight_balls']]
        if flights:
            for q,uv in zip(flights,SC.project(cam,[b['xyz'] for b in flights]),strict=True):
                q['uv'] = uv.tolist()
    print('Field camera from',fit['source'],plan)


def ledger(events, job):
    """Collections precede releases on the same source frame, including opening inventory."""
    if events['match'] != job['match'] or not events.get('balanced'):
        raise ValueError('Use the same match built with --hopper-profiles')
    src = np.asarray(job['source_frames'])
    if not len(src) or src[0] < events['first'] or src[-1] > events['last'] or np.any(np.diff(src) <= 0):
        raise ValueError('Frames outside pickup record or out of order')
    inventory = {s: np.zeros(len(src), dtype=int) for s in events['teams']}
    for s in inventory:
        inventory[s][0] = events.get('preload_by_slot', {}).get(s, events['preload'])
    seen = set()
    for field, weight in [('pickups',1), ('launches',-1)]:
        for f, slot, ball in events[field]:
            if (field, ball) in seen:
                raise ValueError(f'Duplicate {field} ball {ball}')
            seen.add((field, ball))
            i = int(np.searchsorted(src, f))
            if i == len(src):
                continue
            inventory[slot][i] += weight
            if field == 'pickups':
                if ball < events['staged']:
                    gone = job['floor_balls']['gone_at'][ball]
                    if gone != job['blender_frames'][i]:
                        raise ValueError(f'Staged ball {ball} left floor on {gone}, expected {job["blender_frames"][i]}')
                else:
                    vf = job['visible'].get(f'flight_{ball-events["staged"]}', [])
                    if vf and vf[-1] >= job['blender_frames'][i]:
                        raise ValueError(f'Picked up flight {ball} still visible')
            elif src[i] == f and job['blender_frames'][i] not in job['visible'].get(f'flight_{ball}', []):
                raise ValueError(f'Flight {ball} absent on release')
    counts = {s: a.cumsum().tolist() for s, a in inventory.items()}
    for s, a in counts.items():
        if min(a) < 0 or max(a) > events['capacity'][s]:
            raise ValueError(f'Invalid load for {s}: {min(a)}..{max(a)}')
    return counts


def slide_limit(poses, s, desc, travel):
    """Reach allowed by nearby field structures, rail and other bumpers.

    Grow a box along the local X axis. On each separating axis compute how
    much growth still separates the two boxes. Projecting the *other* drive
    with its own tray fully out errs on the side of retracting early.
    The optional tray pickup in fuel_sim uses the same free space.
    """
    import contact_sim as CS
    n = len(poses[s])

    def frame(rows):
        x,y,a = np.array([[q['x'],q['y'],q['yaw']] for q in rows]).T
        return np.c_[x,y],np.c_[np.cos(a),np.sin(a)],np.c_[-np.sin(a),np.cos(a)]

    def dot(a, b):
        return np.sum(a*b,axis=-1)

    pos,fx,fy = frame(poses[s])
    root_half = poses[s][0]['outer']/2
    limit = np.full(n, travel)
    X,Y = np.array([1.,0]),np.array([0.,1])
    for axis, span in ((X,FM.L),(Y,FM.W)):
        c = dot(fx,axis)
        to_wall = np.where(c>0,span-dot(pos,axis),dot(pos,axis))
        room = (to_wall-.018-.372*np.abs(dot(fy,axis)))/np.maximum(np.abs(c),1e-9)-root_half
        limit = np.minimum(limit,room)

    def allowance(other,U,V,hx,hy):
        safe = np.zeros(n)
        for axis in (fx,fy,U,V):
            d = dot(other-pos,axis)
            grow = dot(fx,axis)*np.sign(d)
            reach = root_half*np.abs(grow)+.372*np.abs(dot(fy,axis))
            clearance = np.abs(d)-reach-hx*np.abs(dot(U,axis))-hy*np.abs(dot(V,axis))-.017
            amount = np.where((grow<1e-7)&(clearance>0),travel,clearance/np.maximum(grow,1e-7))
            safe = np.maximum(safe, amount)
        return safe

    for x,y,hx,hy,_ in CS.structures():
        limit = np.minimum(limit, allowance(np.array([x,y]),X,Y,hx,hy))
    for key, rows in poses.items():
        if key == s:
            continue
        other,u,v = frame(rows)
        width = rows[0]['outer']/2
        extension = desc.get(str(rows[0]['team']),{}).get('intake',{}).get('travel',0)
        room = allowance(other+u*extension*.5,u,v,width+extension*.5,width)
        limit = np.minimum(limit,room)
    return np.clip(limit,0,travel)


def motor_limit(end, fps):
    from scipy.ndimage import gaussian_filter1d
    # Enforce the motor speed on approach as well as retreat. No future intersection.
    for trace in (end, end[::-1]):
        for i in range(1,len(trace)):
            trace[i] = min(trace[i],trace[i-1]+.66/fps)
    return np.minimum(end,gaussian_filter1d(end,.052*fps))


def tray_reach(bodies, slots, desc, fps):
    """Available pickup depth. The validation margin leaves the lip outside the ball contact."""
    poses = {s:[dict(x=x,y=y,yaw=yaw,team=slots[s]['team'],outer=rec['outer'])
                for x,y,yaw in zip(rec['x'],rec['y'],rec['yaw'],strict=True)] for s,rec in bodies.items()}
    for s,rec in bodies.items():
        travel = desc.get(str(slots[s]['team']),{}).get('intake',{}).get('travel',0)
        if travel:
            reach = motor_limit(slide_limit(poses,s,desc,travel),fps)
            rec['tray_reach'] = np.maximum(0.,reach-.012)


def slide_keys(robot, poses, job, events, desc, travel):
    """A smooth collection stroke, shortened near the rails and other bumpers."""
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d
    s = robot['slot']
    limit = slide_limit(poses,s,desc,travel)
    fps = job['fps']
    time = np.asarray(job['source_frames'])
    if len(time)>1 and np.any(np.diff(time)!=1):
        raise ValueError('Use a continuous --clip as the physics job for moving scoops')
    pickups = [f for f,slot,_ in events['pickups'] if s==slot]
    active = maximum_filter1d(np.isin(time,pickups).astype(float),max(1,round(1.45*fps)))
    fill = np.asarray(robot['load'])/events['capacity'][s]
    speed = np.array([q['speed'] for q in poses[s]])
    # The end of the tray moves out while gathering and stays out with a full bin.
    rest = desc[str(robot['team'])]['intake'].get('rest',.16)
    target = np.maximum(active,rest+(1.-rest)*(.81*fill+.19*np.clip(speed/3,0,1)))
    target = gaussian_filter1d(target,.15*fps)
    end = motor_limit(np.minimum(limit,travel*target),fps)
    # Slide coordinates are relative to the end of the bumper. Even stowed
    # the front trim extends by up to 1.6 in in the local mesh.
    return np.round(end-.041,6)


def aim_keys(slot, rows, times, outlet, hub, launches, fps, outlet_name=None):
    """Track the hub between shots. At a pass, turn to the actual release.

    The flight record contains the tip of the muzzle in field coordinates.
    Invert the full pose, including pitch and roll, to recover its bearing.
    Turn into and out of the pass smoothly, even across a +/- pi crossing.
    """
    from shot_plan import turret_angle
    centre = np.asarray(outlet['xyz'])
    radius = outlet['turret_radius']
    def pose(q):
        return [q['x'],q['y'],q['z']],q['yaw'],q['pitch'],q['roll']
    target = np.unwrap([turret_angle(outlet,*pose(q),hub) for q in rows])
    bytime = {t:i for i,t in enumerate(times)}
    anchors = {}
    for r in launches:
        if r.get('slot')!=slot or r['launch_frame'] not in bytime or 'release_xyz' not in r:
            continue
        if outlet_name is not None and r.get('outlet') != outlet_name:
            continue
        i = bytime[r['launch_frame']]
        xyz, yaw, pitch, roll = pose(rows[i])
        tip = RS.rotation(yaw,pitch,roll).T @ (np.asarray(r['release_xyz'])-xyz) - centre
        if abs(tip[2]) > 1.e-5 or abs(np.linalg.norm(tip[:2])-radius) > 1.e-5:
            raise ValueError(f'Rebuild physics after moving the outlet of {slot}')
        theta = np.arctan2(tip[1],tip[0])
        if outlet_name is not None and abs(np.angle(np.exp(1j*(theta-r['turret_angle_rad'])))) > 1.e-6:
            raise ValueError(f'Turret angle and release disagree for {slot} {outlet_name}')
        anchors[i] = np.angle(np.exp(1j*(theta-target[i])))
    offsets = np.zeros_like(target)
    ramp = max(1,round(.52*fps))
    points = sorted(anchors)
    for j,i in enumerate(points):
        a = max(i-ramp,points[j-1] if j else i-ramp)
        b = min(i+ramp,points[j+1] if j+1<len(points) else i+ramp)
        u = np.arange(max(0,a),min(len(rows),b+1))
        phase = (u-i)/np.where(u<i, i-a, b-i)
        offsets[u] += anchors[i]*(.5+.5*np.cos(np.pi*phase))
    goal = np.unwrap(target+offsets)
    # Limit spin between anchor frames, keeping every release exact.
    yaw = goal.copy()
    delta = np.deg2rad(370.)/fps
    if points:
        for i in range(points[0]-1,-1,-1):
            yaw[i] = np.clip(goal[i],yaw[i+1]-delta,yaw[i+1]+delta)
    markers = points+[len(rows)] if points else [0,len(rows)]
    for a,b in zip(markers,markers[1:]):
        step = max(delta,abs(goal[b]-goal[a])/(b-a)) if b<len(rows) else delta
        for i in range(a+1,b):
            value = np.clip(goal[i],yaw[i-1]-step,yaw[i-1]+step)
            if b<len(rows):
                value = np.clip(value,goal[b]-(b-i)*step,goal[b]+(b-i)*step)
            yaw[i] = value
    if any(abs(np.angle(np.exp(1j*(yaw[i]-target[i]-a))))>1.e-6 for i,a in anchors.items()):
        raise ValueError('Head and muzzle disagree')
    return yaw


def joint_keys(robot, poses, job, events, desc, launches):
    rows=poses[robot['slot']]
    hub=FM.G.HUB_BLUE if robot['alliance']=='blue' else FM.G.HUB_RED
    mapping={}
    for joint in robot['joints']:
        name=joint['name']
        data=np.zeros((len(rows),4))
        data[:,:3]=joint['loc']
        if joint['motion']=='aim':
            from shot_plan import bank_outlet
            spec = desc[str(robot['team'])]
            lane = joint.get('outlet')
            outlet = bank_outlet(spec['shooter'],lane) if lane is not None else spec['outlet']
            if not np.allclose(joint['loc'][:2],outlet['xyz'][:2]):
                raise ValueError('Check turret centre')
            data[:,3]=aim_keys(robot['slot'],rows,job['source_frames'],outlet,hub,launches,fps=job['fps'],
                               outlet_name=lane)
        elif joint['motion']=='spill':
            from preload_rack import displacement
            bank = desc[str(robot['team'])]['shooter']
            data[:,0] = displacement(job['source_frames'], bank,
                                     (r for r in launches if r['slot'] == robot['slot']))
        elif joint['motion']=='slide':
            data[:,0]=slide_keys(robot,poses,job,events,desc,joint['travel'])
        elif joint['motion']=='fold':
            from scipy.ndimage import gaussian_filter1d, maximum_filter1d
            s, fps = robot['slot'], job['fps']
            frames = [f for f,slot,_ in events['pickups'] if s==slot]
            collecting = np.isin(job['source_frames'],frames).astype(float)
            # Optional observed deployments, even when a real sweep found no
            # simulated fuel. Preserve proximity limits and the normal fold rate.
            observed = desc[str(robot['team'])].get('pickup_windows')
            envelope = poses
            if observed and observed['match'] == job['match']:
                clock = np.asarray(job['source_frames'])
                for first, last in observed['down']:
                    collecting[(clock >= first) & (clock <= last)] = 1.
                if observed.get('front_half'):
                    # Sweep only the forward half of the chassis. A neighbour
                    # behind the centre cannot block this front hinge.
                    envelope = dict(poses)
                    envelope[s] = []
                    for row in rows:
                        shift = row['outer']/4
                        envelope[s].append(dict(row,outer=2*shift,
                            x=row['x']+shift*np.cos(row['yaw']),
                            y=row['y']+shift*np.sin(row['yaw'])))
            down = gaussian_filter1d(maximum_filter1d(collecting,round(1.9*fps)),.115*fps)
            travel = joint['travel']
            end = motor_limit(slide_limit(envelope,s,desc,travel),fps)
            limit = np.arccos(np.clip(1.-(travel-end)/joint['length'],0.,1.))
            data = np.c_[data,-np.maximum(limit,1.39*(1.-down))]
        else:
            raise ValueError(joint['motion'])
        mapping[name]=np.round(data,6)
        job['keys'][robot['name']+'_'+name]=[[f,*v.tolist()] for f,v in zip(job['blender_frames'],mapping[name],strict=True)]
    return mapping


def sphere(seg=12, rings=8):
    """Same mesh as sphereMesh in baku_render.js, 12 by 8 unless the job names another."""
    i, j = np.meshgrid(np.arange(1,rings),np.arange(seg))
    t, p = i.ravel()*np.pi/rings, j.ravel()*2*np.pi/seg
    return np.vstack([[0,0,1], np.c_[np.sin(t)*np.cos(p), np.sin(t)*np.sin(p), np.cos(t)], [0,0,-1]])


def hull(pts):
    return pts[ConvexHull(pts).vertices]


def stage_feeders(robot, bank, motion, job, launches, above_trench=False):
    """Move a funded ball to its rollers for the frame before release.

    A ball collected on the launch frame itself has no earlier onboard
    sample. Leave it on the floor. Keep a tightly packed ball in the bin
    when there isn't room at the mouth of the launcher.
    """
    radius = job['floor_balls']['r']
    indices = {f: i for i, f in enumerate(job['source_frames'])}
    tray = robot['tray_load'] = robot['load'].copy()
    if bank['kind'] == 'spill':
        return
    pack = np.asarray([p['loc'] for p in robot['parts'] if p['kind'] == 'ball'])
    slide = motion.get('scoop', np.zeros((len(tray),4)))[:, :3]
    feeds = {}
    for name, (x, y, z) in bank['outlets'].items():
        # At this shutter the centre is just below the end of the hood.
        h = z - .095 if above_trench else min(z - .095, FM.TRENCH_OPEN_H - radius - .005)
        part = dict(kind='ball', mat='held_foam', r=radius, outlet=name, feed_at=[])
        if bank['kind'] == 'turret':
            part['joint'], = [j['name'] for j in robot['joints'] if j.get('outlet') == name]
            part['loc'] = [bank['turret_radius'] - .049, 0., h]
        else:
            part['loc'] = [x - .024*np.cos(np.radians(bank['bearing_deg'])), y, h]
        feeds[name] = part
    occupied = {}
    for record in launches:
        if record.get('slot') != robot['slot']:
            continue
        i = indices.get(record['launch_frame'] - 1)
        if i is None or not tray[i]:
            continue
        part = feeds[record['outlet']]
        pt = np.asarray(part['loc'])
        if 'joint' in part:
            transform = motion[part['joint']][i]
            pt = RS.rotation(transform[3],0,0) @ pt + transform[:3]
        if np.any(np.linalg.norm(pack[:tray[i]-1]+slide[i]-pt, axis=1) < 2*radius):
            continue
        others = occupied.setdefault(i, [])
        if any(np.linalg.norm(pt-q) < 2*radius for q in others):
            raise ValueError("Neighbouring feeders overlap")
        others.append(pt)
        part['feed_at'].append(i)
        tray[i] -= 1
    robot['parts'].extend(p for p in feeds.values() if p['feed_at'])


def check_tall_clearance(world, slot, i):
    """A tall machine must stay completely clear of all four overhead arms.

    Include the arm brackets, base width and an inch of horizontal clearance.
    When plan bounds overlap, accept only a separating plane between the
    entire moving mesh and the overhead box. A low bumper can pass beneath.
    """
    reach = FM.TRENCH_OPEN_W + FM.TRENCH_BASE_W + FM.IN
    if world[:,1].min() > reach and world[:,1].max() < FM.W - reach:
        return
    for x in (FM.HX, FM.L - FM.HX):
        if world[:,0].min() < x + 4.5*FM.IN and world[:,0].max() > x - 4.5*FM.IN:
            for side in (-1, 1):
                y = side * (world[:,1] - (reach if side < 0 else FM.W - reach))
                if y.max() < 0:
                    continue
                dx = x - world[:,0]
                z = world[:,2] - FM.TRENCH_OPEN_H
                if not any((sx*dx + sy*y + sz*z).max() < -abs(sx)*4.5*FM.IN
                           for sx in (0,1,-1) for sy in (1,0) for sz in (.5,1,2,0)):
                    raise ValueError(f'{slot} too tall to cross the trench at index {i}')


def envelope(robot, poses, motion, cam, exact, above_trench=False, ball_mesh=(12, 8)):
    """Compare the same projected part vertices as the render uses at shutter centre.

    A convex hull is sufficient in a pinhole image. For final numbers the
    --all-vertices path also includes every point under the nonlinear warp.
    """
    uvball = sphere(*ball_mesh)
    parts_by_joint = {k:[] for k in [None,*motion]}
    for p in robot['parts']:
        if p['kind']=='ball':
            pts = uvball*p['r'] + np.array(p['loc'])
        elif p['kind']=='mesh':
            pts = np.asarray(p['verts'])
        else:
            raise ValueError(p['kind'])
        parts_by_joint[p.get('joint')].append((p,pts))
    bound = (lambda p:p) if exact else hull
    sets = {}
    tray = robot.get('tray_load', robot['load'])
    feeding = {}
    for joint, parts in parts_by_joint.items():
        # A loose load can move relative to the deck without a moving tray.
        rigid = [v for p,v in parts if 'load_from' not in p and 'feed_at' not in p]
        fixed = bound(np.vstack(rigid)) if rigid else np.empty((0,3))
        moving = [(p,v) for p,v in parts if 'load_from' in p]
        for part, verts in parts:
            for i in part.get('feed_at', ()):
                feeding.setdefault(i, []).append((joint,part['outlet'],verts))
        sets[joint] = {}
        for held in set(tray):
            active = [v for p,v in moving if p['load_from'] <= held < p.get('load_until',np.inf)]
            sets[joint][held] = bound(np.vstack([fixed]+active)) if active else fixed
    errors = []
    for i, (q,held) in enumerate(zip(poses, tray, strict=True)):
        q['held_fuel'] = robot['load'][i]
        parts = [sets[None][held]]
        if 'tray_load' in robot:
            q['tray_fuel'] = held
            q['feeding'] = []
            for joint, lane, verts in feeding.get(i, ()):
                if joint:
                    tf = motion[joint][i]
                    verts = verts @ RS.rotation(tf[3],0,0).T + tf[:3]
                q['feeding'].append(lane)
                parts.append(verts)
            if held + len(q['feeding']) != q['held_fuel']:
                raise ValueError('Feeder and load counts disagree')
        if motion:
            q['joint_yaw'] = {}
            q['joint_xyz'] = {}
            for name, values in motion.items():
                loc,angle=values[i,:3],float(values[i,3])
                q['joint_yaw'][name] = angle
                q['joint_xyz'][name] = loc.tolist()
                mesh=sets[name][held]
                if values.shape[1] == 5:
                    pitch = -float(values[i,4])
                    q.setdefault('joint_pitch',{})[name] = pitch
                    mesh=mesh @ RS.rotation(angle,pitch,0).T
                elif angle:
                    mesh=mesh @ RS.rotation(angle,0,0).T
                parts.append(mesh+loc)
        shape=np.vstack(parts) if len(parts)>1 else parts[0]
        q['top'] = float(shape[:,2].max())
        if q['top'] >= FM.TRENCH_OPEN_H and not above_trench:
            raise ValueError(f'{robot["slot"]} too tall on level ground')
        R = RS.rotation(q['yaw'],q['pitch'],q['roll'])
        origin = [q['x'],q['y'],q['z']]
        world = shape @ R.T + origin
        if above_trench:
            check_tall_clearance(world, robot['slot'], i)
        active_cam = cam[i] if isinstance(cam,list) else cam
        uv = SC.project(active_cam, world)
        q['box_amodal'] = [*uv.min(0).tolist(), *uv.max(0).tolist()]
        body_uv = SC.project(active_cam, [R @ [0,0,.10] + origin])[0]
        errors.append(float(np.max(abs(body_uv - np.array(q['bumper_uv'])))))
    if max(errors) > .00001:
        raise ValueError(f'Bumper projection mismatch {max(errors)} px')


def replay_speeds(truth):
    """Derive the speed labels from the exported path at the source rate.

    pose() holds the last known position past the end of a track. Its
    cached speed can still be nonzero there. Use the same centred
    difference as the builder, with one-sided differences at the two
    ends of the replay. Leave sparse jobs on the source track speeds.
    This runs after animation so it cannot change the intake or shots.
    """
    frames = truth['frames']
    if len(frames) < 2 or any(b['source_frame'] != a['source_frame'] + 1
                              for a, b in zip(frames, frames[1:])):
        return
    slots = [q['slot'] for q in frames[0]['robots']]
    rows = {slot: [] for slot in slots}
    for frame in frames:
        robots = {q['slot']: q for q in frame['robots']}
        if len(robots) != len(frame['robots']) or robots.keys() != rows.keys():
            raise ValueError('Robot slots changed in replay')
        for slot, q in robots.items():
            rows[slot].append(q)
    for track in rows.values():
        x, y = np.array([(q['x'], q['y']) for q in track]).T
        speeds = np.hypot(np.gradient(x), np.gradient(y)) * truth['fps']
        for q, v in zip(track, speeds, strict=True):
            q['speed'] = float(v)


def reskin(job, truth, events, desc, exact=False, refine=None):
    src = job['source_frames']
    bf = job['blender_frames']
    if [r['source_frame'] for r in truth['frames']] != src or [r['blender_frame'] for r in truth['frames']] != bf:
        raise ValueError("Frame mapping differs")
    counts = ledger(events,job)
    poses = {r['slot']: [] for r in job['robots']}
    for f in truth['frames']:
        for q in f['robots']:
            poses[q['slot']].append(q)
    summary = {}
    for robot in job['robots']:
        s,team = robot['slot'],str(robot['team'])
        if team != events['teams'][s]:
            raise ValueError(f'Wrong team for {s}')
        if team not in desc:
            if events.get('live_feed'):
                raise ValueError(f'Missing live shooter model for {team}')
            print('Retaining original model for',team)
            continue
        spec,rows = desc[team],poses[s]
        root = {r[0]:r[1:] for r in job['keys'][robot['name']]}
        if len(rows) != len(src) or any(str(q['team']) != team or q['alliance']!=robot['alliance'] for q in rows):
            raise ValueError(f'Identity mismatch for {team}')
        keys = [[q['x'], q['y'], q['z'], q['yaw'], -q['pitch'], q['roll']] for q in rows]
        if not np.allclose([root[f] for f in bf],keys,rtol=0,atol=1e-8):
            raise ValueError(f'Pose and animation disagree for {s}')
        live = events.get('live_feed',False)
        if live and events['shooters'][s] != spec.get('shooter'):
            raise ValueError(f'Shooter changed since physics run for {team}')
        capacity = spec['hopper']['capacity']
        if live:
            from shooter_feed import hopper
            capacity = hopper(spec)['capacity']
        if events['capacity'][s] != capacity:
            raise ValueError('Capacity changed since physics run')
        mats, parts, joints = CK.build(spec,team,robot['alliance'],rows[0]['outer'],job['floor_balls']['r'],
                                       team_shooters=live,refine=refine)
        job['materials'].update(mats)
        for p in parts:
            if p['mat'] not in job['materials']:
                raise KeyError(p['mat'])
        robot.update(parts=parts, joints=joints, load=counts[s])
        motion = joint_keys(robot,poses,job,events,desc,truth.get('launches',[]))
        above_trench = spec.get('above_trench', False)
        if live:
            stage_feeders(robot, spec['shooter'], motion, job, truth['launches'],above_trench)
        camera = truth['camera']
        if truth.get('source_ranges'):
            import timed_field
            camera=[timed_field.select(camera,truth['source_ranges'],n) for n in src]
        envelope(robot,rows,motion,camera,exact,above_trench,
                 refine['balls']['mesh'] if refine and 'balls' in refine else (12,8))
        summary[s] = dict(team=team, min=min(counts[s]), max=max(counts[s]), end=counts[s][-1],
                          capacity=capacity, first=counts[s][0],
                          height_in=round(max(q['top'] for q in rows)/.0254,2), mechanism=spec['launcher'],
                          vertices=sum(len(p.get('verts',[])) for p in parts))
        if 'scoop' in motion:
            summary[s]['scoop_slide_in'] = np.round(np.percentile((motion['scoop'][:,0]+.041)/.0254,[0,50,100]),2).tolist()
        if live:
            summary[s]['shooter'] = spec['shooter']
        print(s,summary[s],flush=True)
    replay_speeds(truth)
    truth['competition'] = dict(models=summary, all_vertices=exact, balanced=events['balanced'],
                                 note='Held fuel is part of the robot mask. A collected ball leaves floor or flight '
                                 'visibility on the pickup frame. A released ball leaves the robot on its launch frame. '
                                 'Amodal bounds project the posed geometry including the active net, turret and current load. '
                                 'Clear sheets transmit IDs. Bumper points use the tracker convention 0.10 m above the base.')
    truth['note'] = truth['note'].replace('headings, robot shapes and floor fuel invented',
                                          'headings estimated, robot shapes reconstructed, floor fuel simulated')
    truth['note'] = truth['note'].replace('robot shapes and floor fuel invented',
                                          'robot shapes reconstructed and floor fuel simulated')
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--job',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--profiles',type=Path)
    ap.add_argument('--event',help='event key to look up in the settings file')
    ap.add_argument('--venue-detail', choices=('carpet','field','arena'),
                    help='add the selected set of event-specific details after the regular look')
    ap.add_argument('--settings',type=Path,default=Path(__file__).with_name('event_looks.json'))
    ap.add_argument('--keep-field-camera', action='store_true', help='retain the physics job field calibration')
    ap.add_argument('--venue-cache',type=Path,help='external directory to reuse generated arena geometry and motion')
    ap.add_argument('--dashboard',type=Path,help='use the same export snapshot as build_job')
    ap.add_argument('--all-vertices',action='store_true',help='use all active vertices even under lens distortion')
    ap.add_argument('--people-kit',type=Path,help='folder made by people_kit_build.py: modelled people instead of drawn ones')
    ap.add_argument('--refine',type=Path,help='second look at robots, foam, tags and panels, e.g. refine_2026.json')
    args = ap.parse_args()
    if not (args.profiles or args.event):
        ap.error('specify --profiles or --event or both')
    if args.venue_detail and not args.event:
        ap.error('--venue-detail requires --event')
    t = time.perf_counter()
    src, dst = args.job, args.out
    dst.mkdir(parents=True,exist_ok=False)
    job = load_json(src/'job.json')
    truth = load_json(src/'truth3d.json')
    rec = dict(match=job['match'])
    desc = load_json(args.profiles) if args.profiles else {}
    if args.event and not args.keep_field_camera:
        fit = load_json(args.settings)[args.event].get('field_fit')
        if fit:
            if not all(str(r['team']) in desc for r in job['robots']):
                ap.error('Updating the field camera needs all six profiles for new boxes. '
                         'Otherwise use build_job --calibration and --keep-field-camera here.')
            field_camera(job,truth,fit)
            rec['field_fit'] = fit
    extra = None
    if args.people_kit:
        import people_kit
        people_kit.use(args.people_kit)
    if args.refine:
        import refine
        extra = refine.load(args.refine, args.event)
        refine.before(job, extra)
        shutil.copy2(args.refine,dst/'refine.json')
    if args.profiles:
        events = load_json(src/'pickups.json')
        rec['models'] = reskin(job,truth,events,desc,args.all_vertices,extra)
        shutil.copy2(args.profiles,dst/'robot_profiles.json')
    for f in ['pickups.json','floor_fuel.npz','scoring_truth.json']:
        if (src/f).exists():
            shutil.copy2(src/f,dst/f)
    shutil.copytree(src/'tags',dst/'tags')
    if args.event:
        import event_look
        rec['event'] = event_look.apply(job,truth,args.event,args.settings,dst/'tags',args.venue_cache,args.dashboard,
                                        arena=args.venue_detail=='arena', stands=(extra or {}).get('stands'))
        # Propagate optional timed destinations here. The event module's
        # source bytes participate in the archived arena provenance key.
        fits = rec['event'].get('view_fits', {})
        for view in job.get('views', []):
            ranges = fits.get(view['name'], {}).get('aim_ranges')
            if ranges:
                view['aim_ranges'] = ranges
        if args.venue_detail:
            import arena_detail
            layers = load_json(args.settings)[args.event]['detail']
            if extra:
                layers = refine.layers(layers, extra)
            if 'title_bounds' in layers:
                job['overlay']['title_bounds'] = layers['title_bounds']
            if 'shift_box' in layers:                    # false: this broadcast has no shift counter under its clock
                job['overlay']['shift_box'] = layers['shift_box']
            if 'bar_style' in layers:
                job['overlay']['bar_style'] = layers['bar_style']
                if 'featured_team' in layers:
                    job['overlay']['featured_team'] = layers['featured_team']
            if layers.get('sync_display_clock'):
                import broadcast
                for bf,src in zip(job['blender_frames'],job['source_frames'],strict=True):
                    value = broadcast.state(job,src)['timer_s']
                    if value is not None:
                        mm,ss = divmod(int(value),60)
                        for side in ('red','blue'):
                            job['dynamic_text'][f'match_timer_{side}_digits'][str(bf)] = f'{mm:02d}:{ss:02d}'
            arena_detail.apply(job, truth, layers, args.venue_detail, dst)
        shutil.copy2(args.settings,dst/'event_looks.json')
    if extra:
        rec['refine'] = refine.after(job, truth, extra, dst)
    if args.people_kit:
        people_kit.throwers(job)
        rec['people_kit'] = people_kit.finish(job, dst, (extra or {}).get('people', {}))
        print('People', rec['people_kit'])
    for name, data in [('job',job),('truth3d',truth)]:
        with (dst/f'{name}.json').open('w') as stream:
            json.dump(data,stream,separators=(',',':'), allow_nan=False)
    rec['elapsed_s'] = round(time.perf_counter()-t,3)
    (dst/'look.json').write_text(json.dumps(rec,indent=2))
    print(dst,rec['elapsed_s'],'seconds')


if __name__=='__main__':
    main()
