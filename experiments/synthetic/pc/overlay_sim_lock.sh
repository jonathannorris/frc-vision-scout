#!/bin/bash
# On the home PC: take the turn-taking lock folder (the main session's agents use it too), run the script named first
# with the remaining arguments (overlay_sim_batch.sh), release the lock. It waits as long as the lock is held and only
# ever removes the lock when its own marker file is inside. Same as overlay_compare_lock_batch.sh, for ~/frc-synth/overlay_sim.
#   systemd-run --user --collect --unit=overlay-sim ~/frc-synth/overlay_sim/overlay_sim_lock.sh \
#       ./overlay_sim_batch.sh <NAS folder> <tag> job [job ...]
LOCK=/home/deck/frc-cmp-lock
cd ~/frc-synth/overlay_sim || exit 1
echo "waiting for the lock since $(date +%T)" > lock.log
until mkdir "$LOCK" 2>/dev/null; do sleep 10; done
echo "overlay of simulated matches (reader vs matcher, truth marks), processor only, 1-2 minutes a match, $(date -Is)" > "$LOCK/overlay-sim"
release() { [ -f "$LOCK/overlay-sim" ] && rm -f "$LOCK/overlay-sim" && rmdir "$LOCK"; echo "released $(date +%T)" >> lock.log; }
trap release EXIT
trap 'exit 143' TERM INT
echo "took the lock $(date +%T)" >> lock.log
"$@"
