# Check a delivered simulated-match package's truth against itself. Usage: python -I package_truth_check.py <match>_synthetic.zip [more zips]
# Prints one JSON line a package. Per package: every field mask of every frame against positions_truth.json (pixel count and visible box of
# each robot), the bumper point inside the projected box, positions finite and on the field, every robot launch's slot, team, frame and
# position against the shooter's recorded position, the alliance counts against the drawn bar, every 25th frame of both alliance-camera
# masks against their index (views/, ends/ or alliance/), and the SHA-256 of every file against SHA256SUMS. It does not look at pictures:
# whether a mask sits on its robot in frames.mp4 is a separate look (21 December: outlines drawn on 20 robots of 5 matches, by Claude).
import zipfile, json, io, sys, hashlib, time, math
import numpy as np
from PIL import Image
Z = {}
for zp in [a for a in sys.argv[1:] if a.endswith('.zip')]:
    m = zp.split('/')[-1].replace('_synthetic.zip', ''); nm = zipfile.ZipFile(zp).namelist()
    Z[m] = (zp, next(s for s in ('views', 'ends', 'alliance') if f'{m}_synthetic/{s}/index.json' in nm))
SLOTS = ['R1', 'R2', 'R3', 'B1', 'B2', 'B3']
def mask(z, name): return np.asarray(Image.open(io.BytesIO(z.read(name))))
def stats(a, i):
    ys, xs = np.nonzero(a == i)
    if len(xs) == 0: return 0, None
    return len(xs), [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
out = {}
only = []
for m, (zp, sub) in Z.items():
    if only and m not in only: continue
    t0 = time.time(); z = zipfile.ZipFile(zp); top = m + '_synthetic/'; names = set(z.namelist()); R = {'match': m}
    P = json.loads(z.read(top + 'positions_truth.json')); S = json.loads(z.read(top + 'scoring_truth.json'))
    MI = json.loads(z.read(top + 'masks/index.json')); n = P['frames']; rb = P['robots']
    ids = {v['slot']: int(k) for k, v in MI['ids'].items()}
    R['frames'] = n; R['teams_agree'] = all(str(rb[s]['team']) == str(MI['ids'][str(ids[s])]['team']) == str(S['teams'][s]) for s in SLOTS)
    R['list_lengths_ok'] = all(len(rb[s][k]) == n for s in SLOTS for k in ('x', 'y', 'yaw', 'speed', 'visible_px', 'box_visible', 'box_amodal', 'bumper_uv'))
    R['mask_index_ok'] = len(MI['frames']) == n and all(f['video_frame'] == i for i, f in enumerate(MI['frames']))
    # A. every field mask, every robot
    px_bad = box_bad = extra = 0; robot_frames = 0; vis_frames = 0; uv_out = 0; uv_n = 0; bad_ex = []
    for i, f in enumerate(MI['frames']):
        a = mask(z, top + 'masks/' + f['file'])
        if a.shape != (540, 1920): extra += 1; continue
        if int(a.max()) > 6: extra += 1
        for s in SLOTS:
            c, b = stats(a, ids[s]); robot_frames += 1; vis_frames += c > 0
            tb = rb[s]['box_visible'][i]; tb = None if (tb is None or c == 0 and rb[s]['visible_px'][i] == 0) else [int(v) for v in tb]
            if c != rb[s]['visible_px'][i]:
                px_bad += 1; len(bad_ex) < 5 and bad_ex.append([i, s, 'px', c, rb[s]['visible_px'][i]])
            if (b or None) != (tb or None) and not (c == 0 and rb[s]['visible_px'][i] == 0):
                box_bad += 1; len(bad_ex) < 5 and bad_ex.append([i, s, 'box', b, tb])
            uv = rb[s]['bumper_uv'][i]; am = rb[s]['box_amodal'][i]
            if uv is not None and am is not None:
                uv_n += 1; uv_out += not (am[0] - 2 <= uv[0] <= am[2] + 2 and am[1] - 2 <= uv[1] <= am[3] + 2)
    R.update(robot_frames=robot_frames, robot_frames_visible=int(vis_frames), px_mismatch=px_bad, box_mismatch=box_bad, odd_masks=extra, examples=bad_ex,
             bumper_point_checked=uv_n, bumper_point_outside_box=int(uv_out))
    # positions sanity: finite, on the field, speed against the steps of x,y
    fin = True; offfield = 0; worst_step = 0.0; sp_err = []
    for s in SLOTS:
        x = np.array(rb[s]['x'], float); y = np.array(rb[s]['y'], float); sp = np.array(rb[s]['speed'], float)
        fin &= bool(np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(sp).all())
        offfield += int(((x < -0.3) | (x > 16.84) | (y < -0.3) | (y > 8.37)).sum())
        st = np.hypot(np.diff(x), np.diff(y)) * P['fps']; worst_step = max(worst_step, float(st.max())); sp_err.append(float(np.median(np.abs(st - sp[1:]))))
    R.update(positions_finite=fin, positions_off_field=offfield, fastest_step_mps=round(worst_step, 2), speed_vs_step_median_err_mps=round(max(sp_err), 3))
    # C. launches
    L = S['launches']; f0 = P['first_source_frame']; bad_slot = bad_frame = far = 0; chk = 0; maxd = 0.0
    cnt = {'red': 0, 'blue': 0}; kinds = {}
    for l in L:
        kinds[l.get('kind')] = kinds.get(l.get('kind'), 0) + 1
        if l.get('human_player'): continue
        if l.get('slot') not in SLOTS: bad_slot += 1; continue
        i = l['launch_frame'] - f0
        if not (0 <= i < n): bad_frame += 1; continue
        if str(l.get('team')) != str(rb[l['slot']]['team']) or l.get('alliance') != rb[l['slot']]['alliance']: bad_slot += 1
        if l.get('launch_xy'):
            d = math.hypot(rb[l['slot']]['x'][i] - l['launch_xy'][0], rb[l['slot']]['y'][i] - l['launch_xy'][1]); chk += 1; maxd = max(maxd, d); far += d > 0.05
    al = S['scoring']['alliances']
    R.update(launches=len(L), launch_kinds=kinds, launch_bad_slot_or_team=bad_slot, launch_frame_outside_video=bad_frame, launch_position_checked=chk,
             launch_position_over_2in=far, launch_position_max_m=round(maxd, 3),
             counted={k: al[k].get('counted') for k in al}, bar_final_fuel=[S['bar']['red_fuel'][-1][1], S['bar']['blue_fuel'][-1][1]],
             bar_final_score=[S['bar']['red_score'][-1][1], S['bar']['blue_score'][-1][1]])
    # D. alliance camera masks, every 25th frame
    V = json.loads(z.read(top + sub + '/index.json')); vb = vn = 0; vex = []
    for i in range(0, n, 25):
        f = V['frames'][i]
        for view in ('view_red', 'view_blue'):
            if sub == 'views':
                name = top + f'views/{view}/' + f['file']; recs = {s: (f['robots'][s]['id'], f['robots'][s][view]['raw']) for s in SLOTS}
            else:
                name = top + sub + '/' + f[view]['file']; rr = f[view]['robots']
                rr = {r['slot']: r for r in rr} if isinstance(rr, list) else rr
                key = ('visible_px', 'box_visible')
                recs = {s: (rr[s]['id'], [rr[s][key[0]], rr[s][key[1]]]) for s in SLOTS}
            a = mask(z, name)
            for s, (idv, (tp, tbx)) in recs.items():
                c, b = stats(a, idv); vn += 1
                if c != tp or (b or None) != ([int(v) for v in tbx] if tbx else None):
                    vb += 1; len(vex) < 4 and vex.append([i, view, s, c, tp, b, tbx])
    R.update(view_robot_frames_checked=vn, view_mismatch=vb, view_examples=vex)
    # E. checksums of every file
    sums = [l.split(None, 1) for l in z.read(top + 'SHA256SUMS').decode().splitlines() if l.strip()]; sb = 0; sn = 0
    for h, p in sums:
        p = p.strip().lstrip('*'); p = p[2:] if p.startswith('./') else p
        if top + p not in names: sb += 1; continue
        hh = hashlib.sha256()
        with z.open(top + p) as fh:
            for blk in iter(lambda: fh.read(1 << 20), b''): hh.update(blk)
        sn += 1; sb += hh.hexdigest() != h
    R.update(checksum_files=sn, checksum_bad=sb, files_not_listed=len([x for x in names if not x.endswith('/')]) - sn - 1, seconds=round(time.time() - t0))
    out[m] = R; print(json.dumps(R), flush=True)

