"""The site's own small lists, made from index.json and season_matches.json (both hold the whole season and grow with it).

lists/start.json     what every page needs first: the events, the versions of the season files, which teams played where
lists/<event>.json   one event's matches, their numbers and, when available, fuel EPA after each official match
lists/season-<year>.json, seasons.json and event-search.json   official calendars staged by seasons.py

The pages load the start file and the lists of the events they show (js/data.js loadIndex, loadLists). index.json stays the file for
other apps, and what a page falls back to. hosting/sync.py makes the lists from the very
index.json it uploads, dashboard/server.py makes them when they are asked for. The same input always gives the same bytes. Standard library only.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import seasons

START = "lists/start.json"


def packed(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def load_ratings(dash: Path, index: dict) -> dict:
    """The optional epa/<event>.json files for these lists. Older exports have no match ratings."""
    ratings = {}
    for ek in index.get("events") or {}:
        if not ek.isalnum():
            continue
        try:
            data = json.loads((dash / "epa" / f"{ek}.json").read_bytes())
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("event") == ek and data.get("matches"):
            ratings[ek] = data
    return ratings


def build(index: dict, figures: dict | None = None, ratings: dict | None = None, *, root: Path | None = None) -> dict[str, bytes]:
    """{file name: content}. figures is season_matches.json. ratings maps event keys to epa.py event views."""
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
        # Official matches need not have a video here. Join by TBA match key and team, never by video slot.
        fuel = {}
        for key, rows in (ratings or {}).get(ek, {}).get("matches", {}).items():
            values = {team: r["fuel"] for team, r in rows.items() if r.get("fuel") is not None}
            if values:
                fuel[key] = values
        if fuel:
            body["fuel_epa"] = fuel
        version = hashlib.sha1(packed(body)).hexdigest()[:12]
        out[f"lists/{ek}.json"] = packed({"version": version, **body})
        start_events[ek] = {**e, "n": len(matches), "list": {"file": f"lists/{ek}.json", "version": version}}
    rest = {k: v for k, v in index.items() if k not in ("matches", "teams", "events")}
    out[START] = packed({**rest, "events": start_events, "teams": teams})
    if root and (calendars := seasons.saved(root)):
        out.update(seasons.files(calendars, index))
    return out
