"""The larger downloads for others: training packages of simulated matches, bumper pictures and the modelled people.

    python3 public_packs.py matches --from FOLDER_WITH_PACKAGES --out FOLDER      (training_archive.py's zips, one per match)
    python3 public_packs.py bumpers --from FOLDER_WITH_SET1_AND_SET2 --out FOLDER
    python3 public_packs.py people  --from people_kit --out FOLDER
    python3 public_packs.py example --from JOB_FOLDER --people people_kit --out FOLDER      (one match ready to draw, see RENDER_YOURSELF.md)

A match's package leaves out broadcast.mp4 (it is public under its own name) and the private package's read-me. Upload the
results to the public bucket and list them in VIDEOS.md. Names on the bucket are never used twice. The first three need only the standard library.
"""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

BUCKET = "https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/"
WHEN = (2026, 1, 1, 0, 0, 0)
RIGHTS = """
Our own work in these files is free to use however you like. FIRST's artwork, which can be seen in the pictures, belongs to
FIRST, and team names and numbers belong to the teams. The code: https://github.com/jonathannorris/frc-vision-scout
"""
MATCH = """FRC Vision Scout: training package of the simulated match {match}
https://frcscout.app/data

A match drawn in Blender, with everything known about every picture. The robots carry the numbers of real teams and roughly
follow the paths of the real match, but what they score is made up. Do not use it to scout a team.

The whole broadcast screen (not in this ZIP): {video}

frames.mp4             the field camera's picture, 1920 x 540, without graphics. On the broadcast screen it starts at row {top}
masks/                 one picture a frame for the field camera: each robot's visible pixels. index.json says which value is
                       which robot; 0 is everything else
alliance/              the same for the two end cameras (view_red, view_blue), with their cameras and boxes in index.json.
                       "place" is the corner of each picture on the broadcast screen
matcher/               close-ups of single robots, two a second, each with its mask, listed in index.json
truth.json             cameras, robots and fuel of every frame
positions_truth.json   the robots alone: place, heading, speed, visible pixels and boxes
scoring_truth.json     every piece of fuel sent, by whom, and what became of it
SHA256SUMS             a checksum of every other file

Frame 0 is the first frame of the videos, 30 frames a second. In the JSON files x runs from the blue wall to the red wall and
y across the field, from right to left as the blue drivers see it, in metres; angles are in radians, 0 toward the red wall.
Speeds are in metres per second (3.281 feet per second each). "source_frame" counts from the real video's start. The right
and bottom edges of visible boxes are exclusive. Masks show the middle of the exposure, so blur can reach past them.

A smaller file with only positions and fuel, in feet, as CSV: {data}

If you train on several matches, keep each match whole on one side of your split, and test on real video: these pictures are
like the real ones, not the same.
""" + RIGHTS
BUMPERS = """FRC Vision Scout: simulated bumper pictures with random numbers, set {k}
https://frcscout.app/data

{n:,} close-ups of robots, drawn in Blender with random numbers in random lettering on their bumpers, blurred and compressed
like a match video. {numbers:,} different numbers of one to five digits. They were made to train a reader of bumper numbers.
None is a photo, and the robots' looks say nothing about the number.
The set comes in two ZIPs, a and b, with half of the parts each. Unpack both in the same place.
{extra}
part*/*.png            the pictures
part*/labels.jsonl     one line per picture:
  file, number         the picture and the number on the bumper
  readable             false: no part of the number can be seen (kept on purpose, to teach "no number here")
  clear                set 2 only. false: the digits are too small or smeared to read by eye
  visible              share of the number that shows on its best side, 0 to 1
  sides                for each side: what is on it, how far it faces the camera (1 is head-on), the share that shows, and the
                       size of a digit in pixels
  alliance, cloth      red or blue, and the cloth's shade
  crop                 what part of the 1920 x 1080 match picture this is; box and box_whole are the robot in that picture
  heading_deg, speed_fps, field_xy_m   the robot's heading, its speed in feet per second, its place on the field in metres
  style, model, crf    how the number was drawn, which robot model it is, how hard the picture was compressed
  match_poses          the match whose robot places were used. Its robots and numbers were not

Test a reader on real pictures, not on these: it can learn this set by heart.
""" + RIGHTS
PEOPLE = """FRC Vision Scout: the people of the simulated matches
https://frcscout.app/data

29 people in simple, light 3D form for crowds, referees and field staff, made from Microsoft's Rocketbox avatars
(https://github.com/microsoft/Microsoft-Rocketbox, MIT licence, see LICENSE.md, which has to stay with them). Each person is
cut into the moving pieces that our scripts bend; clothes are stored as grey folds with a mask, so a script can colour them.

kit.json               the pieces and each person's height, clothes and parts
<name>.npz             the shape, read with numpy
<name>_body.png and so on   the pictures on it, 512 pixels

Used by experiments/synthetic/people_kit.py: apply_look.py --people-kit <this folder>.
The code: https://github.com/jonathannorris/frc-vision-scout
"""


def write(z, name, data, store=False):
    info = zipfile.ZipInfo(name, WHEN)
    info.compress_type, info.external_attr = zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED, 0o644 << 16
    z.writestr(info, data)


REDONE = {("2026onbar_qm60", "dec28"): "dec28b", ("2026onnob_qm36", "dec28"): "dec28b"}   # drawn again with proper flags; bucket names are never reused


def matches(src, out):
    for p in sorted(src.glob("*_synthetic_*.zip")):
        match, day = p.stem.split("_synthetic_")
        day = {"20261222": "dec22", "20261228": "dec28"}[day]
        day = REDONE.get((match, day), day)
        target = out/f"sim_{match}_training_{day}.zip"
        with zipfile.ZipFile(p) as a, zipfile.ZipFile(target, "w") as z:
            sums = {b: h for h, b in (line.split(maxsplit=1) for line in a.read(f"{match}_synthetic/SHA256SUMS").decode().splitlines())}
            full = json.loads(a.read(f"{match}_synthetic/truth.json"))["render"].get("full_frame") or {}
            top = full.get("window_y0", 0)                       # Houston 160, Humber's one-camera screen 251, else 0
            text = MATCH
            if not any("/alliance/" in n for n in a.namelist()):  # a broadcast without the two end cameras
                i = text.index("alliance/  "); text = text[:i] + text[text.index("matcher/  "):]
            read = text.format(match=match, top=top, video=f"{BUCKET}sim_{match}_{day}_broadcast_1080p.mp4", data=f"{BUCKET}sim_{match}_data.zip").encode()
            write(z, f"sim_{match}/README.txt", read)
            lines, n = [f"{hashlib.sha256(read).hexdigest()}  README.txt"], 0
            for i in a.infolist():
                name = i.filename.split("/", 1)[1]
                if i.is_dir() or name in ("broadcast.mp4", "README.txt", "SHA256SUMS"):
                    continue
                data = a.read(i)
                h = hashlib.sha256(data).hexdigest()
                assert sums[name.strip()] == h, (match, name)
                write(z, f"sim_{match}/{name}", data, store=not name.endswith(".json"))
                lines.append(f"{h}  {name}")
                n += 1
            assert n == len(sums) - 2, (n, len(sums))
            write(z, f"sim_{match}/SHA256SUMS", "\n".join(lines) + "\n")
        print(target.name, n, target.stat().st_size, flush=True)


def bumpers(src, out):
    for k, day in ((1, "dec26"), (2, "dec27")):
        parts = sorted(p for p in (src/f"set{k}").glob("part*") if (p/"READY").exists())
        rows = {p: [json.loads(line) for line in (p/"labels.jsonl").read_text().splitlines()] for p in parts}
        every = [r for v in rows.values() for r in v]
        extra = "" if k == 1 else f"""
{sum(r['clear'] for r in every):,} of them are clear to read. This set varies more than set 1: slanted, narrow, stencil and joined letters, shadows, double
outlines, worn vinyl, crowded moments. There is no part 2.
"""
        for half, some in (("a", parts[::2]), ("b", parts[1::2])):          # wrangler uploads at most 300 MiB a file
            target, root = out/f"sim_bumpers_set{k}{half}_{day}.zip", f"sim_bumpers_set{k}"
            with zipfile.ZipFile(target, "w") as z:
                write(z, f"{root}/README.txt", BUMPERS.format(k=k, n=len(every), numbers=len({r["number"] for r in every}), extra=extra))
                for p in some:
                    v = rows[p]
                    assert len({r["file"] for r in v}) == len(v) == len(list(p.glob("20*.png"))), p
                    write(z, f"{root}/{p.name}/labels.jsonl", (p/"labels.jsonl").read_bytes())
                    for r in v:
                        write(z, f"{root}/{p.name}/{r['file']}", (p/r["file"]).read_bytes(), store=True)
            print(target.name, sum(len(rows[p]) for p in some), target.stat().st_size, flush=True)


def people(src, out):
    target = out/"sim_people_kit_dec22.zip"
    files = sorted(p for p in src.iterdir() if p.is_file() and not p.name.startswith("."))
    assert any(p.name == "LICENSE.md" for p in files)
    with zipfile.ZipFile(target, "w") as z:
        write(z, "sim_people_kit/README.txt", PEOPLE)
        for p in files:
            write(z, f"sim_people_kit/{p.name}", p.read_bytes(), store=p.suffix in (".png", ".npz"))
    print(target.name, len(files), target.stat().st_size)


EXAMPLE = """FRC Vision Scout: one simulated match, ready to draw in Blender: {match}
https://github.com/jonathannorris/frc-vision-scout/blob/main/experiments/synthetic/RENDER_YOURSELF.md

job.json               the scene: field, robots, people, lights, cameras, and where everything is in each of {n:,} pictures
tags/                  the field's AprilTags and signs. The signs are plain ones made for this download: the finished video
                       at {video}
                       shows FIRST's artwork, which we may not pass on
surfaces/              the carpet, and the clothes and faces of the people
truth3d.json           the same movement for finish.py, which writes the answers for the pictures you draw
scoring_truth.json     every piece of fuel sent, by whom, and what became of it
PEOPLE_LICENSE.md      the licence of the people: Microsoft's Rocketbox avatars, MIT; it has to stay with them

FIRST's field model is not in here. The guide says where to get it.
The robots carry the numbers of real teams and roughly follow a real match, but what they score is made up.
""" + RIGHTS


def example(src, out, people_kit):
    import cv2
    import numpy as np
    job = json.loads((src/"job.json").read_bytes())
    match = job["match"]
    job["cad"]["path"] = "field.glb"
    target, root = out/f"sim_{match}_ready_to_draw_dec28.zip", f"sim_{match}"

    def plain(name):
        """A sign of the same size without anybody's artwork."""
        h, w = cv2.imread(str(src/"tags"/name)).shape[:2]
        img = np.full((h, w, 3), {"art_sponsor.png": (30, 30, 30), "venue_board.png": (225, 225, 225)}.get(name, (205, 193, 116)), np.uint8)
        ink = (225, 225, 225) if name == "art_sponsor.png" else (40, 40, 40)
        n = 6 if w > 4*h else 1
        size = .6*w/n/cv2.getTextSize("SIMULATED", cv2.FONT_HERSHEY_DUPLEX, 1, 2)[0][0]
        for i in range(n):
            tw = cv2.getTextSize("SIMULATED", cv2.FONT_HERSHEY_DUPLEX, size, 2)[0][0]
            cv2.putText(img, "SIMULATED", (int((i+.5)*w/n - tw/2), int(h*.58)), cv2.FONT_HERSHEY_DUPLEX, size, ink, max(2, int(size*2)), cv2.LINE_AA)
        return cv2.imencode(".png", img)[1].tobytes()

    pictures = [p for d in ("tags", "surfaces") for p in sorted((src/d).rglob("*.png"))]
    used = json.dumps(job)
    with zipfile.ZipFile(target, "w") as z:
        write(z, f"{root}/README.txt", EXAMPLE.format(match=match, n=len(job["source_frames"]), video=f"{BUCKET}sim_{match}_dec28_broadcast_1080p.mp4"))
        write(z, f"{root}/PEOPLE_LICENSE.md", (people_kit/"LICENSE.md").read_bytes())
        write(z, f"{root}/job.json", json.dumps(job, separators=(",", ":")))
        for name in ("truth3d.json", "scoring_truth.json"):
            write(z, f"{root}/{name}", (src/name).read_bytes())
        for p in pictures:
            assert p.name in used, p                              # nothing that the scene does not use
            drawn = p.name.startswith("art_") or p.name == "venue_board.png"
            assert drawn or p.name.startswith("tag") or p.name == "floor.png" or p.parent.name == "people", p
            write(z, f"{root}/{p.relative_to(src)}", plain(p.name) if drawn else p.read_bytes(), store=True)
    print(target.name, len(pictures), target.stat().st_size)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("matches", "bumpers", "people", "example"))
    ap.add_argument("--from", dest="src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=Path, help="example: the folder with the people's licence")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    globals()[a.what](a.src, a.out, *([a.people] if a.what == "example" else []))


if __name__ == "__main__":
    main()
