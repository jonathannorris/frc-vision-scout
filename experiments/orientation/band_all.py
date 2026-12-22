"""band_all.py <match> <step> <out.pkl>: the colour method (band95) on every detected robot of every <step>-th frame, started from the detector's bumper point"""
import sys, cv2; from lib95 import *; import band95 as B; from crops95 import table
from frc_vision_scout.video import iter_frames_selected
m, step, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]; d = load(m); T = table(d); T = T[(T.frame % step == 0) & (T.frame >= d["start"] - 60) & (T.frame <= d["end"])].reset_index(drop=True)
if d.get("truth"): T = truth_match(d, T.assign(a90=0., a90floor=0.)).drop(columns=["a90", "a90floor", "err", "errfloor"])
S = np.full((len(T), 30), np.nan, np.float32); npx, hid = np.zeros(len(T)), np.ones(len(T)); by = T.groupby("frame").indices; VR = {"field": (0, 0, 1920, 540), "red": (0, 542, 955, 1080), "blue": (966, 542, 1920, 1080)}
for f, im in iter_frames_selected(m, set(by)):
    for i in by[f]:
        v = T.cam[i]; q = B.band_fit(im, d["cams"][v], T.al[i], T.loc[i, ["x", "y"]].to_numpy(float), clip=VR[v], masks=() if v == "field" else B.MASKS)
        if q: S[i], npx[i], hid[i] = q["score"], q["npx"], q["hid"]
T["npx"], T["bhid"] = npx, hid; pickle.dump(dict(match=m, table=T, s=S, start=d["start"], end=d["end"]), open(out, "wb")); print(m, len(T), flush=True)
