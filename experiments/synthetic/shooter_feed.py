"""Optional team launchers. Schedule feed opportunities, then run one live
inventory per robot in chronological order with both physics integrators.

A wide roller shares a range setting and feed pulse. Turning heads each have
their own clock. An opportunity with no fuel never becomes a flight, a floor
ball, a score, an animation key or a truth record.
"""
from __future__ import annotations

import numpy as np

import fuel_sim as floor
import shot_plan as plan
import shot_sim as flight


def hopper(spec):
    """Share the working load limit and pile height between physics and geometry.

    A heaped load can stand above the tray rim. Older single-exit jobs keep
    their original count and lid height.
    """
    bank = spec["shooter"]
    changes = bank.get("load", {})
    if not changes.keys() <= {"capacity", "ceiling"}:
        raise ValueError("Only the load limit and pile height may change")
    hp = {**spec["hopper"], **changes}
    if type(hp["capacity"]) is not int or not 0 < hp["capacity"] <= 3 * hp["columns"] * 4:
        raise ValueError("Invalid working load")
    if not hp["bottom"] < hp.get("ceiling", .555) < 1:
        raise ValueError("Invalid load height")
    return hp


def validate(spec, diameter, fps):
    bank = spec["shooter"]
    kind = bank["kind"]
    if kind == "spill":
        from preload_rack import validate as check_rack
        return check_rack(spec, diameter, fps)
    if kind == "none":
        if bank["outlets"] or bank["rate_per_s"] or hopper(spec)["capacity"] != plan.PRELOAD:
            raise ValueError("A sealed robot has only its preload and no feed or outlets")
        return bank
    xyz = np.array(list(bank["outlets"].values()), float)
    n = len(xyz)
    if kind not in ("turret", "wide", "fixed") or not n or xyz.shape != (n, 3):
        raise ValueError("Expected one or more named outlets")
    if not np.isfinite(xyz).all() or np.any(xyz[:, 2] < diameter):
        raise ValueError("Invalid outlet position")
    rate_ok = bank["rate_per_s"] == 0 if bank.get("inactive") else 0 < bank["rate_per_s"] <= fps
    if not (rate_ok and 0 < bank["max_speed_mps"] < 10 and 0 < bank["settle_s"] < 2):
        raise ValueError("Invalid feed rate, shooting speed or settling time")
    if not 0 <= bank.get("motion_error_s", .15) < 1:
        raise ValueError("Invalid time uncertainty for a moving shooter")
    if not .75 <= bank["rim_time_s"] <= 1.4:
        raise ValueError("Expected the flight time to the rim for a 10 ft shot")
    if "tail_balls" in bank or "tail_delay_s" in bank:
        if not (0 < bank.get("tail_balls", 0) < hopper(spec)["capacity"] and 0 <= bank.get("tail_delay_s", -1) < 5):
            raise ValueError("Invalid last-ball delay")
    reach = bank.get("turret_radius", 0.)
    if kind == "turret":
        if not 0 < reach < .25:
            raise ValueError("Turning heads require a pivot and a positive reach")
        lags = bank.get("spinup_s", {})
        if not lags.keys() <= bank["outlets"].keys() or not all(0 <= v < 1 for v in lags.values()):
            raise ValueError("Invalid spin-up offset")
    elif reach or not (0 < bank["arc_deg"] <= 90 and np.isfinite(bank["bearing_deg"])):
        raise ValueError("Fixed banks require a chassis axis and a firing sector")
    if kind == "wide":
        weights = np.array(bank["volley_weights"])
        if not 0 <= bank.get("recovery_per_ball", 0) <= 1:
            raise ValueError("Use a fraction for the load-dependent part of roller recovery")
        if (n < 2 or weights.shape != (n,) or weights.min() < 0 or not np.isclose(weights.sum(), 1.)
                or not 0 <= bank["stagger_s"] <= .14):
            raise ValueError("Specify probabilities for one through N balls per pulse")
    elif kind == "fixed" and n != 1:
        raise ValueError("Use wide for a multi-lane fixed bank")
    for i, point in enumerate(xyz):
        if np.any(np.linalg.norm(xyz[:i, :2] - point[:2], axis=1) < diameter + 2 * reach):
            raise ValueError("Adjacent balls can overlap at release")
    return bank


def _pulses(bank, modes, fps, rng, rates=None):
    """Yield (track index, purpose, [(index, outlet), ...]) for each group."""
    names = list(bank["outlets"])
    def rate(i):
        return bank["rate_per_s"] if rates is None else rates[i]

    settle = max(1, round(fps * bank["settle_s"]))
    changes = np.flatnonzero(np.diff(np.r_[0, modes, 0]))
    ready = dict.fromkeys(names, 0)
    cold = True
    for start, end in zip(changes, changes[1:]):
        mode = modes[start]
        if not mode or end - start < settle:
            continue
        launch = start + settle - 1
        if bank["kind"] == "wide":
            prob = bank["volley_weights"]
            mean = np.dot(prob, np.arange(1, len(names) + 1))
            stagger = round(bank["stagger_s"] * fps)
            while launch < end:
                count = rng.choice(len(prob), p=prob) + 1
                batch = []
                for j, name in enumerate(rng.permutation(names)[:count]):
                    delay = int(rng.integers(stagger + 1)) if j else 0
                    i = max(launch + delay, ready[name])
                    if i < min(end, launch + stagger + 1):
                        batch.append((int(i), str(name)))
                        ready[name] = i + max(1, round(.095 * fps))
                if batch:
                    yield launch, mode, sorted(batch)
                # A heavily loaded roller can take longer to recover after
                # a full row than after a single ball. Keep its nominal rate.
                weight = bank.get("recovery_per_ball", 0)
                load = mean + weight * (count - mean)
                jitter = rng.uniform(.71, 1.29)
                if weight:
                    jitter += (1 - jitter) * (.7 * weight)
                launch += max(stagger + 1, round(fps * load / rate(launch) * jitter))
        else:
            # Each wheel set can recover independently. Nearby starts on
            # separate heads share a volley label, never a firing clock.
            gap = fps * len(names) / rate(launch)
            stream = []
            for j, name in enumerate(rng.permutation(names)):
                phase = int(rng.integers(max(1, round(gap)))) if j else 0
                if cold and name in bank.get("spinup_s", {}):
                    phase = round(fps * bank["spinup_s"][name])
                i = max(ready[name], launch + phase)
                while i < end:
                    stream.append((int(i), str(name)))
                    step = fps * len(names) / rate(i)
                    i += max(1, round(step * rng.uniform(.73, 1.27)))
                ready[name] = i
            if stream:
                cold = False
            group = []
            for i, name in sorted(stream):
                if group and (i - group[0][0] > round(.063 * fps) or name in [v for _, v in group]):
                    yield group[0][0], mode, group
                    group = []
                group.append((i, name))
            if group:
                yield group[0][0], mode, group


def _windows(track, bank, prof, outlet, hub, al, events, lit, f0, fps, n):
    """Select plausible shot and pass windows from position, speed and aim.

    The approach to the next active period is allowed for the time spent
    in flight. Only the actual crossing time determines whether it counts.
    """
    from scipy.ndimage import gaussian_filter1d
    x, y, yaw, speed = (v[:n] for v in track)
    path = np.column_stack((x, y))
    vel = gaussian_filter1d(np.gradient(path, axis=0) * fps, .13 * fps, axis=0)
    delta = hub - path
    d = np.linalg.norm(delta, axis=1)
    frames = np.arange(n) + f0
    playing = (((frames >= events["match_start"]) & (frames < events["auto_end"] - 6)) |
               ((frames >= events["teleop_start"]) & (frames < events["match_end"] - 6)))
    active = np.array([lit(al, int(f) + round(.95 * fps)) for f in frames])
    # The backstop faces the neutral zone. A shot comes from the alliance
    # side of the starting line, not through the back of the net.
    sign = 1 if al == "blue" else -1
    own = sign * delta[:, 0] > flight.H
    shot = (playing & active & own & (speed < bank["max_speed_mps"])
            & (d > outlet["min_range_m"]) & (d < prof["max_range_m"]))
    # A pass is directed into free space beside the hub, on the near
    # side of the end wall. Avoid the line of the backstop.
    spot = np.zeros_like(path)
    spot[:, 0] = hub[0] - sign * 2.45
    spot[:, 1] = hub[1] + np.where(y > hub[1], 2.28, -2.28)
    passing = (playing & (sign * delta[:, 0] < -2.4) & (speed < 2.4)
               & (np.linalg.norm(spot - path, axis=1) < 10.5))
    if bank["kind"] != "turret":
        bearing = yaw + np.radians(bank["bearing_deg"])
        axis = np.column_stack((np.cos(bearing), np.sin(bearing)))

        def aligned(offset, arc):
            return np.sum(axis * offset, axis=1) > np.cos(np.radians(arc)) * np.linalg.norm(offset, axis=1)

        shot &= aligned(delta - vel * 1.08, bank["arc_deg"])
        passing &= aligned(spot - path - vel, 12.)
    return np.where(shot, 1, np.where(passing, 2, 0)), vel, spot


def driver_cues(data, match, fps, slots, banks):
    """Optional pauses and slower feed settings. Source frame spans are half open.

    A pause can only remove opportunities. It never calls for a shot, changes
    the chassis, adds fuel or supplies a desired score.
    """
    if data.get("match") != match or data.get("fps") != fps:
        raise ValueError("Wrong driver cue match or time base")
    holds, rates = {}, {}
    for slot, row in data["robots"].items():
        if slot not in slots or str(slots[slot]["team"]) != str(row["team"]):
            raise ValueError(f"Driver cue for wrong robot in {slot}")
        holds[slot] = []
        previous = -1
        for lo, hi in row.get("hold", ()):
            if not (type(lo) is type(hi) is int and 0 <= lo < hi and lo >= previous):
                raise ValueError(f"Expected ordered, disjoint pause spans in {slot}")
            holds[slot].append([lo, hi])
            previous = hi
        previous = -1
        for lo, hi, rate in row.get("slow", ()):
            if not (type(lo) is type(hi) is int and 0 <= lo < hi and lo >= previous
                    and type(rate) in (float, int) and 0 < rate <= banks[slot]["rate_per_s"]):
                raise ValueError(f"Invalid time span or feed setting in {slot}")
            rates.setdefault(slot, []).append([lo, hi, rate])
            previous = hi
    return holds, rates


def schedule(tracks, ride, slots, banks, outlets, profiles, hubs, events, lit, humans, f0, last, fps, seed,
             holds=None, tray_reach=None, slow=None):
    pairs = []
    for slot, meta in slots.items():
        bank, prof = banks[slot], profiles[slot]
        prof.update(rate_per_s=bank["rate_per_s"], bank=bank)
        if bank["kind"] == "spill":
            from preload_rack import drops
            pairs.extend(drops(tracks[slot], ride[slot], slot, meta, bank, f0, last, fps))
            continue
        if bank["kind"] == "none" or bank.get("inactive"):
            continue
        al = meta["alliance"]
        rng = np.random.default_rng([seed, 31, int(meta["team"])])
        x, y, yaw, speed = tracks[slot]
        z, pitch, roll = ride[slot]
        hub = np.asarray(hubs[al])
        n = min(len(x), last - f0 + 1)
        modes, vel, spots = _windows(tracks[slot], bank, prof, outlets[slot], hub, al, events, lit, f0, fps, n)
        lip = outlets[slot]
        reach = (tray_reach or {}).get(slot)
        for lo, hi in (holds or {}).get(slot, ()):
            modes[max(0, lo - f0):max(0, hi - f0)] = 0
        rates = np.full(n, bank["rate_per_s"], dtype=float)
        for lo, hi, rate in (slow or {}).get(slot, ()):
            rates[max(0, lo - f0):max(0, hi - f0)] = rate
        for start, purpose, group in _pulses(bank, modes, fps, rng, rates):
            scoring = bool(purpose == 1)
            goal = hub if scoring else spots[start]
            d = float(np.linalg.norm(goal - [x[start], y[start]]))
            # Fitted to moving yellow in both cameras. The reference time is
            # to rim height on the way down. Longer shots need more loft.
            T = (float(np.clip(bank["rim_time_s"] + .095 * (d - 3.048) + rng.uniform(-.04, .04), .83, 1.26))
                 if scoring else .48 + .09 * d + rng.uniform(.03, .17))
            shared = rng.normal(size=2)
            for i, name in group:
                f = f0 + i
                pose = ([x[i], y[i], z[i]], yaw[i], pitch[i], roll[i])
                origin, axis, tip, angle = plan.bank_aim(bank, name, pose, vel[i], goal, T)
                # Keep the original per-team range bias and distance/speed
                # scatter. A common wheel bank shares most of each error.
                wild = rng.random() < prof["wild_share"]
                time_error = bank.get("motion_error_s", .15)
                sigma = (prof["scatter_m"] * max(.6, d / 3.05) + time_error * speed[i]) * (4 if wild else 1)
                bias = prof["range_bias_m"] * d / 3.05
                share = .94 if bank["kind"] == "wide" else 0.
                miss = shared * share + rng.normal(size=2) * np.sqrt(1 - share**2)
                tip = tip + bias * axis + sigma * miss
                target = [*tip, flight.RIM_Z if scoring else .075]
                shot = dict(frame=f, p0=origin.tolist(), target=target, T=T)
                info = dict(launch_frame=f, slot=slot, best_slot=slot, team=meta["team"], alliance=al,
                            kind="shot" if scoring else "pass", target="own_hub" if scoring else "pass",
                            aimed_at_hub=scoring, human_player=False, launch_xy=[round(x[i], 3), round(y[i], 3)],
                            distance_m=round(d, 3), robot_speed=round(speed[i], 3), aim_scatter_m=round(sigma, 3),
                            aim_bias_m=round(bias, 3), wild=bool(wild), flight_time_s=round(T, 3),
                            release_xyz=shot["p0"], outlet=name, turret_angle_rad=angle,
                            axis_bearing_rad=float(np.arctan2(axis[1], axis[0])),
                            volley_id=f"{slot}_{f0+start}", shooter_kind=bank["kind"])
                # Preserve the tray interlock in the original aimed recipe.
                if reach is not None and "feed_clearance_m" in lip and reach[i] < lip["feed_clearance_m"]:
                    info["trapped_balls"] = lip["trapped_balls"]
                pairs.append((shot, info))
    for j, (shot, info) in enumerate(humans):
        pairs.append((shot, dict(info, outlet="hand", turret_angle_rad=None, shooter_kind="human",
                                 volley_id=f"HP_{j}", release_xyz=shot["p0"])))
    return sorted(pairs, key=lambda p: p[0]["frame"])


class Feed:
    """The floor owns the inventory. Only the flights accepted here exist."""

    def __init__(self, pairs, banks, limits, trajectory, fps):
        self.pairs = pairs
        self.count = len(pairs)
        self.banks = banks
        self.limits = limits
        self.fps = fps
        self.next_feed = dict.fromkeys(banks, 0)
        self.running_pass = dict.fromkeys(banks, -1)
        self.accepted = []
        self.trajectory = trajectory
        self.pending = next(trajectory)

    def step(self, frame, held):
        f, offered, arrivals = self.pending
        if frame != f:
            raise ValueError("Floor and flight clocks disagree")
        used = []
        for j in offered:
            r = self.pairs[j][1]
            if not r["human_player"]:
                s = r["slot"]
                bank = self.banks[s]
                if held[s] <= r.get("trapped_balls", 0) or f < self.next_feed[s]:
                    continue
                if r["kind"] == "pass":
                    if f > self.running_pass[s] and held[s] < .78 * self.limits[s]:
                        continue
                    self.running_pass[s] = f + round(.38 * self.fps)
                held[s] -= 1
                if held[s] == bank.get("tail_balls"):
                    self.next_feed[s] = f + round(bank["tail_delay_s"] * self.fps)
            used.append(int(j))
        self.accepted.extend(used)
        self.pending = self.trajectory.send(np.array(used, dtype=int))
        return arrivals


def simulate(pairs, banks, limits, staged, robots, hub_list, boxes, field, f0, f_end, fps, radius, seed,
             floor_seed, p_collect, surface=None, solids=(), *, returns=None):
    """Run the two integrators once. Compact only after the final handoff.

    Floor indices are [staged, staged+flight]. Re-map pickups along with
    positions and states, including balls which have already been recycled.
    """
    trajectory = flight.trajectory([shot for shot, _ in pairs], hub_list, field, fps, f0, f_end,
                                   radius, seed, surface, solids, coupled=True, returns=returns)
    stream = Feed(pairs, banks, limits, trajectory, fps)
    for s, bank in banks.items():
        if bank["kind"] == "spill":
            robots[s] = dict(robots[s], no_intake=True)
    log = []
    xy, present, counts, *z = floor.simulate(
        np.asarray(staged)[:, :2], robots, f0, f_end, fps, radius, field, boxes, seed=floor_seed,
        p_collect=p_collect, preload=plan.PRELOAD, capacity=limits, log=log, surface=surface, exchange=stream)
    pos, states, physics = stream.pending
    trajectory.close()
    ids = np.array(stream.accepted, dtype=int)
    n = len(staged)
    columns = np.r_[np.arange(n), n + ids]
    remap = {c: i for i, c in enumerate(columns)}
    log = [(f, slot, remap[ball]) for f, slot, ball in log]
    shots, info, spawns, sizes = [], [], [], {}
    for j in ids:
        shot, r = pairs[j]
        ev = physics[j]
        shots.append(shot)
        sizes[r["volley_id"]] = sizes.get(r["volley_id"], 0) + 1
        info.append(dict(r, **{k: v for k, v in ev.items() if k not in ("handoff", "final_state")}))
        spawns.append((ev["handoff_frame"], *ev["handoff"]) if "handoff" in ev else None)
    for r in info:
        r["volley_size"] = sizes[r["volley_id"]]
    if plan.unfunded(info, log, limits):
        raise ValueError("A release had no fuel")
    air = (shots, info, pos[:, ids], states[:, ids], [physics[j] for j in ids] + physics[-1:], spawns)
    ground = (xy[:, columns], present[:, columns], counts, *(v[:, columns] for v in z))
    return air, ground, log
