"""labels95.py: training labels, with the pictures kept as JPEG in one file per match and kind (jpg bytes + offsets), for the rented machine
labels95.py <out dir> <hold: comma events or -> [looks root]: training arrays. Real looks: angle and quarter from the other looks of the robot (leave one out, my blind readings as anchors); simulated: truth.
per match and camera kind: pictures <m>_<k>.npy (uint8), labels <m>_<k>.npz (rel, dep, lppm, wa, wq, team, sim, sw)"""
import cv2, sys, os; from hl95 import *; from net95 import decode
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); hold = set(sys.argv[2].split(",")); AN = json.load(open(os.environ.get("ANCH", "r3/anchors.json"))); O = []
for p in sorted(Path("simcrops").glob("*.pkl")) if len(sys.argv) < 4 else []:
    m = p.stem
    if (out / f"{m}_field.npz").exists() and ((out / f"{m}_view.npz").exists() or "cmptx" in m or "dal" in m): continue
    d = pickle.load(open(p, "rb")); T = d["table"]
    for k in ("field", "view"):
        g = ((T.cam == "field") == (k == "field")) & (T.ti >= 0) & (T.px >= (350 if k == "field" else 300)) & (T.hid < .5) & (T.iou > .4); i = np.where(g)[0]
        if not len(i): print(m, k, 'none', flush=True); continue
        t = T.iloc[i]
        J = [d["jpg"][j] for j in i]; np.savez(out / f"{m}_{k}.npz", jpg=np.frombuffer(b"".join(J), np.uint8), off=np.cumsum([0] + [len(j) for j in J]), rel=(t.t_yaw - t.az).to_numpy(np.float32), dep=t.dep.to_numpy(np.float32), lppm=np.log(t.ppm / 100).to_numpy(np.float32), wa=np.ones(len(i), np.float32), wq=np.ones(len(i), np.float32), team=np.array([f"{m}{q}" for q in t.ti]), sw=np.ones(len(i), np.float32)); print(m, k, len(i), flush=True)
def raw(p):
    d = pickle.load(open(p, "rb")); T, info = pd.DataFrame(d["table"]), d["info"]; g = np.where(((T.frame - info.get("phase", 0)) % 6 == 0).to_numpy())[0]; return T.iloc[g].reset_index(drop=True), [d["jpg"][i] for i in g]
import os
CROPS = Path(os.environ.get("CROPS", "crops3")); LIST = os.environ.get("ONLY", "").split()
for p in sorted(CROPS.glob("*_crops.pkl")):
    m = p.name[:-10]
    if LIST and m not in LIST: continue
    if m.split("_")[0] in hold or (out / f"{m}_view.npz").exists(): continue
    looks = Path(sys.argv[3]) / m / "headings/looks.npz" if len(sys.argv) > 3 else None; an = [a for a in AN["anchors"] if a["m"] == m]; T, info = match(m, looks=looks, anchors=[(a["frame"], a["slot"], a["head"]) for a in an]); C, X = raw(p)
    assert len(C) == len(T) and (C.frame.to_numpy() == T.frame.to_numpy()).all(), m
    ra = T.groupby(["slot", "cam"]); mv = np.ones(len(T))
    for (s, c), i in ra.indices.items():
        if s >= 0: j = i[np.argsort(T.frame.to_numpy()[i], kind="stable")]; mv[j] = np.maximum(H._news(T.frame.to_numpy()[j], T.a90.to_numpy()[j], T[["x", "y"]].to_numpy(float)[j]), .12)
    sup = np.zeros(len(T))
    for k in range(6):
        i = np.where(T.slot == k)[0]
        if len(i) > 2: t = T.iloc[i]; sup[i] = H.support(t.frame.to_numpy(), t.cam.to_numpy(), t[["x", "y"]].to_numpy(float), t.a90.to_numpy(), t.a360.to_numpy(), t.qf.to_numpy(), (t.sa + 90 * t.sq).to_numpy(), 6, 30.)
    wa = ((T.slot >= 0) & (T.lc >= .55)).to_numpy(float); wq = ((T.slot >= 0) & (T.lc >= .55) & (T.lf >= .95)).to_numpy(float) * (sup >= float(os.environ.get('SUP', 0))); bad = T.team.isin(AN["bad"]).to_numpy(); near = np.zeros(len(T), bool)
    for a in an: near |= (T.slot == a["slot"]).to_numpy() & (np.abs(T.frame - a["frame"]) <= 90).to_numpy()
    wq[bad & ~near] = 0; rel = (T.la + 90 * T.lq - T.az).to_numpy(float); hit = np.zeros(len(T), bool)
    for a in an: hit |= ((T.slot == a["slot"]) & (T.frame == a["frame"]) & (T.cam == 0)).to_numpy()
    mv[hit] = 3; dep = C.dep.to_numpy(float) if "dep" in C else None
    for k in ("field", "view"):
        i = np.where(((T.cam == 0) == (k == "field")) & (wa > 0) & np.isfinite(rel) & (T.conf > .4))[0]
        if not len(i): O.append((m, k, 0, 0.)); continue
        J = [X[j] for j in i]; np.savez(out / f"{m}_{k}.npz", jpg=np.frombuffer(b"".join(J), np.uint8), off=np.cumsum([0] + [len(j) for j in J]), rel=H.wrap180(rel[i]).astype(np.float32), dep=dep[i].astype(np.float32), lppm=np.log(T.ppm.to_numpy()[i] / 100).astype(np.float32), wa=wa[i].astype(np.float32), wq=wq[i].astype(np.float32), team=T.team.to_numpy(str)[i], sw=mv[i].astype(np.float32)); O.append((m, k, len(i), wq[i].mean()))
    print(m, O[-2][2:], O[-1][2:], "anchors", len(an), flush=True)
print("SET DONE")
