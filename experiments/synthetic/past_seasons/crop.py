"""crop.py TRUTH REAL FIRST TEAM OUT frames... : the real video round one robot, big, with its assumed heading (arrow = front)"""
import os,json,sys,cv2,numpy as np
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/'+'experiments/synthetic'); import synth_camera as SC
T,RV,F0,t,OUT=sys.argv[1:6]; F0=int(F0); T=json.load(open(T)); a=cv2.VideoCapture(RV); CAM=json.load(open(os.environ['CAMS'])); LATE=int(os.environ.get('LATE','99999')); R=json.loads(os.environ['REG']); C=[]; K=int(os.environ.get("K","360")); V=os.environ.get('VIEW')
for f in map(int,sys.argv[6:]):
    if 'SIM' in os.environ and not os.path.exists(f"{os.environ['SIM']}/full_{f-F0:05d}.jpg"): continue
    r=[r for r in T['frames'][f-F0]['robots'] if str(r['team'])==t][0]; c,q=np.cos(r['yaw']),np.sin(r['yaw']); W=lambda u,v,z:[r['x']+c*u-q*v,r['y']+q*u+c*v,z]; best=None
    for k in ([V] if V else R):
        n=k if k=='field' or f<LATE else k+'_late'; g=np.asarray(SC.project(CAM[n],np.array([W(u,v,z) for u in(-.45,.45) for v in(-.45,.45) for z in(0,1.1)])),float); lo,hi=g.min(0)[:2],g.max(0)[:2]; m=(lo+hi)/2; X=R[k]
        if np.isfinite(g).all() and X[0]<m[0]<X[2] and X[1]<m[1]<X[3] and (hi-lo).max()<800 and (best is None or (hi-lo).prod()>best[0]): best=((hi-lo).prod(),k,n,lo,hi)
    if not best: continue
    _,k,n,lo,hi=best; m=(lo+hi)/2; s=max((hi-lo).max(),70)*.75; a.set(1,f); X,Y=int(m[0]-s+400),int(m[1]-s+400); SZ=[cv2.resize(cv2.copyMakeBorder(x,400,400,400,400,cv2.BORDER_CONSTANT)[Y:Y+int(2*s),X:X+int(2*s)],(K,K),interpolation=3) for x in [a.read()[1]]+([cv2.imread(f"{os.environ['SIM']}/full_{f-F0:05d}.jpg")] if 'SIM' in os.environ else [])]; z=SZ[0]
    g=(np.asarray(SC.project(CAM[n],np.array([W(0,0,.1),W(.6,0,.1)])),float)-(m-s))*K/(2*s); cv2.arrowedLine(z,tuple(int(v) for v in g[0][:2]),tuple(int(v) for v in g[1][:2]),(0,255,255),2); cv2.putText(z,f"{f} {k} {np.degrees(r['yaw'])%360:.0f}",(5,20),0,.6,(0,255,0),2); C.append(z if len(SZ)<2 else np.hstack(SZ))
NC=3 if 'SIM' in os.environ else 6
while len(C)%NC: C.append(np.zeros_like(C[0]))
cv2.imwrite(OUT,np.vstack([np.hstack(C[i:i+NC]) for i in range(0,len(C),NC)]),[1,88])
