#!/usr/bin/env python3
"""Write the results file, data/dashboard/tba/<event>.json, of every event in the processing queue.

    .venv/bin/python hosting/queue_events.py path/to/queue.json      # or FVS_QUEUE_FILE=path ...

The same file, made by the same code (tba.event_view), as add_event.py writes for a processed event, which replaces it when
the event goes live. The event's page can show teams, schedule, results and rankings from it before any match is tracked.
Nothing else is written: these events are not in index.json, season.json or any count.

The Blue Alliance's answers come from the cache in data/tba, whatever their age; only what is missing there is asked for,
with the project's client (tba.Client: the key stays on this machine). An event without teams or matches gets no file. An
event of index.json is passed over. A file whose content is the same but for generated_at stays as it is, so a second run
gives sync.py nothing to upload. Upload with sync.py, as usual.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import sync  # noqa: E402  hosting/sync.py
from frc_vision_scout import tba as TBA  # noqa: E402
from frc_vision_scout.dashboard_export import write_json  # noqa: E402  the writer add_event.py uses


def result(ek: str, client) -> tuple[dict | None, str]:
    """(the event's file, "") or (None, why there is none)"""
    raw = TBA.fetch_event(client, ek)
    errors = sorted({e["error"] for e in client.log if e.get("error") and "HTTP 404" not in e["error"]})
    if errors:
        return None, "; ".join(errors)
    if not (raw.get("event") and raw.get("teams") and raw.get("matches")):
        return None, "no " + ", ".join(k for k in ("event", "teams", "matches") if not raw.get(k)) + " on The Blue Alliance"
    return TBA.event_view(raw, ek, client.log, client.key_problem), ""


def write(events: list[str], dash: Path, make_client, pause: float = TBA.MIN_INTERVAL_S) -> dict:
    live = set(json.loads((dash / "index.json").read_text(encoding="utf-8")).get("events") or {})
    out = {"written": [], "same": [], "live": [], "none": {}, "requests": 0, "bytes": 0}
    (dash / "tba").mkdir(exist_ok=True)
    for ek in events:
        if ek in live:
            out["live"].append(ek)
            continue
        client = make_client()                       # one each: a client stops after MAX_REQUESTS
        view, why = result(ek, client)
        out["requests"] += client.requests
        if client.requests:
            time.sleep(pause)
        if view is None:
            out["none"][ek] = why
            continue
        target = dash / "tba" / f"{ek}.json"
        tmp = target.with_name(f".{ek}.json.tmp-{os.getpid()}")
        out["bytes"] += write_json(tmp, view)
        if target.exists() and sync.same_but_time(target.read_bytes(), tmp.read_bytes()):
            tmp.unlink()
            out["same"].append(ek)
            continue
        tmp.replace(target)
        out["written"].append(ek)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the results files of the events in the processing queue")
    ap.add_argument("file", nargs="?", default=os.environ.get("FVS_QUEUE_FILE"), help="the queue.json (default: $FVS_QUEUE_FILE)")
    ap.add_argument("--data", type=Path, default=sync.DATA_DIR, help="the export folder (default data/dashboard)")
    ap.add_argument("--tba-cache", type=Path, default=TBA.CACHE_DIR, help="The Blue Alliance cache (default data/tba)")
    ap.add_argument("--tba-offline", action="store_true", help="use the cache only, no requests")
    a = ap.parse_args(argv)
    if not a.file:
        ap.error("no file: give its path or set FVS_QUEUE_FILE")
    events = [e["event"] for e in json.loads(Path(a.file).expanduser().read_text(encoding="utf-8"))["queue"]]
    r = write(events, a.data, lambda: TBA.Client(cache_dir=a.tba_cache, max_age_s=math.inf, offline=a.tba_offline))
    print(f"{len(events)} events: {len(r['written'])} files written, {len(r['same'])} unchanged, {len(r['live'])} on the site already, "
          f"{len(r['none'])} without a file; {r['bytes'] / 1e6:.2f} MB in all; {r['requests']} requests to The Blue Alliance")
    for ek, why in r["none"].items():
        print(f"  no file for {ek}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
