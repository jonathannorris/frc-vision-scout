"""Broadcast layouts other than the standard split frame, mapped onto the standard ("canonical") frame.

The pipeline reads the standard "Full Field" layout (config.py): the field camera in rows 0-539, the two hub close-ups
below it and the small score bar drawn over them (overlay.REGIONS). Some events switch layout during the event
(2026onosh Durham College and 2026ontor Humber Polytechnic, measured in experiment 35):

  * full-frame camera: the program feed shows the field camera's whole 1920x1080 picture with the small score bar over
    its bottom and no hub close-ups. The split layout's top half is a 540-row crop of that same camera picture (rows
    250-789 at both events), so the field window is rows field_y0 .. field_y0 + 539 of the frame;
  * large score bar at the bottom (rows 825-1079, full width, team numbers above the fuel counters);
  * the same large bar squeezed to about 0.56 of its height and drawn at the top of the frame (rows 0-149), over the
    stands above the field camera; one video draws it with the blue alliance on the left (bar_swap).

The 2026 FIRST Championship (Houston: the eight divisions and Einstein, experiment 48) uses one composite layout,
"cmp2026": the field camera's picture fills rows 0-~702 (a wide-angle camera, lower and closer than Ontario's, on the
other long side of the field: blue on the left), a stone-textured strip and two low side views of the hubs fill the
rest, and the standard small score bar is drawn at the top of the frame, 900 rows above its usual place, with the
blue alliance on the left ("small_top", bar_swap). Its fuel counters sit in the top corners. The field window is rows
160-699 (field_y0 160): the far guardrail is at about row 190 and the strip starts at row 703. The side views are the
split layout's alliance cameras, cut and moved about (side_views.py; "end_views" stays false in match.json, it means the
split layout's place in the frame). COMPOSITES lists such fixed layouts; the batch precheck tries them when a video has no split
seam and no calibrated match of its event places a full-frame window (batch.recognise_layout).

Two more fixed layouts came with the first events outside Ontario (experiment 91):

  * "cmp2026_full" (one match of 2026cahal Half Moon Bay): the cmp2026 broadcast with its two side views switched off, so
    the field camera's picture goes on below row 703. Field window and bar are the same; only "side_views" differs. It is
    told from cmp2026 by the stone strip (side_views_shown);
  * "cmp2026_red_left" (Turkey's regionals, St. Louis): the cmp2026 screen with the red alliance on the left, on the bar and on the field. Its side views come from other
    cameras than Houston's, so they are read only when match.json names their place ("side_place"); the field camera's picture ends above them either way.
    "cmp2026_red_left_full" is the same without side views;
  * "large_full_top" (2026nccab Cabarrus): one camera over the whole frame under the large bar drawn at full size at the
    top (rows 0-255: the large bar's elements exactly LARGE_ROWS[0] rows higher), red on the left. Field window rows
    256-795.

Two state championships (experiment 109) show a field picture of fewer than 540 rows, with other pictures above or below it inside the field window: "field_rows" names the
rows that hold it, the rest of the window is blacked out. Their bars are known ones:

  * "large_low_strip" (2026wicmp Wisconsin): two side views and a logo on top, a stone strip, the field in rows 412-824, the large bar at the bottom, red on the left;
  * "large_top_short" (2026incmp Indiana): the large bar at full size at the top with blue on the left, the field in rows 256-735, two side views and a logo below;
  * "large_top_stone" (2026micmp and its divisions, Michigan): the large bar at full size at the top with red on the left, the field in rows 256-700, a stone strip, two low cameras below; live captions
    lie over the middle of the strip (columns 499-1440), in the Hemlock division also over the lowest 19 rows of the field.

  * "large_low_views" (2026chcmp Chesapeake): as Wisconsin's, but its two views are the split layout's alliance views, the same cameras with the same lens, cut to their upper 335 rows and drawn at the
    top of the frame ("views_rows"; measured on 23 sets of AprilTags: focal length 662-675 with a free lens, best with the picture's centre at row 270). normalise() puts them where the split layout has
    them, so everything that reads alliance views works as in Ontario; below them the view is black, and the event's name lies over them (VIEWS_BANNER).

Such a layout is told by its bar AND by the coloured strip that borders the field picture (STRIPS), so another event with the same bar over a whole picture is not taken for it. A new
one of this kind is one line in COMPOSITES and one in STRIPS. Its side views are not used (side_views false) unless match.json says where they are drawn ("side_place", SidePlace).

For a taller field picture (necmp1 and necmp2), set "field_tall" to [first row, end row exclusive] by hand.
The full width of those 541-1080 rows shrinks uniformly to 540 rows, centred between black margins. FieldMap
converts field points both ways. This layout has no alliance views or extra strip above the field window.

normalise() turns a frame of such a layout into a canonical frame: rows 0-539 are the field window, every score-bar
element (fuel counters, scores, timer, shift, team numbers, hub arrows, the colour patches bar_visible tests) is resized
from where this layout draws it into the rectangle the small bar uses, and rows the bar covers in the source are
blacked out (the detector and the launch finder must not see bar graphics as robots or balls). Every stage reads frames
through video.iter_frames / read_frame, which apply normalise(), so every output (pixels in detections.csv,
calibration.json, tracks.csv, launches.csv) is in canonical-frame pixels. dashboard_export undoes the field mapping so the
site's drawings land on the broadcast video.

Per-match setting: match.json "broadcast" (written by the batch precheck when it recognises a layout, or by hand):
  {"field_y0": 250, "bar": "small" | "large" | "large_top", "bar_swap": false, "end_views": false}
Missing key = the standard layout: normalise() returns the frame object itself, so standard matches are unchanged
byte for byte.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, fields, replace
from typing import NamedTuple

import numpy as np

from .seasons import game

FIELD_ROWS = 540
BAR_STYLES = ("small", "large", "large_top", "small_top", "large_full_top", *game.BARS)      # another season's bars are in seasons/y<year>
PRECHECK_BAR_STYLES = ("small", "large", "large_top")   # tried by bar_candidates (the reference-window search)

# ---------------------------------------------------------------------------- canonical (small bar) rectangles
# overlay.REGIONS / TEAM_SLOTS / ARROW_BOXES / BAR_PATCHES, repeated here by name so this module has no import cycle;
# tests/test_layout.py checks they are the same.
CANON = {
    "red_fuel": (84, 972, 226, 1010), "blue_fuel": (1740, 972, 1878, 1010),
    "red_score": (781, 962, 897, 1024), "blue_score": (1023, 962, 1138, 1024),
    "timer": (906, 976, 1017, 1018), "shift": (906, 1035, 1017, 1063),
    "red_team1": (490, 978, 562, 1016), "red_team2": (604, 978, 664, 1016), "red_team3": (718, 978, 776, 1016),
    "blue_team1": (1182, 978, 1256, 1016), "blue_team2": (1294, 978, 1362, 1016), "blue_team3": (1408, 978, 1466, 1016),
    "red_arrow": (304, 966, 346, 1012), "blue_arrow": (1574, 966, 1616, 1012),
    "timer_bg": (906, 962, 1016, 975), "red_bg": (781, 962, 897, 975), "blue_bg": (1023, 962, 1138, 975),
}
# the canonical patches go last: red_bg / blue_bg are the top strips of the score rectangles
PASTE_ORDER = [k for k in CANON if not k.endswith("_bg")] + ["timer_bg", "red_bg", "blue_bg"]

# ---------------------------------------------------------------------------- the large bar (2026onosh qm17, qm44)
# Source rectangles in frame pixels, measured on 2026onosh_qm17 (experiment 35, scripts/bbox.py): each canonical
# rectangle scaled about its text centre by the ratio of text heights (fuel 1.77, score 1.57, timer 2.03, team 1.40;
# shift 1.70 high and 1.88 wide: its "k / 6  :ss" is spaced wider), so text keeps its place and size relative to the
# rectangle and the small bar's glyph templates apply after resizing.
LARGE = {
    "red_fuel": (142, 993, 393, 1060), "blue_fuel": (1529, 993, 1773, 1060),
    "red_score": (636, 973, 818, 1070), "blue_score": (1102, 973, 1283, 1070),
    "timer": (850, 988, 1076, 1074), "shift": (855, 920, 1064, 967),
    "red_team1": (82, 916, 183, 969), "red_team2": (293, 916, 377, 969), "red_team3": (498, 916, 579, 969),
    "blue_team1": (1393, 916, 1497, 969), "blue_team2": (1600, 916, 1695, 969), "blue_team3": (1811, 916, 1892, 969),
    "red_arrow": (472, 983, 546, 1061), "blue_arrow": (1374, 983, 1449, 1060),
    "timer_bg": (860, 973, 1060, 994), "red_bg": (620, 972, 840, 994), "blue_bg": (1080, 972, 1300, 994),
}
LARGE_ROWS = (825, 1080)        # rows the large bar covers (full width)
# the top variant: the same bar, x unchanged, y squeezed about the fuel-counter row (measured on 2026onosh_sf5m1,
# qm52, qm53, f1m2: text heights 0.53-0.60 of the large bar's, centres at y = 114.3 + (y_large - 1029) * 0.557)
TOP_Y0, TOP_REF, TOP_K = 114.3, 1029.0, 0.557
TOP_ROWS = (0, 150)


def _top(r):
    x0, y0, x1, y1 = r
    return (x0, int(round(TOP_Y0 + (y0 - TOP_REF) * TOP_K)), x1, int(round(TOP_Y0 + (y1 - TOP_REF) * TOP_K)))


# the small bar drawn at the top of the frame (2026 Championship, experiment 48): every element of the small bar moved
# up by SMALL_TOP_DY rows, nothing resized (the FIRST AGE logo, the timer and the REBUILT logo of 2026arc_qm3 match the
# standard bar of 2026onbar_qm1 at dx 0, dy -900; template match 0.98 / 0.74 / 0.95). It covers rows 0-167 (the
# shift box ends at row 165).
SMALL_TOP_DY = -900
SMALL_TOP_ROWS = (0, 168)
# the large bar at full size at the top of the frame (2026nccab, experiment 91): the same bar LARGE_ROWS[0] rows higher
LARGE_FULL_TOP_DY = -LARGE_ROWS[0]
LARGE_FULL_TOP_ROWS = (0, 256)   # the bar's last row is 254; 255 is a blended row
# only its shift box differs: the text is drawn 2.05 times the small bar's, not 1.70 x 1.88. In the large bar's rectangle the ":" came out too
# tall and too low for the templates (distance 0.29-0.42, limit 0.30) and two thirds of the frames had no shift reading. This one keeps
# the text's height and place as in the small bar: 180 frames of three matches all read, worst distance 0.24
LARGE_FULL_TOP_SHIFT = (849, 92, 1069, 149)
# The clock of the large bar at the bottom: in the middle of its white field. LARGE's box begins at column 850, where the red field's edge can still show
# as a thin dark stroke, read as one more "1" ("11:51" is no time): a third to a half of the pictures of 2026orwil and 2026orsal had no clock (28 Dec 2026).
LARGE_TIMER = (856, 988, 1070, 1074)
SOURCE = {"large": {**LARGE, "timer": LARGE_TIMER}, "large_top": {k: _top(v) for k, v in LARGE.items()},
          "large_full_top": {**{k: (x0, y0 + LARGE_FULL_TOP_DY, x1, y1 + LARGE_FULL_TOP_DY)
                                for k, (x0, y0, x1, y1) in LARGE.items()}, "shift": LARGE_FULL_TOP_SHIFT},
          "small_top": {k: (x0, y0 + SMALL_TOP_DY, x1, y1 + SMALL_TOP_DY) for k, (x0, y0, x1, y1) in CANON.items()}}
BAR_ROWS = {"small": None, "large": LARGE_ROWS, "large_top": TOP_ROWS, "small_top": SMALL_TOP_ROWS,
            "large_full_top": LARGE_FULL_TOP_ROWS, **{k: b["rows"] for k, b in game.BARS.items()}}


def window_covered(spec: "Spec") -> tuple[tuple[int, int, int, int], ...]:
    """Boxes (x0, y0, x1, y1) of the canonical field window that show no field picture, because the bar lies over it ("large_top": Durham's playoffs) or the
    picture has fewer rows ("field_rows"). normalise() blacks them out: a ball there is hidden, not absent. The boxes reach past the frame's edges."""
    y0, out = spec.field_y0, []
    rows = BAR_ROWS[spec.bar]
    if rows is not None:
        a, b = max(rows[0] - y0, 0), min(rows[1] - y0, FIELD_ROWS)
        out += [(a, b)] if a < b else []
    if spec.field_rows:
        out += [(a, b) for a, b in ((0, spec.field_rows[0] - y0), (spec.field_rows[1] - y0, FIELD_ROWS)) if a < b]
    return tuple((-20, a - 50 * (a == 0), 1940, b) for a, b in out)


def _swapped(geo: dict) -> dict:
    """Blue drawn on the left: the canonical red element comes from where this bar draws the blue one."""
    out = {}
    for k, v in geo.items():
        if k.startswith("red_"):
            out["blue_" + k[4:]] = v
        elif k.startswith("blue_"):
            out["red_" + k[5:]] = v
        else:
            out[k] = v
    return out


class SidePlace(NamedTuple):
    """Where a layout draws the two side views (side_views.py). cmp2026's place is USUAL_SIDE_PLACE; any other layout names its own in match.json,
    broadcast.side_place {"rows": [752, 1080], "centre": 1002, "swap": false, "name_box": true}, once its rows and its centre row have been measured
    on its videos ("centre" can also be {"blue": 920, "red": 840}: two cameras, two cuts) (experiments/pc_rematch/side_row.py). The lens is the same everywhere."""
    top: int                   # frame rows of the views' pictures
    bottom: int
    blue: int                  # frame row of the picture's centre in the blue alliance's view and in the red one's; it can lie outside the rows shown
    red: int
    swap: bool = False         # the red alliance's view is the left one
    name_box: bool = True      # the event's name is drawn over both views

    def as_dict(self) -> dict:
        return {"rows": [self.top, self.bottom], "centre": self.blue if self.blue == self.red else {"blue": self.blue, "red": self.red}, "swap": self.swap, "name_box": self.name_box}


@dataclass(frozen=True)
class Spec:
    field_y0: int = 0
    bar: str = "small"
    bar_swap: bool = False
    end_views: bool | None = None
    side_views: bool | None = None      # False: a composite whose side views are switched off (written out only then)
    field_rows: tuple[int, int] | None = None     # frame rows of the field picture when they do not fill the window
    views_y0: int = 0            # split layout: first row of the alliance views' picture, when the field picture covers rows below 540 (2025)
    views_swap: bool = False     # ... the blue alliance's view is the left one
    views_rows: tuple[int, int] | None = None      # the split layout's alliance views, their upper part, drawn in these frame rows instead of below the field
    side_place: SidePlace | None = None     # where another layout than cmp2026 draws side views of its kind (None: it has none, or their rows were never measured: they are not read)
    later: tuple[int, int, bool] | None = None     # the broadcast changes during the match: (first analysis frame, rows the field picture has to go down again, alliance views still shown)
    field_tall: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        for key in ("end_views", "side_views"):
            if getattr(self, key) is None:
                object.__setattr__(self, key, self.field_tall is None)
        rows = self.field_tall
        if rows is None:
            return
        if (not isinstance(rows, (list, tuple)) or len(rows) != 2 or any(type(r) is not int for r in rows)
                or not 0 <= rows[0] < rows[1] <= 1080 or rows[1] - rows[0] <= FIELD_ROWS):
            raise ValueError("broadcast.field_tall: expected two integers [first, end] with 0 <= first < end <= 1080 and end - first > 540")
        object.__setattr__(self, "field_tall", tuple(rows))
        for key in ("field_y0", "field_rows", "end_views", "side_views", "side_place", "views_y0", "views_swap", "views_rows", "later"):
            if getattr(self, key):
                raise ValueError(f"broadcast.field_tall cannot be combined with {key}={getattr(self, key)!r}")

    def __repr__(self) -> str:
        # kept_crops uses this string in both cache keys. Keep the old spelling for existing layouts.
        parts = [f"{k}={getattr(self, k)!r}" for k in KEYS if k != "field_tall" or self.field_tall is not None]
        return f"Spec({', '.join(parts)})"

    @property
    def standard(self) -> bool:
        return self.field_tall is None and self.field_y0 == 0 and self.bar == "small" and not self.bar_swap

    def as_dict(self) -> dict:
        return {"field_y0": self.field_y0, "bar": self.bar, "bar_swap": self.bar_swap, "end_views": self.end_views,
                **({} if self.side_views else {"side_views": False}), **({"field_rows": list(self.field_rows)} if self.field_rows else {}),
                **({"field_tall": list(self.field_tall)} if self.field_tall else {}),
                **({"views_y0": self.views_y0} if self.views_y0 else {}), **({"views_swap": True} if self.views_swap else {}),
                **({"views_rows": list(self.views_rows)} if self.views_rows else {}),
                **({"side_place": self.side_place.as_dict()} if self.side_place else {}),
                **({"later": dict(zip(LATER_KEYS, self.later))} if self.later else {})}


STANDARD = Spec()
KEYS, LATER_KEYS, SIDE_KEYS = tuple(f.name for f in fields(Spec)), ("from_frame", "field_dy", "views"), ("rows", "centre", "swap", "name_box")


class FieldMap:
    """Field pixels in the canonical window and in the broadcast. Keep the scale exact and round only the raster."""

    def __init__(self, spec: Spec):
        self.first, self.last = spec.field_tall or (spec.field_y0, spec.field_y0 + FIELD_ROWS)
        self.scale = FIELD_ROWS / (self.last - self.first)
        self.width = round(1920 * self.scale)
        self.x_off = round((1920 - self.width) / 2)

    def to_canonical(self, x, y):
        return self.x_off + x * self.scale, (y - self.first) * self.scale

    def to_frame(self, u, v):
        """Missing coordinates in a track or launch stay missing."""
        if self.scale == 1:
            return u, v + self.first if v is not None and self.first else v
        return (None if u is None else (u - self.x_off) / self.scale,
                None if v is None else v / self.scale + self.first)


def spec_from(d: dict | None) -> Spec:
    """Spec from a match.json "broadcast" value (None / {} = the standard layout). end_views defaults to True only for
    the split layout (field_y0 0 without field_tall): a full-frame camera has no hub close-ups."""
    if not d:
        return STANDARD
    tall = d.get("field_tall")
    if "field_tall" in d:
        if tall is None:
            raise ValueError("broadcast.field_tall: expected [first, end] rows")
        for key in d:
            if key.startswith("views_") or key in ("field_rows", "side_place", "later"):
                raise ValueError(f"broadcast.field_tall cannot be combined with {key}")
        if d.get("field_y0", 0) != 0:
            raise ValueError("broadcast.field_tall requires field_y0 0")
    for name, given, known in (("broadcast", d, KEYS), ("broadcast.later", d.get("later") or {}, LATER_KEYS), ("broadcast.side_place", d.get("side_place") or {}, SIDE_KEYS)):
        if odd := sorted(set(given) - set(known)):
            raise ValueError(f"{name} {', '.join(map(repr, odd))}: expected {', '.join(known)}")
    y0 = int(d.get("field_y0", 0) or 0)
    bar = str(d.get("bar", "small") or "small")
    if bar not in BAR_STYLES:
        raise ValueError(f"broadcast.bar {bar!r}: expected one of {BAR_STYLES}")
    if not 0 <= y0 <= 1080 - FIELD_ROWS:
        raise ValueError(f"broadcast.field_y0 {y0}: expected 0..{1080 - FIELD_ROWS}")
    ev, fr, la = d.get("end_views"), d.get("field_rows"), d.get("later")
    if fr is not None:
        fr = (int(fr[0]), int(fr[1]))
        if not y0 <= fr[0] < fr[1] <= y0 + FIELD_ROWS:
            raise ValueError(f"broadcast.field_rows {fr}: expected rows inside the field window {y0}..{y0 + FIELD_ROWS}")
    vr = d.get("views_rows")
    if vr is not None:
        vr = (int(vr[0]), int(vr[1]))
        if not 0 <= vr[0] < vr[1] <= 1080 or vr[1] - vr[0] > 1080 - FIELD_ROWS:
            raise ValueError(f"broadcast.views_rows {vr}: expected at most {1080 - FIELD_ROWS} rows of the frame")
    sp = d.get("side_place")
    if sp is not None:
        c = sp["centre"] if isinstance(sp["centre"], dict) else dict.fromkeys(("blue", "red"), sp["centre"])
        sp = SidePlace(int(sp["rows"][0]), int(sp["rows"][1]), int(c["blue"]), int(c["red"]), bool(sp.get("swap", False)), bool(sp.get("name_box", True)))
        if not 0 <= sp.top < sp.bottom <= 1080:
            raise ValueError(f"broadcast.side_place rows {sp.top}, {sp.bottom}: expected rows of the frame")
    return Spec(field_y0=y0, bar=bar, bar_swap=bool(d.get("bar_swap", False)),
                end_views=(y0 == 0 and tall is None) if ev is None else bool(ev), side_views=bool(d.get("side_views", tall is None)),
                field_rows=fr, field_tall=tall, side_place=sp,
                views_y0=int(d.get("views_y0", 0) or 0), views_swap=bool(d.get("views_swap", False)), views_rows=vr,
                later=(int(la["from_frame"]), int(la.get("field_dy", 0)), bool(la.get("views", True))) if la else None)


def match_spec(match_id: str) -> Spec:
    """The match's layout from match.json "broadcast" (read every call: the batch precheck may write it)."""
    from .config import load_match_info

    given = load_match_info(match_id).get("broadcast")
    try:
        return spec_from(given)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as e:      # a slip in a layout written by hand: never the standard rows instead
        raise ValueError(f"{match_id}: match.json \"broadcast\" cannot be read: {type(e).__name__}: {e}") from e


END_VIEW_ROWS = (540, 1080)     # the rows of the split layout that hold its two alliance views


def as_before(frame: np.ndarray, idx: int, spec: Spec) -> np.ndarray:
    """A frame of a broadcast that changes during the match (spec.later), as it was before: the field picture back in its rows, and black where
    the views were when other cameras are shown there. In 2025 every match looked at shows the cages there for its last 20 seconds, and
    half of the Technology Division's have the field picture 90 rows higher. Without the field moved back every position is wrong from then on."""
    if spec.later is None or idx < spec.later[0]:
        return frame
    _, dy, views = spec.later
    out, y0, y1 = frame.copy(), spec.field_y0, spec.field_y0 + FIELD_ROWS
    if dy:
        a, b = max(0, y0 - dy), min(len(frame), y1 - dy)
        out[y0:y1] = 0
        out[a + dy:b + dy] = frame[a:b]
        if rows := BAR_ROWS[spec.bar]:                   # the bar did not move with the picture: it came along where it covers it now
            out[max(rows[0] + dy, y0):min(rows[1] + dy, y1)] = 0
    if not views:
        pl = side_place(spec)
        a, b = spec.views_rows or ((pl.top, pl.bottom) if pl else (spec.views_y0 or END_VIEW_ROWS[0], END_VIEW_ROWS[1]) if spec.end_views else (0, 0))
        out[a:b] = 0
    return out


VIEWS_COVERED = [(206, 12, 1714, 69), (934, 0, 1000, 336)]     # 2026chcmp, frame pixels: the box with the event's name over both views, the stone between them


def _views_in_place(out: np.ndarray, frame: np.ndarray, spec: Spec) -> None:
    """The alliance views of frame rows views_rows into the split layout's rows, black below them and under what covers them."""
    a, b = spec.views_rows
    out[FIELD_ROWS:] = 0
    out[FIELD_ROWS:FIELD_ROWS + b - a] = frame[a:b]
    for x0, y0, x1, y1 in over_views(spec):
        out[y0:y1, x0:x1] = 0


def view_box_as_broadcast(box, spec: Spec) -> list[float]:
    """A box in an alliance or side view, x0, y0, x1, y1 in canonical pixels, in those of the broadcast's frame: normalise() moves the views of some layouts."""
    x0, y0, x1, y1 = box
    pl = side_place(spec)
    dy = FIELD_ROWS - spec.views_rows[0] if spec.views_rows else side_shift(pl) if pl else 0
    dx = (960 if x0 + x1 < 1920 else -960) if spec.views_swap else 0
    return [x0 + dx, y0 - dy, x1 + dx, y1 - dy]


def open_end_views(spec: Spec) -> bool:
    """The split layout with its bar along the top of the frame ("large_top": 2026onosh qm52-qm56 and playoffs). Its two
    alliance views are at the split layout's place and nothing is drawn over them. Or views_rows: normalise() puts them there, clear of the bar."""
    return bool(spec.views_rows) or spec.bar == "large_top" and spec.end_views and spec.field_y0 == 0 or spec.bar in game.BARS and spec.end_views


def over_views(spec: Spec) -> list[tuple[int, int, int, int]]:
    """Graphics drawn over the views of open_end_views, in canonical pixels: nothing in 2026, in another season what its bar says; with views_rows the event's name, the stone between the views and the rows below them that the broadcast does not show."""
    if spec.field_tall:
        return []
    if spec.views_rows:
        a, b = spec.views_rows
        return [(x0, y0 - a + FIELD_ROWS, x1, y1 - a + FIELD_ROWS) for x0, y0, x1, y1 in VIEWS_COVERED] + [(0, FIELD_ROWS + b - a, 1920, 1080)]      # last: the black under them, where a robot's box is cut off
    boxes = game.BARS[spec.bar]["over_views"] if spec.bar in game.BARS else []
    if spec.views_swap:          # the halves change places, a box across the middle falls in two
        boxes = [(max(x0, a) - a + b, y0, min(x1, a + 960) - a + b, y1) for x0, y0, x1, y1 in boxes for a, b in ((0, 960), (960, 0)) if max(x0, a) < min(x1, a + 960)]
    return boxes


def has_end_views(match_id: str) -> bool:
    """Whether the bumper reader has alliance views to read: the split layout's end views, or cmp2026's side views
    (side_views.py, FRC_SIDE_VIEWS)."""
    from . import side_views as SV

    s = match_spec(match_id)
    return s.end_views or (side_place(s) is not None and SV.enabled())


def source_geometry(spec: Spec) -> dict | None:
    """Source rectangle of every canonical bar element for this layout's bar; None for the small bar (drawn in place)."""
    if spec.bar == "small":
        return _swapped(CANON) if spec.bar_swap else None
    geo = game.BARS[spec.bar]["at"] if spec.bar in game.BARS else SOURCE[spec.bar]
    return _swapped(geo) if spec.bar_swap else geo


def more_boxes(spec: Spec) -> list[tuple[tuple, tuple]]:
    """(place in the canonical frame, place in the broadcast) of what a season's own bar shows beside the small bar's elements (game.BARS[...]["more"])."""
    more = game.BARS.get(spec.bar, {}).get("more", {})
    source = {k: src for k, (_, src) in more.items()}
    source = _swapped(source) if spec.bar_swap else source
    return [(dst, source[k]) for k, (dst, _) in more.items()]


def _resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    import cv2

    shrink = img.shape[1] >= w and img.shape[0] >= h
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA if shrink else cv2.INTER_LINEAR)


USUAL_SIDE_PLACE = SidePlace(752, 1080, 1002, 1002)
SIDE_VIEW_ROWS = (704, 1080)    # cmp2026: the rows that hold the two side views (below the stone strip's top row)
# the event's name is drawn over both side views, at every event in a box of its own size: Houston's divisions columns
# 510-1409 and rows 982-1056, Half Moon Bay and Central Valley 623-1297 and 1012-1064, Pinnacles 398-1521 and 1012-1064.
# side_views_banner measures it; this box covers all of them and is used when it cannot be measured.
SIDE_VIEW_BANNER = (394, 978, 1526, 1068)
SIDE_VIEW_MARK = (1680, 1010, 1855, 1070)    # the sponsor's mark over the right-hand side view, half transparent: the same place at 13 events looked at, none in New England
BANNER_ROWS, BANNER_DARK, BANNER_PAD = (970, 1080), 60, 4


def side_place(spec: Spec) -> SidePlace | None:
    """Where the layout draws its side views; None when it has none that can be read."""
    return USUAL_SIDE_PLACE if spec.side_place is None and plain(spec) == COMPOSITES["cmp2026"] else spec.side_place if spec.side_views else None


def plain(spec: Spec) -> Spec:
    """The layout without what match.json may say about it for one event or match: where its side views are cut, and what changes later in the match. It stays
    the same screen, so whoever asks which screen it is compares this."""
    return replace(spec, side_place=None, later=None) if spec.side_place or spec.later else spec


# weights of its own for a layout's detector (detect.py)
LAYOUT_WEIGHTS = {k: "robot_pose_cmp2026.pt" for k in ("cmp2026", "cmp2026_full", "cmp2026_red_left", "cmp2026_red_left_full")}


def event_layout(event: str) -> str | None:
    """The COMPOSITES key of an event with a screen of its own (game.EVENT_LAYOUTS), None for every other event."""
    return getattr(game, "EVENT_LAYOUTS", {}).get(event)


def composite_name(spec: Spec) -> str | None:
    """The COMPOSITES key of a layout, None for any other."""
    return next((name for name, s in COMPOSITES.items() if s == plain(spec)), None)


def is_composite(spec: Spec) -> bool:
    """One of the fixed composite layouts."""
    return plain(spec) in COMPOSITES.values()


def is_cmp2026(spec: Spec) -> bool:
    """The Houston and California screen with either alliance on the left, also where its side views show another part of their cameras' pictures (the centre
    row differs from event to event) and match.json says so in broadcast.side_place."""
    return plain(spec) in (COMPOSITES["cmp2026"], COMPOSITES["cmp2026_red_left"])


def side_band(spec: Spec, pl: SidePlace) -> tuple[int, int]:
    """Frame rows given to the detector: the views with the 48 rows above them (the stone strip in cmp2026), as far as they are not the field's picture."""
    a = pl.top - (USUAL_SIDE_PLACE.top - SIDE_VIEW_ROWS[0])
    return max(a, spec.field_rows[1] if spec.field_rows else 0, 0), pl.bottom


def side_shift(pl: SidePlace) -> int:
    """Rows the views go down in the canonical frame (normalise with side_views): views that end higher up are moved to its lower edge, clear of the field's rows."""
    return 1080 - pl.bottom


def side_views_banner(frames) -> tuple[int, int, int, int] | None:
    """The banner's box (x0, y0, x1, y1, BANNER_PAD px of margin) in raw cmp2026 frames spread over a match: the dark box
    around the frame's middle column that is there in nearly all of them. frames: whole frames, or their rows
    BANNER_ROWS. None when there is no such box."""
    import cv2

    a, b = BANNER_ROWS
    g = np.array([cv2.cvtColor(f[a:b] if len(f) == 1080 else f, cv2.COLOR_BGR2GRAY) for f in frames])
    if len(g) < 4:
        return None
    dark = np.percentile(g, 85, axis=0) < BANNER_DARK
    rows = dark[:, 940:984].mean(1) > 0.9                    # the middle, between the two views, has no camera picture
    k = np.nonzero(rows)[0]
    if len(k) < 30:
        return None
    r0, r1 = int(k[0]), int(k[-1]) + 1
    edge = np.r_[dark[r0 + 1:r0 + 4], dark[r1 - 4:r1 - 1]].all(0)   # its first and last rows carry no text
    x0 = x1 = 960
    while x0 > 0 and edge[x0 - 1]:
        x0 -= 1
    while x1 < edge.size and edge[x1]:
        x1 += 1
    if not 300 < x1 - x0 < 1600 or not 30 <= r1 - r0 <= 100:
        return None
    return max(0, x0 - BANNER_PAD), a + r0 - BANNER_PAD, min(1920, x1 + BANNER_PAD), min(1080, a + r1 + BANNER_PAD)


def normalise(frame: np.ndarray, spec: Spec, side_views: bool = False) -> np.ndarray:
    """Canonical frame of a frame drawn in layout `spec` (see the module docstring). The standard layout returns
    `frame` itself.

    The canonical score-bar rectangles (rows 957-1063) lie on top of cmp2026's side views, so in a canonical frame the
    pasted bar pieces cover parts of them. side_views=True is for the stages that look at the side views and not at the
    bar: rows SIDE_VIEW_ROWS of a cmp2026 frame stay as broadcast, and so do the alliance views (END_VIEW_ROWS) of a
    frame with the bar along the top (open_end_views). No other layout changes."""
    if spec.standard:
        return frame
    out = frame.copy()
    rows = BAR_ROWS[spec.bar]
    if rows is not None:   # black out the bar where the source draws it (bottom half: below the field window)
        out[rows[0]:rows[1]] = 0
    y0 = spec.field_y0
    if spec.field_tall:
        import cv2

        field = FieldMap(spec)
        picture = out[field.first:field.last]
        if spec.bar == "small" and field.last > SMALL_BAR[1]:
            # This bar stays in place in the lower half. Mask only the copy being shrunk.
            picture = picture.copy()
            picture[SMALL_BAR[1] - field.first:] = 0
        shrunk = cv2.resize(picture, None, fx=field.scale, fy=field.scale, interpolation=cv2.INTER_AREA)
        out[:FIELD_ROWS] = 0
        out[:FIELD_ROWS, field.x_off:field.x_off + field.width] = shrunk
    elif y0:
        out[:FIELD_ROWS] = frame[y0:y0 + FIELD_ROWS]
    if rows is not None and not spec.field_tall:   # bar rows inside an unscaled field window
        a, b = max(rows[0] - y0, 0), min(rows[1] - y0, FIELD_ROWS)
        if a < b:
            out[a:b] = 0
    if spec.field_rows:    # other pictures inside the window
        out[:spec.field_rows[0] - y0] = 0
        out[spec.field_rows[1] - y0:FIELD_ROWS] = 0
    if spec.views_y0:
        out[FIELD_ROWS:spec.views_y0] = 0
    if spec.views_rows:
        _views_in_place(out, frame, spec)
        if side_views:
            return out
    if spec.views_swap:
        out[FIELD_ROWS:] = np.hstack([out[FIELD_ROWS:, 960:], out[FIELD_ROWS:, :960]])
    if spec.bar in game.BARS and side_views and not spec.field_tall:
        return out
    geo = source_geometry(spec)
    if geo is not None:
        for k in (x for x in PASTE_ORDER if x in geo):
            cx0, cy0, cx1, cy1 = CANON[k]
            sx0, sy0, sx1, sy1 = geo[k]
            out[cy0:cy1, cx0:cx1] = _resize(frame[sy0:sy1, sx0:sx1], cx1 - cx0, cy1 - cy0)
    for (cx0, cy0, cx1, cy1), (sx0, sy0, sx1, sy1) in more_boxes(spec):
        out[cy0:cy1, cx0:cx1] = frame[sy0:sy1, sx0:sx1]
    pl = side_place(spec) if side_views else None
    if pl is not None:
        a, b = side_band(spec, pl)
        out[a + side_shift(pl):b + side_shift(pl)] = frame[a:b]
    elif side_views and open_end_views(spec):
        a, b = END_VIEW_ROWS
        out[a:b] = frame[a:b]
    return out


# ---------------------------------------------------------------------------- rows above the field window
# Experiment 68 (19 Dec 2026): the championship camera ("cmp2026") is low and close, so a ball arc leaves the top of the
# 540-row field window after about 11 frames on Einstein (median; 64 on Daly) and most of the arc is drawn in rows
# 0-159 of the frame, over the stands. Only the launch finder reads those rows, and only when its setting is on
# (shots_detect.above_window_rows, FRC_SHOTS_ABOVE_WINDOW); every other stage keeps the canonical frame. Blob pixels
# from these rows keep the canonical convention: row v < 0 is |v| rows above the window's top row.
# Score-bar graphics drawn over those rows, in frame pixels, blacked out before the yellow mask (measured on real
# 2026cmptx_sf5m1, 2026hop_qm21 and 2026mil_qm40 frames, a few px of margin): the centre bar with the title row, the
# Einstein alliance-name logos and team row, the shift box, the two fuel counters with their icons and the two hub
# arrows (yellow when lit). Only bar styles listed here get rows above the window.
ABOVE_MASKS = {
    "small_top": [(444, 8, 1476, 170), (376, 56, 1542, 134), (28, 60, 238, 120), (1682, 60, 1892, 120),
                  (294, 60, 356, 120), (1564, 60, 1626, 120)],
}


SMALL_BAR = (0, 940, 1920, 1080)      # what the small bar at the bottom covers, with its title row


def camera_rows(spec: Spec) -> tuple[int, int]:
    """First and last row + 1 of the frame that show the one field camera, without rows a full-width bar covers; an even number of them. The
    field window is a part of it: above and below lie the rest of the flights and of the floor."""
    if spec.side_place is None and is_cmp2026(spec):
        return 0, SIDE_VIEW_ROWS[0]
    if spec.side_place and not spec.field_rows:          # the same kind of screen
        return 0, side_band(spec, spec.side_place)[0]
    if spec.field_tall:
        a, b = spec.field_tall
        if r := BAR_ROWS[spec.bar]:
            if r[0] == 0:
                a = max(a, r[1])
            else:
                b = min(b, r[0])
    elif spec.field_rows:                                # a strip between other pictures
        a, b = spec.field_rows
    elif spec.end_views:                                 # the split layout: the alliance views lie below
        a, b = spec.field_y0, spec.field_y0 + FIELD_ROWS
    else:
        r = BAR_ROWS[spec.bar] if spec.bar != "small_top" else None        # the small bar leaves picture beside it
        a, b = (r[1] if r and r[0] == 0 else 0), (r[0] if r and r[0] > 0 else 1080)
    return a, b - (b - a) % 2


# What the bar really covers depends on the match. ABOVE_MASKS is the sum of all its states; under the bar of a qualification lies open picture
# from row 128 on, where the fuel of a robot behind its hub rises and comes down again (2026arc_qm38, 26 Dec 2026). Edges measured on 2026arc,
# 2026dal, 2026flta and 2026cancmp: bar to row 127, team rows of a playoff to 163, shift box columns 899-1019 to row 165; 2-3 px of margin.
SMALL_TOP_SIDES = [(28, 60, 238, 120), (1682, 60, 1892, 120), (294, 60, 356, 120), (1564, 60, 1626, 120)]      # counters and arrows
SMALL_TOP = {
    "qualification": [(444, 8, 1476, 130), (896, 126, 1023, 168), *SMALL_TOP_SIDES],
    "playoff": [(444, 8, 1476, 130), (896, 126, 1023, 168), (444, 126, 783, 166), (1136, 126, 1476, 166), *SMALL_TOP_SIDES],
}
BAR_MASK_ENV = "FRC_BAR_MASK"         # unset = by the match's kind; "wide" = ABOVE_MASKS for every match, as before 26 Dec 2026


def bar_kind(match_id: str | None) -> str:
    """Which state of the top bar a match has: "qualification", "playoff" (team rows under the alliance names), or "" = not known, and
    Einstein, whose bar carries the divisions' logos outside: the sum of all states."""
    v = os.environ.get(BAR_MASK_ENV, "").strip().lower()
    if v not in ("", "wide"):
        raise ValueError(f"{BAR_MASK_ENV}={v!r}: use wide, or leave it unset")
    m = re.fullmatch(r"(\d{4}[a-z]+\d*)_(qm|ef|qf|sf|f)\d+(m\d+)?", match_id or "")
    if v or m is None or m[1].endswith("cmptx"):
        return ""
    return "qualification" if m[2] == "qm" else "playoff"


def bar_boxes(spec: Spec, match_id: str | None = None) -> list[tuple[int, int, int, int]]:
    """Graphics over camera_rows, in frame pixels: what a search for moving yellow must not see."""
    if spec.bar in ABOVE_MASKS:
        return SMALL_TOP.get(bar_kind(match_id), ABOVE_MASKS[spec.bar]) if spec.bar == "small_top" else ABOVE_MASKS[spec.bar]
    return [SMALL_BAR] if spec.bar == "small" and not spec.end_views else []


def above_rows(spec: Spec) -> int:
    """Rows of camera picture above the field window that the launch finder may read: field_y0 for a layout whose bar
    style has measured masks (ABOVE_MASKS), else 0. A tall field always has field_y0 0. An unscaled strip would
    not line up with the resized picture."""
    return int(spec.field_y0) if (spec.field_y0 > 0 and spec.bar in ABOVE_MASKS) else 0


def above_strip(frame: np.ndarray, spec: Spec, rows: int) -> np.ndarray:
    """Frame rows field_y0 - rows .. field_y0 - 1 (the picture just above the field window), with the score-bar
    rectangles of ABOVE_MASKS blacked out. Row i of the strip is canonical row i - rows."""
    y0 = spec.field_y0
    a = y0 - rows
    out = frame[a:y0].copy()
    for x0, r0, x1, r1 in ABOVE_MASKS.get(spec.bar, ()):
        r0, r1 = max(r0, a), min(r1, y0)
        if r0 < r1:
            out[r0 - a:r1 - a, x0:x1] = 0
    return out


# ---------------------------------------------------------------------------- recognising a layout (batch precheck)
def field_window_ncc(gray: np.ndarray, ref: np.ndarray, y0: int) -> float:
    """Normalised cross-correlation of rows y0..y0+539 of a grey frame with a 540-row grey reference."""
    w = gray[y0:y0 + FIELD_ROWS].astype(np.float32)
    w = w - w.mean()
    r = ref.astype(np.float32) - ref.mean()
    den = float(np.sqrt((w * w).sum() * (r * r).sum()))
    return float((w * r).sum() / den) if den > 0 else 0.0


def best_field_y0(gray: np.ndarray, ref: np.ndarray, step: int = 2) -> tuple[int, float]:
    """Start row of the 540-row window of `gray` (1080 rows) that best matches `ref` (a split-layout
    reference_field.png in grey): coarse search on a 4x smaller image, then every row near the best."""
    import cv2

    small = cv2.resize(gray, (gray.shape[1] // 4, gray.shape[0] // 4), interpolation=cv2.INTER_AREA)
    rs = cv2.resize(ref, (ref.shape[1] // 4, ref.shape[0] // 4), interpolation=cv2.INTER_AREA)
    h = rs.shape[0]
    cs = [field_window_ncc_rows(small, rs, y, h) for y in range(0, small.shape[0] - h + 1)]
    y = int(np.argmax(cs)) * 4
    best = max(((field_window_ncc(gray, ref, yy), yy) for yy in range(max(0, y - 6), min(1080 - FIELD_ROWS, y + 6) + 1)))
    return best[1], best[0]


def field_window_ncc_rows(gray: np.ndarray, ref: np.ndarray, y0: int, h: int) -> float:
    w = gray[y0:y0 + h].astype(np.float32)
    w = w - w.mean()
    r = ref.astype(np.float32) - ref.mean()
    den = float(np.sqrt((w * w).sum() * (r * r).sum()))
    return float((w * r).sum() / den) if den > 0 else 0.0


def bar_candidates(field_y0: int, end_views: bool) -> list[Spec]:
    """Every bar style of the reference-window search, in the order the precheck tries them (the small bar first)."""
    return [Spec(field_y0=field_y0, bar=b, bar_swap=s, end_views=end_views)
            for b in PRECHECK_BAR_STYLES for s in (False, True)]


# ---------------------------------------------------------------------------- fixed composite layouts
# name -> Spec. A composite is recognised by its score bar alone (on normalised frames, in at least the precheck's
# share of sampled frames): the bar is drawn where no other known layout draws it. Where two share a bar, the stone
# strip decides (side_views_shown).
COMPOSITES = {
    "cmp2026": Spec(field_y0=160, bar="small_top", bar_swap=True, end_views=False),
    "cmp2026_full": Spec(field_y0=160, bar="small_top", bar_swap=True, end_views=False, side_views=False),
    "cmp2026_red_left": Spec(field_y0=160, bar="small_top", bar_swap=False, end_views=False),
    "cmp2026_red_left_full": Spec(field_y0=160, bar="small_top", bar_swap=False, end_views=False, side_views=False),
    "large_top_stone": Spec(field_y0=256, bar="large_full_top", bar_swap=False, end_views=False, side_views=False, field_rows=(256, 701)),   # before large_full_top, whose bar it has
    "large_full_top": Spec(field_y0=256, bar="large_full_top", bar_swap=False, end_views=False),
    "large_low_views": Spec(field_y0=285, bar="large", end_views=True, field_rows=(388, 825), views_rows=(0, 335)),      # before large_low_strip: its strip covers most of that one's rows too
    "large_low_strip": Spec(field_y0=285, bar="large", end_views=False, side_views=False, field_rows=(412, 825)),
    "large_top_short": Spec(field_y0=256, bar="large_full_top", bar_swap=True, end_views=False, side_views=False, field_rows=(256, 736)),
}
# name -> (frame rows, lowest and highest hue 0-179, least saturation, least value) of the strip that borders the field picture, measured on qm10 of each event
COMPOSITES.update({k: Spec(**v) for k, v in game.LAYOUTS.items()})
STRIPS = {"large_low_views": ((342, 364), 8, 30, 40, 60), "large_low_strip": ((368, 398), 8, 30, 40, 60), "large_top_short": ((739, 747), 92, 106, 120, 80), "large_top_stone": ((710, 738), 8, 30, 40, 60)}
STRIP_HIDDEN = {"large_top_stone": (480, 1460)}   # name -> columns the live captions may cover: not looked at
STRIP_ROWS = (708, 742)      # inside cmp2026's stone strip (rows 703-751)
STRIP_SHARE_MIN = 0.5        # share of sandstone-coloured pixels there: 0.91-0.99 with the side views, 0.00-0.01 without


def side_views_shown(frame: np.ndarray) -> bool:
    """Whether a raw frame with cmp2026's score bar shows the stone strip above the two side views."""
    import cv2

    h, s, v = cv2.split(cv2.cvtColor(frame[STRIP_ROWS[0]:STRIP_ROWS[1]], cv2.COLOR_BGR2HSV))
    return float(((h > 8) & (h < 30) & (s > 40) & (v > 60)).mean()) >= STRIP_SHARE_MIN


def strip_shown(frame: np.ndarray, name: str) -> bool:
    """Whether a raw frame shows the strip of the fixed layout `name` (True for a layout without one)."""
    import cv2

    if name not in STRIPS:
        return True
    (a, b), h0, h1, s0, v0 = STRIPS[name]
    x0, x1 = STRIP_HIDDEN.get(name, (0, 0))
    h, s, v = cv2.split(cv2.cvtColor(np.hstack([frame[a:b, :x0], frame[a:b, x1:]]), cv2.COLOR_BGR2HSV))
    return float(((h >= h0) & (h <= h1) & (s > s0) & (v > v0)).mean()) >= STRIP_SHARE_MIN
