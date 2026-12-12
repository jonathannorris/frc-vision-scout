"""Upload data/dashboard/ to the private R2 bucket behind the hosted dashboard.

    python3 hosting/sync.py                 # check every file, then upload the new and changed ones; index.json last
    python3 hosting/sync.py --dry-run       # check and say what would be uploaded; change nothing
    python3 hosting/sync.py --check-only    # only the privacy check, no contact with Cloudflare
    python3 hosting/sync.py --force         # upload everything again
    python3 hosting/sync.py --hold-unchecked   # leave out matches where a team was named by software alone
    python3 hosting/sync.py --prune         # also delete bucket files that are no longer in data/dashboard (asks)
    python3 hosting/sync.py --verify        # afterwards, fetch every file through the site and compare

What it does, in order:
  1. Lists data/dashboard/**/*.json and the robot photos data/dashboard/library/<event>/<team>/*.jpg (nothing else
     is ever uploaded) and checks that index.json, every match's meta.json and frames.json, every event file and
     every photo the library lists are present and parse.
  2. Privacy check on every file to be uploaded. Any hit stops the run before anything is uploaded:
     The Blue Alliance key (.tba_key), an email address, a private IP address, a MAC address, a home or local path.
     A photo must be a plain JPEG with no metadata in it (no EXIF, comment or other text block).
  3. Compares with the bucket's manifest (_sync/manifest.json, written by this script) and uploads what is new or
     changed: photos first (in batches), then match and library files, index.json last, so the site never lists a
     file that is not there yet. The index being replaced is kept as _history/index.<time>.json.
  4. Deletes nothing unless --prune is given.

Uploads go through `wrangler r2 object put` (photos: `wrangler r2 bulk put`) with the login wrangler already has
(`wrangler login`); this script holds no token. Standard library only (Python >= 3.9). Names starting with "_" are never served by the Worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA_DIR = ROOT / "data" / "dashboard"
KEY_FILE = ROOT / ".tba_key"
CONFIG = HERE / "wrangler.jsonc"
MANIFEST_KEY = "_sync/manifest.json"
# index.json keys naming a file by its content hash: {file, version}. All four are built from every match, so
# --hold-unchecked leaves them out.
HASHED = ("season", "season_matches", "library", "team_types")
LIBRARY = "library/"                    # the robot photo library (#/training): library/index.json, <event>.json, photos
HISTORY_PREFIX = "_history/"
KEY_RE = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9_.-]*/)*[A-Za-z0-9][A-Za-z0-9_.-]*\.json$")  # as in src/worker.js
PHOTO_RE = re.compile(r"^library/[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\.jpg$")  # as in src/worker.js
PHOTO_BATCH = 250        # photos per `wrangler r2 bulk put`
PHOTO_BATCH_SECONDS = 75  # at least this long per full batch: about 200 uploads a minute, under Cloudflare's API limit
HAND_METHODS = {"bumper_read", "hand_read", "override"}  # a team entered by hand rather than read by software

# ---------------------------------------------------------------------------------------------- privacy check
_IP4 = (r"(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
        r"|169\.254\.\d{1,3}\.\d{1,3}|127\.\d{1,3}\.\d{1,3}\.\d{1,3}"
        r"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})")
PATTERNS = {
    "email address": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"),
    "private IP address": re.compile(rf"(?<![\d.]){_IP4}(?![\d.])|\bfe80:[0-9A-Fa-f:]+|\bf[cd][0-9A-Fa-f]{{2}}:[0-9A-Fa-f]{{1,4}}:[0-9A-Fa-f:]+"),
    "MAC address": re.compile(r"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"),
    "home or local path": re.compile(
        r"/Users/|/home/|/Volumes/|/mnt/|/private/|/var/folders/|/var/home/|(?<![\w.])~/|[A-Za-z]:\\|\\\\Users\\\\|\\Users\\"
        r"|Mobile Documents|\.nosync|\b[\w-]+\.local\b"),
}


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


def privacy_hits(text: str, decoded, secrets: list[str], extra_paths: list[str]) -> dict[str, list[str]]:
    """kind -> matched texts ([] for the key: it is never kept or printed)"""
    hits: dict[str, list[str]] = {}
    strings = list(json_strings(decoded))
    for secret in secrets:
        if secret in text or any(secret in s for s in strings):
            hits["The Blue Alliance key"] = []
    for kind, pat in PATTERNS.items():
        found = set(pat.findall(text))
        for s in strings:
            found.update(pat.findall(s))
        if found:
            hits[kind] = sorted(found)
    for p in extra_paths:
        if p and p in text:
            hits.setdefault("home or local path", []).append(p)
    return hits


def load_secrets() -> list[str]:
    """the TBA key (and nothing else); held in memory only for the comparison"""
    if not KEY_FILE.is_file():
        print(f"note: {KEY_FILE.name} not found, so the Blue Alliance key check has nothing to compare with")
        return []
    key = KEY_FILE.read_text(encoding="utf-8", errors="replace").strip()
    return [key] if len(key) >= 16 else []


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
        if marker == 0xDA:                      # start of the picture data: no more blocks to look at
            return None
        if marker == 0xE0:                      # the JFIF header (size and density, no text)
            if data[i + 4:i + 9] != b"JFIF\0" or size > 18:
                return "has an unexpected header block"
        elif marker not in (0xDB, 0xC0, 0xC1, 0xC2, 0xC4, 0xDD):   # tables and picture size only
            return f"has a metadata block (marker 0x{marker:02X}: EXIF, comment or similar)"
        i += 2 + size
    return "not a well-formed JPEG file"


# ---------------------------------------------------------------------------------------------- what to upload
def unchecked(meta: dict) -> bool:
    """a match where some team was named by software alone, or an alliance is flagged for a check"""
    robots = meta.get("robots") or {}
    rows = robots.values() if isinstance(robots, dict) else robots
    if any(r.get("team") and (r.get("identity_method") or "bumper_read") not in HAND_METHODS for r in rows):
        return True
    return any((v or {}).get("needs_check") for v in (meta.get("identity_check") or {}).values())


def collect(hold_unchecked: bool) -> tuple[dict[str, bytes], list[str]]:
    """key -> bytes for everything to publish, and the ids of matches held back"""
    index_path = DATA_DIR / "index.json"
    if not index_path.is_file():
        sys.exit(f"error: {index_path} missing; run the exporter first")
    files: dict[str, bytes] = {}
    for p in sorted(DATA_DIR.rglob("*.json")):
        rel = p.relative_to(DATA_DIR).as_posix()
        if p.is_symlink() or not p.is_file() or any(part.startswith((".", "_")) for part in rel.split("/")):
            continue
        if not KEY_RE.match(rel):
            sys.exit(f"error: {rel}: the hosted site cannot serve this file name (letters, digits, _ . - only)")
        files[rel] = p.read_bytes()
    # the robot photos: the only files that are not JSON, and only where the Worker serves them
    for p in sorted((DATA_DIR / "library").rglob("*.jpg")) if (DATA_DIR / "library").is_dir() else []:
        rel = p.relative_to(DATA_DIR).as_posix()
        if p.is_symlink() or not p.is_file() or any(part.startswith((".", "_")) for part in rel.split("/")):
            continue
        if not PHOTO_RE.match(rel):
            sys.exit(f"error: {rel}: the hosted site serves photos only as library/<event>/<team>/<name>.jpg")
        files[rel] = p.read_bytes()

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

    if held:
        # the library's photos come from every match, the held ones included: publish none of it
        for key in [k for k in files if k.startswith(LIBRARY)]:
            del files[key]
        gone = set(held)
        for name in HASHED:
            entry = index.get(name) or {}
            if entry.get("file"):
                # built from every match, the held ones included: do not publish it at all
                files.pop(entry["file"], None)
                del index[name]
                print(f"--hold-unchecked: {entry['file']} left out (it includes the held matches); the pages will "
                      "say those numbers are not available")
        index["matches"] = [m for m in index["matches"] if m["id"] not in gone]
        teams = {t: [e for e in rows if e.get("match") not in gone] for t, rows in (index.get("teams") or {}).items()}
        index["teams"] = {t: rows for t, rows in teams.items() if rows}
        files["index.json"] = json.dumps(index, separators=(",", ":")).encode()
        for key in [k for k in files if k.split("/")[0] in gone]:
            del files[key]
    return files, held


# ---------------------------------------------------------------------------------------------- wrangler
def bucket_name() -> str:
    m = re.search(r'"bucket_name"\s*:\s*"([^"]+)"', CONFIG.read_text(encoding="utf-8"))
    if not m:
        sys.exit(f"error: no bucket_name in {CONFIG}")
    return m.group(1)


def site_origin() -> str | None:
    m = re.search(r'"pattern"\s*:\s*"([^"/*]+)"', CONFIG.read_text(encoding="utf-8"))
    return f"https://{m.group(1)}" if m else None


def wrangler(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    exe = shutil.which("wrangler")
    cmd = ([exe] if exe else ["npx", "--yes", "wrangler"]) + list(args)
    return subprocess.run(cmd, cwd=HERE, capture_output=True) if capture else subprocess.run(
        cmd, cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def r2_get(bucket: str, key: str) -> bytes | None:
    """the object, or None if the bucket does not have it"""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "object"
        r = wrangler("r2", "object", "get", f"{bucket}/{key}", "--file", str(out), "--remote", capture=True)
        if r.returncode == 0 and out.is_file():
            return out.read_bytes()
        msg = (r.stderr + r.stdout).decode(errors="replace")
        if "does not exist" in msg or "NoSuchKey" in msg or "10007" in msg or "404" in msg:
            return None
        sys.exit(f"error: could not read {key} from the bucket:\n{msg.strip()[-600:]}")


def content_type(key: str) -> str:
    return "image/jpeg" if key.endswith(".jpg") else "application/json"


def r2_put(bucket: str, key: str, data: bytes) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "object"
        src.write_bytes(data)
        r = wrangler("r2", "object", "put", f"{bucket}/{key}", "--file", str(src),
                     "--content-type", content_type(key), "--remote")
    if r.returncode != 0:
        sys.exit(f"error: upload of {key} failed:\n{r.stderr.decode(errors='replace').strip()[-600:]}")


def r2_put_photos(bucket: str, photos: dict[str, bytes]) -> None:
    """one batch of photos in a single wrangler call (one at a time, thousands of small files would take hours)"""
    with tempfile.TemporaryDirectory() as tmp:
        pairs = []
        for n, (key, data) in enumerate(photos.items()):
            src = Path(tmp) / f"{n}.jpg"
            src.write_bytes(data)
            pairs.append({"key": key, "file": str(src)})
        listing = Path(tmp) / "photos.json"
        listing.write_text(json.dumps(pairs), encoding="utf-8")
        r = wrangler("r2", "bulk", "put", bucket, "--filename", str(listing), "--content-type", "image/jpeg",
                     "--concurrency", "8", "--remote", capture=True)
    if r.returncode != 0:
        out = [ln for ln in r.stdout.decode(errors="replace").splitlines() if ln.strip() and not ln.startswith("Uploaded ")]
        msg = "\n".join(out[-8:] + [r.stderr.decode(errors="replace").strip()[-1200:]])
        sys.exit(f"error: upload of {len(photos)} photos failed (run this again; photos already recorded are "
                 f"skipped):\n{msg}")


def r2_delete(bucket: str, key: str) -> None:
    r = wrangler("r2", "object", "delete", f"{bucket}/{key}", "--remote")
    if r.returncode != 0:
        sys.exit(f"error: delete of {key} failed:\n{r.stderr.decode(errors='replace').strip()[-600:]}")


# ---------------------------------------------------------------------------------------------- verify
def fetch_live(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "frc-sync-verify"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("X-Data-Source", "?")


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


def verify(origin: str, files: dict[str, bytes]) -> bool:
    """Fetch what the page would fetch, through the public address, and compare it with data/dashboard.

    The page asks for match files as ?v=<exported_at>, event files as ?v=<generated_at> and the two season files
    and the photo library's index as ?v=<their content hash> (all from index.json); the library's event files and
    photos as ?v=<the version the library names>. So those must match at once. A file asked for WITHOUT ?v= (field.json, or a match file fetched by hand) can be
    an older copy for up to 5 minutes; that is reported, not counted as a failure.
    """
    local_index = files["index.json"]
    url = f"{origin}/data/index.json"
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

    index = json.loads(local_index)
    version = {m["id"]: m.get("exported_at") for m in index.get("matches", [])}
    # the photo library: event files ?v=<version in library/index.json>, photos ?v=<start of the file's SHA-1>
    lib_version = {k: hashlib.sha1(b).hexdigest()[:10] for k, b in files.items() if k.endswith(".jpg")}
    lib_file = (index.get("library") or {}).get("file")
    if lib_file in files:
        for e in (json.loads(files[lib_file]).get("events") or {}).values():
            lib_version[LIBRARY + e["file"]] = e.get("version")
    good = True
    for key in sorted(k for k in files if k != "index.json"):
        head = key.split("/", 1)[0]
        v = version.get(head) if "/" in key else None
        if v is None:
            v = lib_version.get(key)
        if v is None and head == "tba":
            v = index.get("generated_at")
        hashed = next((index[n] for n in HASHED if key == (index.get(n) or {}).get("file")), None)
        if v is None and hashed:
            v = hashed.get("version")               # the pages ask for season.json?v=<content hash>
        full = f"{origin}/data/{key}" + (f"?v={urllib.parse.quote(v, safe='')}" if v else "")
        try:
            body, src = fetch_live(full)
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {key}: fetch failed ({e})")
            good = False
            continue
        if body == files[key]:
            print(f"  ok    {key} (from {src})")
        elif hashed and same_but_time(body, files[key]):
            # a rebuild with nothing changed keeps the version, so the page keeps the copy it already has
            print(f"  ok    {key} (from {src}; same content and version, written at another time)")
        elif v:
            print(f"  FAIL  {key}?v={v}: the site serves a different file ({len(body)} bytes, local {len(files[key])})")
            good = False
        else:
            print(f"  older {key}: asked for without ?v=, so an older copy can be served for up to 5 minutes")
    print("verify: the site serves the files in data/dashboard" if good else "verify FAILED: see above")
    return good


# ---------------------------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Upload data/dashboard/ to the dashboard's private R2 bucket")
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

    files, held = collect(a.hold_unchecked)
    total = sum(len(b) for b in files.values())
    print(f"{len(files)} files, {total / 1e6:.2f} MB to publish from {DATA_DIR}")
    if held:
        print(f"held back (teams not checked): {', '.join(held)}")

    digest = {k: hashlib.sha256(b).hexdigest() for k, b in files.items()}
    changed = None  # --changed-only: the keys whose bytes differ from the manifest of the last upload
    if a.changed_only and not a.check_only:
        raw = r2_get(bucket_name(), MANIFEST_KEY)
        recorded = (json.loads(raw) if raw else {}).get("files", {})
        changed = {k for k in files if a.force or recorded.get(k, {}).get("sha256") != digest[k]}
        print(f"--changed-only: {len(changed)} of {len(files)} files differ from the last upload; "
              "only those are privacy-checked and verified")

    # ---- privacy check: all of it before anything is uploaded
    secrets = load_secrets()
    extra_paths = [str(Path.home()), str(ROOT)]
    bad = 0
    for key, data in files.items():
        if changed is not None and key not in changed:
            continue
        if key.endswith(".jpg"):
            problem = jpeg_problem(data, secrets)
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
        for kind, found in privacy_hits(text, decoded, secrets, extra_paths).items():
            bad += 1
            detail = f": {', '.join(found[:5])}" if a.show_matches and found else ""
            print(f"  FAIL {key}: contains {kind}" + (f" ({len(found)} different)" if found else "") + detail)
    if bad:
        print(f"privacy check FAILED ({bad} problem{'s' if bad != 1 else ''}); nothing was uploaded."
              + ("" if a.show_matches else " --show-matches prints what matched."))
        return 2
    print("privacy check passed" + (f" on the {len(changed)} changed files" if changed is not None else "")
          + ": no Blue Alliance key, email address, private IP, MAC address or local path"
          + ("; photos are plain JPEGs with no metadata" if any(k.endswith(".jpg") for k in files) else ""))
    if a.check_only:
        return 0

    # ---- compare with the bucket
    bucket = bucket_name()
    raw = r2_get(bucket, MANIFEST_KEY)
    manifest = json.loads(raw) if raw else {"files": {}}
    known: dict[str, dict] = manifest.get("files", {})
    todo = [k for k in files if a.force or known.get(k, {}).get("sha256") != digest[k]]
    todo.sort(key=lambda k: (0 if k.endswith(".jpg") else 2 if k == "index.json" else 1, k))  # photos first, index.json last
    stale = sorted(k for k in known if k not in files)

    print(f"bucket {bucket}: {len(known)} files recorded; {len(todo)} to upload"
          + (f"; {len(stale)} no longer in data/dashboard" if stale else ""))
    if changed is not None and not set(todo) <= changed:
        sys.exit("error: the bucket's record changed while this was running; run it again")
    photos = [k for k in todo if k.endswith(".jpg")]
    if photos:
        print(f"  upload {len(photos)} photos under {LIBRARY} ({sum(len(files[k]) for k in photos) / 1e6:.2f} MB)")
    for k in todo[len(photos):]:
        print(f"  upload {k} ({len(files[k]) / 1e6:.2f} MB)")
    for k in stale:
        print(f"  {'delete' if a.prune else 'keep (not in data/dashboard; --prune deletes)'} {k}")
    if a.dry_run:
        print("dry run: nothing changed")
        return 0

    def save_manifest():
        manifest["files"] = known
        manifest["synced_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        r2_put(bucket, MANIFEST_KEY, json.dumps(manifest, indent=1, sort_keys=True).encode())

    for start in range(0, len(photos), PHOTO_BATCH):
        batch = photos[start:start + PHOTO_BATCH]
        began = time.monotonic()
        r2_put_photos(bucket, {k: files[k] for k in batch})
        for k in batch:
            known[k] = {"sha256": digest[k], "bytes": len(files[k])}
        save_manifest()  # after every batch, so a run that stops later does not upload these again
        print(f"  [{start + len(batch)}/{len(todo)}] uploaded {len(batch)} photos")
        if start + PHOTO_BATCH < len(photos):
            time.sleep(max(0.0, PHOTO_BATCH_SECONDS - (time.monotonic() - began)))

    for i, k in enumerate(todo[len(photos):], len(photos) + 1):
        if k == "index.json" and "index.json" in known:
            previous = r2_get(bucket, "index.json")
            if previous and previous != files[k]:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                r2_put(bucket, f"{HISTORY_PREFIX}index.{stamp}.json", previous)
                print(f"  kept the previous index as {HISTORY_PREFIX}index.{stamp}.json")
        r2_put(bucket, k, files[k])
        known[k] = {"sha256": digest[k], "bytes": len(files[k])}
        print(f"  [{i}/{len(todo)}] uploaded {k}")
    if todo:
        save_manifest()

    if a.prune and stale:
        if not a.yes:
            answer = input(f"Delete these {len(stale)} files from the bucket? This cannot be undone. Type 'delete': ")
            if answer.strip() != "delete":
                print("nothing deleted")
                stale = []
        for k in stale:
            r2_delete(bucket, k)
            del known[k]
            print(f"  deleted {k}")
        if stale:
            save_manifest()

    print("done" if todo else "bucket already up to date")
    if a.verify:
        origin = site_origin()
        subset = files if changed is None else {k: b for k, b in files.items() if k in changed or k == "index.json"}
        if changed is not None:
            print(f"--changed-only: verifying index.json and the {len(changed - {'index.json'})} other changed files")
        if origin and not verify(origin, subset):
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
