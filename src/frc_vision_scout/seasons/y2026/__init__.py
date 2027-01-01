"""REBUILT, FRC 2026."""
from . import field  # noqa: F401

NAME = "REBUILT"
AUTO_S, TELEOP_S = 20, 140        # the clock's first value of each period
STAGES = ("shots", "fuel", "figures", "export")      # what runs after the tracker, in this order
# Its screen layouts are in layout.py, but for one event with a screen of its own. Chezy Champs (2026cc) shows the field camera in rows 0-645 and the two alliance
# views at the split layout's place, their upper 106 rows under the field picture (as Ontario's provincials of 2025 did). Its score bar is drawn over the
# field camera's picture: red on the left, the clock in a white circle, the fuel as a number over a line over its target (in the playoffs the number alone), and beside the
# score of each active hub a ring that counts down. Measured on 2026cc_qm5, qm39 and f1m1 (1 Jan 2027). `more`: name -> (place in the canonical frame, place in the
# broadcast), same size, for what the small bar draws in another way; seasons/y2026/chezy_bar.py reads them.
BARS: dict = {"chezy": dict(
    rows=(0, 182), boxes=[(480, 24, 1440, 182)], over_views=[(0, 540, 1920, 647)],
    at={"timer_bg": (930, 153, 990, 164), "red_bg": (781, 52, 894, 65), "blue_bg": (1026, 52, 1138, 65)},
    more={"timer": ((917, 980, 1001, 1014), (918, 118, 1002, 152)),
          "red_score": ((770, 984, 896, 1036), (738, 74, 864, 126)), "blue_score": ((1024, 984, 1150, 1036), (1052, 74, 1178, 126)),
          "red_ring": ((300, 960, 360, 1020), (654, 71, 714, 131)), "blue_ring": ((1560, 960, 1620, 1020), (1204, 71, 1264, 131)),
          **{f"{al}_{k}": ((x + dx, 972, x + dx + 66, 1008), (x0, y0, x0 + 66, y0 + 36)) for al, x, x0 in (("red", 60, 562), ("blue", 1640, 1292))
             for k, dx, y0 in (("fuel", 0, 62), ("target", 72, 104), ("alone", 144, 83))},
          **{f"{al}_line": ((x, 1012, x + 66, 1016), (x0, 99, x0 + 66, 103)) for al, x, x0 in (("red", 60, 562), ("blue", 1640, 1292))},
          **{f"{al}_team{k + 1}": ((x + 76 * k, 1042, x + 76 * k + 64, 1070), (x0, y0, x0 + 64, y0 + 28))
             for al, x, x0 in (("red", 400, 492), ("blue", 1100, 1364)) for k, y0 in enumerate((55, 87, 118))}})}
LAYOUTS: dict = {"chezy_split": dict(field_y0=105, bar="chezy", end_views=True, views_y0=647)}
EVENT_LAYOUTS = {"2026cc": "chezy_split"}      # tried at these events only, and first: no other match is asked whether it looks like them
VIEW_CAMERAS = "view_camera_library.json"      # measured alliance-view cameras of this season, beside view_tags.py
