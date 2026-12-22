"""cams96.py <out.json>: per match with a kept video: field camera, broadcast layout, video path, alliance-view cameras (own fit when usable, else the event's medoid, else the library's)"""
import os, sys, json, glob, tarfile, io, time
import numpy as np
from pathlib import Path
N = Path(os.environ["NAS"]); H = Path("/home/deck"); D = N / "FRC Match Tracker Data"
vids = {Path(p).stem: p for r in (str(N / "FRC 2026 Match Videos"), str(D / "videos_cmp2026")) for p in glob.glob(r + "/*/2026*") if p.endswith((".mp4", ".webm", ".mkv"))}
C = {}
def add(m, name, txt):
    e = C.setdefault(m, {})
    if name == "calibration.json": e["cal"] = json.loads(txt)["camera"]
    elif name == "match.json": e["broadcast"] = json.loads(txt).get("broadcast")
    elif name == "view_cameras.json":
        j = json.loads(txt); e["layout"] = j["layout"]; e["fits"] = {v: {k: c.get(k) for k in ("ok", "dist_ok", "K", "dist", "rvec", "tvec", "camera_xyz_m", "rms_px")} for v, c in j["cameras"].items()}
W = ("calibration.json", "match.json", "view_cameras.json")
for r in (D / "rerun_20261215/out", D / "cmp2026_run_20261215/out", H / "exp76_alliance_views/p3/in/out", H / "exp80_district_rerun/data/out", H / "frc-season-queue/data/out"):
    for m in sorted(os.listdir(r)):
        if m not in vids: continue
        for n in W:
            if (r / m / n).exists():
                try: add(m, n, (r / m / n).read_text())
                except Exception as ex: print(m, n, ex)
    print(r, len(C), flush=True)
for p in sorted((D / "exp91_season_queue_20261221/packs").glob("*.tar.gz")):
    try:
        with tarfile.open(p, "r|gz") as t:
            for i in t:
                q = i.name.split("/")
                if q[-1] in W and len(q) > 1 and q[-2] in vids: add(q[-2], q[-1], t.extractfile(i).read().decode())
    except Exception as ex: print(p, ex)
    print(p.name, len(C), flush=True)
for m, e in C.items(): e["video"] = vids[m]
json.dump(C, open(sys.argv[1], "w")); import collections; print(collections.Counter((m.split("_")[0], "cal" in e, tuple(sorted(v for v, c in e.get("fits", {}).items() if c["ok"]))) for m, e in C.items()))
