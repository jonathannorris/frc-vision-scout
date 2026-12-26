from pm import *
c=cv2.VideoCapture(VID); y0,y1=min(b[1] for b in [*C['bar'].values(),C['clock']])-4,max(b[1]+b[3] for b in [*C['bar'].values(),C['clock']])+4
B=[]; n=int(c.get(7))
for f in range(min(n,S1+90)):
    ok,im=c.read()
    if not ok: break
    B.append(im[y0:y1].copy())
    if f%5==0 and f>=S0-30: cv2.imwrite(O+f'ref/{f}.jpg',im,[1,92])
np.save(O+'bar.npy',np.array(B)); json.dump([y0,y1],open(O+'bar.json','w')); print(M,len(B))
