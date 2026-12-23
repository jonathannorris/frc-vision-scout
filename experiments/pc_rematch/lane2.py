"""lane2.py queue <event[+event]> [match,...] | take <event[+event]>: on the PC. The second lane (~/frc-rematch2): score bars and the detector's pass of a coming event, ahead of the first lane.

queue: its queue.json: the first lane's own entry, settings and code, held for good ("hold") with "ahead": the season queue then does copying, score bars, detector and alliance views, and waits.
take:  what it finished goes into the first lane's data folder (a rename on the same disk). Only while the first lane does not work on that event; a match the first lane has
       detected itself is left as it is there. Matches not finished here are left out: the first lane does them."""
import json, os, shutil, sys
from pathlib import Path

H = Path.home(); A, B = H / "frc-rematch", H / "frc-rematch2"; DONE = ("ok", "adopted", "skipped")


def queue(ev: str, only=None) -> None:
    q = json.loads((A / "queue.json").read_text()); E = [dict(next(x for x in q["events"] if x["event"] == v)) for v in ev.split("+")]; q.pop("hold", None)
    if only: E[0]["matches"] = only
    for e in E: e.update(hold="GO_never", ahead=True, pack=False)
    q.update(events=E, lock=str(B / "gpu-lock"), packs_to=None, gpu_pause_s=0, hold_max_s=2400, min_mem_gb=2.0); q["env"] = {**q["env"], "FRC_GPU_SHARED": 1, "MALLOC_ARENA_MAX": 2}
    m = B / "data/work/models"; m.parent.mkdir(parents=True, exist_ok=True)
    if not m.exists(): m.symlink_to(A / "data/work/models")
    (B / "queue.json").write_text(json.dumps(q, indent=1)); print(ev, sum(len(e["matches"]) for e in E), "matches ahead")


def ok(d: Path) -> bool:
    """Its score bar is read (with the camera fit); the detector's pass too, or not at all: the first lane then does that."""
    try: s = json.loads((d / "status.json").read_text())["stages"]
    except (OSError, ValueError, KeyError): return False
    if not all((s.get(k) or {}).get("status") in DONE for k in ("overlay", "calibration")) or not (d / "overlay.csv").exists(): return False
    one = ((s.get("detect") or {}).get("result") or {}).get("one_pass") or {}
    return (s.get("detect") or {}).get("status") not in DONE or one.get("views") in ("ok", "layout has none") and (d / "detections.csv").exists()


def take(ev: str) -> None:
    n = kept = left = 0
    for d in sorted((B / "data/out").glob(f"{ev}_*")):
        m, a = d.name, A / "data/out" / d.name
        if not ok(d): left += 1; continue
        if ((json.loads((a / "status.json").read_text())["stages"].get("detect") or {}).get("status") if (a / "status.json").exists() else None) in DONE: kept += 1; continue
        for k in ("work", "out"):                 # out last: its status.json is what makes the match count
            dst = A / "data" / k / m
            if dst.exists(): shutil.rmtree(dst)   # the first lane's copy of the same starting files
            os.rename(B / "data" / k / m, dst)
        n += 1
    os.sync(); print(f"{ev}: {n} matches taken over, {kept} the first lane had itself, {left} not finished here")


if __name__ == "__main__":
    (queue(sys.argv[2], sys.argv[3].split(",") if len(sys.argv) > 3 else None) if sys.argv[1] == "queue" else [take(v) for v in sys.argv[2].split("+")])
