#!/bin/bash
# On the home PC (processor only, low priority, one match at a time): the bumper reader against the visual matcher on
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
mkdir -p out
log=batch.log; [ "$TRIAL" -gt 0 ] && log=trial.log
: > "$log"
for J in "$@"; do
  case "$J" in wat_qm10_v1|ham_qm47_v2) FIN=final_clockfix ;; *) FIN=final ;; esac
  V="$R/$J/render_match720/$FIN/broadcast.mp4"
  # the Championship-layout jobs (19 December) are in the batch24b folder
  [ -f "$V" ] || V="$NASD/synthetic_20261212/batch24b_renders/$J/render_match720/$FIN/broadcast.mp4"
  if [ ! -f "$V" ]; then echo "$J no video: $V" >> "$log"; continue; fi
  D="data/$J"; M=$(basename "$D"/A/*/)
  free=$(df --output=avail -k "$HOME" | tail -1)
  if [ "$free" -lt 4500000 ]; then echo "$J stop: only $((free / 1024)) MB free in the home folder" >> "$log"; break; fi
  if [ "$TRIAL" -gt 0 ]; then
    # the first <frames> frames: the video starts at match frame 0, so the cut's frame k is the tables' frame k
    nice -n 19 ffmpeg -loglevel error -y -i "$V" -frames:v "$TRIAL" -c:v libx264 -crf 12 -preset ultrafast -an \
        "out/trial_src_$J.mp4" || continue
    V="out/trial_src_$J.mp4"; f="trial_$J.mp4"
  else
    f="${TAG}_${J}_1080p.mp4"
    if [ -e "$DST/$f" ]; then echo "$J $f already on the NAS, not drawn" >> "$log"; continue; fi
  fi
  echo "$J start $(date +%T) video $FIN" >> "$log"
  ARGS=(--data "$D/A/$M" --compare "$D/B_reads/$M" --truth-a "$D/A.csv.gz" --truth-b "$D/B_reads_truth.csv.gz"
        --simulated "$J" --launches)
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
  [ $rc -eq 0 ] && [ "$TRIAL" -eq 0 ] || continue
  mkdir -p "$DST"
  cp "out/$f" "$DST/$f"
  a=$(md5sum < "out/$f"); b=$(md5sum < "$DST/$f")
  if [ "$a" = "$b" ]; then echo "$J $f copied ${a%% *} $(stat -c %s "out/$f")" >> "$log"; rm "out/$f"; else echo "$J $f MD5 MISMATCH" >> "$log"; fi
done
echo "done $(date +%T)" >> "$log"
