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


def test_prepare_is_only_for_nvidia_and_waiting_can_stay_as_it_was(monkeypatch):
    import ctypes

    calls = []
    monkeypatch.setenv("PYTORCH_ALLOC_CONF", "x")          # restored after the test; a setting of the user's own stays

    class Cuda:
        def __getattr__(self, name):
            return lambda *a: calls.append((name, a[-1])) or 0
    monkeypatch.delenv("FRC_GPU_WAIT", raising=False)
    monkeypatch.setattr(ctypes, "CDLL", lambda n: Cuda())
    assert G.prepare() and calls[-1] == ("cuDevicePrimaryCtxSetFlags_v2", 4) and G.os.environ["PYTORCH_ALLOC_CONF"] == "x"
    del G.os.environ["PYTORCH_ALLOC_CONF"]
    assert G.prepare() and G.os.environ["PYTORCH_ALLOC_CONF"] == "expandable_segments:True"
    monkeypatch.setenv("FRC_GPU_WAIT", "spin")
    assert not G.prepare()
    monkeypatch.delenv("FRC_GPU_WAIT")

    def none(n):
        raise OSError(n)
    monkeypatch.setattr(ctypes, "CDLL", none)
    assert not G.prepare()
