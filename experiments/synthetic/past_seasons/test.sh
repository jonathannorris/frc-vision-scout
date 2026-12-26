#!/bin/bash
# test.sh DIR JOB "frames": send a whole-match job and draw some of its pictures as stills; brings them back to DIR/job/JOB/render_test
set -u; cd $SYNTH_WORK/$1; H=${HOST:?ssh name of the rented machine}; J=$2; N=$1_$2
tar cf - -C job/$J --exclude 'render_*' . | gzip -1 | ssh $H "rm -rf /root/blender/jobs/$N; mkdir -p /root/blender/jobs/$N; tar xzf - -C /root/blender/jobs/$N" 2>/dev/null
[ -n "$3" ] || exit 0
ssh $H "cd /root/blender; export BAKU_CONFIG=/root/blender/logs/still.baku.json; echo '{\"gpu_slots\":5,\"max_gpu_sessions\":5,\"gpu_min_free_mib\":0,\"script_max_source_bytes\":536870912}' > \$BAKU_CONFIG; [ -d /tmp/nvidia-mps ] && export CUDA_MPS_PIPE_DIRECTORY=/tmp/nvidia-mps; rm -rf jobs/$N/render_test*; TAG=test BAKU_VERSION=0.7.5 EXTRA='\"percentage\":${PCT:-67},\"view_percentage\":100,\"order\":\"pass\",\"id\":false,\"samples\":16,\"people_instances\":true${4:+,$4}' ./run_frames.sh $N $3; tail -c 600 logs/run_test_$N.json; cat jobs/$N/render_test.done" </dev/null 2>/dev/null
rm -rf job/$J/render_test; ssh $H "cd /root/blender/jobs/$N && tar cf - render_test; rm -rf render_test*" </dev/null 2>/dev/null | tar xf - -C job/$J; ls job/$J/render_test | head -40
