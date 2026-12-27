"""The Blood kernels (the default) choose what the Python code (FRC_NATIVE=off) chooses, experiment 106. Skipped where there is no library."""
import types

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import native, shots_detect as D, shots_fastfit as F, shots_fit as SF, track, track_milp as M, view_launches as V

built = pytest.mark.skipif(not native.LIB.exists(), reason="native_src/build.sh has not been run")


def gave_up(text):
    raise AssertionError(text)


def both(monkeypatch, fn):
    """fn() with the Python code, then with Blood."""
    monkeypatch.setenv(native.ENV, "off")
    want = fn()
    monkeypatch.setenv(native.ENV, "blood")
    assert native.enabled()                                    # else both are Python
    monkeypatch.setattr(native, "_warn", gave_up)          # nor may a kernel give up
    return want, fn()


@built
@pytest.mark.parametrize("hub", [False, True])
def test_stacked_fits(monkeypatch, hub):
    g = np.random.default_rng(3)
    T, n, R = 7, 9, 13                                         # 13 rows: not a multiple of the four solved side by side
    C, d = np.array([8.0, -6.0, 5.0]), g.normal((0, 0.8, -0.3), 0.15, (T, n, 3))
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    fl = 100.0 - np.tile(np.arange(R), (T, 1))
    a = (d, 100.0 + np.arange(n) + np.zeros((T, 1)), C, 1100.0, fl, g.uniform((4, 1), (12, 7), (T, R, 2)), np.full((T, R, 3), (0.4, 0.65, 0.3)))
    more = (g.uniform((4, 3, 1.8), (12, 5, 1.9), (T, R, 3)), g.uniform(0.6, 1.4, (T, R))) if hub else ()
    monkeypatch.setenv(native.ENV, "off")
    th, A, _, res, rms = F._solve_batch(*a, *(x.copy() for x in more))
    monkeypatch.setenv(native.ENV, "blood")
    th2, A2, X2, res2, rms2 = F._solve_batch(*a, *more)
    assert X2 is None
    for p, q in ((th, th2), (A, A2), (res, res2), (rms, rms2)):
        assert np.allclose(p, q, rtol=1e-6, atol=1e-6)


@built
@pytest.mark.parametrize("how", ["off", "blood"])
def test_a_perfect_fit_has_an_error_of_0_not_nan(monkeypatch, how):
    """Points exactly on a flight: the sum of squares comes out as 0 or, by rounding, just below it."""
    from frc_vision_scout import config as cfg
    from frc_vision_scout.seasons.y2026.shots_fit import G

    monkeypatch.setenv(native.ENV, how)
    C, n, bad = np.array([8.0, -6.0, 5.0]), 8, []
    for seed in range(60):
        g = np.random.default_rng(seed)
        fr = 100.0 + np.arange(n)
        t = (fr - 100.0) / cfg.FPS
        x0, z0, V = g.uniform((4, 1), (12, 7)), 0.65, g.uniform((-3, -3, 4), (3, 3, 7))
        X = np.c_[x0 + V[:2] * t[:, None], z0 + V[2] * t + G * t * t / 2]
        d = X - C
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        th, A, _, res, rms = F._solve_batch(d[None], fr[None], C, 1100.0, np.full((1, 1), 100.0), x0[None, None], np.full((1, 1, 3), (0.4, z0, 0.3)))
        bad.append(np.isnan(rms).any() or rms.max() > 0.01)
    assert not any(bad), sum(bad)


@built
def test_arcs(monkeypatch):
    g, rows = np.random.default_rng(5), []
    for k in range(12):                                        # balls on parabolas among specks
        u, v, a, b = *g.uniform((50, 150), (700, 300)), *g.uniform((-8, -9), (8, -4))
        rows += [(k * 4 + t, u + a * t, v + b * t + 0.4 * t * t, 6 + 0.05 * t) for t in range(20)]
    rows += [(int(f), *g.uniform((0, 0), (900, 350)), g.uniform(3, 9)) for f in g.integers(0, 60, 300)]
    d = np.array(sorted(rows))
    args = d[:, 0].astype(int), d[:, 1:3], d[:, 3], V.LINK
    want, got = V._follow_arcs(*args), native.follow_arcs(*args)
    assert len(want) == len(got) >= 12
    for (i, e), (j, q) in zip(want, got):
        assert i.tolist() == j.tolist() and abs(e - q) < 1e-6


@built
def test_an_error_inside_a_kernel_is_not_silent():
    d = np.zeros((1, 5, 3))
    with pytest.raises(native.KernelError, match="blood"):              # fewer frames than points
        native.solve_batch(d, np.zeros((1, 2)), np.zeros(3), 1000.0, 30.0, np.zeros((1, 4)), np.zeros((1, 4, 2)), np.ones((1, 4, 3)))


def cameras():
    """An alliance view (pinhole, k1, k2) and a field camera (fisheye), both looking at the red side from (4, -3, 4)."""
    R = np.array([[1, 0, 0], [0, -0.45, -np.sqrt(1 - 0.45 ** 2)], [0, np.sqrt(1 - 0.45 ** 2), -0.45]])
    C = np.array([4.0, -3.0, 4.0])
    view = V.ViewCamera(dict(K=[[520, 0, 475], [0, 520, 180], [0, 0, 1]], dist=[-0.1, 0.01], rvec=V.cv2.Rodrigues(R)[0].ravel().tolist(), tvec=(-R @ C).tolist()))
    f = types.SimpleNamespace(R=R, tvec=-R @ C, center=C, fx=520.0, fy=510.0, cx=475.0, cy=180.0, k=np.array([0.02, -0.01, 0.002]))
    return [view, V.FieldViewCamera(f, 7.0)]


@built
@pytest.mark.parametrize("kind", [0, 1])
def test_cameras(monkeypatch, kind):
    cam, X = cameras()[kind], np.random.default_rng(2).uniform((-3, -6, 0), (12, 9, 6), (400, 3))
    for w, g in zip(*both(monkeypatch, lambda: (*cam.both(X), cam.project(X), cam.radius(X)))):
        assert 50 < np.isnan(w).any(-1).sum() < 380 if w.ndim > 1 else True      # some behind the camera or out of the lens
        assert np.allclose(w, g, rtol=1e-9, atol=1e-9, equal_nan=True)


@built
@pytest.mark.parametrize("kind", [0, 1])
def test_along_a_flight(monkeypatch, kind):
    g, cam = np.random.default_rng(4), cameras()[kind]
    A, W, n = np.array([3.0, 1.0, 0.6]), np.array([0.6, 1.6, 6.5]), 60
    t = np.arange(n, dtype=float)
    monkeypatch.setenv(native.ENV, "off")
    uv, q = cam.both(V.path(A, W, 2.0, t))
    rows = [(k, 0, u, v, r * V.found_size(r) * g.uniform(0.9, 1.1)) for k, (u, v), r in zip(t, uv, q) if np.isfinite(u) and k % 7]
    rows += [(k, 0, *g.uniform((0, 0), (950, 360)), g.uniform(3, 9)) for k in g.integers(0, n, 600)]
    masks = np.packbits(g.random((n, 180 * 960)) < 0.6, axis=1)
    pane = V.Pane(hidden=((100, 100, 160, 140),))
    def run():
        p = V.Picture(0, cam, np.array(sorted(rows)), masks, 0, pane, (180, 960))
        if hasattr(p, "learn_blind"):                          # places where balls are never found
            p.blind = np.random.default_rng(3).random((3, 24, 61)) < 0.5
        at, j = p.on_path(A, W, 2.0)
        uv, move, q, lump = p.places(A, W, 2.0, at, j)
        r = dict(t=at, j=j, uv=uv, move=move, q=q, seen=(j >= 0) | lump, open=np.ones(len(j), bool), det=j[j >= 0])
        p.explain(r)
        c = V.Counter([p], None)
        c.rows = [dict(pic=p, flight=r)]
        return at, j, uv, move, q, lump, p.yellow.taken, p.share(at, uv, q, True), p.share(at, uv, q, False), np.array(list(c._areas(p).values()))
    want, got = both(monkeypatch, run)
    assert (want[1] >= 0).sum() >= 8 and (not hasattr(V, "BLIND") or (want[1] == V.BLIND).any()) and want[6].any() and len(want[9]) == 1
    for a, b in zip(want, got):
        assert np.allclose(a, b, rtol=1e-9, atol=1e-9, equal_nan=True)


@built
def test_linked_blobs():
    g, frames, blobs = np.random.default_rng(6), [], []
    fly = [(g.integers(0, 60), *g.uniform((50, 300), (1800, 700)), *g.uniform((-12, -14), (12, 2))) for _ in range(40)]
    for f in (*range(5, 70), *range(73, 110)):                 # frames 70 to 72 are missing
        here = [(u + a * (f - s), v + b * (f - s) + 0.5 * (f - s) ** 2, 40.0 + f, 0, 0) for s, u, v, a, b in fly if s <= f < s + 25 and g.random() > 0.12]
        frames.append(f)
        blobs.append(here + [(*g.uniform((0, 0), (1900, 800)), 9.0, 0, 0) for _ in range(12)] if f != 40 else [])
    L, want = D.Linker(), []
    for f, b in zip(frames, blobs):
        want += L.step(f, b)
    want += L.flush()
    got = native.link_blobs(frames, blobs)
    assert len(want) == len(got) > 40 and any(c.get("gaps") for c in want)
    for a, b in zip(want, got):
        assert all(list(a[k]) == list(b[k]) for k in "fuva")


@built
def test_free_fits():
    g, C = np.random.default_rng(8), np.array([8.0, -6.0, 5.0])
    for n in (5, 9, 40):
        tau = np.arange(n) / 30
        X = np.array([6.0, 3, 1]) + np.outer(tau, [1.0, 2, 5]) + np.outer(0.5 * SF.G * tau ** 2, [0, 0, 1])
        d = X - C + g.normal(0, 0.01, (n, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        free, floor, at = native.free_fits(d, tau, C, 1100.0)
        rolling, Y = SF.fit_floor(d, tau, C, 1100.0)
        assert np.isclose(free, SF.fit_free(d, tau, C, 1100.0)[2], rtol=1e-7) and np.isclose(floor, rolling, rtol=1e-9)
        assert np.allclose(at, Y[:, :2], atol=1e-8)


@built
def test_smoother(monkeypatch):
    g, frames = np.random.default_rng(9), np.arange(100, 700)
    some = lambda p, spread: {int(f): (np.array([4 + f / 200, 3 + np.sin(f / 60)]) + g.normal(0, spread, 2),
                                       np.array([[0.02, 0.004], [0.004, 0.03]])) for f in frames if g.random() < p and not 300 < f < 380}
    meas = some(0.6, 0.1)
    meas[450] = np.array([14.0, 1.0]), np.eye(2) * 0.02         # a wrong one: the gate leaves it out
    for pseudo in (None, {f: (np.array([5.5, 2.0]), np.eye(2) * 0.1) for f in range(310, 330)}):
        for stop in (None, 640):
            (x, used), (y, u2) = both(monkeypatch, lambda: track.smooth_slot(frames, meas, pseudo, stop))
            assert np.array_equal(used, u2) and not used[350] and np.allclose(x, y, atol=1e-9)


@built
@pytest.mark.parametrize("relaxed", [False, True])
def test_pieces_of_track(monkeypatch, relaxed):
    g, tracks, rows = np.random.default_rng(12), [], []
    for i in range(60):
        f0, n = int(g.integers(0, 2500)), int(g.integers(4, 200))
        frames = [f0 + k for k in range(n) if k in (0, n - 1) or g.random() < 0.8]
        x, v = g.uniform((1, 1), (15, 7)), g.normal(0, 1.0, 2) / 30
        if i % 5 == 4:                                         # the piece before once more, a little beside it
            frames, x, v = tracks[-1]["frames"][1:], x0 + g.uniform(0, 0.5), v0
        x0, v0 = x, v
        at = x + np.outer(np.array(frames) - frames[0], v) + g.normal(0, 0.05, (len(frames), 2))
        tracks.append(dict(frames=frames, dets=list(range(len(rows), len(rows) + len(frames)))))
        rows += [(a, b, 100 * a, 60 * b, 80.0, 0.02, 0.004, 0.03) for a, b in at]
    d = pd.DataFrame(rows, columns=["fx", "fy", "bx", "by", "w", "cxx", "cxy", "cyy"])
    T = pd.DataFrame([dict(tid=100 + i, f0=t["frames"][0], f1=t["frames"][-1], d0=t["dets"][0], d1=t["dets"][-1],
                           x0=d.fx[t["dets"][0]], y0=d.fy[t["dets"][0]], x1=d.fx[t["dets"][-1]], y1=d.fy[t["dets"][-1]]) for i, t in enumerate(tracks)])

    def run():
        relax = M.Relax() if relaxed else None
        return M.candidate_links(T, d, {103, 110}, relax), relax and relax.near, M.coincident_pairs(tracks, T, d)
    (links, near, pairs), (links2, near2, pairs2) = both(monkeypatch, run)
    assert len(links) > 100 and 3 <= len(pairs) < 40
    assert [x[:2] for x in links] == [x[:2] for x in links2] and near == near2 and pairs == pairs2
    assert np.allclose([x[2] for x in links], [x[2] for x in links2], rtol=1e-12)


def puzzle(seed, several=False):
    """A small stitching model with random costs: 26 pieces, six robots (or two groups of three), pieces that exclude each other."""
    g, n = np.random.default_rng(seed), 26
    f0 = np.sort(g.integers(0, 900, n))
    f1 = f0 + g.integers(5, 120, n)
    links = [(a, b, float(g.uniform(0, 9))) for a in range(n) for b in range(n) if f0[b] > f1[a] and g.random() < 0.5]
    pairs = [(a, b) for a in range(n) for b in range(a + 1, n) if f0[b] < f1[a] and g.random() < 0.25]
    teams = [("red", 1), ("red", 2), ("red", 3), ("blue", 4), ("blue", 5), ("blue", 6)]
    p, everyone = np.full(n, 0.6), set(range(n))
    app = None if several else {(i, t): float(g.uniform(0, 6)) for i in range(n) for _, t in teams}
    groups = M.commodity_groups(teams, dict(red=everyone, blue=everyone), {}, app)
    return M._build(groups, dict(red=p, blue=p), dict(red=everyone, blue=everyone), everyone, {}, app, dict(enumerate(g.uniform(1, 30, n))),
                    dict(enumerate(f0.tolist())), dict(enumerate(f1.tolist())), 0, 1000, links, pairs)


@built
@pytest.mark.parametrize("core", [False, True])
def test_stitching_with_prices(monkeypatch, core):
    def run():
        out = []
        for seed in range(25):
            c, is_u, A_eq, b_eq, A_ub, b_ub, U, *_ = puzzle(seed, seed % 5 == 4)
            info = {}
            out.append((M._fast(c, is_u, A_eq, b_eq, A_ub, b_ub, 20, info, core=core, group=[g for _, g in U]), info))
        return out
    want, got = both(monkeypatch, run)
    for (x, i), (y, j) in zip(want, got):
        assert (x is None) == (y is None) and (x is None or np.array_equal(x, y)) and i.get("method") == j.get("method")
    ways = [j.get("method") for _, j in got if "price_rounds" in j]
    assert ways.count("lp_exact") >= 5 and (not core or "rc_core_exact" in ways)      # both ends are met


@built
def test_a_path_through_a_column_costs_as_much_more_as_the_prices_say():
    from scipy.optimize import Bounds, LinearConstraint, milp
    c, is_u, A_eq, b_eq, A_ub, b_ub, U, *_ = puzzle(1)
    _, y, z, dearer = native.stitch(c, is_u, A_eq, b_eq, A_ub, [g for _, g in U], True, {})
    bound = y @ b_eq + z @ b_ub + np.minimum(c - A_eq.T @ y - A_ub.T @ z, 0).sum()
    rows = [LinearConstraint(A_eq, b_eq, b_eq), LinearConstraint(A_ub, -np.inf, b_ub)]
    best = milp(c, constraints=rows, integrality=np.ones(len(c)), bounds=Bounds(0, 1)).fun
    assert best - 5 < bound <= best + 1e-9 and dearer.min() > -1e-9
    for j in np.random.default_rng(0).choice(len(c), 60, replace=False):
        r = milp(c, constraints=rows, integrality=np.ones(len(c)), bounds=Bounds((np.arange(len(c)) == j).astype(float), 1))
        assert r.x is None or r.fun >= bound + dearer[j] - 1e-6


@built
def test_links_in_a_circle_go_to_the_solver(monkeypatch):
    said, (c, is_u, A_eq, b_eq, A_ub, b_ub, U, *_) = [], puzzle(1)
    A = A_eq.tolil()                                           # two links between the first two pieces, there and back
    links = [j for j in np.flatnonzero(~is_u) if (A_eq[:, j].nonzero()[0] < 2 * len(U)).all()][:2]
    for j, (into, out) in zip(links, ((2, 1), (0, 3))):
        A[:, j] = 0
        A[into, j] = A[out, j] = -1
    monkeypatch.setenv(native.ENV, "blood")
    monkeypatch.setattr(native, "_warn", said.append)
    info = {}
    M._fast(c, is_u, A.tocsr(), b_eq, A_ub, b_ub, 20, info, group=[g for _, g in U])
    assert len(said) == 1 and "circle" in said[0] and "lp" in info


def flight(monkeypatch):
    """A field camera's sight of a few points: goes through a kernel when it can."""
    cam, X = cameras()[1], np.random.default_rng(2).uniform((-3, -6, 0), (12, 9, 6), (40, 3))
    said = []
    monkeypatch.setenv(native.ENV, "off")
    want = cam.both(X)
    monkeypatch.setenv(native.ENV, "blood")
    monkeypatch.setattr(native, "_warn", said.append)
    got = cam.both(X)
    assert all(np.array_equal(a, b, equal_nan=True) for a, b in zip(want, got))
    return said


@built
def test_an_error_inside_a_kernel_goes_on_in_python(monkeypatch):
    monkeypatch.setattr(native, "_camera", lambda cam: np.ones(16))          # too short: a bad index
    said = flight(monkeypatch)
    assert len(said) == 1 and "look (blood)" in said[0]


@pytest.mark.parametrize("why", ["missing", "other sources", "no library"])
def test_without_a_library_it_goes_on_in_python(monkeypatch, tmp_path, why):
    monkeypatch.setattr(native, "LIB", tmp_path / native.LIB.name)
    if why != "missing":
        native.LIB.write_bytes(b"not a library")
        (tmp_path / (native.LIB.name + ".sources")).write_text((native.sources() if why == "no library" else "0" * 64) + "  -")
    native._lib.cache_clear()
    try:
        said = flight(monkeypatch)
        assert not native.enabled() and len(said) == 1 and dict([("missing", "missing"), ("other sources", "other sources"), ("no library", "does not load")])[why] in said[0]
    finally:
        native._lib.cache_clear()


def test_the_libraries_belong_to_these_sources():
    """Both go into git: who changes a kernel builds both again (native_src/build.sh, build.sh linux)."""
    for name in ("libkern_blood.dylib", "libkern_blood.so"):
        assert (native.LIB.with_name(name + ".sources")).read_text().split()[0] == native.sources(), name


def test_a_processor_without_avx2(tmp_path):
    for flags, ok in (("fma avx avx2 bmi1", True), ("fma avx bmi1", False)):
        (tmp_path / "cpuinfo").write_text(f"flags : {flags}\n")
        assert native._avx2(tmp_path / "cpuinfo") is ok


def test_the_switch(monkeypatch):
    monkeypatch.setattr(native, "_lib", lambda: object())
    for value, on in ((None, True), ("", True), ("blood", True), ("off", False), ("0", False)):
        monkeypatch.delenv(native.ENV, raising=False) if value is None else monkeypatch.setenv(native.ENV, value)
        assert native.enabled() is on
    assert native.use("look", None, None) is None              # the last one: off
    monkeypatch.setenv(native.ENV, "rust")
    with pytest.raises(ValueError):
        native.enabled()
