"""splice25.py ACCEPTED NEW OUT PLAN : take a stretch of some robots from a new scored match into an accepted one, everything else untouched.
PLAN: {"robots": {team: [f0, f1]}, "pieces": {"old index": new index or null}}; the last 25 pictures of a stretch blend back."""
import json,sys
import numpy as np
old,new,out,plan=sys.argv[1:5]; b,a,P=json.load(open(old)),json.load(open(new)),json.loads(plan)
for t,(f0,f1) in P['robots'].items():
    A,B=a['robots'][t],b['robots'][t]
    for k,v in B.items():
        if k=='intake':
            B[k]=sorted([r for r in v if not f0<=r[0]<=f1]+[r for r in A[k] if f0<=r[0]<=f1]); continue
        x,y=np.array(A[k],float),np.array(v,float)
        assert (x[:,0]==y[:,0]).all(),(t,k)
        f=y[:,0]; w=np.where((f>=f0)&(f<=f1),np.clip((f1-f)/25,0,1),0)[:,None]; d=x[:,1:]-y[:,1:]
        if k=='path': d[:,2]=(d[:,2]+180)%360-180
        i=int(np.argmax(f>=f0)); print(t,k,'step at the start',np.abs(d[i]).round(4).tolist(),'at the end',np.abs(d[f<=f1][-25]).round(3).tolist())
        z=y.copy(); z[:,1:]+=w*d
        if k=='path': h=np.radians(z[:,3]); z[:,3]=np.degrees(np.unwrap(h))
        z=z.round(7); B[k]=[[int(r[0]),*r[1:].tolist()] if len(q)>2 or not np.isscalar(q[1]) else [int(r[0]),float(r[1])] for r,q in zip(z,v)]
q=[]
for i,p in enumerate(b['pieces']):
    j=P['pieces'].get(str(i),-1)
    if j is None: continue
    q.append(p if j<0 else a['pieces'][j])
b['pieces']=q; json.dump(b,open(out,'w'),separators=(',',':'))
