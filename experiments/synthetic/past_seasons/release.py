"""release.py MOTION TEAMS... : how far each held coral is from the branch it goes to, at the moment it is let go"""
import json,sys,numpy as np
S=str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/'+'experiments/synthetic'; sys.path[:0]=[S,S+'/y2025']
import build25 as B, clip25 as C, field25 as F25
m=json.load(open(sys.argv[1])); B.screen(m['layout']); m.get('robots_from') and B.robots(m["robots_from"]); setattr(C,"R25",B.R25); f0,f1=m['clip']; F=np.arange(f0,f1)
for t in sys.argv[2:]:
    R=C.Robot(t,m['robots'][t],F); o=[]
    for p in m['pieces']:
        st=p['steps']
        for a,b in zip(st,st[1:]):
            if a.get('held')==t and ('node' in b or 'at' in b):
                i=min(max(a['f'][1]-f0,0),len(F)-1); h=np.asarray(C.held(t,R.at[i],R.joints[i],p['kind'])[0],float); q=np.asarray(F25.node(*b['node'])[0] if 'node' in b else b['at'],float); d=h-q
                if 'node' in b: o.append((a['f'][1],b['node'][2],round(float(np.hypot(*d[:2])),2),round(float(d[2]),2),round(float(R.at[i][2])%360)))
    print(t,o)
