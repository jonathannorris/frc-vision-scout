"""hl3: part 3 helpers around headings.py: looks of a match from stored pictures, each look's angle from all the OTHER looks around it (leave one out), links to robots"""
import json, os, pickle, sys; from pathlib import Path
import numpy as np, pandas as pd
from frc_vision_scout import headings as H, config as cfg
CLEAR = None
def match(m, crops=None, looks=None, step=6, fronts=False, anchors=None):
    """table of looks with: slot, team, own angle a90/a360/q/qf (this look alone), loo angle/certainty/quarter (all other looks of that robot), sm (all looks)"""
    z = np.load(looks or H.looks_path(m)); info = json.loads(str(z["meta"])); T = pd.DataFrame({k: z[k] for k in ("frame", "cam", "al", "x", "y", "az", "ppm", "conf")}); T["frame"] = T.frame.astype(int); T["cam"] = T.cam.astype(int); T["al"] = T.al.astype(int); P = (z["p"].astype(np.float32) / 255) ** 2; P /= np.maximum(P.sum(1, keepdims=True), 1e-9)
    rel, T["q"], z4, T["qf"] = H.summary(P); T["a90"], T["a360"] = (rel + T.az) % 90, H.wrap180(rel + 90 * z4 + T.az); od = cfg.out_dir(m); tr = pd.read_csv(od / "tracks.csv", usecols=["frame", "slot", "team", "alliance", "x_m", "y_m"]); s = H.link(T.frame.to_numpy(), T.al.to_numpy(), T.cam.to_numpy(), T[["x", "y"]].to_numpy(float), tr[tr.frame.isin(set(T.frame))]); T["slot"] = s
    a, b, st = info["start"], info["end"], info["step"]; f0 = a + (info.get("phase", 0) - a) % st; n = max(1, (b - 1 - f0) // st + 1); K = np.fft.rfft(H._kernel(st / 30)); nw = np.ones(len(P)); fr, cm, xy = T.frame.to_numpy(), T.cam.to_numpy(), T[["x", "y"]].to_numpy(float)
    for k in range(6):
        for c in range(3): i = np.where((s == k) & (cm == c))[0]; i = i[np.argsort(fr[i], kind="stable")]; nw[i] = H._news(fr[i], T.a90.to_numpy()[i], xy[i])
    nw = nw * CLEAR(T.qf.to_numpy()) if CLEAR else nw
    E = H._evidence(P, T.az.to_numpy(), st, nw)
    for (f_, s_, h_) in anchors or []:      # read off the picture: whole heading h_ of slot s_ at frame f_
        for i in np.where((fr == f_) & (s == s_) & (cm == 0))[0]: E[i] = np.where(np.abs(H.wrap180(np.arange(H.NB) * 3. - h_)) < 45, E[i], E[i].min() - 9)
    turn = lambda x: np.maximum(np.fft.irfft(np.fft.rfft(x) * K, H.NB), 1e-12)
    for c in ("la", "lc", "lq", "lf", "sa", "sc", "sq", "sf"): T[c] = np.nan
    te = tr.dropna(subset=["team"]).groupby("slot").team.agg(lambda t: str(int(float(t.mode().iloc[0])))); T["team"] = [te.get(H.SLOTS[i], "") if i >= 0 else "" for i in s]
    for k in range(6):
        i = np.where(s == k)[0]; i = i[(T.frame.to_numpy()[i] >= f0)]
        if len(i) < 3: continue
        t = (T.frame.to_numpy()[i] - f0) // st; G = np.zeros((n, H.NB)); np.add.at(G, t, E[i]); e = np.exp(G - G.max(1, keepdims=True)); F = np.zeros((n, H.NB)); B = np.zeros((n, H.NB)); a_ = np.full(H.NB, 1 / H.NB)
        for j in range(n): F[j] = turn(a_) if j else a_; a_ = F[j] * e[j]; a_ /= a_.sum()
        b_ = np.ones(H.NB) / H.NB
        for j in range(n - 1, -1, -1): B[j] = b_; b_ = turn(b_ * e[j]); b_ /= b_.sum()
        R = F[t] * B[t] * np.exp(G[t] - E[i] - (G[t] - E[i]).max(1, keepdims=True)); R /= R.sum(1, keepdims=True); x = H.summary(R); T.loc[i, ["la", "lc", "lq", "lf"]] = np.c_[x]
        R = F[t] * B[t] * e[t]; R /= R.sum(1, keepdims=True); x = H.summary(R); T.loc[i, ["sa", "sc", "sq", "sf"]] = np.c_[x]
    T["m"] = m; return T, info
