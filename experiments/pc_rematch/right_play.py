"""right_play.py <out folder> <tba folder> <event> [match ...]: does the video show the play that counts? On the PC, before an event runs: needs only the score bars (overlay.csv).
The rule is frc_vision_scout.right_play's, which check_event.py uses as well. A match that was played again has the official result of ONE play, and The Blue Alliance may list a video of the other. Named: every match whose autonomous fuel is more than 10 off the official count
(either alliance), or whose total is more than 60 off; and every match with more than one video listed. A bar that stands still at the end of autonomous can shift some fuel: look at the total then."""
import json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from frc_vision_scout.right_play import off as unlike
O, T, ev, only = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], set(sys.argv[4:])
j = json.loads((T / f"event__{ev}__matches.json").read_text()); j = j.get("data", j) if isinstance(j, dict) else j; n = bad = 0
for m in j:
    k = m["key"]; d = O / k
    if only and k not in only or not (d / "overlay.csv").exists() or not m.get("score_breakdown"): continue
    e = json.loads((d / "overlay_summary.json").read_text())["events"]; a = e.get("teleop_start") or e.get("auto_end"); t = pd.read_csv(d / "overlay.csv"); f = "frame" if "frame" in t else t.columns[0]; n += 1
    r = {al: (None if a is None else t.loc[t[f] <= a + 30, al + "_fuel"].max(), m["score_breakdown"][al]["hubScore"]["autoCount"], t[al + "_fuel"].max(), m["score_breakdown"][al]["hubScore"]["totalCount"]) for al in ("red", "blue")}
    off = unlike({al: (None if x is None or x != x else x, None if z != z else z) for al, (x, y, z, w) in r.items()}, {al: (y, w) for al, (x, y, z, w) in r.items()}); v = [x["key"] for x in m.get("videos") or [] if x["type"] == "youtube"]
    if off or len(set(v)) > 1: bad += bool(off); print(k, "LOOK" if off else "right play", {al: f"auto {x} official {y}, total {z} official {w}" for al, (x, y, z, w) in r.items()}, "videos", v)
print(ev, n, "matches with a score bar;", bad, "to look at")
