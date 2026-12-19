"""Experiment 64's disagreement stretches of one simulated job (tables/disagreements_<variant>.csv) as the
differences.csv that data_overlay.py --differences reads, so a comparison video lists them while active.

The hand-over's side A (bumper reader) is the video's B, its side B (visual matcher) the video's V. slot = side A's
slot (the stretch is tied to the robot in that slot of the --data export). judged_right is the outcome by truth, not a
judgement: bumper (A right), visual (B right) or neither; certainty "truth". note: the Claude agent's look at that
moment from tables/look20/look20.csv when it has one (same job, frame and truth robot), else empty.

  sim_differences.py --job-dir <hand-over>/<job> [--variant B_reads] [--look20 <look20.csv>] --out <differences.csv>
"""
from __future__ import annotations

import argparse
import re
import csv
from pathlib import Path

FIELDS = ["match", "slot", "alliance", "frame_start", "frame_end", "seconds", "bumper_team", "visual_team",
          "judged_right", "certainty", "note", "truth_team", "truth_slot"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--variant", default="B_reads")
    ap.add_argument("--look20", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    jd = Path(a.job_dir)
    notes = {}
    if a.look20:
        with open(a.look20, newline="") as fh:
            for r in csv.DictReader(fh):
                note_col = next(k for k in r if k.startswith("what_the_frame_shows"))
                note = re.sub(r"\bB\b", "the matcher", re.sub(r"\bA\b", "the reader", r[note_col].strip()))
                note = re.sub(r"(^|\. )the (reader|matcher)", lambda m: m.group(1) + "The " + m.group(2), note)
                note = re.sub(r" (as|in) #\d+", "", note)      # look20's own numbering means nothing in the video
                notes[(r["job"], int(r["frame"]), r["truth_robot"].split()[0])] = note
    out = []
    with open(jd / "tables" / f"disagreements_{a.variant}.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            ar, br = r["A_outcome"] == "right", r["B_outcome"] == "right"
            out.append(dict(match=r["match"], slot=r["A_slot"],
                            alliance="red" if r["truth_slot"].startswith("R") else "blue",
                            frame_start=r["frame_start"], frame_end=r["frame_end"], seconds=r["seconds"],
                            bumper_team=r["A_team"], visual_team=r["B_team"],
                            judged_right="bumper" if ar and not br else "visual" if br and not ar else "neither",
                            certainty="truth", note=notes.get((r["job"], int(r["frame_mid"]), r["truth_slot"]), ""),
                            truth_team=r["truth_team"], truth_slot=r["truth_slot"]))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    print(f"{a.out}: {len(out)} stretches, {sum(1 for o in out if o['note'])} with a note")


if __name__ == "__main__":
    main()
