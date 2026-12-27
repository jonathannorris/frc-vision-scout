"""Exactness tests for the matching and tracking speed-ups of 19 Dec 2026 (experiment 74, from an outside review).
Every kept change must give the same output as before, bit for bit: these tests compare against the code it replaced.
"""
from __future__ import annotations

import contextlib
import os

import cv2
import numpy as np
import pandas as pd
import pytest

import types

from frc_vision_scout import identity_endview as IE
from frc_vision_scout import config as cfg
from frc_vision_scout import identity_match as IM
from frc_vision_scout import track as T
from frc_vision_scout import track_milp as TM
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


# ---------------------------------------------------------------------------- identity_match_model.one_match
def test_batch_tensor_matches_to_tensor():
    import torch

    from frc_vision_scout import identity_match_model as MM

    rng = np.random.default_rng(0)
    for size in (196, 224):
        for side in (100, 192, 196, 250):
            imgs = [rng.integers(0, 256, (side, side, 3), dtype=np.uint8) for _ in range(7)]
            a = torch.stack([MM.to_tensor(x, "dino", size) for x in imgs])
            b = torch.stack([MM.to_tensor(np.ascontiguousarray(x[:, ::-1]), "dino", size) for x in imgs])
            assert torch.equal(MM.batch_tensor(imgs, size), torch.cat([a, b]))


def _tiny_models(MM):
    import torch
    import torch.nn as nn

    class Tiny(nn.Module):
        def __init__(self, d):
            super().__init__()
            self.conv = nn.Conv2d(3, d, kernel_size=14, stride=14)

        def forward(self, x):
            return self.conv(x).mean((2, 3))

    torch.manual_seed(0)
    M = object.__new__(MM.Models)
    M.dev, M.size, M.thr = "cpu", 196, 0.5
    M.m, M.fz = Tiny(8).eval(), Tiny(6).eval()
    M.gate = types.SimpleNamespace(prob=lambda F_, G: 1 / (1 + np.exp(-(F_[:, 0] * 50 + G[:, 1]))))
    M.ckpt, M.tag, M.model_id = "ck", "tiny", "tiny_id"
    return M


def _one_match_inputs(tmp_path, n_frames=700, m0=30):
    rows = []
    rng = np.random.default_rng(3)
    for f in range(m0, m0 + n_frames):
        for j, s in enumerate(["R1", "R2", "R3", "B1", "B2", "B3"]):
            x0 = 100 + 280 * j + 20 * np.sin(f / 40 + j)
            y0 = 200 + 60 * np.cos(f / 50 + j)
            st = "detected" if (f + j) % 23 else "coasted"
            rows.append(dict(frame=f, slot=s, status=st, x0=x0, y0=y0, x1=x0 + 60 + j, y1=y0 + 55, x_m=1.0, y_m=1.0))
    tr = pd.DataFrame(rows)
    tp = tmp_path / "tracks.csv"
    tr.to_csv(tp, index=False)
    det = tr[["frame", "x0", "y0", "x1", "y1"]].copy()
    det["conf"] = rng.uniform(0.2, 1.0, len(det))
    det.loc[det.index % 7 == 0, ["x0", "x1"]] += 30   # some detections that are not a slot's box
    dp = tmp_path / "detections.csv"
    det.to_csv(dp, index=False)
    return tr, tp, dp, (m0, m0 + n_frames - 1)


def _frame(i):
    return np.random.default_rng(i).integers(0, 256, (540, 1920, 3), dtype=np.uint8)


def test_one_match_pipeline_equals_serial(tmp_path, monkeypatch):
    """crops.csv.gz, emb.npz and the gate equal the serial path's (every crop, emb() over all crops in row order,
    256 at a time) bit for bit, with a batch boundary inside a frame's crops."""
    from frc_vision_scout import identity_match_model as MM

    M = _tiny_models(MM)
    tr, tp, dp, ev = _one_match_inputs(tmp_path, n_frames=900)
    monkeypatch.setattr(V, "iter_frames_selected",
                        lambda m, frames, start=None, stop=None: ((i, _frame(i)) for i in range(start, stop)
                                                                 if i in frames))
    od = tmp_path / "od"
    T_ = MM.one_match(M, "mX", tp, dp, ev, str(od))
    C = pd.read_csv(od / "crops.csv.gz")
    e = np.load(od / "emb.npz")["e"]
    assert len(C) > 300 and C.frame.iloc[255] == C.frame.iloc[256]   # a frame's crops straddle two batches
    imgs = [MM.jpeg(MM.cut(_frame(int(r.frame))[:MM.FH], (r.x0, r.y0, r.x1, r.y1))[0]) for r in C.itertuples()]
    e_ref = M.emb(M.m, imgs, 196)
    fz_ref = M.emb(M.fz, imgs, 196)
    assert np.array_equal(e, e_ref.astype(np.float16))
    p_ref = M.gate.prob(fz_ref, MM.geo(C))
    assert np.array_equal(C.p_gate.to_numpy(), p_ref)
    det = tr[(tr.status == "detected") & tr.frame.between(*ev)]
    want = det[(det.frame - ev[0]) % 15 == 0]
    assert list(zip(C.slot, C.frame)) == list(zip(want.slot, want.frame))
    assert T_["n_q"] == len(C)


def test_one_match_reader_error_is_raised_and_writes_nothing(tmp_path, monkeypatch):
    from frc_vision_scout import identity_match_model as MM

    M = _tiny_models(MM)
    tr, tp, dp, ev = _one_match_inputs(tmp_path, n_frames=400)

    def broken(m, frames, start=None, stop=None):
        for k, i in enumerate(i for i in range(start, stop) if i in frames):
            if k == 9:
                raise OSError("decode failed")
            yield i, _frame(i)

    monkeypatch.setattr(V, "iter_frames_selected", broken)
    od = tmp_path / "od"
    try:
        MM.one_match(M, "mX", tp, dp, ev, str(od))
        raised = False
    except OSError:
        raised = True
    assert raised
    assert not (od / "crops.csv.gz").exists() and not (od / "emb.npz").exists()


def test_one_match_does_not_take_a_video_that_gives_out_for_whole(tmp_path, monkeypatch):
    """OpenCV ends a damaged video like a finished one; the pictures that did not come must not just be missing."""
    from frc_vision_scout import identity_match_model as MM

    M = _tiny_models(MM)
    tr, tp, dp, ev = _one_match_inputs(tmp_path, n_frames=400)
    monkeypatch.setattr(V, "iter_frames_selected",
                        lambda m, frames, start=None, stop=None: ((i, _frame(i)) for i in range(start, 200) if i in frames))
    od = tmp_path / "od"
    with pytest.raises(RuntimeError, match="the video gave out"):
        MM.one_match(M, "mX", tp, dp, ev, str(od))
    assert not (od / "crops.csv.gz").exists()
    with pytest.raises(RuntimeError, match="the video gave out"):
        MM.cut_match("mX", tp, dp, ev)


def test_one_match_gpu_error_stops_the_reader(tmp_path, monkeypatch):
    import threading

    from frc_vision_scout import identity_match_model as MM

    M = _tiny_models(MM)
    tr, tp, dp, ev = _one_match_inputs(tmp_path, n_frames=4500)   # 300 cropped frames
    seen = []

    def frames_(m, frames, start=None, stop=None):
        for i in range(start, stop):
            if i in frames:
                seen.append(i)
                yield i, np.full((540, 1920, 3), i % 251, np.uint8)

    def boom(model, x):
        raise RuntimeError("HIP error")

    monkeypatch.setattr(V, "iter_frames_selected", frames_)
    M.emb_batch = boom
    od = tmp_path / "od"
    try:
        MM.one_match(M, "mX", tp, dp, ev, str(od))
        raised = False
    except RuntimeError:
        raised = True
    assert raised
    assert not any(t.name.startswith("matcher-reader") for t in threading.enumerate())
    # the reader stops within the batches already in flight (about 45 frames each, queue of one) instead of
    # decoding all 300 cropped frames
    assert len(seen) < 150
    assert not (od / "crops.csv.gz").exists()


# ---------------------------------------------------------------------------- track.build_tracklets
def _build_tracklets_ref(d):
    """track.build_tracklets before 19 Dec 2026."""
    from scipy.optimize import linear_sum_assignment

    P = d[["bx", "by"]].to_numpy(float)
    W = d.w.to_numpy(float)
    C = d.conf.to_numpy(float)
    PR = d.p_red.to_numpy(float)
    by_frame = d.groupby("frame").indices
    frames = sorted(by_frame)
    tracks, active = [], []

    def pred(t, f):
        tr = tracks[t]
        ids = tr["dets"][-6:]
        fr = np.array(tr["frames"][-6:], float)
        p = P[ids]
        if len(ids) >= 3 and fr[-1] - fr[0] > 0:
            v = np.clip(np.polyfit(fr, p, 1)[0], -25, 25)
        else:
            v = np.zeros(2)
        return p[-1] + v * (f - fr[-1])

    def had(tr, f, det):
        k = f - tr["frames"][-1]
        p = P[tr["dets"][-1]]
        gate = 0.45 * W[tr["dets"][-1]] * (1 + 0.5 * (k - 1))
        return any(np.hypot(*(P[i] - p)) <= gate for i in det)

    for f in frames:
        det = by_frame[f]
        active = [t for t in active if f - tracks[t]["frames"][-1] <= T.MAX_SKIP]
        links = {}
        if active and len(det):
            nt, nd = len(active), len(det)
            cost = np.full((nt, nd), np.inf)
            for a, t in enumerate(active):
                tr = tracks[t]
                k = f - tr["frames"][-1]
                pp = pred(t, f)
                gate = 0.45 * W[tr["dets"][-1]] * (1 + 0.5 * (k - 1))
                pr_t = np.average(PR[tr["dets"]], weights=C[tr["dets"]])
                for b, i in enumerate(det):
                    dist = np.hypot(*(P[i] - pp))
                    if dist <= gate:
                        cost[a, b] = dist / gate + (0.5 if abs(PR[i] - pr_t) > 0.5 else 0.0)
            r, c = linear_sum_assignment(np.where(np.isfinite(cost), cost, 1e6))
            for a, b in zip(r, c):
                if not np.isfinite(cost[a, b]):
                    continue
                i = det[b]
                alt_d = [bb for bb in range(nd) if bb != b and np.isfinite(cost[a, bb])
                         and cost[a, bb] < cost[a, b] + 0.35 and C[det[bb]] >= 0.3 * C[i]]
                alt_t = [aa for aa in range(nt) if aa != a and np.isfinite(cost[aa, b])
                         and cost[aa, b] < cost[a, b] + 0.35]
                if alt_d or alt_t:
                    continue
                links[active[a]] = i
        used = set()
        for t, i in links.items():
            tracks[t]["dets"].append(i)
            tracks[t]["frames"].append(f)
            used.add(i)
        for i in det:
            if i not in used:
                tracks.append({"dets": [i], "frames": [f]})
                active.append(len(tracks) - 1)
        amb = [t for t in active if tracks[t]["frames"][-1] != f and had(tracks[t], f, det)]
        active = [t for t in active if t not in amb]
    return tracks


def test_build_tracklets_matches_reference():
    rng = np.random.default_rng(21)
    rows = []
    pos = rng.uniform([200, 300], [1700, 520], (6, 2))
    vel = rng.normal(0, 3, (6, 2))
    for f in range(400):
        pos += vel + rng.normal(0, 1.0, (6, 2))
        for j in range(6):
            if rng.random() < 0.12:
                continue
            for _ in range(1 + (rng.random() < 0.05)):   # sometimes a duplicate box
                rows.append(dict(frame=f, bx=pos[j, 0] + rng.normal(0, 2), by=pos[j, 1] + rng.normal(0, 2),
                                 w=rng.uniform(40, 80), conf=rng.uniform(0.1, 1.0),
                                 p_red=float(np.clip((j < 3) + rng.normal(0, 0.3), 0, 1))))
    d = pd.DataFrame(rows)
    got, ref = T.build_tracklets(d), _build_tracklets_ref(d)
    assert len(ref) > 6
    assert [(t["dets"], t["frames"]) for t in got] == [(t["dets"], t["frames"]) for t in ref]


# ---------------------------------------------------------------------------- track.smooth_slot
def _smooth_slot_ref(frames, meas, pseudo=None, stop_frame=None):
    n = len(frames)
    dt = 1.0 / cfg.FPS
    a = np.exp(-dt / T.VEL_TAU)
    Fm = np.array([[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, a, 0], [0, 0, 0, a]], float)
    a_s = np.exp(-dt / T.STOP_TAU)
    Fs = np.array([[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, a_s, 0], [0, 0, 0, a_s]], float)
    stop_k = n if stop_frame is None else int(np.searchsorted(frames, stop_frame))
    q = T.ACC_SIGMA ** 2
    Q1 = np.array([[dt ** 4 / 4, dt ** 3 / 2], [dt ** 3 / 2, dt ** 2]]) * q
    Q = np.zeros((4, 4))
    Q[np.ix_([0, 2], [0, 2])] = Q1
    Q[np.ix_([1, 3], [1, 3])] = Q1
    H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], float)
    pseudo = pseudo or {}
    first = min(meas)
    z0 = meas[first][0]
    x = np.array([z0[0], z0[1], 0, 0], float)
    P = np.diag([1.0, 1.0, 1.0, 1.0])
    xs_p, Ps_p, xs_f, Ps_f = [], [], [], []
    used = np.zeros(n, bool)
    for k, f in enumerate(frames):
        if k > 0:
            Fk = Fm if k < stop_k else Fs
            x = Fk @ x
            P = Fk @ P @ Fk.T + Q * ((1.0 if used[k - 1] else T.GAP_Q) if k < stop_k else T.STOP_Q)
        xs_p.append(x.copy()); Ps_p.append(P.copy())
        if f in meas:
            z, R = meas[f]
            y = z - H @ x
            Si = np.linalg.inv(H @ P @ H.T + R)
            m2 = float(y @ Si @ y)
            if m2 < 16.0 or k == 0 or P[0, 0] > 4.0:
                Kg = P @ H.T @ Si
                x = x + Kg @ y
                P = (np.eye(4) - Kg @ H) @ P
                used[k] = True
        if f in pseudo and not used[k]:
            z, R = pseudo[f]
            Kg = P @ H.T @ np.linalg.inv(H @ P @ H.T + R)
            x = x + Kg @ (z - H @ x)
            P = (np.eye(4) - Kg @ H) @ P
        xs_f.append(x.copy()); Ps_f.append(P.copy())
    xs = [None] * n
    xs[-1] = xs_f[-1]
    for k in range(n - 2, -1, -1):
        Pp = Ps_p[k + 1]
        Gk = Ps_f[k] @ (Fm if k + 1 < stop_k else Fs).T @ np.linalg.inv(Pp)
        xs[k] = xs_f[k] + Gk @ (xs[k + 1] - xs_p[k + 1])
    return np.array(xs), used


def test_smooth_slot_matches_reference():
    """Not bit for bit: the closed-form 2x2 inverse and the batched smoother gain round differently (about 1e-14 m
    on real matches, far below the 1 mm of tracks.csv); the gating decisions must be the same."""
    rng = np.random.default_rng(123)
    frames = np.arange(10, 410)
    meas = {}
    for f in frames:
        if rng.random() < 0.75:
            z = np.array([3.0 + 0.02 * f + rng.normal(0, 0.05), 4.0 + np.sin(f / 30.0) + rng.normal(0, 0.05)])
            R = np.array([[0.05, 0.01], [0.01, 0.08]])
            meas[int(f)] = (z, R)
    meas[100] = (np.array([15.0, 0.0]), np.eye(2) * 0.02)  # outlier rejected
    pseudo = {int(f): (np.array([5.0, 4.5]), np.eye(2) * 0.0225) for f in range(150, 165)}
    xs_ref, used_ref = _smooth_slot_ref(frames, meas, pseudo, stop_frame=350)
    xs_got, used_got = T.smooth_slot(frames, meas, pseudo, stop_frame=350)
    assert np.array_equal(used_got, used_ref)
    assert np.allclose(xs_got, xs_ref, atol=1e-11, rtol=1e-11)




# ---------------------------------------------------------------------------- track_milp.candidate_links
def _candidate_links_ref(T, d, keep_all=None):
    """track_milp.candidate_links before 19 Dec 2026 (one pair at a time)."""
    C = np.stack([np.stack([d.cxx, d.cxy], 1), np.stack([d.cxy, d.cyy], 1)], 1)
    f0, f1 = T.f0.to_numpy(), T.f1.to_numpy()
    x0, y0, x1, y1 = (T[c].to_numpy() for c in ("x0", "y0", "x1", "y1"))
    d0, d1, tid = T.d0.to_numpy(), T.d1.to_numpy(), T.tid.to_numpy()
    allopts = []
    order = np.argsort(f0)
    f0s = f0[order]
    for a in range(len(T)):
        lo = np.searchsorted(f0s, f1[a] + 1)
        hi = np.searchsorted(f0s, f1[a] + TM.MAXGAP_S * cfg.FPS, side="right")
        for b in order[lo:hi]:
            dt = (f0[b] - f1[a]) / cfg.FPS
            v = np.array([x0[b] - x1[a], y0[b] - y1[a]])
            dist = float(np.hypot(*v))
            sig = TM._sig_along(C, d1[a], d0[b], v)
            if dist - 3 * sig - TM.VMAX * dt - 0.3 > 0:
                continue
            cost = 0.6 * max(0.0, dist - 1.5 * dt) / (sig + 0.15) + 0.4 * dt + 0.3 * dist
            allopts.append((cost, int(tid[a]), int(tid[b])))
    keep = set()
    df = pd.DataFrame(allopts, columns=["c", "a", "b"])
    if len(df):
        keep |= set(df.sort_values("c").groupby("a").head(TM.K_LINKS).index)
        keep |= set(df.sort_values("c").groupby("b").head(TM.K_LINKS).index)
        if keep_all:
            keep |= set(df.index[df.a.isin(keep_all) | df.b.isin(keep_all)])
    return [(int(r.a), int(r.b), float(r.c)) for r in df.loc[sorted(keep)].itertuples()]


@contextlib.contextmanager
def _native(value):
    was = os.environ.get("FRC_NATIVE")
    os.environ["FRC_NATIVE"] = value
    try:
        yield
    finally:
        os.environ.pop("FRC_NATIVE") if was is None else os.environ.__setitem__("FRC_NATIVE", was)


def test_candidate_links_matches_reference_bit_for_bit():
    rng = np.random.default_rng(5)
    nd, nt = 400, 260
    d = pd.DataFrame({"cxx": rng.uniform(0.001, 0.2, nd), "cyy": rng.uniform(0.001, 0.2, nd)})
    d["cxy"] = rng.uniform(-0.9, 0.9, nd) * np.sqrt(d.cxx * d.cyy)
    f0 = np.sort(rng.integers(0, 4000, nt))
    T = pd.DataFrame({"tid": np.arange(nt), "f0": f0, "f1": f0 + rng.integers(0, 400, nt),
                      "x0": rng.uniform(0, 16, nt), "y0": rng.uniform(0, 8, nt),
                      "d0": rng.integers(0, nd, nt), "d1": rng.integers(0, nd, nt)})
    T["x1"] = T.x0 + rng.normal(0, 2, nt)
    T["y1"] = T.y0 + rng.normal(0, 1, nt)
    T.loc[5, ["x1", "y1"]] = T.loc[9, ["x0", "y0"]].to_numpy()   # a zero-length link (the 0.2 m spread case)
    T = T.sample(frac=1, random_state=1).reset_index(drop=True)   # not in start order
    for keep_all in (None, set(range(0, nt, 9))):
        ref = _candidate_links_ref(T, d, keep_all)
        assert len(ref) > 100
        with _native("off"):
            assert TM.candidate_links(T, d, keep_all) == ref   # same links, same order, same cost bits
        with _native("blood"):                                 # its sums run in another order: the last bits of a cost may differ
            got = TM.candidate_links(T, d, keep_all)
        assert [x[:2] for x in got] == [x[:2] for x in ref]
        assert np.allclose([x[2] for x in got], [x[2] for x in ref], atol=1e-12, rtol=1e-12)
    assert TM.candidate_links(T.iloc[:1], d) == _candidate_links_ref(T.iloc[:1], d) == []


# ---------------------------------------------------------------------------- round 2 (experiment 79, 20 Dec 2026)
# From the outside review's round 2 tests: matcher_reads' frame filter, the shared frozen DINOv2 prefix, the one decode
# for main-view crops and end views. The solver's tests are in test_milp_fast.py.
def test_matcher_reads_matches_reference():
    from frc_vision_scout import identity_combine as IC

    rng = np.random.default_rng(31)
    slots = ["R1", "R2", "R3", "B1", "B2", "B3"]
    det_rows, crops, dec_rows = [], [], []
    for f in range(0, 600, 3):
        for s in slots:
            x0, y0 = rng.uniform(0, 1800), rng.uniform(0, 500)
            box = (x0, y0, x0 + rng.uniform(20, 90), y0 + rng.uniform(20, 90))
            det_rows.append(dict(frame=f, x0=box[0], y0=box[1], x1=box[2], y1=box[3], bx=(box[0] + box[2]) / 2,
                                 by=box[3], conf=rng.uniform(0.2, 1.0)))
            if f % 15 == 0:
                jit = rng.normal(0, 0.3, 4) if rng.random() < 0.8 else rng.normal(0, 5, 4)
                st = int(f // 150) if rng.random() < 0.9 else -1
                crops.append(dict(slot=s, frame=f, stretch=st, gate_pass=bool(rng.random() < 0.8),
                                  x0=box[0] + jit[0], y0=box[1] + jit[1], x1=box[2] + jit[2], y1=box[3] + jit[3]))
                if st >= 0:
                    dec_rows.append(dict(slot=s, frame=f, stretch=st, team=100 + slots.index(s),
                                         smargin=float(rng.uniform(0.26, 0.6))))
    det = pd.DataFrame(det_rows)
    C = pd.DataFrame(crops)
    D = pd.DataFrame(dec_rows)
    labels = IC.piece_labels(D, tau=0.25)

    # Reference implementation (pre-filter)
    lo = {(str(s), int(k)): float(v)
          for (s, k), v in D[(D.stretch >= 0) & D.team.notna()].groupby(["slot", "stretch"]).smargin.min().items()}
    dfr = {f: g for f, g in det.groupby("frame")}
    ref = []
    for r in C[C.gate_pass & (C.stretch >= 0)].itertuples():
        key = (str(r.slot), int(r.stretch))
        t = labels.get(key)
        if t is None:
            continue
        g = dfr.get(int(r.frame))
        if g is None:
            continue
        b = g[["x0", "y0", "x1", "y1"]].to_numpy(float)
        dd = np.abs(b - np.array([r.x0, r.y0, r.x1, r.y1])).sum(1)
        i = int(dd.argmin())
        if dd[i] > 2.0:
            continue
        al = "red" if r.slot[0] == "R" else "blue"
        ref.append({"frame": int(r.frame), "u": round(float(g.bx.iloc[i]), 1), "v": round(float(g.by.iloc[i]), 1),
                    "team": int(t), "margin": 99.0, "alliance": al, "det_conf": round(float(g.conf.iloc[i]), 3),
                    "box": [round(float(x), 1) for x in b[i]], "source": "matcher",
                    IC.PIECE_KEY: f"{key[0]}|{key[1]}", "piece_min_margin": round(lo.get(key, float("nan")), 4)})
    got = IC.matcher_reads(C, labels, det, D)
    assert len(got) > 20
    assert got == ref


def test_shared_prefix_matches_separate_bit_for_bit():
    import copy
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    from frc_vision_scout import identity_match_model as MM

    class FakeBlock(nn.Module):
        def __init__(self, d):
            super().__init__()
            self.lin = nn.Linear(d, d)

        def forward(self, x):
            return x + torch.relu(self.lin(x))

    class FakeDino(nn.Module):
        def __init__(self, d=16, n_blocks=6):
            super().__init__()
            self.embeddings = nn.Conv2d(3, d, kernel_size=14, stride=14)
            self.encoder = types.SimpleNamespace(layer=nn.ModuleList([FakeBlock(d) for _ in range(n_blocks)]))
            self.layernorm = nn.LayerNorm(d)

        def forward(self, pixel_values):
            h = self.embeddings(pixel_values).flatten(2).transpose(1, 2)
            for blk in self.encoder.layer:
                h = blk(h)
            return types.SimpleNamespace(last_hidden_state=self.layernorm(h))

    class FakeBackbone(nn.Module):
        def __init__(self, dino):
            super().__init__()
            self.m = dino
            self.nreg = 0

        def forward(self, x):
            h = self.m(pixel_values=x).last_hidden_state
            return torch.cat([h[:, 0], h[:, 1:].mean(1)], 1)

    class FakeEmbedder(nn.Module):
        def __init__(self, dino, head=True):
            super().__init__()
            self.backbone = FakeBackbone(dino)
            self.head = nn.Linear(32, 8) if head else None

        def forward(self, x):
            f = self.backbone(x)
            if self.head is not None:
                f = self.head(f)
            return F.normalize(f.float(), dim=1)

    # Patch embeddings to return (B, N, D) as DINOv2 does
    class PatchEmb(nn.Module):
        def __init__(self, d):
            super().__init__()
            self.conv = nn.Conv2d(3, d, kernel_size=14, stride=14)

        def forward(self, x):
            return self.conv(x).flatten(2).transpose(1, 2)

    torch.manual_seed(7)
    d_fz = FakeDino(16, 6)
    d_fz.embeddings = PatchEmb(16)
    d_fz.forward = lambda pixel_values: types.SimpleNamespace(
        last_hidden_state=d_fz.layernorm(
            torch.nn.Sequential(*d_fz.encoder.layer)(d_fz.embeddings(pixel_values))))
    d_m = copy.deepcopy(d_fz)
    d_m.forward = lambda pixel_values: types.SimpleNamespace(
        last_hidden_state=d_m.layernorm(
            torch.nn.Sequential(*d_m.encoder.layer)(d_m.embeddings(pixel_values))))
    # Fine-tune blocks 3..5 only (blocks 0..2 stay bitwise identical)
    with torch.no_grad():
        for b in d_m.encoder.layer[3:]:
            b.lin.weight.add_(0.25)

    M = object.__new__(MM.Models)
    M.dev, M.size = "cpu", 196
    M.m = FakeEmbedder(d_m, head=True).eval()
    M.fz = FakeEmbedder(d_fz, head=False).eval()
    M.shared_blocks = M._detect_shared_blocks()
    assert M.shared_blocks == 3

    x = torch.randn(8, 3, 196, 196)
    e_ref = M.emb_batch(M.m, x)
    f_ref = M.emb_batch(M.fz, x)
    e_got, f_got = M.emb_both_batch(x, x)
    assert torch.equal(e_got, e_ref)
    assert torch.equal(f_got, f_ref)

    # If embeddings differ, shared_blocks must drop to 0
    with torch.no_grad():
        d_m.embeddings.conv.weight.add_(1e-5)
    assert M._detect_shared_blocks() == 0



def test_endview_shared_decode_matches_separate(tmp_path, monkeypatch):
    from frc_vision_scout import identity as I

    rng = np.random.default_rng(19)
    frames_map = {i: rng.integers(0, 256, (1080, 1920, 3), dtype=np.uint8) for i in range(100, 141)}

    def fake_iter(m, frames, start=None, stop=None):
        for i in range(start, stop):
            if i in frames:
                yield i, frames_map[i]

    class FakeDet:
        def _detect_batch_fast(self, buf_f):
            # one synthetic detection in red view and one in blue view per frame
            return [np.array([[100.0, 80.0, 200.0, 180.0, 0.9, 0.0, 150.0, 160.0],
                              [1200.0, 90.0, 1320.0, 200.0, 0.85, 1.0, 1260.0, 180.0]], dtype=np.float32)
                    for _ in buf_f]

    monkeypatch.setattr(V, "iter_frames_selected", fake_iter)
    monkeypatch.setattr(IE, "detector", lambda: FakeDet())
    from frc_vision_scout import field_landmarks as FL

    monkeypatch.setattr(FL, "detect_tags", lambda arr, scales=(2, 3): {})

    d_main_ref = pd.DataFrame([
        dict(frame=100, x0=50.0, y0=100.0, x1=130.0, y1=190.0, bx=90.0, by=180.0, alliance="red", conf=0.9),
        dict(frame=120, x0=300.0, y0=120.0, x1=390.0, y1=210.0, bx=345.0, by=200.0, alliance="blue", conf=0.8),
        dict(frame=140, x0=700.0, y0=150.0, x1=780.0, y1=230.0, bx=740.0, by=220.0, alliance="red", conf=0.85),
    ])
    d_main_got = d_main_ref.copy()

    # Separate (old) path
    main_crops_ref = I.cut_crops("mX", d_main_ref)
    d_ev_ref, crops_ev_ref, pose_ref, _ = IE.detect_and_pose("mX", 100, 140)

    # Combined single-decode path
    d_ev_got, crops_ev_got, pose_got, _, main_crops_got = IE.detect_and_pose("mX", 100, 140, main_d=d_main_got)

    assert d_main_got.to_csv(index=False) == d_main_ref.to_csv(index=False)
    assert len(main_crops_got) == len(main_crops_ref)
    for a, b in zip(main_crops_got, main_crops_ref):
        assert np.array_equal(a, b)
    assert d_ev_got.to_csv(index=False) == d_ev_ref.to_csv(index=False)
    assert len(crops_ev_got) == len(crops_ev_ref)
    for a, b in zip(crops_ev_got, crops_ev_ref):
        assert np.array_equal(a, b)
    assert pose_got == pose_ref

