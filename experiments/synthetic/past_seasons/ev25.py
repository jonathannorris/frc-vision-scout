"""2025: the bar's changes (hand-read values) -> coral and algae events"""
import json
VAL={'2025cmptx_f1m1':dict(
 blue=[0,14,21,28,35,39,46,53,60,63,66,69,73,79,83,86,90,94,98,102,107,111,115,119,123,125,129,134,137,140,144,146,148,150,154,157,161,164,166,169,171,174,176,180,184,193,197,200,205,208,210,214,216,218,222,224,226,228,231,233,237,239,241,243],
 red=[0,7,10,17,13,20,27,34,37,44,51,58,65,69,76,78,82,86,90,93,97,102,98,102,106,110,115,119,128,132,136,139,142,146,150,154,158,162,165,168,172,175,179,183,187,190,193,196,200,202,204,206,209,214,217,219,221,223,225,227,229,231,233,235,237,239,241,243,245,247,249,251,253,259],
 blue_coral=[0,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,52,53,54,55],
 red_coral=[0,1,2,1,2,3,4,5,6,7,8,9,10,11,12,13,15]+list(range(16,39))+list(range(40,60)),
 blue_algae=list(range(10)),red_algae=[0,1,2,3,4,5,4,5,6,7,8,9]),
 '2025oncmp_f1m2':dict(
 red=[0,3,6,13,16,23,30,37,44,48,52,57,62,66,70,74,78,83,88,90,94,98,103,107,111,116,118,122,127,129,133,137,141,145,149,145,149,145,149,153,157,161,165,168,171],
 blue=[0,3,6,9,16,23,30,37,43,50,57,64,70,77,81,85,91,95,100,104,112,120,124,129,132,143,147,150,155,158,161,165,168,172,175,179,183,187,191,195,197,200,202,204,206,210,212,215,217,220,222,225,227,229,232,235,237,239],
 red_coral=list(range(24))+[22,23,24,25,26,27,28],blue_coral=list(range(48)),red_algae=[0,1,2,3,4,5,6,7,8,9,8,9],blue_algae=list(range(10)))}
def bar(m,O):
    c=json.load(open(O+'changes.json')); V=VAL[m]; R={k:list(zip(c[k],V[k])) for k in V}
    for k in V: assert len(c[k])==len(V[k]),(k,len(c[k]),len(V[k]))
    return R
def events(m,O,teleop):
    """coral [(alliance, frame, level)], algae [(alliance, frame, 'net'|'proc')]; a count taken back takes its event away"""
    R=bar(m,O); CO=[]; AL=[]
    for al in('red','blue'):
        s=R[al]; score=lambda f:[v for g,v in s if g<=f][-1]; ev=[]
        for k in('coral','algae'):
            r=R[f'{al}_{k}']
            for (f0,a),(f1,b) in zip(r,r[1:]):
                if b<a:
                    for _ in range(a-b): j=max(i for i,e in enumerate(ev) if e[1]==k); ev.pop(j)
                else: ev+= [(f1,k)]*(b-a)
        ev.sort()
        for f in sorted({e[0] for e in ev}):
            n=sum(e==(f,'coral') for e in ev); a=sum(e==(f,'algae') for e in ev); near=[e for e in ev if abs(e[0]-f)<=8]
            d=score(f+4)-score(f-5); auto=f<teleop-20; pts=({7:4,6:3,4:2,3:1} if auto else {5:4,4:3,3:2,2:1})
            others=[e for e in near if e[0]!=f]
            if a: AL+= [[al,f,'proc' if d>=6 and not n and not others else 'net']]*a
            if n:
                d-=4*a
                if n==2: q=sorted(pts,key=lambda p:abs(p*2-d))[0]; L=[pts[q]]*2; L=[max(1,min(4,L[0])),L[1]]
                else: q=min(pts,key=lambda p:abs(p-d)); L=[pts[q]]
                CO+=[[al,f,l] for l in L]
    return CO,AL
