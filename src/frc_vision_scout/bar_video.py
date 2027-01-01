"""The score bar's rows of every frame of a match video, without the rest of the picture (experiment 106; used by overlay.run).

The bar covers a tenth of the picture, but OpenCV turns every whole frame into colours. Here ffmpeg decodes the video, cuts the bar's rows out and
converts only those: the same pixels.

    FRC_BAR_VIDEO=0             off: every frame through OpenCV, as before
    FRC_BAR_DECODE=vaapi        decode on the video chip (/dev/dri/renderD128, or FRC_BAR_DEVICE); unset = the processor. On the home PC exact and
                                easier on the processor, but slower, because the pictures are copied back; not tried beside the models

frames() gives canonical pictures in which only the bar is right (rows ROWS); the same array every time. It raises Unusable when it cannot
promise the same pixels: no ffmpeg, a layout whose bar needs other rows, the first frames not equal to OpenCV's, an error or missing frames at the
end. The caller then reads the video as before."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

import cv2
import numpy as np

from . import config as cfg
from . import layout as LY

ROWS = (952, 1072)          # canonical rows that hold everything overlay.py looks at
CHECK, CHECK_MOST = 6, 300  # frames compared with OpenCV's: so many, and on until one has a picture in it (a black start proves nothing)
PICTURE = 20.0              # spread of the values from which a frame counts as a picture
THREADS = 4                 # of the decoder on the processor, as video.open_video


class Unusable(RuntimeError):
    pass


def enabled() -> bool:
    return os.environ.get("FRC_BAR_VIDEO", "").strip().lower() not in ("0", "off", "no", "false")


def plan(spec) -> tuple[int, int, list]:
    """(first row, last row + 1, [(canonical box, source box)]) of the frame rows that hold the bar; the list is empty when it is drawn in place."""
    geo = LY.source_geometry(spec)
    if geo is None:
        return *ROWS, []
    more = LY.more_boxes(spec)
    if set(geo) != set(LY.CANON) and not more:
        raise Unusable("a bar with other fields")
    paste = [(LY.CANON[k], geo[k]) for k in LY.PASTE_ORDER if k in geo] + more
    y0, y1 = min(r[1] for _, r in paste), max(r[3] for _, r in paste)
    return y0 - y0 % 2, min(1080, y1 + y1 % 2), paste


def canvas(strip: np.ndarray, y0: int, paste: list, out: np.ndarray) -> None:
    """layout.normalise's bar, from the rows y0.. of a frame."""
    for (cx0, cy0, cx1, cy1), (sx0, sy0, sx1, sy1) in paste:
        out[cy0:cy1, cx0:cx1] = LY._resize(strip[sy0 - y0:sy1 - y0, sx0:sx1], cx1 - cx0, cy1 - cy0)


def command(path, y0: int, y1: int, step: int) -> list[str]:
    how = os.environ.get("FRC_BAR_DECODE", "").strip().lower()
    if how not in ("", "cpu", "vaapi"):
        raise ValueError(f"FRC_BAR_DECODE={how!r}: use vaapi or cpu")
    hw = ["-hwaccel", "vaapi", "-hwaccel_device", os.environ.get("FRC_BAR_DEVICE") or "/dev/dri/renderD128"] if how == "vaapi" else ["-threads", str(THREADS)]
    pick = f"select='not(mod(n,{step}))'," if step > 1 else ""
    return [shutil.which("ffmpeg") or "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", *hw, "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-fps_mode", "passthrough",
            "-vf", f"{pick}format=yuv420p,crop=1920:{y1 - y0}:0:{y0},scale=flags=bicubic,format=bgr24", "-f", "rawvideo", "-"]


def frames(match_id: str):
    """(analysis frame, canonical picture with only the bar in it) of the whole video."""
    from .picture_times import picks
    from .video import open_video, video_frame_step

    path, k = cfg.video_path(match_id), video_frame_step(match_id)
    if picks(match_id) is not None:
        raise Unusable("an uneven recording: its pictures are chosen one by one")
    y0, y1, paste = plan(LY.match_spec(match_id))
    cap, first = open_video(path), []
    size = tuple(getattr(cap, "native", None) or (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    try:
        if size != (1920, 1080):
            raise Unusable(f"a video of {size[0]} x {size[1]}")
        i, shown = 0, False
        while i < CHECK_MOST * k and not (shown and len(first) >= CHECK):
            ok, fr = cap.read()
            if not ok:
                break
            if i % k == 0:
                first.append(fr[y0:y1].copy())
                shown = shown or bool(all(first[-1][::4, ::8, c].std() > PICTURE for c in range(3)))
            i += 1
        if not shown:
            raise Unusable("no picture at the start to compare with OpenCV's")
    finally:
        cap.release()
    picture = np.zeros((1080, 1920, 3), np.uint8)
    strip = np.empty((y1 - y0, 1920, 3), np.uint8) if paste else picture[y0:y1]
    into, n, p = memoryview(strip).cast("B"), 0, None
    with tempfile.TemporaryFile() as err:
        try:
            try:
                p = subprocess.Popen(command(path, y0, y1, k), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err, bufsize=0)
            except OSError as e:
                raise Unusable(f"no ffmpeg ({e})") from e
            while True:
                got = 0
                while got < len(into):
                    m = p.stdout.readinto(into[got:])
                    if not m:
                        break
                    got += m
                if got < len(into):
                    break
                if n < len(first) and not np.array_equal(strip, first[n]):
                    raise Unusable(f"frame {n} is not the picture OpenCV gives")
                if paste:
                    canvas(strip, y0, paste, picture)
                yield n, picture
                n += 1
            code = p.wait()
            err.seek(0)
            said = err.read(300).decode(errors="replace").strip()
            if code or said or got or n < len(first) or abs(n * k - total) > max(2, k):
                raise Unusable(f"ffmpeg ended with {code} after {n * k} of {total} frames: {said or 'no message'}")
        finally:
            if p is not None:
                p.kill()
                p.stdout.close()
                p.wait()
