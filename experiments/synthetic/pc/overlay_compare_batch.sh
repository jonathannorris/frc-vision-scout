#!/bin/bash
# On the home PC (processor only, low priority, one match at a time): draw the bumper-against-visual comparison overlay
# (data_overlay.py --compare) for matches of experiment 56, one 1080p video a match. Each finished video is copied to
# the NAS, compared by md5 and removed from the PC. A video already on the NAS is never overwritten.
#   overlay_compare_batch.sh <NAS output folder under "FRC Match Tracker Data"> <file tag> [match ...]
# With no match given, every match in the experiment's tables/manifest.csv. The exports, the video paths and
# differences.csv are read from the experiment's NAS folder; nothing is written there.
# Expects data_overlay.py in ~/frc-synth/overlay_compare. Run it through overlay_compare_lock_batch.sh (the lock).
cd ~/frc-synth/overlay_compare || exit 1
PY=~/frc-train/venv/bin/python
NASD="$HOME/nas/Backup/FRC Match Tracker Data"
X="$NASD/exp56_matcher_v2_20261218"
DST="$NASD/$1"
TAG="$2"; shift 2
MATCHES=("$@")
[ ${#MATCHES[@]} -gt 0 ] || mapfile -t MATCHES < <($PY -c "import csv,sys; [print(r['match']) for r in csv.DictReader(open(sys.argv[1]))]" "$X/tables/manifest.csv")
mkdir -p out "$DST"
: > batch.log
for M in "${MATCHES[@]}"; do
  f="${TAG}_${M}_1080p.mp4"
  if [ -e "$DST/$f" ]; then echo "$M $f already on the NAS, not drawn" >> batch.log; continue; fi
  free=$(df --output=avail -k "$HOME" | tail -1)
  if [ "$free" -lt 4500000 ]; then echo "$M stop: only $((free / 1024)) MB free in the home folder" >> batch.log; break; fi
  V=$($PY -c "import csv,sys; print(next(r['video_pc'] for r in csv.DictReader(open(sys.argv[1])) if r['match'] == sys.argv[2]))" "$X/tables/manifest.csv" "$M")
  if [ ! -f "$V" ]; then echo "$M no video: $V" >> batch.log; continue; fi
  echo "$M start $(date +%T)" >> batch.log
  s=$(date +%s)
  nice -n 19 $PY data_overlay.py --data "$X/out_bumper/dashboard/$M" --compare "$X/out_visual/dashboard/$M" \
      --differences "$X/tables/differences.csv" --launches --video "$V" --out-video "out/$f" > "run_$M.log" 2>&1
  rc=$?
  echo "$M exit $rc $(( $(date +%s) - s )) s $(tail -1 run_$M.log)" >> batch.log
  [ $rc -eq 0 ] || continue
  cp "out/$f" "$DST/$f"
  a=$(md5sum < "out/$f"); b=$(md5sum < "$DST/$f")
  if [ "$a" = "$b" ]; then echo "$M $f copied ${a%% *} $(stat -c %s "out/$f")" >> batch.log; rm "out/$f"; else echo "$M $f MD5 MISMATCH" >> batch.log; fi
done
echo "done $(date +%T)" >> batch.log
