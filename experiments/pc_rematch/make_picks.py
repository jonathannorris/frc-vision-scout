"""make_picks.py <match folder> --by "<who read them>" key,column,row[,sigma[,d]] ...: writes landmark_picks.json from points read by hand in reference_field.png.

Keys as in field_geometry.landmark_xyz: tag27_c = the middle of tag 27, blue_upright_far_bottom = a tower post at the floor. sigma in pixels (1; 1.5 to 2 where a bar covers a part);
d: the tag was decoded (ref_tags.py), otherwise its middle was read off an enlarged picture (tag_tiles.py). The file before is kept as landmark_picks_before<n>.json. PYTHONPATH=src."""
import argparse
import json
from pathlib import Path

from frc_vision_scout.field_geometry import landmark_xyz


def points(args: list[str]) -> list[list]:
    out = []
    for a in args:
        key, u, v, *more = a.split(",")
        landmark_xyz(key)       # a key that the field does not have stops here
        out.append([key, float(u), float(v), float(more[0]) if more else 1.0, "tag decoded, middle" if more[1:] == ["d"] else "read off an enlarged picture"])
    if len({p[0] for p in out}) != len(out):
        raise SystemExit("a point is named twice")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--by", required=True)
    ap.add_argument("point", nargs="+")
    a = ap.parse_args(argv)
    p, f = points(a.point), a.folder / "landmark_picks.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    if old:
        f.rename(next(q for q in (a.folder / f"landmark_picks_before{n}.json" for n in range(1, 1000)) if not q.exists()))
    keep = {k: v for k, v in old.items() if k not in ("_doc", "points")}        # wall_tags_elsewhere and the like
    f.write_text(json.dumps({"_doc": f"Read by {a.by} in reference_field.png. Not confirmed by a person.", "points": p, **keep}, indent=1) + "\n")
    print(f"{f}: {len(p)} points" + (f", kept {sorted(keep)}" if keep else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
