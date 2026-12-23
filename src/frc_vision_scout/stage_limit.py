"""A time limit per stage (rented machines, docs/vast-rematch.md). Opt-in: FRC_STAGE_LIMIT=4; unset = no limits, nothing changes.

A stage that hangs raises no error: without a limit it holds the batch, and with it the lane, until the queue's step limit an hour
later. The value is how many times its usual time a stage may take (never under LEAST_S). The batch's main process keeps the time,
because a hung worker cannot: it ends the worker with everything it started, records that stage as failed, and runs the other
matches' tasks that shared the pool again. The alliance-view pass is one process for many matches; it ends itself (alarm()).
"""
from __future__ import annotations

import contextlib
import faulthandler
import json
import os
import re
import sys
import time
from pathlib import Path

from . import gpu_share

ENV = "FRC_STAGE_LIMIT"
LEAST_S = 600.0
# slowest normal times, seconds, four lanes on one 5070 Ti (experiment 101; fuel: with the shot counter and the kept sightings,
# experiments 100 and 103; the event-wide camera rule may fit again: a guess). A stage not named here gets LEAST_S.
USUAL_S = {"overlay": 143, "calibration": 300, "fit_rule": 450, "detect": 71, "identify": 275, "match": 77, "track": 81,
           "shots": 53, "fuel": 300, "views": 120}
GPU = ("detect", "identify", "match", "views")
ALARM_RE = re.compile(r"^Timeout \(\d+:\d\d:\d\d", re.M)      # what faulthandler prints when alarm() goes off


def factor() -> float:
    try:
        return max(0.0, float(os.environ.get(ENV) or 0))
    except ValueError:
        return 0.0


def seconds(stage: str) -> float | None:
    """This stage's limit; None = no limits."""
    k = factor()
    if not k:
        return None
    wait = gpu_share.TRIES * 12.0 if stage in GPU and gpu_share.enabled() else 0.0      # it may wait that long for room on the card
    return max(LEAST_S, k * USUAL_S.get(stage, 0)) + wait


# ------------------------------------------------------------------------------------------ in the worker: which stage runs now
_NOTE: Path | None = None


@contextlib.contextmanager
def noting(path: Path):
    global _NOTE
    _NOTE = path if factor() else None
    try:
        yield
    finally:
        _NOTE = None


def started(stage: str, done: dict) -> None:
    """The stage that starts and the records of this task's finished ones, for the main process."""
    if _NOTE is None:
        return
    tmp = _NOTE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"stage": stage, "done": done}, default=str))
    tmp.replace(_NOTE)


# ------------------------------------------------------------------------------------------ in the main process
def read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


class Watch:
    """How long each task has been in its stage. Time in which this process stood still too (the queue freezes a CPU step on a
    strained PC) does not count."""

    def __init__(self):
        self.t, self.last, self.at = 0.0, time.monotonic(), {}

    def tick(self) -> None:
        n = time.monotonic()
        self.t += min(n - self.last, 30.0)
        self.last = n

    def over(self, task, stage: str) -> float | None:
        """The limit when the task has been in this stage for longer than that."""
        if self.at.get(task, ("",))[0] != stage:
            self.at[task] = (stage, self.t)
        lim = seconds(stage)
        return lim if lim is not None and self.t - self.at[task][1] > lim else None

    def forget(self, tasks) -> None:
        for x in tasks:
            self.at.pop(x, None)


def end_pool(pool) -> None:
    """Kill a process pool's workers and whatever they started (forked children outlive a killed parent)."""
    import psutil

    ps = []
    for pid in list(getattr(pool, "_processes", None) or {}):
        with contextlib.suppress(psutil.Error):
            p = psutil.Process(pid)
            ps += [p, *p.children(recursive=True)]
    for p in ps:
        with contextlib.suppress(psutil.Error):
            p.kill()
    pool.shutdown(wait=False, cancel_futures=True)


# ------------------------------------------------------------------------------------------ a process that does match after match
@contextlib.contextmanager
def alarm(stage: str):
    """Ends this process, with the place where it stood in its log, when the block takes longer than the stage's limit. The timer
    is a C thread: it also works while Python stands still."""
    lim = seconds(stage)
    if lim is None:
        yield
        return
    faulthandler.dump_traceback_later(lim, exit=True, file=sys.__stderr__)
    try:
        yield
    finally:
        faulthandler.cancel_dump_traceback_later()
