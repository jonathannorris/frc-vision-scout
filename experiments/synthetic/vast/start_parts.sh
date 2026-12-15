#!/bin/sh
# on the rented machine: start a whole-match job as four parts at once, each in its own Baku session.
# ./start_parts.sh <job> <number of frames>     (setup.sh must have set gpu_slots to 4)
# Generalised from the script run on 14 December 2026 (four parts of 1,236 frames for a 4,943-frame match).
cd /root/blender
J=$1; N=$2; P=$(( (N + 3) / 4 ))
pkill ba-daemon; sleep 4
echo "daemons left: $(pgrep -c ba-daemon)"
rm -f jobs/$J/params.json jobs/$J/render_part*.start
rm -rf jobs/$J/render_part?
for k in 0 1 2 3; do
  A=$((k * P)); if [ $k -eq 3 ]; then B=$N; else B=$(((k + 1) * P)); fi
  nohup ./run_part.sh $J part$k $A $B > logs/run_part$k.out 2>&1 < /dev/null &
  sleep 1
done
sleep 20
pgrep -a ba-daemon | cut -c1-100
ls jobs/$J/
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader
