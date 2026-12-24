"""REEFSCAPE, FRC 2025: field, clock and screen only (experiment 110: how well are robots tracked in other games?). No scoring."""
from . import field  # noqa: F401

NAME = "REEFSCAPE"
AUTO_S, TELEOP_S = 15, 135        # Game Manual 2025, section 6: 15 s auto, 2:15 teleop
STAGES = ()                       # nothing runs after the tracker
VIEW_CAMERAS = "seasons/y2025/view_cameras.json"
# Score bar of the Ontario provincials: name -> {"rows": (first, last + 1) black in the field picture, "boxes": what is drawn over the frame, "at": canonical
# element -> where this bar draws it}. Measured on 2025oncmp1_qm20.
BARS = {"top_2025": dict(rows=(0, 128), boxes=[(0, 0, 1920, 128)], over_views=[(610, 1002, 1310, 1076)],
                         at={"timer": (905, 73, 1016, 115), "timer_bg": (904, 62, 1016, 70), "red_bg": (784, 62, 896, 70), "blue_bg": (1024, 62, 1136, 70)})}
# "reef_split": the field camera in rows 0-630, the two alliance views at the split layout's place, their upper 106 rows under the field picture
LAYOUTS = {"reef_split": dict(field_y0=90, bar="top_2025", end_views=True, views_y0=646),
           "reef_split_swapped": dict(field_y0=90, bar="top_2025", end_views=True, views_y0=646, views_swap=True)}
