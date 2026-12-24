"""The game being processed: one folder per season, chosen once per process.

FRC_SEASON=2025 (unset = 2026). A process works on one season: a match key of another year is refused (check_match). The rest of the package
asks `game` and the numbers of its field.py (through field_geometry.py); what a season has to give is in docs/seasons.md.
"""
import importlib
import os

DEFAULT = 2026
YEAR = int(os.environ.get("FRC_SEASON", "").strip() or DEFAULT)
game = importlib.import_module(f".y{YEAR}", __name__)
AFTER_TRACK = (*game.STAGES, "trim") if game.STAGES else ()      # "trim" tidies up what the season's stages leave


def check_match(match_id: str) -> None:
    """Stops a match of another season (2025oncmp1_qm9 without FRC_SEASON=2025): its field and clock would silently be wrong. Short local names
    (qm31) carry no year and pass, and so do the tests' made-up matches of 2099."""
    if "_" in match_id and match_id[:4].isdigit() and int(match_id[:4]) not in (YEAR, 2099):
        raise ValueError(f"{match_id} is a match of {match_id[:4]}, this process works on {YEAR}: set FRC_SEASON={match_id[:4]}")
