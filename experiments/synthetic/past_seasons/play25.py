"""play25.py MATCH: W.json + plan.json -> motion.json (y2025/clip25.py): paths kept apart, lifts, arms, intakes and every piece from start to end"""
from path25 import *; import apart25
RNG=np.random.default_rng(25); W={t:np.array(w) for t,w in json.load(open(O+'W.json')).items()}
at=lambda t,f:W[t][min(max(int(f),S0),S1)-S0]
EIN='cmptx' in M; REST={t:((PL[t]['stow'][0],PL[t]['stow'][1]) if t in PL else {'2056':(0,-80),'4678':(0,-82),'4476':(.3,-10),'1285':(.235,44)}.get(t,(0,0))) for t in TEAMS}
REST.update({'2910':(.08,34),'1323':(.04,66),'2073':(.15,45)} if EIN else {})
UP={'2910':50,'1323':50,'4272':76,'2073':5,'4414':15,'1690':79,'2056':80,'7902':-78}; DOWN={'2073':-16,'2056':-30,'7902':-78,'3683':0,'4476':0,'1285':0,'4678':0}
SIDE=getattr(R25,'INTAKE_SIDE',{'2056':180}); GROUND=set(TEAMS) if EIN else {'2056'}
def smooth(u): u=np.clip(u,0,1); return u*u*(3-2*u)
fix=[]
def own(t,f0,f1,dx,dy,dh,e=22): fix.append((t,f0,f1,dx,dy,dh,e))
ACT={t:[] for t in TEAMS}                                                     # (kind, frame, lift, arm)
for al in COR:
    for e in COR[al]:
        t,g,s=e['t'],e['g'],e['s']; w=at(t,g); d=np.array(s[:2])-w[:2]; n=np.linalg.norm(d); d=d*min(1,1.5/max(n,1e-6)); dh=float(wrap(s[2]-w[2]))
        if abs(dh)>75: print('  TURN',t,g,round(dh))
        own(t,g-6,g+6,*d,dh,e=22 if n<.7 and abs(dh)<70 else 36); ACT[t].append(('score',g,s[3],s[4],e))
    for t,f,gn,gt,i,cn,dd in ALG[al][3]:
        p,o,l,a,x=algstand(t,al,i); w=at(t,gt)
        if o is not None: q=p[:2]+o*x; h=np.degrees(np.arctan2(-o[1],-o[0]))
        else: u=(w[:2]-p[:2])/np.linalg.norm(w[:2]-p[:2]); q=p[:2]+u*x; h=np.degrees(np.arctan2(-u[1],-u[0]))
        dh=float(wrap(h-w[2])); 
        if abs(dh)>75: print('  TURN take',t,gt,round(dh))
        own(t,gt-5,gt+5,*(q-w[:2]),dh,e=22 if abs(dh)<70 else 36); ACT[t].append(('take',gt,l,a,i))
        if (al,f) in PROC:
            w=at(t,gn); h=-90. if al=='blue' else 90.; dh=float(wrap(h-w[2])); l,a,xx,_=hold(t,.55,'algae',None,far=.3); own(t,gn-5,gn+6,*(PRC[al]-w[:2]),dh if abs(dh)<70 else 0); ACT[t].append(('net',gn,l,a,i)); continue
        if cn>1.0 and M=='2025oncmp_f1m2':
            l,a,xx,_=hold(t,1.9,'algae','net',far=.1); ACT[t].append(('net',gn,l,a,i)); print('  thrown from afar',t,gn,at(t,gn)[:2].round(1)); continue
        w=at(t,gn); side=-1 if w[0]<8.774 else 1; l,a,xx,_=hold(t,2.45,'algae','net',far=.1); X=8.774+side*max(.62,min(xx+.1,1.0)); h=0. if side<0 else 180.; dh=float(wrap(h-w[2])); back=abs(dh)>115; own(t,gn-5,gn+6,X-w[0],0,(float(wrap(dh-180)) if back else dh) if abs(abs(dh)-90)>20 else 0); ACT[t].append(('net',gn,l,a,i))
F_=np.arange(S0,S1+1)
for t in W:
    num=np.zeros((N,3)); den=np.zeros(N)
    for T,f0,f1,dx,dy,dh,e in fix:
        if T!=t: continue
        u=smooth((F_-(f0-e))/e)*smooth(((f1+e)-F_)/e); num+=u[:,None]*np.array([dx,dy,dh]); den+=u
    W[t]=W[t]+num/np.maximum(den,1)[:,None]
Z={t:np.zeros((N,3)) for t in W}
for t,rows in HA.get('climb',{}).items(): r=np.array(rows,float); Z[t]=PI(r[:,0],r[:,1:4])(np.clip(F_,r[0,0],r[-1,0]))
G_,worst=apart25.apart({t:W[t].copy() for t in W}); print('apart, left over',round(float(worst),3))
for t in W:
    d=np.linalg.norm((G_[t]-W[t])[:,:2],axis=1); W[t]=savgol_filter(G_[t],9,2,axis=0); v=np.linalg.norm(W[t][5:,:2]-W[t][:-5,:2],axis=1)*6
    print('  ',t,'moved at most',d.max().round(2),'at',int(d.argmax())+S0,'over 20 cm',int((d>.2).sum()),'| top',round(float(v.max()),1),'m/s at',int(v.argmax())+S0,'over 5.2:',int((v>5.2).sum()),'| turn',round(float(np.abs(np.diff(W[t][:,2])).max()*30)),'deg/s')
PIECES=[]; R_=float(F25.CORAL_R)
def fwd(w,d,side=0): a=np.radians(w[2]+side); return [float(w[0]+d*np.cos(a)),float(w[1]+d*np.sin(a))]
# algae
def back(al,f,gn,y):
    o='red' if al=='blue' else 'blue'; h=next((k for k,v in HUM[o].items() if v==f),None); x=float(PRC[al][0])
    if h is None: return [dict(f=[gn+12,S1+6],at=[x,y,.25])]
    return [dict(f=[gn+12,max(gn+13,h-62)],at=[x,y,.25]),dict(f=[max(gn+20,h-44),max(gn+21,h-30)],at=[x+.4*(1 if al=='blue' else -1),y,1.75]),dict(f=[max(gn+24,h-4),S1+6],at=[8.70 if al=='blue' else 8.85,.9 if al=='blue' else WD-.9,2.16],hop=1.1)]
NETX=[(8.62,.35),(8.93,.62),(8.60,1.05),(8.95,1.35),(8.66,1.75),(8.94,2.10),(8.62,2.45),(8.92,2.80),(8.66,3.2)]; cnt={'red':0,'blue':0}
for al in ALG:
    for t,f,gn,gt,i,cn,dd in sorted(ALG[al][3],key=lambda e:e[2]):
        x,y=NETX[cnt[al]%9]; cnt[al]+=1; y=y if al=='red' else 8.052-y; p=(RA[al][i] if i<6 else np.r_[ST[i-6][:2],F25.CORAL_L+F25.ALGAE_R-.012]); rest=[x+float(RNG.uniform(-.04,.04)),y,2.13+float(RNG.uniform(0,.03))]
        if (al,f) in PROC:
            y=-.75 if al=='blue' else WD+.75; cnt[al]-=1; q=(RA[al][i] if i<6 else np.r_[ST[i-6][:2],F25.CORAL_L+F25.ALGAE_R-.012]); PIECES.append(dict(kind='algae',note=f'{t} puts it in the processor',steps=[dict(f=[S0-6,gt-4],at=[round(float(v),3) for v in q]),dict(f=[gt+3,gn],held=t),*back(al,f,gn,y)])); continue
        PIECES.append(dict(kind='algae',note=f'{t} scores it in the net',steps=[dict(f=[S0-6,gt-4],at=[round(float(v),3) for v in p]),dict(f=[gt+3,gn],held=t),dict(f=[gn+17,S1+6],at=rest,hop=.5)]))
used={(al,e[4]) for al in ALG for e in ALG[al][3]}
for al in RC:
    for i in range(6):
        if (al,i) not in used: PIECES.append(dict(kind='algae',note='stays on the reef',steps=[dict(f=[S0-6,S1+6],at=[float(v) for v in RA[al][i]])]))
taken={e[4]-6:(e[3],e[0]) for al in ALG for e in ALG[al][3] if e[4]>=6}
for i in range(6):
    if i not in taken: PIECES.append(dict(kind='algae',note='stays on its stand',steps=[dict(f=[S0-6,S1+6],at=[float(ST[i][0]),float(ST[i][1]),float(F25.CORAL_L+F25.ALGAE_R-.012)])]))
# coral that is scored
STN={'red':[(np.array([16.697,.655]),(17.0,.36)),(np.array([16.697,7.397]),(17.05,7.72))],'blue':[(np.array([.851,.655]),(.55,.36)),(np.array([.851,7.397]),(.5,7.72))]}
kinds={}; standcoral={i:None for i in range(6)}
def ax(v): return [round(float(np.cos(v)),3),round(float(np.sin(v)),3),0]
for t in TEAMS:
    E=sorted([a for a in ACT[t] if a[0]=='score'],key=lambda a:a[1]); last=S0-40; tk=[(a[1]-14,next(b[1] for b in sorted(ACT[t],key=lambda q:q[1]) if b[0]=='net' and b[1]>a[1])+18) for a in ACT[t] if a[0]=='take']
    for n,a in enumerate(E):
        f,e=a[1],a[4]; s=e['s']; end=dict(node=[e['al'],e['n'],e['lv']]) if (e:={**e,'al':AL[t]})['lv']>1 else dict(at=[round(s[5][0],3),round(s[5][1],3),.565],axis=[round(float(-np.sin(np.radians(s[2]))),3),round(float(np.cos(np.radians(s[2]))),3),.05])
        lo=last+16; free=[g for g in range(max(lo,S0+16),f-16) if all(not(p<=g<=q) for p,q in tk)]; st=None
        if n==0 and f<S0+190: st=[dict(f=[S0-6,f],held=t)]; k='preload'
        elif free:
            g=np.array(free); X=W[t][g-S0]; c=min(((float(np.linalg.norm(X[:,:2]-c,axis=1).min()),int(g[np.linalg.norm(X[:,:2]-c,axis=1).argmin()]),m) for c,m in STN[AL[t]]),key=lambda q:q[0])
            busy=[(p,q) for p,q in tk if c[1]<=p<f]
            if c[0]<1.25 and not busy and (t not in GROUND or RNG.random()<.55):
                h=min(16,max(6,(f-c[1])//3)); x=at(t,c[1]); mx,my=c[2]; u=np.array([mx,my])-x[:2]; u/=np.linalg.norm(u); q1=x[:2]+u*.40; st=[dict(f=[c[1]-14,c[1]-14],at=[mx,my,1.04],axis=[round(float(-u[0]),3),round(float(-u[1]),3),-.3]),dict(f=[c[1]-4,c[1]-4],at=[*np.round(q1,3).tolist(),.95],axis=[round(float(-u[0]),3),round(float(-u[1]),3),-.6]),dict(f=[c[1]+h,f],held=t)]; k='station'
            else:                                                             # off the floor: thrown in earlier, lies there, taken in passing
                v=np.linalg.norm(W[t][np.minimum(g+3,S1)-S0,:2]-W[t][g-3-S0,:2],axis=1)*5; r=np.linalg.norm(X[:,:2]-RC[AL[t]],axis=1); P_=np.array([fwd(x,.62,SIDE.get(t,0)) for x in X]); inside_=(P_[:,0]>.5)&(P_[:,0]<L-.5)&(P_[:,1]>.4)&(P_[:,1]<WD-.4)&(np.linalg.norm(P_-RC[AL[t]],axis=1)>1.05)&(abs(P_[:,0]-8.774)>1.0)
                q=int(g[(-.5*np.minimum(r,3.2)+.12*v+5*~inside_+.002*abs(g-(lo+f-16)/2)).argmin()]); p=P_[list(g).index(q)]; m=min(STN[AL[t]],key=lambda c:np.linalg.norm(c[0]-p))[1]; far=np.linalg.norm(p-np.array(m)); land=max(S0-5,min(q-14,int(q-RNG.integers(20,420)))); busy=[(a_,b_) for a_,b_ in tk if q<=a_<f]
                st=([dict(f=[land-34,land-34],at=[*m,1.35],axis=[.8,-.5,.3])] if land-34>S0 else [])+[dict(f=[land if land-34>S0 else S0-6,q-2],at=[round(float(p[0]),3),round(float(p[1]),3),R_],axis=ax(RNG.uniform(0,6)),**({'hop':.35} if land-34>S0 else {}))]
                if busy: b=max(b_ for a_,b_ in busy); st+=[dict(f=[q+10,min(b,f-10)],stow=t),dict(f=[min(b+10,f-4),f],held=t)]
                else: st.append(dict(f=[q+9,f],held=t))
                ACT[t].append(('floorcoral',q,0,0,None)); k='floor'
        else: st=[dict(f=[max(last+6,S0-6),max(last+6,S0-6)],stow=t),dict(f=[max(last+12,f-14),f],held=t)]; k='tight'
        kinds[k]=kinds.get(k,0)+1; PIECES.append(dict(kind='coral',note=f"{t} scores it on level {e['lv']}",steps=st+[dict(f=[f+7,S1+6],**end)])); last=f
print('coral from',kinds)
# coral lying about: the six under the algae stands and some thrown in, pushed about by robots that come by
def close(xy,f0,f1):
    g=np.arange(max(f0,S0),min(f1,S1)+1); d=np.min([np.linalg.norm(W[t][g-S0,:2]-np.array(xy),axis=1) for t in W],axis=0); i=np.flatnonzero(d<.60); return (int(g[i[0]]) if len(i) else None)
def wander(f,xy,first):
    st=first; a=RNG.uniform(0,6)
    for _ in range(60):
        g=close(xy,f+3,S1)
        if g is None: break
        T=min(W,key=lambda t:np.linalg.norm(at(t,g)[:2]-xy)); v=at(T,g+6)[:2]-at(T,g-3)[:2]; n=np.linalg.norm(v); v=v/n if n>.03 else (np.array(xy)-at(T,g)[:2])/max(np.linalg.norm(np.array(xy)-at(T,g)[:2]),.01); s=np.array([-v[1],v[0]])*np.sign(np.dot([-v[1],v[0]],np.array(xy)-at(T,g)[:2])+1e-6)
        q=np.array(xy)+.45*v+.55*s; q=np.clip(q,[.35,.35],[L-.35,WD-.35])
        for c in RC.values():
            d=q-c; r=np.linalg.norm(d); q=c+d/r*1.12 if r<1.12 else q
        st[-1]['f'][1]=max(g-1,st[-1]['f'][0]); f=g+13; a+=RNG.uniform(.5,1.6); xy=q; st.append(dict(f=[f,f],at=[round(float(q[0]),3),round(float(q[1]),3),R_],axis=ax(a)))
        if f>=S1-4: break
    st[-1]['f'][1]=max(S1+6,f); return st
for i in range(6):
    x,y=float(ST[i][0]),float(ST[i][1]); g=close((x,y),S0,S1); g=taken[i][0]+4 if i in taken and (g is None or g<taken[i][0]) else g; first=[dict(f=[S0-6,(g or S1+6)-1 if g else S1+6],at=[x,y,float(F25.CORAL_L/2)],axis=[0,0,1])]
    if g and g<S1-20: q=[x+RNG.uniform(-.25,.25),y+RNG.uniform(-.25,.25)]; first.append(dict(f=[g+9,g+9],at=[round(q[0],3),round(q[1],3),R_],axis=ax(RNG.uniform(0,6)))); first=wander(g+9,np.array(q),first)
    PIECES.append(dict(kind='coral',note='stood under an algae at the start',steps=first))
for al in RC:
    for k in range(HA.get('loose',{}).get(al,9)):
        m=STN[al][k%2][1]; f=int(RNG.integers(TS,S1-700)); s=1 if m[0]<9 else -1; q=np.array([m[0]+s*RNG.uniform(.9,3.4),np.clip(m[1]+(1 if m[1]<4 else -1)*RNG.uniform(.2,2.6),.4,WD-.4)])
        if np.linalg.norm(q-RC[al])<1.3: q[1]=.8 if m[1]<4 else WD-.8
        PIECES.append(dict(kind='coral',note='thrown in and left',steps=wander(f+34,q,[dict(f=[f,f],at=[*m,1.35],axis=[.8,-.5,.3]),dict(f=[f+34,f+34],at=[round(float(q[0]),3),round(float(q[1]),3),R_],axis=ax(RNG.uniform(0,6)),hop=.35)])))
# lifts, arms, intakes
def curves(t):
    A=sorted(ACT[t],key=lambda a:a[1]); r=REST[t]; out_=[(S0-4,*r)]; up=UP.get(t,0); dn=DOWN.get(t,-20); I_=[[S0-4,up]]
    top=R25.TOP_LIFT[t]; al_r=(max(r[0],.05),r[1]) ; MV=[a for a in A if a[0]!='floorcoral']
    for i,a in enumerate(MV):
        k,g,l,ar=a[:4]; pre=11 if k=='score' else 8; ks=[(g-pre,min(l+(.06 if k=='score' else 0),top),ar),(g-2,l,ar),(g+7,l,ar)]; e=out_[-1][0]
        if g-pre-26>e+3: out_.append((g-pre-26,*r))
        out_+= [q for q in ks if q[0]>out_[-1][0]+1]
        nx=MV[i+1][1]-11 if i+1<len(MV) else S1
        if g+30<nx-16: out_.append((g+28,*r))
    for a in A:
        if a[0]=='floorcoral': I_+=[[q,v] for q,v in ((a[1]-22,up),(a[1]-9,dn),(a[1]+4,dn),(a[1]+16,up)) if q>I_[-1][0]]
    o=dict(lift=[[int(q[0]),round(float(q[1]),3)] for q in out_],arm=[[int(q[0]),round(float(q[2]),2)] for q in out_],intake=I_)
    for j in('lift','arm','intake'):
        h=HA.get(j,{}).get(t)
        if h: o[j]=[q for q in o[j] if q[0]<h[0][0]-8]+h
    return o
robots={}
for t in TEAMS:
    X=np.c_[W[t],Z[t]] if np.abs(Z[t]).max()>0 else W[t]; X=np.c_[W[t],Z[t][:,0]] if np.abs(Z[t]).max()>0 else W[t]
    robots[t]=dict(path=[[f,*[round(float(v),4) for v in X[f-S0]]] for f in range(S0,S1+1,2)],**curves(t))
b=bar(M,O); ks=['red','blue','red_coral','red_algae','blue_coral','blue_algae']; cuts=sorted({f for k in ks for f,_ in b[k]}); BAR=[[f,{k:[v for g,v in b[k] if g<=f][-1] for k in ks}] for f in cuts]
def clock(f):
    s=15-(f-S0)/I['fps'] if f<=AE else 0 if f<TS else 135-(f-TS)/I['fps']; s=max(0,int(np.ceil(s-1e-6))); s=min(135,s); return f'{s//60}:{s%60:02d}'
CK=[]
for f in range(S0,S1+8):
    c=clock(f)
    if not CK or CK[-1][1]!=c: CK.append([f,c])
spec=json.load(open(D+'cfg.json')); spec.update(match=M,note='Robot paths: the past-season tracks, refined on the bumpers; lifts, arms and pieces worked out from the bar and the paths by code, looked over by Claude.',clip=[S0,S1+1],clock=CK,bar=BAR,robots=robots,reef=dict(red={},blue={}),net=[],pieces=PIECES)
bad=0
for p in PIECES:
    s=[tuple(q['f']) for q in p['steps']]
    for x,y in zip(s,s[1:]):
        if y[0]<=x[1] or x[1]<x[0]: bad+=1; print('  ORDER',p['note'],x,y) if bad<14 else 0
def mini(o): return round(float(o),4) if isinstance(o,(float,np.floating)) else int(o) if isinstance(o,np.integer) else {k:mini(v) for k,v in o.items()} if isinstance(o,dict) else [mini(v) for v in o] if isinstance(o,(list,tuple)) else o
json.dump(mini(spec),open(O+'motion.json','w')); json.dump({t:np.round(w,4).tolist() for t,w in W.items()},open(O+'Wfinal.json','w')); print(len(PIECES),'pieces, order faults',bad)
