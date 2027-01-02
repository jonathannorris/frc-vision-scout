"""One small ZIP of exact data per simulated match of 2024 and 2025, for the public bucket beside its video.

    python3 past_seasons/public_data.py --from FOLDER --out FOLDER [--match MATCH ...]

FOLDER holds one folder per match below, named by its Blue Alliance key, with the drawn job's truth3d.json and pieces.json.
The ZIPs of 2026 are made by dashboard/sim_matches.py; the columns that both have are the same. A name on the bucket is never
used for other content: if a match is drawn again with other movement, give its ZIP a new name. Standard library only.
"""
import argparse
import csv
import io
import json
import math
import zipfile
from pathlib import Path

BUCKET = "https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/"
FT = 0.3048
MATCHES = {"2025cmptx_f1m1": "dec27", "2025oncmp_f1m1": "jan1b", "2025oncmp_f1m2": "dec27",
           "2024cmptx_f1m1": "dec25", "2024oncmp_f1m1": "jan1", "2024oncmp_f1m2": "dec27"}
REDRAWN = {"2024oncmp_f1m1", "2025oncmp_f1m1"}   # drawn again with other movement: the ZIP carries the video's tag
# rows between the top of the screen and the top of the field picture (y2025/build25.py): the job's boxes count from the latter
TOP = {"2025oncmp_f1m1": 90, "2025oncmp_f1m2": 90}
README = """FRC Vision Scout: exact data of the simulated match {match}
https://frcscout.app/data
Video: {video}

This match is simulated. The video was drawn in Blender. The robots carry the numbers of real teams and roughly follow the
paths of the real match, but part of what they do is filled in by hand. Do not use it to scout a team. Because the video was
drawn from this data, the data is exact: use it to test software that reads match video.

Frame 0 is the first frame of the video, {fps:g} frames a second. x runs from the blue wall to the red wall. y runs across the
field, from right to left as the blue drivers see it. z is the height above the carpet. Units are feet, and feet per second.

positions.csv  One row per robot per frame.
  speed_ft_s       measured over a third of a second around the frame
  heading_deg      where the model's front points: 0 is toward the red wall, 90 to the blue drivers' left
  lift_ft, arm_deg how far its elevator or climber is out, and the angle of its arm (0 is the model's own rest position)
  holds            the game piece it carries
  box_x0 to box_y1 the box around the whole robot in the main camera's picture, in pixels of the 1920 x 1080 video. It counts
                   parts hidden behind something else, and can reach past the edge of the picture

pieces.csv     Where every {pieces} is. A piece stays at the place of its last row until its next row. No place means that it is
               not on the field at that moment.
{notes}match.json     The teams.

There is no list of scoring attempts and no score here: the scoreboard in the video repeats the real match's.

Our own work in these files is free to use however you like. The code: https://github.com/jonathannorris/frc-vision-scout
"""
STORY = "piece_list.csv One row per piece, with a short note on what was planned for it.\n"


def ft(v, dp=2):
    return round(v / FT, dp)


def sheet(head, rows):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    return out.getvalue()


def pack(match, folder):
    truth, pieces = (json.loads((folder/match/n).read_text()) for n in ("truth3d.json", "pieces.json"))
    frames, n = truth["frames"], len(truth["frames"])
    fps = frames[-1]["source_frame"]/frames[-1]["video_time"]
    assert truth["match"] == match and [f["index"] for f in frames] == list(range(n)) and abs(fps - 30) < .01
    assert all(len(p["xyz"]) == n for p in pieces) and all(len(f["robots"]) == 6 for f in frames)
    rows, top = [], TOP.get(match, 0)
    for i, f in enumerate(frames):
        a, b = frames[max(0, i-5)], frames[min(n-1, i+5)]
        for k, r in enumerate(f["robots"]):
            p, q = a["robots"][k], b["robots"][k]
            assert p["slot"] == q["slot"] == r["slot"]
            rows.append([i, round(i/30, 3), r["team"], r["alliance"], r["slot"], ft(r["x"]), ft(r["y"]),
                         ft(math.hypot(q["x"]-p["x"], q["y"]-p["y"])*30/(b["index"]-a["index"]), 1), round(math.degrees(r["yaw"])) % 360,
                         ft(max(0., r["lift_m"])), round(r["arm_deg"]), r["holds"] or "", *(round(v + t, 1) for v, t in zip(r["box_amodal"], (0, top, 0, top)))])
    moves = []
    for k, p in enumerate(pieces):
        last = ()
        for i, (x, y, z) in enumerate(p["xyz"]):
            now = (None,) if z < -1 else (x, y, z)
            if len(now) != len(last) or (len(now) == 3 and max(abs(u-v) for u, v in zip(now, last)) > .002):
                moves.append([i, k, p["kind"], *(["", "", ""] if len(now) == 1 else map(ft, now))])
                last = now
    teams = {r["slot"]: r["team"] for r in frames[0]["robots"]}
    video = f"sim_{match}_{MATCHES[match]}_broadcast_1080p.mp4"
    story = all("note" in p for p in pieces)
    kinds = sorted({p["kind"] for p in pieces})
    files = {"README.txt": README.format(match=match, video=BUCKET+video, fps=30, pieces=" and ".join(kinds),
                                         notes=STORY if story else ""),
             "positions.csv": sheet(["frame", "time_s", "team", "alliance", "slot", "x_ft", "y_ft", "speed_ft_s", "heading_deg", "lift_ft", "arm_deg", "holds",
                                     "box_x0", "box_y0", "box_x1", "box_y1"], rows),
             "pieces.csv": sheet(["frame", "piece", "kind", "x_ft", "y_ft", "z_ft"], sorted(moves)),
             "match.json": json.dumps(dict(match=match, simulated=True, fps=30, frames=n, teams=teams)) + "\n"}
    if story:
        files["piece_list.csv"] = sheet(["piece", "kind", "note"], [[k, p["kind"], p["note"]] for k, p in enumerate(pieces)])
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--match", nargs="+", choices=MATCHES, default=list(MATCHES))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for match in a.match:
        files, name = pack(match, a.src), f"sim_{match}_{MATCHES[match] + '_' if match in REDRAWN else ''}data.zip"
        with zipfile.ZipFile(a.out/name, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for n, text in files.items():
                info = zipfile.ZipInfo(f"sim_{match}/{n}", (2026, 1, 1, 0, 0, 0))
                info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(info, text, compresslevel=9)
        print(name, (a.out/name).stat().st_size, {n: t.count("\n") for n, t in files.items()})


if __name__ == "__main__":
    main()
