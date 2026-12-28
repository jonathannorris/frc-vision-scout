"""One pass over the video for everything that is taken from it frame by frame (experiment 105). Switch: FRC_ONE_PASS=1, set by the season queue.

Without it a match's video is read once each for the detector, the alliance views (with the headings), the tracker's colour features and the
launch finder's moving balls. With it the detector's pass hands its frames on (detect.run, taps) and the others take what they need:

  Views     views.ViewPass and headings: view_detections.csv, view_cameras.json, headings/looks.npz, as `python -m frc_vision_scout.views`
  Colours   track_appearance: track/appearance.npz, which the first tracker run then finds
  Balls     shots_detect: shots/ball_sightings.npz, which the shots stage then finds (only with FRC_KEEP_SIGHTINGS=1)
  Fuel      view_launches.find_balls: shots/view_ball_sightings.npz and field_ball_sightings.npz, for the scoring counter (the same)

  Crops     kept_crops: identity/kept_crops.pkl, the bumper reader's crops of both views (only with FRC_KEEP_CROPS=1)
  Looks     kept_crops: matcher/kept_looks.pkl, the matcher's pictures (with the same switch)

Same functions on the same pictures, so the same results. A part that fails says so and is left out; its own stage then does the work from the
video as before. Only a full card (gpu_share) stops the pass: the whole stage is run again.
"""
from __future__ import annotations

import contextlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import config as cfg
from . import timing as TM
from .parallel import offload

ENV = "FRC_ONE_PASS"


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")


def fuel_wanted(m: str) -> bool:
    """Search for the scoring counter's fuel in the detector's pass (Fuel)? Where batch.balls_early would look for it, and with the kernels: without them the
    detector would wait. FRC_ONE_PASS_FUEL=0: no."""
    from . import native
    from .batch import balls_early

    return os.environ.get("FRC_ONE_PASS_FUEL", "").strip().lower() not in ("0", "off", "false", "no") and native.enabled() and balls_early(m, 2)


CV_ENV = "FRC_PASS_CV_THREADS"


def cv_threads(m: str) -> int:
    """How many threads OpenCV may use for one call while the pass searches for moving fuel in threads of its own (Balls): one, as that search spends twice the
    processor time otherwise; four for a video that is enlarged (720p), which one thread does not keep up with. OpenCV lets one call at a time have
    them. FRC_PASS_CV_THREADS=N: N. The pictures do not depend on it."""
    import cv2

    from .video import video_info

    if v := os.environ.get(CV_ENV, "").strip():
        return max(1, int(v))
    return min(4, cv2.getNumThreads()) if "native_size" in video_info(cfg.video_path(m)) else 1


class Behind:
    """One helper thread behind the detector. At most WAIT batches (or `wait`) wait for it; then give() waits, and the detector with it. What is given must own
    its pixels: a cut-out that is only a view keeps its whole frame (6 MB) in memory. After the first job that fails nothing more is worked on, and the next give(), else results(),
    raises its error: an error keeps the pictures it happened with, so they must not add up over a match."""

    WAIT = 32

    def __init__(self, wait: int | None = None):
        self.pool, self.jobs, self.room = ThreadPoolExecutor(1, initializer=self._here), [], threading.Semaphore(wait or self.WAIT)
        self.error, self.thread, self.name = None, None, None      # name: for the stage's times
        self.waited = 0.0             # seconds give() had to wait

    def _here(self):
        self.thread = threading.current_thread()

    def _do(self, fn, *a):
        if self.error is None:
            try:
                return fn(*a)
            except BaseException as e:  # noqa: BLE001 - raised by give() or results()
                self.error = e
        return None

    def _check(self):
        if self.error is not None:
            raise self.error

    def give(self, fn, *a):
        self._check()
        t = time.perf_counter()
        self.room.acquire()
        self.waited += time.perf_counter() - t
        try:
            self._check()             # it failed while this one waited
            j = self.pool.submit(self._do, fn, *a)
        except BaseException:
            self.room.release()
            raise
        j.add_done_callback(lambda _: self.room.release())
        self.jobs.append(j)

    def results(self) -> list:
        cpu = None
        if self.name:
            with contextlib.suppress(RuntimeError):      # dropped before
                cpu = self.pool.submit(time.thread_time)      # the last job: what the helper's thread has worked in all
        self.pool.shutdown()          # waits for all of them
        if cpu is not None:
            TM.beside(f"helper {self.name} (processor time of its thread)", cpu.result())
        self._check()
        return [j.result() for j in self.jobs]

    def drop(self):
        """Nothing more is begun, and the job at work is waited for (not by itself): what it uses, OpenCV's settings too, may be changed after this."""
        self.pool.shutdown(wait=threading.current_thread() is not self.thread, cancel_futures=True)


class Inline:
    """Behind's stand-in: the work is done at once, in the thread that gives it (parallel.offload)."""

    waited = 0.0

    def __init__(self):
        self.got = []

    def give(self, fn, *a):
        self.got.append(fn(*a))

    def results(self) -> list:
        return self.got

    def drop(self):
        pass


def memory_free() -> float | None:
    """GB of memory the computer could still give (Linux; None: not known)."""
    try:
        with open("/proc/meminfo") as f:
            return next(int(x.split()[1]) for x in f if x.startswith("MemAvailable:")) / 2**20
    except (OSError, StopIteration, ValueError):
        return None


def helper(part: str, wait: int | None = None):
    if not offload(part):
        return Inline()
    b = Behind(wait)
    b.name = {"after": "behind the network", "fuel": "looking for fuel in flight", "finish": "writing the files", "headings": "cutting the robots' pictures"}.get(part, part)
    return b


class Views:
    """The alliance-view pass and the headings; in a layout without views the headings of the field picture alone."""

    name = "views"
    headings_s = 0.0      # of finish()

    def __init__(self, m: str, det, looker=None, search=None):
        from . import headings as H, views as V
        from .overlay import require_events

        self.m, self.t0 = m, time.time()
        self.lay, self.vp, self.tap = V.match_views(m), None, None
        ev = require_events(m)
        a, b = int(ev["match_start"]), int(ev["match_end"])
        self.first, self.last = V.window(a, b)
        if self.lay is not None:
            self.vp = V.ViewPass(det, self.lay, (self.first, self.last), (a, b), det.default_batch(), search)
        if looker is not None:
            self.tap = H.LiveTap(m, self.lay, looker)

    def add(self, i, fr):
        if self.vp is not None and self.first <= i <= self.last:
            self.vp.add(i, fr)
        if self.tap is not None:
            self.tap.add(i, fr, self.vp)

    def flushed(self, idx, frames, rows):
        if self.tap is not None:
            self.tap.flushed(idx, frames, rows)

    def finish(self):
        from .config import out_dir

        out = {}
        if self.vp is not None:
            out = self.vp.finish(out_dir(self.m))
        t = time.perf_counter()
        if self.tap is not None:
            self.tap.finish(self.vp)
        self.headings_s = time.perf_counter() - t
        print(f"{self.m}: alliance views {out or 'none in this layout'}, headings {'yes' if self.tap else 'off'}, in the detector's pass", flush=True)
        return "ok" if self.vp is not None else "layout has none"

    def spent(self) -> dict:
        return {"network": dict(self.vp.spent) if self.vp is not None else {}, "waited": self.tap.work.waited if self.tap is not None else 0.0,
                "finish": {"views_headings": self.headings_s}}

    def drop(self):
        if self.vp is not None:
            self.vp.drop()
        if self.tap is not None:
            self.tap.drop()


class Colours:
    """track_appearance.load_or_compute_features' file, from the detector's own rows."""

    name = "colours"

    def __init__(self, m: str):
        from .overlay import load_summary
        from .track import track_window, video_frames
        from .track_appearance import APP_STEP

        self.m, self.step = m, APP_STEP
        self.lo, self.hi, _ = track_window(load_summary(m)["events"], video_frames(m))
        self.work = Behind()
        self.work.name = "robots' colours"

    def add(self, i, fr):
        pass

    def flushed(self, idx, frames, rows):
        from .detect import table
        from .track_appearance import APP_CONF, features_of_parts, parts_of

        d = table(rows)
        d = d[(d.conf >= APP_CONF) & (d.frame >= self.lo) & (d.frame <= self.hi) & ((d.frame - self.lo) % self.step == 0)]
        if len(d):
            self.work.give(features_of_parts, [(k, (up.copy(), lo.copy())) for k, (up, lo) in parts_of(zip(idx, frames), d)])

    def finish(self):
        from .track_appearance import save_features

        got = self.work.results()
        save_features(self.m, [k for g in got for k in g[0]], [f for g in got for f in g[1]], self.lo, self.hi)
        return "ok"

    def spent(self) -> dict:
        return {"waited": self.work.waited}

    def drop(self):
        self.work.drop()


class Balls:
    """The launch finder's blobs (shots_detect.detect_blobs) of the frames the shots stage will ask for."""

    name = "balls"

    def __init__(self, m: str):
        from .seasons.y2026 import shots_detect as SD
        from .seasons.y2026.shots import stream_window

        self.m = m
        self.first, self.stop = stream_window(m)
        self.lo, self.hi = max(0, self.first - SD.H), self.stop + SD.H
        self.col = SD.BlobCollector(m, hold_cv=False)          # Taps has set OpenCV's threads

    def add(self, i, fr):
        pass

    def flushed(self, idx, frames, rows):
        for i, fr in zip(idx, frames):
            if self.lo <= i < self.hi:
                self.col.give(i, fr)

    def finish(self):
        from .seasons.y2026 import shots_detect as SD

        items = self.col.end()
        if self.col.err:
            raise self.col.err[0]
        items = [(f, b) for f, b in items if self.first <= f < self.stop]
        SD.save_kept(self.m, self.first, self.stop, items)
        return "ok"

    def spent(self) -> dict:
        return {"waited": self.col.waited}

    def drop(self):
        self.col.end()


class Fuel:
    """The scoring counter's search for fuel in flight (view_launches.find_balls), which would read the video again. It wants every frame as it is decoded,
    also as broadcast, so it is fed as they come (seen()) and works in a helper of its own, in the split layout one for each of its two pictures, at most
    WAIT frames behind; then the frames wait, and after the 40 kept ahead the detector with it."""

    name = "fuel"
    WAIT, WAIT_LITTLE = 40, 8      # frames, 6 MB each: 250 MB at most, 200 more than before
    ROOM = 4.0                     # GB of memory free at the start of a match, less: WAIT_LITTLE

    @classmethod
    def ahead(cls) -> int:
        """How many frames may wait: FRC_FUEL_AHEAD, else WAIT, or WAIT_LITTLE with little memory free. The sightings do not depend on it."""
        if v := os.environ.get("FRC_FUEL_AHEAD", "").strip():
            return max(1, int(v))
        free = memory_free()
        return cls.WAIT if free is None or free >= cls.ROOM else cls.WAIT_LITTLE

    def __init__(self, m: str):
        from .seasons.y2026 import view_launches as VL

        self.found = VL.sightings(m)
        self.feeds = self.found.feeds() if offload("finders") else [self.found.add]
        self.behind = [helper("fuel", self.ahead()) for _ in self.feeds]

    def seen(self, i, raw, fr):
        one = raw if self.found.raw else fr      # only the picture it looks at waits: the other one would double the memory
        for b, f in zip(self.behind, self.feeds):
            b.give(f, i, one, one)

    def add(self, i, fr):
        pass

    def flushed(self, idx, frames, rows):
        pass

    def finish(self):
        for b in self.behind:
            b.results()
        self.found.finish()
        return "ok"

    def spent(self) -> dict:
        return {"waited": sum(b.waited for b in self.behind)}

    def drop(self):
        for b in self.behind:
            b.drop()


class Taps:
    """What detect.run feeds: every part, each on its own feet. seen() runs in the thread that reads the video, add() in the detector's; flushed() in one helper thread behind it, at most
    WAIT batches of frames (100 MB each) late, so a part must not share what its two methods change."""

    WAIT = 2
    TOLD = {"views": "alliance views and headings", "crops": "bumper pictures", "balls": "fuel for the attempts", "fuel": "fuel in flight", "looks": "robots' pictures",
            "colours": "robots' colours"}      # the parts in the stage's times
    ON_CARD = ("views", "crops")      # parts whose finish() may still run the detector: one after the other, in its own thread
    lock = threading.Lock()
    after = files = None              # the helpers of flushed() and finish()
    search = None                     # view_tags.Search: the alliance cameras' tags, looked for once for all parts
    cv_was = None                     # OpenCV's threads before the pass, when it has changed them
    added = 0.0                       # seconds in add(), the views' network calls in it included
    ends: dict = {}                   # seconds of finish(): each part's, "waiting" for what is still under way before them, "all"
    split: dict = {}                  # _split() of a pass that got to its end

    def __init__(self, m: str, det, looker=None):
        from .seasons.y2026 import shots_detect as SD
        from .view_tags import Search

        cfg.use_match(m)
        self.m, self.parts, self.out, self.search = m, [], {}, Search()
        balls = SD.keep_enabled() and not SD.above_window_rows(m)
        if balls:                               # before any helper works: the setting holds for the whole process and must not change beside other calls
            self._try("OpenCV's threads", lambda: self._hold_cv(cv_threads(m)))
        self.after = helper("after", self.WAIT)
        make = [("views", lambda: Views(m, det, looker, self.search)), ("colours", lambda: Colours(m))]
        if balls:
            make.append(("balls", lambda: Balls(m)))
        from . import kept_crops

        if fuel_wanted(m):
            make.append(("fuel", lambda: Fuel(m)))
        if kept_crops.enabled():
            make += [("crops", lambda: kept_crops.Crops(m, det, self.search)), ("looks", lambda: kept_crops.Looks(m))]
        try:
            for name, f in make:
                self._try(name, lambda f=f: self.parts.append(f()))
        except BaseException:      # a full card: nobody else has this pass yet
            self.drop()
            raise

    def _hold_cv(self, n: int | None) -> None:
        """OpenCV's threads for the pass; None: as they were."""
        import cv2

        if n is not None:
            self.cv_was = cv2.getNumThreads()
        elif self.cv_was is None:
            return
        else:
            n, self.cv_was = self.cv_was, None
        cv2.setNumThreads(n)

    def _try(self, name, fn, part=None):
        from . import gpu_share

        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - the part's own stage does the work instead
            if part is not None:
                with self.lock:
                    if part not in self.parts:      # the other thread has given it up already
                        return None
                    self.parts.remove(part)
                getattr(part, "drop", lambda: None)()
            if gpu_share.full(e):      # ends the pass: detect.run stops the threads that read the video, then batch.task_detect drops it
                raise
            self.out[name] = f"left to its own stage: {type(e).__name__}: {e}"[:300]
            print(f"{self.m}: one pass: {name} {self.out[name]}", flush=True)

    def seen(self, i, raw, fr):
        for p in list(self.parts):
            if hasattr(p, "seen"):
                self._try(p.name, lambda p=p: p.seen(i, raw, fr), p)

    def add(self, i, fr):
        t = time.perf_counter()
        for p in list(self.parts):
            self._try(p.name, lambda p=p: p.add(i, fr), p)
        self.added += time.perf_counter() - t

    def flushed(self, idx, frames, rows):
        self.after.give(self._flushed, idx, frames, rows)

    def _flushed(self, idx, frames, rows) -> None:
        for p in list(self.parts):
            self._try(p.name, lambda p=p: p.flushed(idx, frames, rows), p)

    @TM.part("end of the pass")
    def finish(self) -> dict:
        """After detections.csv is written."""
        t0, self.ends = time.perf_counter(), {}

        def end(p):
            t = time.perf_counter()
            try:
                with TM.part(f"end of the pass: {self.TOLD.get(p.name, p.name)}"):
                    return self._try(p.name, p.finish, p)
            finally:
                self.ends[p.name] = time.perf_counter() - t

        TM.mark("end of the pass: waiting for the helpers")
        self.after.results()
        self.ends["waiting"] = time.perf_counter() - t0
        parts = list(self.parts)
        files = self.files = helper("finish")   # the parts that only write, one after the other beside those that use the card
        for p in parts:
            if p.name not in self.ON_CARD:
                files.give(lambda p=p: (p, end(p)))
        got = {p.name: end(p) for p in parts if p.name in self.ON_CARD}
        got.update({p.name: r for p, r in files.results()})
        self.out.update({p.name: got[p.name] for p in parts if got[p.name] is not None})
        self.ends["all"] = time.perf_counter() - t0
        self.split = self._split()
        return self.out

    def clocked(self) -> dict:
        """add() so far, for the stage's times: the network calls in it, and the rest."""
        net = sum(v for p in list(self.parts) if hasattr(p, "spent") for v in p.spent().get("network", {}).values())
        return {"network on the alliance views": net, "alliance views and bumper pictures, frame by frame": max(0.0, self.added - net)}

    def _split(self) -> dict:
        """Where the time went, in seconds, for status.json. A part that was given up is not in it."""
        own = {p.name: p.spent() for p in self.parts if hasattr(p, "spent")}
        r = lambda d: {k: round(v, 2) for k, v in d.items()}      # noqa: E731
        return {"add": round(self.added, 2), "network_views": r({k: v for s in own.values() for k, v in s.get("network", {}).items()}),
                "helper_wait": r({"after": self.after.waited, **{n: s["waited"] for n, s in own.items() if "waited" in s}}),
                "finish": r({**self.ends, **{k: v for s in own.values() for k, v in s.get("finish", {}).items()}})}

    def drop(self):
        """Every helper has ended when OpenCV's threads are set back: the setting must not change beside a call. For the thread that made the pass."""
        for h in (self.after, self.files, self.search):
            if h is not None:
                h.drop()
        for p in self.parts:
            getattr(p, "drop", lambda: None)()
        self.parts = []
        self._hold_cv(None)
