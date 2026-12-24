"""Does the video show the play that counts? A match that was played again has the official result of one play, and the only video may show the other.

The rule (off()): the score bar's auto fuel is more than AUTO_OFF off the official count, or its total more than TOTAL_OFF. On 2,025 matches of 23 events
that names the ten replayed ones; a bar that stood still at the end of auto can look the same until it is mended (standstill.py), so somebody looks. The
official count chooses the video and makes the note; it is never an input of our numbers.

replayed_plays.json: the matches that were looked at, with the video that shows the play that does not count. The export marks a match as
"video_of_replayed_play" as long as it uses that video; another video drops the mark by itself. Experiment 108, Dec 2026."""
from __future__ import annotations

import json
from pathlib import Path

AUTO_OFF, TOTAL_OFF = 10, 60
TABLE = Path(__file__).with_name("replayed_plays.json")


def off(bar: dict, official: dict) -> list[str]:
    """The alliances whose bar does not fit the official result. bar, official: {alliance: (auto fuel, total fuel)}; None = not known, which is
    named too when it is the bar's"""
    out = []
    for al, (a, t) in official.items():
        x, y = bar.get(al, (None, None))
        if (a is not None and (x is None or abs(x - a) > AUTO_OFF)) or (t is not None and (y is None or abs(y - t) > TOTAL_OFF)):
            out.append(al)
    return out


def known(match_id: str, youtube_id: str | None) -> bool:
    """whether this video of the match was looked at and shows a play that was replayed"""
    return bool(youtube_id) and json.loads(TABLE.read_text())["matches"].get(match_id, {}).get("video") == youtube_id
