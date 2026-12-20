"""Global tracklet stitching for the robot tracker (see track.py) as a small integer program.

One commodity per robot (3 red + 3 blue; a commodity is tied to a team number). Each commodity is
one chain source -> tracklet -> ... -> tracklet -> sink, i.e. one robot for the whole match.
  variables  u[i,k]  tracklet i is used by robot k
             s[i,k]  chain k starts at i (only tracklets with a confident detection)
             e[i,k]  chain k ends at i   (idem)
             l[ij,k] chain k goes i -> j (physically feasible links only)
  flow       u[i,k] = s[i,k] + sum_in l = e[i,k] + sum_out l;  sum_i s[i,k] = sum_i e[i,k] = 1
  exclusive  sum_k u[i,k] <= 1;  and for two tracklets that sit on the same physical spot at the same
             time (same robot detected twice, e.g. once red once blue) u[i,.] + u[j,.] <= 1
  identity   a tracklet containing a bumper-number read of team T can only be used by T's robot, and
             gets a large bonus so that robot's chain passes through it
  objective  link costs + late-start/early-end costs - tracklet rewards (confidence-weighted length x
             alliance probability^2) + appearance cost (distance of the tracklet's colour histogram to
             each team's reference histogram, where one exists)
Solved with scipy's HiGHS MILP. With no reads the robots of an alliance are interchangeable and this
reduces to a min-cost flow with 3 units per alliance.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from . import config as cfg

VMAX = 5.0
MAXGAP_S = 60.0
K_LINKS = 20
SEED_MIN_N = 2       # a chain may only start/end on a tracklet with >= 2 detections of conf >= 0.30
LATE_COST = 1.5      # per second a chain starts after the first frame / ends before the last
READ_BONUS = 200.0   # a tracklet with a bumper read must essentially always be used by that robot


def _sig_along(C, i, j, v):
    n = np.linalg.norm(v)
    if n < 1e-6:
        return 0.2
    u = v / n
    return float(np.sqrt(u @ C[i] @ u + u @ C[j] @ u))


def candidate_links(T: pd.DataFrame, d: pd.DataFrame, keep_all: set | None = None) -> list[tuple[int, int, float]]:
    C = np.stack([np.stack([d.cxx, d.cxy], 1), np.stack([d.cxy, d.cyy], 1)], 1)
    f0, f1 = T.f0.to_numpy(), T.f1.to_numpy()
    x0, y0, x1, y1 = (T[c].to_numpy() for c in ("x0", "y0", "x1", "y1"))
    d0, d1, tid = T.d0.to_numpy(), T.d1.to_numpy(), T.tid.to_numpy()
    order = np.argsort(f0)
    f0s = f0[order]
    cs, as_, bs_ = [], [], []
    for a in range(len(T)):
        lo = np.searchsorted(f0s, f1[a] + 1)
        hi = np.searchsorted(f0s, f1[a] + MAXGAP_S * cfg.FPS, side="right")
        if hi <= lo:
            continue
        # every later tracklet b at once, with the same floating-point operations as the scalar test and cost
        # (_sig_along per pair: norm's dot and the two small matrix products are the same BLAS calls, stacked)
        b = order[lo:hi]
        dt = (f0[b] - f1[a]) / cfg.FPS
        V = np.stack([x0[b] - x1[a], y0[b] - y1[a]], 1)
        dist = np.hypot(V[:, 0], V[:, 1])
        n = np.sqrt(np.matmul(V[:, None, :], V[:, :, None])[:, 0, 0])
        small = n < 1e-6
        U = V / np.where(small, 1.0, n)[:, None]
        U1, U2 = U[:, None, :], U[:, :, None]
        q = np.matmul(np.matmul(U1, C[d1[a]]), U2)[:, 0, 0] + np.matmul(np.matmul(U1, C[d0[b]]), U2)[:, 0, 0]
        sig = np.where(small, 0.2, np.sqrt(q))
        ok = ~(dist - 3 * sig - VMAX * dt - 0.3 > 0)
        if not ok.any():
            continue
        dist, sig, dt = dist[ok], sig[ok], dt[ok]
        gain = dist - 1.5 * dt
        cs.append(0.6 * np.where(gain > 0.0, gain, 0.0) / (sig + 0.15) + 0.4 * dt + 0.3 * dist)
        as_.append(np.full(len(dist), int(tid[a]), np.int64))
        bs_.append(tid[b[ok]].astype(np.int64))
    # keep, for every tracklet, its K cheapest outgoing AND its K cheapest incoming links
    keep = set()
    if cs:
        df = pd.DataFrame({"c": np.concatenate(cs), "a": np.concatenate(as_), "b": np.concatenate(bs_)})
    else:
        df = pd.DataFrame([], columns=["c", "a", "b"])
    if len(df):
        keep |= set(df.sort_values("c").groupby("a").head(K_LINKS).index)
        keep |= set(df.sort_values("c").groupby("b").head(K_LINKS).index)
        if keep_all:  # read-labelled tracklets keep every feasible link (so their robot can reach them)
            keep |= set(df.index[df.a.isin(keep_all) | df.b.isin(keep_all)])
    return [(int(r.a), int(r.b), float(r.c)) for r in df.loc[sorted(keep)].itertuples()]


def coincident_pairs(tracks, tl: pd.DataFrame, d: pd.DataFrame) -> list[tuple[int, int]]:
    """Tracklets overlapping in time whose positions coincide (same robot twice)."""
    F = d[["fx", "fy"]].to_numpy(float)
    P = d[["bx", "by"]].to_numpy(float)
    W = d.w.to_numpy(float)
    fmap = [dict(zip(t["frames"], t["dets"])) for t in tracks]
    f0, f1 = tl.f0.to_numpy(), tl.f1.to_numpy()
    order = np.argsort(f0)
    pairs = []
    for ii, a in enumerate(order):
        for b in order[ii + 1:]:
            if f0[b] > f1[a]:
                break
            common = [f for f in fmap[a] if f in fmap[b]]
            if not common:
                continue
            ia = np.array([fmap[a][f] for f in common])
            ib = np.array([fmap[b][f] for f in common])
            dm = np.median(np.hypot(*(F[ia] - F[ib]).T))
            dp = np.median(np.hypot(*(P[ia] - P[ib]).T) / np.minimum(W[ia], W[ib]))
            if dm < 0.45 and dp < 0.35:
                pairs.append((int(tl.tid[a]), int(tl.tid[b])))
    return pairs


def solve(tracks, tl: pd.DataFrame, d: pd.DataFrame, f_first: int, f_last: int,
          commodities: list[tuple[str, object]], read_team: dict[int, object],
          app_cost: dict[tuple[int, object], float] | None, log: dict, time_limit: float = 300,
          extra_pairs: list[tuple[int, int]] | None = None) -> dict:
    """commodities: [(alliance, team_or_label), ...]. Returns {commodity index: [tid, ...] in time order}.
    extra_pairs: more tracklet pairs that cannot both be used (track_views.exclusive_pairs; None = none)."""
    t0 = time.time()
    pal = {"red": tl.p_red.to_numpy(), "blue": 1 - tl.p_red.to_numpy()}
    elig = {al: set(tl.tid[pal[al] >= 0.3].astype(int)) for al in pal}
    seeded = set(tl.tid[tl.nseed >= SEED_MIN_N].astype(int))
    tl_i = tl.set_index("tid")
    # per-tracklet values by tid (plain lookups instead of a pandas row per variable; same numbers)
    sumc_of, f0_of, f1_of = tl_i.sumc.to_dict(), tl_i.f0.to_dict(), tl_i.f1.to_dict()
    # candidate links per alliance: the K-cheapest pruning must rank a tracklet's options among the
    # tracklets its robot could actually use, not among the other alliance's tracklets as well
    links = sorted({(a, b): c for al in ("red", "blue")
                    for a, b, c in candidate_links(tl[tl.tid.isin(elig[al])], d, set(read_team))}.items())
    links = [(a, b, c) for (a, b), c in links]
    pairs = coincident_pairs(tracks, tl, d)
    if extra_pairs:
        pairs = sorted(set(pairs) | set(extra_pairs))
        log["milp_view_pairs"] = len(extra_pairs)
    log["milp_links"] = len(links)
    log["milp_coincident_pairs"] = len(pairs)

    cost = []
    var_info = []  # (kind, k, a, b)

    def add(kind, k, a, b, c):
        var_info.append((kind, k, a, b))
        cost.append(c)
        return len(cost) - 1

    U, S, E, L = {}, {}, {}, {}
    for k, (al, team) in enumerate(commodities):
        p = pal[al]
        for i in sorted(elig[al]):
            if i in read_team and read_team[i] != team:
                continue
            reward = sumc_of[i] * p[i] ** 2
            ac = app_cost.get((i, team), 0.0) if app_cost else 0.0
            bonus = READ_BONUS if read_team.get(i) == team else 0.0
            U[i, k] = add("u", k, i, None, -reward + ac - bonus)
            if i in seeded and p[i] >= 0.5:
                S[i, k] = add("s", k, i, None, LATE_COST * max(0, f0_of[i] - f_first) / cfg.FPS)
                E[i, k] = add("e", k, i, None, LATE_COST * max(0, f_last - f1_of[i]) / cfg.FPS)
        for a, b, c in links:
            if (a, k) in U and (b, k) in U:
                L[a, b, k] = add("l", k, a, b, c)
    n = len(cost)
    rows, cols, vals, lo, hi = [], [], [], [], []
    r_ = 0

    def con(entries, l_, h_):
        nonlocal r_
        for j, v in entries:
            rows.append(r_)
            cols.append(j)
            vals.append(v)
        lo.append(l_)
        hi.append(h_)
        r_ += 1

    inl, outl = {}, {}
    for (a, b, k), j in L.items():
        outl.setdefault((a, k), []).append(j)
        inl.setdefault((b, k), []).append(j)
    for (i, k), j in U.items():
        con([(j, 1)] + ([(S[i, k], -1)] if (i, k) in S else []) + [(x, -1) for x in inl.get((i, k), [])], 0, 0)
        con([(j, 1)] + ([(E[i, k], -1)] if (i, k) in E else []) + [(x, -1) for x in outl.get((i, k), [])], 0, 0)
    s_of = {k: [] for k in range(len(commodities))}
    e_of = {k: [] for k in range(len(commodities))}
    for (i, k), j in S.items():
        s_of[k].append(j)
    for (i, k), j in E.items():
        e_of[k].append(j)
    for k in range(len(commodities)):
        con([(j, 1) for j in s_of[k]], 1, 1)
        con([(j, 1) for j in e_of[k]], 1, 1)
    byi = {}
    for (i, k), j in U.items():
        byi.setdefault(i, []).append(j)
    for i, js in byi.items():
        if len(js) > 1:
            con([(j, 1) for j in js], 0, 1)
    for a, b in pairs:
        js = byi.get(a, []) + byi.get(b, [])
        if len(byi.get(a, [])) and len(byi.get(b, [])):
            con([(j, 1) for j in js], 0, 1)
    A = coo_matrix((vals, (rows, cols)), shape=(r_, n)).tocsr()
    res = milp(np.array(cost), constraints=LinearConstraint(A, lo, hi), integrality=np.ones(n),
               bounds=Bounds(0, 1), options={"time_limit": time_limit, "mip_rel_gap": 1e-4, "disp": False})
    log["milp_vars"] = n
    log["milp_constraints"] = r_
    log["milp_status"] = res.message
    log["milp_objective"] = None if res.x is None else round(float(res.fun), 2)
    log["milp_s"] = round(time.time() - t0, 1)
    if res.x is None:
        raise RuntimeError(f"MILP failed: {res.message}")
    x = np.round(res.x).astype(int)
    paths = {k: [] for k in range(len(commodities))}
    for (i, k), j in U.items():
        if x[j]:
            paths[k].append(i)
    for k in paths:
        paths[k].sort(key=lambda i: f0_of[i])
    return paths
