#!/bin/bash
# first.sh <event> [12]: on the PC, started by "ctl first": first_matches.py one match at a time; each start waits until 4 GB of memory are available. Stops at the first match that fails.
R=$HOME/frc-rematch; PY=$HOME/frc-train/identity/venv/bin/python; E=$1; export PYTHONPATH=$R/code_first/src PYTHONDONTWRITEBYTECODE=1
$PY -c "import json,sys;sys.exit('$E' not in json.load(open('$R/state.json'))['events_done'])" || { echo "$E is not finished"; exit 1; }
for k in $(seq "${2:-12}"); do
  said=; while [ "$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)" -lt 4096 ]; do [ -n "$said" ] || echo "$(date +%T) waiting for 4 GB of memory"; said=1; sleep 15; done
  o=$($PY $R/code_first/experiments/vast_rematch/first_matches.py $R --code $R/code_first/src --events "$E" --at-once 1 --first "$k" 2>&1); echo "$(date +%T) $o"
  echo "$o" | tail -1 | grep -q ", 0 kept as they were" || { echo "STOPPED at number $k"; exit 1; }
done
echo "$(date +%T) $E: the first ${2:-12} done"
