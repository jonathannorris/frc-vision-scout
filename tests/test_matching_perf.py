"""Exactness tests for the matching and tracking speed-ups of 19 Dec 2026 (experiment 74, from an outside review).
Every kept change must give the same output as before, bit for bit: these tests compare against the code it replaced.
"""
from __future__ import annotations

import cv2
import numpy as np
import pandas as pd

import types

from frc_vision_scout import identity_endview as IE
from frc_vision_scout import identity_match as IM
from frc_vision_scout import video as V


# ---------------------------------------------------------------------------- video.iter_frames_selected
def test_iter_frames_selected_matches_iter_frames(tmp_path, monkeypatch):
    vp = tmp_path / "m.avi"
    w, h = 64, 48
    out = cv2.VideoWriter(str(vp), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (w, h))
    for i in range(25):
        out.write(np.full((h, w, 3), i * 10, dtype=np.uint8))
    out.release()
    from frc_vision_scout import layout
    monkeypatch.setattr(V, "video_path", lambda m: vp)
    monkeypatch.setattr(V, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(V, "match_spec", lambda m: layout.STANDARD)

    want = {0, 3, 7, 15, 22, 24}
    for start in (0, 3, 5):
        ref = [(i, fr) for i, fr in V.iter_frames("m", start=start, stop=25) if i in want]
        got = list(V.iter_frames_selected("m", want, start=start, stop=25))
        assert [i for i, _ in got] == [i for i, _ in ref]
        for (_, a), (_, b) in zip(got, ref):
            assert np.array_equal(a, b)


# ---------------------------------------------------------------------------- identity_endview.assign
def _assign_ref(sc, pose, tr):
    """identity_endview.assign before 19 Dec 2026 (one projection per crop)."""
    trf = {f: g for f, g in tr.groupby("frame")}
    slot, team, d1s, d2s, amb = [], [], [], [], []
    for r in sc.itertuples():
        g = trf.get(int(r.frame))
        p = pose.get(r.view, {})
        if g is None or not p.get("ok"):
            slot.append(""); team.append(-1); d1s.append(np.nan); d2s.append(np.nan); amb.append("no_pose")
            continue
        g = g[g.alliance == r.alliance]
        uv, front = IE.project(p, np.c_[g.x_m.to_numpy(), g.y_m.to_numpy(), np.full(len(g), 0.10)])
        x0v, y0v = IE.VIEWS[r.view][0], IE.VIEWS[r.view][1]
        dd = np.hypot(uv[:, 0] + x0v - r.bx, uv[:, 1] + y0v - r.by)
        dd[~front] = np.inf
        o = np.argsort(dd)
        dm, ds = dd[o[0]], (dd[o[1]] if len(o) > 1 else np.inf)
        w = r.x1 - r.x0
        ok = dm <= max(25, 0.6 * w) and ds >= 2 * dm + 15
        slot.append(g.slot.iloc[o[0]] if ok else "")
        team.append(int(g.team.iloc[o[0]]) if ok and pd.notna(g.team.iloc[o[0]]) else -1)
        d1s.append(dm); d2s.append(ds)
        amb.append("ok" if ok else ("far" if dm > max(25, 0.6 * w) else "ambiguous"))
    sc = sc.copy()
    sc["slot"], sc["slot_team"], sc["d1"], sc["d2"], sc["assign"] = slot, team, d1s, d2s, amb
    return sc


def test_endview_assign_matches_reference():
    pose = {
        "red": {"ok": True, "K": [[600.0, 0.0, 478.0], [0.0, 600.0, 270.0], [0.0, 0.0, 1.0]],
                "dist": [0.0, 0.0, 0.0, 0.0, 0.0], "rvec": [0.2, 0.1, 0.0], "tvec": [-6.0, -1.0, 10.0]},
        "blue": {"ok": True, "K": [[650.0, 0.0, 470.0], [0.0, 650.0, 260.0], [0.0, 0.0, 1.0]],
                 "dist": [0.0, 0.0, 0.0, 0.0, 0.0], "rvec": [0.1, -0.2, 0.05], "tvec": [-5.0, -2.0, 9.0]},
    }
    rng = np.random.default_rng(5)
    rows = []
    for f in range(100, 130):
        for s, al, t in (("R1", "red", 11), ("R2", "red", 12), ("R3", "red", None), ("B1", "blue", 21),
                         ("B2", "blue", 22), ("B3", "blue", 23)):
            x, y = rng.uniform(1, 15), rng.uniform(1, 7)
            if rng.random() < 0.1:
                x = y = np.nan
            rows.append(dict(frame=f, slot=s, alliance=al, team=t, x_m=x, y_m=y))
    tr = pd.DataFrame(rows)
    crops = []
    for _ in range(300):
        f = int(rng.integers(98, 132))
        v = "red" if rng.random() < 0.5 else "blue"
        al = "red" if rng.random() < 0.5 else "blue"
        g = tr[(tr.frame == f) & (tr.alliance == al) & tr.x_m.notna()]
        if len(g) and rng.random() < 0.7:
            q = g.iloc[int(rng.integers(len(g)))]
            uv, _ = IE.project(pose[v], np.array([[q.x_m, q.y_m, 0.10]]))
            bx, by = uv[0, 0] + IE.VIEWS[v][0] + rng.normal(0, 8), uv[0, 1] + IE.VIEWS[v][1] + rng.normal(0, 8)
        else:
            bx, by = rng.uniform(0, 1920), rng.uniform(540, 1080)
        w = rng.uniform(20, 90)
        crops.append(dict(frame=f, view=v, alliance=al, x0=bx - w / 2, y0=by - w / 2, x1=bx + w / 2, y1=by + w / 2,
                          bx=bx, by=by))
    sc = pd.DataFrame(crops)
    pose_off = {"red": pose["red"], "blue": {"ok": False}}
    for p in (pose, pose_off):
        got, ref = IE.assign(sc, p, tr), _assign_ref(sc, p, tr)
        assert list(got.columns) == list(ref.columns)
        assert got.to_csv(index=False) == ref.to_csv(index=False)
    assert (IE.assign(sc, pose, tr)["assign"] == "ok").any()


# ---------------------------------------------------------------------------- identity_match.pseudo_reads
def _pseudo_reads_ref(X, cache_rows, tau, det):
    """identity_match.pseudo_reads before 19 Dec 2026 (every frame of det grouped)."""
    C = X.C
    lab = {}
    for (al, ks), (ans, margin, kd, smg) in cache_rows.items():
        for s, k in kd.items():
            if k < 0 or ans.get(s) is None:
                continue
            key = (s, k)
            if smg[s] < tau:
                lab[key] = lab.get(key, set()) | {None}
            else:
                lab[key] = lab.get(key, set()) | {ans[s]}
    reads = []
    dfr = {f: g for f, g in det.groupby("frame")}
    for r in C[C.gate_pass & (C.stretch >= 0)].itertuples():
        v = lab.get((r.slot, int(r.stretch)))
        if not v or len(v) != 1 or None in v:
            continue
        t = next(iter(v))
        g = dfr.get(int(r.frame))
        if g is None:
            continue
        b = g[["x0", "y0", "x1", "y1"]].to_numpy(float)
        dd = np.abs(b - np.array([r.x0, r.y0, r.x1, r.y1])).sum(1)
        i = int(dd.argmin())
        if dd[i] > 2.0:
            continue
        al = "red" if r.slot[0] == "R" else "blue"
        reads.append({"frame": int(r.frame), "u": round(float(g.bx.iloc[i]), 1), "v": round(float(g.by.iloc[i]), 1),
                      "team": int(t), "margin": 99.0, "alliance": al, "det_conf": round(float(g.conf.iloc[i]), 3),
                      "box": [round(float(x), 1) for x in b[i]], "source": "matcher"})
    return reads


def test_pseudo_reads_matches_reference():
    rng = np.random.default_rng(11)
    slots = ["R1", "R2", "R3", "B1", "B2", "B3"]
    det_rows, crops = [], []
    for f in range(0, 600, 3):
        for s in slots:
            x0, y0 = rng.uniform(0, 1800), rng.uniform(0, 500)
            box = (x0, y0, x0 + rng.uniform(20, 90), y0 + rng.uniform(20, 90))
            det_rows.append(dict(frame=f, x0=box[0], y0=box[1], x1=box[2], y1=box[3], bx=(box[0] + box[2]) / 2,
                                 by=box[3], conf=rng.uniform(0.2, 1.0)))
            if f % 15 == 0:
                jit = rng.normal(0, 0.3, 4) if rng.random() < 0.8 else rng.normal(0, 5, 4)
                crops.append(dict(slot=s, frame=f, stretch=int(f // 150) if rng.random() < 0.9 else -1,
                                  gate_pass=bool(rng.random() < 0.8), x0=box[0] + jit[0], y0=box[1] + jit[1],
                                  x1=box[2] + jit[2], y1=box[3] + jit[3]))
    det = pd.DataFrame(det_rows)
    X = types.SimpleNamespace(C=pd.DataFrame(crops))
    cache = {}
    for al in ("red", "blue"):
        sl = [f"{al[0].upper()}{i}" for i in (1, 2, 3)]
        for k in range(4):
            for var in range(2):
                ks = (k, k if var else -1, k)
                ans = {s: (100 + j if rng.random() < 0.9 else None) for j, s in enumerate(sl)}
                cache[(al, ks + (var,))] = (ans, 0.0, dict(zip(sl, ks)), {s: rng.uniform(0, 0.3) for s in sl})
    for tau in (0.0, 0.1, 0.2):
        assert IM.pseudo_reads(X, cache, tau, det) == _pseudo_reads_ref(X, cache, tau, det)
    assert IM.pseudo_reads(X, cache, 0.0, det)
