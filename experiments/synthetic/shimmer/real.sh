#!/bin/bash
# Local only. Seek using the video start relative to the audio.
set -eu
VIDEOS="${FRC_SHARE_DIR:-$HOME/nas/Backup}/FRC 2026 Match Videos"
for key in wat bar; do
  if [[ $key == wat ]]; then
    video="$VIDEOS/2026onwat - University of Waterloo/2026onwat_qm10.mp4"
    # index 1770 + 251, plus 1/30
    seek=67.39999
    filter=crop=1920:540:0:0
  else
    video="$VIDEOS/2026onbar - Georgian College/2026onbar_qm46.mp4"
    # index 1770 + 169, plus 1/60
    seek=64.64999
    filter="crop=1920:540:0:0,select=not(mod(n\\,2)),setpts=N/30/TB"
  fi
  ffmpeg -loglevel error -nostdin -threads 1 -ss "$seek" -i "$video" -vf "$filter" -r 30 -frames:v 120 -pix_fmt yuv420p -threads 1 -c:v ffv1 -y "$W/${key}_real.mkv"
done
