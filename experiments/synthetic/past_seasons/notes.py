"""notes lying on the floor in the real video: orange blobs that stay in one place -> [first, last, x, y]"""
from pm import *
c=cv2.VideoCapture(VID); c.set(1,S0-6); DET=[]
def ring(x,y,n=24):
    a=np.linspace(0,2*np.pi,n,endpoint=False); return np.c_[x+.178*np.cos(a),y+.178*np.sin(a),np.full(n,.03)]
def floor(k,uv):
    c_=CAM[k]; Rm=SC.rodrigues(c_['rvec']); d=SC.cam_rays(c_,np.atleast_2d(uv))@Rm; t=(.03-EYE[k][2])/d[:,2]; return EYE[k]+d*t[:,None],t
for f in range(S0-6,S1+1):
    ok,im=c.read()
    if (f-S0)%3: continue
    h,s,v=cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV)); m=((h>=4)&(h<=17)&(s>140)&(v>120)).astype('uint8')
    for k in ('field','red','blue'):
        b=C['boxes'][k]; z=np.zeros_like(m); z[b[1]:b[3],b[0]:b[2]]=m[b[1]:b[3],b[0]:b[2]]
        for q in C['cover']: z[q[1]:q[3],q[0]:q[2]]=0
        z=cv2.morphologyEx(z,cv2.MORPH_CLOSE,np.ones((3,3),'uint8')); n,l,st,ce=cv2.connectedComponentsWithStats(z,connectivity=8)
        for i in range(1,n):
            x,y,w,hh,a=st[i]
            if a<14 or w<7: continue
            uv=[x+w/2,y+hh/2]; p,t=floor(k,uv); p=p[0]
            if t[0]<0 or not(.15<p[0]<L-.15 and .15<p[1]<WD-.15): continue
            r=SC.project(CAM[k],ring(p[0],p[1])); W=np.ptp(r[:,0]); H=np.ptp(r[:,1])
            if not(.72*W<w<1.4*W and .55*H-2<hh<1.5*H+3): continue
            DET.append((f,k,float(p[0]),float(p[1]),float(w/W)))
print(len(DET))
# static clusters
TR_=[]
for f,k,x,y,q in DET:
    tol=.12 if k!='field' else .16; best=None
    for t in TR_:
        if f-t['f'][-1]<=150 and np.hypot(x-t['x'],y-t['y'])<tol+.05: best=t; break
    if best is None: TR_.append(dict(f=[f],x=x,y=y,k={k:1},P=[(x,y)])); continue
    t=best; t['P'].append((x,y)); t['f'].append(f); t['k'][k]=t['k'].get(k,0)+1; t['x'],t['y']=np.median(np.array(t['P'][-40:]),0)
out=[dict(a=t['f'][0],b=t['f'][-1],n=len(set(t['f'])),x=round(float(t['x']),2),y=round(float(t['y']),2),k=t['k']) for t in TR_ if len(set(t['f']))>=5]
out.sort(key=lambda t:t['a']); json.dump(out,open(O+'notes.json','w'))
for t in out: print(t['a'],t['b'],t['n'],(t['x'],t['y']),t['k'])
