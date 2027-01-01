"""left_out_tags.py <match folder> [line ...]: how good is a first camera fit at tags it has not seen, and does a traced line harm it?

One group of tags at a time is left out (the two of a hub face, of a tower or of an outpost together, a trench tag alone), the camera is fitted again without them, and the distance of each
left-out tag from its place is measured in inches, level at the tag's own height. Without a line named: the fit as it stands. With lines (far_floor, near_floor, far_rail_top,
near_rail_top, ...): with and without each. The rule is in docs/pipeline.md, "The first fit of a new layout or camera position". Needs landmarks.json; PYTHONPATH=src. Writes nothing."""
import argparse
import json
from pathlib import Path

import numpy as np

from frc_vision_scout import field

PAIRS = [(13, 14), (15, 16), (29, 30), (31, 32), (2, 11), (21, 24), (5, 8), (18, 27), (3, 4), (19, 20), (9, 10), (25, 26)]
GOOD, FAIL = (8, 4), 12     # worst and middle distance of a good fit; worst of one that fails (agents' practice since 30 Dec 2026)


def number(key: str) -> int | None:
    return int(key[3:].split("_")[0]) if key.startswith("tag") else None


def group(tag: int) -> tuple:
    return next((p for p in PAIRS if tag in p), (tag,))


def inches(cam, p: dict) -> float:
    at = cam.to_plane_z(np.array([p["uv"]], float), p["xyz"][2])[0, :2]
    return float(np.hypot(*(at - np.array(p["xyz"][:2])))) / .0254


def left_out(points: list[dict], lines: list[dict], solve) -> dict[int, float]:
    """Tag -> inches off while its group was left out. solve(points, lines) gives the camera."""
    used, out = [p for p in points if not p["check_only"]], {}
    for g in sorted({group(number(p["key"])) for p in used if number(p["key"]) is not None}):
        mine = [p for p in used if number(p["key"]) in g]
        cam = solve([p for p in used if number(p["key"]) not in g], lines)
        for t in g:
            own = [p for p in mine if number(p["key"]) == t]
            own = [p for p in own if p["key"].endswith("_c")] or own
            if own:
                out[t] = float(np.mean([inches(cam, p) for p in own]))
    return out


def words(d: dict[int, float]) -> str:
    v = np.array(list(d.values()))
    return f"worst {v.max():.1f}, middle {np.median(v):.1f}, rms {np.sqrt((v ** 2).mean()):.1f} in"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("line", nargs="*")
    a = ap.parse_args(argv)
    meta, points, lines = field.load_landmarks(a.folder.name, a.folder / "landmarks.json")
    start, prior = field.Camera.from_dict(meta["camera_init"]), field.FIT_PRIORS.get(meta.get("fit_prior"), field.AUTO_PRIOR_RECT)

    def solve(p, ln):
        return field.fit(p, ln, verbose=False, cam_init=start, prior=prior)[0]

    if not a.line:
        d = left_out(points, [ln for ln in lines if not ln["check_only"]], solve)
        v = list(d.values())
        verdict = "FAIL" if max(v) > FAIL else "good" if max(v) < GOOD[0] and np.median(v) < GOOD[1] else "between: look harder"
        print(f"{a.folder.name}: {len(d)} tags; {words(d)}: {verdict}")
        print("  " + ", ".join(f"tag {t} {x:.1f}" for t, x in d.items()))
    everything = [dict(ln, check_only=False) for ln in lines]
    full = left_out(points, everything, solve) if a.line else {}
    for name in a.line:
        if name not in {ln["line"] for ln in lines}:
            raise SystemExit(f"no line {name}; there are {sorted({ln['line'] for ln in lines})}")
        less = left_out(points, [ln for ln in everything if ln["line"] != name], solve)
        print(f"{name}: with it {words(full)}; without it {words(less)}; closer without: {sum(less[t] < full[t] for t in full)} of {len(full)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
