"""One function over a few large items in forked processes (the children see the parent's memory: nothing is copied in), and an iterator that runs ahead in a thread."""
from __future__ import annotations

import multiprocessing as mp
import os
import queue
import sys
import threading
import time

from . import timing as TM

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


OFFLOAD = ("card", "after", "headings", "finish", "fuel", "tags", "place", "finders")


def offload(part: str) -> bool:
    """FRC_DETECT_OFFLOAD: which work the detector's own thread hands to helpers; all of it by default, "off" = none, else a comma list of OFFLOAD.
    Same results either way. card: filling the batch that goes to the graphics card; after: what the parts of one_pass do with a batch's
    frames; headings: cutting and packing the robots' pictures; finish: writing the parts' files side by side; fuel: the search for
    fuel in flight (one_pass.Fuel); tags: the search for the camera tags of the alliance views (view_tags.Search); place: what the decoder's thread did
    with a picture after decoding it (video.iter_frames_selected); finders: the split layout's two searches for fuel, a helper each (one_pass.Fuel)."""
    v = os.environ.get("FRC_DETECT_OFFLOAD", "").strip().lower()
    return v in ("", "1", "on", "all") or part in v.split(",")


def prefetch(it, depth=32, what: str | None = None):
    """Run iterator `it` (e.g. video.iter_frames: OpenCV decodes without the GIL) in a thread, `depth` items ahead. what: the name under which the
    thread's processor seconds go into the stage's times, beside it (timing.py)."""
    q: queue.Queue = queue.Queue(maxsize=depth)
    END = object()
    stop = threading.Event()   # set when the consumer stops early (error): the thread then ends and closes `it`

    def put(x):
        while not stop.is_set():
            try:
                q.put(x, timeout=0.2)
                return True
            except queue.Full:
                pass
        return False

    def run():
        try:
            for x in it:
                if not put(x):
                    break
        except BaseException as e:   # pragma: no cover - re-raised in the consumer
            put(e)
        finally:
            close = getattr(it, "close", None)
            if close is not None:
                close()               # runs the finally blocks of a generator `it` (e.g. the mpool clean-up)
            if what:
                TM.beside(what, time.thread_time())
        put(END)

    th = threading.Thread(target=run, daemon=True)
    th.start()
    try:
        while True:
            x = q.get()
            if x is END:
                break
            if isinstance(x, BaseException):
                raise x
            yield x
    finally:
        stop.set()
        if not sys.is_finalizing():      # a program that is ending has stopped its daemon threads already
            th.join()      # it ends within a frame; until then it may be in OpenCV, whose settings the caller changes next (one_pass.Taps.drop)
