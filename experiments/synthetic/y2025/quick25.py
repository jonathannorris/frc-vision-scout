"""Rebuild the venue from an existing Einstein job. 

    python y2025/quick25.py preview1 156,3036,4236 --people <people kit>

Omit picture numbers to retain every key. A full build in job/final takes
precedence over the earlier motion in the supplied job/base copy. Use
--base to select another complete job. Rebuild fully if motion changes.
"""
import argparse
import json
from pathlib import Path
import shutil

import build25 as B
import people_kit


def read(path):
    return json.loads(Path(path).read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("pictures", nargs="?", help="comma-separated match pictures")
    latest = Path("job/final")
    ap.add_argument("--base", type=Path, default=latest if (latest/"pieces.json").is_file() else Path("job/base"))
    ap.add_argument("--people", required=True, help="folder of people_kit.py")
    a = ap.parse_args()
    assert a.name.isalnum() and a.name != "base"
    a.out = Path("job") / a.name
    a.out.mkdir(parents=True)
    old = read(a.base / "job.json")
    spec = read("ref/motion.json")
    assert spec["clip"] == [old["source_frames"][0], old["source_frames"][-1]+1]
    spec["bar"] = spec["bar_teams"]
    B.screen(spec["layout"])
    B.robots(spec["robots_from"])
    people_kit.use(a.people)
    a.cad = old["cad"]["path"]
    frames = old["blender_frames"]
    keys = old["keys"]
    clock = list(range(1, frames[-1]+3))
    if a.pictures:
        # Keep neighbours for shutter interpolation and motion of officials.
        times = [frames[int(i)] for i in a.pictures.split(",")]
        include = {t+j for t in times for j in range(-3, 4)}
        keys = {k:[r for r in track if r[0] in include] for k, track in keys.items()}
        clock = [i for i in clock[::3] if min(abs(i-t) for t in times) < 21]
    B.write_job(a, spec, read("ref/cameras.json"), {r["slot"]:r for r in old["robots"]},
                keys, [p for p in old["movers"] if p["role"] == "piece"], frames, old["source_frames"],
                [], old["dynamic_text"], old["overlay"]["bar"],
                dict(bf=clock, t=[(i-frames[0]+spec["clip"][0])/30 for i in clock], step=1 if a.pictures else 3))
    for filename in ("truth3d.json", "pieces.json"):
        shutil.copyfile(a.base/filename, a.out/filename)


if __name__ == "__main__":
    main()
