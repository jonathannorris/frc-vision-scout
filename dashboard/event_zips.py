"""One ZIP per event for the Data page (/data): every match's meta.json and frames.json, as they are on the site.

    python3 dashboard/event_zips.py                  # make the ZIPs of the events that changed, and the list of them
    python3 dashboard/event_zips.py 2026onnob        # only these events
    python3 dashboard/event_zips.py --check          # change nothing: is every ZIP there, complete and up to date?

Reads data/dashboard/index.json and the match folders; writes data/dashboard/downloads/<event>.zip and
data/dashboard/downloads/index.json. Run it after an export and before hosting/sync.py, so the ZIPs and the match pages have the same
numbers. An event whose matches all have the exported_at they had last time is left as it is, so a rerun after one event's export
makes one ZIP. The version in the list is a hash of the ZIP; the page asks for the file with it (?v=).
Standard library only (Python >= 3.9).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "dashboard"
FILES = ("meta.json", "frames.json")
WHEN = (2026, 1, 1, 0, 0, 0)   # one date for every file inside, so the same matches always make the same ZIP
README = """FRC Vision Scout: the match data of {event}
https://frcscout.app/data

One folder per match, with two files.

meta.json    The match on one page: teams (robots), when each part starts (events), the official result (tba)
             and the totals per robot and per period (tables).
frames.json  What changes during the match. tracks: each robot's position on the field (x, y), its box in the
             video (b0 to b3) and its speed (sp), one value per video frame from tracks_f0 on. overlay: the score
             bar. fuel: each robot's fuel so far.
field.json   The field's size, zones and structures.

Units are metres and metres per second. x runs from the blue wall to the red wall, y across the field toward the
main camera.

Software makes these numbers from the match broadcasts. Fuel per robot is an estimate, so use the low and high
with it. Some team numbers are wrong. Passes are not counted for each robot at present. The numbers change when matches are processed
again: exported_at in meta.json says which version you have.

Free to use however you like. Official results come from The Blue Alliance, https://www.thebluealliance.com
The code: https://github.com/jonathannorris/frc-vision-scout
"""


def by_event(index: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for m in index["matches"]:
        if m.get("event_key"):
            out.setdefault(m["event_key"], []).append(m)
    return {ek: sorted(ms, key=lambda m: m["id"]) for ek, ms in sorted(out.items())}


def made_of(ek: str, matches: list[dict]) -> str:
    """what a ZIP is made of, as a short hash: the matches, which export of each, and the text of the readme"""
    what = [README.format(event=ek), [[m["id"], m["exported_at"]] for m in matches]]
    return hashlib.sha1(json.dumps(what).encode()).hexdigest()[:12]


def members(data: Path, ek: str, matches: list[dict]):
    """(name in the ZIP, content) of everything that belongs in an event's ZIP"""
    yield f"{ek}/README.txt", README.format(event=ek).encode()
    yield f"{ek}/field.json", (data / "field.json").read_bytes()
    for m in matches:
        for name in FILES:
            body = (data / m["id"] / name).read_bytes()
            # the index and the folder must be the same export, or the ZIP would be listed as something it is not
            if name == "meta.json" and json.loads(body).get("exported_at") != m["exported_at"]:
                raise SystemExit(f"error: {m['id']}/meta.json is not the export index.json names; rebuild the index first")
            yield f"{ek}/{m['id']}/{name}", body


def old_field(data: Path, path: Path, ek: str) -> bool:
    """the ZIP holds another field.json than data/dashboard: made_of() does not know that file"""
    try:
        with zipfile.ZipFile(path) as z:
            return z.read(f"{ek}/field.json") != (data / "field.json").read_bytes()
    except (KeyError, zipfile.BadZipFile):
        return True


def make(data: Path, out: Path, ek: str, matches: list[dict]) -> dict:
    tmp = out / f".{ek}.zip.part"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for name, body in members(data, ek, matches):
                info = zipfile.ZipInfo(name, WHEN)
                info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(info, body, compresslevel=6)
        h = hashlib.sha1()
        with tmp.open("rb") as f:
            for part in iter(lambda: f.read(1 << 20), b""):
                h.update(part)
        entry = {"file": f"{ek}.zip", "version": h.hexdigest()[:12], "bytes": tmp.stat().st_size, "matches": len(matches),
                 "newest": max(m["exported_at"] for m in matches), "made_of": made_of(ek, matches)}
        os.replace(tmp, out / f"{ek}.zip")
        return entry
    finally:
        tmp.unlink(missing_ok=True)


def fault(data: Path, out: Path, ek: str, matches: list[dict], entry: dict | None) -> str | None:
    """why an event's ZIP must not be published, or None: compared with the match files, byte for byte"""
    path = out / f"{ek}.zip"
    if not entry or not path.is_file():
        return "missing"
    if entry["made_of"] != made_of(ek, matches):
        return "older than the match files"
    if hashlib.sha1(path.read_bytes()).hexdigest()[:12] != entry["version"]:
        return "not the file the list names"
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for name, body in members(data, ek, matches):
            if name not in names or z.read(name) != body:
                return f"{name} differs"
            names.discard(name)
    return f"has {sorted(names)[0]}, which does not belong there" if names else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("events", nargs="*", help="event keys (default: every event of the index)")
    ap.add_argument("--data", type=Path, default=DATA_DIR, help="the exported data (default: data/dashboard)")
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 when a ZIP is missing, old or wrong")
    a = ap.parse_args(argv)
    if not (a.data / "index.json").is_file():
        sys.exit(f"error: {a.data / 'index.json'} missing: is the data disk mounted?")
    events, out = by_event(json.loads((a.data / "index.json").read_text(encoding="utf-8"))), a.data / "downloads"
    if unknown := [e for e in a.events if e not in events]:
        sys.exit(f"error: not in index.json: {', '.join(unknown)}")
    listing = out / "index.json"
    had = json.loads(listing.read_text(encoding="utf-8"))["events"] if listing.is_file() else {}
    wanted = a.events or list(events)
    if a.check:
        with ThreadPoolExecutor(3) as pool:
            faults = [(ek, f) for ek, f in zip(wanted, pool.map(lambda ek: fault(a.data, out, ek, events[ek], had.get(ek)), wanted)) if f]
        for ek, f in faults:
            print(f"{ek}: {f}")
        print(f"{len(wanted) - len(faults)} of {len(wanted)} ZIPs are complete and up to date")
        return 1 if faults else 0
    out.mkdir(exist_ok=True)
    todo = [ek for ek in wanted if (had.get(ek) or {}).get("made_of") != made_of(ek, events[ek]) or not (out / f"{ek}.zip").is_file()
            or old_field(a.data, out / f"{ek}.zip", ek)]
    with ThreadPoolExecutor(3) as pool:   # three at a time: quick, and light on memory
        for ek, entry in zip(todo, pool.map(lambda ek: make(a.data, out, ek, events[ek]), todo)):
            had[ek] = entry
            print(f"{ek}: {entry['matches']} matches, {entry['bytes'] / 1e6:.1f} MB")
    text = json.dumps({"events": {ek: had[ek] for ek in events if ek in had}}, indent=1) + "\n"
    if not listing.is_file() or listing.read_text(encoding="utf-8") != text:
        tmp = out / ".index.json.part"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, listing)
    print(f"{len(todo)} made, {len(wanted) - len(todo)} already up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
