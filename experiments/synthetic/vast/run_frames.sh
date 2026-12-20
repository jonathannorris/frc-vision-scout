#!/bin/sh
# single test frames of a job, beside a running render: ./run_frames.sh <job> <frames, comma separated>
# TAG and EXTRA accept the same fresh names and JSON members as a range.
cd /root/blender; export BAKU_GPU=1
case ${BAKU_VERSION:-0.5.1} in
  0.5.1) BA=/root/blender/baku/current/bin/ba ;;
  0.7.5) BA=/root/blender/baku/versions/0.7.5/bin/ba ;;
  *) echo "Unknown Baku version" >&2; exit 2 ;;
esac
J=/root/blender/jobs/$1; X=${EXTRA:+,$EXTRA}
case "$1" in ''|*[!a-z0-9_]*) exit 2 ;; esac
[ -x "$BA" ] && [ -f "$J/job.json" ] || exit 2
if [ -n "${TAG:-}" ]; then
  case "$TAG" in *[!a-z0-9_]*) exit 2 ;; esac
  [ ! -e "$J/render_$TAG" ] && [ ! -e "$J/render_$TAG.done" ] || exit 2
else
  TAG=t1
  rm -rf "$J/render_t1" "$J/render_t1.done"
fi
P="{\"job_dir\":\"$J\",\"engine\":\"CYCLES\",\"samples\":8,\"device\":\"GPU\",\"exposure\":-5,\"cycles\":{\"denoising_use_gpu\":true},\"percentage\":67,\"save\":false,\"cad_twin\":true,\"cad_split\":true,\"id_engine\":\"BLENDER_WORKBENCH\",\"tag\":\"$TAG\",\"frames\":[$2]$X}"
$BA --session test$1 daemon restart >/dev/null 2>&1; $BA --session test$1 config.set --script_max_source_bytes 536870912 >/dev/null 2>&1
$BA --session test$1 script --timeout_ms 7200000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 12288 --root $J --params "$P" - < /root/blender/baku_render.js > logs/run_test_$1.json 2>&1
code=$?
echo "exit $code at $(date +%s)" > "$J/render_$TAG.done"
$BA --session test$1 session.shutdown >/dev/null 2>&1
exit "$code"
