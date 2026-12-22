#!/bin/bash
# make_kit.sh <kit folder> [commit] [name]: on the Mac. Everything but videos and seeds: code of that commit (main), TBA files, models.
# name: folder of the code, default "code"; a second call with another commit and name puts a second version beside the first ("code": in lanes.json).
# The model files come from the home PC's season queue (read only) and stay in <kit folder>/models for the next time.
set -euo pipefail
K=$1; C=${2:-main}; D=${3:-code}; G=${FVS_GIT_DIR:-$HOME/.local/share/git-dirs/frc-match-tracker.git}; HERE=$(cd "$(dirname "$0")" && pwd); mkdir -p "$K/models"
rm -rf "$K/$D"; mkdir -p "$K/$D" "$K/code/data"; [ "$D" = code ] || ln -s ../code/data "$K/$D/data"
git --git-dir="$G" archive "$C" src pyproject.toml | tar xf - -C "$K/$D"; git --git-dir="$G" rev-parse "$C" > "$K/$D/COMMIT"
if [ ! -e "$K/models/.complete" ]; then
  ssh -n -o BatchMode=yes steammachine 'cd ~/frc-season-queue && nice -n 19 tar chf - -C models . -C ../data/work/models robot_pose_v3.pt robot_pose_v4_20261222.pt robot_pose_cmp2026.pt headings' | tar xf - -C "$K/models"; touch "$K/models/.complete"; fi
ssh -n -o BatchMode=yes steammachine 'cd ~/frc-season-queue/code/data && nice -n 19 tar cf - tba' | tar xf - -C "$K/code/data"      # event files only: the TBA key is not in there
cp "$HERE"/{setup.sh,requirements.txt,make_roots.py,run_lanes.py} "$K/"
if grep -rlIE 'X-TBA-Auth-Key|BEGIN [A-Z ]*PRIVATE KEY' "$K/code/data" "$K/models" 2>/dev/null || find "$K" \( -name '.tba_key' -o -name '*_key' -o -name '.env' \) | grep -q .; then echo "a key in the kit: stop"; exit 1; fi
find "$K" -name '._*' -delete; ( cd "$K" && find code* models setup.sh requirements.txt make_roots.py run_lanes.py -type f ! -name .complete | sort | xargs shasum -a 256 > MANIFEST.sha256 )
du -sh "$K"/*
