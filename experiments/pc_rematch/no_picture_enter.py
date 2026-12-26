"""no_picture_enter.py <venue/out> '<json {match: [first, end, why]}>': on the PC: enters stretches without the fitted view into match.json ("no_picture", stalls.py) of a venue's folders, before venue_seeds.py."""
import json, sys
from pathlib import Path
O = Path(sys.argv[1])
for m, (a, b, why) in json.loads(sys.argv[2]).items():
    p = O / m / "match.json"; d = json.loads(p.read_text()); e = json.loads((O / m / "overlay_summary.json").read_text())["events"]
    d["no_picture"] = [{"frames": [a, b], "why": why, "checked_by": "Claude (experiment 91): view_right.py and a look at still frames"}]; p.write_text(json.dumps(d, indent=1)); print(m, "match", e["match_start"], e["match_end"], d["no_picture"][0]["frames"], round((b - a) / 30, 1), "s")
