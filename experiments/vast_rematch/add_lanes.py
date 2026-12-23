"""add_lanes.py <lanes folder> <lane> [<lane> ...]: more lanes on a machine whose run_lanes.py is already at work. On the rented machine, with nohup.

run_lanes.py knows only the lanes that were there when it started, and starting it twice would end the running lanes. This runs the new ones beside it, in the order given, each
as soon as fewer than --parallel lanes work (a lane works when it has a state.json or was started here, and no ENDED) and all its videos have arrived. The same steps as
run_lanes.py: the lane's own season queue, again (twice at most) when it broke off, then the pass over the first matches, then ENDED, so that bring_events.py brings it home.
make_roots.py must have made the lane's folder before. Lines go into run.log.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_lanes import BASE, here  # noqa: E402

PY = f"{BASE}/venv/bin/python"


def working(lanes: Path, mine: dict) -> int:
    """Lanes at work now: begun, not ended."""
    return sum(1 for q in lanes.glob("*/queue.json") if not (q.parent / "ENDED").exists() and ((q.parent / "state.json").exists() or q.parent.name in mine))


def run(root: Path, first: int, say) -> None:
    q = json.loads((root / "queue.json").read_text())
    env = {**os.environ, "PYTHONPATH": q["env"]["PYTHONPATH"], "PYTHONDONTWRITEBYTECODE": "1"}
    for n in range(3):
        (root / "HALTED").unlink(missing_ok=True)
        with open(root / "daemon.out", "a") as out:
            r = subprocess.run([PY, "-m", "frc_vision_scout.season_queue", "--root", str(root), "run"], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        s = json.loads((root / "state.json").read_text())
        if not r.returncode and not (root / "HALTED").exists():
            break
        say(f"{root.name}: broke off ({s.get('stopped_why')})" + ("; again" if n < 2 else ""))
    if first:
        say(f"{root.name}: first matches again")
        with open(root / "first.out", "a") as out:
            subprocess.run([PY, str(Path(__file__).resolve().parent / "first_matches.py"), str(root), "--first", str(first), "--at-once", "2"], stdout=out, stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL, env={**env, **{k: str(v) for k, v in q["env"].items()}})
    (root / "ENDED").write_text("")
    n, m = len(list((root / "staged").glob("*/*/frames.json"))), sum(len(e["matches"]) for e in q["events"])
    say(f"{root.name}: {n} of {m} matches, {s.get('stopped_why')}" + (f", left out: {s['left_out']}" if s.get("left_out") else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lanes", type=Path)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--first", type=int, default=12)
    a = ap.parse_args()

    def say(x: str) -> None:
        with open(a.lanes / "run.log", "a") as fh:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {x}\n")
    todo, mine = [a.lanes / n for n in a.names], {}
    for r in todo:
        if not (r / "queue.json").exists():
            raise SystemExit(f"{r}: no such lane, run make_roots.py first")
    say(f"waiting for a free place: {', '.join(a.names)}")
    while todo:
        r = next((r for r in todo if here(r)), None)
        if r and working(a.lanes, mine) < a.parallel:
            todo.remove(r)
            mine[r.name] = threading.Thread(target=run, args=(r, a.first, say))
            say(f"{r.name}: started beside the others")
            mine[r.name].start()
        time.sleep(5)
    for t in mine.values():
        t.join()


if __name__ == "__main__":
    main()
