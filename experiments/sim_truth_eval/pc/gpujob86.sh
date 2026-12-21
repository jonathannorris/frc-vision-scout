#!/bin/bash
# gpujob86.sh: experiment 86, the GPU steps (inference only) in short holds of the shared GPU lock
# (/home/deck/frc-cmp-lock; mkdir to take, removes only its own). Hold 1: the alliance-view pass for all twelve
# simulated matches. Holds 2-4: detect + identify (bumper reader alone) for four matches each. Between holds the
# lock is released for 75 s so the training agent's scoring can get in. Any non-zero exit or a hold over its time
# limit stops the chain (no more GPU work is started).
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
    while [ "$(cut -d. -f1 /proc/loadavg)" -ge 10 ]; do sleep 30; done   # the PC's load limit: wait under 10
    until mkdir $L 2>/dev/null; do sleep 20; done
    MINE=1; echo "exp86 sim truth eval ($1) $$ $(date +%FT%T)" > $L/owner
    if game; then release; sleep 60; else break; fi
  done
  log "gpu lock taken ($1)"
}
source scripts/env86.sh
M=($(cat scripts/all12.txt))   # the twelve keys (one line, separated by spaces)
ALL=$(IFS=,; echo "${M[*]}")   # views takes them separated by commas
hold() {   # name, time limit s, command...
  local name=$1 lim=$2; shift 2
  [ -f logs/$name.done ] && { log "$name already done"; return 0; }
  take $name; local t0=$(date +%s)
  timeout $lim "$@" > logs/$name.log 2>&1; local rc=$?
  log "$name rc $rc wall $(( $(date +%s) - t0 )) s load $(cut -d' ' -f1 /proc/loadavg)"
  release
  [ $rc = 0 ] || { log "STOP: $name failed (rc $rc); no more GPU work"; exit 1; }
  touch logs/$name.done; sleep 75
}
hold views 900 python -m frc_vision_scout.views --match $ALL
for i in 1 2 3; do   # four matches a hold; batch takes its match list separated by spaces
  chunk="${M[@]:$(( (i-1)*4 )):4}"
  hold detid$i 1200 python -m frc_vision_scout.batch run --matches $chunk --identity --identity-mode reader --until identify \
      --workers 1 --detect-cudnn off --nas $X/empty_nas
done
log "gpu chain done"
