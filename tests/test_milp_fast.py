"""The fast exact stitching solve (track_milp, FRC_MILP_FAST; experiment 79, from an outside review's round 2).

The fast solve may return a different set of chains than the original model when that model stopped within its 1e-4
gap, but never a worse one. These tests check that against the original model itself: every fast answer is
evaluated in the original model's variables, costs and rows (a copy of main's model builder below), and must be
feasible there and cost no more than the original model's answer. They also force each fallback.
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import OptimizeResult

from frc_vision_scout import config as cfg
from frc_vision_scout import track as T
from frc_vision_scout import track_milp as TM


# ---------------------------------------------------------------------------- the original model (main, b035147)
def original_model(tracks, tl, d, f_first, f_last, commodities, read_team, app_cost, extra_pairs=None):
    """main's track_milp.solve model, as it was before the fast solve: (cost, A rows as lo <= A x <= hi, var_info)."""
    from scipy.sparse import coo_matrix

    pal = {"red": tl.p_red.to_numpy(), "blue": 1 - tl.p_red.to_numpy()}
    elig = {al: set(tl.tid[pal[al] >= 0.3].astype(int)) for al in pal}
    seeded = set(tl.tid[tl.nseed >= TM.SEED_MIN_N].astype(int))
    tl_i = tl.set_index("tid")
    sumc_of, f0_of, f1_of = tl_i.sumc.to_dict(), tl_i.f0.to_dict(), tl_i.f1.to_dict()
    links = sorted({(a, b): c for al in ("red", "blue")
                    for a, b, c in TM.candidate_links(tl[tl.tid.isin(elig[al])], d, set(read_team))}.items())
    links = [(a, b, c) for (a, b), c in links]
    pairs = TM.coincident_pairs(tracks, tl, d)
    if extra_pairs:
        pairs = sorted(set(pairs) | set(extra_pairs))
    cost, var_info = [], []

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
            bonus = TM.READ_BONUS if read_team.get(i) == team else 0.0
            U[i, k] = add("u", k, i, None, -reward + ac - bonus)
            if i in seeded and p[i] >= 0.5:
                S[i, k] = add("s", k, i, None, TM.LATE_COST * max(0, f0_of[i] - f_first) / cfg.FPS)
                E[i, k] = add("e", k, i, None, TM.LATE_COST * max(0, f_last - f1_of[i]) / cfg.FPS)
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
    return np.array(cost), A, np.array(lo, float), np.array(hi, float), var_info


def model_sha(c, A, lo, hi):
    h = hashlib.sha256()
    A = A.tocsr()
    for a in (np.asarray(c, float), A.data.astype(float), A.indices.astype(np.int64), A.indptr.astype(np.int64),
              np.asarray(lo, float), np.asarray(hi, float)):
        h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()


def paths_to_x(paths, var_info):
    """A solution given as chains ({commodity: [tid, ...]} in time order) in the original model's variables."""
    idx = {(kind, k, a, b): j for j, (kind, k, a, b) in enumerate(var_info)}
    x = np.zeros(len(var_info))
    for k, p in paths.items():
        if not p:
            continue
        for t in p:
            x[idx["u", k, t, None]] = 1
        x[idx["s", k, p[0], None]] = 1
        x[idx["e", k, p[-1], None]] = 1
        for a, b in zip(p[:-1], p[1:]):
            x[idx["l", k, a, b]] = 1
    return x


def check_in_original(c, A, lo, hi, x):
    ax = A @ x
    assert np.all(ax >= lo - 1e-9) and np.all(ax <= hi + 1e-9), "not feasible in the original model"
    assert set(np.unique(x)) <= {0.0, 1.0}
    return float(c @ x)


# ---------------------------------------------------------------------------- a small synthetic match
def synthetic(seed=42, robots=6, segs=6, extra=2):
    rng = np.random.default_rng(seed)
    det_rows, tracks = [], []
    det_id = 0
    for r_idx in range(robots):
        is_red = r_idx < robots // 2
        y_base = 1.0 + 1.2 * r_idx
        for seg in range(segs):
            f0 = seg * 100 + int(rng.integers(0, 5))
            dets, frs = [], []
            for f in range(f0, f0 + 75, 3):
                x = 2.0 + 0.02 * f + 0.1 * r_idx
                y = y_base + 0.15 * np.sin(f / 40.0 + r_idx)
                det_rows.append(dict(frame=f, fx=x, fy=y, bx=100 + 80 * x, by=100 + 50 * y, w=60.0, conf=0.85,
                                     p_red=1.0 if is_red else 0.0, cxx=0.02, cxy=0.0, cyy=0.03))
                dets.append(det_id)
                frs.append(f)
                det_id += 1
            tracks.append({"dets": dets, "frames": frs})
    for dup_i in range(extra):   # tracklets of either colour on the same spots (capacity rows over both alliances)
        dets, frs = [], []
        for f in range(210, 260, 3):
            det_rows.append(dict(frame=f, fx=6.2 + 0.02 * (f - 210), fy=2.8 + 0.2 * dup_i, bx=600.0, by=240.0,
                                 w=60.0, conf=0.6, p_red=0.5, cxx=0.02, cxy=0.0, cyy=0.03))
            dets.append(det_id)
            frs.append(f)
            det_id += 1
        tracks.append({"dets": dets, "frames": frs})
    d = pd.DataFrame(det_rows)
    d["det_id"] = np.arange(len(d))
    tl = T.summarise_tracklets(tracks, d)
    return tracks, tl, d


COMM = [("red", 101), ("red", 102), ("red", 103), ("blue", 201), ("blue", 202), ("blue", 203)]


def _cases(tl):
    rng = np.random.default_rng(5)
    n = len(tl)
    return [
        ("noreads", {}, None, None),
        ("noreads_pairs", {}, None, [(n - 2, n - 1), (2, n - 1)]),
        ("partial_reads", {0: 101, 18: 201},
         {(t, tm): float(rng.uniform(0, 2)) for t in range(n) for _, tm in COMM if tm in (101, 201)}, [(n - 2, n - 1)]),
        ("full_reads", {0: 101, 6: 102, 12: 103, 18: 201, 24: 202, 30: 203},
         {(t, tm): float(rng.uniform(0, 3)) for t in range(n) for _, tm in COMM}, [(0, n - 1)]),
        ("same_app_unread", {0: 101}, {(t, tm): (0.4 if tm == 101 else 0.1) for t in range(n) for _, tm in COMM}, None),
    ]


def _solve(monkeypatch, fast, *args, **kw):
    """fast: True = the default ("1"), False = "0", or the setting's text ("core")."""
    monkeypatch.setenv("FRC_MILP_FAST", fast if isinstance(fast, str) else ("1" if fast else "0"))
    log = {}
    p = TM.solve(*args, log, **kw)
    return p, log


def test_fast_never_worse_than_original_and_feasible(monkeypatch):
    tracks, tl, d = synthetic()
    for name, rt, ac, ep in _cases(tl):
        c, A, lo, hi, vi = original_model(tracks, tl, d, 0, 600, COMM, rt, ac, ep)
        p_old, l_old = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        for mode in (True, "core"):
            p_new, l_new = _solve(monkeypatch, mode, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
            o_old = check_in_original(c, A, lo, hi, paths_to_x(p_old, vi))
            o_new = check_in_original(c, A, lo, hi, paths_to_x(p_new, vi))
            assert o_new <= o_old + 1e-6, (name, o_new, o_old)
            assert l_new["milp_method"] in ("lp_exact", "rc_core_exact"), (name, l_new)
            assert "milp_method" not in l_old   # FRC_MILP_FAST=0: the original log
            assert abs(l_new["milp_objective"] - round(o_new, 2)) <= 0.011
            # read tracklets stay on their team's chain
            for t, tm in rt.items():
                k = [i for i, (_, team) in enumerate(COMM) if team == tm][0]
                assert t in p_new[k], (name, t, tm)


def test_groups_collapse_only_unread_same_cost(monkeypatch):
    tracks, tl, d = synthetic()
    pal = {"red": tl.p_red.to_numpy(), "blue": 1 - tl.p_red.to_numpy()}
    elig = {al: set(tl.tid[pal[al] >= 0.3].astype(int)) for al in pal}
    g = TM.commodity_groups(COMM, elig, {}, None)
    assert [ks for _, ks, _ in g] == [[0, 1, 2], [3, 4, 5]]
    g = TM.commodity_groups(COMM, elig, {0: 101, 18: 201}, None)
    assert [ks for _, ks, _ in g] == [[0], [1, 2], [3], [4, 5]]
    ac = {(t, tm): (0.3 if tm == 103 and t == 4 else 0.0) for t in range(len(tl)) for _, tm in COMM}
    g = TM.commodity_groups(COMM, elig, {}, ac)
    assert [ks for _, ks, _ in g] == [[0, 1], [2], [3, 4, 5]]


def test_original_model_unchanged_with_fast_off(monkeypatch):
    """FRC_MILP_FAST=0 hands HiGHS exactly main's model (same hash as the copy of main's builder above)."""
    tracks, tl, d = synthetic()
    seen = []
    real = TM.milp

    def spy(c, constraints=None, integrality=None, bounds=None, options=None):
        seen.append(model_sha(c, constraints.A, constraints.lb, constraints.ub))
        return real(c, constraints=constraints, integrality=integrality, bounds=bounds, options=options)

    monkeypatch.setattr(TM, "milp", spy)
    for name, rt, ac, ep in _cases(tl):
        seen.clear()
        _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        c, A, lo, hi, _ = original_model(tracks, tl, d, 0, 600, COMM, rt, ac, ep)
        assert seen == [model_sha(c, A, lo, hi)], name


def test_deterministic(monkeypatch):
    tracks, tl, d = synthetic()
    for name, rt, ac, ep in _cases(tl):
        a = _solve(monkeypatch, True, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)[0]
        b = _solve(monkeypatch, True, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)[0]
        assert a == b, name


def test_fractional_lp_goes_to_core_and_is_proven():
    """An odd cycle (x0+x1, x1+x2, x0+x2 <= 1): LP -1.5 at 1/2 each, integer optimum -1; two dear variables are fixed."""
    from scipy.sparse import csr_matrix

    c = np.array([-1.0, -1.0, -1.0, 5.0, 5.0])
    A_eq = csr_matrix(np.zeros((0, 5)))
    A_ub = csr_matrix(np.array([[1, 1, 0, 0, 0], [0, 1, 1, 0, 0], [1, 0, 1, 0, 0]], float))
    info = {}
    x = TM._fast(c, np.ones(5, bool), A_eq, np.zeros(0), A_ub, np.ones(3), 30.0, info)
    assert info["lp_fractional"] and info["method"] == "rc_core_exact"
    assert abs(info["lb"] - (-1.5)) < 1e-9 and info["tau"] == 2.0   # gap 0.5 is not < 0.5, so tau 2 proves it
    assert x is not None and x[:3].sum() == 1 and x[3:].sum() == 0


def test_fractional_lp_without_proof_returns_none(monkeypatch):
    from scipy.sparse import csr_matrix

    monkeypatch.setattr(TM, "RC_TAUS", (0.1,))   # gap 0.5 > tau: the core cannot prove the answer
    monkeypatch.setattr(TM, "RC_TAU_MOST", 0.4)  # and the gap itself is too wide to be tried
    c = np.array([-1.0, -1.0, -1.0, 5.0, 5.0])
    A_ub = csr_matrix(np.array([[1, 1, 0, 0, 0], [0, 1, 1, 0, 0], [1, 0, 1, 0, 0]], float))
    info = {}
    assert TM._fast(c, np.ones(5, bool), csr_matrix(np.zeros((0, 5))), np.zeros(0), A_ub, np.ones(3), 30.0,
                    info) is None
    assert info["why"] == "no core proved"


def test_a_wide_gap_is_proven_with_the_gap_as_threshold(monkeypatch):
    """No threshold of the list proves the answer, but its distance to the bound does (2024oncmp1_qm6: 81)."""
    from scipy.sparse import csr_matrix

    monkeypatch.setattr(TM, "RC_TAUS", (0.1,))
    c = np.array([-1.0, -1.0, -1.0, 5.0, 5.0])
    A_ub = csr_matrix(np.array([[1, 1, 0, 0, 0], [0, 1, 1, 0, 0], [1, 0, 1, 0, 0]], float))
    info = {}
    x = TM._fast(c, np.ones(5, bool), csr_matrix(np.zeros((0, 5))), np.zeros(0), A_ub, np.ones(3), 30.0, info)
    assert [round(k["tau"], 3) for k in info["cores"]] == [0.1, 0.501] and info["method"] == "rc_core_exact"
    assert abs(info["ub"] + 1.0) < 1e-9 and x[:3].sum() == 1 and x[3:].sum() == 0


def test_solve_falls_back_to_original_when_not_proven(monkeypatch):
    """Certificate failing (lower bound made useless and no core proves it) and LP failing: the original model."""
    tracks, tl, d = synthetic()
    _, rt, ac, ep = _cases(tl)[2]
    p_old, l_old = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
    # 1. the check fails: GAP_TOL below zero and no tau
    monkeypatch.setattr(TM, "GAP_TOL", -1.0)
    monkeypatch.setattr(TM, "RC_TAUS", ())
    p, lg = _solve(monkeypatch, "core", tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
    assert lg["milp_method"] == "legacy" and lg["milp_fast"]["why"] == "no core proved"
    assert p == p_old and lg["milp_objective"] == l_old["milp_objective"]
    # 2. the LP is not solved
    real_lp = TM.linprog

    def bad_lp(*a, **k):
        r = real_lp(*a, **k)
        r.status, r.message = 1, "time limit (forced)"
        return r

    monkeypatch.setattr(TM, "linprog", bad_lp)
    p, lg = _solve(monkeypatch, True, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
    assert lg["milp_method"] == "legacy" and lg["milp_fast"]["why"].startswith("LP not solved")
    assert p == p_old


def test_core_non_vertex_is_re_taken(monkeypatch):
    """A core answer with s/e/l off 0/1 (HiGHS may return a non-vertex): the vertex is re-taken with u fixed."""
    tracks, tl, d = synthetic()
    _, rt, ac, ep = _cases(tl)[3]
    monkeypatch.setattr(TM, "GAP_TOL", -1.0)   # force the core step
    real = TM.milp

    def blur(c, constraints=None, integrality=None, bounds=None, options=None):
        r = real(c, constraints=constraints, integrality=integrality, bounds=bounds, options=options)
        x = r.x.copy()
        cont = np.asarray(integrality) == 0
        x[cont] = 0.9 * x[cont] + 0.05
        return OptimizeResult(x=x, fun=r.fun, status=r.status, message=r.message, success=r.success)

    monkeypatch.setattr(TM, "milp", blur)
    p_new, lg = _solve(monkeypatch, "core", tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
    assert lg["milp_method"] == "rc_core_exact", lg
    assert any(cr.get("vertex_retaken") for cr in lg["milp_fast"]["cores"])
    monkeypatch.setattr(TM, "milp", real)
    c, A, lo, hi, vi = original_model(tracks, tl, d, 0, 600, COMM, rt, ac, ep)
    p_old, _ = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
    assert check_in_original(c, A, lo, hi, paths_to_x(p_new, vi)) <= \
        check_in_original(c, A, lo, hi, paths_to_x(p_old, vi)) + 1e-6


def test_view_tracklets_never_begin_or_end_a_chain(monkeypatch):
    """Tracklets with no seed (track_views: never begin or end a chain) get no s/e variable in the fast model either,
    and view exclusive pairs (u only) are kept."""
    tracks, tl, d = synthetic()
    tl = tl.copy()
    nos = [5, 11, len(tl) - 1]
    tl.loc[tl.tid.isin(nos), "nseed"] = 0
    for name, rt, ac, ep in _cases(tl):
        p_new, lg = _solve(monkeypatch, True, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        p_old, _ = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        c, A, lo, hi, vi = original_model(tracks, tl, d, 0, 600, COMM, rt, ac, ep)
        assert check_in_original(c, A, lo, hi, paths_to_x(p_new, vi)) <= \
            check_in_original(c, A, lo, hi, paths_to_x(p_old, vi)) + 1e-6, name
        for p in p_new.values():
            assert not p or (p[0] not in nos and p[-1] not in nos)
        for a, b in (ep or []):
            assert not (any(a in p for p in p_new.values()) and any(b in p for p in p_new.values()))


def test_setting_values(monkeypatch):
    for v, want in (("", "lp"), ("1", "lp"), ("on", "lp"), ("core", "core"), ("CORE", "core"),
                    ("0", "off"), ("off", "off")):
        monkeypatch.setenv("FRC_MILP_FAST", v)
        assert TM.fast_mode() == want, v
        assert TM.fast_enabled() is (want != "off")


def test_default_takes_only_a_proven_lp_and_else_solves_main_model(monkeypatch):
    """Default ("1"): a fractional LP is not given to the core; the original model is solved, so the answer is main's.
    With "core" the same case is proven by the core."""
    from scipy.sparse import csr_matrix

    c = np.array([-1.0, -1.0, -1.0, 5.0, 5.0])
    A_ub = csr_matrix(np.array([[1, 1, 0, 0, 0], [0, 1, 1, 0, 0], [1, 0, 1, 0, 0]], float))
    info = {}
    assert TM._fast(c, np.ones(5, bool), csr_matrix(np.zeros((0, 5))), np.zeros(0), A_ub, np.ones(3), 30.0, info,
                    core=False) is None
    assert info["lp_fractional"] and info["why"].startswith("LP not proven")
    tracks, tl, d = synthetic()
    for name, rt, ac, ep in _cases(tl):
        monkeypatch.setattr(TM, "GAP_TOL", -1.0)   # no LP answer is accepted: every solve is fractional-like
        p, lg = _solve(monkeypatch, True, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        assert lg["milp_method"] == "legacy" and lg["milp_fast"]["mode"] == "lp", name
        p_old, l_old = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        assert p == p_old and lg["milp_objective"] == l_old["milp_objective"], name
        p_c, lc = _solve(monkeypatch, "core", tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
        assert lc["milp_method"] == "rc_core_exact", name


def test_bad_setting_raises(monkeypatch):
    monkeypatch.setenv("FRC_MILP_FAST", "maybe")
    try:
        TM.fast_enabled()
    except ValueError:
        return
    raise AssertionError("no error")


def test_time_share_used_up_falls_back_with_main_time_limit(monkeypatch):
    """The fast steps get FAST_SHARE of the time limit; when it is used up the original model is solved with the
    whole time limit, as main does (so a fallback's answer is main's)."""
    from scipy.sparse import csr_matrix

    c = np.array([-1.0, -1.0, -1.0, 5.0, 5.0])   # fractional LP: needs a core step, which has no time left
    A_ub = csr_matrix(np.array([[1, 1, 0, 0, 0], [0, 1, 1, 0, 0], [1, 0, 1, 0, 0]], float))
    info = {}
    assert TM._fast(c, np.ones(5, bool), csr_matrix(np.zeros((0, 5))), np.zeros(0), A_ub, np.ones(3), 0.0,
                    info) is None
    assert info["why"] == "fast time share used up"

    tracks, tl, d = synthetic()
    _, rt, ac, ep = _cases(tl)[2]
    p_old, l_old = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep)
    seen = []
    real = TM.milp

    def spy(c, constraints=None, integrality=None, bounds=None, options=None):
        seen.append(dict(options))
        return real(c, constraints=constraints, integrality=integrality, bounds=bounds, options=options)

    def no_time(*a, **k):
        a[-1]["why"] = "fast time share used up"
        return None

    monkeypatch.setattr(TM, "milp", spy)
    monkeypatch.setattr(TM, "_fast", no_time)
    p, lg = _solve(monkeypatch, True, tracks, tl, d, 0, 600, COMM, rt, ac, extra_pairs=ep, time_limit=123)
    assert lg["milp_method"] == "legacy" and lg["milp_fast"]["why"] == "fast time share used up"
    assert [o["time_limit"] for o in seen] == [123] and seen[0]["mip_rel_gap"] == 1e-4
    assert p == p_old


def test_the_fallback_has_the_fast_models_links(monkeypatch):
    """relaxed rules: a far link kept for a read tracklet is for the robot of its read only, in the fallback model too (it had them for every robot)."""
    tracks, tl, d = synthetic()
    monkeypatch.setattr(TM, "K_LINKS", 1)
    reads = {i: tm for i, tm in ((1, 101), (7, 102), (13, 103), (19, 201), (25, 202), (31, 203))}      # each robot read once: no group of equals
    w = {i: 0.5 for i in reads}
    _, fast = _solve(monkeypatch, "core", tracks, tl, d, 0, 600, COMM, reads, None, relax=TM.Relax(weight=w))
    p, slow = _solve(monkeypatch, False, tracks, tl, d, 0, 600, COMM, reads, None, relax=TM.Relax(weight=w))
    assert fast["milp_fast"]["groups"] == [1] * 6
    assert slow["milp_vars"] == fast["milp_vars"] and abs(slow["milp_objective"] - fast["milp_objective"]) < 0.1
    assert slow["milp_proven"] is True


def test_too_few_pieces_says_so(monkeypatch):
    tracks, tl, d = synthetic()
    keep = [t for t in range(len(tracks)) if not 6 <= t < 18 and t < 36]      # one red robot is all the camera ever saw
    tr = [tracks[t] for t in keep]
    ids = np.concatenate([t["dets"] for t in tr])
    new = {int(o): n for n, o in enumerate(ids)}
    d2 = d.iloc[ids].reset_index(drop=True).assign(det_id=range(len(ids)))
    tr = [{**t, "dets": [new[int(i)] for i in t["dets"]]} for t in tr]
    for t in tr[1:6]:
        d2.loc[t["dets"], "conf"] = 0.05                                       # (its later pieces too weak to begin with)
    tl2 = T.summarise_tracklets(tr, d2)
    n = int((tl2[tl2.p_red > 0.5].nseed >= TM.SEED_MIN_N).sum())
    assert n < 3
    with pytest.raises(RuntimeError, match=f"red has {n} for 3 robots"):
        _solve(monkeypatch, True, tr, tl2, d2, 0, 600, COMM, {}, None)
