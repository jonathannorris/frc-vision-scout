#!/bin/bash
# On the home PC (processor only, low priority, one match at a time unless JOBS is set): the bumper reader against the visual matcher on
# the simulated matches of 18 December (experiment 64), with each name marked right or wrong by truth
# (data_overlay.py --compare --truth-a --truth-b --simulated). One 1080p video a job, drawn on the job's broadcast.mp4.
# Each finished video is copied to the NAS, compared by md5 and removed from the PC; a video already on the NAS is
# never overwritten.
#   overlay_sim_batch.sh <NAS output folder under "FRC Match Tracker Data"> <file tag> job [job ...]
#   overlay_sim_batch.sh --trial <frames> job          (first <frames> frames only, into out/, timed; nothing to the NAS)
# Expects in ~/frc-synth/overlay_sim: data_overlay.py, and data/<job>/ as copied from the Mac (see NOTES.md of
# data/work/synth_20261212/sim_compare_20261218): A/<match>/ (side A export), B_reads/<match>/ (spliced side B export),
# A.csv.gz, B_reads_truth.csv.gz, and differences.csv (sim_differences.py: the stretches listed in the panel).
# Run it through overlay_sim_lock.sh (the lock).
cd ~/frc-synth/overlay_sim || exit 1
PY=~/frc-train/venv/bin/python
NASD="$HOME/nas/Backup/FRC Match Tracker Data"
R="$NASD/synthetic_20261212/batch24_renders"
TRIAL=0
if [ "$1" = "--trial" ]; then TRIAL="$2"; shift 2; else DST="$NASD/$1"; TAG="$2"; shift 2; fi
# Encoder and matches at once (experiment 77, docs/reviews/2026-12-19-video-overlay-performance.md), all optional:
#   ENCODER=   data_overlay.py --encoder; default its own: auto, HEVC (libx265, hvc1) on the PC. ENCODER=libx264 gives
#              the H.264 file of before. h264_vaapi uses the GPU: only while holding the GPU lock.
#   QUALITY=, PRESET=   --quality (CRF / QP / -q:v) and --preset; default data_overlay.py's own
#   JOBS=N     matches drawn at once (default 1); THREADS= encoder threads a match (default 6 when JOBS > 1, else
#              the encoder's own choice)
ENC=(); [ -n "${ENCODER:-}" ] && ENC+=(--encoder "$ENCODER"); [ -n "${QUALITY:-}" ] && ENC+=(--quality "$QUALITY")
[ -n "${PRESET:-}" ] && ENC+=(--preset "$PRESET")
JOBS="${JOBS:-1}"; THR="${THREADS:-}"; [ -z "$THR" ] && [ "$JOBS" -gt 1 ] && THR=6; [ -n "$THR" ] && ENC+=(--threads "$THR")
[ "$TRIAL" -gt 0 ] && JOBS=1                 # a trial is timed: one at a time
mkdir -p out
log=batch.log; [ "$TRIAL" -gt 0 ] && log=trial.log
: > "$log"
run_one() {
  local J="$1" FIN V D M free f ARGS s rc a b
  case "$J" in wat_qm10_v1|ham_qm47_v2) FIN=final_clockfix ;; *) FIN=final ;; esac
  V="$R/$J/render_match720/$FIN/broadcast.mp4"
  # the Championship-layout jobs (19 December) are in the batch24b folder
  [ -f "$V" ] || V="$NASD/synthetic_20261212/batch24b_renders/$J/render_match720/$FIN/broadcast.mp4"
  if [ ! -f "$V" ]; then echo "$J no video: $V" >> "$log"; return; fi
  D="data/$J"; M=$(basename "$D"/A/*/)
  free=$(df --output=avail -k "$HOME" | tail -1)
  if [ "$free" -lt 4500000 ]; then echo "$J stop: only $((free / 1024)) MB free in the home folder" >> "$log"; return 1; fi
  if [ "$TRIAL" -gt 0 ]; then
    # the first <frames> frames: the video starts at match frame 0, so the cut's frame k is the tables' frame k
    nice -n 19 ffmpeg -loglevel error -y -i "$V" -frames:v "$TRIAL" -c:v libx264 -crf 12 -preset ultrafast -an \
        "out/trial_src_$J.mp4" || return 0
    V="out/trial_src_$J.mp4"; f="trial_$J.mp4"
  else
    f="${TAG}_${J}_1080p.mp4"
    if [ -e "$DST/$f" ]; then echo "$J $f already on the NAS, not drawn" >> "$log"; return; fi
  fi
  echo "$J start $(date +%T) video $FIN" >> "$log"
  ARGS=(--data "$D/A/$M" --compare "$D/B_reads/$M" --truth-a "$D/A.csv.gz" --truth-b "$D/B_reads_truth.csv.gz"
        --simulated "$J" --launches "${ENC[@]}")
  [ -f "$D/differences.csv" ] && ARGS+=(--differences "$D/differences.csv")
  s=$(date +%s%N)
  nice -n 19 $PY data_overlay.py "${ARGS[@]}" --video "$V" --out-video "out/$f" > "run_$J.log" 2>&1
  rc=$?
  echo "$J exit $rc $(( ($(date +%s%N) - s) / 1000000 )) ms $(tail -1 run_$J.log)" >> "$log"
  if [ "$TRIAL" -gt 0 ]; then         # the fixed cost (reading the exports and tables, pairing every frame): one still
    s=$(date +%s%N)
    nice -n 19 $PY data_overlay.py "${ARGS[@]}" --video "$V" --stills 150 --out out/trial_still > /dev/null 2>&1
    echo "$J one still (fixed cost) exit $? $(( ($(date +%s%N) - s) / 1000000 )) ms" >> "$log"
  fi
  [ $rc -eq 0 ] && [ "$TRIAL" -eq 0 ] || return 0
  mkdir -p "$DST"
  cp "out/$f" "$DST/$f"
  a=$(md5sum < "out/$f"); b=$(md5sum < "$DST/$f")
  if [ "$a" = "$b" ]; then echo "$J $f copied ${a%% *} $(stat -c %s "out/$f")" >> "$log"; rm "out/$f"; else echo "$J $f MD5 MISMATCH" >> "$log"; fi
}

for J in "$@"; do
  if [ "$JOBS" -le 1 ]; then run_one "$J" || break; continue; fi
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
  run_one "$J" &
done
wait
echo "done $(date +%T)" >> "$log"
