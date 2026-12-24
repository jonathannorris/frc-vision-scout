#!/bin/bash
# beside_trials.sh <event> "<json>" "<json>" ...: on the PC, as a unit. One tune.json per group of the event, in order (the queue reads it when a group starts), and every 3 s in logs/trials.csv what the PC did:
# time, settings' number, staged matches, MB available, swap MB, anonymous MB of the run, load, processor %, card busy %, junction C, card memory C, card MB, the step, side units at work.
R=$HOME/frc-rematch; cd $R; E=$1; shift; T=("$@"); O=logs/trials.csv; G=/sys/fs/cgroup$(systemctl --user show -p ControlGroup --value frc-rematch); C=$(ls -d /sys/class/drm/card*/device | head -1); H=$(ls -d $C/hwmon/hwmon*)
lab() { for f in $H/temp*_label; do [ "$(cat $f)" = $1 ] && echo $(( $(cat ${f%_label}_input) / 1000 )); done; }; [ -e $O ] || echo "time,setting,staged,avail,swap,anon,load,cpu,card,junction,cardmem_c,vram,step,beside" > $O
i=0; cur=0; echo "${T[0]}" > tune.json.new; mv tune.json.new tune.json; echo "$(date '+%F %T') laid out next: ${T[0]}"; p=($(awk '/^cpu /{print $2+$3+$4+$6+$7+$8,$5}' /proc/stat))
while [ ! -e logs/trials_stop ]; do sleep 3
  s=$(python3 - "$i" <<P
import json,sys
s=json.load(open("$R/state.json")); q=json.load(open("$R/queue.json")); t=open("$R/tune.json").read().strip(); print(int(json.dumps(s.get("tuned"),sort_keys=True)==json.dumps(json.loads(t),sort_keys=True)),(s.get("step") or "none").replace(","," ").replace(" ","_"),int("$E" in s.get("events_done",{})))
P
); set -- $s; q=($(awk '/^cpu /{print $2+$3+$4+$6+$7+$8,$5}' /proc/stat)); b=$(( q[0]-p[0] )); w=$(( q[1]-p[1] )); p=(${q[@]})
  side=$(for u in $(systemctl --user list-units --state=active --plain --no-legend "frc-rematch-m*" "frc-rematch-refuel*" "exp*" "frc-past*" | cut -d' ' -f1 | grep -v memlog); do [ "$(systemctl --user show $u -p FreezerState --value)" = running ] && echo -n "${u%.service} "; done)
  echo "$(date +%T),$cur,$(ls staged/$E 2>/dev/null | wc -l),$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo),$(awk '/SwapTotal/{t=$2}/SwapFree/{f=$2}END{print int((t-f)/1024)}' /proc/meminfo),$(awk '$1=="anon"{printf "%d",$2/1048576}' $G/memory.stat 2>/dev/null),$(cut -d' ' -f1 /proc/loadavg),$(( 100*b/(b+w+1) )),$(cat $C/gpu_busy_percent),$(lab junction),$(lab mem),$(( $(cat $C/mem_info_vram_used)/1048576 )),$2,$side" >> $O
  [ "$3" = 1 ] && break
  # the group with setting i+1 has begun: from now on it is the running one, and the next is laid out
  if [ "$1" = 1 ] && [ $i -lt ${#T[@]} ]; then cur=$(python3 -c "import json,sys;print(json.loads(sys.argv[1])[\"n\"])" "${T[$i]}"); i=$((i+1)); echo "$(date '+%F %T') setting $cur runs"; [ $i -lt ${#T[@]} ] && { sleep 5; echo "${T[$i]}" > tune.json.new; mv tune.json.new tune.json; }; fi
done
echo "$(date '+%F %T') the log ends"
