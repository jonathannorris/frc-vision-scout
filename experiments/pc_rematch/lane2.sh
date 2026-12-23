#!/bin/bash
# lane2.sh: the guard of the second lane, a unit of its own (ctl lane2 ...). Starts ~/frc-rematch2 and stops it at once when the PC's memory gets short, another job takes the card, or either lane
# has noted a fault. The first lane is never touched. Starts it again when there is room; five stops for memory within an hour: it stays off.
A=$HOME/frc-rematch; B=$HOME/frc-rematch2; U=frc-rematch2; PY=$HOME/frc-train/identity/venv/bin/python; L=$HOME/frc-cmp-lock
MIN=${MIN_MB:-2550}; ROOM=${ROOM_MB:-7000}; low=(); mkdir -p $B/logs
swap() { awk '/SwapTotal/{t=$2}/SwapFree/{f=$2}END{print int((t-f)/1024)}' /proc/meminfo; }
lost() { grep -c "give way (only" $A/logs/queue.log; }      # steps the first lane lost for want of memory
avail() { awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo; }
say() { echo "$(date '+%F %T') $*"; }
foreign() { [ -e $L ] && ! grep -q "$A pid" $L/owner 2>/dev/null; }
off() { systemctl --user stop $U 2>/dev/null; }
trap 'off; exit 0' TERM INT
L0=$(lost)
while :; do
  until [ "$(avail)" -gt $ROOM ] && ! foreign; do sleep 3; done
  systemd-run --user --collect -q --unit=$U --nice=5 -p MemoryHigh=4800M -p MemoryMax=5600M -p MemorySwapMax=1500M -p CPUWeight=30 -p OOMPolicy=stop -p KillMode=control-group -p TimeoutStopSec=6 -E PYTHONPATH=$A/code/src -E PYTHONDONTWRITEBYTECODE=1 \
    -p "ExecStopPost=$PY -m frc_vision_scout.season_queue --root $B unlock" $PY -m frc_vision_scout.season_queue --root $B run; say "second lane started, $(avail) MB available"
  why=
  while systemctl --user -q is-active $U; do
    m=$(avail)
    if [ "$m" -lt $MIN ]; then why="memory: $m MB available"; break; fi
    if [ "$(swap)" -gt ${MAX_SWAP_MB:-5000} ]; then off; say "$(swap) MB of swap in use: the second lane stays off"; exit 1; fi
    if [ "$(lost)" -gt "$L0" ]; then off; say "the first lane lost a step for want of memory: the second lane stays off"; exit 1; fi
    if foreign; then sleep 0.5; foreign && { why="another job has the card"; break; }; fi
    if [ -e $A/HALTED ] || [ -e $B/HALTED ]; then off; say "a card fault is noted: the second lane stays off"; exit 1; fi
    if ! grep -q '"ahead_done": {}' $B/state.json 2>/dev/null && python3 -c "import json,sys;s,q=(json.load(open('$B/'+f)) for f in ('state.json','queue.json'));sys.exit(any(e['event'] not in s.get('ahead_done',{}) for e in q['events']))" 2>/dev/null; then off; say "finished"; exit 0; fi
    sleep 1
  done
  off; say "second lane stopped (${why:-it ended by itself})"
  [ -n "$why" ] || { tail -3 $B/logs/queue.log; exit 1; }
  case "$why" in memory*) t=$(date +%s); low+=($t); n=0; for x in "${low[@]}"; do [ $((t-x)) -lt 3600 ] && n=$((n+1)); done; [ $n -lt 5 ] || { say "five stops for memory within an hour: it stays off"; exit 1; } ;; esac
  sleep 20
done
