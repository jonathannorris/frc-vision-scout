"""grade96.py <matches.txt> <out.pkl>: the project's own name-certainty rules (identity_certainty, rules 2, reader only) on the stored Houston outputs; those matches were exported before the grades existed"""
import os, sys, pickle, json, time
from pathlib import Path
R = Path(os.environ["NAS"]) / ("FRC Match Tracker Data/" + (sys.argv[3] if len(sys.argv) > 3 else "cmp2026_run_20261215") + "/out"); os.environ["FRC_OUT_DIR"] = str(R); os.environ["FRC_WORK_DIR"] = str(Path.home() / "exp96_robot_types/none")
from frc_vision_scout import identity_certainty as IC
O = {}; t0 = time.time()
for m in open(sys.argv[1]).read().split():
    d = R / m
    if not (d / "tracks.csv").exists(): continue
    try:
        I = IC.load_inputs(m, d); G = IC.grade(I["T"], I["reads"], I["D"], I["C"], I["joins"], I["fills"], IC.variant(), votes=I["votes"]); b = set(IC.bar())
    except Exception as e: print(m, "FAIL", repr(e)[:200]); continue
    G["ok"] = G.cls.isin(b); O[m] = {s: (int(g.frame.iloc[0]), g.frame.to_numpy("int32"), g.ok.to_numpy(), int(g.team.iloc[0]) if g.team.notna().any() else None) for s, g in G.groupby("slot")}
    if len(O) % 20 == 1: print(m, len(O), round(time.time() - t0), {s: round(v[2].mean(), 2) for s, v in O[m].items()}, flush=True)
pickle.dump(O, open(sys.argv[2], "wb")); print("done", len(O))
