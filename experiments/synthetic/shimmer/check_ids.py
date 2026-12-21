"""On the Mac, compare every decoded ID pixel, rebuild labels, and verify the package."""
import json,sys,zipfile,hashlib
from pathlib import Path
import cv2 as cv, numpy as np
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
from measure import E, JOBS, W, folder, positions
from field import maps
import broadcast, broadcast_marks
def digest(b):
    return hashlib.sha256(b).hexdigest()
def check(k,tag,mode='all'):
    assert mode in ('all','keep-ends')
    job=JOBS[k]
    orig=folder(k)
    src=orig if tag=='delivery' else W/'pull'/k/tag
    slim=json.loads((W/(k+'_finish.json')).read_bytes())
    p=positions(k)
    key=p['match']
    pref=key+'_synthetic/'
    z=zipfile.ZipFile(E/'delivery'/(pref[:-1]+'.zip'))
    report={}
    for file in ['positions_truth.json','scoring_truth.json','frames.mp4','truth.json']:
        sha=digest(z.read(pref+file))
        assert sha==digest((orig/'final'/file).read_bytes())
        report[file]=sha
    j=json.loads((job/'job.json').read_bytes())
    j['bar_marks']=broadcast_marks.load(E/'inputs'/(key+'_bar'),j)[1]
    mm=maps(slim,slim['border_plan'])
    labels={int(a):v['slot'] for a,v in json.loads(z.read(pref+'masks/index.json'))['ids'].items()}
    full=mode=='keep-ends' or tag=='delivery' or (src/'id_view_red_01740.png').exists()
    cols={code:tuple(int(v*255) for v in j['id_colors']['robot_'+s][::-1]) for code,s in labels.items()}
    stats={name:[0,0,0] for name in (['id','id_view_red','id_view_blue'] if full else ['id'])}
    before,after=hashlib.sha256(),hashlib.sha256()
    diffs={name:{} for name in stats}
    prev=None
    for i in range(1740,2040):
        assert j['source_frames'][i]==i+p['first_source_frame'] and j['blender_frames'][i]==i+1
        if full:
            stamp=broadcast.state(j,j['source_frames'][i])
            if stamp!=prev:
                hidden=(np.asarray(broadcast.bars(j,stamp))[:,:,3]==255)
                prev=stamp
        for name,stat in stats.items():
            suffix=f'_{i:05d}.png'
            root=orig if mode=='keep-ends' and name!='id' else src
            raw=cv.imread(str(root/(name+suffix)),cv.IMREAD_UNCHANGED)
            old=cv.imread(str(orig/(name+suffix)),cv.IMREAD_UNCHANGED)
            assert raw.shape==old.shape and raw.ndim==3
            stat[0]+=1
            count=int(np.count_nonzero((raw!=old).any(axis=2)))
            if count:diffs[name][i]=count
            stat[1]+=count
            before.update(old.tobytes()); after.update(raw.tobytes())
            if name=='id':
                img=cv.remap(raw,*mm,cv.INTER_NEAREST)
                path='masks/robot'+suffix
            else:
                view=next(v for v in j['views'] if v['name']==name[3:])
                x,y,w,h=view['lens']['crop']
                img=raw[y:y+h,x:x+w]
                x0,y0=view['place']
                path='ends/'+name[3:]+suffix
            mask=np.zeros(img.shape[:2],np.uint8)
            for code,col in cols.items():
                active=cv.inRange(img,col,col)
                if name=='id':
                    r=p['robots'][labels[code]]
                    assert cv.countNonZero(active)==r['visible_px'][i]
                    a,b,u,v=cv.boundingRect(active)
                    assert ([a,b,a+u,b+v] if u else None)==r['box_visible'][i]
                cv.add(mask,code,dst=mask,mask=active)
            if name!='id':mask[hidden[y0:y0+h,x0:x0+w]]=0
            target=cv.imdecode(np.frombuffer(z.read(pref+path),np.uint8),0)
            stat[2]+=np.count_nonzero(mask!=target)
    z.close()
    report.update(stats={k:list(map(int,v)) for k,v in stats.items()},bgr_sha_original=before.hexdigest(),bgr_sha_test=after.hexdigest())
    print(k,tag,report,flush=True)
    report.update(mode=mode,different_id_pixels=diffs)
    label=tag if mode=='all' else tag+'_retained'
    (W/'results'/f'{k}_{label}_labels.json').write_text(json.dumps(report,indent=1))
    assert all(v[1:]==[0,0] for v in stats.values())
if __name__=='__main__':check(*sys.argv[1:])
