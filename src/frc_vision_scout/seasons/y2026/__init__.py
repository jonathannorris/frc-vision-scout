"""REBUILT, FRC 2026."""
from . import field  # noqa: F401

NAME = "REBUILT"
AUTO_S, TELEOP_S = 20, 140        # the clock's first value of each period
SCORING = True                    # the stages after the tracker (shots, fuel, render, export) are this game's
LAYOUTS: dict = {}                # its screen layouts are in layout.py
BARS: dict = {}
VIEW_CAMERAS = "view_camera_library.json"      # measured alliance-view cameras of this season, beside view_tags.py
