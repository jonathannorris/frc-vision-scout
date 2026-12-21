#!/bin/bash
# gpuwhatif86.sh: experiment 86, WHAT-IF run "trueviews" part 2. The identify stage is run again in runs/trueviews with
# the TRUE end-camera poses (whatif_site/sitecustomize.py), for the ten matches whose layout the identify stage reads
# end views from. GPU inference only, two short holds of the shared lock, then the CPU stages from track to trim
# (GPU hidden), then the tables. Any non-zero exit stops the chain.
X=/home/deck/exp86_sim_truth_eval; L=/home/deck/frc-cmp-lock; cd $X
log() { echo "$(date +%T) $*" >> $X/logs/jobs.log; }
game() { pgrep -af "[S]teamLaunch|[r]eaper.*AppId" | grep -q .; }
MINE=0
release() { [ $MINE = 1 ] && { rm -f $L/owner; rmdir $L; MINE=0; log "gpu lock released"; }; }
trap 'release' EXIT
trap 'exit 143' TERM INT
take() {
  while :; do
    while game; do log "wait: game"; sleep 60; done
    while [ "$(cut -d. -f1 /proc/loadavg)" -ge 10 ]; do sleep 30; done
    until mkdir $L 2>/dev/null; do sleep 20; done
    MINE=1; echo "exp86 sim truth eval ($1) $$ $(date +%FT%T)" > $L/owner
    if game; then release; sleep 60; else break; fi
  done
  log "gpu lock taken ($1)"
}
R=$X/runs/trueviews
export X86_OUT=$R/out X86_WORK=$R/work X86_DASH=$R/dash X86_VIEWS=1
SPLIT="2026simham_qm47 2026simnob_qm2 2026simtor_qm48 2026simwat_qm10 2026simwin_qm61 2026simbar_qm46 2026simwel_qm7 2026simcmp1_qm60 2026simcmp_f1m1"
M=($SPLIT)
i=0
for chunk in "${M[*]:0:5}" "${M[*]:5:4}"; do
  i=$((i+1)); name=whatif_id$i
  [ -f logs/$name.done ] && continue
  take $name; t0=$(date +%s)
  ( source scripts/env86.sh
    export PYTHONPATH=$X/scripts/whatif_site:$PYTHONPATH X86_TRUE_END_POSE=1
    timeout 900 python -m frc_vision_scout.batch run --matches $chunk --identity --identity-mode reader --from identify \
        --until identify --workers 1 --detect-cudnn off --nas $X/empty_nas > logs/$name.log 2>&1 ); rc=$?
  log "$name rc $rc wall $(( $(date +%s) - t0 )) s load $(cut -d' ' -f1 /proc/loadavg)"
  release
  [ $rc = 0 ] || { log "STOP: $name failed (rc $rc); no more GPU work"; exit 1; }
  touch logs/$name.done; sleep 75
done
log "what-if gpu holds done"
while [ "$(cut -d. -f1 /proc/loadavg)" -ge 10 ]; do sleep 30; done
( source scripts/env86.sh cpu
  python -m frc_vision_scout.batch run --matches $(cat scripts/all12.txt) --identity --identity-mode reader --from track \
      --workers 1 --threads-per-worker 2 --nas $X/empty_nas > logs/whatif_post.log 2>&1 ); rc=$?
log "what-if post (track..trim) rc $rc"
[ $rc = 0 ] || exit 1
bash scripts/scoreall86.sh trueviews > logs/scoreall_trueviews.log 2>&1
( source scripts/env86.sh cpu; python scripts/launch86.py --run trueviews > /dev/null; python scripts/reads86.py --run trueviews > /dev/null )
log "what-if chain done"
