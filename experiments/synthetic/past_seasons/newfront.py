"""newfront.py DIR json : add front readings to hand.json, leaving out those that fight a score close by"""
import json,sys
D,new=sys.argv[1],json.loads(sys.argv[2]); m=json.load(open(D+'/m1/motion.json')); p=D+'/m1/hand.json'; h=json.load(open(p)); SC={}
for q in m['pieces']:
    for a,b in zip(q['steps'],q['steps'][1:]):
        if 'held' in a and 'node' in b:
            t=a['held']; f=a['f'][1]; r=min(m['robots'][t]['path'],key=lambda r:abs(r[0]-f)); SC.setdefault(t,[]).append((f,r[3]))
for t,r in new.items():
    ok=[x for x in r if all(abs(x[0]-g)>70 or abs((x[1]-w+180)%360-180)<75 for g,w in SC.get(t,[]))]; print(t,'left out',[x for x in r if x not in ok]); h.setdefault(t,{}).setdefault('front',[]).extend(ok)
json.dump(h,open(p,'w'))
