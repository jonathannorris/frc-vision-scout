"""Fetch the public match data of one event from frcscout.app, so that the website runs on your own computer.

    python3 dashboard/get_data.py                # Einstein 2026: 16 matches, about 15 MB to fetch
    python3 dashboard/get_data.py 2026onham      # another event, by its Blue Alliance key
    python3 dashboard/server.py                  # then open http://127.0.0.1:8765/app

Standard library only. Writes to data/dashboard/, which git ignores. The lists name every match on the site; only the matches fetched here open.
Do not run it where data/dashboard/ holds your own export: it stops there, because it would write over the lists.
"""
from __future__ import annotations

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


def save(path: str) -> bytes:
    body, to = get(path), OUT / path
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_bytes(body)
    return body


def main(event: str = "2026cmptx") -> None:
    if (OUT / "index.json").exists() and not MARK.exists():
        sys.exit(f"{OUT} holds an export already; nothing fetched")
    zips = json.loads(get("downloads/index.json"))["events"]
    if event not in zips:
        sys.exit(f"no event {event!r} on the site; there are: {', '.join(sorted(zips))}")
    OUT.mkdir(parents=True, exist_ok=True)
    MARK.write_text("Files here come from frcscout.app (dashboard/get_data.py).\n")
    index = json.loads(save("index.json"))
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
