"""Export the two panoramic robot passes, registered to the finished broadcast.

Run after truth_check.py --labels. IDs use the same legend as the clean field
movie. Suppress graphics using the compositor's actual alpha. Check that rays
through each visible pixel pass the corresponding robot in world space.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

import broadcast
import ride_sim
import synth_camera


def optics(view):
    lens = view['lens']
    width,height = lens['render_size']
    x,y,w,h = lens['crop']
    assert [w,h] == view['size']
    transform = np.asarray(view['matrix_world'])
    assert np.allclose(transform,synth_camera.blender_matrix_world(view['fitted']),atol=1e-8)
    eye = transform[:3,3]
    axes = transform[:3,:3] * [1,-1,-1]
    cy,cx = height/2-y-.5,width/2-x-.5
    mm = lens['sensor_width_mm']/width
    aspect = lens['pixel_aspect'][1]/lens['pixel_aspect'][0]
    v,u = np.indices((h,w),float)
    u,v = u-cx,(v-cy)*aspect
    r = np.hypot(u,v)
    poly = -np.array(lens['fisheye_polynomial'])
    angle = np.polynomial.polynomial.polyval(mm*r,poly)
    sine = np.sin(angle)/np.maximum(r,1.e-12)
    rays = np.dstack((sine*u,sine*v,np.cos(angle))) @ axes.T
    radius = np.linspace(0,r.max()+1,16384)
    theta = np.polynomial.polynomial.polyval(mm*radius,poly)
    if np.any(np.diff(theta)<=0):
        raise ValueError('Non-monotone end lens')

    def centre(xyz):
        a,b,c = (xyz-eye) @ axes
        rho = np.hypot(a,b)
        angle = np.arctan2(rho,c)
        if angle > min(theta[-1],lens['fisheye_fov_rad']/2):
            return None
        scale = np.interp(angle,theta,radius)/max(rho,1e-12)
        return [cx+a*scale,cy+b*scale/aspect]
    return rays,eye,centre


def visible_bounds(active):
    n = cv2.countNonZero(active)
    if not n:
        return 0,None
    x,y,w,h = cv2.boundingRect(active)
    return n,[x,y,x+w,y+h]


def verify_rays(ray,eye,q,centre):
    # A rotated envelope includes the full bumper, scoop travel and staged
    # fuel. Test every labelled pixel, including fragments at the edges.
    rotation = ride_sim.rotation(q['yaw'],q['pitch'],q['roll'])
    origin = (eye-centre) @ rotation
    local = ray @ rotation
    local = np.where(np.abs(local)<1e-12,1e-12,local)
    extent = q['outer']/2+.054
    reach = max([0.]+[p[0] for p in q.get('joint_xyz',{}).values()])
    near = (np.array([-extent,-extent,-.05])-origin)/local
    far = (np.array([extent+reach+.08,extent,q['top']+.05])-origin)/local
    a,b = np.minimum(near,far).max(axis=1),np.maximum(near,far).min(axis=1)
    return int(np.count_nonzero(np.maximum(a,0.)>b))


def export(job_dir,render,final,marks=None):
    cv2.setNumThreads(1)
    rd = job_dir/render
    fd = rd/final
    job = json.loads((job_dir/'job.json').read_bytes())
    truth = json.loads((fd/'truth.json').read_bytes())
    labels = json.loads((fd/'masks/index.json').read_bytes())
    clock = json.loads((rd/'timing.json').read_bytes())
    assert clock['view_scale']==1 and clock['view_ids']==['id_view_red','id_view_blue']
    assert len(job['views'])==2 and not job.get('layout')
    assert job['match']==truth['match']==labels['match']
    bots = {b['slot']:b for b in job['robots']}
    if marks:
        import broadcast_marks
        _,job['bar_marks'] = broadcast_marks.load(marks,job)
    stats = Counter()
    out = fd/'ends'
    out.mkdir(exist_ok=True)
    maps = {v['name']:optics(v) for v in job['views']}
    ids = labels['ids']
    colors = {s:tuple(round(255*v) for v in job['id_colors'][b['name']][::-1]) for s,b in bots.items()}
    assert len(set(colors.values()))==len(ids)==6
    valid = np.zeros(256,np.uint8)
    valid[[0,127,128,255]] = 1
    entries = []
    for tick,frame,item in zip(clock['frames'],truth['frames'],labels['frames'],strict=True):
        i = tick['index']
        bf = job['blender_frames'][i]
        source = job['source_frames'][i]
        assert bf==tick['blender_frame']==frame['blender_frame']==item['blender_frame']
        assert i==item['job_index']==frame['job_index'] and source==item['source_frame']==frame['source_frame']
        overlay = broadcast.bars(job,broadcast.state(job,source)).getchannel('A')
        field = cv2.imread(str(fd/'masks'/item['file']),cv2.IMREAD_UNCHANGED)
        assert field.shape==(540,1920) and not field[15:68,398:1523].any()
        entry = {k:item[k] for k in ('job_index','source_frame','blender_frame','video_frame')}
        for v in job['views']:
            name = v['name']
            rays,eye,project = maps[name]
            raw = cv2.imread(str(rd/f'id_{name}_{i:05d}.png'))
            assert raw is not None and raw.shape[:2]==tuple(v['lens']['render_size'][::-1])
            img = broadcast.view_picture(raw,v,1.)
            if not cv2.LUT(img,valid).all():
                raise ValueError(f'Unexpected non-flat ID at {i} {name}')
            x,y = v['place']
            w,h = v['size']
            cover = np.asarray(overlay.crop((x,y,x+w,y+h)))!=0
            result = np.zeros((h,w),np.uint8)
            robots = []
            assert len(frame['robots'])==6
            for q in frame['robots']:
                s = q['slot']
                code = bots[s]['id']
                assert str(q['team'])==ids[str(code)]['team'] and s==ids[str(code)]['slot']
                bgr = colors[s]
                active = cv2.inRange(img,bgr,bgr)
                n,box = visible_bounds(active)
                xyz = np.array([q['x'],q['y'],q['z']])
                uv = project(xyz+.10*ride_sim.rotation(q['yaw'],q['pitch'],q['roll'])[:,2])
                if n:
                    x0,y0,x1,y1 = box
                    pts = rays[y0:y1,x0:x1][active[y0:y1,x0:x1]!=0]
                    bad = verify_rays(pts,eye,q,xyz)
                    if bad:
                        raise ValueError(f'{bad} rays miss the envelope at {i} {name} {s}')
                    stats['rays'] += n
                active[cover] = 0
                count,bounds = visible_bounds(active)
                if count:
                    result[active!=0] = code
                else:
                    stats[name+'_hidden'] += 1
                stats[name+'_visible_px'] += count
                stats['bar_occluded_px'] += n-count
                robots.append(dict(slot=s,team=str(q['team']),id=code,xyz=xyz.tolist(),bumper_uv=uv,
                                   visible_px=count,box_visible=bounds,pre_bar_px=n,pre_bar_box=box))
            fn = f'{name}_{i:05d}.png'
            assert cv2.imwrite(str(out/fn),result,[cv2.IMWRITE_PNG_COMPRESSION,5])
            saved = cv2.imread(str(out/fn),cv2.IMREAD_UNCHANGED)
            assert np.array_equal(saved,result) and not saved[cover].any()
            for q in robots:
                assert visible_bounds(cv2.compare(saved,q['id'],cv2.CMP_EQ))==(q['visible_px'],q['box_visible'])
            entry[name]=dict(file=fn,robots=robots)
            stats['poses'] += len(robots)
        entries.append(entry)
        if len(entries)%500==0:
            print(len(entries),stats,flush=True)
    assert stats['rays']>0 and all(stats[v['name']+'_visible_px'] for v in job['views'])
    data = dict(match=job['match'],fps=job['fps'],ids=ids,views=job['views'],counts=stats,frames=entries,
                note='Window-local pixels after graphics, exclusive right and bottom, zero background. '
                     'Add place for broadcast coordinates. xyz is the chassis origin in field metres. '
                     'bumper_uv projects its centre 0.10 m above the base through the Cycles lens. '
                     'A null centre lies beyond the lens. A null box has no visible robot pixels. '
                     'pre_bar_box and pre_bar_px describe the underlying camera before graphics.')
    (out/'index.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False))
    print(stats)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--render',required=True)
    parser.add_argument('--final',default='final')
    parser.add_argument('--bar-marks',type=Path)
    args=parser.parse_args()
    export(args.job,args.render,args.final,args.bar_marks)
