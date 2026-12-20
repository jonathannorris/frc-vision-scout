"""Optional human throws timed from the two corners of a match.

An outpost ball has one identity from its spot on the rack to its next
pickup. Hand positions come from the same articulated figures we draw.
Inputs describe release times. They contain no landings or results.
"""
from __future__ import annotations

import bisect

import numpy as np

import field_model as FM
import people
import shot_sim


class Player(people.Figure):
    """A short set shot. Keep the palm on the same forearm through release."""

    def __init__(self, rng, player, side, hub, fps):
        self.fps = fps
        self.times = player["frames"]
        self.arm = player["arm"]
        if self.arm not in (-1, 1) or not self.times or any(type(f) is not int for f in self.times):
            raise ValueError("Expected at least one release and a throwing arm")
        if np.any(np.diff(self.times) < fps * .35):
            raise ValueError("One player needs time to reload")
        start = FM.place(side)([-player["back_m"], player["lane_m"], 0])
        dx, dy = np.subtract(hub, start[:2])
        yaw = np.arctan2(dy, dx)
        lk = people.look(rng, shirt=player["shirt"], arms="down", kind="student")
        lk.update(stride=False, turn=0., lean=.015, h=player["height_m"], top="tee")
        # The coach rig has separate upper and lower arms and legs.
        super().__init__(rng, *start[:2], yaw, lk=lk, motion="coach")
        self.F = people.Frame(*start[:2], yaw)
        self.motion = self

    def state(self, t):
        # Interpolate the crouch, set, drive and follow-through in seconds.
        # A second quick throw can abbreviate the return to the ready pose.
        f = t * self.fps
        k = bisect.bisect_left(self.times, f)
        past = (f - self.times[k-1]) / self.fps if k else 99.
        future = (self.times[k] - f) / self.fps if k < len(self.times) else 99.
        ratio = max(1., 18 / (30 * (past + future)))
        phase = (past if 11 * past < 7 * future else -future) * 30 * ratio
        ts = (-11, -8, -5, -2, 0, 2, 4, 7)
        def path(*q):
            return float(np.interp(phase, ts, q))
        # Relative to shoulder, scaled with the thrower. Elbow below the ball.
        hand = [path(.26, .38, .295, .135, .28, .425, .43, .26), 0.,
                path(-.33, -.28, -.02, .21, .424, .34, .08, -.33)]
        return dict(wrist=np.array(hand)*self.k, phase=phase, lean=path(.09,.21,.11,-.02,.025,.095,.12,.09),
                    bob=path(-.028,-.072,-.057,-.037,0,0,-.02,-.028),
                    twist=self.arm * path(0,.1,.21,.17,-.06,-.12,-.08,0),
                    turn=.1*np.sin(1.78*t) if min(past,future) > .6 else 0.,
                    nod=path(.02,.06,-.12,-.17,-.27,-.34,-.20,.02))

    def _goal(self, s, hipc, Rt, S, st):
        if "wrist" not in st:
            return super()._goal(s, hipc, Rt, S, st)
        if s == self.arm:
            return S + st["wrist"], np.array([.52, .32*s, -1.]), True
        return S + [.31*self.k, -.085*s, -.235*self.k], np.array([-.3,.75*s,-.9]), True

    def ball(self, f):
        """Ball centre in the palm. The model's fingers extend past the wrist."""
        state = self.state(f/self.fps)
        j = self.solve(state)["j"][self.arm]
        forearm = (j["Wr"] - j["E"]) / self.l2
        # Palm faces up as the ball rises, then forward at the top of the stroke.
        u = np.clip((state["phase"]+7)/4, 0., 1.)
        palm = np.array([u, self.arm*.75*np.sin(u*np.pi), 1.-u])
        palm -= (palm @ forearm) * forearm
        point = j["Wr"] + forearm * (.116*self.k) + palm * (.098 / np.linalg.norm(palm))
        return self.F(point)


class Throws:
    def __init__(self, data, match, fps, hubs, first, last, seed):
        if data["match"] != match or fps != data["fps"]:
            raise ValueError("Outpost cues have the wrong match or frame rate")
        self.fps = fps
        self.figures, self.lifts, self.pairs = {}, {}, []
        rng = np.random.default_rng([seed, 525])
        T, spread = data["to_rim_s"], data["spread_m"]
        if not (.8 <= T <= 1.6 and 0 < spread <= 1.5):
            raise ValueError("Invalid outpost arc or spread")
        for al, group in data["players"].items():
            rack = {b["name"]: np.array(b["loc"]) for b in FM.outpost(al) if b["kind"] == "ball"}
            hub = hubs[al]
            queued = []
            for idx, player in enumerate(group):
                name = f"HP_{al}_{idx+1}"
                fig = self.figures[name] = Player(rng, player, al, hub, fps)
                for f in fig.times:
                    queued.append((f, name))
            for f, name in sorted(queued):
                if not rack:
                    raise ValueError(f"More throws than staged fuel at {al}")
                if f < first:
                    raise ValueError("Outpost throws must be within the simulation clock")
                if f > last:
                    break
                fig = self.figures[name]
                # Take a nearby ball from the exposed edge of the chute.
                point = fig.ball(f-8)
                source = min(rack, key=lambda n: np.linalg.norm(rack[n]-point))
                self.lifts[source] = (rack.pop(source), fig, f)
                origin = fig.ball(f)
                if 0 < origin[0] < FM.L:
                    raise ValueError("Outpost release must start behind the wall")
                duration = T + rng.uniform(-.065,.065)
                shot = dict(frame=f, p0=origin.tolist(), target=[*hub,shot_sim.RIM_Z],
                            T=duration, aim_sigma=spread)
                info = dict(launch_frame=f, slot=name, best_slot=name, team=None, kind="human_player",
                            target="own_hub", aimed_at_hub=True, alliance=al, human_player=True,
                            flight_time_s=round(duration,3), launch_xy=origin[:2].tolist(),
                            launch_height_m=float(origin[2]), aim_scatter_m=spread, rack_ball=source)
                self.pairs.append((shot, info))

    def before(self, source, frame):
        loc, player, f = self.lifts[source]
        if frame <= f-13:
            return loc.tolist(), "chute"
        u = min(1., (frame-f+13)/6)
        # Lift clear of the other balls before moving across the rack.
        p = loc + [0., 0., .205*min(1.,3*u)]
        k = max(0., (u-.23)/.77)
        p += k*(player.ball(frame)-p)
        return p.tolist(), "hand" if k == 1. else "lift"

    def stage(self, job):
        prior = len(job["static"])
        job["static"] = [b for b in job["static"] if b["name"] not in self.lifts]
        if prior - len(job["static"]) != len(self.lifts):
            raise ValueError("Outpost rack differs from the animated inventory")
        src, bf = job["source_frames"], job["blender_frames"]
        for name, fig in self.figures.items():
            times = {b+d: f+d for f,b in zip(src,bf) for d in (-1,0,1)}
            # Every frame through the throws. After that, sample the slow gaze.
            keep = sorted(b for b,f in times.items() if f <= fig.times[-1]+10 or f%9 == 0)
            keys = sorted(set(keep + [min(times),max(times)]))
            clock = dict(bf=keys, t=[times[k]/self.fps for k in keys])
            for piece in fig.emit(None, name, clock):
                piece["outpost"] = name
                job["movers"].append(piece)
