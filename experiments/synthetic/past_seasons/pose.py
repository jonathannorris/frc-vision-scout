"""pose.py MATCH FRAME team,x,y,z,yaw,pitch,roll ... : bumper boxes of hanging robots drawn on the real frame -> m1/look/pose_FRAME.jpg (field crop x3 and end views)"""
from pm import *
f=int(sys.argv[2]); c=cv2.VideoCapture(VID); c.set(1,f); im=c.read()[1]; im=cv2.resize(im,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC); ctr=[]
def Rm(y,p,r):
    y,p,r=np.radians([y,p,r]); cy,sy,cp,sp,cr,sr=np.cos(y),np.sin(y),np.cos(p),np.sin(p),np.cos(r),np.sin(r)
    return np.array([[cy,-sy,0],[sy,cy,0],[0,0,1]])@np.array([[cp,0,sp],[0,1,0],[-sp,0,cp]])@np.array([[1,0,0],[0,cr,-sr],[0,sr,cr]])
for a in sys.argv[3:]:
    t,*v=a.split(','); x,y,z,h,p,r=map(float,v); S=.44; q=np.array([[i*S,j*S,k] for k in(.05,.19) for i,j in((1,1),(1,-1),(-1,-1),(-1,1))]); P=q@Rm(h,p,r).T+[x,y,z]
    for k in cams_at(f):
        if (P@SC.rodrigues(CAM[k]['rvec']).T+np.array(CAM[k]['tvec']))[:,2].min()<.3: continue
        uv=SC.project(CAM[k],P); 
        if not inside(uv.mean(0)[None],C['boxes'][k])[0]: continue
        ctr.append((k,uv.mean(0))); I2=lambda p:tuple(int(round(v*2)) for v in p)
        for i in range(4):
            for A,B in((i,(i+1)%4),(i+4,(i+1)%4+4),(i,i+4)): cv2.line(im,I2(uv[A]),I2(uv[B]),(0,255,255) if A!=0 or B not in(1,) else (255,0,255),2,16)
        cv2.putText(im,t+k[:2],I2(uv[4:].mean(0)),0,.7,(0,255,0),2,16)
if os.environ.get('WHOLE'): cv2.imwrite(O+f'look/pose_{f}.jpg',cv2.resize(im,(1920,1080),interpolation=3),[1,90]); sys.exit()
T=[]
for k,m in ctr:
    x,y=np.clip(m*2,[330,250],[3840-330,2160-250]).astype(int); T.append(cv2.resize(im[y-250:y+250,x-330:x+330],(660,500)))
cv2.imwrite(O+f'look/pose_{f}.jpg',np.hstack(T),[1,88])
