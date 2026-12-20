"""Compare matched new OptiX ranges. No real imagery or folder scans needed.

The reference must be a complete range from vast/realism_pull.py. The
other ranges must have the same field camera and frame indices. Account
for the actual top-left origin when one render uses a border. Compare all
ID pixels in the common area. Count labels outside it separately.
A change of end-camera scale requires the same saved job.
Only in that case, compare those two views on the broadcast raster with
the crop and interpolation used in finish.py, before colour correction.
For timings, worker seconds need not add up to elapsed seconds.
"""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np


PASSES = ('beauty','id','view_red','view_blue')


def read(file):
    return json.loads(file.read_bytes())


def team_pixels(bgr):
    """The six RGB/CMY codes with the same L1 threshold as finish.robot_mask."""
    ones = (bgr > 127).sum(axis=-1)
    distance = np.minimum(bgr, 255-bgr).sum(axis=-1)
    return (ones > 0) & (ones < 3) & (distance < 120)


def summary(root):
    rec = read(root/'timing.json')
    p = rec['benchmark']
    assert p['device']['backend']=='OPTIX' and p['device']['render']=='GPU'
    parts = [read(root/f'part{k}.json') for k in range(p['parts'])]
    return dict(tag=rec['tag'], **p,
                opening=[q['scene_build_s'] for q in parts],
                sequence=[q['sequence'] for q in parts],
                cycles=rec.get('cycles_settings'), decorative=len(rec.get('unsampled',[])),
                size=rec.get('resolution'),scale=rec['scale'],view_scale=rec['view_scale'],
                crop=rec.get('border_px'),ray_plan=rec.get('ray_plan'),notes=rec['notes'])


def field_maps(root, item):
    """Compare different field sensors on the fitted screen, before finishing."""
    import render_camera as RC
    import synth_camera as SC
    camera = read(root.parent/'job.json')['camera']
    screen = camera.get('screen',camera)
    cam, size = screen['fitted'],screen.get('size',(SC.OUT_W,SC.OUT_H))
    plan = SC.PinholePlan(**{k:camera['pinhole'][k] for k in ('width','height','f_px','supersample')})
    raster = tuple(int(round(v*item['scale'],6)) for v in (plan.width,plan.height))
    mask = SC.raster_maps(*SC.warp_maps(cam,plan,out_size=size),plan,raster,item['crop'])
    beauty = RC.maps(cam,size,item['ray_plan']['beauty']) if item['ray_plan'] else mask
    return beauty,mask


def pair(ref,trial,idx,name,views=None):
    paths = [d/f'{name}_{idx:05d}.png' for d in (ref,trial)]
    pictures = [cv2.imread(str(p),cv2.IMREAD_COLOR) for p in paths]
    if any(p is None for p in pictures):
        raise ValueError(paths)
    if views and name.startswith('view_'):
        from broadcast import view_picture
        return [view_picture(im,by_name[name],scale) for im,(by_name,scale) in zip(pictures,views)]
    if name.startswith('view_') and pictures[0].shape!=pictures[1].shape:
        raise ValueError('Incompatible view sizes')
    return pictures


def aligned(a,b,crop_a,crop_b):
    def window(im,box):
        h,w=im.shape[:2]
        if not box:
            return 0,0,w,h
        x,y,u,v=box
        assert (u-x,v-y)==(w,h)
        return box
    c,d = window(a,crop_a),window(b,crop_b)
    x,y,u,v = [f(i,j) for i,j,f in zip(c,d,(max,max,min,min))]
    arrays = [q[y-r[1]:v-r[1],x-r[0]:u-r[0]] for r,q in ((c,a),(d,b))]
    assert arrays[0].shape==arrays[1].shape and arrays[0].size
    return arrays,(x,y)


def omitted_labels(raw, crop, origin, shape):
    """Count the strip discarded by a crop, including any off-screen robots."""
    x, y = origin
    if crop:
        x -= crop[0]
        y -= crop[1]
    h, w = shape[:2]
    outside = cv2.inRange(raw, (0,0,0), (0,0,0)) == 0
    outside[y:y+h, x:x+w] = False
    colours = raw[outside]
    return dict(pixels=outside.size-h*w, nonblack=len(colours),
                white=int(np.all(colours == 255, axis=1).sum()),
                robot_pixels=int(team_pixels(colours).sum()))


def label(pic, title):
    image=cv2.copyMakeBorder(pic,26,0,0,0,cv2.BORDER_CONSTANT,value=(26,21,20))
    cv2.putText(image,title,(10,18),cv2.FONT_HERSHEY_SIMPLEX,.5,(240,244,246),1,cv2.LINE_AA)
    return image


def study(ref,trial,index,rows,items,path,views=None):
    tiles=[]
    for name,desc,x,y,w,h in rows:
        a,b=pair(ref,trial,index,name,views)
        shades = [it['crop'] if name in ('beauty','id') else None for it in items]
        (a,b),(dx,dy)=aligned(a,b,*shades)
        imgs=[q[y-dy:y-dy+h,x-dx:x-dx+w] for q in (a,b)]
        assert all(im.shape[:2]==(h,w) for im in imgs)
        diff=cv2.absdiff(*imgs)
        titles=[item['tag']+'   '+desc for item in items]
        titles.append(f'x6 change    avg {diff.mean():.2f}    max {diff.max()}')
        imgs.append(cv2.convertScaleAbs(diff,alpha=6.))
        tiles.append(np.hstack([label(cv2.resize(p,(456,214),interpolation=cv2.INTER_NEAREST),t)
                                for p,t in zip(imgs,titles)]))
    image=label(np.vstack(tiles),f'Same frame {index}  |  Reference  /  test  /  absolute change magnified six times')
    if not cv2.imwrite(str(path),image,[cv2.IMWRITE_JPEG_QUALITY,98]):
        raise OSError(path)


def compare(dirs,out,tag,step=1,probe=None):
    items = [summary(d) for d in dirs]
    sensors = None
    if any(q['ray_plan'] for q in items):
        if probe:
            raise ValueError('Raw probe boxes are not shared across different field sensors')
        sensors = [field_maps(d,q) for d,q in zip(dirs,items)]
    views = None
    if items[0]['view_scale'] != items[1]['view_scale']:
        if dirs[0].resolve().parent != dirs[1].resolve().parent:
            raise ValueError('Compare different camera scales only on the same job')
        by_name = {v['name']:v for v in read(dirs[0].parent/'job.json')['views']}
        views = [(by_name,item['view_scale']) for item in items]
    seq = [read(d/'timing.json')['frames'] for d in dirs]
    keys = [[(f['index'],f['blender_frame']) for f in rows] for rows in seq]
    if keys[0] != keys[1]:
        raise ValueError('Inconsistent frame numbers')
    indices = [i for i,b in keys[0]]
    store = [read(d/'checksums.json') for d in dirs]
    counts = {}
    for kind in PASSES:
        cropped = kind in ('beauty','id')
        boxes = [s['crop'] if cropped else None for s in items]
        checked = indices if kind=='id' else indices[::step]
        changed,byte_equal,peak,nonzero,over10,biggest,channels,total,diff2 = 0,0,0,0,0,0,0,0,0
        robot_count=robot_shift=0
        omitted = {}
        gradient=np.zeros(2)
        for index in checked:
            fn=f'{kind}_{index:05d}.png'
            if store[0][fn]==store[1][fn] and boxes[0]==boxes[1]:
                byte_equal+=1
            raw=pair(*dirs,index,kind,views)
            if sensors and kind=='beauty':
                a,b = [cv2.remap(im,*maps[0],cv2.INTER_LINEAR) for im,maps in zip(raw,sensors)]
            else:
                (a,b),origin=aligned(*raw,*boxes)
                if kind=='id' and boxes[0]!=boxes[1]:
                    for side,im,crop in zip(('before','after'),raw,boxes):
                        if im.shape!=a.shape:
                            sums = omitted.setdefault(side,{})
                            for k,v in omitted_labels(im,crop,origin,a.shape).items():
                                sums[k] = sums.get(k,0)+v
            diff=cv2.absdiff(a,b)
            channels += diff.size
            mx=float(cv2.norm(diff,cv2.NORM_INF))
            if mx>0:
                changed+=1
                peak=max(peak,mx)
                n=int(cv2.countNonZero(cv2.cvtColor(cv2.compare(a,b,cv2.CMP_NE),cv2.COLOR_BGR2GRAY)))
                nonzero+=n
                biggest=max(biggest,n)
                over10+=int(cv2.countNonZero(cv2.cvtColor(cv2.compare(diff,(10,10,10,0),cv2.CMP_GT),cv2.COLOR_BGR2GRAY)))
                total+=float(cv2.norm(diff,cv2.NORM_L1))
                diff2+=float(cv2.norm(diff,cv2.NORM_L2SQR))
                if kind=='id':
                    # Check both sides. A disappearing team pixel matters too.
                    changed_at = cv2.inRange(diff,(0,0,0),(0,0,0)) == 0
                    colours = np.stack([im[changed_at] for im in (a,b)])
                    robot_count += int(team_pixels(colours).any(axis=0).sum())
            if kind=='beauty':
                mask=cv2.imread(str(dirs[0]/f'id_{index:05d}.png'))
                if sensors:
                    mask = cv2.remap(mask,*sensors[0][1],cv2.INTER_NEAREST)
                else:
                    (mask,_),_=aligned(mask,raw[1],boxes[0],boxes[1])
                # Team masks are the six saturated RGB/CMY colours. A
                # white ball or grey marker is never a team.
                on=(cv2.cvtColor(mask,cv2.COLOR_BGR2HSV)[:,:,1]>180).astype('uint8')
                assert on.shape==diff.shape[:2]
                robot_count+=cv2.countNonZero(on)
                robot_shift+=cv2.norm(diff,cv2.NORM_L1,on)
                for j,img in enumerate((a,b)):
                    grey=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
                    gradient[j]+=cv2.norm(cv2.absdiff(grey[:,1:],grey[:,:-1]),cv2.NORM_L1,on[:,1:])
        pixels=channels//3
        counts[kind]=dict(tested=len(checked),byte_equal=byte_equal,changed_frames=changed,
                          pixels=pixels,changed_pixels=nonzero,peak_changed_pixels=biggest,
                          mean_abs=round(total/channels,5),rms=round(np.sqrt(diff2/channels),5),
                          maximum=int(peak),above_10pct=round(100*over10/pixels,5))
        if kind=='beauty' and robot_count:
            counts[kind].update(robot_mae=round(robot_shift/robot_count/3,4),
                                robot_gradient=(gradient/robot_count).round(4).tolist())
        if kind=='id':
            counts[kind]['changed_robot_pixels']=robot_count
            if omitted:
                counts[kind]['outside_overlap']=omitted
    if probe:
        study(*dirs,probe['index'],probe['regions'],items,out/f'{tag}.jpg',views)
    data=dict(before=items[0],after=items[1],change=counts,view_raster="broadcast" if views else "raw")
    if sensors:
        data['beauty_raster']='fitted screen'
    (out/f'{tag}.json').write_text(json.dumps(data,indent=1))
    print(tag,'s/frame',items[1]['wall_per_frame'],'MiB',items[1]['peak_mib'],'pass',items[1]['pass_s'])
    print(counts)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('reference',type=Path)
    ap.add_argument('test',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--tag',required=True)
    ap.add_argument('--probe',type=Path,help='JSON frame index and crop regions')
    ap.add_argument('--step',type=int,default=1,help='test every Nth RGB image, always test all IDs')
    a=ap.parse_args()
    cv2.setNumThreads(1)
    compare((a.reference,a.test),a.out,a.tag,a.step,read(a.probe) if a.probe else None)

