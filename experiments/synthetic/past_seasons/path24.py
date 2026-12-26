"""tracks + fits -> full headings (best path over quarter turns) and events with their robot; writes W.json, plan.json"""
from pm import *; from ev24 import *
from scipy.signal import savgol_filter
from scipy.ndimage import median_filter,gaussian_filter1d as G
from scipy.interpolate import PchipInterpolator as PI
N=S1-S0+1; F=np.arange(S0,S1+1); HA=json.load(open(O+'hand.json')) if os.path.exists(O+'hand.json') else {}
AE=I['video_frames']['auto_end']; TS=I['video_frames']['teleop_start']
SPK=dict(red=np.array([L,5.548]),blue=np.array([0,5.548])); AMP=dict(red=np.array([14.70,WD]),blue=np.array([1.841,WD])); SRC=dict(red=np.array([.9,.6]),blue=np.array([L-.9,.6]))
fit={}; [fit.update(json.load(open(O+f'fit_{i}.json'))) for i in range(3)]; P=tracks()
def rough(t):
    X=np.full((N,2),np.nan); Yd=np.full(N,np.nan)
    for f,r in P[t].items():
        if S0<=f<=S1 and r['x_m']:
            X[f-S0]=float(r['x_m']),float(r['y_m'])
            if r['body_deg_mod90']!='' and r['body_sure']=='1': Yd[f-S0]=float(r['body_deg_mod90'])
    ok=~np.isnan(X[:,0]); X=np.stack([np.interp(F,F[ok],X[ok,k]) for k in(0,1)],1); g=np.flatnonzero(~np.isnan(Yd)); Y=np.degrees(np.unwrap(np.radians(Yd[g]*4)))/4; Y=np.interp(F,F[g],Y)
    return savgol_filter(median_filter(X,(5,1),mode='nearest'),9,2,axis=0),savgol_filter(median_filter(Y,5,mode='nearest'),9,2)
POS={};KEEP={}
for t in TEAMS:
    X,Y=rough(t); q=np.array(fit[t]); w=np.clip(q[:,4]-.12,0,None)**2+1e-5; w[abs(q[:,1:3]).max(1)>.75]*=.02
    K=np.exp(-.5*((F[:,None]-q[:,0][None])/5.)**2)*w+1e-9; C_=(K@q[:,1:3])/K.sum(1)[:,None]; X=X+C_; q0=q[:,0].astype(int)
    for f0,f1,pts in HA.get(t,{}).get('xy',[]):
        z=np.array([(f0,*X[max(f0,S0)-S0])]+[tuple(v) for v in pts]+[(f1,*X[min(f1,S1)-S0])]) if f0>S0 else np.array([tuple(v) for v in pts]+[(f1,*X[min(f1,S1)-S0])]); z=z[np.unique(z[:,0],return_index=True)[1]]; m=np.arange(max(int(z[0,0]),S0),min(int(z[-1,0]),S1)+1); X[m-S0]=PI(z[:,0],z[:,1:])(m)
    lim=.40; X=np.clip(X,[lim,lim],[L-lim,WD-lim]); POS[t]=savgol_filter(X,13,2,axis=0); KEEP[t]=(q0,Y[q0-S0]+q[:,3],np.clip((q[:,4]-.12)/.4,0,1))
SPD={t:np.r_[0,np.linalg.norm(np.diff(POS[t],axis=0),axis=1)]*30 for t in TEAMS}; SPD={t:G(v,3) for t,v in SPD.items()}
# --- who scores what: a beam search; a robot must be able to fetch a note between two of its scores
NOTES=json.load(open(O+'notes.json')) if os.path.exists(O+'notes.json') else []
def quarter(t,f):
    a,h,c=KEEP[t]; m=(abs(a-f)<=8)&(c>.2); return float(np.median((h[m]-h[m][0]+45)%90-45+h[m][0])) if m.any() else None
def cost(t,al,k,f):
    best=(9,f)
    for g in range(max(S0+4,f-(48 if k=='speaker' else 40)),min(f-7,S1+1),2):
        p=POS[t][g-S0]; v=SPD[t][g-S0]
        if k=='speaker':
            d=np.linalg.norm(p-SPK[al]); lag=g+d/11*30+11-f                 # arrival, then about a third of a second until the bar changes
            if abs(lag)>14: continue
            u=SPK[al]-p; q=quarter(t,g); e=0 if q is None else abs((np.degrees(np.arctan2(u[1],u[0]))-q+45)%90-45)
            c=.10*max(0,d-2.2)+1.2*max(0,d-6)+.15*min(v,3.5)+.010*e+.02*abs(lag)
        else: c=2.2*max(0,abs(p[0]-AMP[al][0])-.25)+2.2*max(0,WD-p[1]-.75)+.5*min(v,3)+.004*abs(f-22-g)
        if c<best[0]: best=(c,g)
    return best
def fetch(t,al,a,b,used):
    """(cost, what) of the best way to get a note between frames a and b"""
    best=(1.5,('none',(a+b)//2))
    for i,n in enumerate(NOTES):
        if i in used: continue
        e=n['b']; 
        if not(a+8<e+10 and e<b-6): continue
        w=[g for g in range(max(a+6,e-4),min(e+34,b-6)) if S0<=g<=S1]
        if not w: continue
        d=[np.linalg.norm(POS[t][g-S0]-[n['x'],n['y']]) for g in w]; j=int(np.argmin(d))
        if d[j]<1.0 and .25*d[j]<best[0]: best=(.25*d[j],('note',w[j],i))
    r=np.arange(a+10,min(b-10,S1+1))
    if len(r):
        d=np.linalg.norm(POS[t][r-S0]-SRC[al],axis=1); j=int(d.argmin())
        if d[j]<2.4 and .2+.15*max(0,d[j]-1.2)<best[0] : best=(.2+.15*max(0,d[j]-1.2),('source',int(r[j])))
    if b<AE+40 and best[1][0]=='none': best=(.5,best[1])
    if b-a<45: best=(best[0]+1.5,best[1])
    return best
def assign(al):
    EV=[e for e in events(M,AE) if e[0]==al and e[2]<=S1+12]; T=RED if al=='red' else BLUE; force={int(k):v for k,v in HA.get('who',{}).get(al,{}).items()}
    beam=[(0.,{t:None for t in T},frozenset(),[])]
    for _,k,f in EV:
        nb=[]
        cc={t:cost(t,al,k,f) for t in T}
        for c0,last,used,h in beam:
            for t in T:
                if f in force and force[f]!=t: continue
                c,g=cc[t]
                if c>=9: c,g=3.5,f-22
                if last[t] is None: fc,how=0.,('preload',S0)
                else: fc,how=fetch(t,al,last[t],g,used)
                if last[t] is not None and g-last[t]<16: fc+=5
                u=used|{how[2]} if how[0]=='note' else used
                nb.append((c0+c+fc,{**last,t:g},u,h+[(t,k,f,g,how,round(c,2),round(fc,2))]))
        nb.sort(key=lambda q:q[0]); beam=nb[:400]
    return beam[0]
PLAN={al:assign(al)[3] for al in('red','blue')}
if __name__=='__main__':
    for al in PLAN: print(al); [print('  ',e,[round(float(cost(t,al,e[1],e[2])[0]),2) for t in (RED if al=='red' else BLUE)]) for e in PLAN[al]]
# --- headings
W={}
AS=json.load(open(O+'turns.json')) if os.path.exists(O+'turns.json') else {}
def heading(t,log=True):
    al=AL[t]; g,h,conf=KEEP[t]; keep=np.flatnonzero(conf>.2); anc=[(f,v,2.) for f,v in AS.get(t,[])]+[(f,v,9.) for f,v in HA.get(t,{}).get('front',[])]
    for e in PLAN[al]:
        if e[0]==t and e[1]=='speaker' and e[5]<2: u=SPK[al]-POS[t][e[3]-S0]; anc.append((e[3],float(np.degrees(np.arctan2(u[1],u[0]))),1.2))
    b=[];cst=None;prev=None
    p=POS[t]
    for n,i in enumerate(keep):
        H=wrap(h[i]+90*np.arange(4)); e=np.zeros(4)
        for f,v,wt in anc:
            if abs(g[i]-f)<=5: e+=wt*(abs(wrap(H-v))>48)
        if cst is None: cst=e; b.append(np.zeros(4,int))
        else:
            dt=g[i]-prev[1]; Dl=abs(wrap(H[:,None]-prev[0][None,:])); c=(Dl/max(dt,4)/9.)**2*min(dt,12)/4*.8+(Dl>16*dt)*4.; tot=cst[None]+c; b.append(tot.argmin(1)); cst=tot.min(1)+e
        prev=(H,g[i])
    k=int(cst.argmin()); st=[k]
    for q in b[:0:-1]: k=int(q[k]); st.append(k)
    st=st[::-1]; U=np.degrees(np.unwrap(np.radians([wrap(h[i]+90*s) for i,s in zip(keep,st)]))); fk=g[keep]
    if log: print(t,'kept',len(keep),'of',len(g),'cost',round(float(cst.min()),1),'fast',[(int(fk[i]),int(fk[i+1]),round(float(U[i+1]-U[i]))) for i in np.flatnonzero(abs(np.diff(U))>42)],'missed',[(f,round(v),round(float(wrap(np.interp(f,fk,U)-v)))) for f,v,_ in anc if abs(wrap(np.interp(f,fk,U)-v))>48])
    for f,v in HA.get(t,{}).get('yaw',[]): 
        m=abs(fk-f)>6; fk,U=fk[m],U[m]; j=np.searchsorted(fk,f); fk=np.insert(fk,j,f); U=np.insert(U,j,v+360*round((U[min(j,len(U)-1)]-v)/360))
    return G(PI(fk,U)(np.clip(F,fk[0],fk[-1])),2.5)
if __name__=='__main__':
    for t in TEAMS: W[t]=np.c_[POS[t],heading(t)]
    json.dump({t:np.round(w,4).tolist() for t,w in W.items()},open(O+'W.json','w')); json.dump(PLAN,open(O+'plan.json','w'))
