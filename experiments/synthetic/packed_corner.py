"""Spread contact pressure out through the neighbours of a wall jam."""
import numpy as np
from scipy.spatial import cKDTree

def spread(p,orig,h,r,field,solid):
    n=len(orig)
    # Correct only piles with multiple floor centres in the corner of the
    # guardrail. Work away from the rest of the field and away from solids.
    dist=np.minimum(orig,field-orig)
    near=orig[np.max(dist,axis=1)<r+.078]
    if len(near)<2:return 0
    hits=0
    for key,k in zip(*np.unique(near>field*.5,axis=0,return_counts=True)):
        if k<2:continue
        corner=key*field
        # Anchor the outer edge so a correction never creates a seam.
        edge=np.min(np.linalg.norm(np.clip(corner,solid[:,:2],solid[:,2:])-corner,axis=1),initial=2.)
        reach=min(1.18,edge-.05)
        if reach<.35:continue
        ix=np.where(np.max(abs(p-corner),axis=1)<reach+.30)[0]
        movable=ix[ix<n]
        size=len(movable)
        rr=np.linalg.norm(orig[movable]-corner,axis=1)
        cap=np.clip((reach-rr)*.42,0,.17)
        cap=np.maximum(cap,np.linalg.norm(p[movable]-orig[movable],axis=1))
        q=p[ix].copy()
        start=q.copy()
        a,b=cKDTree(q).query_pairs(2*r+.23,output_type='ndarray').T
        target=np.sqrt(np.maximum((2*r-.0008)**2-(h[ix[a]]-h[ix[b]])**2,0))
        inertia=np.zeros_like(q)
        for step in range(52):
            v=q[b]-q[a]
            norm=np.hypot(*v.T)
            hit=(norm<target-.0005)&(a<size)
            if not hit.any():break
            i,j=a[hit],b[hit]
            diff=v[hit]*((target[hit]-norm[hit])/np.maximum(norm[hit],1.e-8))[:,None]
            inertia*=.61
            np.add.at(inertia,i,-.39*diff)
            np.add.at(inertia,j,.39*diff)
            motion=q[:size]+inertia[:size]-orig[movable]
            nxt=orig[movable]+motion*np.minimum(1,cap/np.maximum(1e-9,np.hypot(*motion.T)))[:,None]
            nxt=np.clip(nxt,r,field-r)
            inertia[:size]=nxt-q[:size]
            q[:size]=nxt
        # Never trade fewer contacts for a deeper one.
        def depth(points):
            x=points[b]-points[a]
            return np.clip(target-np.hypot(*x.T),0,None)
        before,after=depth(start),depth(q)
        if after.max(initial=0)<=before.max(initial=0)+.0005 and after@after<before@before:
            p[movable]=q[:size]
            hits+=1
    return hits
