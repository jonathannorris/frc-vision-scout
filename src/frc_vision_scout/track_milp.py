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

Fast exact solve (FRC_MILP_FAST; experiment 79, from an outside review): the same problem, answered from a proven
optimum where one is found cheaply, else exactly as before.
  FRC_MILP_FAST unset, empty, 1/on: steps 1, 2 and 4 below (the default). The answer is taken only when the LP
     relaxation is already 0/1 and proven optimal; otherwise the original model is solved as before. Experiment 79:
     tracks.csv the same as the original model's on every match measured (no-reads, reads, combined and views passes).
  FRC_MILP_FAST=core: also step 3, the reduced-cost core, on a fractional LP. Its answers are proven optima, so where
     HiGHS stops within its 1e-4 gap they can differ from the original model's (better objective; experiment 79:
     tracks.csv differed on 8 of 97 reads, 1 of 64 combined and 2 of 32 views passes, and was not better tracking:
     one bar worse, one judged moment right -> wrong). Opt-in only.
  FRC_MILP_FAST=0/off: the original model only.
  With the relaxed rules (below) `core` is what runs when the variable is not set.
  1. Interchangeable robots collapse: robots of one alliance with no read anywhere and the same appearance cost on
     every tracklet become one commodity carrying `cap` units (sum s = sum e = cap). Every tracklet still takes at most
     one robot (u <= 1), so a 0/1 flow of cap units splits into cap tracklet-disjoint chains in exactly one way.
  2. The LP relaxation first (HiGHS dual simplex). Its duals give a lower bound LB that is checked here, not taken from
     the solver: LB = y.b + sum(min(d, 0)) with d = c - A'y and the inequality duals clipped to <= 0, a valid bound for
     any y. When the LP solution is 0/1 within INT_TOL, its rounding satisfies every constraint exactly and
     c.x - LB <= GAP_TOL, it is the optimum ("lp_exact").
  3. Otherwise reduced-cost fixing against that bound: a variable whose reduced cost d_j exceeds tau cannot leave its
     bound in any solution cheaper than LB + tau. The rest (the core) is solved with HiGHS at gap 0, only u integer:
     for fixed 0/1 u, every s, e and l column has two nonzeros in the flow rows, and the rows split into {in rows,
     source rows} and {out rows, sink rows} with two entries of one sign always in different parts and of opposite
     signs in the same part, so that matrix is totally unimodular (Heller-Tompkins) and s, e and l are 0/1 at a vertex
     (the vertex is re-taken by an LP with u fixed when HiGHS returns a non-vertex). If the core's value UB < LB + tau,
     no fixed variable can change in an optimal solution and UB is the optimum ("rc_core_exact"). After the last tau UB - LB itself is
     tried: two robots read on one spot for half a minute (2024oncmp1_qm6) left the bound 81 too low, and step 4 took 140 s and 6.4 GB.
  4. Anything not proven this way (LP fractional without the core, LP or core not solved, the check failing) falls
     back to the original model, solved exactly as before with the full time limit ("legacy").
  With Blood (native.stitch), 2 begins with prices for the pieces that several robots want: each robot's cheapest path at
  these prices, together less the prices, is the lower bound of 2. Paths that share no piece are the optimum ("lp_exact")
  without HiGHS; else 3 starts from the prices, and a column is fixed when the cheapest path through it costs more than tau above the
  robot's cheapest. Named robots only (groups of one).
Relaxed rules (Relax, experiment 100; used by track.run only where asked, None = everything above unchanged):
  - reads are strong evidence, not a ban: a robot of the same alliance may take a tracklet read as another team, at
    read_pen (+ read_pen_each x the weight of its reads, at most read_pen_max) and without the bonus; the bonus too
    grows with that weight (bonus0 + bonus_each x weight, at most READ_BONUS): a doubted read weighs little. A number on a shirt behind a robot
    used to make its whole piece unusable, because the team it names was seen elsewhere at that time.
  - two tracklets of one robot may share up to `overlap` frames (a robot boxed twice while two boxes part): the later
    one follows the earlier one, at overlap_cost a frame. A chain could not hold both before, so one was thrown away.
  - the jump limit is `slack` m wider, at slack_cost per metre over the old limit.
  - the bonus is paid once for one sight: a view tracklet beside a field tracklet read as the same team gets none. Two short ones
    were worth more than the long field tracklet they stand for (2026chcmp_qm32).
  - a robot may end on a view tracklet with its own number. It had to end on a field tracklet, so one that the field camera
    never saw again took a partner's (2026chcmp_qm12).
Constraints that only involve u (node capacity, coincident pairs, track_views exclusive pairs) do not touch the
network part; tracklets that cannot begin or end a chain (track_views: no seed) simply have no s/e variable.
"""
from __future__ import annotations

import os
import time

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix, vstack

from . import config as cfg
from . import native

VMAX = 5.0
SAME_M, SAME_BOX = 0.45, 0.35       # one robot seen twice: median distance on the field (m) and in the picture (box widths)
MAXGAP_S = 60.0
K_LINKS = 20
SEED_MIN_N = 2       # a chain may only start/end on a tracklet with >= 2 detections of conf >= 0.30
LATE_COST = 1.5      # per second a chain starts after the first frame / ends before the last
READ_BONUS = 200.0   # a tracklet with a bumper read must essentially always be used by that robot
FAST_ENV = "FRC_MILP_FAST"
INT_TOL = 1e-6           # an LP/MILP value within this of 0 or 1 counts as 0/1
GAP_TOL = 1e-6           # the LP's 0/1 solution is taken when its cost is within this of the checked lower bound
RC_TAUS = (0.5, 2.0, 8.0)   # reduced-cost fixing thresholds, tried in turn on a fractional LP
RC_TAU_MOST = 400.0         # then the gap between the best answer so far and the bound, when it is no wider than this
FAST_SHARE = 0.5         # share of the time limit the fast steps may use before the original model is solved


class Relax:
    """The relaxed rules' numbers (module doc)."""

    def __init__(self, overlap: int = 12, overlap_share: float = 0.4, overlap_cost: float = 0.1, slack: float = 0.7,
                 slack_cost: float = 8.0, read_pen: float = 40.0, read_pen_each: float = 8.0,
                 read_pen_max: float = 300.0, bonus0: float = 60.0, bonus_each: float = 70.0,
                 jump: float = 0.6, weight: dict | None = None,
                 sure: set | None = None, known: set | None = None, ends: set | None = None):
        self.overlap, self.overlap_share, self.overlap_cost = overlap, overlap_share, overlap_cost
        self.slack, self.slack_cost = slack, slack_cost
        self.read_pen, self.read_pen_each, self.read_pen_max = read_pen, read_pen_each, read_pen_max
        self.bonus0, self.bonus_each, self.jump = bonus0, bonus_each, jump
        self.sure = sure or set()    # tracklets whose number moves along with the robot: no other robot may have them
        self.near: set = set()       # links among a tracklet's K_LINKS cheapest (candidate_links); see _build
        self.weight = weight or {}   # tracklet -> weight of the reads behind its label (track_joint.weigh_reads)
        self.known = known or set()  # view tracklets whose name a field tracklet beside them has already: no bonus (track_views.known)
        self.ends = ends or set()    # view tracklets with a clear read: the robot of the read may end on one

    def pen(self, i: int) -> float:
        w = self.weight.get(i, 1.0)
        return min(self.read_pen * min(w, 1.0) + self.read_pen_each * w, self.read_pen_max)

    def bonus(self, i: int) -> float:
        if i in self.known:
            return 0.0
        w = self.weight.get(i, 1.0)
        return min(self.bonus0 * min(w / 0.25, 1.0) + self.bonus_each * w, READ_BONUS)


def _sig_along(C, i, j, v):
    n = np.linalg.norm(v)
    if n < 1e-6:
        return 0.2
    u = v / n
    return float(np.sqrt(u @ C[i] @ u + u @ C[j] @ u))


def candidate_links(T: pd.DataFrame, d: pd.DataFrame, keep_all: set | None = None,
                    relax: Relax | None = None) -> list[tuple[int, int, float]]:
    C = np.stack([np.stack([d.cxx, d.cxy], 1), np.stack([d.cxy, d.cyy], 1)], 1)
    f0, f1 = T.f0.to_numpy(), T.f1.to_numpy()
    x0, y0, x1, y1 = (T[c].to_numpy() for c in ("x0", "y0", "x1", "y1"))
    d0, d1, tid = T.d0.to_numpy(), T.d1.to_numpy(), T.tid.to_numpy()
    order = np.argsort(f0)
    f0s = f0[order]
    cs, as_, bs_ = [], [], []
    if (got := native.use("piece_links", f0, f1, np.c_[x0, y0, x1, y1], C[d0], C[d1], order, relax)) is not None:
        cs, as_, bs_ = [got[0]], [tid[got[1]].astype(np.int64)], [tid[got[2]].astype(np.int64)]
    for a in range(len(T)) if got is None else ():
        lo = np.searchsorted(f0s, f1[a] + 1 if relax is None else max(f0[a] + 1, f1[a] + 1 - relax.overlap))
        hi = np.searchsorted(f0s, f1[a] + MAXGAP_S * cfg.FPS, side="right")
        if hi <= lo:
            continue
        # every later tracklet b at once, with the same floating-point operations as the scalar test and cost
        # (_sig_along per pair: norm's dot and the two small matrix products are the same BLAS calls, stacked)
        b = order[lo:hi]
        ov = np.zeros(len(b))
        if relax is not None:   # pieces that share a few frames: b must go on after a, and neither be mostly shared
            ov = np.maximum(f1[a] + 1 - f0[b], 0)
            fit = (f1[b] > f1[a]) & (ov <= relax.overlap_share * np.minimum(f1[a] - f0[a] + 1, f1[b] - f0[b] + 1))
            b, ov = b[fit], ov[fit]
            if not len(b):
                continue
        dt = np.maximum(f0[b] - f1[a], 1) / cfg.FPS
        V = np.stack([x0[b] - x1[a], y0[b] - y1[a]], 1)
        dist = np.hypot(V[:, 0], V[:, 1])
        n = np.sqrt(np.matmul(V[:, None, :], V[:, :, None])[:, 0, 0])
        small = n < 1e-6
        U = V / np.where(small, 1.0, n)[:, None]
        U1, U2 = U[:, None, :], U[:, :, None]
        q = np.matmul(np.matmul(U1, C[d1[a]]), U2)[:, 0, 0] + np.matmul(np.matmul(U1, C[d0[b]]), U2)[:, 0, 0]
        sig = np.where(small, 0.2, np.sqrt(q))
        over = dist - 3 * sig - VMAX * dt - 0.3
        ok = ~(over > (0 if relax is None else relax.slack))
        if not ok.any():
            continue
        dist, sig, dt = dist[ok], sig[ok], dt[ok]
        gain = dist - 1.5 * dt
        jump = 0.6 if relax is None else relax.jump
        cs.append(jump * np.where(gain > 0.0, gain, 0.0) / (sig + 0.15) + 0.4 * dt + 0.3 * dist)
        if relax is not None:
            cs[-1] = cs[-1] + relax.slack_cost * np.maximum(over[ok], 0.0) + relax.overlap_cost * ov[ok]
        as_.append(np.full(len(dist), int(tid[a]), np.int64))
        bs_.append(tid[b[ok]].astype(np.int64))
    # keep, for every tracklet, its K cheapest outgoing AND its K cheapest incoming links
    if not sum(map(len, cs)):
        return []
    c, a, b = np.concatenate(cs), np.concatenate(as_), np.concatenate(bs_)
    cheap = pd.DataFrame({"c": c, "a": a, "b": b}).sort_values("c")
    keep = np.zeros(len(c), bool)
    keep[cheap.groupby("a").head(K_LINKS).index] = True
    keep[cheap.groupby("b").head(K_LINKS).index] = True
    if relax is not None:
        relax.near |= set(zip(a[keep].tolist(), b[keep].tolist()))
    if keep_all:  # read-labelled tracklets keep every feasible link (so their robot can reach them)
        some = np.fromiter(keep_all, np.int64, len(keep_all))
        keep |= np.isin(a, some) | np.isin(b, some)
    return list(zip(a[keep].tolist(), b[keep].tolist(), c[keep].tolist()))


def coincident_pairs(tracks, tl: pd.DataFrame, d: pd.DataFrame) -> list[tuple[int, int]]:
    """Tracklets overlapping in time whose positions coincide (same robot twice)."""
    F = d[["fx", "fy"]].to_numpy(float)
    P = d[["bx", "by"]].to_numpy(float)
    W = d.w.to_numpy(float)
    if (got := native.use("piece_pairs", tracks, tl, F, P, W)) is not None:
        return got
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
            if dm < SAME_M and dp < SAME_BOX:
                pairs.append((int(tl.tid[a]), int(tl.tid[b])))
    return pairs


def fast_mode() -> str:
    """FRC_MILP_FAST (module doc): unset, empty, 1/on/true/yes = "lp" (the default); core = "core"; 0/off/false/no =
    "off". Anything else is an error (a typing mistake must not silently change the tracks)."""
    v = os.environ.get(FAST_ENV, "").strip().lower()
    if v in ("", "1", "on", "true", "yes"):
        return "lp"
    if v == "core":
        return "core"
    if v in ("0", "off", "false", "no"):
        return "off"
    raise ValueError(f"{FAST_ENV}={v!r}: use 1/on, core, or 0/off")


def fast_enabled() -> bool:
    """The fast steps run at all (fast_mode() is not "off")."""
    return fast_mode() != "off"


def commodity_groups(commodities: list[tuple[str, object]], elig: dict, read_team: dict,
                     app_cost: dict | None) -> list[tuple[str, list[int], object]]:
    """[(alliance, [commodity index, ...], team of the first), ...]: robots of one alliance with no read anywhere and
    exactly the same appearance cost on every tracklet of the alliance share one group; every read team is alone."""
    read_teams = set(read_team.values())
    groups, used = [], set()
    for k, (al, team) in enumerate(commodities):
        if k in used:
            continue
        used.add(k)
        ks = [k]
        if team not in read_teams:
            for k2 in range(k + 1, len(commodities)):
                al2, t2 = commodities[k2]
                if k2 in used or al2 != al or t2 in read_teams:
                    continue
                if app_cost is None or all(app_cost.get((i, team), 0.0) == app_cost.get((i, t2), 0.0)
                                           for i in elig[al]):
                    ks.append(k2)
                    used.add(k2)
        groups.append((al, ks, team))
    return groups


def _build(groups, pal, elig, seeded, read_team, app_cost, sumc_of, f0_of, f1_of, f_first, f_last, links, pairs,
           relax: Relax | None = None):
    """The model with one commodity per group carrying len(ks) units (singleton groups: the original model's
    variables, costs and rows, in the same order). Returns (c, is_u, A_eq, b_eq, A_ub, b_ub, U, S, E, L); L holds only
    the links of groups of several robots (_paths)."""
    cost, is_u = [], []            # numbers for a group's pieces, then an array for its links, then the next group's
    U, S, E, L = {}, {}, {}, {}
    n = 0
    size = max((max(a, b) for a, b, _ in links), default=-1) + 1
    size = max([size, *(max(e, default=-1) + 1 for e in elig.values())])
    la, lb = (np.fromiter((x[k] for x in links), np.int64, len(links)) for k in (0, 1))
    lc = np.fromiter((x[2] for x in links), float, len(links))
    if relax is not None:
        near = np.fromiter(((a, b) in relax.near for a, b, _ in links), bool, len(links))
    flows = []                     # (columns, their pieces' u, 0 into / 1 out of the piece) of the links

    def add(c, ui):
        nonlocal n
        cost.append(c)
        is_u.append(ui)
        n += 1
        return n - 1

    for g, (al, ks, team) in enumerate(groups):
        p = pal[al]
        for i in sorted(elig[al]):
            other = i in read_team and read_team[i] != team
            if other and (relax is None or i in relax.sure):
                continue
            reward = sumc_of[i] * p[i] ** 2 - (relax.pen(i) if other else 0.0)
            ac = app_cost.get((i, team), 0.0) if app_cost else 0.0
            bonus = (READ_BONUS if relax is None else relax.bonus(i)) if read_team.get(i) == team else 0.0
            U[i, g] = add(-reward + ac - bonus, 1)
            if i in seeded and p[i] >= 0.5:
                S[i, g] = add(LATE_COST * max(0, f0_of[i] - f_first) / cfg.FPS, 0)
            if (i in seeded or relax is not None and i in relax.ends and read_team.get(i) == team) and p[i] >= 0.5:
                E[i, g] = add(LATE_COST * max(0, f_last - f1_of[i]) / cfg.FPS, 0)
        nth = np.full(size, -1)    # a piece's place among the u variables of all groups, -1: not for this group
        mine = [i for i, g2 in U if g2 == g]
        nth[mine] = np.arange(len(U) - len(mine), len(U))
        take = (nth[la] >= 0) & (nth[lb] >= 0)
        if relax is not None:   # the far links kept for a read tracklet are for the robot of its read, not for one that overrules it
            read = np.zeros(size, bool)
            read[[i for i in mine if read_team.get(i) == team]] = True
            take &= near | read[la] | read[lb]
        take = np.flatnonzero(take)
        cols = np.arange(n, n + len(take))
        flows.append((cols, nth[la[take]], nth[lb[take]]))
        if len(ks) > 1:
            L.update(((a, b, g), j) for a, b, j in zip(la[take].tolist(), lb[take].tolist(), cols.tolist()))
        cost.append(lc[take])
        is_u.append(np.zeros(len(take)))
        n += len(take)
    er, ec, ev, eb = [], [], [], [0.0] * (2 * len(U))      # rows 2k: into the k-th u, 2k + 1: out of it
    for k, (key, j) in enumerate(U.items()):
        er += (2 * k, 2 * k + 1)
        ec += (j, j)
        ev += (1.0, 1.0)
        for side, extra in enumerate((S, E)):
            if key in extra:
                er.append(2 * k + side)
                ec.append(extra[key])
                ev.append(-1.0)
    s_of = {g: [] for g in range(len(groups))}
    e_of = {g: [] for g in range(len(groups))}
    for (i, g), j in S.items():
        s_of[g].append(j)
    for (i, g), j in E.items():
        e_of[g].append(j)
    for g, (_, ks, _) in enumerate(groups):
        for js in (s_of[g], e_of[g]):
            er += [len(eb)] * len(js)
            ec += js
            ev += [1.0] * len(js)
            eb.append(float(len(ks)))
    ur, uc, ub = [], [], []
    byi = {}
    for (i, g), j in U.items():
        byi.setdefault(i, []).append(j)
    for i, js in byi.items():
        if len(js) > 1:
            ur += [len(ub)] * len(js)
            uc += js
            ub.append(1.0)
    for a, b in pairs:
        if len(byi.get(a, [])) and len(byi.get(b, [])):
            js = byi[a] + byi[b]
            ur += [len(ub)] * len(js)
            uc += js
            ub.append(1.0)
    cols, out, into = (np.concatenate([f[k] for f in flows]) if flows else np.zeros(0, np.int64) for k in range(3))
    A_eq = coo_matrix((np.concatenate([ev, np.full(2 * len(cols), -1.0)]),
                       (np.concatenate([er, 2 * into, 2 * out + 1]).astype(np.int64), np.concatenate([ec, cols, cols]).astype(np.int64))),
                      shape=(len(eb), n)).tocsr()
    A_ub = coo_matrix((np.ones(len(uc)), (ur, uc)), shape=(len(ub), n)).tocsr()
    return (np.hstack([[], *cost]), np.hstack([[], *is_u]).astype(bool), A_eq, np.array(eb, float), A_ub, np.array(ub, float),
            U, S, E, L)


def _exact_01(x, A_eq, b_eq, A_ub, b_ub):
    """The rounding of x when x is 0/1 within INT_TOL and its rounding satisfies every row exactly, else None.
    (The matrices hold 0/+-1 and the right-hand sides whole numbers, so the products are exact.)"""
    if x is None or not np.all(np.isfinite(x)):
        return None
    xr = np.round(x)
    if np.abs(x - xr).max(initial=0.0) > INT_TOL or (xr < 0).any() or (xr > 1).any():
        return None
    if len(b_eq) and not np.array_equal(A_eq @ xr, b_eq):
        return None
    if len(b_ub) and (A_ub @ xr > b_ub).any():
        return None
    return xr


def _fast(c, is_u, A_eq, b_eq, A_ub, b_ub, budget: float, info: dict, core: bool = True, group=None):
    """The fast exact steps (module doc, 2, and 3 when core). Returns the proven-optimal 0/1 vector, or None
    (info["why"]). group: the group of every u variable, for the paths' prices (native.stitch); None = the solver only."""
    t0 = time.time()

    def left():
        return budget - (time.time() - t0)

    got = None if group is None else native.use("stitch", c, is_u, A_eq, b_eq, A_ub, group, core, info)
    dearer = None
    if got is not None:
        x_lp, y_eq, y_ub, dearer = got
        fun = None if x_lp is None else float(c @ x_lp)
    else:
        lp = linprog(c, A_ub=A_ub if len(b_ub) else None, b_ub=b_ub if len(b_ub) else None, A_eq=A_eq, b_eq=b_eq,
                     bounds=(0, 1), method="highs-ds", options={"time_limit": max(1.0, left())})
        if lp.status != 0 or lp.x is None:
            info["lp_s"], info["why"] = round(time.time() - t0, 2), f"LP not solved: {lp.message}"
            return None
        x_lp, fun, y_eq = lp.x, float(lp.fun), np.asarray(lp.eqlin.marginals, float)
        y_ub = np.minimum(np.asarray(lp.ineqlin.marginals, float), 0.0) if len(b_ub) else np.zeros(0)
    info["lp_s"] = round(time.time() - t0, 2)
    d = c - A_eq.T @ y_eq - (A_ub.T @ y_ub if len(b_ub) else 0.0)
    lb = float(y_eq @ b_eq + y_ub @ b_ub + np.minimum(d, 0.0).sum())
    info.update(lb=lb, **({} if fun is None else {"lp": fun}))
    xr = _exact_01(x_lp, A_eq, b_eq, A_ub, b_ub)
    if xr is not None:
        ubv = float(c @ xr)
        info.update(ub=ubv, gap_cert=ubv - lb)
        if ubv - lb <= GAP_TOL:
            info["method"] = "lp_exact"
            return xr
    info["lp_fractional"] = xr is None
    if not core:
        info["why"] = "LP not proven 0/1 optimal (core step off)"
        return None
    A_all = (vstack([A_eq, A_ub]) if len(b_ub) else A_eq).tocsc()
    lo_all = np.concatenate([b_eq, np.full(len(b_ub), -np.inf)])
    hi_all = np.concatenate([b_eq, b_ub])
    if dearer is not None:   # a stronger bound than one column's reduced cost: the whole path through it
        d = np.where(d < 0, d, np.maximum(d, dearer))
    taus, best = list(RC_TAUS), np.inf
    for tau in taus:            # grows by one step below
        if left() < 1.0:
            info["why"] = "fast time share used up"
            return None
        fix0, fix1 = d > tau, d < -tau
        act = ~(fix0 | fix1)
        xf = fix1.astype(float)
        shift = A_all[:, ~act] @ xf[~act]
        Aa = A_all[:, act]
        r = milp(c[act], constraints=LinearConstraint(Aa, lo_all - shift, hi_all - shift),
                 integrality=is_u[act].astype(int), bounds=Bounds(0, 1),
                 options={"time_limit": max(1.0, left()), "mip_rel_gap": 0.0, "disp": False})
        info.setdefault("cores", []).append({"tau": tau, "vars": int(act.sum()), "status": int(r.status),
                                             "fun": None if r.x is None else float(r.fun)})
        if r.status != 0 or r.x is None:
            continue
        xa = r.x
        if np.abs(xa - np.round(xa)).max(initial=0.0) > INT_TOL:   # s, e, l not at a vertex: re-take it, u fixed
            ua = np.round(xa) * is_u[act]
            lo_b = np.where(is_u[act], ua, 0.0)
            hi_b = np.where(is_u[act], ua, 1.0)
            pl = linprog(c[act], bounds=np.column_stack([lo_b, hi_b]), method="highs-ds",
                         options={"time_limit": max(1.0, left())}, **_rows_as_lp(Aa, lo_all - shift, hi_all - shift))
            if pl.status != 0 or pl.x is None:
                continue
            xa = pl.x
            info["cores"][-1]["vertex_retaken"] = True
        x = xf.copy()
        x[act] = xa
        xr = _exact_01(x, A_eq, b_eq, A_ub, b_ub)
        if xr is None:
            continue
        ubv = float(c @ xr)
        info["cores"][-1]["ub"] = ubv
        if ubv < lb + tau:
            info.update(method="rc_core_exact", ub=ubv, gap_cert=ubv - lb, tau=tau, core_vars=int(act.sum()))
            return xr
        best = min(best, ubv)
        if tau == RC_TAUS[-1] and best - lb < RC_TAU_MOST:   # a wide gap, but an answer is known: with the gap itself as threshold it, or a better one, is proven
            taus.append(best - lb + 1e-3)
    info["why"] = "no core proved"
    return None


def _rows_as_lp(A, lo, hi):
    """linprog's A_eq/A_ub form of lo <= A x <= hi (rows with lo == hi as equalities)."""
    eq = lo == hi
    A = A.tocsr()
    out = {}
    if eq.any():
        out.update(A_eq=A[np.flatnonzero(eq)], b_eq=hi[eq])
    up = ~eq & np.isfinite(hi)
    if up.any():
        out.update(A_ub=A[np.flatnonzero(up)], b_ub=hi[up])
    return out


def _paths(xr, groups, U, S, L, f0_of, n_comm) -> dict:
    """{commodity index: [tid, ...] in time order} from a proven 0/1 solution. A group of one robot: its used tracklets
    (as the original). A group of cap robots: the cap chains (start at an s, follow the one used link out of each
    tracklet), given to the group's robots in order of start frame (then tracklet id)."""
    paths = {k: [] for k in range(n_comm)}
    on = xr > 0.5
    for g, (_, ks, _) in enumerate(groups):
        used = [i for (i, g2), j in U.items() if g2 == g and on[j]]
        if len(ks) == 1:
            paths[ks[0]] = sorted(used, key=lambda i: f0_of[i])
            continue
        nxt = {}
        for (a, b, g2), j in L.items():
            if g2 == g and on[j]:
                if a in nxt:
                    raise RuntimeError(f"MILP fast: two links out of tracklet {a}")
                nxt[a] = b
        starts = sorted((i for (i, g2), j in S.items() if g2 == g and on[j]), key=lambda i: (f0_of[i], i))
        if len(starts) != len(ks):
            raise RuntimeError(f"MILP fast: {len(starts)} chain starts for {len(ks)} robots")
        seen = set()
        for k, i in zip(ks, starts):
            ch = []
            while i is not None:
                if i in seen:
                    raise RuntimeError(f"MILP fast: tracklet {i} on two chains")
                seen.add(i)
                ch.append(i)
                i = nxt.get(i)
            paths[k] = ch
        if seen != set(used):
            raise RuntimeError("MILP fast: chains do not cover the used tracklets")
    return paths


def solve(tracks, tl: pd.DataFrame, d: pd.DataFrame, f_first: int, f_last: int,
          commodities: list[tuple[str, object]], read_team: dict[int, object],
          app_cost: dict[tuple[int, object], float] | None, log: dict, time_limit: float = 300,
          extra_pairs: list[tuple[int, int]] | None = None, relax: Relax | None = None,
          held: list | None = None, core: pd.DataFrame | None = None) -> dict:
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
                    for a, b, c in candidate_links(tl[tl.tid.isin(elig[al])], d, set(read_team), relax)}.items())
    links = [(a, b, c) for (a, b), c in links]
    if core is not None:   # views carried pieces on past the field camera's last look (track_joint.extend): where that
        have = {(a, b) for a, b, _ in links}   # makes two pieces overlap, they can still follow each other without it
        more = {(a, b): c for al in ("red", "blue")
                for a, b, c in candidate_links(core[core.tid.isin(elig[al])], d, set(read_team), relax)}
        links = sorted(links + [(a, b, c) for (a, b), c in more.items() if (a, b) not in have])
    if held:   # pieces an alliance view shows to be one robot (track_joint.held): that link at a bonus, feasible or not
        from .track_joint import HELD_BONUS

        ok = {(a, b) for a, b in held if any(a in elig[al] and b in elig[al] for al in elig)}
        cost_of = {(a, b): c for a, b, c in links}
        links = sorted({**cost_of, **{ab: cost_of.get(ab, 1.0) - HELD_BONUS for ab in ok}}.items())
        links = [(a, b, c) for (a, b), c in links]
        if relax is not None:
            relax.near |= ok
        log["milp_held_links"] = len(ok)
    pairs = coincident_pairs(tracks, tl, d)
    if extra_pairs:
        pairs = sorted(set(pairs) | set(extra_pairs))
        log["milp_view_pairs"] = len(extra_pairs)
    if relax is not None:   # the same robot boxed twice while its two boxes part: one after the other, not one of the two
        chained = {(a, b) for a, b, _ in links}
        pairs = [(a, b) for a, b in pairs if (a, b) not in chained and (b, a) not in chained]
    log["milp_links"] = len(links)
    log["milp_coincident_pairs"] = len(pairs)
    mode = fast_mode()
    if relax is not None and mode == "lp" and not os.environ.get(FAST_ENV, "").strip():
        mode = "core"   # these rules leave the LP fractional more often; the core's answers are proven optima
    if mode != "off":   # the fast exact solve (module doc); None = not proven, the original model below
        groups = commodity_groups(commodities, elig, read_team, app_cost)
        c, is_u, A_eq, b_eq, A_ub, b_ub, Uf, Sf, Ef, Lf = _build(groups, pal, elig, seeded, read_team, app_cost,
                                                              sumc_of, f0_of, f1_of, f_first, f_last, links, pairs, relax)
        info: dict = {}
        x = _fast(c, is_u, A_eq, b_eq, A_ub, b_ub, FAST_SHARE * time_limit, info, core=mode == "core", group=[g for _, g in Uf])
        log["milp_fast"] = {"mode": mode, "groups": [len(ks) for _, ks, _ in groups], "vars": int(len(c)),
                            "int_vars": int(is_u.sum()), **{k: (round(v, 6) if isinstance(v, float) else v)
                                                            for k, v in info.items()}}
        if x is not None:
            log["milp_method"] = info["method"]
            log["milp_vars"] = int(len(c))
            log["milp_constraints"] = int(len(b_eq) + len(b_ub))
            log["milp_status"] = f"Optimal (proven, {info['method']})"
            log["milp_objective"] = round(info["ub"], 2)
            log["milp_s"] = round(time.time() - t0, 1)
            return _paths(x, groups, Uf, Sf, Lf, f0_of, len(commodities))
        log["milp_method"] = "legacy"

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
            other = i in read_team and read_team[i] != team
            if other and (relax is None or i in relax.sure):
                continue
            reward = sumc_of[i] * p[i] ** 2 - (relax.pen(i) if other else 0.0)
            ac = app_cost.get((i, team), 0.0) if app_cost else 0.0
            bonus = (READ_BONUS if relax is None else relax.bonus(i)) if read_team.get(i) == team else 0.0
            U[i, k] = add("u", k, i, None, -reward + ac - bonus)
            if i in seeded and p[i] >= 0.5:
                S[i, k] = add("s", k, i, None, LATE_COST * max(0, f0_of[i] - f_first) / cfg.FPS)
            if (i in seeded or relax is not None and i in relax.ends and read_team.get(i) == team) and p[i] >= 0.5:
                E[i, k] = add("e", k, i, None, LATE_COST * max(0, f_last - f1_of[i]) / cfg.FPS)
        for a, b, c in links:      # (with relax: the far links as in _build, only for the robot of the read)
            if (a, k) in U and (b, k) in U and (relax is None or (a, b) in relax.near or team in (read_team.get(a), read_team.get(b))):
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
    log["milp_proven"] = res.status == 0      # False: the best answer when the time was up
    log["milp_objective"] = None if res.x is None else round(float(res.fun), 2)
    log["milp_s"] = round(time.time() - t0, 1)
    if res.x is None:
        n = {al: len({i for i, k in S if commodities[k][0] == al}) for al in pal}
        want = {al: sum(a == al for a, _ in commodities) for al in pal}
        few = [f"{al} has {n[al]} for {want[al]} robots" for al in pal if n[al] < want[al]]
        raise RuntimeError(f"MILP failed: {res.message}" + (f" Every robot needs a tracklet of its own with {SEED_MIN_N} or more sure detections: "
                                                             f"{', '.join(few)} (detections or camera fit?)" if few else ""))
    x = np.round(res.x).astype(int)
    paths = {k: [] for k in range(len(commodities))}
    for (i, k), j in U.items():
        if x[j]:
            paths[k].append(i)
    for k in paths:
        paths[k].sort(key=lambda i: f0_of[i])
    return paths
