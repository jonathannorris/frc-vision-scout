"""Optional final contact projection before keys and truth are built.

The live integrator sleeps slightly compressed pairs. It can also insert a
return into a pile just before a sample. Keep the inventory and flight paths
fixed. Spread floor balls within the field and against the low part boxes.
Limit the change to each path and smooth short impacts over nearby samples.
"""
import numpy as np
from scipy.spatial import cKDTree

def project(xy,live,z,air,state,r,field,boxes,surface,*,corners=False):
    from scipy.ndimage import gaussian_filter1d
    if corners:
        from packed_corner import spread
    off=np.zeros_like(xy)
    d=2*r
    solid=np.array(boxes,dtype=float)+[-r,-r,r,r]
    lo=solid[:,:2];hi=solid[:,2:]
    border=np.array(field)-r
    count=[0,0]
    for stage in range(2):
        if stage:
            # Avoid discontinuous shifts across successive frames. Never
            # smear samples onto a different ball or into the flight path.
            off=gaussian_filter1d(off,.9,axis=0)
        for f in range(len(xy)):
            ids=np.flatnonzero(live[f])
            orig=xy[f,ids].astype(float)
            n=len(ids)
            frozen=air[f,(state[f]==1)&(air[f,:,2]<.375)]
            p=np.vstack((orig+off[f,ids],frozen[:,:2]))
            h=np.r_[z[f,ids],frozen[:,2]]
            # Keep enough neighbours for bounded corrections in a pile.
            pairs=cKDTree(p).query_pairs(d+.051,output_type='ndarray')
            if not len(pairs):continue
            a,b=pairs.T
            keep=a<n
            a,b=a[keep],b[keep]
            want=np.sqrt(np.maximum((d-.0011)**2-(h[a]-h[b])**2,0))
            delta=p[b]-p[a]
            lengths=np.hypot(*delta.T)
            if stage==0:count[0]+=np.count_nonzero(lengths<np.sqrt(np.maximum((d-.004)**2-(h[a]-h[b])**2,0)))
            # Sleeping balls can be clamped to exactly the same corner. A
            # zero difference has no contact normal. Choose a reproducible
            # diagonal, sending one along each wall. Allow an extra radius
            # of travel only on nearly coincident floor-floor clusters.
            limit=np.full(n,.071)
            close=(b<n)&(np.linalg.norm(orig[np.minimum(b,n-1)]-orig[a],axis=1)<.03) if n else np.zeros(len(a),bool)
            if close.any():
                limit[a[close]]=limit[b[close]]=.147
            for step in range(12 if not stage else 9):
                sel=lengths<want-.0006
                if not sel.any():break
                i,j=a[sel],b[sel]
                length=lengths[sel]
                weight=np.where(j<n,.44,.73)
                move=delta[sel]*(weight*(want[sel]-length)/np.maximum(.000001,length))[:,None]
                same=(length<.0001)&(j<n)
                if same.any():
                    direction=np.where(orig[i[same]]<np.array(field)*.5,1.,-1.)
                    move[same]=direction*[.048,-.048]
                np.add.at(p,i,-move)
                free=j<n
                np.add.at(p,j[free],move[free])
                changed=np.unique(np.r_[i,j[free]])
                v=p[changed]-orig[changed]
                q=orig[changed]+v*np.minimum(1,limit[changed]/np.maximum(.000001,np.hypot(*v.T)))[:,None]
                q=np.clip(q,r,border)
                # Stay on the original side of each wall. Clamp at the face
                # when a push would cross into its radius-expanded rectangle.
                inside=((q[:,None,:]>lo)&(q[:,None,:]<hi)).all(2)
                if inside.any():
                    for m,k in zip(*np.nonzero(inside)):
                        low=orig[changed[m]]-lo[k]
                        high=hi[k]-orig[changed[m]]
                        axis=np.argmin(np.minimum(low,high))
                        q[m,axis]=(lo if low[axis]<high[axis] else hi)[k,axis]
                p[changed]=q
                delta=p[b]-p[a];lengths=np.hypot(*delta.T)
            if stage and corners:
                count[1]+=spread(p,orig,h,r,np.array(field),solid)
            off[f,ids]=p[:n]-orig
    idx=np.nonzero(live & (np.abs(off).max(2)>1e-7))
    # Smoothing alone can shift a formerly stationary sample past a wall.
    # Guard even samples without a neighbour on the last sweep.
    updated=np.clip(xy[idx]+off[idx],r,border)
    for left,bottom,right,top in solid:
        mask=(updated[:,0]>left)&(updated[:,0]<right)&(updated[:,1]>bottom)&(updated[:,1]<top)
        updated[mask]=xy[idx[0][mask],idx[1][mask]]
    xy[idx]=updated
    z[idx]=surface.height(*xy[idx].T)
    return dict(floor_related_before=int(count[0]),adjusted_ball_frames=len(idx[0]),corner_frames=count[1],
                peak_shift_mm=round(float(np.hypot(*off[idx].T).max(initial=0))*1000,2))
