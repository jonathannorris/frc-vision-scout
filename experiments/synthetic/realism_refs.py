"""Choose useful robot references from tracker exports. No video scans or model loads.

Run from the repository root, giving an EXACT movie path and a private local
output directory. Every unique time costs one single-frame seek. Only the
operator can confirm the team in a crop (slots can swap at a crossing).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

import hub_cams
import synth_camera as SC


ROOT = Path(__file__).resolve().parents[2]


def load_match(match, dashboard=None):
    d = (dashboard or ROOT / "data/dashboard") / match
    return tuple(json.loads((d / f"{stem}.json").read_text()) for stem in ("frames", "meta"))


def boxes(track):
    return np.array([track["b" + str(j)] for j in range(4)], float).T


def seek(video, path, seconds):
    """Use ffmpeg's input-relative start and avoid a round-up across the desired timestamp."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        exe = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
        subprocess.run([exe, "-loglevel", "error", "-nostdin", "-ss", f"{max(0, seconds - .00001):.7f}",
                        "-i", str(video), "-map", "0:v:0", "-threads", "2", "-frames:v", "1", str(path)], check=True)
    im = cv2.imread(str(path))
    if im is None or im.shape[:2] != (1080, 1920):
        raise ValueError(f"{path} must be one 1920 x 1080 broadcast frame")
    return im


def crop(im, centre, size, fill=22):
    x, y = np.rint(np.array(centre) - np.array(size) / 2).astype(int)
    w, h = size
    out = np.full((h, w, 3), fill, np.uint8)
    xa, ya, xb, yb = max(x, 0), max(y, 0), min(x + w, im.shape[1]), min(y + h, im.shape[0])
    if xb > xa and yb > ya:
        out[ya-y:yb-y, xa-x:xb-x] = im[ya:yb, xa:xb]
    return out


def grid(tiles, cols, gap=4):
    h, w = tiles[0].shape[:2]
    out = np.full((((len(tiles) + cols - 1) // cols) * (h + gap), cols * (w + gap), 3), 19, np.uint8)
    for j, tile in enumerate(tiles):
        y, x = j // cols * (h + gap), j % cols * (w + gap)
        out[y:y+h, x:x+w] = tile
    return out


def caption(im, title, c=(215, 216, 218), scale=.49):
    bar = np.full((26, im.shape[1], 3), 26, np.uint8)
    cv2.putText(bar, title, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, scale, c, 1, cv2.LINE_AA)
    return np.vstack([bar, im])


def candidate_views(fr, meta, teams=(), n=4):
    """Rank clean, large detector boxes and, for fitted Ontario cameras, close end views.

    Project at mid-body height and downweight projected score-bar occlusions.
    Estimate horizontal size from angular width, with slack for a rotated bumper.
    The result suggests times, never labels.
    """
    slots = [s for s in fr["tracks"] if not teams or str(meta["robots"][s]["team"]) in teams]
    views = hub_cams.views(fr["id"]) if hub_cams.fitted_for(fr["id"]) else []
    rows = []
    for slot in slots:
        t = fr["tracks"][slot]
        team = str(meta["robots"][slot]["team"])
        xy = np.array([t["x"], t["y"]], float).T
        b = boxes(t)
        centre = (b[:, :2] + b[:, 2:]) / 2
        w, h = (b[:, 2:] - b[:, :2]).T
        speed = np.array(t["sp"], float)
        usable = (np.array(list(t["status"])) == "d") & (h > 42) & (h < 112) & (w > 68) & (w < 158)
        crowded = np.zeros(len(w), float)
        for other, u in fr["tracks"].items():
            if other == slot:
                continue
            b2 = boxes(u)
            inter = (np.minimum(b[:, 2:], b2[:, 2:]) - np.maximum(b[:, :2], b2[:, :2])).clip(min=0)
            crowded = np.maximum(crowded, np.nan_to_num(inter.prod(1) / (w*h + 1)))
        usable &= (crowded < .16)
        quality = np.sqrt(w*h) * np.exp(-.52*speed) * (1-crowded)
        candidates = [("field", centre, np.zeros(len(w)) + 168, quality)]
        xyz = np.c_[xy, np.full(len(w), .29)]
        for v in views:
            cam = v["fitted"]
            uv = SC.project(cam, xyz)
            eye = np.asarray(v["matrix_world"])[:3, 3]
            dist = np.linalg.norm(xyz - eye, axis=1)
            width = np.clip(1.60 * cam["fx"] / np.maximum(dist, 1), 188, 680)
            x, y = uv.T
            seen = (x > width*.31) & (x < 955 - width*.31) & (y > 130) & (y < 436)
            seen &= (dist < 5.1) & ((y + width*.18 < 368) | ((x if v["alliance"]=="red" else 955-x) < 390))
            q = quality * width * (1 - np.abs(y-323)/300)
            candidates.append((v["alliance"], uv + v["place"], width, q * seen))
        for view, uv, width, q in candidates:
            q = np.where(usable & np.isfinite(q), q, 0)
            for _ in range(n):
                i = int(np.argmax(q))
                if not q[i] > 0:
                    break
                rows.append(dict(slot=slot, team=team, view=view, index=i, source=fr["tracks_f0"] + i,
                                 speed=round(float(speed[i]*3.28084), 1), centre=np.round(uv[i], 1).tolist(),
                                 width=int(round(width[i]))))
                q[max(0, i-170):i+171] = 0
                # Suppress repeats of the same location. A camera often sees
                # a very different face at the other end of the scoring zone.
                q[np.linalg.norm(xy - xy[i], axis=1) < .75] *= .22
    return rows


def strip(im, fr, meta, i, width=166):
    tiles = []
    for s, t in fr["tracks"].items():
        j = min(max(i, 0), len(t["x"])-1)
        if t["b0"][j] is None:
            uv = [t["u"][j], t["v"][j] - 18] if None not in (t["u"][j],t["v"][j]) else [0, 0]
        else:
            uv = [(t["b0"][j]+t["b2"][j])/2, (t["b1"][j]+t["b3"][j])/2]
        tile = crop(im[:540], uv, (width, 104))
        label = f"{meta['robots'][s]['team']}  {t['status'][j]}  {(t['sp'][j] or 0)*3.28084:.1f} ft/s"
        tiles.append(caption(tile, label, (205,200,255) if s[0]=="R" else (255,228,185), .41))
    return np.hstack(tiles)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--match", required=True)
    ap.add_argument("--dashboard", type=Path, help="optional frozen dashboard export root")
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--teams", help="comma-separated numbers, default all")
    ap.add_argument("--indices", help="comma-separated frame offsets from tracks_f0")
    ap.add_argument("--count", type=int, default=4, help="per team per camera when available")
    ap.add_argument("--name", default="candidates")
    ap.add_argument("--plan", action="store_true", help="write only the suggestions")
    a = ap.parse_args()
    if not a.video.is_file():
        raise FileNotFoundError(a.video)
    fr, meta = load_match(a.match,a.dashboard)
    out = a.out / a.match
    out.mkdir(parents=True, exist_ok=True)
    rows = candidate_views(fr, meta, (a.teams or "").split(",") if a.teams else [], a.count)
    if a.indices:
        indices = sorted(set(map(int, a.indices.split(","))))
        rows = []
    else:
        indices = sorted({r["index"] for r in rows})
    print(a.match, len(indices), indices, flush=True)
    (out / (a.name + ".json")).write_text(json.dumps(dict(indices=indices, crops=rows), indent=2))
    if a.plan:
        return
    tiles, fields = {}, []
    for k, i in enumerate(indices):
        f = fr["tracks_f0"] + i
        im = seek(a.video, out / f"real_f{f}.png", f/fr["fps"])
        fields.append(caption(strip(im, fr, meta, i), f"{a.match}    frame {f}    i {i}", (144,219,249)))
        if len(fields) == 9 or k + 1 == len(indices):
            assert cv2.imwrite(str(out / f"{a.name}_{k//9:02d}.jpg"), np.vstack(fields), [cv2.IMWRITE_JPEG_QUALITY, 96])
            fields.clear()
        for r in rows:
            if i != r["index"]:
                continue
            w = r["width"]
            tile = cv2.resize(crop(im, r["centre"], (w, round(w*.62))), (360, 224), interpolation=cv2.INTER_CUBIC)
            title = f"{r['team']}   {a.match.split('_')[-1]}   f{f}    {r['view']}   {r['speed']} ft/s"
            tiles.setdefault(r["team"], []).append(caption(tile, title))
    for team, ts in tiles.items():
        assert cv2.imwrite(str(out / f"{a.name}_{team}.jpg"), grid(ts, min(len(ts), 4)), [cv2.IMWRITE_JPEG_QUALITY, 96])


if __name__ == "__main__":
    main()
