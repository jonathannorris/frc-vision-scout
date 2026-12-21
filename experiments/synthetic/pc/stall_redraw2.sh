#!/bin/bash
# Second redraw of team 610's ten Waterloo overlays (21 Dec, afternoon), once the PC's load allows:
#  - the ten comparison videos like for like: side A from the stall-cut alliance-camera exports (staged_stalls26;
#    staged_stalls26_fix2 for qm40 and f1m3, whose cuts moved), side F from the field-view-only build with the same
#    cuts (staged_stalls_fieldonly10);
#  - the plain overlays of qm40 and f1m3 again, from the corrected cuts.
# exports_stalls2/{looks,field_only}/<match> are links to those folders. Started under systemd-run at nice 19 on
# cores 12-15. Log: stall_redraw2.log
cd ~/frc-synth/overlay_views || exit 1
TEN="2026onwat_qm33 2026onwat_qm40 2026onwat_qm43 2026onwat_sf3m1 2026onwat_sf8m1 2026onwat_sf11m1 2026onwat_sf13m1 2026onwat_f1m1 2026onwat_f1m2 2026onwat_f1m3"
echo "waiting from $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw2.log
for i in $(seq 1 480); do
  l=$(cut -d' ' -f1 /proc/loadavg); [ "${l%.*}" -lt 8 ] && break; sleep 60
done
echo "start $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> stall_redraw2.log
EXPORTS=exports_stalls2 MODE=plain THREADS=3 ./overlay_views_batch.sh overlay_610_district_stallcut_20261221 overlay_stallcut2 2026onwat_qm40 2026onwat_f1m3
EXPORTS=exports_stalls2 THREADS=3 ./overlay_views_batch.sh overlay_views_compare_district_stallcut2_20261221 viewscompare_v4 $TEN
echo "done $(date +%T)" >> stall_redraw2.log
