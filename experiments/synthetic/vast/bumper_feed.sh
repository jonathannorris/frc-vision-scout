#!/bin/bash
# on the Mac: BUMPERS=<folder> HOST=<alias> bumper_feed.sh PLAN_INDEX...: bring home and cut the pieces drawn on the rented machine, in the order of the plan; it writes no READY file: look at samples first
# vast_plan.json in the set's folder lists the parts, each a list of <match>-<piece>; index 0 is part 3 (0 to 2 had been given out for the home PC).
set -u -o pipefail; B=${BUMPERS:?folder of the bumper sets}; S=$B/${SET:-set2}; H=${HOST:?ssh alias of the machine}; Q=$(cd "$(dirname "$0")/../../.." && pwd); export TMPDIR=$B/tmp COPYFILE_DISABLE=1; T=/root/blender/b2
plan(){ python3 -c "import json;P=json.load(open('$S/vast_plan.json'));print(' '.join(P[$1]))"; }
for i in "$@"; do p=$((i+3)); U=$(plan $i); W=$S/work_$p; OUT=$S/part$(printf %02d $p); mkdir -p $W
  while :; do done_=$(ssh -o ConnectTimeout=15 $H "cd $T; ls -d */render_r/DONE */FAILED 2>/dev/null; [ -e ENDED ] && echo ENDED" 2>/dev/null); n=0; new=0; again=0
    for u in $U; do [ -d $W/$u/crops ] && { n=$((n+1)); continue; }
      echo "$done_" | grep -qx -- $u/FAILED && { echo "failed on the machine: $u"; mkdir -p $W/$u/crops; continue; }
      echo "$done_" | grep -qx -- $u/render_r/DONE || continue
      mkdir -p $W/$u; rsync -a $H:$T/$u/render_r/ $W/$u/render/ 2>/dev/null && [ $(ls $W/$u/render/beauty_*.png | wc -l) = $(tr ',' '\n' < $S/jobs/${u%-*}/part${u##*-}.txt | grep -c .) ] || { echo "copy failed $u, tried again"; again=1; continue; }
      $Q/.venv/bin/python $Q/experiments/synthetic/bumper_set.py cut --job $S/jobs/${u%-*} --render $W/$u/render --out $W/$u/tmp --seed $((p*20+n+31)) > $W/$u.log 2>&1 && mv $W/$u/tmp $W/$u/crops || { echo "CUT FAILED $p $u"; tail -3 $W/$u.log; exit 1; }
      ssh $H "rm -rf $T/$u/render_r/*.png $T/$u/part.json.gz" 2>/dev/null; [ -e $S/KEEP_RENDERS ] || rm -rf "$W/$u/render"; new=1; n=$((n+1)); done
    [ $n -ge $(echo $U | wc -w) ] && break; [ $new = 0 ] && { echo "$done_" | grep -qx ENDED && [ $again = 0 ] && { echo "drawing ended, part $p has $n pieces"; break; }; sleep 10; }; done
  [ $n = 0 ] && { rm -rf "$W"; continue; }
  [ ! -e $OUT ] || { echo "$OUT is there already, the pieces stay in $W"; exit 1; }
  rm -rf "$OUT.new"; mkdir -p $OUT.new $S/sheets; for u in $U; do [ -f $W/$u/crops/labels.jsonl ] || continue
    cp $W/$u/crops/*.png $OUT.new/ && cat $W/$u/crops/labels.jsonl >> $OUT.new/labels.jsonl && cp $W/$u/crops/sheet.jpg $S/sheets/${p}_$u.jpg || { echo "COPY FAILED $p $u, the pieces stay in $W"; exit 1; }; done
  # the renders are gone by now: the pieces go only when every picture and label has arrived
  a=$(cat $W/*/crops/labels.jsonl | wc -l); [ $a -gt 0 ] && [ $a = $(wc -l < $OUT.new/labels.jsonl) ] && [ $a = $(ls $OUT.new | grep -c 'png$') ] && mv $OUT.new $OUT || { echo "PART $p IS NOT WHOLE, the pieces stay in $W"; exit 1; }
  echo "part $p: $n pieces, $(wc -l < $OUT/labels.jsonl) labels, $(ls $OUT | grep -c png) pictures $(date +%T)"; rm -rf "$W"; done; echo FEED END
