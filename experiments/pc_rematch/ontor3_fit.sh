#!/bin/bash
# the lost fits of 2026ontor qm7, qm9, qm11 (experiment 35's folder was deleted in the clean-up of 22 Dec): Humber's approved fits checked against these videos by the batch's own reuse rule. One process, no card.
. $HOME/frc-rematch/tools/venue_env.sh; V=$HOME/frc-rematch/ontor3; mkdir -p $V/out $V/work $V/dash $V/tmp/mpl; [ -e $V/work/models ] || ln -s $R/data/work/models $V/work/models
export PYTHONPATH=$R/code_first/src FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work FRC_DASH_DIR=$V/dash FRC_MATCHER_LIBRARY=$V/work/library_match TMPDIR=$V/tmp MPLCONFIGDIR=$V/tmp/mpl; cd $V
for q in qm8 qm23 sf3m1; do [ -d out/2026ontor_$q ] || cp -r $R/seeds/2026ontor/2026ontor_$q out/; done
$PY -m frc_vision_scout.batch prepare 2026ontor > prepare.log 2>&1; ls out | wc -l; tail -3 prepare.log
exec $PY -m frc_vision_scout.batch run --identity --until calibration --workers 1 --threads-per-worker 1 --max-auto-calibrations 0 --matches 2026ontor_qm7 2026ontor_qm9 2026ontor_qm11
