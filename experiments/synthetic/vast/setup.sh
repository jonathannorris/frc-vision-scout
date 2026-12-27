#!/bin/zsh
# setup.sh <ssh alias> <job name>: send Baku (0.7.5 unless BAKU names another version), the CAD field, the job and the scripts to a rented machine;
# install the libraries Blender needs; probe the card (it must say OPTIX and use the GPU, not the CPU).
# Run on the Mac. The ssh alias is a temporary Host block in ~/.ssh/config for the rented machine.
# As run for the whole-match renders of 14 December 2026, with the paths made relative to the repo; not re-run since.
# BAKU=0.7.2 ./setup.sh ... sends the release archive of that version instead (baku-<version>-linux-x64.tar.zst in the
# NAS kit, as downloaded and signature-checked). Added on 16 December 2026; this option itself has only been
# syntax-checked (the trial that day unpacked 0.7.2 by hand with the same commands). 0.7.5 is the default since
# 27 December 2026: every whole match since 22 December was drawn with 0.7.x, and 0.5.1 leaves the NAS kit. In the first trial, on a
# rented RTX 4090 0.7.2 took 2.50 s a frame against 1.92 to 1.98 s, though it built the scene about a minute sooner.
A=$1; JN=$2
H=${0:A:h}                                   # this folder
NAS="${NAS:-${FRC_SHARE_DIR:-$HOME/nas/Backup}/FRC Match Tracker Data}"
BAKU=${BAKU:-0.7.5}
if [[ $BAKU == 0.5.1 ]]; then ARC=baku-0.5.1.tar.gz; UNPACK="tar -xzf $ARC -C baku/versions"       # repacked from an install: holds 0.5.1/
else ARC=baku-$BAKU-linux-x64.tar.zst; UNPACK="tar --zstd -xf $ARC -C baku/versions && mv baku/versions/baku-$BAKU-linux-x64 baku/versions/$BAKU"; fi
[[ -f "$NAS/synthetic_20261212/vast_kit/$ARC" ]] || { echo "no $ARC in the NAS kit"; exit 1; }
cd "$H/../../.."; T0=$(date +%s)
for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=10 $A "touch /root/.no_auto_tmux; mkdir -p /root/blender/baku/versions /root/blender/assets /root/blender/jobs/$JN/tags /root/blender/logs /root/blender/probe; nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader; tr '\0' '\n' < /proc/1/environ | grep NVIDIA_DRIVER; grep -m1 'model name' /proc/cpuinfo; df -h /root | tail -1; free -g | sed -n 2p" </dev/null 2>/dev/null && break; sleep 10; done
( ssh $A 'apt-get update -qq >/dev/null 2>&1; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq libgl1 libice6 libsm6 libx11-6 libxext6 libxt6 libopengl0 libxrender1 libxi6 libxkbcommon0 libvulkan1 libegl1 zstd >/dev/null 2>&1; echo apt done' </dev/null 2>/dev/null ) &
scp -q "$NAS/synthetic_20261212/vast_kit/$ARC" $A:/root/blender/ 2>/dev/null && echo "baku $BAKU sent in $(( $(date +%s) - T0 )) s"
scp -q "$NAS/field_assets_2026/converted/rebuilt-field_d1.5mm.glb" $A:/root/blender/assets/ 2>/dev/null
scp -q $H/probe.js experiments/synthetic/baku_render.js $H/run_part.sh $H/run_frames.sh $H/start_parts.sh $A:/root/blender/ 2>/dev/null
J=data/work/synth_20261212/$JN; scp -q $J/job.json $A:/root/blender/jobs/$JN/ 2>/dev/null; scp -q $J/tags/* $A:/root/blender/jobs/$JN/tags/ 2>/dev/null
wait
echo "local job md5 $(md5 -q $J/job.json), tags $(ls $J/tags | wc -l | tr -d ' '), cad path in job: $(python3 -c "import json,sys; print(json.load(open('$J/job.json'))['cad']['path'])")"
ssh $A "cd /root/blender && chmod +x run_part.sh run_frames.sh start_parts.sh && md5sum $ARC | cut -c1-32 && $UNPACK && ln -sfn versions/$BAKU baku/current && baku/current/bin/ba --version && md5sum jobs/$JN/job.json | cut -c1-32 && ls jobs/$JN/tags | wc -l && ls -la assets && export BAKU_GPU=1 && BA=baku/current/bin/ba && \$BA --session bench daemon restart >/dev/null 2>&1; \$BA --session bench script --timeout_ms 600000 - < probe.js 2>&1 | python3 -c '
import sys, json
t = sys.stdin.read()
try:
    d = json.loads(t); r = d.get(\"result\", d)
    print(\"cycles device type\", r[\"after\"][\"type\"], \"| devices\", r[\"after\"][\"devices\"], \"| render device\", (r[\"res\"] or {}).get(\"device\") if isinstance(r[\"res\"], dict) else r[\"res\"])
except Exception as e:
    print(\"probe output not read:\", e, t[:400])
'; \$BA --session bench session.shutdown >/dev/null 2>&1; \$BA --session cfg config.set --gpu_slots 4 --persist true 2>&1 | python3 -c 'import sys,json; d=json.load(sys.stdin); print(\"gpu_slots\", d[\"config\"][\"gpu_slots\"])'; \$BA --session cfg session.shutdown >/dev/null 2>&1; nvidia-smi --query-compute-apps=name --format=csv,noheader | head -3" </dev/null 2>/dev/null
echo "setup took $(( $(date +%s) - T0 )) s"
