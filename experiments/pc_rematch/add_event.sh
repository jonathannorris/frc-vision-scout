#!/bin/bash
# add_event.sh <event> <commit> <after event> ['{"overlap_group": 4, "env": {...}}']: on the Mac. A further event for the PC's running plan, without disturbing the run: its starting files (made by
# season/houston.py of experiment 101: match entry, approved camera fit, landmarks), the code of that commit for the change after <after event>, and an entry at the end of plan.json / queue.json.
# The program reads it at that change (ctl boundary <after event>, armed here).
# Settings: FVS_PC, FVS_WORK (README.md).
set -euo pipefail
E=$1; C=$2; AFTER=$3; X=${4:-'{}'}; H=$(cd "$(dirname "$0")" && pwd); PC=${FVS_PC:-frc-pc}; S=${FVS_SEASON:-${FVS_WORK:-$(cd "$(dirname "$0")/../.." && pwd)/data/work}/exp101_vast_pipeline_20261222/season}; D=$S/seeds_houston/$E
[ -d "$D" ] || python3 "$S/houston.py" "$E"
n=$(ls -d "$D/$E"_* | wc -l | tr -d ' '); [ "$n" -gt 0 ]
COPYFILE_DISABLE=1 tar czf - --no-xattrs -C "$S/seeds_houston" "$E" | ssh -o BatchMode=yes "$PC" "E=$E; N=$n; "'set -e; cd ~/frc-rematch; [ ! -e seeds/$E ] || { echo "seeds/$E is there already"; exit 1; }
  rm -rf .seednew; mkdir .seednew; tar xzf - -C .seednew; [ "$(ls -d .seednew/$E/${E}_* | wc -l)" = "$N" ]; mv .seednew/$E seeds/$E; rmdir .seednew
  grep -v " seeds/$E/" SEEDS.sha256 > .s || true; find seeds/$E -type f | sort | xargs sha256sum >> .s; mv .s SEEDS.sha256; echo "$E: $N matches, starting files there"'
( cd "$S/seeds_houston" && find "$E" -type f | sort | xargs shasum -a 256 ) | sed 's#  #  seeds/#' | ssh -o BatchMode=yes "$PC" 'cd ~/frc-rematch && sha256sum --quiet -c - && echo "all equal to the Mac'"'"'s"'
[ -n "${ONLY_SEEDS:-}" ] && exit 0
bash "$H/push_code.sh" "$C" next
printf '%s' "$X" | ssh -o BatchMode=yes "$PC" "E=$E; A=$AFTER; "'set -e; cd ~/frc-rematch; cat > .extra.json; python3 - $E <<P
import json,os,sys
p=json.load(open("plan.json")); x=json.load(open(".extra.json")); assert all(e["event"]!=sys.argv[1] for e in p["events"]), "in the plan already"
p["events"].append({"event":sys.argv[1],"keep_folders":True,"env":{"FRC_DETECT_LAYOUT_WEIGHTS":"require"},**x}); open("plan.json.tmp","w").write(json.dumps(p,indent=1)); os.replace("plan.json.tmp","plan.json")
P
  rm .extra.json; cp queue.json queue.before_$E.json; ~/frc-train/identity/venv/bin/python tools/make_queue.py ~/frc-rematch plan.json; ./ctl boundary $A'
