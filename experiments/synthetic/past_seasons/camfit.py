"""camfit.py DIR YEAR: medians, tags and camera fits of a broadcast's pictures, from views.json in DIR/ref
views.json: {name: {box:[x0,y0,w,h], frames:[first,last], ini:[[pos,to],...], f0, asp}}"""
import sys,json,cv2,numpy as np,importlib
R=str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/'; sys.path[:0]=[R+'experiments/synthetic',R+'src']
import synth_camera as SC; from scipy.optimize import least_squares
D,Y=sys.argv[1],int(sys.argv[2]); F=importlib.import_module(f'frc_vision_scout.seasons.y{Y}.field'); V=json.load(open(f'{D}/ref/views.json')); vid=[p for p in __import__('glob').glob(f'{D}/ref/*.mp4')][0]
p=cv2.aruco.DetectorParameters(); p.cornerRefinementMethod=cv2.aruco.CORNER_REFINE_SUBPIX; p.adaptiveThreshWinSizeMax=45; p.minMarkerPerimeterRate=.004
det=cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11),p); cap=cv2.VideoCapture(vid)
def corners(t):
    x,y,z,yaw=F.TAGS[t][:4]; pit=np.radians(F.TAGS[t][4]) if len(F.TAGS[t])>4 else 0; a=np.radians(yaw); rt=np.array([-np.sin(a),np.cos(a),0]); n=np.array([np.cos(a)*np.cos(pit),np.sin(a)*np.cos(pit),-np.sin(pit)]); up=np.cross(n,rt); up=up if up[2]>0 else -up; s=F.TAG_SIZE/2
    return np.array([x,y,z])+s*np.array([-rt+up,rt+up,rt-up,-rt-up])
def look(pos,to):
    f=np.array(to,float)-pos; f/=np.linalg.norm(f); r=np.cross(f,[0,0,1.]); r/=np.linalg.norm(r); return np.vstack([r,np.cross(f,r),f])
def fit(X,U,w,ini,pp,spp,f0,sf,asp):
    cam=lambda q:dict(rvec=q[:3],tvec=q[3:6],fx=q[6],fy=q[6]*(q[11] if asp else 1),cx=q[7],cy=q[8],k=[q[9],q[10],0.])
    def res(q):
        e=np.nan_to_num((SC.project(cam(q),X)-U)*w[:,None],nan=500).ravel(); return np.r_[e,(q[6]-f0)/sf,(q[7]-pp[0])/spp,(q[8]-pp[1])/spp,q[9]/.1,q[10]/.05,(q[11]-1)/.05]
    best=None
    for pos,to in ini:
        M=look(np.array(pos,float),to); s=least_squares(res,np.r_[cv2.Rodrigues(M)[0].ravel(),-M@np.array(pos,float),f0,pp,0,0,1.],x_scale=np.r_[.05,.05,.05,.3,.3,.3,50,20,20,.05,.05,.05],loss='huber',f_scale=2,max_nfev=1500)
        if best is None or s.cost<best.cost: best=s
    return {k:np.asarray(v).tolist() for k,v in cam(best.x).items()}
out={}; only=sys.argv[3:]
for n,v in V.items():
    if only and n not in only: continue
    x0,y0,w,h=v['box']; f0,f1=v['frames']; P=[]
    for f in np.linspace(f0,f1,33).astype(int): cap.set(1,int(f)); ok,i=cap.read(); P.append(i[y0:y0+h,x0:x0+w])
    med=np.median(np.array(P),0).astype('uint8'); cv2.imwrite(f'{D}/ref/med_{n}.png',med); T={}
    for im in [med,med]+P[::4]:
        for g in (1.,.6):
            for k in (2,3,4):
                z=cv2.resize(im,None,fx=k,fy=k,interpolation=cv2.INTER_CUBIC)
                if g!=1: z=(255*(z/255.)**(1/g)).astype('uint8')
                C,I,_=det.detectMarkers(z)
                for q,i in zip(C,[] if I is None else I.ravel()):
                    if int(i) in F.TAGS: T.setdefault(int(i),[]).append((q[0]+.5)/k-.5+[x0,y0])
    T={t:np.median(q,0) for t,q in T.items() if len(q)>1}; print(n,'tags',{t:(q.mean(0).round().astype(int).tolist(),len(q)) for t,q in T.items()},flush=True)
    if len(T)<2 and not v.get('extra'): continue
    X=np.concatenate([corners(t) for t in T]); U=np.concatenate(list(T.values())); best=None; ex=v.get('extra',[])
    for sh in range(4):
        Us=np.concatenate([np.roll(U[i:i+4],sh,0) for i in range(0,len(U),4)]); XX,UU,ww=X,Us,np.ones(len(X))
        if ex: XX=np.r_[X,[e[0] for e in ex]]; UU=np.r_[Us,[e[1] for e in ex]]; ww=np.r_[ww,[.4]*len(ex)]
        c=fit(XX,UU,ww,v['ini'],(x0+w/2+v.get('ppx',0),y0+h/2+v.get('ppy',0)),v.get('spp',40),v['f0'],v.get('sf',200),v.get('asp',True)); e=SC.project(c,XX)-UU; q=np.sqrt(np.nanmean((e[:len(X)]**2).sum(1)))
        if best is None or q<best[0]: best=(q,c,e)
    q,c,e=best; pos=-SC.rodrigues(c['rvec']).T@np.array(c['tvec']); print('  rms',q.round(2),'pos',pos.round(2),'f',round(c['fx'],1),round(c['fy']/c['fx'],3),'pp',round(c['cx']-x0,1),round(c['cy']-y0,1),'k',np.round(c['k'],3),'extra',e[len(X):].round(1).tolist(),flush=True)
    out[n]=c
import os
old=json.load(open(f'{D}/ref/cam_views.json')) if os.path.exists(f'{D}/ref/cam_views.json') else {}
json.dump({**old,**out},open(f'{D}/ref/cam_views.json','w'))
