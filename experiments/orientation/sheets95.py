"""sheets95.py <out dir> <pages prefix> <per page> <seed> <teams.txt or -> <crops dir>...: blind sheets for reading the intake side. One row per team, up to 6 pictures from different sides and matches, the four chassis sides numbered
in an order drawn by lot for every picture (key.json, not looked at before the answers are written)"""
import cv2; from hl95 import *
out, pre, per, seed, tf = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]; dirs = [Path(d) for d in sys.argv[6:]]; out.mkdir(parents=True, exist_ok=True); rng = np.random.default_rng(seed); want = None if tf == "-" else open(tf).read().split(); C = {}
for d in dirs:
    for p in sorted(d.glob("*_crops.pkl")):
        m = p.name[:-len("_crops.pkl")]
        if not H.looks_path(m).exists() or not (cfg.out_dir(m) / "tracks.csv").exists(): continue
        T, info = match(m); c = json.loads((cfg.out_dir(m) / "calibration.json").read_text())["camera"]; g = T[(T.cam == 0) & (T.slot >= 0) & (T.sc >= .8) & (T.q >= .75) & (np.abs(H.wrap90(T.a90 - T.sa)) < 8)].copy()
        XY = T[T.cam == 0].groupby("frame")[["x", "y"]].apply(lambda v: v.to_numpy()); near = [np.sort(np.hypot(*(XY[f] - [x, y]).T))[1:2] for f, x, y in zip(g.frame, g.x, g.y)]; g["alone"] = [len(v) == 0 or v[0] > 1.4 for v in near]; g = g[g.alone]; g["file"] = str(p); g["i"] = g.index
        for t, h in g.groupby("team"):
            if want is None or t in want: C.setdefault(t, []).append(h)
teams = sorted(C, key=lambda t: int(t) if t.isdigit() else 0) if want is None else [t for t in want if t in C]; key, rows, cache = {}, [], {}
def pics(m, f):
    if f not in cache:
        if len(cache) > 6: cache.clear()
        T, X, info = H.load_crops(m, Path(f).parent, 6); cache[f] = (T, X, H.Cam(json.loads((cfg.out_dir(m) / "calibration.json").read_text())["camera"]))
    return cache[f]
order = list(teams); rng.shuffle(order); jobs = []
for t in order:
    D = pd.concat(C[t]); D["near"] = ((H.wrap180(D.az + 180 - (D.sa + 90 * D.sq)) + 45) // 90 % 4).astype(int); D["s"] = np.minimum(D.ppm, 140) / 140 + .5 * D.q + .3 * rng.random(len(D)); pick = []
    for rnd in range(3):
        for nq in range(4):      # every side towards the camera once, other matches first
            h = D[D.near == nq]
            for r in pick: h = h[(h.m != r.m) | ((h.frame - r.frame).abs() > 90)]
            used = {r.m for r in pick}; h2 = h[~h.m.isin(used)]; h = h2 if len(h2) else h
            if len(h) and len(pick) < 6: pick.append(h.sort_values("s").iloc[-1])
    jobs.append((t, pick))
n = 0
for t, pick in jobs:
    row = []
    for j, r in enumerate(pick):
        T, X, cam = pics(r.m, r.file); q = T.iloc[int(r.i)]; assert q.frame == r.frame and abs(q.x - r.x) < .01; S = 3; im = cv2.resize(X[int(r.i)], None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC); k = q.ppm / H.PX_PER_M; rot = int(rng.integers(0, 4)); mid = np.array([q.x, q.y, .16])
        for v in range(4):
            th = np.radians(r.sa + 90 * v); p = cam.project((mid + [.70 * np.cos(th), .70 * np.sin(th), 0])[None])[0]; p = ((p - [q.bu, q.bv]) / k + [H.TILE_CX, H.TILE_CY]) * S; c = tuple(int(x) for x in np.round(p)); cv2.circle(im, c, 11, (0, 255, 255), -1, cv2.LINE_AA); cv2.putText(im, str((v + rot) % 4), (c[0] - 6, c[1] + 6), 0, .55, (0, 0, 0), 2, cv2.LINE_AA)
        row.append(im); key[f"{pre}{n:03d}{'abcdef'[j]}"] = dict(team=t, m=r.m, frame=int(r.frame), slot=int(r.slot), rot=rot, sq=int(r.sq), sf=float(r.sf), sa=float(r.sa), near=int(r.near))
    while len(row) < 6: row.append(np.zeros((H.TILE_H * 3, H.TILE_W * 3, 3), np.uint8))
    row = np.hstack(row); cv2.rectangle(row, (0, 0), (52, 24), (0, 0, 0), -1); cv2.putText(row, f"{n:03d}", (3, 19), 0, .65, (255, 255, 255), 2); rows.append(row); n += 1
for p in range(0, len(rows), per): cv2.imwrite(str(out / f"{pre}{p // per:02d}.jpg"), np.vstack(rows[p:p + per]), [cv2.IMWRITE_JPEG_QUALITY, 86])
json.dump(key, open(out / f"{pre}_key.json", "w")); print(len(rows), "teams", len(key), "pictures")
