"""site96.pkl -> site96s.pkl.xz: only matches with a kept video, tracks every 3rd frame"""
import pickle, lzma, sys
O = pickle.load(open(sys.argv[1] + "/site96.pkl", "rb")); V = {l.strip().rsplit(".", 1)[0] for l in open(sys.argv[1] + "/videos.txt")}
K = {}
for m, r in O.items():
    r["video"] = m in V
    for s, t in r["robots"].items():
        t["nok"] = int(t["ok"].sum())
        for k in ("ok", "det", "x", "y", "box"):
            if t[k] is not None: t[k] = t[k][::3]
        if not r["video"]: t["box"] = None
    K[m] = r
pickle.dump(K, lzma.open(sys.argv[1] + "/site96s.pkl.xz", "wb", preset=1)); print(len(K), sum(r["video"] for r in K.values()))
