#!/bin/bash
# On the home PC: take the turn-taking lock folder (the main session's agents use it too), run the script named first
# with the remaining arguments (overlay_compare_batch.sh, or overlay_compare_stills.sh), release the lock. It waits as
# long as the lock is held and only ever removes the lock when its own marker file is inside.
#   systemd-run --user --collect --unit=overlay-compare ~/frc-synth/overlay_compare/overlay_compare_lock_batch.sh \
#       ./overlay_compare_batch.sh overlay_compare_20261218 compare [match ...]
LOCK=/home/deck/frc-cmp-lock
cd ~/frc-synth/overlay_compare || exit 1
echo "waiting for the lock since $(date +%T)" > lock.log
until mkdir "$LOCK" 2>/dev/null; do sleep 10; done
echo "overlay comparison (bumper vs visual), processor only, about 1-2 minutes a match, $(date -Is)" > "$LOCK/overlay-compare"
release() { [ -f "$LOCK/overlay-compare" ] && rm -f "$LOCK/overlay-compare" && rmdir "$LOCK"; echo "released $(date +%T)" >> lock.log; }
trap release EXIT
trap 'exit 143' TERM INT
echo "took the lock $(date +%T)" >> lock.log
"$@"
