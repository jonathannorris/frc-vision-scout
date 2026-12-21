#!/bin/bash
# Experiment 86: every scoring table for one run.   bash scoreall86.sh [run name]   (no name = the main run)
# CPU only, one thread. Reads X/data (or X/runs/<run>) and X/truth; writes X/tables[/<run>].
X=${X86:-/home/deck/exp86_sim_truth_eval}; cd "$X" || exit 1
source scripts/env86.sh cpu
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
RUN=$1; R=""; [ -n "$RUN" ] && R="--run $RUN"
set -e
python scripts/score86.py $R
python scripts/agg86.py $R > /dev/null
if [ -z "$RUN" ]; then
  python scripts/cal86.py > logs/cal86.log
  python scripts/bar86.py > logs/bar86.log
  python scripts/truthonly86.py > /dev/null
  python scripts/launch86.py > /dev/null
  python scripts/reads86.py > /dev/null
  python scripts/views86.py > /dev/null
else
  python scripts/views86.py $R > /dev/null || echo "views86 $RUN failed"
fi
echo "$(date +%T) scoring done ${RUN:-main}" >> logs/jobs.log
