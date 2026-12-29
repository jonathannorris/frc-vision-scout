"""Recordings whose pictures are not evenly spaced in time: found, and read at the right times.

Some broadcasts were recorded by a machine that could not keep up: the file has a steady rate, but some of its pictures are the one before once more and at other
places a picture is left out. File frame n then does not show the instant n / rate: over a flight a ball seems to stop and to jump, so few launches are found, and
speeds jitter. At the NE District Greater Boston Event of 2026 about one picture in seven was repeated and as many were left out.

times() finds the true time of every picture from the change between neighbours: none for a repeated picture, the usual one for the next, twice that where one is
left out. The steps are found for the whole video at once (the cheapest path) under the condition that the count keeps up with the file's clock, so it cannot
drift away from the match clock. picks() then says which file frame shows analysis frame i best, and video.py reads that one: every stage sees evenly spaced
pictures and frame numbers keep their meaning (time = frame / FPS).

A video is looked at in PROBES short pieces first. Only when more than UNEVEN of the steps between analysis frames are wrong is all of it measured; every other match
is read exactly as before. The answer is kept in work/<match>/picture_times.json with the video's name and size. A match detected before this existed has no such
file and goes on being read as it was: its boxes belong to those pictures. FRC_PICTURE_TIMES=0 switches it off.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from functools import lru_cache

import numpy as np

PROBES, PIECE_S = 3, 8.0        # pieces looked at first, and their length
UNEVEN = 0.15                   # share of wrong steps between analysis frames from which a recording is uneven
W, H = 480, 120                 # size the field's part of the picture is made smaller to for the comparison
ROWS = (180, 660)               # that part, in rows of 1080
BEHIND = 6                      # how many source pictures the count may be ahead of or behind the file's clock
STEPS = np.arange(5)            # source pictures from one file frame to the next
PRIOR = np.array([1.2, 0.0, 1.2, 3.5, 6.0])
REACH = 24                      # file frames around its own place in which the picture for an analysis frame is looked for


def enabled() -> bool:
    return os.environ.get("FRC_PICTURE_TIMES", "").strip().lower() not in ("0", "off", "false", "no")


def changes(path, start_s: float = 0.0, length_s: float | None = None) -> np.ndarray:
    """How much each file frame differs from the one before (0 for the first), on small grey pictures of the field."""
    cut = ["-ss", f"{start_s:.3f}"] if start_s else []
    cmd = [shutil.which("ffmpeg") or "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-threads", "4", *cut, "-i", str(path), *(["-t", f"{length_s:.3f}"] if length_s else []),
           "-map", "0:v:0", "-an", "-sn", "-fps_mode", "passthrough", "-vf",
           f"crop=iw:ih*{(ROWS[1] - ROWS[0]) / 1080:.5f}:0:ih*{ROWS[0] / 1080:.5f},scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"]
    out, before, size = [], None, W * H
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while len(b := p.stdout.read(size)) == size:
            g = np.frombuffer(b, np.uint8).astype(np.float32)
            out.append(0.0 if before is None else float(np.maximum(np.abs(g - before) - 1.0, 0.0).mean()))
            before = g
    finally:
        p.stdout.close()
        code = p.wait()
    if code:
        raise RuntimeError(f"ffmpeg ended with {code} on {path}")
    return np.array(out)


def _usual(change: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(change over the usual change of a real step nearby, whether next to nothing moves there)"""
    n = len(change)
    z, quiet = np.ones(n), np.zeros(n, bool)
    for i in range(n):
        x = change[max(0, i - 20):i + 21]
        if len(x) > 6:
            x = x[x > 0.15 * np.partition(x, -6)[-6]]
        m = float(np.median(x)) if len(x) else 0.0
        quiet[i] = m < 0.02
        z[i] = change[i] / max(m, 1e-6)
    return z, quiet


def steps(change: np.ndarray, rate: float, source: float) -> tuple[np.ndarray, float]:
    """(source pictures from each file frame to the next, mean cost) for a source of `source` pictures a second in a file of `rate`."""
    n, (z, quiet) = len(change), _usual(change)
    base = np.round(source / rate * np.arange(n)).astype(int)
    off = np.arange(-BEHIND, BEHIND + 1)
    cost, back, total = np.where(off == 0, 0.0, 1e9), np.zeros((n, len(off)), np.int8), 0.0
    looks = np.array([0.0, 1.0, 1.9, 2.7, 3.6])
    for i in range(1, n):
        width = np.array([0.12, 0.34, 0.46, 0.58, 0.70]) * (3.0 if quiet[i] else 1.0)
        fit = np.minimum(((z[i] - looks) / width) ** 2 / 2, 8.0) + np.log(width / 0.22) + PRIOR
        d = base[i] - base[i - 1]
        ways = np.full((len(STEPS), len(off)), 1e9)
        for q, k in enumerate(STEPS):
            s = int(k - d)                     # the count's lead over the clock changes by this much
            a, b = max(0, -s), min(len(off), len(off) - s)
            if a < b:
                ways[q, a + s:b + s] = cost[a:b] + fit[q]
        back[i] = ways.argmin(0)
        cost = ways.min(0) + 0.02 * off ** 2
        low = cost.min()
        cost, total = cost - low, total + low
    b, out = int(cost.argmin()), np.zeros(n, int)
    for i in range(n - 1, 0, -1):
        out[i] = STEPS[back[i, b]]
        b -= out[i] - (base[i] - base[i - 1])
    return out, total / max(n, 1)


def times(change: np.ndarray, rate: float) -> np.ndarray:
    """The true time of every file frame, in file frames; whichever source rate explains the changes better."""
    st, _, source = min(((*steps(change, rate, s), s) for s in ((60.0, 30.0) if rate > 45 else (30.0,))), key=lambda r: r[1])
    c = np.cumsum(st) * rate / source
    return c - np.median(c - np.arange(len(c)))


def uneven(true: np.ndarray, k: int) -> float:
    """Share of the steps between analysis frames (every k-th file frame) that are wrong by more than half a file frame."""
    st = np.diff(true[::k])
    return float((np.abs(st - k) > 0.5).mean()) if len(st) else 0.0


def choose(true: np.ndarray, k: int) -> np.ndarray:
    """The file frame for every analysis frame: the one whose true time is nearest, of equals the one nearest to its own place."""
    n = len(true)
    out = np.empty(-(-n // k), int)
    for i in range(len(out)):
        g = i * k
        j = np.arange(max(0, g - REACH), min(n, g + REACH + 1))
        out[i] = j[np.argmin(np.abs(true[j] - g) + 1e-4 * np.abs(j - g))]
    return np.maximum.accumulate(out)


def measure(path, rate: float, frames: int, k: int) -> dict:
    """{"uneven": share in each probe, "picks": file frame per analysis frame, only for an uneven recording}"""
    length = frames / rate
    got = []
    for f in np.linspace(0.25, 0.75, PROBES):
        ch = changes(path, max(0.0, f * length - PIECE_S / 2), PIECE_S)
        if len(ch) > 2 * rate:
            got.append(round(uneven(times(ch, rate), k), 3))
    out = {"uneven": got}
    if got and float(np.median(got)) > UNEVEN:
        true = times(changes(path), rate)
        if abs(len(true) - frames) <= 2:
            out["picks"] = choose(true, k).tolist()
            out["wrong_steps"] = round(uneven(true, k), 3)
    return out


@lru_cache(maxsize=8)
def _known(match_id: str, video: str, size: int, k: int) -> np.ndarray | None:
    import cv2

    from .config import OUT_DIR, WORK_DIR, video_path
    from .video import open_video

    f = WORK_DIR / match_id / "picture_times.json"
    try:
        d = json.loads(f.read_text())
        assert (d["video"], d["bytes"], d["step"]) == (video, size, k)
    except (OSError, ValueError, KeyError, AssertionError):
        if (OUT_DIR / match_id / "detections.csv").exists():
            return None               # found on the pictures as they lie in the file
        cap = open_video(video_path(match_id))
        rate, frames = float(cap.get(cv2.CAP_PROP_FPS)), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        if not (rate > 0 and frames > 0):
            return None               # no video that can be opened: nothing to measure or to keep, whoever reads its pictures says so
        d = {"video": video, "bytes": size, "step": k, **measure(video_path(match_id), rate, frames, k)}
        if d.get("picks"):
            print(f"{match_id}: uneven recording ({d['wrong_steps']:.0%} of the steps between pictures are wrong), each picture is read at its true time", flush=True)
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            t = f.with_name(f".{f.name}.{os.getpid()}")
            t.write_text(json.dumps(d))
            os.replace(t, f)
        except OSError:
            pass                      # a folder that cannot be written: measured again next time
    p = d.get("picks")
    return np.array(p, int) if p else None


def picks(match_id: str) -> np.ndarray | None:
    """The file frame of every analysis frame, or None: every k-th frame, as for nearly every match."""
    from . import interlace
    from .config import video_frame_step, video_path

    if not enabled():
        return None
    p = video_path(match_id)
    try:
        if interlace.parts(match_id):
            return None               # its half pictures are undone with the file's neighbours: read as it lies
        size = p.stat().st_size
        try:
            k = video_frame_step(match_id)
        except RuntimeError:          # a file that is no video (its frame rate cannot be read)
            return _kept(match_id)
        return _known(match_id, p.name, size, k)
    except OSError:                   # no video any more: what was kept about it (kept sightings carry its mark)
        return _kept(match_id)


def _kept(match_id: str) -> np.ndarray | None:
    from .config import WORK_DIR

    try:
        p = json.loads((WORK_DIR / match_id / "picture_times.json").read_text()).get("picks")
    except (OSError, ValueError):
        return None
    return np.array(p, int) if p else None


def mark(match_id: str) -> dict:
    """For the keys of kept files: {} for a video read at every k-th frame, so that files kept before stay good."""
    import hashlib

    p = picks(match_id)
    return {} if p is None else {"picture_times": hashlib.sha256(p.astype("<i8").tobytes()).hexdigest()[:12]}
