"""The fitted delay between launch and score bar: a spike on noise is fitted again, a usual delay is left alone (fuel.fit_kernel)."""
import types

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import fuel

N, F = 4500, 30.0


@pytest.fixture(autouse=True)
def _fps(monkeypatch):
    monkeypatch.setattr(cfg, "FPS", F)


def _match(spread, seed=3, n=300):
    """n launches of R1 in bursts; each counted 2.7 s later, give or take `spread` seconds"""
    r = np.random.default_rng(seed)
    f = np.sort(np.concatenate([b + np.arange(0, 6 * n // 10, 6) for b in np.linspace(60, N - 600, 10).astype(int)]))
    inc = np.zeros(N, int)
    np.add.at(inc, np.clip(f + np.round(r.normal(2.7, spread, len(f)) * F).astype(int), 0, N - 1), 1)
    inp = types.SimpleNamespace(f0=0, f1=N - 1, n=N, inc={"red": inc, "blue": np.zeros(N, int)},
                                counting={a: np.ones(N, bool) for a in fuel.ALLIANCES})
    C = pd.DataFrame(dict(launch=range(len(f)), alliance="red", src="R1", w=1.0, frame=f, coasted=False, split=False))
    return inp, C


def _none(inp, C, p):
    """balls on the bar without a launch in the delay's window"""
    W = np.convolve(fuel.evidence(inp, C, "red").sum(0), fuel.gamma_kernel(*p))[:N]
    return int(inp.inc["red"][W <= 1e-12].sum())


def test_a_spike_is_fitted_again_with_a_usual_spread(monkeypatch):
    inp, C = _match(0.6)
    spike = types.SimpleNamespace(x=np.array([3.021, 1.001, 76.091]), fun=1.0)       # what the search gave for 2026onwin_qm9
    real, calls = fuel.minimize, []

    def first_three_find_the_spike(*a, **k):
        calls.append(1)
        return spike if len(calls) <= 3 else real(*a, **k)

    monkeypatch.setattr(fuel, "minimize", first_three_find_the_spike)
    p, info = fuel.fit_kernel(inp, C)
    assert len(calls) == 6 and info["fit"]["refitted_from_spread_s"] == 0.058
    assert p[0] ** 0.5 * p[1] >= fuel.MIN_SPREAD_S * F - 1e-9
    assert _none(inp, C, tuple(spike.x)) > 20 and _none(inp, C, p) <= 3


def test_a_delay_too_sharp_to_be_real_ends_at_the_limit():
    inp, C = _match(0.02)
    p, info = fuel.fit_kernel(inp, C)
    assert info["fit"]["refitted_from_spread_s"] < 0.2
    assert p[0] ** 0.5 * p[1] / F == pytest.approx(fuel.MIN_SPREAD_S, abs=0.05) and abs((p[0] * p[1] + p[2]) / F - 2.7) < 0.3


def test_a_usual_delay_is_searched_once(monkeypatch):
    inp, C = _match(0.7)
    real, calls = fuel.minimize, []
    monkeypatch.setattr(fuel, "minimize", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    p, info = fuel.fit_kernel(inp, C)
    assert len(calls) == 3 and "refitted_from_spread_s" not in info["fit"] and p[0] ** 0.5 * p[1] / F > fuel.MIN_SPREAD_S
