"""Detection, tracking and naming of the simulated matches against exact truth (experiment 86, 21 Dec 2026).

    python score86.py [--run NAME] [sim key ...]
        -> tables[/NAME]/per_match/<m>__frames.csv.gz (one row per truth robot and match frame, everything joined),
           tables[/NAME]/per_match/<m>__detect.json, <m>__switches.csv

Reads the run's data/out/<m>/ (detections.csv, tracks.csv) and data/dash/<m>/frames.json (name certainty grades) and
truth/<m>/ (positions_truth.json, scoring_truth.json). agg86.py turns the per-frame tables into the report's tables.

Rules, fixed before any result was looked at:

- Match time only: video frames 0 <= f < E, E = the truth's buzzer frame (scoring truth match_end in video frames,
  at most the video length). Truth frame i = video frame i.
- Pictures: everything is in the 1920 x 540 field picture (the pipeline's canonical field window; truth boxes are
  in the same pixels).
- How hidden a robot is. The package has no "share visible" figure, only visible_px and the projected whole-robot box
  (box_amodal). Share visible here = visible_px / (area of box_amodal inside the picture), divided by that robot's
  usual value of the same ratio when nothing hides it (the 90th percentile over the match, per bin of heading
  relative to the camera's line (15 degrees, modulo 90: a square robot fills less of its box seen corner-on) and
  third of the picture rows (how steeply the camera looks down), over the frames where the robot is moving, so that
  a robot parked behind a person does not set its own "nothing hidden" level), capped at 1. It is an estimate, good
  to about a tenth: the bands are for splitting results, not exact shares. Bands:
  hidden (0 pixels), mostly hidden (share < 1/3, or fewer than 150 pixels), partly hidden (1/3 to 0.8), clear (0.8+).
  FINDABLE = partly hidden or clear. This mirrors the real test set of experiment 83, where "fully hidden" and
  "mostly hidden (under about a third visible)" robots are not in the detector's denominator.
- Detection: compared with box_visible (what can be seen; the real test set's boxes are drawn the same way). A truth
  robot is found when a detection at or above the confidence threshold has IoU >= 0.5 with its visible box (one
  detection per robot, one robot per detection, best IoU first). Also recorded: found at IoU >= 0.3, and whether the
  detection has the robot's alliance colour. A detection is "on no robot" (a false box) when its IoU with every truth
  visible box is under 0.1 and its centre is inside no truth whole-robot box; a duplicate when it overlaps a robot
  (IoU >= 0.5) that a better detection already took; loose when it touches a robot (IoU 0.1-0.5, or centre inside a
  whole-robot box) without boxing one. Thresholds 0.30 (the real test set's headline) and 0.01 (what the tracker sees).
- Tracking, name-free pairing: per frame and alliance, the pipeline's tracks with a position and the three truth
  robots are paired by least total floor distance (all orders tried). The pair's distance is the position error; a
  pair further apart than 1.5 m (4.9 ft) is "not on that robot" (the track is lost or on empty floor).
- What the pipeline shows (the site's rule, docs/pipeline.md): d = field-camera detection, v = seen in an alliance
  camera only, e = estimated across a gap of at most 1 s (30 frames), n = not seen (an unbroken estimated run longer
  than 30 frames; v breaks a run). d, v and e are "shown".
- Naming: the team on a track (tracks.csv team) against the team of the truth robot the track is paired with.
  right / wrong / (no pair within 1.5 m: off) / unnamed. The certainty grade of that frame (frames.json id_state:
  C confirmed, P probable, U unknown; id_cert the evidence class) is carried beside it.
- Switches: within one pipeline track (slot), each change of the truth robot it is paired with (pairs within 1.5 m
  only; frames without such a pair are skipped), with the frame, the two robots and their distance apart.
"""
from __future__ import annotations

import itertools
import json
import sys

import numpy as np
import pandas as pd

import lib86 as L

PAIR_GATE_M = 1.5
NOT_SEEN_RUN = 30
W_PX, H_PX = 1920, 540
PERMS = np.array(list(itertools.permutations(range(3))))
VIS_BANDS = ["hidden", "mostly hidden", "partly hidden", "clear"]


def iou_matrix(a, b):
    """IoU of every box in a (N,4) with every box in b (M,4); NaN boxes give 0."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    ua = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ub = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    u = ua[:, None] + ub[None, :] - inter
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(u > 0, inter / u, 0.0)
    return np.nan_to_num(out, nan=0.0)


# ---------------------------------------------------------------------------------------------- truth
def load_truth(m):
    pt, sc = L.positions(m), L.scoring(m)
    n = int(pt["frames"])
    ev = L.truth_events(sc)
    E = min(n, int(ev["match_end"]))
    cam = L.camera_from(pt["camera"])
    near_high_y = cam.center[1] > L.FIELD_W / 2     # Ontario cameras look from y > W; Houston from y < 0
    R = {}
    for s in L.SLOTS:
        r = pt["robots"][s]
        d = {"team": int(r["team"]), "alliance": r["alliance"]}
        for k in ("x", "y", "yaw", "speed", "visible_px", "held_fuel", "z"):
            d[k] = np.asarray(r[k], float)[:E]
        d["bv"] = np.array([b if b else [np.nan] * 4 for b in r["box_visible"]], float)[:E]
        d["ba"] = np.array([b if b else [np.nan] * 4 for b in r["box_amodal"]], float)[:E]
        ba = d["ba"]
        aw = np.clip(np.minimum(ba[:, 2], W_PX) - np.maximum(ba[:, 0], 0), 0, None)
        ah = np.clip(np.minimum(ba[:, 3], H_PX) - np.maximum(ba[:, 1], 0), 0, None)
        area_in = aw * ah
        area_all = (ba[:, 2] - ba[:, 0]) * (ba[:, 3] - ba[:, 1])
        inside = (ba[:, 0] >= 0) & (ba[:, 1] >= 0) & (ba[:, 2] <= W_PX) & (ba[:, 3] <= H_PX)
        with np.errstate(invalid="ignore", divide="ignore"):
            fill = np.where(area_in > 0, d["visible_px"] / area_in, np.nan)
        # the usual fill of the box when nothing hides the robot depends on how the robot is turned TO THE CAMERA and
        # how steeply the camera looks down on it: bins of heading relative to the camera's line (15 degrees, modulo
        # 90) x thirds of the picture rows; the 90th percentile of each bin is "nothing hidden"
        bearing = np.arctan2(d["y"] - cam.center[1], d["x"] - cam.center[0])
        yb = (np.mod(d["yaw"] - bearing, np.pi / 2) // (np.pi / 12)).astype(int).clip(0, 5)
        rowc = (ba[:, 1] + ba[:, 3]) / 2
        cuts = np.nanpercentile(rowc[inside], [33.3, 66.7]) if inside.any() else [180, 360]
        rb = np.digitize(np.nan_to_num(rowc, nan=cuts[0]), cuts)
        # ... taken over the frames where the robot is MOVING (0.5 m/s or more): a robot parked behind a person or a
        # post for a minute would otherwise set its own "nothing hidden" level in that bin and look fully visible
        mv = inside & np.isfinite(fill) & (d["speed"] >= 0.5)
        base = mv if mv.sum() >= 200 else (inside & np.isfinite(fill))
        ref_all = np.percentile(fill[base], 90) if base.any() else np.nan
        ref = np.full(E, ref_all)
        for b in range(6):
            k = base & (yb == b)
            if k.sum() >= 50:
                ref[yb == b] = np.percentile(fill[k], 90)
            for r3 in range(3):
                k2 = k & (rb == r3)
                if k2.sum() >= 40:
                    ref[(yb == b) & (rb == r3)] = np.percentile(fill[k2], 90)
        with np.errstate(invalid="ignore", divide="ignore"):
            vf = np.clip(fill / ref, 0, 1)
        vf = np.where(d["visible_px"] <= 0, 0.0, np.nan_to_num(vf, nan=0.0))
        d["vis_frac"] = vf
        d["in_picture_share"] = np.where(area_all > 0, area_in / np.where(area_all > 0, area_all, 1), 0.0)
        band = np.full(E, "clear", dtype=object)
        band[vf < 0.8] = "partly hidden"
        band[(vf < 1 / 3) | (d["visible_px"] < 150)] = "mostly hidden"
        band[d["visible_px"] <= 0] = "hidden"
        d["vis_band"] = band
        R[s] = d
    # crowding: nearest other robot (any alliance), metres
    P = np.stack([np.c_[R[s]["x"], R[s]["y"]] for s in L.SLOTS], axis=1)   # (E, 6, 2)
    D = np.linalg.norm(P[:, :, None, :] - P[:, None, :, :], axis=3)
    D[:, np.arange(6), np.arange(6)] = np.inf
    for i, s in enumerate(L.SLOTS):
        R[s]["nearest_other_m"] = D[:, i, :].min(axis=1)
        mates = [j for j, t in enumerate(L.SLOTS) if t != s and R[t]["alliance"] == R[s]["alliance"]]
        R[s]["nearest_partner_m"] = D[:, i, mates].min(axis=1)
    return pt, sc, R, E, ev, cam, near_high_y


def place_bands(x, y, near_high_y):
    from frc_vision_scout import field_geometry as G

    zb = G.zone_bounds()
    along = np.full(len(x), "neutral zone", dtype=object)
    along[(x < zb["blue_alliance_zone"][1]) | (x >= zb["red_alliance_zone"][0])] = "alliance zone"
    along[((x >= zb["blue_hub_bump_trench"][0]) & (x < zb["blue_hub_bump_trench"][1]))
          | ((x >= zb["red_hub_bump_trench"][0]) & (x < zb["red_hub_bump_trench"][1]))] = "hub/bump/trench"
    dn = (L.FIELD_W - y) if near_high_y else y        # distance from the rail nearest the camera
    across = np.full(len(x), "middle", dtype=object)
    across[dn < 2.0] = "near band"
    across[dn > L.FIELD_W - 2.0] = "far band"
    return along, across


# ---------------------------------------------------------------------------------------------- detection
def score_detection(m, R, E, od):
    det = pd.read_csv(od / "detections.csv")
    det = det[(det.frame >= 0) & (det.frame < E)]
    by_frame = {f: g for f, g in det.groupby("frame")}
    out = {}
    cols = {}
    for thr in (0.30, 0.01):
        tag = "c30" if thr == 0.30 else "c01"
        found5 = np.zeros((E, 6), bool); found3 = np.zeros((E, 6), bool); col_ok = np.zeros((E, 6), bool)
        best_iou = np.zeros((E, 6)); best_conf = np.full((E, 6), np.nan)
        n_det = n_false = n_dup = n_loose = n_wrongcol_only = 0
        false_rows = []
        for f in range(E):
            g = by_frame.get(f)
            if g is None:
                continue
            g = g[g.conf >= thr]
            if not len(g):
                continue
            db = g[["x0", "y0", "x1", "y1"]].to_numpy(float)
            dal = g.alliance.to_numpy()
            dc = g.conf.to_numpy(float)
            tb = np.stack([R[s]["bv"][f] for s in L.SLOTS])
            ta = np.stack([R[s]["ba"][f] for s in L.SLOTS])
            I = iou_matrix(db, tb)
            n_det += len(db)
            taken_d = np.zeros(len(db), bool); taken_t = np.zeros(6, bool)
            order = np.dstack(np.unravel_index(np.argsort(-I, axis=None), I.shape))[0]
            for di, ti in order:
                if I[di, ti] < 0.3:
                    break
                if taken_d[di] or taken_t[ti]:
                    continue
                taken_d[di] = taken_t[ti] = True
                found3[f, ti] = True
                found5[f, ti] = I[di, ti] >= 0.5
                col_ok[f, ti] = dal[di] == R[L.SLOTS[ti]]["alliance"]
                best_iou[f, ti] = I[di, ti]; best_conf[f, ti] = dc[di]
            cx, cy = (db[:, 0] + db[:, 2]) / 2, (db[:, 1] + db[:, 3]) / 2
            inside_any = ((cx[:, None] >= ta[None, :, 0]) & (cx[:, None] <= ta[None, :, 2])
                          & (cy[:, None] >= ta[None, :, 1]) & (cy[:, None] <= ta[None, :, 3])).any(axis=1)
            mx = I.max(axis=1)
            for di in range(len(db)):
                if taken_d[di] and mx[di] >= 0.5:
                    continue
                if taken_d[di]:      # matched at IoU 0.3-0.5: a loose box on a robot
                    n_loose += 1
                elif mx[di] >= 0.5:
                    n_dup += 1
                elif mx[di] >= 0.1 or inside_any[di]:
                    n_loose += 1
                else:
                    n_false += 1
                    if thr == 0.30:
                        false_rows.append((f, *db[di].round(1), dal[di], round(float(dc[di]), 3)))
        out[tag] = {"threshold": thr, "detections": int(n_det), "on_no_robot": int(n_false), "duplicates": int(n_dup),
                    "loose": int(n_loose), "frames": int(E), "false_per_frame": round(n_false / E, 4)}
        cols[tag] = (found5, found3, col_ok, best_iou, best_conf)
        if thr == 0.30:
            out["false_boxes_c30"] = false_rows[:2000]
    out["detect_rows_in_match"] = int(len(det))
    return out, cols


# ---------------------------------------------------------------------------------------------- tracks
def load_tracks(od, E):
    tr = pd.read_csv(od / "tracks.csv", low_memory=False)
    tr = tr[(tr.frame >= 0) & (tr.frame < E)]
    out = {}
    for s in L.SLOTS:
        g = tr[tr.slot == s].set_index("frame").reindex(range(E))
        st = g.status.fillna("none").to_numpy(object)
        if "pos_state" in g:
            ps = g.pos_state.fillna("").to_numpy(object)
            ps = np.where(ps == "", np.where(st == "detected", "d", np.where(st == "coasted", "c", "")), ps)
        else:
            ps = np.where(st == "detected", "d", np.where(st == "coasted", "c", ""))
        # the site's not-seen rule over pos_state: an unbroken run of c longer than 30 frames
        show = ps.copy()
        isc = (ps == "c").astype(int)
        edges = np.flatnonzero(np.diff(np.r_[0, isc, 0]))
        for a, b in zip(edges[::2], edges[1::2]):
            show[a:b] = "n" if (b - a) > NOT_SEEN_RUN else "e"
        team = g.team.dropna()
        out[s] = dict(x=g.x_m.to_numpy(float), y=g.y_m.to_numpy(float), speed=g.speed_mps.to_numpy(float),
                      box=g[["x0", "y0", "x1", "y1"]].to_numpy(float), status=st, pos_state=ps, show=show,
                      team=int(team.iloc[0]) if len(team) else -1,
                      alliance=g.alliance.dropna().iloc[0] if g.alliance.notna().any() else ("red" if s[0] == "R" else "blue"))
    return out


def pair(R, T, E):
    """Name-free pairing per frame and alliance. Returns per truth slot: paired pipeline slot index (into L.SLOTS, -1
    none) and the distance (m, nan when unpaired)."""
    pslot = {s: np.full(E, -1) for s in L.SLOTS}
    pdist = {s: np.full(E, np.nan) for s in L.SLOTS}
    for al in ("red", "blue"):
        ts = [s for s in L.SLOTS if R[s]["alliance"] == al]
        ps = [s for s in L.SLOTS if T[s]["alliance"] == al]
        if len(ts) != 3 or len(ps) != 3:
            raise RuntimeError(f"alliance {al}: truth {ts}, pipeline {ps}")
        tp = np.stack([np.c_[R[s]["x"], R[s]["y"]] for s in ts], axis=1)       # (E,3,2)
        pp = np.stack([np.c_[T[s]["x"], T[s]["y"]] for s in ps], axis=1)       # (E,3,2) nan = no position
        D = np.linalg.norm(tp[:, :, None, :] - pp[:, None, :, :], axis=3)       # (E, truth, pipe)
        big = 1e3
        Dn = np.where(np.isfinite(D), D, big)
        cost = np.stack([Dn[:, np.arange(3), p].sum(axis=1) for p in PERMS], axis=1)   # (E, 6)
        best = PERMS[cost.argmin(axis=1)]                                           # (E,3): truth i -> pipe best[i]
        for i, s in enumerate(ts):
            j = best[:, i]
            d = D[np.arange(E), i, j]
            ok = np.isfinite(d)
            pslot[s] = np.where(ok, np.array([L.SLOTS.index(x) for x in ps])[j], -1)
            pdist[s] = np.where(ok, d, np.nan)
    return pslot, pdist


def load_grades(m, E, dash):
    p = dash / m / "frames.json"
    if not p.exists():
        return None
    fj = json.loads(p.read_text())
    f0 = int(fj.get("tracks_f0", 0))
    out = {}
    for s in L.SLOTS:
        t = fj["tracks"].get(s, {})
        d = {}
        for k in ("id_cert", "id_state"):
            v = t.get(k)
            a = np.full(E, "-", dtype=object)
            if v:
                arr = np.array(list(v), dtype=object)
                lo, hi = max(f0, 0), min(E, f0 + len(arr))
                if hi > lo:
                    a[lo:hi] = arr[lo - f0:hi - f0]
            d[k] = a
        out[s] = d
    return out


# ---------------------------------------------------------------------------------------------- one match
def score_match(m, od, dash, tdir):
    pt, sc, R, E, ev, cam, near_high_y = load_truth(m)
    dj, dcols = score_detection(m, R, E, od)
    have_tracks = (od / "tracks.csv").exists()
    T = load_tracks(od, E) if have_tracks else None
    G = load_grades(m, E, dash) if have_tracks else None
    if have_tracks:
        pslot, pdist = pair(R, T, E)
    rows = []
    frames = np.arange(E)
    per = np.where(frames < ev["auto_end"], "auto", np.where(frames < ev["teleop_start"], "transition", "teleop"))
    for i, s in enumerate(L.SLOTS):
        r = R[s]
        along, across = place_bands(r["x"], r["y"], near_high_y)
        d = pd.DataFrame({"match": m, "frame": frames, "period": per, "tslot": s, "team": r["team"], "alliance": r["alliance"],
                          "x": r["x"], "y": r["y"], "yaw": r["yaw"].round(3), "speed_mps": r["speed"].round(3), "visible_px": r["visible_px"].astype(int),
                          "vis_frac": r["vis_frac"].round(3), "vis_band": r["vis_band"], "in_picture": r["in_picture_share"].round(2),
                          "along": along, "across": across, "nearest_other_m": r["nearest_other_m"].round(2),
                          "nearest_partner_m": r["nearest_partner_m"].round(2)})
        for tag, (f5, f3, cok, biou, bconf) in dcols.items():
            d[f"det5_{tag}"] = f5[:, i]; d[f"det3_{tag}"] = f3[:, i]; d[f"detcol_{tag}"] = cok[:, i]
            d[f"det_iou_{tag}"] = biou[:, i].round(3); d[f"det_conf_{tag}"] = np.round(bconf[:, i], 3)
        if have_tracks:
            j = pslot[s]
            ok = j >= 0
            jj = np.where(ok, j, 0)
            ps_names = np.array(L.SLOTS, dtype=object)
            d["pslot"] = np.where(ok, ps_names[jj], "")
            d["pair_m"] = np.round(pdist[s], 3)
            for name, key in (("show", "show"), ("pos_state", "pos_state")):
                arr = np.stack([T[x][key] for x in L.SLOTS], axis=1)
                d[name] = np.where(ok, arr[frames, jj], "")
            spd = np.stack([T[x]["speed"] for x in L.SLOTS], axis=1)
            d["p_speed_mps"] = np.where(ok, spd[frames, jj], np.nan)
            # signed error on the floor, split along the camera's line to the robot (+ = the pipeline puts the robot
            # farther from the camera than it is) and across it (+ = to the camera's right)
            px_ = np.where(ok, np.stack([T[x]["x"] for x in L.SLOTS], axis=1)[frames, jj], np.nan)
            py_ = np.where(ok, np.stack([T[x]["y"] for x in L.SLOTS], axis=1)[frames, jj], np.nan)
            ux, uy = r["x"] - cam.center[0], r["y"] - cam.center[1]
            un = np.hypot(ux, uy); ux, uy = ux / un, uy / un
            ex, ey = px_ - r["x"], py_ - r["y"]
            d["err_away_m"] = np.round(ex * ux + ey * uy, 3)
            d["err_right_m"] = np.round(ex * uy - ey * ux, 3)
            d["cam_dist_m"] = np.round(un, 2)
            teams = np.array([T[x]["team"] for x in L.SLOTS])
            d["p_team"] = np.where(ok, teams[jj], -1)
            pb = np.stack([T[x]["box"] for x in L.SLOTS], axis=1)[frames, jj]      # (E,4)
            tb = r["bv"]
            ix = np.clip(np.minimum(pb[:, 2], tb[:, 2]) - np.maximum(pb[:, 0], tb[:, 0]), 0, None)
            iy = np.clip(np.minimum(pb[:, 3], tb[:, 3]) - np.maximum(pb[:, 1], tb[:, 1]), 0, None)
            u = (pb[:, 2] - pb[:, 0]) * (pb[:, 3] - pb[:, 1]) + (tb[:, 2] - tb[:, 0]) * (tb[:, 3] - tb[:, 1]) - ix * iy
            with np.errstate(invalid="ignore", divide="ignore"):
                d["track_box_iou"] = np.round(np.where(ok & (u > 0), ix * iy / u, 0.0), 3)
            if G is not None:
                for k in ("id_cert", "id_state"):
                    arr = np.stack([G[x][k] for x in L.SLOTS], axis=1)
                    d[k] = np.where(ok, arr[frames, jj], "-")
            # the track that CARRIES this robot's team name (identity view): where is it, how far from the robot
            own = [x for x in L.SLOTS if T[x]["team"] == r["team"]]
            if own:
                o = T[own[0]]
                d["named_track_m"] = np.round(np.hypot(o["x"] - r["x"], o["y"] - r["y"]), 3)
                d["named_track_show"] = o["show"]
                d["named_track_slot"] = own[0]
            else:
                d["named_track_m"] = np.nan; d["named_track_show"] = ""; d["named_track_slot"] = ""
        rows.append(d)
    F = pd.concat(rows, ignore_index=True)
    tdir.mkdir(parents=True, exist_ok=True)
    F.to_csv(tdir / f"{m}__frames.csv.gz", index=False)
    (tdir / f"{m}__detect.json").write_text(json.dumps(dj))
    # switches: per pipeline slot, changes of the paired truth robot (pairs within the gate)
    sw = []
    if have_tracks:
        for s in L.SLOTS:
            g = F[(F.pslot == s) & (F.pair_m <= PAIR_GATE_M)].sort_values("frame")
            ts, fr = g.tslot.to_numpy(), g.frame.to_numpy()
            for k in np.flatnonzero(ts[1:] != ts[:-1]):
                f_a, f_b = int(fr[k]), int(fr[k + 1])
                a, b = ts[k], ts[k + 1]
                sep = float(np.hypot(R[a]["x"][f_b] - R[b]["x"][f_b], R[a]["y"][f_b] - R[b]["y"][f_b]))
                sw.append({"match": m, "pslot": s, "p_team": T[s]["team"], "last_frame_on_old": f_a, "first_frame_on_new": f_b,
                           "gap_frames": f_b - f_a, "from_robot": a, "from_team": R[a]["team"], "to_robot": b, "to_team": R[b]["team"],
                           "robots_apart_m": round(sep, 2), "same_alliance": R[a]["alliance"] == R[b]["alliance"]})
    pd.DataFrame(sw).to_csv(tdir / f"{m}__switches.csv", index=False)
    return len(F), len(sw), dj


def main():
    args = sys.argv[1:]
    run = None
    if "--run" in args:
        i = args.index("--run"); run = args[i + 1]; del args[i:i + 2]
    out_root = L.OUT if run is None else L.X / "runs" / run / "out"
    dash_root = L.DASH if run is None else L.X / "runs" / run / "dash"
    tdir = (L.TABLES if run is None else L.TABLES / run) / "per_match"
    for m in L.matches(args):
        od = out_root / m
        if not (od / "detections.csv").exists():
            print(m, "no detections.csv: skipped"); continue
        n, nsw, dj = score_match(m, od, dash_root, tdir)
        print(m, "rows", n, "switches", nsw, {k: v for k, v in dj["c30"].items() if k in ("detections", "on_no_robot", "duplicates", "loose")}, flush=True)


if __name__ == "__main__":
    main()
