#!/bin/bash
# venue_groups.sh <event> <venue folder> <videos expected> <anchor>=<match,match-match,...> ...: camera fits of an event whose camera was moved, on the PC. As venue_rest3.sh, but every group of matches is carried and fitted with
# its own approved anchor only, in a folder of its own: the batch ties a match to the nearest approved fit by match number, which can be one from before the camera was moved. Matches named in no group are measured, not fitted.
# Example: venue_groups.sh 2026txcmp2 venue_tx2 101 qm24=qm1-35 qm65=qm37-90 sf13m1=sf,f. Approves nothing.
e=$1; vf=$2; want=$3; shift 3; . $HOME/frc-rematch/tools/isr_env.sh; V=$R/$vf; mkdir -p $V/out $V/work $V/dash $V/tmp/mpl; [ -e $V/work/models ] || ln -s $R/data/work/models $V/work/models
export PYTHONPATH=$R/${FVS_CODE:-code_fit}/src FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work FRC_DASH_DIR=$V/dash FRC_MATCHER_LIBRARY=$V/work/library_match TMPDIR=$V/tmp MPLCONFIGDIR=$V/tmp/mpl; cd $V
until [ "$(grep -c "^$e," "$FRC_NAS_DIR/manifest_all.csv")" -ge "$want" ]; do sleep 60; done
L=$(cd out && ls -d ${e}_*); $PY -m frc_vision_scout.batch run --identity --until calibration --workers 1 --threads-per-worker 1 --max-auto-calibrations 0 --matches $L 2>&1 | grep -E "finished ->|failed" | cut -c1-200 > measure_$e.log
: > carry_$e.log; : > fit_$e.log
for g in "$@"; do a=${e}_${g%%=*}; until $PY -c "import json,sys;sys.exit(not json.load(open('out/$a/calibration_batch.json')).get('approved'))" 2>/dev/null; do sleep 60; done
  M=$($PY - $e "${g#*=}" <<'P'
import re, sys
from pathlib import Path
e, spec = sys.argv[1:]; W = []
for p in Path("out").glob(e + "_*"):
    q = p.name.split("_")[1]; k, n = re.match(r"([a-z]+)(\d+)", q).groups(); n = int(n)
    for s in spec.split(","):
        r = re.fullmatch(r"([a-z]+)(?:(\d+)(?:-(\d+))?)?", s)
        if r[1] == k and (r[2] is None or int(r[2]) <= n <= int(r[3] or r[2])): W.append(p.name); break
print(*sorted(set(W)))
P
)
  G=$V/group_${g%%=*}; mkdir -p $G/out $G/work; [ -e $G/work/models ] || ln -s $R/data/work/models $G/work/models
  for m in $M; do mv out/$m $G/out/; [ -d work/$m ] && mv work/$m $G/work/; done; export FRC_OUT_DIR=$G/out FRC_WORK_DIR=$G/work
  $PY $N/carry.py $G/out $e $a >> carry_$e.log 2>&1
  for i in 1 2; do T=; for m in $M; do [ -e $G/out/$m/overlay_summary.json ] && [ ! -e $G/out/$m/calibration.json ] && T="$T $m"; done; [ -z "$T" ] && break
    $PY -m frc_vision_scout.batch run --identity --from calibration --until calibration --workers 1 --threads-per-worker 1 --max-auto-calibrations 200 --matches $T 2>&1 | grep -E "finished ->|failed|no reusable" | cut -c1-200 >> fit_$e.log; done
  for m in $M; do mv $G/out/$m out/; [ -d $G/work/$m ] && mv $G/work/$m work/; done; export FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work; echo "$a: $(echo $M | wc -w) matches"
done
$PY $N/fitpts.py $V/out $e > table_$e.txt 2>&1; $PY $R/tools/wall_height.py $V/out $e > height_$e.txt 2>&1; tail -n 1 height_$e.txt; $PY $R/tools/right_play.py out ../code_test/data/tba $e > right_$e.txt 2>&1; $PY $R/tools/sheet6.py $V/out $e $V/sheet_$e.jpg 8 > sheet_$e.txt 2>&1
echo "$(ls out/${e}_*/calibration.json | wc -l) fitted" > FIT_DONE_$e; cat FIT_DONE_$e
