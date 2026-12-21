"""Matched moving upper boxes. Vertical Nyquist response and translation-compensated variation."""
import sys,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import E,W,positions,folder,movie,cv,np
def measure_moving(k,tag,slot='R3'):
    dest=W/'results'
    start,n=1770,120
    t=positions(k)
    r=t['robots'][slot]
    real=tag=='real'
    path=W/f'{k}_real.mkv' if real else folder(k)/'final/frames.mp4' if tag=='delivery' else dest/f'{k}_{tag}.mp4'
    c=0 if real else start if tag=='delivery' else start-1740
    tr=json.loads((E/'inputs'/t['match']/'frames.json').read_bytes())['tracks'][slot]
    assert t['first_source_frame']==251 or k=='bar'
    rows=[]
    for i,img in enumerate(movie(path,c,n),start):
        if i>start:
            dx,dy=np.subtract(r['bumper_uv'][i],r['bumper_uv'][i-1])
            # Same motion bin for both sources. Actual broadcast tracking for real translation.
            if np.hypot(dx,dy)>=3 and min(r['visible_px'][i-1:i+1])>2400:
                x,y,u,v=r['box_visible'][i-1]
                if real:
                    x,y,u,v=[tr['b'+str(j)][i-1] for j in range(4)]
                    dx,dy=[tr[j][i]-tr[j][i-1] for j in ('u','v')]
                if x is None or u-x<48:continue
                x0,x1=round(.75*x+.25*u),round(.25*x+.75*u)
                y0,y1=round(.83*y+.17*v),round(.40*y+.60*v)
                vv,uu=np.indices((y1-y0,x1-x0),np.float32)
                uu+=x0;vv+=y0
                # Integer alignment on the preceding frame preserves the strength of alternating scan lines.
                def bands(a):
                    return cv.sepFilter2D(a,cv.CV_32F,np.array([1],np.float32),np.array([1,-4,6,-4,1],np.float32)/16)
                a=prev[y0:y1,x0:x1]
                b=cv.remap(img,uu+float(dx),vv+float(dy),cv.INTER_CUBIC)
                hp=lambda z:z.astype(np.float32)-cv.GaussianBlur(z.astype(np.float32),(9,9),1.4)
                rows.append([i-1,float(np.abs(bands(a))[2:-2].mean()),float(np.minimum(40,np.abs(hp(a)-hp(b))).mean())])
        prev=img
    (dest/f'{k}_{tag}_{slot}_motion.json').write_text(json.dumps(rows))
    print(k,tag,slot,len(rows),np.mean(rows,axis=0)[1:].round(4),flush=True)
if __name__=='__main__':
    for tag in sys.argv[2:]: measure_moving('wat',tag,sys.argv[1])
