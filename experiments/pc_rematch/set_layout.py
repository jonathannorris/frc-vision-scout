"""set_layout.py <venue folder>/out '<broadcast json>' <match> ...: writes the layout by hand into match.json of these matches (a trailing * matches many)."""
import json, sys
from pathlib import Path
O = Path(sys.argv[1]); b = json.loads(sys.argv[2]); n = 0
for a in sys.argv[3:]:
    for p in sorted(O.glob(a + "/match.json")): d = json.loads(p.read_text()); d["broadcast"] = b; p.write_text(json.dumps(d, indent=1)); n += 1
print(n, "matches")
