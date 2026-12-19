"""Splice the two fold runs of a two-fold variant of experiment 64 into one dashboard export, for data_overlay.py.

Experiment 64 named each simulated match with the visual matcher twice per variant: run <variant>_h1 used references cut
from the first half of the match, run <variant>_h2 from the second half, and each run is scored only on the half it
did not take references from. The hand-over's per-frame table <job>__<variant>.csv.gz is already spliced that way (its
`run` column says which run each row comes from); the dashboard exports are not (one per run, dash_<run>/<match>/).

This writes one export (frames.json, meta.json) per job holding, frame by frame, the run the table holds:
tracks, shooting marks, fuel and alliance-fuel series and launches up to the cut from the first half's run, from the cut
on from the second half's. The score-bar series (`overlay`) is the same in both runs (the bar was read once and copied
into every run): it is taken from the first and checked. Box smoothing in data_overlay.py runs over the cut, so for the
7 frames either side of it a box's size can mix the two runs; positions, names and trails are exact.

If the two runs name the slots differently (a slot holds another team in the other run), the second run's slots are
renamed to the first run's slot of the same team (both runs must name the same teams per alliance, else it stops).
Then the table's track_id is renamed the same way, so the table is always written next to the export as truth.csv.gz
(columns unchanged, plus track_id_run: the slot in the run's own export).

Last, every row of the table is checked against the spliced export: the team of its slot and its field position
(x_m, y_m against the export's x, y, to 0.005 m). The count of rows that do not agree is printed and written to
splice.json; it should be 0.

  splice_folds.py --job-dir <hand-over>/<job> [--variant B_reads] --out <work folder>/<job>
writes <out>/<variant>/<match>/frames.json, meta.json, <out>/<variant>/truth.csv.gz and <out>/<variant>/splice.json.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path

SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")


def at(series, frame):
    val = None
    for f, v in series or []:
        if f > frame:
            break
        val = v
    return val


def splice_series(a, b, cut):
    """A [[frame, value], ...] step series: a's steps before the cut, then b's value at the cut, then b's later steps."""
    out = [[f, v] for f, v in (a or []) if f < cut]
    if b:
        v = at(b, cut)
        if v is not None or any(f <= cut for f, _ in b):
            out.append([cut, v])
        out += [[f, v] for f, v in b if f > cut]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True, help="the hand-over's folder of one job")
    ap.add_argument("--variant", default="B_reads")
    ap.add_argument("--out", required=True, help="work folder for this job")
    a = ap.parse_args()
    jd, job = Path(a.job_dir), Path(a.job_dir).name
    table = jd / f"{job}__{a.variant}.csv.gz"
    with gzip.open(table, "rt", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    # which run covers which frames: one run from frame 0 up to the cut, the other from the cut on
    span = {}
    for r in rows:
        f = int(r["frame"])
        lo, hi = span.get(r["run"], (f, f))
        span[r["run"]] = (min(lo, f), max(hi, f))
    if len(span) != 2:
        raise SystemExit(f"{table.name}: expected two runs, found {sorted(span)}")
    first, second = sorted(span, key=lambda k: span[k][0])
    cut = span[second][0]
    if span[first][1] != cut - 1:
        raise SystemExit(f"{table.name}: runs overlap or leave a gap: {span}")
    folds = {r["run"]: r["fold"] for r in rows}
    summ = jd / "tables" / "summary.json"
    half = json.loads(summ.read_text()).get("windows", {}).get("half_mid") if summ.exists() else None

    def load(run):
        d = [p for p in (jd / f"dash_{run}").iterdir() if p.is_dir()]
        if len(d) != 1:
            raise SystemExit(f"dash_{run}: expected one match folder, found {len(d)}")
        return d[0].name, json.loads((d[0] / "frames.json").read_text()), json.loads((d[0] / "meta.json").read_text())

    match, fa, ma = load(first)
    match_b, fb, mb = load(second)
    if match != match_b:
        raise SystemExit(f"the two runs are of different matches: {match}, {match_b}")
    for k in ("id", "frames", "fps", "tracks_f0", "tracks_f1"):
        if fa.get(k) != fb.get(k):
            raise SystemExit(f"frames.json '{k}' differs between {first} and {second}: {fa.get(k)} / {fb.get(k)}")
    bar_same = fa.get("overlay") == fb.get("overlay")
    # slot names: the second run's slot -> the first run's slot of the same team
    ta = {s: (r["alliance"], str(r["team"])) for s, r in ma["robots"].items()}
    tb = {s: (r["alliance"], str(r["team"])) for s, r in mb["robots"].items()}
    by_team = {v: s for s, v in ta.items()}
    if len(by_team) != len(ta) or sorted(ta.values()) != sorted(tb.values()):
        raise SystemExit(f"the two runs do not name the same teams per alliance: {ta} / {tb}")
    ren = {s: by_team[tb[s]] for s in tb}
    renamed = {s: t for s, t in ren.items() if s != t}

    f0, cut_i = int(fa["tracks_f0"]), cut - int(fa["tracks_f0"])
    fr = json.loads(json.dumps(fa))
    for s_b, s_a in ren.items():
        A, B = fa["tracks"].get(s_a), fb["tracks"].get(s_b)
        if A is None or B is None:
            raise SystemExit(f"slot {s_a}/{s_b} has no track in one run")
        fr["tracks"][s_a] = {k: A[k][:cut_i] + B[k][cut_i:] for k in A}
        if "shooting" in fa:
            fr["shooting"][s_a] = fa["shooting"][s_a][:cut] + fb["shooting"][s_b][cut:]
        if "fuel" in fa:
            fr["fuel"][s_a] = splice_series(fa["fuel"].get(s_a), fb["fuel"].get(s_b), cut)
    if "alliance_fuel" in fa:
        fr["alliance_fuel"] = {al: splice_series(fa["alliance_fuel"].get(al), fb["alliance_fuel"].get(al), cut)
                               for al in fa["alliance_fuel"]}
    L = fa["launches"]
    si = L["fields"].index("slot")
    bi = L["fields"].index("best_slot") if "best_slot" in L["fields"] else None
    li = L["fields"].index("launch_frame")
    rows_l = [r for r in L["rows"] if r[li] < cut]
    for r in fb["launches"]["rows"]:
        if r[li] >= cut:
            r = list(r)
            r[si] = ren.get(r[si], r[si])
            if bi is not None:
                r[bi] = ren.get(r[bi], r[bi])
            rows_l.append(r)
    fr["launches"] = dict(fields=L["fields"], rows=sorted(rows_l, key=lambda r: r[li]))
    meta = json.loads(json.dumps(ma))
    meta["spliced"] = dict(variant=a.variant, cut_frame=cut, frames_before_cut_from=first, frames_from_cut_from=second,
                           folds={first: folds[first], second: folds[second]}, slots_renamed=renamed,
                           score_bar_same_in_both=bar_same, made_by="experiments/synthetic/splice_folds.py")
    od = Path(a.out) / a.variant
    (od / match).mkdir(parents=True, exist_ok=True)
    (od / match / "frames.json").write_text(json.dumps(fr, separators=(",", ":")))
    (od / match / "meta.json").write_text(json.dumps(meta, separators=(",", ":")))
    # the table, with the second run's slots renamed as in the export; then every row checked against the export
    bad_team = bad_pos = 0
    with gzip.open(od / "truth.csv.gz", "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields + ["track_id_run"])
        w.writeheader()
        for r in rows:
            r = dict(r, track_id_run=r["track_id"])
            if r["run"] == second:
                r["track_id"] = ren[r["track_id"]]
            w.writerow(r)
            s, f = r["track_id"], int(r["frame"])
            bad_team += str(meta["robots"][s]["team"]) != r["team"]
            t, i = fr["tracks"][s], f - f0
            x, y = (t["x"][i], t["y"][i]) if 0 <= i < len(t["x"]) else (None, None)
            if r["x_m"] == "" or x is None:
                bad_pos += (r["x_m"] == "") != (x is None)
            else:
                bad_pos += abs(x - float(r["x_m"])) > 0.005 or abs(y - float(r["y_m"])) > 0.005
    rep = dict(job=job, match=match, variant=a.variant, rows=len(rows), cut_frame=cut, half_mid_in_summary=half,
               first_half_run=first, second_half_run=second, slots_renamed=renamed, score_bar_same_in_both=bar_same,
               rows_team_mismatch=int(bad_team), rows_position_mismatch=int(bad_pos))
    (od / "splice.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
