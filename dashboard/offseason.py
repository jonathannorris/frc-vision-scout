"""Off-season events, for the scripts of the site: the same rules and field names as js/offseason.js, which says what they are."""
from __future__ import annotations

import re

OFFSEASON, UNOFFICIAL = "offseason", "unofficial_teams"  # index.json events[<event>]
CODES, TYPES = (99, 100), ("Offseason", "Preseason")     # The Blue Alliance's event types and their names
DEMO = range(9970, 10000)
LABEL = "Off-season"


def is_offseason(event: dict | None) -> bool:
    event = event or {}
    if isinstance(event.get(OFFSEASON), bool):
        return event[OFFSEASON]
    return event.get("event_type") in CODES or event.get("type") in TYPES


def is_unofficial_team(team, event: dict | None) -> bool:
    t = str(team)
    return is_offseason(event) and (t in map(str, event.get(UNOFFICIAL) or []) or (t.isdigit() and int(t) in DEMO) or bool(re.fullmatch(r"\d+[A-Z]", t)))
