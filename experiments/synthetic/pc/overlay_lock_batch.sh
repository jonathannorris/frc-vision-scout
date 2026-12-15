#!/bin/bash
# On the home PC: take the turn-taking lock folder (the main session's agents use it too), run overlay_batch.sh with
# the same arguments, release the lock. It waits as long as the lock is held and only ever removes the lock when its
# own marker file is inside.
#   systemd-run --user --collect --unit=synth-overlay ~/frc-synth/overlay/overlay_lock_batch.sh <args of overlay_batch.sh>
LOCK=/home/deck/frc-cmp-lock
cd ~/frc-synth/overlay || exit 1
echo "waiting for the lock since $(date +%T)" > lock.log
until mkdir "$LOCK" 2>/dev/null; do sleep 10; done
echo "synthetic-video side session: overlay videos, processor only, about a minute a match, $(date -Is)" > "$LOCK/synth-overlay"
release() { [ -f "$LOCK/synth-overlay" ] && rm -f "$LOCK/synth-overlay" && rmdir "$LOCK"; echo "released $(date +%T)" >> lock.log; }
trap release EXIT
trap 'exit 143' TERM INT
echo "took the lock $(date +%T)" >> lock.log
./overlay_batch.sh "$@"
