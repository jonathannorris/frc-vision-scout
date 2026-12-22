"""Compare known field surfaces in real and simulated pictures, and suggest numbers for one event's refinement.

    refine_fit.py --job JOB --final FINISHED_DIR --real FOLDER --first 254 --out fit.json

--real holds real_f<source frame>.png for (some of) the same moments. The fitted cameras place each sample. The
median over time removes robots, balls and people. Samples that disagree with their neighbours are dropped, so a
hidden point does not count. Prints, per camera and surface, the real and simulated level, and the factor in linear
light by which the surface would have to change. Local measurements only: no picture is written.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import field_model as FM
import synth_camera as SC


def places():
    """Named groups of field points in metres."""
    out = {}
    hub = FM.HUB/2
    carpet = [(x, y, 0.) for x in np.arange(.9, FM.L-.8, .55) for y in np.arange(.5, FM.W-.4, .5)
              if not any(abs(x-c) < FM.BUMP_HALF+.35 for c in (FM.HX, FM.L-FM.HX))]
    out['carpet'] = carpet
    for centre, y0, y1 in FM.bump_spans():
        name = 'ramp_red' if centre > FM.CX else 'ramp_blue'
        for d in (-1, 1):
            for u in (.35, .55, .75):
                for v in np.linspace(.15, .85, 6):
                    x = centre+d*u*FM.BUMP_HALF
                    out.setdefault(name+('_out' if (d > 0) == (centre > FM.CX) else '_in'), []).append(
                        (x, y0+v*(y1-y0), FM.bump_ramp(abs(x-centre))))
    # Alliance paint: tower uprights and the sheet-metal trench bases, sampled through their middles.
    for wall in FM.WALLS_RED[:2]:
        for al, (x0, y0, x1, y1, *_) in (('red', wall), ('blue', FM._turn(wall))):
            for z in np.arange(.35, 1.75, .07):
                out.setdefault('paint_'+al, []).append(((x0+x1)/2, (y0+y1)/2, z))
    for al in ('red', 'blue'):
        for x, y, hx, hy, _ in FM.trench_bases(al):
            for u in (-.5, -.25, .25, .5):
                for z in (.12, .2, .28):
                    out['paint_'+al].append((x+u*hx, y, z))
    for al, cx in (('blue', FM.HX), ('red', FM.L-FM.HX)):
        for s in (-1, 1):
            for u in (-.5, .5):
                for z in np.arange(.2, 1.05, .1):
                    out.setdefault('hub_black_'+al, []).append((cx+u*FM.HUB*.93, FM.CY+s*(hub+.004), z))
        x = 0. if al == 'blue' else FM.L
        for y in np.arange(.6, FM.W-.5, .35):
            for z in (.25, .5, .75):
                out.setdefault('wall_plate_'+al, []).append((x, y, z))
    return out


def median_picture(paths):
    return np.median(np.stack([cv2.imread(str(p)) for p in paths]), 0).astype(np.float32)


def linear(v):
    v = np.asarray(v, float)/255
    return np.where(v < .04045, v/12.92, ((v+.055)/1.055)**2.4)


def foam(im):
    """Median colour of clearly yellow pixels at middle brightness, where no channel is near its limit."""
    h = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    m = (h[..., 0] >= 8) & (h[..., 0] <= 40) & (h[..., 1] > 110)
    rows = []
    for lo, hi in ((110, 150), (150, 190), (190, 225)):
        q = m & (h[..., 2] >= lo) & (h[..., 2] < hi)
        rows.append(np.median(im[q], 0).tolist() if q.sum() > 200 else None)
    share = float(np.mean(h[..., 2][m] >= 225)) if m.any() else None
    return rows, share


def run(job, final, real, first):
    truth = json.loads((final/'truth.json').read_bytes())
    idx = [f['job_index'] for f in truth['frames'] if (real/f"real_f{f['job_index']+first}.png").exists()]
    if len(idx) < 5:
        raise ValueError('Need at least five matching moments')
    R = median_picture([real/f'real_f{i+first}.png' for i in idx])
    A = median_picture([final/f'full_{i:05d}.png' for i in idx])
    # A layout with a taller field picture shows the calibrated 540 rows from window_y0 down.
    top = (job['camera'].get('screen') or {}).get('window_y0', 0)
    cams = {'field': (job['camera']['fitted'], (0, top), (1920, 540))}
    for v in job['views']:
        cams[v['name']] = (v['fitted'], v['place'], v['size'])
    result = {'frames': idx, 'surfaces': {}, 'foam': {}}
    for cam, (fit, place, size) in cams.items():
        eye = SC.blender_matrix_world(fit)
        x0, y0 = place
        window = np.s_[y0:y0+size[1], x0:x0+size[0]]
        for name, pts in places().items():
            pts = np.asarray(pts, float)
            q = (pts-eye[:3, 3]) @ eye[:3, :3]
            pts = pts[q[:, 2] < -.6]
            if not len(pts):
                continue
            uv = SC.project(fit, pts)
            keep = np.isfinite(uv).all(1) & (uv > 4).all(1) & (uv[:, 0] < size[0]-5) & (uv[:, 1] < size[1]-5)
            if cam != 'field':                                          # the score graphics cover the middle below
                keep &= uv[:, 1] < 360
            uv = np.unique(np.rint(uv[keep]).astype(int), axis=0)
            if len(uv) < 5:
                continue
            a, r = [np.array([im[window][v-1:v+2, u-1:u+2].reshape(-1, 3).mean(0) for u, v in uv]) for im in (A, R)]
            ok = np.ones(len(uv), bool)
            for s in (a, r):
                y = s.mean(1)
                ok &= abs(y-np.median(y)) < .30*np.median(y)+6
            if name.startswith(('paint_', 'ramp_')):                    # balls, robots and people cover much of these
                hue = [0, 1, 2] if '_blue' in name else [2, 1, 0]
                ok = np.ones(len(uv), bool)
                for s in (a, r):
                    ok &= s[:, hue[0]] > 1.45*np.maximum(s[:, hue[1]], s[:, hue[2]])+6
            if ok.sum() < 4:
                continue
            ra, aa = np.median(r[ok], 0), np.median(a[ok], 0)
            factor = (linear(ra)+.002)/(linear(aa)+.002)
            result['surfaces'].setdefault(name, {})[cam] = dict(real=ra.round(1).tolist(), sim=aa.round(1).tolist(),
                                                                factor_rgb=factor[::-1].round(3).tolist(), samples=int(ok.sum()))
    for cam, (fit, place, size) in cams.items():
        x0, y0 = place
        h = min(size[1], 360) if cam != 'field' else size[1]
        window = np.s_[y0:y0+h, x0:x0+size[0]]
        real_rows, real_top = foam(np.vstack([cv2.imread(str(real/f'real_f{i+first}.png'))[window] for i in idx]))
        sim_rows, sim_top = foam(np.vstack([cv2.imread(str(final/f'full_{i:05d}.png'))[window] for i in idx]))
        steps = [(linear(b)[1]/linear(b)[2])/(linear(a)[1]/linear(a)[2]) for a, b in zip(sim_rows, real_rows) if a and b]
        result['foam'][cam] = dict(real=real_rows, sim=sim_rows, real_bright=real_top, sim_bright=sim_top,
                                   green_over_red_factor=float(np.mean(steps)) if steps else None)
    return result


def lack_of_light(out, look, mats, fit):
    """Stops by which every camera still has to open, from the share of bright pixels on the balls."""
    def odds(p):
        return np.log((p+.02)/(1-p+.02))
    steps = []
    for cam, row in fit['foam'].items():
        new = out['cameras'].get('exposure') if cam == 'field' else out['cameras']['view_exposure'].get(cam)
        if new is None:
            continue
        used = look['exposure'] if cam == 'field' else look['view_exposure'][cam]
        lack = np.clip((odds(row['real_bright'])-odds(row['sim_bright']))/2.4, -.8, .8)     # 2.4 per stop, measured
        steps.append(used-new+np.log2(max(mats['fuel']['color'])/max(out['foam']))+lack)
    return float(np.clip(np.mean(steps), -.8, .8)) if steps else 0.


CARPET = .100         # green reflectance of the grey field carpet. The same product lies at every event.
FOAM = .72            # red reflectance of the balls, also one product


def suggest(job, fit, dye=None, hall=1.):
    """The next event block for refine_2026.json. One pass gets most of the way, a second one settles it.

    Each camera's balance and exposure come from the carpet, whose lightness is fixed at CARPET when the job's own
    dye is known. What colour the carpet still misses goes into its dye, the ramps into their paint, and the balls into
    the foam. Then all cameras open or close together until the share of bright balls agrees, and dye, paint and the
    glow of the hall take the opposite change.
    """
    look = job['event_look']
    out = {'cameras': {'view_exposure': {}}, 'finish': {}}
    mats = job['materials']
    left = {}
    for cam in ('field', 'view_red', 'view_blue'):
        row = fit['surfaces'].get('carpet', {}).get(cam)
        if not row or row['samples'] < 30 or max(row['real']) > 1.8*min(row['real']):
            continue                                            # tape, a robot or a tower, not carpet
        # The carpet alone sets the exposure. The wall plates are mirrors and show whatever stands before them.
        level = CARPET/dye[1] if dye else 1.
        shift = float(np.clip(np.log2(row['factor_rgb'][1]/level), -1., 1.))
        ratio = (np.array(row['real'])/np.array(row['sim']))[::-1]
        balance = np.clip(ratio/ratio[1], .78, 1.28)
        style = look.get('finish', {})
        old = np.array(style.get(cam, {}).get('gain', style.get('common', {}).get('gain', [1., 1., 1.])))
        if cam == 'field':
            out['cameras']['exposure'] = round(look['exposure']+shift, 3)
        else:
            out['cameras']['view_exposure'][cam] = round(look['view_exposure'][cam]+shift, 3)
            out['finish'][cam] = {'gain': (old*balance).round(3).tolist()}
        left[cam] = np.array(row['factor_rgb'])/2**shift
        if cam != 'field':
            left[cam] = left[cam]/(balance**2.2)
    if left:
        tint = np.exp(np.mean([np.log(v) for v in left.values()], 0))
        out['floor_factor'] = np.clip(tint, .4, 2.5).round(3).tolist()
        if dye:
            out['floor'] = {'base': (np.array(dye)*np.clip(tint, .4, 2.5)).round(4).tolist()}
    steps = [r['green_over_red_factor'] for r in fit['foam'].values() if r['green_over_red_factor']]
    c = np.array(mats['fuel']['color'], float)
    c[1] *= float(np.clip(np.mean(steps), .7, 1.4)) if steps else 1.
    out['foam'] = (c*FOAM/c.max() if dye else c).round(4).tolist()
    lift = lack_of_light(out, look, mats, fit) if dye else 0.
    if lift:
        out['cameras']['exposure'] = round(out['cameras'].get('exposure', look['exposure'])+lift, 3)
        for cam, value in look['view_exposure'].items():
            out['cameras']['view_exposure'][cam] = round(out['cameras']['view_exposure'].get(cam, value)+lift, 3)
        if 'floor' in out:
            out['floor']['base'] = (np.array(out['floor']['base'])/2**lift).round(4).tolist()
    if dye:
        moved = [out['cameras']['view_exposure'].get(cam, value)-value for cam, value in look['view_exposure'].items()]
        out['hall_gain'] = round(float(hall/2**np.mean(moved)), 3)
    for al in ('red', 'blue'):
        rows = [np.array(row['factor_rgb'])/2**(out['cameras'].get('exposure', look['exposure'])-look['exposure']
                                                 if cam == 'field' else
                                                 out['cameras']['view_exposure'].get(cam, 0)-look['view_exposure'].get(cam, 0))
                for k, v in fit['surfaces'].items() if k.startswith('ramp_'+al) for cam, row in v.items()
                if row['samples'] >= 8 and cam in ('field', 'view_'+al)]           # the far end is mostly hidden
        name = 'match_'+al
        if rows and name in mats:
            f = np.clip(np.exp(np.median(np.log(rows), 0)), .3, 1.6)
            out.setdefault('materials', {})[name] = {'color': np.clip(np.array(mats[name]['color'])*f, .004, .95).round(4).tolist()}
    paint = look.get('detail', {}).get('field', {}).get('paint', {})
    for al in ('red', 'blue'):
        rows = []
        for cam, row in fit['surfaces'].get('paint_'+al, {}).items():
            if row['samples'] < 8:
                continue
            new = out['cameras'].get('exposure') if cam == 'field' else out['cameras']['view_exposure'].get(cam)
            old = look['exposure'] if cam == 'field' else look['view_exposure'][cam]
            rows.append(np.array(row['factor_rgb'])/2**((new if new is not None else old)-old))
        if rows and 'as '+al in paint:
            f = np.clip(np.exp(np.median(np.log(rows), 0)), .3, 1.6)
            c = np.array(paint['as '+al]['color'])*f
            c *= max(1., {'red': .32, 'blue': .26}[al]/c.max())        # most samples are shaded uprights, not dark paint
            out.setdefault('paint', {})['as '+al] = {'color': np.clip(c, .003, .95).round(4).tolist()}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--job', type=Path, required=True)
    ap.add_argument('--final', type=Path, required=True)
    ap.add_argument('--real', type=Path, required=True)
    ap.add_argument('--first', type=int, required=True)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--suggest', action='store_true', help='print the next event block for refine_2026.json')
    a = ap.parse_args()
    r = run(json.loads((a.job/'job.json').read_bytes()), a.final, a.real, a.first)
    for name, cams in r['surfaces'].items():
        for cam, row in cams.items():
            print(f"{name:16s} {cam:10s} real {str(row['real']):24s} sim {str(row['sim']):24s} factor rgb {row['factor_rgb']} n {row['samples']}")
    for cam, row in r['foam'].items():
        print('foam', cam, 'G/R factor', row['green_over_red_factor'] and round(row['green_over_red_factor'], 3),
              'bright share real/sim', round(row['real_bright'], 2), round(row['sim_bright'], 2), 'mid real', row['real'][1], 'sim', row['sim'][1])
    if a.suggest:
        job = json.loads((a.job/'job.json').read_bytes())
        used = a.job/'refine.json'
        row = json.loads(used.read_bytes())['events'].get(job['match'].split('_')[0], {}) if used.exists() else {}
        r['suggest'] = suggest(job, r, row.get('floor', {}).get('base'), row.get('hall_gain', 1.))
        print('SUGGEST', json.dumps(r['suggest']))
    if a.out:
        a.out.write_text(json.dumps(r, indent=1))


if __name__ == '__main__':
    main()
