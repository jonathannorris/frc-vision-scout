"""fit.py MATCH part parts: slide and turn each robot's bumper outline on every 4th frame so that it covers bumper colour"""
from pm import *; import time
from scipy.optimize import minimize
from scipy.signal import savgol_filter
from scipy.ndimage import median_filter
part,parts=int(sys.argv[2]),int(sys.argv[3])
def mask(im,al):
    h,s,v=[c.astype('f') for c in cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV))]; (a,b),s0,v0=C[al]
    m=((h<a)|(h>b)) if al=='red' else ((h>a)&(h<b)); return cv2.GaussianBlur((m&(s>s0)&(v>v0)).astype('f'),(0,0),1.6)
def base(rows):
    F=np.arange(S0,S1+1); X=np.full((len(F),2),np.nan); H=np.full(len(F),np.nan)
    for f,r in rows.items():
        if not S0<=f<=S1 or not r['x_m']: continue
        X[f-S0]=float(r['x_m']),float(r['y_m'])
        if r['body_deg_mod90']!='' and r['body_sure']=='1': H[f-S0]=float(r['body_deg_mod90'])
    ok=~np.isnan(X[:,0]); X=np.stack([np.interp(F,F[ok],X[ok,k]) for k in(0,1)],1); g=np.flatnonzero(~np.isnan(H))
    Y=np.degrees(np.unwrap(np.radians(H[g]*4)))/4; Y=np.interp(F,F[g],Y); return savgol_filter(median_filter(X,(5,1),mode='nearest'),9,2,axis=0),savgol_filter(median_filter(Y,5,mode='nearest'),9,2)
u=np.linspace(-.42,.42,13)
def pts(x,y,h):
    S=.44; P=[];N=[];Q=[]
    for a in range(4):
        n=np.array([np.cos(a*np.pi/2),np.sin(a*np.pi/2)]); t=np.array([-n[1],n[0]])
        for z in(.06,.10,.14): P.append(np.c_[n*S+u[:,None]*t,np.full(13,z)]); N.append(np.full(13,a))
        for d in(.10,.17,.24): Q.append(np.c_[n*(S+d)+u[:,None]*t,np.zeros(13)])
    P,Q,N=np.vstack(P),np.vstack(Q),np.concatenate(N); r=np.radians(h); T=np.array([[np.cos(r),np.sin(r)],[-np.sin(r),np.cos(r)]])
    for q in(P,Q): q[:,:2]=q[:,:2]@T+[x,y]
    return P,Q,N,r
smp=lambda m,uv:cv2.remap(m,uv[:,0].astype('f')[None],uv[:,1].astype('f')[None],1,borderValue=0)[0]
def seen(uv,k,amp):
    g=inside(uv,C['boxes'][k])
    for b in C['cover']+amp: g&=~((uv[:,0]>b[0])&(uv[:,0]<b[2])&(uv[:,1]>b[1])&(uv[:,1]<b[3]))
    return g
def score(q,MM,cams,amp):
    P,Q,N,r=pts(*q); tot=w=0
    for k in cams:
        e=EYE[k][:2]-q[:2]; vis=np.array([np.cos(r+a*np.pi/2)*e[0]+np.sin(r+a*np.pi/2)*e[1]>.44 for a in range(4)]); i,o=P[vis[N]],Q[vis[N]]
        if len(i)==0: continue
        ui,uo=SC.project(CAM[k],i),SC.project(CAM[k],o)
        if not np.isfinite(ui).all() or not np.isfinite(uo).all(): continue
        g=seen(ui,k,amp)
        if g.mean()<.35: continue
        go=seen(uo,k,amp); s=smp(MM,ui)[g].mean()-(.9*smp(MM,uo)[go].mean() if go.any() else 0); ww=1. if k!='field' else .8; tot+=ww*s; w+=ww
    return tot/w if w else 0.
P=tracks(); T=TEAMS[part::parts]; B={t:base(P[t]) for t in T}; out={t:[] for t in T}; dl={t:np.zeros(3) for t in T}; c=cv2.VideoCapture(VID); c.set(1,S0); t0=time.time()
for f in range(S0,S1+1):
    ok,im=c.read()
    if (f-S0)%4: continue
    MM={al:mask(im,al) for al in {AL[t] for t in T}}; v=cams_at(f); amp=[b for b in C['amp'] if im[b[1]+4:b[3]-4,b[0]+6:b[0]+40].std()<60 and abs(int(im[1000,b[0]+90].max())-int(im[1000,b[0]+90].min()))>110]
    for t in T:
        X,Y=B[t]; q0=np.array([*X[f-S0],Y[f-S0]]); d0=dl[t]; b=(-9,None)
        for st in ([0,0,0],d0,[.25,0,0],[-.25,0,0],[0,.25,0],[0,-.25,0]):
            fn=lambda d:-score(q0+[d[0],d[1],d[2]*40],MM[AL[t]],v,amp)+.35*(d[0]**2+d[1]**2)+.75*d[2]**2+.25*np.sum((np.array(d[:2])-d0[:2])**2)
            s0=np.array([st[0],st[1],st[2]/40]); r=minimize(fn,s0,method='Nelder-Mead',options=dict(xatol=.008,fatol=5e-4,maxfev=70,initial_simplex=s0+np.array([[0,0,0],[.12,0,0],[0,.12,0],[0,0,.15]])))
            if -r.fun>b[0]: b=(-r.fun,r.x)
        d=b[1]; s=score(q0+[d[0],d[1],d[2]*40],MM[AL[t]],v,amp); dl[t]=np.array([d[0],d[1],d[2]*40]) if s>.35 else d0*.8
        out[t].append([f,*map(float,(d[0],d[1],d[2]*40,s))])
    if (f-S0)%400==0: print(part,f,round(time.time()-t0),flush=True); json.dump(out,open(O+f'fit_{part}.json','w'))
json.dump(out,open(O+f'fit_{part}.json','w')); print('done',part,round(time.time()-t0),{t:round(float(np.median([r[4] for r in q])),2) for t,q in out.items()})
