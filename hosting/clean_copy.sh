#!/bin/bash
# clean_copy.sh <commit> <new folder>: what the site is built and tested from, as committed: no local changes.
# `git archive` leaves submodules out, so the 3D replay (replay3d/) is added at the version that commit names.
set -euo pipefail
cd "$(dirname "$0")/.."
H=$1; C=$2; mkdir "$C"
git archive "$H" dashboard hosting experiments/synthetic/review tests README.md docs src | tar -x -C "$C"
R=$(git ls-tree "$H" replay3d | awk '$2 == "commit" { print $3 }')
[ -n "$R" ] || exit 0                                   # a commit from before the submodule has its own copy
[ -e replay3d/.git ] || git submodule update --init replay3d
git -C replay3d cat-file -e "$R" 2>/dev/null || git -C replay3d fetch -q origin
mkdir "$C/replay3d"
git -C replay3d archive "$R" | tar -x -C "$C/replay3d"
