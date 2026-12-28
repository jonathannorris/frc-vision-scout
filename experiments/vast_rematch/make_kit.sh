#!/bin/bash
# make_kit.sh <kit folder> [commit] [name]: on the Mac. Everything but videos and seeds: code of that commit (main), TBA files, models.
# name: folder of the code, default "code"; a second call with another commit and name puts a second version beside the first ("code": in lanes.json).
# The model files come from the home PC's season queue (read only) and stay in <kit folder>/models for the next time.
# Settings: FVS_PC, the PC's name in the ssh settings; FVS_WORK, the work folder with models/ (default: data/work of this checkout).
set -euo pipefail
K=$1; C=${2:-main}; D=${3:-code}; G=${FVS_GIT_DIR:-$HOME/.local/share/git-dirs/frc-match-tracker.git}; HERE=$(cd "$(dirname "$0")" && pwd); PC=${FVS_PC:-frc-pc}; H=${FVS_HEADINGS:-${FVS_WORK:-$(cd "$(dirname "$0")/../.." && pwd)/data/work}/models/headings}; mkdir -p "$K/models"
[[ "$D" =~ ^code[A-Za-z0-9_-]*$ ]] || { echo "the code's folder is called code..., not $D"; exit 1; }      # it is removed first; the manifest takes code* only
rm -rf "$K/$D"; mkdir -p "$K/$D" "$K/code/data"; [ "$D" = code ] || ln -s ../code/data "$K/$D/data"
git --git-dir="$G" archive "$C" src pyproject.toml | tar xf - -C "$K/$D"; git --git-dir="$G" rev-parse "$C" > "$K/$D/COMMIT"
if [ ! -e "$K/models/.complete" ]; then
  ssh -n -o BatchMode=yes "$PC" 'cd ~/frc-season-queue && nice -n 19 tar chf - -C models . -C ../data/work/models robot_pose_v3.pt robot_pose_v4_20261222.pt robot_pose_cmp2026.pt' | tar xf - -C "$K/models"; touch "$K/models/.complete"; fi
# the robot angle: the newest weights and the fronts made for them (docs/headings.md), from the main project folder
rm -rf "$K/models/headings"; mkdir "$K/models/headings"; cp "$H"/headings_r102.pt "$H"/team_fronts.json "$K/models/headings/"
ssh -n -o BatchMode=yes "$PC" 'cd ~/frc-season-queue/code/data && nice -n 19 tar cf - tba' | tar xf - -C "$K/code/data"      # event files only: the TBA key is not in there
cp "$HERE"/{setup.sh,requirements.txt,make_roots.py,run_lanes.py,first_matches.py} "$K/"
if grep -rlIE 'X-TBA-Auth-Key|BEGIN [A-Z ]*PRIVATE KEY' "$K/code/data" "$K/models" 2>/dev/null || find "$K" \( -name '.tba_key' -o -name '*_key' -o -name '.env' \) | grep -q .; then echo "a key in the kit: stop"; exit 1; fi
find "$K" -name '._*' -delete; ( cd "$K" && find code* models setup.sh requirements.txt make_roots.py run_lanes.py first_matches.py -type f ! -name .complete | sort | xargs shasum -a 256 > MANIFEST.sha256 )
du -sh "$K"/*
