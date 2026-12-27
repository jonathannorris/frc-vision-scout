#!/bin/bash
# push_code.sh <commit> [first|next|test|fit]: on the Mac. Code of that commit, the TBA files and the tools of this folder to ~/frc-rematch on the PC.
# first: only into ~/frc-rematch/code_first, for the second pass over an event's first matches (ctl first); allowed while the run is going, which keeps its code.
# next: into ~/frc-rematch/code_next, which boundary.sh puts in place between two events.
# test: into ~/frc-rematch/code_test, for a trial beside the run (code_test.sh).
# fit: into ~/frc-rematch/code_fit, for the camera fits of new events (FVS_CODE=code_fit); not while such a unit runs with it.
# Settings: FVS_PC, FVS_PROJECT (README.md).
set -euo pipefail
[ "${1:-HEAD}" != HEAD ] || { echo "name the commit or branch (HEAD would be main's)"; exit 1; }
G=${FVS_GIT_DIR:-$HOME/.local/share/git-dirs/frc-match-tracker.git}; P=${FVS_PROJECT:-$(cd "$(dirname "$0")/../.." && pwd)}; PC=${FVS_PC:-frc-pc}
H=$(cd "$(dirname "$0")" && pwd); C=$(git --git-dir="$G" rev-parse "$1^{commit}"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/code/data/tba" "$T/tools"
git --git-dir="$G" archive "$C" src pyproject.toml docs tests experiments/vast_rematch | tar xf - -C "$T/code"; echo "$C" > "$T/code/COMMIT"
cp "$P"/data/tba/*.json "$T/code/data/tba/"; git --git-dir="$G" show "$C:experiments/vast_rematch/make_base.py" > "$T/tools/make_base.py"; cp "$H"/{make_seeds.py,make_queue.py,check.py,ctl,photos.sh,first.sh,boundary.sh,lane2.py,lane2.sh,absent.py,complete.py,undo_second.py,frc-rematch.service} "$T/tools/"
if grep -rlIE 'X-TBA-Auth-Key|BEGIN [A-Z ]*PRIVATE KEY' "$T/code/data" >/dev/null || find "$T" \( -name '*_key' -o -name '.env' \) | grep -q .; then echo "a key among the files: stop"; exit 1; fi
( cd "$T/code" && find . -type f ! -name CODE.sha256 | sort | xargs shasum -a 256 > CODE.sha256 )
if [ -n "${2:-}" ]; then
  case "$2" in first|next|test|fit) ;; *) echo "first, next, test or fit"; exit 1 ;; esac
  COPYFILE_DISABLE=1 tar czf - --no-xattrs -C "$T" code | ssh -o BatchMode=yes "$PC" "N=$2; "'set -e; cd $HOME/frc-rematch
    if [ $N = first ] && systemctl --user -q is-active frc-rematch-first; then echo "the second pass is running"; exit 1; fi
    rm -rf .newf; mkdir .newf; tar xzf - -C .newf; ( cd .newf/code && sha256sum --quiet -c CODE.sha256 ); rm -rf code_$N; mv .newf/code code_$N; rmdir .newf; echo "code_$N $(cat code_$N/COMMIT), all hashes right"'
  exit 0
fi
COPYFILE_DISABLE=1 tar czf - --no-xattrs -C "$T" code tools | ssh -o BatchMode=yes "$PC" 'set -e; R=$HOME/frc-rematch; mkdir -p $R; cd $R
  if systemctl --user -q is-active frc-rematch frc-rematch-try; then echo "the run is going: ctl stop first"; exit 1; fi
  rm -rf .new; mkdir .new; tar xzf - -C .new; ( cd .new/code && sha256sum --quiet -c CODE.sha256 )
  rm -rf .old; [ ! -e code ] || mv code .old; mv .new/code code; mkdir -p tools; cp .new/tools/* tools/; rm -rf .new .old; cp tools/ctl ctl; chmod +x ctl tools/*.sh
  # (tools/ keeps what was put there by hand: the settings of one event or another)
  # the photo library of the run: empty, no photo of an earlier run
  rm -rf models/base_empty; PYTHONPATH=code/src PYTHONDONTWRITEBYTECODE=1 ~/frc-train/identity/venv/bin/python tools/make_base.py none models/base_empty
  echo "code $(cat code/COMMIT), $(wc -l < code/CODE.sha256) files, all hashes right"'
