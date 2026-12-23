#!/bin/bash
# photos.sh: on the PC, started beside the run by its service. An entry of queue.json with "hold": "GO_after_<event>" waits for the photos of that event of this run: once the
# event is finished, they become the library models/base_run_<event> (make_base.py), and the GO file lets the entry start. Stores of this run's events on other machines, put
# in stores/<event>, go into it too (the matcher takes only the events before a match's own, by date).
R=${FRC_REMATCH:-$HOME/frc-rematch}; C=$HOME/frc-rematch; PY=$HOME/frc-train/identity/venv/bin/python; export PYTHONPATH=$C/code/src PYTHONDONTWRITEBYTECODE=1
while :; do
  left=0
  for g in $($PY -c "import json;print(*sorted({e['hold'] for e in json.load(open('$R/queue.json'))['events'] if str(e.get('hold','')).startswith('GO_after_')}))"); do
    [ -e "$R/$g" ] && continue
    left=1; e=${g#GO_after_}; b=$R/models/base_run_$e
    $PY -c "import json,sys;sys.exit('$e' not in json.load(open('$R/state.json')).get('events_done',{}))" 2>/dev/null || continue
    rm -rf "$b.tmp"
    also=$(ls "$R/stores" 2>/dev/null | paste -sd, -)
    if $PY $C/tools/make_base.py "$R/data/work/library_match${also:+,$R/stores}" "$b.tmp" --events "$e${also:+,$also}" && [ "$(wc -l < "$b.tmp/library.csv")" -gt "${LEAST:-100}" ]; then
      rm -rf "$b"; mv "$b.tmp" "$b"; touch "$R/$g"; echo "$(date '+%F %T') $b made, $g given"
    else echo "$(date '+%F %T') no library from $e: its entries go on waiting"; sleep 600; fi
  done
  [ $left = 1 ] || exit 0
  sleep 20
done
