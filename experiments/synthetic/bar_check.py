"""Can the pipeline's own bar reader read the bar this folder draws?

The simulated broadcast frame carries a score bar drawn by broadcast.py. The pipeline reads the real bar by matching
each digit against shapes cut from real broadcasts (frc_vision_scout.overlay, used here read-only), so a digit drawn
in the wrong shape is misread: in the fifth match the large 3 and 5 came back as 8 and 6. This draws the bar for a
spread of values, or takes frames from a finished video, reads them with that reader, and counts what came back right.

    uv run python experiments/synthetic/bar_check.py                         # every digit in every cell, drawn fresh
    uv run python experiments/synthetic/bar_check.py --job <job folder> --step 10       # the job's own values, through H.264
    uv run python experiments/synthetic/bar_check.py --job <job folder> --video <final/broadcast.mp4> --step 30
    uv run python experiments/synthetic/bar_check.py --job <job folder> --stills <render folder>/final   # full_<i>.png stills
        [--fill-clock]       check against the clock finish.py --fill-clock draws (taken by itself when the video's
                             folder has a truth.json that records it)

With a job it also checks the clock the bar shows: a clock standing still inside auto or teleop for more than 2 s, as
when the real match's bar reading stops early, is reported as CLOCK HELD even though the reader reads the held value
right; and how many frames are more than 1 s off the match's own events (auto and teleop counting down over each
period's length in the video), which also counts a cut or jump in the real recording.

A job with another broadcast layout (job["layout"], broadcast.LAYOUTS) is read the way the pipeline reads that
broadcast: each frame first goes through frc_vision_scout.layout.normalise with the layout's pipeline setting (the
championship's bar at the top, blue on the left). A playoff bar's team cells hold the alliances' names, which the
pipeline does not read: its team numbers are not checked.
"""
from __future__ import annotations

import argparse
import json
import math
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

def canonical(fr: np.ndarray, job: dict) -> np.ndarray:
    """The frame as the pipeline's reader sees it: a layout other than Ontario's normalised as the pipeline does."""
    if (job.get("overlay") or {}).get("bar_style") == "large_top":
        from frc_vision_scout import layout as LY
        return LY.normalise(fr, LY.spec_from(dict(bar="large_top", field_y0=0, end_views=True)))
    if not job.get("layout"):
        return fr
    from frc_vision_scout import layout as LY
    return LY.normalise(fr, LY.spec_from(BC.LAYOUTS[job["layout"]]["pipeline"]))


def teams_read(job: dict) -> bool:
    if (job.get("overlay") or {}).get("playoff_style"):
        return False
    return not (job.get("layout") and BC.LAYOUTS[job["layout"]]["bar"].get("style") == "playoff"
                and (job.get("overlay") or {}).get("alliance_names"))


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


def load_job(job_dir: Path, extend: bool) -> dict:
    job = json.loads((job_dir / "job.json").read_text())
    if extend:
        import clock_fill as CF
        rec = CF.fill(job) or {}
        print(f"--fill-clock: {len(rec.get('gaps', []))} gaps, {rec.get('frames_changed', 0)} frames filled; shift: {rec.get('shift')}")
    return job


def encoded(job_dir: Path, step: int, out: Path, extend: bool = False) -> None:
    """The bar for every step-th frame of the job, over a noisy picture, encoded the way finish.py encodes (libx264, crf 23)."""
    job = load_job(job_dir, extend)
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


def from_video(job_dir: Path, video: Path, step: int, frames=None, job=None, extend: bool = False) -> None:
    if job is None:
        tp = video.parent / "truth.json"
        if not extend and tp.exists() and '"bar_clock"' in tp.read_text():
            print(f"{tp} records finish.py --fill-clock: checking against the filled clock")
            extend = True
        job = load_job(job_dir, extend)
    checked = []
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
            checked.append((frames[i], s["timer_s"]))
            fr = canonical(fr, job)
            compare(read_frame_values(fr, clf), s, tally, wrong, i)
            distances(fr, clf)
            got = read_teams(fr, clf) if teams_read(job) else {"red": [], "blue": []}
            for al in ("red", "blue"):
                for want, g in zip((job["overlay"].get("teams") or {}).get(al, []), got[al]):
                    teams_n += 1
                    teams_ok += int(g is not None and int(g) == int(want))
        i += 1
    report(tally, wrong, f"{video.name}, every {step}th of {i} frames" + (f", layout {job['layout']}" if job.get("layout") else ""))
    print(f"  team numbers: {teams_ok} of {teams_n} right" if teams_read(job) else
          "  team numbers: not read (a playoff bar: the team cells hold the alliances' names, the pipeline reads none)")
    clock_report(job, checked)


def from_stills(job_dir: Path, folder: Path) -> None:
    """The finished stills (full_<i>.png, i the job's frame index), each read as the pipeline reads a frame."""
    job = load_job(job_dir, False)
    clf = GlyphClassifier()
    tally, wrong, teams_ok, teams_n = {}, [], 0, 0
    for p in sorted(folder.glob("full_[0-9]*.png")):
        i = int(p.stem.split("_")[1])
        s = BC.state(job, job["source_frames"][i])
        fr = canonical(cv2.imread(str(p)), job)
        read = read_frame_values(fr, clf)
        compare(read, s, tally, wrong, i)
        distances(fr, clf)
        got = read_teams(fr, clf) if teams_read(job) else {"red": [], "blue": []}
        for al in ("red", "blue"):
            for want, g in zip((job["overlay"].get("teams") or {}).get(al, []), got[al]):
                teams_n += 1
                teams_ok += int(g is not None and int(g) == int(want))
        print(f"  {p.name}: " + ", ".join(f"{k} {read.get(k)} (drawn {s.get(k)})" for k in CELLS if s.get(k) is not None)
              + (f"; teams {got}" if teams_read(job) else ""))
    report(tally, wrong, f"{folder}, {len(list(folder.glob('full_[0-9]*.png')))} stills" + (f", layout {job['layout']}" if job.get("layout") else ""))
    print(f"  team numbers: {teams_ok} of {teams_n} right" if teams_read(job) else
          "  team numbers: not read (a playoff bar: the team cells hold the alliances' names, the pipeline reads none)")


def events_clock(job: dict, f: int):
    """The clock the match's events say at source frame f: auto counts 0:20 and teleop 2:20 down from the period's start
    to its end, spread over the period's length in this video (a real match's clock can run a few percent off the
    video's frames: McMaster qm47's teleop is 142.5 s of video for 140 s on the clock); None between."""
    ev = (job.get("overlay") or {}).get("events") or {}
    if not ev:
        return None
    for a, b, top in ((ev["match_start"], ev["auto_end"], 20), (ev["teleop_start"], ev["match_end"], 140)):
        if a <= f <= b and b > a:
            return min(max(math.ceil(top * (b - f) / (b - a)), 0), top)
    return None


def clock_report(job: dict, checked: list) -> None:
    """checked: (source frame, clock the bar shows). Frames more than a second off the events' clock, and the longest run."""
    off = [(f, t, events_clock(job, f)) for f, t in checked]
    off = [(f, t, e) for f, t, e in off if e is not None]
    bad = [f for f, t, e in off if t is None or abs(int(t) - e) > 1]
    runs, cur = [], []
    for f, t, e in off:
        if t is None or abs(int(t) - e) > 1:
            cur.append(f)
        elif cur:
            runs.append(cur); cur = []
    if cur:
        runs.append(cur)
    longest = max(runs, key=lambda r: r[-1] - r[0]) if runs else None
    fps = float(job["fps"])
    print(f"  clock against the match's events: {len(bad)} of {len(off)} checked frames more than 1 s off"
          + (f"; longest stretch source frames {longest[0]}-{longest[-1]} ({(longest[-1] - longest[0]) / fps:.0f} s)"
             f" (a cut or jump in the real recording also shows here)" if bad else ""))
    # the verdict: the clock standing still inside auto or teleop for more than 2 s (it changes every second)
    hold, start, prev = (0, None, None), None, None
    for f, t, e in off:
        if prev is not None and t is not None and t == prev[1] and f - prev[0] <= 2 * fps:
            if f - start > hold[0]:
                hold = (f - start, start, f)
        else:
            start = f
        prev = (f, t)
    print(f"  clock standing still inside auto or teleop: longest {hold[0] / fps:.1f} s"
          + (f" at source frames {hold[1]}-{hold[2]} -- CLOCK HELD" if hold[0] > 2 * fps else " (none over 2 s)"))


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
    ap.add_argument("--stills", help="a final folder of full_<i>.png stills, read one by one")
    ap.add_argument("--step", type=int, default=30)
    ap.add_argument("--jpeg", type=int, default=0, help="for drawn frames: also pass them through a JPEG of this quality")
    ap.add_argument("--fill-clock", "--extend-clock", dest="extend_clock", action="store_true",
                    help="the clock as finish.py --fill-clock draws it")
    a = ap.parse_args()
    if a.stills:
        from_stills(Path(a.job), Path(a.stills))
    elif a.video:
        from_video(Path(a.job), Path(a.video), a.step, extend=a.extend_clock)
    elif a.job:
        with tempfile.TemporaryDirectory() as td:
            encoded(Path(a.job), a.step, Path(td) / "bars.mp4", a.extend_clock)
    else:
        drawn(a.jpeg or None)
