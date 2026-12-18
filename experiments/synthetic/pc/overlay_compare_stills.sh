#!/bin/bash
# On the home PC: comparison stills (JPEG, 1080p) for experiment 56's matches, a few seeks each, no whole decode.
#   overlay_compare_stills.sh <output folder> <match>:<frame>,<frame> [<match>:<frames> ...]
cd ~/frc-synth/overlay_compare || exit 1
PY=~/frc-train/venv/bin/python
X="$HOME/nas/Backup/FRC Match Tracker Data/exp56_matcher_v2_20261218"
OUT="$1"; shift
mkdir -p "$OUT"
for spec in "$@"; do
  M="${spec%%:*}"; FR="${spec#*:}"
  V=$($PY -c "import csv,sys; print(next(r['video_pc'] for r in csv.DictReader(open(sys.argv[1])) if r['match'] == sys.argv[2]))" "$X/tables/manifest.csv" "$M")
  nice -n 19 $PY data_overlay.py --data "$X/out_bumper/dashboard/$M" --compare "$X/out_visual/dashboard/$M" \
      --differences "$X/tables/differences.csv" --launches --video "$V" --stills "$FR" --out "$OUT"
done
