#!/bin/bash
# venue_rest.sh <event> <anchor match> <venue folder> <videos expected> <video root: r2|nas> [unit to wait for ...]: all camera fits of an event whose anchor is approved. Waits for the named units and for the videos, then: match entries,
# score bars, camera measurements, the anchor's hand-read points carried to the others, fits tied to its camera (these wait for the anchor's approval), tables, sheet. One process, no card. Approves nothing.
e=$1; a=$2; vf=$3; want=$4; root=$5; shift 5
for u in "$@"; do while [ "$(systemctl --user is-active $u)" = active ]; do sleep 60; done; done
. $HOME/frc-rematch/tools/isr_env.sh; V=$R/$vf; mkdir -p $V/out $V/work $V/dash $V/tmp/mpl; [ -e $V/work/models ] || ln -s $R/data/work/models $V/work/models
[ -z "$FVS_CODE" ] || export PYTHONPATH=$R/$FVS_CODE/src      # another code folder than code_test (a new layout)
[ "$root" = r2 ] || export FRC_NAS_DIR="$HOME/nas/Backup/FRC 2026 Match Videos"
export FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work FRC_DASH_DIR=$V/dash FRC_MATCHER_LIBRARY=$V/work/library_match TMPDIR=$V/tmp MPLCONFIGDIR=$V/tmp/mpl; cd $V
n() { ls "$FRC_NAS_DIR/$e - "*/ | grep -cE "^${e}_[a-z0-9]+\.(mp4|webm|mkv)$"; }; until [ "$(n)" -ge "$want" ]; do sleep 120; done
# the list of the videos (match entries come from it) is written after the last one of the event
[ "$root" != r2 ] || until [ "$(grep -c "^$e," "$FRC_NAS_DIR/manifest_all.csv")" -ge "$want" ]; do sleep 60; done
until [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -ge 4 ]; do sleep 60; done
$PY -m frc_vision_scout.batch prepare $e > prepare_$e.log 2>&1; tail -1 prepare_$e.log
L=$(ls "$FRC_NAS_DIR/$e - "*/ | sed -nE "s/^(${e}_[a-z0-9]+)\.(mp4|webm|mkv)$/\1/p" | sort -V); echo "$e: $(echo "$L" | wc -l) with a video"
$PY -m frc_vision_scout.batch run --identity --until calibration --workers 1 --threads-per-worker 1 --max-auto-calibrations 0 --matches $L 2>&1 | grep -E "finished ->|failed|batch finished" | cut -c1-200
# the fits wait until somebody has approved the anchor (batch approve-calibration)
until $PY -c "import json,sys;sys.exit(not json.load(open('out/$a/calibration_batch.json')).get('approved'))" 2>/dev/null; do sleep 60; done
$PY $N/carry.py $V/out $e $a > carry_$e.log 2>&1
for i in 1 2; do L=; for d in out/${e}_*; do [ -e $d/overlay_summary.json ] && [ ! -e $d/calibration.json ] && L="$L $(basename $d)"; done; [ -z "$L" ] && break
  $PY -m frc_vision_scout.batch run --identity --from calibration --until calibration --workers 1 --threads-per-worker 1 --max-auto-calibrations 200 --matches $L 2>&1 | grep -E "finished ->|failed|batch finished|no reusable" | cut -c1-200; done > fit_$e.log
$PY $N/fitpts.py $V/out $e > table_$e.txt 2>&1; $PY $R/tools/wall_height.py $V/out $e > height_$e.txt 2>&1; $PY $N/wallcheck.py $V/out $e > wall_$e.txt 2>/dev/null; $PY $N/moved91.py $V/out $e 8 > moved_$e.txt 2>&1
$PY $R/tools/right_play.py out ../code_test/data/tba $e > right_$e.txt 2>&1; $PY $R/tools/sheet6.py $V/out $e $V/sheet_$e.jpg 8 > sheet_$e.txt 2>&1
echo "$(ls out/${e}_*/calibration.json | wc -l) fitted" > FIT_DONE_$e; cat FIT_DONE_$e
