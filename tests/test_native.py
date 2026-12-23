"""FRC_NATIVE: the compiled kernels choose what the Python code chooses (experiment 106). Skipped for a library that is not built."""
import sys

import numpy as np
import pytest

from frc_vision_scout import native, shots_fastfit as F, view_launches as V

BUILT = [x for x in ("blood", "c") if (native.SRC / "lib" / f"libkern_{x}.{'dylib' if sys.platform == 'darwin' else 'so'}").exists()]


@pytest.mark.parametrize("lang", BUILT)
@pytest.mark.parametrize("hub", [False, True])
def test_stacked_fits(monkeypatch, lang, hub):
    g = np.random.default_rng(3)
    T, n, R = 7, 9, 13                                         # 13 rows: not a multiple of the four solved side by side
    C, d = np.array([8.0, -6.0, 5.0]), g.normal((0, 0.8, -0.3), 0.15, (T, n, 3))
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    fl = 100.0 - np.tile(np.arange(R), (T, 1))
    a = (d, 100.0 + np.arange(n) + np.zeros((T, 1)), C, 1100.0, fl, g.uniform((4, 1), (12, 7), (T, R, 2)), np.full((T, R, 3), (0.4, 0.65, 0.3)))
    more = (g.uniform((4, 3, 1.8), (12, 5, 1.9), (T, R, 3)), g.uniform(0.6, 1.4, (T, R))) if hub else ()
    monkeypatch.delenv(native.ENV, raising=False)
    th, A, _, res, rms = F._solve_batch(*a, *(x.copy() for x in more))
    monkeypatch.setenv(native.ENV, lang)
    th2, A2, X2, res2, rms2 = F._solve_batch(*a, *more)
    assert X2 is None
    for p, q in ((th, th2), (A, A2), (res, res2), (rms, rms2)):
        assert np.allclose(p, q, rtol=1e-6, atol=1e-6)


@pytest.mark.parametrize("lang", BUILT)
def test_arcs(monkeypatch, lang):
    g, rows = np.random.default_rng(5), []
    for k in range(12):                                        # balls on parabolas among specks
        u, v, a, b = *g.uniform((50, 150), (700, 300)), *g.uniform((-8, -9), (8, -4))
        rows += [(k * 4 + t, u + a * t, v + b * t + 0.4 * t * t, 6 + 0.05 * t) for t in range(20)]
    rows += [(int(f), *g.uniform((0, 0), (900, 350)), g.uniform(3, 9)) for f in g.integers(0, 60, 300)]
    d = np.array(sorted(rows))
    args = d[:, 0].astype(int), d[:, 1:3], d[:, 3], V.LINK
    want, got = V._follow_arcs(*args), native.follow_arcs(lang, *args)
    assert len(want) == len(got) >= 12
    for (i, e), (j, q) in zip(want, got):
        assert i.tolist() == j.tolist() and abs(e - q) < 1e-6


@pytest.mark.skipif("blood" not in BUILT, reason="not built")
def test_an_error_inside_blood_is_not_silent():
    d = np.zeros((1, 5, 3))
    with pytest.raises(RuntimeError, match="bounds_check"):    # fewer frames than points
        native.solve_batch("blood", d, np.zeros((1, 2)), np.zeros(3), 1000.0, 30.0, np.zeros((1, 4)), np.zeros((1, 4, 2)), np.ones((1, 4, 3)))


def test_the_switch(monkeypatch):
    monkeypatch.delenv(native.ENV, raising=False)
    assert native.language() is None
    monkeypatch.setenv(native.ENV, "rust")
    with pytest.raises(ValueError):
        native.language()
