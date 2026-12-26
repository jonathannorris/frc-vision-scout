"""Side wheels follow the lowering arm. The bore catches before the tyres slip."""
import numpy as np
from scipy.interpolate import PchipInterpolator

import scoring25 as S
import coral25 as K
from coral25 import F25, C, B, Z, L2, smooth, apart25

START, END = -6, 13
ONT1, ONT2, TX = "2025oncmp_f1m1", "2025oncmp_f1m2", "2025cmptx_f1m1"


def boom(team, lift, angle):
    length, x, z, rake = S.BOOM[team]
    a = np.radians(angle)
    return x-rake*lift+length*np.cos(a), z+lift+length*np.sin(a)


def swing(team, level, tip, o, side, tuning=(0,)*8):
    """Solve the truck height and bumper range at capture. Roll through
    that pose without stopping or following the pipe with the wrist."""
    arm, low, down, span, back = S.HOOK[team][level]
    da, dp, height, along, lateral, time, fall, run = tuning
    high, op = level == 4, team == "2056"
    arm += da
    down += dp
    span += time
    grip = S.NIP + (.005 if op else -.022) + along
    depth = (.022 if high else .031) + height
    a = np.radians(down)
    p = tip + (L2-depth+grip)*(np.cos(a)*o+np.sin(a)*Z) + lateral*(np.cos(a)*Z-np.sin(a)*o)
    lift = p[2] - boom(team, 0., arm)[1]
    base = p @ o + boom(team, lift, arm)[0]
    j = np.arange(START, END+1)
    def curve(v):
        return PchipInterpolator([START, -2, 0, span*.54, span, END], v)(j)
    turn = 6 if op else 8
    ang = curve([arm+turn, arm+turn*.94, arm, arm+.63*(low-arm), low, low-4])
    if high:
        pitch = (90-ang+(down+arm-90)*(1-smooth(j/span)) if op else
                 curve([30, 33, down, 87, 104, 108]))
    else:
        pitch = curve([down-2, down-1, down, 32 if op else 23, 22 if op else 9, 17 if op else 5])
    h = lift + .014*smooth(-j/3) - fall*smooth(j/span) - .04*smooth((j-span)/7)
    # Start backing out as the swing levels off.
    dist = base + .023*smooth(-j/4) + .39*smooth((j-back-run+1)/8)
    x, z = boom(team, h, ang)
    d = np.radians(pitch)
    axis = -np.cos(d[:, None])*o - np.sin(d[:, None])*Z
    wrist = (dist-x)[:, None]*o + (tip @ side)*side + z[:, None]*Z
    centres = wrist + grip*axis
    samples = np.c_[centres, [F25.quat([1, 0, 0], a) for a in axis]]
    nip = wrist + S.NIP*axis
    cross = -np.sin(d[:, None])*o + np.cos(d[:, None])*Z
    fork = np.stack([nip + y*(F25.CORAL_R+S.TYRE-S.PINCH)*side + u*.016*cross
                     for y in (-1, 1) for u in (-1, 1)], axis=1)
    yaw = np.degrees(np.arctan2(-o[1], -o[0]))
    rows = np.c_[(dist[:, None]*o+(tip @ side)*side)[:, :2], np.full(len(j), yaw), h, ang, pitch]
    i = -START
    velocity = 15*(centres[i+1]-centres[i-1])
    omega = 15*np.cross(axis[i], axis[i+1]-axis[i-1])
    return rows, grip, samples[:i+1], np.r_[samples[i], velocity, omega], fork[i:]


def drop(release, fork, near=(), count=60):
    trace = np.zeros(((len(fork)-1)*K.EVERY, 2))
    state = np.zeros((len(near)+1, 13))
    if len(near):
        state[:-1, :7] = near
    state[-1] = release
    _, _, path, _ = K.run(state, [-1]*len(near)+[1], count, fork, trace)
    touch = np.flatnonzero(trace[:, 0])
    return path[:, -1], (touch[-1]+1)/K.EVERY, trace


def snapshot(spec, centre, at, ignore=None):
    out = []
    for p in spec["pieces"]:
        last = p["steps"][-1]
        if "sim" not in last or p is ignore or at < last["f"][0]:
            continue
        a = last["sim"]
        if at < a[-1][0]:
            v = a[np.searchsorted([j[0] for j in a], at, side="right")-1]
        else:
            v = a[-1]
        if np.linalg.norm(v[1:4]-centre) < 1.5:
            out.append(np.r_[v[1:4]-centre, v[4:]])
    return np.asarray(out).reshape(-1, 7)


def fit(spec, piece, row):
    """Search the capture, never edit a falling sample. Earlier scores
    act as fixed obstacles so a replay can't disturb another track."""
    t, lv, f = row["team"], row["level"], row["frame"]
    al, n = row["alliance"], row["branch"]
    tip, way = K.branch(al, n, lv)
    o, side, _ = K.frame(al, n)
    c = np.r_[F25.REEF[al], 0]
    st, last = piece["steps"][-2:]
    start = max(f-(5 if lv == 4 else 3), st["f"][0]+1)
    field = snapshot(spec, c, start, piece)
    near = field[np.linalg.norm(field[:, :3]-tip, axis=1) < .56]
    rng = np.random.default_rng([int(t), f])
    # The long top dwell is especially clear in A2940 and B1669.
    marker = (spec.get("match"), f)
    linger = t == "2056" and marker in ((ONT1, 2940), (ONT2, 1669))
    crossing = t == "2056" and marker == (ONT2, 2847)
    best = None
    for trial in range(320):
        tune = rng.uniform(-1, 1, 8)*[3, 4, .012, .028, .009, .8, .026, 1.4]
        if linger:
            tune[7] += 2.5
            tune[5] += .5
        if t == "4414":
            if lv == 4:
                tune[7] -= 1.1
            elif lv == 3:
                tune[5] += 1.
        rows, grip, held, release, fork = swing(t, lv, tip, o, side, tune)
        if min(rows[:, :2] @ o[:2]) < 1.281 or any(K.overlap(p[:3], p[3:]) > 0 for p in held):
            continue
        if K.cuts(held, near):
            continue
        path, contact, trace = drop(release, fork, near)
        if not K.seated(path[-1, :3], path[-1, 3:], tip, way, lv, o):
            continue
        seat = next(j for j, p in enumerate(path) if K.seated(p[:3], p[3:], tip, way, lv, o))
        clear = int(np.ceil(contact))
        slip = abs(trace[:, 1]).sum()*K.DT
        if contact < 2.5 or clear > END-2 or np.any(trace[:round(contact*K.EVERY), 0] == 0):
            continue
        if max(K.overlap(p[:3], p[3:]) for p in path[:13]) > .0045:
            continue
        goal = 6 if lv == 4 else 4.3
        score = abs(contact-goal)+.64*abs(seat-(7 if lv == 4 else 5))-26*min(slip, .06)
        if linger:
            stand = np.degrees(np.arcsin(np.clip(abs(K.axis(path[5:8, 3:])[:, 2]), 0, 1)))
            score = abs(contact-8)+abs(seat-10)+.08*(90-stand.mean())-20*min(slip, .08)
        if t == "4414":
            left = (path[int(contact), :3]-path[-1, :3]) @ way
            score -= 28*min(left, .050)
            if lv in (2, 3):
                rock = np.degrees(np.arcsin(abs(K.axis(path[1:7, 3:])[:, 2]))).min()
                score += .10*(rock-20)
            if lv == 4:
                score += .12*max(0, 65-np.degrees(np.arcsin(abs(K.axis(path[1, 3:])[2]))))
        if best is None or score < best[0]:
            best = score, rows, grip, held, path, seat, contact, slip, trace, trial
        if best is not None and trial >= (78 if linger or t == "4414" else 32) and best[0] < .35:
            break
    if best is None:
        raise ValueError((t, f, "no hook"))
    _, rows, grip, held, path, seat, contact, slip, trace, which = best
    target = row.get("first_seated") or f+2
    start += int(np.clip(target-start-seat, -min(2, start-st["f"][0]-1), 1))
    if crossing:
        start -= 2  # clear before 4678 crosses the same face
    clear = int(np.ceil(contact))
    opening = next(j+START for j, p in enumerate(held) if K.threaded(p[:3], p[3:], tip, way) > 0)
    st.pop("feed", None)
    st["grip"] = float(grip)
    st["f"][1] = start
    path[:, :3] += c
    piece["steps"][-1] = dict(f=[start+1, last["f"][1]], node=[al, n, lv],
                              sim=[[start+j, *p.round(8).tolist()] for j, p in enumerate(path)])
    row.update(mechanism="passive hook", aligned=start+START, first_hook=start+opening,
               from_=start, sim_start=start, let_go=start+clear, first_seated=start+seat,
               insertion_m=round(float(K.threaded(held[-1, :3], held[-1, 3:], tip, way)), 5),
               rises_deg=round(float(rows[-START, 5]), 2), stroke_m=0., feed_m_s=0.,
               speed_m_s=round(float(30*np.linalg.norm(path[clear, :3]-path[clear-1, :3])), 4),
               slip_m=round(float(slip), 5), contact_frames=round(float(contact), 3),
               tyre_compression_m=round(float(trace[:, 0].max()), 6), ok=True, seated=True,
               trials=trial+1, chosen=which+1, across=False, shots=0)
    rows[:, :2] += c[:2]
    if crossing:
        return start+START, rows[:clear-START+1]
    return start+START, rows[:max(9, clear+2)-START+1]


def track(robot, F):
    return np.column_stack([C.curve(robot[key], F) for key in ("path", "lift", "arm", "coral_pitch")])


def ease(v, lock, penalty, limits, weights=None):
    """Least squares on acceleration, interpolating through the swing
    and into the surrounding track. Limit speed on both sides of a key."""
    from scipy.sparse import diags, eye
    from scipy.sparse.linalg import spsolve
    n = len(v)
    d = diags([1., -2., 1.], [0, 1, 2], shape=(n-2, n))
    mat = (eye(n)+penalty*(d.T@(d if weights is None else diags(weights)@d))).tocsr()
    v[~lock] = spsolve(mat[~lock][:, ~lock], (v-mat[:, lock]@v[lock])[~lock]).reshape(-1, v.shape[1])
    if limits is not None:
        for _ in range(3):
            for direction in (1, -1):
                for i in range(n)[::direction][1:]:
                    if not lock[i]:
                        v[i] = np.clip(v[i], v[i-direction]-limits, v[i-direction]+limits)
    return v


def low_keys(piece, row, robot, F, match):
    """Regrip at the lower fork. Reuse the calibrated L1 exit state and
    preserve every subsequent pile collision in the reference replay."""
    st, last = piece["steps"][-2:]
    g, t = st["f"][1], st["held"]
    i = g-F[0]
    old = robot[i]
    marker = (match, row["frame"])
    if t == "2056" and marker == (ONT2, 3830):
        # Leave a lane under the next L2 branch. The old vertical L1
        # was knocked aside by a powered feed on the following cycle.
        c = np.r_[F25.REEF[row["alliance"]], 0.]
        p = np.array(last["sim"][0][1:4])-c
        q = last["sim"][0][4:]
        p[1] -= .16
        release = np.r_[p, q, K.axis(q)*row["speed_m_s"], 0., 0., 0.]
        _, _, path, _ = K.run([release], [1], 100)
        assert K.in_trough(path[-1, 0])
        path[:, 0, :3] += c
        last["sim"] = [[g+j, *v.round(8).tolist()] for j, v in enumerate(path[:, 0])]
        row["lane_shift_m"] = -.16
    # The reach of the revised fork differs from the original wrist.
    p = np.array(last["sim"][0][1:4])
    axis = K.axis(last["sim"][0][4:])
    down = np.radians(old[6])
    o = -axis.copy()
    o[2] = 0.
    o /= np.linalg.norm(o)
    arm = np.linspace(-81, 0, 325)
    grip = S.NIP+L2
    h = p[2]+grip*np.sin(down)-boom(t, 0., arm)[1]
    x = boom(t, h, arm)[0]+grip*np.cos(down)
    reach = (old[:2]-p[:2]) @ o[:2]
    k = np.argmin(abs(x-reach)+.0007*abs(arm))
    if t == "4414" and match == TX and row["frame"] in (2837, 3314, 3458, 3878):
        k = np.argmin(abs(arm+8))
    st["grip"] = grip-st["feed"][-1]
    a = row["aligned"]
    pose = np.r_[p[:2]+o[:2]*x[k], old[2], h[k], arm[k], old[6]]
    rows = np.tile(pose, (g-a+4, 1))
    rows[-3:, :2] += np.array([.018, .052, .10])[:, None]*o[:2]
    if t == "4414" and marker == (TX, 4425):
        # A moving approach in the wide shot. The tracked chassis reaches
        # this lane three pictures later. Brake at the lip, not seven
        # pictures before it. Preserve the rest and late pile contacts.
        for j, sample in enumerate(last["sim"]):
            if j+1 == len(last["sim"]) or last["sim"][j+1][0]-sample[0] > 3:
                sample[0] += 3
                break
            sample[0] += 3
        last["f"][0] += 3
        st["f"][1] += 3
        for name in ("let_go", "from_", "first_seated"):
            row[name] += 3
        row["aligned"] = g+2
        # Coast through release. The turning chassis cancels the lateral
        # velocity of the jaw, giving the same last centre displacement.
        keys = rows[-5:-2].copy()
        rate = 8.
        reach = x[k] - (st["feed"][-1]-st["feed"][-2])*np.cos(down)
        keys[:, 2] += [-rate, 0., rate]
        angle = np.radians(keys[0, 2])
        # Keep the fork up while sweeping across the two lower stubs.
        keys[0, 4] += 2.5
        keys[0, 3] += boom(t, 0., pose[4])[1]-boom(t, 0., keys[0, 4])[1]
        extend = boom(t, keys[0, 3], keys[0, 4])[0]-boom(t, pose[3], pose[4])[0]
        keys[0, :2] = p[:2]+o[:2]*(x[k]-reach)-(reach+extend)*np.array([np.cos(angle), np.sin(angle)])
        keys[2, 3:5] = 2*pose[3:5]-keys[0, 3:5]
        keys[2, :2] = 2*pose[:2]-keys[0, :2]+.009*o[:2]
        return g+2, keys
    if marker in ((ONT2, 3830), (TX, 3878)):
        rows[-3:, :2] += np.array([.015, .036, .058])[:, None]*o[:2]
        return a, rows
    return a, rows[:-3]


def pile(spec, piece, row):
    """A later L1 can bear on an already seated L2. Replay the incoming
    pieces as moving boundaries and allow the one on the pipe to yield."""
    al, n, lv = piece["steps"][-1]["node"]
    tip, way = K.branch(al, n, lv)
    o = K.frame(al, n)[0]
    c = np.r_[F25.REEF[al], 0.]
    sim = piece["steps"][-1]["sim"]
    g = sim[-1][0]
    F = np.arange(g, spec["clip"][1]+C.PAD+1)
    point = np.array(sim[-1][1:4])-c
    tracks = []
    for p in spec["pieces"]:
        st = p["steps"][-1]
        if st.get("level") != 1 or "sim" not in st:
            continue
        a = np.array(st["sim"])
        a[:, 1:4] -= c
        if min(np.linalg.norm(a[:, 1:4]-point, axis=1)) > .345:
            continue
        # Skipped keys in a sleeping trajectory are constant.
        v = a[np.maximum(0, np.searchsorted(a[:, 0], F, side="right")-1), 1:]
        v[F < a[0, 0], 2] = -10.
        tracks.append(v)
    if not tracks:
        return
    v = np.stack(tracks, axis=1)
    moving = (np.linalg.norm(np.diff(v, axis=0), axis=2) > .00001) & (np.linalg.norm(v[1:, :, :3]-point, axis=2) < .33)
    events = np.flatnonzero(moving.any(axis=1))
    if not len(events):
        return
    r = np.r_[point, sim[-1][4:], np.zeros(6)]
    stop = 0
    rows = []
    for j in range(events[0], min(events[-1]+61, len(F)-1)):
        if j >= stop and not moving[j].any():
            continue
        if moving[j].any():
            stop = j+45
        which = np.linalg.norm(v[j, :, :3]-r[:3], axis=1) < .35
        a, b = v[j, which], v[j+1, which]
        state = np.zeros((len(a)+1, 13))
        state[:-1, :7], state[-1] = a, r
        state[:-1, 7:10] = 30*(b[:, :3]-a[:, :3])
        for k, (u, w) in enumerate(zip(a[:, 3:], b[:, 3:])):
            q = C.qmul(w, u*[1., -1., -1., -1.])
            state[k, 10:] = 60*q[1:]*np.sign(q[0])
        new = K.run(state, [-2]*len(a)+[1], 1)[0][-1]
        if np.linalg.norm(new[:7]-r[:7]) > 1.e-7:
            if not rows or rows[-1][0] < F[j]:
                rows.append([int(F[j]), *(r[:3]+c), *r[3:7]])
            rows.append([int(F[j]+1), *(new[:3]+c), *new[3:7]])
        r = new
    if not K.seated(r[:3], r[3:7], tip, way, lv, o):
        raise ValueError(("late contact", row["frame"]))
    for f, *pose in rows:
        if f > sim[-1][0]:
            sim.append([f, *np.round(pose, 8).tolist()])
    row["pile_shift_m"] = round(float(np.linalg.norm(r[:3]-point)), 6)


def apply(base, spec, report):
    match = spec.get("match")
    B.screen(spec["layout"])
    C.R25 = B.robots(spec.get("robots_from", "robots25"))
    F = np.arange(spec["clip"][0]-C.PAD, spec["clip"][1]+C.PAD)
    paths = {t: track(r, F) for t, r in spec["robots"].items()}
    locks = {t: np.ones(len(F), bool) for t in paths}
    for t in S.HOOK.keys() & paths.keys():
        r = spec["robots"][t]
        r["passive"] = True
        a = paths[t]
        original = C.curve(base["robots"][t]["path"], F)
        lock = locks[t] = np.zeros(len(F), bool)
        jobs = []
        tracked = a.copy()
        late = t == "4414" and match == TX
        if late:
            take = (F >= 4360) & (F <= 4460)
            a[take, :3] = original[take, :3]
        for p, bp in zip(spec["pieces"], base["pieces"]):
            st = p["steps"]
            if len(st) < 2 or st[-2].get("held") != t or "scores it on level" not in p.get("note", ""):
                continue
            f = bp["steps"][-2]["f"][1]
            row = next(q for q in report if q["team"] == t and q["frame"] == f)
            jobs.append((f, row, p))
        for f, row, p in sorted(jobs):
            if row["level"] > 1:
                first, keys = fit(spec, p, row)
            else:
                first, keys = low_keys(p, row, tracked, F, match)
            print(t, f, row["level"], row["let_go"], row["first_seated"], flush=True)
            i = first-F[0]
            keys[:, 2] += 360*round((a[i, 2]-keys[0, 2])/360)
            a[i:i+len(keys), :3], a[i:i+len(keys), 4:] = keys[:, :3], keys[:, 3:]
            lock[i:i+len(keys)] = True
        a[:, 2] = np.degrees(np.unwrap(np.radians(a[:, 2])))
        ease(a[:, :3], lock, 220, None)
        if late:
            take = slice(4360-F[0], 4461-F[0])
            section = a[take, :2]
            section[~lock[take]] = original[take, :2][~lock[take]]
            weights = 1+4*np.exp(-((F[take][1:-1]-4425)/4)**2)
            ease(section, lock[take], 620, None, weights)
        # Don't smooth an unrelated close pass against a fixed neighbour.
        from scipy.ndimage import distance_transform_edt
        w = smooth((distance_transform_edt(~lock)-10)/15)
        if late:
            w[(F >= 4360) & (F <= 4460)] = 0
        a[:, :2] += w[:, None]*(tracked[:, :2]-a[:, :2])
        a[:, 2] += w*((tracked[:, 2]-a[:, 2]+180)%360-180)
        ease(a[:, 4:], lock, 280, np.array([.107, 8., 11.]))
        if t == "2056" and match == ONT2:
            # Keep the original narrow approach and turn out behind 4678.
            take = ((F >= 2815) & (F < 2847) | (F >= 2850) & (F <= 2870)) & ~lock
            a[take, :3] = tracked[take, :3]
            # Continue down before slipping sideways past the neighbour.
            a[:, 4] -= .126*smooth((F-2848)/3)*smooth((2859-F)/6)
        for f, row, p in jobs:
            # Allow room for the leading rim as the boom unfolds.
            if (match, f) in ((ONT1, 3125), (ONT2, 1669), (TX, 2264), (TX, 3023), (TX, 2697)):
                o = K.frame(row["alliance"], row.get("branch", 10))[0]
                top = row["aligned"]
                move = .135*smooth((top-F)/4)*smooth((F-top+17)/8)
                a[~lock, :2] += move[~lock, None]*o[:2]
        xy, err = apart25.locked_apart(paths, locks, gap=.002)
        print("separation residual", err)
        a[:, :2] = xy[t]
        r["path"] = [[int(f), *v] for f, v in zip(F, a[:, :4].round(7).tolist())]
        for j, name in enumerate(("lift", "arm", "coral_pitch"), 4):
            r[name] = [[int(f), v] for f, v in zip(F, a[:, j].round(7).tolist())]
        for f, row, p in jobs:
            if row["level"] == 2:
                pile(spec, p, row)
        measure(r, t, jobs, F)
        move = np.linalg.norm(a[:, :2]-original[:, :2], axis=1)
        for f, row, p in jobs:
            i = row["let_go"]-F[0]
            row.update(moved_m=round(float(move[i]), 4), max_move_m=round(float(move[i-14:i+13].max()), 4))


def measure(r, team, jobs, F):
    """Measure the exported arm, not the IK targets. Sample both rails,
    shafts, cheeks and tyre edges against the coral and all the pipes."""
    from scipy.spatial import cKDTree
    robot = C.Robot(team, r, F)
    name = S.HEAD[team][0]
    parts = {"arm": [], name: []}
    for part in robot.model["parts"]:
        key = part.get("joint")
        if key not in parts or part["kind"] != "mesh":
            continue
        pts = np.array(part["verts"])
        parts[key].append(pts)
        edges = np.array(sorted({tuple(sorted((i, j))) for face in part["faces"]
                                 for i, j in zip(face, face[1:]+face[:1])}))
        a, b = pts[edges[:, 0]], pts[edges[:, 1]]
        for j in range(1, 32):
            keep = np.linalg.norm(a-b, axis=1) > .009*j
            if not keep.any():
                break
            parts[key].append(a[keep]+(b-a)[keep]*j/np.ceil(np.linalg.norm(a-b, axis=1)[keep, None]/.009))
    parts = {k: np.unique(np.vstack(v), axis=0) for k, v in parts.items()}
    K.lib()
    for f, row, p in jobs:
        c = np.r_[F25.REEF[row["alliance"]], 0.]
        st, last = p["steps"][-2:]
        g = st["f"][1]
        path = np.asarray(last["sim"])
        if not (np.diff(path[:, 0]) > 0).all():
            raise ValueError(("nonmonotone", f))
        start = max(st["f"][0], g-18, F[0])
        end = min(row["let_go"]+18, F[-1])
        if row["level"] > 1:
            target = K.branch(*last["node"])[0]
        else:
            target = (path[0, 1:4]-c).copy()
            target[2] = .457
        balls = K._BALLS
        balls = balls[np.linalg.norm(balls[:, :3]-target, axis=1) < 1.3]
        tree = cKDTree(balls[:, :3])
        gap = crush = jaw = reef = arm = pipe = 0.
        for h in range(start, end+1):
            i = h-F[0]
            x, y, yaw, z = robot.at[i]
            a = np.radians(yaw)
            co, si = np.cos(a), np.sin(a)
            base = np.array([[co, -si, 0], [si, co, 0], [0, 0, 1.]])
            if h <= g:
                pt, q = robot.carry(i, st, "coral")
                pt -= c
                overlap = K.overlap(pt, q)
                reef = max(reef, overlap)
                if h == g:
                    err = np.linalg.norm(pt+c-path[0, 1:4])
            else:
                sample = path[np.searchsorted(path[:, 0], h, side="right")-1]
                pt, q = sample[1:4]-c, sample[4:]
            u = K.axis(q)
            for k, pts in parts.items():
                j = robot.joints[i][k]
                co, si = np.cos(j[4]), np.sin(j[4])
                rot = base @ np.array([[co, 0, si], [0, 1., 0], [-si, 0, co]])
                pivot = base @ j[:3]+[x, y, z]-c
                v = pts @ rot.T+pivot
                d, idx = tree.query(v, distance_upper_bound=.023)
                near = idx < len(balls)
                if near.any():
                    pipe = max(pipe, (balls[idx[near], 3]-d[near]).max())
                dv = v-pt
                axial = dv @ u
                radial = np.sqrt(np.maximum(0, (dv*dv).sum(1)-axial*axial))
                margin = np.maximum(abs(axial)-L2, radial-F25.CORAL_R).min()
                if k == name:
                    jaw = max(jaw, -margin)
                    if h <= g:
                        gap, crush = max(gap, margin), max(crush, -margin)
                    if h == row["let_go"]:
                        row["claw_to_tip_m"] = round(float(np.linalg.norm(v-target, axis=1).min()), 5)
                else:
                    arm = max(arm, -margin)
        row.update(join_error_m=round(float(err), 8), claw_off_m=round(float(gap), 6),
                   held_compression_m=round(float(crush), 6), claw_overlap_m=round(float(jaw), 6),
                   arm_overlap_m=round(float(arm), 6), fork_reef_overlap_m=round(float(pipe), 6),
                   guided_reef_overlap_m=round(float(reef), 6))
        if max(arm, pipe, reef, err, gap, jaw-.003) > .00001:
            print("inspect", f, "arm pipe tube join gap jaw", np.round([arm, pipe, reef, err, gap, jaw], 5))
