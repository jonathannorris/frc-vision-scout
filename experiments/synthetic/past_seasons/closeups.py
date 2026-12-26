"""closeups.py DIR YEAR MATCH N: astra/ref with close-ups of every robot from all cameras, frames, cameras, tracks"""
import csv,cv2,json,sys,os,shutil,numpy as np
R=str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/'; sys.path[:0]=[R+'experiments/synthetic']; import synth_camera as SC
D,Y,M,N=sys.argv[1],int(sys.argv[2]),sys.argv[3],int(sys.argv[4]); T=__import__('os').environ['SYNTH_TRACKS']+'/'+f'{M}/'; I=json.load(open(T+'info.json'))
CAM=json.load(open(f'{D}/ref/cam_views.json')); c=dict(I['camera']); c['cy']+=I['field_picture_first_row']; CAM['field']={k:c[k] for k in ('rvec','tvec','fx','fy','cx','cy','k')}; json.dump(CAM,open(f'{D}/ref/cameras.json','w'))
V=json.load(open(f'{D}/ref/pictures.json'))   # name: [x0,y0,x1,y1,first,last,[cover boxes]]
os.makedirs(f'{D}/astra/ref/frames',exist_ok=True); H=np.array([[a,b,z] for a in(-.45,.45) for b in(-.45,.45) for z in(0.02,1.1)]); C={}
for r in csv.DictReader(open(T+'positions_headings.csv')):
    f=int(r['frame'])
    if f%5 or not r['x_m'] or not r['seen'].endswith('camera'): continue
    P=H+[float(r['x_m']),float(r['y_m']),0]
    for v,(x0,y0,x1,y1,f0,f1,cov) in V.items():
        if not f0<=f<=f1: continue
        c=CAM[v]; Rm=SC.rodrigues(c['rvec'])
        if ((P@Rm.T+np.array(c['tvec']))[:,2]<.4).any(): continue
        q=SC.project(c,P)
        if not np.isfinite(q).all(): continue
        lo,hi=q.min(0),q.max(0); w=hi-lo; ar=lambda b:max(0,min(hi[0],b[2])-max(lo[0],b[0]))*max(0,min(hi[1],b[3])-max(lo[1],b[1]))
        vis=(ar((x0,y0,x1,y1))-sum(map(ar,cov)))/w.prod()
        if vis<.75 or w[0]>640: continue
        C.setdefault(r['team'],[]).append((w[0]*vis**2*(1. if v!='field' else 1.15)-28*float(r['speed_mps'] or 0),f,v,lo,hi))
cap=cv2.VideoCapture(f'{D}/ref/{M}.mp4'); fr=set()
for t,L in C.items():
    L.sort(key=lambda a:-a[0]); s=[]; n={}
    for a in L:
        if all(abs(a[1]-b[1])>70 for b in s) and n.get(a[2],0)<N*.6: s.append(a); n[a[2]]=n.get(a[2],0)+1
        if len(s)==N: break
    tiles=[]
    for _,f,v,lo,hi in sorted(s,key=lambda a:a[1]):
        cap.set(1,f); ok,im=cap.read(); b=V[v]
        if f not in fr: cv2.imwrite(f'{D}/astra/ref/frames/f{f}.png',im); fr.add(f)
        x0,y0=max(b[0],lo[0]-20),max(b[1],lo[1]-60); x1,y1=min(b[2],hi[0]+20),min(b[3],hi[1]+18); cr=im[int(y0):int(y1),int(x0):int(x1)]
        k=min(620/cr.shape[1],620/cr.shape[0]); cr=cv2.resize(cr,None,fx=k,fy=k,interpolation=2); q=np.zeros((620,620,3),'uint8'); q[:cr.shape[0],:cr.shape[1]]=cr; cv2.putText(q,f'{f} {v}',(8,612),0,.7,(0,255,255),2); tiles.append(q)
    while len(tiles)%4: tiles.append(np.zeros((620,620,3),'uint8'))
    cv2.imwrite(f'{D}/astra/ref/closeups_{t}.jpg',np.vstack([np.hstack(tiles[i:i+4]) for i in range(0,len(tiles),4)]),[1,90]); print(t,[(a[1],a[2],int(a[0])) for a in s])
shutil.copy(T+'positions_headings.csv',f'{D}/astra/ref/tracks.csv'); shutil.copy(f'{D}/ref/cameras.json',f'{D}/astra/ref/cameras.json')
