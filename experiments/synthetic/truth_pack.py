"""The truth of a finished simulated match in two small files, for handing to whoever tests an analysis against it.

    python truth_pack.py --job <job folder> --render <render folder name> [--out <folder>]

Writes, beside the finished frames (or into --out):
  positions_truth.json   every robot's place on the field in every video frame (metres, the pipeline's field frame:
                         x along the field from the blue alliance wall, y across it), its heading, and how many of its
                         pixels the field view shows (0 = hidden behind something)
  scoring_truth.json     copied from the job: every launch with its robot and outcome, totals per robot, the bar's counts
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    jd = Path(a.job)
    fd = jd / a.render / "final"
    out = Path(a.out) if a.out else fd
    out.mkdir(parents=True, exist_ok=True)
    t = json.loads((fd / "truth.json").read_text())
    frames = t["frames"]
    slots: dict[str, dict] = {}
    for fr in frames:
        for r in fr["robots"]:
            s = slots.setdefault(r["slot"], dict(team=r["team"], alliance=r["alliance"], x=[], y=[], yaw=[], speed=[], visible_px=[], box_visible=[]))
            s["x"].append(round(r["x"], 3))
            s["y"].append(round(r["y"], 3))
            s["yaw"].append(round(r["yaw"], 3))
            s["speed"].append(round(r["speed"], 3))
            s["visible_px"].append(r.get("visible_px"))
            s["box_visible"].append(r.get("box_visible"))
    pack = dict(match=t["match"], simulated=True, fps=t["fps"], frames=len(frames), first_source_frame=frames[0]["source_frame"],
                note="One entry per video frame, in order (video frame i is source frame first_source_frame + i). x, y in metres in "
                     "the pipeline's field frame (x from the blue alliance wall along the field, y across it), yaw in radians, speed "
                     "in m/s. visible_px is the robot's pixel count in the 1920 x 540 field view (0 = fully hidden); box_visible is "
                     "its visible box there [x0, y0, x1, y1]. The positions are exact: they are what was drawn.",
                camera=t["camera"], robots=slots)
    (out / "positions_truth.json").write_text(json.dumps(pack))
    src = jd / "scoring_truth.json"
    if src.exists() and (out / "scoring_truth.json").resolve() != src.resolve():
        shutil.copyfile(src, out / "scoring_truth.json")
    print(f"{len(frames)} frames, {len(slots)} robots -> {out / 'positions_truth.json'} ({(out / 'positions_truth.json').stat().st_size / 1e6:.1f} MB)"
          + (f", scoring_truth.json ({(out / 'scoring_truth.json').stat().st_size / 1e6:.2f} MB)" if (out / 'scoring_truth.json').exists() else ""))


if __name__ == "__main__":
    main()
