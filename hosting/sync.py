"""Upload data/dashboard/ to the two R2 buckets behind the hosted dashboard.

The PUBLIC bucket (https://data.frcscout.app/<key>, any website may read it) has everything but library/ and statbotics/.
The public bucket also gets the site's own two extras, made here from what is uploaded: lists/*.json (dashboard/site_lists.py) and br/<key>,
a tightly packed copy of every JSON file (dashboard/pack.py), which Cloudflare unpacks for a program that cannot.
library/, statbotics/, the records of what was uploaded and the old indexes go to the private DATA bucket, which only the Worker reads.

    python3 hosting/sync.py                 # check every file, then upload the new and changed ones; index.json last
    python3 hosting/sync.py --dry-run       # check and say what would be uploaded; change nothing
    python3 hosting/sync.py --check-only    # only the privacy check, no contact with Cloudflare
    python3 hosting/sync.py --force         # upload everything again
    python3 hosting/sync.py --hold-unchecked   # leave out matches where a team was named by software alone
    python3 hosting/sync.py --prune         # also delete bucket files that are no longer in data/dashboard (asks)
    python3 hosting/sync.py --verify        # afterwards, fetch every file through the site and compare

What it does, in order:
  1. Lists data/dashboard/**/*.json, the team icons data/dashboard/icons/<team>.png, the robot photos data/dashboard/library/<event>/<team>/*.jpg and the Data page's
     ZIPs data/dashboard/downloads/<event>.zip (nothing else is ever uploaded) and checks that index.json, every match's meta.json and frames.json, every event file and
     every photo the library lists are present and parse.
  2. Privacy check on every file to be uploaded. Any hit stops the run before anything is uploaded:
     The Blue Alliance key (.tba_key), an email address, a private IP address, a MAC address, a home or local path.
     A photo must be a plain JPEG with no metadata in it (no EXIF, comment or other text block), an icon a plain 40 x 40 PNG.
     A ZIP (made by dashboard/event_zips.py) must hold exactly its event's match files as they are here, field.json
     and the fixed README, and not one byte more; every event must have one and downloads/index.json must name it.
  3. Compares with the bucket's manifest (_sync/manifest.json, written by this script) and uploads what is new or
     changed: photos first (in batches), then match and library files, then the ZIPs, their list
     downloads/index.json, and index.json last, so the site never lists a file that is not there yet (with --verify only
     after the others were fetched through the site and are the same). A file that meets an error of Cloudflare's own servers (500, 502, 503,
     504) is tried six times, a failed batch file by file; any other error stops the run. The index being replaced is kept as _history/index.<time>.json.
  4. Deletes nothing unless --prune is given.

Files are read one at a time (4.7 GB in all), never all together.

Uploads go through `wrangler r2 object put` (photos, icons, match and event files: `wrangler r2 bulk put`) with the login wrangler already has
(`wrangler login`); this script holds no token. Standard library only (Python >= 3.9). Names starting with "_" are never served by the Worker.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import ipaddress
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections.abc import MutableMapping
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.append(str(ROOT / "dashboard"))
import pack  # noqa: E402  dashboard/pack.py
import seasons  # noqa: E402  dashboard/seasons.py
import site_lists  # noqa: E402  dashboard/site_lists.py
DATA_DIR = ROOT / "data" / "dashboard"
KEY_FILE = ROOT / ".tba_key"
PACKED_DIR = pack.PACKED_DIR            # packed copies are kept here, by checksum
CONFIG = HERE / "wrangler.jsonc"
MANIFEST_KEY = "_sync/manifest.json"
PUBLIC_MANIFEST_KEY = "_sync/manifest_public.json"  # what is in the public bucket; the record itself lies in the private one
PRIVATE_RE = re.compile(r"^(?:br/)?(?:library|statbotics|_[a-z]+|frc-\d{4})/")  # never written to the public bucket
PUBLIC_ORIGIN = "https://data.frcscout.app"
ZONE = "657227bc47560aaa3d0682271321220b"  # frcscout.app
PURGE_TOKEN_FILE = ROOT / ".cf_purge_token"  # an API token that may only purge this zone's cache; made and stored by the owner
PURGE_PREFIXES = 100                    # in one purge request; 5 requests a minute, 25 at once (free plan)
PURGE_REQUESTS = 20                     # more than this many: clear the whole host, and all of the Worker's copies, with two requests
WORKER_COPIES = "frcscout.app/data/v2/"  # where src/worker.js keeps its own copies of what it answers under /data/ (its cacheUrl)
# the files it serves that are cleared there too (KEY_RE in worker.js). Not a match's files: a release has thousands of them, and they
# expire after 5 minutes, or are asked for with a version that is checked
WORKER_COPY_RE = re.compile(r"^(?:(?:index|field|season|season_matches|queue|downloads/index|replay3d/team_types)|tba/\d{4}[a-z0-9]{2,12}|lists/(?:seasons|season-202[4-7]|teams-202[457]))\.json$")
# index.json keys naming a file by its content hash: {file, version}. All four are built from every match, so
# --hold-unchecked leaves them out.
HASHED = ("season", "season_matches", "library", "team_types")
LIBRARY = "library/"                    # the robot photo library (#/training): library/index.json, <event>.json, photos
HISTORY_PREFIX = "_history/"
KEY_RE = re.compile(r"^(?:(?:index|field|season|season_matches|queue)\.json|\d{4}[a-z0-9]{2,12}_[a-z0-9]+/(?:meta|frames)\.json"
                    r"|(?:tba|statbotics|library)/\d{4}[a-z0-9]{2,12}\.json|statbotics/season_\d{4}\.json|library/index\.json"
                    r"|replay3d/team_types\.json|downloads/index\.json|lists/(?:seasons|season-202[4-7]|teams-202[457])\.json)$")  # as in src/worker.js
QUEUE_KEY = "queue.json"  # the processing queue: hosting/put_queue.py alone uploads it, every hour; nothing here writes, counts or deletes it
MATCH_FILE_RE = re.compile(r"^\d{4}[a-z0-9]{2,12}_[a-z0-9]+/(?:meta|frames)\.json$")  # go up in batches, like the photos
NOT_OURS_RE = re.compile(r"^frc-\d{4}/")  # in the same bucket but not the site's (the video downloader's, a folder per season): never written, never deleted
BR = "br/"                              # br/<key>: the same JSON, packed with Brotli 11
START = "lists/start.json"
HEADS = ("index.json", START, "lists/seasons.json")  # what the pages start from: last, each with its packed copy
EVENT_FILE_RE = re.compile(r"^(?:tba|lists)/\d{4}[a-z0-9]{2,12}\.json$")  # go up in batches with the match files
LOCAL_RE = re.compile(r"^epa/(?:\d{4}[a-z0-9]{2,12}|season_\d{4})\.json$")  # our own EPA ratings: read on this Mac when season.json is built, never published
PHOTO_RE = re.compile(r"^library/[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\.jpg$")  # as in src/worker.js
ICONS = "icons/"                        # the teams' icons and the list of them (dashboard/team_avatars.py): read from the public bucket's address, not through the Worker
ICON_LIST = ICONS + "index.json"
ICON_RE = re.compile(r"^icons/[1-9]\d{0,4}\.png$")
ICON_SIZE, ICON_BYTES = 40, 8000        # pixels each way, and more bytes than any of them needs
DOWNLOADS = "downloads/"                # the Data page's ZIPs and the list of them (dashboard/event_zips.py)
ZIP_LIST = DOWNLOADS + "index.json"
ZIP_RE = re.compile(r"^downloads/\d{4}[a-z0-9]{2,12}\.zip$")  # as in src/worker.js
FREE_GB, WARN_GB = 10, 8                # what R2 stores for free, and when to say that it is getting full
BATCH = 250              # photos, icons, or match files, per `wrangler r2 bulk put`
RETRY_WAITS = (10, 30, 60, 120, 240)  # seconds between the six tries of one file when Cloudflare itself fails
OUTAGE_LIMIT = 3600     # seconds spent on failed tries in one run; after that it stops
BATCH_SECONDS = 75  # at least this long per full batch: about 200 uploads a minute, under Cloudflare's API limit
HAND_METHODS = {"bumper_read", "hand_read", "override"}  # a team entered by hand rather than read by software

# ---------------------------------------------------------------------------------------------- privacy check
_IP4 = (r"(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
        r"|169\.254\.\d{1,3}\.\d{1,3}|127\.\d{1,3}\.\d{1,3}\.\d{1,3}"
        r"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})")
_MAIL_HOST = r"@(?:[\w-]+(?:\.[\w-]+)+|localhost\b)"
PATTERNS = {
    "email address": re.compile(r"(?<![\w.%+-])[\w.%+-]+" + _MAIL_HOST, re.I),
    "private IP address": re.compile(rf"(?<![\d.]){_IP4}(?![\d.])"),
    "MAC address": re.compile(r"(?<![0-9a-f:-])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f:-])"
                              r"|(?<![\w.])(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}(?![\w.])", re.I),
    "home or local path": re.compile(
        r"/Users/|/home/|/Volumes/|/mnt/|/private/|/var/folders/|/var/home/|(?<![\w./])(?:/root/|~[\w.-]*/)|[A-Za-z]:\\|\\\\Users\\\\|\\Users\\"
        r"|Mobile Documents|\.nosync|\b[\w-]+\.local\b"),
}
# Decoded only: JSON adds quotes and doubles backslashes.
_QUOTED_MAIL = re.compile(r'"(?:[^"\\\r\n]|\\.)+"' + _MAIL_HOST, re.I)
_UNC = re.compile(r"\\\\[\w.-]+\\[^\\\s]+")
_IP6 = re.compile(r"(?<![\w:])(?:f[cd][0-9a-f]{2}|fe[89ab][0-9a-f]|0{0,4}):[0-9a-f:]+(?![\w:])", re.I)
_IP6_PART = re.compile(r"::|:(?:[0-9a-fA-F]{1,4}:){2}")
_MAC_PART = re.compile(r"\.[0-9a-fA-F]{4}\.|[:-](?:[0-9a-fA-F]{2}[:-]){3}")


def json_strings(value):
    """every string in a decoded JSON value, keys included (catches text that was escaped in the file)"""
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            yield v
        elif isinstance(v, dict):
            stack.extend(v.keys())
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)


def private_ipv6(text: str):
    """Check whole addresses: ::1 can also be the end of a public address."""
    if not _IP6_PART.search(text):
        return
    for candidate in _IP6.findall(text):
        try:
            address = ipaddress.IPv6Address(candidate)
        except ValueError:
            continue
        if address.is_loopback or address.is_link_local or address.packed[0] in (0xfc, 0xfd):
            yield candidate


def matches(kind: str, text: str) -> list[str]:
    """every match of one pattern. An email address has an "@" in it, so text without one is not searched for it: that
    pattern tries every long run of letters and digits, and took nine tenths of the whole check on the packed tracks"""
    if kind == "email address" and "@" not in text:
        return []
    if kind == "private IP address":
        found = PATTERNS[kind].findall(text) if "." in text else []
        if ":" in text:
            found.extend(private_ipv6(text))
        return found
    if kind == "MAC address" and (len(text) < 14 or not _MAC_PART.search(text)):
        return []
    if kind == "home or local path" and not ("/" in text or "\\" in text or "." in text or "Mobile Documents" in text):
        return []
    return PATTERNS[kind].findall(text)


def privacy_hits(text: str, decoded, secrets: list[str], extra_paths: list[str]) -> dict[str, list[str]]:
    """kind -> matched texts ([] for the key: it is never kept or printed)"""
    hits: dict[str, list[str]] = {}
    strings = list(json_strings(decoded))
    for secret in secrets:
        if secret in text or any(secret in s for s in strings):
            hits["The Blue Alliance key"] = []
    for kind in PATTERNS:
        found = set(matches(kind, text))
        for s in strings:
            found.update(matches(kind, s))
            if kind == "home or local path" and "\\\\" in s:
                found.update(_UNC.findall(s))
            if kind == "email address" and '"@' in s:
                found.update(_QUOTED_MAIL.findall(s))
        if found:
            hits[kind] = sorted(found)
    for p in extra_paths:
        if p and (p in text or any(p in s for s in strings)):
            hits.setdefault("home or local path", []).append(p)
    return hits


def load_secrets() -> list[str]:
    """the TBA key (and nothing else); held in memory only for the comparison"""
    try:
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        raise ValueError(f"privacy check needs {KEY_FILE.name}: missing or unreadable") from None
    if len(key) < 16:
        raise ValueError(f"privacy check needs at least 16 characters in {KEY_FILE.name}")
    return [key]


def jpeg_problem(data: bytes, secrets: list[str]) -> str | None:
    """why this photo must not be published, or None: it has to be a plain JPEG with nothing but picture data"""
    if data[:2] != b"\xff\xd8" or data[-2:] != b"\xff\xd9":
        return "not a complete JPEG file"
    if any(s.encode() in data for s in secrets):
        return "contains The Blue Alliance key"
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return "not a well-formed JPEG file"
        marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xDA:                      # FF in the picture data is escaped, so FF D9 ends the picture
            if data.find(b"\xff\xd9", i + 2 + size) != len(data) - 2:
                return "has data after the end of the picture or an invalid scan header"
            return None
        if marker == 0xE0:                      # the JFIF header (size and density, no text)
            if data[i + 4:i + 9] != b"JFIF\0" or size > 18:
                return "has an unexpected header block"
        elif marker not in (0xDB, 0xC0, 0xC1, 0xC2, 0xC4, 0xDD):   # tables and picture size only
            return f"has a metadata block (marker 0x{marker:02X}: EXIF, comment or similar)"
        i += 2 + size
    return "not a well-formed JPEG file"


def png_problem(data: bytes, secrets: list[str]) -> str | None:
    """why this icon must not be published, or None: it has to be a small plain PNG with nothing but picture data"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return "not a PNG file"
    if len(data) > ICON_BYTES:
        return f"larger than {ICON_BYTES} bytes"
    if any(s.encode() in data for s in secrets):
        return "contains The Blue Alliance key"
    i, kinds, parts = 8, [], {}
    while i + 12 <= len(data) and kinds[-1:] != [b"IEND"]:
        size, kind = int.from_bytes(data[i:i + 4], "big"), data[i + 4:i + 8]
        body = data[i + 8:i + 8 + size]
        if kind not in (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"):
            return f"has a block that is not picture data ({kind!r}: text, colour profile or similar)"
        if int.from_bytes(data[i + 8 + size:i + 12 + size], "big") != zlib.crc32(kind + body):
            return "not a well-formed PNG file"
        kinds.append(kind)
        parts[kind] = parts.get(kind, b"") + body
        i += 12 + size
    once = [k for k in kinds if k != b"IDAT"]
    if kinds[:1] != [b"IHDR"] or kinds[-1:] != [b"IEND"] or b"IDAT" not in parts or len(once) != len(set(once)) or parts[b"IEND"] or len(parts[b"IHDR"]) != 13:
        return "not a well-formed PNG file"
    if i != len(data):
        return "has data after the end of the picture"
    head = parts[b"IHDR"]
    wide, high, bits, colour = int.from_bytes(head[:4], "big"), int.from_bytes(head[4:8], "big"), head[8], head[9]
    if (wide, high) != (ICON_SIZE, ICON_SIZE) or head[10:] != b"\0\0\0" or colour not in (2, 3, 6):
        return f"not a plain {ICON_SIZE} x {ICON_SIZE} picture"
    colours, clear = len(parts.get(b"PLTE", b"")), len(parts.get(b"tRNS", b""))     # both could hide text
    if bits > 8 or (colour == 3) != (b"PLTE" in parts) or colours % 3 or colours > 3 << bits or clear * 3 > colours:
        return "has a colour table that does not fit the picture"
    d = zlib.decompressobj()
    rows = high * (1 + (wide * bits * {2: 3, 3: 1, 6: 4}[colour] + 7) // 8)
    try:
        pixels = d.decompress(parts[b"IDAT"], rows + 1)
    except zlib.error:
        return "not a well-formed PNG file"
    if len(pixels) != rows or not d.eof or d.unused_data:
        return "has more or less data than its pixels"
    return None


# ---------------------------------------------------------------------------------------------- what to upload
def unchecked(meta: dict) -> bool:
    """a match where some team was named by software alone, or an alliance is flagged for a check"""
    robots = meta.get("robots") or {}
    rows = robots.values() if isinstance(robots, dict) else robots
    if any(r.get("team") and (r.get("identity_method") or "bumper_read") not in HAND_METHODS for r in rows):
        return True
    return any((v or {}).get("needs_check") for v in (meta.get("identity_check") or {}).values())


def plain(key: str) -> str:
    return key.removeprefix(BR)


class Packed:
    """a br/ copy, made (or taken from PACKED_DIR) only when it is asked for"""

    def __init__(self, source: Path | bytes):
        self.source, self.bytes = source, 0

    def read(self) -> bytes:
        data = self.source if isinstance(self.source, bytes) else self.source.read_bytes()
        body = pack.packed(data, PACKED_DIR)
        if unpacked(body) != data:
            sys.exit(f"error: a packed copy in {PACKED_DIR} does not unpack to its file: {pack.place(data, PACKED_DIR).name}")
        self.bytes = len(body)
        return body


def unpacked(body: bytes) -> bytes:
    return subprocess.run([pack.BROTLI, "-d", "-c"], input=body, capture_output=True, check=True).stdout


def add_site_files(files: "Files") -> None:
    """lists/ from the very index.json that goes up, and a packed copy of every JSON file of the public bucket"""
    index = json.loads(files["index.json"])
    entry = index.get("season_matches")
    try:
        lists = site_lists.build(index, json.loads(files[entry["file"]]) if entry else None, site_lists.load_ratings(DATA_DIR, index), root=DATA_DIR.parent, read=files.__getitem__)
    except (ValueError, KeyError) as e:
        sys.exit(f"error: the lists cannot be made from index.json: {e!r}")
    for key, data in lists.items():
        files[key] = data
    for key in [k for k in files if k.endswith(".json") and not PRIVATE_RE.match(k)]:
        files[BR + key] = Packed(files.source[key])


class Files(MutableMapping):
    """key -> bytes, read from disk each time it is asked for: all files together do not fit in memory"""

    def __init__(self, source: dict[str, Path | bytes] | None = None):
        self.source = dict(source or {})     # a Path, or the bytes themselves (an index.json made here)

    def __getitem__(self, key: str) -> bytes:
        v = self.source[key]
        return v if isinstance(v, bytes) else v.read() if isinstance(v, Packed) else v.read_bytes()

    def __setitem__(self, key: str, value: "Path | bytes | Packed") -> None:
        self.source[key] = value

    def __delitem__(self, key: str) -> None:
        del self.source[key]

    def __iter__(self):
        return iter(self.source)

    def __len__(self) -> int:
        return len(self.source)

    def __contains__(self, key) -> bool:     # Mapping's own would read the file
        return key in self.source

    def size(self, key: str) -> int:
        v = self.source[key]
        return len(v) if isinstance(v, bytes) else v.bytes if isinstance(v, Packed) else v.stat().st_size  # Packed: 0 until it was read

    def only(self, keys) -> "Files":
        return Files({k: v for k, v in self.source.items() if k in keys})


def collect(hold_unchecked: bool) -> tuple[Files, list[str]]:
    """key -> bytes for everything to publish, and the ids of matches held back"""
    index_path = DATA_DIR / "index.json"
    if not index_path.is_file():
        sys.exit(f"error: {index_path} missing; run the exporter first")
    files = Files()
    for p in sorted(DATA_DIR.rglob("*.json")):
        rel = p.relative_to(DATA_DIR).as_posix()
        if p.is_symlink() or not p.is_file() or any(part.startswith((".", "_")) for part in rel.split("/")):
            continue
        if LOCAL_RE.match(rel) or rel == QUEUE_KEY:  # a copy of the queue here is for the local server, and may be old
            continue
        if not KEY_RE.match(rel) and rel != ICON_LIST:
            sys.exit(f"error: {rel}: not a file the hosted site serves (KEY_RE here and in src/worker.js)")
        files[rel] = p
    # the team icons: exactly those the list names, each at the version it names
    if ICON_LIST in files:
        versions = json.loads(files[ICON_LIST])["icons"]
        found = {p.relative_to(DATA_DIR).as_posix(): p for p in sorted((DATA_DIR / "icons").glob("*.png"))}
        if set(found) != {f"{ICONS}{t}.png" for t in versions}:
            sys.exit(f"error: {ICON_LIST} does not name the icons beside it; run dashboard/team_avatars.py again")
        for rel, p in found.items():
            if p.is_symlink() or not ICON_RE.match(rel) or not hashlib.sha1(p.read_bytes()).hexdigest().startswith(versions[p.stem]):
                sys.exit(f"error: {rel} is not the icon {ICON_LIST} names; run dashboard/team_avatars.py again")
            files[rel] = p
    # the robot photos, only where the Worker serves them
    for p in sorted((DATA_DIR / "library").rglob("*.jpg")) if (DATA_DIR / "library").is_dir() else []:
        rel = p.relative_to(DATA_DIR).as_posix()
        if p.is_symlink() or not p.is_file() or any(part.startswith((".", "_")) for part in rel.split("/")):
            continue
        if not PHOTO_RE.match(rel):
            sys.exit(f"error: {rel}: the hosted site serves photos only as library/<event>/<team>/<name>.jpg")
        files[rel] = p
    # the Data page's ZIPs, only where the Worker serves them (a ".part" of event_zips.py is one still being made)
    for p in sorted((DATA_DIR / "downloads").glob("*.zip")):
        rel = p.relative_to(DATA_DIR).as_posix()
        if p.is_symlink() or not p.is_file() or not ZIP_RE.match(rel):
            sys.exit(f"error: {rel}: the hosted site serves ZIPs only as downloads/<event>.zip")
        files[rel] = p

    index = json.loads(files["index.json"])
    held: list[str] = []
    for m in index.get("matches", []):
        mid = m["id"]
        for name in ("meta.json", "frames.json"):
            if f"{mid}/{name}" not in files:
                sys.exit(f"error: index.json lists {mid} but {mid}/{name} is missing")
        if hold_unchecked and unchecked(json.loads(files[f"{mid}/meta.json"])):
            held.append(mid)
    for ek, e in (index.get("events") or {}).items():
        if e.get("file") and e["file"] not in files:
            sys.exit(f"error: index.json lists {e['file']} for {ek} but it is missing")

    # season.json and season_matches.json: the page asks for <file>?v=<version from the index>, cached for a year,
    # so each file and the index must be written together
    for name in HASHED:
        entry = index.get(name) or {}
        if not entry.get("file"):
            continue
        if entry["file"] not in files:
            sys.exit(f"error: index.json lists {entry['file']} but it is missing")
        if json.loads(files[entry["file"]]).get("version") != entry.get("version"):
            sys.exit(f"error: {entry['file']} is not the version index.json names; rebuild the index "
                     "(frc_vision_scout.dashboard_export.write_index) and run this again")

    # the photo library: every event file at the version its index names, every photo it lists present and unchanged
    lib = index.get("library") or {}
    if lib.get("file"):
        for ek, e in (json.loads(files[lib["file"]]).get("events") or {}).items():
            key = LIBRARY + e["file"]
            if key not in files:
                sys.exit(f"error: {lib['file']} lists {e['file']} for {ek} but it is missing")
            event = json.loads(files[key])
            if event.get("version") != e.get("version"):
                sys.exit(f"error: {key} is not the version {lib['file']} names; export the library again")
            for t in event.get("teams") or []:
                for ph in t.get("photos") or []:
                    img = LIBRARY + ph["img"]
                    if img not in files:
                        sys.exit(f"error: {key} lists the photo {ph['img']} but it is missing")
                    if ph.get("v") and not hashlib.sha1(files[img]).hexdigest().startswith(ph["v"]):
                        sys.exit(f"error: {img} is not the photo {key} names (its ?v= differs); export the library again")

    if hold_unchecked:
        # a match folder the index does not name (an export that was cut off, an index not rebuilt) has not been looked at here at all
        loose = sorted({k.split("/")[0] for k in files if MATCH_FILE_RE.match(k)} - {m["id"] for m in index.get("matches", [])})
        for key in [k for k in files if k.split("/")[0] in loose]:
            del files[key]
        if loose:
            print(f"--hold-unchecked: left out, not in index.json: {', '.join(loose)}")
    if held:
        # the library's photos come from every match, the held ones included: publish none of it
        for key in [k for k in files if k.startswith(LIBRARY)]:
            del files[key]
        # so do the ZIPs
        if zips := [k for k in files if k.startswith(DOWNLOADS)]:
            for key in zips:
                del files[key]
            print("--hold-unchecked: the Data page's ZIPs left out (they include the held matches); ZIPs already in the "
                  "bucket stay there")
        gone = set(held)
        for name in HASHED:
            # built from every match, the held ones included: do not publish it at all, also one that is left from an earlier build
            entry = index.pop(name, None) or {}
            for key in {entry.get("file"), f"{name}.json", f"replay3d/{name}.json"} & set(files):
                del files[key]
            if entry.get("file"):
                print(f"--hold-unchecked: {entry['file']} left out (it includes the held matches); the pages will "
                      "say those numbers are not available")
        index["matches"] = [m for m in index["matches"] if m["id"] not in gone]
        teams = {t: [e for e in rows if e.get("match") not in gone] for t, rows in (index.get("teams") or {}).items()}
        index["teams"] = {t: rows for t, rows in teams.items() if rows}
        files["index.json"] = json.dumps(index, separators=(",", ":")).encode()
        for key in [k for k in files if k.split("/")[0] in gone]:
            del files[key]
    return files, held


# ---------------------------------------------------------------------------------------------- the Data page's ZIPs
def event_zips():
    """dashboard/event_zips.py, which makes the ZIPs: what belongs in one is written there, once"""
    spec = importlib.util.spec_from_file_location("event_zips", ROOT / "dashboard" / "event_zips.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def zip_problem(data: bytes, expected) -> str | None:
    """why this ZIP must not be published, or None. expected: (name, content) of everything that belongs in it. Nothing
    else may be there, also where an unzip program would not show it: no other or second entry, no comment or extra
    field, no byte before, between or after the entries or behind the end of an entry's content."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, ValueError) as e:
        return f"not a ZIP file ({e})"
    infos = {}
    for i in z.infolist():
        if i.orig_filename in infos:
            return f"has {i.orig_filename} twice"
        if i.comment or i.extra or i.flag_bits or i.compress_type != zipfile.ZIP_DEFLATED:
            return f"{i.orig_filename} has a comment, an extra field or an unexpected setting"
        infos[i.orig_filename] = i
    if z.comment:
        return "has a comment"
    at = 0
    for i in infos.values():                    # one entry right after the other, from the first byte
        name = i.orig_filename.encode()
        start = i.header_offset + 30 + len(name)
        if (i.header_offset != at or data[at:at + 4] != b"PK\x03\x04" or data[at + 30:start] != name
                or data[at + 26:at + 30] != len(name).to_bytes(2, "little") + b"\0\0"):
            return f"has something unexpected before {i.orig_filename}"
        at = start + i.compress_size
    # then the table of contents and the 22-byte end record, and that is all
    if z.start_dir != at or len(data) != at + sum(46 + len(n.encode()) for n in infos) + 22:
        return "has something unexpected around its table of contents"
    left = set(infos)
    for name, body in expected:
        if name not in left:
            return f"lacks {name}"
        left.discard(name)
        i = infos[name]
        start = i.header_offset + 30 + len(name.encode())
        d = zlib.decompressobj(-15)
        try:
            content = d.decompress(data[start:start + i.compress_size], len(body) + 1)
        except zlib.error:
            return f"{name} cannot be unpacked"
        if content != body or not d.eof or d.unused_data:
            return f"{name} is not the file in data/dashboard"
    return f"has {sorted(left)[0]}, which does not belong there" if left else None


def check_zips(files: Files, changed: set[str] | None, secrets: list[str], extra_paths: list[str]) -> list[tuple[str, str]]:
    """(key, problem) for the ZIPs and their list; [] when all is well or there are none. With `changed` (--changed-only) a
    ZIP is opened only when it or a file in it differs from the last upload; the rest is checked for every event."""
    if not any(k.startswith(DOWNLOADS) for k in files):
        return []
    if ZIP_LIST not in files:
        return [(ZIP_LIST, "missing; run dashboard/event_zips.py")]
    ez = event_zips()
    events = ez.by_event(json.loads(files["index.json"]))
    listed = json.loads(files[ZIP_LIST])["events"]
    bad = [(k, "not the ZIP of an event of index.json that the list names") for k in files
           if ZIP_RE.match(k) and (k[len(DOWNLOADS):-4] not in events or k[len(DOWNLOADS):-4] not in listed)]
    bad += [(ZIP_LIST, f"names {ek}, which is not in index.json") for ek in listed if ek not in events]

    def one(ek: str) -> str | None:
        key, entry, matches = f"{DOWNLOADS}{ek}.zip", listed.get(ek), events[ek]
        if not entry or key not in files:
            return "missing; run dashboard/event_zips.py"
        if entry["made_of"] != ez.made_of(ek, matches):
            return "older than its match files; run dashboard/event_zips.py"
        data = files[key]
        if (entry["file"], entry["version"], entry["bytes"], entry["matches"]) != (
                f"{ek}.zip", hashlib.sha1(data).hexdigest()[:12], len(data), len(matches)):
            return "not the file the list names; run dashboard/event_zips.py"
        inside = {key, "field.json"} | {f"{m['id']}/{name}" for m in matches for name in ez.FILES}
        if changed is not None and not inside & changed:
            return None
        readme = ez.README.format(event=ek)
        if kinds := privacy_hits(readme, readme, secrets, extra_paths):
            return f"its README contains {', '.join(kinds)}"
        return zip_problem(data, ez.members(DATA_DIR, ek, matches))

    with ThreadPoolExecutor(3) as pool:          # three at a time: quick, and light on memory
        bad += [(f"{DOWNLOADS}{ek}.zip", p) for ek, p in zip(events, pool.map(one, events)) if p]
    return bad


# ---------------------------------------------------------------------------------------------- wrangler
def bucket_name() -> str:
    m = re.search(r'"bucket_name"\s*:\s*"([^"]+)"', CONFIG.read_text(encoding="utf-8"))
    if not m:
        sys.exit(f"error: no bucket_name in {CONFIG}")
    return m.group(1)


def public_bucket() -> str:
    m = re.search(r'"binding"\s*:\s*"PUBLIC"\s*,\s*"bucket_name"\s*:\s*"([^"]+)"', CONFIG.read_text(encoding="utf-8"))
    if not m:
        sys.exit(f"error: no PUBLIC bucket in {CONFIG}")
    return m.group(1)


def bucket_of(key: str) -> str:
    return bucket_name() if PRIVATE_RE.match(key) else public_bucket()


def cache_control(bucket: str, key: str) -> str | None:
    """How long browsers (max-age) and Cloudflare (s-maxage) keep a plain address of the public bucket. ?v= addresses get a
    year from the zone's rules. Without the purge token nothing can clear Cloudflare's copy, so it stays as short as the browser's."""
    if bucket != public_bucket():
        return None
    key = plain(key)
    browser = 60 if key in HEADS else 86400 if key in ("field.json", "replay3d/team_types.json") else 300
    cdn = 3600 if key in (*HEADS, QUEUE_KEY) and PURGE_TOKEN_FILE.is_file() else min(browser, 300)
    return f"public, max-age={browser}, s-maxage={cdn}"


def purge(keys: list[str]) -> bool:
    """Clears Cloudflare's copies of these files. True when done, or when there is no token (they expire in 5 minutes). By prefix,
    not by address: Cloudflare keeps a copy per asking website (Origin), and only a prefix clears them all. A match is one prefix.
    The Worker's copies (/data/ on the site's own address) lie under another host, so they are named as well."""
    if not keys or not PURGE_TOKEN_FILE.is_file():
        return True
    token = PURGE_TOKEN_FILE.read_text(encoding="utf-8").strip()
    host = PUBLIC_ORIGIN.split("//")[1]
    many = sum(bool(ICON_RE.match(k)) for k in keys) > PURGE_PREFIXES    # the first upload of all icons: one prefix
    prefixes = sorted({f"{host}/{k.rsplit('/', 1)[0] if MATCH_FILE_RE.match(plain(k)) or (many and ICON_RE.match(k)) else k}" for k in keys})
    worker = sorted({WORKER_COPIES + k for k in keys if WORKER_COPY_RE.match(k)})

    def parts(names: list[str]) -> list[dict]:
        return [{"prefixes": names[n:n + PURGE_PREFIXES]} for n in range(0, len(names), PURGE_PREFIXES)]
    bodies = parts(prefixes + worker)
    if len(bodies) > PURGE_REQUESTS:
        bodies = [{"hosts": [host]}, *parts([WORKER_COPIES.rstrip("/")])]
    for body in bodies:
        req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/zones/{ZONE}/purge_cache", method="POST",
                                     data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        for wait in (5, 30, 60, None):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    ok, why = bool(json.load(r).get("success")), "refused"
            except (OSError, ValueError) as e:     # never the request itself: it holds the token
                ok, why = False, f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
            if ok:
                break
            if wait is None:
                print(f"  purge FAILED ({why})")
                return False
            time.sleep(wait)
    return True


def address(site: str, key: str) -> str:
    """where a file is read: the public bucket's own address, or through the Worker"""
    return f"{site}/data/{key}" if PRIVATE_RE.match(key) else f"{PUBLIC_ORIGIN}/{key}"


def site_origin() -> str | None:
    m = re.search(r'"pattern"\s*:\s*"([^"/*]+)"', CONFIG.read_text(encoding="utf-8"))
    return f"https://{m.group(1)}" if m else None


def wrangler(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    exe = shutil.which("wrangler")
    cmd = ([exe] if exe else ["npx", "--yes", "wrangler"]) + list(args)
    return subprocess.run(cmd, cwd=HERE, capture_output=True) if capture else subprocess.run(
        cmd, cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


CLIENT_ERROR_RE = re.compile(r"(?:- |\| |Error code |status(?: code)?:? )4\d\d\b")
SERVER_ERROR_RE = re.compile(r"(?:- |\| )50[0234]: |Error code 50[0234]\b|internal ?error|\b50[0234]:? (?:Internal Server Error|Bad Gateway|Service Unavailable|Gateway Time-?out)", re.I)
outage = {"seconds": 0.0}  # time lost to Cloudflare's own errors in this run


def said(r: subprocess.CompletedProcess) -> str:
    return b"\n".join(x for x in (r.stdout, r.stderr) if x).decode(errors="replace")


def cloudflares_fault(text: str) -> bool:
    """Is it an error of Cloudflare's own servers (500, 502, 503, 504, "internal error")? The answer can be a whole web page, so
    all of the text counts, not its end. A 4xx anywhere in it is never one: that is ours to look at."""
    return bool(SERVER_ERROR_RE.search(text)) and not CLIENT_ERROR_RE.search(text)


def reason(text: str) -> str:
    """what went wrong in a line or a few, without the web page a 502 comes with"""
    m = re.search(r"[^\n]*(?:Failed to fetch|APIError)[^\n]*", text) or SERVER_ERROR_RE.search(text)
    return m.group(0).strip()[:400] if m and cloudflares_fault(text) else text.strip()[-1200:]


def patiently(what: str, call) -> subprocess.CompletedProcess:
    """call() until it works or has failed six times; only errors of Cloudflare's own are tried again"""
    for n in range(len(RETRY_WAITS) + 1):
        began = time.monotonic()
        r = call()
        if r.returncode == 0 or not cloudflares_fault(said(r)):
            return r
        if n == len(RETRY_WAITS):
            print(f"  {what}: failed {n + 1} times")
            break
        print(f"  {what}: Cloudflare server error, try {n + 1} of {len(RETRY_WAITS) + 1}; again in {RETRY_WAITS[n]} s ({reason(said(r))[:160]})", flush=True)
        time.sleep(RETRY_WAITS[n])
        outage["seconds"] += time.monotonic() - began
        if outage["seconds"] > OUTAGE_LIMIT:
            sys.exit(f"error: Cloudflare server errors for more than {OUTAGE_LIMIT // 60} minutes in this run; stopped at {what}")
    return r


def r2_get(bucket: str, key: str) -> bytes | None:
    """the object, or None if the bucket does not have it"""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "object"
        r = patiently(f"read {key}", lambda: wrangler("r2", "object", "get", f"{bucket}/{key}", "--file", str(out), "--remote", capture=True))
        if r.returncode == 0 and out.is_file():
            return out.read_bytes()
        msg = (r.stderr + r.stdout).decode(errors="replace")
        if re.search(r"specified key does not exist|NoSuchKey|\b10007\b", msg):      # not any "404" or "does not exist": a missing bucket or a wrong login is no empty bucket
            return None
        sys.exit(f"error: could not read {key} from the bucket:\n{msg.strip()[-600:]}")


def content_type(key: str) -> str:
    return "image/jpeg" if key.endswith(".jpg") else "image/png" if key.endswith(".png") else "application/zip" if key.endswith(".zip") else "application/json"


def cache_args(bucket: str, key: str) -> list[str]:
    cc = cache_control(bucket, key)
    return (["--cache-control", cc] if cc else []) + (["--content-encoding", "br"] if key.startswith(BR) else [])


def ours_only(key: str, bucket: str = "") -> None:
    """stops before anything of somebody else's in the bucket is written or deleted, or a private file goes to the public one"""
    if PRIVATE_RE.match(key) and bucket == public_bucket():
        sys.exit(f"error: {key} must not go to the public bucket")
    if NOT_OURS_RE.match(key):
        sys.exit(f"error: {key} is not the site's own file; nothing here may change it")


def r2_put(bucket: str, key: str, data: bytes) -> None:
    ours_only(key, bucket)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "object"
        src.write_bytes(data)
        r = patiently(key, lambda: wrangler("r2", "object", "put", f"{bucket}/{key}", "--file", str(src),
                                            "--content-type", content_type(key), *cache_args(bucket, key), "--remote", capture=True))
    if r.returncode != 0:
        sys.exit(f"error: upload of {key} failed:\n{reason(said(r))}")


def r2_put_many(bucket: str, keys: list[str], read) -> None:
    """a batch of files of one type in a single wrangler call (one call each, thousands of small files take hours).
    If Cloudflare's servers fail during it, its files go up one by one, each with its own tries."""
    for key in keys:
        ours_only(key, bucket)
    kind, = {content_type(key) for key in keys}
    with tempfile.TemporaryDirectory() as tmp:
        pairs = []
        for n, key in enumerate(keys):
            src = Path(tmp) / str(n)
            src.write_bytes(read(key))
            pairs.append({"key": key, "file": str(src)})
        listing = Path(tmp) / "list.json"
        listing.write_text(json.dumps(pairs), encoding="utf-8")
        r = wrangler("r2", "bulk", "put", bucket, "--filename", str(listing), "--content-type", kind, *cache_args(bucket, keys[0]),
                     "--concurrency", "8", "--remote", capture=True)
    if r.returncode != 0 and cloudflares_fault(said(r)):
        print(f"  a batch of {len(keys)} files: Cloudflare server error; sending them one by one ({reason(said(r))[:160]})", flush=True)
        time.sleep(RETRY_WAITS[0])
        for key in keys:
            r2_put(bucket, key, read(key))
        return
    if r.returncode != 0:
        out = [ln for ln in r.stdout.decode(errors="replace").splitlines() if ln.strip() and not ln.startswith("Uploaded ")]
        msg = "\n".join(out[-8:] + [r.stderr.decode(errors="replace").strip()[-1200:]])
        sys.exit(f"error: upload of {len(keys)} files failed (run this again; files already recorded are skipped):\n{msg}")


def r2_delete(bucket: str, key: str) -> None:
    ours_only(key)
    r = wrangler("r2", "object", "delete", f"{bucket}/{key}", "--remote")
    if r.returncode != 0:
        sys.exit(f"error: delete of {key} failed:\n{r.stderr.decode(errors='replace').strip()[-600:]}")


# ---------------------------------------------------------------------------------------------- verify
def records() -> tuple[dict, dict, dict]:
    """the private bucket's record, the public bucket's, and what of data/dashboard is up, from each the part that is its own"""
    raw, raw_public = r2_get(bucket_name(), MANIFEST_KEY), r2_get(bucket_name(), PUBLIC_MANIFEST_KEY)
    private = json.loads(raw) if raw else {"files": {}}
    public = json.loads(raw_public) if raw_public else {"files": {}}
    known = {k: v for k, v in private.get("files", {}).items() if PRIVATE_RE.match(k)}
    known |= {k: v for k, v in public.get("files", {}).items() if not PRIVATE_RE.match(k)}
    return private, public, known


def fetch_live(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "frc-sync-verify"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("X-Data-Source", "?")


def fetch_again(url: str) -> tuple[bytes, str]:
    """fetch_live, up to four times: one lost connection says nothing about the file"""
    for wait in (2, 5, 15):
        try:
            return fetch_live(url)
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise
        except OSError:
            pass
        time.sleep(wait)
    return fetch_live(url)


def same_but_time(a: bytes, b: bytes) -> bool:
    """two copies of a content-hashed file that differ only in generated_at"""
    try:
        da, db = json.loads(a), json.loads(b)
    except ValueError:
        return False
    if not (isinstance(da, dict) and isinstance(db, dict)):
        return False
    da.pop("generated_at", None)
    db.pop("generated_at", None)
    return da == db


def verify(origin: str, files: Files) -> bool:
    """Fetch what the page would fetch, through the public address, and compare it with data/dashboard.

    The page asks for match files as ?v=<exported_at>, event files as ?v=<generated_at> and the two season files
    and the photo library's index as ?v=<their content hash> (all from index.json); the library's event files and
    photos as ?v=<the version the library names>. So those must match at once. A file asked for WITHOUT ?v= (field.json, or a match file fetched by hand) can be
    an older copy for up to 5 minutes; that is reported, not counted as a failure.
    """
    local_index = files["index.json"]
    url = address(origin, "index.json")
    print(f"verify through {origin} (waiting up to 90 s for the index, which is cached for 60 s)")
    deadline = time.monotonic() + 90
    while True:
        try:
            body, src = fetch_live(url)
        except Exception as e:  # noqa: BLE001 - report and carry on; the upload itself already succeeded
            print(f"  index.json: fetch failed ({e})")
            return False
        if body == local_index:
            print(f"  ok    index.json (from {src})")
            break
        if time.monotonic() >= deadline:
            print("  STALE index.json: the site still serves an older index after 90 s")
            return False
        time.sleep(10)
    good = compare(origin, files)
    print("verify: the site serves the files in data/dashboard" if good else "verify FAILED: see above")
    return good


def compare(origin: str, files: Files, keys=None) -> bool:
    """every file but index.json (or only these keys), asked for as the pages will with the index that is here"""
    index = json.loads(files["index.json"])
    version = {m["id"]: m.get("exported_at") for m in index.get("matches", [])}
    # the photo library: event files ?v=<version in library/index.json>, photos ?v=<start of the file's SHA-1>
    lib_version = {k: hashlib.sha1(files[k]).hexdigest()[:10] for k in files if k.endswith(".jpg")}
    if ICON_LIST in files:                     # the icons: ?v=<version in icons/index.json>
        lib_version |= {f"{ICONS}{t}.png": v for t, v in json.loads(files[ICON_LIST])["icons"].items()}
    if ZIP_LIST in files:                      # the ZIPs: ?v=<version in downloads/index.json>
        for e in json.loads(files[ZIP_LIST])["events"].values():
            lib_version[DOWNLOADS + e["file"]] = e["version"]
    if START in files:                         # the lists: ?v=<version in lists/start.json>
        start = json.loads(files[START])
        for entry in start.get("summaries", {}).values():
            lib_version[entry["file"]] = entry["version"]
        for e in start["events"].values():
            lib_version[e["list"]["file"]] = e["list"]["version"]
    lib_file = (index.get("library") or {}).get("file")
    if lib_file in files:
        for e in (json.loads(files[lib_file]).get("events") or {}).values():
            lib_version[LIBRARY + e["file"]] = e.get("version")
    good = True
    for asked in sorted(k for k in (files if keys is None else keys) if k != "index.json"):
        key = plain(asked)                     # a packed copy arrives unpacked here, so it is compared with the plain file
        if key not in files:                   # its plain file is not in this selection
            continue
        head = key.split("/", 1)[0]
        v = version.get(head) if "/" in key else None
        if v is None:
            v = lib_version.get(key)
        if v is None and head == "tba":
            v = index.get("generated_at")
        hashed = next((index[n] for n in HASHED if key == (index.get(n) or {}).get("file")), None)
        if v is None and hashed:
            v = hashed.get("version")               # the pages ask for season.json?v=<content hash>
        full = address(origin, asked) + (f"?v={urllib.parse.quote(v, safe='')}" if v else "")
        try:
            body, src = fetch_again(full)
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {asked}: fetch failed ({e})")
            good = False
            continue
        local = files[key]
        if body == local:
            print(f"  ok    {asked} (from {src})")
        elif hashed and same_but_time(body, local):
            # a rebuild with nothing changed keeps the version, so the page keeps the copy it already has
            print(f"  ok    {asked} (from {src}; same content and version, written at another time)")
        elif v:
            print(f"  FAIL  {asked}?v={v}: the site serves a different file ({len(body)} bytes, local {len(local)})")
            good = False
        else:
            print(f"  older {asked}: asked for without ?v=, so an older copy can be served for up to 5 minutes")
    return good


# ---------------------------------------------------------------------------------------------- main
def rank(key: str) -> int:
    """the order of the upload: photos and icons, the files that go in batches, their packed copies, the rest, ZIPs, their list, season files, index and start list"""
    k = plain(key)
    if k.endswith((".jpg", ".png")):
        return 0
    if MATCH_FILE_RE.match(k) or EVENT_FILE_RE.match(k):
        return 2 if key.startswith(BR) else 1
    return 7 if k in HEADS else 6 if k in ("season.json", "season_matches.json") else 5 if k == ZIP_LIST else 4 if k.endswith(".zip") else 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Upload data/dashboard/ to the dashboard's R2 buckets")
    ap.add_argument("--dry-run", action="store_true", help="check and list; upload and delete nothing")
    ap.add_argument("--check-only", action="store_true", help="privacy check only; no contact with Cloudflare")
    ap.add_argument("--force", action="store_true", help="upload every file, changed or not")
    ap.add_argument("--hold-unchecked", action="store_true",
                    help="leave out matches where a team was named by software alone (automatic read, elimination, "
                         "fill) or an alliance is flagged for a check; index.json is uploaded without them")
    ap.add_argument("--prune", action="store_true",
                    help="also delete bucket files this script uploaded earlier that are no longer in data/dashboard")
    ap.add_argument("--yes", action="store_true", help="with --prune: do not ask before deleting")
    ap.add_argument("--show-matches", action="store_true",
                    help="print what the privacy check matched (never the Blue Alliance key)")
    ap.add_argument("--changed-only", action="store_true",
                    help="privacy-check and --verify only the files that differ from what this script last uploaded "
                         "(every file already in the bucket passed the check when it went up); minutes faster for "
                         "a small update. Without it every file is checked and verified again")
    ap.add_argument("--verify", action="store_true", help="afterwards, fetch every file through the public address, as the page would, and compare")
    a = ap.parse_args(argv)
    if a.prune and a.hold_unchecked:
        ap.error("--prune does not go with --hold-unchecked: what is held back (its matches, every photo, ZIP and season file) would count as gone and be deleted")

    try:
        secrets = load_secrets()
    except ValueError as e:
        print(f"privacy check FAILED: {e}; nothing was uploaded")
        return 2
    files, held = collect(a.hold_unchecked)
    seasons.needed(DATA_DIR.parent)
    add_site_files(files)
    total = sum(files.size(k) for k in files)
    print(f"{len(files)} files, {total / 1e6:.2f} MB to publish from {DATA_DIR}")
    if held:
        print(f"held back (teams not checked): {', '.join(held)}")

    # a packed copy goes by the checksum of the file it was made from: the copy itself is read only to upload it
    digest = {k: hashlib.sha256(files[k]).hexdigest() for k in files if not k.startswith(BR)}
    digest |= {k: digest[plain(k)] for k in files if k.startswith(BR)}

    def read(key: str) -> bytes:
        """a file to upload, still the one that was checked"""
        data = files[plain(key)]
        if hashlib.sha256(data).hexdigest() != digest[key]:
            sys.exit(f"error: {key} changed while this was running; run it again")
        return files[key] if key.startswith(BR) else data

    changed = None  # --changed-only: the keys whose bytes differ from the manifest of the last upload
    if a.changed_only and not a.check_only:
        recorded = records()[2]
        changed = {k for k in files if a.force or recorded.get(k, {}).get("sha256") != digest[k]}
        print(f"--changed-only: {len(changed)} of {len(files)} files differ from the last upload; "
              "only those are privacy-checked and verified")

    # ---- privacy check: all of it before anything is uploaded
    extra_paths = [str(Path.home()), str(ROOT)]
    bad = 0
    for key in files:
        if (changed is not None and key not in changed) or key.endswith(".zip") or key.startswith(BR):  # ZIPs: check_zips(); br/ unpacks to a file checked here
            continue
        data = files[key]
        if key.endswith((".jpg", ".png")):
            problem = jpeg_problem(data, secrets) if key.endswith(".jpg") else png_problem(data, secrets)
            if problem:
                print(f"  FAIL {key}: {problem}")
                bad += 1
            continue
        try:
            text = data.decode("utf-8")
            decoded = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            print(f"  FAIL {key}: not valid JSON ({e})")
            bad += 1
            continue
        hits = privacy_hits(text, decoded, secrets, extra_paths)
        for kind, found in hits.items():
            bad += 1
            detail = f": {', '.join(found[:5])}" if a.show_matches and found and "The Blue Alliance key" not in hits else ""
            print(f"  FAIL {key}: contains {kind}" + (f" ({len(found)} different)" if found else "") + detail)
    for key, problem in check_zips(files, changed, secrets, extra_paths):
        print(f"  FAIL {key}: {problem}")
        bad += 1
    if bad:
        print(f"privacy check FAILED ({bad} problem{'s' if bad != 1 else ''}); nothing was uploaded."
              + ("" if a.show_matches else " --show-matches prints what matched."))
        return 2
    print("privacy check passed" + (f" on the {len(changed)} changed files" if changed is not None else "")
          + ": no Blue Alliance key, email address, private IP, MAC address or local path"
          + ("; photos are plain JPEGs with no metadata" if any(k.endswith(".jpg") for k in files) else "")
          + ("; icons are plain PNGs of their size" if ICON_LIST in files else "")
          + ("; ZIPs hold their event's match files and nothing else" if ZIP_LIST in files else ""))
    if a.check_only:
        return 0

    # ---- compare with the bucket
    bucket = bucket_name()
    manifest, public_manifest, known = records()
    before = dict(known)
    todo = [k for k in files if a.force or known.get(k, {}).get("sha256") != digest[k]]
    # photos first, then the matches' files, the rest, the ZIPs, the list of the ZIPs, and the season files with index.json last: until the
    # index is there, the pages do not take the new ones (home.js, ofIndex)
    todo.sort(key=lambda k: (rank(k), plain(k), k))
    stale = sorted(k for k in known if k not in files and k != QUEUE_KEY and not NOT_OURS_RE.match(k))

    print(f"buckets {public_bucket()} and {bucket}: {len(known)} files recorded; {len(todo)} to upload"
          + (f"; {len(stale)} no longer in data/dashboard" if stale else ""))
    stored = (sum(known.get(k, {}).get("bytes", 0) if k.startswith(BR) else files.size(k) for k in files) + sum(known[k].get("bytes", 0) for k in stale)) / 1e9
    print(f"the site's own files will take {stored:.2f} GB of the {FREE_GB} GB that are free, old index copies and the downloader's frc-<year>/ folders not counted"
          + (f"  <-- MORE THAN {WARN_GB} GB: tell the owner" if stored > WARN_GB else ""))
    if ZIP_LIST in known and ZIP_LIST not in files and not held:
        sys.exit("error: the site offers a ZIP per event but data/dashboard/downloads/ has none, so they would go out of "
                 "date; run dashboard/event_zips.py first")
    if ICON_LIST in known and ICON_LIST not in files:
        sys.exit("error: the site has team icons but data/dashboard/icons/ has none; run dashboard/team_avatars.py first")
    if changed is not None and not set(todo) <= changed:
        sys.exit("error: the bucket's record changed while this was running; run it again")
    photos, icons = ([k for k in todo if k.endswith(end)] for end in (".jpg", ".png"))
    for what, folder, some in (("photos", LIBRARY, photos), ("icons", ICONS, icons)):
        if some:
            print(f"  upload {len(some)} {what} under {folder} ({sum(files.size(k) for k in some) / 1e6:.2f} MB)")
    for k in todo[len(photos) + len(icons):]:
        print(f"  upload {k} ({files.size(k) / 1e6:.2f} MB)")
    for k in stale:
        print(f"  {'delete' if a.prune else 'keep (not in data/dashboard; --prune deletes)'} {k}")
    if a.dry_run:
        print("dry run: nothing changed")
        return 0

    def save_manifest():
        # the private record keeps its lines about the site's files that were in that bucket before the public one
        # existed (they are still there); only library/ and statbotics/ are read from it and changed in it
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        private = {k: v for k, v in known.items() if PRIVATE_RE.match(k)}
        if private != {k: v for k, v in before.items() if PRIVATE_RE.match(k)}:
            manifest["files"] = {k: v for k, v in manifest.get("files", {}).items() if not PRIVATE_RE.match(k)} | private
            manifest["synced_at"] = now
            r2_put(bucket, MANIFEST_KEY, json.dumps(manifest, indent=1, sort_keys=True).encode())
        public_manifest["files"] = {k: v for k, v in known.items() if not PRIVATE_RE.match(k)}
        public_manifest["unpurged"] = sorted(unpurged)
        public_manifest["synced_at"] = now
        r2_put(bucket, PUBLIC_MANIFEST_KEY, json.dumps(public_manifest, indent=1, sort_keys=True).encode())
        before.clear()
        before.update(known)

    unpurged = set(public_manifest.get("unpurged", []))  # uploaded, but Cloudflare may still hold the copy before it

    def clear(keys) -> None:
        keys = sorted(keys)
        if not purge(keys):
            save_manifest()
            sys.exit("error: Cloudflare's old copies were not cleared; run this again (the files themselves are uploaded)")
        unpurged.difference_update(keys)

    batches = [(kind, ks[n:n + BATCH]) for kind, ks in (("photos", photos), ("icons", icons), ("match and event files", [k for k in todo if rank(k) == 1]), ("packed copies", [k for k in todo if rank(k) == 2])) for n in range(0, len(ks), BATCH)]
    up, compared, gate = 0, False, False
    for n, (kind, batch) in enumerate(batches, 1):
        began = time.monotonic()
        r2_put_many(bucket_of(batch[0]), batch, read)
        unpurged.update(k for k in batch if not PRIVATE_RE.match(k))
        for k in batch:
            known[k] = {"sha256": digest[k], "bytes": files.size(k)}
        save_manifest()  # after every batch, so a run that stops later does not upload these again
        up += len(batch)
        print(f"  [{up}/{len(todo)}] uploaded {len(batch)} {kind}")
        if n < len(batches):
            time.sleep(max(0.0, BATCH_SECONDS * len(batch) / BATCH - (time.monotonic() - began)))

    for i, k in enumerate(todo[up:], up + 1):
        data = read(k)
        first_head = plain(k) in HEADS and not gate
        if first_head:
            gate = True
            clear(unpurged)
        if first_head and a.verify and site_origin():
            save_manifest()
            others = [x for x in todo if plain(x) not in HEADS]
            print(f"comparing the {len(others)} other files with the site before index.json goes up")
            if not compare(site_origin(), files, others):
                print("index.json was NOT uploaded: the files above differ, so the site keeps the index it has")
                return 3
            compared = True
        if k == "index.json" and "index.json" in known:
            previous = r2_get(public_bucket(), "index.json")
            if previous and previous != data:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                r2_put(bucket, f"{HISTORY_PREFIX}index.{stamp}.json", previous)
                print(f"  kept the previous index as {HISTORY_PREFIX}index.{stamp}.json")
        r2_put(bucket_of(k), k, data)
        if not PRIVATE_RE.match(k):
            unpurged.add(k)
        known[k] = {"sha256": digest[k], "bytes": len(data)}
        if k.endswith(".zip"):
            save_manifest()  # they are large: a run that stops later does not upload this one again
        print(f"  [{i}/{len(todo)}] uploaded {k}")
    waiting = bool(unpurged)
    clear(unpurged)
    if todo or waiting:
        save_manifest()

    if a.prune and stale:
        if not a.yes:
            answer = input(f"Delete these {len(stale)} files from the bucket? This cannot be undone. Type 'delete': ")
            if answer.strip() != "delete":
                print("nothing deleted")
                stale = []
        for k in stale:
            r2_delete(bucket_of(k), k)
            del known[k]
            print(f"  deleted {k}")
        if stale:
            save_manifest()

    print("done" if todo else "bucket already up to date")
    if a.verify:
        origin = site_origin()
        subset = files if changed is None else files.only({f + h for h in HEADS for f in ("", BR)} if compared else changed | {plain(k) for k in changed} | {"index.json", START})
        if changed is not None and not compared:
            print(f"--changed-only: verifying index.json and the {len(changed - {'index.json'})} other changed files")
        if origin and not verify(origin, subset):
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
