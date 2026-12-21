"""The truth of a finished simulated match in two small files, for handing to whoever tests an analysis against it.

    python truth_pack.py --job <job folder> --render <render folder name> [--out <folder>] [--final <finished folder name>]

Writes, beside the finished frames (or into --out):
  positions_truth.json   every robot's place on the field in every video frame (metres, the pipeline's field frame:
                         x along the field from the blue alliance wall, y across it), its heading, and how many of its
                         pixels the field view shows (0 = hidden behind something)
  scoring_truth.json     copied from the job: every launch with its robot and outcome, totals per robot, the bar's counts

When finish.py was run with --fill-clock, both files also carry "bar_clock" (scoring_truth.json under "bar"): which
stretches of the score bar's clock were filled (clock_fill.py) rather than read, and the clock, shift and arrow values the
bar shows.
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
    ap.add_argument("--final", default="final", help="the finished folder's name in the render folder")
    ap.add_argument("--precise", action="store_true",
                    help="preserve full poses, projected bounds and loads for a continuous match")
    a = ap.parse_args()
    jd = Path(a.job)
    fd = jd / a.render / a.final
    out = Path(a.out) if a.out else fd
    out.mkdir(parents=True, exist_ok=True)
    t = json.loads((fd / "truth.json").read_text())
    frames = t["frames"]
    if a.precise:
        if not frames or any(f["source_frame"] != frames[0]["source_frame"]+i or
                             f.get("video_frame",i) != i for i,f in enumerate(frames)):
            ap.error("--precise requires continuous frames")
        if any(f.get("job_index",i)!=i for i,f in enumerate(frames)):
            ap.error("Supply the full match so that the copied scoring timeline agrees")
        if (jd/"job.json").is_file():
            expected = json.loads((jd/"job.json").read_bytes())["source_frames"]
            if [f["source_frame"] for f in frames] != expected:
                ap.error("Scoring and position coverage must match")
    slots: dict[str, dict] = {}
    for fr in frames:
        for r in fr["robots"]:
            s = slots.setdefault(r["slot"], dict(team=r["team"], alliance=r["alliance"], x=[], y=[], yaw=[], speed=[], visible_px=[], box_visible=[]))
            for key in ("x","y","yaw","speed"):
                s[key].append(r[key] if a.precise else round(r[key], 3))
            if a.precise:
                for key in ("z","pitch","roll","box_amodal","bumper_uv","held_fuel","joint_xyz","joint_yaw","joint_pitch"):
                    if key in r:
                        s.setdefault(key,[]).append(r[key])
            s["visible_px"].append(r.get("visible_px"))
            s["box_visible"].append(r.get("box_visible"))
    pack = dict(match=t["match"], simulated=True, fps=t["fps"], frames=len(frames), first_source_frame=frames[0]["source_frame"],
                note="One entry per video frame, in order (video frame i is source frame first_source_frame + i). x, y in metres in "
                     "the pipeline's field frame (x from the blue alliance wall along the field, y across it), yaw in radians, speed "
                     "in m/s. visible_px is the robot's pixel count in the 1920 x 540 field view (0 = fully hidden); box_visible is "
                     "its visible box there [x0, y0, x1, y1]. The positions are exact: they are what was drawn.",
                camera=t["camera"], robots=slots)
    if a.precise:
        for s in slots.values():
            if any(len(v)!=len(frames) for v in s.values() if isinstance(v,list)):
                raise ValueError(f"Incomplete truth for team {s['team']}")
        pack["note"] += (" No rounding. z, pitch, roll, joint_xyz and joint_yaw use metres and radians. "
                         "box_visible is half-open. box_amodal is a floating-point projected envelope. "
                         "The visible raster is evaluated at shutter centre. held_fuel is a count.")
    bar_clock = (t.get("render") or {}).get("bar_clock")        # finish.py --fill-clock: what the bar's clock shows
    if bar_clock is not None:
        pack["bar_clock"] = bar_clock
    (out / "positions_truth.json").write_text(json.dumps(pack))
    src = jd / "scoring_truth.json"
    if src.exists() and (out / "scoring_truth.json").resolve() != src.resolve():     # never over the job's own copy
        if bar_clock is None:
            shutil.copyfile(src, out / "scoring_truth.json")
        else:
            sc = json.loads(src.read_text())
            sc.setdefault("bar", {})["bar_clock"] = bar_clock
            (out / "scoring_truth.json").write_text(json.dumps(sc))
    print(f"{len(frames)} frames, {len(slots)} robots -> {out / 'positions_truth.json'} ({(out / 'positions_truth.json').stat().st_size / 1e6:.1f} MB)"
          + (f", scoring_truth.json ({(out / 'scoring_truth.json').stat().st_size / 1e6:.2f} MB)" if (out / 'scoring_truth.json').exists() else ""))


if __name__ == "__main__":
    main()
