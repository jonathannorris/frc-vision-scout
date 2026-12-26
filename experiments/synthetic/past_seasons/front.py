"""front.py MATCH TEAM frame:view:rel ... : rel = where the front points as seen in that view, degrees: 0 toward the camera, 90 image right, 180 away, -90 image left -> nearest quarter of the tracked heading"""
from pm import *
W=json.load(open(O+'W.json')); t=sys.argv[2]; out=[]
for a in sys.argv[3:]:
    f,k,rel=a.split(':'); f=int(f); x,y,h=W[t][f-S0]; e=EYE[{'f':'field','r':'red','b':'blue'}.get(k,k)][:2]-[x,y]; to=np.degrees(np.arctan2(e[1],e[0])); want=to+float(rel)   # image right is counter-clockwise from "toward the camera"
    q=h+90*np.round((want-h)/90); print(f,k,'want',round(want)%360,'tracked',round(h)%360,'->',round(q)%360,'off',round(wrap(want-q))); out.append([f,round(q)%360])
print(json.dumps(out))
