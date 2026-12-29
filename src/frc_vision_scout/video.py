"""Frame access helpers shared by every module.

Frame numbers are ANALYSIS frames: for a video read at every k-th frame (config.video_frame_step, e.g. k = 2 for
60 fps files) analysis frame i is file frame i * k, and time = i / cfg.FPS. Every stage reads frames through
iter_frames / read_frame, so they all agree; for k = 1 (30 fps files) analysis and file frames are the same.

Frames are CANONICAL frames: for a match whose match.json names another broadcast layout ("broadcast", see layout.py:
a full-frame camera, a large or top score bar) both functions return layout.normalise(frame), the frame redrawn in the
standard layout (field window in rows 0-539, score-bar elements where the small bar draws them). Without that key
they return the decoded frame unchanged. A 16:9 video of another size (720p) is enlarged to 1920x1080 as it is opened
(open_video), so every stage and every output knows one size only. Where a camera's picture is woven from two instants (interlaced: the Curie
Division of 2026), the stripes are undone first (interlace.py); every other video's frames stay as they are. Where the broadcast changes its
layout during the match ("later" in "broadcast"), the later frames are put back as the first ones were (layout.as_before).
"""
from __future__ import annotations

import os
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .config import DEFAULT_MATCH_ID, video_frame_step, video_path
from .layout import as_before, match_spec, normalise
from .parallel import offload, prefetch


DECODE_THREADS = 4      # FRC_DECODE_THREADS=N; 0 = the decoder's own choice, a thread per processor thread, as before 23 Dec 2026

PLACE_AHEAD = 8         # decoded frames (6 MB each) that wait for normalise() in the detector's pass


FULL = (1920, 1080)     # the picture size every stage works in
LEAST_ROWS = 700        # 16:9 videos with fewer rows are not enlarged: too coarse to read numbers from


class Enlarged:
    """A cv2.VideoCapture of a 16:9 video of another size (1280x720), whose frames come out in 1920x1080. Everything that opens a video sees the size it
    knows; `native` is the file's own. Enlarging adds no detail: a robot's number has two thirds of the usual pixels."""

    def __init__(self, cap: cv2.VideoCapture, native: tuple[int, int]):
        self.cap, self.native = cap, native

    def get(self, prop: int) -> float:
        return float({cv2.CAP_PROP_FRAME_WIDTH: FULL[0], cv2.CAP_PROP_FRAME_HEIGHT: FULL[1]}.get(prop) or self.cap.get(prop))

    def _out(self, ok: bool, frame):
        return ok, cv2.resize(frame, FULL, interpolation=cv2.INTER_CUBIC) if ok and frame is not None else frame

    def retrieve(self, *a):
        return self._out(*self.cap.retrieve(*a))

    def read(self, *a):
        return self._out(*self.cap.read(*a))

    def __getattr__(self, name: str):      # grab, set, isOpened, release
        return getattr(self.cap, name)


def open_video(path: Path) -> cv2.VideoCapture | Enlarged:
    """The video opened for reading, its decoder held to DECODE_THREADS threads. The pictures are the same with any number
    of threads; one per processor thread costs 40 % more processor time for one pass over a match (experiment 105).
    A 1920x1080 video comes as cv2 gives it; another 16:9 size of LEAST_ROWS rows or more is enlarged to it."""
    n = int(os.environ.get("FRC_DECODE_THREADS") or DECODE_THREADS)
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, n]) if n > 0 else None
    if cap is None or not cap.isOpened():
        cap = cv2.VideoCapture(str(path))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    return Enlarged(cap, (w, h)) if (w, h) != FULL and h >= LEAST_ROWS and w * 9 == h * 16 else cap


def crop(frame: np.ndarray, rect: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = rect
    return frame[y0:y1, x0:x1]


def video_info(path: Path) -> dict:
    """Properties of the video FILE (native frame rate and frame count)."""
    cap = open_video(path)
    info = {
        "fps": cap.get(cv2.CAP_PROP_FPS),
        "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    }
    if isinstance(cap, Enlarged):
        info["native_size"] = list(cap.native)
    cap.release()
    return info


def match_video_info(match_id: str) -> dict:
    """video_info of the match's file plus the analysis view: frame_step k, analysis fps and frame count."""
    info = video_info(video_path(match_id))
    k = video_frame_step(match_id)
    info.update(native_fps=info["fps"], native_frames=info["frames"], frame_step=k,
                fps=info["fps"] / k, frames=-(-info["frames"] // k))
    return info


def first_frame(start: int) -> int:
    """The first frame a decode from `start` can yield: frames before the video (start < 0) do not exist."""
    start = int(start)
    return start if start > 0 else 0


def iter_frames(
    match_id: str = DEFAULT_MATCH_ID, step: int = 1, start: int = 0, stop: int | None = None, side_views: bool = False,
    as_broadcast: bool = False,
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (frame_index, BGR frame) decoding sequentially (never seeks per frame). as_broadcast: an interlaced picture is left as it is, for
    who reads only the graphics drawn over it (the score bar).

    frame_index is the 0-based analysis frame index (see module docstring); time in seconds = frame_index / FPS.
    start / stop / step are in analysis frames. side_views: layout.normalise's (cmp2026's side views as broadcast).

    A negative start is clamped to frame 0: frames before the video do not exist, so the first frame yielded is
    frame 0, numbered 0 (the step keeps its phase from the requested start). Before 18 Dec 2026 a negative start
    decoded from frame 0 but numbered it `start`, so every frame came out labelled -start frames too early
    (experiment 61: the tracker's lead-in on matches whose video starts less than 2 s before the match).
    """
    spec = match_spec(match_id)
    for idx, frame in _iter_raw(match_id, step, start, stop, as_broadcast=as_broadcast):
        yield idx, (frame if spec.standard else normalise(frame, spec, side_views))


def iter_frames_above(match_id: str, rows: int, start: int = 0, stop: int | None = None
                      ) -> Iterator[tuple[int, np.ndarray]]:
    """iter_frames, but each frame is a (rows + 540)-row strip: `rows` rows of camera picture above the field window
    (layout.above_strip: score-bar graphics blacked out) on top of the canonical frame's rows 0-539. Strip row i is
    canonical row i - rows. Used only by the launch finder (shots_detect, FRC_SHOTS_ABOVE_WINDOW)."""
    from .layout import FIELD_ROWS, above_strip

    spec = match_spec(match_id)
    for idx, frame in _iter_raw(match_id, 1, start, stop):
        yield idx, np.vstack([above_strip(frame, spec, rows), normalise(frame, spec)[:FIELD_ROWS]])


def iter_frames_selected(
    match_id: str, frames: set[int] | frozenset[int] | list[int],
    start: int | None = None, stop: int | None = None, side_views: bool = False, seen=None,
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (frame_index, canonical BGR frame) only for analysis frames in `frames`, decoding sequentially.

    Calls cap.grab() on every file frame (no per-frame seeking, so decoded pixels are bit-for-bit identical to
    iter_frames), and only calls cap.retrieve() and layout.normalise() on frames in `frames` (side_views: as there).
    seen(frame_index, frame as broadcast, canonical frame): called for each before it is yielded; it must not change them. With it the decoder works
    in a thread of its own, at most PLACE_AHEAD frames ahead of normalise() and seen() (parallel.offload "place"): same frames, same order.
    """
    want = frozenset(int(f) for f in frames)
    if not want:
        return
    lo = min(want) if start is None else int(start)
    hi = (max(want) + 1) if stop is None else int(stop)
    spec = match_spec(match_id)
    raw = _iter_raw(match_id, 1, lo, hi, want=want)
    if seen is not None and offload("place"):
        raw = prefetch(raw, PLACE_AHEAD, "decoding the video (processor time of its thread)")
    with closing(raw):                    # the reader stops early: the decoder's thread ends now, not when somebody tidies up
        for idx, frame in raw:
            fr = frame if spec.standard else normalise(frame, spec, side_views)
            if seen is not None:
                seen(idx, frame, fr)
            yield idx, fr


def key_frames(match_id: str) -> dict[int, int]:
    """{analysis frame: its place among the file's key frames} for the key frames that are analysis frames. They can be decoded alone."""
    from .picture_times import picks

    k, p, pk = video_frame_step(match_id), video_path(match_id), picks(match_id)
    st = p.stat()
    places = _key_places(str(p), st.st_size, st.st_mtime_ns)
    if pk is not None:
        at = {i: j for j, i in enumerate(places)}
        return {n: at[f] for n, f in enumerate(pk.tolist()) if f in at}
    return {i // k: j for j, i in enumerate(places) if i % k == 0}


@lru_cache(4)
def _key_places(path: str, size: int, mtime_ns: int) -> tuple[int, ...]:
    """Which of the file's frames are key frames. Kept, because the check sheet asks twice and ffprobe reads the whole file."""
    import subprocess

    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,flags", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True, timeout=120)
    pk = sorted((int(a), "K" in b) for a, b, *_ in (x.split(",") for x in r.stdout.split()))      # by time, as they are shown
    return tuple(i for i, (_, key) in enumerate(pk) if key)


def read_key_frames(match_id: str, frames) -> dict[int, np.ndarray]:
    """{analysis frame: canonical picture} of some key_frames(), without decoding anything between them. For pictures to look at: a mistake in the
    count of the key frames raises, but the pixels are ffmpeg's, not compared with OpenCV's."""
    import subprocess
    import tempfile

    from . import interlace

    spec, place = match_spec(match_id), key_frames(match_id)
    if interlace.parts(match_id):
        raise RuntimeError("interlaced pictures need their neighbours")
    want, out, n, size = {place[int(f)]: int(f) for f in frames}, {}, 0, 1920 * 1080 * 3
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-skip_frame", "nokey", "-threads", "1", "-i", str(video_path(match_id)), "-map", "0:v:0",
                              "-an", "-sn", "-fps_mode", "passthrough", "-vf", "scale=1920:1080:flags=bicubic,format=bgr24", "-f", "rawvideo", "-"],
                             stdout=subprocess.PIPE, stderr=err)
        try:
            while len(b := p.stdout.read(size)) == size:
                if n in want:
                    fr = as_before(np.frombuffer(b, np.uint8).reshape(1080, 1920, 3).copy(), want[n], spec)
                    out[want[n]] = fr if spec.standard else normalise(fr, spec, False)
                n += 1
        finally:
            p.stdout.close()
            code = p.wait()
        if code or n <= max(place.values(), default=0):
            err.seek(0)
            raise RuntimeError(f"ffmpeg ended with {code} after {n} key frames: {err.read().decode(errors='replace')[:200]}")
    return out


def _iter_raw(
    match_id: str, step: int, start: int, stop: int | None, want: frozenset[int] | None = None,
    as_broadcast: bool = False,
) -> Iterator[tuple[int, np.ndarray]]:
    """The decode loop of iter_frames: (analysis frame index, decoded frame as in the file; an interlaced picture in it undone, interlace.py)."""
    from . import interlace

    k = video_frame_step(match_id)
    first = first_frame(start)
    if stop is not None and stop <= first:
        return
    woven, spec = () if as_broadcast else interlace.parts(match_id), match_spec(match_id)
    if woven:
        yield from ((i, as_before(x, i, spec)) for i, x in _iter_woven(match_id, step, start, stop, want, woven))
        return
    from .picture_times import picks

    pk = picks(match_id)
    cap = open_video(video_path(match_id))
    if not cap.isOpened():      # else the match has no frames, and a stage run again after its video was archived writes empty results over the good ones
        raise RuntimeError(f"cannot read {video_path(match_id)}")
    if pk is not None:
        yield from ((i, x if as_broadcast else as_before(x, i, spec)) for i, x in _iter_picked(cap, pk, step, start, stop, want))
        return
    if first:
        cap.set(cv2.CAP_PROP_POS_FRAMES, first * k)
    idx = first
    sub = 0  # file frames grabbed since the last analysis frame (0 = this grab is an analysis frame)
    try:                       # a reader that stops early closes the file and ends its threads now
        while True:
            if stop is not None and idx >= stop:
                break
            ok = cap.grab()
            if not ok:
                break
            if sub == 0 and (idx in want if want is not None else (idx - start) % step == 0):
                ok, frame = cap.retrieve()
                if not ok:
                    break
                yield idx, frame if as_broadcast else as_before(frame, idx, spec)
            sub += 1
            if sub == k:
                sub = 0
                idx += 1
    finally:
        cap.release()


def _iter_picked(cap, pk: np.ndarray, step: int, start: int, stop: int | None, want: frozenset[int] | None) -> Iterator[tuple[int, np.ndarray]]:
    """_iter_raw for an unevenly recorded video: analysis frame i is file frame pk[i] (picture_times.py). A file frame may stand for several."""
    first, last = first_frame(start), len(pk) if stop is None else min(stop, len(pk))
    asked = [i for i in range(first, last) if (i in want if want is not None else (i - start) % step == 0)]
    try:
        if not asked:
            return
        f, at, frame = int(pk[asked[0]]), None, None      # f: the file frame the next grab gives; at: the one in `frame`
        if f:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        for i in asked:
            t = int(pk[i])
            if t != at:
                while f <= t:
                    if not cap.grab():
                        return
                    f += 1
                ok, frame = cap.retrieve()
                if not ok:
                    return
                at = t
            yield i, frame.copy()                         # a copy: the next analysis frame may be the same picture, and readers may draw into theirs
    finally:
        cap.release()


def _iter_woven(match_id: str, step: int, start: int, stop: int | None, want: frozenset[int] | None, rows) -> Iterator[tuple[int, np.ndarray]]:
    """_iter_raw for a video with interlaced pictures: the same frames, undone with the file's frame before and after each."""
    from . import interlace

    k, first = video_frame_step(match_id), first_frame(start)
    asked = lambda i: i >= first and (stop is None or i < stop) and (i in want if want is not None else (i - start) % step == 0)      # noqa: E731
    needed = lambda f: any((f + j) % k == 0 and asked((f + j) // k) for j in (-1, 0, 1))      # noqa: E731
    cap, f = open_video(video_path(match_id)), max(0, first * k - 1)
    if f:
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
    a = b = None                                      # the file's frames f - 2 and f - 1, None when not needed
    try:
        while True:
            ok = (stop is None or f <= (stop - 1) * k + 1) and cap.grab()
            c = None
            if ok and needed(f):
                ok, c = cap.retrieve()
            if b is not None and (f - 1) % k == 0 and asked((f - 1) // k):
                yield (f - 1) // k, interlace.undo(b if a is None else a, b, c if ok and c is not None else b, rows)
            if not ok:
                break
            a, b, f = b, c, f + 1
    finally:
        cap.release()


def _file_frame(match_id: str, i: int) -> int:
    from .picture_times import picks

    pk = picks(match_id)
    return i * video_frame_step(match_id) if pk is None else int(pk[i]) if i < len(pk) else int(pk[-1]) + 1 + i


def read_frame(match_id: str, frame_index: int) -> np.ndarray:
    if int(frame_index) < 0:   # a seek before the video would return frame 0 under the wrong number
        raise IndexError(f"frame {frame_index} is before the first video frame")
    from . import interlace

    f, woven = _file_frame(match_id, int(frame_index)), interlace.parts(match_id)
    if woven:
        frame = next((x for _, x in _iter_woven(match_id, 1, int(frame_index), int(frame_index) + 1, None, woven)), None)
    else:
        cap = open_video(video_path(match_id))
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, frame = cap.read()
        cap.release()
        frame = frame if ok else None
    if frame is None:
        raise IndexError(f"frame {frame_index} not readable")
    spec = match_spec(match_id)
    frame = as_before(frame, int(frame_index), spec)
    return frame if spec.standard else normalise(frame, spec)
