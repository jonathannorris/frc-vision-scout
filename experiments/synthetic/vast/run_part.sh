#!/bin/sh
# one Baku run of part of a whole-match job: ./run_part.sh <job> <tag> <first index> <end index>
# all settings go on the command line, so runs started side by side cannot read each other's
# EXTRA (unset: none): more params as JSON members, added after the recipe's (a later member wins), e.g.
#   EXTRA='"open":"/root/blender/jobs/<job>/scene.blend"' to open a saved scene instead of building it
cd /root/blender; export BAKU_GPU=1
BA=${BAKU_BIN:-/root/blender/baku/current/bin/ba}; J=/root/blender/jobs/$1; TAG=$2
X=${EXTRA:+,$EXTRA}
P="{\"job_dir\":\"$J\",\"engine\":\"CYCLES\",\"samples\":8,\"device\":\"GPU\",\"exposure\":-5,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":67,\"save\":false,\"order\":\"sequence\",\"cad_twin\":true,\"cad_split\":true,\"id_engine\":\"BLENDER_WORKBENCH\",\"tag\":\"$TAG\",\"frame_range\":[$3,$4]$X}"
rm -rf $J/render_$TAG $J/render_$TAG.done
$BA --session clip$TAG daemon restart >/dev/null 2>&1; $BA --session clip$TAG config.set --script_max_source_bytes 536870912 >/dev/null 2>&1
date +%s > $J/render_$TAG.start
$BA --session clip$TAG script --timeout_ms 28800000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 12288 --root $J --params "$P" - < /root/blender/baku_render.js > logs/run_$TAG.json 2>&1
echo "exit $? at $(date +%s)" > $J/render_$TAG.done
$BA --session clip$TAG session.shutdown >/dev/null 2>&1
