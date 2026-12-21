#!/bin/bash
# Redraw team 610's ten Waterloo overlays from the stall-cut exports (experiment 85), plain then comparison, once the
# PC's load allows. Started under systemd-run at nice 19 on cores 12-15. Log: stall_redraw.log
cd ~/frc-synth/overlay_views || exit 1
TEN="2026onwat_qm33 2026onwat_qm40 2026onwat_qm43 2026onwat_sf3m1 2026onwat_sf8m1 2026onwat_sf11m1 2026onwat_sf13m1 2026onwat_f1m1 2026onwat_f1m2 2026onwat_f1m3"
echo "waiting from $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw.log
for i in $(seq 1 480); do
  l=$(cut -d' ' -f1 /proc/loadavg); [ "${l%.*}" -lt 8 ] && break; sleep 60
done
echo "start $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw.log
EXPORTS=exports_stalls MODE=plain THREADS=3 ./overlay_views_batch.sh overlay_610_district_stallcut_20261221 overlay_stallcut $TEN
EXPORTS=exports_stalls THREADS=3 ./overlay_views_batch.sh overlay_views_compare_district_stallcut_20261221 viewscompare_v3 $TEN
echo "done $(date +%T)" >> stall_redraw.log
