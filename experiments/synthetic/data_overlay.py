"""Draw what the pipeline recorded for a match on top of the match's own video (2D, no render).

Input is the dashboard export of one match (frames.json and meta.json from data/dashboard/<match>/) and the broadcast
video. Nothing is measured here: every mark is a number the export already holds, drawn where the export says it is.

By default only what shows whether the robots are tracked right is drawn (the owner's choice, 14 December 2026):
the robots. --launches and --table add the other two.

  robots      the tracked box in the alliance's colour: solid where the detector saw the robot in that frame, dashed
              where the tracker carried the position over a gap. A dot at the tracked point, the team number and the
              speed in ft/s above the box, and the last 1.5 s of the track behind it. Robots with no position in a
              frame are named in the corner. The box's size and its place round the tracked point are averaged
              over SMOOTH frames each side so it does not jump from frame to frame, and a dashed box takes its size
              from the detections either side of the gap; --raw-boxes draws each box exactly as exported (and a
              fixed-size stand-in where there is none). The dot and the trail are never smoothed here.
  launches    (--launches) when a robot is shooting or passing. A robot gets a second frame round its box and a word
              beside its label: SCORING (yellow) for a launch at its own hub, PASSING (green) for a pass, SENDING FUEL
              (grey) where the export has no target. It is marked from the first to the last frame of each launch the
              export gave to it plus HOLD frames, and wherever the export's own shooting flag is set (inside a
              detected burst), where the word comes from the nearest of its launches in that burst.
              Each detected launch is also a line from where it was first seen to where it was last seen, growing
              over the launch's frames and fading after, in the same three colours. Solid with the team number when
              the export gave it to a robot; dashed when it gave it to none (two robots as likely, a human-player
              throw, a robot with no detection).
  table       under the field view, one cell per robot: fuel estimate so far with its stated range, hub launches given
              to it so far and the match's confidence grade; and one cell per alliance: the bar's fuel counter split
              into robots, human player and unattributed.

Comparison mode (--compare, 18 December 2026): the same match exported twice from the same detections, camera fit and
video, once with the robots named by the bumper-number reader (--data) and once by the visual (appearance) matcher
(--compare). One video: robots both sides name alike get the usual label; a robot they name differently gets a ring
and a label "B <team> | V <team>" in magenta (no team on one side counts as different); robots are paired across the
two exports per frame on field position (see Compare). Geometry and launch marks are the bumper export's.

The panel (20 December evening, after the owner's "cut it down to just one or two lines"): by default a slim dark
strip of two lines in the lowest rows of the field picture (meta.field_view; the near barrier and the audience), so
nothing is drawn over the alliance-camera pictures (on the Championship layout, score bar on top, whose field picture
ends at the near field edge: just under the field picture, slim_strip_box), with no key and no sample labels (draw_slim_strip). Line 1: the
match, what the two sides are ("A = with alliance cameras · F = field view only"; "B = bumper-number reader · V =
visual matcher" without --side-a / --side-b), and on the right frame, period and time. Line 2: the running
robot-seconds, so far and (in brackets) of the whole match: named differently, each side's position only it has, and
named on one side, unknown on the other, each way; with --truth-a / --truth-b each side's wrong by truth; on its right,
where room is left, the --differences stretches active now in short form ("#3 B 610 | V 854: Claude check: B right"),
else the robots with no position on either side, cut to fit. No label is put on the strip. Where the export lists
broadcast stalls (meta.broadcast_stalls.cuts, experiment 85) the strip says "broadcast stall, not match time" during
one, the match time stands still through it and leaves it out afterwards, and the running totals do not count it. The marks on the robots
are the same either way. --legend draws the full panel as before under the field view instead (the legend with
sample labels, now taken from this match's own teams, the counts, the stretches with the Claude agent's judgement
and note); the simulated caption top left (--simulated) is drawn in both.

Named sides (--side-a, --side-b, with --compare; 20 December 2026): any two exports of one match, each side given as
"<letter>,<phrase>", e.g. --data the tracker with the alliance cameras (--side-a "A,With alliance cameras") and
--compare the field-view-only tracker (--side-b "F,Field view only"). Every B / V in the drawing becomes the letters
("A 610 | F 1114", "A only", the light "F 1114", "A unknown | F 854", truth marks) and the strip's first line names
the sides with the phrases. The counts of each side's robot-seconds with a position only it has (Compare.only_seconds)
and of pairs named on one side and unknown on the other (Compare.half_seconds; both unknown: not counted) are on the
strip's second line. With --legend, the full panel's header and legend name the sides (the legend takes a second
line, with its own entry for the light robot only the --compare side has), the "no position" list covers both sides
on the right of the last key line, without --differences the stretches' parts and the "Claude check" note are left
out, and no label is put on the panel (labels of robots seen only in an alliance camera stay under it).

Truth marks (--truth-a, --truth-b, with --compare; 18 December 2026): for simulated matches, where who each robot really
is is known. Each is a per-frame table of one side (experiment 64's <job>__<side>.csv.gz: frame, track_id, team,
right, truth_team, x_m, y_m), keyed by that side's export slots; it is checked against the export (team of each slot
and field position) and the run stops if they do not agree. Each robot's label then carries a mark per side: a green
tick where the name is right by truth, a red cross where wrong (with the true number when neither side is right), a
grey "?" where the track is on no truth robot. One tick where both sides name it the same and agree on right or wrong.
The strip's second line (or a line in the --legend panel) gives each side's robot-seconds wrong by truth so far. --simulated <name> adds a fixed caption
saying the match is simulated (a robot wearing N is not the real team N). Without these options nothing changes.

--frame-step (default: as the pipeline decides, 2 for 60 fps videos) takes every k-th frame of the video, as the
pipeline did, so the Championship's 60 fps videos line up; videos up to 45 fps are drawn exactly as before.

Name certainty (19 December 2026): where the export grades how sure each robot's name is per frame (frames.json
tracks[slot].id_state, one character a frame like status: C confirmed, P probable, U unknown, - none; experiment
71's identity_certainty, so far the 2026 Ontario provincials' exports), every place a robot's team number is drawn
follows it, as the main renderer (src/frc_vision_scout/render.py) does. States are smoothed for display first: a run
shorter than 0.5 s takes a neighbour's state (smooth_states, copied from render.py). Confirmed: the filled label with
the team number, as before. Probable: an outlined label (dark, alliance-colour border) with the team number. Unknown:
the slot (R1 ... B3) in grey, never a number; "name unknown" in the --table cell. None ("-", or no data at that
frame): as before. This applies to the box label, the launch line's number, the "no position" list and the table;
a key to the three labels is added top left. In comparison mode a robot whose name is unknown on either side is
labelled "unknown" in grey and not counted as named differently. The dashed box still means an estimated position.
Exports without id_state, or --no-certainty, are drawn exactly as before.

Not seen (19 December, the main session's whole-gap rule): a gap is an unbroken run of status "c" (position estimated,
the detector did not see the robot). A gap LONGER than round(1.0 s * fps) frames (31 frames or more at 30 fps) makes
the robot "not seen" for the WHOLE gap, from its first frame; a gap of 30 frames or fewer stays "estimated" (dashed
box) for all its frames. The export is complete, so the gap's length is known on its first frame. While not seen
nothing is drawn for the robot on the picture: no box, label, speed, launch frame, and no trail (the trail starts
afresh when it is seen again). It is listed as "not seen: 610 4 s" in the top-left box, and its --table cell says
"not seen 4 s", counted from its last detected frame. A launch whose robot is not seen at the launch frame is drawn as
given to no robot (dashed). In comparison mode a robot not seen on a side has no position on that side, so it is not
paired or counted as named differently. It needs only status, so it applies to every export. --draw-unseen draws every
robot as before.

Alliance cameras (20 December): exports whose tracker also used the two alliance camera pictures (the views under the
field picture; frames.json tracks[slot].pos_state, one character a frame like status: d field detection, v seen only
in an alliance camera, c estimated, - none; pos_view r / b and pos_vbox [x0, y0, x1, y1] in video pixels, one each per
"v" in frame order; docs/pipeline.md, "Alliance views in the site data"). Where a slot's pos_state is as long as its
status, the not-seen rule runs over pos_state in place of status, as render.py's not_seen_mask(pos_coasted(...)) and
the site's stateAt do: only "c" is estimated, so a "v" frame breaks a gap, and "not seen N s" counts from the last "d"
or "v" frame. A "v" robot is drawn as seen: a solid box in its alliance colour round pos_vbox, in the alliance camera
picture (scaled from meta.alliance_views.vbox_frame to the drawing), its label (name certainty as for any robot) and
speed above that box, and a violet "alliance cam" chip after the label; no dot on the field picture. Its SCORING or
PASSING frame goes round that box; its launches keep their shooter, the launch line stays where the field picture saw
the ball. Trails leave out "v" points (no segment to or from one). The --table cell's last line reads "N balls at the hub"
with "alliance cam" on its right. In comparison mode the same for whichever export's geometry is drawn, and "v" frames
are field positions like any other for the pairing. A key line is added top left; no label is put on that (taller)
box, and labels may also go to the side of the spots above and below a box (place_label, as in comparison mode). A
line is added to the --legend comparison panel. Estimated frames next to "v" frames stay dashed boxes at the robot's
spot on the field picture. Where pos_view or pos_vbox is out of step with pos_state, the "v" frames still count as
seen but are drawn as estimated (dashed, at the field spot), with no camera box. Exports without pos_state, or
--no-views, are drawn exactly as before.

Needs only numpy and Pillow, and ffmpeg for video, so it runs on a rented machine as it is:

  data_overlay.py --data <folder with frames.json, meta.json> --video <match.mp4> --stills 620,2100,3560 --out <folder>
  data_overlay.py --data <folder> --video <match.mp4> --out-video overlay.mp4 [--small overlay_720p.mp4]
  data_overlay.py ... --no-certainty                  (names drawn as before even where the export grades them)
  data_overlay.py ... --draw-unseen                   (robots drawn at the estimated spot however long unseen)
  data_overlay.py ... --no-views                      (pos_state, pos_view, pos_vbox ignored: as before 20 December)
  data_overlay.py --data <bumper export> --compare <visual export> --differences differences.csv --launches \
      --video <match.mp4> --out-video compare.mp4                  (or --stills 2600,3250 --out <folder>: JPEG)
  data_overlay.py --data <export with alliance cameras> --compare <field-only export> --launches \
      --side-a "A,with alliance cameras" --side-b "F,field view only" --video <match.mp4> --out-video compare.mp4
  data_overlay.py ... --compare <export> --legend      (the full panel with the key under the field view, as before)

Whole videos are not for the Mac (it must not decode whole matches): stills there, the video elsewhere.

Speed (experiment 77, 20 December 2026; docs/reviews/2026-12-19-video-overlay-performance.md): decoding, painting and
encoding run at the same time (run_frames: a reading thread, the painting in the main thread, a writing thread), the
pictures travel as rgb0 so each is painted where it was read (rgb24 as before with --small, or if Pillow fails the
start-up check rgb0_inplace_ok), and the painting keeps memos of text widths and bitmaps (Draw), the trail's points
(Match.trail_arrays) and the launches' order. Every painted frame is exactly as before (whole matches compared on the
home PC in all four modes). The video is HEVC by default (--encoder auto, below); --encoder libx264 writes the old
file byte for byte.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import itertools
import json
import math
import queue
import subprocess
import sys
import threading
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FT = 3.28084
COL = dict(red=(255, 70, 70), blue=(60, 160, 255))
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
TRAIL = 45                      # frames of track drawn behind a robot
FADE = 12                       # frames a launch stays after it ends
SMOOTH = 7                      # frames each side a box's size and offset are averaged over (triangle weights)
HOLD = 8                        # frames a robot stays marked after one of its launches was last seen
KIND = dict(own_hub="hub", **{"pass": "pass"})          # anything else: target unknown
KCOL = dict(hub=(255, 221, 0), **{"pass": (40, 225, 120)}, unknown=(222, 226, 234))
KWORD = dict(hub="SCORING", **{"pass": "PASSING"}, unknown="SENDING FUEL")   # the owner's words: never "shooting" on a picture
STRIP_Y, STRIP_H = 546, 84      # the table, over the top of the two hub views
NAME_SMOOTH_S = 0.5             # a name state shorter than this between two others is shown as a neighbour's
UNSEEN_S = 1.0                  # a gap (run of "c") longer than this: the robot is "not seen" and not drawn all through it
NAME_RANK = {"C": 0, "P": 1, "U": 2}
NAME_DARK = (28, 29, 32)        # fill of probable and unknown labels (render.py's NAME_DARK)
NAME_GREY = (160, 168, 172)     # border and text of unknown labels (render.py's NAME_GREY)
CAM = (150, 100, 255)           # the chip of a robot seen only in an alliance camera picture ("v" in pos_state)
CAM_WORD = "alliance cam"
HERE = Path(__file__).resolve().parent


def font(size: int, bold: bool = True):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    places = [HERE, HERE / "fonts", Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/TTF")]
    try:
        import matplotlib
        places.append(Path(matplotlib.get_data_path()) / "fonts" / "ttf")
    except Exception:
        pass
    for p in places:
        for n in names:
            if (p / n).exists():
                return ImageFont.truetype(str(p / n), size)
    return ImageFont.load_default(size)


class Draw(ImageDraw.ImageDraw):
    """ImageDraw.Draw(img, "RGBA") with three memos, each a cache of a pure function called with exactly the
    arguments Pillow's own call would use, so every pixel is the same (experiment 77, 20 December 2026): text widths
    by (font, text); text bitmaps by (font, text, anchor, mode, ink, start), the start being the exact fractional
    position Pillow passes (no rounding: labels that move get no hit, the fixed texts of the key and panels do); and
    the ink of a line's colour. Anything else (multi-line text, a stroke, other fonts) goes to Pillow as before."""

    _lens: dict = {}
    _masks: dict = {}
    _inks: dict = {}
    MAX_MASKS = 4096

    def __init__(self, img: Image.Image):
        super().__init__(img, "RGBA")

    def textlength(self, text, font=None, *args, **kw):
        if args or kw or font is None:
            return super().textlength(text, font, *args, **kw)
        key = (font, text)
        w = self._lens.get(key)
        if w is None:
            w = self._lens[key] = super().textlength(text, font)
        return w

    def text(self, xy, text, fill=None, font=None, anchor=None, *args, **kw):
        if args or kw or not isinstance(font, ImageFont.FreeTypeFont) or not isinstance(text, str) or "\n" in text:
            return super().text(xy, text, fill, font, anchor, *args, **kw)
        # ImageDraw.text for one line of plain text (Pillow 13): ink of the fill, anchor "la" when none, the bitmap
        # from font.getmask2 at the fractional start, pasted at the integer position plus the bitmap's offset
        ink, fill_ink = self._getink(fill)
        ink = fill_ink if ink is None else ink
        if ink is None:
            return None
        anchor = anchor or "la"
        start = (math.modf(xy[0])[0], math.modf(xy[1])[0])
        key = (font, text, anchor, self.fontmode, ink, start)
        hit = self._masks.get(key)
        if hit is None:
            if len(self._masks) >= self.MAX_MASKS:
                self._masks.clear()
            hit = self._masks[key] = font.getmask2(text, self.fontmode, None, None, None, 0, anchor, ink, start,
                                                   stroke_filled=True)
        mask, off = hit
        self.draw.draw_bitmap((int(xy[0]) + off[0], int(xy[1]) + off[1]), mask, ink)
        return None

    def line(self, xy, fill=None, width=1, joint=None):
        if joint is not None or not isinstance(fill, tuple):
            return super().line(xy, fill, width, joint)
        key = (self.im.mode, fill)
        ink = self._inks.get(key)
        if ink is None:
            ink = self._inks[key] = self._getink(fill)[0]
        if ink is not None and width != 0:
            self.draw.draw_lines(xy, ink, width)
        return None


def at(series, frame):
    """Value of a [[frame, value], ...] step series at a frame."""
    val = None
    for f, v in series or []:
        if f > frame:
            break
        val = v
    return val


def smooth_states(s: str, min_run: int) -> str:
    """Display smoothing of a per-frame name-state string (copied from render.py, which copies the site's
    dashboard/js/data.js smoothStates; the data are never changed): a run of one state shorter than min_run frames
    with another state on both sides takes a neighbour's state, so labels do not flicker. Equal neighbours: theirs.
    Different: the one nearer in certainty (C - P - U), on a tie the less certain. Shortest runs first (the first on a
    tie), until none is left; runs next to "-" or at the ends stay."""
    if not s or min_run <= 1:
        return s or ""
    rs = []
    for ch in s:
        if rs and rs[-1][0] == ch:
            rs[-1][1] += 1
        else:
            rs.append([ch, 1])
    while True:
        best = -1
        for k in range(1, len(rs) - 1):
            c, n = rs[k]
            if n >= min_run or c not in NAME_RANK or rs[k - 1][0] not in NAME_RANK or rs[k + 1][0] not in NAME_RANK:
                continue
            if best < 0 or n < rs[best][1]:
                best = k
        if best < 0:
            break
        c, a, b = rs[best][0], rs[best - 1][0], rs[best + 1][0]
        da, db = abs(NAME_RANK[a] - NAME_RANK[c]), abs(NAME_RANK[b] - NAME_RANK[c])
        rs[best][0] = a if a == b or da < db else b if db < da else (a if NAME_RANK[a] > NAME_RANK[b] else b)
        merged = []
        for r in rs:
            if merged and merged[-1][0] == r[0]:
                merged[-1][1] += r[1]
            else:
                merged.append([r[0], r[1]])
        rs = merged
    return "".join(c * n for c, n in rs)


class Match:
    def __init__(self, folder: Path, smooth: bool = True, corrected: Path | None = None, certainty: bool = True,
                 hide_unseen: bool = True, views: bool = True):
        self.fr = json.loads((folder / "frames.json").read_text())
        self.meta = json.loads((folder / "meta.json").read_text())
        self.corrected = self._take_corrected(corrected) if corrected else None
        self.f0 = int(self.fr["tracks_f0"])
        self.n = int(self.fr["frames"])
        self.fps = float(self.fr["fps"])
        self.robots = {s: self.meta["robots"][s] for s in SLOTS if s in self.meta.get("robots", {})}
        self.pos, self.vbox = self._views() if views else ({}, {})     # alliance cameras: none without pos_state
        fields = self.fr["launches"]["fields"]
        self.launches = [dict(zip(fields, r)) for r in self.fr["launches"]["rows"]]
        self.launches.sort(key=lambda r: r["launch_frame"])
        self.grade = {r["slot"]: r.get("confidence") for r in self.meta.get("tables", {}).get("scouting_summary", [])}
        self.hub_launches = {s: sorted(r["launch_frame"] for r in self.launches if r["slot"] == s and r["target"] == "own_hub")
                             for s in SLOTS}
        self.ev = self.meta.get("events", {})
        self.id = self.meta.get("id", folder.name)
        # The key sits top left. With the large score bar across the top (Durham) it would cover the red half of the bar,
        # so it goes under the field picture instead, on the ceiling of the red alliance view, when there is one.
        look = self.meta.get("broadcast") or {}
        self.key_top = ((self.meta.get("field_view") or [0, 0, W, 540])[3]
                        if look.get("bar") == "large_top" and look.get("end_views") else 0)
        # broadcast stalls (experiment 85): stretches [first frame, end frame) where the broadcast froze or replayed, cut
        # from match time by the pipeline; the export holds the frame before the cut all the way through it
        self.cuts = sorted((int(c[0]), int(c[1])) for c in (self.meta.get("broadcast_stalls") or {}).get("cuts") or [])
        self.unseen_after = int(round(UNSEEN_S * self.fps))
        self.coast = {s: self._coast_runs(s) for s in SLOTS} if hide_unseen else None   # slot -> (place, gap length)
        self.act = {s: self._activity(s) for s in SLOTS}
        self.box = {s: self._smooth_boxes(s) for s in self.robots} if smooth else {}
        self.names = self._name_states() if certainty else None
        # for drawing only (experiment 77): launch frames in order and the running largest end_frame + FADE, so a
        # frame's launches are found by bisection; and per slot the trail's inputs (see trail_arrays)
        self.launch_f0 = [L["launch_frame"] for L in self.launches]
        self.launch_reach = list(itertools.accumulate((L["end_frame"] + FADE for L in self.launches), max))
        self._trail = {}

    def trail_arrays(self, slot):
        """What draw_trail reads per frame, worked out once per slot from the same functions it used to call: the
        tracked point (u, v) where track() has one (else None), unseen() and in_view() per track index, and per index
        the latest index at or before it that is unseen (-1 if none). None when the export has no track."""
        if slot not in self._trail:
            t = self.fr["tracks"].get(slot)
            if t is None:
                self._trail[slot] = None
            else:
                n = len(t["u"])
                pts = [None if t["u"][i] is None else (t["u"][i], t["v"][i]) for i in range(n)]
                c = (self.coast or {}).get(slot)
                nc = len(c[1]) if c is not None else 0
                gone = [self.unseen(slot, self.f0 + i) for i in range(nc)]
                last = list(itertools.accumulate((i if g else -1 for i, g in enumerate(gone)), max))
                p = self.pos.get(slot)
                view = [self.in_view(slot, self.f0 + i) for i in range(len(p))] if p is not None else []
                self._trail[slot] = (pts, gone, last, view)
        return self._trail[slot]

    def _views(self):
        """The alliance cameras' fields of each slot (as the site's posFields): pos_state where it is a string as long
        as status (else the slot is drawn from status, as before), and per "v" frame (index frame - f0) its camera and
        box, (view, [x0, y0, x1, y1]) scaled to the drawing, only where pos_view and pos_vbox have one entry per "v"."""
        pos, vbox = {}, {}
        vf = (self.meta.get("alliance_views") or {}).get("vbox_frame") or [W, H]
        sx, sy = W / float(vf[0]), H / float(vf[1])
        for s in SLOTS:
            t = self.fr["tracks"].get(s) or {}
            ps, st = t.get("pos_state"), t.get("status") or ""
            if not isinstance(ps, str) or len(ps) != len(st):
                continue
            pos[s] = ps
            idx = [i for i, ch in enumerate(ps) if ch == "v"]
            pv, pb = t.get("pos_view"), t.get("pos_vbox")
            if isinstance(pv, str) and isinstance(pb, list) and len(pv) == len(pb) == len(idx):
                vbox[s] = {i: (pv[k], [pb[k][0] * sx, pb[k][1] * sy, pb[k][2] * sx, pb[k][3] * sy])
                           for k, i in enumerate(idx)}
        return pos, vbox

    def in_view(self, slot, frame) -> bool:
        """Seen only in an alliance camera at this frame ("v" in pos_state)."""
        p = self.pos.get(slot)
        i = frame - self.f0
        return p is not None and 0 <= i < len(p) and p[i] == "v"

    def _coast_runs(self, slot):
        """Per track frame, two arrays: the place in the current unbroken run of "c" (estimated, carried over a gap;
        1 on the run's first frame, 0 where the status is not "c"), and that whole run's length (0 where not "c").
        Over pos_state where the slot has it (a "v" frame breaks a run), else over status."""
        st = self.pos.get(slot) or (self.fr["tracks"].get(slot) or {}).get("status") or ""
        pos, run, k = np.zeros(len(st), int), np.zeros(len(st), int), 0
        for i, ch in enumerate(st):
            k = k + 1 if ch == "c" else 0
            pos[i] = k
        for i in range(len(st) - 1, -1, -1):        # the length of a run is its last frame's place, carried back
            run[i] = 0 if not pos[i] else pos[i] if i == len(st) - 1 or not pos[i + 1] else run[i + 1]
        return pos, run

    def coasting(self, slot, frame) -> int:
        """Frames the robot has been unseen at this frame (its place in the current run of "c"), 0 when seen."""
        c = (self.coast or {}).get(slot)
        i = frame - self.f0
        return int(c[0][i]) if c is not None and 0 <= i < len(c[0]) else 0

    def unseen(self, slot, frame) -> bool:
        """Not seen: inside an unbroken run of "c" longer than round(UNSEEN_S * fps) frames (31 or more at 30 fps),
        for the whole run from its first frame. A run of 30 frames or fewer stays "estimated" (dashed box). Always
        False with --draw-unseen."""
        c = (self.coast or {}).get(slot)
        i = frame - self.f0
        return bool(c is not None and 0 <= i < len(c[1]) and c[1][i] > self.unseen_after)

    def _name_states(self):
        """Each slot's smoothed name state string, indexed like status (frame - f0), when the export has id_state for
        all six slots (as render.py requires); else None, and every name is drawn as before."""
        tk = self.fr.get("tracks") or {}
        if not all(isinstance((tk.get(s) or {}).get("id_state"), str) for s in SLOTS):
            return None
        k = max(1, int(round(NAME_SMOOTH_S * self.fps)))
        return {s: smooth_states(tk[s]["id_state"], k) for s in SLOTS}

    def name(self, slot, frame):
        """"C" confirmed, "P" probable, "U" unknown, or None (no certainty data, "-", or outside the tracks)."""
        s = (self.names or {}).get(slot)
        i = frame - self.f0
        if s is None or not 0 <= i < len(s):
            return None
        return s[i] if s[i] in "CPU" else None

    def label(self, slot, frame):
        """(what to call the robot, its name state): the slot instead of the team number while the name is unknown."""
        st = self.name(slot, frame)
        return (slot if st == "U" else str(self.robots[slot]["team"])), st

    def _take_corrected(self, folder: Path) -> dict:
        """Replace each launch's target, and the shooting marks, by those of a corrected launches.csv / shooting.csv
        of the same pipeline run (the own-zone pass rule of 15 December). Every launch must be found in the table by
        its launch frame and start point, and the export's target must be the table's target_fit (an export from before the
        rule) or its target (an export that already has it): otherwise stop."""
        L = self.fr["launches"]
        fi = {k: i for i, k in enumerate(L["fields"])}
        key = lambda f, u, v: (int(f), round(float(u)), round(float(v)))
        with open(folder / "launches.csv", newline="") as fh:
            table = {key(r["launch_frame"], r["u0"], r["v0"]): r for r in csv.DictReader(fh)}
        if len(table) != len(L["rows"]):
            raise SystemExit(f"corrected table has {len(table)} launches, the export {len(L['rows'])}")
        changed = 0
        for row in L["rows"]:
            r = table.get(key(row[fi["launch_frame"]], row[fi["u0"]], row[fi["v0"]]))
            if r is None or row[fi["target"]] not in (r.get("target_fit", r["target"]), r["target"]):
                raise SystemExit(f"launch at frame {row[fi['launch_frame']]} does not match the corrected table")
            changed += r["target"] != row[fi["target"]]
            row[fi["target"]] = r["target"]
        marks = 0
        sh = folder / "shooting.csv"
        if sh.exists() and "shooting" in self.fr:
            n = int(self.fr["frames"])
            new = {s: ["0"] * n for s in self.fr["shooting"]}
            with open(sh, newline="") as fh:
                for r in csv.DictReader(fh):
                    f = int(r["frame"])
                    if r["shooting"] == "True" and r["slot"] in new and 0 <= f < n:
                        new[r["slot"]][f] = "1"
            for s, old in self.fr["shooting"].items():
                diff = sum(1 for x, y in zip(old, new[s]) if (x == "1") != (y == "1"))
                marks += diff
                if diff:
                    self.fr["shooting"][s] = "".join(new[s])
        return dict(launches_changed=changed, shooting_frames_changed=marks)

    def _smooth_boxes(self, slot):
        """Box corners per track frame as offsets from the tracked point, gaps filled from the detections either side,
        then averaged over SMOOTH frames each side. None when the robot has no box anywhere."""
        t = self.fr["tracks"].get(slot)
        if t is None:
            return None
        num = lambda k: np.array([np.nan if x is None else x for x in t[k]], float)
        u, v = num("u"), num("v")
        off = np.stack([num("b0") - u, num("b1") - v, num("b2") - u, num("b3") - v])
        ok = ~np.isnan(off).any(axis=0)
        if not ok.any():
            return None
        idx = np.arange(off.shape[1])
        w = np.concatenate([np.arange(1, SMOOTH + 2), np.arange(SMOOTH, 0, -1)]).astype(float)
        out = np.empty_like(off)
        for k in range(4):
            filled = np.interp(idx, idx[ok], off[k, ok])
            out[k] = np.convolve(np.pad(filled, SMOOTH, mode="edge"), w / w.sum(), mode="valid")
        return out

    def _activity(self, slot):
        """Per frame: None, or "hub" / "pass" / "unknown" while the export has this robot launching."""
        a = [None] * self.n
        mine = [L for L in self.launches if L["slot"] == slot and not self.unseen(slot, L["launch_frame"])]
        flag = self.fr.get("shooting", {}).get(slot, "")
        i = 0
        while i < len(flag):                      # the export's bursts: the word of the nearest launch in the burst
            if flag[i] != "1":
                i += 1
                continue
            j = i
            while j + 1 < len(flag) and flag[j + 1] == "1":
                j += 1
            inside = [L for L in mine if i <= L["launch_frame"] <= j]
            for f in range(i, min(j, self.n - 1) + 1):
                near = min(inside, key=lambda L: abs(L["launch_frame"] - f), default=None)
                a[f] = KIND.get(near["target"], "unknown") if near else "unknown"
            i = j + 1
        for L in mine:                            # each launch's own frames say what it was, over the burst's guess
            for f in range(max(0, L["launch_frame"]), min(self.n - 1, L["end_frame"] + HOLD) + 1):
                a[f] = KIND.get(L["target"], "unknown")
        return a

    def track(self, slot, frame):
        t = self.fr["tracks"].get(slot)
        i = frame - self.f0
        if t is None or i < 0 or i >= len(t["u"]) or t["u"][i] is None:
            return None
        box = [t[k][i] for k in ("b0", "b1", "b2", "b3")]
        sm = self.box.get(slot)
        if sm is not None:
            o = sm[:, i]
            box = [t["u"][i] + o[0], t["v"][i] + o[1], t["u"][i] + o[2], t["v"][i] + o[3]]
        out = dict(u=t["u"][i], v=t["v"][i], box=box, sp=t["sp"][i],
                   seen=t["status"][i] == "d" and t["b0"][i] is not None)
        vb = (self.vbox.get(slot) or {}).get(i)
        if vb:                                    # seen only in an alliance camera: seen, its box in that picture
            out.update(box=list(vb[1]), seen=True, view=vb[0])
        return out

    def when(self, frame) -> str:
        """The strip's "frame N · period · match time". Inside a broadcast stall it says so and the time stands still;
        after one, the time leaves the cut frames out, so it stays the match clock. No cuts: as before."""
        f = frame
        for c0, c1 in self.cuts:
            if c0 <= frame < c1:
                t = (c0 - self.ev.get("match_start", 0) - sum(b - a for a, b in self.cuts if b <= c0)) / self.fps
                return f"frame {frame} · broadcast stall, not match time" + (f" · {t:.1f} s" if 0 <= t else "")
            if c1 <= frame:
                f -= c1 - c0
        t = (f - self.ev.get("match_start", 0)) / self.fps
        return f"frame {frame} · {self.period(frame)}" + (f" · {t:.1f} s" if 0 <= t else "")

    def period(self, frame):
        e = self.ev
        if not e or frame < e.get("match_start", 0):
            return "before the match"
        if frame < e.get("auto_end", 0):
            return "autonomous"
        if frame < e.get("teleop_start", 0):
            return "between periods"
        if frame <= e.get("match_end", 10 ** 9):
            return "teleop"
        return "after the match"


def dashed_box(d, box, colour, width, dash=9):
    x0, y0, x1, y1 = box
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        n = max(1, int(np.hypot(bx - ax, by - ay) // dash))
        for k in range(0, n, 2):
            a, b = k / n, min(1.0, (k + 1) / n)
            d.line((ax + (bx - ax) * a, ay + (by - ay) * a, ax + (bx - ax) * b, ay + (by - ay) * b), fill=colour, width=width)


def dashed_line(d, p, q, colour, width, dash=10):
    n = max(1, int(np.hypot(q[0] - p[0], q[1] - p[1]) // dash))
    for k in range(0, n, 2):
        a, b = k / n, min(1.0, (k + 1) / n)
        d.line((p[0] + (q[0] - p[0]) * a, p[1] + (q[1] - p[1]) * a, p[0] + (q[0] - p[0]) * b, p[1] + (q[1] - p[1]) * b),
               fill=colour, width=width)


def chip(d, xy, text, f, fill, ink=(255, 255, 255), pad=(6, 3), anchor="lb", outline=None, width=1):
    """Text on a filled rounded box (with a border when outline is given); anchor lb: xy is the box's left bottom, mb:
    middle bottom."""
    w, h = d.textlength(text, font=f), f.size
    bw, bh = w + 2 * pad[0], h + 2 * pad[1]
    x = xy[0] - (bw / 2 if anchor[0] == "m" else 0)
    y = xy[1] - bh
    x = min(max(2, x), W - bw - 2)
    y = max(2, y)
    if outline is None:
        d.rounded_rectangle((x, y, x + bw, y + bh), radius=5, fill=fill)
    else:
        d.rounded_rectangle((x, y, x + bw, y + bh), radius=5, fill=fill, outline=outline, width=width)
    d.text((x + pad[0], y + pad[1] - 1), text, font=f, fill=ink)
    return x, y, x + bw, y + bh


def name_chip(d, xy, text, f, c, state, alpha=225, pad=(6, 3), anchor="lb"):
    """A robot's label in the style of its name state, as render.py's draw_label: None (no certainty data, or none at
    this frame) and "C" confirmed: filled in the alliance colour c, exactly as before; "P" probable: dark, an
    alliance-colour border, light text; "U" unknown: dark, a thin grey border, grey text (the text is then the slot)."""
    if state == "P":
        return chip(d, xy, text, f, NAME_DARK + (235,), ink=tuple(int(v + 0.5 * (255 - v)) for v in c) + (255,),
                    pad=pad, anchor=anchor, outline=c + (255,), width=2)
    if state == "U":
        return chip(d, xy, text, f, NAME_DARK + (235,), ink=NAME_GREY + (255,), pad=pad, anchor=anchor,
                    outline=NAME_GREY + (255,), width=1)
    return chip(d, xy, text, f, c + (alpha,), pad=pad, anchor=anchor)


def name_key(d, x: float, y: float, F: dict, team: str = "123") -> float:
    """Key to the name labels at (x, y) top left: three sample labels and the word for each. Returns the x after it."""
    f = F["key"]                                  # a point smaller than "fine", so the key fits left of the title bar
    d.text((x, y + 1), "name:", font=f, fill=(215, 220, 228, 255))
    x += d.textlength("name:", font=f) + 5
    for lab, st, word in ((team, "C", "confirmed"), (team, "P", "probable"), ("R1", "U", "unknown")):
        _, _, ex, _ = name_chip(d, (x, y + 17), lab, F["tiny"], COL["red"], st, pad=(3, 1))
        d.text((ex + 4, y + 1), word, font=f, fill=(215, 220, 228, 255))
        x = ex + 4 + d.textlength(word, font=f) + 9
    return x


def draw_trail(d, m: Match, s: str, frame: int) -> None:
    """The last TRAIL frames of one robot's track, fading towards the past."""
    c = COL[m.robots[s]["alliance"]]
    first = max(m.f0, frame - TRAIL)
    ta = m.trail_arrays(s)                        # the same points and flags as track(), unseen(), in_view() give
    if ta is None:                                # (experiment 77: read from lists made once, not per frame)
        return
    pts_all, gone, last, view = ta
    f0 = m.f0
    if m.coast is not None:                       # not through not-seen frames: none while not seen, and after it
        if 0 <= frame - f0 < len(gone) and gone[frame - f0]:     # starts fresh where the robot was last not seen
            return
        j = min(frame - 1 - f0, len(gone) - 1)    # the latest not-seen frame from first to frame - 1, if any
        back = last[j] + f0 if j >= 0 and last[j] >= 0 else None
        if back is not None and back >= first:
            first = back + 1
    n = len(pts_all)
    pts = [(k, pts_all[k - f0]) for k in range(max(first, f0), min(frame, f0 + n - 1) + 1) if pts_all[k - f0]]
    nv = len(view)
    for (ka, a), (kb, b) in zip(pts, pts[1:]):
        if m.pos and ((0 <= ka - f0 < nv and view[ka - f0]) or (0 <= kb - f0 < nv and view[kb - f0])):
            continue                              # no segment to or from an alliance-camera point
        d.line((*a, *b), fill=c + (int(40 + 170 * (kb - (frame - TRAIL)) / TRAIL),), width=3)


def draw_launch_lines(d, m: Match, frame: int, F: dict, launches: bool) -> None:
    """Each detected launch as a line growing over its frames and fading after (only with launches on)."""
    if not launches:
        return
    # only launches begun by this frame and not yet faded can be drawn or be a robot's newest: those from the first
    # whose running largest end_frame + FADE reaches this frame (launches are in launch-frame order) up to the last
    # begun; the loops below are the same as over all launches (experiment 77)
    hi = bisect.bisect_right(m.launch_f0, frame)
    lo = bisect.bisect_left(m.launch_reach, frame, 0, hi)
    newest = {}
    for L in m.launches[lo:hi]:
        if L["slot"] and frame <= L["end_frame"] and not m.unseen(L["slot"], L["launch_frame"]):
            newest[L["slot"]] = L["launch_frame"]
    for L in m.launches[lo:hi]:
        f0, f1 = L["launch_frame"], L["end_frame"]
        if frame > f1 + FADE or None in (L["u0"], L["v0"], L["u1"], L["v1"]):
            continue
        p = min(1.0, (frame - f0 + 1) / max(1, f1 - f0))
        a = 255 if frame <= f1 else int(255 * (1 - (frame - f1) / FADE))
        owner = L["slot"] if L["slot"] in m.robots else None
        if owner and m.unseen(owner, f0):          # its robot not seen at the launch: drawn as given to no robot
            owner = None
        c = KCOL[KIND.get(L["target"], "unknown")] + (a if owner else a * 3 // 4,)
        p0, p1 = (L["u0"], L["v0"]), (L["u0"] + (L["u1"] - L["u0"]) * p, L["v0"] + (L["v1"] - L["v0"]) * p)
        d.line((*p0, *p1), fill=(0, 0, 0, a // 2), width=6 if owner else 4)
        (d.line((*p0, *p1), fill=c, width=3) if owner else dashed_line(d, p0, p1, c, 2))
        r = 6 if owner else 4
        d.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=c, outline=(0, 0, 0, a))
        if owner and frame <= f1 and newest.get(owner) == f0 and not newest.pop(owner) is None:
            lab, st = m.label(owner, frame)
            name_chip(d, (p0[0], p0[1] - 8), lab, F["tiny"], COL[m.robots[owner]["alliance"]], st, alpha=220,
                      pad=(4, 2), anchor="mb")


def label_tail(d, x: float, by: float, kind, view, F: dict) -> None:
    """The chips after a robot's label: SCORING / PASSING / SENDING FUEL while it launches, then "alliance cam" while it
    is seen only in an alliance camera."""
    if kind:
        chip(d, (x, by), KWORD[kind], F["small"], KCOL[kind] + (245,), ink=(0, 0, 0), pad=(6, 5))
        x += d.textlength(KWORD[kind], font=F["small"]) + 14
    if view:
        chip(d, (x, by), CAM_WORD, F["small"], CAM + (245,), ink=(255, 255, 255), pad=(6, 5))


def draw(img: Image.Image, m: Match, frame: int, F: dict, launches: bool = False, table: bool = False) -> None:
    d = Draw(img)
    # ---- trails, then launches, then boxes and labels on top
    for s in m.robots:
        draw_trail(d, m, s, frame)
    draw_launch_lines(d, m, frame, F, launches)
    # the top-left box's size (drawn at the end)
    lost = [m.label(s, frame)[0] for s in m.robots if m.track(s, frame) is None] if m.f0 <= frame < m.f0 + len(
        m.fr["tracks"][next(iter(m.robots))]["u"]) else []
    gone = [f"{m.label(s, frame)[0]} {m.coasting(s, frame) / m.fps:.0f} s" for s in m.robots
            if m.track(s, frame) is not None and m.unseen(s, frame)]
    oy = m.key_top                              # 0, or under the field picture where the score bar is at the top
    dy = 17 if m.coast is not None else 0       # a line for the not-seen rule under the box key
    y_cam = oy + 64 + dy if m.vbox else None         # and one for the alliance cameras' boxes, if the export has them
    dy += 17 if m.vbox else 0
    y_lost = oy + (82 if launches else 65) + dy
    y_key, y_lost = (y_lost, y_lost + 22) if m.names else (None, y_lost)     # the key to the name labels, if graded
    lines = (["no position: " + ", ".join(lost)] if lost else []) + (["not seen: " + ", ".join(gone)] if gone else [])
    key_box = (6, oy + 6, 388, y_lost + (21 * len(lines) if lines else 1))
    # with alliance-camera boxes (a taller key box) no label is put on the key box; else as before
    placed, later = ([key_box] if m.vbox else []), []
    order = sorted(((m.track(s, frame), s) for s in m.robots), key=lambda q: (q[0] is None, q[0]["v"] if q[0] else 0))
    for t, s in order:
        r = m.robots[s]
        if not t or m.unseen(s, frame):           # no position, or in a gap longer than a second: nothing drawn
            continue
        c = COL[r["alliance"]]
        if None in t["box"]:                      # raw boxes: none while the position is carried over a gap, so a stand-in
            t["box"], t["seen"] = [t["u"] - 34, t["v"] - 40, t["u"] + 34, t["v"] + 12], False
        x0, y0, x1, y1 = t["box"]
        kind = m.act[s][frame] if launches and 0 <= frame < m.n else None
        if kind:                                  # a second frame round the box while it launches
            d.rectangle((x0 - 7, y0 - 7, x1 + 7, y1 + 7), outline=(0, 0, 0, 200), width=7)
            d.rectangle((x0 - 6, y0 - 6, x1 + 6, y1 + 6), outline=KCOL[kind] + (255,), width=4)
        if t["seen"]:
            d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), outline=(0, 0, 0, 150), width=5)
            d.rectangle((x0, y0, x1, y1), outline=c + (255,), width=3)
        else:
            dashed_box(d, (x0, y0, x1, y1), c + (230,), 3)
        view = t.get("view")                      # seen only in an alliance camera: no dot on the field picture
        if not view:
            d.ellipse((t["u"] - 5, t["v"] - 5, t["u"] + 5, t["v"] + 5), fill=c + (255,), outline=(255, 255, 255, 255),
                      width=2)
        sp = "" if t["sp"] is None else f"{t['sp'] * FT:.0f} ft/s"
        lab, st = m.label(s, frame)
        text = f"{lab}  {sp}".strip()
        lw = d.textlength(text, font=F["label"]) + 12
        tw = lw + (d.textlength(KWORD[kind], font=F["small"]) + 14 if kind else 0)
        tw += d.textlength(CAM_WORD, font=F["small"]) + 14 if view else 0
        cx = (x0 + x1) / 2
        up = 11 if kind else 5
        if m.vbox:                                # with alliance cameras (a taller key box): the spots of place_label,
            lx, by, moved, _ = place_label(placed, (x0, y0, x1, y1), tw, up)    # which also tries them sideways
            above = by <= y0
            tie = (lx + lw / 2, by if above else by - 26, cx, y0 if above else y1) if moved else None
        else:
            spots = [y0 - up, y1 + up + 29] + [y0 - 5 - 30 * k for k in range(1, 5)]  # above, below, then further up
            lx = min(max(2, cx - tw / 2), W - tw - 2)
            for k, by in enumerate(spots):        # a label that would sit on another goes to the next free spot
                box = (lx, by - 28, lx + tw, by)
                if by - 28 >= 2 and not any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3]
                                            for q in placed):
                    break
            tie = (cx, by, cx, y0) if k > 1 else None  # moved away from its box: tie it back with a line
            placed.append(box)
        if m.names:                               # graded names: every label after every box (below), so no box or
            later.append((tie, c, lx, by, text, st, kind, lw, view))   # frame covers a dark probable or unknown label
        else:                                     # as before: each label straight after its own box
            if tie:
                d.line(tie, fill=c + (255,), width=2)
            name_chip(d, (lx, by), text, F["label"], c, st)
            label_tail(d, lx + lw + 2, by, kind, view, F)
    for tie, c, *_ in later:
        if tie:
            d.line(tie, fill=c + (255,), width=2)
    for tie, c, lx, by, text, st, kind, lw, view in later:
        name_chip(d, (lx, by), text, F["label"], c, st)
        label_tail(d, lx + lw + 2, by, kind, view, F)
    # ---- the table under the field view: [alliance][robot][robot][robot] for red, then for blue
    for side, (al, x_lo, x_hi) in enumerate((("red", 0, 956), ("blue", 964, W)) if table else ()):
        slots = [s for s in m.robots if m.robots[s]["alliance"] == al]
        cw = (x_hi - x_lo) / (len(slots) + 1)
        c = COL[al]
        for k, key in enumerate([al] + slots):
            x = x_lo + k * cw
            d.rectangle((x + 2, STRIP_Y, x + cw - 2, STRIP_Y + STRIP_H), fill=(12, 14, 18, 205), outline=c + (255,), width=2)
            if key == al:
                v = at(m.fr["alliance_fuel"].get(al), frame)
                d.text((x + 12, STRIP_Y + 6), al.upper(), font=F["team"], fill=c + (255,))
                if v:
                    d.text((x + cw - 12, STRIP_Y + 6), f"{v[0]}", font=F["team"], fill=(255, 255, 255, 255), anchor="ra")
                    d.text((x + 12, STRIP_Y + 46), f"robots {v[1]} · human {v[2]}", font=F["cell"], fill=(215, 220, 228, 255))
                    d.text((x + 12, STRIP_Y + 66), f"unassigned {v[3]} · bar count", font=F["fine"],
                           fill=(160, 168, 180, 255))
                continue
            r, v = m.robots[key], at(m.fr["fuel"].get(key), frame)
            lab, st = m.label(key, frame)         # as the renderer's side panel: probable grey, unknown the slot
            d.text((x + 12, STRIP_Y + 6), lab, font=F["team"],
                   fill=(255, 255, 255, 255) if st is None or st == "C" else (185, 185, 185, 255) if st == "P"
                   else (150, 150, 150, 255))
            g = m.grade.get(key)
            if g and g != "-":
                d.text((x + cw - 12, STRIP_Y + 12), f"grade {g}", font=F["cell"], fill=(160, 168, 180, 255), anchor="ra")
            if st in ("P", "U"):
                d.text((x + cw - 12, STRIP_Y + 31), "name probable" if st == "P" else "name unknown", font=F["fine"],
                       fill=(160, 168, 180, 255), anchor="ra")
            n_l = sum(1 for f in m.hub_launches[key] if f <= frame)
            if v:
                d.text((x + 12, STRIP_Y + 46), f"≈ {v[0]} fuel  ({v[1]}–{v[2]})", font=F["cell"], fill=(255, 221, 0, 255))
            if m.unseen(key, frame):              # in place of the launches line while the robot is not seen
                d.text((x + 12, STRIP_Y + 66), f"not seen {m.coasting(key, frame) / m.fps:.0f} s", font=F["fine"],
                       fill=(255, 221, 0, 255))
            elif m.in_view(key, frame):           # seen, but only in an alliance camera (the line shortened to fit)
                d.text((x + 12, STRIP_Y + 66), f"{n_l} balls at the hub", font=F["fine"], fill=(160, 168, 180, 255))
                d.text((x + cw - 12, STRIP_Y + 66), CAM_WORD, font=F["fine"], fill=CAM + (255,), anchor="ra")
            else:
                d.text((x + 12, STRIP_Y + 66), f"{n_l} balls at the hub seen", font=F["fine"], fill=(160, 168, 180, 255))
    # ---- what this is, top left
    t = (frame - m.ev.get("match_start", 0)) / m.fps
    d.rectangle(key_box, fill=(12, 14, 18, 190))
    for k, line in enumerate(lines):
        d.text((14, y_lost + 21 * k), line, font=F["fine"], fill=(255, 221, 0, 255))
    if y_key is not None:
        name_key(d, 14, y_key, F)
    if m.coast is not None:
        d.text((14, oy + 64), "no box during a gap longer than 1 s (\"not seen\")", font=F["fine"], fill=(160, 168, 180, 255))
    if y_cam is not None:
        _, _, ex, _ = chip(d, (14, y_cam + 17), CAM_WORD, F["tiny"], CAM + (245,), pad=(3, 1))
        d.text((ex + 5, y_cam), "seen only in an alliance camera", font=F["fine"],
               fill=(160, 168, 180, 255))
    if launches:
        x = 14
        for word, col in (("scoring at hub", KCOL["hub"]), ("passing", KCOL["pass"]), ("target unknown", KCOL["unknown"])):
            d.rectangle((x, oy + 68 + dy, x + 10, oy + 78 + dy), fill=col + (255,))
            d.text((x + 15, oy + 65 + dy), word, font=F["fine"], fill=(215, 220, 228, 255))
            x += 15 + d.textlength(word, font=F["fine"]) + 14
    d.text((14, oy + 10), f"Vision Scout data · {m.id}", font=F["cell"], fill=(255, 255, 255, 255))
    d.text((14, oy + 30), m.when(frame), font=F["fine"],
           fill=(215, 220, 228, 255))
    d.text((14, oy + 47), "solid box seen · dashed estimated · dot tracked point", font=F["fine"], fill=(160, 168, 180, 255))


# ---------------------------------------------------------------------------------------------------------------------
# Comparison mode (--compare): one match exported twice from the same detections, camera fit and video, with the robots
# named two ways: --data is the bumper-number reader's export, --compare the visual (appearance) matcher's.
WARN = (255, 50, 205)            # a robot the two methods name differently
ONLY = (190, 196, 206)           # a robot only one side has a position for in this frame
MAXD = 0.75                      # metres: robots of the two exports further apart than this are not the same robot
JUDGED = dict(visual="visual right", bumper="bumper right", cannot_tell="could not tell")
JCOL = dict(visual=(120, 235, 140), bumper=(120, 235, 140), cannot_tell=(190, 196, 206))
TRUTH_WORD = dict(bumper="B right, V wrong", visual="V right, B wrong", neither="both wrong")   # with --truth-a/-b


def team_name(t) -> str:
    return "unnamed" if t in (None, "", 0, "0") else str(t)


class Compare:
    """The two exports of one match side by side. The exports share the detections but not the tracks: each side's
    tracker joins and splits tracks round its own names, so a slot holds different stretches of robot on each side and
    the boxes are not one-to-one by slot. As the experiment's own comparison (score56.py) does with tracks.csv, the
    robots are paired per frame within an alliance on field position (x, y in metres): the pairing with the least total
    distance, pairs further apart than MAXD dropped. Each robot in a frame is then
      same    both sides have it and give the same team
      diff    both have it and the teams differ (no team on one side counts as different, as in score56.py)
      b_only  the bumper export has a position here and the visual one has none within MAXD
      v_only  the other way round
      unknown both have it and an export that grades its names (id_state) has this robot's name unknown here: shown
              as unknown and not counted as named differently (never happens without the field).
    A robot not seen on a side (Match.unseen: in a gap longer than a second) has no position on that side here, so it
    is never paired: it is not drawn for that side, and the moment is not counted as named differently.
    Geometry (box, dot, trail, launch marks) is the bumper export's, except for v_only robots, which use the visual's.
    The disagreement stretches of the experiment's differences.csv for this match are numbered by start frame and
    tied to the robot in the bumper slot they name."""

    truth = None                         # (Truth of the --data side, Truth of the --compare side) with --truth-a/-b
    simulated = ""                       # with --simulated: the job's name, shown in a fixed caption
    # with --side-a / --side-b: ((letter, phrase) of the --data side, (letter, phrase) of the --compare side); None
    # draws the words of the bumper-against-visual comparison exactly as before
    sides = None
    legend = False                       # with --legend: the full panel under the field view in place of the slim strip

    @property
    def la(self) -> str:                 # the letters in the labels: B and V unless --side-a / --side-b name the sides
        return self.sides[0][0] if self.sides else "B"

    @property
    def lb(self) -> str:
        return self.sides[1][0] if self.sides else "V"

    @property
    def phrases(self) -> tuple:          # what the two sides are, in words
        return (self.sides[0][1], self.sides[1][1]) if self.sides else ("bumper-number reader", "visual matcher")

    def samples(self) -> tuple:
        """Two team numbers for the --legend panel's sample labels: this match's own teams (610 first if it plays),
        never a team that is not in the match; 1234 and 5678 on a simulated match (no real team's number)."""
        if self.simulated:
            return "1234", "5678"
        teams = []
        for r in list(self.b.robots.values()) + list(self.v.robots.values()):
            t = team_name(r["team"])
            if t != "unnamed" and t not in teams:
                teams.append(t)
        teams.sort(key=lambda t: t != "610")
        return (teams[0], teams[1]) if len(teams) > 1 else ("1234", "5678")

    def __init__(self, b: Match, v: Match, diffs: Path | None, match_id: str, fps: float):
        self.b, self.v, self.fps = b, v, fps
        lo, hi = min(b.f0, v.f0), max(b.f0 + self._len(b), v.f0 + self._len(v))
        self.lo, self.hi = lo, hi
        self.rows = {}                       # frame -> list of (kind, slot_b, slot_v)
        diff_n = np.zeros(max(1, hi - lo), int)
        only_n = np.zeros((2, max(1, hi - lo)), int)   # robots with a position on one side only (b_only, v_only)
        half_n = np.zeros((2, max(1, hi - lo)), int)   # paired robots named on one side, unknown on the other
        for f in range(lo, hi):
            out = []
            for al in ("red", "blue"):
                pb = self._pos(b, al, f)
                pv = self._pos(v, al, f)
                pairs = self._pair(pb, pv)
                used_b, used_v = {p[0] for p in pairs}, {p[1] for p in pairs}
                for sb, sv in pairs:
                    if "U" in (b.name(sb, f), v.name(sv, f)):      # name unknown on a side: shown so, not counted
                        if (b.name(sb, f) == "U") != (v.name(sv, f) == "U"):   # on one side only: [0] the --data
                            half_n[0 if v.name(sv, f) == "U" else 1, f - lo] += 1   # side named, [1] the other way
                        out.append(("unknown", sb, sv))
                        continue
                    tb, tv = b.robots[sb].get("team"), v.robots[sv].get("team")
                    same = team_name(tb) == team_name(tv) and team_name(tb) != "unnamed"
                    out.append(("same" if same else "diff", sb, sv))
                    diff_n[f - lo] += not same
                out += [("b_only", s, None) for s in pb if s not in used_b]
                out += [("v_only", None, s) for s in pv if s not in used_v]
                only_n[0, f - lo] += len(pb) - len(used_b)
                only_n[1, f - lo] += len(pv) - len(used_v)
            self.rows[f] = out
        for c0, c1 in sorted(set(b.cuts) | set(v.cuts)):     # a broadcast stall on either side is not match time: the
            i0, i1 = max(0, c0 - lo), max(0, min(hi, c1) - lo)   # marks are still drawn there, the totals leave it out
            diff_n[i0:i1] = 0; only_n[:, i0:i1] = 0; half_n[:, i0:i1] = 0
        self.diff_cum = np.cumsum(diff_n)
        self.only_cum = np.cumsum(only_n, axis=1)
        self.half_cum = np.cumsum(half_n, axis=1)
        self.listed = bool(diffs)            # a stretches table was given (its line is left out without one, sides named)
        self.stretches = []
        if diffs:
            with open(diffs, newline="") as fh:
                rows = [r for r in csv.DictReader(fh) if r["match"] == match_id]
            rows.sort(key=lambda r: (int(r["frame_start"]), r["slot"]))
            for k, r in enumerate(rows, 1):
                self.stretches.append(dict(k=k, slot=r["slot"], alliance=r["alliance"], f0=int(r["frame_start"]),
                                           f1=int(r["frame_end"]), seconds=float(r["seconds"]), bt=r["bumper_team"],
                                           vt=r["visual_team"], judged=r.get("judged_right") or "",
                                           certainty=r.get("certainty") or "", note=(r.get("note") or "").strip()))

    @staticmethod
    def _len(m: Match) -> int:
        return max((len(t["u"]) for t in m.fr["tracks"].values()), default=0)

    @staticmethod
    def _pos(m: Match, alliance: str, f: int) -> dict:
        out = {}
        for s, r in m.robots.items():
            t = m.fr["tracks"].get(s)
            i = f - m.f0
            if r["alliance"] != alliance or t is None or i < 0 or i >= len(t["u"]):
                continue
            if t["u"][i] is not None and t["x"][i] is not None and t["y"][i] is not None and not m.unseen(s, f):
                out[s] = (t["x"][i], t["y"][i])
        return out

    @staticmethod
    def _pair(pb: dict, pv: dict) -> list:
        """Least total distance pairing (three robots a side at most, so every assignment is tried), then pairs over
        MAXD dropped: the same as scipy's linear_sum_assignment followed by the distance gate in score56.py."""
        A, B = list(pb), list(pv)
        if not A or not B:
            return []
        d = np.array([[np.hypot(pb[a][0] - pv[c][0], pb[a][1] - pv[c][1]) for c in B] for a in A])
        best, best_cost = None, None
        if len(A) <= len(B):
            cands = [list(zip(range(len(A)), p)) for p in itertools.permutations(range(len(B)), len(A))]
        else:
            cands = [list(zip(p, range(len(B)))) for p in itertools.permutations(range(len(A)), len(B))]
        for c in cands:
            cost = sum(d[i, j] for i, j in c)
            if best_cost is None or cost < best_cost - 1e-12:
                best, best_cost = c, cost
        return [(A[i], B[j]) for i, j in best if d[i, j] <= MAXD]

    def active(self, frame: int) -> list:
        return [s for s in self.stretches if s["f0"] <= frame <= s["f1"]]

    def diff_seconds(self, frame: int) -> float:
        """Robot-seconds named differently from the start up to this frame."""
        i = min(max(frame - self.lo, -1), len(self.diff_cum) - 1)
        return 0.0 if i < 0 else float(self.diff_cum[i]) / self.fps

    def half_seconds(self, frame: int) -> tuple:
        """Robot-seconds from the start up to this frame of paired robots whose name is unknown on one side only:
        (named on the --data side and unknown on the --compare side, the other way round). Both unknown: not counted."""
        i = min(max(frame - self.lo, -1), self.half_cum.shape[1] - 1)
        return (0.0, 0.0) if i < 0 else (float(self.half_cum[0, i]) / self.fps, float(self.half_cum[1, i]) / self.fps)

    def only_seconds(self, frame: int) -> tuple:
        """Robot-seconds from the start up to this frame with a position on one side only: (the --data side's, the
        --compare side's), i.e. robots of kind b_only and v_only."""
        i = min(max(frame - self.lo, -1), self.only_cum.shape[1] - 1)
        return (0.0, 0.0) if i < 0 else (float(self.only_cum[0, i]) / self.fps, float(self.only_cum[1, i]) / self.fps)


RIGHT_C = (90, 220, 110)         # a name right by truth
WRONG_C = (235, 45, 45)          # a name wrong by truth


class Truth:
    """One side's names against truth, per frame and slot of that side's export (experiment 64's per-frame table:
    frame, track_id, team, right = yes / no / unnamed / empty when the track is on no truth robot, truth_team, x_m,
    y_m). Every row must agree with the export: the slot's team, and the field position to 0.005 m; else stop."""

    def __init__(self, path: Path, m: Match, fps: float, side: str):
        import gzip
        self.fps, self.mark = fps, {}
        n = max(m.n, m.f0 + Compare._len(m)) + 1
        wrong, on_robot = np.zeros(n), np.zeros(n)
        bad_team = bad_pos = 0
        with (gzip.open(path, "rt", newline="") if str(path).endswith(".gz") else open(path, newline="")) as fh:
            for r in csv.DictReader(fh):
                f, s = int(r["frame"]), r["track_id"]
                if s not in m.robots or team_name(r["team"]) != team_name(m.robots[s]["team"]):
                    bad_team += 1
                    continue
                t, i = m.fr["tracks"].get(s), f - m.f0
                x = t["x"][i] if t is not None and 0 <= i < len(t["x"]) else None
                if (x is None) != (r.get("x_m", "") == "") or (x is not None and (
                        abs(x - float(r["x_m"])) > 0.005 or abs(t["y"][i] - float(r["y_m"])) > 0.005)):
                    bad_pos += 1
                self.mark[(f, s)] = (r["right"], r.get("truth_team", ""))
                if 0 <= f < n:
                    wrong[f] += r["right"] == "no"
                    on_robot[f] += r["right"] in ("yes", "no", "unnamed")
        if bad_team or bad_pos:
            raise SystemExit(f"--truth-{side} {path}: {bad_team} rows name another team than the export's slot, "
                             f"{bad_pos} rows at another position: not this export's table")
        self.wrong_cum, self.on_cum = np.cumsum(wrong), np.cumsum(on_robot)

    def get(self, frame: int, slot: str):
        return self.mark.get((frame, slot), ("", ""))

    def wrong_s(self, frame: int) -> float:
        """Robot-seconds named wrong by truth from the start up to this frame."""
        i = min(frame, len(self.wrong_cum) - 1)
        return 0.0 if i < 0 else float(self.wrong_cum[i]) / self.fps


def truth_marks(C: Compare, kind: str, sb, sv, frame: int) -> list:
    """The truth chips of one robot: (text, fill, ink) each. One chip when both sides name it alike and agree on right
    or wrong, else one per side ("B ✓", "V ✗"); the true number added when neither side is right."""
    ta, tv = C.truth
    ma = ta.get(frame, sb) if sb else None
    mv = tv.get(frame, sv) if sv else None

    def one(prefix, mk):
        r = mk[0]
        if r == "yes":
            return prefix + "✓", RIGHT_C, (0, 0, 0)
        if r == "no":
            return prefix + "✗", WRONG_C, (255, 255, 255)
        return prefix + ("–" if r == "unnamed" else "?"), ONLY, (0, 0, 0)

    if kind == "b_only":
        out, ms = [one("", ma)], [ma]
    elif kind == "v_only":
        out, ms = [one("", mv)], [mv]
    elif kind == "same" and ma[0] == mv[0]:
        out, ms = [one("", ma)], [ma, mv]
    else:
        out, ms = [one(C.la + " ", ma), one(C.lb + " ", mv)], [ma, mv]
    if any(mk[0] == "no" for mk in ms) and not any(mk[0] == "yes" for mk in ms):
        tt = next((mk[1] for mk in ms if mk[1]), "")
        if tt:
            out.append((f"truth {tt}", (255, 255, 255), (0, 0, 0)))
    return out


def draw_marks(d, x: float, by: float, marks: list, f) -> float:
    """Truth chips left to right from x on the label's bottom line; returns the x after the last."""
    for text, fill, ink in marks:
        chip(d, (x, by), text, f, fill + (245,), ink=ink, pad=(6, 5))
        x += d.textlength(text, font=f) + 14
    return x


def marks_width(d, marks: list, f) -> float:
    return sum(d.textlength(t, font=f) + 14 for t, _, _ in marks)


def place_label(placed: list, box, tw: float, up: int, h: int = 28, floor: float = H - 2, ceiling: float = 2):
    """Where a label of width tw goes: the first spot free of other labels among above its box, below it, the same
    two moved sideways by half a label, then further up (straight, then sideways). If none is free, above. Returns
    the label's left x, its bottom y, whether it was moved away from its box, and (box middle x, top, bottom). A label
    is not put lower than floor (simulated mode: the top of the panel under the field view), nor higher than ceiling
    (simulated mode with the score bar on top: just under the bar)."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    above, below = y0 - up, y1 + up + h + 1
    side = tw / 2 + 8
    cands = [(0, above), (0, below), (side, above), (-side, above), (side, below), (-side, below)]
    for k in range(1, 5):
        cands += [(0, y0 - 5 - 30 * k), (side, y0 - 5 - 30 * k), (-side, y0 - 5 - 30 * k)]
    pick = None
    for dx, by in cands:
        lx = min(max(2, cx - tw / 2 + dx), W - tw - 2)
        q = (lx, by - h, lx + tw, by)
        if by - h >= ceiling and by <= floor and not any(q[0] < p[2] and p[0] < q[2] and q[1] < p[3] and p[1] < q[3]
                                                    for p in placed):
            pick = (lx, by, (dx, by) not in cands[:2])
            break
    if pick is None:
        lx = min(max(2, cx - tw / 2), W - tw - 2)
        pick = (lx, max(above, ceiling + h), False)
    placed.append((pick[0], pick[1] - h, pick[0] + tw, pick[1]))
    return pick[0], pick[1], pick[2], (cx, y0, y1)


def draw_compare(img: Image.Image, C: Compare, frame: int, F: dict, launches: bool = False) -> None:
    d = Draw(img)
    b, v = C.b, C.v
    rows = C.rows.get(frame, [])
    # ---- trails (the bumper export's; the visual export's for a robot only it has here), launches, then robots
    for s in b.robots:
        draw_trail(d, b, s, frame)
    for kind, sb, sv in rows:
        if kind == "v_only":
            draw_trail(d, v, sv, frame)
    draw_launch_lines(d, b, frame, F, launches)
    act = {s["slot"]: s["k"] for s in C.active(frame)}
    items = []
    for kind, sb, sv in rows:
        m, s = (v, sv) if kind == "v_only" else (b, sb)
        t = m.track(s, frame)
        if t:
            items.append((t, kind, sb, sv, m, s))
    items.sort(key=lambda q: q[0]["v"])
    placed, labels = [], []
    la, lb = C.la, C.lb                           # the sides' letters: B and V unless --side-a / --side-b
    if not C.legend:                              # no label on the strip at the bottom of the field picture
        placed.append(slim_strip_box(C))
    elif C.sides:                                 # --legend, sides named: no label on the panel (it would be drawn
        px0, py0, pw, ph = compare_panel_geom(C, frame)[:4]          # over); labels of robots seen only in an
        placed.append((px0, py0, px0 + pw, py0 + ph + 10))          # alliance camera go under it
    fv = b.meta.get("field_view") or [0, 0, W, 540]
    floor = int(fv[3]) + 6 - 3 if C.simulated else H - 2      # simulated mode: no label under the panel's top edge
    # simulated mode, a layout with the score bar above the field window (the 2026 Championship's): no label over the
    # bar, whose shift box reaches a few rows into the window
    ceiling = int(fv[1]) + 8 if C.simulated and str((b.meta.get("broadcast") or {}).get("bar", "")).endswith("_top") else 2
    # the full-weight robots first (their labels get the first free spots), the visual export's extra ones last
    items.sort(key=lambda q: q[1] == "v_only")
    for t, kind, sb, sv, m, s in items:
        c = COL[m.robots[s]["alliance"]]
        if None in t["box"]:
            t["box"], t["seen"] = [t["u"] - 34, t["v"] - 40, t["u"] + 34, t["v"] + 12], False
        x0, y0, x1, y1 = t["box"]
        if kind == "v_only":                      # light: a thin dashed box, a small dot and a small grey "V team"
            dashed_box(d, (x0, y0, x1, y1), c + (200,), 2, dash=7)
            if not t.get("view"):
                d.ellipse((t["u"] - 3, t["v"] - 3, t["u"] + 3, t["v"] + 3), fill=c + (255,))
            text = f"{lb} unknown" if v.name(sv, frame) == "U" else f"{lb} {team_name(v.robots[sv]['team'])}"
            tw = d.textlength(text, font=F["small"]) + 12
            marks = truth_marks(C, kind, sb, sv, frame) if C.truth else []
            marks = ([(CAM_WORD, CAM, (255, 255, 255))] if t.get("view") else []) + marks
            lx, by, moved, top = place_label(placed, (x0, y0, x1, y1), tw + marks_width(d, marks, F["small"]), 4, h=24, floor=floor, ceiling=ceiling)
            labels.append((kind, c, lx, by, moved, top, tw, text, ONLY + (225,), (0, 0, 0), None, None, marks, None))
            continue
        act_kind = m.act[s][frame] if launches and 0 <= frame < m.n else None
        if act_kind:
            d.rectangle((x0 - 7, y0 - 7, x1 + 7, y1 + 7), outline=(0, 0, 0, 200), width=7)
            d.rectangle((x0 - 6, y0 - 6, x1 + 6, y1 + 6), outline=KCOL[act_kind] + (255,), width=4)
        if kind == "diff":                        # a ring in the warning colour round a robot named two ways
            g = 13 if act_kind else 6
            d.rectangle((x0 - g - 1, y0 - g - 1, x1 + g + 1, y1 + g + 1), outline=(0, 0, 0, 200), width=6)
            d.rectangle((x0 - g, y0 - g, x1 + g, y1 + g), outline=WARN + (255,), width=4)
        if t["seen"]:
            d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), outline=(0, 0, 0, 150), width=5)
            d.rectangle((x0, y0, x1, y1), outline=c + (255,), width=3)
        else:
            dashed_box(d, (x0, y0, x1, y1), c + (230,), 3)
        if not t.get("view"):                     # seen only in an alliance camera: no dot on the field picture
            d.ellipse((t["u"] - 5, t["v"] - 5, t["u"] + 5, t["v"] + 5), fill=c + (255,), outline=(255, 255, 255, 255),
                      width=2)
        sp = "" if t["sp"] is None else f"{t['sp'] * FT:.0f} ft/s"
        tb = team_name(b.robots[sb]["team"]) if sb else None
        tv = team_name(v.robots[sv]["team"]) if sv else None
        k_st = act.get(sb) if sb else None
        st = None                                 # name state of the label (exports with id_state only)
        if kind == "diff":
            text = f"{la} {tb} | {lb} {tv}" + (f"  #{k_st}" if k_st else "") + (f"  {sp}" if sp else "")
            fill, ink = WARN + (240,), (0, 0, 0)
        elif kind == "unknown":                   # name unknown on one side or both: grey, not a difference
            nb = "unknown" if b.name(sb, frame) == "U" else tb
            nv = "unknown" if v.name(sv, frame) == "U" else tv
            text = ("unknown" if nb == nv == "unknown" else f"{la} {nb} | {lb} {nv}") + (f"  {sp}" if sp else "")
            fill, ink, st = None, None, "U"
        else:                                     # same, b_only: outlined while either side's name is only probable
            sts = [b.name(sb, frame)] + ([v.name(sv, frame)] if sv else [])
            st = "U" if "U" in sts else "P" if "P" in sts else "C" if "C" in sts else None
            text = f"{'unknown' if st == 'U' else tb}  {sp}".strip()
            fill, ink = c + (225,), (255, 255, 255)
        tag = f"{la} only" if kind == "b_only" else None
        lw = d.textlength(text, font=F["label"]) + 12
        tw = lw + (d.textlength(tag, font=F["small"]) + 14 if tag else 0)
        tw += d.textlength(KWORD[act_kind], font=F["small"]) + 14 if act_kind else 0
        marks = truth_marks(C, kind, sb, sv, frame) if C.truth else []
        marks = ([(CAM_WORD, CAM, (255, 255, 255))] if t.get("view") else []) + marks
        tw += marks_width(d, marks, F["small"])
        up = 18 if kind == "diff" and act_kind else 11 if (act_kind or kind == "diff") else 5
        lx, by, moved, top = place_label(placed, (x0, y0, x1, y1), tw, up, floor=floor, ceiling=ceiling)
        labels.append((kind, c, lx, by, moved, top, lw, text, fill, ink, tag, act_kind, marks, st))
    # ---- labels after every box, and the lines tying moved labels back after that, so no box or line covers a label
    for kind, c, lx, by, moved, top, lw, *_ in labels:
        if moved:
            lc = WARN if kind == "diff" else ONLY if kind == "v_only" else NAME_GREY if kind == "unknown" else c
            above = by <= top[1]
            d.line((lx + lw / 2, by if above else by - 26, top[0], top[1] if above else top[2]), fill=lc + (255,), width=2)
    for kind, c, lx, by, moved, top, lw, text, fill, ink, tag, act_kind, marks, st in labels:
        if kind == "v_only":
            chip(d, (lx, by), text, F["small"], fill, ink=ink, pad=(6, 3))
            draw_marks(d, lx + lw + 2, by, marks, F["small"])
            continue
        if kind == "diff":
            d.rounded_rectangle((lx - 2, by - 28 - 2, lx + lw + 2, by + 2), radius=6, fill=(0, 0, 0, 230))
        if st in ("P", "U"):
            name_chip(d, (lx, by), text, F["label"], c, st)
        else:
            chip(d, (lx, by), text, F["label"], fill, ink=ink)
        x = lx + lw + 2
        if tag:
            chip(d, (x, by), tag, F["small"], ONLY + (240,), ink=(0, 0, 0), pad=(6, 5))
            x += d.textlength(tag, font=F["small"]) + 14
        if act_kind:
            chip(d, (x, by), KWORD[act_kind], F["small"], KCOL[act_kind] + (245,), ink=(0, 0, 0), pad=(6, 5))
            x += d.textlength(KWORD[act_kind], font=F["small"]) + 14
        draw_marks(d, x, by, marks, F["small"])
    if C.legend:
        draw_compare_panel(d, C, frame, F)
    else:
        draw_slim_strip(d, C, frame, F)
    # simulated: a fixed caption top left, over the crowd: left of the Ontario title bar (x 398 on); in the 2026
    # Championship layout above its top bar's fuel counter (row 68 on) and left of its middle part (x 450 on)
    if C.simulated:
        d.rectangle((6, 6, 392, 62), fill=(12, 14, 18, 215))
        d.text((14, 9), f"SIMULATED MATCH · {C.simulated}", font=F["cell_b"], fill=(255, 221, 0, 255))
        d.text((14, 32), "rendered robots: a robot wearing number N", font=F["fine"], fill=(215, 220, 228, 255))
        d.text((14, 46), "is not the real team N", font=F["fine"], fill=(215, 220, 228, 255))


def fit_text(d, text: str, f, width: float) -> str:
    if d.textlength(text, font=f) <= width:
        return text
    while text and d.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return text.rstrip() + "…"


SLIM_H = 62          # the slim strip: two lines (bold 21, regular 20) in the lowest rows of the field picture


def slim_strip_box(C: Compare) -> tuple:
    """The slim strip's box, the whole width of the field picture (meta.field_view). Ontario layout (and any layout
    without the score bar on top): the picture's lowest SLIM_H rows, the near barrier and the audience, so nothing goes
    over the alliance-camera pictures under it (no robot box reached there in any frame of the 14 provincials matches).
    The Championship layout (meta.broadcast.bar ending "_top"): that field picture ends at the near field edge, where
    robots drive (a box reached into its lowest rows in 58 % of 2026dal_qm81's frames), so the strip goes just under it
    (the arch between the field and the pictures below), or inside its bottom if the frame has no room there."""
    fv = C.b.meta.get("field_view") or [0, 0, W, 540]
    x0, x1, y1 = int(fv[0]), int(fv[2]), int(fv[3])
    if str((C.b.meta.get("broadcast") or {}).get("bar", "")).endswith("_top") and y1 + SLIM_H <= H:
        return (x0, y1, x1, y1 + SLIM_H)
    return (x0, y1 - SLIM_H, x1, y1)


def draw_slim_strip(d, C: Compare, frame: int, F: dict) -> None:
    """The comparison's default panel: two lines on a dark translucent strip (slim_strip_box), no key, no sample labels.
    Line 1: the match and what the two sides are, and on the right frame, period and time. Line 2: the running
    robot-seconds (so far, whole match in brackets): named differently, each side's position only it has, and (where an
    export grades its names) named on one side, unknown on the other, each way; with --truth-a / --truth-b each side's
    wrong by truth. On its right, if room is left: the --differences stretches active now in short form, else the
    robots with no position on either side, cut to fit."""
    b, v = C.b, C.v
    x0, y0, x1, y1 = slim_strip_box(C)
    d.rectangle((x0, y0, x1, y1), fill=(12, 14, 18, 205))
    la, lb = C.la, C.lb
    pa, pb = C.phrases
    x, xr = x0 + 10, x1 - 10
    head = f"SIMULATED {C.simulated} (run as {b.id})" if C.simulated else b.id
    t = (frame - b.ev.get("match_start", 0)) / C.fps
    right = b.when(frame)
    rw = d.textlength(right, font=F["slim"])
    d.text((xr, y0 + 6), right, font=F["slim"], fill=(215, 220, 228, 255), anchor="ra")
    d.text((x, y0 + 4), fit_text(d, f"{head} · {la} = {pa} · {lb} = {pb}", F["slim_b"], xr - x - rw - 24),
           font=F["slim_b"], fill=(255, 255, 255, 255))
    (oa, ob), (ta_, tb_) = C.only_seconds(frame), C.only_seconds(C.hi)
    line = (f"so far (whole match), robot-s: named differently {C.diff_seconds(frame):.1f} ({C.diff_seconds(C.hi):.1f})"
            f" · {la} only {oa:.1f} ({ta_:.1f}) · {lb} only {ob:.1f} ({tb_:.1f})")
    if b.names or v.names:
        (ha, hb), (tha, thb) = C.half_seconds(frame), C.half_seconds(C.hi)
        line += f" · {la} named, {lb} unknown {ha:.1f} ({tha:.1f}) · {lb} named, {la} unknown {hb:.1f} ({thb:.1f})"
    if C.truth:
        ta, tv = C.truth
        line += (f" · wrong by truth {la} {ta.wrong_s(frame):.1f} ({ta.wrong_s(C.hi):.1f})"
                 f" · {lb} {tv.wrong_s(frame):.1f} ({tv.wrong_s(C.hi):.1f})")
    y = y0 + 32
    line = fit_text(d, line, F["slim"], xr - x)
    d.text((x, y), line, font=F["slim"], fill=(255, 255, 255, 255))
    room = xr - x - d.textlength(line, font=F["slim"]) - 30
    if room < 120:
        return
    act = C.active(frame)
    if act:                                       # the listed stretches active now, short
        parts = []
        for s in act:
            word = JUDGED.get(s["judged"])
            if C.sides and s["judged"] in ("bumper", "visual"):
                word = f"{la if s['judged'] == 'bumper' else lb} right"
            jt = ("by truth: " + (TRUTH_WORD.get(s["judged"], "") or "unknown")) if C.truth else \
                ("Claude check: " + (word or "not judged"))
            parts.append(f"#{s['k']} {la} {s['bt']} | {lb} {s['vt']}: {jt}")
        d.text((xr, y + 2), fit_text(d, " · ".join(parts), F["fine_slim"], room), font=F["fine_slim"],
               fill=WARN + (255,), anchor="ra")
        return
    sides = []                                    # each side's robots with no position now: (name, seconds unseen)
    for w, mm in ((la, b), (lb, v)):
        ls = [(mm.label(s, frame)[0], None) for s in mm.robots if mm.track(s, frame) is None] \
            if mm.f0 <= frame < mm.f0 + Compare._len(mm) else []
        ls += [(mm.label(s, frame)[0], mm.coasting(s, frame) / mm.fps) for s in mm.robots
               if mm.track(s, frame) is not None and mm.unseen(s, frame)]
        if ls:
            sides.append((w, ls))
    if not sides:
        return
    # whole entries only: with the time unseen if it all fits, else the names, else as many names as fit and "…"
    full = "no position · " + " · ".join(f"{w}: " + ", ".join(n + ("" if u is None else f" (not seen {u:.0f} s)")
                                                              for n, u in ls) for w, ls in sides)
    text = full if d.textlength(full, font=F["fine_slim"]) <= room else None
    if text is None:
        names = [f"{w}: {n}" if k == 0 else n for w, ls in sides for k, (n, _) in enumerate(ls)]
        for j in range(len(names), 0, -1):
            t2 = "no position · " + ", ".join(names[:j]).replace(", " + lb + ":", " · " + lb + ":") + \
                ("" if j == len(names) else " …")
            if d.textlength(t2, font=F["fine_slim"]) <= room:
                text = t2
                break
    if text:
        d.text((xr, y + 2), text, font=F["fine_slim"], fill=(255, 221, 0, 255), anchor="ra")


def compare_panel_geom(C: Compare, frame: int) -> tuple:
    """The comparison panel's left x, top y, width and inner height (its box is y0 to y0 + h + 10), the listed
    stretches active now and their rows of two, and whether the graded-names and alliance-camera lines are drawn."""
    b = C.b
    fv = b.meta.get("field_view") or [0, 0, W, 540]
    x0, y0, pw = 8, int(fv[3]) + 6, W - 16
    act = C.active(frame)
    rows = [act[i:i + 2] for i in range(0, len(act), 2)]
    graded = bool(b.names or C.v.names)          # an export grades its names: a line with the key to the name labels
    cams = bool(b.vbox or C.v.vbox)              # an export has alliance-camera boxes: a line saying what they are
    h = 26 + 26 + 24 + sum(44 if any(s["note"] for s in r) else 24 for r in rows) + (24 if C.truth else 0) + \
        (24 if graded else 0) + (24 if cams else 0) + (26 if C.sides else 0)    # sides named: a second legend line
    return x0, y0, pw, h, act, rows, graded, cams


def draw_compare_panel(d, C: Compare, frame: int, F: dict) -> None:
    """Just under the field view, across the frame: what this is, the legend, the running counts, and the listed
    stretches active now in two columns (--legend only; the default is draw_slim_strip). It covers only the top of the
    views below the field (roof at provincials, wall and crowd at the Championship), not the field. With --side-a / --side-b the words name the two
    sides as given, the legend takes two lines (the robot only the --compare side has gets its own entry), the counts
    add each side's robot-seconds with a position only it has, and the stretches' parts are left out without a table."""
    b = C.b
    x0, y0, pw, h, act, rows, graded, cams = compare_panel_geom(C, frame)
    col_w = (pw - 20) / 2
    la, lb = C.la, C.lb
    named = C.sides is not None
    d.rounded_rectangle((x0, y0, x0 + pw, y0 + h + 10), radius=8, fill=(12, 14, 18, 205))
    x, y = x0 + 10, y0 + 6
    t = (frame - b.ev.get("match_start", 0)) / C.fps
    head = f"SIMULATED {C.simulated} (run as {b.id})" if C.simulated else b.id
    if named:
        (_, pa), (_, pb) = C.sides
        d.text((x, y), f"{head} · two trackers: {la} = {pa} against {lb} = {pb} · robots paired by field position",
               font=F["cell_b"], fill=(255, 255, 255, 255))
    else:
        d.text((x, y), f"{head} · names from the bumper-number reader (B) and the visual matcher (V)", font=F["cell_b"],
               fill=(255, 255, 255, 255))
    d.text((x0 + pw - 10, y + 2), b.when(frame),
           font=F["cell"], fill=(215, 220, 228, 255), anchor="ra")
    y += 26
    # legend: what each label means
    lx = x
    n1, n2 = C.samples()                         # this match's own teams; 1234, 5678 on a simulated match
    if named:
        legend = (((n1, COL["red"] + (225,), (255, 255, 255), "both trackers give it the same name", F["small"]),
                   (f"{la} {n1} | {lb} {n2}", WARN + (240,), (0, 0, 0), "magenta ring: the two trackers name this "
                    "robot differently", F["small"])),
                  ((f"{la} only", ONLY + (240,), (0, 0, 0), f"only {la} ({pa}) has a position for this robot here "
                    f"(no {lb} robot within 0.75 m)", F["small"]),
                   (f"{lb} {n2}", ONLY + (225,), (0, 0, 0), f"small grey label, thin dashed box: only {lb} ({pb}) has "
                    f"a position here", F["tiny"])))
    else:
        legend = (((n1, COL["red"] + (225,), (255, 255, 255), "both name it the same", F["small"]),
                   (f"B {n1} | V {n2}", WARN + (240,), (0, 0, 0), "named differently: B bumper reader, V visual matcher",
                    F["small"]),
                   ("B only", ONLY + (240,), (0, 0, 0), "only that side has a robot here (none of the other's within "
                    "0.75 m)", F["small"])),)
    for k, line in enumerate(legend):
        lx = x
        for sample, fill, ink, word, sf in line:
            _, _, ex, _ = chip(d, (lx, y + 22), sample, sf, fill, ink=ink, pad=(5, 2))
            d.text((ex + 6, y + 3), word, font=F["fine"], fill=(215, 220, 228, 255))
            lx = ex + 6 + d.textlength(word, font=F["fine"]) + 20
        if k == 0 and not C.truth and (C.listed or not named):
            d.text((x0 + pw - 10, y + 3), "Claude check: a Claude agent's judgement from 3 stills, not a person's",
                   font=F["fine"], fill=(160, 168, 180, 255), anchor="ra")
        y += 26
    free = None
    if graded:
        sides = " and ".join(w for w, mm in ((la, b), (lb, C.v)) if mm.names)
        ex = name_key(d, x, y + 2, F, n1)
        gt = f"(names graded on side {sides}) · \"unknown\": a side's name unknown here, not counted as named differently"
        d.text((ex + 6, y + 2), gt, font=F["fine"], fill=(160, 168, 180, 255))
        free = (y, ex + 6 + d.textlength(gt, font=F["fine"]))     # sides named: the "no position" list goes on the
        y += 24                                                    # right of the last key line
    if cams:
        sides = " and ".join(w for w, mm in ((la, b), (lb, C.v)) if mm.vbox)
        _, _, ex, _ = chip(d, (x, y + 22), CAM_WORD, F["small"], CAM + (240,), pad=(5, 2))
        ct = "seen only in an alliance camera: its box drawn in that camera's picture " \
             f"(side {sides}'s alliance cameras; such a frame counts as seen)"
        d.text((ex + 6, y + 3), ct, font=F["fine"], fill=(215, 220, 228, 255))
        free = (y, ex + 6 + d.textlength(ct, font=F["fine"]))
        y += 24
    tot = C.diff_seconds(C.hi)
    began = sum(1 for s in C.stretches if s["f0"] <= frame)
    listed = "" if (C.truth or named) and not C.stretches and not (named and C.listed) else \
        f" · listed stretches begun: {began} of {len(C.stretches)} · active now: {len(act) or 'none'}"
    if named:                                    # and each side's robot-seconds with a position only it has
        (oa, ob), (ta_, tb_) = C.only_seconds(frame), C.only_seconds(C.hi)
        (ha, hb), (tha, thb) = C.half_seconds(frame), C.half_seconds(C.hi)
        line = (f"Robot-seconds so far (whole match): named differently {C.diff_seconds(frame):.1f} ({tot:.1f})"
                f" · {la} only {oa:.1f} ({ta_:.1f}) · {lb} only {ob:.1f} ({tb_:.1f})"
                f" · {la} named, {lb} unknown {ha:.1f} ({tha:.1f}) · {lb} named, {la} unknown {hb:.1f} ({thb:.1f})" + listed)
    else:
        line = f"Named differently so far: {C.diff_seconds(frame):.1f} of {tot:.1f} robot-seconds" + listed
    d.text((x, y), line, font=F["cell"], fill=(255, 255, 255, 255))
    lost = [b.label(s, frame)[0] for s in b.robots if b.track(s, frame) is None] \
        if b.f0 <= frame < b.f0 + Compare._len(b) else []
    lost += [f"{b.label(s, frame)[0]} (not seen {b.coasting(s, frame) / b.fps:.0f} s)" for s in b.robots
             if b.track(s, frame) is not None and b.unseen(s, frame)]
    if named:                                    # both sides' robots with no position, fitted into the room the counts leave
        v = C.v
        lost_v = [v.label(s, frame)[0] for s in v.robots if v.track(s, frame) is None] \
            if v.f0 <= frame < v.f0 + Compare._len(v) else []
        lost_v += [f"{v.label(s, frame)[0]} (not seen {v.coasting(s, frame) / v.fps:.0f} s)" for s in v.robots
                   if v.track(s, frame) is not None and v.unseen(s, frame)]
        parts = [f"{w}: " + ", ".join(ls) for w, ls in ((la, lost), (lb, lost_v)) if ls]
        if free is None:                         # no key line: on the counts line
            free = (y - 1, x + d.textlength(line, font=F["cell"]))
        if parts:
            room = x0 + pw - 10 - free[1] - 24
            d.text((x0 + pw - 10, free[0] + 3), fit_text(d, "no position · " + " · ".join(parts), F["fine"], room),
                   font=F["fine"], fill=(255, 221, 0, 255), anchor="ra")
    elif lost:
        d.text((x0 + pw - 10, y + 2), "no position (bumper export): " + ", ".join(lost), font=F["fine"],
               fill=(255, 221, 0, 255), anchor="ra")
    y += 24
    if C.truth:                                   # each side's robot-seconds wrong by truth so far, and the marks' key
        ta, tv = C.truth
        lx = x
        for txt, col in (("Wrong by truth so far:", (255, 255, 255)),
                         (f"{la} {ta.wrong_s(frame):.1f} s", WRONG_C if ta.wrong_s(frame) > 0 else RIGHT_C),
                         ("·", (160, 168, 180)),
                         (f"{lb} {tv.wrong_s(frame):.1f} s", WRONG_C if tv.wrong_s(frame) > 0 else RIGHT_C),
                         (f"robot-seconds (whole match: {la} {ta.wrong_s(C.hi):.1f} s · {lb} {tv.wrong_s(C.hi):.1f} s)",
                          (160, 168, 180))):
            bold = txt.startswith((la + " ", lb + " "))
            d.text((lx, y), txt, font=F["cell_b"] if bold else F["cell"], fill=col + (255,))
            lx += d.textlength(txt, font=F["cell_b"] if bold else F["cell"]) + 8
        key = [("✓", RIGHT_C, (0, 0, 0), "right by truth"), ("✗", WRONG_C, (255, 255, 255), "wrong by truth"),
               ("?", ONLY, (0, 0, 0), "track on no truth robot")]
        kx = x0 + pw - 10 - sum(d.textlength(s, font=F["small"]) + 10 + 6 + d.textlength(w, font=F["fine"]) + 16
                                for s, _, _, w in key)
        for s, fill, ink, w in key:
            _, _, ex, _ = chip(d, (kx, y + 21), s, F["small"], fill + (245,), ink=ink, pad=(5, 2))
            d.text((ex + 6, y + 3), w, font=F["fine"], fill=(215, 220, 228, 255))
            kx = ex + 6 + d.textlength(w, font=F["fine"]) + 16
        y += 24
    for r in rows:
        for j, s in enumerate(r):
            cx = x + j * (col_w + 10)
            head = f"#{s['k']} {s['alliance']} {s['slot']}: {la} {s['bt']} | {lb} {s['vt']} · {s['seconds']:.1f} s"
            d.text((cx, y), head, font=F["cell_b"], fill=WARN + (255,))
            jx = cx + d.textlength(head, font=F["cell_b"]) + 12
            word = JUDGED.get(s["judged"])
            if named and s["judged"] in ("bumper", "visual"):     # sides named: the side's letter, not the method
                word = f"{la if s['judged'] == 'bumper' else lb} right"
            if C.truth:                               # simulated: the stretch's outcome by truth, not a judgement
                word = TRUTH_WORD.get(s["judged"], "")
                if named and s["judged"] in ("bumper", "visual"):
                    word = (f"{la} right, {lb} wrong" if s["judged"] == "bumper" else f"{lb} right, {la} wrong")
                jt = "by truth: " + (word or "unknown")
            else:
                jt = "Claude check: " + (word + (f" ({s['certainty']})" if s["certainty"] and s["judged"] != "cannot_tell"
                                             else "") if word else "not judged")
            chip(d, (jx, y + 21), jt, F["small"], JCOL.get(s["judged"], (190, 196, 206)) + (240,), ink=(0, 0, 0),
                 pad=(6, 2))
            if s["note"]:
                d.text((cx + 22, y + 22), fit_text(d, "Claude note: " + s["note"], F["fine"], col_w - 30),
                       font=F["fine"], fill=(200, 205, 214, 255))
        y += 44 if any(s["note"] for s in r) else 24


def fonts() -> dict:
    return dict(label=font(20), small=font(16), tiny=font(14), team=font(30), cell=font(17, False), fine=font(14, False),
                cell_b=font(17), key=font(13, False), slim_b=font(21), slim=font(20, False), fine_slim=font(18, False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="folder with the match's frames.json and meta.json")
    ap.add_argument("--video", required=True)
    ap.add_argument("--stills", default="", help="comma-separated frame numbers: write one picture each, no video")
    ap.add_argument("--out", default=".", help="folder for the stills")
    ap.add_argument("--out-video", default="")
    ap.add_argument("--launches", action="store_true", help="also mark robots while they shoot or pass, and draw the detected launches")
    ap.add_argument("--corrected", default="", help="folder with a corrected launches.csv (and shooting.csv) of the same run: "
                    "take each launch's target and the shooting marks from it instead of the export")
    ap.add_argument("--raw-boxes", action="store_true", help="draw each box exactly as exported, with no smoothing")
    ap.add_argument("--table", action="store_true", help="also draw the fuel table under the field view")
    ap.add_argument("--small", default="", help="also a 1280 x 720 copy at a bit rate that stays under 30 MB for a match")
    ap.add_argument("--compare", default="", help="comparison mode: folder with the visual matcher's export of the same "
                    "match (frames.json, meta.json); --data is then the bumper reader's export. One video, both names")
    ap.add_argument("--differences", default="", help="with --compare: the experiment's differences.csv; its stretches "
                    "for this match are listed while active, with the Claude agent's judgement")
    ap.add_argument("--match", default="", help="with --differences: the match id to take rows for (default: the export's id)")
    ap.add_argument("--truth-a", default="", help="with --compare, simulated matches: the --data side's per-frame table "
                    "against truth (experiment 64's <job>__A.csv.gz); marks each name right or wrong")
    ap.add_argument("--truth-b", default="", help="with --truth-a: the --compare side's table (for a two-fold variant, "
                    "the truth.csv.gz splice_folds.py wrote next to the spliced export)")
    ap.add_argument("--simulated", default="", help="with --compare: the simulated job's name; a fixed caption says the "
                    "match is simulated")
    ap.add_argument("--side-a", default="", help="with --compare: \"<letter>,<phrase>\" naming the --data side (e.g. "
                    "\"A,with alliance cameras\"): the letter in the labels (\"A 610 | F 1114\", \"A only\"), the phrase in "
                    "the panel's first line; the panel also counts each side's robot-seconds with a position only it "
                    "has. Neither given: the bumper (B) and visual (V) words, as before")
    ap.add_argument("--side-b", default="", help="with --compare: \"<letter>,<phrase>\" naming the --compare side (e.g. "
                    "\"F,field view only\")")
    ap.add_argument("--legend", action="store_true", help="with --compare: the full panel under the field view (key to "
                    "the labels with sample labels from this match's teams, counts, stretches), as before 20 December "
                    "evening, in place of the two-line strip at the bottom of the field picture")
    ap.add_argument("--draw-unseen", action="store_true", help="draw a robot at its estimated spot however long it has "
                    "gone unseen (as before 19 December), instead of leaving it out of gaps longer than a second")
    ap.add_argument("--no-certainty", action="store_true", help="draw every name as before even where the export grades "
                    "how sure it is (tracks[slot].id_state)")
    ap.add_argument("--no-views", action="store_true", help="ignore the alliance cameras' fields (tracks[slot]."
                    "pos_state, pos_view, pos_vbox): the not-seen rule over status and no alliance-camera boxes, as "
                    "before 20 December")
    ap.add_argument("--frame-step", type=int, default=0, help="the pipeline read every k-th frame of the video (0: as the "
                    "pipeline decides, 1 up to 45 fps, else round(fps / 30), so 2 for the Championship's 60 fps videos)")
    ap.add_argument("--encoder", default="auto", choices=ENCODERS, help="video encoder (default auto: HEVC, Apple's "
                    "hardware hevc_videotoolbox on a Mac, else libx265; libx264 gives the file exactly as before experiment 77)")
    ap.add_argument("--quality", "--crf", type=int, default=None, help="CRF for libx265 / libx264, QP for VAAPI, -q:v "
                    "(1-100, higher is better) for VideoToolbox; default per encoder (ENC_QUALITY)")
    ap.add_argument("--preset", default="", help="libx265 / libx264 preset (default: libx265 ENC_X265_PRESET, libx264 "
                    "medium as before)")
    ap.add_argument("--threads", type=int, default=0, help="software encoder threads (0: the encoder decides, as before; "
                    "another number changes the file)")
    a = ap.parse_args()
    m, F = Match(Path(a.data), smooth=not a.raw_boxes, corrected=Path(a.corrected) if a.corrected else None,
                 certainty=not a.no_certainty, hide_unseen=not a.draw_unseen, views=not a.no_views), fonts()
    if m.corrected:
        print("corrected labels:", m.corrected, flush=True)
    if m.names:
        print(f"name certainty: drawn from the export's id_state (smoothed over runs under {NAME_SMOOTH_S} s)", flush=True)
    if m.pos:
        print(f"alliance cameras: pos_state for {len(m.pos)} slots, camera boxes for {len(m.vbox)}", flush=True)
    # the video's own frame rate, and which of its frames are the export's (the pipeline's video_frame_step)
    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                           "-of", "csv=p=0", a.video], capture_output=True, text=True).stdout.strip()
    try:
        native = Fraction(rate)
    except (ValueError, ZeroDivisionError):
        native = Fraction(m.fps).limit_denominator(1001)
    step = a.frame_step or (1 if float(native) <= 45.0 else max(1, round(float(native) / 30.0)))
    afps = native / step                                   # analysis frames per second of video
    C = None
    if a.compare:
        C = Compare(m, Match(Path(a.compare), smooth=not a.raw_boxes, certainty=not a.no_certainty,
                             hide_unseen=not a.draw_unseen, views=not a.no_views),
                    Path(a.differences) if a.differences else None,
                    a.match or m.id, float(afps))
        print(f"compare: frame step {step}, {len(C.stretches)} listed stretches, "
              f"{C.diff_seconds(C.hi):.1f} robot-s named differently", flush=True)
        if a.truth_a or a.truth_b:
            if not (a.truth_a and a.truth_b):
                raise SystemExit("--truth-a and --truth-b go together")
            C.truth = (Truth(Path(a.truth_a), C.b, float(afps), "a"), Truth(Path(a.truth_b), C.v, float(afps), "b"))
            print(f"truth: wrong by truth {C.truth[0].wrong_s(C.hi):.1f} robot-s (--data side), "
                  f"{C.truth[1].wrong_s(C.hi):.1f} robot-s (--compare side)", flush=True)
        C.simulated = a.simulated
        C.legend = a.legend
        if a.side_a or a.side_b:                           # the two sides named: their words instead of B and V
            def side(arg, default):
                letter, _, phrase = (arg or default).partition(",")
                if not letter.strip() or not phrase.strip():
                    raise SystemExit(f"--side-a / --side-b take \"<letter>,<phrase>\", not {arg!r}")
                return letter.strip(), phrase.strip()
            C.sides = (side(a.side_a, "B,bumper-number reader"), side(a.side_b, "V,visual matcher"))
            if C.sides[0][0] == C.sides[1][0]:
                raise SystemExit("--side-a and --side-b need different letters")
            (oa, ob), (ha, hb) = C.only_seconds(C.hi), C.half_seconds(C.hi)
            print(f"sides: {C.sides[0][0]} = {C.sides[0][1]} (--data), {C.sides[1][0]} = {C.sides[1][1]} (--compare); "
                  f"position on one side only: {oa:.1f} robot-s {C.sides[0][0]}, {ob:.1f} robot-s {C.sides[1][0]}; "
                  f"named on one side, unknown on the other: {ha:.1f} robot-s {C.sides[0][0]} named, {hb:.1f} robot-s "
                  f"{C.sides[1][0]} named", flush=True)
    elif a.truth_a or a.truth_b or a.simulated or a.side_a or a.side_b or a.legend:
        raise SystemExit("--truth-a, --truth-b, --simulated, --side-a, --side-b and --legend need --compare")
    paint = (lambda img, f: draw_compare(img, C, f, F, a.launches)) if C else \
        (lambda img, f: draw(img, m, f, F, a.launches, a.table))
    if a.stills:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        # the video's first frame need not be at time 0: seek to half a frame before frame f's own time, so the frame that
        # comes out is the one the pipeline (OpenCV, counting decoded frames) calls f
        t0 = float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=start_time",
                                   "-of", "csv=p=0", a.video], capture_output=True, text=True).stdout.strip() or 0)
        for f in [int(x) for x in a.stills.split(",")]:
            # the video's own rate when the export's differs (a simulated match whose export took its rate from the
            # pipeline's clock readings, 29.994 for 30); else the export's, as before
            rate = m.fps if abs(m.fps - float(native)) < 0.01 else float(native)
            ts = t0 + (f - 0.5) / rate if step == 1 else t0 + (f * step - 0.5) / float(native)
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{max(0.0, ts):.4f}", "-i", a.video, "-frames:v", "1",
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
            img = Image.frombuffer("RGB", (W, H), raw, "raw", "RGB", 0, 1).copy()
            paint(img, f)
            name = out / (f"sim_compare_{C.simulated}_{f:05d}.jpg" if C and C.simulated else
                          f"compare_{m.id}_{f:05d}.jpg" if C else f"overlay_{f:05d}.png")
            img.save(name, **(dict(quality=90) if C else {}))
            print("wrote", name)
        return
    fps = str(int(round(m.fps))) if step == 1 else f"{afps.numerator}/{afps.denominator}"
    # passthrough: one picture per decoded frame, as OpenCV counts them. Without it ffmpeg repeats the first frame when
    # the video starts after time 0, and every mark is then drawn one frame early. With a frame step only every k-th
    # decoded frame is passed on (frames 0, k, 2k, ... are the export's 0, 1, 2, ...), and the video is written at the
    # analysis rate
    # pictures as 4 bytes a pixel (rgb0: Pillow's own layout for RGB, so a frame is painted where it was read, with
    # no copy in or out) unless Pillow fails the start-up check, or --small is asked for (its scaling stays on rgb24)
    pix = "rgb0" if not a.small and rgb0_inplace_ok() else "rgb24"
    sel = [] if step == 1 else ["-vf", f"select=not(mod(n\\,{step}))"]
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", a.video] + sel + ["-fps_mode", "passthrough", "-f", "rawvideo",
                            "-pix_fmt", pix, "-"], stdout=subprocess.PIPE, bufsize=0)
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", pix, "-s", f"{W}x{H}", "-framerate", fps,
            "-i", "-", "-i", a.video, "-map", "0:v", "-map", "1:a?", "-shortest"]
    enc = resolve_encoder(a.encoder)
    pre, codec = encoder_args(enc, a.preset, a.quality, a.threads)
    print(f"encoder: {enc} " + " ".join(codec), flush=True)
    encs = [subprocess.Popen(base[:4] + pre + base[4:] + codec + ["-c:a", "copy", a.out_video], stdin=subprocess.PIPE)]
    if a.small:
        encs.append(subprocess.Popen(base + ["-vf", "scale=1280:720:flags=area", "-c:v", "libx264", "-b:v", "950k", "-maxrate",
                                             "1400k", "-bufsize", "2800k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k",
                                             a.small], stdin=subprocess.PIPE))
    n = run_frames(dec, encs, paint, pix)
    print(f"{n} frames -> {a.out_video}" + (f" and {a.small}" if a.small else ""))


# Encoders (experiment 77). The default, auto, is HEVC: Apple's hardware encoder on a Mac, libx265 elsewhere, tagged
# hvc1 (what Safari and QuickTime need for HEVC in mp4) with the index at the front of the file (+faststart) so a browser
# can start playing before the whole file has come. libx264 with no --quality / --preset / --threads is the command
# used before, so its file is byte-identical to the old one. The defaults aim at about the broadcast's own bit rate (the
# owner's target of 20 December 2026: YouTube-like quality, about 2.5-3.5 Mbit/s), fastest first, with every label
# still readable on the worst frames (judged by a Claude agent): libx265 superfast CRF 26 (75 MB for qualification
# 96, 2.8 Mbit/s; ultrafast smeared changing digits), hevc_videotoolbox -q:v 46 (94 MB, 3.5 Mbit/s with the sound).
# Measurements: docs/reviews/2026-12-19-video-overlay-performance.md, section "Encoders".
# hevc_vaapi is left out: on the home PC's GPU its files decode to broken pictures (SSIM 0.25 against the painted
# frames on qualification 96, at QP 18 to 24; ffmpeg's decoder reports CABAC errors).
ENCODERS = ("auto", "hevc_videotoolbox", "libx265", "libx264", "h264_videotoolbox", "h264_vaapi")
ENC_QUALITY = {"libx265": 26, "libx264": 21, "hevc_videotoolbox": 46, "h264_videotoolbox": 64, "h264_vaapi": 21}
ENC_X265_PRESET = "superfast"
VAAPI_DEVICE = "/dev/dri/renderD128"
_probed: dict = {}


def encoder_works(codec: str) -> bool:
    """Whether this ffmpeg can encode one small frame with codec (a hardware encoder may be listed but not usable)."""
    if codec not in _probed:
        try:
            _probed[codec] = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.04",
                                             "-frames:v", "1", "-c:v", codec, "-pix_fmt", "nv12", "-f", "null", "-"],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _probed[codec] = False
    return _probed[codec]


def resolve_encoder(name: str) -> str:
    """auto: hevc_videotoolbox on a Mac where it works, else libx265 (never a GPU encoder that needs the GPU lock)."""
    if name != "auto":
        return name
    return "hevc_videotoolbox" if sys.platform == "darwin" and encoder_works("hevc_videotoolbox") else "libx265"


def encoder_args(enc: str, preset: str = "", quality: int | None = None, threads: int = 0) -> tuple[list, list]:
    """(arguments before the input, codec arguments) for the 1080p video."""
    q = ENC_QUALITY[enc] if quality is None else quality
    if enc == "libx264":                        # exactly the old command unless something is asked for
        return [], ["-c:v", "libx264"] + (["-preset", preset] if preset else []) + ["-crf", str(q)] + \
            (["-threads", str(threads)] if threads else []) + ["-pix_fmt", "yuv420p"]
    hevc = ["-tag:v", "hvc1"]
    fast = ["-movflags", "+faststart"]
    if enc == "libx265":
        params = "log-level=error" + (f":pools={threads}" if threads else "")
        return [], ["-c:v", "libx265", "-preset", preset or ENC_X265_PRESET, "-crf", str(q), "-x265-params", params,
                    "-pix_fmt", "yuv420p"] + hevc + fast
    if enc in ("hevc_videotoolbox", "h264_videotoolbox"):
        return [], ["-c:v", enc, "-q:v", str(q), "-pix_fmt", "nv12" if enc.startswith("hevc") else "yuv420p"] + \
            (hevc if enc.startswith("hevc") else []) + fast
    if enc == "h264_vaapi":                     # the PC's GPU: only with the GPU lock held, by whoever runs it
        return ["-vaapi_device", VAAPI_DEVICE], ["-vf", "format=nv12,hwupload", "-c:v", enc, "-qp", str(q)] + fast
    raise SystemExit(f"unknown encoder {enc!r}; choose one of {', '.join(ENCODERS)}")


def rgb0_image(buf: bytearray) -> Image.Image:
    """A writable RGB picture whose pixels are buf itself (W x H x 4 bytes, rgb0: R, G, B and a byte not used)."""
    img = Image.frombuffer("RGB", (W, H), buf, "raw", "RGBX", 0, 1)
    img.readonly = 0
    img._mode = "RGB"
    return img


def rgb0_inplace_ok() -> bool:
    """Start-up check that painting a picture in place in an rgb0 buffer gives the same pixels as painting a copy of
    it, with each kind of mark the overlay draws (blended box, outline, line, ellipse, rounded box, text)."""
    try:
        rng = np.random.default_rng(77)
        rgb = rng.integers(0, 256, (H, W, 3), np.uint8)
        buf = bytearray(np.concatenate([rgb, np.full((H, W, 1), 255, np.uint8)], 2).tobytes())
        ref = Image.frombuffer("RGB", (W, H), rgb.tobytes(), "raw", "RGB", 0, 1).copy()
        f = fonts()
        for img in (ref, rgb0_image(buf)):
            d = Draw(img)
            d.rectangle((10, 10, 300, 120), fill=(12, 14, 18, 190))
            d.rectangle((40.5, 30.25, 260.75, 200.5), outline=(255, 70, 70, 255), width=3)
            d.line((5.5, 300.25, 900.75, 420.5), fill=(60, 160, 255, 130), width=3)
            d.ellipse((500.2, 500.7, 510.2, 510.7), fill=(60, 160, 255, 255), outline=(255, 255, 255, 255), width=2)
            d.rounded_rectangle((600.3, 600.6, 700.9, 630.1), radius=5, fill=(255, 70, 70, 225))
            d.rounded_rectangle((600.3, 700.6, 700.9, 730.1), radius=5, fill=NAME_DARK + (235,), outline=(255, 70, 70, 255),
                                width=2)
            d.text((800.4, 700.6), "610  12 ft/s", font=f["label"], fill=(255, 255, 255, 255))
            d.text((1900.0, 900.3), "grade A", font=f["cell"], fill=(160, 168, 180, 255), anchor="ra")
        got = np.frombuffer(bytes(buf), np.uint8).reshape(H, W, 4)[:, :, :3]
        return bool(np.array_equal(got, np.asarray(ref)))
    except Exception:
        return False


def run_frames(dec, encs, paint, pix: str, nbuf: int = 6) -> int:
    """Decode, paint and encode at the same time (experiment 77): a thread reads each decoded picture into one of nbuf
    buffers, the main thread paints it, a thread writes it to the encoders; buffers come back to the reader once
    written. Frames are painted and written in order, exactly as the one-thread loop did. Returns the frame count."""
    size = W * H * (4 if pix == "rgb0" else 3)
    free, full, done = queue.Queue(), queue.Queue(), queue.Queue()
    for _ in range(nbuf):
        b = bytearray(size)
        free.put((b, rgb0_image(b) if pix == "rgb0" else None))
    err = []

    def reader():
        try:
            while True:
                slot = free.get()
                if slot is None:
                    break
                mv, got = memoryview(slot[0]), 0
                while got < size:
                    k = dec.stdout.readinto(mv[got:])
                    if not k:
                        break
                    got += k
                if got < size:
                    break
                full.put(slot)
        except BaseException as e:                 # noqa: BLE001 (handed to the main thread)
            err.append(e)
        finally:
            full.put(None)

    def writer():
        while True:
            item = done.get()
            if item is None:
                break
            slot, data = item
            if not err:
                try:
                    for e in encs:
                        e.stdin.write(data)
                except BaseException as e:         # noqa: BLE001
                    err.append(e)
            if slot is not None:
                free.put(slot)

    tr, tw = threading.Thread(target=reader, daemon=True), threading.Thread(target=writer, daemon=True)
    tr.start()
    tw.start()
    n = 0
    try:
        while not err:
            slot = full.get()
            if slot is None:
                break
            if pix == "rgb0":
                paint(slot[1], n)
                done.put((slot, slot[0]))
            else:
                img = Image.frombuffer("RGB", (W, H), slot[0], "raw", "RGB", 0, 1).copy()
                free.put(slot)
                paint(img, n)
                done.put((None, img.tobytes()))
            n += 1
            if n % 500 == 0:
                print(n, "frames", flush=True)
    finally:
        done.put(None)
        tw.join()
        if err or tr.is_alive():
            dec.kill()
            free.put(None)
        tr.join()
        dec.wait()
        for e in encs:
            try:
                e.stdin.close()
            except BrokenPipeError:
                pass
            e.wait()
    if err:
        raise err[0]
    for e in encs:
        if e.returncode:
            raise SystemExit(f"ffmpeg (encoder) exited with code {e.returncode}")
    return n


if __name__ == "__main__":
    main()
