"""The simulated matches on the Data page (/data): one small ZIP of exact data per match, a still, and the page's list.

    python3 dashboard/sim_matches.py --from FOLDER --out FOLDER [--stills]

FOLDER holds one folder per match below, named by its Blue Alliance key, with what the renderer left behind:
  truth.json           every robot in every video frame (experiments/synthetic/finish.py; an older truth3d.json does too)
  scoring_truth.json   every piece of fuel sent, and what became of it
  frames.mp4           the field picture without graphics (only for --stills)

Writes <out>/sim_<match>_data.zip (upload these to the bucket the videos are in, see experiments/synthetic/VIDEOS.md),
dashboard/img/landing/sim.json, which the page reads, and with --stills dashboard/img/landing/sim_<match>.jpg (ffmpeg).
A new match: add a row to MATCHES, run this, upload its ZIP. A name on the bucket is never used for other content.
Standard library only (Python >= 3.9).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import subprocess
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE / "img" / "landing"
BUCKET = "https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/"
FT = 0.3048
WHEN = (2026, 1, 1, 0, 0, 0)
# (match, its video, top edge of the field picture on the video's screen), in the page's order: newest look first
MATCHES = [(m, f"sim_{m}_{v}_broadcast_1080p.mp4", y) for m, v, y in (
    ("2026onwel_sf11m1", "dec22", 0), ("2026onham_qm59", "dec22", 0), ("2026oncmp1_sf1m1", "dec22", 0),
    ("2026oncmp_f1m1", "dec22", 0), ("2026oncmp1_qm60", "dec22", 0), ("2026oncmp2_qm75", "r8", 0),
    ("2026cmptx_sf5m1", "dec22", 160), ("2026dal_qm45", "dec22", 160),
    ("2026onnob_qm2", "dec22", 0), ("2026onwat_qm10", "dec22", 0), ("2026onham_qm47", "dec22", 0), ("2026ontor_qm48", "dec22", 0),
    ("2026onosh_qm55", "dec22", 0), ("2026onwin_qm61", "dec22", 0), ("2026onbar_qm46", "dec22", 0), ("2026onwel_qm7", "dec22", 0),
    ("2026oncmp2_qm3", "r1", 0), ("2026onham_qm22", "r1", 0), ("2026onnob_qm18", "r1", 0))]
KIND = {"shot": "scoring attempt", "pass": "pass", "human_player": "human player", "spill": "spill"}
README = """FRC Vision Scout: exact data of the simulated match {match}
https://frcscout.app/data
Video: {video}

This match is simulated. The video was drawn in Blender. The robots carry the numbers of real teams and follow roughly
the paths of the real match, but what they score is made up. Do not use it to scout a team. Because the video was drawn
from this data, the data is exact: use it to test software that reads match video.

Frame 0 is the first frame of the video, {fps:g} frames a second. x runs from the blue wall to the red wall. y runs across
the field, from right to left as the blue drivers see it. Units are feet, and feet per second.

positions.csv  One row per robot per frame.
  heading_deg      where its front points: 0 is toward the red wall, 90 to the blue drivers' left
  visible_px       how many of its pixels the main camera shows; 0 is fully hidden{nobox}
  box_x0 to box_y1 the box around what shows, in pixels of the 1920 x 1080 video

fuel.csv       One row per piece of fuel sent.
  kind             scoring attempt, pass, human player or spill
  outcome          scored, missed, pass, in flight (at the end), or none (not sent at a hub)
  counted          no: it went in while that hub was off
  end_frame        when it dropped into the hub, for fuel that scored

totals.csv     One row per robot: attempts, scored, counted, missed and passes.
match.json     The teams, when each part of the match starts, and the score bar as [frame, value] steps.

Free to use however you like. The code: https://github.com/jonathannorris/frc-vision-scout
"""


def ft(v, dp=2):
    return "" if v is None else round(v / FT, dp)


def sheet(head, rows):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(head)
    w.writerows(rows)
    return out.getvalue()


def period(ev, f):
    return "auto" if f < ev["auto_end"] else "transition" if f < ev["teleop_start"] else "teleop" if f < ev["match_end"] else "after"


def pack(match, video, top, folder):
    truth, score = (json.loads((folder / match / n).read_text()) for n in ("truth.json", "scoring_truth.json"))
    frames, ev, fps, f0 = truth["frames"], score["events"], score["fps"], score["first_source_frame"]
    if truth["match"] != match or score["match"] != match or [f["source_frame"] for f in frames] != list(range(f0, f0 + len(frames))):
        raise SystemExit(f"error: {match}: the two files are not one whole match")
    pos, boxes = [], False
    for i, fr in enumerate(frames):
        for r in sorted(fr["robots"], key=lambda r: "RB".index(r["slot"][0]) * 10 + int(r["slot"][1])):
            b, px = r.get("box_visible"), r.get("visible_px")
            boxes |= b is not None
            pos.append([i, round((i + f0 - ev["match_start"]) / fps, 3), period(ev, i + f0), r["team"], r["alliance"], r["slot"], ft(r["x"]), ft(r["y"]),
                        ft(r["speed"], 1), round(math.degrees(r["yaw"])) % 360, "" if px is None else px, *([b[0], b[1] + top, b[2], b[3] + top] if b else [""] * 4)])
    if len(pos) != 6 * len(frames):
        raise SystemExit(f"error: {match}: {len(pos)} rows for {len(frames)} frames")
    fuel = []
    for s in sorted(score["launches"], key=lambda s: s["launch_frame"]):
        end, xy = s.get("scored_frame"), s.get("launch_xy") or [None, None]
        won = s["outcome"] == "scored"
        fuel.append([s["launch_frame"] - f0, round((s["launch_frame"] - ev["match_start"]) / fps, 3), KIND[s["kind"]], s.get("team") or "", s.get("alliance") or "",
                     s.get("slot") or "", ft(xy[0]), ft(xy[1]), {"not_a_shot": "none", "in_flight": "in flight"}.get(s["outcome"], s["outcome"]),
                     ("yes" if s.get("counted") else "no") if won else "", end - f0 if won and end is not None else ""])
    totals = [[r["team"], r["alliance"], k, r["shots"], r["scored"], r["scored_and_counted"], r["missed"], r["passes"]] for k, r in score["scoring"]["robots"].items()]
    steps = {k: [[f - f0, v] for f, v in score["bar"][k]] for k in ("red_fuel", "blue_fuel", "red_score", "blue_score")}
    files = {"README.txt": README.format(match=match, video=BUCKET + video, fps=fps, nobox="" if boxes else "\n                   (this older match has no pixel counts and no boxes)"),
             "positions.csv": sheet(["frame", "time_s", "period", "team", "alliance", "slot", "x_ft", "y_ft", "speed_ft_s", "heading_deg", "visible_px", "box_x0", "box_y0", "box_x1", "box_y1"], pos),
             "fuel.csv": sheet(["frame", "time_s", "kind", "team", "alliance", "slot", "x_ft", "y_ft", "outcome", "counted", "end_frame"], fuel),
             "totals.csv": sheet(["team", "alliance", "slot", "attempts", "scored", "counted", "missed", "passes"], totals),
             "match.json": json.dumps({"match": match, "simulated": True, "fps": fps, "frames": len(frames), "teams": score["teams"],
                                       "events": {k: v - f0 for k, v in ev.items()}, **steps}) + "\n"}
    row = {"match": match, "video": BUCKET + video, "teams": [str(score["teams"][s]) for s in ("R1", "R2", "R3", "B1", "B2", "B3")],
           "score": [steps["red_score"][-1][1], steps["blue_score"][-1][1]], "seconds": round(len(frames) / fps), "fuel": len(fuel), "boxes": boxes}
    return files, row


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stills", action="store_true", help="also make the stills, from frames.mp4")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for match, video, top in MATCHES:
        files, row = pack(match, video, top, a.src)
        name = f"sim_{match}_data.zip"
        with zipfile.ZipFile(a.out / name, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for n, text in files.items():
                info = zipfile.ZipInfo(f"sim_{match}/{n}", WHEN)
                info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(info, text, compresslevel=9)
        with urllib.request.urlopen(urllib.request.Request(BUCKET + video, method="HEAD", headers={"User-Agent": "frc-vision-scout"})) as r:
            size = int(r.headers["Content-Length"])
        rows.append({**row, "video_bytes": size, "data": BUCKET + name, "data_bytes": (a.out / name).stat().st_size})
        if a.stills:
            clip = a.src / match / "frames.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "40", "-i", str(clip), "-frames:v", "1", "-vf", "crop=ih*16/9:ih,scale=320:180", "-q:v", "4", str(SITE / f"sim_{match}.jpg")], check=True)
        print(f"{match}: {row['fuel']} pieces of fuel, {rows[-1]['data_bytes'] / 1e6:.2f} MB")
    (SITE / "sim.json").write_text("[\n" + ",\n".join(json.dumps(r) for r in rows) + "\n]\n")


if __name__ == "__main__":
    main()
