"""look.py MATCH frames... : real frames with the tracked robots' names; out m1/look.jpg"""
from pm import *
fr=[int(a) for a in sys.argv[2:]]; W=json.load(open(O+('Wfinal.json' if os.path.exists(O+'Wfinal.json') else 'W.json'))); c=cv2.VideoCapture(VID); T=[]
col=dict(red=(120,120,255),blue=(255,190,90))
for f in fr:
    c.set(1,f); im=c.read()[1]
    for t in TEAMS:
        x,y,h=W[t][f-S0]; r=np.radians(h); q=np.array([[1,1],[1,-1],[-1,-1],[-1,1]])*.44; P=q@np.array([[np.cos(r),np.sin(r)],[-np.sin(r),np.cos(r)]])+[x,y]
        for k in cams_at(f):
            uv=SC.project(CAM[k],np.r_[np.c_[P,np.full(4,.12)],[[x,y,.12],[x+.8*np.cos(r),y+.8*np.sin(r),.12]]]); b=C['boxes'][k]
            Z=(np.r_[np.c_[P,np.full(4,.12)]]@SC.rodrigues(CAM[k]['rvec']).T+np.array(CAM[k]['tvec']))[:,2]
            if (Z<.3).any() or not np.isfinite(uv).all() or not inside(uv[4:5],b)[0]: continue
            I_=lambda p:tuple(int(v) for v in p)
            for i in range(4): cv2.line(im,I_(uv[i]),I_(uv[(i+1)%4]),col[AL[t]],1,16)
            cv2.arrowedLine(im,I_(uv[4]),I_(uv[5]),(0,255,255),2,16); cv2.putText(im,t,I_(uv[4]+[-20,-30]),0,.6,(0,255,0),2,16)
    cv2.putText(im,str(f),(20,60),0,1.6,(0,255,255),3); T.append(cv2.resize(im,(960,540),interpolation=3))
while len(T)%2: T.append(T[0]*0)
cv2.imwrite(O+'look.jpg',np.vstack([np.hstack(T[i:i+2]) for i in range(0,len(T),2)]),[1,86])
