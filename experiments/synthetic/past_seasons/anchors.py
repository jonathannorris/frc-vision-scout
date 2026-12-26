"""anchors.py MATCH teams... : crops at the hand-read fronts with the angle as seen (0 toward camera, 90 image right)"""
from pm import *
W=json.load(open(O+'W.json')); T=json.load(open(O+'turns.json')); c=cv2.VideoCapture(VID); R=[]
for t in sys.argv[2:]:
    q=[]
    for f,h in sorted(T[t])[:8]:
        c.set(1,f); im=c.read()[1]; x,y,_=W[t][f-S0]
        for k in cams_at(f):
            if (np.array([x,y,.3])@SC.rodrigues(CAM[k]['rvec']).T+np.array(CAM[k]['tvec']))[2]<.6: continue
            u=SC.project(CAM[k],np.array([[x,y,.35]]))[0]
            if not inside(u[None],C['boxes'][k])[0]: continue
            z=SC.project(CAM[k],np.array([[x,y,0],[x,y,1.]])); s=np.linalg.norm(z[1]-z[0])*.9; e=EYE[k][:2]-[x,y]; rel=wrap(h-np.degrees(np.arctan2(e[1],e[0])))
            x0,y0=int(max(0,u[0]-s)),int(max(0,u[1]-s)); cr=cv2.resize(im[y0:int(u[1]+s),x0:int(u[0]+s)],(330,330)); cv2.putText(cr,f'{t} {f}{k[0]} {rel:.0f}',(5,25),0,.8,(0,255,255),2); q.append(cr)
    q=q[:6]
    while len(q)<6: q.append(q[0]*0)
    R.append(np.hstack(q))
cv2.imwrite(O+'look_anchors.jpg',np.vstack(R),[1,88])
