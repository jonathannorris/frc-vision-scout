"""changes of every number box and the amplified flag; montage to read the values by eye"""
from pm import *
B=np.load(O+'bar.npy',mmap_mode='r'); y0,_=json.load(open(O+'bar.json')); out={}; T=[]
for k,(x,y,w,h) in [*C['bar'].items(),*((f'amp_{a}',(p[0]-10,p[1],40,50)) for a,p in C.get('ampbox',{}).items())]:
    Z=B[:,y-y0:y-y0+h,x:x+w].astype(int); ch=[]; ref=S0-10; lab=[(ref,Z[ref])]
    f=ref+1
    while f<len(Z)-3:
        if abs(Z[f]-lab[-1][1]).max(2).__gt__(60).mean()>.012 and abs(Z[f]-Z[f+2]).max(2).__gt__(60).mean()<.01: lab.append((f,Z[f])); f+=2
        f+=1
    out[k]=[l[0] for l in lab]; print(k,len(lab),out[k])
    if not k.startswith('amp'):
        for i,(f,im) in enumerate(lab):
            t=cv2.copyMakeBorder(cv2.resize(im.astype('uint8'),(130,58)),0,16,2,2,cv2.BORDER_CONSTANT); cv2.putText(t,f'{k[:9]} {f}',(3,70),0,.38,(255,255,255),1); T.append(t)
        while len(T)%14: T.append(np.zeros_like(T[0]))
json.dump(out,open(O+'changes.json','w')); cv2.imwrite(O+'bar.png',np.vstack([np.hstack(T[i:i+14]) for i in range(0,len(T),14)]))
