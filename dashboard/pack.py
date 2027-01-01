"""The site's JSON files packed as small as Brotli gets them (quality 11), for the copies under br/ that the pages read.

    python dashboard/pack.py                 pack every JSON file of data/dashboard that has no packed copy yet
    python dashboard/pack.py --prune         and remove the packed copies of files that have changed or gone

Cloudflare packs a file when it sends it, quickly and so less tightly: these are about a third smaller. At about 2 seconds a match that is
work to do once: a packed copy is kept under the checksum of what it was made from (packed/<sha1>.br beside the data folder), so an unchanged file is never
packed again and a changed one can never get an old copy. Uses the `brotli` program (brew install brotli); otherwise standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "dashboard"
PACKED_DIR = DATA_DIR.resolve().parent / "packed"  # beside the data itself, on its disk
BROTLI = shutil.which("brotli") or "/opt/homebrew/bin/brotli"

import site_lists  # noqa: E402  (beside this file)


def place(data: bytes, out: Path = PACKED_DIR) -> Path:
    h = hashlib.sha1(data).hexdigest()
    return out / h[:2] / f"{h}.br"


def packed(data: bytes, out: Path = PACKED_DIR) -> bytes:
    """the packed copy of a file's content: the kept one, or made now, checked by unpacking it, and kept"""
    path = place(data, out)
    if path.is_file():
        return path.read_bytes()
    body = subprocess.run([BROTLI, "-q", "11", "-c"], input=data, capture_output=True, check=True).stdout
    if subprocess.run([BROTLI, "-d", "-c"], input=body, capture_output=True, check=True).stdout != data:
        raise RuntimeError("brotli did not give the same file back")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(body)
    os.replace(f.name, path)
    return body


def names(data: Path) -> list[str]:
    """the JSON files that are on the public address, but for the lists, which are not files here, and the hourly queue"""
    index = json.loads((data / "index.json").read_bytes())
    listed = [f"{m['id']}/{f}.json" for m in index["matches"] for f in ("meta", "frames")]
    small = ["index.json", "season.json", "season_matches.json", "field.json", "replay3d/team_types.json", "downloads/index.json", "icons/index.json"]
    return [n for n in [*small, *(e["file"] for e in index["events"].values() if e.get("file")), *listed] if (data / n).is_file()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, default=DATA_DIR)
    ap.add_argument("--out", type=Path, default=PACKED_DIR)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--prune", action="store_true", help="remove packed copies that belong to no file of today")
    a = ap.parse_args(argv)
    if not (a.data / "index.json").is_file():
        sys.exit(f"error: {a.data / 'index.json'} missing: is the data disk mounted?")
    os.nice(10)

    def one(name: str) -> tuple[Path, int, int]:
        data = (a.data / name).read_bytes()
        return place(data, a.out), len(data), len(packed(data, a.out))

    todo, keep, before, after = names(a.data), set(), 0, 0
    with ThreadPoolExecutor(a.jobs) as pool:
        for i, (path, was, now) in enumerate(pool.map(one, todo), 1):
            keep.add(path)
            before, after = before + was, after + now
            if i % 1000 == 0 or i == len(todo):
                print(f"{i} of {len(todo)} files, {before / 1e9:.2f} GB -> {after / 1e9:.2f} GB", flush=True)
    index = json.loads((a.data / "index.json").read_bytes())
    figures = a.data / "season_matches.json"
    numbers = json.loads(figures.read_bytes()) if figures.is_file() else None
    for body in site_lists.build(index, numbers, site_lists.load_ratings(a.data, index), root=a.data.parent, read=lambda key: (a.data / key).read_bytes()).values():
        packed(body, a.out)
        keep.add(place(body, a.out))
    if a.prune:
        old = [p for p in a.out.glob("??/*.br") if p not in keep]
        for p in old:
            p.unlink()
        print(f"{len(old)} old copies removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
