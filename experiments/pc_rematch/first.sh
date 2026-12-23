#!/bin/bash
# first.sh <event or run> [12; 0: only the matches named without photos]: on the PC, started by "ctl first" once an event is finished. With the code in code_first: refuel.py (only matches whose fitted delay to the score bar was too narrow, made with
# code before f4a0f53), then first_matches.py for the first matches. One match at a time; each start waits until 4 GB of memory are available. Stops at the first thing that fails.
R=$HOME/frc-rematch; PY=$HOME/frc-train/identity/venv/bin/python; C=$R/code_first; X=$C/experiments/vast_rematch; E=$1; export PYTHONPATH=$C/src PYTHONDONTWRITEBYTECODE=1
room() { said=; while [ "$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)" -lt 4096 ]; do [ -n "$said" ] || echo "$(date +%T) waiting for 4 GB of memory"; said=1; sleep 15; done; }
$PY -c "import json,sys;sys.exit('$E' not in json.load(open('$R/state.json'))['events_done'])" || { echo "$E is not finished"; exit 1; }
echo "$(date '+%F %T') $E with $(cut -c1-7 $C/COMMIT)"; room
if [ -n "${REFUEL:-}" ]; then      # off: refuel.py as of 23 Dec 2026 exports without the fronts of the robots (no models folder linked); events run with f4a0f53 or later do not need it
  $PY $X/refuel.py $R --code $C/src --events "$E" --dry-run || exit 1
  $PY $X/refuel.py $R --code $C/src --events "$E" --at-once 1 || { echo "STOPPED: refuel"; exit 1; }
fi
for k in $(seq "${2:-12}") 0; do      # one by one; 0: then every other match that was named without photos (no_reference)
  if [ "$k" = 0 ]; then w=; else w=--only-first; fi
  grep -q only-first $X/first_matches.py || { [ "$k" != 0 ] || break; w=; }
  room; o=$($PY $X/first_matches.py $R --code $C/src --events "${E%%-*}" --at-once 1 --first "$k" $w 2>&1); echo "$(date +%T) $o"
  echo "$o" | tail -1 | grep -q ", 0 kept as they were" || { echo "STOPPED at number $k"; exit 1; }
done
echo "$(date '+%F %T') $E: all done"
