#!/bin/bash
# Plain-overlay check (no --compare): two stills drawn with code_before/ and code/ must be byte-identical.
#   overlay_plain_md5.sh        (in ~/frc-synth/overlay_views; writes md5plain/<version>/)
cd ~/frc-synth/overlay_views || exit 1
PY=~/frc-train/venv/bin/python
VD="$HOME/nas/Backup/FRC 2026 Match Videos/2026oncmp2 - OPC - Technology"
X="$HOME/nas/Backup/FRC Match Tracker Data/exp56_matcher_v2_20261218"
rm -rf md5plain
for ver in code_before code; do
  nice -n 19 taskset -c 12-15 $PY $ver/data_overlay.py --data "$X/out_bumper/dashboard/2026oncmp2_qm53" --launches --table \
      --video "$VD/2026oncmp2_qm53.mp4" --stills 2600 --out md5plain/$ver/qm53 > /dev/null || echo FAIL $ver qm53
  nice -n 19 taskset -c 12-15 $PY $ver/data_overlay.py --data exports/looks/2026oncmp2_qm96 --launches \
      --video "$VD/2026oncmp2_qm96.webm" --stills 5178 --out md5plain/$ver/qm96 > /dev/null || echo FAIL $ver qm96
done
cd md5plain && for f in $(cd code_before && find . -type f | sort); do a=$(md5sum < code_before/$f | cut -c1-32); b=$(md5sum < code/$f | cut -c1-32); [ "$a" = "$b" ] && echo "same $a $f" || echo "DIFF $f"; done
