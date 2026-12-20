"""Sample a finished synthetic field movie at the matcher's crop cadence.

Run after truth_check.py --labels FINAL/masks. Each requested sample
is one ffmpeg seek. Use the encoded field movie so the input contains
the encoder's blur and noise. No tracker, torch or weights required.

Use visible ground-truth boxes in place of detections. These do not
reproduce detector mistakes. Keep the neighbours in the JPEG. The paired
PNG is a label map, never an input to the recognizer. The label, job
frame number, source index, mask transform and nearby teams live in
index.json. Do not split views from the same match across train and test.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from realism_refs import caption, grid


def probe(path, count, fps, size):
    """Read the MP4 stream header only. Never walk the packets or frames."""
    command = ['ffprobe','-v','error','-select_streams','v:0','-show_entries',
               'stream=codec_name,pix_fmt,width,height,avg_frame_rate,nb_frames,start_time,duration',
               '-of','json',str(path)]
    stream, = json.loads(subprocess.check_output(command))['streams']
    if ((stream['width'],stream['height']) != size or int(stream['nb_frames']) != count
            or float(Fraction(stream['avg_frame_rate'])) != fps
            or abs(float(stream['start_time'])) > 1.e-6
            or abs(float(stream['duration']) * fps - count) > .01):
        raise ValueError((path,stream))
    return stream


def frame(path, index, fps):
    # Leave ten microseconds for demuxer rounding at nonintegral times.
    cmd = ['ffmpeg','-nostdin','-loglevel','error','-threads','2','-ss',f'{max(0.,index/fps-.00001):.9f}',
           '-i',str(path),'-map','0:v:0','-frames:v','1','-an','-c:v','bmp','-pix_fmt','bgr24',
           '-f','image2pipe','pipe:1']
    data = subprocess.check_output(cmd)
    if data:
        out = cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
        if out is not None:
            return out
    raise OSError(f'Bad seek: {path} at {index}')


def window(b):
    # identity_match_model.square, cut: 192 on disk, 196 at model input.
    x0,y0,x1,y1 = b
    side = max(90,1.8 * max(x1-x0,y1-y0))
    return (round((x0+x1-side)/2),round((y0+y1-side)/2),round(side))


def cut(image, rect, labels=False):
    left,top,n = rect
    h,w = image.shape[:2]
    x,y = max(0,left),max(0,top)
    x1,y1 = min(w,left+n),min(h,top+n)
    result = np.full((n,n)+image.shape[2:],0 if labels else 110,np.uint8)
    result[y-top:y1-top,x-left:x1-left] = image[y:y1,x:x1]
    interp = cv2.INTER_NEAREST_EXACT if labels else (cv2.INTER_AREA if n>192 else cv2.INTER_CUBIC)
    return cv2.resize(result,(192,192),interpolation=interp)


def export(final,out,rate,sheet=None):
    truth = json.loads((final/'truth.json').read_bytes())
    maps = json.loads((final/'masks'/'index.json').read_bytes())
    fps = truth['fps']
    if not (0 < rate <= min(5.,fps/2)):
        raise ValueError('Choose a sparse rate in (0, 5] per second')
    movie = final/truth['video']['field']
    stream = probe(movie,len(truth['frames']),fps,(1920,540))
    if (truth['match'] != maps['match'] or len(maps['frames']) != len(truth['frames'])
            or (maps['width'],maps['height']) != (1920,540)):
        raise ValueError('Mask and truth datasets differ')
    code = {p['slot']:int(i) for i,p in maps['ids'].items()}
    out.mkdir(parents=True,exist_ok=False)
    period = int(round(fps/rate))
    counts,skips,rows = Counter(),Counter(),[]
    # Pick one representative for each team and action, without changing
    # eligibility. Keep even tiny, blocked examples in the export.
    preview = {}
    for j in range(0,len(truth['frames']),period):
        t,m = truth['frames'][j],maps['frames'][j]
        if t['video_frame']!=j or any(t[k]!=m[k] for k in ('source_frame','video_frame','job_index','blender_frame')):
            raise ValueError(f'Mask index mismatch at {j}')
        pic = frame(movie,j,fps)
        lab = cv2.imread(str(final/'masks'/m['file']),cv2.IMREAD_UNCHANGED)
        if lab is None or lab.shape != (540,1920) or pic.shape != (540,1920,3):
            raise ValueError(j)
        for robot in t['robots']:
            b = robot['box_visible']
            team = str(robot['team'])
            slot = robot['slot']
            ident = code[slot]
            if (maps['ids'][str(ident)]['team']!=team or
                    np.count_nonzero(lab==ident)!=robot['visible_px']):
                raise ValueError(f'Mask and label disagree at {j} for {slot}')
            if not b:
                skips['hidden']+=1
                continue
            if max(b[2]-b[0],b[3]-b[1])<8:
                skips['small']+=1
                continue
            rect = window(b)
            crop = cut(pic,rect)
            mask = cut(lab,rect,True)
            counts[team]+=1
            stem = Path(f'{j//600:03d}')/f'{j:06d}_{slot}'
            (out/stem).parent.mkdir(exist_ok=True)
            jpg = (out/stem).with_suffix('.jpg')
            png = (out/stem).with_suffix('.png')
            if not (cv2.imwrite(str(jpg),crop,[cv2.IMWRITE_JPEG_QUALITY,92]) and
                    cv2.imwrite(str(png),mask,[cv2.IMWRITE_PNG_COMPRESSION,2])):
                raise OSError(out/stem)
            decoded = cv2.imread(str(jpg))
            if (decoded is None or decoded.shape != crop.shape or
                    not np.array_equal(cv2.imread(str(png),cv2.IMREAD_UNCHANGED),mask)):
                raise OSError(f'Check paired export {stem}')
            px = np.bincount(mask.ravel(),minlength=max(code.values())+1)
            other = int(px[1:].sum()-px[ident])
            row = dict(file=str(stem.with_suffix('.jpg')),mask=str(stem.with_suffix('.png')),
                       video_frame=j,source_frame=t['source_frame'],job_index=t['job_index'],slot=slot,
                       team=team,alliance=robot['alliance'],id=ident,visible_box=b,
                       amodal_box=robot['box_amodal'],visible_px=robot['visible_px'],square=rect,
                       crop_target_px=int(px[ident]),crop_other_px=other,
                       held=robot['held_fuel'],speed_ft_s=round(robot['speed']/.3048,3))
            rows.append(row)
            if sheet:
                fraction = px[ident]/mask.size
                criteria = (fraction*min(1.,row['visible_px']/3400),
                            fraction*min(1.,row['speed_ft_s']/12),
                            fraction*min(1.,other/3000))
                for k,score in enumerate(criteria):
                    choices = preview.setdefault((slot,k),[])
                    choices.append((score,row,decoded,mask))
                    choices.sort(key=lambda x:-x[0])
                    del choices[3:]
        if j and j%(period*50)==0:
            print('Video frame',j,'saved',len(rows),'crops',flush=True)
    pack = dict(match=truth['match'],simulated=True,movie=movie.name,video=stream,
                masks=maps['ids'],rate_per_second=fps/period,step=period,
                counts=dict(counts),skips=dict(skips),
                note='Ground truth, no detector. Use JPEG only for appearance. PNG labels include neighbours. '
                     'square is [left,top,side] in the 1920 by 540 video before resizing to 192. '
                     'Boxes are [left,top,right,bottom], right and bottom exclusive for visible boxes. '
                     'Crop pixel counts are after resizing. Cases with little target may be unsuitable for training.',
                crops=rows)
    (out/'index.json').write_text(json.dumps(pack,indent=1,allow_nan=False))
    print('Crops',len(rows),dict(counts),'skipped',dict(skips))
    if sheet:
        tiles = []
        for s in code:
            used = set()
            for k in range(3):
                if (s,k) not in preview:
                    continue
                choices = preview[s,k]
                _,r,t,m = next((item for item in choices if item[1]['video_frame'] not in used),choices[0])
                used.add(r['video_frame'])
                view = t.copy()
                view[m==0] //= 4
                view[(m>0)&(m!=r['id'])] = (93,67,191)
                edge = cv2.morphologyEx((m==r['id']).astype(np.uint8),cv2.MORPH_GRADIENT,
                                       np.ones((3,3),np.uint8))
                view[edge>0] = (90,230,186)
                label = f"{r['team']}   video {r['video_frame']}    {r['speed_ft_s']:.1f} ft/s    {r['held']} held"
                tiles.append(caption(np.hstack((t,view)),label))
        if not cv2.imwrite(str(sheet),grid(tiles,3,6),[cv2.IMWRITE_JPEG_QUALITY,96]):
            raise OSError(sheet)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--final',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--rate',type=float,default=2.)
    ap.add_argument('--sheet',type=Path,help='optional summary with label edges, by size, speed and crowding')
    args=ap.parse_args()
    cv2.setNumThreads(1)
    export(args.final,args.out,args.rate,args.sheet)
