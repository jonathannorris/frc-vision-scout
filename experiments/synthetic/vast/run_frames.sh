#!/bin/sh
# single test frames of a job, beside a running render: ./run_frames.sh <job> <frames, comma separated>
cd /root/blender; export BAKU_GPU=1
BA=/root/blender/baku/current/bin/ba; J=/root/blender/jobs/$1; TAG=t1
P="{\"job_dir\":\"$J\",\"engine\":\"CYCLES\",\"samples\":8,\"device\":\"GPU\",\"exposure\":-5,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":67,\"save\":false,\"cad_twin\":true,\"cad_split\":true,\"id_engine\":\"BLENDER_WORKBENCH\",\"tag\":\"$TAG\",\"frames\":[$2]}"
rm -rf $J/render_$TAG $J/render_$TAG.done
$BA --session test$1 daemon restart >/dev/null 2>&1; $BA --session test$1 config.set --script_max_source_bytes 536870912 >/dev/null 2>&1
$BA --session test$1 script --timeout_ms 7200000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 12288 --root $J --params "$P" - < /root/blender/baku_render.js > logs/run_test_$1.json 2>&1
echo "exit $? at $(date +%s)" > $J/render_$TAG.done
$BA --session test$1 session.shutdown >/dev/null 2>&1
