"""blind95.py <out dir> <seed> <crops folder> <settled fronts file>: the fresh test. Four groups by lot: A settled teams score >= .94 (120), B settled .90-.94 (60), C other teams >= .94 (90), D other teams .90-.94 (30); evenly over robots, moments by lot, field camera, sides numbered by lot"""
import sys, cv2; from hl95 import *
out, seed, crops, SET = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]), json.load(open(sys.argv[4]))["teams"]; out.mkdir(parents=True, exist_ok=True); rng = np.random.default_rng(seed); C = []
for p in sorted(crops.glob("*_crops.pkl")):
    m = p.name[:-10]; D = pd.read_csv(cfg.out_dir(m) / "headings.csv"); te = {s: v["team"] for s, v in json.loads((cfg.out_dir(m) / "headings.json").read_text())["robots"].items()}; z = np.load(H.looks_path(m)); L = pd.DataFrame(dict(frame=z["frame"].astype(int), cam=z["cam"].astype(int), s=np.load(H.looks_path(m).with_name("slots.npy")).astype(int))); L["i"] = np.arange(len(L)); L = L[(L.cam == 0) & (L.s >= 0)]; L["slot"] = [H.SLOTS[k] for k in L.s]; D["m"] = m; D["team"] = D.slot.map(te); D = D[(D.sure == 1) & (D.front_p >= .90)].merge(L[["frame", "slot", "i"]], on=["frame", "slot"]).drop_duplicates(["frame", "slot"]); C.append(D)
A = pd.concat(C, ignore_index=True); A["set"] = A.team.isin(SET); A["hi"] = A.front_p >= .94; pick = []; info = {}
for g_, (S, hi, N) in dict(A=(True, True, 120), B=(True, False, 60), C=(False, True, 90), D=(False, False, 30)).items():
    D = A[(A.set == S) & (A.hi == hi)]; g = {k: v.sample(frac=1, random_state=int(rng.integers(1 << 30))) for k, v in D.groupby(["m", "slot"])}; ks = [tuple(k) for k in g]; ks = [ks[i] for i in rng.permutation(len(ks))]; n = r = 0
    while n < N and r < 400:
        for k in ks:
            if len(g[k]) > r and n < N: q = g[k].iloc[r].copy(); q["g"] = g_; pick.append(q); n += 1
        r += 1
    info[g_] = dict(pictures=n, robots=len(ks), teams=int(D.team.nunique()), rows=len(D))
P = pd.DataFrame(pick).reset_index(drop=True); J = [None] * len(P); key = {}
for m, h in P.groupby("m"):
    T, X, _ = H.load_crops(m, crops, 6); cam = H.Cam(json.loads((cfg.out_dir(m) / "calibration.json").read_text())["camera"])
    for n, q in h.iterrows():
        c = T.iloc[int(q.i)]; assert int(c.frame) == int(q.frame); S = 3; im = cv2.resize(X[int(q.i)], None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC); k = c.ppm / H.PX_PER_M; rot = int(rng.integers(0, 4))
        for v in range(4):
            th = np.radians(q.angle + 90 * v); p = cam.project(np.array([[c.x + .7 * np.cos(th), c.y + .7 * np.sin(th), .16]]))[0]; p = ((p - [c.bu, c.bv]) / k + [H.TILE_CX, H.TILE_CY]) * S; o = tuple(int(x) for x in np.round(p)); cv2.circle(im, o, 11, (0, 255, 255), -1, cv2.LINE_AA); cv2.putText(im, str((v + rot) % 4), (o[0] - 6, o[1] + 6), 0, .55, (0, 0, 0), 2, cv2.LINE_AA)
        J[n] = im; key[n] = dict(m=m, team=q.team, slot=q.slot, frame=int(q.frame), front=int((q.quarter + rot) % 4), p=float(q.front_p), g=q.g)
o = rng.permutation(len(J)); L, K = [], {}
for n, i in enumerate(o): im = J[i]; cv2.rectangle(im, (0, 0), (54, 24), (0, 0, 0), -1); cv2.putText(im, f"{n:03d}", (4, 19), 0, .65, (255, 255, 255), 2); L.append(im); K[n] = key[int(i)]
while len(L) % 5: L.append(np.zeros_like(L[0]))
for p in range(0, len(L), 25): cv2.imwrite(str(out / f"b{p // 25}.jpg"), np.vstack([np.hstack(L[k:k + 5]) for k in range(p, min(len(L), p + 25), 5)]), [cv2.IMWRITE_JPEG_QUALITY, 87])
json.dump(K, open(out / "key.json", "w")); print(len(K), "pictures", json.dumps(info))
