"""Several batches on one graphics card (rented machines, docs/vast-rematch.md). Opt-in: FRC_GPU_SHARED=1; unset = nothing changes.

PyTorch keeps the memory it once used, so three or four batches fill a 16 GB card although they need their peaks at different
moments. With the switch on, every GPU step of the batch and the alliance-view pass (call()):
  - gives the memory it no longer uses back to the card when it ends;
  - when the card is full, waits a few seconds and runs the step again (at most TRIES times) instead of failing.
The step itself is the same code on the same data, so its results do not change.
"""
from __future__ import annotations

import gc
import os
import random
import sys
import time

from . import timing as TM

ENV = "FRC_GPU_SHARED"
TRIES = 40
BLOCKING_SYNC = 4      # CU_CTX_SCHED_BLOCKING_SYNC, cuda.h


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")


def prepare(device: int = 0) -> bool:
    """NVIDIA only, to be called before this process first uses the card (experiment 105). Nothing that is computed changes.
      - while the card works, the waiting processor thread sleeps. By default it spins: a whole processor thread for as long as the card is
        busy, longer still with several lanes. FRC_GPU_WAIT=spin leaves it so;
      - PyTorch's memory in segments that grow: a fifth less of the card held for the same tensors.
    False where there is no NVIDIA driver, or with FRC_GPU_WAIT=spin."""
    import ctypes

    try:
        cuda, dev = ctypes.CDLL("libcuda.so.1"), ctypes.c_int()
        if cuda.cuInit(0) or cuda.cuDeviceGet(ctypes.byref(dev), device):
            return False
        os.environ.setdefault("PYTORCH_ALLOC_CONF", "expandable_segments:True")
        if os.environ.get("FRC_GPU_WAIT", "").strip().lower() == "spin":
            return False
        return cuda.cuDevicePrimaryCtxSetFlags_v2(dev, BLOCKING_SYNC) == 0
    except (OSError, AttributeError):
        return False


def release() -> None:
    """Unused cached memory back to the card (only when this process has loaded torch and uses a GPU)."""
    torch = sys.modules.get("torch")
    gc.collect()
    if torch is not None and torch.cuda.is_available():
        torch.cuda.empty_cache()


def full(e: BaseException) -> bool:
    """The card had no room: torch's OutOfMemoryError, or the driver's own words for it."""
    return type(e).__name__ == "OutOfMemoryError" or "out of memory" in str(e).lower() and "cuda" in str(e).lower()


def call(fn, wait_s: tuple[float, float] = (4.0, 12.0)):
    """fn(); with FRC_GPU_SHARED=1 as the module says."""
    if not enabled():
        return fn()
    for i in range(TRIES):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - everything but a full card goes on to the caller
            if not full(e) or i == TRIES - 1:
                raise
        finally:
            release()
        release()       # once more: here the error, and with it the failed step's tensors, is gone
        s = random.uniform(*wait_s)
        print(f"the card is full; the same step again in {s:.0f} s (try {i + 2} of {TRIES})", flush=True)
        with TM.part("waiting for room on the card"):
            time.sleep(s)
