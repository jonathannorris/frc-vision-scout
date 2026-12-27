#!/bin/sh
# Render a whole clip on the Linux PC as a background service there (a Baku session started over SSH ends with the
# connection, so long runs go through systemd-run), wait for it, bring the frames back and make the video.
#   experiments/synthetic/render_clip_on_pc.sh <job folder under data/work/synth_20261212> <tag> ['{"exposure":-5}'] [first frame] [frames per run]
# A first frame above 0 resumes a clip (frames already on the PC are kept). One Baku run renders the whole clip (the
# scene is built once, 38 s); the script's limits on live objects and memory are raised for it. Give a fifth argument
# to split it into runs of that many frames.
# Refuses when a game is running on the PC.
# Cycles on the AMD card needs the AMD runtime on the path (stock Baku from 0.6): BA_ON_PC='$HOME/frc-synth/tools/ba-amd' and
# '{"engine":"CYCLES","device":"GPU","exposure":-5,"order":"sequence","cad_twin":true}': about 1.65 s a frame at
# 16 samples and two-thirds size with the ID pass ("order":"sequence" is what keeps the scene loaded between frames).
# VIDEO_WIDTH=1280 also writes the video that wide.
PC="${FVS_PC:-frc-pc}"           # the Linux PC, as in the ssh settings
set -eu
NAME="$1"; TAG="$2"; EXTRA="${3:-{\}}"; START="${4:-0}"; CHUNK="${5:-100000}"
J="data/work/synth_20261212/$NAME"
R="frc-synth/jobs/$NAME"
UNIT="frc-synth-$NAME-$TAG"
BA_ON_PC="${BA_ON_PC:-ba}"
NF=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["blender_frames"]))' "$J/job.json")
python3 -c 'import json,sys; d=dict(engine="BLENDER_EEVEE",samples=16,tag=sys.argv[1]); d.update(json.loads(sys.argv[2])); print(json.dumps(d))' "$TAG" "$EXTRA" > "$J/params.json"
ssh -o ConnectTimeout=10 "$PC" "mkdir -p $R/tags frc-synth/code; if pgrep -af '[S]teamLaunch|[r]eaper.*AppId'; then echo 'a game is running: not rendering'; exit 9; fi"
scp -q "$J/job.json" "$J/params.json" "$PC:$R/"
scp -q "$J"/tags/* "$PC:$R/tags/"
scp -q experiments/synthetic/baku_render.js "$PC":frc-synth/code/
ssh "$PC" 'cat > frc-synth/code/run_clip.sh; chmod +x frc-synth/code/run_clip.sh' <<'REMOTE'
#!/bin/sh
# run_clip.sh <job> <tag> <frames> <first frame> <frames per run> [ba command]: one Baku run per chunk, same warm session.
export PATH=$HOME/.local/bin:$PATH
JD=$HOME/frc-synth/jobs/$1; TAG=$2; N=$3; i=$4; CHUNK=$5; BA=${6:-ba}
rm -f "$JD/render_$TAG.done"
[ "$i" -eq 0 ] && rm -rf "$JD/render_$TAG"
while [ "$i" -lt "$N" ]; do
  j=$((i + CHUNK)); [ "$j" -gt "$N" ] && j=$N
  if ! $BA --session "clip_$1" script --timeout_ms 21600000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 8192 --root "$JD" --params "{\"job_dir\":\"$JD\",\"frame_range\":[$i,$j]}" - < "$HOME/frc-synth/code/baku_render.js" > "$JD/last_run.json" 2>&1; then
    echo "failed in frames $i to $j" > "$JD/render_$TAG.done"; $BA --session "clip_$1" session.shutdown >/dev/null 2>&1; exit 1
  fi
  cp "$JD/render_$TAG/timing.json" "$JD/render_$TAG/timing_from_$i.json"
  i=$j
done
echo "finished $N frames" > "$JD/render_$TAG.done"
$BA --session "clip_$1" session.shutdown >/dev/null 2>&1
REMOTE
ssh "$PC" "systemd-run --user --collect --unit=$UNIT \$HOME/frc-synth/code/run_clip.sh $NAME $TAG $NF $START $CHUNK $BA_ON_PC"
ssh -o ServerAliveInterval=30 "$PC" "until [ -f $R/render_$TAG.done ] || ! systemctl --user is-active -q $UNIT; do sleep 10; done; cat $R/render_$TAG.done 2>/dev/null || echo 'service ended without finishing'; python3 -c 'import sys,json; d=json.load(open(sys.argv[1])); print(json.dumps(d.get(\"result\") or d.get(\"error\"))[:1500])' $R/last_run.json; ls $R/render_$TAG | wc -l; du -sh $R/render_$TAG"
mkdir -p "$J/render_$TAG"
rsync -a "$PC:$R/render_$TAG/" "$J/render_$TAG/"
uv run --no-sync python experiments/synthetic/finish.py --job "$J" --render "render_$TAG" --video --video-width "${VIDEO_WIDTH:-0}" | tail -3
