"""gpu_share: off by default; with FRC_GPU_SHARED=1 a step that found the card full runs again, any other error goes through."""
import pytest

from frc_vision_scout import gpu_share as G


class OutOfMemoryError(RuntimeError):
    pass


def step(fails, error):
    calls = []

    def fn():
        calls.append(1)
        if len(calls) <= fails:
            raise error
        return "done"
    return fn, calls


def test_off_by_default(monkeypatch):
    monkeypatch.delenv(G.ENV, raising=False)
    fn, calls = step(1, OutOfMemoryError("CUDA out of memory"))
    with pytest.raises(OutOfMemoryError):
        G.call(fn, (0, 0))
    assert len(calls) == 1


def test_full_card_is_tried_again(monkeypatch):
    monkeypatch.setenv(G.ENV, "1")
    fn, calls = step(3, OutOfMemoryError("CUDA out of memory. Tried to allocate 256.00 MiB"))
    assert G.call(fn, (0, 0)) == "done"
    assert len(calls) == 4


def test_other_errors_are_not(monkeypatch):
    monkeypatch.setenv(G.ENV, "1")
    fn, calls = step(1, ValueError("no calibration"))
    with pytest.raises(ValueError):
        G.call(fn, (0, 0))
    assert len(calls) == 1


def test_gives_up(monkeypatch):
    monkeypatch.setenv(G.ENV, "1")
    monkeypatch.setattr(G, "TRIES", 3)
    fn, calls = step(9, RuntimeError("CUDA error: out of memory"))
    with pytest.raises(RuntimeError):
        G.call(fn, (0, 0))
    assert len(calls) == 3
