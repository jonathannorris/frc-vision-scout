"""replace25.py MATCH TEAM VIEW places.json fronts.json : put a robot back where the real one is when the track sat on something else.
places.json: {"frame": [x, y]}, the middle of the bumpers in pixels of that end view (VIEW: red or blue), read by eye every 10 to 20 pictures
fronts.json: [[frame, heading in degrees], ...], one or two sure ones, for the quarter turn
Refines each place on the bumper colour, takes the smoothest way through, and writes it into the match's fit_*.json and hand.json. Then path25.py, play25.py, coral25.py, splice25.py."""
import sys,os,json,glob; S=os.path.dirname(os.path.abspath(__file__))+'/'; sys.path.insert(0,S); M_,t,view=sys.argv[1:4]; PX={int(k):v for k,v in json.load(open(sys.argv[4])).items()}; FR=json.load(open(sys.argv[5])); sys.argv=[S+'fit.py',M_,'0','1']
src=open(S+'fit.py').read().split('\nP=tracks()')[0]; exec(src)
f0,f1=min(PX),max(PX); K=CAM[view]; bx=C['boxes'][view]; pos={}
depth=lambda x,y:(np.array([x,y,.12])@SC.rodrigues(K['rvec']).T+np.array(K['tvec']))[2]
for f,p in sorted(PX.items()):
    p=np.array(p,float)+[bx[0],bx[1]]; err=lambda q:np.sum((SC.project(K,np.array([[q[0],q[1],.12]]))[0]-p)**2)
    start=min((err((x,y)),x,y) for x in np.arange(.6,L-.5,.4) for y in np.arange(.5,WD-.4,.4) if depth(x,y)>.8)[1:]; pos[f]=minimize(err,start,method='Nelder-Mead').x
G_=np.arange(f0,f1+1,5); X0=np.stack([np.interp(G_,list(pos),[v[k] for v in pos.values()]) for k in(0,1)],1)
c=cv2.VideoCapture(VID); H=np.arange(0,90,7.5); A=np.zeros((len(G_),len(H),4)); 
for i,f in enumerate(G_):
    c.set(1,int(f)); im=c.read()[1]; MM=mask(im,AL[t])
    for j,h in enumerate(H):
        fn=lambda d:-score(np.array([X0[i,0]+d[0],X0[i,1]+d[1],h+d[2]*40]),MM,[view,'field'],[])+.25*(d[0]**2+d[1]**2)+.6*d[2]**2
        r=min((minimize(fn,np.array(s),method='Nelder-Mead',options=dict(xatol=.01,fatol=1e-3,maxfev=60,initial_simplex=np.array(s)+np.array([[0,0,0],[.15,0,0],[0,.15,0],[0,0,.1]]))) for s in([0,0,0],[.25,0,0],[-.25,0,0],[0,.25,0],[0,-.25,0])),key=lambda r:r.fun)
        d=r.x; A[i,j]=[X0[i,0]+d[0],X0[i,1]+d[1],h+d[2]*40,score(np.array([X0[i,0]+d[0],X0[i,1]+d[1],h+d[2]*40]),MM,[view,'field'],[])]
cost=-A[:,:,3]; D=cost[0].copy(); B=[]
for i in range(1,len(G_)):
    tu=np.abs((A[i,:,2][:,None]-A[i-1,:,2][None]+45)%90-45)/18.; m=np.linalg.norm(A[i,:,:2][:,None]-A[i-1,:,:2][None],axis=2)/.45
    T=D[None]+.35*np.clip(tu,0,2.5)**2*.5+.5*np.clip(m-.3,0,9)**2; B.append(T.argmin(1)); D=T.min(1)+cost[i]
j=int(D.argmin()); J=[j]
for b in B[::-1]: j=int(b[j]); J.append(j)
J=J[::-1]; R=np.array([A[i,k] for i,k in enumerate(J)]); hh=np.degrees(np.unwrap(np.radians(R[:,2]*4)))/4
R=np.c_[G_,R[:,:2],hh,R[:,3]]
P=tracks()[t]; X_,Y=base(P)
for p in sorted(glob.glob(O+'fit_*.json')):
    d=json.load(open(p))
    if t not in d: continue
    for r in d[t]:
        if f0<=r[0]<=f1: s=np.interp(r[0],R[:,0],R[:,4]); r[1:]=[0.,0.,float(np.interp(r[0],R[:,0],R[:,3])-Y[r[0]-S0]),float(s if s>.1 else 0.)]
    json.dump(d,open(p,'w'))
h=json.load(open(O+'hand.json')) if os.path.exists(O+'hand.json') else {}; q=[r for r in R if r[4]>.1 or r[0]%25==0]; e=h.setdefault(t,{})
e['xy']=sorted(e.get('xy',[])+[[f0,f1,[[int(r[0]),round(r[1],3),round(r[2],3)] for r in q[1:-1:2]]]]); e['front']=sorted(e.get('front',[])+FR); json.dump(h,open(O+'hand.json','w'))
for r in R: print(int(r[0]),r[1:3].round(2),round(r[3]),round(r[4],2),end=' | ')
