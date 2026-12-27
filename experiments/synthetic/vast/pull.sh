#!/bin/zsh
# pull.sh <ssh alias> <job name> <render folder name>: the four parts' pictures straight onto the NAS into one folder,
# 8 parallel streams. Nothing else may list that folder meanwhile. Then the machine's checksum list and the parts'
# timing records, merged into the render folder's timing.json (finish.py needs the scale from it).
# Run on the Mac. As run on 14 December 2026, with the paths made relative to the repo; not re-run since.
A=$1; JN=$2; RN=$3
NAS="${NAS:-${FRC_SHARE_DIR:-$HOME/nas/Backup}/FRC Match Tracker Data}"
DST="$NAS/synthetic_20261212/$JN/$RN"
cd "${0:A:h}/../../.."
S=data/work/synth_20261212/$JN/vm_records; mkdir -p "$S" "$DST"
J=/root/blender/jobs/$JN
ssh $A "cd $J && ls render_part?/*.png > /root/blender/all.txt && cd /root/blender && split -n l/8 -d all.txt allpart_ && (cd $J && md5sum render_part?/*.png) > /root/blender/md5.txt && wc -l < all.txt" </dev/null 2>/dev/null
START=$(date +%s)
for k in 00 01 02 03 04 05 06 07; do
  ( ssh -o ServerAliveInterval=30 $A "cd $J && tar cf - -T /root/blender/allpart_$k" </dev/null 2>/dev/null | tar xf - --strip-components 1 -C "$DST"; echo "part $k exit $pipestatus" ) &
done
wait
scp -q $A:/root/blender/md5.txt $S/${JN}_md5.txt 2>/dev/null
for k in 0 1 2 3; do scp -q $A:$J/render_part$k/timing.json $S/${JN}_timing_part$k.json 2>/dev/null; scp -q $A:/root/blender/logs/run_part$k.json $S/${JN}_run_part$k.json 2>/dev/null; done
python3 - "$S" "$JN" "$DST" <<PYEOF
import json, sys
S, j, dst = sys.argv[1:4]
parts = [json.load(open(f"{S}/{j}_timing_part{k}.json")) for k in range(4)]
t = dict(parts[0]); t["frames"] = [f for p in parts for f in p.get("frames", [])]
t["total_s"] = max(p["total_s"] for p in parts)
json.dump(t, open(f"{dst}/timing.json", "w"))   # finish.py needs the scale from here
PYEOF
echo "pull took $(( $(date +%s) - START )) s; compare $S/${JN}_md5.txt with md5 of the files in $DST before destroying the machine"
