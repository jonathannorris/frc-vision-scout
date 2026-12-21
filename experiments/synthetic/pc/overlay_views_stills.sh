#!/bin/bash
# On the home PC (processor only, lowest priority, cores 12-15): comparison stills (JPEG, 1080p) of experiment 81's two
# trackers, a few seeks each, no whole decode. --data is the export with the alliance cameras (side A), --compare the
# field-view-only export (side F); data_overlay.py --side-a / --side-b name them.
#   overlay_views_stills.sh <output folder> <match>:<frame>,<frame> [<match>:<frames> ...]
# Expects, in ~/frc-synth/overlay_views: code/data_overlay.py, exports/looks/<match>/ and exports/field_only/<match>/
# (meta.json + frames.json, copied from exp81's staged_looks and staged_field_only).
# EXPORTS=<folder> and MODE=plain as in overlay_views_batch.sh; the video comes from the match's own event folder.
cd ~/frc-synth/overlay_views || exit 1
PY=~/frc-train/venv/bin/python
VROOT="$HOME/nas/Backup/FRC 2026 Match Videos"
EXP="${EXPORTS:-exports}"; MODE="${MODE:-compare}"
OUT="$1"; shift
mkdir -p "$OUT"
for spec in "$@"; do
  M="${spec%%:*}"; FR="${spec#*:}"
  VD=$(ls -d "$VROOT/${M%%_*} - "* 2>/dev/null | head -1)
  V="$VD/$M.mp4"; [ -f "$V" ] || V="$VD/$M.webm"
  if [ ! -f "$V" ]; then echo "$M no video in $VD"; continue; fi
  CMP=(--compare "$EXP/field_only/$M" --side-a "A,with alliance cameras" --side-b "F,field view only")
  [ "$MODE" = plain ] && CMP=()
  s=$(date +%s%N)
  nice -n 19 taskset -c 12-15 $PY code/data_overlay.py --data "$EXP/looks/$M" "${CMP[@]}" --launches \
      --video "$V" --stills "$FR" --out "$OUT"
  echo "$M: $(( ($(date +%s%N) - s) / 1000000 )) ms for $(echo "$FR" | tr ',' '\n' | wc -l) stills"
done
