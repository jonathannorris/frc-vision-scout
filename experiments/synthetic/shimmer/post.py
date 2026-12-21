import sys, time
from pathlib import Path
import numpy as np
import cv2 as cv
sys.path[:0]=[str(Path(__file__).resolve().parent)]
from field import reader,RES,encode,measure,W,folder,json
from steady_robots import centred, quiet_labels
from measure import positions
def process(k,tag,suffix='_calm',style=None):
    d=W/'pull'/k/tag
    m=json.loads((d/'meta.json').read_bytes())
    assert m['device'][0]=='CYCLES:OPTIX'
    lo,n=m['lo'],m['n']
    bots=positions(k)['robots']
    poses={i:{code:(*bots[s]['bumper_uv'][i],bots[s]['yaw'][i])
              for code,s in enumerate(('R1','R2','R3','B1','B2','B3'),1)}
           for i in range(lo,lo+n)}
    def data():
        for i,(raw,final) in enumerate(reader(k,d,m,lo,n,style),lo):
            labels=cv.imread(str(folder(k)/'final/masks'/f'robot_{i:05d}.png'),0)
            yield i,final,quiet_labels(labels,poses,i) if suffix!="_calm" else labels,None
    t=time.time()
    with encode(RES/f'{k}_{tag}{suffix}.mp4') as p:
        for i,im,_ in centred(data()):
            p.stdin.write(im.tobytes())
        p.stdin.close()
        assert p.wait()==0
    print('encode',time.time()-t)
    measure(k,tag+suffix,lo,n)
if __name__=='__main__':process(*sys.argv[1:])
