#!/bin/bash
# Remote companion to run_part.sh. Start only new tags, sample the GPU and keep wall time.
# cd /root/blender && bash realism_range.sh job prefix lo hi parts
# Set BAKU_VERSION=0.7.5 for the side-by-side installation. Leave current on 0.5.1.
set -euo pipefail
cd /root/blender
job=$1; tag=$2; lo=$3; hi=$4; parts=$5
[[ $job =~ ^[a-z0-9_]+$ && $tag =~ ^[a-z0-9_]+$ && $lo =~ ^[0-9]+$ && $hi =~ ^[0-9]+$ && $parts =~ ^[1-6]$ ]]
(( hi - lo >= parts ))
dir=jobs/$job
base=logs/$tag
test -f "$dir/scene.blend"
test ! -e "$base.wall"
for ((k=0; k<parts; k++)); do
  test ! -e "$dir/render_$tag$k"
  test ! -e "$dir/render_$tag$k.done"
  test ! -e "logs/run_$tag$k.json"
done
avail=$(df -Pk . | tail -1 | awk '{print $4}')
(( avail > 5000000 + (hi - lo)*5500 ))
export CUDA_MPS_PIPE_DIRECTORY=/tmp/nvidia-mps CUDA_MPS_LOG_DIRECTORY=/tmp/nvidia-mps-log
mkdir -p "$CUDA_MPS_PIPE_DIRECTORY" "$CUDA_MPS_LOG_DIRECTORY"
nvidia-cuda-mps-control -d
trap 'echo quit | nvidia-cuda-mps-control' EXIT
# Baku has a persisted limit of four on the prepared image. Restore it on exit if changed.
slots() {
  baku/current/bin/ba --session cfgrealism config.set --gpu_slots "$1" --persist true >/dev/null
  baku/current/bin/ba --session cfgrealism session.shutdown >/dev/null
}
if [[ ${BAKU_VERSION:-0.5.1} == 0.7.5 ]]; then
  export BAKU_BIN=$PWD/baku/versions/0.7.5/bin/ba
  test -x "$BAKU_BIN"
  # Slots govern admission. A smaller resident limit also evicts workers
  # between passes. Use one private file per run, never persist this version.
  export BAKU_CONFIG=$PWD/$base.baku.json
  reserve=0
  if (( parts>5 )); then reserve=1200; fi
  (set -C; printf '{"gpu_slots":%d,"max_gpu_sessions":%d,"gpu_min_free_mib":%d}\n' \
    "$parts" "$parts" "$reserve" > "$BAKU_CONFIG")
  extra='"seq_via":"baku","native_optix":true'
else
  [[ ${BAKU_VERSION:-0.5.1} == 0.5.1 ]]
  if (( parts>4 )); then
    trap 'echo quit | nvidia-cuda-mps-control; slots 4' EXIT
    slots "$parts"
  fi
  extra='"require_optix":true'
fi
# Against shimmer: 16 samples in every camera, and the end cameras' robot IDs that finish.py steadies them by.
# Members of EXTRA come later and win.
extra=$extra',"field_aa":{"samples":16},"view_samples":16,"view_ids":true,"view_percentage":100'
# Those masks are drawn by Workbench through a straight lens and looked up through the real one afterwards.
extra=$extra',"view_id_engine":"BLENDER_WORKBENCH"'
extra=$extra',"vis_tick":true,"open":"/root/blender/jobs/'$job'/scene.blend"'
# Use a new tag for a fuel_guard.py retry. Reload Cycles each frame only on
# the suspect stretch. Keep motion blur and repeat the Workbench witness.
if [[ ${FRESH_FIELD:-0} == 1 ]]; then
  EXTRA="${EXTRA:+$EXTRA,}"'"views":false,"view_ids":false,"seq_persistent":false'
fi
date +%s.%N > "$base.wall"
for ((k=0; k<parts; k++)); do
  a=$(( lo+(hi-lo)*k/parts ))
  b=$(( lo+(hi-lo)*(k+1)/parts ))
  EXTRA="$extra${EXTRA:+,$EXTRA}" nohup ./run_part.sh "$job" "$tag$k" "$a" "$b" > "logs/run_$tag$k.out" 2>&1 </dev/null &
  # Five OptiX workers opening the scene at once failed with illegal memory
  # access (Daly, 21 December). Five seconds between starts fixed it.
  sleep "${STAGGER:-5}"
done
while true; do
  n=0
  for ((k=0; k<parts; k++)); do
    if [[ -s "$dir/render_$tag$k.done" ]]; then n=$((n+1)); fi
  done
  nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,power.draw --format=csv,nounits,noheader >> "$base.gpu"
  if (( n==parts )); then break; fi
  sleep 2
done
wait
for ((k=0; k<parts; k++)); do grep -q '^exit 0 ' "$dir/render_$tag$k.done" && python3 -B lens_masks.py "$dir/render_$tag$k"; done
date +%s.%N >> "$base.wall"
for ((k=0; k<parts; k++)); do
  cat "$dir/render_$tag$k.done"
  grep -q '^exit 0 ' "$dir/render_$tag$k.done"
done
echo success >> "$base.wall"
