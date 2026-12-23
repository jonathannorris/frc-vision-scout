"""blind_teams95.py <round 1|2|3> <page letter> [teams.txt]: pages of the second fresh test (rule of 22 Dec 2026 in PROGRESS.md).
The whole draw is fixed by one seed: teams by lot (Ontario all that are not listed, Houston 125), for each team its moments at 0.94 or more in an order by lot, a different match each time where there is one and never within 10 s of an
earlier one. Round r shows moments 2r-1 and 2r of every team (round 1) or of the teams in teams.txt (later rounds). Round 1 also has a tenth more moments at 0.80-0.94, for checking the readers only. Prints counts, never which side."""
import sys, cv2; from hl95 import *
rd, let = int(sys.argv[1]), sys.argv[2]; only = set(open(sys.argv[3]).read().split()) if len(sys.argv) > 3 else None; SEED = 20261223; out = Path("r7/blind"); out.mkdir(parents=True, exist_ok=True); LISTED = set(json.load(open("models/team_fronts_r102-2.json"))["teams"]) | set(open("r7/not_steady.txt").read().split()); HALF = {m: h for h, ms in json.load(open("pick7.json")).items() for m in ms}; C = []
for p in sorted(Path("crops7").glob("*_crops.pkl")):
    m = p.name[:-10]; D = pd.read_csv(cfg.out_dir(m) / "headings.csv"); te = {s: v["team"] for s, v in json.loads((cfg.out_dir(m) / "headings.json").read_text())["robots"].items()}; z = np.load(H.looks_path(m)); L = pd.DataFrame(dict(frame=z["frame"].astype(int), cam=z["cam"].astype(int), s=np.load(H.looks_path(m).with_name("slots.npy")).astype(int))); L["i"] = np.arange(len(L)); L = L[(L.cam == 0) & (L.s >= 0)]; L["slot"] = [H.SLOTS[k] for k in L.s]; D["team"] = D.slot.map(te); D["m"] = m; D["half"] = HALF[m]; C.append(D[(D.sure == 1) & (D.front_p >= .8) & (D.team != "")].merge(L[["frame", "slot", "i"]], on=["frame", "slot"]).drop_duplicates(["frame", "slot"]))
A = pd.concat(C, ignore_index=True); A = A[~A.team.isin(LISTED)]; hi = A[A.front_p >= .94]; pick = []
def order(g, rng, n):      # moments of one team in drawing order
    g = g.iloc[rng.permutation(len(g))]; got = []
    while len(got) < n:
        u = {m: sum(x.m == m for x in got) for m in g.m.unique()}; ok = [r for r in g.itertuples() if all(x.m != r.m or abs(x.frame - r.frame) > 300 for x in got)]
        if not ok: break
        lo = min(u[r.m] for r in ok); got.append(next(r for r in ok if u[r.m] == lo))
    return got
DR = {}
for h, k in (("Ontario", 1), ("Houston", 2)):
    rng = np.random.default_rng([SEED, k]); T = sorted(hi[hi.half == h].team.unique()); T = [T[i] for i in rng.permutation(len(T))]; T = T if h == "Ontario" else T[:125]; DR[h] = T
    for t in T:
        r = order(hi[(hi.half == h) & (hi.team == t)], np.random.default_rng([SEED, k, int(t)]), 6)
        if only is None or f"{h}:{t}" in only: pick += [(x, h, "main", j) for j, x in enumerate(r) if 2 * (rd - 1) <= j < 2 * rd]
if rd == 1:
    lo = A[(A.front_p < .94)]; rng = np.random.default_rng([SEED, 9]); n = round(len(pick) / 10); g = lo.iloc[rng.permutation(len(lo))].drop_duplicates(["half", "team"]); pick += [(x, x.half, "check", 0) for x in g.head(n).itertuples()]
rng = np.random.default_rng([SEED, 100 + rd]); pick = [pick[i] for i in rng.permutation(len(pick))]; J, key = [None] * len(pick), {}
for m in sorted({x.m for x, *_ in pick}):
    T, X, _ = H.load_crops(m, Path("crops7"), 6); cam = H.Cam(json.loads((cfg.out_dir(m) / "calibration.json").read_text())["camera"])
    for n, (q, h, kind, j) in enumerate(pick):
        if q.m != m: continue
        c = T.iloc[int(q.i)]; assert int(c.frame) == int(q.frame); S = 3; im = cv2.resize(X[int(q.i)], None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC); k = c.ppm / H.PX_PER_M; rot = int(np.random.default_rng([SEED, rd, n]).integers(0, 4))
        for v in range(4):
            th = np.radians(q.angle + 90 * v); p = cam.project(np.array([[c.x + .7 * np.cos(th), c.y + .7 * np.sin(th), .16]]))[0]; p = ((p - [c.bu, c.bv]) / k + [H.TILE_CX, H.TILE_CY]) * S; o = tuple(int(x) for x in np.round(p)); cv2.circle(im, o, 11, (0, 255, 255), -1, cv2.LINE_AA); cv2.putText(im, str((v + rot) % 4), (o[0] - 6, o[1] + 6), 0, .55, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.rectangle(im, (0, 0), (54, 24), (0, 0, 0), -1); cv2.putText(im, f"{n:03d}", (4, 19), 0, .65, (255, 255, 255), 2); J[n] = im; key[n] = dict(half=h, kind=kind, round=rd, team=q.team, m=m, slot=q.slot, frame=int(q.frame), front=int((q.quarter + rot) % 4), p=float(q.front_p))
L = list(J)
while len(L) % 5: L.append(np.zeros_like(L[0]))
for p in range(0, len(L), 25): cv2.imwrite(str(out / f"{let}{p // 25}.jpg"), np.vstack([np.hstack(L[k:k + 5]) for k in range(p, min(len(L), p + 25), 5)]), [cv2.IMWRITE_JPEG_QUALITY, 87])
json.dump(key, open(out / f"key_{let}.json", "w")); json.dump({str(n): f"{v['half']}:{v['team']}" if v["kind"] == "main" else "check" for n, v in key.items()}, open(out / f"teams_{let}.json", "w"))
for h in ("Ontario", "Houston"): x = [v for v in key.values() if v["half"] == h and v["kind"] == "main"]; print(h, "teams drawn", len(DR[h]), "in this round", len({v["team"] for v in x}), "pictures", len(x), "matches", len({v["m"] for v in x}))
print("check pictures", sum(v["kind"] == "check" for v in key.values()), "of", len(key), "| teams listed as not steady or read, left out:", len(LISTED))
