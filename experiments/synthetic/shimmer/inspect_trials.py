"""Local small diagnostic strips, same frames and fixed enlargement per row."""
import sys,os
from pathlib import Path
import cv2 as cv
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import W,folder
k,name,*tags=sys.argv[1:]
tiles=[]
for tag in tags:
    p=folder(k)/'final/frames.mp4' if tag=='delivery' else W/'results'/f'{k}_{tag}.mp4'
    v=cv.VideoCapture(str(p),cv.CAP_FFMPEG,[cv.CAP_PROP_N_THREADS,1])
    v.set(cv.CAP_PROP_POS_FRAMES,1800 if tag=='delivery' else 1800-(1780 if k=='bar' and int(v.get(cv.CAP_PROP_FRAME_COUNT))<300 else 1740))
    ims=[]
    for i in range(7):
        ok,img=v.read()
        assert ok
        if i%2==0:
            tile=img[314:386,1540:1660] if k=='wat' else img[400:480,1516:1648]
            ims.append(cv.resize(tile,None,fx=3,fy=3,interpolation=0))
    v.release()
    row=np.hstack(ims)
    band=np.full((26,row.shape[1],3),20,np.uint8)
    cv.putText(band,tag,(8,20),cv.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),1,cv.LINE_AA)
    tiles.extend([band,row])
cv.imwrite(str(W/(name+'.png')),np.vstack(tiles))
