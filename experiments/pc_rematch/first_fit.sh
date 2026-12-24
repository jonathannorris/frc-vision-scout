#!/bin/bash
# first_fit.sh <event> <match> <folder> <code folder> [from]: match entries and the first automatic camera fit of one match (R2 videos, no card); running side jobs are frozen meanwhile
. $HOME/frc-rematch/tools/isr_env.sh; V=$R/$3; mkdir -p $V/out $V/work $V/dash $V/tmp/mpl; [ -e $V/work/models ] || ln -s $R/data/work/models $V/work/models
export PYTHONPATH=$R/$4/src FRC_OUT_DIR=$V/out FRC_WORK_DIR=$V/work FRC_DASH_DIR=$V/dash FRC_MATCHER_LIBRARY=$V/work/library_match TMPDIR=$V/tmp MPLCONFIGDIR=$V/tmp/mpl; cd $V
J=; for u in $(systemctl --user list-units --state=active --plain --no-legend "frc-rematch-micmp*" "frc-rematch-mrcmp*" "frc-rematch-fit*" | cut -d" " -f1); do systemctl --user -q is-active $u && [ "$(systemctl --user show $u -p FreezerState --value)" = running ] && { systemctl --user freeze $u; J="$J $u"; }; done; trap 'for u in $J; do systemctl --user thaw $u; done' EXIT
[ -e out/$2/match.json ] || { [ -e $R/$4/data/tba/event__$1__matches.json ] || cp $R/code_next/data/tba/event__$1*.json $R/$4/data/tba/; $PY -m frc_vision_scout.batch prepare $1 2>&1 | tail -1 | cut -c1-200; }
nice -n 19 $PY -m frc_vision_scout.batch run --identity ${5:+--from $5} --until calibration --workers 1 --threads-per-worker 2 --max-auto-calibrations 1 --matches $2 2>&1 | tail -4 | cut -c1-300
$PY -c "
import json;d=json.load(open('out/$2/status.json'));v=d['info']['video'];print(v.get('layout'),v.get('reason'),str(v.get('layout_search'))[:300]);print(json.load(open('out/$2/match.json')).get('broadcast'));import os;p='out/$2/overlay_summary.json';print(json.load(open(p)).get('final') if os.path.exists(p) else 'no bar read',json.load(open('out/$2/match.json'))['official'])"
