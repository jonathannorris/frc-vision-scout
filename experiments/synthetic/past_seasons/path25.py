"""2025: tracks + fits + the bar's events -> who scores what and where, full headings; writes W.json, plan.json"""
from pm import *; from ev25 import *; import importlib, itertools
from scipy.signal import savgol_filter
from scipy.ndimage import median_filter,gaussian_filter1d as G
from scipy.interpolate import PchipInterpolator as PI
from scipy.optimize import linear_sum_assignment
sys.path.insert(0,R+'experiments/synthetic/y2025'); import field25 as F25, build25 as B25, clip25 as C25
RM='robots25_einstein' if 'cmptx' in M else 'robots25'; R25=B25.robots(RM); C25.R25=R25
N=S1-S0+1; F=np.arange(S0,S1+1); HA=json.load(open(O+'hand.json')) if os.path.exists(O+'hand.json') else {}
AE=I['video_frames']['auto_end']; TS=I['video_frames']['teleop_start']
RC=F25.REEF; ST=[np.array(q,float) for q in F25.staged()]; RA={al:[np.array(q,float) for q in F25.reef_algae(al)] for al in('red','blue')}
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
    K=np.exp(-.5*((F[:,None]-q[:,0][None])/5.)**2)*w+1e-9; X=X+(K@q[:,1:3])/K.sum(1)[:,None]; q0=q[:,0].astype(int)
    for f0,f1,pts in HA.get(t,{}).get('xy',[]):
        z=np.array([(f0,*X[max(f0,S0)-S0])]+[tuple(v) for v in pts]+[(f1,*X[min(f1,S1)-S0])]) if f0>S0 else np.array([tuple(v) for v in pts]+[(f1,*X[min(f1,S1)-S0])])
        if f1>=S1: z=z[:-1]
        z=z[np.unique(z[:,0],return_index=True)[1]]; m=np.arange(max(int(z[0,0]),S0),min(int(z[-1,0]) if f1<S1 else S1,S1)+1); X[m-S0]=PI(z[:,0],z[:,1:])(np.minimum(m,z[-1,0]))
    X=np.clip(X,[.44,.44],[L-.44,WD-.44]); POS[t]=savgol_filter(X,13,2,axis=0); KEEP[t]=(q0,Y[q0-S0]+q[:,3],np.clip((q[:,4]-.12)/.4,0,1))
SPD={t:G(np.r_[0,np.linalg.norm(np.diff(POS[t],axis=0),axis=1)]*30,3) for t in TEAMS}
# --- the claw: where a piece is for every lift and arm
MD={t:R25.build(t) for t in TEAMS}; LOC={t:{j['name']:j['loc'] for j in m['joints']} for t,m in MD.items()}; _g={}
def grid(t,kind):
    if (t,kind) not in _g:
        lo,hi=R25.LIMITS[t]['arm'] if hasattr(R25,'LIMITS') else ((0,0) if t=='3683' else (-88,132)); A=np.arange(lo,hi+.1,2.); H=np.linspace(0,R25.TOP_LIFT[t],45)
        _g[t,kind]=(H,A,np.array([[C25.held(t,[0,0,0,0],R25.pose(t,h,a,0,LOC[t]),kind)[0] for a in A] for h in H]))
    return _g[t,kind]
PL=getattr(R25,'PLACE',{}); PREF={'4476':-30,'1285':20,'2056':40,'4678':0}
def hold(t,z,kind,lv=None,far=.1):
    """(lift, arm, forward) that puts a piece at height z; far: at least that far out"""
    H,A,Z=grid(t,kind); p=PL[t][lv][1] if t in PL and lv in PL[t] else PREF.get(t,20); x=Z[...,0]; c=3*abs(Z[...,2]-z)+.002*abs(A-p)[None]+8*np.clip(far-x,0,9)+.05*abs(x-max(far,.55)); i,j=np.unravel_index(c.argmin(),c.shape); return float(H[i]),float(A[j]),float(x[i,j]),float(Z[i,j,2]-z)
def out(al,n): a=np.asarray(F25.node(al,n,2)[1],float)[:2]; return a/np.linalg.norm(a)
NODE={al:[(out(al,n),{l:np.asarray(F25.node(al,n,l)[0],float) for l in(2,3,4)}) for n in range(12)] for al in RC}
def stand(t,al,lv,n):
    """where a robot stands to put a coral on branch n: x, y, heading, lift, arm, the coral's place"""
    if lv==1: a=np.radians(60*n); o=np.array([np.cos(a),np.sin(a)]); p=np.r_[RC[al]+.70*o,.60]
    else: o,q=NODE[al][n]; p=q[lv]
    rad=(p[:2]-RC[al])@o; l,a,x,e=hold(t,p[2]+(.05 if lv>1 else .06),'coral',f'L{lv}',far=1.285-rad); s=p[:2]+o*x; return [float(s[0]),float(s[1]),float(np.degrees(np.arctan2(-o[1],-o[0]))),l,a,p.tolist(),e]
def algstand(t,al,i):
    if i<6: p=RA[al][i]; o=p[:2]-RC[al]; o/=np.linalg.norm(o); far=1.285-np.linalg.norm(p[:2]-RC[al])
    else: p=np.r_[ST[i-6][:2],F25.CORAL_L+F25.ALGAE_R-.012]; o=None; far=.62
    l,a,x,e=hold(t,p[2],'algae',None,far=far); return p,o,l,a,x
CO,AL_=events(M,O,TS)
CO=[e for e in CO if e[1] not in HA.get('drop',{}).get(e[0],[])]             # counts on the bar that no robot can have scored then
def balance(c):
    n={2:0,3:0,4:0}; tot=len(c); cap=12
    for e in c:                                                            # no more than twelve branches a level
        for l in ([e[2]]+[q for q in(3,2) if q<e[2]]+[1]):
            if l==1 or n[l]<cap: e[2]=l; break
        if e[2]>1: n[e[2]]+=1
    return c
CO={al:balance([e for e in CO if e[0]==al]) for al in RC}; AL_={al:[e for e in AL_ if e[0]==al] for al in RC}
HUM={al:{int(k):v for k,v in HA.get('human',{}).get(al,{}).items()} for al in RC}; AL_={al:[e for e in AL_[al] if e[1] not in HUM[al]] for al in RC}   # thrown in by the human player, after the other side's processor
def quarter(t,f):
    a,h,c=KEEP[t]; m=(abs(a-f)<=8)&(c>.2); return float(np.median((h[m]-h[m][0]+45)%90-45+h[m][0])) if m.any() else None
PROC={(e[0],e[1]) for al in AL_ for e in AL_[al] if e[2]=='proc'}; PRC=dict(blue=np.array([5.987,.52]),red=np.array([11.561,WD-.52]))
def netcost(t,al,f):
    if (al,f) in PROC:
        r=np.arange(max(S0+20,f-40),min(S1,f-3)); c=np.linalg.norm(POS[t][r-S0]-PRC[al],axis=1)+.08*SPD[t][r-S0]+.003*abs(r-(f-12)); i=int(c.argmin()); return max(0.,float(c[i])-.25),int(r[i])
    r=np.arange(max(S0+20,f-46),min(S1,f-8)); X=POS[t][r-S0]; x=abs(abs(X[:,0]-8.774)-.95); y=np.clip((X[:,1]-3.7) if al=='red' else (4.35-X[:,1]),0,9); c=np.clip(x-.1,0,9)+y+.08*SPD[t][r-S0]+.003*abs(r-(f-24)); i=int(c.argmin()); return float(c[i]),int(r[i])
def algae(al):
    T=RED if al=='red' else BLUE; off=6+(0 if al=='blue' else 3); IT=list(range(6))+[off,off+1,off+2]; S={(t,i):algstand(t,al,i) for t in T for i in IT}; beam=[(0.,{t:S0+45 for t in T},frozenset(),[])]
    for _,f,k in AL_[al]:
        nb=[]
        for c0,last,used,h in beam:
            for t in T:
                if HA.get('who_algae',{}).get(al,{}).get(str(f),t)!=t: continue
                cn,g=netcost(t,al,f)
                if g<last[t]+30: cn+=2+(last[t]+30-g)*.05; g=max(g,last[t]+30)
                a=max(last[t]+8,g-420); r=np.arange(a,g-18)
                if not len(r): continue
                for i in IT:
                    if i in used: continue
                    p,o,l,ar,x=S[t,i]; X=POS[t][r-S0]
                    if o is not None: d=np.linalg.norm(X-(p[:2]+o*x),axis=1)
                    else: d=abs(np.linalg.norm(X-p[:2],axis=1)-x)*1.3
                    c=d+.05*SPD[t][r-S0]+.0006*(g-r); j=int(c.argmin()); nb.append((c0+cn+float(c[j]),{**last,t:g},used|{i},h+[(t,f,g,int(r[j]),i,round(cn,2),round(float(d[j]),2))]))
        nb.sort(key=lambda q:q[0]); beam=nb[:500]
    return beam[0]
ALG={al:algae(al) for al in RC}
for al in RC:
    for k_,e in enumerate(ALG[al][3]):
        o_=HA.get('algae',{}).get(f'{e[0]}:{e[1]}')
        if o_: ALG[al][3][k_]=(e[0],e[1],o_.get('gn',e[2]),o_.get('gt',e[3]),o_.get('i',e[4]),e[5],e[6])
def coral(al):
    T=RED if al=='red' else BLUE; busy={t:[(e[3]-12,e[2]+14) for e in ALG[al][3] if e[0]==t] for t in T}; force={int(k):v for k,v in HA.get('who',{}).get(al,{}).items()}
    def cost(t,f):
        r=np.arange(max(S0+8,f-26),min(S1-4,f+5)); d=abs(np.linalg.norm(POS[t][r-S0]-RC[al],axis=1)-1.36); c=np.clip(d-.06,0,9)+.07*SPD[t][r-S0]+.004*abs(r-(f-8))
        for a,b in busy[t]: c=c+5.*((r>a)&(r<b))
        i=int(c.argmin()); return float(c[i]),int(r[i])
    CC=[{t:cost(t,e[1]) for t in T} for e in CO[al]]; beam=[(0.,{t:S0-60 for t in T},{t:0 for t in T},[])]
    for e,cc in zip(CO[al],CC):
        nb=[]
        for c0,last,num,h in beam:
            for t in T:
                if e[1] in force and force[e[1]]!=t: continue
                c,g=cc[t]; gap=g-last[t]; need=44+sum(b-a for a,b in busy[t] if a>last[t] and b<g); p=0 if gap>need+25 else (need+25-gap)*.03 if gap>16 else 6+(16-gap)*.1
                nb.append((c0+c+p,{**last,t:max(g,last[t]+6)},{**num,t:num[t]+1},h+[(t,e[1],e[2],max(g,last[t]+6),round(c,2),round(p,2))]))
        nb.sort(key=lambda q:q[0]); beam=nb[:600]
    H=beam[0][3]; out_=[None]*len(H)
    col=[(lv,n) for lv in(2,3,4) for n in range(12)]+[(1,n) for n in range(6) for _ in range(8)]; S={}; C_=np.zeros((len(H),len(col)))
    for i,h in enumerate(H):                                                # one branch each, near where the robot stands; another level than the bar's points say costs
        t,g=h[0],h[3]; q=quarter(t,g)
        for j,(lv,n) in enumerate(col):
            if (t,lv,n) not in S: S[t,lv,n]=stand(t,al,lv,n)
            s=S[t,lv,n]; d=np.linalg.norm(POS[t][g-S0]-s[:2]); e=0 if q is None else abs((s[2]-q+45)%90-45); C_[i,j]=d+.5*max(0,d-.7)+.004*e+(0 if lv==h[2] else .5+.2*abs(lv-h[2]))
    for i,j in zip(*linear_sum_assignment(C_)): out_[i]=(col[j][1],S[H[i][0],col[j][0],col[j][1]],col[j][0])
    return [dict(t=h[0],f=h[1],lv=o[2],bar=h[2],g=h[3],n=o[0],s=o[1],c=h[4],gap=h[5],off=round(float(np.linalg.norm(POS[h[0]][h[3]-S0]-o[1][:2])),2)) for h,o in zip(H,out_)]
COR={al:coral(al) for al in RC}
if __name__=='__main__':
    for al in RC:
        print(al,'algae',round(ALG[al][0],1)); [print('   ',e) for e in ALG[al][3]]
        print(al,'coral, off by over .6 m:',sum(e['off']>.6 for e in COR[al]),'of',len(COR[al]),'other level',sum(e['lv']!=e['bar'] for e in COR[al]),{t:sum(e['t']==t for e in COR[al]) for t in(RED if al=='red' else BLUE)}); [print('   ',{k:e[k] for k in('t','f','g','lv','bar','n','c','gap','off')},'height',round(e['s'][6],2)) for e in COR[al] if e['off']>.6 or e['gap']>1 or abs(e['s'][6])>.08]
W={}; AS=json.load(open(O+'turns.json')) if os.path.exists(O+'turns.json') else {}
def heading(t,log=True):
    al=AL[t]; g,h,conf=KEEP[t]; keep=np.flatnonzero(conf>.2); anc=[(f,v,2.5) for f,v in AS.get(t,[])]+[(f,v,9.) for f,v in HA.get(t,{}).get('front',[])]
    anc+=[(e['g'],e['s'][2],1.6) for e in COR[al] if e['t']==t and e['off']<.7]
    for T,f,gn,gt,i,cn,d in ALG[al][3]:
        if T==t and (al,f) in PROC: anc.append((gn,-90. if al=='blue' else 90.,1.5))
        elif T==t and T!='2073': x=POS[t][gn-S0,0]; anc.append((gn,0. if x<8.774 else 180.,1.5 if cn<.6 else .1))
    for T,f,gn,gt,i,cn,d in ALG[al][3]:
        if T==t and d<.35: p=RA[al][i][:2] if i<6 else ST[i-6][:2]; u=p-POS[t][gt-S0]; anc.append((gt,float(np.degrees(np.arctan2(u[1],u[0]))),1.4))
    b=[];cst=None;prev=None
    for n,i in enumerate(keep):
        H=wrap(h[i]+90*np.arange(4)); e=np.zeros(4)
        for f,v,wt in anc:
            if abs(g[i]-f)<=5: e+=wt*(abs(wrap(H-v))>48)
        if cst is None: cst=e; b.append(np.zeros(4,int))
        else: dt=g[i]-prev[1]; Dl=abs(wrap(H[:,None]-prev[0][None,:])); c=(Dl/max(dt,4)/9.)**2*min(dt,12)/4*.8+(Dl>16*dt)*4.; tot=cst[None]+c; b.append(tot.argmin(1)); cst=tot.min(1)+e
        prev=(H,g[i])
    k=int(cst.argmin()); st=[k]
    for q in b[:0:-1]: k=int(q[k]); st.append(k)
    st=st[::-1]; U=np.degrees(np.unwrap(np.radians([wrap(h[i]+90*s) for i,s in zip(keep,st)]))); fk=g[keep]
    miss=[(int(f),round(v),round(float(wrap(np.interp(f,fk,U)-v)))) for f,v,_ in anc if abs(wrap(np.interp(f,fk,U)-v))>48]
    if log: print(t,'kept',len(keep),'of',len(g),'cost',round(float(cst.min()),1),'anchors missed',len(miss),'of',len(anc),miss)
    if HA.get(t,{}).get('yaw_only'): y0,y1=HA[t]['yaw'][0][0],HA[t]['yaw'][-1][0]; m=(fk<y0)|(fk>y1); fk,U=fk[m],U[m]
    for f,v in HA.get(t,{}).get('yaw',[]):
        m=abs(fk-f)>6; fk,U=fk[m],U[m]; j=np.searchsorted(fk,f); fk=np.insert(fk,j,f); U=np.insert(U,j,v+360*round((U[min(j,len(U)-1)]-v)/360))
    return G(PI(fk,U)(np.clip(F,fk[0],fk[-1])),2.5)
if __name__=='__main__':
    for t in TEAMS: W[t]=np.c_[POS[t],heading(t)]
    json.dump({t:np.round(w,4).tolist() for t,w in W.items()},open(O+'W.json','w')); json.dump(dict(coral=COR,algae={al:ALG[al][3] for al in ALG}),open(O+'plan.json','w'))
