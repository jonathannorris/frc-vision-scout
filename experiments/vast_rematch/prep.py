"""prep.py <lane folder> [--procs 3] [--stream HOURS]: score bars and detections of a lane's matches by several processes side by side, before the lane's queue starts. On the rented machine.

A match's score bar and detections depend on that match alone, so the result is the queue's own (proven byte for byte on two matches, experiment 101); naming and everything after
stay with the queue: one lane, in playing order. The same command, settings and environment as season_queue.fresh() uses. --stream: work begins with the videos that have
arrived and goes on waiting for the others for so many hours. Run it again without --stream before run_lanes.py: what is done is skipped.
"""
import argparse
import subprocess
import threading
import time
from pathlib import Path


def main() -> int:
    from frc_vision_scout import season_queue as SQ

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--stream", type=float, default=0)
    ap.add_argument("--videos", type=Path, default=Path("/root/fvs/videos"))
    a = ap.parse_args()
    q = SQ.Queue(a.root)
    lock, taken, t0 = threading.Lock(), set(), time.time()
    (q.root / "logs").mkdir(parents=True, exist_ok=True)
    env, event = {}, {}                               # of each match: an entry's own settings ("env") count for its matches only
    for ev in q.cfg["events"]:
        q.ev = ev
        q.seed(ev)
        if q.fits_open(ev):
            raise SystemExit(f"camera fits to look at: {q.fits_open(ev)[:5]}")
        env[q.rid(ev)] = q.env(True, {"FRC_ONE_PASS": "1" if q.cfg["one_pass"] else "0"})
        event.update(dict.fromkeys(q.matches(ev), q.rid(ev)))
    ms = [m for ev in q.cfg["events"] for m in q.matches(ev)]

    def done(m):
        return q.ok(m, "overlay", "calibration", "detect")

    def more():
        """The next matches in playing order; [] when none is left, None to wait for videos."""
        with lock:
            here = {v.stem for v in a.videos.glob("*/*") if v.suffix in (".mp4", ".webm", ".mkv", ".mov")}
            free = [m for m in ms if m not in taken and not done(m) and not q.left_out(m)]
            got = [m for m in free if m in here]
            got = [m for m in got if event[m] == event[got[0]]][:min(4, -(-len(free) // a.procs))]      # one process, one event's settings; small groups at the end, so that no process stands idle
            if free and not got and time.time() - t0 < a.stream * 3600:
                return None
            taken.update(got)
            return got

    def work(n):
        while (g := more()) != []:
            if g is None:
                time.sleep(10)
                continue
            for _ in range(2):                        # a match that failed once is tried again, as the queue does
                g = [m for m in g if not done(m)]
                if g:
                    with open(q.root / "logs" / f"prep{n}.log", "a") as fh:
                        subprocess.run(["nice", "-n", "10", *q.batch("run", "--identity", "--until", "detect", "--workers", "2", "--threads-per-worker", "2", "--detect-device", "cuda:0",
                                                                     "--matches", *g)], env=env[event[g[0]]], cwd=q.root, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            print(time.strftime("%H:%M:%S"), f"{sum(map(done, ms))} of {len(ms)} detected, {time.time() - t0:.0f} s", flush=True)

    pool = [threading.Thread(target=work, args=(n,)) for n in range(a.procs)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    left = [m for m in ms if not done(m)]
    print("left for the queue:", left or "none", f"{time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
