"""Where the time goes: the seconds of a stage, by name, for the matches' status.json (docs/pipeline.md, "Where the time goes").

    python -m frc_vision_scout.timing 2026onham                      # per stage and part, and the event's real time (timing_report.py)

A stage of the batch runs under stage(): its start and end, wall and processor seconds, highest memory, and `parts`, the wall seconds of its big pieces.
The code of a stage names its pieces:
    with TM.part("reading the video"): ...        the time inside, also as a decorator; a part inside a part is taken off the outer one
    TM.mark("solver")                             from here on the innermost open part (or the stage itself) has this name
    TM.add("network", 3.2)                        seconds somebody has measured already, taken off the part that is open
So the parts never overlap and, with "other", add up to the wall time. What another thread names goes to `beside`: work that ran at the same time, never part of
the sum. Outside a stage, and in forked children, all of this does nothing. Not for single frames: a call costs about a microsecond, the point is the overview.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

LOADING = "loading the program"        # imports: a processor worker is a new process for every task


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds")


def seconds(at: str | None) -> float | None:
    """The time stamp of a record as seconds, None when there is none."""
    try:
        return datetime.fromisoformat(at).timestamp()
    except (TypeError, ValueError):
        return None


def peak_mb() -> float:
    """The highest memory of this process so far, in MB. Linux: the process's own (what getrusage says can be that of the one that started it)."""
    try:
        with open("/proc/self/status") as fh:
            return round(next(int(x.split()[1]) for x in fh if x.startswith("VmHWM:")) / 1024)
    except (OSError, StopIteration, ValueError):
        import resource

        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(r / 2 ** 20 if sys.platform == "darwin" else r / 2 ** 10)


class Clock:
    """One stage's time. Each thread has its open parts, the innermost last; the time since its last call goes to that one."""

    def __init__(self):
        self.pid, self.owner, self.lock = os.getpid(), threading.get_ident(), threading.Lock()
        self.t0, self.at, self.cpu0 = time.perf_counter(), time.time(), os.times()
        self.parts, self.others, self.whole = {}, {}, {}
        self.open, self.last = {self.owner: [None]}, {self.owner: self.t0}

    def give(self, name: str | None, s: float, own: bool) -> None:
        with self.lock:
            d = self.parts if own else self.others
            d[name] = d.get(name, 0.0) + s

    def turn(self) -> list:
        me, now = threading.get_ident(), time.perf_counter()
        names = self.open.setdefault(me, [])
        if names:
            self.give(names[-1], now - self.last[me], me == self.owner)
        self.last[me] = now
        return names

    def doc(self) -> dict:
        """As status.json has it. cpu_children_s: the part of cpu_s that finished child processes used (ffmpeg, forked helpers)."""
        self.turn()
        wall, c0, c1 = time.perf_counter() - self.t0, self.cpu0, os.times()
        kids = c1[2] + c1[3] - c0[2] - c0[3]
        show = lambda d: {k: round(v, 2) for k, v in d.items() if k is not None and v >= 0.005}      # noqa: E731
        with self.lock:
            parts, beside = show(self.parts), show(self.others)
        return {"start": iso(self.at), "end": iso(self.at + wall), "wall_s": round(wall, 2), "cpu_s": round(max(0.0, c1[0] + c1[1] - c0[0] - c0[1] + kids), 2),
                **({"cpu_children_s": round(kids, 2)} if kids >= 0.05 else {}), "peak_mb": peak_mb(), "parts": parts,
                "other_s": round(max(0.0, wall - sum(parts.values())), 2), **({"beside": beside} if beside else {}),
                **({"passes": show(self.whole)} if self.whole else {})}


_NOW: Clock | None = None


def _clock() -> Clock | None:
    return _NOW if _NOW is not None and _NOW.pid == os.getpid() else None


@contextlib.contextmanager
def stage():
    """The block is a stage: its Clock, whose doc() goes into the record."""
    global _NOW
    before, _NOW = _NOW, Clock()
    try:
        yield _NOW
    finally:
        _NOW = before


class part(contextlib.ContextDecorator):
    def __init__(self, name: str):
        self.name = name

    def __enter__(self):
        if (c := _clock()) is not None:
            c.turn().append(self.name)
        return self

    def __exit__(self, *_):
        if (c := _clock()) is not None:
            names = c.turn()
            if len(names) > (threading.get_ident() == c.owner):      # the stage's own line stays
                names.pop()


def mark(name: str) -> None:
    if (c := _clock()) is not None and (names := c.turn()):
        names[-1] = name


def add(name: str, s: float) -> None:
    if (c := _clock()) is not None:
        names, own = c.turn(), threading.get_ident() == c.owner
        c.give(name, s, own)
        if names:
            c.give(names[-1], -s, own)


def whole(name: str, s: float) -> None:
    """Seconds of the stage counted another way, over several parts: a whole pass of the tracker ("passes")."""
    if (c := _clock()) is not None:
        c.whole[name] = c.whole.get(name, 0.0) + s


def beside(name: str, s: float) -> None:
    """Seconds of work that ran at the same time as the stage."""
    if (c := _clock()) is not None:
        c.give(name, s, False)


# ============================================================================ records in status.json
SHORT = ("start", "end", "wall_s", "cpu_s", "waited_s", "begin_s", "note")


def cut(start: float, note: str, end: float | None = None) -> dict:
    """The time of a stage that could not say anything itself: ended from outside, or its worker died."""
    end = time.time() if end is None else end
    return {"start": iso(start), "end": iso(end), "wall_s": round(max(0.0, end - start), 2), "parts": {}, "other_s": round(max(0.0, end - start), 2), "note": note}


def joined(docs: list) -> dict | None:
    """One stage that ran in several pieces with other work between them: the seconds add up, "pieces" says when each ran."""
    docs = [d for d in docs if d]
    if len(docs) < 2:
        return docs[0] if docs else None
    out = {"start": docs[0]["start"], "end": docs[-1]["end"]}
    for k in ("wall_s", "cpu_s", "cpu_children_s", "other_s", "waited_s", "begin_s"):
        if any(k in d for d in docs):
            out[k] = round(sum(d.get(k) or 0 for d in docs), 2)
    if p := max((d.get("peak_mb") or 0 for d in docs), default=0):
        out["peak_mb"] = p
    for k in ("parts", "beside", "passes"):
        got: dict = {}
        for d in docs:
            for n, s in (d.get(k) or {}).items():
                got[n] = round(got.get(n, 0) + s, 2)
        if got or k == "parts":
            out[k] = got
    return {**out, "pieces": [[d["start"], d["end"]] for d in docs]}


class Records(dict):
    """The "stages" of a status.json. The time of a record that is replaced (a repeated stage, a failed one) is kept in `earlier`."""
    MOST = 60

    def __init__(self, stages: dict, earlier: list):
        super().__init__(stages)
        self.earlier = earlier

    def _keep(self, name: str, new=None) -> None:
        old = self.get(name)
        if not isinstance(old, dict) or old is new:
            return
        t = old.get("timing")
        if t is None and old.get("seconds") is not None:      # written before the times were kept
            t = {"end": old.get("at"), "wall_s": old["seconds"]}
        if t and t is not (new or {}).get("timing"):
            self.earlier.append({"stage": name, "status": old.get("status"), **{k: t[k] for k in SHORT if k in t}})
            del self.earlier[:-self.MOST]

    def __setitem__(self, name, rec):
        self._keep(name, rec)
        super().__setitem__(name, rec)

    def pop(self, name, *default):
        self._keep(name)
        return super().pop(name, *default)


def records(st: dict) -> None:
    """A status.json that was read: its stages remember what they replace."""
    st["stages"] = Records(st.get("stages") or {}, st.setdefault("timing", {}).setdefault("earlier", []))


def task(st: dict, what: str, doc: dict | None) -> None:
    """Work for a match that is no stage of its own (the photo store, a tracker pass between two card tasks, the alliance views' own pass)."""
    if doc:
        got = st.setdefault("timing", {}).setdefault("tasks", [])
        got.append({"what": what, **doc})
        del got[:-Records.MOST]


# ============================================================================ what a run was made with
def code_version() -> str:
    """The commit: from git, else from the file COMMIT that the copies on other machines have, else a sum over the package's files."""
    here = Path(__file__).resolve()
    root = here.parents[2]
    with contextlib.suppress(OSError):
        return (root / "COMMIT").read_text().strip()[:12]
    if (root / ".git").exists():
        import subprocess

        with contextlib.suppress(OSError, subprocess.SubprocessError):
            r = subprocess.run(["git", "-C", str(root), "describe", "--always", "--dirty", "--abbrev=12", "--exclude=*"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                return r.stdout.strip()
    h = hashlib.sha256()
    for p in sorted(here.parent.rglob("*.py")):
        h.update(p.read_bytes())
    return "files " + h.hexdigest()[:12]


def file_sha(p) -> str | None:
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]
    except (OSError, TypeError):
        return None


SECRET = ("KEY", "TOKEN", "SECRET", "PASSWORD")


def setup(**kw) -> dict:
    """What this run works with, for "setups" of the status.json: the code, the files of the networks, the FRC_ settings (no folders, nothing secret)."""
    env = {k: v for k, v in sorted(os.environ.items()) if k.startswith("FRC_") and v != "" and not k.endswith(("_DIR", "_LIBRARY")) and not any(s in k for s in SECRET)}
    return {"code": code_version(), "python": sys.version.split()[0], "processors": os.cpu_count(),
            **({"small_reader": s} if (s := file_sha(os.environ.get("FRC_IDENTITY_SMALL"))) else {}), **kw, "settings": env}


if __name__ == "__main__":
    from frc_vision_scout.timing_report import main

    sys.exit(main())
