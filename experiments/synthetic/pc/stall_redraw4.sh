#!/bin/bash
# Third pass on team 610's five provincials matches with broadcast stalls (21 Dec, late afternoon):
#  - the plain overlay of 2026oncmp2 qm46 again, from the export with both of its stalls cut (staged_stalls_fix3);
#  - the five comparison videos like for like: side A from the stall-cut alliance-camera exports
#    (staged_stalls_oncmp2; staged_stalls_fix3 for qm46), side F from the field-view-only build with the same cuts
#    (staged_stalls_fieldonly_oncmp2_5).
# exports_stalls_oncmp2b/{looks,field_only}/<match> are links to those folders. Started under systemd-run at nice 19
# on cores 12-15. Log: stall_redraw4.log
cd ~/frc-synth/overlay_views || exit 1
FIVE="2026oncmp2_qm29 2026oncmp2_qm41 2026oncmp2_qm46 2026oncmp2_qm85 2026oncmp2_qm96"
echo "waiting from $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw4.log
for i in $(seq 1 480); do
  l=$(cut -d' ' -f1 /proc/loadavg); [ "${l%.*}" -lt 8 ] && break; sleep 60
done
echo "start $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw4.log
EXPORTS=exports_stalls_oncmp2b MODE=plain THREADS=3 ./overlay_views_batch.sh overlay_610_provincials_stallcut_20261221 overlay_stallcut2 2026oncmp2_qm46
EXPORTS=exports_stalls_oncmp2b THREADS=3 ./overlay_views_batch.sh overlay_views_compare_provincials_stallcut_20261221 viewscompare_v4 $FIVE
echo "done $(date +%T)" >> stall_redraw4.log
