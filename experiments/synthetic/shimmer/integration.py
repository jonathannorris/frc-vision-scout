"""Finish only the requested slice. Compare actual pre-encoder outputs and truth."""
import os,sys,json,time,hashlib
from pathlib import Path
import cv2 as cv
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from field import W,folder,JOBS,RES,encode,measure
import finish
from steady_robots import quiet_labels,centred
from measure import positions
cv.setNumThreads(1)
k,tag=sys.argv[1:3]
src=W/'pull'/k/tag
m=json.loads((src/'meta.json').read_bytes())
lo,n=m['lo'],m['n']
if len(sys.argv)>3:lo,n=map(int,sys.argv[3:5])
views='--views' in sys.argv[5:]
check_only='--check-only' in sys.argv[5:]
if views: assert lo==1798 and n==12
assert 1740<=lo<lo+n<=2040
target=W/'check'/(k+'_'+tag+str(lo)+('_views' if views else ''))
rd=target/'raw'
rd.mkdir(exist_ok=True,parents=True)
def link(path,old):
    assert old.is_file() or old.is_dir()
    if not path.exists():path.symlink_to(old)
job=json.loads((JOBS[k]/'job.json').read_bytes())
link(target/'truth3d.json',JOBS[k]/'truth3d.json')
link(target/'tags',JOBS[k]/'tags')
t=json.loads((src/'0.json').read_bytes())
if not views:
    t['views']=[]
    job['views']=[]
t['frames']=[row for a in range(m['parts']) for row in json.loads((src/f'{a}.json').read_bytes())['frames'] if lo<=row['index']<lo+n]
assert len(t['frames'])==n
(rd/'timing.json').write_text(json.dumps(t))
(target/'job.json').write_text(json.dumps(job))
del job
for i in range(lo,lo+n):
    for kind in ('id','beauty',*t['views']):
        name=f'{kind}_{i:05d}.png'
        link(rd/name,(src if (src/name).exists() else folder(k))/name)
opts=['finish.py','--job',str(target),'--render','raw','--strict','--workers','1','--integer-raster','--frames',f'{lo}:{lo+n}']
if views:
    opts+=['--compact-bars','--bar-marks',str(JOBS[k].parents[1]/'inputs'/(JOBS[k].name[:-3]+'_bar'))]
for name,args in [('plain',[]),('guard',['--steady-robots'])]:
    sys.argv=opts+['--final',name]+args
    start=time.monotonic()
    finish.main()
    print(name,'elapsed',time.monotonic()-start,flush=True)
assert (rd/'plain/truth.json').read_bytes()==(rd/'guard/truth.json').read_bytes()
def truth_content(path,offset):
    frames=json.loads(path.read_bytes())['frames'][offset:offset+n]
    assert len(frames)==n
    return [{key:value for key,value in frame.items() if key not in ('file','video_frame')} for frame in frames]
assert truth_content(rd/'guard/truth.json',0)==truth_content(folder(k)/'final/truth.json',lo)
print('All per-frame truth except output file/video indices matched delivery')
bots=positions(k)['robots']
poses={i:{code:(*bots[s]['bumper_uv'][i],bots[s]['yaw'][i]) for code,s in enumerate(('R1','R2','R3','B1','B2','B3'),1)} for i in range(lo,lo+n)}
def data():
    for i in range(lo,lo+n):
        im=cv.imread(str(rd/'plain'/f'field_{i:05d}.png'))
        labels=cv.imread(str(folder(k)/'final/masks'/f'robot_{i:05d}.png'),0)
        yield i,im,quiet_labels(labels,poses,i),None
changed=0
t0=time.monotonic()
for (i,im,labels,_),(j,steady,_) in zip(data(),centred(data()),strict=True):
    saved=cv.imread(str(rd/'guard'/f'field_{i:05d}.png'))
    assert i==j and np.array_equal(steady,saved)
    change=np.any(im!=steady,axis=2)
    assert not np.any(change & (labels==0))
    if views:
        a,b=(cv.imread(str(rd/mode/f'full_{i:05d}.png')) for mode in ('plain','guard'))
        assert np.array_equal(a[540:],b[540:])
        # The broadcast adds score graphics over the top of the field.
        # This slice has no filtered pixels under those graphics.
        assert np.array_equal(a[:540].astype(np.int16)-b[:540],im.astype(np.int16)-steady)
    changed+=int(change.sum())
print('All frames identical to independent mask route, zero changed pixels outside eligible IDs, shared truth SHA-256',hashlib.sha256((rd/'plain/truth.json').read_bytes()).hexdigest(),'eligible pixels modified',changed)
if n==300 and not check_only:
    with encode(RES/f'{k}_{tag}_guard.mp4') as proc:
        for i in range(lo,lo+n):
            proc.stdin.write(cv.imread(str(rd/'guard'/f'field_{i:05d}.png')).tobytes())
        proc.stdin.close()
        assert proc.wait()==0
    measure(k,tag+'_guard',lo,n)
