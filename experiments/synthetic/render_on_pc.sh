#!/bin/sh
# Send a job to the Linux PC, render it there with Baku (EEVEE on the graphics card), bring the frames back.
#   experiments/synthetic/render_on_pc.sh <job folder under data/work/synth_20261212> <tag> ['{"frames":[0,3]}']
# The optional third argument is a JSON object of baku_render.js params. Short runs only (stills): the Baku
# session ends with the SSH connection. Whole clips go through render_clip_on_pc.sh.
PC="${FVS_PC:-frc-pc}"           # the Linux PC, as in the ssh settings
set -eu
NAME="$1"; TAG="$2"; EXTRA="${3:-{\}}"
BA_ON_PC="${BA_ON_PC:-ba}"      # Cycles on the AMD card: BA_ON_PC='$HOME/frc-synth/tools/ba-amd' (as render_clip_on_pc.sh)
J="data/work/synth_20261212/$NAME"
R="frc-synth/jobs/$NAME"
python3 -c 'import json,sys; d=dict(engine="BLENDER_EEVEE",samples=16,tag=sys.argv[1]); d.update(json.loads(sys.argv[2])); print(json.dumps(d))' "$TAG" "$EXTRA" > "$J/params.json"
ssh -o ConnectTimeout=10 "$PC" "mkdir -p $R/tags; if pgrep -af '[S]teamLaunch|[r]eaper.*AppId'; then echo 'a game is running: not rendering'; exit 9; fi"
scp -q "$J/job.json" "$J/params.json" "$PC:$R/"
scp -q "$J"/tags/* "$PC:$R/tags/"
scp -q experiments/synthetic/baku_render.js "$PC":frc-synth/code/
ssh -o ConnectTimeout=10 "$PC" "export PATH=\$HOME/.local/bin:\$PATH; JD=\$HOME/$R; rm -rf \$JD/render_$TAG; $BA_ON_PC --session synth script --timeout_ms 1800000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 8192 --root \$JD --params '{\"job_dir\":\"'\$JD'\"}' - < \$HOME/frc-synth/code/baku_render.js > \$JD/last_run.json 2>&1; $BA_ON_PC --session synth session.shutdown >/dev/null 2>&1; python3 -c 'import sys,json; d=json.load(open(sys.argv[1])); print(json.dumps(d.get(\"result\") or d.get(\"error\"))[:1500]); print(sorted(set(w[:110] for w in d.get(\"warnings\",[])))[:3])' \$JD/last_run.json"
rm -rf "$J/render_$TAG"; mkdir -p "$J/render_$TAG"
scp -q "$PC:$R/render_$TAG/*" "$J/render_$TAG/"
uv run --no-sync python experiments/synthetic/finish.py --job "$J" --render "render_$TAG" | tail -1
