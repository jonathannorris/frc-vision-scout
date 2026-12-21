"""Compare same-range full runs directly, independently of delivery and ZIP checks."""
import sys, os, hashlib, json
from pathlib import Path
import cv2 as cv
import numpy as np
cv.setNumThreads(1)
W=Path(os.environ['W'])
k=sys.argv[1]
runs=('base8','verify')
dirs=[W/'pull'/k/name for name in runs]
for d,s in zip(dirs,(8,16)):
    m=json.loads((d/'meta.json').read_bytes())
    assert m['parts']==5 and m['n']==300 and m['lo']==1740
    assert m['device']==['CYCLES:OPTIX','BLENDER_WORKBENCH:GPU']
    assert json.loads(m['notes'][0])['samples']==s
checks={}
for name in ('id','id_view_red','id_view_blue'):
    sums=[hashlib.sha256(),hashlib.sha256()]
    diffs={}
    for i in range(1740,2040):
        images=[cv.imread(str(d/f'{name}_{i:05d}.png'),cv.IMREAD_UNCHANGED) for d in dirs]
        assert images[0].shape==images[1].shape and images[0].shape[2]==3
        for h,img in zip(sums,images):h.update(img.tobytes())
        delta=int(np.count_nonzero((images[0]!=images[1]).any(axis=2)))
        if delta:diffs[i]=delta
    checks[name]=dict(frames=300,pixel_differences=sum(diffs.values()),by_frame=diffs,
                      bgr_sha256={key:h.hexdigest() for key,h in zip(runs,sums)})
    print(k,name,checks[name])
(W/'results'/f'{k}_base8_vs_verify.json').write_text(json.dumps(checks,indent=2))
assert all(record['pixel_differences']==0 for record in checks.values())
