"""One function over a few large items in forked processes (the children see the parent's memory: nothing is copied in)."""
from __future__ import annotations

import multiprocessing as mp
import sys

_JOB: tuple = ()


def _call(i: int):
    import cv2

    cv2.setNumThreads(1)          # the parent's thread pool does not exist here; waiting for it would hang
    fn, items = _JOB
    return fn(items[i])


def fork_map(fn, items, workers: int) -> list:
    """[fn(x) for x in items], in up to `workers` processes on Linux. Falls back to this process where forking is not safe
    (other systems) or not allowed (inside a daemonic worker). fn may be a closure; only results are sent back."""
    global _JOB
    items = list(items)
    if workers < 2 or len(items) < 2 or not sys.platform.startswith("linux") or mp.current_process().daemon:
        return [fn(x) for x in items]
    import cv2

    _JOB = (fn, items)
    threads = cv2.getNumThreads()
    cv2.setNumThreads(1)          # ends the thread pool here: a child that inherits one that has worked hangs (experiment 102)
    try:
        with mp.get_context("fork").Pool(min(workers, len(items))) as pool:
            return pool.map(_call, range(len(items)), chunksize=1)
    finally:
        _JOB = ()
        cv2.setNumThreads(threads)
