"""Check a team-shooters job after apply_look, before or after render_prep.

    python shooter_check.py --job /path/to/job --out /path/to/receipt.json

The proof uses the actual keys consumed by the renderer, not a fresh
evaluation of the shot planner. Use truth_check.py as well for the ID pass.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import ride_sim


def hand_distance(movers, player, t, centre):
    """Closest vertex of the cupped hand, using the actual forearm keys."""
    nearest = float('inf')
    for piece in movers:
        if piece.get('outpost') != player or not piece['name'].startswith(player + '_farm'):
            continue
        fr = piece["frames"]
        def interp(k):
            return np.array([np.interp(t, fr, y) for y in np.asarray(piece[k]).T])
        q = interp("quat")
        q /= np.linalg.norm(q)
        # Rotate the ball back to limb space by the inverse unit quaternion.
        v = centre - interp("loc")
        a = -q[1:]
        u = 2 * np.cross(a, v)
        local = v + q[0]*u + np.cross(a, u)
        nearest = min(nearest, np.linalg.norm(np.asarray(piece["verts"])-local, axis=1).min())
    return nearest


def check(job_dir):
    def read(name):
        return json.loads((job_dir / name).read_bytes())

    job = read("job.json")
    ledger = read("pickups.json")
    truth = read("scoring_truth.json")
    if not ledger.get("live_feed") or truth["match"] != job["match"] or ledger["match"] != job["match"]:
        raise ValueError("Expected a matching live feed and scoring truth")
    frames = np.asarray(job["source_frames"])
    index = {int(f): i for i, f in enumerate(frames)}
    at = dict(zip(frames, job["blender_frames"], strict=True))
    robots = {bot["slot"]: bot for bot in job["robots"]}
    poses = {k: {row[0]: row[1:] for row in rows} for k, rows in job["keys"].items() if k.startswith("robot_")}
    launches = {r["flight"]: r for r in truth["launches"]}
    if len(launches) != len(truth["launches"]):
        raise ValueError("Repeated flight number")
    counts = Counter()
    error, turn_error = 0., 0.
    groups, simultaneous = defaultdict(list), defaultdict(list)
    rack = {p["name"] for p in job["static"] if "_outpost_fuel" in p["name"]}
    deposits = {s: np.zeros(ledger["last"] - ledger["first"] + 2, int) for s in robots}
    withdrawals = {s: np.zeros_like(a) for s, a in deposits.items()}
    staged = ledger["staged"]
    picked = set()
    for f, s, ball in ledger["pickups"]:
        if ball in picked:
            raise ValueError(f"Ball {ball} collected twice")
        picked.add(ball)
        deposits[s][f - ledger["first"]] += 1
        if ball >= staged:
            j = ball - staged
            if j in launches and launches[j]["handoff_frame"] >= f:
                raise ValueError(f"Flight {j} collected before landing")
            if f in at and any(t >= at[f] for t in job["visible"].get(f"flight_{j}", [])):
                raise ValueError(f"Flight {j} visible after pickup")
            counts["recycled"] += 1
        elif f in at and job["floor_balls"]["gone_at"][ball] != at[f]:
            raise ValueError(f"Ball {ball} on floor after pickup")
    funded = {}
    for f, s, j in ledger["launches"]:
        if j in funded:
            raise ValueError(f"Duplicate release {j}")
        funded[j] = (s, f)
        if any(lo <= f < hi for lo, hi in ledger.get("feed_holds", {}).get(s, ())):
            raise ValueError(f"Launch during a feed hold for {s}")
        withdrawals[s][f - ledger["first"]] += 1
    mouths = {(r["slot"], r["launch_frame"], r["outlet"]) for r in launches.values() if not r["human_player"]}
    for s, bot in robots.items():
        load = ledger.get("preload_by_slot", {}).get(s, ledger["preload"]) + np.cumsum(deposits[s] - withdrawals[s])
        if np.any(load < 0) or np.any(load + withdrawals[s] > ledger["capacity"][s]):
            raise ValueError(f"Inventory out of range for {s}")
        if not np.array_equal(load[frames - ledger["first"]], bot["load"]):
            raise ValueError(f"Visible load differs from ledger for {s}")
        if "tray_load" in bot:
            packed = np.asarray(bot["tray_load"])
            visible = np.zeros(len(frames), int)
            for part in bot["parts"]:
                if part["kind"] != "ball":
                    continue
                if "feed_at" in part:
                    for i in part["feed_at"]:
                        if (s, frames[i]+1, part["outlet"]) not in mouths:
                            raise ValueError("Ball at rollers without a corresponding release")
                        visible[i] += 1
                        counts["fed_at_rollers"] += 1
                else:
                    visible += packed >= part["load_from"]
            if np.any(packed < 0) or not np.array_equal(visible, bot["load"]):
                raise ValueError(f"Roller and tray geometry disagree with load for {s}")
        counts["load_frames"] += len(frames)

    for j, r in launches.items():
        f, s = r["launch_frame"], r["slot"]
        if f not in index:
            continue
        t = at[f]
        name = f"flight_{j}"
        if r.get("rack_ball"):
            ball = r["rack_ball"]
            if not r["human_player"] or ball in rack or not ball.startswith(r["alliance"] + "_outpost_fuel"):
                raise ValueError(f"Duplicate or misplaced outpost ball {ball}")
            rack.add(ball)
            if not {at[u] for u in frames if u <= f}.issubset(job["visible"][name]):
                raise ValueError(f"Missing ball before throw {j}")
        elif min(job["visible"][name]) != t:
            raise ValueError(f"Wrong first visible frame for {name}")
        keys = job["keys"][name]
        if not np.all(np.isfinite(r["velocity_xyz_mps"])):
            raise ValueError(f"No initial velocity for {name}")
        # The first release can be on a constant segment after key reduction.
        xyz = [np.interp(t, [v[0] for v in keys], [v[k] for v in keys]) for k in (1, 2, 3)]
        recorded = np.asarray(r["release_xyz"])
        error = max(error, np.linalg.norm(xyz - recorded))
        counts["starts"] += 1
        if r["human_player"]:
            if j in funded or r["team"] is not None:
                raise ValueError("Human throw charged to a robot")
            if r.get("rack_ball"):
                if hand_distance(job["movers"], s, t, recorded) > job["floor_balls"]["r"] + .012:
                    raise ValueError(f"Ball {j} starts away from the player's hand")
                counts["rack_to_hand"] += 1
            continue
        groups[r["volley_id"]].append(r)
        simultaneous[s, f].append(recorded)
        bot = robots[s]
        if funded[j] != (s, f) or str(r["team"]) != str(bot["team"]) or r["alliance"] != bot["alliance"]:
            raise ValueError(f"Wrong owner for {name}")
        bank = ledger["shooters"][s]
        point = np.array(bank["outlets"][r["outlet"]], float)
        root = bot["name"]
        x, y, z, yaw, ey, roll = poses[root][t]
        if bank["kind"] == "turret":
            joint, = [q for q in bot["joints"] if q.get("outlet") == r["outlet"]]
            if not any(p.get("joint") == joint["name"] and p["kind"] == "mesh" for p in bot["parts"]):
                raise ValueError("Turret has no visible parts")
            a, b, h, theta = poses[root + "_" + joint["name"]][t]
            turn_error = max(turn_error, abs(np.angle(np.exp(1j * (theta - r["turret_angle_rad"])))))
            point[:2] = [a, b] + bank["turret_radius"] * np.array([np.cos(theta), np.sin(theta)])
            point[2] += h
            counts["turning"] += 1
        elif r["turret_angle_rad"] is not None:
            raise ValueError("Invalid angle on a fixed bank")
        world = ride_sim.rotation(yaw, -ey, roll) @ point + [x, y, z]
        error = max(error, np.linalg.norm(recorded - world))
        counts["robot_launches"] += 1
    if error > 2.e-6 or turn_error > 1.e-6:
        raise ValueError(f"Visible mechanism and flight disagree by {error} m / {turn_error} rad")
    for batch in groups.values():
        names = {r["outlet"] for r in batch}
        if len(names) != len(batch) or len({r["slot"] for r in batch}) != 1:
            raise ValueError("Duplicate outlet or mixed teams in one volley")
        if np.all(np.diff(frames) == 1) and any(
                (r["volley_size"] != len(batch)) for r in batch
                if frames[0]+4 <= r["launch_frame"] <= frames[-1]-4):
            raise ValueError("Wrong volley size")
    for balls in simultaneous.values():
        if len(balls) > 1:
            counts["side_by_side"] += 1
        for i, a in enumerate(balls):
            if any(np.linalg.norm(a-b) < 2*job["floor_balls"]["r"] for b in balls[:i]):
                raise ValueError("Simultaneous balls overlap")
    if frames[0] == ledger["first"] and np.all(np.diff(frames) == 1):
        if counts["rack_to_hand"] and len(rack) != 48:
            raise ValueError("Staged and thrown balls do not sum to two full racks")
        # Rebuild both running bars solely from the flights that went in.
        for al in ("red", "blue"):
            points = Counter(r["scored_frame"] for r in launches.values()
                             if r.get("counted") and r["scored_hub"] == al)
            bar = [[0, 0]]
            for f, value in sorted(points.items()):
                bar.append([f, bar[-1][1] + value])
            if bar != truth["bar"][al + "_fuel"] or bar != job["overlay"]["read"][al + "_fuel"]:
                raise ValueError("A displayed fuel total disagrees with the scored flights")
            counts[al] = bar[-1][1]
    return dict(counts=dict(counts), max_tip_error_m=float(error), max_angle_error_rad=float(turn_error))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = check(args.job)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(result)
