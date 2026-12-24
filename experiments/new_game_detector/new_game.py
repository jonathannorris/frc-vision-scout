"""Teach the detector a new game from a few dozen labelled stills (experiment 110; the recipe is in docs/seasons.md).

    new_game.py stills DIR --train MATCH ... --test MATCH ... [--per-match 10]     stills, today's boxes on them, sheets with a grid
    new_game.py labels DIR                                                         labels.txt -> labels.json, and the labels drawn for a second look
    new_game.py tiles DIR --old IMAGE_FOLDER ... [--counts 25 50]                  training tiles, lists and one yaml a run
    new_game.py predict DIR WEIGHTS NAME                                           the pipeline's detector with these weights on the test stills
    new_game.py score DIR NAME ...                                                 robots found, colours, boxes on no robot

Run with the pipeline's settings (FRC_SEASON, FRC_OUT_DIR, FRC_NAS_DIR); the matches must have been through the batch as far as the detection. No match may be in both lists.

labels.txt has one line a still, numbered as on the sheets; coordinates are those of the grid (rows of the field picture):
    12: k 0 2; r 1 640 250 750 330 o; a b 1475 225 1570 315; i 440 215 495 280
k: keep these boxes. r: this box, corrected. f: keep, the other alliance. a r / a b: a robot without a box. i: a region that is not scored (mostly hidden, or nobody can say). o: partly hidden.
A box holds bumpers and body as today's detector draws it, without a raised lift or arm; a robot of which less than about a third shows is an "i"."""
import argparse
import csv
import json
import os
import random
from pathlib import Path

import cv2
import numpy as np

TILE_X, TW, TH = (0, 427, 853, 1280), 640, 320      # as detect_train
Y0, Y1 = 100, 470                                   # rows of the field picture on the sheets
COLOUR = {"red": (60, 60, 255), "blue": (255, 150, 40)}


def inter(a, b) -> float:
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def area(a) -> float:
    return (a[2] - a[0]) * (a[3] - a[1])


def iou(a, b) -> float:
    i = inter(a, b)
    return i / (area(a) + area(b) - i)


def stills(d: Path, train: list[str], test: list[str], per: int, seed: int) -> None:
    import pandas as pd

    from frc_vision_scout import config as cfg
    from frc_vision_scout.video import iter_frames_selected

    if set(train) & set(test):
        raise SystemExit(f"both to train and to test on: {sorted(set(train) & set(test))}")
    rng, jobs, info = random.Random(seed), [], {}
    (d / "frames").mkdir(parents=True, exist_ok=True)
    (d / "sheets").mkdir(exist_ok=True)
    for part, ms in (("test", test), ("train", train)):
        for m in ms:
            fps, ev = cfg.use_match(m), json.loads((cfg.OUT_DIR / m / "overlay_summary.json").read_text())["events"]
            step = (ev["match_end"] - ev["match_start"]) / fps / per      # one still in each tenth of the match: auto and the last seconds are in it
            jobs += [(part, m, int(ev["match_start"] + (i + rng.uniform(.1, .9)) * step * fps), i) for i in range(per)]
    turn = {m: rng.sample(range(per), per) for m in train}      # the first 25 or 50 stills are spread over all matches and over the whole match
    order = {j[1:3]: n for n, j in enumerate(sorted((j for j in jobs if j[0] == "train"), key=lambda j: (turn[j[1]][j[3]], rng.random())))}
    for m in train + test:
        cfg.use_match(m)
        mine, D = {j[2]: j for j in jobs if j[1] == m}, pd.read_csv(cfg.OUT_DIR / m / "detections.csv")
        for f, im in iter_frames_selected(m, set(mine)):
            cv2.imwrite(str(d / "frames" / f"{m}_{f}.png"), im[:540])
            g = D[(D.frame == f) & (D.conf >= .1)].sort_values("x0")
            info[f"{m}_{f}"] = dict(match=m, frame=f, part=mine[f][0], rank=order.get((m, f)), boxes=[[round(r.x0), round(r.y0), round(r.x1), round(r.y1), r.alliance, round(r.conf, 2), round(r.bx, 1), round(r.by, 1)] for r in g.itertuples()])
    keys = sorted((k for k in info if info[k]["part"] == "test")) + sorted((k for k in info if info[k]["part"] == "train"), key=lambda k: info[k]["rank"])
    (d / "stills.json").write_text(json.dumps(dict(order=keys, stills=info), indent=0))
    for n in range(0, len(keys), 3):
        page = []
        for j, k in enumerate(keys[n:n + 3], n):
            im = cv2.imread(str(d / "frames" / f"{k}.png"))
            g = im.copy()
            for x in range(0, 1920, 50):
                cv2.line(g, (x, 0), (x, 540), (0, 255, 255) if x % 100 == 0 else (0, 160, 160), 1)
            for y in range(100, 540, 50):
                cv2.line(g, (0, y), (1920, y), (255, 0, 255), 1)
            im = cv2.addWeighted(g, .28, im, .72, 0)
            for i, b in enumerate(info[k]["boxes"]):
                cv2.rectangle(im, (b[0], b[1]), (b[2], b[3]), COLOUR[b[4]], 2 if b[5] >= .3 else 1)
                for c, w in (((0, 0, 0), 3), ((0, 255, 255), 1)):
                    cv2.putText(im, f"{i}:{b[5]:.2f}", (b[0] + 2, b[1] - 4), 0, .5, c, w, cv2.LINE_AA)
            im = im[Y0:Y1]
            for x in range(0, 1920, 100):
                cv2.putText(im, str(x), (x + 2, 11), 0, .4, (0, 255, 255), 1, cv2.LINE_AA)
            for y in range(150, Y1, 50):
                cv2.putText(im, str(y), (1, y - Y0 - 2), 0, .4, (255, 120, 255), 1, cv2.LINE_AA)
            cv2.putText(im, f"[{j}] {k}", (60, 30), 0, .6, (255, 255, 255), 2)
            page.append(im)
        cv2.imwrite(str(d / "sheets" / f"s{n // 3:02d}.jpg"), np.vstack(page), [1, 88])
    print(f"{len(keys)} stills, sheets in {d / 'sheets'}; the first {sum(info[k]['part'] == 'test' for k in keys)} are the test stills")


def read_labels(d: Path) -> dict:
    s = json.loads((d / "stills.json").read_text())
    L = {}
    for ln in (d / "labels.txt").read_text().splitlines():
        if ln.startswith("#") or ":" not in ln:
            continue
        n, rest = ln.split(":", 1)
        k = s["order"][int(n)]
        v, robots, ign, used = s["stills"][k], [], [], set()
        for t in filter(None, (c.split() for c in rest.split(";"))):
            if t[0] in "kfr":
                for i in [int(x) for x in (t[1:] if t[0] != "r" else t[1:2])]:
                    if i in used:
                        raise SystemExit(f"box {i} twice: {ln}")
                    used.add(i)
                    b = v["boxes"][i]
                    al = b[4] if t[0] != "f" else {"red": "blue", "blue": "red"}[b[4]]
                    robots.append(dict(box=[int(x) for x in t[2:6]] if t[0] == "r" else b[:4], alliance=al, kp=None if t[0] == "r" else b[6:8], hidden="o" in t[6:]))
            elif t[0] == "a":
                robots.append(dict(box=[int(x) for x in t[2:6]], alliance={"r": "red", "b": "blue"}[t[1]], kp=None, hidden="o" in t[6:]))
            elif t[0] == "i":
                ign.append([int(x) for x in t[1:5]])
            else:
                raise SystemExit(f"not understood: {ln}")
        for r in robots:
            if min(r["box"][2] - r["box"][0], r["box"][3] - r["box"][1]) < 15 or r["box"][2] > 1920 or r["box"][3] > 540:
                raise SystemExit(f"a box of no size or outside the picture: {ln}")
        for al in COLOUR:
            if sum(r["alliance"] == al for r in robots) > 3:
                print(f"more than three {al} robots in still {n}")
        if k in L:
            raise SystemExit(f"still {n} twice")
        L[k] = dict(robots=robots, ign=ign, **{q: v[q] for q in ("part", "rank", "match", "frame")})
    return L


def labels(d: Path) -> None:
    L, order = read_labels(d), json.loads((d / "stills.json").read_text())["order"]
    (d / "labels.json").write_text(json.dumps(L, indent=0))
    (d / "drawn").mkdir(exist_ok=True)
    for k, v in L.items():
        im = cv2.imread(str(d / "frames" / f"{k}.png"))
        for r in v["robots"]:
            cv2.rectangle(im, tuple(r["box"][:2]), tuple(r["box"][2:]), COLOUR[r["alliance"]], 2)
        for b in v["ign"]:
            cv2.rectangle(im, tuple(b[:2]), tuple(b[2:]), (0, 255, 0), 1)
        cv2.imwrite(str(d / "drawn" / f"{order.index(k):03d}_{k}.jpg"), im[Y0 - 10:Y1], [1, 90])
    n = [r for v in L.values() for r in v["robots"]]
    print(f"{len(L)} stills, {len(n)} robots, {sum(r['hidden'] for r in n)} partly hidden; without labels: {[i for i, k in enumerate(order) if k not in L]}")


def paint(im: np.ndarray, b) -> None:
    """A region that must not be learned from, in the middle colour of what lies round it."""
    x0, y0, x1, y1 = max(0, int(b[0])), max(0, int(b[1])), min(im.shape[1], int(b[2])), min(im.shape[0], int(b[3]))
    if x1 <= x0 or y1 <= y0:
        return
    X0, Y0_, X1, Y1_ = max(0, x0 - 8), max(0, y0 - 8), min(im.shape[1], x1 + 8), min(im.shape[0], y1 + 8)
    ring = np.concatenate([im[p:q, s:t].reshape(-1, 3) for p, q, s, t in ((Y0_, y0, X0, X1), (y1, Y1_, X0, X1), (y0, y1, X0, x0), (y0, y1, x1, X1))])
    im[y0:y1, x0:x1] = np.median(ring, 0) if len(ring) else 128


def tiles(d: Path, counts: list[int], old: list[str], old_n: int, repeat: int) -> None:
    from frc_vision_scout.detect import detect_band

    d = d.resolve()
    L, out, at = json.loads((d / "labels.json").read_text()), d / "tiles", {}
    for a in ("images", "labels"):
        for part in ("train", "val"):
            (out / a / part).mkdir(parents=True, exist_ok=True)
    for k, v in L.items():
        if v["part"] != "train":
            continue
        im, (a, b_) = cv2.imread(str(d / "frames" / f"{k}.png")), detect_band(v["match"])
        for g in v["ign"]:
            if not any(inter(g, r["box"]) for r in v["robots"]):
                paint(im, g)
        for ty in [a] if b_ - a <= TH else [a, b_ - TH]:
            for tx in TILE_X:
                t, q = im[ty:ty + TH, tx:tx + TW].copy(), []
                for r in v["robots"]:
                    b = r["box"]
                    c = max(b[0], tx), max(b[1], ty), min(b[2], tx + TW), min(b[3], ty + TH)
                    if c[2] <= c[0] or c[3] <= c[1]:
                        continue
                    if area(c) / area(b) < .4:      # too little of it in this tile
                        paint(t, [b[0] - tx, b[1] - ty, b[2] - tx, b[3] - ty])
                        continue
                    p = r["kp"]
                    kp = ((p[0] - tx) / TW, (p[1] - ty) / TH, 2) if p and tx <= p[0] < tx + TW and ty <= p[1] < ty + TH else (0, 0, 0)
                    q.append(f"{int(r['alliance'] == 'blue')} {((c[0] + c[2]) / 2 - tx) / TW:.6f} {((c[1] + c[3]) / 2 - ty) / TH:.6f} {(c[2] - c[0]) / TW:.6f} {(c[3] - c[1]) / TH:.6f} {kp[0]:.6f} {kp[1]:.6f} {kp[2]}")
                n = f"new_{k}_y{ty}_x{tx}"
                cv2.imwrite(str(out / "images/train" / f"{n}.png"), t)
                (out / "labels/train" / f"{n}.txt").write_text("\n".join(q) + "\n" * bool(q))
                at.setdefault(k, []).append(str(out / "images/train" / f"{n}.png"))

    def link(src: str, i: int, part: str) -> str:      # into the own folder: the trainer writes a cache beside the first label file it reads
        p = out / "images" / part / f"o{i:05d}{Path(src).suffix}"
        lab = Path(src.replace("/images/", "/labels/")).with_suffix(".txt")
        for to, at_ in ((Path(src), p), (lab, out / "labels" / part / f"o{i:05d}.txt")):
            if to.exists() and not at_.is_symlink():
                at_.symlink_to(to.resolve())
        return str(p)

    find = lambda fs: sorted(str(Path(f).resolve() / x) for f in fs for x in os.listdir(f) if x.endswith((".jpg", ".png")))      # noqa: E731
    src = find(old)
    keep = [link(s, i, "train") for i, s in enumerate(random.Random(110).sample(src, min(old_n, len(src))))]
    val = [link(s, i, "val") for i, s in enumerate(find([f.replace("/train", "/val") for f in old if Path(f.replace("/train", "/val")).is_dir()])[:300])]
    (d / "val.txt").write_text("\n".join(val) + "\n")
    order = sorted(at, key=lambda k: L[k]["rank"])
    for n in sorted({min(c, len(order)) for c in counts + [len(order)]}):
        (d / f"train_{n}.txt").write_text("\n".join(keep + [p for k in order[:n] for p in at[k]] * repeat) + "\n")
        (d / f"{n}.yaml").write_text(f"path: {d}\ntrain: {d}/train_{n}.txt\nval: {d}/val.txt\nkpt_shape: [1, 3]\nflip_idx: [0]\nnames:\n  0: red\n  1: blue\n")
        print(f"{d}/{n}.yaml: {n} stills, {sum(len(at[k]) for k in order[:n])} tiles, each {repeat} times, and {len(keep)} old tiles")


def predict(d: Path, weights: str, name: str) -> None:
    from frc_vision_scout.detect import YoloRobotDetector, detect_band

    det = {}
    with open(d / f"pred_{name}.csv", "w", newline="") as fo:
        w = csv.writer(fo)
        w.writerow("match frame x0 y0 x1 y1 alliance conf".split())
        for k, v in json.loads((d / "labels.json").read_text()).items():
            if v["part"] != "test":
                continue
            band = detect_band(v["match"])
            if band not in det:
                det[band] = YoloRobotDetector(weights, conf=.01, band=band)
            for b in det[band].detect_batch([cv2.imread(str(d / "frames" / f"{k}.png"))])[0]:
                w.writerow([v["match"], v["frame"], *(round(b[q], 1) for q in ("x0", "y0", "x1", "y1")), b["alliance"], round(b["conf"], 4)])


def count(L: dict, P: dict, conf: float = .3, need: float = .3) -> dict:
    """A robot is found when a box lies on it with IoU `need` or more; each box counts for one robot. need = 0.3, because two people's boxes of one robot overlap by 0.66 in the middle and by less than 0.5 in one of five."""
    c = dict(robots=0, found=0, colour=0, hidden=0, hidden_found=0, second=0, false=0)
    for k, v in L.items():
        R, B = v["robots"], [b for b in P.get(k, []) if b[5] >= conf]
        ur, ub = set(), set()
        c["robots"] += len(R)
        c["hidden"] += sum(r["hidden"] for r in R)
        for q, i, j in sorted(((iou(r["box"], b), i, j) for i, r in enumerate(R) for j, b in enumerate(B)), reverse=True):
            if q >= need and i not in ur and j not in ub:
                ur.add(i)
                ub.add(j)
                c["found"] += 1
                c["colour"] += R[i]["alliance"] == B[j][4]
                c["hidden_found"] += R[i]["hidden"]
        for j, b in enumerate(B):
            if j not in ub:
                if any(iou(r["box"], b) >= .1 for r in R):
                    c["second"] += 1
                elif not any(inter(b, g) >= .5 * area(b) for g in v["ign"]):
                    c["false"] += 1
    return c


def score(d: Path, names: list[str]) -> None:
    L = {k: v for k, v in json.loads((d / "labels.json").read_text()).items() if v["part"] == "test"}
    for n in names:
        P: dict = {}
        for r in csv.DictReader(open(d / f"pred_{n}.csv")):
            P.setdefault(f"{r['match']}_{r['frame']}", []).append([*(float(r[q]) for q in ("x0", "y0", "x1", "y1")), r["alliance"], float(r["conf"])])
        c = count(L, P)
        print(f"{n}: found {c['found']} of {c['robots']} ({c['found'] / c['robots']:.1%}), right colour {c['colour']}, partly hidden {c['hidden_found']} of {c['hidden']}, second boxes {c['second']}, boxes on no robot {c['false']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = {n: sub.add_parser(n) for n in ("stills", "labels", "tiles", "predict", "score")}
    for q in p.values():
        q.add_argument("dir", type=Path)
    p["stills"].add_argument("--train", nargs="+", required=True)
    p["stills"].add_argument("--test", nargs="+", required=True)
    p["stills"].add_argument("--per-match", type=int, default=10)
    p["stills"].add_argument("--seed", type=int, default=1)
    p["tiles"].add_argument("--counts", type=int, nargs="*", default=[25, 50])
    p["tiles"].add_argument("--old", nargs="+", required=True, help="folders images/train of the tiles today's detector was trained on, with labels/ beside images/")
    p["tiles"].add_argument("--old-count", type=int, default=2000)
    p["tiles"].add_argument("--repeat", type=int, default=4)
    p["predict"].add_argument("weights")
    p["predict"].add_argument("name")
    p["score"].add_argument("names", nargs="+")
    a = ap.parse_args()
    if a.what == "stills":
        stills(a.dir, a.train, a.test, a.per_match, a.seed)
    elif a.what == "labels":
        labels(a.dir)
    elif a.what == "tiles":
        tiles(a.dir, a.counts, a.old, a.old_count, a.repeat)
    elif a.what == "predict":
        predict(a.dir, a.weights, a.name)
    else:
        score(a.dir, a.names)


if __name__ == "__main__":
    main()
