#!/bin/bash
# postjob86.sh: experiment 86, the CPU stages after the GPU chain (GPU hidden). 1. main run: track (alliance views in
# the tracker, strict) -> shots -> fuel -> figures -> export -> trim for all twelve, two matches at a time.
# 2. views-off run: a copy of the main run's folders, tracker only, alliance views off (FRC_VIEWS_TRACKER=0), for the
# on/off comparison. 3. a what-if run with the TRUE view cameras. Waits while the PC's load is 10 or more.
X=/home/deck/exp86_sim_truth_eval; cd $X
log() { echo "$(date +%T) $*" >> $X/logs/jobs.log; }
calm() { while [ "$(cut -d. -f1 /proc/loadavg)" -ge 10 ]; do sleep 30; done; }
ALL=$(cat scripts/all12.txt)   # batch takes its match list separated by spaces
for n in views detid1 detid2 detid3; do [ -f logs/$n.done ] || { log "post: $n not done, stopping"; exit 1; }; done
if [ ! -f logs/post_main.done ]; then
  calm; t0=$(date +%s)
  ( source scripts/env86.sh cpu
    python -m frc_vision_scout.batch run --matches $ALL --identity --identity-mode reader --from track --workers 2 \
        --threads-per-worker 2 --nas $X/empty_nas > logs/post_main.log 2>&1 ); rc=$?
  log "post main rc $rc wall $(( $(date +%s) - t0 )) s"; [ $rc = 0 ] && touch logs/post_main.done
fi
if [ ! -f logs/post_noviews.done ]; then
  R=$X/runs/noviews; mkdir -p $R/out $R/work $R/dash
  for m in $(cat scripts/all12.txt); do
    [ -d $R/out/$m ] || cp -r data/out/$m $R/out/$m
    [ -d $R/work/$m ] || { [ -d data/work/$m ] && cp -r data/work/$m $R/work/$m; }
  done
  [ -e $R/work/models ] || ln -s $X/data/work/models $R/work/models
  calm; t0=$(date +%s)
  ( export X86_OUT=$R/out X86_WORK=$R/work X86_DASH=$R/dash X86_VIEWS=0
    source scripts/env86.sh cpu
    python -m frc_vision_scout.batch run --matches $ALL --identity --identity-mode reader --from track --until track --workers 1 \
        --threads-per-worker 2 --nas $X/empty_nas > logs/post_noviews.log 2>&1 ); rc=$?
  log "post noviews rc $rc wall $(( $(date +%s) - t0 )) s"; [ $rc = 0 ] && touch logs/post_noviews.done
fi
# 3. WHAT-IF run: the same copy, but each view_cameras.json replaced by the package's TRUE view cameras
# (trueviews86.py), tracker only, alliance views on. Truth goes into the pipeline here: results are labelled what-if.
if [ ! -f logs/post_trueviews.done ]; then
  R=$X/runs/trueviews; mkdir -p $R/out $R/work $R/dash
  for m in $(cat scripts/all12.txt); do
    [ -d $R/out/$m ] || cp -r data/out/$m $R/out/$m
    [ -d $R/work/$m ] || { [ -d data/work/$m ] && cp -r data/work/$m $R/work/$m; }
  done
  [ -e $R/work/models ] || ln -s $X/data/work/models $R/work/models
  calm; t0=$(date +%s)
  ( export X86_OUT=$R/out X86_WORK=$R/work X86_DASH=$R/dash X86_VIEWS=1
    source scripts/env86.sh cpu
    python scripts/trueviews86.py $R/out > logs/trueviews_write.log 2>&1
    python -m frc_vision_scout.batch run --matches $ALL --identity --identity-mode reader --from track --until track --workers 1 \
        --threads-per-worker 2 --nas $X/empty_nas > logs/post_trueviews.log 2>&1 ); rc=$?
  log "post trueviews (what-if) rc $rc wall $(( $(date +%s) - t0 )) s"; [ $rc = 0 ] && touch logs/post_trueviews.done
fi
log "post chain done"
