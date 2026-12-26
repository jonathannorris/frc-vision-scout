#!/bin/bash
# on the machine: remote_parts.sh JOB PARTS N EXTRA : the whole job in PARTS at once, sharing the card through MPS
cd /root/blender; J=$1; K=$2; N=$3; X=$4; P=$(( (N+K-1)/K ))
export CUDA_MPS_PIPE_DIRECTORY=/tmp/nvidia-mps CUDA_MPS_LOG_DIRECTORY=/tmp/nvidia-mps-log; mkdir -p $CUDA_MPS_PIPE_DIRECTORY $CUDA_MPS_LOG_DIRECTORY; nvidia-cuda-mps-control -d
export BAKU_CONFIG=/root/blender/logs/$J.baku.json; echo "{\"gpu_slots\":$K,\"max_gpu_sessions\":$K,\"gpu_min_free_mib\":0,\"script_max_source_bytes\":536870912}" > $BAKU_CONFIG
date +%s > logs/$J.start
for ((k=0;k<K;k++)); do a=$((k*P)); b=$(( (k+1)*P<N ? (k+1)*P : N )); rm -rf jobs/${J}p$k; cp -r jobs/$J jobs/${J}p$k; rm -rf jobs/${J}p$k/render_*
 TAG=w BAKU_VERSION=0.7.5 EXTRA="\"percentage\":${PCT:-67},\"view_percentage\":100,\"order\":\"sequence\",\"id\":false,\"samples\":16,\"frames\":null,\"frame_range\":[$a,$b],\"continuous\":true,\"people_instances\":true${X:+,$X}" nohup ./run_frames.sh ${J}p$k 0 > logs/${J}p$k.out 2>&1 < /dev/null &
done; wait; date +%s > logs/$J.end; echo quit | nvidia-cuda-mps-control
