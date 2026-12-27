#!/bin/bash
# on the rented machine: bumper_draw.sh WORKERS [MAX]: draw the queued bumper pieces, WORKERS at a time, sharing the card; each piece once.
cd /root/blender; T=/root/blender/b2; K=$1; MAX=${2:-999}; BA=/root/blender/baku/versions/0.7.5/bin/ba; export BAKU_GPU=1
if [ "${MPS:-1}" = 1 ]; then export CUDA_MPS_PIPE_DIRECTORY=/tmp/mps-b CUDA_MPS_LOG_DIRECTORY=/tmp/mps-b-log; mkdir -p /tmp/mps-b /tmp/mps-b-log; nvidia-cuda-mps-control -d; fi
export BAKU_CONFIG=$T/baku.json; echo "{\"gpu_slots\":$((K+4)),\"max_gpu_sessions\":$((K+4)),\"gpu_min_free_mib\":0,\"script_max_source_bytes\":536870912}" > $BAKU_CONFIG; mkdir -p $T/taken
worker(){ w=$1; while [ ! -e $T/STOP ]; do m=; for x in $(cat $T/queue.txt); do mkdir $T/taken/$x 2>/dev/null && { m=$x; break; }; done
  [ -z "$m" ] && { [ -e $T/LAST ] && return; sleep 5; [ $MAX -lt 999 ] && return; continue; }
  JD=$T/$m; cd $JD; gunzip -c part.json.gz > job.json; P=$(python3 -c 'import json;print(json.load(open("job.json"))["border_plan"]["percentage"])'); t=$(date +%s)
  $BA --session vb$w script --timeout_ms 3000000 --max_objects 400000000 --max_strings 600000000 --max_heap_mb 12288 --root $JD --params "{\"job_dir\":\"$JD\",\"engine\":\"CYCLES\",\"device\":\"GPU\",\"samples\":16,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":$P,\"order\":\"sequence\",\"continuous\":true,\"frame_step\":3,\"vis_tick\":true,\"id_engine\":\"BLENDER_WORKBENCH\",\"bulk_keys\":true,\"cad_twin\":true,\"cad_split\":true,\"views\":false,\"save\":false,\"tag\":\"r\"}" - < /root/blender/baku_render_bumpers.js > last_run.json 2>&1
  R=$?; $BA --session vb$w session.shutdown >/dev/null 2>&1; rm -f job.json
  if [ $R = 0 ] && python3 - render_r part.txt <<'P'
import sys,os
d,l=sys.argv[1:]; idx=open(l).read().split(',')
for kind in ('beauty','id'):
    for k,i in enumerate(idx):
        t=2+3*k; have=[f for f in (f'{d}/{kind}/frame_{t:04d}.png',f'{d}/{kind}_b{t:05d}.png') if os.path.exists(f)]
        os.rename(have[0],f'{d}/{kind}_{int(i):05d}.png')
P
  then touch render_r/DONE; echo "$m $(ls render_r/beauty_*.png | wc -l) pictures in $(( $(date +%s)-t )) s ($w) $(date +%T)"; else touch FAILED; echo "$m FAILED $R"; fi
  MAX=$((MAX-1)); [ $MAX -le 0 ] && return; done; }
for ((k=0;k<K;k++)); do worker $k & sleep 15; done; wait; [ "${MPS:-1}" = 1 ] && echo quit | nvidia-cuda-mps-control; echo "DRAW END $(date +%T)"
