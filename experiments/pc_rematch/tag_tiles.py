"""tag_tiles.py <folder> <out.png> x0,y0[,size] ...: enlarged crops (12x) of reference_field.png with a grid labelled in picture pixels, to read points by hand."""
import sys,cv2,numpy as np
D,out=sys.argv[1:3]; im=cv2.imread(D+"/reference_field.png"); T=[]
for a in sys.argv[3:]:
    v=[int(z) for z in a.split(",")]; x,y,s=(v+[40])[:3]; k=480//s
    q=cv2.resize(im[y:y+s,x:x+s],None,fx=k,fy=k,interpolation=cv2.INTER_CUBIC); q=cv2.copyMakeBorder(q,0,480-q.shape[0],0,480-q.shape[1],cv2.BORDER_CONSTANT)
    for g in range(0,s,5):
        cv2.line(q,(g*k,0),(g*k,480),(110,110,0),1); cv2.line(q,(0,g*k),(480,g*k),(110,110,0),1)
        if g%10==0: cv2.putText(q,str(x+g),(g*k+2,12),0,.42,(0,255,255),1); cv2.putText(q,str(y+g),(2,g*k+14),0,.42,(0,255,255),1)
    T.append(q)
while len(T)%4: T.append(np.zeros_like(T[0]))
cv2.imwrite(out,np.vstack([np.hstack(T[i:i+4]) for i in range(0,len(T),4)]))
