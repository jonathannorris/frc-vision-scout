"""The two alliance cameras of the simulated matches against truth (experiment 86, 21 Dec 2026).

    python views86.py [--run NAME] [sim key ...]
        -> tables[/NAME]/views_detection.csv, views_camera.csv, views_ceiling.csv, views_summary.json

Three questions, each against the packages' own alliance-camera truth (views/, ends/ or alliance/ index):

1. The view detector: of the robots truly visible in a view (visible pixels after graphics; bands 150-600, 600-2500,
   2500+ pixels; under 150 pixels is not counted as findable; only the frames the view pass looks at, every third),
   how many have a view detection at confidence >= 0.3
   with IoU >= 0.5 on the truth visible box; and how many view detections sit on no robot at all (IoU < 0.1 with
   every truth box in that view).
2. The view camera fit: every truth bumper point (0.10 m above the floor, where the robot truly shows in the view)
   is sent through the pipeline's fitted view camera to the floor plane at 0.10 m and compared with where the robot
   truly is. Error in feet, by distance from the camera.
3. The ceiling: how much robot time is hidden or mostly hidden in the field picture (score86's bands) yet visible in
   a view (600+ pixels), against how much the tracker actually took from a view ('v' frames in the frames table).

Truth pixels are view-local; the package's 'place' is added to compare with the pipeline's canonical-frame pixels.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

import lib86 as L
import score86 as S86

NAN4 = [np.nan] * 4


def load_view_truth(m, E):
    """-> {view ('red'/'blue'): {"place": (x, y), "size": (w, h), "cam": fitted dict,
                                  "robots": {slot: {"px": (E,), "box": (E,4) broadcast pixels, "uv": (E,2) view pixels}}}}"""
    d = L.TRUTH / m
    kind = next(k for k in ("views", "ends", "alliance") if (d / f"{k}__index.json").exists())
    j = L.jload(d / f"{kind}__index.json")
    cams = j.get("views") or j.get("cameras")
    out = {}
    for c in cams:
        v = c["alliance"]
        out[v] = {"name": c["name"], "place": tuple(c["place"]), "size": tuple(c["size"]), "cam": c["fitted"],
                  "robots": {s: {"px": np.zeros(E), "box": np.full((E, 4), np.nan), "uv": np.full((E, 2), np.nan)} for s in L.SLOTS}}
    for fr in j["frames"]:
        i = int(fr["video_frame"])
        if not (0 <= i < E):
            continue
        for v, o in out.items():
            name = o["name"]
            if kind == "views":
                recs = {s: fr["robots"][s].get(name) for s in L.SLOTS if s in fr["robots"]}
                recs = {s: None if r is None else {"visible_px": r["shown"][0], "box_visible": r["shown"][1], "bumper_uv": r.get("uv")} for s, r in recs.items()}
            elif kind == "ends":
                recs = {r["slot"]: r for r in fr[name]["robots"]}
            else:
                recs = fr[name]["robots"]
            for s, r in recs.items():
                if r is None or s not in o["robots"]:
                    continue
                t = o["robots"][s]
                t["px"][i] = r.get("visible_px") or 0
                b = r.get("box_visible")
                if b:
                    t["box"][i] = [b[0] + o["place"][0], b[1] + o["place"][1], b[2] + o["place"][0], b[3] + o["place"][1]]
                uv = r.get("bumper_uv")
                if uv:
                    t["uv"][i] = uv
    return kind, out


def one(m, od, tdir):
    pt, sc, R, E, ev, cam, near_high_y = S86.load_truth(m)
    kind, VT = load_view_truth(m, E)
    res = {"match": m, "truth_kind": kind}
    cams_p = L.jload(od / "view_cameras.json") if (od / "view_cameras.json").exists() else None
    dets = pd.read_csv(od / "view_detections.csv") if (od / "view_detections.csv").exists() else None
    det_rows, cam_rows, ceil_rows = [], [], []
    if cams_p is None or dets is None:
        res["pipeline_views"] = "none (this layout has no alliance views in the pipeline, or the pass did not run)"
    else:
        res["pipeline_layout"] = cams_p.get("layout")
        dets = dets[(dets.frame >= 0) & (dets.frame < E)]
        # the view pass looks at every third frame (views.VIEW_STEP): score only the frames it looked at
        fr_all = np.unique(dets.frame.to_numpy())
        step = int(np.gcd.reduce(np.diff(fr_all))) if len(fr_all) > 2 else 1
        looked = np.zeros(E, bool)
        looked[(int(fr_all.min()) % step if len(fr_all) else 0)::step] = True
        res["view_pass_step_frames"] = step
        from frc_vision_scout import views as V

        for v, o in VT.items():
            pv = cams_p["views"].get(v)
            cp = cams_p["cameras"].get(v, {})
            res[f"{v}_window_truth"] = [*o["place"], o["place"][0] + o["size"][0], o["place"][1] + o["size"][1]]
            res[f"{v}_window_pipeline"] = pv
            res[f"{v}_fit_ok"] = bool(cp.get("ok"))
            res[f"{v}_fit_note"] = {k: cp.get(k) for k in ("rms_px", "n_tags", "tags", "reason", "why", "dist_mode") if k in cp}
            # ---- 1. detection
            dv = dets[dets.view == v]
            byf = {f: g for f, g in dv.groupby("frame")}
            for thr in (0.30, 0.01):
                found = {s: np.zeros(E, bool) for s in L.SLOTS}
                n_det = n_false = 0
                for f in range(E):
                    g = byf.get(f)
                    if g is None:
                        continue
                    g = g[g.conf >= thr]
                    if not len(g):
                        continue
                    db = g[["x0", "y0", "x1", "y1"]].to_numpy(float)
                    tb = np.stack([o["robots"][s]["box"][f] for s in L.SLOTS])
                    I = S86.iou_matrix(db, tb)
                    n_det += len(db)
                    n_false += int((I.max(axis=1) < 0.1).sum())
                    td = np.zeros(len(db), bool)
                    order = np.dstack(np.unravel_index(np.argsort(-I, axis=None), I.shape))[0]
                    for di, ti in order:
                        if I[di, ti] < 0.5:
                            break
                        if td[di] or found[L.SLOTS[ti]][f]:
                            continue
                        td[di] = True; found[L.SLOTS[ti]][f] = True
                for s in L.SLOTS:
                    px = o["robots"][s]["px"]
                    for lo, hi, name in ((150, 600, "150-600 px"), (600, 2500, "600-2500 px"), (2500, 1e12, "2500+ px")):
                        k = (px >= lo) & (px < hi) & looked
                        det_rows.append({"match": m, "view": v, "slot": s, "own_alliance_view": R[s]["alliance"] == v, "threshold": thr, "band": name,
                                         "robot_frames": int(k.sum()), "found": int((found[s] & k).sum())})
                det_rows.append({"match": m, "view": v, "slot": "", "own_alliance_view": None, "threshold": thr, "band": "detections",
                                 "robot_frames": int(n_det), "found": int(n_false)})
            # ---- 2. camera fit, at the robots' own places
            if cp.get("ok"):
                for s in L.SLOTS:
                    t = o["robots"][s]
                    k = np.isfinite(t["uv"][:, 0]) & (t["px"] >= 600) & looked
                    if not k.any():
                        continue
                    xy = V.to_field(cp, t["uv"][k], 0.10)
                    tx, ty = R[s]["x"][k], R[s]["y"][k]
                    err = np.hypot(xy[:, 0] - tx, xy[:, 1] - ty)
                    cxy = V.camera_xy(cp)
                    dist = np.hypot(tx - cxy[0], ty - cxy[1])
                    cam_rows.append(pd.DataFrame({"match": m, "view": v, "slot": s, "err_m": err, "dist_m": dist}))
        # ---- 3. ceiling: hidden in the field picture, visible in a view
    fp = tdir / "per_match" / f"{m}__frames.csv.gz"
    if fp.exists():
        F = pd.read_csv(fp, usecols=lambda c: c in ("frame", "tslot", "vis_band", "show", "pair_m"), low_memory=False)
        for s in L.SLOTS:
            g = F[F.tslot == s].sort_values("frame")
            vpx = np.max([VT[v]["robots"][s]["px"] for v in VT], axis=0)[:len(g)]
            band = g.vis_band.to_numpy()
            show = g["show"].fillna("").to_numpy() if "show" in g else np.full(len(g), "")
            hidden = np.isin(band, ["hidden", "mostly hidden"])
            ceil_rows.append({"match": m, "slot": s, "robot_frames": len(g), "hidden_in_field_picture": int(hidden.sum()),
                              "hidden_but_600px_in_a_view": int((hidden & (vpx >= 600)).sum()),
                              "hidden_but_150px_in_a_view": int((hidden & (vpx >= 150)).sum()),
                              "shown_from_view": int((show == "v").sum()),
                              "shown_from_view_while_hidden": int(((show == "v") & hidden).sum()),
                              "hidden_and_600px_in_view_and_shown_v": int((hidden & (vpx >= 600) & (show == "v")).sum()),
                              "hidden_and_600px_in_view_and_not_seen": int((hidden & (vpx >= 600) & (show == "n")).sum()),
                              "hidden_and_600px_in_view_and_estimated": int((hidden & (vpx >= 600) & (show == "e")).sum()),
                              "hidden_and_600px_in_view_and_field_detected": int((hidden & (vpx >= 600) & (show == "d")).sum())})
    return res, pd.DataFrame(det_rows), (pd.concat(cam_rows, ignore_index=True) if cam_rows else pd.DataFrame()), pd.DataFrame(ceil_rows)


def main():
    args = sys.argv[1:]
    run = None
    if "--run" in args:
        i = args.index("--run"); run = args[i + 1]; del args[i:i + 2]
    out_root = L.OUT if run is None else L.X / "runs" / run / "out"
    tdir = L.TABLES if run is None else L.TABLES / run
    infos, Ds, Cs, Zs = [], [], [], []
    for m in L.matches(args):
        res, D, C, Z = one(m, out_root / m, tdir)
        infos.append(res); Ds.append(D); Cs.append(C); Zs.append(Z)
        print(m, {k: v for k, v in res.items() if "fit" in k or k == "pipeline_views"}, flush=True)
    D = pd.concat([d for d in Ds if len(d)], ignore_index=True) if any(len(d) for d in Ds) else pd.DataFrame()
    C = pd.concat([c for c in Cs if len(c)], ignore_index=True) if any(len(c) for c in Cs) else pd.DataFrame()
    Z = pd.concat([z for z in Zs if len(z)], ignore_index=True) if any(len(z) for z in Zs) else pd.DataFrame()
    S = {"per_match": infos}
    if len(D):
        D.to_csv(tdir / "views_detection.csv", index=False)
        for thr in (0.30, 0.01):
            g = D[(D.threshold == thr) & (D.band != "detections")]
            S[f"view_detector_recall_conf{thr}"] = {b: {"robot_frames": int(x.robot_frames.sum()), "recall": round(float(x.found.sum() / max(1, x.robot_frames.sum())), 4)}
                                                    for b, x in g.groupby("band")}
            S[f"view_detector_recall_conf{thr}_by_match_600px_up"] = {
                mm: round(float(x.found.sum() / max(1, x.robot_frames.sum())), 4) for mm, x in g[g.band != "150-600 px"].groupby("match")}
            x = D[(D.threshold == thr) & (D.band == "detections")]
            S[f"view_detections_conf{thr}"] = {"n": int(x.robot_frames.sum()), "on_no_robot": int(x.found.sum()),
                                              "on_no_robot_share": round(float(x.found.sum() / max(1, x.robot_frames.sum())), 4)}
    if len(C):
        C["band"] = pd.cut(C.dist_m, [0, 3, 5, 8, 30], labels=["under 10 ft", "10-16 ft", "16-26 ft", "over 26 ft"]).astype(str)
        rows = []
        for keys in (["match", "view"], ["band"], ["match", "view", "band"]):
            for k, g in C.groupby(keys):
                k = k if isinstance(k, tuple) else (k,)
                e = g.err_m.to_numpy(); e = e[np.isfinite(e)]
                if len(e):
                    rows.append({**dict(zip(keys, k)), "robot_frames": len(e), "median_ft": round(float(np.median(e)) * L.FT, 2),
                                 "p90_ft": round(float(np.percentile(e, 90)) * L.FT, 2)})
        pd.DataFrame(rows).to_csv(tdir / "views_camera.csv", index=False)
        e = C.err_m.to_numpy(); e = e[np.isfinite(e)]
        S["view_camera_floor_error"] = {"robot_frames": int(len(e)), "median_ft": round(float(np.median(e)) * L.FT, 2), "p90_ft": round(float(np.percentile(e, 90)) * L.FT, 2),
                                        "by_distance": {b: {"median_ft": round(float(g.err_m.median()) * L.FT, 2), "p90_ft": round(float(g.err_m.quantile(0.9)) * L.FT, 2), "n": int(len(g))}
                                                        for b, g in C.groupby("band")}}
    if len(Z):
        Z.to_csv(tdir / "views_ceiling.csv", index=False)
        S["ceiling"] = {c: int(Z[c].sum()) for c in Z.columns if c not in ("match", "slot")}
        S["ceiling_by_match"] = {mm: {c: int(g[c].sum()) for c in ("robot_frames", "hidden_in_field_picture", "hidden_but_600px_in_a_view", "shown_from_view", "hidden_and_600px_in_view_and_shown_v", "hidden_and_600px_in_view_and_not_seen")}
                                 for mm, g in Z.groupby("match")}
    (tdir / "views_summary.json").write_text(json.dumps(S, indent=1, default=str))
    print(json.dumps({k: v for k, v in S.items() if k != "per_match"}, indent=1, default=str))


if __name__ == "__main__":
    main()
