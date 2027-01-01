#!/usr/bin/env python3
"""Upload one file, the processing queue, to the public bucket: https://data.frcscout.app/queue.json, and /data/queue.json through the Worker. Made to run every hour.

    python3 hosting/put_queue.py path/to/queue.json      # or FVS_QUEUE_FILE=path python3 hosting/put_queue.py
    python3 hosting/put_queue.py path/to/queue.json --dry-run

It asks nothing, prints one line and exits 0 when the file is online (uploaded now, or already the same), 2 when it is
refused, 1 when Cloudflare or the login fails. Refused, with nothing uploaded:
  - not valid: see problem()
  - anything that sync.py's privacy check finds
  - `updated` earlier than in either copy online
  - fewer than MIN_EVENTS events in the queue, more before, and the missing ones are not on the site either: a broken run.
    An event that goes live moves from the queue to on_site.events, so the real queue can shrink to nothing.
Its packed copy, br/queue.json, goes up with it. No other object is read or written, and nothing is ever deleted. sync.py leaves this object alone: it is not in the
manifest, and a queue.json in data/dashboard (for the local server) is passed over. The page asks for it without ?v=, so
browsers keep it for 5 minutes. Cloudflare can keep it for an hour, so every run clears both copies. Uses wrangler's own login.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync  # noqa: E402  hosting/sync.py: the privacy check and the bucket

KEY = sync.QUEUE_KEY
MIN_EVENTS = 100
MOVED = 3            # events that may be between the queue and the site at the moment the file is made
MAX_BYTES = 1_000_000
EVENT_RE = re.compile(r"^\d{4}[a-z0-9]{2,12}$")


class Refused(Exception):
    pass


def when(d: dict) -> datetime:
    t = datetime.fromisoformat(d["updated"])
    if t.tzinfo is None:
        raise ValueError("updated has no time zone")
    return t


def problem(d) -> str | None:
    """why this is not a queue file the page can show, or None"""
    try:
        if d["format"] != 1:
            return f"format {d['format']!r}, not 1"
        if when(d) > datetime.now(timezone.utc) + timedelta(minutes=10):
            return "updated is in the future"
        if not all(type(d["on_site"][k]) is int for k in ("matches", "events", "teams")):
            return "on_site is not three whole numbers"
        keys = [e["event"] for e in d["queue"]]
        for e in d["queue"]:
            if not EVENT_RE.match(e["event"]) or not (isinstance(e["name"], str) and e["name"]) or not isinstance(e["stage"], str) or not isinstance(e["teams"], list):
                return f"the queue's entry {e['event']!r} is not complete"
        if len(set(keys)) != len(keys):
            return "an event is in the queue twice"
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return f"not a queue file ({type(e).__name__}: {e})"
    return None


def broken_run(new: dict, old: dict) -> bool:
    n, before = len(new["queue"]), len(old["queue"])
    gone = before - n - (new["on_site"]["events"] - old["on_site"]["events"])
    return n < MIN_EVENTS and n < before and gone > MOVED


def check(data: bytes) -> dict:
    """the decoded file, or Refused"""
    if len(data) > MAX_BYTES:
        raise Refused(f"{len(data):,} bytes, more than {MAX_BYTES:,}")
    try:
        text = data.decode("utf-8")
        d = json.loads(text)
    except ValueError as e:
        raise Refused(f"not valid JSON ({e})") from None
    try:
        secrets = sync.load_secrets()
    except ValueError as e:
        raise Refused(str(e)) from None
    if hits := sync.privacy_hits(text, d, secrets, [str(Path.home()), str(sync.ROOT)]):
        raise Refused("contains " + ", ".join(hits))   # the kind only: what matched is not printed
    if why := problem(d):
        raise Refused(why)
    return d


def put(data: bytes, dry: bool = False) -> str:
    """the line to print; Refused when the file must not go up"""
    d = check(data)
    bucket = sync.public_bucket()
    packed = sync.BR + KEY
    online = {KEY: sync.r2_get(bucket, KEY), packed: sync.r2_get(bucket, packed)}
    if online[packed] is not None:
        try:
            online[packed] = sync.unpacked(online[packed])
        except subprocess.CalledProcessError:  # a damaged copy needs replacing
            online[packed] = None
    said = f"{len(d['queue'])} events in the queue, {len(data):,} bytes, updated {d['updated']}"
    changed = {key: data for key, body in online.items() if body != data}
    for key in changed:   # check both before writing either, even if one already matches
        if not online[key]:
            continue
        try:
            old = json.loads(online[key])
            updated = when(old)
        except (ValueError, KeyError, TypeError):
            continue
        if when(d) < updated:
            raise Refused(f"updated {d['updated']}, older than {key} online ({updated.isoformat()})")
        if problem(old) is None and broken_run(d, old):
            raise Refused(f"only {len(d['queue'])} events in the queue, {len(old['queue'])} online, and the others are not on the site")
    if dry:
        return f"{KEY}: {'would be uploaded' if changed else 'already online'} ({said})"
    if packed in changed:
        with tempfile.TemporaryDirectory() as tmp:       # not kept: it is another file every hour
            changed[packed] = sync.pack.packed(data, Path(tmp))
    for key, body in changed.items():
        sync.r2_put(bucket, key, body)
    # A run can stop just after the last write. The files alone cannot tell us whether the purge ran.
    if not sync.purge([KEY, packed]):
        sys.exit("both copies uploaded but Cloudflare's old copies were not cleared; run again")
    return f"{KEY}: {'uploaded' if changed else 'already online'} ({said})"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Upload the processing queue as /data/queue.json")
    ap.add_argument("file", nargs="?", default=os.environ.get("FVS_QUEUE_FILE"), help="the queue.json to upload (default: $FVS_QUEUE_FILE)")
    ap.add_argument("--dry-run", action="store_true", help="check and compare with the copy online; upload nothing")
    a = ap.parse_args(argv)
    if not a.file:
        ap.error("no file: give its path or set FVS_QUEUE_FILE")
    try:
        data = Path(a.file).expanduser().read_bytes()
    except OSError as e:
        print(f"{KEY}: REFUSED, nothing uploaded: cannot read the file ({e.strerror})")
        return 2
    try:
        print(put(data, a.dry_run))
        return 0
    except FileNotFoundError as e:                   # a scheduled job often has a short PATH
        missing = "brotli is missing" if e.filename == sync.pack.BROTLI else "neither wrangler nor npx is on the PATH"
        print(f"{KEY}: FAILED: {missing}")
        return 1
    except subprocess.CalledProcessError:
        print(f"{KEY}: FAILED: could not pack the queue with brotli")
        return 1
    except Refused as e:
        print(f"{KEY}: REFUSED, nothing uploaded: {e}")
    except SystemExit as e:                          # sync.py's own stop: wrangler failed
        print(f"{KEY}: FAILED: " + " ".join(str(e).split())[:400])
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
