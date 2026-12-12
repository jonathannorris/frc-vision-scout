"""Display units for people. The data (CSV/JSON columns, the tracker, the field model) stay in metres and m/s;
human-readable outputs (review video readout, figure titles, scouting_summary.md) show feet and ft/s.
This is the only place the Python code converts (the dashboard's equivalent is dashboard/js/data.js)."""
from __future__ import annotations

FT_PER_M = 1.0 / 0.3048


def ft(metres: float) -> float:
    return metres * FT_PER_M


def fmt_ft(metres: float, nd: int = 0) -> str:
    return f"{ft(metres):.{nd}f} ft"


def fmt_ftps(mps: float, nd: int = 1) -> str:
    return f"{ft(mps):.{nd}f} ft/s"
