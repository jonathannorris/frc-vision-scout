#!/bin/bash
# bring.sh <event or run> [whole]: on the Mac (a run of its own, such as 2026onosh-more, brings its matches and the event's photos). From the PC into work/rematch_20261223/<event>/, in the layout of the rented machines' results; every file compared by sha256.
#   without "whole": staged/<event>/<match>/ and data/out/<match>/status.json of the matches finished so far (any time; a match is in staged/ only when complete)
#   whole:           a finished event with everything a later step needs: data/out, data/work without pictures, its photos, queue.json, state.json. Needs "keep_folders" in the plan.
#   results:         a finished event for the site and the checks only: as "whole" without data/work (sightings, crops, photos). That goes from the PC straight to the NAS (pack_work.py): the Mac's disk is small
# Settings: FVS_PC, FVS_WORK (README.md).
set -euo pipefail
PC=${FVS_PC:-frc-pc}; RR=${FVS_REMOTE:-frc-rematch}; E=$1; TO=${FVS_TO:-${FVS_WORK:-$(cd "$(dirname "$0")/../.." && pwd)/data/work}/rematch_20261223}/$E; mkdir -p "$TO"; T="$TO/.new"; rm -rf "$T"; mkdir "$T"; trap 'rm -rf "$T"' EXIT
if [ "${2:-}" = whole ]; then
  ssh -n -o BatchMode=yes "$PC" "python3 -c \"import json,sys,os;sys.exit('$E' not in json.load(open(os.path.expanduser('~/$RR/state.json')))['events_done'])\"" || { echo "$E is not finished"; exit 1; }
  LIST="find staged/$E \$(cd staged/$E && ls -d 2026* | sed 's#.*#data/out/& data/work/&#') data/work/library_match/${E%%-*} -type f ! -name '*.png' ! -name '*.jpg' ! -path '*/.*'"
elif [ "${2:-}" = results ]; then
  ssh -n -o BatchMode=yes "$PC" "python3 -c \"import json,sys,os;sys.exit('$E' not in json.load(open(os.path.expanduser('~/$RR/state.json')))['events_done'])\"" || { echo "$E is not finished"; exit 1; }
  LIST="find staged/$E \$(cd staged/$E && ls -d 2026* | sed 's#.*#data/out/&#') -type f ! -name '*.png' ! -name '*.jpg' ! -path '*/.*'"
else
  LIST="for m in \$(cd staged/$E && ls -d 2026*); do find staged/$E/\$m data/out/\$m/status.json -type f; done"
fi
ssh -n -o BatchMode=yes "$PC" "set -eo pipefail; cd ~/$RR; { $LIST; } | sort > tmp_bring_$E.txt && nice -n 19 xargs -d '\\n' sha256sum < tmp_bring_$E.txt" > "$T/SHA256"
( cd "$TO" && { shasum -a 256 -c "$T/SHA256" 2>/dev/null || true; } | sed -n 's/: OK$//p' ) | sort > "$T/have"; cut -c67- "$T/SHA256" | sort > "$T/all"; comm -13 "$T/have" "$T/all" > "$T/want"
if [ -s "$T/want" ]; then mkdir "$T/f"; ssh -o BatchMode=yes "$PC" "cd ~/$RR && nice -n 19 tar cf - -T -" < "$T/want" | tar xf - -C "$T/f"
  ( cd "$T/f" && grep -Ff "$T/want" "$T/SHA256" | shasum -a 256 --quiet -c - ); ( cd "$T/f" && find . -type d -exec mkdir -p "$TO/{}" \; && find . -type f -exec mv {} "$TO/{}" \; ); fi
if [ "${2:-}" = whole ] || [ "${2:-}" = results ]; then for f in queue.json state.json; do      # the run goes on and rewrites them: as they are now, in one piece
  ssh -n -o BatchMode=yes "$PC" "cat ~/$RR/$f" > "$T/$f"; python3 -c "import json,sys;json.load(open(sys.argv[1]))" "$T/$f"; mv "$T/$f" "$TO/$f"; ( cd "$TO" && shasum -a 256 $f ) >> "$T/SHA256"; done; fi
if [ "${2:-}" = whole ] || [ "${2:-}" = results ]; then python3 - "$TO" "$E" "$T/all" <<'P'      # every match of the entry came now with its export, or was left out there; what lies here from an earlier call does not count
import json,sys
from pathlib import Path
to,run,came=Path(sys.argv[1]),sys.argv[2],set(open(sys.argv[3]).read().split("\n")); q,s=(json.loads((to/f).read_text()) for f in ("queue.json","state.json"))
ms=next((e.get("matches") or [] for e in q["events"] if (e.get("run") or e["event"])==run),[])
bad=[m for m in ms if m not in s.get("left_out",{}) and not came >= {f"staged/{run}/{m}/meta.json",f"staged/{run}/{m}/frames.json",f"data/out/{m}/status.json"}]
sys.exit(f"{run} is not whole: {len(bad)} of {len(ms)} matches without export or record, {bad[:5]}" if bad else 0)
P
fi
mv "$T/SHA256" "$TO/SHA256"; ( cd "$TO" && shasum -a 256 --quiet -c SHA256 )
echo "$(wc -l < "$T/want" | tr -d ' ') files new, all $(wc -l < "$TO/SHA256" | tr -d ' ') right; $(ls -d "$TO/staged/$E"/2026* | wc -l | tr -d ' ') matches, $(du -sh "$TO" | cut -f1) in $TO"
