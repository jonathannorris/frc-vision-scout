#!/bin/bash
# bring.sh <event> [folder]: on the Mac. The matches of the event that are finished on the PC so far, into work/rematch_20261223/<event>/<match>/; every file compared by
# sha256. What is there already is not sent again. May run at any time: a match appears in staged/ only when it is complete.
set -euo pipefail
RR=${FVS_REMOTE:-frc-rematch}; E=$1; TO=${2:-/Volumes/2TB/frc-match-tracker-data/work/rematch_20261223}/$E; mkdir -p "$TO"; L=$(mktemp); trap 'rm -f "$L"' EXIT
have=$(cd "$TO" && ls -d 2026* 2>/dev/null | tr '\n' ' ' || true)
# shellcheck disable=SC2029
ssh -n -o BatchMode=yes steammachine "cd ~/$RR/staged/$E && for m in 2026*; do case ' $have ' in *\" \$m \"*) ;; *) echo \$m;; esac; done" > "$L"
[ -s "$L" ] || { echo "nothing new; $(ls "$TO" | wc -l | tr -d ' ') matches here"; exit 0; }
new=$(tr '\n' ' ' < "$L"); T="$TO/.new"; rm -rf "$T"; mkdir "$T"
ssh -n -o BatchMode=yes steammachine "cd ~/$RR/staged/$E && nice -n 19 tar czf - $new" | tar xzf - -C "$T"
ssh -n -o BatchMode=yes steammachine "cd ~/$RR/staged/$E && nice -n 19 find $new -type f | sort | xargs sha256sum" > "$T/SHA256"
( cd "$T" && shasum -a 256 --quiet -c SHA256 ) && for m in $new; do grep "  $m/" "$T/SHA256" >> "$TO/SHA256SUMS"; mv "$T/$m" "$TO/$m"; done; rm -rf "$T"
echo "$(wc -l < "$L" | tr -d ' ') new, all hashes right; $(ls -d "$TO"/2026* | wc -l | tr -d ' ') matches in $TO"
