"""late_starts.py <dashboard dir>: matches whose field is first shown more than half a second after the match start (feat/start-not-shown's rule), from meta.json. Reads only."""
import json, sys
from pathlib import Path
R = []; n = 0; miss = []; dif = []
for d in sorted(Path(sys.argv[1]).iterdir()):
    p = d / "meta.json"
    if not p.exists(): continue
    m = json.loads(p.read_text()); A = m.get("auto"); n += 1
    if not A: miss.append(d.name); continue
    e = m.get("events") or {}; ms = e.get("match_start"); a0, a1, fps = A["a0"], A["a1"], A["fps"]
    if ms is not None and abs(max(ms, 0) - a0) > 3: dif.append((d.name, ms, a0))
    ms = a0 if ms is None else ms; sh = max(ms, 0)
    for a, b in (m.get("broadcast_stalls") or {}).get("unseen") or []: sh = b if a <= sh < b else sh
    t = (min(sh, a1) - ms) / fps
    if t > 0: R.append((t, d.name, ms, "video begins late" if ms < 0 else "not shown", sum(1 for r in A["robots"].values() if r.get("has_track"))))
print(n, "matches with meta;", len(miss), "without auto", miss[:20]); print("a0 away from the match start:", len(dif), dif[:10])
for t, m, ms, w, k in sorted(R, reverse=True): print(f"{t:5.2f} s {m} start {ms} {w}, {k} robots", "" if t > .5 else "(kept)")
