#!/bin/bash
# make_kit.sh <kit folder> [commit] [name]: on the Mac. Everything but videos and seeds: code of that commit (main), TBA files, models.
# name: folder of the code, default "code"; a second call with another commit and name puts a second version beside the first ("code": in lanes.json).
# The model files come from the home PC's season queue (read only) and stay in <kit folder>/models for the next time.
# Settings: FVS_PC, the PC's name in the ssh settings; FVS_PC_QUEUE, the queue's folder there; FVS_SMALL and FVS_BASE_LIBRARY, its number reader and photo library.
set -euo pipefail
K=$1; C=${2:-main}; D=${3:-code}; G=${FVS_GIT_DIR:-$HOME/.local/share/git-dirs/frc-match-tracker.git}; HERE=$(cd "$(dirname "$0")" && pwd); PC=${FVS_PC:-frc-pc}; mkdir -p "$K/models"
[[ "$D" =~ ^code[A-Za-z0-9_-]*$ ]] || { echo "the code's folder is called code..., not $D"; exit 1; }      # it is removed first; the manifest takes code* only
rm -rf "$K/$D"; mkdir -p "$K/$D" "$K/code/data"; [ "$D" = code ] || ln -s ../code/data "$K/$D/data"
git --git-dir="$G" archive "$C" src pyproject.toml | tar xf - -C "$K/$D"; git --git-dir="$G" rev-parse "$C" > "$K/$D/COMMIT"
Q=${FVS_PC_QUEUE:-frc-rematch}      # the queue's folder in the PC's home: its models are the ones the events at home are made with
M="models/v2_a models/gate_model.npz models/ft_legible_r8_ckpt_step003200.pt models/${FVS_SMALL:-small_reader_20261227_look3.pt} models/${FVS_BASE_LIBRARY:-base_run_2026} data/work/models/robot_pose.pt data/work/models/robot_pose_cmp2026.pt data/work/models/headings"
if [ ! -e "$K/models/.complete" ]; then
  T=$(mktemp -d "$K/.models.XXXX"); ssh -n -o BatchMode=yes "$PC" "cd ~/$Q && nice -n 19 tar chf - $M" | tar xf - -C "$T"
  # compared with the PC's own files, one by one
  ssh -n -o BatchMode=yes "$PC" "cd ~/$Q && find -L $M -type f | sort | xargs sha256sum" > "$K/models_pc.sha256"
  ( cd "$T" && shasum -a 256 -c --quiet "$K/models_pc.sha256" ) || { echo "a model differs from the PC's"; exit 1; }
  rm -rf "$K/models"; mkdir "$K/models"; mv "$T"/models/* "$T"/data/work/models/* "$K/models/"; rm -r "$T"
  mv "$K/models/${FVS_SMALL:-small_reader_20261227_look3.pt}" "$K/models/small_reader.pt"; mv "$K/models/${FVS_BASE_LIBRARY:-base_run_2026}" "$K/models/base_library"; touch "$K/models/.complete"; fi
ssh -n -o BatchMode=yes "$PC" 'cd ~/'"$Q"'/code/data && nice -n 19 tar cf - tba' | tar xf - -C "$K/code/data"      # event files only: the TBA key is not in there
cp "$HERE"/{setup.sh,requirements.txt,make_roots.py,run_lanes.py,first_matches.py,prep.py} "$K/"
if grep -rlIE 'X-TBA-Auth-Key|BEGIN [A-Z ]*PRIVATE KEY' "$K/code/data" "$K/models" 2>/dev/null || find "$K" \( -name '.tba_key' -o -name '*_key' -o -name '.env' \) | grep -q .; then echo "a key in the kit: stop"; exit 1; fi
find "$K" -name '._*' -delete; ( cd "$K" && find code* models setup.sh requirements.txt make_roots.py run_lanes.py first_matches.py prep.py -type f ! -name .complete | sort | xargs shasum -a 256 > MANIFEST.sha256 )
du -sh "$K"/*
