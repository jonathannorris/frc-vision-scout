#!/bin/bash
# Plain overlays of the simulated matches rendered again against shimmer (_s16, 21 December), from experiment 87's
# exports of those videos and their later passes (names by the bumper reader alone). Exports expected as
# exports_s16/looks/<sim key>/{meta,frames}.json; videos are the ones the pipeline ran on.
# EXPORTS, TAG and FOLDER pick another set of exports, file tag and NAS folder. The defaults are the third pass, with
# the alliance cameras placed from a darkened copy too (experiment 92, ten Ontario matches; Daly and Einstein did not
# change). The second pass (name certainty rules 2, main c869417, all twelve) used exports_s16_rules2, overlay_s16_rules2
# and overlay_sim_s16_rules2_20261221; the first exports_s16, overlay_s16 and overlay_sim_s16_20261221.
#   overlay_s16_sim.sh <sim key> ...     Waits for no game and a 1-minute load under 8. Log: overlay_s16_sim.log
# Started under systemd-run at nice 19 on cores 12-15.
cd ~/frc-synth/overlay_views || exit 1
echo "waiting from $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg): $*" >> overlay_s16_sim.log
for M in "$@"; do
  for i in $(seq 1 480); do
    l=$(cut -d' ' -f1 /proc/loadavg)
    [ "${l%.*}" -lt 8 ] && ! pgrep -f 'steamapps/common' > /dev/null && break; sleep 60
  done
  echo "$M start $(date +%T), load $(cut -d' ' -f1-3 /proc/loadavg)" >> overlay_s16_sim.log
  EXPORTS=${EXPORTS:-exports_s16_tags} MODE=plain THREADS=3 VIDEOS="$HOME/exp86_sim_truth_eval/runs/s16_%M/videos/%M.mp4" \
      ./overlay_views_batch.sh "${FOLDER:-overlay_sim_s16_tags_20261222}" "${TAG:-overlay_s16_tags}" "$M"
done
echo "done $(date +%T): $*" >> overlay_s16_sim.log
