#!/bin/bash
# push_models.sh: on the Mac. The models of the run into ~/frc-rematch on the PC, each compared by sha256 with the Mac's file.
# From the project folder: detector v4, the small bumper reader, headings and their fronts file. The other files are not kept there: the Mac's copy is the kit for rented machines.
# Settings: FVS_PC, FVS_WORK (README.md).
set -euo pipefail
PC=${FVS_PC:-frc-pc}; W=${FVS_WORK:-$(cd "$(dirname "$0")/../.." && pwd)/data/work}; K=${FVS_KIT:-$W/exp101_vast_pipeline_20261222/kit/models}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
for f in "$W"/models/{robot_pose.pt,small_bumper_reader.pt,headings/headings_r102.pt,headings/team_fronts.json} "$W/identity_models/ft_legible_r8_ckpt_step003200.pt" \
  "$K"/{robot_pose_cmp2026.pt,gate_model.npz,v2_a/ckpt_step001000_raw.pt,v2_a/config.json}; do [ -s "$f" ] || { echo "missing: $f; nothing sent"; exit 1; }; done      # without the small reader the run would read with the large model and not say so
mkdir -p "$T"/{m/models/v2_a,m/data/work/models/headings}; L="$T/m"
cp "$W/models/"{robot_pose.pt,small_bumper_reader.pt} "$L/data/work/models/"; cp "$W/models/headings/"{headings_r102.pt,team_fronts.json} "$L/data/work/models/headings/"
cp "$K/robot_pose_cmp2026.pt" "$L/data/work/models/"
cp "$W/identity_models/ft_legible_r8_ckpt_step003200.pt" "$K/gate_model.npz" "$L/models/"
cp "$K/v2_a/"{ckpt_step001000_raw.pt,config.json} "$L/models/v2_a/"
( cd "$L" && find . -type f | sort | xargs shasum -a 256 > "$T/MODELS.sha256" ); mv "$T/MODELS.sha256" "$L/"
COPYFILE_DISABLE=1 tar cf - --no-xattrs -C "$L" . | ssh -o BatchMode=yes "$PC" 'set -e; R=$HOME/frc-rematch; mkdir -p $R; cd $R
  if systemctl --user -q is-active frc-rematch frc-rematch-try; then echo "the run is going: ctl stop first"; exit 1; fi
  rm -rf models/base_library      # photos of earlier runs: not for this run (the old queue and the kit keep theirs)
  tar xf - -C $R; sha256sum -c MODELS.sha256
  echo "the old queue has the same files, but for the headings and the small reader:"; Q=$HOME/frc-season-queue; grep -vE "headings|small_bumper_reader" MODELS.sha256 | ( cd $Q && sha256sum -c - )'
