#!/bin/bash
# bumper_set.sh ROUND MATCH...: draw part ROUND of each match's bumper set on the home PC, alone on the card and under the shared lock.
# Sets lie in ~/frc-synth/jobs/bset/<match>/ (part<r>.json, part<r>.txt, tags, surfaces). Two workers take the matches in turn, so that one
# loads while the other draws; the second one gives up its match when memory runs low. A card error stops everything for good: no retry.
r=$1; shift; LOCK=$HOME/frc-cmp-lock; TOP=$HOME/frc-synth/jobs/bset; BA=$HOME/frc-synth/tools/ba-amd; STOP=$HOME/frc-synth/BUMPERS_STOP; Q=$TOP/queue$r
[ -e $STOP ] && { echo "stopped earlier: $(cat $STOP)"; exit 5; }
for t in $(seq 1 1440); do mkdir $LOCK 2>/dev/null && break; [ $t = 1440 ] && { echo "no turn in two hours"; exit 7; }; sleep 5; done
echo "simulated bumper pictures round $r, side session (render), about 30 minutes, $(date -Is)" > $LOCK/bumper-set
W=; quit() { for s in a b; do $BA --session bumpers$s session.shutdown >/dev/null 2>&1; done; }
release() { [ -n "$W" ] && kill $W 2>/dev/null; quit; [ -f $LOCK/bumper-set ] && rm -f $LOCK/bumper-set && rmdir $LOCK; echo "released $(date +%T)"; }
trap release EXIT; trap 'exit 143' TERM INT
stop() { echo "round $r: $1 $(date -Is)" | tee $STOP; }
free_mb() { free -m | awk 'NR==2{print $7}'; }
T0=$(date '+%Y-%m-%d %H:%M:%S')
faults() { journalctl -k --since "$T0" --no-pager 2>/dev/null | grep -ciE "amdgpu.*(page fault|gpu reset|ring .*timeout)"; }
echo '{"script_max_source_bytes":536870912}' > $TOP/baku.json; export BAKU_CONFIG=$TOP/baku.json; rm -rf $TOP/ENDED $TOP/ALONE $Q; mkdir $Q
( while sleep 2; do H=$(df --output=avail -m $HOME | tail -1); F=$(free_mb); echo "$(date +%T) card $(( $(cat /sys/class/drm/card*/device/mem_info_vram_used | head -1)/1048576 )) own $(( $(cat /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.current)/1048576 )) home $H free $F"
  if pgrep -f "[S]teamLaunch|[r]eaper.*AppId" >/dev/null || [ $H -lt 34500 ]; then echo "game or full disk: ending"; touch $TOP/ENDED; quit; fi
  if [ $F -lt 1500 ] && [ ! -e $TOP/ALONE ]; then echo "low memory: one worker from here on"; touch $TOP/ALONE; $BA --session bumpersb session.shutdown; fi; done ) > $TOP/watch$r.log 2>&1 & W=$!
echo "round $r from $(date +%T)"
draw() {                                                              # one match in one worker's session
  local w=$1 m=$2 JD=$TOP/$2 P t R; cd $JD || { stop "no set $m"; return 1; }
  [ -f part$r.json ] || { echo "$m has no part $r"; return 0; }
  for t in $(seq 1 60); do [ $(free_mb) -ge 6400 ] && break; [ $w = b ] && { [ -e $TOP/ALONE ] || [ $t = 9 ]; } && return 2; [ $t = 60 ] && { stop "too little memory for 20 minutes"; return 1; }; sleep 20; done
  mv part$r.json job.json; P=$(python3 -c 'import json;print(json.load(open("job.json"))["border_plan"]["percentage"])'); t=$(date +%s)
  nice -n 5 $BA --session bumpers$w script --timeout_ms 3000000 --max_objects 400000000 --max_strings 600000000 --max_heap_mb 8192 --root $JD --params "{\"job_dir\":\"$JD\",\"engine\":\"CYCLES\",\"device\":\"GPU\",\"samples\":16,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":$P,\"order\":\"sequence\",\"continuous\":true,\"frame_step\":3,\"vis_tick\":true,\"id_engine\":\"BLENDER_WORKBENCH\",\"bulk_keys\":true,\"cad_twin\":true,\"cad_split\":true,\"views\":false,\"save\":false,\"tag\":\"r$r\"}" - < $HOME/frc-synth/code/baku_render_bumpers.js > last_run.json 2>&1
  R=$?; $BA --session bumpers$w session.shutdown >/dev/null 2>&1; mv job.json part$r.json
  [ $(faults) -gt 0 ] && { stop "card error in the kernel log, at $m"; return 1; }
  [ -e $TOP/ENDED ] && { stop "a game started or the disk was full"; return 1; }
  if [ $R -ne 0 ]; then rm -rf render_r$r; [ $w = b ] && [ -e $TOP/ALONE ] && return 2; stop "$m ended with $R"; return 1; fi
  python3 - render_r$r part$r.txt <<'P' || { stop "$m: pictures missing"; return 1; }
import sys,os
d,l=sys.argv[1:]; idx=open(l).read().split(',')
for kind in ('beauty','id'):
    for k,i in enumerate(idx):
        t=2+3*k; have=[f for f in (f'{d}/{kind}/frame_{t:04d}.png',f'{d}/{kind}_b{t:05d}.png') if os.path.exists(f)]
        os.rename(have[0],f'{d}/{kind}_{int(i):05d}.png')
P
  rm -f part$r.json; touch render_r$r/DONE; echo "$m $(ls render_r$r/beauty_*.png | wc -l) pictures in $(( $(date +%s)-t )) s ($w)"
}
worker() {
  local w=$1 m e; shift
  while :; do
    m=; for x in "$@"; do [ -e $STOP ] && return 1; mkdir $Q/$x 2>/dev/null && { m=$x; break; }; done
    [ -z "$m" ] && return 0
    draw $w $m; e=$?; [ $e = 1 ] && { quit; return 1; }
    [ $e = 2 ] && { rmdir $Q/$m; echo "$m given back: low memory"; return 0; }
  done
}
worker a "$@" & A=$!; sleep 45; worker b "$@" & Z=$!                      # the second starts while the first draws
wait $A; a=$?; wait $Z; b=$?
[ $a = 0 ] && [ $b = 0 ] && { worker a "$@"; a=$?; }                      # whatever the second gave back after the first was done
[ $a = 0 ] && [ $b = 0 ] && [ ! -e $STOP ] || exit 4
echo "ALL DONE $(date +%T)"
