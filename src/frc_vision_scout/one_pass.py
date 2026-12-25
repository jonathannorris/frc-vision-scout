"""One pass over the video for everything that is taken from it frame by frame (experiment 105). Switch: FRC_ONE_PASS=1, set by the season queue.

Without it a match's video is read once each for the detector, the alliance views (with the headings), the tracker's colour features and the
launch finder's moving balls. With it the detector's pass hands its frames on (detect.run, taps) and the others take what they need:

  Views     views.ViewPass and headings: view_detections.csv, view_cameras.json, headings/looks.npz, as `python -m frc_vision_scout.views`
  Colours   track_appearance: track/appearance.npz, which the first tracker run then finds
  Balls     shots_detect: shots/ball_sightings.npz, which the shots stage then finds (only with FRC_KEEP_SIGHTINGS=1)

  Crops     kept_crops: identity/kept_crops.pkl, the bumper reader's crops of both views (only with FRC_KEEP_CROPS=1)
  Looks     kept_crops: matcher/kept_looks.pkl, the matcher's pictures (with the same switch)

Same functions on the same pictures, so the same results. A part that fails says so and is left out; its own stage then does the work from the
video as before. Only a full card (gpu_share) stops the pass: the whole stage is run again.
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import config as cfg

ENV = "FRC_ONE_PASS"


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")


class Behind:
    """One helper thread behind the detector. At most WAIT batches wait for it; then give() waits, and the detector with it. What is given must own
    its pixels: a cut-out that is only a view keeps its whole frame (6 MB) in memory."""

    WAIT = 32

    def __init__(self):
        self.pool, self.jobs, self.room = ThreadPoolExecutor(1), [], threading.Semaphore(self.WAIT)

    def give(self, fn, *a):
        self.room.acquire()
        try:
            j = self.pool.submit(fn, *a)
        except BaseException:
            self.room.release()
            raise
        j.add_done_callback(lambda _: self.room.release())
        self.jobs.append(j)

    def results(self) -> list:
        try:
            return [j.result() for j in self.jobs]
        finally:
            self.pool.shutdown()

    def drop(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


class Views:
    """The alliance-view pass and the headings; in a layout without views the headings of the field picture alone."""

    name = "views"

    def __init__(self, m: str, det, looker=None):
        from . import headings as H, views as V
        from .overlay import require_events

        self.m, self.t0 = m, time.time()
        self.lay, self.vp, self.tap = V.match_views(m), None, None
        ev = require_events(m)
        a, b = int(ev["match_start"]), int(ev["match_end"])
        self.first, self.last = V.window(a, b)
        if self.lay is not None:
            self.vp = V.ViewPass(det, self.lay, (self.first, self.last), (a, b), det.default_batch())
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
        if self.tap is not None:
            self.tap.finish(self.vp)
        print(f"{self.m}: alliance views {out or 'none in this layout'}, headings {'yes' if self.tap else 'off'}, in the detector's pass", flush=True)
        return "ok" if self.vp is not None else "layout has none"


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
        self.col = SD.BlobCollector(m)

    def add(self, i, fr):
        if self.lo <= i < self.hi:
            self.col.give(i, fr)

    def flushed(self, idx, frames, rows):
        pass

    def finish(self):
        from .seasons.y2026 import shots_detect as SD

        items = self.col.end()
        if self.col.err:
            raise self.col.err[0]
        items = [(f, b) for f, b in items if self.first <= f < self.stop]
        SD.save_kept(self.m, self.first, self.stop, items)
        return "ok"

    def drop(self):
        self.col.end()


class Taps:
    """What detect.run feeds: every part, each on its own feet."""

    def __init__(self, m: str, det, looker=None):
        from .seasons.y2026 import shots_detect as SD

        cfg.use_match(m)
        self.m, self.parts, self.out = m, [], {}
        make = [("views", lambda: Views(m, det, looker)), ("colours", lambda: Colours(m))]
        if SD.keep_enabled() and not SD.above_window_rows(m):
            make.append(("balls", lambda: Balls(m)))
        from . import kept_crops

        if kept_crops.enabled():
            make += [("crops", lambda: kept_crops.Crops(m, det)), ("looks", lambda: kept_crops.Looks(m))]
        for name, f in make:
            self._try(name, lambda f=f: self.parts.append(f()))

    def _try(self, name, fn, part=None):
        from . import gpu_share

        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - the part's own stage does the work instead
            if part is not None and part in self.parts:
                self.parts.remove(part)
                getattr(part, "drop", lambda: None)()
            if gpu_share.full(e):
                self.drop()
                raise
            self.out[name] = f"left to its own stage: {type(e).__name__}: {e}"[:300]
            print(f"{self.m}: one pass: {name} {self.out[name]}", flush=True)

    def add(self, i, fr):
        for p in list(self.parts):
            self._try(p.name, lambda p=p: p.add(i, fr), p)

    def flushed(self, idx, frames, rows):
        for p in list(self.parts):
            self._try(p.name, lambda p=p: p.flushed(idx, frames, rows), p)

    def finish(self) -> dict:
        """After detections.csv is written."""
        for p in list(self.parts):
            r = self._try(p.name, p.finish, p)
            if r is not None:
                self.out[p.name] = r
        return self.out

    def drop(self):
        for p in self.parts:
            getattr(p, "drop", lambda: None)()
        self.parts = []
