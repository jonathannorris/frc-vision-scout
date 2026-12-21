"""Make a private, portable field and matcher dataset from a finished replay.

Run after strict finish, truth_check --labels, truth_pack --precise and
matcher_crops. The full movie and its indexed files are read by exact name.
No directory enumeration, video decoding, code or CAD in the archive.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile


def digest(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return digest(stream)


def inputs(final):
    """Return a unique closed list of relative names, using only completed indexes."""
    def load(name):
        return json.loads((final / name).read_bytes())

    positions = load("positions_truth.json")
    scoring = load("scoring_truth.json")
    masks = load("masks/index.json")
    crops = load("matcher/index.json")
    truth = load("truth.json")
    match = positions["match"]
    first = positions["first_source_frame"]
    count = positions["frames"]
    if (not re.fullmatch(r"[A-Za-z0-9_]+", match) or not count or
            any(src["match"] != match for src in (scoring, masks, crops, truth)) or
            not all(src["simulated"] for src in (positions, scoring, crops)) or
            scoring["first_source_frame"] != first or scoring["fps"] != positions["fps"] or
            len(masks["frames"]) != count or int(crops["video"]["nb_frames"]) != count or
            crops["masks"] != masks["ids"] or crops["movie"] != "frames.mp4" or
            len(truth["frames"]) != count or truth["fps"] != positions["fps"] or
            truth["camera"] != positions["camera"] or truth["video"]["field"] != crops["movie"] or
            truth["video"]["broadcast"] != "broadcast.mp4" or truth["scoring"] != scoring["scoring"] or
            truth["launches"] != scoring["launches"] or crops["step"] <= 0):
        raise ValueError("Positions, scoring, masks and crops must cover the same whole replay")
    teams = {r["slot"]: str(r["team"]) for r in masks["ids"].values()}
    if (teams != {s: str(r["team"]) for s, r in positions["robots"].items()} or
            teams != {s: str(t) for s, t in truth["teams"].items()} or len(teams) != len(masks["ids"])):
        raise ValueError("Team index mismatch")
    names = ["broadcast.mp4", "frames.mp4", "truth.json", "positions_truth.json",
             "scoring_truth.json", "masks/index.json", "matcher/index.json"]
    for j, row in enumerate(masks["frames"]):
        source = truth["frames"][j]
        if (row["video_frame"] != j or row["job_index"] != j or row["source_frame"] != first + j or
                any(row[k] != source[k] for k in ("source_frame", "job_index", "blender_frame", "video_frame")) or
                row["file"] != f"robot_{j:05d}.png"):
            raise ValueError(f"Wrong mask at video frame {j}")
        if (len(source["robots"]) != len(teams) or
                {r["slot"]: str(r["team"]) for r in source["robots"]} != teams):
            raise ValueError(f"Wrong teams at video frame {j}")
        for robot in source["robots"]:
            packed = positions["robots"][robot["slot"]]
            for key in ("x", "y", "yaw", "speed", "visible_px", "box_visible"):
                if len(packed[key]) != count or packed[key][j] != robot[key]:
                    raise ValueError(f"Position pack mismatch at frame {j}, {key}")
        names.append("masks/" + row["file"])
    seen = set()
    for row in crops["crops"]:
        j, slot = row["video_frame"], row["slot"]
        if (not 0 <= j < count or (j, slot) in seen or j % crops["step"] or
                row["job_index"] != j or row["source_frame"] != first + j or
                str(row["team"]) != teams[slot] or crops["masks"][str(row["id"])]["slot"] != slot or
                row["visible_box"] != positions["robots"][slot]["box_visible"][j]):
            raise ValueError(f"Wrong matcher record at {j} for {slot}")
        seen.add((j, slot))
        for key, ext in (("file", ".jpg"), ("mask", ".png")):
            name = row[key]
            if (not re.fullmatch(r"[0-9]+/[a-zA-Z0-9_]+\.(jpg|png)", name)
                    or not name.endswith(ext)):
                raise ValueError(name)
            names.append("matcher/" + name)
    expected = len(range(0, count, crops["step"])) * len(teams)
    if (len(seen) + sum(crops["skips"].values()) != expected or
            len(names) != len(set(names)) or len({n.lower() for n in names}) != len(names)):
        raise ValueError("Incomplete sampling grid or duplicate filename")
    for name in names:
        path = final / name
        if (path.resolve() != path or not path.is_file() or path.stat().st_size == 0):
            raise ValueError(f"Need regular, nonempty input file {path}")
    return match, count, names, crops


NOTE = """PRIVATE SYNTHETIC REPLAY
Keep this material private. It includes simulated competition imagery and may contain
small pieces of the real score graphic. Do not publish or treat it as real ground truth.

Use broadcast.mp4 for viewing and frames.mp4 for field pixels. The field movie
has no broadcast banner. The JSON in truth.json describes the pictures, including
camera parameters, launch and visibility details. positions_truth.json is the
per-robot record. scoring_truth.json describes the simulation, including passes.
Positions are in metres and angles in radians. Divide speeds by 0.3048 for ft/s.

Read masks/index.json for the field ID mapping and filenames. Use the index
in matcher/index.json for the training pairs. Indexed paths are relative to
each index's own folder. Frame indices start at zero. Visible box right and
bottom coordinates are excluded. Masks are at the shutter centre. A blurred
edge can extend past a mask. Each JPEG includes context. Its PNG is a label,
with the same target code as the field mask. Other robots have their own codes.
Zero is background. Use the image alone for appearance. Keep this entire
match in a single data split. Check performance against held-out real events.

SHA256SUMS contains a digest for every other file, relative to this directory.
"""


def package(final, out, review=None, alliance_masks=False, *, views=False, alliance=False, readme=None):
    final = final.resolve()
    match, count, names, crops = inputs(final)
    extra = {}
    note = NOTE
    if views:
        import view_truth
        more, guide = view_truth.archive(final, match, count)
        names.extend(more)
        note += guide
    if alliance_masks:
        index = json.loads((final / "ends/index.json").read_bytes())
        field = json.loads((final / "masks/index.json").read_bytes())
        if index["match"] != match or index["ids"] != field["ids"] or len(index["frames"]) != count:
            raise ValueError("End camera legend or clock mismatch")
        names.append("ends/index.json")
        for i, (row, f) in enumerate(zip(index["frames"], field["frames"], strict=True)):
            if any(row[k] != f[k] for k in ("source_frame","job_index","video_frame","blender_frame")):
                raise ValueError(f"Wrong end camera frame {i}")
            for key in ("view_red","view_blue"):
                path = f"{key}_{i:05d}.png"
                if row[key]["file"] != path or not (final/"ends"/path).is_file():
                    raise ValueError(f"Missing or misnamed end camera mask {path}")
                names.append("ends/"+path)
        note += (f"\n{match} at {index['fps']} fps. Video frame 0 is source frame "
                 f"{index['frames'][0]['source_frame']}. Last video frame is {count-1}.\n"
                 "Field video is 1920 x 540. End masks and boxes use the local window\n"
                 "in broadcast.mp4 after graphics. Read ends/index.json for the lens,\n"
                 "frame mapping, visible boxes, robot positions and ID filenames.\n")
        for v in index["views"]:
            note += f"{v['name']} has size {v['size']} and upper left at {v['place']}.\n"
            # The first district guide predates the physical-end annotation.
            if "matrix_world" in v and match != "2026onwat_qm10":
                near = "red" if v["matrix_world"][0][3] > 8.27 else "blue"
                note += f"The window name follows the border. The camera is at the {near} end.\n"
    if alliance:
        index = json.loads((final/"alliance/index.json").read_bytes())
        masks = json.loads((final/"masks/index.json").read_bytes())
        camera_names = [v["name"] for v in index["cameras"]]
        if (set(camera_names) != {"view_red", "view_blue"} or len(camera_names) != 2 or index["match"] != match
                or index["ids"] != masks["ids"] or len(index["frames"]) != count):
            raise ValueError("Alliance masks must match the field labels")
        names.append("alliance/index.json")
        for j, (frame, field) in enumerate(zip(index["frames"], masks["frames"])):
            if any(frame[k] != field[k] for k in ("video_frame", "blender_frame", "source_frame", "job_index")):
                raise ValueError(f"Wrong camera time at {j}")
            for view in camera_names:
                name = f"alliance/{view}_{j:05d}.png"
                bots = frame[view]["robots"]
                if (frame[view]["file"] != Path(name).name or len(bots) != len(index["ids"])
                        or any(bots[r["slot"]]["id"] != int(code) or str(bots[r["slot"]]["team"]) != r["team"]
                               for code, r in index["ids"].items())
                        or not (final/name).is_file() or (final/name).resolve() != final/name):
                    raise ValueError(f"Bad alliance mask record at {j} for {view}")
                names.append(name)
        note += (f"\nThe {index['layout']} layout has a 1920 x 540 field window beginning at "
                 f"broadcast row {index['field_y0']}. Its labels refer to frames.mp4 before graphics.\n"
                 f"Video frame 0 corresponds to source frame {index['frames'][0]['source_frame']}. "
                 "All three cameras share this timeline. See alliance/index.json for camera positions, "
                 "masks and boxes in each end view, excluding opaque graphics. Use the place offsets "
                 "to move from local pixel coordinates to broadcast.mp4.\n")
    if review:
        data = json.loads(review.read_bytes())
        if (data["index_sha256"] != file_hash(final / "matcher/index.json") or
                set(data["review"]) != {c["file"] for c in crops["crops"]}):
            raise ValueError("Review and matcher index disagree")
        # Keep only the per-crop flags, without absolute paths or test answers.
        flags = {k: d["review"] for k, d in data["review"].items()}
        extra["matcher/review.json"] = json.dumps(flags, indent=1).encode()
        note += ("\nOptional study flags in matcher/review.json are keyed by JPEG name.\n"
                 "small = fewer than 500 visible target pixels in the field frame.\n"
                 "sparse = fewer than 18% of the projected box pixels visible.\n"
                 "crowded = more than half as many neighbouring pixels as target pixels\n"
                 "in the square. These flags are for review. No flagged image was removed.\n")
    extra["README.txt"] = note.encode() if readme is None else readme
    size = sum((final / n).stat().st_size for n in names)
    out.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(out.parent).free < size + 5_000_000_000:
        raise OSError("Insufficient disk space for archive and reserve")
    hashes = {}
    folder = match + "_synthetic/"
    with out.open("xb") as dest:
        try:
            with zipfile.ZipFile(dest, "w", allowZip64=True) as z:
                for name in names:
                    mode = zipfile.ZIP_DEFLATED if name.endswith(".json") else zipfile.ZIP_STORED
                    z.write(final / name, folder + name, compress_type=mode, compresslevel=3)
                    hashes[name] = file_hash(final / name)
                for name, data in extra.items():
                    z.writestr(folder + name, data, compress_type=zipfile.ZIP_DEFLATED)
                    hashes[name] = hashlib.sha256(data).hexdigest()
                manifest = "".join(f"{h}  {name}\n" for name, h in hashes.items()).encode()
                z.writestr(folder + "SHA256SUMS", manifest, compress_type=zipfile.ZIP_DEFLATED)
            dest.flush()
            with zipfile.ZipFile(out) as z:
                if len(z.infolist()) != len(hashes) + 1 or z.read(folder + "SHA256SUMS") != manifest:
                    raise ValueError("Archive inventory mismatch")
                for name, h in hashes.items():
                    with z.open(folder + name) as src:
                        if digest(src) != h:
                            raise ValueError(f"Bad archived file {name}")
        except BaseException:
            # This invocation created a new file exclusively. Never remove a previous export.
            dest.close()
            out.unlink()
            raise
    return dict(match=match, file=str(out), frames=count, crops=len(crops["crops"]),
                files=len(hashes) + 1, bytes=out.stat().st_size, source_bytes=size,
                sha256=file_hash(out), verified=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", type=Path, required=True, help="Finished full-match folder")
    parser.add_argument("--out", type=Path, required=True, help="New private ZIP file")
    parser.add_argument("--review", type=Path, help="Optional Q75 study flags and input index digest")
    parser.add_argument("--views", action="store_true", help="Include checked close-camera and broadcast masks")
    parser.add_argument("--alliance-masks", action="store_true", help="Include both verified district_alliance_truth.py exports")
    parser.add_argument("--alliance", action="store_true", help="Include both views from alliance_truth.py")
    args = parser.parse_args()
    print(json.dumps(package(args.final, args.out, args.review, args.alliance_masks, views=args.views,
                             alliance=args.alliance), indent=1))


if __name__ == "__main__":
    main()
