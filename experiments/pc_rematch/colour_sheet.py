"""colour_sheet.py <event> <dry log> <out prefix> [n 60]: on the PC. Pieces box_colours would turn: all `full` ones, all with a number that is not the event's most frequent, and others by chance, up to n; mixed, three enlarged pictures each (start, middle, end), with the match's six numbers but WITHOUT the answer. Key: <out>_key.csv."""
import cv2, json, os, re, sys, numpy as np, pandas as pd
from pathlib import Path
R = Path.home() / "frc-rematch"; ev, log, out = sys.argv[1:4]; n = int(sys.argv[4]) if len(sys.argv) > 4 else 60; L = []
for l in open(log):
    if (a := re.match(r"(\S+): \d+ pieces", l)): m = a[1]
    if (a := re.match(r"  frames (\d+) to (\d+): (\w+) -> (\w+) \((\w+)\), number (\d+)", l)): L.append(dict(m=m, f0=int(a[1]), f1=int(a[2]), frm=a[3], to=a[4], why=a[5], number=int(a[6])))
P = pd.DataFrame(L); top = P.number.mode()[0]; a = P[(P.why == "full") | ~P.number.isin([0, top])]; b = P.drop(a.index); Q = pd.concat([a.sample(min(len(a), n), random_state=5), b.sample(min(len(b), max(0, n - len(a))), random_state=5)]).sample(frac=1, random_state=9).reset_index(drop=True); Q.to_csv(out + "_key.csv"); print(len(P), "pieces, drawn", len(Q))
sys.path.insert(0, str(Path(os.environ.get("CODE", R / "code_first")) / "src")); from frc_vision_scout import config as cfg, track as TR; from frc_vision_scout.field import load_calibration; from frc_vision_scout.overlay import load_summary; from frc_vision_scout.video import open_video
T = {}
for m, g in Q.groupby("m"):
    cfg.use_match(m); od = cfg.out_dir(m); e = load_summary(m)["events"]; d = TR.prepare_detections(m, int(e["match_start"]), int(e["match_end"]) - 1, load_calibration(m), {}, raw=pd.read_csv(od / "detections.csv")); t = TR.split_at_events(TR.build_tracklets(d), d, {}); t0 = {(int(d.frame.iloc[x["dets"]].min()), int(d.frame.iloc[x["dets"]].max())): x["dets"] for x in t}
    from frc_vision_scout.batch import NAS_CANDIDATES
    from frc_vision_scout.layout import normalise, spec_from
    tm = json.load(open(od / "match.json"))
    spec = spec_from(tm.get("broadcast"))
    root = NAS_CANDIDATES[0].parent / "FRC Match Tracker Data" / "videos_r2_2026"
    v = open_video(next(root.glob(f"{ev} -*/{m}.mp4")))
    st = max(1, round(v.get(5) / 30))
    for r in g.itertuples():
        q = d.iloc[t0[r.f0, r.f1]]; q = q[q.conf >= .5]; I = []
        for k in (.1, .5, .9):
            b = q.iloc[int(k * (len(q) - 1))]; v.set(1, int(b.frame) * st); ok, i = v.read(); i = normalise(i, spec) if spec.field_tall else i[spec.field_y0:]
            cx, cy, w = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, max(b.x1 - b.x0, 1.4 * (b.y1 - b.y0)) * .75; h = w * .7; x0, y0 = int(max(0, cx - w)), int(max(0, cy - h)); I.append(cv2.resize(i[y0:int(cy + h), x0:int(cx + w)], (300, 210), interpolation=cv2.INTER_CUBIC))
        c = np.hstack(I); z = np.zeros((24, 900, 3), np.uint8); cv2.putText(z, f"{r.Index + 1} {m.split('_')[1]} f{r.f0} red {' '.join(map(str, tm['teams']['red']))} blue {' '.join(map(str, tm['teams']['blue']))}", (4, 17), 0, .5, (0, 255, 255), 1); T[r.Index] = np.vstack([z, c])
for k in range(0, len(Q), 16):
    c = [T[i] for i in range(k, min(k + 16, len(Q)))]; c += [np.zeros_like(c[0])] * (len(c) % 2); cv2.imwrite(f"{out}_{k // 16}.jpg", np.vstack([np.hstack(c[i:i + 2]) for i in range(0, len(c), 2)]), [1, 88])
