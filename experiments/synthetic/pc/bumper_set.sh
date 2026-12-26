#!/bin/bash
# pc_set.sh NAME: draw one bumper set (its part0..3) on the home PC, alone on the card and under the shared lock. The first error stops everything: no retry.
N=$1; LOCK=$HOME/frc-cmp-lock; JD=$HOME/frc-synth/jobs/$N; cd $JD || exit 1; BA=$HOME/frc-synth/tools/ba-amd; S=bumpers
[ -e $HOME/frc-synth/BUMPERS_STOP ] && { echo "stopped earlier: $(cat $HOME/frc-synth/BUMPERS_STOP)"; exit 5; }
mkdir $LOCK 2>/dev/null || { echo "the lock is held: $(cat $LOCK/* 2>/dev/null)"; exit 7; }      # no waiting: the moment is agreed beforehand
echo "simulated bumper set $N, side session (render), about 30 minutes, $(date -Is)" > $LOCK/bumper-set
W=; release() { [ -n "$W" ] && kill $W 2>/dev/null; $BA --session $S session.shutdown >/dev/null 2>&1; [ -f $LOCK/bumper-set ] && rm -f $LOCK/bumper-set && rmdir $LOCK; echo "released $(date +%T)"; }
trap release EXIT; trap 'exit 143' TERM INT
stop() { echo "$N: $1 $(date -Is)" | tee $HOME/frc-synth/BUMPERS_STOP; exit 4; }
faults() { journalctl -k --since "$T0" --no-pager 2>/dev/null | grep -ciE "amdgpu.*(page fault|gpu reset|ring .*timeout)"; }
echo '{"script_max_source_bytes":536870912}' > baku.json; export BAKU_CONFIG=$JD/baku.json
T0=$(date '+%Y-%m-%d %H:%M:%S')
( while sleep 2; do H=$(df --output=avail -m $HOME | tail -1); echo "$(date +%T) card $(( $(cat /sys/class/drm/card*/device/mem_info_vram_used | head -1)/1048576 )) own $(( $(cat /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.current)/1048576 )) home $H"
  if pgrep -f "[S]teamLaunch|[r]eaper.*AppId" >/dev/null || [ $H -lt 34500 ]; then echo "game or full disk: ending"; touch $JD/ENDED; $BA --session $S session.shutdown; fi; done ) > watch.log 2>&1 & W=$!
mkdir -p render
for k in 0 1 2 3; do
  [ -f part$k.json ] && [ ! -e render/part$k.done ] || continue
  [ -e ENDED ] && stop "a game started or the disk was full"
  [ $(free -m | awk 'NR==2{print $7}') -lt 9000 ] && stop "too little memory"
  cp part$k.json job.json; P=$(python3 -c 'import json;print(json.load(open("job.json"))["border_plan"]["percentage"])'); echo "part $k from $(date +%T)"
  nice -n 5 $BA --session $S script --timeout_ms 3000000 --max_objects 400000000 --max_strings 600000000 --max_heap_mb 8192 --root $JD --params "{\"job_dir\":\"$JD\",\"engine\":\"CYCLES\",\"device\":\"GPU\",\"samples\":16,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":$P,\"order\":\"pass\",\"id_engine\":\"BLENDER_WORKBENCH\",\"bulk_keys\":true,\"cad_twin\":true,\"cad_split\":true,\"views\":false,\"save\":false,\"tag\":\"s$k\",\"frames\":[$(cat part$k.txt)]}" - < $HOME/frc-synth/code/baku_render_bumpers.js > last_run$k.json 2>&1
  R=$?; $BA --session $S session.shutdown >/dev/null 2>&1
  [ $(faults) -gt 0 ] && stop "card error in the kernel log"
  [ $R -eq 0 ] || stop "part $k ended with $R"
  mv render_s$k/*.png render/; cp render_s$k/timing.json render/timing.json; cp render_s$k/timing.json render/timing$k.json; rm -rf render_s$k part$k.json; touch render/part$k.done; echo "part $k done $(date +%T)"
done
rm -f job.json; echo ALL DONE
