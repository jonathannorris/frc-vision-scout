"""Ontario sideline choreography. All cues are in absolute broadcast seconds.

The existing kit supplies the clothes, rest transforms, IK and Baku's instance
format. Only the local actors need the extra shoe, prop and camera transforms.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from scipy.ndimage import gaussian_filter1d

import people as P
import people_kit
import venue as VN


def ease(x):
    u = min(1., max(0., x))
    return u*u*(3.-2.*u)


def sightlines(clock, truth, bar):
    """Filter the actual tracks, including the lag before a person looks up."""
    ts = np.array([q["video_time"] for q in truth])
    tracks = {}
    for i, bot in enumerate(truth[0]["robots"]):
        tracks[bot["team"]] = np.array([(row["robots"][i]["x"], row["robots"][i]["y"]) for row in truth])
    goals = [t for i,t in enumerate(ts) if i and any(bar[i][k] >= bar[i-1][k]+2 for k in ("red","blue"))]
    return dict(clock, tracks=tracks, times=ts, goals=goals)


def attention(fig, team, rng, tripod):
    clock = VN.Bag.clock
    target = clock["tracks"].get(team)
    if target is None:
        target = next(iter(clock["tracks"].values()))
    x, y = tripod if tripod else fig.F.o[:2]
    if tripod:
        # Stay with the attack on this end. Ease across when the main
        # subject drives upfield and another machine takes the shot.
        far = clock["tracks"].get("2056" if x > 7 else "4678",target)
        distance = np.abs(target[:,0]-(16.54 if x > 7 else 0.))
        weight = np.clip((distance-5.)/4.,.02,.97)
        target = target+(far-target)*weight[:,None]

    delta = (target - [x,y]) @ fig.F.R[:2,:2]
    # Limit the turn for play off the side of a station.
    a = np.arctan2(delta[:,1], np.maximum(delta[:,0], .65))
    lag = rng.uniform(.12,.34)
    smoothed = gaussian_filter1d(a, rng.uniform(7.,12.) if tripod else rng.uniform(4.,9.))
    return clock["times"] + lag, smoothed


def shifts(rng, lo, hi, speed):
    """Holds of different lengths separated by short, eased changes."""
    t, keys, values = -1., [], []
    while t < 180.:
        val = rng.uniform(-1.,1.)
        span = rng.uniform(lo,hi)
        keys.extend((t,t+span))
        values.extend((val,val))
        t += span + rng.uniform(.34,.93)*speed
    def sample(t):
        i = min(len(keys)-2, max(0, int(np.searchsorted(at, t))-1))
        return values[i]+(values[i+1]-values[i])*ease((t-keys[i])/(keys[i+1]-keys[i]))
    at = np.array(keys)
    return sample


class Steps:
    """Side steps along the rail. One foot plants before the other lifts."""
    def __init__(self, rng, limits):
        t = rng.uniform(1.,4.)
        x = 0.
        keys = [[(-1., x)], [(-1., x)]]
        while t < 180.:
            goal = rng.uniform(*limits)
            if abs(goal-x) < .27:
                t += rng.uniform(.8,2.)
                continue
            n = int(np.ceil(abs(goal-x)/.29))
            lead = int(goal < x)
            for dest in np.linspace(x, goal, n+1)[1:]:
                for foot in (lead,1-lead):
                    duration = rng.uniform(.29,.42)
                    keys[foot].extend(((t,x),(t+duration,dest)))
                    t += duration + .045
                x = dest
            t += rng.uniform(2.8,7.7)
        self.feet = [np.array(k).T for k in keys]

    def positions(self,t):
        planted = {}
        for s,(at,positions) in zip((1,-1), self.feet):
            i = int(at.searchsorted(t,side="right"))-1
            u = (t-at[i])/(at[i+1]-at[i]) if i+1<len(at) else 0.
            d = positions[i+1]-positions[i] if i+1<len(at) else 0.
            planted[s] = np.array([positions[i]+ease(u)*d,0.,.062*np.sin(np.pi*u)**2 if d else 0.])
        return planted

    def sample(self,t,fig,st):
        planted = self.positions(t)
        root = sum(p[0] for feet in (self.positions(t-.11),planted,self.positions(t+.11))
                   for p in feet.values())/6.
        if fig.F.R[0,1] < 0.:  # on the opposite rail the other shoe leads
            planted = {-s:p for s,p in planted.items()}
        width = abs(planted[1][0]-planted[-1][0])
        st.update(root=((root,0.),0.), foot={s:fig.F.R.T @ (pos-[root,0.,0.]) for s,pos in planted.items()},
                  bob=-.012-.078*width, hand={s:-s*.35*width for s in planted})


class Cues:
    def __init__(self, fig, role, team, limits, tripod):
        self.fig, self.role = fig,role
        rng = np.random.default_rng([24, *[round(abs(u)*1000) for u in fig.F.o],round(fig.lk["h"]*10000)])
        self.look = attention(fig,team,rng,tripod)
        self.lean = shifts(rng,.35,2.8,1.)
        self.side = shifts(rng,.25,2.35,1.15)
        self.glance = shifts(rng,.25,2.2,.54)
        self.nod = shifts(rng,.5,3.,.63)
        self.follow = rng.uniform(.53,.91)
        self.breath = P.Wobble(rng,rng.uniform(3.,6.))
        self.move = Steps(rng,limits) if limits else None
        self.gesture = P.Pulses(rng,(4.,16.),(1.42,3.1))
        self.phone = P.Pulses(rng,(2.5,10.),(3.,12.))
        self.up = P.Pulses(rng,(10.,28.),(5.,15.))
        cheers = [(g+rng.uniform(.17,.82),rng.uniform(1.28,2.7),rng.uniform(2.5,3.8))
                  for g in VN.Bag.clock["goals"] if rng.random()<.46]
        self.applause = []
        for event in cheers:
            # One response to a burst of scores. Overlapping envelopes
            # would restart the hands half way through a clap.
            if not self.applause or event[0] > sum(self.applause[-1][:2])+.8:
                self.applause.append(event)
        self.aim_offset = rng.uniform(-.065,.065)
        self.height = rng.uniform(.095,.255)
        self.cam_bias = rng.uniform(-.10,.10)

    def state(self,t):
        f,role = self.fig,self.role
        aim = float(np.interp(t,*self.look))
        side,lean = self.side(t),self.lean(t)
        a = self.follow*aim + .26*self.glance(t)
        shift = .057*side if self.move else 0.
        st = dict(lean=.115*lean+.023*self.breath(t), side=-.122*side,
                  twist=.33*a,turn=.65*a-f.lk["turn"], nod=.09+.16*self.nod(t)-.06*lean,shift=shift)
        if self.move:
            self.move.sample(t,f,st)
        if role=="camera":
            pan = .53*np.tanh(aim*1.52)+self.aim_offset
            st.update(pan=pan, twist=.75*pan, turn=.25*pan, shift=-.235*pan, bob=-.021*abs(pan),
                      side=.44*pan-.036*side, lean=.046*lean, nod=.045*self.nod(t))
        elif role in ("marshal","coach","feed"):
            g,v = self.gesture(t)
            if g:
                start,duration,_ = self.gesture.ev[self.gesture.t0.searchsorted(t,side="right")-1]
                g = ease(min(t-start,start+duration-t)/.57)
            st["reach"] = {1 if v>0 else -1:(g,"point" if abs(v)<.83 else "raise")}
        elif role=="phone":
            st["phone"] = self.phone(t)[0]
            st["nod"] += .32*(1-st["phone"])
        elif role=="clap":
            for start,duration,hz in self.applause:
                u = t-start
                if 0 < u < duration:
                    st["clap"] = (ease(min(u,duration-u)/.47),.5+.5*np.cos(2*np.pi*hz*u))
                    break
        elif role=="rise":
            # Lower hips behind planted shoes, fold knees, bring chest forward.
            i = self.up.t0.searchsorted(t,side="right")-1
            start,duration,_ = self.up.ev[i]
            sit = 1.-ease(min(t-start,start+duration-t)/.88)
            st.update(bob=-.35*f.k*sit, lean=st["lean"]+.26*sit, nod=st["nod"]-.25*sit,
                      root=(f.F.dir([-.285*sit,0,0])[:2],0.),foot={s:np.array([.285*sit,0,0]) for s in (1,-1)})
        return st


class Actor(P.Figure):
    def __init__(self, rng,x,y,yaw,pose,lk,role,team,limits,tripod,**opts):
        self.tripod = tripod
        self.role = role
        full = role in ("camera","marshal","coach","phone","feed","clap","rise")
        super().__init__(rng,x,y,yaw,pose,dict(lk,stride=False),motion="operate" if full else "watch",**opts)
        self.motion = Cues(self,role,team,limits,tripod)
        if full and not self.sit and people_kit.KIT:
            self.shoes()
        if role=="phone":
            phone = VN.Bag()
            phone.box("handheld",0.,0.,-.046,.026,.162,.092)
            phone.box("screen",-.014,0.,-.037,.004,.144,.074)
            self.prop("mobile",phone)
        if tripod:
            head = VN.Bag()
            head.box("tripod",.07,0.,1.36,.366,.155,.185)
            head.box("device_dark",-.142,0.,1.48,.143,.17,.116)
            head.tube("tripod",[(.23,0.,1.46),(.475,0.,1.46)],[.057,.072])
            head.tube("tripod",[(-.045,-.072,1.38),(-.505,-.23,1.11)],[.014,.014])
            head.tube("tripod",[(-.045,0.,1.52),(.06,0.,1.61),(.245,0.,1.61)],[.014]*3)
            head.tube("device_dark",[(.06,0.,1.61),(.245,0.,1.61)],[.031]*2)
            self.prop("pan",head)
            # Ear defenders and headband ride with the head, not the stand.
            cans = VN.Bag()
            for s in (-1,1):
                cans.ball("tripod",[.01,s*.088,.143],[.048,.026,.053],8,5)
            cans.tube("tripod",[[0,.106*np.cos(a),.142+.146*np.sin(a)] for a in np.linspace(0,np.pi,11)],[.013]*11)
            for mat,vs in cans.v.items():
                self.pieces.setdefault("head",{})[mat] = (np.array(vs),cans.f[mat])

    def prop(self,bone,bag):
        self.pieces[bone] = {m:(np.array(v),bag.f[m]) for m,v in bag.v.items()}

    def wear(self,bone,bag):
        # Accessories are authored in world space at rest.
        M = self.rest[bone]
        for m,v in bag.v.items():
            local = (self.F.R.T @ (np.asarray(v)-self.F.o).T).T
            self.pieces.setdefault(bone,{})[m] = ((local-M[:3,3]) @ M[:3,:3],bag.f[m])

    def shoes(self):
        # The shared kit normally binds shoes to the shin. Split each boot
        # at the ankle so the sole stays level as the knee bends.
        for s in (-1,1):
            b = f"shin{s}"
            c = self.coat[b]
            v = c["verts"] @ self.rest[b][:3,:3].T+self.rest[b][:3,3]
            faces = c["faces"]
            shoe = (v[faces,2].mean(1) < self.foot0[s][2]+.022)
            for name,take in ((b,~shoe),(f"boot{s}",shoe)):
                ids,ix = np.unique(faces[take],return_inverse=True)
                pts = c["verts"][ids] if name==b else v[ids]-self.rest["j"][s]["An"]
                self.coat[name] = dict(verts=pts,faces=ix.reshape(-1,3),uv=c["uv"][take],mats=c["mats"],fmat=c["fmat"][take])

    def _goal(self,s,hipc,Rt,S,st):
        tgt,pole,hand = super()._goal(s,hipc,Rt,S,st)
        if self.role in ("coach","marshal","feed","clap"):
            # Sweep in an arc instead of interpolating through the shoulder.
            # Rotate the bend plane with the arm to avoid a pole flip.
            u,kind = st.get("reach",{}).get(s,(0.,None))
            a,b = st.get("clap",(0.,0.))
            home = -.78 if self.sit else -1.43
            angle = home+(1.19-home if kind=="raise" else .01-home)*u
            angle += .05*st.get("side",0.)+st.get("hand",{}).get(s,0.)
            angle += (.16-home)*a
            c,h = np.cos(angle),np.sin(angle)
            length = self.l1+self.l2
            reach = length*((.82 if self.sit else .953)-.05*u)
            reach += a*(.32*self.k-reach)
            width = .046*(1.-a)+a*(.054+.122*b-abs(self.sh_l[s][1]))
            tgt = S+Rt @ [reach*c,s*width,reach*h]
            pole = Rt @ [h,s*.53,-c]
        if "pan" in st:
            grip = (-.19,.09,1.46) if s==1 else (-.485,-.224,1.12)
            q = P._rz(self.mount_yaw+st["pan"]) @ grip + [*self.tripod,0.]
            tgt = self.F.R.T @ (q-self.F.o)
        if "phone" in st:
            u = st["phone"]
            tgt = hipc+Rt @ (self.neck_l+[.306*self.k,s*.079+self.motion.cam_bias*u,
                                        (-.267+(.267+self.motion.height)*u)*self.k])
            pole = np.array([-.12,s*.62,-.88])
        return tgt,pole,hand

    def solve(self,st,only=None):
        if not hasattr(self,"rest") and self.role in ("marshal","feed","camera"):
            for s in (-1,1):
                self.foot0[s][1] += s*(.062 if self.role!="marshal" else .033)
        M = super().solve(st,only)
        if "j" in M and hasattr(self,"coat"):
            for s in (-1,1):
                if f"boot{s}" in self.coat:
                    M[f"boot{s}"] = P._m4(np.eye(3),self.foot0[s]+st.get("foot",{}).get(s,0.))
            if "phone" in st:
                wrists = (M["j"][1]["Wr"]+M["j"][-1]["Wr"])*.5
                M["mobile"] = P._m4(P._rz(st["twist"]),wrists+[.021,0.,.03])
            if "pan" in st:
                M["pan"] = P._m4(P._rz(self.mount_yaw+st["pan"]-self.F.yaw),
                                 self.F.R.T @ (np.array([*self.tripod,0.])-self.F.o))
        return M

    def emit(self,bag,name,clock,smooth=()):
        stride = 2 if self.motion.role in ("clap","marshal","camera") else 3
        return super().emit(bag,name,dict(clock,step=stride),smooth)


def actor(bag,rng,x,y,yaw,lk,role,team,pose="stand",limits=None,tripod=None,**opts):
    if lk.get("dark") and people_kit.KIT:
        # The kit has only two dark-haired bodies in short sleeves and then takes any.
        # It picks by the figure's exact height, so try heights a millimetre apart.
        for i in range(60):
            trial = dict(lk,h=round(lk["h"]+.001*i,3))
            stub = SimpleNamespace(F=VN.Frame(x,y,yaw),lk=trial,motion=SimpleNamespace(kind="operate"))
            name = people_kit.KIT.choose(stub)
            if not people_kit.KIT.people[name]["fair"] and not name.startswith("Sports"):      # that one is dressed for the gym
                lk = trial
                break
    fig = Actor(rng,x,y,yaw,pose,lk,role,team,limits,tripod,**opts)
    fig.mount_yaw = yaw
    bag.figures.append(fig)
    return fig
