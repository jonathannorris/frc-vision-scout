"""prep86.py: write data/out/<sim key>/match.json for the twelve simulated matches. Only what a brand-new match gets:
an event key of its own and the line-up (teams per station, from the side session s note of 21 Dec 2026, standing in
for the schedule). No official result, no calibration_from, no slot_teams, no broadcast hint (precheck decides)."""
import json, os, sys
from pathlib import Path
OUT = Path(os.environ["FRC_OUT_DIR"])
LINEUP = {
 "2026simham_qm47": ([3560, 11428, 2056], [5406, 1229, 1325]),
 "2026simnob_qm2": ([8884, 9580, 7520], [7480, 8729, 10015]),
 "2026simtor_qm48": ([11270, 5719, 4039], [8850, 9562, 2935]),
 "2026simosh_qm55": ([188, 7757, 7480], [1241, 9589, 5596]),
 "2026simwat_qm10": ([1334, 11227, 8764], [4678, 2609, 5409]),
 "2026simwin_qm61": ([10611, 5912, 865], [2702, 4940, 4678]),
 "2026simbar_qm46": ([865, 4951, 7558], [1310, 10611, 5031]),
 "2026simwel_qm7": ([1360, 919, 10514], [6978, 6854, 3683]),
 "2026simcmp1_qm60": ([7902, 4976, 1334], [3161, 865, 2056]),
 "2026simcmp_f1m1": ([1114, 2056, 7712], [8349, 7558, 9785]),
 "2026simdal_qm45": ([1058, 4674, 6391], [1538, 1727, 10213]),
 "2026simcmptx_sf5m1": ([7407, 5940, 9470], [3506, 6329, 2056]),
}
for m, (r, b) in LINEUP.items():
    if sys.argv[1:] and m not in sys.argv[1:]:
        continue
    d = OUT / m; d.mkdir(parents=True, exist_ok=True)
    p = d / "match.json"
    if p.exists():
        print(m, "match.json exists, left alone"); continue
    p.write_text(json.dumps({"_doc": "experiment 86: simulated match under a key of its own; teams from the line-up note, nothing from the real match",
                             "event_key": m.split("_")[0], "teams": {"red": r, "blue": b}}, indent=1))
    print(m, "written")
