#!/bin/bash
# On the home PC (processor only, low priority, one match at a time unless JOBS is set): draw the 2D data overlay for a list of matches.
# Each finished video (1080p only, the owner's choice of 15 December 2026) is copied to the NAS, compared by md5
# and removed from the PC.
#   overlay_batch.sh <event video folder on the NAS> <NAS output folder under synthetic_20261212> <file tag> <match> ...
# Expects, in ~/frc-synth/overlay: data_overlay.py and one folder data_<match> per match holding the dashboard's
# frames.json and meta.json. The two runs of 15 December 2026 used this with fixed folder names.
cd ~/frc-synth/overlay || exit 1
VID="$HOME/nas/Backup/FRC 2026 Match Videos/$1"
DST="$HOME/nas/Backup/FRC Match Tracker Data/synthetic_20261212/$2"
TAG="$3"; shift 3
# Encoder and matches at once (experiment 77, docs/reviews/2026-12-19-video-overlay-performance.md), all optional:
#   ENCODER=   data_overlay.py --encoder; default its own: auto, HEVC (libx265, hvc1) on the PC. ENCODER=libx264 gives
#              the H.264 file of before. h264_vaapi uses the GPU: only while holding the GPU lock.
#   QUALITY=, PRESET=   --quality (CRF / QP / -q:v) and --preset; default data_overlay.py's own
#   JOBS=N     matches drawn at once (default 1); THREADS= encoder threads a match (default 6 when JOBS > 1, else
#              the encoder's own choice)
ENC=(); [ -n "${ENCODER:-}" ] && ENC+=(--encoder "$ENCODER"); [ -n "${QUALITY:-}" ] && ENC+=(--quality "$QUALITY")
[ -n "${PRESET:-}" ] && ENC+=(--preset "$PRESET")
JOBS="${JOBS:-1}"; THR="${THREADS:-}"; [ -z "$THR" ] && [ "$JOBS" -gt 1 ] && THR=6; [ -n "$THR" ] && ENC+=(--threads "$THR")
mkdir -p out "$DST"
: > batch.log
run_one() {
  local M="$1" f="${TAG}_$1_1080p.mp4" V="$VID/$1.mp4"; [ -f "$V" ] || V="$VID/$M.webm"
  if [ -e "$DST/$f" ]; then echo "$M $f already on the NAS, not drawn" >> batch.log; return; fi
  echo "$M start $(date +%T)" >> batch.log
  local s=$(date +%s)
  nice -n 19 ~/frc-train/venv/bin/python data_overlay.py --data "data_$M" --video "$V" --launches "${ENC[@]}" \
      --out-video "out/$f" > "run_$M.log" 2>&1
  local rc=$?
  echo "$M exit $rc $(( $(date +%s) - s )) s $(tail -1 run_$M.log)" >> batch.log
  [ $rc -eq 0 ] || return 0
  if [ -e "$DST/$f" ]; then echo "$M $f already on the NAS, kept here" >> batch.log; return; fi
  cp "out/$f" "$DST/$f"
  local a=$(md5sum < "out/$f") b=$(md5sum < "$DST/$f")
  if [ "$a" = "$b" ]; then echo "$M $f copied ${a%% *} $(stat -c %s "out/$f")" >> batch.log; rm "out/$f"; else echo "$M $f MD5 MISMATCH" >> batch.log; fi
}

for M in "$@"; do
  if [ "$JOBS" -le 1 ]; then run_one "$M"; continue; fi
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
  run_one "$M" &
done
wait
echo "done $(date +%T)" >> batch.log
