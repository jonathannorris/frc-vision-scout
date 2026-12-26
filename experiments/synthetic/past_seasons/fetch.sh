#!/bin/bash
# fetch.sh HOST DIR JOB N : bring a running job's WebP home as it appears, until done; into DIR/job/JOB/render_full
set -u; H=$1; D=$SYNTH_WORK/$2/job/$3/render_full; J=$2$3; mkdir -p $D
while true; do
  ok=$(ssh -o ConnectTimeout=20 $H "[ -f /root/blender/out/$J/done ] && echo done" </dev/null 2>/dev/null)
  rsync -a --exclude '*.t' --exclude done -e ssh $H:/root/blender/out/$J/ $D/ 2>/dev/null; r=$?
  n=$(ls $D/beauty 2>/dev/null | wc -l); echo "$(date +%H:%M) $n of $4"
  [ "$ok" = done ] && [ $r = 0 ] && [ $n -ge $4 ] && break
  [ "$ok" = done ] && [ $r = 0 ] && { echo "SHORT: $n of $4"; break; }
  sleep 240
done; date
