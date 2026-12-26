#!/bin/bash
# fin.sh DIR JOB FINISH RESPONSE N OUTNAME EXTRA... : finished frames -> one HEVC file DIR/out/OUTNAME
set -eu; D=$SYNTH_WORK/$1; S=$(cd "$(dirname "$0")/.." && pwd); P=$S/../../.venv/bin/python; O=$D/out/fin; J=$2; F=$3; R=$4; N=$5; OUT=$D/out/$6; shift 6
case $R in *cmptx*) CRF=${CRF:-24};; *) CRF=${CRF:-21};; esac; mkdir -p $O; date
for k in 0 1 2; do $P $S/$F --job $D/job/$J --tag full --whole --share $k 3 --marks $D/ref/marks --out $O --response $S/$R "$@" > $D/out/fin$k.log 2>&1 & done; wait
date; tail -qn 1 $D/out/fin?.log; n=$(find $O -name 'full_*.jpg' | wc -l); echo "$n pictures"; [ $n -eq $N ]
ffmpeg -v error -y -framerate 30 -i $O/full_%05d.jpg -vf scale=in_range=full:out_range=tv:out_color_matrix=bt709 -c:v libx265 -preset medium -crf $CRF -pix_fmt yuv420p -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -tag:v hvc1 -x265-params log-level=error:pools=6 -movflags +faststart $OUT
date; ls -la $OUT; ffprobe -v error -count_frames -select_streams v -show_entries stream=nb_read_frames,width,height,codec_name,r_frame_rate -of csv=p=0 $OUT
