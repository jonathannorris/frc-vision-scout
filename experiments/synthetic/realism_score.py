"""Whole-crop, bumper, carpet, fuel and video checks at named source frames.

Example from the project root:
    .venv/bin/python experiments/synthetic/realism_score.py --final JOB/render_NAME/final \
        --real REF/MATCH --indices 0,300,700 --out PRIVATE/sheets --label 00

The real directory holds real_f<source>.png, made locally by realism_refs.py.
A second --before FINAL adds the control between real and trial. The two
simulations share the same list of real detections and the same neutral
patches. Numbers are appearance proxies, not detector or matcher scores.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from collections import defaultdict

import cv2
import numpy as np

import synth_camera as SC
from realism_refs import caption, crop, grid, load_match


def gray(a):
    return cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float32)


def yellow(a):
    return cv2.inRange(cv2.cvtColor(a, cv2.COLOR_BGR2HSV), (19, 70, 90), (34, 255, 255))


def edge(g):
    return float((np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean()) / 2)


def lines(g):
    return float(np.abs(np.diff(g, axis=0)).mean() / max(.1, np.abs(g[2:] - g[:-2]).mean()))


def fields(im):
    g = gray(im[140:462, 200:1720])
    diff = np.abs(np.diff(g[20:308], axis=1))
    edges = (np.arange(diff.shape[1])+201) % 8 == 0
    return dict(luma=g.mean(), contrast=g.std(), bright_pct=(g >= 235).mean()*100, edge=edge(g),
                block_ratio=diff[:, edges].mean() / max(.1, diff[:, ~edges].mean()),
                detail=(g-cv2.GaussianBlur(g, (0, 0), 1)).std(),
                yellow_pct=yellow(im[180:440, 100:1820]).astype(bool).mean()*100)


def carpet(ims):
    """Only quiet, nearly neutral carpet-scale patches in ALL images.

    Limit to the playable floor, above the near guardrail. Exclude white
    lines, big level changes and bright/hue outliers on every side.
    """
    coords = [(x, y) for x0, x1 in [(318,526), (739,1180), (1392,1606)]
              for x in range(x0, x1-23, 24) for y in range(178, 291-23, 24)]
    rows, keep = [], np.ones(len(coords), bool)
    for im in ims:
        g = gray(im[:540])
        fine = g - cv2.GaussianBlur(g, (0, 0), 1)
        vals = []
        for k, (x, y) in enumerate(coords):
            q = np.s_[y:y+24, x:x+24]
            rgb = im[q].mean((0, 1))[::-1]
            a = g[q]
            keep[k] &= (60 < a.mean() < 197 and a.std() < 13 and np.ptp(rgb) < 32 and np.ptp(a) < 93)
            vals.append([*rgb, a.std(), fine[q].std()])
        rows.append(np.array(vals))
    keys = ("carpet_R", "carpet_G", "carpet_B", "carpet_sd", "carpet_fine")
    return [[dict(zip(keys, p)) for p in row[keep]] for row in rows]


def balls(im, cam):
    """Review's single-ball test with local scale projected on the ground."""
    roi = im[180:440, 100:1820]
    n, lab, stats, cent = cv2.connectedComponentsWithStats(yellow(roi), 8)
    ix = np.arange(1, n)
    x, y, w, h, area = stats[1:].T
    ok = (area >= 45) & (area < 1400) & (w >= 8) & (h >= 8) & (w/h >= .72) & (w/h <= 1.4) & (area > .56*w*h)
    ix = ix[ok]
    if not len(ix):
        return []
    mw = SC.blender_matrix_world(cam)
    eye = mw[:3, 3]
    rays = SC.cam_rays(cam, cent[ix]+[100, 180]) @ SC.rodrigues(cam["rvec"])
    r = 5.91*.0254/2
    p = eye + rays * ((r-eye[2])/rays[:, 2:3])
    # Circumference in the plane normal to the line of sight. Two orthogonal
    # diameters allow for local differences in radial and tangential scale.
    side = np.cross(rays, [0., 0., 1.])
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    up = np.cross(side, rays)
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    def diameter(v):
        return np.linalg.norm(SC.project(cam, p+r*v) - SC.project(cam, p-r*v), axis=1)
    expected = np.sqrt(diameter(side)*diameter(up))
    actual = 2*np.sqrt(stats[ix, 4]/np.pi)
    records = []
    for j, k in enumerate(ix):
        ratio = actual[j]/expected[j]
        if not (.65 < ratio < 1.35 and 0 <= p[j, 0] <= 16.54 and 0 <= p[j, 1] <= 8.07):
            continue
        x, y, w, h, area = stats[k]
        colors = roi[y:y+h, x:x+w][lab[y:y+h, x:x+w] == k]
        val = gray(colors.reshape(1, -1, 3))
        low, high = np.percentile(val, [10, 90])
        R, G, B = np.median(colors, axis=0)[::-1]
        records.append(dict(ball_R=R, ball_G=G, ball_B=B, ball_d=actual[j], ball_relative=ratio,
                            ball_spread=high-low, ball_high=high, ball_low=low))
    return records


def robot_stats(im, alliance):
    g = gray(im)
    h, w = g.shape
    body = im[:round(.62*h), round(.08*w):round(.92*w)]
    upper = gray(body)
    # The bottom strip can include paint or a neighbouring robot.
    strip = im[round(.62*h):].astype(np.int16)
    a, b = (2, 0) if alliance=="red" else (0, 2)
    cloth = strip[(strip[:, :, a] - strip[:, :, b] > 28) & (strip[:, :, a] - strip[:, :, 1] > 18)]
    stats = dict(crop_luma=g.mean(), crop_sd=g.std(), crop_edge=edge(g), row_ratio=lines(g),
                 body_luma=upper.mean(), body_edge=edge(upper), body_sd=upper.std(),
                 dark_pct=(upper < 63).mean()*100, hot_pct=(upper >= 220).mean()*100,
                 load_pct=yellow(body).astype(bool).mean()*100)
    if len(cloth) >= 71:
        R, G, B = np.median(cloth, axis=0)[::-1]
        stats.update(cloth_R=R, cloth_G=G, cloth_B=B, cloth_sd=cloth[:, a].std(),
                     cloth_chroma=np.median(np.ptp(cloth, axis=1)))
    return stats


def color_dist(a, b):
    """Mean of three 1D earth mover distances on 8-bit RGB histograms."""
    def cdf(im):
        return np.stack([np.bincount(p.ravel(), minlength=256).cumsum()/p.size for p in cv2.split(im)])
    return float(np.abs(cdf(a) - cdf(b)).sum(1).mean())


def view_stats(im):
    # Exclude the score graphic and coloured outline.
    return {f"{side}_{name}_{key}": value
            for side, x in (("red", 6), ("blue", 971))
            for name, yy in (("hall", slice(552, 690)), ("play", slice(716, 914)))
            for g in [gray(im[yy, x:x+938])]
            for key, value in dict(luma=g.mean(), sd=g.std(), bright=(g > 234).mean()*100, edge=edge(g)).items()}


def reduce_rows(rows):
    out = {}
    for k in sorted(set().union(*(d.keys() for d in rows))):
        nums = [d[k] for d in rows if k in d]
        out[k] = round(float(np.median(nums)), 3)
    return dict(n=len(rows), **out)


def write(path, im):
    if not cv2.imwrite(str(path), im, [cv2.IMWRITE_JPEG_QUALITY, 96]):
        raise OSError(path)


def real_box(t, j):
    return np.array([t["b"+str(k)][j] for k in range(4)], float)


def match_crops(fr, r, f, cam):
    j = f - fr["tracks_f0"]
    t = fr["tracks"][r["slot"]]
    if not 0 <= j < len(t["x"]) or t["status"][j] != "d":
        return
    b = real_box(t, j)
    w, h = b[2:] - b[:2]
    if not (60 <= w <= 165 and 42 <= h <= 120):
        return
    diff = np.hypot(r["x"] - t["x"][j], r["y"] - t["y"][j])
    if diff > .3048:
        return
    rc = (b[:2] + b[2:]) / 2
    sc = SC.project(cam, [[r["x"], r["y"], r["z"]+.265]])[0]
    if np.linalg.norm(sc-rc) > 24:
        return
    # Take the same size and same centres in every comparison even if a
    # different mask occludes more of the new robot.
    return rc, sc, (int(w), int(h))


def read(path):
    im = cv2.imread(str(path))
    if im is None:
        raise OSError(path)
    return im


def compare(final, real, indices, out, label, before=None, sheets=(), mode="full", replayed=False,
            pairs=None, dashboard=None):
    folders = ([before] if before else []) + [final]
    truth = [json.loads((p/"truth.json").read_text()) for p in folders]
    names = ["Real"] + (["Before"] if before else []) + [label]
    cam, match = truth[0]["camera"], truth[0]["match"]
    if any(t["match"] != match for t in truth):
        raise ValueError("Expected replays of one match")
    fr, meta = load_match(match,dashboard) if dashboard else load_match(match)
    locked = {}
    if pairs:
        original = json.loads(pairs.read_bytes())
        if original["match"] != match:
            raise ValueError("The fixed detections must be from the same match")
        for m in original["moments"]:
            locked[m["index"]] = (m["source"], {str(o["team"]): o for o in m["robots"]})
    if len(set(names)) != len(names):
        raise ValueError("Choose a unique run label")
    samples = [defaultdict(list) for _ in names]
    frames = []
    # Sparse or nonmonotone render lists: map by the actual Blender frame, never file order.
    for t in truth:
        bf = {q["blender_frame"]: q["index"] for q in t["render"]["timing"]["frames"]}
        frames.append({bf[f["blender_frame"]]: f for f in t["frames"]})
    if not indices:
        indices = sorted(frames[-1])
    out.mkdir(parents=True, exist_ok=True)
    crops, detailed = defaultdict(list), []
    for i in indices:
        moments = [ff[i] for ff in frames]
        f = moments[0]["source_frame"]
        if not all(m["source_frame"] == f for m in moments):
            raise ValueError(f"Frame {i} differs between jobs")
        prefix = "full" if mode == "full" else "field"
        ims = [read(real/f"real_f{f}.png")] + [read(p/f"{prefix}_{i:05}.png") for p in folders]
        if mode == "field":
            ims[0] = ims[0][:540]
        if not all(im.shape == ims[0].shape for im in ims):
            raise ValueError(f"Dimensions at {i}")
        if sheets is None or i in sheets:
            titles = [f"REAL    {match}    source {f}    {f/fr['fps']:.2f} s"]
            titles += [f"SIMULATED    {n}    job {i}    source {f}" for n in names[1:]]
            tiles = [caption(a, title, (239, 234, 228) if j == 0 else (173, 223, 248), .65)
                     for j, (a, title) in enumerate(zip(ims, titles))]
            write(out/f"{label}_i{i:04d}_s{f:04d}.jpg", grid(tiles, len(tiles), gap=8))
        patches = carpet(ims)
        per = []
        for k, (im, bucket) in enumerate(zip(ims, samples)):
            bucket["field"].append(fields(im))
            if mode == "full":
                bucket["views"].append(view_stats(im))
            bucket["carpet"].extend(patches[k])
            bucket["ball"].extend(balls(im, cam if k == 0 else truth[k-1]["camera"]))
            per.append(bucket["field"][-1])
        detailed.append(dict(index=i, source=f, fields=per, robots=[]))
        for j, r in enumerate(moments[0]["robots"]):
            rs = [m["robots"][j] for m in moments]
            if not all((z["slot"], z["team"], z["alliance"]) == (r["slot"], r["team"], r["alliance"]) and
                       (replayed or np.allclose([z["x"], z["y"], z["z"]], [r["x"], r["y"], r["z"]], atol=1e-5)) for z in rs):
                raise ValueError(f"Pose or identity changed at {i}/{r['slot']}")
            if pairs:
                source, records = locked[i]
                if source != f:
                    raise ValueError("Real crop frame changed")
                row = records.get(str(r["team"]))
                hit = (np.array(row["real"]), np.array(row["sim"]), tuple(row["size"])) if row else None
            else:
                hit = match_crops(fr, r, f, cam)
            if hit is None:
                continue
            rc, sc, size = hit
            # The original detections and eligibility are fixed. When a heading
            # change caused a different contact, centre each crop on its actual
            # simulated robot. Report the difference even for a bad replay.
            centres = [rc]+[SC.project(t["camera"], [[z["x"], z["y"], z["z"]+.265]])[0]
                            for t, z in zip(truth, rs)]
            windows = [crop(im, c, size) for im, c in zip(ims, centres)]
            speed = r["speed"]/.3048
            boxes_seen = [size] + [(np.subtract(z["box_visible"][2:], z["box_visible"][:2]).tolist()
                                    if z["box_visible"] else [0, 0]) for z in rs]
            stats = []
            for k, (wnd, bucket) in enumerate(zip(windows, samples)):
                metrics = robot_stats(wnd, r["alliance"])
                metrics.update(width=boxes_seen[k][0], height=boxes_seen[k][1])
                if k:
                    z = rs[k-1]
                    metrics["track_shift_ft"] = np.hypot(z["x"]-r["x"], z["y"]-r["y"])/.3048
                    metrics["centre_shift_px"] = np.linalg.norm(centres[k]-sc)
                    metrics["centre_error_px"] = np.linalg.norm(centres[k]-rc)
                    metrics["speed_ft_s"] = z["speed"]/.3048
                    metrics["rgb_distance"] = color_dist(windows[0], wnd)
                    h, w = wnd.shape[:2]
                    top = np.s_[:round(.62*h), round(.08*w):round(.92*w)]
                    metrics["body_distance"] = color_dist(windows[0][top], wnd[top])
                    metrics["width_error"] = abs(boxes_seen[k][0] - size[0])
                    metrics["height_error"] = abs(boxes_seen[k][1] - size[1])
                    for key in ("body_luma", "body_edge", "crop_luma", "crop_sd", "crop_edge", "load_pct", "dark_pct"):
                        metrics[key+"_error"] = abs(metrics[key]-stats[0][key])
                stats.append(metrics)
                for category in ("robot", r["team"], r["alliance"], "slow" if speed < 2 else "fast" if speed > 5 else "mid"):
                    bucket[category].append(metrics)
            detailed[-1]["robots"].append(dict(team=r["team"], speed=speed, real=rc.tolist(), sim=sc.tolist(),
                                               centres=[c.tolist() for c in centres],size=size, measurements=stats))
            if sheets is None or i in sheets:
                tiles = []
                for k, (im, c, name) in enumerate(zip(ims, centres, names)):
                    tile = cv2.resize(crop(im, c, (172, 106)), (344, 212), interpolation=cv2.INTER_CUBIC)
                    v = rs[k-1]["speed"] if k else (None if pairs else fr["tracks"][r["slot"]]["sp"][f-fr["tracks_f0"]])
                    text = f"{v/.3048:.1f} ft/s" if v is not None else ""
                    tiles.append(caption(tile, f"{r['team']}   {name}   i{i}   {text}"))
                crops[r["team"]].append(grid(tiles, len(ims)))
    for team, rows in crops.items():
        for start in range(0, len(rows), 6):
            write(out / f"{label}_team{team}_{start//6+1}.jpg", np.vstack(rows[start:start+6]))
    scores = {name: {group: reduce_rows(rows) for group, rows in bucket.items()} for name, bucket in zip(names, samples)}
    for group in ["field", "carpet", "ball", "robot", *truth[0]["teams"].values()]:
        vals = [s.get(group, {}) for s in scores.values()]
        keys = None if group in ("field", "carpet", "ball") else ["n", "body_luma", "body_edge", "load_pct", "crop_luma", "rgb_distance", "body_distance"]
        print(group, {nm: d if keys is None else {k: d[k] for k in keys if k in d} for nm, d in zip(names, vals)})
    with (out / f"{label}_scores.json").open("w") as fp:
        json.dump(dict(match=match, final=[str(p) for p in folders], indices=indices, scores=scores, moments=detailed,
                       pairs=str(pairs) if pairs else None),
                  fp, indent=1, default=lambda v: round(float(v), 5), allow_nan=False)
    return scores


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--final", required=True, type=Path)
    p.add_argument("--real", required=True, type=Path)
    p.add_argument("--before", type=Path)
    p.add_argument("--pairs", type=Path, help="keep detection choices and real crop windows from this scores.json")
    p.add_argument("--dashboard", type=Path, help="directory containing a saved export for this match")
    p.add_argument("--replayed", action="store_true", help="recenter on revised positions after contact simulation")
    p.add_argument("--indices", help="comma-separated job indices, default all in the finished truth")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--sheets", default="all", help="all, none or comma-separated indices")
    p.add_argument("--mode", choices=["full", "field"], default="full")
    a = p.parse_args()
    sheets = None if a.sheets == "all" else [] if a.sheets == "none" else list(map(int, a.sheets.split(",")))
    compare(a.final, a.real, list(map(int, a.indices.split(","))) if a.indices else None,
            a.out, a.label, a.before, sheets, a.mode, a.replayed, a.pairs, a.dashboard)


if __name__ == "__main__":
    main()
