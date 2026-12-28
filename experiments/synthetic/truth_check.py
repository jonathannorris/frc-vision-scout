"""Independent verification of finished primary-view truth and raw label rasters.

Walk the records, never a directory listing. Test identity, drive pose,
projected centre, animated joints, fuel counts, label values, pixel
extents and ordering for sparse frames and for sequences. A visible box
uses an exclusive right/bottom edge. An amodal box describes points, so
allow for a half-pixel and the nearest sample when comparing raster edges.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

import ride_sim
import synth_camera as SC


def check(job_dir,rd,fd,out,indices=None,labels=None):
    meta=json.loads((fd/'truth.json').read_bytes())
    job=json.loads((job_dir/'job.json').read_bytes())
    camera=meta['camera']
    screen=job['camera'].get('screen')
    width,height=(screen['size'] if screen else [1920,540])
    y0=screen['window_y0'] if screen else 0
    info=meta['render']
    timing=info['timing']
    raster=info.get('registration')
    assert raster and timing['lens']=='pinhole'
    assert job['camera']['fitted']==camera and meta['match']==job['match']
    assert np.allclose(SC.blender_matrix_world(camera),job['camera']['matrix_world'],rtol=0,atol=1e-9)
    p=job['camera']['pinhole']
    w,h=raster['raster_px']
    left,top,right,bottom=raster['border_px'] or (0,0,w,h)
    plan=SC.PinholePlan(p['width'],p['height'],p['f_px'],p['supersample'])
    ranges=job['camera'].get('source_ranges') or []
    yy,xx=np.indices((540,1920))
    pixels=np.c_[xx.ravel(),yy.ravel()]

    def raw_pixels(aim):
        # Independently project field-window pixel rays onto the raw raster,
        # without using finish's prepared warp maps or label threshold.
        rays=SC.cam_rays(aim,pixels)
        if aim is not camera:                             # a turned camera, seen through the one that was drawn
            rays=rays@SC.rodrigues(aim['rvec'])@SC.rodrigues(camera['rvec']).T
            rays=rays/rays[:,2:3]
        uv=(rays[:,:2]*(p['f_px']*w/p['width'])+
            np.array([(w-1)*.5-left,(h-1)*.5-top])).reshape(540,1920,2)
        if aim is camera:
            mx,my=SC.warp_maps(screen['fitted'] if screen else camera,plan,out_size=(width,height))
        else:
            import timed_field
            mx,my=timed_field.maps(plan,screen,aim)
        mx,my=SC.raster_maps(mx,my,plan,(w,h),raster['border_px'])
        mx,my=mx[y0:y0+540],my[y0:y0+540]
        drift=float(max(abs(mx-uv[:,:,0]).max(),abs(my-uv[:,:,1]).max()))
        assert drift < .001
        # Reproduce the float32 tie behaviour of INTER_NEAREST exactly on
        # those few coordinates within one ULP of a half-integer.
        X,Y=np.rint(mx).astype(int),np.rint(my).astype(int)
        assert min(X.min(),Y.min())>=0 and X.max()<right-left and Y.max()<bottom-top
        return X,Y,drift

    X,Y,drift=raw_pixels(camera)
    aims={}                                               # a camera that turns: one table for each of its intervals
    bots={q['slot']:q for q in job['robots']}
    if labels:
        legend={q['id']:dict(slot=q['slot'],team=str(q['team']),alliance=q['alliance']) for q in bots.values()}
        if len(legend)!=len(bots) or not (1<=min(legend)<=max(legend)<256):
            raise ValueError('Need distinct nonzero byte IDs')
        labels.mkdir(exist_ok=False)
        maps=[]
    keys={k:{r[0]:r[1:] for r in rows} for k,rows in job['keys'].items() if k.startswith('robot_')}
    source = job['source_frames']
    check_speed = bool(meta.get('competition')) and len(source) > 1 and np.all(np.diff(source) == 1)
    ticks={row['blender_frame']:row['index'] for row in timing['frames']}
    codes={name:np.rint(np.array(color[::-1])*255).astype(np.uint8) for name,color in job['id_colors'].items()}
    counts=Counter()
    worst=0.
    limits={}
    for j,row in enumerate(meta['frames']):
        bf=row['blender_frame']
        i=ticks[bf]
        assert job['blender_frames'][i]==bf and job['source_frames'][i]==row['source_frame']
        if meta.get('video'):
            assert row['video_frame']==j
            assert (row['file'] is not None)==meta['video']['field_pngs']
        if row['file'] is not None:
            assert row['file']==f'field_{i:05d}.png' and (fd/row['file']).is_file()
        if indices is not None and i not in indices:
            continue
        assert row.get('job_index',i)==i
        m=cv2.imread(str(rd/f'id_{i:05d}.png'))
        if m is None or m.shape!=(bottom-top,right-left,3):
            raise ValueError(f'Unexpected ID size at {i}')
        # Exact flat-code look-up on a field ray. No image filter.
        aim=camera
        for q,span in enumerate(ranges):
            if span['first']<=row['source_frame']<span['end']:
                aim=span['camera']
                if q not in aims:
                    aims.clear()
                    aims[q]=raw_pixels(aim)
                X,Y,shift=aims[q]
                drift=max(drift,shift)
                break
        else:
            if aims:
                aims.clear()
                X,Y,_=raw_pixels(camera)
        label=m[Y,X]
        if labels:
            robot_map=np.zeros(label.shape[:2],np.uint8)
            expected_pixels=0
        counts['frames']+=1
        assert {q['slot'] for q in row['robots']}==set(bots)
        for robot in row['robots']:
            s=robot['slot']
            bot=bots[s]
            assert str(robot['team'])==str(meta['teams'][s])==str(bot['team'])
            assert robot['alliance']==bot['alliance']
            assert np.allclose(keys[bot['name']][bf],[robot[k] for k in ['x','y','z','yaw']]+
                               [-robot['pitch'],robot['roll']],rtol=0,atol=1e-8)
            if check_speed:
                start, end = max(i-1, 0), min(i+1, len(source)-1)
                xy = [keys[bot['name']][job['blender_frames'][t]][:2] for t in (start, end)]
                speed = np.linalg.norm(np.subtract(*xy)) * job['fps'] / (end-start)
                if abs(speed-robot['speed']) > 1e-8:
                    raise ValueError(f'Speed does not follow the keyed positions at {i} for {s}')
                counts['checked_speeds'] += 1
            if 'load' in bot:
                assert robot['held_fuel']==bot['load'][i]
                if 'tray_load' in bot:
                    lanes = [p['outlet'] for p in bot['parts'] if i in p.get('feed_at', ())]
                    assert sorted(robot['feeding']) == sorted(lanes)
                    assert robot['tray_fuel'] == bot['tray_load'][i] == bot['load'][i] - len(lanes)
                    counts['feeding_balls'] += len(lanes)
                for joint in bot['joints']:
                    k=joint['name']
                    expected=robot['joint_xyz'][k]+[robot['joint_yaw'][k]]
                    if k in robot.get('joint_pitch',{}):
                        expected.append(-robot['joint_pitch'][k])
                    assert keys[bot['name']+'_'+k][bf]==expected
            xyz=np.array([robot['x'],robot['y'],robot['z']])
            R=ride_sim.rotation(robot['yaw'],robot['pitch'],robot['roll'])
            centre=SC.project(aim,[xyz+.10*R[:,2]])[0]
            assert np.linalg.norm(centre-robot['bumper_uv'])<.0001
            code=tuple(map(int,codes[bot['name']]))
            # one level either way: some cards round a flat 255 to 254 in a few pixels
            active=cv2.inRange(label,tuple(max(v-1,0) for v in code),tuple(min(v+1,255) for v in code))
            found=cv2.countNonZero(active)
            if found!=robot['visible_px']:
                raise ValueError(f"Wrong count on {i} {s}, found {found}, expected {robot['visible_px']}")
            counts['robots']+=1
            if not found:
                assert robot['box_visible'] is None
                counts['fully_hidden']+=1
                continue
            if labels:
                cv2.add(robot_map,int(bot['id']),dst=robot_map,mask=active)
                expected_pixels+=found
            x,y,dx,dy=cv2.boundingRect(active)
            assert [x,y,x+dx,y+dy]==robot['box_visible']
            a,b,c,d=robot['box_amodal']
            outside=max(0.,a-x,b-y,x+dx-1-c,y+dy-1-d)
            worst=max(worst,outside)
            if outside>1.6:
                limits.setdefault(s,[]).append([i,round(outside,3)])
            counts['robot_pixels']+=found
            counts['visible_'+s]+=1
        if labels:
            assert cv2.countNonZero(robot_map)==expected_pixels
            name=f'robot_{i:05d}.png'
            if not cv2.imwrite(str(labels/name),robot_map,[cv2.IMWRITE_PNG_COMPRESSION,1]):
                raise OSError(labels/name)
            if not np.array_equal(cv2.imread(str(labels/name),cv2.IMREAD_UNCHANGED),robot_map):
                raise ValueError(f'ID export did not round trip at {i}')
            maps.append(dict(file=name,job_index=i,source_frame=row['source_frame'],
                             video_frame=row.get('video_frame'),blender_frame=bf))
        if counts['frames']%250==0:
            print('Verified',counts['frames'],'frames',flush=True)
    if indices is not None:
        assert counts['frames']==len(indices)
    assert counts['frames']>0
    record=dict(match=job['match'],job=job_dir.name,render=rd.name,folder=fd.name,counts=dict(counts),
                ray_delta_px=drift,outside_max_px=worst,outside_1p6_px=limits)
    out.write_text(json.dumps(record,indent=1))
    print(counts, 'worst ray delta',round(drift,6),'greatest overshoot',round(worst,4))
    if limits:
        raise ValueError('ID outside projected box, see '+str(out))
    if labels:
        index=dict(match=job['match'],view='field',width=1920,height=540,ids=legend,
                   background=0,frames=maps,
                   note='Visible robot surfaces at shutter centre. Includes held fuel. '
                        'Loose balls, field and people are zero. Clear panels transmit IDs. '
                        'Aligned to the field video, before any broadcast artwork.')
        (labels/'index.json').write_text(json.dumps(index,indent=1))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--job',type=Path,required=True)
    ap.add_argument('--render',required=True)
    ap.add_argument('--final',default='final')
    ap.add_argument('--indices')
    ap.add_argument('--labels',type=Path,help='export verified single-channel field robot IDs in a new folder')
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    cv2.setNumThreads(1)
    rd=a.job/a.render
    check(a.job,rd,rd/a.final,a.out,set(map(int,a.indices.split(','))) if a.indices else None,a.labels)
