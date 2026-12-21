#!/bin/bash
# Local only. Serial processing. Arguments are event, worker count, mode, then trial names.
set -eu
k=$1; parts=$2; mode=$3; shift 3
[[ $k == wat || $k == bar ]] && [[ $parts =~ ^[1-5]$ ]] || exit 2
for tag in "$@"; do
  [[ $tag =~ ^[a-z0-9]+$ ]] || exit 2
  prefix=aa${k}${tag}p
  echo "$(date) Waiting for $prefix"
  ssh -o ServerAliveInterval=20 frc-aa1 "cd /root/blender && timeout 1800 bash -c 'until grep -qs success logs/$prefix.wall; do sleep 5;done'" </dev/null
  echo "$(date) Taking $prefix"
  "$P" -I -B -u shimmer/pull.py "$k" "$parts" "$mode" "$tag"
  printf '%s  %s\n' "$(date)" "Pulled $k $tag ($parts workers, $mode), verified OptiX and RGB, completed local measurements for the colour pull." >> "$D/PROGRESS.md"
done
