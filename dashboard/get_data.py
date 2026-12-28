"""Fetch the public match data of one event from frcscout.app, so that the website runs on your own computer.

    python3 dashboard/get_data.py                # Einstein 2026: 16 matches, about 15 MB to fetch
    python3 dashboard/get_data.py 2026onham      # another event, by its Blue Alliance key
    python3 dashboard/server.py                  # then open http://127.0.0.1:8765/app

Standard library only. Writes to data/dashboard/, which git ignores. The lists name every match on the site; only the matches fetched here open.
Do not run it where data/dashboard/ holds your own export: it stops there, because it would write over the lists.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

SITE = "https://frcscout.app/data/"
OUT = Path(__file__).resolve().parent.parent / "data" / "dashboard"
MARK = OUT / "fetched_from_frcscout.txt"


def get(path: str) -> bytes:
    # Cloudflare turns away Python's own name for itself
    ask = urllib.request.Request(SITE + path, headers={"User-Agent": "frc-vision-scout-get-data"})
    with urllib.request.urlopen(ask, timeout=120) as answer:
        return answer.read()


def own_export() -> bool:
    """Is there a list of matches that did not come from the site (or was built anew since)?"""
    if not (OUT / "index.json").exists():
        return False
    said = MARK.read_text().split() if MARK.exists() else []
    return hashlib.sha256((OUT / "index.json").read_bytes()).hexdigest() not in said     # nor in the mark of a download before 27 Dec 2026, which cannot tell


def save(path: str) -> bytes:
    to = OUT / path      # the names come from the lists of the site
    if not to.resolve().is_relative_to(OUT.resolve()):
        sys.exit(f"not a file of the site: {path}")
    body = get(path)
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_bytes(body)
    return body


def main(event: str = "2026cmptx") -> None:
    if own_export():
        sys.exit(f"{OUT} holds an export already (or a download from before 27 Dec 2026: move it away to fetch a new one); nothing fetched")
    zips = json.loads(get("downloads/index.json"))["events"]
    if event not in zips:
        sys.exit(f"no event {event!r} on the site; there are: {', '.join(sorted(zips))}")
    OUT.mkdir(parents=True, exist_ok=True)
    body = get("index.json")
    MARK.write_text(f"Files here come from frcscout.app (dashboard/get_data.py).\nindex.json {hashlib.sha256(body).hexdigest()}\n")
    (OUT / "index.json").write_bytes(body)
    index = json.loads(body)
    lists = ["field.json", "downloads/index.json", "replay3d/team_types.json"]
    lists += [index[k]["file"] for k in ("season", "season_matches") if index.get(k)]
    lists += [e["file"] for e in index["events"].values() if e.get("file")]
    for path in lists:
        try:
            save(path)
        except urllib.error.HTTPError as err:
            print(f"left out: {path} ({err.code})")
    with zipfile.ZipFile(io.BytesIO(get(f"downloads/{zips[event]['file']}"))) as z:
        for name in z.namelist():  # <event>/<match>/meta.json and frames.json; the website wants <match>/...
            parts = Path(name).parts
            if len(parts) == 3 and parts[1].startswith(event + "_") and parts[2] in ("meta.json", "frames.json"):
                (OUT / parts[1]).mkdir(exist_ok=True)
                (OUT / parts[1] / parts[2]).write_bytes(z.read(name))
    print(f"{event}: {zips[event]['matches']} matches in {OUT}\nnow: python3 dashboard/server.py, then http://127.0.0.1:8765/app")


if __name__ == "__main__":
    main(*sys.argv[1:2])
