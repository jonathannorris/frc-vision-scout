"""run_lanes.py <folder of the lanes> [--parallel 3] [--only a,b]: run the lanes, so many at once, the longest first. On the rented machine.

Start it with nohup; it survives a lost connection. Start it again after a break: every lane goes on at the stage it had reached
(season_queue). When a lane's events are finished, the first matches of each are named again with the event's own photos (first_matches.py, --first 0 = not); only then is the
lane counted as ended. A lane starts when all its videos are there, so the videos of later events can be sent while the first ones run. Writes <folder>/run.log, <folder>/usage.csv (every 2 s: GPU %, GPU memory MB, watts, CPU cores in use) and, when all
lanes have ended, <folder>/DONE with one line per lane.
"""
import argparse
import fcntl
import json
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

BASE = Path(os.environ.get("FVS_BASE", "/root/fvs"))


def here(root: Path) -> bool:
    """Every video this lane needs has arrived (remote.py gives a file its name only when it is whole)."""
    have = {p.stem for p in (BASE / "videos").glob("*/*") if p.suffix in (".webm", ".mp4", ".mkv", ".mov")}
    return all(m in have for e in json.loads((root / "queue.json").read_text())["events"] for m in e["matches"])


def alone():
    """The handle that marks this run, or None when another run_lanes.py works on this machine. Alone, it first ends what a killed run left behind:
    GPU workers outlive a killed parent and keep 3 GB of memory and their share of the card each."""
    fh = open(BASE / ".run_lanes.lock", "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    subprocess.run(["pkill", "-9", "-f", f"^{BASE}/venv/bin/python .*(multiprocessing|frc_vision_scout)"])
    return fh


def cpu_used() -> float:
    """Seconds of processor time this container has used (cgroup 2 or 1), 0 when it does not say."""
    try:
        return int(next(x for x in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines() if x.startswith("usage_usec")).split()[1]) / 1e6
    except (OSError, StopIteration):
        pass
    try:
        return int(Path("/sys/fs/cgroup/cpuacct/cpuacct.usage").read_text()) / 1e9
    except OSError:
        return 0.0


def sample(path: Path, stop: threading.Event) -> None:
    c, t = cpu_used(), time.time()
    with open(path, "a") as fh:
        while not stop.wait(2.0):
            r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,power.draw", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True).stdout.strip().replace(" ", "")
            c2, t2 = cpu_used(), time.time()
            fh.write(f"{t2:.0f},{r},{(c2 - c) / (t2 - t):.1f}\n")
            fh.flush()
            c, t = c2, t2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("lanes", type=Path)
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--only", default="", help="lane names, with commas")
    ap.add_argument("--first", type=int, default=12, help="so many first matches of an event are named again when it is finished")
    a = ap.parse_args()
    mark = alone()                                    # held until this process ends
    if mark is None:
        raise SystemExit("another run_lanes.py works on this machine: nothing touched")
    want = [x for x in a.only.split(",") if x]
    roots = [p.parent for p in a.lanes.glob("*/queue.json") if not want or p.parent.name in want]
    size = {r: sum(len(e["matches"]) for e in json.loads((r / "queue.json").read_text())["events"]) for r in roots}
    todo, running, ended, again = sorted(roots, key=lambda r: (-size[r], r.name)), {}, [], {}
    second: dict = {}
    (a.lanes / "DONE").unlink(missing_ok=True)
    log = open(a.lanes / "run.log", "a")

    def say(x: str) -> None:
        log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {x}\n")
        log.flush()

    stop = threading.Event()
    threading.Thread(target=sample, args=(a.lanes / "usage.csv", stop), daemon=True).start()
    # the queue's own program comes from the lane's version of the code, like the steps it starts
    env = lambda r: {**os.environ, "PYTHONPATH": json.loads((r / "queue.json").read_text())["env"]["PYTHONPATH"], "PYTHONDONTWRITEBYTECODE": "1"}      # noqa: E731
    py = f"{BASE}/venv/bin/python"
    say(f"{len(todo)} lanes, {sum(size.values())} matches, {a.parallel} at once")
    t0 = time.time()
    while todo or running:
        while len(running) < a.parallel and (r := next((x for x in todo if here(x)), None)):
            todo.remove(r)
            (r / "ENDED").unlink(missing_ok=True)
            shutil.rmtree(r / "gpu-lock", ignore_errors=True)      # the lane's own; left over when its machine was lost (only this lane uses it)
            out = open(r / "daemon.out", "a")
            running[subprocess.Popen([py, "-m", "frc_vision_scout.season_queue", "--root", str(r), "run"], stdout=out,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env(r))] = r
            say(f"{r.name}: started")
        time.sleep(1)
        for p in [p for p in running if p.poll() is not None]:
            r = running.pop(p)
            s = json.loads((r / "state.json").read_text())
            full = [m for m, why in (s.get("left_out") or {}).items() if "out of memory" in why.lower()]
            if r not in second and (full or p.returncode or (r / "HALTED").exists()) and again.get(r, 0) < 2:      # the card was full, or the lane broke off: once more, from where it stood
                again[r] = again.get(r, 0) + 1
                s["left_out"] = {m: w for m, w in (s.get("left_out") or {}).items() if m not in full}
                s["tries"] = {k: v for k, v in s.get("tries", {}).items() if k.split("|")[0] not in full}
                s["events_done"] = {k: v for k, v in s.get("events_done", {}).items() if not set(full) & set(v.get("left_out", {}))}
                (r / "state.json").write_text(json.dumps(s, indent=1))
                (r / "HALTED").unlink(missing_ok=True)
                todo.append(r)
                say(f"{r.name}: again ({s.get('stopped_why')}; card full for {len(full)} matches)")
                continue
            if a.first and r not in second:      # no video, no card: two at a time beside the other lanes
                second[r] = f"{r.name}: {s.get('stopped_why')}"
                q = json.loads((r / "queue.json").read_text())
                running[subprocess.Popen([py, str(Path(__file__).resolve().parent / "first_matches.py"), str(r), "--first", str(a.first), "--at-once", "2"], stdout=open(r / "first.out", "a"),
                                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, **{k: str(v) for k, v in q["env"].items()}, "PYTHONDONTWRITEBYTECODE": "1"})] = r
                say(f"{r.name}: first matches again")
                continue
            if a.first and p.returncode:         # the events themselves are finished; what this pass did not reach stays as it was
                say(f"{r.name}: the pass over the first matches broke off ({p.returncode}), see first.out")
            (r / "ENDED").write_text("")          # bring_events.py takes the lane's events home from here on
            n = len(list((r / "staged").glob("*/*/frames.json")))
            line = f"{r.name}: {n} of {size[r]} matches, {s.get('stopped_why')}" + (f", left out: {s['left_out']}" if s.get("left_out") else "")
            ended.append(line)
            say(line)
    stop.set()
    say(f"all lanes ended after {time.time() - t0:.0f} s")
    (a.lanes / "DONE").write_text("\n".join(ended) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
