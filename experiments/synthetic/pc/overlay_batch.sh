#!/bin/bash
# On the home PC (processor only, low priority, one match at a time): draw the 2D data overlay for a list of matches.
# Each finished pair is copied to the NAS, compared by md5 and removed from the PC.
#   overlay_batch.sh <event video folder on the NAS> <NAS output folder under synthetic_20261212> <file tag> <match> ...
# Expects, in ~/frc-synth/overlay: data_overlay.py and one folder data_<match> per match holding the dashboard's
# frames.json and meta.json. The two runs of 15 December 2026 used this with fixed folder names.
cd ~/frc-synth/overlay || exit 1
VID="$HOME/nas/Backup/FRC 2026 Match Videos/$1"
DST="$HOME/nas/Backup/FRC Match Tracker Data/synthetic_20261212/$2"
TAG="$3"; shift 3
mkdir -p out "$DST"
: > batch.log
for M in "$@"; do
  V="$VID/$M.mp4"; [ -f "$V" ] || V="$VID/$M.webm"
  echo "$M start $(date +%T)" >> batch.log
  nice -n 19 ~/frc-train/venv/bin/python data_overlay.py --data "data_$M" --video "$V" --launches \
      --out-video "out/${TAG}_${M}_1080p.mp4" --small "out/${TAG}_${M}_720p.mp4" > "run_$M.log" 2>&1
  rc=$?
  echo "$M exit $rc $(tail -1 run_$M.log)" >> batch.log
  [ $rc -eq 0 ] || continue
  for f in "${TAG}_${M}_1080p.mp4" "${TAG}_${M}_720p.mp4"; do
    if [ -e "$DST/$f" ]; then echo "$M $f already on the NAS, kept here" >> batch.log; continue; fi
    cp "out/$f" "$DST/$f"
    a=$(md5sum < "out/$f"); b=$(md5sum < "$DST/$f")
    if [ "$a" = "$b" ]; then echo "$M $f copied ${a%% *} $(stat -c %s "out/$f")" >> batch.log; rm "out/$f"; else echo "$M $f MD5 MISMATCH" >> batch.log; fi
  done
done
echo "done $(date +%T)" >> batch.log
