"""Scripted shooting: every launched ball has an owner and a known outcome.

The first simulated matches replayed the launches the pipeline detected in the real match. That copies the pipeline's
own gaps into the truth: many launches with no robot attached, and nearly every hub shot going in. Here the robots
still drive the real match's tracks, but what they launch is planned:

  who        each robot has its own shooter: scatter (how far a shot lands from where it was aimed), a steady error in
             range (always a little short or long), a firing rate, a longest range, and how much it passes
  when       a robot shoots while the match is in play, its own hub is lit, it is within range and slow enough, and it
             has fuel: its preload plus what it has collected from the floor, less what it has launched
  passes     a robot far from its hub with fuel on board sometimes lobs a few balls toward its own end; those are
             launches that are not shots, and are labelled so
  outcome    nobody decides it: shot_sim.py flies each ball with its aiming error, and a ball that drops through the
             hub's throat has scored. A miss is then sorted by where it came down: short, long, wide, or off the
             funnel or rim and out

Everything is a fixed function of the seed, the tracks and the collection times, so the same job gives the same match.
"""
from __future__ import annotations

import numpy as np

import shot_sim as SS

PRELOAD, CAPACITY = 8, 45
SCATTERS = (0.10, 0.15, 0.20, 0.26, 0.33, 0.42)     # m at 10 ft, one per robot, dealt out by the seed


def profiles(slots: dict, seed: int) -> dict:
    """slots: {slot: dict(team, alliance)} -> {slot: shooter profile}."""
    rng = np.random.default_rng([seed, 7])
    order = rng.permutation(len(SCATTERS))
    out = {}
    for i, slot in enumerate(slots):
        g = np.random.default_rng([seed, 7, int(slots[slot]["team"])])
        out[slot] = dict(scatter_m=float(SCATTERS[order[i % len(SCATTERS)]]), range_bias_m=round(float(g.normal(0, 0.10)), 3),
                         rate_per_s=round(float(g.uniform(2.5, 5.0)), 2), max_range_m=round(float(g.uniform(4.5, 6.5)), 2),
                         wild_share=round(float(g.uniform(0.01, 0.05)), 3), pass_keenness=round(float(g.uniform(0.2, 1.0)), 2))
    return out


def turret_angle(outlet, position, yaw, pitch, roll, target):
    """Azimuth of the target about the rotary axis, in the chassis plane."""
    if not outlet.get('aim_pivot'):
        return np.arctan2(target[1]-position[1],target[0]-position[0])-yaw
    import ride_sim
    rot = ride_sim.rotation(yaw,pitch,roll)
    offset = np.asarray(target)[:2] - (rot @ outlet['xyz'] + position)[:2]
    u,v = np.linalg.solve(rot[:2,:2],offset)
    return np.arctan2(v,u)


def release(outlet, position, yaw, pitch, roll, target):
    """Outlet in robot coordinates including ride, pitch positive nose-up.

    A rotating head points at the planned target. The fixed exit of the
    other designs stays on the launcher end even if the robot strafes.
    """
    x,y,z = outlet["xyz"]
    reach = outlet.get("turret_radius",0.)
    if reach:
        a = turret_angle(outlet,position,yaw,pitch,roll,target)
        x,y = x+reach*np.cos(a),y+reach*np.sin(a)
    y,z = y*np.cos(roll)-z*np.sin(roll), z*np.cos(roll)+y*np.sin(roll)
    x,z = x*np.cos(pitch)-z*np.sin(pitch), z*np.cos(pitch)+x*np.sin(pitch)
    return (float(position[0]+x*np.cos(yaw)-y*np.sin(yaw)),float(position[1]+x*np.sin(yaw)+y*np.cos(yaw)),
            float(position[2]+z))


def bank_outlet(shooter, name):
    """Shared definition for construction, animation and launch mechanics.

    Coordinates are local to the chassis. A rotating mount lists its pivot
    at exit height. Its tip is a further turret_radius along the barrel.
    """
    outlet = dict(xyz=shooter["outlets"][name])
    if shooter["kind"] == "turret":
        outlet.update(aim_pivot=True, turret_radius=shooter["turret_radius"])
    return outlet


def bank_aim(shooter, name, pose, velocity, goal, T):
    """Resolve the *mechanical* aim, before shot error and drag.

    A turning head leads for chassis motion. A fixed roller can set range
    but cannot swivel or converge the outside lanes on the centre. Project
    the desired displacement onto its one axis. Carry the platform velocity
    over the flight, with a small allowance for air resistance.
    """
    import ride_sim
    position, yaw, pitch, roll = pose
    rot = ride_sim.rotation(yaw, pitch, roll)
    outlet = bank_outlet(shooter, name)
    drift = np.asarray(velocity) * (.94 * T)
    aim = np.asarray(goal[:2]) - drift
    origin = np.array(release(outlet, *pose, aim))
    if shooter["kind"] == "turret":
        theta = float(turret_angle(outlet, *pose, aim))
        axis = aim - origin[:2]
        axis = axis / max(np.linalg.norm(axis), 1e-6)
        target = np.asarray(goal[:2])
    else:
        theta = None
        beta = np.radians(shooter["bearing_deg"])
        axis = rot[:2, :2] @ [np.cos(beta), np.sin(beta)]
        axis /= np.linalg.norm(axis)
        centre = (rot @ np.mean(list(shooter["outlets"].values()), axis=0) + position)[:2]
        target = origin[:2] + drift + axis * np.dot(aim - centre, axis)
    return origin, axis, target, theta


def unfunded(info, pickups, limits):
    """Flight indices to remove before resimulating. Floor pickup at f counts before launch at f.

    Test every prefix, including simultaneous launches and empty-then-refilled bins.
    Each removed shot can affect later floor traffic, so callers must repeat the check.
    """
    held = {s: PRELOAD for s in limits}
    missing = set()
    events = [(int(f), -1, s) for f, s, _ in pickups]
    events.extend((int(r["launch_frame"]), j, r["slot"]) for j, r in enumerate(info) if not r["human_player"])
    for _, j, s in sorted(events):
        if j < 0:
            held[s] += 1
            if held[s] > limits[s]:
                raise ValueError(f"Floor collected past capacity for {s}")
        elif held[s]:
            held[s] -= 1
        else:
            missing.add(j)
    return missing


def plan(tracks: dict, slots: dict, hubs: dict, events: dict, lit, collect: dict, fps: float, f0: int, f_last: int,
         prof: dict, seed: int, field, limits=None, outlets=None, tray_reach=None) -> tuple[list, list]:
    """tracks: {slot: (x, y, yaw, speed) arrays from frame f0}. hubs: {alliance: (x, y)}. lit(alliance, frame) -> bool.
    collect: {slot: frames at which the robot took a ball off the floor}.
    tray_reach: optional available reach of the pickup roller at each frame, in metres.
    Returns (shots for shot_sim.simulate, one info dict per shot), both sorted by launch frame."""
    Lf, Wf = field
    out = []
    for slot, (x, y, _yaw, sp) in tracks.items():
        p, al = prof[slot], slots[slot]["alliance"]
        # A fixed launcher may fire out the back, or over the intake.
        # Use the nominal axis only to open a shooting window. The aim
        # and ball scatter are still simulated rather than copied from video.
        outlet = (outlets or {}).get(slot)
        reach = (tray_reach or {}).get(slot)
        blocked = ((np.asarray(reach) < outlet["feed_clearance_m"]) if reach is not None
                   and outlet and "feed_clearance_m" in outlet else None)
        if outlet:
            forward = np.radians(outlet.get('bearing_deg',180))
            alignment = np.cos(np.radians(outlet.get('arc_deg',38.)))

        def lined_up(u,v):
            if not outlet or 'turret_radius' in outlet:
                return True
            axis = _yaw[i]+forward
            return u*np.cos(axis)+v*np.sin(axis) >= alignment*np.hypot(u,v)

        capacity = limits[slot] if limits else CAPACITY
        hx, hy = hubs[al]
        g = np.random.default_rng([seed, 11, int(slots[slot]["team"])])
        cf, ci = sorted(collect.get(slot, [])), 0
        hopper, settled, next_ok, pass_left = PRELOAD, 0, 0, 0
        for f in range(f0, min(f_last, f0 + len(x) - 1) + 1):
            while ci < len(cf) and cf[ci] <= f:
                hopper, ci = min(capacity, hopper + 1), ci + 1
            in_play = events["match_start"] <= f < events["auto_end"] - 6 or events["teleop_start"] <= f < events["match_end"] - 6
            # A closed tray can strand the last few balls at the outer lip.
            # Keep them on board until the tray can extend again. Never add
            # a dummy load or remove unlaunched balls from the budget.
            held = outlet["trapped_balls"] if blocked is not None and blocked[f-f0] else 0
            if not in_play or hopper <= held:
                settled, pass_left = 0, 0
                continue
            i = f - f0
            px, py, v = float(x[i]), float(y[i]), float(sp[i])
            d = float(np.hypot(px - hx, py - hy))
            u = np.array([hx - px, hy - py]) / max(d, 1e-6)
            if (lit(al,f) and (outlet or {}).get('min_range_m',1.7) < d < p["max_range_m"]
                    and v < (outlet or {}).get('max_speed_mps',1.2) and lined_up(hx-px,hy-py)):
                settled += 1
                pass_left = 0
                if settled < int((outlet.get('settle_s',.19) if outlet else .30) * fps) or f < next_ok:
                    continue
                wild = g.random() < p["wild_share"]                    # a misfeed: the ball comes out anyhow
                sigma = (p["scatter_m"] * max(0.6, d / 3.05) + 0.15 * v) * (4.0 if wild else 1.0)
                bias = p["range_bias_m"] * d / 3.05
                T = float(np.clip(0.95 + 0.05 * d + g.uniform(-0.05, 0.15), 0.9, 2.2))
                out.append((dict(frame=f, p0=(px + 0.15 * u[0], py + 0.15 * u[1], 0.55),
                                 target=(hx + bias * u[0], hy + bias * u[1], SS.THROAT_Z + 0.15), T=T, aim_sigma=float(sigma)),
                            dict(launch_frame=f, slot=slot, best_slot=slot, team=slots[slot]["team"], alliance=al, kind="shot",
                                 target="own_hub", aimed_at_hub=True, human_player=False, launch_xy=[round(px, 3), round(py, 3)],
                                 distance_m=round(d, 3), robot_speed=round(v, 3), aim_scatter_m=round(float(sigma), 3),
                                 aim_bias_m=round(float(bias), 3), wild=bool(wild), flight_time_s=round(T, 3))))
                hopper -= 1
                next_ok = f + max(1, int(round(fps / p["rate_per_s"] * g.uniform(0.7, 1.4))))
                # A sparse hopper can leave the last few balls waiting for
                # the next feed. Delay that transition once, even if the
                # robot stays aimed. The balls remain in the actual ledger.
                if outlet and hopper == outlet.get("tail_balls"):
                    next_ok += int(round(float(outlet["tail_delay_s"]) * fps))
                continue
            settled = 0
            if pass_left == 0 and d > 6.5 and hopper >= 6 and v < 1.8 and g.random() < 0.6 * p["pass_keenness"] / fps:
                pass_left = int(g.integers(3, min(hopper, 12) + 1))
            if pass_left and f >= next_ok and d > 5.0:
                ang, r = g.uniform(0, 2 * np.pi), g.uniform(1.6, 3.2)        # a spot near its own hub, on the floor
                tx, ty = float(np.clip(hx + r * np.cos(ang), 0.6, Lf - 0.6)), float(np.clip(hy + r * np.sin(ang), 0.6, Wf - 0.6))
                if not lined_up(tx-px,ty-py):
                    pass_left = 0
                    continue
                dd = float(np.hypot(tx - px, ty - py))
                if dd > 10.0:                                                # a lob only carries so far
                    tx, ty, dd = px + (tx - px) * 10.0 / dd, py + (ty - py) * 10.0 / dd, 10.0
                T = 0.45 + 0.09 * dd + float(g.uniform(0, 0.2))
                out.append((dict(frame=f, p0=(px, py, 0.55), target=(tx, ty, 0.075), T=T, aim_sigma=0.25),
                            dict(launch_frame=f, slot=slot, best_slot=slot, team=slots[slot]["team"], alliance=al, kind="pass",
                                 target="pass", aimed_at_hub=False, human_player=False, launch_xy=[round(px, 3), round(py, 3)],
                                 distance_m=round(dd, 3), robot_speed=round(v, 3), flight_time_s=round(T, 3))))
                hopper -= 1
                pass_left -= 1
                next_ok = f + max(1, int(round(fps / 2.5 * g.uniform(0.7, 1.4))))
            elif pass_left and d <= 5.0:
                pass_left = 0
    out.sort(key=lambda so: so[0]["frame"])
    return [s for s, _ in out], [i for _, i in out]


def classify(info: list, spos: np.ndarray, f0: int, hubs: dict, hub_index: dict, lit, *, through=None, states=None, fps=None) -> None:
    """Add each launch's outcome to its info dict, from what the physics did.
    spos: (F, N, 3) from shot_sim. hub_index: {0 or 1: alliance}, as given to shot_sim."""
    for j, inf in enumerate(info):
        if through is not None:
            # The right shutter neighbour exists only for exposure blur.
            # Do not count a crossing on that sample or call a rising
            # ball a miss just because its trajectory is still incomplete.
            if inf.get("scored_frame", through) > through:
                del inf["hub"], inf["scored_frame"]
            for key in ("exit_frame", "handoff_frame", "rest_outside_frame"):
                if inf.get(key, through) > through:
                    del inf[key]
            if ("scored_frame" not in inf and states[through-f0, j] == 1
                    and through-inf["launch_frame"] < (inf["flight_time_s"]+.18)*fps):
                inf["outcome"] = "in_flight"
                continue
        if "scored_frame" in inf:
            al = hub_index[int(inf["hub"])]
            inf["scored_hub"] = al
            inf["counted"] = bool(lit(al, inf["scored_frame"]))        # a dark hub takes the ball but does not count it
            inf["outcome"] = "scored" if inf["aimed_at_hub"] else "scored_by_chance"
            continue
        if not inf["aimed_at_hub"]:
            inf["outcome"] = "pass" if inf.get("kind") == "pass" else "not_a_shot"
            continue
        inf["outcome"] = "missed"
        hx, hy = hubs[inf["alliance"]]
        i0 = inf["launch_frame"] - f0
        tr = spos[i0:i0 + 120, j].astype(float)
        tr = tr[np.isfinite(tr[:, 0])]
        if len(tr) < 3:
            inf["miss_kind"] = "unknown"
            continue
        down = np.flatnonzero((np.diff(tr[:, 2]) < 0) & (tr[1:, 2] < SS.RIM_Z)) + 1
        apex = float(tr[:, 2].max())
        q = tr[down[0]] if len(down) else tr[-1]
        way = np.array([hx, hy]) - tr[0, :2]
        way /= max(np.linalg.norm(way), 1e-6)
        rel = q[:2] - [hx, hy]
        along, across = float(rel @ way), float(rel[0] * way[1] - rel[1] * way[0])
        inf["miss_offset_m"] = [round(along, 3), round(across, 3)]     # where it came down to rim height: along the shot, across it
        if apex < SS.RIM_Z:
            inf["miss_kind"] = "short"                                 # never got up to the rim
        elif np.hypot(along, across) < SS.RIM_R + 0.08:
            inf["miss_kind"] = "rim_out"                               # onto the funnel or rim, and out again
        elif abs(across) > abs(along):
            inf["miss_kind"] = "wide"
        else:
            inf["miss_kind"] = "short" if along < 0 else "long"


def summary(info: list, slots: dict, prof: dict) -> dict:
    """Per robot and per alliance: what was launched and what became of it."""
    robots = {}
    for slot, m in slots.items():
        mine = [i for i in info if i.get("slot") == slot and not i.get("human_player")]
        shots = [i for i in mine if i["aimed_at_hub"]]
        kinds: dict[str, int] = {}
        for i in shots:
            if i["outcome"] == "missed":
                kinds[i["miss_kind"]] = kinds.get(i["miss_kind"], 0) + 1
        robots[slot] = dict(team=m["team"], alliance=m["alliance"], launches=len(mine), shots=len(shots),
                            scored=sum(i["outcome"] == "scored" for i in shots),
                            scored_and_counted=sum(i["outcome"] == "scored" and i["counted"] for i in shots),
                            missed=sum(i["outcome"] == "missed" for i in shots), missed_by_kind=kinds,
                            passes=sum(i.get("kind") == "pass" for i in mine),
                            passes_into_a_hub=sum(i["outcome"] == "scored_by_chance" for i in mine), shooter=prof.get(slot))
        if "bank" in prof.get(slot, {}):
            robots[slot]["unresolved_shots"] = sum(i["outcome"] == "in_flight" for i in shots)
    alliances = {}
    for al in ("red", "blue"):
        inh = [i for i in info if i.get("scored_hub") == al]
        alliances[al] = dict(balls_into_its_hub=len(inh), counted=sum(i["counted"] for i in inh),
                             by_robots=sum(not i.get("human_player") for i in inh),
                             by_human_players=sum(bool(i.get("human_player")) for i in inh))
    hp = [i for i in info if i.get("human_player")]
    return dict(robots=robots, alliances=alliances,
                human_players=dict(throws=len(hp), into_a_hub=sum("scored_frame" in i for i in hp)))


def _at(series, frame):
    val = None
    for f, v in series or []:
        if f > frame:
            break
        val = v
    return val


def bar_read(real: dict | None, info: list, lit_ignored=None) -> dict:
    """The bars' values with the fuel counts and scores taken from the simulated balls.
    Fuel: balls through each hub while it was lit. Score: that count plus whatever the real match's bar showed beyond
    its own fuel count at that moment (points that are not fuel). Timer, shift and arrows stay as the real match's."""
    out = dict(real or {})
    for al in ("red", "blue"):
        frames = sorted(i["scored_frame"] for i in info if i.get("scored_hub") == al and i.get("counted"))
        fuel = [[0, 0]]
        for f in frames:
            if fuel[-1][0] == f:
                fuel[-1][1] += 1
            else:
                fuel.append([f, fuel[-1][1] + 1])
        rs, rf = (real or {}).get(f"{al}_score") or [], (real or {}).get(f"{al}_fuel") or []
        marks = sorted({f for f, _ in fuel} | {f for f, v in rs if v is not None} | {f for f, v in rf if v is not None})
        score = []
        for f in marks:
            extra = max(0, (_at(rs, f) or 0) - (_at(rf, f) or 0))
            val = (_at(fuel, f) or 0) + extra
            if not score or score[-1][1] != val:
                score.append([f, val])
        out[f"{al}_fuel"], out[f"{al}_score"] = fuel, score
    return out
