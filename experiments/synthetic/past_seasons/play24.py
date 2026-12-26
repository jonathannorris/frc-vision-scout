"""play24.py MATCH: W.json + plan.json + notes.json -> motion.json (y2024/clip24.py)"""
from pm import *; from ev24 import *; import importlib
from scipy.ndimage import gaussian_filter1d as G
if os.path.exists(D+'astra/y2024/robots24_1310.py'): sys.path.append(D+'astra')
RB=importlib.import_module('y2024.'+('robots24_final2' if M=='2024oncmp_f1m2' else 'robots24' if 'oncmp' in M else 'robots24_einstein')); import y2024.field24 as F24
W={t:np.array(w) for t,w in json.load(open(O+'W.json')).items()}; PLAN=json.load(open(O+'plan.json')); HA=json.load(open(O+'hand.json')) if os.path.exists(O+'hand.json') else {}
RNG=np.random.default_rng(24); N=S1-S0+1; fps=I['fps']; V=I['video_frames']
SPK=dict(red=np.array([L,5.548]),blue=np.array([0,5.548])); AMP=dict(red=np.array([14.70,WD]),blue=np.array([1.841,WD]))
MOUTH=dict(red=np.array([.97,.66,.95]),blue=np.array([L-.97,.66,.95])); SRC=dict(red=np.array([.9,.6]),blue=np.array([L-.9,.6]))
at=lambda t,f:W[t][min(max(int(f),S0),S1)-S0]
smooth=lambda u:(lambda u:u*u*(3-2*u))(np.clip(u,0,1))
fix=[]; ARM={t:[[S0-5,0.]] for t in TEAMS}
def own(t,f0,f1,dx,dy,dh,e=16): fix.append((t,f0,f1,dx,dy,dh,e))
def elev(t,a):
    j,at_,d=RB.EXIT[t]; J=RB.pose(t,0,a,0,LOC[t])
    d=np.asarray(d,float); p=np.asarray(at_,float)
    if j:
        x,y,z,_,ry,_=J[j]; c,s=np.cos(ry),np.sin(ry); R_=np.array([[c,0,s],[0,1,0],[-s,0,c]]); d=R_@d; p=R_@p+[x,y,z]
    return np.degrees(np.arctan2(d[2],np.hypot(d[0],d[1]))),p
LOC={t:{j['name']:j['loc'] for j in RB.build(t)['joints']} for t in TEAMS}
SPEED=11.
def aim(t,d):
    lo,hi=RB.LIMITS[t]['arm']; T=d/SPEED; best=None
    for a in np.linspace(lo,hi,41):
        e,p=elev(t,a); need=np.degrees(np.arctan2(2.05-p[2]+4.905*T*T,d)); c=abs(e-need)
        if best is None or c<best[0]: best=(c,float(a))
    return best[1]
EV=[]
for al in PLAN:
    for t,k,f,g,how,c,fc in PLAN[al]:
        if f in HA.get('skip',{}).get(al,[]): continue
        w=at(t,g); e=dict(t=t,al=al,k=k,f=f,g=g,how=how); EV.append(e)
        if k=='speaker':
            u=SPK[al]-w[:2]; d=np.linalg.norm(u); dh=float(wrap(np.degrees(np.arctan2(u[1],u[0]))-w[2])); T=max(4,int(round(d/SPEED*fps))); e['g']=g=min(g,f-10-T) if f-10-T>S0+4 else g; e['T']=T; e['d']=d
            if abs(dh)>50: print('  TURN',t,f,round(dh))
            own(t,g-6,g+3,0,0,dh if abs(dh)<=60 else 0); a=aim(t,max(1.,d)); ARM[t]+=[[g-16,0.],[g-5,a],[g+4,a],[g+16,0.]]
        else:
            q=min(((abs(wrap(h-w[2])),h) for h in (90,-90)),key=lambda z:z[0])[1]; dh=float(wrap(q-w[2])); dx=AMP[al][0]-w[0]; dy=WD-.47-w[1]
            if abs(dh)>50 or abs(dx)>.8 or abs(dy)>.8: print('  AMP far',t,f,round(dx,2),round(dy,2),round(dh))
            if abs(dx)<1.45 and abs(dy)<1.2: own(t,g-6,g+5,float(np.clip(dx,-1.3,1.3)),float(np.clip(dy,-.6,.6)),dh if abs(dh)<50 else 0)
            hi=RB.LIMITS[t]['arm'][1]; ARM[t]+=[[g-16,0.],[g-4,.9*hi],[g+5,.9*hi],[g+18,0.]]
for t,f0,f1,dx,dy,dh,*e in HA.get('own',[]): own(t,f0,f1,dx,dy,dh,*e)
F=np.arange(S0,S1+1)
for t in W:
    num=np.zeros((N,3)); den=np.zeros(N)
    for T,f0,f1,dx,dy,dh,e in fix:
        if T!=t: continue
        u=smooth((F-(f0-e))/e)*smooth(((f1+e)-F)/e); num+=u[:,None]*np.array([dx,dy,dh]); den+=u
    W[t]=W[t]+num/np.maximum(den,1)[:,None]
# robots do not go into one another
Z={t:np.zeros((N,3)) for t in W}                                   # height, pitch, roll
for t,rows in HA.get('climb',{}).items():
    from scipy.interpolate import PchipInterpolator as PI
    r=np.array(rows,float); Z[t]=PI(r[:,0],r[:,1:4])(np.clip(F,r[0,0],r[-1,0]))
def sat(a,b,h=.435):
    ax=[]; q=[]
    for w in(a,b):
        r=np.radians(w[2]); u=np.array([np.cos(r),np.sin(r)]); v=np.array([-u[1],u[0]]); ax+=[u,v]; q.append(np.array([w[:2]+i*u*h+j*v*h for i in(-1,1) for j in(-1,1)]))
    best=None
    for n in ax:
        p,s=q[0]@n,q[1]@n; o=min(p.max(),s.max())-max(p.min(),s.min())
        if o<=0: return None
        if best is None or o<best[0]: best=(o,n if (b[:2]-a[:2])@n>0 else -n)
    return best
import itertools
for it in range(14):
    push={t:np.zeros((N,2)) for t in W}; worst=0; who={}
    for a,b in itertools.combinations(W,2):
        near=np.flatnonzero((np.linalg.norm(W[a][:,:2]-W[b][:,:2],axis=1)<1.25)&(abs(Z[a][:,0]-Z[b][:,0])<.6))
        for i in near:
            s=sat(W[a][i],W[b][i])
            if s: worst=max(worst,s[0]); who.setdefault((a,b),[]).append((round(float(s[0]),2),int(i+S0))); wa,wb=(0,1.1) if Z[a][i,0]>.02 and Z[b][i,0]<=.02 else (1.1,0) if Z[b][i,0]>.02 and Z[a][i,0]<=.02 else (.55,.55); push[a][i]-=s[1]*s[0]*wa; push[b][i]+=s[1]*s[0]*wb
    for t in W:
        m=push[t]; k=G(m,8,axis=0); W[t][:,:2]+=np.where(abs(k)>abs(m),k,.5*(k+m)); W[t][:,:2]=np.clip(G(W[t][:,:2],1.5,axis=0),.42,[L-.42,WD-.42])
    print('overlap',it,round(worst,2)) if it%4==0 or it==13 else 0
print({k:(max(v),len(v)) for k,v in who.items() if max(v)[0]>.06})
# --- notes ------------------------------------------------------------------------------------------------------------------
NOTES=json.load(open(O+'notes.json')); START=[tuple(p) for p in F24.floor_notes()]; ROWS=[]; used=set()
def frontpick(t,f):
    w=at(t,f); a=np.radians(w[2]+RB.INTAKE_SIDE[t]); return [float(w[0]+.56*np.cos(a)),float(w[1]+.56*np.sin(a))]
def finish(rows,e):
    """the held note leaves at e['g']"""
    t,g,al=e['t'],e['g'],e['al']; rows[-1]['f'][1]=g
    if e['k']=='speaker':
        s=1 if al=='blue' else -1; x=SPK[al][0]; y=5.548+RNG.uniform(-.24,.24); T=e['T']; z=2.06+RNG.uniform(-.02,.03)
        rows.append(dict(f=[g+T,g+T],at=[x+s*.36,y,z],tilt=.25,turn=0 if s<0 else np.pi,hop=round(4.905*(T/fps)**2/4*1.0,3),fly=1)); rows.append(dict(f=[g+T+3,g+T+3],at=[x-s*.30,y,1.75],tilt=.5,turn=0 if s<0 else np.pi,fly=1)); rows.append(dict(f=[g+T+4,S1+9],gone=1))
    else:
        x,y=AMP[al]; rows.append(dict(f=[g+9,g+9],at=[x,WD+.06,.98],tilt=1.3,turn=np.pi/2,hop=.10)); rows.append(dict(f=[g+16,g+16],at=[x,WD+.10,.62],tilt=1.35,turn=np.pi/2)); rows.append(dict(f=[g+17,S1+9],gone=1))
def firsttouch(p,f0):
    for f in range(max(f0,S0),S1):
        for t in W:
            if np.linalg.norm(at(t,f)[:2]-p)<.52 : return f,t
    return S1+9,None
# floor notes at the start: until seen gone, or until a robot drives over them
pool=[]
for p in START:
    n=next((i for i,q in enumerate(NOTES) if q['a']<=S0+80 and np.hypot(q['x']-p[0],q['y']-p[1])<.45),None); last=NOTES[n]['b'] if n is not None else S0
    f,t=firsttouch(np.array(p[:2]),last-10); pool.append(dict(p=[float(p[0]),float(p[1])],a=S0-9,b=f,t=t,i=n,start=1))
for i,q in enumerate(NOTES):
    if any(o['i']==i for o in pool): continue
    prev=next((o for o in pool if not o.get('start') and np.hypot(o['p'][0]-q['x'],o['p'][1]-q['y'])<.22 and 0<=q['a']-o['b']<500),None)
    if prev is not None and firsttouch(np.array(prev['p']),prev['b']+5)[0]>q['a']-5: prev['b']=q['b']; prev['i2']=prev.get('i2',[])+[i]; continue
    pool.append(dict(p=[q['x'],q['y']],a=q['a'],b=q['b'],i=i))
def chute(al,p,f):
    m=MOUTH[al]; j=RNG.uniform(-.2,.2,2); return [dict(f=[S0-9,f-26],gone=1),dict(f=[f-25,f-22],at=[float(m[0]+j[0]),float(m[1]-.1),float(m[2])],tilt=.6,turn=1.57),dict(f=[f,f],at=[*p])]
E_=sorted(EV,key=lambda e:e['g']); lastg={}; stat={}
for e in E_:
    t,g,how=e['t'],e['g'],e['how']; prev=lastg.get(t,S0); rows=None; k=how[0]
    if k=='preload': rows=[dict(f=[S0-9,g],held=t)]
    elif k=='note':
        o=next((o for o in pool if o['i']==how[2] or how[2] in o.get('i2',[])),None)
        if o and not o.get('used'): w=min(max(how[1],prev+8),g-10); o.update(used=1,take=(t,w,e)); rows=0
        else: k='none'
    if k=='none':                                                      # a start note on its way, else the source, else out of sight
        c=[(np.linalg.norm(at(t,f)[:2]-np.array(o['p'])),f,j) for j,o in enumerate(pool) if o.get('start') and not o.get('used') for f in range(prev+8,g-8,3) if abs(f-o['b'])<40]
        if c and min(c)[0]<.75: d,f,j=min(c); pool[j].update(used=1,take=(t,f,e)); rows=0; k='start'
        else: 
            r=range(prev+8,max(prev+9,g-10)); f=max(r,key=lambda f:np.linalg.norm(at(t,f+2)[:2]-at(t,f-2)[:2])); rows=[dict(f=[S0-9,f-1],gone=1),dict(f=[f,g],held=t)]
    if k=='source': w=min(max(how[1],prev+30),g-8); q=frontpick(t,w); rows=chute(e['al'],q,w-3)+[dict(f=[w+4,g],held=t)]
    stat[k]=stat.get(k,0)+1; lastg[t]=g
    if rows: finish(rows,e); ROWS.append(rows)
    e['got']=k
free=[]                                                                # notes lost from sight and not scored: they turn up again somewhere
for o in sorted(pool,key=lambda o:o['a']):
    p=o['p']
    if o.get('start'): rows=[dict(f=[S0-9,o['b']],at=p)]
    else:
        src=next((al for al in SRC if np.linalg.norm(SRC[al]-p)<2.9),None); c=[z for z in free if z[0]<o['a']-12]
        if c: z=max(c,key=lambda z:z[0]); free.remove(z); rows=z[1]; rows.append(dict(f=[o['a'],o['b']],at=p,hop=.05))
        elif src: rows=chute(src,p,o['a'])+[]; rows[-1]['f'][1]=o['b']
        else:
            t=min(W,key=lambda t:np.linalg.norm(at(t,o['a']-6)[:2]-p)); rows=[dict(f=[S0-9,o['a']-14],gone=1),dict(f=[o['a']-13,o['a']-12],held=t),dict(f=[o['a'],o['b']],at=p,hop=.15)]
    if o.get('used'):
        t,w,e=o['take']; w=max(w,rows[-1]['f'][0]+2); rows[-1]['f'][1]=max(rows[-1]['f'][0],w-4); rows.append(dict(f=[w+4,e['g']],held=t)); finish(rows,e)
    else:
        rows[-1]['f'][1]=max(o['b'],rows[-1]['f'][0]); 
        if o['b']<S1-30 and firsttouch(np.array(p),o['b']-8)[0]<o['b']+40: free.append((o['b'],rows))
    ROWS.append(rows)
for t,a,b in HA.get('holds',[]): ROWS.append([dict(f=[S0-9,a-1],gone=1),dict(f=[a,min(b,S1+9)],held=t)])
for r in ROWS:
    if r[-1]['f'][1]<S1 and 'at' in r[-1]: r[-1]['f'][1]=S1+9            # stays where it was seen last, unless pushed
print('notes',len(ROWS),'fetched',stat,'unexplained losses',len(free))
# --- bar, clock, file ----------------------------------------------------------------------------------------------------------
def clock(f):
    if f<=V['auto_end']: s=15-(f-V['match_start'])/fps
    elif f<V['teleop_start']: s=0
    else: s=135-(f-V['teleop_start'])/fps
    s=max(0,int(np.ceil(s-1e-6))); s=min(s,135) ; return f'{s//60}:{s%60:02d}'
CK=[]
for f in range(S0-9,S1+10):
    c=clock(max(f,S0))
    if not CK or CK[-1][1]!=c: CK.append([f,c])
fr=sorted({f for al in('red','blue') for f,_ in VAL[M][al]}); val=lambda al,f:[v for g,v in VAL[M][al] if g<=f][-1]
BAR=[[f if f>S0+1 else S0-9,dict(red=val('red',f),blue=val('blue',f))] for f in fr]
def curve(rows):
    rows=sorted(rows); out=[]
    for i,(f,v) in enumerate(rows):
        if v==0. and any(g0<=f<=g1 for g0,g1 in BUSY): continue
        if out and f<=out[-1][0]: 
            if abs(v)>abs(out[-1][1]): out[-1][1]=v
            continue
        out.append([int(f),round(float(v),2)])
    return out
spec=json.load(open(D+'cfg.json')); spec.update(match=M,auto_until=V['teleop_start'],clip=[S0,S1+1],fps=30,bar=BAR,clock=CK,amp=VAL[M]['amp'],notes=ROWS,robots={})
for t in TEAMS:
    BUSY=[(e['g']-5,e['g']+4) for e in EV if e['t']==t]; k=[0]
    X=np.c_[W[t],Z[t]]; i=0
    while i<N-1:                                                      # keep a key where straight lines would leave the path by 4 mm or .25 degrees
        j=min(i+2,N-1); 
        while j+1<N and j-i<12:
            u=(np.arange(i,j+2)-i)/(j+1-i); 
            if (abs(X[i]+(X[j+1]-X[i])*u[:,None]-X[i:j+2])>[.004,.004,.25,.004,.3,.3]).any(): break
            j+=1
        k.append(j); i=j
    x=X[k]; x=x if abs(Z[t]).max()>0 else x[:,:3]
    spec['robots'][t]=dict(path=[[int(F[i]),*np.round(v,3).tolist()] for i,v in zip(k,x)],arm=curve(ARM[t]+HA.get('arm',{}).get(t,[])),**({'lift':HA['lift'][t]} if t in HA.get('lift',{}) else {}),**({'intake':HA['intake'][t]} if t in HA.get('intake',{}) else {}))
rnd=lambda o:round(float(o),3) if isinstance(o,(float,np.floating)) else int(o) if isinstance(o,np.integer) else {k:rnd(v) for k,v in o.items()} if isinstance(o,dict) else [rnd(v) for v in o] if isinstance(o,(list,tuple)) else o
json.dump(rnd(spec),open(O+'motion.json','w')); print('events',len(EV),os.path.getsize(O+'motion.json')//1000,'kB'); json.dump([dict(e,how=list(map(str,e['how']))) for e in rnd(EV)],open(O+'events.json','w')); json.dump({t:np.round(w,4).tolist() for t,w in W.items()},open(O+'Wfinal.json','w'))
