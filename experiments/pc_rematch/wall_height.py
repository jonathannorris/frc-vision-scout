"""wall_height.py <out root> <event> [px]: does the fitted camera hold ABOVE the floor too? For every fit, how far its wall tags (13-16 and 29-32, centres 0.55 m up) lie above (-) or below (+) the ones read in the picture, as a
median in pixels and in metres of height, and the tower feet as the measure on the floor. "<<<" where the median is more than px (default 2.5) off. A wide-angle camera whose picture was stretched by the broadcast fits the floor
and the rails but not the walls (2026txcmp2: 4 to 5 px at the tags): robot positions are right there, heights are not to be trusted (robot heights, the arcs of flights). PYTHONPATH=src."""
import json, sys, numpy as np
from pathlib import Path
from frc_vision_scout import field
from frc_vision_scout.batch import match_order_key
from frc_vision_scout.field_geometry import landmark_xyz
WALL = {f"tag{t}" for t in (13, 14, 15, 16, 29, 30, 31, 32)}


def offsets(cam, points: list) -> dict | None:
    """points: [[key, u, v, ...], ...] as in landmark_picks.json. None with fewer than three wall tags."""
    W = [p for p in points if p[0].split("_")[0] in WALL]; T = [p for p in points if "_upright_" in p[0]]
    if len(W) < 3: return None
    X = np.array([landmark_xyz(p[0]) for p in W], float); uv = cam.project(X); up = cam.project(X + [0, 0, .1]); dv = uv[:, 1] - np.array([p[2] for p in W], float); perm = (uv[:, 1] - up[:, 1]) / .1
    feet = cam.project(np.array([landmark_xyz(p[0]) for p in T], float))[:, 1] - np.array([p[2] for p in T], float) if T else np.zeros(0)
    return {"n": len(W), "px": round(float(np.median(dv)), 1), "height_m": round(float(-np.median(dv / perm)), 3), "feet_px": round(float(np.median(feet)), 1) if len(feet) else None}


def main():
    O, e, lim = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 2.5; n = bad = 0
    for d in sorted((p for p in O.glob(e + "_*") if (p / "calibration.json").exists() and (p / "landmark_picks.json").exists()), key=lambda p: match_order_key(p.name)):
        o = offsets(field.Camera.from_dict(json.loads((d / "calibration.json").read_text())["camera"]), json.loads((d / "landmark_picks.json").read_text())["points"])
        if o: n += 1; f = abs(o["px"]) > lim; bad += f; print(d.name, f"wall tags {o['px']:+.1f} px = {o['height_m']:+.3f} m of height ({o['n']} tags), tower feet {o['feet_px']} px", "<<<" if f else "")
    print(f"{e}: {n} fits with wall tags, {bad} of them more than {lim} px off in height")


if __name__ == "__main__": main()
