"""pick96.py <cuts dir> <out pics.pkl>: every usable picture with size and sharpness -> per team and event a ranked choice (pictures()): different matches, both cameras, firing moments"""
import sys, glob, pickle, numpy as np, pandas as pd, cv2
G = {1: [(450, 905, 1470, 1080), (20, 960, 240, 1022), (1680, 960, 1900, 1022), (290, 955, 362, 1022), (1558, 955, 1632, 1022)], 2: [(505, 980, 1415, 1060), (1660, 1010, 1870, 1070)]}
def hid(v, cmp_):
    if v[2] == 0: return 0.
    a, b, c, d = v[3:7]; w, h = c - a, d - b
    return max(max(0, min(c, x1) - max(a, x0)) * max(0, min(d, y1) - max(b, y0)) for x0, y0, x1, y1 in G[2 if cmp_ else 1]) / max(w * h, 1)
def scan(d):
    R = []
    for p in sorted(glob.glob(d + "/*.pkl")):
        c = pickle.load(open(p, "rb"))
        for i, (v, j) in enumerate(zip(c["V"], c["jpg"])):
            if j is None: continue
            b = cv2.imdecode(np.frombuffer(j, np.uint8), 1); g = cv2.cvtColor(b, 6); hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV); bump = (((hsv[..., 0] < 8) | (hsv[..., 0] > 172)) & (hsv[..., 1] > 130) & (hsv[..., 2] > 60)).mean() if c["slots"][int(v[1])][0] == "R" else ((hsv[..., 0] > 100) & (hsv[..., 0] < 128) & (hsv[..., 1] > 130) & (hsv[..., 2] > 40)).mean()
            R.append((c["match"], c["match"].split("_")[0], c["teams"][int(v[1])], i, int(v[2]), int(v[0]), v[5] - v[3], int(v[7]), v[8], cv2.Laplacian(cv2.resize(g, (160, 140)), 5).var(), bump, b.shape[1], hid(v, not c["match"].startswith("2026on"))))
    return pd.DataFrame(R, columns="m ev team i cam f w shoot sp sharp bump pw hid".split())
if __name__ == "__main__":
    D = scan(sys.argv[1]); D.to_pickle(sys.argv[2]); print(len(D), D.team.nunique(), D.groupby("cam").w.describe().round(0).to_string(), D.bump.describe())
