"""The site's own small lists, made from index.json and season_matches.json (both hold the whole season and grow with it).

lists/start.json     what every page needs first: the events, the versions of the season files, which teams played where
lists/<event>.json   one event's matches (as in index.json) and their numbers (as in season_matches.json)

The pages load the start file and the lists of the events they show (js/data.js loadIndex, loadLists). index.json stays the file for
other apps, and what a page falls back to. Nothing here is written by hand or kept on disk: hosting/sync.py makes the lists from the very
index.json it uploads, dashboard/server.py makes them when they are asked for. The same input always gives the same bytes. Standard library only.
"""

from __future__ import annotations

import hashlib
import json

START = "lists/start.json"


def packed(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def build(index: dict, figures: dict | None = None) -> dict[str, bytes]:
    """{file name: content}. figures: season_matches.json, used only when it is the one the index names"""
    entry, events = index.get("season_matches"), index.get("events") or {}
    if entry and (figures or {}).get("version") != entry["version"]:
        raise ValueError("season_matches.json is not the version index.json names")
    by: dict[str, list[dict]] = {}
    teams: dict[str, list[int]] = {}
    order = {ek: i for i, ek in enumerate(events)}
    for m in index["matches"]:
        ek = m.get("event_key")
        if ek not in order or not m["id"].startswith(f"{ek}_"):
            raise ValueError(f"{m['id']}: event {ek!r} is not one of index.json's")
        by.setdefault(ek, []).append(m)
    for team, played in (index.get("teams") or {}).items():
        at = sorted({order[p["match"].split("_")[0]] for p in played})
        teams[team] = [len(played), *at]
    out, start_events = {}, {}
    for ek, e in events.items():
        matches = by.get(ek, [])
        body = {"event": ek, "matches": matches}
        if entry:
            body["figures"] = {"fields": figures["fields"], "slots": figures["slots"],
                               "matches": {m["id"]: figures["matches"][m["id"]] for m in matches if m["id"] in figures["matches"]}}
        version = hashlib.sha1(packed(body)).hexdigest()[:12]
        out[f"lists/{ek}.json"] = packed({"version": version, **body})
        start_events[ek] = {**e, "n": len(matches), "list": {"file": f"lists/{ek}.json", "version": version}}
    rest = {k: v for k, v in index.items() if k not in ("matches", "teams", "events")}
    out[START] = packed({**rest, "events": start_events, "teams": teams})
    return out
