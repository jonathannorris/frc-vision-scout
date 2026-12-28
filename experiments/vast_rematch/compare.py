"""compare.py <pairs.json> [--csv FILE]: how far two runs of the same matches differ (home PC against a rented card, or one card against another).

pairs.json: [{"match": m, "a": {"dash": folder with meta.json + frames.json, "out": folder or null, "views": folder or null}, "b": {...}}]
Teams are compared, not slot names. A "robot second" is one second of one robot in the match. Printed per match:
  bar       overlay.csv the same, byte for byte
  det       detections of confidence 0.3 or more: share of a's boxes with a box of b on it (IoU 0.9), median and 99.9 % corner difference in px
  views     the same for the alliance views, and how far apart the fitted alliance cameras stand (m)
  pos       share of robot seconds (with a place in both runs) in which a team is more than 0.3 m / 1 m apart; pos_over_0_3m_seen: only while both
            runs see it; pos_one_only: share in which only one run has a place
  grade     share of robot seconds with another certainty grade (confirmed, probable, unknown), and the share a / b of each grade
  fuel      per team: balls credited (a > b); launches in all; score-bar fuel; fuel_one_only: teams whose fuel only one run gives
  heading   entries where both are sure of the angle: share more than 15 degrees apart, modulo a quarter turn
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def load(d):
    d = Path(d)
    return json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_text())


def teams(meta) -> dict:
    return {s: int(r["team"]) for s, r in meta["robots"].items() if r.get("team")}


def boxes(p, extra=()):
    d = pd.read_csv(p)
    return d[d.conf >= 0.3].reset_index(drop=True)


def match_boxes(a: pd.DataFrame, b: pd.DataFrame, keys) -> tuple[float, float, float, int, int]:
    C = ["x0", "y0", "x1", "y1"]
    gb = {k: g[C].to_numpy(float) for k, g in b.groupby(keys)}
    hit, diff = 0, []
    for k, g in a.groupby(keys):
        A, B = g[C].to_numpy(float), gb.get(k)
        if B is None:
            continue
        w = np.minimum(A[:, None, 2], B[None, :, 2]) - np.maximum(A[:, None, 0], B[None, :, 0])
        h = np.minimum(A[:, None, 3], B[None, :, 3]) - np.maximum(A[:, None, 1], B[None, :, 1])
        i = np.clip(w, 0, None) * np.clip(h, 0, None)
        area = lambda x: (x[:, 2] - x[:, 0]) * (x[:, 3] - x[:, 1])      # noqa: E731
        u = i / (area(A)[:, None] + area(B)[None] - i)
        j = u.argmax(1)
        ok = u[np.arange(len(A)), j] >= 0.9
        hit += int(ok.sum())
        diff.append(np.abs(A[ok] - B[j[ok]]).max(1))
    d = np.concatenate(diff) if diff else np.zeros(0)
    if not len(d):                                # not one box in both: no difference to give
        d = np.array([np.nan])
    return hit / max(len(a), 1), float(np.median(d)), float(np.quantile(d, 0.999)), len(a), len(b)


def compare(p) -> dict:
    (ma, fa), (mb, fb) = load(p["a"]["dash"]), load(p["b"]["dash"])
    ta, tb = teams(ma), teams(mb)
    sa, sb = {t: s for s, t in ta.items()}, {t: s for s, t in tb.items()}
    r = {"match": p["match"], "same_teams": sorted(sa) == sorted(sb), "slots_moved": sum(sb.get(t) != s for t, s in sa.items())}
    n = placed = one = far3 = far1 = g = pst = seen = far3s = 0
    states = {"a": {}, "b": {}}
    worst = []
    for t in sorted(set(sa) & set(sb)):
        A, B = fa["tracks"][sa[t]], fb["tracks"][sb[t]]
        # the same frames of the video: the lists of the two exports can begin at another one (tracks_f0)
        oa, ob = max(fb["tracks_f0"] - fa["tracks_f0"], 0), max(fa["tracks_f0"] - fb["tracks_f0"], 0)
        k = max(0, min(len(A["x"]) - oa, len(B["x"]) - ob))
        x = np.array([[v if v is not None else np.nan for v in q[c][o:o + k]] for q, o in ((A, oa), (B, ob)) for c in ("x", "y")], float).reshape(4, k)
        d = np.hypot(x[0] - x[2], x[1] - x[3])
        ia, ib = (np.array(list((q.get("id_state") or "-" * (o + k))[o:o + k])) for q, o in ((A, oa), (B, ob)))
        pa, pb = (np.array(list((q.get("pos_state") or q["status"])[o:o + k])) for q, o in ((A, oa), (B, ob)))      # exports from before the field: status
        n += k
        placed += int(np.isfinite(d).sum())
        one += int((np.isfinite(x[0]) != np.isfinite(x[2])).sum())
        far3 += int((d > 0.3).sum())
        far1 += int((d > 1).sum())
        g += int((ia != ib).sum())
        pst += int((pa != pb).sum())
        both = np.isin(pa, ("d", "v")) & np.isin(pb, ("d", "v")) & np.isfinite(d)          # in view of a camera in both runs
        seen += int(both.sum())
        far3s += int(((d > 0.3) & both).sum())
        for q, i in (("a", ia), ("b", ib)):
            for c in "CPU":
                states[q][c] = states[q].get(c, 0) + int((i == c).sum())
        worst.append((round(float((d > 0.3).sum()) / fa["fps"], 1), t))
    n, placed = max(n, 1), max(placed, 1)         # no team in both runs, or none with a place: zeros, robot_s says so
    r.update(robot_s=round(n / fa["fps"], 1), pos_one_only=round(100 * one / n, 2), pos_over_0_3m=round(100 * far3 / placed, 2), pos_over_1m=round(100 * far1 / placed, 2), grade_other=round(100 * g / n, 2),
             pos_over_0_3m_seen=round(100 * far3s / max(seen, 1), 3), seen_state_other=round(100 * pst / n, 2), **{f"grade_{c}_{q}": round(100 * states[q].get(c, 0) / n, 1) for c in "CPU" for q in "ab"},
             worst=" ".join(f"{t}:{s}s" for s, t in sorted(worst, reverse=True) if s >= 1))

    def fuel(m):
        o = {}
        for x in m["tables"]["robot_fuel"]:
            if x.get("period") in ("match", "total"):
                if x.get("team"):
                    o[int(x["team"])] = x["fuel_est"]      # None: withheld
        if not o:
            for x in m["tables"]["robot_fuel"]:
                if x.get("team"):
                    o[int(x["team"])] = o.get(int(x["team"]), 0) + (x["fuel_est"] or 0)
        return o
    qa, qb = fuel(ma), fuel(mb)
    r["fuel_teams"] = " ".join(f"{t}:{qa.get(t)}>{qb.get(t)}" for t in sorted(set(qa) | set(qb)) if qa.get(t) != qb.get(t)) or "same"
    r["fuel_one_only"] = sum((qa.get(t) is None) != (qb.get(t) is None) for t in set(qa) | set(qb))      # withheld or missing in one run: not the same as 0
    r["fuel_moved"] = sum(abs((qa.get(t) or 0) - (qb.get(t) or 0)) for t in set(qa) | set(qb))
    r["fuel_all_a"], r["fuel_all_b"] = sum(v or 0 for v in qa.values()), sum(v or 0 for v in qb.values())
    r["launches_a"], r["launches_b"] = len(fa["launches"]["rows"]), len(fb["launches"]["rows"])
    r["bar_final_same"] = ma["final"] == mb["final"]
    r["overlay_same"] = fa["overlay"] == fb["overlay"]
    ha, hb = fa.get("headings"), fb.get("headings")
    if ha and hb and (ha["f0"], ha["step"]) == (hb["f0"], hb["step"]):
        both = off = sur = 0
        fr = [0, 0]
        for t in set(sa) & set(sb):
            A, B = ha["robots"].get(sa[t]), hb["robots"].get(sb[t])
            if not A or not B:
                continue
            for da, db, ca, cb in zip(A["deg"], B["deg"], A["sure"], B["sure"]):
                sur += ca != cb
                if ca in "fa" and cb in "fa":
                    both += 1
                    e = abs((da - db + 45) % 90 - 45)
                    off += e > 15
                    fr[0] += abs((da - db + 180) % 360 - 180) > 45
                    fr[1] += 1
        r.update(heading_both_sure=both, heading_over_15deg=round(100 * off / max(both, 1), 2), heading_other_quarter=round(100 * fr[0] / max(fr[1], 1), 2))
    a, b = p["a"].get("out"), p["b"].get("out")
    if a and b:
        a, b = Path(a), Path(b)
        if (a / "overlay.csv").exists() and (b / "overlay.csv").exists():
            r["overlay_csv_same"] = (a / "overlay.csv").read_bytes() == (b / "overlay.csv").read_bytes()
        if (a / "detections.csv").exists() and (b / "detections.csv").exists():
            s, med, q, na, nb = match_boxes(boxes(a / "detections.csv"), boxes(b / "detections.csv"), ["frame", "alliance"])
            r.update(det_found=round(100 * s, 3), det_px_median=round(med, 3), det_px_999=round(q, 2), det_a=na, det_b=nb)
        v, w = Path(p["a"].get("views") or a), Path(p["b"].get("views") or b)
        if (v / "view_detections.csv").exists() and (w / "view_detections.csv").exists():
            s, med, q, na, nb = match_boxes(boxes(v / "view_detections.csv"), boxes(w / "view_detections.csv"), ["frame", "view", "alliance"])
            r.update(view_found=round(100 * s, 3), view_px_median=round(med, 3), view_a=na, view_b=nb)
        if (v / "view_cameras.json").exists() and (w / "view_cameras.json").exists():
            ca, cb = (json.loads((x / "view_cameras.json").read_text())["cameras"] for x in (v, w))
            r["view_cam_m"] = " ".join(f"{k}:{np.linalg.norm(np.subtract(ca[k]['camera_xyz_m'], cb[k]['camera_xyz_m'])):.3f}" if ca[k]["ok"] and cb.get(k, {}).get("ok")
                                       else f"{k}:{'both none' if ca[k]['ok'] == cb.get(k, {}).get('ok') else 'ONE ONLY'}" for k in sorted(ca))
        ra, rb = ({(x["crop_id"] if "crop_id" in x else i): x for i, x in enumerate(json.loads((q / "auto_reads.json").read_text()).get("reads", []))} for q in (a, b))
        r["reads_a"], r["reads_b"] = len(ra), len(rb)
    return r


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pairs", type=Path)
    ap.add_argument("--csv", type=Path)
    a = ap.parse_args()
    rows = [compare(p) for p in json.loads(a.pairs.read_text())]
    for r in rows:
        print(json.dumps(r))
    w = sum(r["robot_s"] for r in rows) or 1
    print("all, weighted by robot seconds:", {k: round(sum(r[k] * r["robot_s"] for r in rows) / w, 2) for k in ("pos_over_0_3m", "pos_over_0_3m_seen", "pos_over_1m", "grade_other", "seen_state_other")},
          "fuel moved", sum(r["fuel_moved"] for r in rows), "of", sum(r["fuel_all_a"] for r in rows), file=sys.stderr)
    if a.csv:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(a.csv, "w", newline="") as fh:
            c = csv.DictWriter(fh, keys)
            c.writeheader()
            c.writerows(rows)


if __name__ == "__main__":
    main()
