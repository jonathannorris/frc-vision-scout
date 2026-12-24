#!/bin/bash
# ca_fit.sh <event> <anchor match> [skip-anchor]: after the anchor's first automatic fit was looked at: the measured centres of the wall tags become points of the anchor, it is fitted again and approved as the anchor (a Claude
# agent's check), its points are carried to the other matches, these are fitted tied to its camera, then tables and pictures. The measuring step is frozen meanwhile. Approves nothing but the anchor.
. $HOME/frc-rematch/tools/ca_env.sh; e=$1; a=$2; systemctl --user freeze frc-rematch-venue 2>/dev/null; trap 'systemctl --user thaw frc-rematch-venue 2>/dev/null' EXIT
if [ "${3:-}" != skip-anchor ]; then
$PY - $V/out $a $N <<P || exit 1
import json, sys
from pathlib import Path
import cv2, numpy as np
O, a, n = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; sys.path.insert(0, n)
from wallcheck import panels, W
from frc_vision_scout import field
c = field.Camera.from_dict(json.loads((O / a / "calibration.json").read_text())["camera"]); im = cv2.imread(str(O / a / "reference_field.png")); P = []
for t in (13, 14, 15, 16, 29, 30, 31, 32):
    k = f"tag{t}_c"
    if k not in W: continue
    x, y = c.project(np.array([W[k]], float))[0]
    if not (8 < x < 1912 and 8 < y < 532): continue
    q = [p for p in panels(im, x, y) if np.hypot(p[0] - x, p[1] - y) < 9]
    if q: u = min(q, key=lambda p: np.hypot(p[0] - x, p[1] - y)); P.append([k, round(float(u[0]), 1), round(float(u[1]), 1), 1.0, "white panel centre, found in the picture by wallcheck.py"]); print(k, "fit", round(float(x), 1), round(float(y), 1), "picture", P[-1][1:3])
assert len(P) >= 4, P
(O / a / "landmark_picks.json").write_text(json.dumps({"_doc": "Centres of the white AprilTag panels at the end walls, measured in reference_field.png by a program (experiment 91, wallcheck.py). Not confirmed by the owner.", "points": P}))
P
mkdir -p first_$a; mv out/$a/calibration*.* out/$a/landmarks.json first_$a/
$PY -m frc_vision_scout.batch run --identity --from calibration --until calibration --workers 1 --threads-per-worker 2 --max-auto-calibrations 1 --matches $a 2>&1 | grep -E "finished ->|failed" | cut -c1-200
$PY $N/wallcheck.py out $e $a; [ -e out/$a/calibration.json ] || exit 1
$PY -m frc_vision_scout.batch approve-calibration $a --by "Claude (experiment 91), as the anchor" | tail -1
fi
$PY $N/carry.py $V/out $e $a > carry_$e.log 2>&1
for i in 1 2; do L=; for d in out/${e}_*; do [ -e $d/overlay_summary.json ] && [ ! -e $d/calibration.json ] && L="$L $(basename $d)"; done; [ -z "$L" ] && break
  $PY -m frc_vision_scout.batch run --identity --from calibration --until calibration --workers 1 --threads-per-worker 1 --max-auto-calibrations 200 --matches $L 2>&1 | grep -E "finished ->|failed|batch finished|no reusable" | cut -c1-200; done > fit_$e.log
$PY $N/fitpts.py $V/out $e > table_$e.txt 2>&1; $PY $N/wallcheck.py $V/out $e > wall_$e.txt 2>/dev/null; $PY $N/moved91.py $V/out $e 8 > moved_$e.txt 2>&1
$PY $R/tools/sheet6.py $V/out $e $V/sheet_$e.jpg 8 > sheet_$e.txt 2>&1
echo "$(ls out/${e}_*/calibration.json | wc -l) fitted" > FIT_DONE_$e
