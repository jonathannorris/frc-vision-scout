"""Copy the 3D match replay's modules into the dashboard: its own repository -> dashboard/js/replay3d/.

    python3 dashboard/copy_replay3d.py            # copy the thirteen files, print what changed
    python3 dashboard/copy_replay3d.py --dry-run  # print what would change, copy nothing

The replay is developed in github.com/jonathannorris/frc-match-3d-replay (this script never writes there). It is looked
for next to this project's folder (../frc-match-3d-replay); FRC_REPLAY3D_DIR names another place. Its commit is noted in
dashboard/replay3d_source.txt, with "+ changes" when its js/ folder held changes that were not committed. The match
page imports dashboard/js/replay3d/replay.js only when the 3D field view is shown (js/field3d.js). The copies are
byte-for-byte: never edit them by hand, re-run this script after the replay changes.

Checks before anything is copied (any failure: nothing is copied, exit status 1):
  - every one of the thirteen source files exists;
  - every outside address the files import (today only js/three.js: one pinned three.js file on cdn.jsdelivr.net)
    is allowed by script-src in dashboard/server.py's Content-Security-Policy, so a new library version cannot be
    copied in without the policy being changed first.
Each file is written to a temporary name and renamed over the old copy. Files in dashboard/js/replay3d/ that are not
among the thirteen are left alone and listed. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent            # dashboard/
ROOT = HERE.parent
REPO = Path(os.environ.get("FRC_REPLAY3D_DIR") or ROOT.parent / "frc-match-3d-replay")
SRC = REPO / "js"
NOTE = HERE / "replay3d_source.txt"
DST = HERE / "js" / "replay3d"
FILES = ["replay.js", "replay-css.js", "sitedata.js", "sim.js", "sim-worker.js", "physics.js", "field.js", "look.js",
         "robots.js", "teamlooks.js", "people.js", "controls.js", "three.js"]
# import / export ... from "<url>" and import("<url>") with an absolute http(s) address
URL_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)["'](https?://[^"']+)["']""")


def short(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def script_src() -> list[str]:
    sys.path.insert(0, str(HERE))
    sys.dont_write_bytecode = True
    from server import CSP  # dashboard/server.py only defines things on import

    for part in CSP.split(";"):
        words = part.split()
        if words and words[0] == "script-src":
            return words[1:]
    return []


def allowed(url: str, sources: list[str]) -> bool:
    # a source with a path ending in "/" allows everything under it; any other path allows that exact file
    for s in sources:
        if not s.startswith("http"):
            continue
        if s.endswith("/") and url.startswith(s):
            return True
        if url == s:
            return True
    return False


def commit() -> str:
    """The replay's commit, and whether its scripts differ from it."""
    def git(*words: str) -> str:
        return subprocess.run(["git", "-C", str(REPO), *words], capture_output=True, text=True).stdout.strip()

    return (git("rev-parse", "HEAD") or "unknown") + (" + changes" if git("status", "--porcelain", "--", "js") else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print what would change; copy nothing")
    a = ap.parse_args(argv)

    missing = [f for f in FILES if not (SRC / f).is_file()]
    if missing:
        print(f"copy_replay3d: missing in {SRC}: {', '.join(missing)}. Nothing copied. "
              "Clone github.com/jonathannorris/frc-match-3d-replay next to this project, or set FRC_REPLAY3D_DIR.", file=sys.stderr)
        return 1
    data = {f: (SRC / f).read_bytes() for f in FILES}

    sources = script_src()
    bad = []
    for f, b in data.items():
        for url in URL_IMPORT.findall(b.decode("utf-8", "replace")):
            if not allowed(url, sources):
                bad.append(f"{f} imports {url}")
    if bad:
        print("copy_replay3d: not allowed by script-src in dashboard/server.py (change the policy first, then copy):\n  "
              + "\n  ".join(bad) + "\nNothing copied.", file=sys.stderr)
        return 1

    changed = 0
    if not a.dry_run:
        DST.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        new, dst = data[f], DST / f
        old = dst.read_bytes() if dst.is_file() else None
        if old == new:
            print(f"  unchanged  {f}")
            continue
        changed += 1
        what = "new      " if old is None else "changed  "
        sizes = f"{len(new)} B" if old is None else f"{len(old)} -> {len(new)} B"
        print(f"  {what}  {f}  ({sizes}, sha256 {short(new)})")
        if not a.dry_run:
            tmp = dst.with_name(f".{f}.tmp-{os.getpid()}")
            tmp.write_bytes(new)
            os.replace(tmp, dst)
    now = commit()
    if not a.dry_run:
        NOTE.write_text(f"github.com/jonathannorris/frc-match-3d-replay {now}\n")
    print(f"  replay version: {now}")
    extra = sorted(p.name for p in DST.iterdir() if p.is_file() and p.name not in FILES and not p.name.startswith(".")) \
        if DST.is_dir() else []
    if extra:
        print(f"  left alone (not among the thirteen): {', '.join(extra)}")
    total = sum(len(b) for b in data.values())
    verb = "would change" if a.dry_run else "changed"
    print(f"copy_replay3d: {len(FILES)} files, {total / 1024:.0f} kB, {changed} {verb} -> {DST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
