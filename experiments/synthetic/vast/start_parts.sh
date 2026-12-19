#!/bin/sh
# on the rented machine: start a whole-match job as four parts at once, each in its own Baku session.
# ./start_parts.sh <job> <number of frames> [number of parts, default 4]     (setup.sh must have set gpu_slots to 4)
# Generalised from the script run on 14 December 2026 (four parts of 1,236 frames for a 4,943-frame match).
# Options (18 December 2026 speed trials, data/work/synth_20261212/batch24/opt/OPT.md); unset, nothing changes:
#   a third argument other than 4 sets Baku's gpu_slots to that many parts
#   ONCE=1  build the scene once (keys written in bulk) and save it as jobs/<job>/scene.blend, then every part opens
#           it instead of building its own (about 97 s once instead of about 21 min in each of four parts)
#   MPS=1   start CUDA MPS before the parts, so their work shares the card at once instead of taking turns
#           (2.3 to 2.9 times the speed on an RTX 4090); stop it after the parts: echo quit | nvidia-cuda-mps-control
#   EXTRA='"vis_tick":true'  more params for every part (not the ONCE build); vis_tick stops the black balls
#           (trials of 18 Dec 2026 in data/work/synth_20261212/batch24/wave3/blackball/)
cd /root/blender
J=$1; N=$2; K=${3:-4}; P=$(( (N + K - 1) / K ))
pkill ba-daemon; sleep 4
echo "daemons left: $(pgrep -c ba-daemon)"
rm -f jobs/$J/params.json jobs/$J/render_part*.start
rm -rf jobs/$J/render_part?
if [ "$K" -ne 4 ]; then
  baku/current/bin/ba --session cfg config.set --gpu_slots $K --persist true >/dev/null 2>&1; baku/current/bin/ba --session cfg session.shutdown >/dev/null 2>&1
  echo "gpu_slots $K"
fi
if [ "$MPS" = 1 ]; then
  export CUDA_MPS_PIPE_DIRECTORY=/tmp/nvidia-mps CUDA_MPS_LOG_DIRECTORY=/tmp/nvidia-mps-log
  mkdir -p $CUDA_MPS_PIPE_DIRECTORY $CUDA_MPS_LOG_DIRECTORY
  nvidia-cuda-mps-control -d && echo "MPS started"
fi
PART_EXTRA=$EXTRA
if [ "$ONCE" = 1 ]; then
  rm -f jobs/$J/scene.blend
  EXTRA='"save":true,"bulk_keys":true' ./run_part.sh $J build 0 0 > logs/run_build.out 2>&1 < /dev/null
  cat jobs/$J/render_build.done
  [ -f jobs/$J/scene.blend ] || { echo "no saved scene: see logs/run_build.json"; exit 1; }
  PART_EXTRA="${EXTRA:+$EXTRA,}\"open\":\"/root/blender/jobs/$J/scene.blend\""
fi
k=0
while [ $k -lt $K ]; do
  A=$((k * P)); if [ $k -eq $((K - 1)) ]; then B=$N; else B=$(((k + 1) * P)); fi
  EXTRA=$PART_EXTRA nohup ./run_part.sh $J part$k $A $B > logs/run_part$k.out 2>&1 < /dev/null &
  sleep 1
  k=$((k + 1))
done
sleep 20
pgrep -a ba-daemon | cut -c1-100
ls jobs/$J/
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader
