"""Make the public event calendars from saved TBA answers, entirely offline.

    python3 dashboard/seasons.py path/to/answers [--data data/dashboard] [--out data]

The output under lists/ is separate from the match export. site_lists rebuilds
the tracking flags from the index being published, excluding held matches.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
GAMES = {2024: "CRESCENDO", 2025: "REEFSCAPE", 2026: "REBUILT", 2027: None}
TEAM_YEARS = (2024, 2025, 2027)  # a team list each, made by season_teams.py; 2026's Teams page reads the tracked numbers
MANIFEST = "lists/seasons.json"
SEARCH = "lists/event-search.json"
FIELDS = ("name", "short_name", "week", "start_date", "end_date", "city", "state_prov", "country",
          "district", "event_type", "parent_event_key")


def filename(year: int) -> str:
    return f"lists/season-{year}.json"


def teams_filename(year: int) -> str:
    return f"lists/teams-{year}.json"


def packed(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def official(folder: Path, year: int) -> dict:
    """Keep TBA's zero-based week (including zero) and a district's abbreviation."""
    districts = {d["key"]: d["abbreviation"] for d in json.loads((folder / f"districts_{year}.json").read_bytes())}
    events = {}
    for row in json.loads((folder / f"events_{year}.json").read_bytes()):
        if row["event_type"] not in range(7):
            continue
        key = row["key"]
        if key in events or not re.fullmatch(rf"{year}[a-z0-9]{{2,12}}", key) or not row["name"]:
            raise ValueError(f"Invalid or duplicate event for {year}: {key}")
        e = {k: row.get(k) for k in FIELDS}
        if e["district"]:
            e["district"] = districts[e["district"]["key"]]
        events[key] = e
    if not events:
        raise ValueError(f"No official events for {year}")
    return dict(sorted(events.items()))


def files(calendars: dict, index: dict) -> dict[str, bytes]:
    """One entry per event key. A listing or a queue entry alone is not tracking."""
    tracked = {m["event_key"] for m in index["matches"]}
    years, search, out = {}, {}, {}
    for year, rows in calendars.items():
        events = {k: {**{f: e.get(f) for f in FIELDS}, "tracked": k in tracked} for k, e in rows.items()}
        years[year] = {"game": GAMES[year], "events": len(events), "tracked": len(tracked.intersection(events))}
        out[filename(year)] = packed(events)
        # Asked for only by the two search fields. No need for the four calendars.
        search.update({k: {f: e[f] for f in ("name", "short_name", "city", "country", "district", "week",
                                              "start_date", "end_date") if e[f] is not None} for k, e in events.items()})
    current = max((y for y in years if years[y]["tracked"]), default=None)
    out[SEARCH] = packed({"default": current, "events": search})
    out[MANIFEST] = packed({"default": current, "years": years})
    return out


def build(folder: Path, index: dict) -> dict[str, bytes]:
    return files({y: official(folder, y) for y in GAMES}, index)


def saved(root: Path) -> dict:
    """An older or single-event local export need not have calendars."""
    if not (root / MANIFEST).exists():
        return {}
    return {y: json.loads((root / filename(y)).read_bytes()) for y in GAMES}


def team_lists(root: Path) -> dict[str, bytes]:
    """The staged team lists as they are. An older or single-event local export need not have them."""
    return {n: (root / n).read_bytes() for n in map(teams_filename, TEAM_YEARS) if (root / n).exists()}


def needed(root: Path) -> dict:
    """For everything that is published: without the calendars the seasons would quietly go from the homepage and the sitemap,
    and without the team lists their Teams pages would be empty."""
    calendars = saved(root)
    if not calendars:
        raise SystemExit(f"error: no season calendars in {root / 'lists'}: run dashboard/seasons.py <folder of saved answers> first")
    if missing := [n for n in map(teams_filename, TEAM_YEARS) if not (root / n).exists()]:
        raise SystemExit(f"error: no {', '.join(missing)} in {root}: run dashboard/season_teams.py <folder of saved answers> first")
    return calendars


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--data", type=Path, default=DATA / "dashboard")
    ap.add_argument("--out", type=Path, default=DATA)
    args = ap.parse_args()
    result = build(args.folder, json.loads((args.data / "index.json").read_bytes()))
    (args.out / "lists").mkdir(parents=True, exist_ok=True)
    for name, body in result.items():
        (args.out / name).write_bytes(body)
        print(name, len(body), "bytes")


if __name__ == "__main__":
    main()
