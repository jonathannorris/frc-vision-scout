#!/bin/bash
# box_colours.sh <event> [back | from <folder>]: on the PC, as a unit of its own (frc-rematch-colours). Matches of a finished event whose boxes have the wrong alliance colour (docs/pipeline.md), repaired in
# ~/frc-rematch/colour/<event> beside the queue:
#   1. box_colours --dry over the event; without a match to change it ends here
#   2. copies of those matches (out, work, export) and of the photo store; the colours that count are written into the copies
#   3. the tracker's pass without names and the matcher's pictures, in one hold of the card, taken in a pause of the queue
#   4. names, tracks, fuel and export (first_matches.py, no card); the photo store of these matches with the new results; and once more with it
# Nothing of the event is touched until "back": that puts the matches and the store in their places, the old ones go to colour/<event>/old. Look at a sample of the pieces and at the new names before.
# "from <folder>": an event that is live and archived: data/ and staged/ are read there (unpacked from the NAS) instead of in the queue's folder; its settings still come from queue.json; there is no "back".
# Code: ~/frc-rematch/code_first, or CODE=<folder>. The first thing that fails ends it.
set -e -o pipefail
R=$HOME/frc-rematch; cd "$R"; e=$1; K=$R/colour/$e; Q=$K/run; C=${CODE:-$R/code_first}; L=$HOME/frc-cmp-lock; PY=$HOME/frc-train/identity/venv/bin/python; export PYTHONDONTWRITEBYTECODE=1
say() { echo "$(date '+%F %T') $*"; }
F=$R; [ "$2" != from ] || F=$(readlink -f "$3")
[ -n "$e" ] && [ -d "$F/staged/$e" ] || { say "no finished event $e"; exit 1; }
settings() { $PY - "$1" "$e" <<P
import json,shlex,sys
q=json.load(open(sys.argv[1])); x=next(v for v in q["events"] if (v.get("run") or v["event"])==sys.argv[2])
for k,v in {**q["env"],**(x.get("env") or {})}.items():
    if k not in ("PATH","PYTHONPATH"): print(f"export {k}={shlex.quote(str(v))}")
P
}
use() { export FRC_OUT_DIR=$1/out FRC_WORK_DIR=$1/work FRC_DASH_DIR=$1/dash FRC_MATCHER_LIBRARY=$1/work/library_match PYTHONPATH=$C/src PATH=$HOME/frc-train/identity/venv/bin:$PATH; }
if [ "$2" = back ]; then
  [ -e "$K/DONE" ] && [ ! -e "$K/old" ] || { say "not finished, or back already"; exit 1; }
  mkdir -p "$K/old/out" "$K/old/work" "$K/old/staged"; mv "data/work/library_match/$e" "$K/old/library"; cp -a "$Q/data/work/library_match/$e" data/work/library_match/
  for m in $(cat "$K/matches"); do for p in "data/out out" "data/work work" "staged/$e staged"; do set -- $p; cp -a "$Q/$1/$m" "$1/.$m.new"; mv "$1/$m" "$K/old/$2/$m"; mv "$1/.$m.new" "$1/$m"; done; done
  say "$(wc -w < "$K/matches") matches and the photo store of $e are back in their places"; exit 0
fi
[ ! -e "$K" ] || { say "$K is there already"; exit 1; }
mkdir -p "$K"; S=$(settings queue.json); eval "$S"; use "$F/data"
$PY -m frc_vision_scout.box_colours --dry --match "$(ls "$F/staged/$e" | grep "^2026.*_" | paste -sd, -)" > "$K/dry.log"
grep ' pieces, ' "$K/dry.log" | grep -v ': 0 pieces' | cut -d: -f1 | paste -sd' ' - > "$K/matches" || true
M=$(cat "$K/matches"); [ -n "$M" ] || { say "$e: no box to change"; touch "$K/NOTHING"; exit 0; }; say "$e: $(wc -w <<< "$M") matches: $M"
mkdir -p "$Q"/data/{out,work,dash} "$Q/data/work/library_match" "$Q/staged/$e" "$Q/tmp" "$Q/logs"
for m in $M; do cp -a "$F/data/out/$m" "$Q/data/out/"; cp -a "$F/data/work/$m" "$Q/data/work/"; cp -a "$F/staged/$e/$m" "$Q/staged/$e/"; done
cp -a "$F/data/work/library_match/$e" "$Q/data/work/library_match/"; ln -s "$(readlink -f data/work/models)" "$Q/data/work/models"
$PY - "$e" "$Q" <<P
import json,sys
e,Q=sys.argv[1:]; q=json.load(open("queue.json")); q["events"]=[x for x in q["events"] if (x.get("run") or x["event"])==e]
json.dump(q,open(Q+"/queue.json","w"),indent=1); json.dump({"events_done":{e:"copy"},"packed":{}},open(Q+"/state.json","w"))
P
use "$Q/data"; export TMPDIR=$Q/tmp MPLCONFIGDIR=$Q/tmp/mpl YOLO_CONFIG_DIR=$Q/tmp/yolo PYTHONUNBUFFERED=1
$PY -m frc_vision_scout.box_colours --match "$(tr ' ' , <<< "$M")" > "$Q/logs/colours.log"
s=$(date '+%F %T'); T=$R/.lock-colours; rm -rf "$R/.lock-colours"; mkdir "$T"; echo "colour repair of $e (held by frc-rematch-colours, $s)" > "$T/owner"
until [ ! -e "$L" ] && mv -nT "$T" "$L" && grep -q frc-rematch-colours "$L/owner"; do sleep 0.2; done; say "card taken"
r=0; ( export FRC_VIEWS_TRACKER=0 FRC_KEEP_CROPS=0; timeout 1500 $PY -m frc_vision_scout.batch run --identity --from track_noreads --until match --workers 1 --detect-device cuda:0 --matches $M ) > "$Q/logs/card.log" 2>&1 || r=$?
grep -q frc-rematch-colours "$L/owner" && rm "$L/owner" && rmdir "$L"; say "card given back, exit $r"
if journalctl -k --since "$s" --no-pager | grep -iE 'amdgpu.*(error|fault|reset|timeout|hang)'; then say "the kernel log names the card"; exit 1; fi
[ $r = 0 ]
finals() { rm -f "$Q/first/matches.csv"; PYTHONPATH=$C/src $PY "$C/experiments/vast_rematch/first_matches.py" "$Q" --code "$C/src" --events "${e%%-*}" --matches "$(tr ' ' , <<< "$M")" --at-once 2 --first 999 | tee "$Q/logs/finals.log"; grep -q ', 0 kept as they were' "$Q/logs/finals.log"; }
finals
$PY - "${e%%-*}" $M <<'P'
import os,sys
from pathlib import Path
from frc_vision_scout.identity_library import Store, library_update
ev,M=sys.argv[1],sys.argv[2:]; root=Path(os.environ["FRC_MATCHER_LIBRARY"]); model=[p.name for p in (root/ev).iterdir() if (p/"matches").is_dir()]; assert len(model)==1,model
S=Store(ev,model[0],root); os.environ["FRC_PHOTO_NUMBER_GUARD"]="on"
for m in [x for x in S.matches() if x in M]:
    r,A=S.record(m),S.load(m)[0]; library_update(m,S,bool(r["reader_ran"]),extra={k:r[k] for k in ("reader_ran","decision_library","seed_index") if k in r}); B=S.load(m)[0]
    print(m,"photos",dict(A.team.value_counts().sort_index()),">",dict(B.team.value_counts().sort_index()),flush=True)
P
finals; touch "$K/DONE"; say "done: $K; look at it$([ "$F" != "$R" ] || echo ", then: box_colours.sh $e back")"
