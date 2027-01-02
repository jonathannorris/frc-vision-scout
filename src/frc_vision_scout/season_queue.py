"""Season queue: the batch pipeline over whole events, one event at a time, as a background job that gives way.

    python -m frc_vision_scout.season_queue --root ~/frc-season-queue status     # one short summary
    python -m frc_vision_scout.season_queue --root ~/frc-season-queue pause "why"  (same as: touch <root>/PAUSE)
    python -m frc_vision_scout.season_queue --root ~/frc-season-queue resume       (same as: rm <root>/PAUSE)
    python -m frc_vision_scout.season_queue --root ~/frc-season-queue run        # the daemon (one systemd --user unit)

<root>/queue.json says what to run (see DEFAULTS and docs/season-queue.md). Per event, in this order:
  seed    inputs that already exist (match.json, score bar, camera fit, detections) copied from `seed_from`; matches
          without them get `batch prepare` and the batch's own stages up to detect
  views   the alliance-view pass of every match (GPU). All of it comes before any final track, because a match whose own
          view fit failed borrows a fit from the event's other matches
  reads   identify, then track_noreads + match (GPU)
  final   match_decide .. trim (CPU), in schedule order: a match's photo library is the matches before it
  staged  meta.json + frames.json copied to <root>/staged/<event>/<match>/ when the match is complete
  A second pass over some matches of an event (new camera fits, names again): an entry with "run" (its own name; staged/<run>/,
  packs/<run>.tar.gz), "matches", "library_from" (the matcher's photo store of the first run: a match uses the photos of the
  matches before it, also of those that are not run again) and "env" (settings of this entry only, e.g. FRC_VIEWS_CAMERA_POOL)
  times   where the time went, of the matches and of the queue around them, in <root>/timing/<entry>.json and in the log (timing_report.py). It is
          written before the folders are packed and stays
  pack    with "pack": true for the event, its working folders become one checked packs/<event>.tar.gz ("keep_folders": true
          leaves the folders too); with `packs_to` set, a compared copy goes there

Giving way. Every step is a child process group. The daemon looks every POLL_S seconds and stops the group (SIGTERM,
then SIGKILL after GRACE_S) as soon as a game runs, <root>/PAUSE exists or another job holds the GPU lock; the step is
started again when the reason is gone. Nothing is lost but the stage that was running: finished stages are recorded by the batch
(status.json) and a stage that was cut off counts as not done there, whatever files it left. The queue uses its own share of the
processor whatever other jobs do; only a strained PC (strained(): load, memory, heat) freezes a CPU step (SIGSTOP) until it is over. Low disk space or a missing NAS pauses between steps.

GPU lock. A folder (default ~/frc-cmp-lock) other jobs also use. Taken only for GPU steps, at most hold_max_s
at a time, at least gpu_pause_s apart. It appears with its owner file already inside (rename without replace), and is
only ever removed when that file names this queue.

GPU faults. After every GPU step the kernel log and the step's log are searched for a GPU reset, hang or HIP error. If one is
found the queue writes <root>/HALTED and stops; it does not start again until a person or agent removes that file.
"""
from __future__ import annotations

import argparse
import ctypes
import errno
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import timing as TM
from .seasons import AFTER_TRACK, YEAR

POLL_S = 2.0
GRACE_S = 4.0
GAP_LOOK_S = 10          # s of a match missing from its recording: more is named in the log and the status, as check_event.py does at the end of an event
SIDE_ASK = 'side views not measured (give the entry "side_place", or FRC_SIDE_VIEWS=off in its "env"; docs/season-queue.md)'
OWNER = "frc-season-queue"
GAME_PATTERN = r"[S]teamLaunch|[r]eaper.*AppId"      # as the PC's runbook and the other jobs use it
GPU_KERNEL_RE = re.compile(r"amdgpu.*(GPU reset|ring \S+ timeout|MES.*failed to respond|VRAM is lost|GPU hang|"
                           r"device wedged)", re.I)
GPU_LOG_RE = re.compile(r"HIP error|hipError|HSA_STATUS_ERROR|GPU Hang|CUDA error|device-side assert|"
                        r"the GPU process died", re.I)
NO_MATCHER_RE = re.compile(r"the matcher cannot run \(")
NO_WEIGHTS_RE = re.compile(r"layout weights (?:required but missing: .*|\S+ missing; using .*)")
SEED_STAGES = ("precheck", "overlay", "calibration", "detect")
SEED_FILES = ("match.json", "overlay.csv", "overlay_summary.json", "detections.csv", "calibration.json")
SEED_OPTIONAL = ("calibration_batch.json", "calibration_robot_check.json", "calibration_reuse_check.json",
                 "calibration_overlay.png", "calibration_topdown.png", "landmarks.json", "reference_field.png",
                 "reference_prematch.png", "field_diagram.png", "landmark_picks.json",
                 # what someone entered after looking at the video: no-shows, bumper numbers read by hand, frames of another camera
                 "no_show_checks.json", "bumper_reads.json", "other_camera.json")
FINAL_STAGES = ("match_decide", "track", *AFTER_TRACK)
DONE = ("ok", "adopted", "skipped")
DEFAULTS = {
    "events": [],             # [{"event": "2026onwel", "matches": [...] or absent = every NAS video, "seed_from": dir}]
    "env": {},                # environment of every step
    "python": sys.executable,
    "lock": str(Path.home() / "frc-cmp-lock"),
    "game_pattern": GAME_PATTERN,
    "need_path": None,        # a path that must exist (the NAS video tree); missing = pause
    "min_free_gb": 30.0,
    # the queue keeps to its own share (workers x threads) and does not wait for other jobs, except when the PC is strained:
    "load_max": 18.0, "load_resume": 15.0, "min_mem_gb": 2.5, "max_temp_c": 90.0,
    "hold_max_s": 540, "gpu_pause_s": 60,
    "one_pass": True,         # the detector's pass over the video also serves the alliance views, the colours and the balls (one_pass.py)
    "overlap": False, "overlap_group": 7,      # both(): the CPU half of a match runs while the GPU reads the next one
    "bars_group": 2, "detect_group": 8,      # score bars: few at a time, one per worker, so that the card gets each match as soon as it is ready
    "views_group": 30, "reads_group": 5, "final_group": 5,
    "workers": 2, "threads_per_worker": 2,
    "step_timeout_s": 3600,   # CPU steps; GPU steps are bounded by hold_max_s
    "max_tries": 2,           # a match failing this often in one phase is left out and listed
    "kernel_log": True,
    # a second process on the card while a group is named: the detector's pass of the matches that come next (beside_next()). It is stopped first when
    # memory gets short, and with everything else for a game, a PAUSE file or another job's lock
    "beside": False, "beside_start_mb": 5000, "beside_min_mb": 1800, "beside_group": 10, "beside_max_card_c": 105, "beside_read": 1,
    "nice": 10, "beside_nice": 12,           # priority of the steps and of that second process: the smaller number goes first where both want the processor
    "crops_max": 60,          # with FRC_KEEP_CROPS=1 under "env": matches whose crops (80 to 130 MB) may lie between detection and reading; past that no group is detected beside the names until enough are read, and one whose turn has come is detected without keeping them
    "bars_beside": True,      # an event whose camera fits are done: its score bars are read beside the detections (bars_start()) instead of bars_group at a time before them
    "pack_beside": True,      # the pack of a finished entry with "keep_folders" is made beside the next entry (pack_poll()) instead of before it
    "hold": None,             # {"after": <entry>, "hours": h, "go": <file in root>}: the entries behind it wait (see gate())
}


class Yield(Exception):
    """A step was stopped to give way: not a failure, tried again later."""


class TimeUp(Yield):
    """A GPU step that was still running when its hold ended. Fine if it finished a stage in that time, or had only the
    end of a hold (the rest goes into the next one); none in a (nearly) whole hold means something hangs."""
    whole = False


class Halt(Exception):
    """A GPU fault: stop and stay stopped."""


class Stop(Exception):
    """The daemon was asked to end."""


# ============================================================================ files
def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_json(path: Path, obj) -> None:
    """Whole file or nothing, also across a power cut."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    with open(tmp, "w") as fh:
        json.dump(obj, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "?"


def copy_atomic(src: Path, dst: Path) -> None:
    tmp = dst.with_name(f".{dst.name}.tmp-{os.getpid()}")
    shutil.copyfile(src, tmp)
    with open(tmp, "rb+") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, dst)


# ============================================================================ the shared GPU lock
def rename_noreplace(src: Path, dst: Path) -> bool:
    """Rename src to dst only if dst does not exist. False when it does."""
    if sys.platform.startswith("linux"):
        libc = ctypes.CDLL(None, use_errno=True)
        if hasattr(libc, "renameat2"):
            if libc.renameat2(-100, os.fsencode(src), -100, os.fsencode(dst), 1) == 0:   # AT_FDCWD, RENAME_NOREPLACE
                return True
            e = ctypes.get_errno()
            if e in (errno.EEXIST, errno.ENOTEMPTY):
                return False
            if e not in (errno.EINVAL, errno.ENOSYS):
                raise OSError(e, os.strerror(e), str(dst))
    try:                                             # not atomic together with the owner file: only off Linux (tests)
        os.mkdir(dst)
    except FileExistsError:
        return False
    for f in Path(src).iterdir():
        os.replace(f, Path(dst) / f.name)
    os.rmdir(src)
    return True


class GpuLock:
    def __init__(self, path: Path, root: Path):
        self.path, self.root = Path(path), Path(root)
        self.tag = f"{OWNER} {self.root}"
        self.since: float | None = None

    def owner(self) -> str | None:
        """None = free; "" = held, no owner named; else the owner file's text."""
        if not self.path.exists():
            return None
        try:
            return (self.path / "owner").read_text().strip()
        except OSError:
            return "" if self.path.exists() else None

    def mine(self) -> bool:
        o = self.owner()
        return bool(o) and (o == self.tag or o.startswith(self.tag + " "))

    def foreign(self) -> str | None:
        """Who else holds it (text), or None when free or ours."""
        o = self.owner()
        if o is None or self.mine():
            return None
        return o or "a job that left no name"

    def take(self) -> bool:
        tmp = self.root / f".lock-{os.getpid()}"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        (tmp / "owner").write_text(f"{self.tag} pid {os.getpid()} {now()}\n")
        if rename_noreplace(tmp, self.path):
            self.since = time.time()
            return True
        shutil.rmtree(tmp, ignore_errors=True)
        return False

    def give(self) -> bool:
        """Remove the lock if, and only if, it is ours."""
        self.since = None
        if not self.mine():
            return False
        gone = self.root / f".lock-gone-{os.getpid()}"    # in one step: a lock without its owner file would look foreign
        shutil.rmtree(gone, ignore_errors=True)
        self.path.rename(gone)
        shutil.rmtree(gone)
        return True


# ============================================================================ what stands in the way
def game_running(pattern: str) -> str | None:
    r = subprocess.run(["pgrep", "-af", pattern], capture_output=True, text=True)
    lines = [ln for ln in r.stdout.splitlines() if ln.strip() and "pgrep" not in ln]
    return lines[0][:120] if lines else None


def mem_available_gb() -> float:
    """MemAvailable; 1e9 where /proc does not say (not Linux)."""
    try:
        t = Path("/proc/meminfo").read_text()
    except OSError:
        return 1e9
    m = re.search(r"MemAvailable:\s+(\d+) kB", t)
    return int(m[1]) / 2 ** 20 if m else 1e9


def card_temp_c() -> float:
    """The hottest spot of the AMD card (junction); 0 where it cannot be read."""
    best = 0.0
    for p in Path("/sys/class/drm").glob("card*/device/hwmon/hwmon*/temp*_label"):
        try:
            if p.read_text().strip() == "junction":
                best = max(best, int(p.with_name(p.name.replace("_label", "_input")).read_text()) / 1000)
        except (OSError, ValueError):
            pass
    return best


def cpu_temp_c() -> float:
    """The processor's own sensor (k10temp / coretemp), 0 when there is none."""
    for d in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (d / "name").read_text().strip() in ("k10temp", "coretemp"):
                return int((d / "temp1_input").read_text()) / 1000
        except (OSError, ValueError):
            pass
    return 0.0


def free_gb(path: Path) -> float:
    return shutil.disk_usage(path).free / 2 ** 30


def path_there(path: str, timeout: float = 20) -> bool:
    """stat in a child with a time limit: a dead network mount would hang this process."""
    try:
        return subprocess.run(["stat", path], capture_output=True, timeout=timeout).returncode == 0
    except subprocess.TimeoutExpired:
        return False


# ============================================================================ the queue
def usual_screen(broadcast: dict | None) -> bool:
    """A match.json "broadcast" that is layout cmp2026 as it stands, without a place of its own for the side views."""
    from .layout import COMPOSITES, spec_from

    return bool(broadcast) and spec_from(broadcast) == COMPOSITES["cmp2026"]


def no_side_place(broadcast: dict | None) -> bool:
    """The same screen with either alliance on the left: an entry's "side_place" belongs into it."""
    from .layout import is_cmp2026, spec_from

    return bool(broadcast) and is_cmp2026(s := spec_from(broadcast)) and s.side_place is None


class Queue:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.cfg = {**DEFAULTS, **(read_json(self.root / "queue.json") or {})}
        self.data = self.root / "data"
        self.out, self.work, self.dash = (self.data / x for x in ("out", "work", "dash"))
        self.lock = GpuLock(Path(self.cfg["lock"]), self.root)
        self.state = read_json(self.root / "state.json") or {}
        for k, v in (("tries", {}), ("left_out", {}), ("looks", {}), ("views_done", {}), ("seconds", {}), ("events_done", {}), ("packed", {}), ("packs_sent", {}), ("begun", {}), ("ahead_done", {}), ("detector", {}), ("screens", {}),
                     ("to_pack", []), ("yields", []), ("timing", {})):
            self.state.setdefault(k, v)
        self.ev: dict = {}                            # the entry being run
        self.child: subprocess.Popen | None = None
        self.two: dict | None = None                  # the second process: {"p", "ev", "ms", "at", "t0", "fh"}
        self.packing: dict | None = None              # the pack being made beside the work: {"p", "ev", "t0"}
        self.pack_wait = 0.0
        self.tuned: dict | None = None                # the tune.json this process has taken; the one in the state is for the reader
        self.bars: dict | None = None                 # the score bars being read beside the card's work: {"p", "ms", "t0", "fh"}
        self.bars_wait = 0.0
        self.fault: str | None = None                 # a GPU fault of the second process, found when it was stopped: check_stop() halts the queue
        self.two_on = False                           # both() allows it while its own steps run
        self.two_tried: set = set()                   # matches it did not finish are left to the usual detect step
        self.naming: list = []                        # the group both() is at
        self.two_wait, self.two_short = 0.0, []       # not before; when memory stopped it
        self.stopping = False
        self.last_give = 0.0
        self.ev_t0: float | None = None               # since when the entry being run is run, as far as it is not in state["timing"] yet

    # ----------------------------------------------------------------- state
    def log(self, msg: str) -> None:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
        print(line, flush=True)
        (self.root / "logs").mkdir(parents=True, exist_ok=True)
        with open(self.root / "logs" / "queue.log", "a") as fh:
            fh.write(line + "\n")

    def save(self, **kw) -> None:
        self.state.update(kw, updated_at=now())
        write_json(self.root / "state.json", self.state)

    # ----------------------------------------------------------------- where the queue's own time goes (timing_report.py shows it)
    def spent(self, what: str, s: float, e: str | None = None) -> None:
        """Seconds of this daemon for an entry (default: the one being run): its steps, pauses, copies. "beside: ...": a process beside the steps, not part of the
        whole. Written with the next save(); an entry that is finished has them in its timing file."""
        e = e or (self.rid(self.ev) if self.ev else "between events")
        p = self.root / "timing" / f"{e}.json"
        going = self.state.setdefault("timing", {})
        d = None if e in going else read_json(p)
        q = d.setdefault("queue", {}) if isinstance(d, dict) else going.setdefault(e, {})
        v = q.setdefault("spent", {}).get(what, [0, 0])
        q["spent"][what] = [round(v[0] + s, 1), v[1] + 1]
        if d:
            write_json(p, d)

    def clocked(self, what: str, fn):
        t = time.time()
        try:
            return fn()
        finally:
            self.spent(what, time.time() - t)

    def whole(self) -> None:
        """The time since the entry was begun or gone on with, into its account."""
        if self.ev_t0 is not None and self.ev:
            q, t = self.state.setdefault("timing", {}).setdefault(self.rid(self.ev), {}), time.time()
            q["whole_s"], self.ev_t0 = round(q.get("whole_s", 0) + t - self.ev_t0, 1), t

    def event_times(self, ev: dict) -> dict | None:
        """The summary of the entry's matches, read before their folders may go. Nothing here may stop the queue."""
        try:
            from . import timing_report as TR

            sts = [{**st, "match": m} for m in self.matches(ev) if (st := read_json(self.out / m / "status.json"))]
            return TR.summary(sts, title=self.rid(ev)) if sts else None
        except Exception as e:                        # noqa: BLE001
            self.log(f"{self.rid(ev)}: times not summed up: {type(e).__name__}: {e}")
            return None

    def keep_times(self, ev: dict, got: dict | None) -> None:
        """timing/<entry>.json: the matches' summary, and what the queue did around them. It stays for good, to be compared with later runs."""
        e = self.rid(ev)
        try:
            from . import timing_report as TR

            self.whole()
            q = self.state.setdefault("timing", {}).pop(e, {})
            self.save()
            if got is None:
                return
            p = self.root / "timing" / f"{e}.json"
            if p.exists():                            # the entry was run before: that one's numbers stay, under the time it was finished
                old = (read_json(p) or {}).get("finished_at") or datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")
                p.replace(p.with_name(f"{e}.{re.sub('[^0-9T]', '', old[:19])}.json"))
            write_json(p, {"entry": e, "event": ev["event"], "begun_at": self.state["begun"].get(e), "finished_at": now(),
                           "summary": got, "queue": q})
            self.log(f"{e}: where the time went\n" + TR.table({**got, "queue": q}))
        except Exception as x:                        # noqa: BLE001
            self.log(f"{e}: times not kept: {type(x).__name__}: {x}")

    def matches(self, ev: dict) -> list[str]:
        from .batch import match_order_key

        ms = ev.get("matches") or (read_json(self.root / "lists" / f"{ev['event']}.json") or [])
        return sorted(ms, key=match_order_key)

    def status_of(self, m: str) -> dict:
        return (read_json(self.out / m / "status.json") or {}).get("stages") or {}

    def ok(self, m: str, *stages: str) -> bool:
        S = self.status_of(m)
        return all((S.get(s) or {}).get("status") in DONE for s in stages)

    def left_out(self, m: str) -> bool:
        return m in self.state["left_out"]

    def leave_out(self, m: str, why: str) -> None:
        self.state["left_out"][m] = why
        self.save()
        self.log(f"{m}: left out: {why}")

    def failed(self, m: str, phase: str, why: str) -> None:
        t = self.state["tries"]
        t[f"{m}|{phase}"] = n = t.get(f"{m}|{phase}", 0) + 1
        self.log(f"{m}: {phase} failed ({n} of {self.cfg['max_tries']}): {why}")
        if n >= self.cfg["max_tries"]:
            self.leave_out(m, f"{phase}: {why}")
        else:
            self.save()

    @staticmethod
    def rid(ev: dict) -> str:
        """The name an entry goes by: its "run", else the event key."""
        return ev.get("run") or ev["event"]

    def staged_dir(self, m: str, ev: dict | None = None) -> Path:
        ev = ev or self.ev
        return self.root / "staged" / (self.rid(ev) if ev else m.split("_", 1)[0]) / m

    def staged(self, m: str, ev: dict | None = None) -> bool:
        if "export" not in FINAL_STAGES:              # a season whose runs end with the tracks (docs/seasons.md): nothing for the site
            return self.ok(m, *FINAL_STAGES)
        d = self.staged_dir(m, ev)
        return (d / "meta.json").exists() and (d / "frames.json").exists()

    # ----------------------------------------------------------------- giving way
    def blocked(self) -> tuple[str, str] | None:
        """(kind, text) of the first reason not to run right now."""
        p = self.root / "PAUSE"
        if p.exists():
            try:
                why = p.read_text().strip()[:200]
            except OSError:
                why = ""
            return "pause", "PAUSE file" + (f": {why}" if why else "")
        g = game_running(self.cfg["game_pattern"])
        if g:
            return "game", "a game is running"
        o = self.lock.foreign()
        if o is not None:
            return "lock", f"GPU lock held by: {o[:120]}"
        return None

    def blocked_between(self) -> tuple[str, str] | None:
        """Also what only matters before a step starts."""
        b = self.blocked()
        if b:
            return b
        f = free_gb(self.root)
        if f < self.cfg["min_free_gb"]:
            return "disk", f"{f:.1f} GB free, needs {self.cfg['min_free_gb']:g}"
        np_ = self.cfg.get("need_path")
        if np_ and not path_there(np_):
            return "nas", f"not reachable: {np_}"
        w = self.strained()
        return ("load", w) if w else None

    def strained(self, resting: bool = False) -> str | None:
        """Why CPU steps have to stand still: the whole PC's load, too little memory left, a hot processor. resting: they do already, and
        go on only when there is some room again."""
        c, load, mem, temp = self.cfg, os.getloadavg()[0], mem_available_gb(), cpu_temp_c()
        if load > (c["load_resume"] if resting else c["load_max"]):
            return f"load {load:.1f}"
        if mem < c["min_mem_gb"] + (0.5 if resting else 0):
            return f"only {mem:.1f} GB of memory available"
        if temp > c["max_temp_c"] - (5 if resting else 0):
            return f"processor at {temp:.0f} C"
        return None

    def wait_clear(self) -> None:
        said, said_at = None, 0.0
        since, kind = time.time(), None               # for spent()
        while True:
            self.check_stop()
            b = self.blocked_between()
            if (b and b[0]) != kind:
                if kind:
                    self.spent(f"paused: {kind}", time.time() - since)
                since, kind = time.time(), b and b[0]
            if b is None:
                if said:
                    self.log(f"resumed (was: {said})")
                self.save(running=True, paused_why=None)
                return
            self.beside_end(b[1])
            self.pack_end(b[1])
            self.bars_end(b[1])
            if b[0] != (said or "").split(":")[0]:
                said, said_at = f"{b[0]}: {b[1]}", 0.0
                self.log(f"paused, {said}")
            if self.state.get("paused_why") != b[1] and time.time() - said_at > 20 or not said_at:
                said_at = time.time()
                self.save(running=False, paused_why=b[1])
            end = time.time() + (POLL_S if b[0] != "disk" else 30)
            while time.time() < end:                  # a free lock is seen at once: other jobs want it too
                time.sleep(0.1)
                if b[0] == "lock" and self.lock.owner() is None:
                    break

    def check_stop(self) -> None:
        if self.fault:
            raise Halt(self.fault)
        if self.stopping:
            raise Stop

    def sleep(self, s: float) -> None:
        end = time.time() + s
        while time.time() < end:
            self.check_stop()
            if (self.two or self.bars or self.packing) and (b := self.blocked()):      # what goes on beside a pause gives way as beside a step
                self.beside_end(b[1])
                self.pack_end(b[1])
                self.bars_end(b[1])
            elif self.two is not None:
                self.beside_poll()
            time.sleep(min(POLL_S, max(0.0, end - time.time())))

    # ----------------------------------------------------------------- a step cut off from outside
    def open_step(self, name: str, ms: list[str]) -> None:
        """Written before a step: what each of its matches had finished. close_step after it (and after a disk sync)."""
        p = self.root / "logs" / "steps.log"
        self.save(open_step={"name": name, "boot": boot_id(), "log_at": p.stat().st_size if p.exists() else 0,
                             "done": {m: [s for s, r in self.status_of(m).items() if r.get("status") in DONE]
                                      for m in ms}})

    def done_of(self, ms) -> dict:
        return {m: [s for s, r in self.status_of(m).items() if r.get("status") in DONE] for m in ms}

    def close_step(self) -> None:
        beside = {k: {**b, "done": self.done_of(b["done"])} for k in ("open_beside", "open_bars") if (b := self.state.get(k))}
        self.clocked("writing to the disk", os.sync)  # outputs on disk before anything counts them as finished
        self.save(open_step=None, **beside)           # that holds for what the processes beside the step have finished too: a reboot takes none of it back

    def recover(self) -> None:
        """At start: the daemon was killed in the middle of a step. After a kill the files are as the step left them, so
        what it had recorded counts. After a reboot (power cut) a file can be missing although its stage was recorded:
        that step's stages are done again."""
        for b in (self.state.get("open_beside"), self.state.get("open_bars")):
            if b and b["boot"] != boot_id():          # a process beside the steps, cut off by a reboot: as below
                for m, had in b["done"].items():
                    st = read_json(self.out / m / "status.json")
                    if st is not None:
                        self.undo(st, had)
                        write_json(self.out / m / "status.json", st)
        self.save(open_beside=None, open_bars=None)
        o = self.state.get("open_step")
        if not o:
            return
        same = o["boot"] == boot_id()
        self.log(f"{o['name']}: was cut off" + ("" if same else " by a reboot, its stages are done again"))
        if same and o["name"].startswith("views"):
            self.credit_views(list(o["done"]), self.step_text(o["log_at"]))
        for m, had in ({} if same else o["done"]).items():
            p = self.out / m / "status.json"
            st = read_json(p)
            if st is None:                            # the record itself is gone: from the start for this match
                shutil.rmtree(self.out / m, ignore_errors=True)
                self.state["views_done"].pop(m, None)
                continue
            self.undo(st, had)
            write_json(p, st)
        self.save(open_step=None)

    @staticmethod
    def undo(st: dict, had: list) -> None:
        """Only these stages of a status.json count; the time the others took stays noted. They stay in it as interrupted: the batch takes the files of a stage
        without a record for finished ones, and a power cut can leave half a file."""
        TM.records(st)
        for s in [s for s in st["stages"] if s not in had]:
            st["stages"][s] = {"status": "interrupted", "at": now(), "note": "cut off by a reboot"}

    def step_text(self, at: int) -> str:
        with open(self.root / "logs" / "steps.log", "rb") as fh:
            fh.seek(at)
            return fh.read().decode(errors="replace")

    def credit_views(self, ms: list[str], text: str) -> None:
        """The view pass prints a line per match after that match's files are written."""
        for m in ms:
            if re.search(rf"^{re.escape(m)}: alliance views \{{", text, re.M):
                if (self.out / m / "view_cameras.json").exists():
                    self.state["views_done"][m] = "ok"
            elif re.search(rf"^{re.escape(m)}: (no alliance views|this broadcast layout has no)", text, re.M):
                self.state["views_done"][m] = "layout has none"

    # ----------------------------------------------------------------- one step
    def env(self, gpu: bool, extra: dict | None = None) -> dict:
        e = {k: v for k, v in os.environ.items() if not k.startswith("FRC_")
             and k not in ("CUDA_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES")}
        e.update({k: str(v) for k, v in self.cfg["env"].items()}, FRC_SEASON=str(YEAR))      # the steps work on this process's season
        t = self.root / "tmp"
        for d in (t, t / "mpl", t / "yolo", self.out, self.work, self.dash):
            d.mkdir(parents=True, exist_ok=True)
        e.update(FRC_OUT_DIR=str(self.out), FRC_WORK_DIR=str(self.work), FRC_DASH_DIR=str(self.dash),
                 FRC_MATCHER_LIBRARY=str(self.work / "library_match"), TMPDIR=str(t), MPLCONFIGDIR=str(t / "mpl"),
                 YOLO_CONFIG_DIR=str(t / "yolo"), PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1")
        e.update({k: str(v) for k, v in (self.ev.get("env") or {}).items()})
        e.setdefault("FRC_DETECT_LAYOUT_WEIGHTS", "require")      # a missing file is an error, never another detector
        if gpu:
            e["FRC_DETECT_DEVICE"] = "cuda:0"     # unset means CPU for the view pass on a PC (headings.default_device)
        else:
            e.update(CUDA_VISIBLE_DEVICES="", HIP_VISIBLE_DEVICES="")
        e.update(extra or {})
        return e

    def kill_child(self) -> None:
        """End the running step: SIGTERM to its group, SIGKILL to whatever is left after GRACE_S."""
        if self.child is not None:
            self.end_group(self.child)
        self.child = None

    def end_group(self, c: subprocess.Popen) -> None:
        for sig in (signal.SIGCONT, signal.SIGTERM):
            self._killpg(c.pid, sig)
        end = time.time() + GRACE_S
        while time.time() < end and self._group_alive(c):
            time.sleep(0.1)
        self._killpg(c.pid, signal.SIGKILL)
        c.wait()
        while self._group_alive(c):
            time.sleep(0.1)

    @staticmethod
    def _killpg(pid: int, sig: int) -> None:
        try:
            os.killpg(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    @staticmethod
    def _group_alive(c: subprocess.Popen) -> bool:
        c.poll()                                      # reap the leader, else its group never goes away
        try:
            os.killpg(c.pid, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False

    def step(self, name: str, args: list[str], gpu: bool, timeout: float, extra: dict | None = None, held: bool = False,
             busy: bool = False) -> tuple[int, str]:
        """Run one child to its end: (return code, what it printed). Raises Yield when it had to give way, Stop when
        the daemon ends. A step over its time limit is ended and returns code 124. held: a CPU step inside a GPU hold, whose
        limit counts frozen time too and ends in TimeUp like a GPU step's. busy: a GPU step with CPU work in it; a strained PC
        ends it (a process that uses the GPU is not frozen) and it is tried again when there is room."""
        self.check_stop()
        path = self.root / "logs" / "steps.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(path, "ab")
        fh.write(f"\n===== {now()} {name}: {' '.join(args)}\n".encode())
        fh.flush()
        start_at = path.stat().st_size
        t0 = time.time()
        self.save(step=name, step_started=now())
        nice = ["nice", "-n", str(int(self.cfg["nice"]))]
        self.child = subprocess.Popen(nice + args, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      env=self.env(gpu, extra), cwd=self.root, start_new_session=True)
        frozen, frozen_s, why, code, hot = None, 0.0, None, None, 0
        try:
            while True:
                try:
                    code = self.child.wait(POLL_S if self.two is None else POLL_S / 3)
                    break
                except subprocess.TimeoutExpired:
                    pass
                self.check_stop()
                why = self.blocked()
                if why:
                    self.beside_end(why[1], quick=True)
                    self.pack_end(why[1])
                    self.bars_end(why[1])
                    self.kill_child()
                    break
                self.beside_poll()
                self.pack_poll()
                self.bars_poll()
                hot = hot + 1 if busy and self.two is None and self.strained() else 0
                if hot > 5:                           # about ten seconds in a row
                    why = ("strain", self.strained() or "strain")
                    self.kill_child()
                    break
                w = None if gpu else self.strained(resting=frozen is not None)
                if w and frozen is None:
                    self._killpg(self.child.pid, signal.SIGSTOP)
                    frozen = time.time()
                    self.log(f"{name}: standing still, {w}")
                    self.save(running=False, paused_why=w)
                elif frozen is not None and not w:
                    self._killpg(self.child.pid, signal.SIGCONT)
                    frozen_s, frozen = frozen_s + time.time() - frozen, None
                    self.log(f"{name}: goes on after {frozen_s:.0f} s")
                    self.save(running=True, paused_why=None)
                if frozen is not None and time.time() - frozen > 900:      # its own memory may be the trouble: give it back
                    why = ("strain", f"stood still for 15 minutes: {w}")
                    self.kill_child()
                    break
                if (held or frozen is None) and time.time() - t0 - (0 if held else frozen_s) > timeout:
                    self.log(f"{name}: over its time limit of {timeout:.0f} s, ended")
                    self.kill_child()
                    code = 124
                    break
        finally:
            if self.child is not None:
                self.kill_child()                     # also sweeps workers a dead parent left behind
            fh.close()
            s = self.state["seconds"]
            k = "gpu" if gpu else "cpu"
            s[k] = round(s.get(k, 0) + time.time() - t0 - frozen_s, 1)
            self.spent("step: " + re.sub(r" \S+\.\.\d+$|(?<=pack) .*", "", name), time.time() - t0 - frozen_s)
            if frozen_s:
                self.spent("standing still, the PC strained", frozen_s)
            self.save(step=None)
        if code not in (0, 124, None):
            time.sleep(0.3)                           # systemd stops the child together with the daemon: that is no
            self.check_stop()                         # failure of its matches
        with open(path, "rb") as f2:
            f2.seek(start_at)
            text = f2.read().decode(errors="replace")
        if gpu:
            self.check_gpu(t0, text)
        if why:
            self.state["yields"] = (self.state["yields"] + [{"at": now(), "step": name, "why": why[1],
                                                             "after_s": round(time.time() - t0, 1)}])[-200:]
            self.save()
            self.log(f"{name}: stopped to give way ({why[1]})")
            raise Yield(why[1])
        if (gpu or held) and code == 124:
            e = TimeUp("the hold's time is up")
            e.whole = timeout > 0.8 * self.cfg["hold_max_s"]
            raise e
        return code, text

    def check_gpu(self, since: float, text: str) -> None:
        bad = GPU_LOG_RE.search(text)
        why = f"step log: {bad.group(0)}" if bad else None
        if self.cfg["kernel_log"]:
            r = subprocess.run(["journalctl", "-k", "--no-pager", "-o", "cat", "--since", f"@{int(since) - 1}"],
                               capture_output=True, text=True)
            hit = next((ln for ln in r.stdout.splitlines() if GPU_KERNEL_RE.search(ln)), None)
            why = f"kernel: {hit[:200]}" if hit else why
        if why:
            raise Halt(why)

    def records(self, ms: list[str], stages) -> dict:
        return {(m, s): self.status_of(m).get(s) or {} for m in ms for s in stages}

    def check_records(self, was: dict) -> None:
        """The same for what a batch step wrote since records() gave `was`: a stage's error goes into the match's record, not into the step's output, and the driver's log does not
        have every fault. A GPU process that died is no proof of one (memory): that stays a failed try."""
        for (m, s), old in was.items():
            r = self.status_of(m).get(s) or {}
            hit = GPU_LOG_RE.search(str(r.get("error"))) if r != old and r.get("status") == "failed" else None
            if hit and not hit[0].lower().startswith("the gpu process"):
                raise Halt(f"{m}, {s}: {hit[0]}")

    # ----------------------------------------------------------------- a second process beside the names
    def as_entry(self, ev: dict, fn):
        """fn() as if ev were the entry being run (its settings, its folders in staged/)."""
        was, self.ev = self.ev, ev
        try:
            return fn()
        finally:
            self.ev = was

    def beside_next(self) -> tuple[dict, list[str], str] | None:
        """(entry, matches, stage) for the second process: detections first, which share the card best with the names; with nothing left to detect, the reading."""
        if (d := self.beside_detect()) or not self.cfg["beside_read"]:
            return d
        # the bumper numbers of the next group ("beside_read": when N matches or more behind the group being named are detected but not read). The reading takes
        # nothing but the detections; matcher, names and tracks are left for their turn. With alliance views it needs a tracker pass in the middle: "one_camera" only.
        if not self.ev.get("one_camera") or not self.naming:
            return None
        ms = self.matches(self.ev)
        ms = [m for m in ms[max((ms.index(m) for m in self.naming if m in ms), default=-1) + 1:]
              if self.ok(m, "detect") and not self.ok(m, "identify") and m not in self.two_tried and not self.left_out(m) and not self.staged(m)]
        return (self.ev, ms[:self.cfg["beside_group"]], "identify") if len(ms) >= self.cfg["beside_read"] else None

    def beside_detect(self) -> tuple[dict, list[str], str] | None:
        """detect_next(), held while its crops would be more than "crops_max": without kept crops the names take longer than a detector that waits costs."""
        d = self.detect_next()
        return None if d and self.crops_env(len(d[1])) else d

    def detect_next(self) -> tuple[dict, list[str], str] | None:
        """(entry, matches, "detect"): the rest of the entry being run when it goes group by group ("one_camera"), else the
        first entry behind it that may start and whose camera fits are looked at. None: nothing to do."""
        def todo(ev):
            return self.as_entry(ev, lambda: [m for m in self.matches(ev) if m not in self.two_tried and not self.left_out(m) and not self.staged(m)
                                              and (self.out / m / "match.json").exists() and self.ok(m, "calibration") and not self.ok(m, "detect")])

        n = self.cfg["beside_group"]
        if self.ev.get("one_camera") and (ms := todo(self.ev)):
            return self.ev, ms[:n], "detect"
        names = [self.rid(e) for e in self.cfg["events"]]
        for e in self.cfg["events"][names.index(self.rid(self.ev)) + 1:] if self.rid(self.ev) in names else []:
            if self.rid(e) in self.state["events_done"]:
                continue
            if self.gate(e) or self.fits_open(e) or self.side_open(e) or e["event"] == self.ev["event"] or free_gb(self.root) < self.cfg["min_free_gb"] + 3.0:
                return None                           # never past an entry that has to wait: the order of the list stays
            if self.rid(e) not in self.state["begun"]:
                self.as_entry(e, lambda: (self.begin(e), self.seed(e)))
            if ms := todo(e):
                return e, ms[:n], "detect"
        return None

    def beside_poll(self) -> None:
        """Called every second or so while a group is named. Four stops for memory within an hour: none is started until the first of them is an hour old."""
        self.two_short = [t for t in self.two_short if time.time() - t < 3600]
        if self.two is None:
            if (self.two_on and self.cfg["beside"] and time.time() > self.two_wait and len(self.two_short) < 4
                    and mem_available_gb() * 1024 > self.cfg["beside_start_mb"]):
                self.beside_start()
            return
        if self.two["p"].poll() is not None:
            return self.beside_done()
        mb = mem_available_gb() * 1024
        if mb < self.cfg["beside_min_mb"]:
            self.two_short.append(time.time())
            self.two_wait = time.time() + 240
            self.beside_end(f"{mb:.0f} MB of memory available")
        elif (c := card_temp_c()) > self.cfg["beside_max_card_c"]:
            self.two_wait = time.time() + 300
            self.beside_end(f"the card at {c:.0f} C")

    def beside_start(self) -> None:
        nxt = self.beside_next()
        if nxt is None:
            self.two_wait = time.time() + 60
            return
        ev, ms, kind = nxt
        self.as_entry(ev, self.same_detector)
        path = self.root / "logs" / "steps_beside.log"
        fh = open(path, "ab")
        fh.write(f"\n===== {now()} {kind} beside {ms[0]}..{len(ms)}\n".encode())
        fh.flush()
        extra = {"FRC_IDENTITY_END_PRETRACK": "always"} if kind == "identify" else {"FRC_ONE_PASS": "1" if self.cfg["one_pass"] else "0", **self.crops_env(len(ms))}     # the reader's settings as in both()
        env, mode = self.as_entry(ev, lambda: self.env(True, extra)), ["--identity-mode", "reader"] if kind == "identify" else []
        self.save(open_beside={"boot": boot_id(), "done": {m: [s for s, r in self.status_of(m).items() if r.get("status") in DONE] for m in ms}})
        was = self.records(ms, (kind,))
        p = subprocess.Popen(["nice", "-n", str(int(self.cfg["beside_nice"])), *self.batch("run", "--identity", *mode, "--until", kind, "--workers", "1", "--detect-device", "cuda:0", "--matches", *ms)],
                             stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, cwd=self.root, start_new_session=True)
        self.two = {"p": p, "ev": ev, "ms": ms, "kind": kind, "was": was, "at": path.stat().st_size, "t0": time.time(), "fh": fh}
        self.log(f"beside: {'read' if kind == 'identify' else kind} {ms[0]}..{len(ms)}")

    def beside_done(self) -> None:
        """It has ended by itself: what it finished counts, the rest is left to the usual detect step."""
        t, self.two = self.two, None
        t["fh"].close()
        os.sync()
        self.save(open_beside=None)
        with open(self.root / "logs" / "steps_beside.log", "rb") as fh:
            fh.seek(t["at"])
            text = fh.read().decode(errors="replace")
        self.check_gpu(t["t0"], text)
        self.check_records(t["was"])
        self.fallback_check(text)
        good = [m for m in t["ms"] if self.ok(m, t["kind"])]
        self.two_tried |= set(t["ms"]) - set(good)
        s = self.state["seconds"]
        s["beside"] = round(s.get("beside", 0) + time.time() - t["t0"], 1)
        self.spent(f"beside: {t['kind']}", time.time() - t["t0"], self.rid(t["ev"]))
        self.save()
        self.log(f"beside: {len(good)} of {len(t['ms'])} {'read' if t['kind'] == 'identify' else 'detected'} in {time.time() - t['t0']:.0f} s")

    def beside_end(self, why: str, quick: bool = False) -> None:
        """Stop it: a stage that was cut off is not done, whatever files it left."""
        if self.two is None:
            return
        t, self.two = self.two, None
        with open(self.root / "logs" / "steps_beside.log", "rb") as fh:      # before it is stopped: what it says of being stopped is no fault
            fh.seek(t["at"])
            text = fh.read().decode(errors="replace")
        self.end_group(t["p"])
        self.spent(f"beside: {t['kind']}, stopped", time.time() - t["t0"], self.rid(t["ev"]))
        t["fh"].close()
        os.sync()
        self.save(open_beside=None)
        self.log(f"beside: stopped after {time.time() - t['t0']:.0f} s, {sum(self.ok(m, t['kind']) for m in t['ms'])} of {len(t['ms'])} {'read' if t['kind'] == 'identify' else 'detected'} ({why})")
        try:
            self.check_gpu(t["t0"], text)
        except Halt as e:                             # not raised here: this is called while other things are being stopped
            self.fault = str(e)

    def beside_wait(self, ms: list[str]) -> None:
        """Let it finish the matches that are needed now: two processes never work on the same match."""
        if self.two is not None and self.two["kind"] == "identify" and set(ms) & set(self.two["ms"]):
            return self.beside_end("their turn has come")                 # what is read stays; the names step reads the rest
        while self.two is not None and set(ms) & set(self.two["ms"]):
            self.check_stop()
            b = self.blocked()
            if b:
                self.beside_end(b[1])
                raise Yield(b[1])
            if not [m for m in ms if m in self.two["ms"] and not self.ok(m, "detect")]:
                return                                # it is busy with later ones
            self.save(step="the detector finishes beside")
            self.clocked("waiting for the detector beside", lambda: time.sleep(POLL_S / 3))
            self.beside_poll()

    def tune(self) -> None:
        """<root>/tune.json: settings changed between two groups, without a restart (workers, threads_per_worker, beside, ...; "env" is merged). A queue that
        starts again reads queue.json afresh, so it takes an unchanged tune.json too."""
        t = read_json(self.root / "tune.json")
        if not isinstance(t, dict) or t == self.tuned:
            return
        env = {**self.cfg["env"], **(t.get("env") or {})}
        self.cfg.update({k: v for k, v in t.items() if k in DEFAULTS and k not in ("events", "env", "python", "lock")}, env=env)
        self.tuned = t
        self.save(tuned=t)
        self.log(f"tune.json: {json.dumps(t)}")

    # ----------------------------------------------------------------- GPU holds
    def hold(self, fn) -> None:
        """fn(seconds_left) under the GPU lock; the lock is ours on entry and gone on every way out."""
        while True:
            wait = self.cfg["gpu_pause_s"] - (time.time() - self.last_give)
            if wait > 0:
                self.save(step=f"pause between GPU holds ({wait:.0f} s)")
                self.clocked("pause between GPU holds", lambda: self.sleep(wait))
            self.wait_clear()
            if self.lock.take():
                break
            time.sleep(POLL_S)
        end = time.time() + self.cfg["hold_max_s"]
        self.log("GPU lock taken")
        try:
            fn(lambda: end - time.time())
        finally:
            if self.child is not None:
                self.kill_child()
            self.lock.give()
            self.last_give = time.time()              # a second process stays on the card for the pause; wait_clear() ends it when something else wants the card
            self.log(f"GPU lock released after {time.time() - end + self.cfg['hold_max_s']:.0f} s")

    def batch(self, *args: str) -> list[str]:
        return [self.cfg["python"], "-m", "frc_vision_scout.batch", *args]

    def fallback_check(self, text: str) -> None:
        if NO_MATCHER_RE.search(text):
            raise RuntimeError("the batch says the matcher cannot run; matches would be named by the reader alone")
        g = NO_WEIGHTS_RE.search(text)
        if g:
            raise RuntimeError(f"{g[0]}: put the file into the models folder")

    # ----------------------------------------------------------------- phases
    def seed(self, ev: dict) -> None:
        """Existing inputs copied in, with a status.json that holds only their stages, so everything after detect runs.
        "seed_until": "calibration" takes everything but the detections (a new event whose camera fits were made and
        looked at beforehand); fresh() then detects. "seed_until": "cameras" takes no result of an earlier run at all: only the match
        entry, the camera fit with its landmarks and what was entered by hand; fresh() then reads the score bar too."""
        src = ev.get("seed_from")
        if not src:
            return
        until = ev.get("seed_until", "detect")
        whole, cameras = until == "detect", until == "cameras"
        files = ["match.json", "calibration.json"] if cameras else [f for f in SEED_FILES if whole or f != "detections.csv"]
        extra = [f for f in SEED_OPTIONAL if whole or f != "calibration_robot_check.json"]
        stages = ["calibration"] if cameras else [x for x in SEED_STAGES if whole or x != "detect"]
        for m in self.matches(ev):
            if self.left_out(m) or self.staged(m):
                continue
            if (self.out / m / "status.json").exists():
                if read_json(self.out / m / "status.json"):
                    continue
                self.log(f"{m}: status.json cannot be read (power cut?), starting it again")
                shutil.rmtree(self.out / m)
                self.state["views_done"].pop(m, None)
            self.check_stop()
            s = Path(src) / m
            missing = [f for f in files if not (s / f).exists()]
            st = read_json(s / "status.json")
            if missing or not st:
                if ev.get("seed_only", True):
                    self.leave_out(m, f"no inputs in {src}: {', '.join(missing) or 'status.json'}")
                continue
            d = self.out / m
            d.mkdir(parents=True, exist_ok=True)
            for f in files + extra:
                if (s / f).exists():
                    copy_atomic(s / f, d / f)
            keep = {k: st["stages"][k] for k in stages if k in st.get("stages", {})}
            info = {k: v for k, v in (st.get("info") or {}).items()
                    if k in ("calibration_measure", "video", "teams_schedule", "overlay", "calibration", "detect_band",
                             "detector", "detection", "calibration_robot_check")
                    and (not cameras or k in ("teams_schedule", "calibration"))}
            write_json(d / "status.json", {"match": m, "event_key": ev["event"], "stages": keep, "info": info,
                                           "seeded_from": str(s), "seeded_at": now()})   # last: marks the copy complete
        self.side_places(ev)

    def detected(self, ev: dict, only: list[str] | None = None) -> None:
        while True:
            try:
                self.beside_wait(only if only is not None else self.matches(ev))
                return self.fresh(ev, only)
            except Yield:
                self.wait_clear()

    def same_detector(self) -> None:
        """One event, one detector: the weights files an entry started with are the ones it ends with. A changed file pauses the
        queue, because its remaining matches would be made with another detector than the first ones."""
        now_ = {p.name: hashlib.md5(p.read_bytes()).hexdigest() for p in sorted((self.work / "models").glob("robot_pose*.pt"))
                if not re.search(r"_v\d+$", p.stem)}
        was = self.state["detector"].setdefault(self.rid(self.ev), now_)
        bad = [n for n in was if n in now_ and was[n] != now_[n]]
        if bad and not (self.root / "PAUSE").exists():
            (self.root / "PAUSE").write_text(f"{', '.join(bad)} changed in the middle of {self.rid(self.ev)}\n")
            self.log(f"{self.rid(self.ev)}: {', '.join(bad)} is not the file this event was started with, pausing")
        if bad:
            raise Yield("another detector")
        self.same_screen()

    def same_screen(self) -> None:
        """One event, one way of reading its screen: new code that takes the same match.json for another layout (other detector weights, scoring attempts counted
        or not) pauses the queue instead of making the rest of a running event differently. Compared with the names noted at the event's beginning and with the
        weights its matches were detected with."""
        from .layout import LAYOUT_WEIGHTS, composite_name, plain, spec_from

        was, bad = self.state["screens"].setdefault(self.rid(self.ev), {}), []
        own = str({**self.cfg["env"], **(self.ev.get("env") or {})}.get("FRC_DETECT_LAYOUT_WEIGHTS", "require")).strip().lower() not in ("0", "off", "false", "no")
        for m in self.matches(self.ev):
            b = (read_json(self.out / m / "match.json") or {}).get("broadcast")
            if not b or self.left_out(m):
                continue
            s = plain(spec_from(b))
            name = composite_name(s) or "none"
            now_, used = LAYOUT_WEIGHTS.get(name), Path((((read_json(self.out / m / "status.json") or {}).get("info") or {}).get("detector") or {}).get("weights") or "").name
            known = set(LAYOUT_WEIGHTS.values())
            if was.setdefault(json.dumps(s.as_dict(), sort_keys=True), name) != name or own and used and (used in known or now_ in known) and used != now_:
                bad.append(m)
        if bad:
            if not (self.root / "PAUSE").exists():
                (self.root / "PAUSE").write_text(f"{self.rid(self.ev)}: this code reads the screen of {bad[0]} and {len(bad) - 1} more in another way than the event was begun with\n")
                self.log(f"{self.rid(self.ev)}: this code reads the screen of {len(bad)} matches in another way than the event was begun with, pausing")
            raise Yield("another screen")

    def side_known(self, ev: dict, ms: list[str]) -> None:
        """The same question as side_open() for matches whose layout was only recognised here: the queue pauses instead of detecting them."""
        self.side_places(ev)
        if bad := self.side_open(ev, ms):
            if not (self.root / "PAUSE").exists():
                (self.root / "PAUSE").write_text(f"{self.rid(ev)}: {SIDE_ASK} ({', '.join(bad[:3])} ...)\n")
                self.log(f"{self.rid(ev)}: {SIDE_ASK} ({len(bad)} matches), pausing")
            raise Yield("side views not measured")

    def fresh(self, ev: dict, only: list[str] | None = None) -> None:
        """Matches without seeded inputs: the batch's own prepare, score bar, camera fit and detection. only: just these."""
        def todo(*st):
            return [m for m in (self.matches(ev) if only is None else only) if not self.left_out(m) and not (st and self.ok(m, *st))]

        want = ev.get("matches")
        if want == []:
            return
        if not self.matches(ev) or [m for m in todo() if not (self.out / m / "match.json").exists()]:
            self.wait_clear()
            code, _ = self.step("prepare", self.batch("prepare", ev["event"], *(["--matches", *want] if want else [])),
                      False, self.cfg["step_timeout_s"])
            if code:                                  # the NAS or its list of videos: no match may be left out for that, nor the event end without its matches
                raise RuntimeError(f"{self.rid(ev)}: the matches could not be prepared (exit {code}, logs/steps.log)")
            if not want:
                found = sorted(p.parent.name for p in self.out.glob(f"{ev['event']}_*/match.json"))
                if not found:
                    raise RuntimeError(f"{self.rid(ev)}: no video of this event in the NAS list (manifest_all.csv)")
                write_json(self.root / "lists" / f"{ev['event']}.json", found)
            for m in todo():
                if not (self.out / m / "match.json").exists():
                    self.leave_out(m, "no video on the NAS")
        def detect(once=False):                       # every match whose score bar and camera fit are there
            while [m for m in todo("detect") if self.ok(m, "overlay", "calibration")]:
                self.same_detector()
                ms = [m for m in todo("detect") if self.ok(m, "overlay", "calibration")][:self.cfg["detect_group"]]
                self.side_known(ev, ms)
                self.gpu_batch("detect", ms, ["--until", "detect"], {"FRC_ONE_PASS": "1" if self.cfg["one_pass"] else "0", **self.crops_env(len(ms))}, ("detect",))
                if once:
                    break

        fits = lambda ms: all((self.out / m / "calibration.json").exists() for m in ms)      # noqa: E731
        ready = lambda: [m for m in todo("detect") if self.ok(m, "overlay", "calibration")]      # noqa: E731
        while self.cfg["bars_beside"] and (ms := todo("overlay", "calibration")) and fits(ms):
            # the bars are read beside the card's work, and each detection run takes all that are ready when it starts: loading the detector costs about ten seconds a run
            self.wait_clear()
            self.bars_start(ms)
            if ready():
                detect(once=True)
            else:
                self.clocked("waiting for the score bars", lambda: self.sleep(POLL_S))
                self.bars_poll()
        detect()
        while todo("overlay", "calibration"):
            ms = todo("overlay", "calibration")
            fitted = all((self.out / m / "calibration.json").exists() for m in ms)
            if fitted:                                # score bars only, no match waits for another's fit: the card gets work after each group
                ms = ms[:self.cfg["bars_group"]]
            self.wait_clear()
            try:
                self.step("score bar and camera fit", self.batch(
                    "run", "--identity", "--until", "calibration", *self.cpu_args(), "--matches", *ms),
                    False, self.cfg["step_timeout_s"])
            except Yield:
                continue
            self.no_bar([m for m in ms if not self.ok(m, "overlay", "calibration")])
            if fitted:
                detect()
        detect()
        for m in todo():                              # nothing after detect would run for these
            if (read_json(self.out / m / "status.json") or {}).get("verdict") == "needs_calibration":
                self.leave_out(m, "the camera fit puts robots where robots cannot be (robots check)")

    def cpu_args(self) -> list[str]:
        return ["--workers", str(self.cfg["workers"]), "--threads-per-worker", str(self.cfg["threads_per_worker"])]

    def gpu_batch(self, name: str, ms: list[str], args: list[str], extra: dict, stages: tuple) -> None:
        """One batch call in a hold of its own (yields and failures recorded per match)."""
        def go(left):
            self._gpu_batch(name, ms, args, extra, stages, left)
        try:
            self.hold(go)
        except Yield:
            pass

    def _gpu_batch(self, name, ms, args, extra, stages, left, workers: int = 1) -> None:
        ms = [m for m in ms if not self.left_out(m) and not self.ok(m, *stages)]
        if not ms:
            return
        def done():
            return sum(self.ok(m, x) for m in ms for x in stages)

        before, was = done(), self.records(ms, stages)
        self.open_step(name, ms)
        try:
            _, text = self.step(f"{name} {ms[0]}..{len(ms)}", self.batch(
                "run", "--identity", *args, *(["--workers", "1"] if workers == 1 else self.cpu_args()), "--detect-device", "cuda:0",
                "--matches", *ms), True, left(), extra, busy=workers > 1)
        except TimeUp as e:
            if e.whole and done() == before:
                raise Halt(f"{name}: no stage finished in a whole GPU hold")
            raise
        finally:
            self.close_step()
        self.check_records(was)
        # the batch writes a stage's error into the match's own log and status, not into its output
        self.fallback_check("\n".join([text, *(str((self.status_of(m).get(s) or {}).get("error")) for m in ms for s in stages)]))
        for m in ms:
            if not self.ok(m, *stages):
                S = self.status_of(m)
                self.failed(m, name, "; ".join(f"{s} {(S.get(s) or {}).get('status')}: "
                                               f"{str((S.get(s) or {}).get('error'))[:160]}" for s in stages
                                               if (S.get(s) or {}).get("status") not in DONE))

    def views(self, ev: dict, only: list[str] | None = None) -> None:
        from . import stage_limit

        def todo():
            return [m for m in (self.matches(ev) if only is None else only) if not self.left_out(m) and m not in self.state["views_done"]]

        for m in todo():                              # done in the detector's pass
            r = (((self.status_of(m).get("detect") or {}).get("result") or {}).get("one_pass") or {}).get("views")
            if r == "layout has none" or r == "ok" and all((self.out / m / f).exists() for f in ("view_detections.csv", "view_cameras.json")):
                self.state["views_done"][m] = r

        def go(left):
            ms = todo()[:self.cfg["views_group"]]
            for m in ms:                              # what an interrupted pass left is not trusted
                for f in ("view_detections.csv", "view_cameras.json"):
                    (self.out / m / f).unlink(missing_ok=True)
            text, at = "", 0
            try:
                self.open_step(f"views {ms[0]}..{len(ms)}", ms)
                at = self.state["open_step"]["log_at"]
                self.step(f"views {ms[0]}..{len(ms)}", [
                    self.cfg["python"], "-m", "frc_vision_scout.views", "--match", ",".join(ms)], True, left())
            except TimeUp as e:
                self.credit_views(ms, self.step_text(at))
                if e.whole and not [m for m in ms if m in self.state["views_done"]]:
                    raise Halt("views: no match finished in a whole GPU hold")
                raise
            finally:
                text = self.step_text(at)
                self.credit_views(ms, text)
                self.close_step()
            self.fallback_check(text)
            left_ = [m for m in ms if m not in self.state["views_done"]]
            if left_ and stage_limit.ALARM_RE.search(text):      # the pass stopped itself at this match; the others had no turn
                self.failed(left_[0], "views", "stopped: over its time limit")
                return
            for m in left_:
                self.failed(m, "views", (text.strip().splitlines() or ["no output"])[-1][:200])

        while todo():
            try:
                self.same_detector()
                self.hold(go)
            except Yield:
                self.wait_clear()

    def reads(self, ms: list[str]) -> None:
        """identify, then track_noreads + match, for one group in one hold. The reader-mode call is the stage combined
        naming runs as well; on its own it does not wait for the matcher's schedule order."""
        def go(left):
            for m in ms:                              # a cut-off identify leaves its interim tracks, maybe half written,
                if not self.ok(m, "identify"):        # and the next one would use them instead of making its own
                    for f in ("tracks.csv", "tracks.csv.gz"):
                        (self.out / m / f).unlink(missing_ok=True)
            self._gpu_batch("identify", ms, ["--from", "identify", "--until", "identify"],
                            {"FRC_IDENTITY_MODE": "reader"}, ("identify",), left)
            for m in ms:
                r = ((self.status_of(m).get("identify") or {}).get("result") or {})
                if r and not str(r.get("device", "")).startswith("cuda"):
                    raise Halt(f"{m}: identify ran on {r.get('device')}, not on the GPU")
            if left() < self.cfg["hold_max_s"] / 3:
                return                                # the rest in the next hold
            self._gpu_batch("match", [m for m in ms if self.ok(m, "identify")], ["--until", "match"],
                            {"FRC_VIEWS_TRACKER": "0"}, ("track_noreads", "match"), left)
            # what an earlier hold had no time for comes first: the photo store is filled match by match, in order
            t = [m for m in self.matches(self.ev) if self.ok(m, "identify", "track_noreads", "match")
                 and not self.staged(m) and not self.left_out(m)]
            if t and self.crowded() and left() > self.cfg["hold_max_s"] / 4:
                self._final_step(t, left(), held=True)

        while [m for m in ms if not self.left_out(m) and not self.ok(m, "identify", "track_noreads", "match")]:
            try:
                self.hold(go)
            except Yield:
                continue

    def both(self, ms: list[str]) -> None:
        """reads() and final() in one: the batch overlaps them itself (the tracks, balls and export of one match while the reader is on
        the next). The matcher's own tracker pass comes first, without the alliance views, as in reads(). Same results as the two halves."""
        def todo():
            return [m for m in ms if not self.left_out(m) and not self.staged(m)]

        def go(left):
            for m in todo():
                if not self.ok(m, "identify"):
                    for f in ("tracks.csv", "tracks.csv.gz"):
                        (self.out / m / f).unlink(missing_ok=True)
            self._gpu_batch("match", todo(), ["--until", "match"], {"FRC_VIEWS_TRACKER": "0"}, ("track_noreads", "match"), left)
            if left() < self.cfg["hold_max_s"] / 5:
                return
            t = [m for m in todo() if self.ok(m, "track_noreads", "match")]
            # with alliance views: the reader ties their crops to a tracker pass on its own reads, never to the matcher's pass that lies
            # there (as reads() does by removing it); that pass runs on the CPU. Same exports as the two halves (2026onwel_qm5, qm20)
            own = {"FRC_IDENTITY_END_PRETRACK": "always", "FRC_BATCH_PRETRACK_CPU": "1"}
            try:
                self._gpu_batch("names and tracks", t, [], own if any((self.out / m / "view_cameras.json").exists() for m in t) else {}, ("identify", *FINAL_STAGES), left, workers=2)
            finally:
                if not self.stopping:
                    self.stage(t)
                for m in t:
                    r = ((self.status_of(m).get("identify") or {}).get("result") or {})
                    if r and not str(r.get("device", "")).startswith("cuda"):
                        raise Halt(f"{m}: identify ran on {r.get('device')}, not on the GPU")

        self.two_on, self.naming = True, list(ms)
        try:
            while todo():
                try:
                    self.hold(go)
                except Yield:
                    self.wait_clear()
        finally:
            self.two_on = False

    def crowded(self) -> bool:
        """Other jobs pass the lock on so fast that the CPU half, which gives way to it, was cut off twice in the last six hours:
        then it runs inside this queue's own holds."""
        y = [y for y in self.state["yields"] if y["step"].startswith("final") and y["why"].startswith("GPU lock")]
        return len(y) > 1 and (datetime.now().astimezone() - datetime.fromisoformat(y[-2]["at"])).total_seconds() < 6 * 3600

    def final(self, ms: list[str]) -> None:
        def todo():
            return [m for m in ms if not self.left_out(m) and not self.staged(m)]

        while todo():
            try:
                if self.crowded():
                    self.hold(lambda left: self._final_step(todo(), left(), held=True))
                else:
                    self.wait_clear()
                    self._final_step(todo(), self.cfg["step_timeout_s"])
            except Yield:
                continue

    def _final_step(self, t: list[str], timeout: float, held: bool = False) -> None:
        """The CPU stages of these matches, then into staged/. Raises Yield when cut off; what is complete is staged."""
        self.open_step("final", t)
        try:
            _, text = self.step(f"final {t[0]}..{len(t)}", self.batch(
                "run", "--identity", *self.cpu_args(), "--matches", *t), False, timeout, held=held)
        finally:
            if not self.stopping:
                self.close_step()
                self.stage(t)
        self.fallback_check(text)
        for m in t:
            if self.left_out(m) or self.staged(m):
                continue
            S = self.status_of(m)
            self.failed(m, "final", "; ".join(f"{s} {(S.get(s) or {}).get('status')}: "
                                              f"{str((S.get(s) or {}).get('error'))[:160]}" for s in FINAL_STAGES
                                              if (S.get(s) or {}).get("status") not in DONE) or "no export")

    def stage(self, ms: list[str]) -> None:
        """Complete matches into staged/: the folder appears whole or not at all."""
        for m in ms:
            src, dst = self.dash / m, self.staged_dir(m)
            if self.staged(m) or not self.ok(m, *FINAL_STAGES):
                continue
            if not all((src / f).exists() for f in ("meta.json", "frames.json")):
                self.export_again(m)
                continue
            if dst.exists():                          # half a folder: it would be in the way for ever
                aside = dst.with_name(f".{m}.incomplete-{int(time.time())}")
                os.replace(dst, aside)
                self.log(f"{m}: its folder in staged/ was not whole, put aside as {aside.name}")
            tmp = dst.with_name(f".{m}.tmp")
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            for f in ("meta.json", "frames.json"):
                copy_atomic(src / f, tmp / f)
            os.replace(tmp, dst)
            shutil.rmtree(src, ignore_errors=True)    # the export is in staged/ now
            self.say_times(m)
            # 5.5 MB picture of the matcher's tracker pre-pass; nothing reads it after the final track
            (self.work / m / "matcher" / "track_noreads" / "identity_sheet.png").unlink(missing_ok=True)
            gaps = self.long_gaps(dst)
            if gaps or m in self.state["looks"]:
                self.state["looks"] = {k: v for k, v in self.state["looks"].items() if k != m} | ({m: gaps} if gaps else {})
                self.save()
            self.log(f"{m}: done" + (f", LOOK: {gaps}" if gaps else ""))

    def export_again(self, m: str) -> None:
        """Every stage is recorded as finished and a file of the export is not there: made again, and counted as a failed try, so that the queue cannot go round for ever."""
        from .batch import folder_lock

        p = self.out / m / "status.json"
        with folder_lock(p.parent):
            st = read_json(p) or {"stages": {}}
            st["stages"]["export"] = {"status": "interrupted", "at": now(), "note": "a file of the export was missing"}
            write_json(p, st)
        self.failed(m, "export", "recorded as finished, but meta.json or frames.json is not there")

    def say_times(self, m: str) -> None:
        """One line on where the match's time went."""
        try:
            from . import timing_report as TR

            st = read_json(self.out / m / "status.json") or {}
            if (st.get("timing") or {}).get("setups"):
                self.log(f"{m}: {TR.line(st)}")
        except Exception as e:                        # noqa: BLE001 - numbers must not stop the queue
            self.log(f"{m}: times not summed up: {type(e).__name__}: {e}")

    @staticmethod
    def long_gaps(folder: Path) -> str:
        """The page's sentences on pieces of the match over GAP_LOOK_S that are missing from the recording (meta.json clock_gaps), or ""."""
        meta = read_json(folder / "meta.json")
        gaps = (meta.get("clock_gaps") if isinstance(meta, dict) else None) or []
        return " ".join(str(g.get("note") or f"{g['missing_s']} s missing") for g in gaps if g.get("missing_s", 0) > GAP_LOOK_S)

    def folders(self, ev: dict) -> list[str]:
        """The entry's own folders in out/ and work/: another entry may work on further matches of the event, or keep them."""
        return [str((b / m).relative_to(self.data)) for b in (self.out, self.work) for m in self.matches(ev) if (b / m).is_dir()]

    def pack(self, ev: dict) -> None:
        """A finished event's out/ and work/ folders into packs/<event>.tar.gz; the folders go only after tar has compared
        every file in the pack with the one on disk. staged/ and the photo library stay. cfg "pack_direct": written straight into
        packs_to (the NAS) and compared there, for a disk without room for a second copy; never over a pack that is there."""
        e = self.rid(ev)
        direct = bool(self.cfg.get("pack_direct") and self.cfg.get("packs_to"))
        home = Path(self.cfg["packs_to"]) if direct else self.root / "packs"
        p, tmp = home / f"{e}.tar.gz", home / f".{e}.tmp"
        p.parent.mkdir(parents=True, exist_ok=True)
        if direct and p.exists() and e not in self.state["packed"]:
            self.log(f"{e}: not packed, {p} is there already; the folders stay")
            return
        dirs = self.folders(ev)
        while dirs:
            self.wait_clear()
            try:
                if not (p.exists() and e in self.state["packed"]):
                    a, _ = self.step(f"pack {e}", ["tar", "-C", str(self.data), "-czf", str(tmp), *dirs], False, 3600)
                    b = a or self.step(f"check pack {e}", ["tar", "-C", str(self.data), "-dzf", str(tmp)], False, 3600)[0]
                    if b:
                        tmp.unlink(missing_ok=True)
                        self.log(f"{e}: pack failed ({a}, {b}); the folders stay")
                        return
                    os.replace(tmp, p)
                    self.state["packed"][e] = now()
                    if direct:
                        self.state["packs_sent"][e] = now()
                        self.log(f"{e}: pack written to {home} and compared")
                    self.save()
                if not ev.get("keep_folders"):
                    for d in dirs:
                        shutil.rmtree(self.data / d, ignore_errors=True)
                self.log(f"{e}: packed, {p.stat().st_size / 2 ** 30:.2f} GB")
                return
            except Yield:
                continue

    def bars_start(self, ms: list[str]) -> None:
        """Read the score bars of these matches in a process beside the steps, unless one runs or had to stop a minute ago."""
        if self.bars is not None or time.time() < self.bars_wait:
            return
        fh = open(self.root / "logs" / "steps_bars.log", "ab")
        fh.write(f"\n===== {now()} score bars beside {ms[0]}..{len(ms)}\n".encode())
        fh.flush()
        self.save(open_bars={"boot": boot_id(), "done": {m: [s for s, r in self.status_of(m).items() if r.get("status") in DONE] for m in ms}})
        p = subprocess.Popen(["nice", "-n", "12", *self.batch("run", "--identity", "--until", "calibration", *self.cpu_args(), "--matches", *ms)], stdout=fh, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=self.env(False), cwd=self.root, start_new_session=True)
        self.bars = {"p": p, "ms": list(ms), "t0": time.time(), "fh": fh}
        self.log(f"score bars beside: {ms[0]}..{len(ms)}")

    def bars_poll(self) -> None:
        """When it has ended by itself: what lacks its bar then has failed, or is left out with the reason the batch gives."""
        if self.bars is None:
            return
        if self.bars["p"].poll() is None:
            if (mb := mem_available_gb() * 1024) < self.cfg["beside_min_mb"]:
                self.bars_end(f"{mb:.0f} MB of memory available")
            return
        k, self.bars = self.bars, None
        k["fh"].close()
        os.sync()
        self.save(open_bars=None)
        self.no_bar([m for m in k["ms"] if not self.ok(m, "overlay", "calibration")])
        self.spent("beside: score bars", time.time() - k["t0"])
        self.log(f"score bars beside: {sum(self.ok(m, 'overlay', 'calibration') for m in k['ms'])} of {len(k['ms'])} read in {time.time() - k['t0']:.0f} s")

    def bars_end(self, why: str) -> None:
        """Stop it: the bars it was at are read again later."""
        if self.bars is None:
            return
        k, self.bars = self.bars, None
        self.end_group(k["p"])
        k["fh"].close()
        os.sync()
        self.save(open_bars=None)
        self.bars_wait = time.time() + 60
        self.spent("beside: score bars, stopped", time.time() - k["t0"])
        self.log(f"score bars beside: stopped, {why}")

    def no_bar(self, ms: list[str]) -> None:
        for m in ms:
            v = (read_json(self.out / m / "status.json") or {}).get("verdict")
            if v in ("layout_unsupported", "no_bar", "needs_calibration"):
                self.leave_out(m, v)
            else:
                self.failed(m, "calibration", str(v))

    def crops_env(self, n: int) -> dict:
        """For a group of n matches about to be detected: FRC_KEEP_CROPS=0 when their crops would be too many on the disk. The reader then takes them from the video, as without the switch."""
        if str(self.cfg["env"].get("FRC_KEEP_CROPS", "")).strip().lower() not in ("1", "true", "yes", "on"):
            return {}
        return {"FRC_KEEP_CROPS": "0"} if len(list(self.work.glob("*/identity/kept_crops.pkl"))) + n > self.cfg["crops_max"] else {}

    def pack_poll(self) -> None:
        """Called while other work runs: the packs of finished entries whose folders stay ("to_pack"), one at a time, at the lowest priority. Straight to packs_to with pack_direct, compared
        there, and only then under its own name. Until then the entry is not in "packed": nothing may change its folders (a second pass waits for it), or the comparison fails."""
        if self.packing is None:
            if not self.state["to_pack"] or time.time() < self.pack_wait:
                return
            e = self.state["to_pack"][0]
            direct = bool(self.cfg.get("pack_direct") and self.cfg.get("packs_to"))
            home = Path(self.cfg["packs_to"]) if direct else self.root / "packs"
            p, tmp = home / f"{e}.tar.gz", home / f".{e}.tmp"
            dirs = self.folders(next((x for x in self.cfg["events"] if self.rid(x) == e), {"event": e}))
            if p.exists() or not dirs:
                self.log(f"{e}: not packed, " + (f"{p} is there already" if p.exists() else "no folders") + "; the folders stay")
                return self.save(to_pack=self.state["to_pack"][1:])
            home.mkdir(parents=True, exist_ok=True)
            cmd = 'd=$1; t=$2; shift 2; tar -C "$d" -czf "$t" "$@" && tar -C "$d" -dzf "$t"'
            with open(self.root / "logs" / "pack.log", "ab") as fh:
                q = subprocess.Popen(["nice", "-n", "19", "sh", "-c", cmd, "sh", str(self.data), str(tmp), *dirs], stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     env=self.env(False), start_new_session=True)
            self.packing = {"p": q, "e": e, "to": p, "tmp": tmp, "direct": direct, "t0": time.time()}
            return self.log(f"{e}: pack begun beside the work")
        k = self.packing
        if (code := k["p"].poll()) is None:
            return
        self.packing = None
        if code:
            k["tmp"].unlink(missing_ok=True)
            self.log(f"{k['e']}: pack failed ({code}, logs/pack.log); the folders stay")
        else:
            os.replace(k["tmp"], k["to"])
            self.state["packed"][k["e"]] = now()
            if k["direct"]:
                self.state["packs_sent"][k["e"]] = now()
            self.spent("beside: pack", time.time() - k["t0"], k["e"])
            self.log(f"{k['e']}: pack written to {k['to'].parent} and compared, {time.time() - k['t0']:.0f} s beside the work")
        self.save(to_pack=[x for x in self.state["to_pack"] if x != k["e"]])

    def pack_end(self, why: str) -> None:
        """Stop the pack beside the work; it stays in "to_pack" and is begun anew."""
        if self.packing is None:
            return
        k, self.packing = self.packing, None
        self.end_group(k["p"])
        k["tmp"].unlink(missing_ok=True)
        self.pack_wait = time.time() + 60
        self.log(f"{k['e']}: pack stopped, {why}")

    def send_packs(self) -> None:
        """Copies of the packs in cfg packs_to (the NAS): a new file there is compared byte for byte before it gets its name.
        Never overwrites one. What fails is tried again after the next event and at the next start."""
        to = self.cfg.get("packs_to")
        for e in list(self.state["packed"]) if to else []:
            p, dst = self.root / "packs" / f"{e}.tar.gz", Path(to) / f"{e}.tar.gz"
            if e in self.state["packs_sent"] or not p.exists():
                continue
            self.wait_clear()
            tmp = f"{dst}.part"
            try:
                code, _ = self.step(f"copy pack {e}", ["sh", "-c", 'mkdir -p "$(dirname "$3")" && [ ! -e "$3" ] && '
                                                       'cp -- "$1" "$2" && cmp -- "$1" "$2" && mv -n -- "$2" "$3"',
                                                       "sh", str(p), tmp, str(dst)], False, 3600)
            except Yield:
                code = "gave way"
            if code == 0:
                self.state["packs_sent"][e] = now()
                self.save()
                self.log(f"{e}: pack copied and compared")
            else:
                self.log(f"{e}: pack not copied ({code}); tried again later")

    def page(self, stopped: str | None = None) -> None:
        """The owner's progress page (season_page.py). Nothing here may stop the queue."""
        try:
            from . import season_page as SP

            pg = read_json(self.root / "queue_page.json")
            if not pg or not pg.get("path"):
                return
            if stopped is None and (self.root / "PAUSE").exists():
                stopped = pg.get("paused")            # one sentence for as long as the PAUSE file is there, after a reboot too
            ev = [{"key": e["event"], "run": self.rid(e), "second": "run" in e, "total": len(ms),
                   "done": sum(self.staged(m, e) for m in ms),
                   "set_aside": [m for m in ms if self.left_out(m) and not self.staged(m, e)],
                   "finished": self.rid(e) in self.state["events_done"], "now": self.rid(e) == self.state.get("event"),
                   "cameras": bool(self.rid(e) not in self.state["events_done"] and self.fits_open(e))}
                  for e in self.cfg["events"] for ms in [self.matches(e)]]
            # events still to come after the running one; a second pass is a few matches, not an event's worth of work
            waiting = sum(not e["finished"] and not e["now"] and not e["second"] for e in ev)
            now_, later, moved = SP.lists(pg, {e["key"] for e in ev}, waiting, self.state.get("page_moved") or [])
            if moved != (self.state.get("page_moved") or []):
                self.save(page_moved=moved)
                self.log(f"progress page: to download now: {', '.join(d['key'] for d in now_)}")
            tmp = self.root / "QUEUE.md"
            tmp.write_text(SP.render(ev, pg, now_, later, stopped))
            why = SP.put(tmp, pg["path"])
            if why:
                self.log(f"progress page not written: {why}")
        except Exception as e:                        # noqa: BLE001
            self.log(f"progress page not written: {type(e).__name__}: {e}")

    def fits_open(self, ev: dict) -> list[str]:
        """Matches of a new venue ("seed_until": "calibration") whose camera fit is missing or not looked at yet. The batch
        itself would track on an unchecked fit and only mark the match for review."""
        if ev.get("seed_until") not in ("calibration", "cameras") or not ev.get("seed_from"):
            return []
        out = []
        for m in self.matches(ev):
            if self.left_out(m):
                continue
            d = Path(ev["seed_from"]).expanduser() / m
            c = read_json(d / "calibration_batch.json") or {}
            if not (d / "calibration.json").exists() or (c.get("needs_review") and not c.get("approved")):
                out.append(m)
        return out

    def side_open(self, ev: dict, only: list[str] | None = None) -> list[str]:
        """Matches still to be detected on Houston's screen of which nobody has said where the two side views' pictures have their centre. That row
        differs from event to event (840 to 1100), and the layout alone stands for Central Valley's (1002), so an event is not read with it unasked. One of:
        "side_place" in the entry or in the matches' match.json (layout.SidePlace, measured), or FRC_SIDE_VIEWS=off in the entry's "env"."""
        if str({**self.cfg["env"], **(ev.get("env") or {})}.get("FRC_SIDE_VIEWS", "")).strip().lower() in ("0", "off", "false", "no") or ev.get("side_place"):
            return []
        out = []
        for m in self.matches(ev) if only is None else only:
            here = self.out / m / "match.json"
            if self.left_out(m) or self.staged(m, ev) or self.ok(m, "detect"):
                continue
            if not here.exists():
                if not ev.get("seed_from") or ev.get("seed_until", "detect") == "detect":      # recognised later, or detected before
                    continue
                here = Path(ev["seed_from"]).expanduser() / m / "match.json"
            if usual_screen((read_json(here) or {}).get("broadcast")):
                out.append(m)
        return out

    def side_places(self, ev: dict) -> None:
        """The entry's "side_place" into the match.json of its matches on Houston's screen that have none, before they are detected."""
        for m in self.matches(ev) if ev.get("side_place") else []:
            p = self.out / m / "match.json"
            d = read_json(p) or {}
            if no_side_place(d.get("broadcast")) and not self.left_out(m) and not self.ok(m, "detect"):
                write_json(p, {**d, "broadcast": {**d["broadcast"], "side_place": ev["side_place"]}})

    def gate(self, ev: dict) -> str | None:
        """Why this entry may not start yet. "hold": "<file>" in the entry: it alone waits for that file in the queue's folder, the others
        go on. cfg "hold" keeps everything listed behind its "after" entry back until the "go" file
        exists or "hours" have passed since "after" finished, whichever comes first."""
        if ev.get("hold") and not (self.root / ev["hold"]).exists():
            return f"for the go-ahead (file {ev['hold']})"
        h = self.cfg.get("hold")
        if not h:
            return None
        ids = [self.rid(e) for e in self.cfg["events"]]
        if h["after"] not in ids or ids.index(self.rid(ev)) <= ids.index(h["after"]) or (self.root / h["go"]).exists():
            return None
        done = self.state["events_done"].get(h["after"])
        if done is None:
            return f"{h['after']} comes first"
        left = h["hours"] * 3600 - (datetime.now().astimezone() - datetime.fromisoformat(done["at"])).total_seconds()
        return f"for the go-ahead, or {left / 3600:.1f} h more" if left > 0 else None

    def ahead(self, ev: dict) -> bool:
        """What may be done for a held entry that has "ahead": true: copying its inputs, detection and the alliance-view pass. True when
        something was done. Not with little disk room: a full disk would stop the entry that is being run."""
        r = self.rid(ev)
        if not ev.get("ahead") or r in self.state["ahead_done"] or free_gb(self.root) < self.cfg["min_free_gb"] + ev.get("ahead_gb", 1.0):
            return False
        self.ev = ev
        self.log(f"{r}: detection and alliance views ahead of its turn")
        self.ev_t0 = time.time()
        self.save(event=None, paused_why=None)
        self.begin(ev)
        self.wait_clear()
        self.seed(ev)
        self.detected(ev)
        self.views(ev)
        self.state["ahead_done"][r] = now()
        self.whole()
        self.ev_t0 = None
        self.save()
        return True

    def next_event(self) -> dict | None:
        """The first open event that is not held back and whose camera fits are all looked at; waits when there is none."""
        said = None
        while True:
            todo = [e for e in self.cfg["events"] if self.rid(e) not in self.state["events_done"]]
            if not todo:
                return None
            wait, side, held, did = {}, {}, None, False
            for e in todo:
                g, n, v = self.gate(e), len(self.fits_open(e)), len(self.side_open(e))
                if g:
                    held = held or (self.rid(e), g)
                    did = not n and not v and self.ahead(e)     # when its turn comes in the list, before anything behind it
                    if did:
                        break
                    continue
                if not n and not v:
                    return e
                wait.update({self.rid(e): n} if n else {})
                side.update({self.rid(e): v} if v else {})
            if did:
                continue
            why = [f"{held[0]} waits {held[1]}"] if held else []
            if wait:
                why.append("camera fits to look at: " + ", ".join(f"{k} {n}" for k, n in wait.items()))
            if side:
                why.append(f"{SIDE_ASK}: " + ", ".join(f"{k} {n}" for k, n in side.items()))
            key = (held and held[0], tuple(wait.items()), tuple(side.items()))
            if key != said:
                self.log("waiting: " + "; ".join(why))
                said = key
            self.save(event=None, paused_why="; ".join(why))
            self.sleep(self.cfg.get("wait_poll_s", 30))

    def begin(self, ev: dict) -> None:
        """Once per entry. A second pass starts clean: nothing the first pass left may count as done. The photo store is the
        first run's; it is only copied when this queue has none for the event."""
        r = self.rid(ev)
        if r in self.state["begun"]:
            return
        if ev.get("library_from"):
            src, dst = Path(ev["library_from"]).expanduser() / ev["event"], self.work / "library_match" / ev["event"]
            if not src.is_dir():
                raise RuntimeError(f"{r}: no photo store at {src}")
            if not dst.exists():
                tmp = dst.with_name(f".{dst.name}.tmp")
                shutil.rmtree(tmp, ignore_errors=True)
                shutil.copytree(src, tmp)
                os.replace(tmp, dst)
                self.log(f"{r}: photo store of the first run copied")
        store = self.work / "library_match" / ev["event"]
        if "run" in ev and not ev.get("library_from") and store.exists():
            old = self.work / "library_match_old" / f"{ev['event']}_before_{r}"       # a full run builds its own
            old.parent.mkdir(exist_ok=True)
            os.replace(store, old)
            self.log(f"{r}: the photo store of the earlier run put aside")
        if "run" in ev:
            for m in self.matches(ev):
                if (self.dash / m).exists() and self.staged(m, {"event": ev["event"]}):
                    shutil.rmtree(self.dash / m)      # the first pass's export, also in staged/
                left = [str(b.name) for b in (self.out, self.work, self.dash) if (b / m).exists()]
                if left:
                    raise RuntimeError(f"{r}: {m} still has folders of an earlier pass ({', '.join(left)}); pack and remove them first")
                self.state["views_done"].pop(m, None)
                self.state["left_out"].pop(m, None)
                for k in [k for k in self.state["tries"] if k.startswith(m + "|")]:
                    del self.state["tries"][k]
        self.state["begun"][r] = now()
        self.save()

    def run_event(self, ev: dict) -> None:
        e, self.ev = self.rid(ev), ev
        self.save(event=e, paused_why=None)
        self.log(f"{e}: start or go on")
        self.ev_t0 = time.time()
        self.state.setdefault("timing", {}).setdefault(e, {})      # so that nothing goes into the file of an earlier run of the entry
        self.begin(ev)
        self.page()
        self.wait_clear()
        self.clocked("copying the inputs", lambda: self.seed(ev))
        self.tune()
        # one field camera: no match waits for another's alliance-view fit, so the event can go group by group, each detected while the one before is named
        grouped = self.cfg["overlap"] and ev.get("one_camera") and ev.get("seed_from") and self.matches(ev)      # no list yet: detected() makes it
        if not grouped:
            self.detected(ev)
            self.views(ev)
        ms, n = self.matches(ev), (ev.get("overlap_group") or self.cfg["overlap_group"]) if self.cfg["overlap"] else self.cfg["reads_group"]
        for i in range(0, len(ms), n):                # the CPU half of a group fills the pause after its GPU hold
            self.tune()
            if grouped:
                self.detected(ev, ms[i:i + n])
                self.views(ev, ms[i:i + n])
            if self.cfg["overlap"]:
                self.both(ms[i:i + n])
                self.page()
                continue
            self.reads(ms[i:i + n])
            if not self.crowded() or i + n >= len(ms):   # else what is left goes into the next group's hold
                self.final(ms[:i + n])
            self.page()
        times, d = self.event_times(ev), [m for m in ms if self.staged(m)]      # before the folders go
        if ev.get("pack") and ev.get("keep_folders") and self.cfg["pack_beside"]:
            self.save(to_pack=[x for x in self.state["to_pack"] if x != e] + [e])
        elif ev.get("pack"):
            self.pack(ev)
        self.state["events_done"][e] = {"at": now(), "done": len(d),
                                        "left_out": {m: self.state["left_out"][m] for m in ms if self.left_out(m)}}
        self.save()
        self.log(f"{e}: finished, {len(d)} of {len(ms)} matches")
        self.keep_times(ev, times)
        self.ev_t0 = None
        self.page()
        self.send_packs()

    # ----------------------------------------------------------------- the daemon
    def run(self) -> int:
        h = read_json(self.root / "HALTED")
        if (self.root / "HALTED").exists():
            print(f"halted, not starting: {(h or {}).get('why')} (remove {self.root / 'HALTED'} to allow it again)")
            return 0
        self.root.mkdir(parents=True, exist_ok=True)
        fh = open(self.root / ".daemon.lock", "w")
        for i in range(5):                            # `status` holds it for a moment
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.3)
        else:
            print("another daemon runs on this folder")
            return 3
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: setattr(self, "stopping", True))
        if self.lock.give():                          # nobody else runs on this folder, so this one is a leftover
            self.log("removed the GPU lock a killed run of this queue had left")
        self.log(f"daemon started, pid {os.getpid()}")
        self.recover()
        self.save(pid=os.getpid(), running=True, stopped_why=None)
        why, code, bad = "ended", 0, None
        try:
            self.send_packs()
            while (ev := self.next_event()) is not None:
                self.run_event(ev)
            while self.state["to_pack"]:              # nothing else left to do beside it
                self.wait_clear()
                self.pack_poll()
                self.sleep(POLL_S)
            self.send_packs()
            why = "all events finished"
        except Stop:
            why = "stopped on request"
        except Halt as e:
            why = f"HALTED, GPU fault: {e}"
            bad = "The queue has stopped because of a graphics card problem on the PC. Claude needs to look at it."
            write_json(self.root / "HALTED", {"at": now(), "why": str(e)})
        except Exception as e:                        # noqa: BLE001 - say why in the status, then let systemd retry
            why, code = f"error: {type(e).__name__}: {e}", 1
            bad = "The queue has stopped with an error. Claude needs to look at it."
            raise
        finally:
            self.beside_end("the queue ends")
            self.pack_end("the queue ends")
            self.bars_end("the queue ends")
            if self.fault and not (self.root / "HALTED").exists():
                write_json(self.root / "HALTED", {"at": now(), "why": self.fault})
            if self.child is not None:
                self.kill_child()
            self.lock.give()
            self.whole()
            self.save(running=False, stopped_why=why, step=None, pid=None)
            self.log(f"daemon ended: {why}")
            if bad:
                self.page(bad)
        return code

    def alive(self) -> bool:
        try:
            with open(self.root / ".daemon.lock") as fh:
                fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True
        except OSError:
            return False

    def status(self) -> str:
        s = self.state
        out = []
        halted = read_json(self.root / "HALTED")
        if halted:
            out.append(f"HALTED {halted.get('at')}: {halted.get('why')}")
        elif not self.alive():
            out.append(f"not running ({s.get('stopped_why') or 'was killed or never started'})")
        elif s.get("paused_why"):
            out.append(f"paused: {s['paused_why']}")
        else:
            out.append(f"running: {s.get('step') or 'between steps'}")
        total = 0
        for ev in self.cfg["events"]:
            ms = self.matches(ev)
            d, name = sum(self.staged(m, ev) for m in ms), self.rid(ev)
            f = sum(self.left_out(m) for m in ms)
            total += d
            mark = "finished" if name in s["events_done"] else ("now" if name == s.get("event") else "waiting")
            v = sum(m in s["views_done"] for m in ms)
            r = sum(self.ok(m, "identify", "match") for m in ms) if mark == "now" else 0
            out.append(f"{name}: {d} done, {f} failed, {len(ms) - d - f} left ({mark}"
                       + (f"; end views {v}, reads {r}" if mark == "now" else "") + ")")
        sec = s["seconds"]
        if total:
            out.append(f"per match: {sec.get('gpu', 0) / total:.0f} s with the GPU lock, {sec.get('cpu', 0) / total:.0f} s "
                       f"CPU steps ({total} matches)")
        for m, w in list(s["left_out"].items())[:10]:
            out.append(f"  failed {m}: {w[:160]}")
        for m, w in list(s["looks"].items())[-10:]:
            out.append(f"  look at {m}: {w[:160]}")
        return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="frc_vision_scout.season_queue", description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="the queue's folder (queue.json, state, data, staged)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    sub.add_parser("status")
    p = sub.add_parser("pause")
    p.add_argument("why", nargs="?", default="")
    sub.add_parser("resume")
    sub.add_parser("page", help="write the progress page now (after an edit of queue_page.json while the queue is paused)")
    sub.add_parser("unlock", help="remove the GPU lock if this queue left it behind (the unit runs this after every stop)")
    a = ap.parse_args(argv)
    root = Path(a.root).expanduser()
    if a.cmd == "pause":
        (root / "PAUSE").write_text(a.why + "\n")
        print(f"paused; go on with: rm {root / 'PAUSE'}")
        return 0
    if a.cmd == "page":
        Queue(root).page()
        return 0
    if a.cmd == "resume":
        (root / "PAUSE").unlink(missing_ok=True)
        print("pause file removed")
        return 0
    q = Queue(root)
    if a.cmd == "unlock":
        print("lock removed" if not q.alive() and q.lock.give() else "nothing to remove")
        return 0
    if a.cmd == "status":
        print(q.status())
        return 0
    return q.run()


if __name__ == "__main__":
    raise SystemExit(main())
