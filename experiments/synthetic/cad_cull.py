"""Leave out of the field CAD every part the event's camera never sees, so a frame renders faster.

The broadcast camera does not move, and most of the CAD's triangles are things it cannot see: ribs inside the bumps,
the gears, pulleys and bearings of the hubs' ball counters, brackets behind panels. Which parts those are is found by
looking, not by guessing from names:

 1. `name`: write a copy of the .glb in which every part use's name starts with p<number>.
 2. Render that copy once with `baku_render.js` and `"cad_probe": true` (at twice the full picture size): every part
    in a flat colour that spells its number, seen from the job's camera, with the scene's own opaque still parts in
    the way as they will be, and with robots, balls and everything clear or netted moved aside so that whatever
    shows through them counts as seen.
 3. `apply`: read that picture, keep the parts that show in at least --min-px pixels plus every clear part, and write
    the slimmed .glb.

    python cad_cull.py name  <in.glb> <probe.glb>
    python cad_cull.py apply <in.glb> <probe.png> <probe.json> <out.glb> [--min-px 1]

A part that is hidden can still cast a shadow or show in a reflection, so the result is checked by rendering the same
frames with both files and measuring the difference (README, section 8). The slimmed file belongs to that camera:
another event's camera needs its own probe. The .glb is FIRST's CAD: private, like its source.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import struct

import cv2
import numpy as np


def read_glb(path):
    b = open(path, "rb").read()
    jl = struct.unpack("<I", b[12:16])[0]
    return json.loads(b[20:20 + jl]), b[20 + jl:]


def write_glb(path, g, rest):
    j = json.dumps(g, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    open(path, "wb").write(b"glTF" + struct.pack("<II", 2, 12 + 8 + len(j) + len(rest)) + struct.pack("<I", len(j)) + b"JSON" + j + rest)


def live_mesh_nodes(g):
    """Indices of the mesh nodes still hooked into the scene."""
    nodes, seen = g["nodes"], []

    def walk(i):
        if "mesh" in nodes[i]:
            seen.append(i)
        for k in nodes[i].get("children", []):
            walk(k)
    for r in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(r)
    return seen


def triangles(g, i):
    return sum(g["accessors"][p["indices"]]["count"] // 3 for p in g["meshes"][g["nodes"][i]["mesh"]]["primitives"])


def name(a):
    g, rest = read_glb(a.glb)
    live = live_mesh_nodes(g)
    for i in live:
        g["nodes"][i]["name"] = (f"p{i} " + g["nodes"][i].get("name", ""))[:60]   # the old name stays, for the renderer's rules
    write_glb(a.out, g, rest)
    print(f"{len(live):,} part uses numbered (p<node number> before the name) -> {a.out}")


def apply(a):
    g, rest = read_glb(a.glb)
    live = live_mesh_nodes(g)
    img = cv2.imread(a.probe)
    code = (img[:, :, 2].astype(np.int64) << 16) | (img[:, :, 1].astype(np.int64) << 8) | img[:, :, 0]
    ids, counts = np.unique(code, return_counts=True)
    seen = {int(c) - 1: int(n) for c, n in zip(ids, counts) if c > 0}
    info = json.load(open(a.probe_json))
    clear = set(info.get("clear") or [])
    stray = [i for i in seen if i not in live]
    if stray:
        raise SystemExit(f"{len(stray)} colours in the probe picture name no part of {a.glb}: wrong file, or the picture was filtered")
    keep = {i for i, n in seen.items() if n >= a.min_px} | clear
    gone = [i for i in live if i not in keep]
    t_all = sum(triangles(g, i) for i in live)
    t_gone = sum(triangles(g, i) for i in gone)
    by = collections.Counter()
    for i in gone:
        by[re.sub(r"\s+", " ", g["nodes"][i].get("name", "?"))[:48]] += triangles(g, i)
    drop = set(gone)
    for n in g["nodes"]:
        if "children" in n:
            n["children"] = [c for c in n["children"] if c not in drop]
    write_glb(a.out, g, rest)
    print(f"probe {img.shape[1]}x{img.shape[0]}: {len(seen):,} of {len(live):,} part uses show, {len(clear):,} are clear; "
          f"kept {len(live) - len(gone):,}, left out {len(gone):,}")
    print(f"triangles: {t_all:,} -> {t_all - t_gone:,} ({100 * t_gone / t_all:.0f}% left out) -> {a.out}")
    print("largest groups left out: " + "; ".join(f"{n} {t:,}" for n, t in by.most_common(12)))
    faint = sorted((n, i) for i, n in seen.items() if n < 12)
    print(f"kept though barely seen (under 12 probe pixels): {len(faint)} part uses")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("name")
    p.add_argument("glb")
    p.add_argument("out")
    p = sub.add_parser("apply")
    p.add_argument("glb")
    p.add_argument("probe")
    p.add_argument("probe_json")
    p.add_argument("out")
    p.add_argument("--min-px", type=int, default=1)
    a = ap.parse_args()
    {"name": name, "apply": apply}[a.cmd](a)


if __name__ == "__main__":
    main()
