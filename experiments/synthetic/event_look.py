"""Build opt-in arena lighting, clear panels and hub netting for a fresh replay.

Geometry still comes from the calibrated cameras, the job's CAD and its
auxiliary field geometry. No imagery or match-video data is stored here.
Positions and sizes are in metres, powers in watts and exposure in stops.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np


def clip_side(points, normal, distance):
    """One half-space of an upright panel. Retain dot(p, normal) >= distance."""
    result = []
    for p, q in zip(points, points[1:]+points[:1]):
        a, b = p@normal-distance, q@normal-distance
        if a >= 0:
            result.append(p)
        if a*b < 0:
            result.append(p+(q-p)*(a/(a-b)))
    return result


def cord_mesh(panel, style):
    """Cut the two families of diagonal ribbons from the actual net outline.

    The former Cycles shader used frac((x+y±z)/(cell*sqrt(2))) < cord/cell.
    Make the same test geometric so Workbench can see every opening too.
    """
    if panel['kind'] == 'quad':
        points = np.asarray(panel['corners'])
    else:
        if len(panel['faces']) != 1:
            raise ValueError('Expected a flat convex net panel')
        points = np.asarray(panel['verts'])[panel['faces'][0]]
    pitch, width = np.sqrt(2)*np.array([style['cell'],style['cord']])
    if not 0 < width < pitch:
        raise ValueError('Check net dimensions')
    verts, faces = [], []
    for normal in (np.array([1.,1.,-1.]), np.array([1.,1.,1.])):
        distances = points@normal
        for k in range(int(np.floor(min(distances)/pitch)), int(np.floor(max(distances)/pitch))+1):
            lower = k*pitch
            p = clip_side(list(points), normal, lower)
            p = clip_side(p,-normal,-lower-width)
            if len(p) < 3:
                continue
            faces.append(list(range(len(verts),len(verts)+len(p))))
            verts.extend(q.tolist() for q in p)
    if not faces:
        raise ValueError(f'Empty panel {panel["name"]}')
    return dict(kind='mesh',name=panel['name'],mat='backstop_cord',role=panel['role'],
                verts=verts,faces=faces)


def surroundings(job, truth, seating, tags, cache, dashboard=None):
    """Regenerate the arena and the cast once, keyed to the replay clock.

    Cache only synthetic scene data. The layout, team allocation, frame list
    and program text are part of its key. New camera looks need no new paths.
    """
    import build_job as BJ
    import people
    import venue

    meta = json.loads(((dashboard or BJ.ROOT/'data/dashboard')/job['match']/'meta.json').read_bytes())
    teams = meta.get('teams_schedule')
    clock = BJ.people_clock(job['blender_frames'],job['source_frames'],job['fps'])
    layout = dict(seating, numbers=truth['teams'])
    throwers = [p for p in job['movers'] if p.get('outpost')]
    if throwers:
        layout['outpost'] = True
    stamp = hashlib.sha256(json.dumps([job['match'],teams,layout,clock],sort_keys=True).encode())
    # Keep cache invalidation tied to the entire live implementation.
    # Only the provenance field in a replay uses the original source revision.
    from replay_2026 import cast_key
    recorded = cast_key(stamp.copy(), job['match'], Path(people.__file__))
    for fname in (__file__,venue.__file__,people.__file__):
        stamp.update(Path(fname).read_bytes())
    import people_kit
    kit = people_kit.KIT
    if kit:
        stamp.update(kit.stamp.encode())
    key = stamp.hexdigest()
    entry = cache / f'arena_{key}.json' if cache else None
    if entry and entry.exists():
        objects = json.loads(entry.read_bytes())
        if kit:
            kit.crowd.update(objects.pop()['shapes'])
        print('Reused',entry.name,flush=True)
    else:
        objects = venue.build('arena',layout.get('seed',1),tags,teams,clock,layout=layout)
        if entry:
            entry.parent.mkdir(parents=True,exist_ok=True)
            temp = entry.with_suffix('.pending')
            with temp.open('w') as f:
                json.dump(objects+([dict(kind='people_shapes',shapes=kit.crowd)] if kit else []),f,separators=(',',':'),allow_nan=False)
            temp.replace(entry)
    job['static'] = [p for p in job['static'] if p['role']!='venue']
    job['static'].extend(p for p in objects if p['kind']!='mover')
    job['movers'] = [p for p in objects if p['kind']=='mover'] + throwers
    print('Venue',len(job['movers']),'moving pieces',flush=True)
    return recorded or key


def hub_liners(job, spec):
    """The back of the printed side sheets shows through the clear end panels.

    Fit a thin, light backing inside each dark vinyl panel. Keep the front,
    exit and existing ramp geometry open. The braces are part of the mask.
    """
    import field_model as FM
    import venue

    bag = venue.Bag()
    job['materials'].update(hub_reverse=spec['back'],hub_brace=spec['frame'])
    for x,y in (FM.G.HUB_RED,FM.G.HUB_BLUE):
        for sign in (-1,1):
            back = y+sign*(FM.HUB/2-.014)
            bag.box('hub_reverse',x,back,.101,1.151,.003,1.117)
            dy = back-sign*.012
            radius = spec.get('brace_radius',.029)
            bag.tube('hub_brace',[(x-.54,dy,.211),(x+.54,dy,.954)],[radius]*2,5,ref=(0,1,0))
            for dz in spec.get('rails',(.123,.935)):
                bag.box('hub_brace',x,dy,dz,1.131,.014,.02)
            # Lower rail on the inside of the open end.
            bag.box('hub_brace',x+sign*(FM.HUB/2-.024),y,.528,.018,1.067,.037)
    job['static'].extend(dict(o,role='field') for o in bag.objects('liner'))


def apply(job, truth, event, file, tags, cache=None, dashboard=None, *, arena=False, stands=None):
    import synth_camera as SC

    spec = json.loads(file.read_bytes())[event]
    if spec.get("playoff_names"):
        names = spec["playoff_names"]
        if set(names) != {"red", "blue"}:
            raise ValueError("Expected both playoff names")
        job["overlay"].update(playoff_style=True, alliance_names=names)
    if not job['match'].startswith(event+'_'):
        raise ValueError(f'{event} is not the event for {job["match"]}')
    if arena:
        spec['seating'].update(spec['detail']['arena']['seating'])
    if stands:
        spec['seating']['across'] = stands               # refine_2026.json: this event's cameras look at the other side
    runtime = dict(spec['cameras'], event=event, clear_ids=spec.get('clear_ids',True))
    for k in ('acrylic','finish','tag_gain'):
        if k in spec:
            runtime[k] = spec[k]
    job['event_look'] = runtime
    # The ArUco dictionary's bit layout need not have the same orientation
    # as the event's printed sheets. Rotate UVs, preserving the geometry,
    # normal, attachment point, ID and the marker image on disk. The redraw
    # step in finish.py uses these same ordered corners.
    if 'print_turn_deg' in spec:
        angle = int(spec['print_turn_deg'])
        if angle not in (0,90,180,270):
            raise ValueError('Marker rotation must be a whole quarter turn')
        for p in job['static']:
            if p.get('idkey') == 'tag':
                q = p['corners']
                k = angle//90
                p['corners'] = q[k:] + q[:k]
        runtime['print_turn_deg'] = angle
    if 'view_fits' in spec:
        by_name = {view['name']:view for view in job['views']}
        for name,row in spec['view_fits'].items():
            view = by_name[name]
            if tuple(view['size']) != tuple(row['size']):
                raise ValueError(f'Wrong calibration resolution for {name}')
            fit = row['fitted']
            lens = SC.cycles_polynomial(fit,out_size=tuple(view['size']))
            view.update(fitted=fit,matrix_world=SC.blender_matrix_world(fit).tolist(),
                        lens=lens,fitted_from=row['source'])
            print(name,'polynomial fit RMS px',round(lens['polynomial_rms_error_px'],4))
        runtime['view_fits'] = spec['view_fits']
    if 'seating' in spec:
        runtime['cast_key'] = surroundings(job,truth,spec['seating'],tags,cache,dashboard)
        if not spec['seating'].get('cable_covers',True):
            job['static'] = [p for p in job['static'] if p.get('mat')!='cable_cover']
    if job.get('cad'):
        job['cad']['rules'] = spec.get('cad_rules',[]) + job['cad'].get('rules',[])
        if 'hub_liners' in spec:
            hub_liners(job,spec['hub_liners'])
    if 'lights' in spec:
        lights = []
        for row in spec['lights']:
            for x, power in zip(row['x'],row['power'],strict=True):
                light = {k:v for k,v in row.items() if k not in ('x','y','z','power')}
                lights.append(dict(light,loc=[x,row['y'],row['z']],power=power))
        job['lights'] = lights
    mats = job['materials']
    if 'stands_glow' in spec:
        for name,mat in mats.items():
            if name.startswith('far_'):
                mat['emission'] = spec['stands_glow']
    for name, changes in spec.get('materials',{}).items():
        if name not in mats:
            raise KeyError(f'No job material {name}')
        mats[name].update(changes)
    if 'net' in spec:
        mats['backstop_cord'] = {k:v for k,v in mats['net'].items() if k!='net'}
        job['static'] = [cord_mesh(s,spec['net']) if s.get('mat')=='net' else s for s in job['static']]
        runtime['net'] = spec['net']
    truth['event_look'] = runtime
    truth['note'] += ' Transparent field and hopper sheets pass IDs. Net cords have geometric openings.'
    return runtime
