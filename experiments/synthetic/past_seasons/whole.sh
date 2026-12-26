#!/bin/bash
# whole.sh HOST DIR JOB PARTS N PCT EXTRA : send a job, draw it all in PARTS on the machine, WebP as it goes (start only)
set -eu; H=$1; D=$SYNTH_WORK/$2; J=$2$3; K=$4; N=$5; PCT=$6; X=${7:-}
scp -q $(dirname "$0")/remote_parts.sh $(dirname "$0")/remote_webp.py $H:/root/blender/ 2>/dev/null
tar cf - -C $D/job/$3 --exclude 'render_*' . | gzip -1 | ssh $H "rm -rf /root/blender/jobs/$J /root/blender/jobs/${J}p* /root/blender/out/$J /root/blender/logs/$J.end; mkdir -p /root/blender/jobs/$J; tar xzf - -C /root/blender/jobs/$J" 2>/dev/null
ssh $H "cd /root/blender; chmod +x *.sh; which python3; python3 -c 'import PIL' || pip install -q pillow; PCT=$PCT nohup ./remote_parts.sh $J $K $N '$X' > logs/$J.out 2>&1 < /dev/null & cd /root/blender; nohup python3 remote_webp.py $J > logs/$J.webp 2>&1 < /dev/null & sleep 2; date" </dev/null 2>/dev/null
