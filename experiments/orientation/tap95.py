"""tap95.py <tap_list.csv> <crops folder> <pictures folder> [<other pictures>]: one good picture per unsettled team for the owner's one tap on the front.

For every team of fronts95.py's list, over its matches with stored pictures (headings --only cut): the largest, sharpest look
with a sure angle and a steady network quarter, robot near the middle of its speed range (slow), not hidden. Writes
<team>.jpg (the picture, enlarged, with the chassis outline and its four sides numbered 0-3 in the network's quarters) and
<team>_plain.jpg (without marks), and adds to the list: picture, match, frame. A tap on side k means owner_fronts.json {team: k}.
Other pictures (experiment 96's best_pictures/ with index.csv: team, match, frame) serve the teams without stored crops:
plain, no numbers; after a tap the side is turned into a quarter with that match's headings at that frame.
Reads the pipeline's folders (FRC_OUT_DIR). CPU, no video."""
import csv
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from frc_vision_scout import config as cfg
from frc_vision_scout import headings as H

SIDE, Z = 0.87, 0.167      # a usual bumper: 34 in outside, top edge 6.6 in up


def best_looks(m: str, crops: Path, teams: set) -> list:
    rep = json.loads((cfg.out_dir(m) / H.REPORT_FILE).read_text())["robots"]
    want = {s: r["team"] for s, r in rep.items() if r["team"] in teams}
    if not want or not (crops / f"{m}{H.CROPS_SUFFIX}").exists():
        return []
    D = pd.read_csv(cfg.out_dir(m) / H.CSV_FILE)
    D = D[D.slot.isin(want) & (D.sure == 1) & (D.front_p >= .95)]
    T, X, _ = H.load_crops(m, crops, H.LOOK_STEP)
    z = np.load(H.looks_path(m))
    tr = pd.DataFrame(dict(frame=T.frame, al=T.al, x=T.x, y=T.y, i=np.arange(len(T))))[T.cam == 0]
    P, out = (z["p"].astype(np.float32) / 255) ** 2, []
    q = H.summary(P / np.maximum(P.sum(1, keepdims=True), 1e-9))[1]
    near = tr.groupby("frame")
    boxes_xy = tr[["x", "y"]].to_numpy(float)
    link = pd.DataFrame(dict(slot=np.load(H.looks_path(m).with_name("slots.npy")), frame=T.frame, look=np.arange(len(T))))
    for s, t in want.items():
        g = link[link.slot == H.SLOTS.index(s)].merge(D[D.slot == s], on="frame", suffixes=("_i", ""))
        for r in g.itertuples():
            row = T.iloc[r.look]
            if row.cam != 0 or q[r.look] < .8:
                continue
            others = boxes_xy[near.indices.get(r.frame, [])]
            d = np.hypot(*(others - [row.x, row.y]).T)
            if (np.sort(d)[1:2] < 1.3).any():      # another robot beside it
                continue
            im = X[r.look]
            sharp = cv2.Laplacian(cv2.cvtColor(im[20:70, 25:95], cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
            out.append((float(min(row.ppm, 130) / 130 + min(sharp, 1500) / 1500 + q[r.look]), t, m, int(r.frame), int(r.look),
                        float(r.angle + 90 * r.quarter)))
    keep = {}
    for c in out:
        if c[1] not in keep or c[0] > keep[c[1]][0]:
            keep[c[1]] = c
    cam = H.Cam(json.loads((cfg.out_dir(m) / "calibration.json").read_text())["camera"])
    return [(c, X[c[4]].copy(), T.iloc[c[4]], cam) for c in keep.values()]


def draw(im, row, cam, deg):
    k, S = row.ppm / H.PX_PER_M, 6
    big = cv2.resize(im, None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC)
    a = np.radians(deg + np.array([45, 135, 225, 315]))          # corners, counter-clockwise from the front's left
    c = np.c_[row.x + SIDE / 2 ** .5 * np.cos(a), row.y + SIDE / 2 ** .5 * np.sin(a), np.full(4, Z)]

    def px(p):
        uv = cam.project(p)
        return ((uv - [row.bu, row.bv]) / k + [H.TILE_CX, H.TILE_CY]) * S

    u = px(c)
    cv2.polylines(big, [np.round(u).astype(int)], True, (0, 255, 255), 2, cv2.LINE_AA)
    mid = np.array([row.x, row.y, Z])
    for q in range(4):
        t = np.radians(deg + 90 * q)
        p = px((mid + [.62 * np.cos(t), .62 * np.sin(t), 0])[None])[0]
        cv2.circle(big, tuple(np.round(p).astype(int)), 17, (0, 255, 255), -1, cv2.LINE_AA)
        cv2.putText(big, str(q), tuple(np.round(p + [-8, 9]).astype(int)), 0, .85, (0, 0, 0), 2, cv2.LINE_AA)
    return big, cv2.resize(im, None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC)


def main():
    lst, crops, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(lst)))
    teams, best = {r["team"] for r in rows}, {}
    for d in sorted(cfg.OUT_DIR.iterdir()):
        if (d / H.REPORT_FILE).exists():
            for c, im, row, cam in best_looks(d.name, crops, teams):
                if c[1] not in best or c[0] > best[c[1]][0][0]:
                    best[c[1]] = (c, im, row, cam)
    other = {x["team"]: x for x in csv.DictReader(open(Path(sys.argv[4]) / "index.csv"))} if len(sys.argv) > 4 else {}
    for r in rows:
        b = best.get(r["team"])
        r.update(picture="", numbered="", match="", frame="")
        if b:
            c, im, row, cam = b
            for name, x in zip((f"{c[1]}.jpg", f"{c[1]}_plain.jpg"), draw(im, row, cam, c[5])):
                cv2.imwrite(str(out / name), x, [cv2.IMWRITE_JPEG_QUALITY, 88])
            r.update(picture=f"{c[1]}.jpg", numbered="yes", match=c[2], frame=c[3])
        elif r["team"] in other and (Path(sys.argv[4]) / f"{r['team']}.jpg").exists():
            shutil.copy(Path(sys.argv[4]) / f"{r['team']}.jpg", out / f"{r['team']}.jpg")
            r.update(picture=f"{r['team']}.jpg", numbered="no", match=other[r["team"]]["match"], frame=other[r["team"]]["frame"])
    with open(lst, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]) if rows else ["team"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} teams, {sum(bool(r['picture']) for r in rows)} with a picture")


if __name__ == "__main__":
    main()
