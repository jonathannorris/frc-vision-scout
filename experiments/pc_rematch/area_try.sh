#!/bin/bash
# area_try.sh <cap px> <match> ...: on the PC. The shots stage alone with another largest ball area, in copies under tmp/area_<cap>; "same" as cap repeats it with the queue's own setting (the control). Nothing of the event is touched.
cd $HOME/frc-rematch; C=$1; shift; T=$PWD/tmp/area_$C; mkdir -p $T/out $T/work; PY=$HOME/frc-train/identity/venv/bin/python
for m in "$@"; do rm -rf "$T/out/$m" "$T/work/$m"; cp -a data/out/$m $T/out/; mkdir -p $T/work/$m; cp -a data/work/$m/track data/work/$m/interlace.json $T/work/$m/ 2>/dev/null
  while [ $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) -lt 4000 ]; do sleep 10; done
  env FRC_NAS_DIR="${FRC_NAS_DIR:-$HOME/nas/Backup/FRC Match Tracker Data/videos_r2_2026}" FRC_OUT_DIR=$T/out FRC_WORK_DIR=$T/work PYTHONPATH=code_first/src OMP_NUM_THREADS=2 $([ $C = same ] || echo FRC_SHOTS_AREA_MAX=$C) $PY -m frc_vision_scout.shots --match $m > $T/$m.log 2>&1 || { echo "$m FAILED"; tail -3 $T/$m.log; }
  $PY - $m $C <<P
import csv,json,sys
m,c=sys.argv[1:]
for n,d in (("event","data/out"),(c,"$T/out")):
    r=list(csv.DictReader(open(f"{d}/{m}/launches.csv"))); h=[x["alliance"] for x in r if x["unassigned_reason"]=="human_player"]; s=json.load(open(f"{d}/{m}/shots_report.json"))["detection_stats"]
    print(m,n,"rows",len(r),"human red",h.count("red"),"blue",h.count("blue"),"blobs",s["blobs"],"tracklets",s["tracklets"],"fitted",s["fitted"],"rejected",s["rejected"],"flights",s["flights"],"cap",s.get("blob_area_auto"),flush=True)
P
done; echo AREA_DONE $(date +%T)
