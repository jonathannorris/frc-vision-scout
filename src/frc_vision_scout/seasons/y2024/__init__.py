"""CRESCENDO, FRC 2024: field, clock and screen only (experiment 110: how well are robots tracked in other games?). No scoring."""
from . import field  # noqa: F401

NAME = "CRESCENDO"
AUTO_S, TELEOP_S = 15, 135        # Game Manual 2024, section 6: 15 s auto, 2:15 teleop
STAGES = ()                       # nothing runs after the tracker
VIEW_CAMERAS = None
BARS = {"small_2024": dict(rows=(920, 1036), boxes=[], over_views=[(276, 916, 1644, 1042)],
                           at={"timer": (923, 1005, 999, 1034), "timer_bg": (918, 969, 940, 975), "red_bg": (784, 969, 912, 975), "blue_bg": (1008, 969, 1136, 975)})}
LAYOUTS = {"stage_split": dict(field_y0=0, bar="small_2024", end_views=True)}
