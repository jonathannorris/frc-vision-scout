#!/bin/bash
# On the home PC (processor only, one match at a time): draw experiment 81's comparison overlay, the tracker with the
# alliance cameras (side A, --data) against the field-view-only tracker (side F, --compare), one 1080p video a match
# (data_overlay.py --side-a / --side-b, default encoder: HEVC, libx265). Each finished video is copied to the NAS,
# compared by md5 and removed from the PC. A video already on the NAS is never overwritten.
#   overlay_views_batch.sh <NAS output folder under "FRC Match Tracker Data"> <file tag> [match ...]
# No match given: every match in exports/looks/. Priority and cores are set outside, by the caller, e.g.
#   systemd-run --user --collect --unit=overlay-views nice -n 19 taskset -c 12-15 \
#       ~/frc-synth/overlay_views/overlay_views_batch.sh overlay_views_compare_20261220 viewscompare_v2
# (the redraw of 20 December evening, slim two-line strip; the first set, tag viewscompare, had the full legend)
# Expects, in ~/frc-synth/overlay_views: code/data_overlay.py, exports/looks/<match>/ and exports/field_only/<match>/
# (meta.json + frames.json, copied from exp81's staged_looks and staged_field_only). Log: batch.log, run_<match>.log.
# ENCODER=, QUALITY=, PRESET=, THREADS= pass through to data_overlay.py as in overlay_compare_batch.sh.
# From 21 December (team 610's 35 district matches, experiment 80), two more settings in the environment:
#   EXPORTS=<folder>  take the exports from <folder>/looks and <folder>/field_only instead of exports/ (the
#                     district set: exports_district, copied from exp80's staged and staged_field_only)
#   MODE=plain        draw the plain overlay of <folder>/looks/<match> (no --compare), as overlay_batch.sh does
# The match video is looked up in the NAS folder of the match's own event ("<event key> - <name>").
#   VIDEOS=<pattern>  take the video from this path instead, with %M for the match key (simulated matches, whose
#                     videos are not in the NAS event folders), e.g. VIDEOS="$HOME/x/runs/s16_%M/videos/%M.mp4"
cd ~/frc-synth/overlay_views || exit 1
PY=~/frc-train/venv/bin/python
VROOT="$HOME/nas/Backup/FRC 2026 Match Videos"
EXP="${EXPORTS:-exports}"; MODE="${MODE:-compare}"
DST="$HOME/nas/Backup/FRC Match Tracker Data/$1"
TAG="$2"; shift 2
MATCHES=("$@")
[ ${#MATCHES[@]} -gt 0 ] || mapfile -t MATCHES < <(ls "$EXP/looks")
ENC=(); [ -n "${ENCODER:-}" ] && ENC+=(--encoder "$ENCODER"); [ -n "${QUALITY:-}" ] && ENC+=(--quality "$QUALITY")
[ -n "${PRESET:-}" ] && ENC+=(--preset "$PRESET"); [ -n "${THREADS:-}" ] && ENC+=(--threads "$THREADS")
mkdir -p out "$DST"
echo "start $(date +%T) ${#MATCHES[@]} matches, $MODE, from $EXP -> $DST" >> batch.log
for M in "${MATCHES[@]}"; do
  f="${TAG}_${M}_1080p.mp4"
  if [ -e "$DST/$f" ]; then echo "$M $f already on the NAS, not drawn" >> batch.log; continue; fi
  free=$(df --output=avail -k "$HOME" | tail -1)
  if [ "$free" -lt 4500000 ]; then echo "$M stop: only $((free / 1024)) MB free in the home folder" >> batch.log; break; fi
  VD=$(ls -d "$VROOT/${M%%_*} - "* 2>/dev/null | head -1)
  V="$VD/$M.mp4"; [ -f "$V" ] || V="$VD/$M.webm"
  [ -n "${VIDEOS:-}" ] && V="${VIDEOS//%M/$M}"
  if [ ! -f "$V" ]; then echo "$M no video in $VD" >> batch.log; continue; fi
  CMP=(--compare "$EXP/field_only/$M" --side-a "A,with alliance cameras" --side-b "F,field view only")
  [ "$MODE" = plain ] && CMP=()
  echo "$M start $(date +%T)" >> batch.log
  s=$(date +%s)
  $PY code/data_overlay.py --data "$EXP/looks/$M" "${CMP[@]}" --launches "${ENC[@]}" \
      --video "$V" --out-video "out/$f" > "run_$M.log" 2>&1
  rc=$?
  echo "$M exit $rc $(( $(date +%s) - s )) s $(tail -1 run_$M.log)" >> batch.log
  [ $rc -eq 0 ] || continue
  if [ -e "$DST/$f" ]; then echo "$M $f appeared on the NAS meanwhile, not copied" >> batch.log; continue; fi
  cp "out/$f" "$DST/$f"
  a=$(md5sum < "out/$f"); b=$(md5sum < "$DST/$f")
  if [ "$a" = "$b" ]; then echo "$M $f copied ${a%% *} $(stat -c %s "out/$f")" >> batch.log; rm "out/$f"
  else echo "$M $f MD5 MISMATCH" >> batch.log; fi
done
echo "done $(date +%T)" >> batch.log
