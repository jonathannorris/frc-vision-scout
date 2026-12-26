"""corner.py MATCH VIEW x,y,z,yaw u,v[,h] ... : floor place and turn of a robot from its bumper's corners in one view (h: height of that corner over the robot's floor, .05 lower edge, .19 upper)"""
from pm import *
from scipy.optimize import least_squares
import itertools
k=sys.argv[2]; x0,y0,z,h0=map(float,sys.argv[3].split(',')); Q=[tuple(map(float,(a+',.05').split(',')[:3])) for a in sys.argv[4:]]; S=.44; CS=np.array([[S,S],[S,-S],[-S,-S],[-S,S]]); best=None
for c in itertools.permutations(range(4),len(Q)):
    def f(p):
        r=np.radians(p[2]*50); q=CS[list(c)]@np.array([[np.cos(r),np.sin(r)],[-np.sin(r),np.cos(r)]])+p[:2]; P=np.c_[q,[z+a[2] for a in Q]]; return np.r_[(SC.project(CAM[k],P)-np.array([a[:2] for a in Q])).ravel()/4,(p[2]-h0/50)*.8]
    s=least_squares(f,[x0,y0,h0/50])
    if best is None or s.cost<best[0]: best=(s.cost,s.x,c)
p=best[1]; print(f'{p[0]:.2f},{p[1]:.2f},{z},{p[2]*50:.0f}','residual px',round(float(np.sqrt(2*best[0]/len(Q)/2))*4,1))
