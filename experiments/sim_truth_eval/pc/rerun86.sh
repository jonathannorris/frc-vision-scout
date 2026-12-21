#!/bin/bash
# rerun86.sh: one simulated match, whole pipeline and every score against truth, in one command. For a re-rendered
# video with the same truth (experiment 86).
#
#   scripts/rerun86.sh <sim key> <video.mp4> <run name> [--approve "who looked at the camera overlay"]
#
# Makes runs/<run name>/{videos,out,work,dash,tables} (nothing of the main run is touched), runs the pre stages on the
# CPU, stops for the camera-fit look unless --approve is given (the look is a judgment: it is never made here),
# takes the shared GPU lock for the view pass + detect + identify (one hold, about 3 minutes; waits while a game
# runs or the lock is held), then the CPU stages and the scoring scripts. Truth is read from truth/<sim key>/.
# Durham needs its hand picks: copy data/out/2026simosh_qm55/landmark_picks.json into the run's out folder first
# (the script does it when the file exists; the picks are tag corners in the picture, so check them on a new render).
set -u
X=/home/deck/exp86_sim_truth_eval; L=/home/deck/frc-cmp-lock; cd $X
m=$1; vid=$2; run=$3; who=""; [ "${4:-}" = "--approve" ] && who=$5
R=$X/runs/$run; mkdir -p $R/videos $R/out/$m $R/work $R/dash $R/tables $R/logs
[ -e $R/work/models ] || ln -s $X/data/work/models $R/work/models
cp -n "$vid" $R/videos/$m.mp4
[ -f $R/out/$m/landmark_picks.json ] || { [ -f data/out/$m/landmark_picks.json ] && cp data/out/$m/landmark_picks.json $R/out/$m/; }
export X86_OUT=$R/out X86_WORK=$R/work X86_DASH=$R/dash X86_TABLES=$R/tables X86_VIDEOS=$R/videos
calm() { while [ "$(cut -d. -f1 /proc/loadavg)" -ge 10 ]; do sleep 30; done; }; calm
( source scripts/env86.sh cpu; python scripts/prep86.py $m >/dev/null
  python -m frc_vision_scout.batch run --matches $m --until calibration --workers 1 --nas $X/empty_nas ) > $R/logs/pre_$m.log 2>&1
if [ -n "$who" ]; then ( source scripts/env86.sh cpu; python -m frc_vision_scout.batch approve-calibration $m --by "$who" ) >> $R/logs/pre_$m.log 2>&1
else echo "look at $R/out/$m/calibration_overlay.png, then run again with --approve \"<who looked>\""; exit 2; fi
game() { pgrep -af "[S]teamLaunch|[r]eaper.*AppId" | grep -q .; }
while :; do   # the shared GPU lock: never while a game runs, one GPU job at a time, removes only its own lock
  while game; do sleep 60; done; calm
  until mkdir $L 2>/dev/null; do sleep 20; done
  echo "exp86 rerun $m $$ $(date +%FT%T)" > $L/owner
  if game; then rm -f $L/owner; rmdir $L; sleep 60; else break; fi
done
trap 'rm -f $L/owner; rmdir $L' EXIT
( source scripts/env86.sh gpu
  timeout 600 python -m frc_vision_scout.views --match $m &&
  timeout 900 python -m frc_vision_scout.batch run --matches $m --identity --identity-mode reader --until identify --workers 1 \
      --detect-cudnn off --nas $X/empty_nas ) > $R/logs/gpu_$m.log 2>&1; rc=$?
rm -f $L/owner; rmdir $L; trap - EXIT
[ $rc = 0 ] || { echo "GPU step failed (rc $rc): $R/logs/gpu_$m.log; no more GPU work"; exit 1; }
calm
( source scripts/env86.sh cpu
  python -m frc_vision_scout.batch run --matches $m --identity --identity-mode reader --from track --workers 1 --nas $X/empty_nas &&
  for s in cal86 bar86 score86 agg86 launch86 reads86 views86; do python scripts/$s.py $m || exit 1; done ) > $R/logs/post_$m.log 2>&1; rc=$?
[ $rc = 0 ] || { echo "CPU stages or scoring failed (rc $rc): $R/logs/post_$m.log"; exit 1; }
echo "done: tables in $R/tables (summary.json, launch_summary.json, reads_summary.json, calibration.csv, ...), logs in $R/logs"
