"""Make the team lists of the seasons we have not tracked, from saved files and entirely offline: lists/teams-<year>.json.

    PYTHONPATH=src .venv/bin/python dashboard/season_teams.py path/to/answers [--results data/epa_results] [--out data]

path/to/answers holds The Blue Alliance's answers for /teams/<year> as teams_<year>.json, beside the calendars' files (seasons.py).
A season that was played: every team with an official match, its record, events and EPA, from the saved results as epa.py rates them.
playoff_winners.json there names the winners of playoff matches with equal scores ({match: "red", "blue" or ""}), which the results lack.
A season to come: the teams registered so far, with their rookie years. The newest tracked season needs no such file.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import seasons

PLAYED = ("team", "name", "place", "epa", "wins", "losses", "ties", "events", "district", "houston")
REGISTERED = ("team", "name", "place", "rookie")
PLACEHOLDERS = range(9970, 10000)                # numbers an event uses for a robot without a team of its own
DISTRICT_CHAMPIONSHIP, HOUSTON = (2, 5), (3, 4)  # TBA's event types


def place(t: dict) -> str:
    """"Toronto, Ontario"; outside the USA and Canada the country, as on the calendars"""
    return ", ".join(x for x in (t["city"], t["state_prov"] if t["country"] in (None, "USA", "Canada") else t["country"]) if x)


def official(folder: Path, year: int) -> dict[int, dict]:
    teams = {t["team_number"]: t for t in json.loads((folder / f"teams_{year}.json").read_bytes())}
    if not teams:
        raise ValueError(f"No teams for {year}")
    return {n: t for n, t in sorted(teams.items()) if n not in PLACEHOLDERS}


def registered(folder: Path, year: int) -> dict:
    return {"year": year, "fields": REGISTERED,
            "teams": [[n, t["nickname"], place(t), t["rookie_year"]] for n, t in official(folder, year).items()]}


def sides(m: dict, winners: dict[str, str]) -> dict[str, str]:
    """{"red": "wins", ...}; a playoff match with equal scores goes to the side the tiebreak gave it, if there was one"""
    red, blue = m["red"]["score"], m["blue"]["score"]
    won = "red" if red > blue else "blue" if blue > red else winners[m["key"]] if m["elim"] else ""
    return {s: "ties" if not won else "wins" if s == won else "losses" for s in ("red", "blue")}


def played(folder: Path, year: int, results: Path) -> dict:
    from frc_vision_scout import epa

    winners = json.loads((folder / "playoff_winners.json").read_bytes())

    rated, events = epa.rate(year, results)
    known = official(folder, year)
    kind = {e["key"]: e["event_type"] for e in json.loads((folder / f"events_{year}.json").read_bytes())}
    events = [e for e in events if kind.get(e["key"]) in range(7)]
    record: dict[int, Counter] = defaultdict(Counter)
    home: dict[int, Counter] = defaultdict(Counter)
    for e in events:
        here = set()
        for m in e["matches"]:
            for side, how in sides(m, winners).items():
                for t in m[side]["teams"]:
                    here.add(t)
                    record[t][how] += 1
        for t in here:
            record[t]["events"] += 1
            record[t]["houston"] |= kind[e["key"]] in HOUSTON
            if e["district"]:                    # a guest at another district's event stays with its own
                home[t][e["district"]] += 10 if kind[e["key"]] in DISTRICT_CHAMPIONSHIP else 1
    rows = []
    for n in sorted(set(record) - set(PLACEHOLDERS)):
        t, r = known[n], record[n]
        rows.append([n, t["nickname"], place(t), round(rated["teams"][n][0], 1), r["wins"], r["losses"], r["ties"], r["events"],
                     home[n].most_common(1)[0][0] if home[n] else None, int(r["houston"])])
    return {"year": year, "events": len(events), "fields": PLAYED, "teams": rows}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--results", type=Path, default=seasons.DATA / "epa_results")
    ap.add_argument("--out", type=Path, default=seasons.DATA)
    args = ap.parse_args()
    (args.out / "lists").mkdir(parents=True, exist_ok=True)
    for year in seasons.TEAM_YEARS:
        held = any((args.results / str(year)).glob("*.json"))
        value = played(args.folder, year, args.results) if held else registered(args.folder, year)
        body = seasons.packed(value)
        (args.out / seasons.teams_filename(year)).write_bytes(body)
        print(seasons.teams_filename(year), len(value["teams"]), "teams", len(body), "bytes")


if __name__ == "__main__":
    main()
