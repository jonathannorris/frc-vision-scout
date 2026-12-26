"""floor.py MATCH view:u:v ... : floor place (x, y) under a picture point (at bumper height .12)"""
from pm import *
for a in sys.argv[2:]:
    k,u,v=a.split(':'); c=CAM[k]; d=(SC.cam_rays(c,np.array([[float(u),float(v)]]))@SC.rodrigues(c['rvec']))[0]; t=(.12-EYE[k][2])/d[2]; print(a,np.round(EYE[k]+d*t,2)[:2])
