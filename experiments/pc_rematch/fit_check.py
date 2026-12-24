"""fit_check.py <data/out/match> [...]: does a camera fit hold at the end walls, and how good is the picture? For the anchor of every new layout or camera position, before it is approved.
A small error alone proves little: the first fits of Indiana (rms 0.92 px) and Wisconsin (0.60 px) had no point at the walls, and put the wall tags 40-70 px and 3-4 px off.
Writes into each folder check.jpg (floor green, tops of walls and guardrails magenta, yellow box = where the fit puts a wall tag's white panel) and corners.jpg (the four corners enlarged).
Look at both: the lines must lie on the picture also where the fit had no point. If a wall tag is off, put the panels' centres into landmark_picks.json and fit again.
Prints per match the errors, which wall tags were used, the camera's height and the share of the floor in the picture (a floor point counts, not a whole robot; people in front are not counted).
Needs reference_field.png and calibration.json; PYTHONPATH=src. Processor only, a second a match."""
import json, sys
from pathlib import Path
import cv2, numpy as np
from frc_vision_scout import field
from frc_vision_scout.field_geometry import landmark_xyz
L, W, TOP, RAIL = 16.541, 8.069, 1.98, .508; WALL = (13, 14, 15, 16, 29, 30, 31, 32)
G, M, Y = (0, 255, 0), (255, 0, 255), (0, 255, 255)
def rows(im):
    """First and last row (excluded) of the picture that is not black."""
    k = np.flatnonzero(im.reshape(len(im), -1).mean(1) > 3); return int(k[0]), int(k[-1]) + 1
def floor(c, a, b, w):
    xs, ys = np.arange(.1, L, .1), np.arange(.1, W, .1); q = c.project(np.array([[x, y, 0.] for y in ys for x in xs])); return float(((q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= a) & (q[:, 1] < b)).mean())
def draw(c, im):
    im = cv2.resize(im, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    def line(a, b, col):
        p = c.project(np.linspace(a, b, 60).astype(float)) * 2
        for u, v in zip(p[:-1], p[1:]):
            if np.isfinite([*u, *v]).all() and max(abs(u).max(), abs(v).max()) < 8000: cv2.line(im, tuple(u.astype(int).tolist()), tuple(v.astype(int).tolist()), col, 1, cv2.LINE_AA)
    for x in (0, L):
        line((x, 0, 0), (x, W, 0), G); line((x, 0, TOP), (x, W, TOP), M); [line((x, y, 0), (x, y, TOP), M) for y in (0, W)]
    for y in (0, W): line((0, y, 0), (L, y, 0), G); line((0, y, RAIL), (L, y, RAIL), M)
    line((L / 2, 0, 0), (L / 2, W, 0), G)
    for t in WALL:
        x, y, z = landmark_xyz(f"tag{t}_c"); h = .1335; q = [(x, y - h, z - h), (x, y + h, z - h), (x, y + h, z + h), (x, y - h, z + h)]; [line(a, b, Y) for a, b in zip(q, q[1:] + q[:1])]
    return im
def main():
    for d in map(Path, sys.argv[1:]):
        j = json.loads((d / "calibration.json").read_text()); c = field.Camera.from_dict(j["camera"]); p = d / "reference_field.png"; im = cv2.imread(str(p)) if p.exists() else None; w, a, b = 1920, 0, 540
        if im is not None:
            w = im.shape[1]; a, b = rows(im); big = draw(c, im); cv2.imwrite(str(d / "check.jpg"), big, [1, 90]); tiles = []
            for x in (0, L):
                for y in (0, W):
                    u, v = np.clip(c.project(np.array([[x, y, .8]]))[0] * 2, (240, 240), (big.shape[1] - 240, big.shape[0] - 240)).astype(int); tiles.append(cv2.resize(big[v - 240:v + 240, u - 240:u + 240], None, fx=1.6, fy=1.6))
            cv2.imwrite(str(d / "corners.jpg"), np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])]), [1, 90])
        s = j["fit_summary"]["all"]; q = {t: c.project(np.array([landmark_xyz(f"tag{t}_c")], float))[0] for t in WALL}; seen = [t for t, v in q.items() if 0 <= v[0] < w and a <= v[1] < b]; used = sorted({int(l["key"][3:].split("_")[0]) for l in j["landmarks"] if l["kind"] == "point" and l["key"].startswith("tag")} & set(WALL))
        print(f"{d.name}: rms {s['residual_px']['rms']:.2f} px, held-out {s['heldout_px']['rms']:.2f}; wall tags in the picture {seen or 'none'}, used in the fit {used or 'NONE: the walls are unproven, look at check.jpg'}; camera {c.center[2]:.1f} m high; floor in the picture {floor(c, a, b, w):.0%}" + ("" if im is not None else " (no reference picture: rows 0-539 taken)"))
if __name__ == "__main__": main()
