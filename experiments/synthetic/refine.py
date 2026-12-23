"""Optional second look at a finished job: surfaces, tags, clear panels and per-event light corrections.

    apply_look.py ... --refine refine_2026.json

The file has a "default" block for every match and an "events" block with
changes for one event. Jobs made without --refine are unchanged. Robot parts
are in refine_kit.py. Everything here is a number or a generated shape.
"""
from __future__ import annotations

import copy
import json
import re

import numpy as np

import field_model as FM

KEYS = {'surfaces', 'cover', 'net', 'teams', 'materials', 'tags', 'panels', 'floor', 'cameras', 'finish', 'balls',
        'hall', 'note', 'paint', 'finish_glow', 'loose_pack', 'desk', 'lights', 'foam', 'crew_numbers', 'tailor', 'strict', 'tone', 'raise', 'public', 'hall_gain', 'people', 'stands', 'shirt_print'}


def merge(a, b):
    """Nested settings: b wins, dictionaries are combined, everything else is replaced."""
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def load(path, event):
    data = json.loads(path.read_bytes())
    local = data.get('events', {}).get(event, {})
    row = merge(data['default'], local)
    row['strict'] = sorted(local.get('materials', {}))      # a name this event asks for must exist
    if 'foam' in row:
        # One measured colour per event. Loose balls and the load are the same foam.
        row['surfaces'] = merge(row['surfaces'], {'held_foam': {'color': row['foam']}})
        row['materials'] = merge(row['materials'], {'fuel': {'color': row['foam']}})
    if not row.keys() <= KEYS:
        raise ValueError(f'Unknown refinement: {sorted(row.keys()-KEYS)}')
    return row


def before(job, extra):
    """Surfaces shared by the whole scene, ahead of the event's own settings."""
    for name, value in extra.get('surfaces', {}).items():
        if name in job['materials']:
            job['materials'][name] = {**job['materials'][name], **value}
        elif {'color', 'rough'} <= value.keys():
            job['materials'][name] = dict(value)


def layers(settings, extra):
    """Venue detail settings with this file's changes to floor and panels."""
    out = copy.deepcopy(settings)
    if 'floor' in extra:
        out['carpet'] = merge(out['carpet'], extra['floor'])
    if 'panels' in extra and 'panels' in out.get('field', {}):
        out['field']['panels'] = merge(out['field']['panels'], extra['panels'])
    if 'paint' in extra and 'paint' in out.get('field', {}):
        out['field']['paint'] = merge(out['field']['paint'], extra['paint'])
    return out


def chamfer(corners, cut):
    """Panel outline with its four corners cut off, same plane and winding."""
    q = np.asarray(corners, float)
    out = []
    for i in range(4):
        for j in (i-1, (i+1) % 4):
            d = q[j]-q[i]
            out.append((q[i]+d/np.linalg.norm(d)*cut).round(6).tolist())
    return out


def tags(job, cfg):
    """Printed sheets lit by the hall alone. The old look made the paper glow so that the small
    wide-view tags survived. finish.py redraws those, and from close by the glow ate the pattern."""
    job['event_look']['tag_gain'] = cfg['gain']
    job['materials']['tag_board'] = cfg['board']
    n = 0
    static = []
    for s in job['static']:
        if s.get('kind') == 'quad' and re.fullmatch(r'tag\d+_panel', s.get('name', '')):
            q = chamfer(s['corners'], cfg['cut_m'])
            # addQuad turns its corners round to face out. Do the same here.
            static.append(dict(kind='mesh', name=s['name'], verts=q, faces=[list(range(8))[::-1]], mat='tag_board',
                               role='field'))
            n += 1
        else:
            static.append(s)
    job['static'] = static
    return n


def tailor(job, cfg):
    """Loosen the near figures. Shirts and trousers hang unevenly and every head of hair has its own bulk.
    Only the mesh points move, by a couple of centimetres. Poses, places and timing stay."""
    n = 0
    for piece in job['movers']:
        verts = np.asarray(piece['verts'], float)
        use = {}
        for face, m in zip(piece['faces'], piece['fmat'], strict=True):
            use.setdefault(piece['mats'][m], set()).update(face)
        rng = np.random.default_rng([cfg['seed'], *map(ord, piece['name'].rsplit('_', 1)[0])])
        style = rng.uniform(0, 1)
        part = np.random.default_rng([cfg['seed'], *map(ord, piece['name'])])
        moved = False
        # The stripes of one shirt are separate meshes. They must move together.
        folds = [(part.normal(0, 1, 3), part.uniform(9, 26), part.normal(0, .5, 3), part.uniform(0, 6.3)) for _ in range(5)]
        for mat, ids in use.items():
            ids = np.array(sorted(ids))
            v = verts[ids]
            if mat.startswith(('shirt_', 'pants_')):
                size = cfg['cloth_m']
            elif mat.startswith('hair_'):
                size = cfg['hair_m']
            else:
                continue
            wave = np.zeros((len(v), 3))
            for k, turns, push, phase in folds:
                wave += push*np.sin(v @ (k*turns/np.linalg.norm(k)) + phase)[:, None]
            v = v + size*wave
            if mat.startswith('hair_'):
                centre = v.mean(0)
                v = centre + (v-centre)*(1+cfg['hair_bulk']*style)
            verts[ids] = v
            moved = True
        if moved and 'fit' in cfg:
            fill_out(piece, verts, use, cfg['fit'])
        if moved:
            piece['verts'] = verts.round(4).tolist()
            n += 1
        if 'tufts' in cfg:
            tufts(piece, cfg['tufts'], part)
        for text in piece.get('kids', []):
            if text['kind'] == 'text' and 'number_bold' in cfg:
                text['bold'] = cfg['number_bold']
    return n


def fill_out(piece, verts, use, cfg):
    """Clothes a size larger. Limbs grow about their own axis, a shirt about its middle, so nobody moves."""
    part = piece['name'].rsplit('_', 1)[-1].rstrip('-1')
    for mat, ids in use.items():
        ids = np.array(sorted(ids))
        if mat.startswith('pants_') and part in ('thigh', 'shin', 'pelvis'):
            verts[ids, :2] *= cfg['trousers']
        elif mat.startswith(('shirt_', 'print_')) and part in ('uarm', 'farm'):
            verts[ids, :2] *= cfg['sleeves']
        elif part == 'torso' and mat.startswith(('shirt_', 'print_')):
            verts[ids, 0] *= cfg['shirt_deep']
            verts[ids, 1] *= cfg['shirt_wide']
    if part == 'torso' and 'caps' in cfg:
        # Shoulder balls and short sleeves are separate shapes inside the torso mesh. Tuck them into the shirt.
        owner = list(range(len(verts)))

        def root(i):
            while owner[i] != i:
                i = owner[i]
            return i
        for f in piece['faces']:
            for i in f[1:]:
                owner[root(i)] = root(f[0])
        shirt = {i for mat, ids in use.items() if mat.startswith('shirt_') for i in ids}
        groups = {}
        for i in shirt:
            groups.setdefault(root(i), []).append(i)
        for ids in groups.values():
            if 12 <= len(ids) <= 50:
                c = verts[ids].mean(0)
                verts[ids] = c*[1, cfg['tuck'], 1]+(verts[ids]-c)*cfg['caps']
    if part == 'torso':
        for text in piece.get('kids', []):
            text['matrix'][0][3] *= cfg['shirt_deep']                       # the number stays on the cloth


def tufts(piece, cfg, rng):
    """Loose locks over the smooth hair, so that the outline of a head is uneven and catches light in streaks."""
    mats = [i for i, m in enumerate(piece['mats']) if m.startswith('hair_')]
    faces = [f for f, m in zip(piece['faces'], piece['fmat'], strict=True) if m in mats]
    if not faces:
        return
    verts = np.asarray(piece['verts'], float)
    centre = np.mean([verts[f].mean(0) for f in faces], 0)
    corners = [verts[f] for f in faces]
    normal = np.array([np.cross(c[1]-c[0], c[2]-c[0]) for c in corners])
    area = np.linalg.norm(normal, axis=1)
    mid = np.array([c.mean(0) for c in corners])
    normal /= area[:, None]+1e-12
    normal *= np.sign(np.sum(normal*(mid-centre), 1))[:, None]
    lean = rng.normal(0, .5, 3)*[1, 1, 0]
    for i in rng.choice(len(faces), cfg['count'], p=area/area.sum()):
        w = rng.dirichlet(np.ones(len(corners[i])))
        root = w @ corners[i]
        out = normal[i]
        down = np.array([0, 0, -1.])+lean+rng.normal(0, .45, 3)
        down -= out*(down @ out)
        down /= np.linalg.norm(down)+1e-9
        side = np.cross(out, down)
        length, width = rng.uniform(.5, 1.25)*cfg['length_m'], rng.uniform(.6, 1.2)*cfg['width_m']
        lift = rng.uniform(.10, .55)
        root = root-down*length*.3+out*.002
        belly = root+down*length*.55+out*length*lift*.7
        tip = root+down*length+out*length*lift*.55+side*rng.normal(0, .3)*length
        j = len(piece['verts'])
        piece['verts'] += np.round([root-side*width/2, root+side*width/2, belly+side*width*.45, belly-side*width*.45, tip], 4).tolist()
        for f in ([j, j+1, j+2, j+3], [j+3, j+2, j+4]):
            piece['faces'].append(f)
            piece['fmat'].append(mats[0])


def soft_prints(job, cfg):
    """Team numbers on shirts: worn grey print, and smaller on the people who stand at the rail in front of the robots.
    At full white the bumper reader took a shirt for a robot 16 times in one match; on real video it hardly ever does."""
    job['materials']['print_worn'] = dict(color=cfg['color'], rough=.9)
    n = small = 0
    for mover in job['movers']:
        for text in mover.get('kids') or []:
            if text.get('mat') != 'print_white' or not str(text.get('body', '')).isdigit():
                continue
            text['mat'] = 'print_worn'
            n += 1
            if mover['loc'][0][1] > cfg['rail_y']:
                text['height'] *= cfg['scale']
                small += 1
    return dict(numbers=n, smaller=small)


def plain_shirts(job, share):
    """Only some of a drive team wears a numbered shirt. Keep the chosen share behind the end walls. People along
    the sidelines were placed from the video, so theirs stay."""
    rng = np.random.default_rng(sum(map(ord, job['match'])))
    n = 0
    for person in job['movers']:
        x = person['loc'][0][0]
        if person.get('kids') and not 0 < x < FM.L and rng.random() >= share:
            person['kids'] = []
            n += 1
    return n


def public(job, cfg):
    """Seated and walking spectators close to the field in plainer clothes. The original cast drew every colour as
    often as black. `swap` lists what a colour may become. All pieces of one person change together."""
    low, high = cfg['field_y']
    n = set()
    for piece in job['movers']:
        if low < piece['loc'][0][1] < high:
            continue
        person = piece['name'].rsplit('_', 1)[0]
        mats = []
        for m in piece['mats']:
            dye = m.split('~')[3] if m.startswith('kit~') else m
            options = [o for o in cfg['swap'].get(dye, []) if o in job['materials']]
            if options:
                new = options[int(np.random.default_rng([*map(ord, person+dye)]).integers(len(options)))]
                m = '~'.join([*m.split('~')[:3], new, m.split('~')[4]]) if dye != m else new
                n.add(person)
            mats.append(m)
        piece['mats'] = mats
    return len(n)


def desk(job, cfg):
    """Things people put on the long tables behind the field: laptops, bottles, papers, cases, cables. Boxes and
    cylinders with no print on them. They stand outside the field and belong to the venue in every mask."""
    import venue
    bag = venue.Bag()
    bag.precision = 4
    rng = np.random.default_rng(cfg['seed'])
    for x0, x1, y0, y1, z, n in cfg['tops']:
        for _ in range(n):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            kind = rng.choice(['bottle', 'paper', 'case', 'laptop', 'radio', 'cup', 'bag'], p=[.2, .18, .15, .12, .15, .12, .08])
            if kind in ('bottle', 'cup'):
                h, r = (rng.uniform(.17, .27), .034) if kind == 'bottle' else (.11, .041)
                m = str(rng.choice(['desk_white', 'desk_cyan', 'desk_red', 'device_grey', 'desk_violet', 'device_dark']))
                bag.tube(m, [(x, y, z), (x, y, z+h*.75), (x, y, z+h)], [r, r, r*.5], 8)
            elif kind == 'laptop':
                w = rng.uniform(.30, .37)
                bag.box('device_grey', x, y, z, w, .23, .018)
                bag.box('device_dark', x, y+.115, z+.018, w, .012, .215)
                bag.box(str(rng.choice(['desk_glow', 'desk_glow', 'device_dark'])), x, y+.108, z+.03, w*.93, .004, .185)
            elif kind == 'paper':
                bag.box('desk_white', x, y, z, rng.uniform(.2, .31), rng.uniform(.16, .3), rng.uniform(.004, .05), rng.uniform(-.5, .5))
            else:
                size = {'case': (.18, .42, .10, .30), 'radio': (.06, .11, .14, .2), 'bag': (.24, .38, .2, .33)}[kind]
                m = str(rng.choice(['device_dark', 'device_dark', 'desk_red', 'desk_bin', 'device_grey', 'desk_white', 'desk_violet']))
                bag.box(m, x, y, z, rng.uniform(*size[:2]), rng.uniform(.1, .3), rng.uniform(*size[2:]), rng.uniform(-.4, .4))
    parts = bag.objects('desk_things')
    job['static'].extend(parts)
    return sum(row[5] for row in cfg['tops'])


def windows(job, cfg):
    """The bright row high in the hall is a line of tall, narrow windows. Straighten the bent ceiling tubes
    of the first arena model into upright panes at the same places. Only the two end cameras see them."""
    n = 0
    up, down, half = cfg['up_m'], cfg['down_m'], cfg['half_width_m']
    for s in job['static']:
        if s.get('kind') != 'mesh' or s.get('mat') != 'hall_fixture':
            continue
        # Pieces of the joined mesh. A bent tube has three rings of six points.
        owner = list(range(len(s['verts'])))

        def root(i):
            while owner[i] != i:
                owner[i] = owner[owner[i]]
                i = owner[i]
            return i
        for f in s['faces']:
            for i in f[1:]:
                owner[root(i)] = root(f[0])
        groups = {}
        for i in range(len(owner)):
            groups.setdefault(root(i), []).append(i)
        verts, faces = [], []
        for ids in groups.values():
            i = len(verts)
            tube = np.asarray([s['verts'][j] for j in ids], float)
            if len(ids) != 18:
                where = {j: i+k for k, j in enumerate(ids)}
                verts += tube.tolist()
                faces += [[where[j] for j in f] for f in s['faces'] if f[0] in where]
                continue
            mid, end = tube[6:12].mean(0), tube[12:].mean(0)
            x, y = end[:2]
            if not cfg.get('from_y', -1e9) <= y <= cfg.get('to_y', 1e9):
                continue
            z0, z1 = end[2]-down, mid[2]+up
            verts += [[x-half, y, z0], [x+half, y, z0], [x+half, y, z1], [x-half, y, z1]]
            faces.append([i, i+1, i+2, i+3])
            n += 1
        s['verts'], s['faces'] = np.round(verts, 4).tolist(), faces
    return n


def after(job, truth, extra, dst):
    look = job['event_look']
    result = {}
    if 'tags' in extra:
        result['tag_panels'] = tags(job, extra['tags'])
    for name, change in extra.get('materials', {}).items():
        if name not in job['materials']:
            if name in extra['strict']:
                raise KeyError(f'No material {name} in this job')
            result.setdefault('absent', []).append(name)
            continue
        job['materials'][name] = {**job['materials'][name], **change}
        result.setdefault('materials', []).append(name)
    for prefix, gain in extra.get('tone', {}).items():
        # Clothes of the public, who sit outside the field lights and mostly wear black.
        for name in [n for n in job['materials'] if n.startswith(prefix)]:
            c = np.asarray(job['materials'][name]['color'][:3], float)
            grey = c @ [.2126, .7152, .0722]
            new = (grey+(c-grey)*gain['saturation'])*gain['gain']
            job['materials'][name] = {**job['materials'][name], 'color': np.round(new, 5).tolist()}
            result.setdefault('tone', []).append(name)
    if 'hall_gain' in extra:
        # The room glows by itself in this model. When an event's cameras are opened or closed, it has to follow.
        for name, m in job['materials'].items():
            if name.startswith(('hall_', 'gym_', 'gallery_')) and m.get('emission'):
                m['emission'] = round(m['emission']*extra['hall_gain'], 3)
    if 'public' in extra:
        result['public'] = public(job, extra['public'])
    if 'raise' in extra:
        # Upright boards in front of the camera, set higher so that they hide what the real ones hide.
        for s in job['static']:
            dz = next((z for start, z in extra['raise'].items() if s.get('name', '').startswith(start)), None)
            if dz is None:
                continue
            key = next(k for k in ('corners', 'verts') if s.get(k))
            s[key] = [[x, y, round(z+dz, 4)] for x, y, z in s[key]]
            result.setdefault('raised', []).append(s['name'])
    if 'crew_numbers' in extra:
        result['plain_shirts'] = plain_shirts(job, extra['crew_numbers'])
    if 'shirt_print' in extra:
        result['shirt_print'] = soft_prints(job, extra['shirt_print'])
    if 'tailor' in extra and not any('uv' in q for q in job['movers']):
        result['people'] = tailor(job, extra['tailor'])
    if 'lights' in extra:
        # Low lamps behind the driver stations reach the upright faces the overhead rig misses.
        for lamp in job['lights']:
            lamp['power'] *= extra['lights'].get('scale', 1.)
        job['lights'] += extra['lights']['add']
        result['lights'] = len(extra['lights']['add'])
    if 'desk' in extra:
        job['materials'].update(extra['desk']['materials'])
        result['desk'] = desk(job, extra['desk'])
    if 'hall' in extra:
        result['windows'] = windows(job, extra['hall'])
    if 'cameras' in extra:
        for key, value in extra['cameras'].items():
            look[key] = merge(look[key], value) if isinstance(value, dict) else value
    if 'finish' in extra:
        look['finish'] = merge(look['finish'], extra['finish'])
    if 'balls' in extra:
        job['ball_mesh'] = extra['balls']['mesh']
    truth['event_look'] = look
    result['note'] = extra.get('note', '')
    look['refine'] = dict(result, version=3)
    return result
