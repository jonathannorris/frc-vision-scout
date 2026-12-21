"""Measure crawling fine detail on the upper part of parked or nearly parked robots."""
import json, os, subprocess as sp, sys
from pathlib import Path
import cv2 as cv
import numpy as np
cv.setNumThreads(1)
W = Path(os.environ['W'])
E = Path(os.environ['E']) / 'a2'
JOBS = {'wat': E/'jobs/2026onwat_qm10_v5','bar': E/'jobs/2026onbar_qm46_v4'}
def folder(k):
    return JOBS[k]/('render_a2'+k+'full')
def positions(k):
    return json.loads((W/(JOBS[k].name[:-3]+'.json')).read_bytes())
# Fixed polygons drawn inside the parked machines on the real broadcasts.
REGIONS = {'2609':[(1556,326),(1564,316),(1586,316),(1598,326),(1613,329),(1616,340),(1562,340)],
           '5409':[(1466,362),(1487,362),(1484,379),(1475,390),(1466,390)],
           '5031':[(1518,437),(1571,415),(1613,425),(1633,437),(1616,453),(1530,453)]}
def movie(path,start,n):
    assert 1 <= n <= 300
    cmd=['ffmpeg','-v','error','-threads','1','-ss',str(start/30),'-i',str(path),'-frames:v',str(n),
         '-vf','extractplanes=y','-pix_fmt','gray','-threads','1','-f','rawvideo','-']
    with sp.Popen(cmd,stdout=sp.PIPE) as p:
        for _ in range(n):
            buf=p.stdout.read(540*1920)
            assert len(buf)==540*1920
            yield np.frombuffer(buf,np.uint8).reshape(540,1920)
        assert p.wait()==0
def region(k,team,i,r,mask,real):
    if real:
        pts=np.array(REGIONS[team],np.int32)
        x,y,w,h=cv.boundingRect(pts)
        roi=cv.fillPoly(np.zeros((h,w),np.uint8),[pts-(x,y)],1)
    else:
        x,y,x1,y1=r['box_visible'][i]
        w,h=x1-x,round(.6*(y1-y))
        roi=(mask[y:y+h,x:x+w]==(5 if team=='2609' else 6)).astype(np.uint8)
        roi=cv.erode(roi,np.ones((3,3),np.uint8))
        if team=='5409':
            # Shooter upright on the left, not the moving balls to the right.
            roi[:,:14]=0
            roi[:,40:]=0
            roi[:14]=0
    return (x,y,w,h),roi
def stat(prev,cur,region,other,dxy):
    (x,y,w,h),roi=region
    (x1,y1,w1,h1),mask=other
    u,v=np.indices((h,w),dtype=np.float32)[::-1]
    u+=x;v+=y
    dx,dy=dxy
    m=(roi>0)&(cv.remap(mask,u+dx-x1,v+dy-y1,cv.INTER_NEAREST)>0)
    assert m.sum()>100
    def patch(img,f):
        return cv.remap(img,u+f*dx,v+f*dy,cv.INTER_CUBIC).astype(np.float32)
    a,b=patch(prev,-.5),patch(cur,.5)
    def high(z):
        return z-cv.GaussianBlur(z,(9,9),1.4)
    delta=np.abs(high(b)-high(a))[m]
    return [float(z) for z in (np.minimum(delta,40).mean(),np.abs(b-a)[m].mean(),
                               np.abs(high(a))[m].mean(),(delta>=10).mean(),m.sum())]
def measure(k,source,start,n,frames=None):
    real=source=='real'
    t=positions(k)
    robots={r['team']:r for r in t['robots'].values() if r['team'] in REGIONS}
    base=folder(k)/'final'
    if frames is None:
        path=base/'frames.mp4' if source=='delivery' else W/(k+'_'+source+'.mkv') if real else W/'results'/f'{k}_{source}.mp4'
        frames=movie(path,start if source=='delivery' else 0,n)
    rows=[]
    for i,img in enumerate(frames,start):
        mask=None if real else cv.imread(str(base/'masks'/f'robot_{i:05d}.png'),0)
        parts={s:region(k,s,i,r,mask,real) for s,r in robots.items()}
        x,y=(331,367) if k=='wat' else (1502,385)
        parts['floor']=((x,y,30,18),np.ones((18,30),np.uint8))
        if i>start:
            for s,reg in parts.items():
                dx=dy=yaw=0.
                if s!='floor':
                    r=robots[s]
                    dx,dy=np.subtract(*r['bumper_uv'][i-1:i+1][::-1]).tolist()
                    yaw=abs(r['yaw'][i]-r['yaw'][i-1])
                    if np.hypot(dx,dy)>.30 or yaw>.003:continue
                v=stat(prev,img,last[s],reg,(0.,0.) if real else (dx,dy))
                rows.append([i-1,s,dx,dy,yaw,*v])
        prev,last=img,parts
    assert i==start+n-1
    name=W/'results'/f'{k}_{source}.json'
    name.write_text(json.dumps(rows))
    print(k,source,start,n,summary(rows),flush=True)
    return rows
def summary(rows,lo=1740,hi=2040):
    out={}
    for s in sorted({r[1] for r in rows}):
        a=[r[5:] for r in rows if lo<=r[0]<hi-1 and r[1]==s]
        if a:out[s]=[len(a),*np.mean(a,axis=0).round(4).tolist()]
    return out
if __name__=='__main__':
    if len(sys.argv)>1:
        k,src,lo,n=sys.argv[1:]
        measure(k,src,int(lo),int(n))
    else:
        for k in JOBS:
            for s,lo,n in [('delivery',1740,300),('real',1770,120)]:
                rows=measure(k,s,lo,n)
                print('paired',summary(rows,1770,1890))
                print('short',summary(rows,1792,1824))
