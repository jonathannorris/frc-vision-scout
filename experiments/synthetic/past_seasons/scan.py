"""scan.py VIDEO : dark pictures and sudden jumps between two pictures (small version of each)"""
import cv2,sys,numpy as np
c=cv2.VideoCapture(sys.argv[1]); p=None; D=[];M=[]
while True:
    k,f=c.read()
    if not k: break
    g=cv2.resize(cv2.cvtColor(f,6),(320,180),interpolation=3).astype('f'); M.append(g.mean()); D.append(0 if p is None else abs(g-p).mean()); p=g
D=np.array(D);M=np.array(M); print(len(D),'mean',M.min().round(1),M.max().round(1),'diff median',np.median(D).round(2),'largest',[(int(i),round(float(D[i]),2)) for i in np.argsort(-D)[:8]])
