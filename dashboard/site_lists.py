"""The site's own small lists, made from index.json and season_matches.json (both hold the whole season and grow with it).

lists/start.json     what every page needs first: the events, the versions of the season files, which teams played where (and in how many official matches)
lists/scores.json    scores and match order for the event charts, and how strong each event's robots were by fuel OPR
lists/teams.json     event details, team names, places and qualification records
lists/data.json      download sizes, examples and match choices
lists/<event>.json   one event's matches, their numbers and, when available, fuel EPA after each official match
lists/season-<year>.json, seasons.json and event-search.json   official calendars staged by seasons.py
lists/teams-<year>.json   the teams of a season without tracking, staged by season_teams.py

The pages load the start file and the lists of the events they show (js/data.js loadIndex, loadLists). index.json stays the file for
other apps, and what a page falls back to. hosting/sync.py makes the lists from the very
index.json it uploads, dashboard/server.py makes them when they are asked for. The same input always gives the same bytes. The download preview uses Node and the same column definitions as the page.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import seasons
from offseason import is_offseason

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


def field_strength(values) -> list[float] | None:
    """Fuel per match of an event's best, 8th best, 24th best and average robot, as strengthOf in js/strength.js; None with fewer than 24."""
    top = sorted((max(0.0, float(v)) for v in values if v is not None), reverse=True)
    return [round(v, 1) for v in (top[0], top[7], top[23], sum(top) / len(top))] if len(top) >= 24 else None


def summaries(index: dict, read) -> tuple[dict, dict]:
    """Keep the order of the index. Read one official file at a time."""
    teams, scores = {}, {}
    for ek, e in (index.get("events") or {}).items():
        if not e.get("file"):
            continue
        if not ek.isalnum() or e["file"] != f"tba/{ek}.json":
            raise ValueError(f"unexpected event file for {ek}")
        data = json.loads(read(e["file"]))
        event = data.get("event") or {}
        ranks = data.get("rankings") or {}
        teams[ek] = {
            "event": {k: v for k, v in event.items() if k != "url"} or None,
            "teams": {t: {k: v for k, v in info.items() if k in ("nickname", "city", "state_prov", "country")}
                      for t, info in (data.get("teams") or {}).items()},
            "rankings": {"count": ranks.get("count"), "teams": {
                t: {k: r[k] for k in ("rank", "wins", "losses", "ties")}
                for t, r in (ranks.get("teams") or {}).items()}},
        }
        scores[ek] = {"type": event.get("type"), "matches": [
            [m["key"], m["comp_level"], m["set"], m["number"], m["played"], m["red"]["score"],
             m["blue"]["score"], m.get("winner"), m["label"]] for m in data.get("matches") or []]}
        if opr := field_strength(c.get("fuel_total") for c in (data.get("coprs") or {}).values()):
            scores[ek]["opr"] = opr
    return teams, scores


def download_list(index: dict, figures: dict, season: dict, teams: dict, scores: dict) -> dict:
    script = Path(__file__).with_name("download_list.mjs")
    body = packed([index, figures, season, teams, scores])
    try:
        return json.loads(subprocess.run(["node", str(script)], input=body, stdout=subprocess.PIPE, check=True).stdout)
    except (OSError, subprocess.CalledProcessError) as e:
        raise ValueError(f"cannot make the download list with Node: {e}") from e


def build(index: dict, figures: dict | None = None, ratings: dict | None = None, *, root: Path | None = None, read=None) -> dict[str, bytes]:
    """{file name: content}. figures is season_matches.json. ratings maps event keys to epa.py event views.
    read(key) supplies the published bytes for the optional summaries."""
    entry, events = index.get("season_matches"), index.get("events") or {}
    if entry and (figures or {}).get("version") != entry["version"]:
        raise ValueError("season_matches.json is not the version index.json names")
    by: dict[str, list[dict]] = {}
    teams: dict[str, list[int]] = {}
    order, off = {ek: i for i, ek in enumerate(events)}, {ek: is_offseason(e) for ek, e in events.items()}
    for m in index["matches"]:
        ek = m.get("event_key")
        if ek not in order or not m["id"].startswith(f"{ek}_"):
            raise ValueError(f"{m['id']}: event {ek!r} is not one of index.json's")
        by.setdefault(ek, []).append(m)
    for team, played in (index.get("teams") or {}).items():
        at = sorted({order[p["match"].split("_")[0]] for p in played})
        teams[team] = [sum(not off[p["match"].split("_")[0]] for p in played), *at]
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
    if read is not None:
        teams_list, scores = summaries(index, read)
        summaries_by_name = {"teams": teams_list, "scores": scores}
        if entry and index.get("season"):
            season = json.loads(read("season.json"))
            if season.get("version") != index["season"]["version"]:
                raise ValueError("season.json is not the version index.json names")
            summaries_by_name["data"] = download_list(index, figures, season, teams_list, scores)
        rest["summaries"] = {}
        for name, value in summaries_by_name.items():
            version = hashlib.sha1(packed(value)).hexdigest()[:12]
            file = f"lists/{name}.json"
            out[file] = packed({"version": version, "data": value})
            rest["summaries"][name] = {"file": file, "version": version}
    out[START] = packed({**rest, "events": start_events, "teams": teams})
    if root and (calendars := seasons.saved(root)):
        out.update(seasons.files(calendars, index))
        out.update(seasons.team_lists(root))
    return out
