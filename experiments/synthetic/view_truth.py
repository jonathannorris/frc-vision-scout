"""Export and check the two close cameras and the assembled Ontario broadcast.

Requires a view_ids render at full resolution, strict finish, then truth_check
with --labels. All masks describe shutter centres. Transparent shields pass
IDs. Any graphics pixel is excluded from the broadcast training map.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

import broadcast
import broadcast_marks
import ride_sim
import synth_camera as SC


def read(path):
    return json.loads(path.read_bytes())


def project(view, xyz):
    """Invert the actual Cycles radial polynomial. No approximation by the source fit."""
    lens = view['lens']
    width, height = lens['render_size']
    scale = width/lens['sensor_width_mm']
    coeff = -np.array(lens['fisheye_polynomial'])
    eye = np.asarray(view['matrix_world'])
    xyz = (np.asarray(xyz)-eye[:3,3]) @ eye[:3,:3]
    d = np.hypot(*xyz[:,:2].T)
    theta = np.arctan2(d,-xyz[:,2])
    radius = np.zeros_like(theta)
    used = theta <= lens['fisheye_fov_rad']/2
    t = theta[used]
    r = t / coeff[1]
    for _ in range(9):
        diff = np.polynomial.polynomial.polyval(r,coeff)-t
        r -= diff / np.polynomial.polynomial.polyval(r,np.polynomial.polynomial.polyder(coeff))
    assert np.allclose(np.polynomial.polynomial.polyval(r,coeff),t,atol=1e-8,rtol=0)
    radius[used] = r
    pixel = (radius*scale/np.maximum(d,1e-12))[:,None]*xyz[:,:2]
    pixel[:,1] *= -lens['pixel_aspect'][0]/lens['pixel_aspect'][1]
    pixel += (np.array([width,height])-1)*.5-lens['crop'][:2]
    return [uv.tolist() if valid else None for uv,valid in zip(pixel,used)]


def write_mask(path, mask):
    if not cv2.imwrite(str(path),mask,[cv2.IMWRITE_PNG_COMPRESSION,2]):
        raise OSError(path)
    decoded = cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
    if not np.array_equal(decoded,mask):
        raise ValueError(f'Mask did not round trip at {path}')
    return decoded


def stats(mask, code):
    active = cv2.compare(mask,code,cv2.CMP_EQ)
    n = cv2.countNonZero(active)
    if not n:
        return [0,None]
    x,y,w,h = cv2.boundingRect(active)
    return [n,[x,y,x+w,y+h]]


def check(job_dir, render, marks, out):
    rd = job_dir/render
    fd = rd/'final'
    job = read(job_dir/'job.json')
    info = read(fd/'truth.json')
    timing = read(rd/'timing.json')
    field = read(fd/'masks/index.json')
    assert not job.get('layout') and timing['view_scale']==1
    assert timing['view_ids']==['view_red_id','view_blue_id']
    if marks:
        _,job['bar_marks'] = broadcast_marks.load(marks,job)
    views = {v['name']:v for v in job['views']}
    bots = {b['slot']:b for b in job['robots']}
    assert len(bots)==6 and len(field['ids'])==6
    colors = {}
    for s,b in bots.items():
        k = b['id']
        assert field['ids'][str(k)]['slot']==s and field['ids'][str(k)]['team']==str(b['team'])
        colors[k] = np.uint8(job['id_colors']['robot_'+s][::-1])*255
    windows = {'field':dict(place=[0,0],size=[1920,540])}
    for name,v in views.items():
        assert v['lens']['crop'][2:]==v['size']
        assert np.allclose(SC.blender_matrix_world(v['fitted']),v['matrix_world'],rtol=0,atol=1e-9)
        windows[name] = dict(place=v['place'],size=v['size'])
    out.mkdir(exist_ok=False)
    for name in [*views,'broadcast']:
        (out/name).mkdir()
    meta = dict(match=job['match'],fps=job['fps'],ids=field['ids'],windows=windows,views=job['views'],
                background=0,frames=[],note='Coordinates start at the upper left. Boxes use exclusive right and '
                'bottom. uv projects the tilted bumper centre in camera pixels, null outside the fisheye cone. '
                'raw and shown each hold [pixels, box] in that window. Empty boxes are null. Add place for '
                'broadcast coordinates. Use field masks and the two view masks for raw, broadcast for shown. '
                'Graphics take precedence. Each mask is a byte image. Pose uses metres and radians.')
    if (job.get('overlay') or {}).get('bar_style') == 'large_top':
        meta['broadcast'] = dict(field_y0=0,bar='large_top',bar_swap=False,end_views=True)
    counts = Counter()
    last_state, overlay = None,None
    for j,(fr,ref,rec) in enumerate(zip(info['frames'],field['frames'],timing['frames'],strict=True)):
        i = rec['index']
        src = job['source_frames'][i]
        bf = job['blender_frames'][i]
        assert src==fr['source_frame']==ref['source_frame']
        assert bf==fr['blender_frame']==rec['blender_frame']==ref['blender_frame']
        assert i==ref['job_index']
        if info.get('video'):
            assert fr['video_frame']==j
        fn = f'robot_{i:05d}.png'
        assert fn==ref['file']
        rows = fr['robots']
        assert {q['slot'] for q in rows}==set(bots) and len(rows)==6
        row = dict(job_index=i,video_frame=fr.get('video_frame'),source_frame=src,blender_frame=bf,file=fn,robots={})
        centres = []
        for q in rows:
            slot = q['slot']
            assert str(q['team'])==str(bots[slot]['team'])
            pose = {k:q[k] for k in ('team','x','y','z','yaw','pitch','roll')}
            row['robots'][slot] = dict(pose,id=bots[slot]['id'])
            centres.append(ride_sim.rotation(q['yaw'],q['pitch'],q['roll']) @ [0,0,.1]+[q['x'],q['y'],q['z']])
        state = broadcast.state(job,src)
        if state!=last_state:
            overlay = np.ascontiguousarray(np.asarray(broadcast.bars(job,state))[:,:,3]!=0)
            last_state = state
        screen = np.zeros((1080,1920),np.uint8)
        for name,window in windows.items():
            x,y = window['place']
            w,h = window['size']
            if name=='field':
                mask = cv2.imread(str(fd/'masks'/fn),cv2.IMREAD_UNCHANGED)
                uv = [q['bumper_uv'] for q in rows]
            else:
                v = views[name]
                raw = cv2.imread(str(rd/f'{name}_id_{i:05d}.png'),cv2.IMREAD_COLOR)
                assert raw is not None and list(raw.shape[1::-1])==v['lens']['render_size']
                rgb = broadcast.view_picture(raw,v,1.)
                mask = np.zeros((h,w),np.uint8)
                # Raw colour management can dither one code point at a boundary.
                total = 0
                for k,c in colors.items():
                    active = cv2.inRange(rgb,cv2.subtract(c[:,None],1).ravel(),cv2.add(c[:,None],1).ravel())
                    num = cv2.countNonZero(active)
                    if num:
                        cv2.add(mask,k,dst=mask,mask=active)
                        total += num
                assert cv2.countNonZero(mask)==total
                # Every non-neutral pixel must be one of the six primaries.
                b,g,r = cv2.split(rgb)
                spread = cv2.max(b,cv2.max(g,r))-cv2.min(b,cv2.min(g,r))
                if not np.array_equal(cv2.compare(spread,2,cv2.CMP_GT),cv2.compare(mask,0,cv2.CMP_NE)):
                    raise ValueError(f'Invalid ID palette at {name} {i}')
                mask = write_mask(out/name/fn,mask)
                uv = project(v,centres)
            assert mask.shape==(h,w) and mask.dtype==np.uint8
            screen[y:y+h,x:x+w] = mask
            for q,p in zip(rows,uv,strict=True):
                s = q['slot']
                n,box = stats(mask,bots[s]['id'])
                if name=='field':
                    assert [n,box]==[q['visible_px'],q['box_visible']]
                row['robots'][s][name] = dict(uv=p,raw=[n,box])
                counts[name+'_raw_pixels']+=n
        screen[overlay] = 0
        screen = write_mask(out/'broadcast'/fn,screen)
        shown = 0
        for name,window in windows.items():
            x,y = window['place']
            w,h = window['size']
            for s,b in bots.items():
                r = row['robots'][s][name]
                n,box = stats(screen[y:y+h,x:x+w],b['id'])
                assert n<=r['raw'][0]
                if box:
                    a,c,d,g = r['raw'][1]
                    assert a<=box[0]<box[2]<=d and c<=box[1]<box[3]<=g
                r['shown'] = [n,box]
                shown += n
                counts[name+'_instances']+=1
                counts[name+'_visible']+=int(n>0)
                counts[name+'_shown_pixels']+=n
        assert cv2.countNonZero(screen)==shown
        meta['frames'].append(row)
        if j%500==499:
            print(j+1, 'three-view frames checked',flush=True)
    assert len(meta['frames'])>0
    (out/'index.json').write_text(json.dumps(meta,separators=(',',':'),allow_nan=False))
    (out/'counts.json').write_text(json.dumps(counts,indent=1))
    print(counts)


def archive(final, match, count):
    """Extra verified masks for an uncut Ontario replay."""
    meta = read(final/'views/index.json')
    field = read(final/'masks/index.json')
    assert meta['match']==match and meta['ids']==field['ids'] and len(meta['frames'])==count
    names = ['views/index.json','views/counts.json']
    for i,(row,base) in enumerate(zip(meta['frames'],field['frames'],strict=True)):
        assert all(base[k]==row[k] for k in ('job_index','video_frame','source_frame','blender_frame','file'))
        assert row['video_frame']==i and row['file']==f'robot_{i:05d}.png'
        for code,bot in field['ids'].items():
            q = row['robots'][bot['slot']]
            assert str(q['team'])==bot['team'] and int(code)==q['id']
        for view in ('view_red','view_blue','broadcast'):
            name = f'views/{view}/'+row['file']
            path = final/name
            if not path.is_file() or path.resolve()!=path or not path.stat().st_size:
                raise ValueError(f'Missing view labels at {name}')
            names.append(name)
    first = meta['frames'][0]['source_frame']
    guide = f"""
{match} has {count} frames at {meta['fps']} fps. Video frame i (zero-based)
corresponds to source frame {first} + i and Blender frame 1 + i.
broadcast.mp4 is 1920 by 1080. Field starts at (0,0) and is 1920 by 540.
The 955 by 535 red and blue views start at (0,545) and (965,545).
Use views/index.json for per-frame team, pose, projected centre, pixel
count and visible box in each window. Add the window origin to convert
bounds to broadcast pixels. All boxes are half open, null if hidden.
Use the matching robot_XXXXX.png file in the following directories.
  masks/            field before graphics, aligned to frames.mp4
  views/view_red/   red camera before graphics
  views/view_blue/  blue camera before graphics
  views/broadcast/  broadcast including occlusion by any TV graphics
The three window entries in each robot use raw for the first three sets,
shown for the broadcast. Both are [pixel count, window-local box].
IDs use the same byte values everywhere. Loose fuel is background.
These are labels for the simulation. They do not label recorded footage.
"""
    if meta.get('broadcast',{}).get('bar') == 'large_top':
        guide += ("The score bar covers rows 0 through 143 in broadcast.mp4. "
                  "The two lower views are clear. Use the broadcast settings in "
                  "views/index.json with the pipeline's layout.spec_from. "
                  "The masks are in native pixels before any normalisation.\n")
    return names,guide


if __name__=='__main__':
    cv2.setNumThreads(1)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--job',type=Path,required=True)
    ap.add_argument('--render',required=True)
    ap.add_argument('--bar-marks',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    args = ap.parse_args()
    check(args.job,args.render,args.bar_marks,args.out)
