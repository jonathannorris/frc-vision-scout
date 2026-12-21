#!/bin/bash
# On the home PC (processor only, lowest priority, cores 12-15): comparison stills (JPEG, 1080p) of experiment 81's two
# trackers, a few seeks each, no whole decode. --data is the export with the alliance cameras (side A), --compare the
# field-view-only export (side F); data_overlay.py --side-a / --side-b name them.
#   overlay_views_stills.sh <output folder> <match>:<frame>,<frame> [<match>:<frames> ...]
# Expects, in ~/frc-synth/overlay_views: code/data_overlay.py, exports/looks/<match>/ and exports/field_only/<match>/
# (meta.json + frames.json, copied from exp81's staged_looks and staged_field_only).
cd ~/frc-synth/overlay_views || exit 1
PY=~/frc-train/venv/bin/python
VD="$HOME/nas/Backup/FRC 2026 Match Videos/2026oncmp2 - OPC - Technology"
OUT="$1"; shift
mkdir -p "$OUT"
for spec in "$@"; do
  M="${spec%%:*}"; FR="${spec#*:}"
  V="$VD/$M.mp4"; [ -f "$V" ] || V="$VD/$M.webm"
  if [ ! -f "$V" ]; then echo "$M no video in $VD"; continue; fi
  s=$(date +%s%N)
  nice -n 19 taskset -c 12-15 $PY code/data_overlay.py --data "exports/looks/$M" --compare "exports/field_only/$M" \
      --side-a "A,With alliance cameras" --side-b "F,Field view only" --launches --video "$V" --stills "$FR" --out "$OUT"
  echo "$M: $(( ($(date +%s%N) - s) / 1000000 )) ms for $(echo "$FR" | tr ',' '\n' | wc -l) stills"
done
