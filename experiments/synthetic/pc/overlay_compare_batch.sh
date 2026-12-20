#!/bin/bash
# On the home PC (processor only, low priority, one match at a time unless JOBS is set): draw the bumper-against-visual
# comparison overlay (data_overlay.py --compare) for matches of experiment 56, one 1080p video a match. Each finished
# video is copied to the NAS, compared by md5 and removed from the PC. A video already on the NAS is never overwritten.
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
  local M="$1" f="${TAG}_$1_1080p.mp4" free V s rc a b
  if [ -e "$DST/$f" ]; then echo "$M $f already on the NAS, not drawn" >> batch.log; return; fi
  free=$(df --output=avail -k "$HOME" | tail -1)
  if [ "$free" -lt 4500000 ]; then echo "$M stop: only $((free / 1024)) MB free in the home folder" >> batch.log; return 1; fi
  V=$($PY -c "import csv,sys; print(next(r['video_pc'] for r in csv.DictReader(open(sys.argv[1])) if r['match'] == sys.argv[2]))" "$X/tables/manifest.csv" "$M")
  if [ ! -f "$V" ]; then echo "$M no video: $V" >> batch.log; return; fi
  echo "$M start $(date +%T)" >> batch.log
  s=$(date +%s)
  nice -n 19 $PY data_overlay.py --data "$X/out_bumper/dashboard/$M" --compare "$X/out_visual/dashboard/$M" \
      --differences "$X/tables/differences.csv" --launches "${ENC[@]}" --video "$V" --out-video "out/$f" > "run_$M.log" 2>&1
  rc=$?
  echo "$M exit $rc $(( $(date +%s) - s )) s $(tail -1 run_$M.log)" >> batch.log
  [ $rc -eq 0 ] || return 0
  cp "out/$f" "$DST/$f"
  a=$(md5sum < "out/$f"); b=$(md5sum < "$DST/$f")
  if [ "$a" = "$b" ]; then echo "$M $f copied ${a%% *} $(stat -c %s "out/$f")" >> batch.log; rm "out/$f"; else echo "$M $f MD5 MISMATCH" >> batch.log; fi
}

for M in "${MATCHES[@]}"; do
  if [ "$JOBS" -le 1 ]; then run_one "$M" || break; continue; fi
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
  run_one "$M" &
done
wait
echo "done $(date +%T)" >> batch.log
