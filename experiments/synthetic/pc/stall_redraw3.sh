#!/bin/bash
# Redraw the plain overlays of team 610's five provincials matches with broadcast stalls (2026oncmp2 qm29, qm41,
# qm46, qm85, qm96) from experiment 85's stall-cut exports (staged_stalls_oncmp2, linked as
# exports_stalls_oncmp2/looks/<match>). Waits for the second Waterloo redraw (stall_redraw2.sh) to finish and for the
# PC's load. Started under systemd-run at nice 19 on cores 12-15. Log: stall_redraw3.log
cd ~/frc-synth/overlay_views || exit 1
echo "waiting from $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw3.log
until grep -q "^done" stall_redraw2.log; do sleep 60; done
for i in $(seq 1 480); do
  l=$(cut -d' ' -f1 /proc/loadavg); [ "${l%.*}" -lt 8 ] && break; sleep 60
done
echo "start $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw3.log
EXPORTS=exports_stalls_oncmp2 MODE=plain THREADS=3 ./overlay_views_batch.sh overlay_610_provincials_stallcut_20261221 overlay_stallcut 2026oncmp2_qm29 2026oncmp2_qm41 2026oncmp2_qm46 2026oncmp2_qm85 2026oncmp2_qm96
echo "done $(date +%T)" >> stall_redraw3.log
