"""The centre row of an event's side views, measured two ways, no graphics card. PYTHONPATH=<code>/src

    side_row.py tags <event> <folder with videos> [-n 24] [--place JSON]      before the event's first match
    side_row.py field <event> <data/out folder> [--place JSON]                after its first ten matches: the check

tags    reads the tag corners in n videos spread over the event (kept in <--quads>/<match>.json) and fits the known lens with the centre row held
        at every candidate; the row with the smallest error over all matches wins.
field   solves each view's camera at every candidate from the same corners, puts the view's robots on the floor and compares them with the robots
        the field camera itself saw in the same frame; the row that brings the two closest wins.
Each way's rows go into <--quads>/<event>.json. Once both are there the answer is printed: the "side_place" for the queue entry (the middle of the two, per
side), or FRC_SIDE_VIEWS=off when they are more than LIMIT rows apart on either side. A side only one way could measure is off too.
--place: rows, swap and name_box of a screen other than Houston's, as in match.json (its centre is ignored)."""
import argparse
import json
import re
from pathlib import Path

import numpy as np

from frc_vision_scout import side_views as SV
from frc_vision_scout.layout import spec_from

LIMIT, ROWS, FT, NEAR_M = 40, range(560, 1181, 20), 3.281, 2.0
MIN_VIEWS = 5             # single views scatter by 20 to 40 rows


def screen(a, centre: int):
    d = json.loads(a.place) if a.place else {"rows": [752, 1080]}
    return spec_from({"field_y0": 160, "bar": "small_top", "bar_swap": True, "end_views": False, "side_views": True, "side_place": {**d, "centre": centre}})


def places(a) -> dict:
    return {c: SV.place_of(screen(a, c)) for c in ROWS}


def corners(video: Path, spec) -> dict:
    """{view: {tag: corners}} of the longest stretch in which the view stands still."""
    import cv2

    from frc_vision_scout.layout import normalise

    cv2.setNumThreads(1)
    at = SV.place_of(spec)
    v, reads = cv2.VideoCapture(str(video)), {w: [] for w in at.rects}
    for s in np.linspace(20, 150, 24):
        v.set(cv2.CAP_PROP_POS_MSEC, s * 1000)
        ok, f = v.read()
        if ok:
            f = normalise(f if f.shape[:2] == (1080, 1920) else cv2.resize(f, (1920, 1080)), spec, side_views=True)      # the views where every stage sees them
            for w, (x0, y0, x1, y1) in at.rects.items():
                reads[w].append((int(s * 30), SV.read_tags(f[y0:y1, x0:x1])))
    best = {w: max(SV.stretches(r), key=lambda s: s["n"], default={"quads": {}}) for w, r in reads.items()}
    return {w: {str(t): np.round(q, 2).tolist() for t, q in s["quads"].items()} for w, s in best.items()}


def tag_errors(quads: dict, w: str, P: dict) -> list:
    """Squared error (px, lens terms included) of the known lens at every candidate row, and the number of corners."""
    import cv2
    from scipy.optimize import least_squares

    from frc_vision_scout.view_tags import object_points

    X, U, out = np.concatenate([object_points(t) for t in quads]), np.concatenate(list(quads.values())), []
    for at in P.values():
        x0, y0 = at.rects[w][:2]
        prior, sigma = np.array([SV.FOCAL, at.half[w] - x0, at.centre[w] - y0, SV.K1, SV.K2]), np.array([SV.SIGMA_F, SV.SIGMA_C, 1, SV.SIGMA_K, SV.SIGMA_K])
        K = np.array([[prior[0], 0, prior[1]], [0, prior[0], prior[2]], [0, 0, 1.0]])
        un = cv2.undistortPoints(U.reshape(-1, 1, 2), K, np.array([SV.K1, SV.K2, 0, 0, 0.0]), P=K).reshape(-1, 2)
        fits = [least_squares(lambda p: np.r_[(SV._project(p, X) - U).ravel(), (p[:5] - prior) / sigma], np.r_[prior, r.ravel(), t.ravel()],
                              x_scale=np.r_[50, 50, 50, .1, .1, .2, .2, .2, 1, 1, 1], max_nfev=60).cost
                for r, t in zip(*cv2.solvePnPGeneric(X, un, K, None, flags=cv2.SOLVEPNP_SQPNP)[1:3])]
        out.append(2 * min(fits))
    return [np.array(out), len(U)]


def on_floor(cam: dict, uv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """View pixels on the plane 0.10 m above the floor; the second value says which lie in front of the camera."""
    import cv2

    R = cv2.Rodrigues(np.array(cam["rvec"]))[0]
    o = (-R.T @ np.array(cam["tvec"])).ravel()
    ray = np.c_[cv2.undistortPoints(uv.reshape(-1, 1, 2), np.array(cam["K"]), np.array(cam["dist"])).reshape(-1, 2), np.ones(len(uv))] @ R
    s = (0.10 - o[2]) / ray[:, 2]
    return (o + ray * s[:, None])[:, :2], s > 0


def field_errors(folder: Path, quads: dict, w: str, P: dict) -> np.ndarray | None:
    """Median distance (m) to the field camera's nearest robot at every candidate row."""
    import pandas as pd

    cams = json.loads((folder / "view_cameras.json").read_text())["cameras"]
    if [k for k in cams if SV.base(k) == w] != [w]:                       # the view moved in the match: the corners are of one part only
        return None
    t = pd.read_csv(folder / "tracks.csv", usecols=["frame", "x_m", "y_m", "status"])
    robots = {int(f): g[["x_m", "y_m"]].to_numpy() for f, g in t[(t.status == "detected") & t.x_m.notna()].groupby("frame")}
    x0, y0, x1, y1 = next(iter(P.values())).rects[w]
    b = pd.read_csv(folder / "view_detections.csv")
    b = b[(b["view"] == w) & (b.conf > 0.5) & b.frame.isin(robots) & (b.x0 > x0 + 5) & (b.x1 < x1 - 5) & (b.y1 < y1 - 8)]
    if len(b) < 50:
        return None
    out = []
    for at in P.values():
        cam = SV.solve(quads, w, at)
        if not cam.get("K"):
            out.append(np.nan)
            continue
        xy, front = on_floor(cam, b[["bx", "by"]].to_numpy(float) - [x0, y0])
        d = np.array([np.hypot(*(robots[int(f)] - p).T).min() if ok else NEAR_M for f, p, ok in zip(b.frame, xy, front)])
        out.append(np.median(np.minimum(d, NEAR_M)))
    return np.array(out)


def answer(rows: dict, place: dict | None = None) -> dict:
    """{"tags": {"blue": row, "red": row}, "field": {...}} -> {"side_place": ...} or {"off": why}"""
    centre = {}
    for w in ("blue", "red"):
        a, b = rows.get("tags", {}).get(w), rows.get("field", {}).get(w)
        if a is None or b is None:
            return {"off": f"{w}: only one way could measure it"}
        if abs(a - b) > LIMIT:
            return {"off": f"{w}: tags {a}, field camera {b}, more than {LIMIT} rows apart"}
        centre[w] = round((a + b) / 2)
    return {"side_place": {**(place or {"rows": [752, 1080]}), "centre": centre}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("way", choices=["tags", "field"])
    ap.add_argument("event")
    ap.add_argument("folder", type=Path)
    ap.add_argument("-n", type=int, default=24)
    ap.add_argument("--quads", type=Path, default=Path("side_quads"))
    ap.add_argument("--place", default="")
    a = ap.parse_args()
    a.quads.mkdir(parents=True, exist_ok=True)
    P, C = places(a), np.array(list(ROWS))
    if a.way == "tags":
        from frc_vision_scout.batch import match_order_key

        V = {m[1]: p for p in a.folder.rglob("*") if p.suffix in (".mp4", ".webm", ".mkv") and (m := re.match(rf"({a.event}_(?:qm|sf|f)\d+(?:m\d+)?)\b", p.name))}
        ms = sorted(V, key=match_order_key)
        for m in [ms[i] for i in sorted(set(np.linspace(0, len(ms) - 1, a.n + 2)[1:-1].astype(int))) if ms]:
            if not (a.quads / f"{m}.json").exists():
                (a.quads / f"{m}.json").write_text(json.dumps(corners(V[m], screen(a, 1000))))
    Q = {f.stem: {w: {int(t): np.array(q) for t, q in z.items()} for w, z in json.loads(f.read_text()).items()} for f in sorted(a.quads.glob(f"{a.event}_*.json"))}
    rows = {}
    for w in ("blue", "red"):
        if a.way == "tags":
            E = [tag_errors(q[w], w, P) for q in Q.values() if len(q[w]) >= 4]
            E = [(e, n) for e, n in E if np.sqrt(e.min() / n) < 1.0]
            total = np.sqrt(np.sum([e for e, _ in E], 0) / sum(n for _, n in E)) if E else None
            single, unit = [int(C[e.argmin()]) for e, _ in E], "px"
        else:
            E = [e for m, q in Q.items() if len(q[w]) >= 3 and (a.folder / m / "view_detections.csv").exists()
                 and (e := field_errors(a.folder / m, q[w], w, P)) is not None and np.isfinite(e).any()]
            total = np.nanmedian(E, 0) * FT if E else None
            single, unit = [int(C[np.nanargmin(e)]) for e in E], "ft"
        if len(E) < MIN_VIEWS:
            print(f"{a.event} {w}: {len(E)} usable views, {MIN_VIEWS} needed")
            continue
        i = int(np.nanargmin(total))
        rows[w] = int(C[i])
        print(f"{a.event} {w}: row {C[i]} by {a.way}, {len(E)} views, off by {total[i]:.2f} {unit}, at 1002 {np.interp(1002, C, total):.2f} {unit}; "
              f"single views {min(single)} to {max(single)}, middle {np.median(single):.0f}")
    f = a.quads / f"{a.event}.json"
    known = {**(json.loads(f.read_text()) if f.exists() else {}), a.way: rows}
    f.write_text(json.dumps(known))
    if {"tags", "field"} <= set(known):
        print(json.dumps(answer(known, json.loads(a.place) if a.place else None)))


if __name__ == "__main__":
    main()
