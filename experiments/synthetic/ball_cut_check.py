"""Which drawn fuel balls cut into the bumps (and other field parts, and robots' bumpers), how deep, and from which
source: a check of a built job, made from what job.json tells the renderer to draw.

    uv run --no-sync python experiments/synthetic/ball_cut_check.py --job <job folder> [--cad <field .glb>] [--out <json>]

Ball positions are read the way baku_render.js draws them: floor fuel from floor_balls.points and .tracks (keys
[frame, x, y] or, in jobs built with the bump-aware fuel, [frame, x, y, z]), hidden from floor_balls.gone_at on;
launched balls from their keys on the frames listed in `visible`. The state of a launched ball (flight, in a hub,
rolling on the floor, outside) and its kind (robot shot, pass, human player) come from truth3d.json.

- Bump: exact, against field_model's bump shape (the drawn one; it matches FIRST's CAD to 0.005 in on the faces).
  "Cut" is how far the sphere reaches into the bump; "sunk" is how far the ball would have to rise to sit on it
  (field_model.ball_rest_height minus the drawn centre height): 6.56 in for a ball drawn on the carpet under the ridge.
- Robots: the sphere against each robot's bumper band (its square outline, 0.04 to 0.167 m above its floor origin),
  tilted with the robot's ride.
- Other field parts (--cad): FIRST's CAD mesh as drawn, voxelised at 15 mm up to 0.405 m above the carpet and filled
  down to the carpet where a part stands on it; cut = radius minus the distance to the nearest filled voxel, so
  about +-0.3 in. Only balls whose centre is below 0.40 m are checked. Parts left out of the render (the hub's
  aesthetic net) are left out here too. A rough check of found contacts, not an exact one.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))
import field_model as FM  # noqa: E402
import ride_sim as RS  # noqa: E402

IN = 0.0254
TOL = 0.001                     # m: a cut deeper than this (0.04 in) is counted
BUMPER_Z = (0.04, 0.167)        # the bumper band, as build_job and robot_kit draw it


# ------------------------------------------------------------------------------------------------ what is drawn
def drawn_balls(job, truth):
    """Per blender frame index: floor fuel (F, n, 3) with a visible mask, and launched balls as rows
    (frame index, flight, x, y, z, state, kind)."""
    bfr = job["blender_frames"]
    F = len(bfr)
    fidx = {b: i for i, b in enumerate(bfr)}
    fb = job["floor_balls"]
    pts = np.array(fb["points"], float)
    n = len(pts)
    P = np.repeat(pts[None], F, axis=0)
    for k, ks in (fb.get("tracks") or {}).items():
        i = int(k)
        ks = sorted(ks)
        for a, kk in enumerate(ks):                 # keys exist on every frame of motion: hold each until the next
            f0 = fidx.get(kk[0], 0 if kk[0] < bfr[0] else None)
            if f0 is None:
                continue
            f1 = F
            if a + 1 < len(ks):
                f1 = fidx.get(ks[a + 1][0], F)
            P[f0:f1, i, 0], P[f0:f1, i, 1] = kk[1], kk[2]
            if len(kk) > 3:
                P[f0:f1, i, 2] = kk[3]
    vis = np.ones((F, n), bool)
    for i, g in enumerate(fb.get("gone_at") or []):
        if g is not None:
            vis[np.array(bfr) >= g, i] = False
    # launched balls
    kind = {}
    exit_f = {}
    for L_ in truth.get("launches", []):
        kind[L_["flight"]] = "human player" if L_.get("human_player") else (L_.get("kind") or "shot")
        if "exit_frame" in L_:
            exit_f[L_["flight"]] = L_["exit_frame"]
    state = {}
    src_of = {}
    for fr in truth["frames"]:
        src_of[fr["blender_frame"]] = fr["source_frame"]
        for b in fr["flight_balls"]:
            state[(fr["blender_frame"], b["flight"])] = b["state"]
    rows = []
    for b in job["flight_balls"]:
        nm = b["name"]
        j = int(nm.split("_")[1])
        keys = {k[0]: k[1:4] for k in job["keys"].get(nm, [])}
        for bf in job["visible"].get(nm, []):
            if bf not in fidx or bf not in keys:
                continue
            st = state.get((bf, j), "?")
            if st == "flight" and j in exit_f and src_of.get(bf, 0) >= exit_f[j]:
                st = "flight, out of a hub"
            rows.append((fidx[bf], j, *keys[bf], st, kind.get(j, "?")))
    return P, vis, rows


def robot_poses(job, truth):
    """{slot: (F, 6) [x, y, z, yaw, -pitch, roll]} on the blender frames, and {slot: outer}."""
    bfr = job["blender_frames"]
    out, outer = {}, {}
    for r in job["robots"]:
        ks = {k[0]: k[1:] for k in job["keys"].get(r["name"], [])}
        out[r["slot"]] = np.array([ks[b] for b in bfr], float)
    for r in truth["frames"][0]["robots"]:
        outer[r["slot"]] = r["outer"]
    return out, outer


def robot_cut(p, pose, outer, r=FM.BALL_R):
    """Cut of balls p (M, 3) into one robot's bumper band at one frame: pose [x, y, z, yaw, -pitch, roll]."""
    x, y, z, yaw, mp, rl = pose
    R = RS.rotation(yaw, -mp, rl)
    q = (p - [x, y, z]) @ R                         # field -> robot frame (R is orthonormal)
    h = outer / 2
    d = np.stack([np.maximum(np.abs(q[:, 0]) - h, 0), np.maximum(np.abs(q[:, 1]) - h, 0),
                  np.maximum(np.maximum(BUMPER_Z[0] - q[:, 2], q[:, 2] - BUMPER_Z[1]), 0)], 1)
    return r - np.linalg.norm(d, axis=1)


# ------------------------------------------------------------------------------------------------ the CAD, voxelised
def cad_triangles(glb):
    """Every triangle of the converted field CAD in the field frame (as build_job's cad matrix and Blender's glTF
    importer place it), with its top-level assembly's name."""
    b = Path(glb).read_bytes()
    off, chunks = 12, []
    while off < len(b):
        cl, _ = struct.unpack("<II", b[off:off + 8])
        chunks.append(b[off + 8:off + 8 + cl])
        off += 8 + cl
    js, B = json.loads(chunks[0]), chunks[1]
    CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def acc(i):
        a = js["accessors"][i]
        bv = js["bufferViews"][a["bufferView"]]
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        n, dt = NC[a["type"]], np.dtype(CT[a["componentType"]])
        st = bv.get("byteStride", 0)
        if st and st != n * dt.itemsize:
            raw = np.frombuffer(B, np.uint8, count=st * a["count"], offset=o).reshape(a["count"], st)[:, :n * dt.itemsize]
            return raw.copy().view(dt).reshape(a["count"], n)
        return np.frombuffer(B, dt, count=a["count"] * n, offset=o).reshape(a["count"], n)

    def trs(nd):
        if "matrix" in nd:
            return np.array(nd["matrix"], float).reshape(4, 4).T
        M = np.eye(4)
        if "scale" in nd:
            M = np.diag(list(nd["scale"]) + [1]) @ M
        if "rotation" in nd:
            x, y, z, w = nd["rotation"]
            R4 = np.eye(4)
            R4[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
            M = R4 @ M
        if "translation" in nd:
            T = np.eye(4)
            T[:3, 3] = nd["translation"]
            M = T @ M
        return M

    tris, groups, names = [], [], []
    skip = re.compile(r"Hub Net \(Aesthetic\)")       # left out of the render (build_job.CAD_RULES)

    def walk(i, M, top, dropped, depth=0):
        nd = js["nodes"][i]
        Mw = M @ trs(nd)
        nm = nd.get("name", "")
        if depth == 1:                                # the assemblies under the whole field's node
            top = nm.split("<")[0].strip()
        dropped = dropped or bool(skip.search(nm))
        if "mesh" in nd and not dropped:
            for pr in js["meshes"][nd["mesh"]]["primitives"]:
                if pr.get("mode", 4) != 4:
                    continue
                v = acc(pr["attributes"]["POSITION"]).astype(float)
                idx = acc(pr["indices"]).reshape(-1) if "indices" in pr else np.arange(len(v))
                vw = (np.c_[v, np.ones(len(v))] @ Mw.T)[:, :3]
                f = np.stack([FM.L / 2 - vw[:, 0], FM.W / 2 + vw[:, 2], vw[:, 1]], 1)   # glTF y up -> field frame
                t = f[idx.reshape(-1, 3)].astype(np.float32)
                tris.append(t)
                if top not in names:
                    names.append(top)
                groups.append(np.full(len(t), names.index(top), np.int16))
        for c in nd.get("children", []):
            walk(c, Mw, top, dropped, depth + 1)

    for r in js["scenes"][js.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4), "field", False)
    return np.concatenate(tris), np.concatenate(groups), names


def _point_tri(p, A, B, C):
    """Distance from point p to each triangle (A, B, C rows), Ericson's closest-point regions."""
    ab, ac, ap = B - A, C - A, p - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - B
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - C
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
    den = va + vb + vc
    den = np.where(np.abs(den) < 1e-18, 1e-18, den)
    q = A + ab * (vb / den)[:, None] + ac * (vc / den)[:, None]

    def sd(a_, b_):
        return a_ / np.where(b_ == 0, 1e-18, b_)
    for m, v in (((vc <= 0) & (d1 >= 0) & (d3 <= 0), A + ab * sd(d1, d1 - d3)[:, None]),
                 ((vb <= 0) & (d2 >= 0) & (d6 <= 0), A + ac * sd(d2, d2 - d6)[:, None]),
                 ((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), B + (C - B) * sd(d4 - d3, (d4 - d3) + (d5 - d6))[:, None]),
                 ((d1 <= 0) & (d2 <= 0), A), ((d3 >= 0) & (d4 <= d3), B), ((d6 >= 0) & (d5 <= d6), C)):
        q[m] = v[m]
    return np.linalg.norm(p - q, axis=1)


class Voxels:
    CELL, ZTOP = 0.015, 0.405

    def __init__(self, tris, groups, names):
        c = self.CELL
        self.o = np.array([-0.4, -0.4, 0.0])
        self.shape = (int((FM.L + 0.8) / c) + 1, int((FM.W + 0.8) / c) + 1, int(self.ZTOP / c) + 1)
        keep = tris[:, :, 2].min(1) < self.ZTOP
        t, g = tris[keep].astype(float), groups[keep]
        # points on every triangle no further apart than half a cell
        e = np.max(np.linalg.norm(t - np.roll(t, 1, axis=1), axis=2), axis=1)
        nsub = np.maximum(1, np.ceil(e / (c / 2))).astype(int)
        grid = np.zeros(self.shape, np.int8)            # 0 empty, else group + 1
        for n in np.unique(nsub):
            sel = nsub == n
            ii, jj = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
            m = ii + jj <= n
            w = np.stack([ii[m], jj[m]], 1) / n
            T, gs = t[sel], g[sel]
            ch = max(1, 1_000_000 // len(w))               # at most a million points at a time
            for k in range(0, len(T), ch):
                Tk, gk = T[k:k + ch], gs[k:k + ch]
                p = Tk[:, None, 0] + w[None, :, :1] * (Tk[:, None, 1] - Tk[:, None, 0]) + w[None, :, 1:] * (Tk[:, None, 2] - Tk[:, None, 0])
                q = np.floor((p.reshape(-1, 3) - self.o) / c).astype(int)
                gg = np.repeat(gk, p.shape[1])
                ok = np.all((q >= 0) & (q < self.shape), axis=1)
                grid[q[ok, 0], q[ok, 1], q[ok, 2]] = gg[ok] + 1
        # fill down to the carpet under anything that stands on it (inside the 0.405 m band nothing hangs free)
        stands = grid[:, :, :2].max(axis=2) > 0
        top = self.shape[2] - 1 - np.argmax(grid[:, :, ::-1] > 0, axis=2)
        lab = np.take_along_axis(grid, top[..., None], axis=2)[..., 0]
        zi = np.arange(self.shape[2])[None, None]
        fill = stands[..., None] & (zi <= top[..., None]) & (grid == 0)
        grid = np.where(fill, lab[..., None], grid)
        from scipy import ndimage
        self.dist = np.full(self.shape, np.inf, np.float32)
        self.lab = np.zeros(self.shape, np.int8)
        for gi in np.unique(grid[grid > 0]):
            d = ndimage.distance_transform_edt(grid != gi, sampling=c).astype(np.float32)
            closer = d < self.dist
            self.dist[closer], self.lab[closer] = d[closer], gi
            del d, closer
        self.names = names

    def cut(self, p, r=FM.BALL_R):
        """(cut depth m, group name index) for ball centres p (M, 3) below the band's top."""
        q = np.floor((p - self.o) / self.CELL).astype(int)
        q = np.clip(q, 0, np.array(self.shape) - 1)
        d = self.dist[q[:, 0], q[:, 1], q[:, 2]]
        lab = self.lab[q[:, 0], q[:, 1], q[:, 2]].astype(int) - 1
        return r - d, lab


# ------------------------------------------------------------------------------------------------ report
def stats(rows):
    """rows: list of (cut m, sunk m, ball id, moving). Summary in inches."""
    if not rows:
        return dict(ball_frames=0)
    c = np.array([r[0] for r in rows])
    s = np.array([r[1] for r in rows])
    return dict(ball_frames=len(rows), balls=len({r[2] for r in rows}), resting=int(sum(not r[3] for r in rows)),
                moving=int(sum(r[3] for r in rows)),
                sunk_in=dict(median=round(float(np.median(s)) / IN, 2), p95=round(float(np.percentile(s, 95)) / IN, 2),
                             max=round(float(s.max()) / IN, 2)),
                cut_in=dict(median=round(float(np.median(c)) / IN, 2), max=round(float(c.max()) / IN, 2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--cad", default=None, help="the converted field CAD (.glb) for the other field parts")
    ap.add_argument("--cad-cache", default=None, help="an .npz to keep the CAD's voxels in between runs")
    ap.add_argument("--out", default=None, help="write the full result (worst frames included) as JSON")
    ap.add_argument("--no-robots", action="store_true")
    ap.add_argument("--radius-bins", action="store_true",
                    help="Group CAD triangles by bounding radius for the exact-distance search")
    a = ap.parse_args()
    jd = Path(a.job)
    job = json.loads((jd / "job.json").read_text())
    truth = json.loads((jd / "truth3d.json").read_text())
    R = job["floor_balls"]["r"]
    P, vis, rows = drawn_balls(job, truth)
    F, n = vis.shape
    bfr = job["blender_frames"]
    res = dict(job=str(jd), frames=F, floor_balls=n, flight_balls=len(job["flight_balls"]),
               fuel_floor=job.get("fuel_floor", "flat (built before the bump-aware fuel)"))

    # ---- every drawn ball-frame as one table: frame index, source, ball id, x, y, z, moving
    fi, ii = np.nonzero(vis)
    fp = P[fi, ii]
    mv = np.zeros(len(fi), bool)
    prev = np.maximum(fi - 1, 0)
    mv = np.linalg.norm(P[fi, ii, :2] - P[prev, ii, :2], axis=1) * job["fps"] > 0.03
    src = np.array(["staged floor fuel"] * len(fi), object)
    ids = ii.astype(object)
    if rows:
        lr = np.array([r[:5] for r in rows], float)
        st = np.array([f"launched: {r[6]}, {r[5]}" if r[5].startswith("flight") else f"launched: {r[5]}" for r in rows], object)
        # moving: from the ball's own previous drawn frame
        last = {}
        mvl = np.zeros(len(rows), bool)
        order = np.lexsort((lr[:, 0], lr[:, 1]))
        for k in order:
            j, f_ = int(lr[k, 1]), int(lr[k, 0])
            if j in last and last[j][0] == f_ - 1:
                mvl[k] = np.linalg.norm(lr[k, 2:5] - last[j][1]) * job["fps"] > 0.03
            else:
                mvl[k] = True
            last[j] = (f_, lr[k, 2:5])
        fi = np.r_[fi, lr[:, 0].astype(int)]
        fp = np.r_[fp, lr[:, 2:5]]
        mv = np.r_[mv, mvl]
        src = np.r_[src, st]
        ids = np.r_[ids, np.array([f"f{int(j)}" for j in lr[:, 1]], object)]
    res["ball_frames_drawn"] = int(len(fi))

    # ---- the bump
    cut = np.concatenate([FM.bump_cut(fp[k:k + 500000], R) for k in range(0, len(fp), 500000)])
    hit = cut > TOL
    sunk = FM.ball_rest_height(fp[hit, 0], fp[hit, 1], R) - fp[hit, 2]
    by = collections.defaultdict(list)
    for s_, c_, k_, i_, m_ in zip(src[hit], cut[hit], sunk, ids[hit], mv[hit]):
        by[s_].append((c_, k_, i_, m_))
    res["bump"] = dict(total=stats([r for v in by.values() for r in v]), by_source={k: stats(v) for k, v in sorted(by.items())})
    # worst frames: most sunk balls; and the deepest moving ones
    per = collections.defaultdict(list)
    for f_, s_, c_, k_, i_, m_, p_ in zip(fi[hit], src[hit], cut[hit], sunk, ids[hit], mv[hit], fp[hit]):
        per[int(f_)].append(dict(ball=str(i_), source=s_, sunk_in=round(float(k_) / IN, 2), moving=bool(m_),
                                 xyz=[round(float(v), 3) for v in p_]))
    worst = sorted(per.items(), key=lambda kv: -sum(b["sunk_in"] for b in kv[1]))[:40]
    res["bump_worst_frames"] = [dict(blender_frame=bfr[f_], n=len(v), sum_sunk_in=round(sum(b["sunk_in"] for b in v), 1),
                                     balls=sorted(v, key=lambda b: -b["sunk_in"])[:12]) for f_, v in worst]
    deep_moving = sorted(((f_, b) for f_, v in per.items() for b in v if b["moving"]), key=lambda e: -e[1]["sunk_in"])[:40]
    res["bump_worst_moving"] = [dict(blender_frame=bfr[f_], **b) for f_, b in deep_moving]

    # ---- balls against each other, as drawn (a pair closer than a diameter less 0.16 in)
    from scipy.spatial import cKDTree
    order = np.argsort(fi, kind="stable")
    bounds = np.searchsorted(fi[order], np.arange(F + 1))
    pairs, worst = 0, 0.0
    on_b = collections.Counter()
    for f_ in range(F):
        q = fp[order[bounds[f_]:bounds[f_ + 1]]]
        if len(q) < 2:
            continue
        pr = cKDTree(q).query_pairs(2 * R - 0.004, output_type="ndarray")
        if len(pr):
            d = np.linalg.norm(q[pr[:, 0]] - q[pr[:, 1]], axis=1)
            pairs += len(pr)
            worst = max(worst, float((2 * R - d).max()))
            nb = FM.near_bump(q[pr[:, 0], 0], q[pr[:, 0], 1], 0.0) | FM.near_bump(q[pr[:, 1], 0], q[pr[:, 1], 1], 0.0)
            on_b["on a bump"] += int(nb.sum())
    res["ball_ball"] = dict(pair_frames=pairs, max_overlap_in=round(worst / IN, 2), pair_frames_on_a_bump=on_b["on a bump"])

    # ---- robots' bumpers
    if not a.no_robots:
        poses, outer = robot_poses(job, truth)
        rb = collections.defaultdict(list)
        on_bump = FM.near_bump(fp[:, 0], fp[:, 1], 0.0)
        for slot, pz in poses.items():
            pp = pz[fi]                              # the robot's pose at each ball-frame's frame
            near = np.hypot(fp[:, 0] - pp[:, 0], fp[:, 1] - pp[:, 1]) < outer[slot] * 0.75 + R
            for k in np.flatnonzero(near):
                c_ = robot_cut(fp[k:k + 1], pp[k], outer[slot], R)[0]
                if c_ > TOL:
                    rb[(src[k], bool(on_bump[k]))].append((c_, c_, f"{ids[k]}", bool(mv[k])))
        res["robots"] = {f"{s_}{' (on a bump)' if b_ else ''}": stats(v) for (s_, b_), v in sorted(rb.items())}

    # ---- other field parts: voxels pick the candidates, the CAD's triangles give the exact cut
    if a.cad:
        cache = Path(a.cad_cache) if a.cad_cache else None
        tris, groups, names = cad_triangles(a.cad)
        if cache and cache.exists():
            z = np.load(cache, allow_pickle=True)
            vx = Voxels.__new__(Voxels)
            vx.o, vx.shape, vx.dist, vx.lab, vx.names = z["o"], tuple(z["shape"]), z["dist"], z["lab"], list(z["names"])
        else:
            vx = Voxels(tris, groups, names)
            if cache:
                np.savez_compressed(cache, o=vx.o, shape=np.array(vx.shape), dist=vx.dist.astype(np.float32), lab=vx.lab,
                                    names=np.array(vx.names, object))
        low = np.flatnonzero(fp[:, 2] < 0.40)
        vc, _ = vx.cut(fp[low], R)
        cand = low[vc > -1.0 * IN]                     # within an inch of touching by the voxels (they are +-0.6 in)
        inside_v = vx.dist[tuple(np.clip(np.floor((fp[cand] - vx.o) / vx.CELL).astype(int), 0, np.array(vx.shape) - 1).T)] == 0
        key = np.round(fp[cand] / 0.0005).astype(np.int64)
        uk, inv = np.unique(key, axis=0, return_inverse=True)
        up = uk * 0.0005
        from scipy.spatial import cKDTree
        t = tris.astype(float)
        cen = t.mean(1)
        rad = np.linalg.norm(t - cen[:, None], axis=2).max(1)
        if a.radius_bins:
            # The longest triangle in the whole field is a very loose bound for a tiny bolt.
            # The second, per-triangle test and point/face distances below are unchanged.
            bins = np.searchsorted([.015, .04, .10, .20, .40, .80, 1.6, 3.2], rad)
            trees = []
            for size in np.unique(bins):
                ix = np.flatnonzero(bins == size)
                trees.append((ix, cKDTree(cen[ix]), R + rad[ix].max()))
        else:
            tree = cKDTree(cen)
        dmin = np.full(len(up), np.inf)
        gmin = np.full(len(up), -1)
        for q in range(len(up)):
            if a.radius_bins:
                c = np.concatenate([ix[tree_.query_ball_point(up[q], reach)] for ix, tree_, reach in trees])
            else:
                c = np.array(tree.query_ball_point(up[q], R + rad.max()), int)
            if not len(c):
                continue
            c = c[np.linalg.norm(cen[c] - up[q], axis=1) < R + rad[c]]
            if not len(c):
                continue
            d = _point_tri(up[q], t[c, 0], t[c, 1], t[c, 2])
            k = int(np.argmin(d))
            dmin[q], gmin[q] = d[k], groups[c[k]]
        d_ = dmin[inv]
        g_ = gmin[inv]
        oth = collections.defaultdict(list)
        for kk, dd, gg, ins in zip(cand, d_, g_, inside_v):
            cc = R - dd
            if ins and cc <= TOL:                        # wholly inside a part that stands on the carpet
                cc, gg = R, vx.lab[tuple(np.clip(np.floor((fp[kk] - vx.o) / vx.CELL).astype(int), 0, np.array(vx.shape) - 1))] - 1
            if cc > TOL:
                nm = names[gg] if gg >= 0 else "?"
                if nm.startswith("GE-26100") and not FM.near_bump(fp[kk, 0], fp[kk, 1], 0.0):
                    nm += " (its frame beyond the top's end, inside the trench base or hub)"
                if nm.startswith("GE-26200"):
                    in_base = any(abs(fp[kk, 0] - x_) < hx_ + R and abs(fp[kk, 1] - y_) < hy_ + R
                                  for al_ in ("blue", "red") for x_, y_, hx_, hy_, _ in FM.trench_bases(al_))
                    nm += " (base)" if in_base and fp[kk, 2] < FM.TRENCH_RISER[1] else " (riser, arm or tag mount)"
                oth[(nm, src[kk])].append((cc, cc, f"{ids[kk]}", bool(mv[kk])))
        res["cad_parts"] = {f"{p_} <- {s_}": stats(v) for (p_, s_), v in sorted(oth.items())}
        res["cad_parts_note"] = ("exact distance from each ball's centre to FIRST's CAD mesh as drawn (the hub's aesthetic net "
                                 "left out); a centre inside a part standing on the carpet counts as cut by a radius. "
                                 "'GE-26100: Bump' here is mostly the bump's frame under the trench base (hidden), "
                                 "beyond the end of the bump's top")

    print(json.dumps({k: v for k, v in res.items() if not k.startswith("bump_worst")}, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
