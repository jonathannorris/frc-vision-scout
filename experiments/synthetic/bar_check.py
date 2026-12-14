"""Can the pipeline's own bar reader read the bar this folder draws?

The simulated broadcast frame carries a score bar drawn by broadcast.py. The pipeline reads the real bar by matching
each digit against shapes cut from real broadcasts (frc_vision_scout.overlay, used here read-only), so a digit drawn
in the wrong shape is misread: in the fifth match the large 3 and 5 came back as 8 and 6. This draws the bar for a
spread of values, or takes frames from a finished video, reads them with that reader, and counts what came back right.

    uv run python experiments/synthetic/bar_check.py                         # every digit in every cell, drawn fresh
    uv run python experiments/synthetic/bar_check.py --job <job folder> --step 10       # the job's own values, through H.264
    uv run python experiments/synthetic/bar_check.py --job <job folder> --video <final/broadcast.mp4> --step 30
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import broadcast as BC  # noqa: E402
from frc_vision_scout.overlay import REGIONS, REJECT_DIST, TEAM_SLOTS, GlyphClassifier, read_frame_values, read_teams  # noqa: E402

CELLS = ("red_score", "blue_score", "timer_s", "shift_num", "shift_total", "shift_timer_s", "red_fuel", "red_fuel_target",
         "blue_fuel", "blue_fuel_target")


def frame_of(job: dict, s: dict, rng) -> np.ndarray:
    """The bars for state s over a noisy mid-grey picture, as the reader gets it (BGR)."""
    back = np.clip(rng.normal(110, 25, (BC.H, BC.W, 3)), 0, 255).astype(np.uint8)
    bars = np.asarray(BC.bars(job, s)).astype(np.float32)
    a = bars[:, :, 3:4] / 255.0
    rgb = (bars[:, :, :3] * a + back * (1 - a)).astype(np.uint8)
    return rgb[:, :, ::-1].copy()


DIST: dict = {}


def distances(fr: np.ndarray, clf) -> None:
    """How far each cell's worst digit is from the reader's nearest template (it gives up on a cell above 0.30)."""
    for name, (rect, mode, kind) in REGIONS.items():
        x0, y0, x1, y1 = rect
        DIST.setdefault(name, []).append(clf._read(fr[y0:y1, x0:x1], mode, kind)[1])
    for side, slots in TEAM_SLOTS.items():
        for x0, y0, x1, y1 in slots:
            DIST.setdefault("team", []).append(clf._read(fr[y0:y1, x0:x1], "w", "team")[1])


def compare(read: dict, s: dict, tally: dict, wrong: list, where) -> None:
    for k in CELLS:
        want = s.get(k)
        if want is None:
            continue
        got = read.get(k)
        got = None if got is None or (isinstance(got, float) and np.isnan(got)) else int(got)
        t = tally.setdefault(k, [0, 0, 0])            # right, wrong, unread
        if got is None:
            t[2] += 1
        elif got == int(want):
            t[0] += 1
        else:
            t[1] += 1
        if got != int(want) and len(wrong) < 40:
            wrong.append((where, k, int(want), got))


def drawn(jpeg: int | None) -> None:
    rng = np.random.default_rng(1)
    clf = GlyphClassifier()
    tally, wrong, teams_ok, teams_n = {}, [], 0, 0
    job = dict(overlay=dict(title="Test event", label="Qualification 1 of 2", teams=dict(red=[], blue=[])))
    for n in range(400):
        t = int(rng.integers(0, 141))
        s = dict(red_score=int(rng.integers(0, 700)), blue_score=int(rng.integers(0, 700)), timer_s=t,
                 shift_num=int(rng.integers(1, 7)), shift_total=6, shift_timer_s=int(rng.integers(0, 31)),
                 red_fuel=int(rng.integers(0, 600)), red_fuel_target=int(rng.choice([240, 360])),
                 blue_fuel=int(rng.integers(0, 600)), blue_fuel_target=int(rng.choice([240, 360])), red_arrow=bool(n % 2), blue_arrow=bool(n % 3))
        if n < 12:                                     # every digit in every place of the big cells at least once
            dgt = "0123456789"[n % 10]
            s.update(red_score=int(dgt * 3) if dgt != "0" else 100, blue_score=int((dgt + "35")[:3]) if dgt != "0" else 305,
                     timer_s=[5, 15, 25, 35, 45, 55, 63, 113, 133, 139, 53, 59][n])
        job["overlay"]["teams"] = dict(red=[int(rng.integers(1, 11999)) for _ in range(3)], blue=[int(rng.integers(1, 11999)) for _ in range(3)])
        fr = frame_of(job, s, rng)
        if jpeg:
            fr = cv2.imdecode(cv2.imencode(".jpg", fr, [cv2.IMWRITE_JPEG_QUALITY, jpeg])[1], cv2.IMREAD_COLOR)
        compare(read_frame_values(fr, clf), s, tally, wrong, n)
        distances(fr, clf)
        got = read_teams(fr, clf)
        for al in ("red", "blue"):
            for want, g in zip(job["overlay"]["teams"][al], got[al]):
                teams_n += 1
                teams_ok += int(g is not None and int(g) == want)
    report(tally, wrong, f"400 drawn frames{f', JPEG quality {jpeg}' if jpeg else ''}")
    print(f"  team numbers: {teams_ok} of {teams_n} right")


def encoded(job_dir: Path, step: int, out: Path) -> None:
    """The bar for every step-th frame of the job, over a noisy picture, encoded the way finish.py encodes (libx264, crf 23)."""
    job = json.loads((job_dir / "job.json").read_text())
    rng = np.random.default_rng(2)
    pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{BC.W}x{BC.H}", "-framerate", "30",
                           "-i", "-", "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    back = np.clip(rng.normal(110, 25, (BC.H, BC.W, 3)), 0, 255).astype(np.uint8)
    for f in job["source_frames"][::step]:
        bars = np.asarray(BC.bars(job, BC.state(job, f))).astype(np.float32)
        a = bars[:, :, 3:4] / 255.0
        pr.stdin.write((bars[:, :, 2::-1] * a + np.roll(back, int(rng.integers(0, 40)), axis=1) * (1 - a)).astype(np.uint8).tobytes())
    pr.stdin.close()
    pr.wait()
    from_video(job_dir, out, 1, frames=job["source_frames"][::step], job=job)


def from_video(job_dir: Path, video: Path, step: int, frames=None, job=None) -> None:
    job = job or json.loads((job_dir / "job.json").read_text())
    clf = GlyphClassifier()
    tally, wrong, teams_ok, teams_n = {}, [], 0, 0
    frames = frames or job["source_frames"]
    cap = cv2.VideoCapture(str(video))
    i = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % step == 0:
            s = BC.state(job, frames[i])
            compare(read_frame_values(fr, clf), s, tally, wrong, i)
            distances(fr, clf)
            got = read_teams(fr, clf)
            for al in ("red", "blue"):
                for want, g in zip((job["overlay"].get("teams") or {}).get(al, []), got[al]):
                    teams_n += 1
                    teams_ok += int(g is not None and int(g) == int(want))
        i += 1
    report(tally, wrong, f"{video.name}, every {step}th of {i} frames")
    print(f"  team numbers: {teams_ok} of {teams_n} right")


def report(tally: dict, wrong: list, title: str) -> None:
    print(title)
    for k, (r, w, u) in tally.items():
        print(f"  {k:18s} right {r:5d}   wrong {w:4d}   unread {u:4d}")
    for row in wrong[:12]:
        print("   ", row)
    print(f"  worst digit's distance from the reader's templates (unread above {REJECT_DIST}): " +
          ", ".join(f"{k} mean {np.mean(v):.2f} max {np.max(v):.2f}" for k, v in DIST.items()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--job")
    ap.add_argument("--video")
    ap.add_argument("--step", type=int, default=30)
    ap.add_argument("--jpeg", type=int, default=0, help="for drawn frames: also pass them through a JPEG of this quality")
    a = ap.parse_args()
    if a.video:
        from_video(Path(a.job), Path(a.video), a.step)
    elif a.job:
        with tempfile.TemporaryDirectory() as td:
            encoded(Path(a.job), a.step, Path(td) / "bars.mp4")
    else:
        drawn(a.jpeg or None)
