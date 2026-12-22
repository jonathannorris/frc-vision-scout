"""extract96.py: from the site's frames.json/meta.json (read only) -> tables/site96.pkl: per match and robot the confirmed frames, position, box, and the launches given to it"""
import json, os, sys, pickle, re, numpy as np
from multiprocessing import Pool
D = sys.argv[1]; OUT = sys.argv[2]
A = lambda v: np.array([np.nan if q is None else q for q in v], np.float32)
def one(m):
    try:
        d = json.load(open(f"{D}/{m}/frames.json")); M = json.load(open(f"{D}/{m}/meta.json"))
    except Exception as e: return m, None
    f0 = d["tracks_f0"]; R = {}
    for s, t in d["tracks"].items():
        ok = np.frombuffer(t["id_ok"].encode(), np.uint8) == 49 if "id_ok" in t else np.zeros(len(t["x"]), bool)
        det = np.array([c == "d" for c in t["status"]]); r = M["robots"].get(s, {})
        R[s] = dict(team=str(r.get("team")), ok=ok, det=det, x=A(t["x"]).astype(np.float16), y=A(t["y"]).astype(np.float16), box=np.stack([A(t[k]) for k in ("b0", "b1", "b2", "b3")], 1).astype(np.float16) if "b0" in t else None)
    F = {k: i for i, k in enumerate(d["launches"]["fields"])}; L = []
    for r in d["launches"]["rows"]:
        if r[F["slot"]] in R: L.append((r[F["launch_frame"]], r[F["end_frame"]] or -1, r[F["slot"]], r[F["target"]], r[F["conf"]] or 0, *[np.nan if r[F[k]] is None else r[F[k]] for k in ("launch_x", "launch_y", "land_x", "land_y")], r[F["unassigned_reason"]], r[F["launcher_status"]]))
    return m, dict(f0=f0, fps=d["fps"], robots=R, launches=L, ev=M.get("events"))
if __name__ == "__main__":
    ms = [m for m in sorted(os.listdir(D)) if re.match(r"2026[a-z0-9]+_(qm|sf|f)", m) and os.path.isdir(f"{D}/{m}")]
    with Pool(3) as p: O = {m: r for m, r in p.imap_unordered(one, ms, 8) if r}
    pickle.dump(O, open(OUT, "wb")); print(len(ms), len(O), os.path.getsize(OUT) >> 20, "MB")
