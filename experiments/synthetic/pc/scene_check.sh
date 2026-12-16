#!/bin/bash
# scene_check.sh <job>: build a simulated-match job's scene in Baku (0.7 or later) on the home PC and run Baku's
# scene check (`ba lint`) on it: which meshes cut through each other, and stretched textures.
# Two passes, both leaving the crowd figures out (their body parts overlap by design):
#   robots and field only, every 10th frame   -> lint/robots_sweep.json  (the list is complete: under 1,000 findings)
#   everything else too (fuel), four frames   -> lint/all_four.json, with crop pictures in lint/crops/
# `ba lint` lists at most 1,000 findings, deepest first, so a sweep with the fuel in it is cut off.
# Needs ~/frc-synth/jobs/<job>/job.json (cad path set for the PC) and tags/. The build peaks at about 11 GB of
# memory on a 16 GB machine: run it alone (pc/overlay_lock_batch.sh shows the lock folder the sessions share).
# Generalised from the scripts run on 16 December 2026 for job cmp2_qm75_v6; this form is syntax-checked only.
J=$1; H=$(cd "$(dirname "$0")" && pwd)
. $HOME/frc-synth/tools/hip_env.sh
export BAKU_GPU=1
BA=$HOME/.local/share/baku/current/bin/ba; JD=$HOME/frc-synth/jobs/$J; cd $JD || exit 1
if pgrep -af "[S]teamLaunch|[r]eaper.*AppId"; then echo "a game is running: not started"; exit 9; fi
[ "$(free -m | awk 'NR==2{print $7}')" -lt 12000 ] && { echo "under 12 GB of memory available: not started"; exit 8; }
rm -rf lint render_lint; mkdir -p lint; S=check$J; L=lint/log.txt
$BA --session $S daemon restart >/dev/null 2>&1; $BA --session $S config.set --script_max_source_bytes 536870912 >/dev/null 2>&1
T0=$(date +%s)
# one frame is rendered so the build is known to be good; the settings are the single-frame test's
$BA --session $S script --timeout_ms 3600000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 8192 --root $JD --params "{\"job_dir\":\"$JD\",\"engine\":\"CYCLES\",\"samples\":8,\"device\":\"GPU\",\"exposure\":-5,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":67,\"save\":false,\"cad_twin\":true,\"cad_split\":true,\"tag\":\"lint\",\"frames\":[400],\"id_engine\":\"BLENDER_WORKBENCH\"}" - < $HOME/frc-synth/code/baku_render.js > lint/build.json 2>&1
echo "build exit $? after $(( $(date +%s) - T0 )) s; daemons alive $(pgrep -c ba-daemon)" >> $L
$BA --session $S script --root $JD - < $H/scene_check_names.js > lint/names_result.json 2>&1
[ -s lint/names_robots.json ] || { echo "no object names: the scene was not built (see lint/build.json)" >> $L; exit 1; }
T0=$(date +%s)
$BA --session $S lint --frames 1:100000 --step 10 --top 1000 --objects "$(cat lint/names_robots.json)" > lint/robots_sweep.json 2>&1
echo "robots and field, every 10th frame: exit $? after $(( $(date +%s) - T0 )) s; daemons alive $(pgrep -c ba-daemon)" >> $L
$BA --session $S lint --frames "[401,1932,2496,3072]" --top 1000 --camera cam --crops $JD/lint/crops --objects "$(cat lint/names_all.json)" > lint/all_four.json 2>&1
echo "everything but the crowd, four frames: exit $? ; daemons alive $(pgrep -c ba-daemon)" >> $L
$BA --session $S session.shutdown >/dev/null 2>&1
# a result that says "_recovered" came from an empty scene after the daemon died: it is not a result
grep -l '"_recovered"' lint/*.json 2>/dev/null | sed 's/^/NOT A RESULT (daemon had died): /' >> $L
cat $L
