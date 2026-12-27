"""make_lanes.py: from the season queue's own list to one lanes file and one folder of inputs per rented machine. On the Mac.

  make_lanes.py --queue queue.json --machines 5 --to DIR [--entries 2026ontor,2026onbar,...] [--done DIR] [--seeds]

--queue    the home PC's queue.json (copy it here first); every entry becomes one lane with the entry's own matches and settings
--entries  only these (an entry goes by its "run", else its event key); default: all
--done     a folder with staged matches (<entry>/<match>/frames.json) that are not done again
--seeds    also copy each entry's inputs (match.json, score bar, camera fit: about 1 MB a match) from the PC, read only

Written: DIR/m1.json, m2.json, ... and DIR/m1/seeds/<entry>/<match>/. An event stays whole on one machine, because its matches are compared
with the photos of the matches before them. The events are dealt out largest first, to the machine with the least to do.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

PC = os.environ.get("FVS_PC") or "frc-pc"      # the PC's name in the ssh settings
SEED = ("match.json overlay.csv overlay_summary.json calibration.json status.json calibration_batch.json calibration_reuse_check.json landmarks.json "
        "landmark_picks.json no_show_checks.json bumper_reads.json other_camera.json").split()      # season_queue.SEED_FILES and the small SEED_OPTIONAL
DROP = {"pack", "seed_from", "note", "hold", "ahead", "overlap_group", "keep_folders"}


def rid(e: dict) -> str:
    return e.get("run") or e["event"]


def pull(entry: str, src: str, matches: list[str], to: Path) -> int:
    """The small input files of these matches from the PC (its folders hold links to the NAS: -h follows them)."""
    to.mkdir(parents=True, exist_ok=True)
    names = " ".join(f"{m}/{f}" for m in matches for f in SEED)
    cmd = f"cd {shlex.quote(src)} && for f in {names}; do [ -s $f ] && echo $f; done | nice -n 19 tar -chf - -T -"
    p = subprocess.Popen(["ssh", "-n", "-o", "BatchMode=yes", PC, cmd], stdout=subprocess.PIPE)
    if subprocess.run(["tar", "-xf", "-", "-C", str(to)], stdin=p.stdout).returncode or p.wait():
        sys.exit(f"{entry}: inputs not copied")
    missing = [m for m in matches if not all((to / m / f).exists() for f in SEED[:5])]
    if missing:
        print(f"{entry}: no complete inputs for {', '.join(missing)} (the queue leaves them out and says so)")
    return len(matches) - len(missing)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queue", type=Path, required=True)
    ap.add_argument("--machines", type=int, required=True)
    ap.add_argument("--to", type=Path, required=True)
    ap.add_argument("--entries", default="")
    ap.add_argument("--done", type=Path)
    ap.add_argument("--seeds", action="store_true")
    a = ap.parse_args()
    want, lanes = [x for x in a.entries.split(",") if x], []
    for e in json.loads(a.queue.read_text())["events"]:
        if (want and rid(e) not in want) or e.get("library_from"):      # a second pass over some matches needs the first pass's photos
            continue
        ms = [m for m in e["matches"] if not (a.done and (a.done / rid(e) / m / "frames.json").exists())]
        if not ms:
            continue
        env = {k: v for k, v in (e.get("env") or {}).items() if not k.startswith("FRC_HEADINGS")}
        if bad := [k for k, v in env.items() if re.search(r"/home/|/Volumes/", str(v))]:
            sys.exit(f"{rid(e)}: {', '.join(bad)} names a place on the PC; send that folder and write its place on the machine")
        lanes.append({"name": rid(e), "detector": "robot_pose_v4_20261222.pt", "src": e.get("seed_from"),
                      "events": [{**{k: v for k, v in e.items() if k not in DROP and k != "run"}, "matches": ms, "env": env,
                                  "seed_from": f"{{base}}/seeds/{rid(e)}"}]})
    box = [[] for _ in range(a.machines)]
    n = lambda ls: sum(len(x["events"][0]["matches"]) for x in ls)      # noqa: E731
    for lane in sorted(lanes, key=lambda x: -n([x])):
        min(box, key=n).append(lane)
    a.to.mkdir(parents=True, exist_ok=True)
    for i, ls in enumerate(box, 1):
        for lane in ls:
            src, e = lane.pop("src"), lane["events"][0]
            if a.seeds and src:
                pull(lane["name"], src, e["matches"], a.to / f"m{i}" / "seeds" / lane["name"])
        (a.to / f"m{i}.json").write_text(json.dumps({"lanes": ls}, indent=1))
        print(f"m{i}: {n(ls)} matches: {', '.join(x['name'] for x in ls)}")


if __name__ == "__main__":
    main()
