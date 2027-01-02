"""Export each match's pipeline outputs into compact JSON for the local dashboard (dashboard/).

    uv run python -m frc_vision_scout.dashboard_export                 # every match with outputs
    uv run python -m frc_vision_scout.dashboard_export --match qm27    # one match
    uv run python -m frc_vision_scout.dashboard_export --retries 12 --wait 10

Reads (data/out/<match>/, read-only): tracks.csv and overlay.csv (required); shooting.csv, launches.csv,
fuel_timeline.csv, fuel_alliance_timeline.csv, robot_fuel.csv, alliance_fuel.csv, robot_summary.csv,
scouting_summary.csv, shots_summary.csv, overlay_summary.json, match.json, identities.json,
fuel_report.json when present. The video is not decoded or copied; ffprobe (if installed) reads only its
container header for the frame rate, which is cross-checked against the `t` column of overlay.csv.

Writes data/dashboard/:
  field.json              field geometry (field_geometry.py) and colours (parsed from render.py / field.py
                          without importing them, so OpenCV/pandas are not loaded)
  index.json              matches found under data/dashboard/*/meta.json, and every team -> its matches
                          (offseason events are left out, here and in the export: config.event_excluded); when
                          library/index.json exists (dashboard_library.py), "library": {"file", "version"};
                          when replay3d/team_types.json exists (dashboard_replay3d.py: robot types for the match
                          page's 3D view), "team_types": {"file", "version"}
  <match>/meta.json       small: frame rate, events, teams, stats tables, per-robot heat grids and 10 Hz paths, and
                          "auto": per robot facts about its autonomous routine (10 Hz auto path, detected share and
                          estimated stretches, start lane, own-relative zones in order, shooting bursts, launches,
                          auto fuel from robot_fuel.csv); auto window = the overlay's 'auto' phase frames.
                          "made_with": {"detections", "tracks", "fuel", "export"} (version.py: the version of the results each was made with; a step from before 2 Jan 2027 is left out),
                          "fuel_method": {"range", "grade"} (only when the fuel files name their methods, i.e.
                          made since 2026-12-14: fuel.py RANGE_METHOD / GRADE_METHOD; matches made before have no
                          such key, and the page words their ranges and grades the old way)
                          A robot that may not have played (possible no-show, see doubt_slots) has
                          robots[s].doubtful, doubt_note and doubt_reason; its track and path stay, but its rows in
                          "tables" keep only slot/team/alliance(/period) plus "withheld", its Auto facts and its
                          per-frame fuel are left out, and alliance_fuel gets "robots_in_doubt"; robots[s].hidden: true
                          when someone saw that it stood on the field, hidden all match (no_show_checks.json "hidden")
                          "not_shown": {"rule", "periods", "shown_s"} where the broadcast showed nothing of a whole part of the match
                          (auto or a shift): the robots' numbers of it, and the sums that need it, are null (not_shown.py)
                          "human_throws_not_shown": {alliance: sentence} where no camera shows a human player's throws
                          "human_throws_partly_shown": {alliance: sentence} where the camera shows some of them and people got fuel for those
  <match>/frames.json     per-frame data indexed by video frame: positions, boxes, status, zone, shooting,
                          fuel estimates, score-bar values, launches

The Blue Alliance (tba.py): for every event named by a match's match.json "event_key", the event, its teams, all
its matches (score breakdowns, video ids), rankings and component OPRs are fetched (5 requests per event, cached in
data/tba/, revalidated after --tba-max-age hours; --tba-refresh / --tba-offline / --no-tba / --tba-key PATH) and
written to data/dashboard/tba/<event>.json; each match's meta.json gets "event_key", "tba_match_key" and "tba"
(official result and hub fuel per period beside the score bar's counts). The key stays in Python; without a key or
network the export still succeeds (cached TBA data if any, else none) and says so.

YouTube: meta.json "youtube" names the video the page plays (YouTube's embedded player): of the match's TBA videos,
the one whose YouTube title contains "Full Field" (title from YouTube's oEmbed endpoint, no key, cached in
data/youtube/oembed.json; --youtube-offline: cache only; --no-youtube: none). match.json "youtube_id" overrides it;
an id in match.json "source_video" (the analysed file's name) wins over the title rule. See youtube_section().

Match folders without tracks.csv or overlay.csv (the pipeline has not got that far) are skipped and listed.

Safe to re-run while the pipeline is rewriting its outputs: every CSV is read whole and accepted only when
its size/mtime did not change during the read, it ends with a newline, and every row has the header's
column count; otherwise the read is retried after --wait seconds. After all files of a match are read, they
are stat'ed again; if any changed the whole match is re-read. A match's files are written to a temporary
folder and swapped in with renames, so the dashboard never sees half an export; a match that cannot be read
consistently keeps its previous export. Downstream files older than their inputs (e.g. fuel_timeline.csv
older than tracks.csv) are exported but flagged in meta.json "warnings", which the dashboard shows.
Uses only the standard library plus field_geometry (numpy); peak memory ~150 MB.
"""
from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from . import field_geometry as G
from .seasons.y2026 import right_play
from . import tba as TBA
from . import timing as TM
from . import track_gaps as TG
from .config import OUT_DIR, PROJECT_ROOT, VIDEO_DIR, after_season, event_excluded, load_match_info, match_excluded, offseason_match
from .version import RESULTS
from .track_noshow import HIDDEN

DASH_DIR = Path(os.environ.get("FRC_DASH_DIR") or PROJECT_ROOT / "data" / "dashboard")  # FRC_DASH_DIR: opt-in staging
TBA_DASH_DIR = DASH_DIR / "tba"
SRC_DIR = Path(__file__).resolve().parent
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
# same order and names as render.ZONES (checked against render.py at export time)
ZONES = ("red_alliance_zone", "red_hub_bump_trench", "neutral_zone", "blue_hub_bump_trench",
         "blue_alliance_zone", "outside")
VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".mov")
OVERLAY_INT = ("timer_s", "red_score", "blue_score", "red_fuel", "red_fuel_target", "blue_fuel",
               "blue_fuel_target", "shift_num", "shift_total", "shift_timer_s")
OVERLAY_BOOL = ("red_arrow", "blue_arrow")
# file -> the files it is computed from (for the staleness warning)
DEPENDS = {
    "robot_summary.csv": ("tracks.csv",),
    "shooting.csv": ("tracks.csv", "overlay.csv"),
    "launches.csv": ("tracks.csv", "overlay.csv"),
    "fuel_timeline.csv": ("tracks.csv", "launches.csv", "shooting.csv", "overlay.csv"),
    "fuel_alliance_timeline.csv": ("tracks.csv", "launches.csv", "shooting.csv", "overlay.csv"),
    "robot_fuel.csv": ("tracks.csv", "launches.csv", "shooting.csv", "overlay.csv"),
    "scouting_summary.csv": ("tracks.csv", "launches.csv", "shooting.csv", "overlay.csv", "robot_summary.csv"),
}
CSV_OPTIONAL = ("shooting.csv", "launches.csv", "fuel_timeline.csv", "fuel_alliance_timeline.csv",
                "robot_fuel.csv", "alliance_fuel.csv", "robot_summary.csv", "scouting_summary.csv",
                "shots_summary.csv", TG.FILE)
JSON_OPTIONAL = ("overlay_summary.json", "match.json", "identities.json", "fuel_report.json", "identity.json", "bar_mended.json")
# read only when tracks.csv has the pos_state column (the tracker ran with FRC_VIEWS_TRACKER on): the view boxes used and
# the tracker's record of the view camera fits; without it the export is exactly as before
VIEWS_SOURCES = {"view_positions.csv": lambda p: read_csv_stable(p, ("frame", "slot", "view", "x0", "y0", "x1", "y1")),
                 "track_report.json": lambda p: read_json_stable(p)}
HEAT_CELL_M = 0.25
PATH_HZ = 10.0
STD_FPS = (Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30),
           Fraction(50), Fraction(60000, 1001), Fraction(60))


def made_with(od: Path) -> dict:
    """Step -> version of the results (version.py) it was made with; a step that recorded none is left out."""
    def doc(name):
        return json.loads((od / name).read_text()) if (od / name).exists() else {}

    by = {"detections": ((doc("status.json").get("stages") or {}).get("detect") or {}).get("version"),
          "tracks": doc("track_report.json").get("version"), "fuel": doc("fuel_report.json").get("version"), "export": RESULTS}
    return {k: v for k, v in by.items() if v}


class Unstable(Exception):
    """A source file looks half-written or changed while being read."""


# ============================================================================ reading
def _settle(path: Path, min_age_s: float = 2.0) -> None:
    """Wait (briefly) until the file has not been modified for min_age_s."""
    for _ in range(10):
        age = time.time() - path.stat().st_mtime
        if age >= min_age_s:
            return
        time.sleep(min_age_s - age + 0.1)


def read_bytes_stable(path: Path) -> tuple[bytes, tuple[int, int]]:
    _settle(path)
    s0 = path.stat()
    data = path.read_bytes()
    s1 = path.stat()
    if (s0.st_size, s0.st_mtime_ns) != (s1.st_size, s1.st_mtime_ns) or len(data) != s1.st_size:
        raise Unstable(f"{path.name} changed while being read")
    return data, (s1.st_size, s1.st_mtime_ns)


class Table:
    """A CSV held as a header and rows of strings; columns looked up by name."""

    def __init__(self, name: str, header: list[str], rows: list[list[str]]):
        self.name, self.header, self.rows = name, header, rows
        self.ix = {h: i for i, h in enumerate(header)}
        self.mark = ""      # of a file read: track_gaps.tracks_mark

    def has(self, *cols: str) -> bool:
        return all(c in self.ix for c in cols)

    def col(self, name: str) -> list[str]:
        i = self.ix[name]
        return [r[i] for r in self.rows]

    def records(self) -> list[dict]:
        return [{h: typed(v) for h, v in zip(self.header, r)} for r in self.rows]


def places_shown(tr: Table, hidden: Table | None) -> Table:
    """tracks.csv with the places of hidden_places.csv (track_gaps.py) in the frames no camera saw a robot; the same table without that file (load_sources leaves
    out one that belongs to other tracks)."""
    if hidden is None:
        return tr
    pos = tr.ix.get("pos_state")
    new = {(r[hidden.ix["frame"]], r[hidden.ix["slot"]]): r for r in hidden.rows}
    put, f, s, rows = [(tr.ix[c], hidden.ix[c]) for c in TG.COLUMNS], tr.ix["frame"], tr.ix["slot"], []
    for r in tr.rows:
        if (h := new.get((r[f], r[s]))) and TG.unseen(r[tr.ix["status"]].strip(), r[pos].strip() if pos is not None else "c"):
            r = list(r)
            for a, b in put:
                r[a] = h[b]
        rows.append(r)
    return Table(tr.name, tr.header, rows)


def read_csv_stable(path: Path, required: tuple[str, ...] = ()) -> tuple[Table, tuple[int, int]]:
    data, sig = read_bytes_stable(path)
    if not data.endswith(b"\n"):
        raise Unstable(f"{path.name} does not end with a newline (still being written?)")
    try:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8"))))
    except (UnicodeDecodeError, csv.Error) as e:
        raise Unstable(f"{path.name}: {e}") from e
    if not rows:
        raise Unstable(f"{path.name} is empty")
    header, body = rows[0], [r for r in rows[1:] if r]
    bad = sum(1 for r in body if len(r) != len(header))
    if bad:
        raise Unstable(f"{path.name}: {bad} rows with the wrong number of columns")
    missing = [c for c in required if c not in header]
    if missing:
        raise Unstable(f"{path.name}: missing columns {missing}")
    t = Table(path.name, header, body)
    t.mark = TG.tracks_mark(data)
    return t, sig


def read_json_stable(path: Path) -> tuple[object, tuple[int, int]]:
    data, sig = read_bytes_stable(path)
    try:
        return json.loads(data.decode("utf-8")), sig
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise Unstable(f"{path.name}: {e}") from e


def with_retries(fn, what: str, retries: int, wait: float):
    err = None
    for k in range(retries + 1):
        try:
            return fn()
        except (Unstable, FileNotFoundError, OSError) as e:
            if isinstance(e, FileNotFoundError) and k == retries:
                raise
            err = e
            if k < retries:
                print(f"  {what}: {e}; retrying in {wait:.0f} s ({k + 1}/{retries})", flush=True)
                time.sleep(wait)
    raise Unstable(f"{what}: {err}")


# ============================================================================ value helpers
def num(s: str) -> float | None:
    if s is None:
        return None
    s = s.strip()
    if s == "" or s.lower() in ("nan", "none", "null"):
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def typed(s: str):
    """CSV cell -> int / float / bool / None / str."""
    if s is None:
        return None
    t = s.strip()
    if t == "" or t.lower() in ("nan", "none", "null"):
        return None
    if t in ("True", "true"):
        return True
    if t in ("False", "false"):
        return False
    try:
        if t.lstrip("-").isdigit():
            return int(t)
        v = float(t)
        return v if math.isfinite(v) else None
    except ValueError:
        return t


def truthy(s: str) -> bool:
    return str(s).strip().lower() in ("true", "1", "1.0")


def rnd(v: float | None, nd: int):
    if v is None:
        return None
    r = round(v, nd)
    return int(r) if nd == 0 else r


def ival(s: str) -> int | None:
    v = num(s)
    return None if v is None else int(round(v))


def steps(values: list) -> list:
    """Per-frame values -> change points [[frame, value], ...] (frame 0 always present)."""
    out, prev = [], object()
    for f, v in enumerate(values):
        if v != prev:
            out.append([f, v])
            prev = v
    return out


def clean_json(o):
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): clean_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean_json(v) for v in o]
    return o


# ============================================================================ style (parsed, not imported)
def _module_assignments(path: Path) -> dict:
    """Top-level literal assignments of a module, read with ast (the module is not imported)."""
    out = {}
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return out
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for tgt in node.targets:
            try:
                if isinstance(tgt, ast.Name):
                    out[tgt.id] = ast.literal_eval(node.value)
                elif isinstance(tgt, ast.Tuple) and isinstance(node.value, ast.Tuple):
                    for n, v in zip(tgt.elts, node.value.elts):
                        if isinstance(n, ast.Name):
                            out[n.id] = ast.literal_eval(v)
            except (ValueError, TypeError, SyntaxError):
                pass
    return out


def _bgr_hex(bgr) -> str:
    b, g, r = bgr
    return f"#{int(r):02x}{int(g):02x}{int(b):02x}"


def style() -> dict:
    rnd_ = _module_assignments(SRC_DIR / "render.py")
    fld = _module_assignments(SRC_DIR / "field.py")
    shade = rnd_.get("SHADE") or {"R1": (40, 40, 225), "R2": (0, 145, 255), "R3": (175, 70, 255),
                                  "B1": (225, 105, 25), "B2": (215, 205, 0), "B3": (190, 60, 125)}
    zones = rnd_.get("ZONES")
    if zones and tuple(zones) != ZONES:
        print(f"  warning: render.ZONES {zones} differs from the exporter's zone list", flush=True)
    return {
        "slot_color": {s: _bgr_hex(v) for s, v in shade.items()},
        "slot_light_text": sorted(rnd_.get("LIGHT_SHADES", {"R2", "B2"})),
        "alliance_color": {k: _bgr_hex(v) for k, v in (rnd_.get("ALLIANCE_BGR") or
                                                       {"red": (40, 40, 225), "blue": (225, 105, 25)}).items()},
        "shoot_color": _bgr_hex(rnd_.get("SHOOT_BGR", (0, 225, 255))),
        "shoot_false_color": _bgr_hex(rnd_.get("SHOOT_FALSE_BGR", (150, 150, 150))),
        "shapes": rnd_.get("SHAPES", {"1": "circle", "2": "square", "3": "triangle"}),
        "trail_s": rnd_.get("TRAIL_S", 2.0),
        "zones": list(ZONES),
        "zone_label": rnd_.get("ZONE_LABEL", {}),
        "zone_short": rnd_.get("ZONE_SHORT", {}),
        "zone_color": rnd_.get("ZONE_COLOR", {}),
        "field_red": fld.get("RED", "#d62728"), "field_blue": fld.get("BLUE", "#1f5fd6"),
        "field_red_light": fld.get("RED_L", "#f6c9c9"), "field_blue_light": fld.get("BLUE_L", "#c9d8f6"),
    }


def field_json() -> dict:
    L, W = G.FIELD_LENGTH, G.FIELD_WIDTH
    els = []
    for name, e in G.elements().items():
        kind = next((k for k in ("hub", "bump", "trench", "tower", "depot") if k in name), "other")
        els.append({"name": name, "kind": kind, "alliance": e["alliance"],
                    "poly": [[round(float(x), 4), round(float(y), 4)] for x, y in e["poly"]]})
    uprights = {al: {k: [round(float(v[0]), 4), round(float(v[1]), 4)] for k, v in G.tower_uprights(al).items()}
                for al in ("red", "blue")}
    return {
        "length": L, "width": W, "center_x": G.CENTER_X,
        "zone_bounds": {k: [round(a, 4), round(b, 4)] for k, (a, b) in G.zone_bounds().items()},
        "elements": els, "tower_uprights": uprights,
        "hub": {"red": list(G.HUB_RED), "blue": list(G.HUB_BLUE)},
        "tower_y": {"red": G.TOWER_RED_Y, "blue": G.TOWER_BLUE_Y},
        "depot_y": {"red": G.DEPOT_RED_Y, "blue": G.DEPOT_BLUE_Y},
        "outpost": {"red": {"x": L, "y": G.OUTPOST_RED_Y}, "blue": {"x": 0.0, "y": G.OUTPOST_BLUE_Y},
                    "width": G.OUTPOST_OPEN_W},
        "orientation": "red end (x = length) on the left, far guardrail (y = 0) on top, as the camera sees it",
        "style": style(),
    }


# ============================================================================ frame rate
def ffprobe_fps(video: Path) -> Fraction | None:
    exe = shutil.which("ffprobe") or ("/opt/homebrew/bin/ffprobe" if Path("/opt/homebrew/bin/ffprobe").exists()
                                      else None)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=r_frame_rate", "-of", "default=nw=1:nk=1", str(video)],
                             capture_output=True, text=True, timeout=20).stdout.strip()
        fr = Fraction(out)
        return fr if fr > 0 else None
    except (OSError, ValueError, ZeroDivisionError, subprocess.SubprocessError):
        return None


def data_fps(frames: list[int], ts: list[float]) -> float | None:
    pairs = [(f, t) for f, t in zip(frames, ts) if t is not None]
    if len(pairs) < 2:
        return None
    (f0, t0), (f1, t1) = pairs[0], pairs[-1]
    return (f1 - f0) / (t1 - t0) if t1 > t0 else None


def choose_fps(video: Path | None, est: float | None, warnings: list[str], frame_step: int = 1) -> tuple[Fraction, str]:
    """Analysis frames per second of video time. frame_step (match.json video_frame_step): the pipeline read every
    frame_step-th frame of the file, so the data's rate is the file's rate / frame_step."""
    probe = ffprobe_fps(video) if video else None
    if probe and frame_step > 1:
        probe = probe / frame_step
    snapped = None
    if est:
        snapped = min(STD_FPS, key=lambda c: abs(float(c) - est))
        if abs(float(snapped) - est) / est > 2e-4:
            snapped = Fraction(est).limit_denominator(1001)
    if probe and snapped and abs(float(probe) - float(snapped)) / float(snapped) > 1e-3:
        warnings.append(f"video header frame rate {float(probe):.4f} differs from the data's {est:.4f}; "
                        "using the data's (it defines the frame index)")
        return snapped, "overlay.csv t column"
    if probe:
        how = "video header (ffprobe)" + (f" / video_frame_step {frame_step}" if frame_step > 1 else "")
        return probe, how + (", agrees with overlay.csv t" if snapped else "")
    if snapped:
        return snapped, "overlay.csv t column"
    warnings.append("frame rate unknown; assuming 30")
    return Fraction(30), "assumed"


# ============================================================================ discovery
def _rel_project(p: Path) -> str:
    """p relative to the project root; the absolute path when FRC_VIDEO_DIR points outside the project."""
    try:
        return str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def find_video(match_id: str) -> Path | None:
    for ext in VIDEO_EXTS:
        p = VIDEO_DIR / f"{match_id}{ext}"
        if p.exists():
            return p
    return None


def discover_matches() -> list[str]:
    if not OUT_DIR.exists():
        return []
    return sorted(d.name for d in OUT_DIR.iterdir()
                  if d.is_dir() and not d.name.startswith(".") and (d / "tracks.csv").exists()
                  and (d / "overlay.csv").exists())


def incomplete_matches() -> dict[str, str]:
    """Match folders the pipeline has started but that cannot be exported yet: {match: what is missing}. Every view
    needs tracks.csv (positions) and overlay.csv (clock, phases), so these are skipped and listed, never exported."""
    out = {}
    if not OUT_DIR.exists():
        return out
    for d in sorted(OUT_DIR.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        missing = [f for f in ("overlay.csv", "tracks.csv") if not (d / f).exists()]
        if missing:
            out[d.name] = ", ".join(missing)
    return out


# ============================================================================ YouTube (the page's video player)
# The page plays the match on YouTube's embedded player. TBA lists each match's videos (here two per match: the
# broadcast cut and the "Full Field" view, not marked which is which); the pipeline analysed the full-field view, so
# that is the one whose timing matches the data. Rule (per event, one uploader): the video whose YouTube title
# contains "Full Field" (oEmbed title lookup, no key; cached for good in data/youtube/oembed.json). Overrides, in
# order: match.json "youtube_id" (by hand), the id in match.json "source_video" (the analysed file's name, as
# yt-dlp writes it: "... [<id>].mp4"), which is what was analysed, so it wins over the title rule if they disagree.
YT_DIR = PROJECT_ROOT / "data" / "youtube"
YT_CACHE = YT_DIR / "oembed.json"
YT_OEMBED = "https://www.youtube.com/oembed"
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YT_IN_NAME_RE = re.compile(r"\[([A-Za-z0-9_-]{11})\]")
YT_FULL_FIELD_RE = re.compile(r"full[\s_-]*field", re.I)
YT_RETRY_ERROR_S = 24 * 3600     # a failed lookup (private / removed video) is retried after a day


def yt_key(key) -> tuple[str | None, float | None]:
    """TBA video key -> (11-character YouTube id, start seconds or None). TBA keys are normally the bare id but can
    carry a start time ("abc?t=90", "abc#t=1m30s", "abc&start=90")."""
    if not isinstance(key, str):
        return None, None
    vid = key[:11]
    if not YT_ID_RE.match(vid):
        return None, None
    start = None
    m = re.search(r"[?&#](?:t|start)=(?:(\d+)h)?(?:(\d+)m)?(\d+)?s?", key[11:])
    if m and any(m.groups()):
        h, mi, s = (int(g) if g else 0 for g in m.groups())
        start = float(h * 3600 + mi * 60 + s)
    return vid, start


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class YouTubeTitles:
    """Video titles via YouTube's oEmbed endpoint (no key). Only the video id goes out; results are cached in
    data/youtube/oembed.json ({id: {"title", "author", "fetched_at"} or {"error", "fetched_at"}})."""

    def __init__(self, offline: bool = False, cache: Path = YT_CACHE):
        self.offline, self.cache_path, self.log = offline, cache, []
        try:
            self.cache = json.loads(cache.read_text())
            if not isinstance(self.cache, dict):
                self.cache = {}
        except (OSError, json.JSONDecodeError):
            self.cache = {}
        self._opener = urllib.request.build_opener(_NoRedirect)
        self.requests = 0

    def lookup(self, vid: str) -> dict | None:
        """{"title", "author"} or None (unknown: offline, network error, private or removed video)."""
        c = self.cache.get(vid)
        if c and c.get("title"):
            return c
        if self.offline:
            return None
        if c and c.get("error") and (time.time() - c.get("fetched_epoch", 0)) < YT_RETRY_ERROR_S:
            return None
        if self.requests >= 200:
            return None
        url = YT_OEMBED + "?" + urllib.parse.urlencode({"url": f"https://www.youtube.com/watch?v={vid}",
                                                         "format": "json"})
        req = urllib.request.Request(url, headers={"User-Agent": TBA.USER_AGENT, "Accept": "application/json"})
        self.requests += 1
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            with self._opener.open(req, timeout=10) as r:
                d = json.loads(r.read(200_000).decode("utf-8"))
            title = d.get("title") if isinstance(d, dict) else None
            if not isinstance(title, str) or not title:
                raise ValueError("no title in the response")
            self.cache[vid] = {"title": title[:300], "author": str(d.get("author_name") or "")[:200],
                               "fetched_at": now}
            self.log.append(f"YouTube title {vid}: {title[:80]}")
            return self.cache[vid]
        except urllib.error.HTTPError as e:   # 401 private / embedding off, 404 removed, 400 bad id
            self.cache[vid] = {"error": f"HTTP {e.code}", "fetched_at": now, "fetched_epoch": time.time()}
            self.log.append(f"YouTube title {vid}: HTTP {e.code}")
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as e:
            self.log.append(f"YouTube title {vid}: not available ({type(e).__name__})")
        return None

    def save(self) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_name(f".{self.cache_path.name}.tmp-{os.getpid()}")
            tmp.write_text(json.dumps(self.cache, indent=1, sort_keys=True))
            tmp.replace(self.cache_path)
        except OSError:
            pass


def youtube_section(minfo: dict, tba: dict | None, titles: YouTubeTitles | None, warnings: list[str]) -> dict | None:
    """meta["youtube"]: {"id", "rule", "title", "offset_s", "candidates": [{"id", "title", "start_s"}]} or None.
    offset_s: YouTube player time minus analysed-file time (0 unless match.json "youtube_offset_s" says otherwise;
    measured 0 frames on qm27 and qm31, see dashboard/README.md)."""
    if titles is None:
        return None
    cands, seen = [], set()
    for v in (tba or {}).get("videos") or []:
        if not isinstance(v, dict) or v.get("type") != "youtube":
            continue
        vid, start = yt_key(v.get("key"))
        if vid and vid not in seen:
            seen.add(vid)
            info = titles.lookup(vid) or {}
            cands.append({"id": vid, "title": info.get("title"), "start_s": start})
    full = [c for c in cands if c["title"] and YT_FULL_FIELD_RE.search(c["title"])]
    by_hand = minfo.get("youtube_id") if isinstance(minfo.get("youtube_id"), str) else None
    m = YT_IN_NAME_RE.search(str(minfo.get("source_video") or ""))
    analysed = m.group(1) if m else None
    choice, rule = None, None
    if by_hand and YT_ID_RE.match(by_hand):
        choice, rule = by_hand, "match.json youtube_id"
    elif by_hand:
        warnings.append(f"match.json youtube_id {by_hand!r} is not a YouTube video id; ignored")
    if not choice and analysed:
        choice, rule = analysed, "match.json source_video (the analysed file)"
        if len(full) == 1 and full[0]["id"] != analysed:
            warnings.append(f"the analysed file is YouTube {analysed} but the TBA video titled 'Full Field' is "
                            f"{full[0]['id']}; playing {analysed}")
    if not choice and len(full) == 1:
        choice, rule = full[0]["id"], "TBA video whose YouTube title contains 'Full Field'"
    elif not choice and len(full) > 1:
        warnings.append("several TBA videos are titled 'Full Field' (" + ", ".join(c["id"] for c in full) +
                        "): no YouTube video chosen; set match.json youtube_id")
    elif not choice and cands:
        unknown = [c["id"] for c in cands if not c["title"]]
        warnings.append("no TBA video of this match is titled 'Full Field'" +
                        (f" (title unknown for {', '.join(unknown)}: offline or not public)" if unknown else "") +
                        ": no YouTube video; set match.json youtube_id to use one")
    if not choice:
        return None
    title = next((c["title"] for c in cands if c["id"] == choice), None)
    if title is None:
        title = (titles.lookup(choice) or {}).get("title")
    off = minfo.get("youtube_offset_s", 0.0)
    try:
        off = float(off)
        if not math.isfinite(off) or abs(off) > 30:
            raise ValueError
    except (TypeError, ValueError):
        warnings.append(f"match.json youtube_offset_s {minfo.get('youtube_offset_s')!r} is not a number of seconds; "
                        "using 0")
        off = 0.0
    return {"id": choice, "rule": rule, "title": title, "offset_s": off, "candidates": cands}


# ============================================================================ export one match
def load_sources(match_id: str, retries: int, wait: float) -> tuple[dict, dict]:
    """Read every source file of a match; returns (tables/json by file name, signatures by file name)."""
    od = OUT_DIR / match_id
    src, sig = {}, {}
    req = {"tracks.csv": ("frame", "slot", "team", "alliance", "x_m", "y_m", "speed_mps", "u_px", "v_px",
                          "x0", "y0", "x1", "y1", "status", "zone"),
           "overlay.csv": ("frame", "t", "phase")}
    for name, cols in req.items():
        src[name], sig[name] = with_retries(lambda: read_csv_stable(od / name, cols), f"{match_id}/{name}",
                                            retries, wait)
    for name in CSV_OPTIONAL:
        if (od / name).exists():
            src[name], sig[name] = with_retries(lambda: read_csv_stable(od / name), f"{match_id}/{name}",
                                                retries, wait)
    if TG.FILE in src and not src[TG.FILE].has(src["tracks.csv"].mark):
        print(f"  {match_id}: {TG.FILE} belongs to other tracks and is left out", flush=True)
        del src[TG.FILE], sig[TG.FILE]
    for name in JSON_OPTIONAL:
        if (od / name).exists():
            src[name], sig[name] = with_retries(lambda: read_json_stable(od / name), f"{match_id}/{name}",
                                                retries, wait)
    if src["tracks.csv"].has("pos_state"):   # alliance views in the tracker (track_views.py): only then read these
        for name, rd in VIEWS_SOURCES.items():
            if (od / name).exists():
                src[name], sig[name] = with_retries(lambda: rd(od / name), f"{match_id}/{name}", retries, wait)
    return src, sig


def signatures_unchanged(match_id: str, sig: dict) -> list[str]:
    od, changed = OUT_DIR / match_id, []
    for name, s in sig.items():
        try:
            st = (od / name).stat()
            if (st.st_size, st.st_mtime_ns) != s:
                changed.append(name)
        except FileNotFoundError:
            changed.append(name)
    return changed


def launch_tables_of(match_id: str, src: dict) -> dict:
    """src with launches.csv and shooting.csv from the counter that gives tables.robot_launches, for the alliances it
    counted (fuel_views.launch_tables); src itself when the fuel stage ran with FRC_FUEL_FROM_VIEWS=0."""
    from .seasons.y2026 import fuel_views as FV
    from . import stalls as ST

    rows = (src.get("fuel_report.json") or {}).get("robot_launches") or []
    if "launches.csv" not in src or all(r.get("source") == "none" for r in rows):
        return src
    views = FV.read(match_id, None, 0, 10 ** 9, without=(src.get("fuel_report.json") or {}).get("attempts_impossible") or ())
    if not views["alliances"]:
        return src
    views["events"] = ST.frame_map(match_id, OUT_DIR / match_id).drop_rows(views["events"], "launch_frame").reset_index(drop=True)      # counted before the counter knew of stalls
    out = dict(src)
    for name, df in zip(("launches.csv", "shooting.csv"), FV.launch_tables(match_id, views)):
        df = df.astype(object).where(df.notna(), "")
        out[name] = Table(name, list(df.columns), [[str(v) for v in r] for r in df.itertuples(index=False)])
    return out


def staleness(match_id: str, sig: dict) -> list[str]:
    out = []
    for f, deps in DEPENDS.items():
        if f not in sig:
            continue
        newer = [d for d in deps if d in sig and sig[d][1] > sig[f][1] + 1_000_000_000]
        if newer:
            out.append(f"{f} is older than {', '.join(newer)}: the later pipeline stages may not have been "
                       "re-run since; its numbers may not match the tracks")
    return out


def bar_period_counts(ovd: dict, ev: dict, shift_changes, fps: float, warnings: list[str], fm=None) -> dict | None:
    """Score-bar fuel counted in each period by counting time: the counter at the bar's own shift boundaries (auto =
    the counter at the start of shift 1, i.e. including the disabled pause, like the official auto count; shift 6
    ends with the bar's final reading). {alliance: {"auto", "shift1".."shift6", "total": n}}; None when the bar's
    shifts are not the six expected (10, 25, 25, 25, 25, 30 s)."""
    starts = {}
    for s in shift_changes or []:
        k = s.get("shift")
        if isinstance(k, int) and k >= 1 and k not in starts and s.get("frame") is not None:
            starts[k] = int(s["frame"])
    end = ev.get("match_end")
    if sorted(starts) != [1, 2, 3, 4, 5, 6] or end is None:
        return None
    edges = [starts[k] for k in range(1, 7)] + [int(end)]
    # match time: a broadcast stall's cut frames (stalls.py; fm) are not part of a shift
    durs = [((b - a) if fm is None or fm.empty else fm.kept(a, b)) / fps for a, b in zip(edges, edges[1:])]
    if any(abs(d - e) > 1.0 for d, e in zip(durs, TBA.BAR_SHIFT_S)):
        warnings.append("score-bar shift lengths " + ", ".join(f"{d:.1f}" for d in durs) + " s are not the expected "
                        "10/25/25/25/25/30 s: official-vs-bar fuel by period not computed")
        return None
    out = {}
    for al in ("red", "blue"):
        arr = ovd.get(f"{al}_fuel")
        if not arr or all(v is None for v in arr):
            return None

        def before(f, arr=arr):
            for g in range(min(f, len(arr)) - 1, -1, -1):
                if arr[g] is not None:
                    return arr[g]
            return 0
        final = before(len(arr))
        ms = ev.get("match_start")
        c0 = before(ms) if ms is not None else 0
        vals = [before(f) for f in edges[:-1]] + [final]
        d = {"auto": vals[0] - c0}
        for k in range(6):
            d[f"shift{k + 1}"] = vals[k + 1] - vals[k]
        d["total"] = final - c0
        out[al] = d
    return out


def screen_note(x: dict) -> dict:
    """fuel_report.json's results_screen for meta.json: per alliance {"auto", "teleop", "bar", "added"} and "why" it was not added, or {"why"}"""
    if "red" not in x:
        return {"why": x.get("why")}
    return {al: {"auto": x[al]["auto_fuel"], "teleop": x[al]["teleop_fuel"], "bar": x[al]["bar"], "added": x[al]["added"],
                 **({"why": x[al]["why"]} if x[al].get("why") else {})} for al in ("red", "blue")}


# for the matches of throws_not_shown.json (most of Houston), where the size is measured: the same teams in both framings (docs/pipeline.md)
THROWS_NOTE_INDEX = ("No camera shows the {alliance} human player's throws here, so each {alliance} robot's auto fuel is probably too high, often by 2 to 3.")


def gaps_note(gaps: list[dict]) -> list[dict]:
    """fuel_report.json's clock_gaps for meta.json, each with one sentence for the page ("note")"""
    from .seasons.y2026 import clock_gap as CG

    return [{**g, "note": CG.note(g)} for g in gaps]


def throws_note(alliances: list[str]) -> dict:
    """fuel_report.json's human_throws_not_shown for meta.json: {alliance: one sentence for the page}"""
    return {al: f"No camera shows the {al} human player's throws here, so {al} robots' auto fuel may be a little too high." for al in alliances}


def throws_partly_note(alliances: list[str]) -> dict:
    """fuel_report.json's human_throws_partly_shown for meta.json. index.json does not list these alliances for the team page, whose words on "1 to 3 too high" are
    measured at Houston: at 2026flta the robots' share of the auto fuel is no higher than where all throws are seen."""
    return {al: f"The camera shows only part of the {al} human player's throws here: people may have scored more than shown, and {al} robots' auto fuel may be a little too high." for al in alliances}


def tba_section(match_id: str, minfo: dict, tba_events: dict, ovd: dict, ev: dict, osum: dict, fps: float,
                tables: dict, team_of: dict, warnings: list[str],
                fm=None, screen: dict | None = None) -> tuple[str | None, str | None, dict | None, str]:
    """(event_key, tba_match_key, meta["tba"] or None, status text). Cross-checks go to warnings."""
    ek = minfo.get("event_key") if isinstance(minfo.get("event_key"), str) else None
    if ek and not TBA.EVENT_KEY_RE.match(ek):
        warnings.append(f"match.json event_key {ek!r} is not a TBA event key; no TBA links or data")
        ek = None
    mk = TBA.match_key_for(match_id, minfo)
    if not mk:
        return ek, None, None, "no event_key in match.json: no TBA links or data"
    if not ek:
        ek = mk.split("_", 1)[0]
    te = tba_events.get(ek) or {"raw": None, "status": "TBA not fetched for this event", "fetched_at": None}
    raw, status = te["raw"], te["status"]
    m = TBA.find_match(raw or {}, mk)
    if m is None:
        return ek, mk, None, (status if not raw or not raw.get("matches") else f"{mk} not in TBA's match list")
    d = TBA.match_detail(m)
    bar = bar_period_counts(ovd, ev, osum.get("shift_changes"), fps, warnings, fm)
    for al, d6 in (bar or {}).items():       # the fuel the results screen shows and the bar did not any more counts in the last shift
        x = (screen or {}).get(al)
        if x and x.get("added"):
            d6["shift6"], d6["total"] = d6["shift6"] + x["added"], d6["total"] + x["added"]
    launch = {}
    for r in tables.get("alliance_fuel", []):
        if r.get("alliance") in ("red", "blue") and r.get("period"):
            launch.setdefault(r["alliance"], {})[r["period"]] = r.get("counter_balls")
    d["periods"] = TBA.period_comparison(d, bar, launch or None)
    d["fetched_at"] = te["fetched_at"]
    # cross-checks against the hand inputs and the tracks
    for al in ("red", "blue"):
        given = (minfo.get("teams") or {}).get(al)
        if given and [int(t) for t in given] != d[al]["teams"]:
            warnings.append(f"match.json teams {al} {given} differ from TBA {d[al]['teams']}")
        off = (minfo.get("official") or {}).get(al) or {}
        hub = d[al]["hub"]
        for k, tk in (("auto", "autoCount"), ("teleop", "teleopCount")):
            if off.get(k) is not None and hub.get(tk) is not None and off[k] != hub[tk]:
                warnings.append(f"match.json official {al} {k} {off[k]} differs from TBA {tk} {hub[tk]}")
    tba_teams = {str(t) for al in ("red", "blue") for t in d[al]["teams"] + d[al]["surrogates"] if t}
    odd = sorted(t for t in team_of.values() if t and t.isdigit() and t not in tba_teams)
    if odd and tba_teams:
        warnings.append(f"tracks carry team(s) {', '.join(odd)} that TBA does not list in {mk}")
    return ek, mk, d, status


def turned_camera(entry: dict, broadcast=None):
    """A "steadied" entry with "turned": {"camera": the match's own fit, "place": where the camera stood [x, y, z], one or one per frame,
    "turn": its rotation against the fit in each frame of "frames" (rotation vector, camera axes)}; rows[0] is the row of the video in which the
    fit's row 0 lies. A pixel of the usual picture is followed to the place on the floor (0.1 m up, or the field's edge behind it) that it
    shows, and from there to where that place is seen in the turned picture. Returns map(frame, u, v)."""
    import cv2
    import numpy as np

    from .field import Camera, _rodrigues
    from .layout import FieldMap, Spec, spec_from

    field = FieldMap(spec_from(broadcast) if (broadcast or {}).get("field_tall") else Spec(field_y0=entry["rows"][0]))
    t, first = entry["turned"], int(entry["frames"][0])
    usual = Camera.from_dict(t["camera"])
    place = t["place"] if isinstance(t["place"][0], list) else [t["place"]] * len(t["turn"])
    c, far = usual.center, G.FIELD_WIDTH if usual.center[1] < G.FIELD_WIDTH / 2 else 0.0
    cams: dict = {}

    def to_moved(f, u, v):
        k = int(f) - first
        if k not in cams:
            r = _rodrigues(t["turn"][k]) @ usual.R
            cams[k] = Camera(cv2.Rodrigues(r)[0].ravel(), -r @ np.asarray(place[k], float), usual.fx, usual.fy, usual.cx, usual.cy, usual.k)
        d = usual.rays([field.to_canonical(u, v)])[0]
        reach = [(w - c[i]) / d[i] for i, w in ((2, 0.1), (1, far), (0, 0.0 if d[0] < 0 else G.FIELD_LENGTH)) if abs(d[i]) > 1e-9]
        reach = [x for x in reach if x > 0]
        p = cams[k].project(c + (min(reach) if reach else 30.0) * d)[0]
        return field.to_frame(float(p[0]), float(p[1]))

    return to_moved


def moved_picture(minfo: dict):
    """match.json "steadied": in some frames the broadcast's field camera stood elsewhere, and the match was measured from a working copy of
    the video in which those frames were laid back onto the match's usual picture. The page plays the ORIGINAL video, so points and boxes of
    those frames go back to where they are in it. An entry holds one mapping for all its frames ("usual_to_moved": the camera moved once and
    stayed) or, for a camera that its operator kept turning, "turned": how it stood in every frame (turned_camera). Returns point(frame, u, v)
    and box(frame, x0, y0, x1, y1) in full-frame pixels."""
    parts = [(*map(int, d["frames"]), turned_camera(d, minfo.get("broadcast")) if d.get("turned") else d["usual_to_moved"])
             for d in (minfo or {}).get("steadied") or []]

    def point(f, u, v):
        if f is None or u is None or v is None:
            return u, v
        for a, b, h in parts:
            if a <= f <= b:
                if callable(h):
                    return h(f, u, v)
                w = h[2][0] * u + h[2][1] * v + h[2][2]
                return (h[0][0] * u + h[0][1] * v + h[0][2]) / w, (h[1][0] * u + h[1][1] * v + h[1][2]) / w
        return u, v

    def box(f, x0, y0, x1, y1):
        if f is None or None in (x0, y0, x1, y1) or not any(a <= f <= b for a, b, _ in parts):
            return x0, y0, x1, y1
        c = [point(f, u, v) for u in (x0, x1) for v in (y0, y1)]
        return min(u for u, _ in c), min(v for _, v in c), max(u for u, _ in c), max(v for _, v in c)

    return point, box


def drop_negative_frames(src: dict) -> tuple[dict, int]:
    """The tracker covers the whole match window, which starts before frame 0 when the video starts after the match
    did; per-frame arrays here are indexed by video frame, so a negative frame would index from the end of the list.
    Returns src with those rows left out of every table with a "frame" column, and how many frames came before 0
    (0: src returned unchanged)."""
    first = 0
    for t in src.values():
        if isinstance(t, Table) and t.has("frame"):
            fr = [int(float(v)) for v in t.col("frame") if v.strip()]
            if fr:
                first = min(first, min(fr))
    if first >= 0:
        return src, 0
    out = dict(src)
    for k, t in src.items():
        if isinstance(t, Table) and t.has("frame"):
            i = t.ix["frame"]
            keep = [r for r in t.rows if not (r[i].strip() and int(float(r[i])) < 0)]
            if len(keep) < len(t.rows):
                out[k] = Table(t.name, t.header, keep)
    return out, -first


def period_of_frames(ovd: dict, n: int) -> list:
    """per frame: "auto" (auto or the disabled transition), "shift<k>" / "teleop", or None (before the start, after
    the buzzer), from the score bar's phase and shift number (overlay values per frame)"""
    period = [None] * n
    phase, shift = ovd.get("phase") or [None] * n, ovd.get("shift_num") or [None] * n
    for f in range(n):
        ph, sn = phase[f], shift[f]
        if ph in ("auto", "transition"):
            period[f] = "auto"
        elif ph == "teleop":
            period[f] = f"shift{sn}" if sn else "teleop"
    return period


def seen_codes(pos) -> list[str]:
    """pos_state as path codes: "d" = seen, by the field camera or an alliance camera ("v"), "c" = estimated."""
    return ["d" if c == "v" else c for c in pos]


def robot_window_stats(d: dict, status: list, zone: list, period: list, ms: int, me: int, fps: float,
                       n: int, cut=None) -> dict:
    """One robot's heat grid, 10 Hz path and zone seconds per period over the match, frames max(0, ms) .. me - 1
    (the match start, or the first video frame when the video starts later, to the last frame before the buzzer).
    d: per-frame "x", "y" (metres, None where untracked); status (seen_codes) / zone: per-frame codes. Shared with match_window.py,
    which recomputes these from a published frames.json. cut: a stalls.FrameMap; its cut frames (broadcast stalls,
    not match time) add nothing to the heat grid or the zone seconds (the path keeps its 10 Hz steps in video
    frames; there the robots hold their last position before the cut)."""
    incut = (lambda f: False) if cut is None or cut.empty else (lambda f: bool(cut.in_cut(f)))
    nx, ny = math.ceil(G.FIELD_LENGTH / HEAT_CELL_M), math.ceil(G.FIELD_WIDTH / HEAT_CELL_M)
    step = max(1, round(fps / PATH_HZ))
    p0 = max(0, ms)   # first path frame: the match start, or the first video frame when the video starts later
    heat = [0] * (nx * ny)
    zsec: dict[str, list[float]] = {}
    px, py, pc = [], [], []
    for f in range(p0, min(n, me)):
        x, y = d["x"][f], d["y"][f]
        if x is None or y is None:
            if (f - p0) % step == 0:
                px.append(None), py.append(None), pc.append("-")
            continue
        if (f - p0) % step == 0:
            px.append(round(x, 2)), py.append(round(y, 2)), pc.append(status[f])
        if incut(f):
            continue
        ix = min(nx - 1, max(0, int(x / HEAT_CELL_M)))
        iy = min(ny - 1, max(0, int(y / HEAT_CELL_M)))
        heat[iy * nx + ix] += 1
        p = period[f]
        if p:
            zsec.setdefault(p, [0.0] * len(ZONES))[int(zone[f])] += 1.0 / fps
    return {"heat": {"cell_m": HEAT_CELL_M, "nx": nx, "ny": ny, "frames": heat},
            "path": {"f0": p0, "step": step, "x": px, "y": py, "status": "".join(pc)},
            "zone_seconds_by_period": {k: [round(v, 2) for v in vs] for k, vs in zsec.items()}}


def stall_export(rec: dict, fm, ev: dict, fps: float) -> dict:
    """meta.json broadcast_stalls: the stall rule's result (stalls.py) for the page and for later stages. cuts:
    [[first, end), ...] video frames that are not match time (in them every per-frame field holds the frame before
    the cut); match_s: the match's length in match time."""
    from . import stalls as ST

    ms, me = ev.get("match_start"), ev.get("match_end")
    win = (me - max(0, ms)) if ms is not None and me is not None else None
    return {"rule": rec.get("rule"), "cuts": [list(c) for c in fm.cuts], "unseen": [list(c) for c in fm.unseen],
            "cut_frames": fm.total, "cut_s": round(fm.total / fps, 2),
            "window_s": round(win / fps, 2) if win is not None else None,
            "match_s": round(fm.kept(max(0, ms), me) / fps, 2) if win is not None else None,
            "stalls": [{k: x.get(k) for k in ("kind", "period", "first_frame", "end_frame", "frames", "seconds",
                                               "frozen", "rewind_frame", "offset_frames", "replay", "unseen", "how",
                                               "applied")} | {"clock": {k: (x.get("clock") or {}).get(k) for k in
                                                                         ("frozen_value", "resumed_value",
                                                                          "offset_frames", "spread_frames")}}
                       | ({"note": n} if (n := ST.picture_note(x, ev, fps)) else {})      # one sentence for the match page
                       for x in rec.get("stalls") or []]
            + ([{"kind": "remark", "note": n}] if (n := ST.late_start_note(rec.get("stalls") or [], ev, fps)) else []),
            "notes": rec.get("notes") or [],
            "how": "frames stay video frames (the page seeks the video by frame); cut frames hold the last frame "
                   "before the cut and are left out of every count, share and length"}


def build(match_id: str, src: dict, sig: dict, tba_events: dict | None = None,
          yt: YouTubeTitles | None = None) -> tuple[dict, dict]:
    warnings: list[str] = staleness(match_id, sig)
    src, dropped = drop_negative_frames(launch_tables_of(match_id, src))
    if dropped:   # the video starts after the match did (overlay match_start < 0): no picture for those frames
        warnings.append(f"the video starts {dropped} analysis frames after the match start: track rows before the "
                        f"first video frame are left out")
    ov: Table = src["overlay.csv"]
    tr: Table = places_shown(src["tracks.csv"], src.get(TG.FILE))
    ov_frames = [int(v) for v in ov.col("frame")]
    tr_frames = [int(v) for v in tr.col("frame")]
    if not ov_frames or not tr_frames:
        raise Unstable("overlay.csv or tracks.csv has no rows yet")
    n = max(max(ov_frames), max(tr_frames)) + 1
    minfo = {k: v for k, v in (src.get("match.json") or {}).items() if not str(k).startswith("_")}
    # Undo the canonical window first. Any correction for a moved camera uses full video pixels.
    from . import layout as LAYOUT
    bspec = LAYOUT.spec_from(minfo.get("broadcast"))
    field = LAYOUT.FieldMap(bspec)
    to_video, box_to_video = moved_picture(minfo)
    video = find_video(match_id)
    if video is None:
        warnings.append(f"no video data/videos/{match_id}.* found (the page can still use YouTube)")
    try:
        frame_step = max(1, int(minfo.get("video_frame_step") or 1))
    except (TypeError, ValueError):
        frame_step = 1
    fps_frac, fps_src = choose_fps(video, data_fps(ov_frames, [num(v) for v in ov.col("t")]), warnings, frame_step)
    fps = float(fps_frac)

    # broadcast stalls (stalls.py, on by default; FRC_STALL_CUT=0 off): frames cut from match time
    from . import stalls as ST

    stall_rec = ST.for_match(match_id, OUT_DIR / match_id)
    fm = ST.frame_map(match_id, OUT_DIR / match_id)

    # ---------------- overlay (score bar) as change points
    ovd = {k: [None] * n for k in OVERLAY_INT + OVERLAY_BOOL + ("phase",)}
    cols = {k: ov.col(k) for k in ovd if ov.has(k)}
    for i, f in enumerate(ov_frames):
        for k, c in cols.items():
            v = c[i]
            if k in OVERLAY_BOOL:
                ovd[k][f] = 1 if truthy(v) else 0
            elif k == "phase":
                ovd[k][f] = v or None
            else:
                ovd[k][f] = ival(v)
    if not fm.empty:   # in a cut the score bar shows what it showed on the frame before (the frozen picture)
        ovd = {k: fm.hold_list(v) for k, v in ovd.items()}
    if src.get("bar_mended.json"):   # the broadcast's score bar stood still for a while: the bar the fuel stage worked with
        from .seasons.y2026 import standstill as SS

        ovd, osum = SS.apply(ovd, src.get("overlay_summary.json") or {}, src["bar_mended.json"])
        ovd = ovd if fm.empty else {k: fm.hold_list(v) for k, v in ovd.items()}      # the mended values end at a cut: the frames in it hold them
        src = {**src, "overlay_summary.json": osum}
    overlay_steps = {k: steps(v) for k, v in ovd.items() if k in cols}

    # ---------------- tracks per slot
    per = {s: {k: [None] * n for k in ("x", "y", "u", "v", "b0", "b1", "b2", "b3", "sp")} for s in SLOTS}
    status = {s: ["-"] * n for s in SLOTS}
    zone = {s: ["-"] * n for s in SLOTS}
    teams = {s: Counter() for s in SLOTS}
    alliance = {s: ("red" if s[0] == "R" else "blue") for s in SLOTS}
    c = {k: tr.col(k) for k in ("slot", "team", "alliance", "x_m", "y_m", "u_px", "v_px", "x0", "y0", "x1", "y1",
                                "speed_mps", "status", "zone")}
    zix = {z: str(i) for i, z in enumerate(ZONES)}
    per_frame_count = Counter()
    # alliance views in the tracker (track_views.py): pos_state per frame, d / v / c as tracks.csv, "-" no row (or no
    # position), exactly where status has "-"; None (and nothing added to the export) without the column
    pos = {s: ["-"] * n for s in SLOTS} if tr.has("pos_state") else None
    cpos = tr.col("pos_state") if pos is not None else None
    for i, f in enumerate(tr_frames):
        s = c["slot"][i]
        if s not in per:
            continue
        per_frame_count[f] += 1
        d = per[s]
        d["x"][f], d["y"][f] = rnd(num(c["x_m"][i]), 3), rnd(num(c["y_m"][i]), 3)
        point = field.to_frame(num(c["u_px"][i]), num(c["v_px"][i]))
        d["u"][f], d["v"][f] = (rnd(v, 1) for v in to_video(f, *point))
        bb = box_to_video(f, *field.to_frame(num(c["x0"][i]), num(c["y0"][i])),
                          *field.to_frame(num(c["x1"][i]), num(c["y1"][i])))
        for k, v in zip(("b0", "b1", "b2", "b3"), bb):
            d[k][f] = rnd(v, 0)
        d["sp"][f] = rnd(num(c["speed_mps"][i]), 2)
        if d["x"][f] is not None:
            status[s][f] = "d" if c["status"][i].strip() == "detected" else "c"
            zone[s][f] = zix.get(c["zone"][i].strip() or "outside", "5")
            if pos is not None:   # a detected frame is "d" whatever the column says; else v when it says v
                pos[s][f] = "d" if status[s][f] == "d" else ("v" if cpos[i].strip() == "v" else "c")
        t = c["team"][i].strip()
        if t:
            teams[s][t] += 1
        if c["alliance"][i]:
            alliance[s] = c["alliance"][i]
    odd = [f for f, k in per_frame_count.items() if k != len(SLOTS)]
    if odd:
        raise Unstable(f"tracks.csv: {len(odd)} frames without exactly six robots (half-written?)")
    if not fm.empty:   # cut frames hold the frame before the cut (as tracks.csv since the stall rule; older files too)
        for s_ in SLOTS:
            per[s_] = {k: fm.hold_list(v) for k, v in per[s_].items()}
            status[s_], zone[s_] = fm.hold_list(status[s_]), fm.hold_list(zone[s_])
            if pos is not None:
                pos[s_] = fm.hold_list(pos[s_])
    seen = status if pos is None else {s: seen_codes(pos[s]) for s in SLOTS}      # for the paths and the auto page
    team_of = {}
    for s in SLOTS:
        if teams[s]:
            t = teams[s].most_common(1)[0][0]
            team_of[s] = str(int(float(t))) if num(t) is not None else t
            if len(teams[s]) > 1:
                warnings.append(f"{s} carries more than one team number in tracks.csv: {dict(teams[s])}")
        else:
            team_of[s] = None
    tf0, tf1 = min(tr_frames), max(tr_frames)

    # ---------------- shooting flags
    shoot = None
    if "shooting.csv" in src and src["shooting.csv"].has("frame", "slot", "shooting"):
        sh = src["shooting.csv"]
        shoot = {s: ["-"] * n for s in SLOTS}
        for f, s, v in zip(sh.col("frame"), sh.col("slot"), sh.col("shooting")):
            if s in shoot:
                shoot[s][int(f)] = "1" if truthy(v) else "0"
        shoot = {s: "".join(v) for s, v in shoot.items()}

    # ---------------- fuel estimates (cumulative, counter time)
    fuel = None
    if "fuel_timeline.csv" in src:
        ft = src["fuel_timeline.csv"]
        vals = {s: [None] * n for s in SLOTS}
        fteam = {}
        for f, s, tm, e, lo, hi in zip(ft.col("frame"), ft.col("slot"), ft.col("team"), ft.col("fuel_est"),
                                       ft.col("fuel_low"), ft.col("fuel_high")):
            if s in vals:
                vals[s][int(f)] = [ival(e), ival(lo), ival(hi)]
                fteam[s] = tm
        fuel = {s: steps([v if v is None or v[0] is not None else None for v in vals[s]]) for s in SLOTS}
        for s in SLOTS:
            t = fteam.get(s, "").strip()
            if t and team_of[s] and num(t) is not None and str(int(float(t))) != team_of[s]:
                warnings.append(f"{s} is team {t} in fuel_timeline.csv but {team_of[s]} in tracks.csv "
                                "(identities changed after the fuel stage ran)")
        frs = [int(v) for v in ft.col("frame")]
        if frs and (min(frs), max(frs)) != (tf0, tf1):
            warnings.append(f"fuel_timeline.csv covers frames {min(frs)}-{max(frs)} but tracks.csv {tf0}-{tf1}")

    alliance_fuel_t = None
    if "fuel_alliance_timeline.csv" in src:
        at = src["fuel_alliance_timeline.csv"]
        vals = {a: [None] * n for a in ("red", "blue")}
        for f, a, cn, r, hp, un in zip(at.col("frame"), at.col("alliance"), at.col("counter"), at.col("robots_est"),
                                       at.col("human_player"), at.col("unattributed")):
            if a in vals:
                vals[a][int(f)] = [ival(cn), ival(r), ival(hp), ival(un)]
        alliance_fuel_t = {a: steps(v) for a, v in vals.items()}

    # ---------------- launches
    launches = None
    if "launches.csv" in src:
        la = src["launches.csv"]
        fields = ("launch_frame", "end_frame", "slot", "best_slot", "candidates", "alliance", "target", "u0", "v0",
                  "u1", "v1", "conf", "launch_x", "launch_y", "land_x", "land_y", "unassigned_reason",
                  "launcher_status")
        fields = tuple(f for f in fields if la.has(f))
        rows = []
        for r in la.rows:
            row = []
            at = {}      # where the ball's path begins and ends, in the broadcast video's pixels
            for a, k, fr in (("u0", "v0", "launch_frame"), ("u1", "v1", "end_frame")):
                point = field.to_frame(num(r[la.ix[a]]) if la.has(a) else None, num(r[la.ix[k]]) if la.has(k) else None)
                at[a], at[k] = to_video(ival(r[la.ix[fr]]) if la.has(fr) else None, *point)
            for f in fields:
                v = r[la.ix[f]]
                if f in ("launch_frame", "end_frame"):
                    row.append(ival(v))
                elif f in at:
                    row.append(rnd(at[f], 1))
                elif f in ("conf", "launch_x", "launch_y", "land_x", "land_y"):
                    row.append(rnd(num(v), 3))
                else:
                    row.append(v.strip() or None)
            rows.append(row)
        launches = {"fields": list(fields), "rows": rows}

    # ---------------- match window, per-robot heat grid, 10 Hz path, zone seconds per period
    osum = src.get("overlay_summary.json") or {}
    ev = dict(osum.get("events") or {})
    ms = ev.get("match_start") if ev.get("match_start") is not None else tf0
    me = ev.get("match_end") if ev.get("match_end") is not None else tf1 + 1
    period = period_of_frames(ovd, n)
    if not fm.empty:   # cut frames belong to no period (zone seconds, hub-active shares)
        period = [None if fm.in_cut(f) else p for f, p in enumerate(period)]
    hub_active: dict[str, dict[str, float]] = {}
    for al in ("red", "blue"):
        arr, tot, on = ovd.get(f"{al}_arrow"), Counter(), Counter()
        for f in range(n):
            if period[f] and arr is not None:
                tot[period[f]] += 1
                on[period[f]] += 1 if arr[f] == 1 else 0
        hub_active[al] = {p: round(on[p] / tot[p], 3) for p in tot}
    robots = {s: {"slot": s, "team": team_of[s], "alliance": alliance[s],
                  **robot_window_stats(per[s], seen[s], zone[s], period, ms, me, fps, n, fm)} for s in SLOTS}

    # ---------------- tables
    tables = {}
    for name in ("robot_summary.csv", "scouting_summary.csv", "robot_fuel.csv", "alliance_fuel.csv",
                 "shots_summary.csv"):
        if name in src:
            tables[name[:-4]] = src[name].records()
    fuel_method = fuel_methods(tables)   # before any row is withheld
    rep = src.get("fuel_report.json") or {}
    if rep.get("robot_launches"):   # FRC_FUEL_FROM_VIEWS (fuel_views.py): launches per robot and period, with ranges
        tables["robot_launches"] = rep["robot_launches"]
    certainty = None
    if tables.get("robot_launches"):   # which of these shots were fired under an unknown name (fuel_views.with_unsure)
        from . import identity_certainty as IC
        from .seasons.y2026.fuel_views import with_passes, with_unsure

        if IC.enabled():
            certainty = IC.export_fields(match_id, SLOTS, tf0, tf1, fps, OUT_DIR / match_id)
        tables = with_unsure(tables, match_id, fm, rep.get("launch_frames"),
                             certainty and {s: certainty[0][s].get("id_state") for s in SLOTS}, tf0)
        tables = with_passes(tables, match_id, fm, rep.get("launch_frames"))
    ids = src.get("identities.json") or {}
    for s in SLOTS:
        if s in ids:
            robots[s]["identity_method"] = ids[s].get("method")
            if ids[s].get("absent") and ids[s].get("absent_basis") != HIDDEN:   # no-show rule (track_noshow.py): the team did not play; no track, no fuel
                robots[s]["absent"] = True
                robots[s]["absent_reason"] = ids[s].get("note") or "did not play"
                robots[s]["absent_basis"] = ids[s].get("absent_basis")   # rule | rule_dq | checked_list
                robots[s]["absent_note"] = ids[s].get("absent_note")     # one short sentence for the page
    # automatic identity (identity.json, only when the tracker ran with FRC_IDENTITY_AUTO): reads per slot and the
    # per-alliance "a person should check this" flag, so the dashboard can mark guesses as unconfirmed
    idj = src.get("identity.json") or {}
    identity_check = None
    if idj:
        for s in SLOTS:
            v = (idj.get("slots") or {}).get(s)
            if v is not None:
                robots[s]["identity_reads"] = v.get("confident_reads")
        identity_check = {al: {"needs_check": bool(a.get("needs_check")), "reasons": a.get("reasons") or []}
                          for al, a in (idj.get("alliances") or {}).items()}
    # possible no-show (track_noshow.py flag): robots that may not have played keep their track (drawn as doubtful) but
    # their numbers are withheld from the tables, the per-frame fuel and the Auto view, so they never reach a match
    # table, a team average or a ranking
    doubt = doubt_slots(ids, idj)
    if doubt:
        for s, dd in doubt.items():
            robots[s].update(doubtful=True, doubt_note=dd["note"], doubt_reason=dd["reason"])
        for s in hidden_slots(doubt, robots, OUT_DIR / match_id):      # on the field, but never seen: the page has other words for it
            robots[s]["hidden"] = True
        tables = withhold_doubtful(tables, doubt)
        if fuel is not None:
            fuel = {s: (steps([None] * n) if s in doubt else v) for s, v in fuel.items()}

    fell = rep.get("bar_fell_back") or {}      # the scoreboard fell back and stayed there: no final fuel, and no robot's fuel of a part of the match
    if fell:
        tables = without_fuel(tables, fell)
        if fuel is not None:
            fuel = {s: (steps([None] * n) if alliance[s] in fell else v) for s, v in fuel.items()}
        osum = {**osum, "final": {**(osum.get("final") or {}), **{f"{al}_fuel": None for al in fell}}}
        warnings.append("the score bar's fuel fell back and stayed there (" + ", ".join(f"{al} had {x['had']}" for al, x in fell.items())
                        + "): no final fuel, and the robots' fuel is left out")

    false_slots = (rep.get("low_precision_slots", [])
                   if "lowprec=false" in str(rep.get("estimate_config", "")) else [])
    auto = auto_section(per, seen, zone, alliance, team_of, shoot, launches, tables, ovd, ev, fps, n,
                        set(false_slots), fm)
    if auto is not None and doubt:   # the Auto view's per-robot facts are numbers too: left out for doubtful robots
        for s in doubt:
            if s in (auto.get("robots") or {}):
                auto["robots"][s] = {"slot": s, "team": team_of[s], "alliance": alliance[s], "has_track": False,
                                     "doubtful": True}
    if auto is None:
        warnings.append("no auto phase in overlay.csv and no match_start/auto_end events: no Auto view data")
    if shoot is None:
        warnings.append("shooting.csv missing: no shooting markers")
    if fuel is None:
        warnings.append("fuel_timeline.csv missing: no per-robot fuel estimates")
    if not fm.empty:   # shift changes read in a cut (the replay's score bar) are left out
        osum = {**osum, "shift_changes": ST.clean_shift_changes(osum.get("shift_changes"), fm)}
    event_key, tba_match_key, tba, tba_status = tba_section(match_id, minfo, tba_events or {}, ovd, ev, osum, fps,
                                                            tables, team_of, warnings, fm, rep.get("results_screen"))
    youtube = youtube_section(minfo, tba, yt, warnings)

    off = offseason_match(match_id)
    if off:      # off-season (offseason.py): what may differ from the list, said per robot; only keys that hold
        from .offseason import robot_notes

        for s, v in robot_notes(match_id, {s: {"team": team_of[s], "alliance": alliance[s]} for s in SLOTS}, OUT_DIR / match_id, fps).items():
            robots[s].update(v)
    meta = {
        "id": match_id, **({"offseason": True} if after_season(minfo.get("event_key") or match_id.split("_")[0]) else {}),
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fps": fps, "fps_num": fps_frac.numerator, "fps_den": fps_frac.denominator, "fps_source": fps_src,
        "frames": n, "track_frames": [tf0, tf1],
        # local file (served by dashboard/server.py only; optional) and the YouTube video the page plays by default
        "video": ({"url": f"video/{video.name}", "file": _rel_project(video),
                   "bytes": video.stat().st_size, "width": 1920, "height": 1080} if video else None),
        "youtube": youtube,
        "field_view": [0, field.first, 1920, field.last],
        **({"broadcast": bspec.as_dict()} if not bspec.standard else {}),
        "events": ev, "events_t": osum.get("events_t"), "final": osum.get("final"),
        "shift_changes": osum.get("shift_changes"),
        # "clock": the bar shows no shift number, so the changes follow from the match clock (standstill.from_clock); key only then
        **({"shifts_from": osum["shifts_from"]} if osum.get("shifts_from") else {}),
        # stretches in which the broadcast's score bar stood still (standstill.py), only in matches with one
        **({"bar_standstills": src["bar_mended.json"]["stretches"]} if src.get("bar_mended.json") else {}),
        # seconds missing from the recording (clock_gap.py): the clock and the fuel before and after, each with the page's sentence
        **({"clock_gaps": gaps_note(rep["clock_gaps"])} if rep.get("clock_gaps") else {}),
        # the results screen after the match (results_screen.py): per alliance its fuel, what the bar showed and how much was added; or why it was not used
        **({"results_screen": screen_note(rep["results_screen"])} if rep.get("results_screen") else {}),
        # {alliance: [attempts, fuel]}: more attempts counted than there can have been, so none are shown (fuel_views.too_many)
        **({"attempts_impossible": rep["attempts_impossible"]} if rep.get("attempts_impossible") else {}),
        # alliances whose human player's throws neither the field camera nor a side view shows (fuel_views.throws_not_shown), each with the page's sentence
        **({"human_throws_not_shown": throws_note(rep["human_throws_not_shown"])} if rep.get("human_throws_not_shown") else {}),
        **({"human_throws_partly_shown": throws_partly_note(rep["human_throws_partly_shown"])} if rep.get("human_throws_partly_shown") else {}),
        # the video shows a play that was replayed: the robots' numbers are this play's, the official result is the other's (right_play.py)
        **({"video_of_replayed_play": True} if right_play.known(match_id, (youtube or {}).get("id")) else {}),
        **({"broadcast_stalls": stall_export(stall_rec, fm, ev, fps)} if stall_rec.get("applied") else {}),
        "hub_active_by_period": hub_active,  # share of the period's frames with that alliance's hub arrow on
        "teams_schedule": minfo.get("teams"), "official": minfo.get("official"),
        # The Blue Alliance: keys (for links; from match.json, so present without network), the official result and
        # hub fuel per period beside the score bar's counts (None when TBA data is unavailable; see tba_status)
        "event_key": event_key, "tba_match_key": tba_match_key, "tba": tba, "tba_status": tba_status,
        "slots": SLOTS, "robots": robots,
        **({"identity_check": identity_check} if identity_check else {}),
        "low_precision_slots": rep.get("low_precision_slots", []),
        "estimate_config": rep.get("estimate_config"),
        "launches_false_slots": false_slots,
        **({"fuel_method": fuel_method} if fuel_method else {}),
        "made_with": made_with(OUT_DIR / match_id),
        # which launches the fuel split and tables.robot_launches rest on (not with FRC_FUEL_FROM_VIEWS=0)
        **({"launch_source": rep["launch_source"]} if rep.get("launch_source") else {}),
        "auto": auto,
        "tables": tables,
        "zones": list(ZONES),
        "warnings": warnings,
        "sources": {k: {"bytes": v[0], "mtime": datetime.fromtimestamp(v[1] / 1e9, timezone.utc)
                        .isoformat(timespec="seconds")} for k, v in sorted(sig.items())},
    }
    frames = {
        "id": match_id, "frames": n, "fps": fps,
        # track arrays cover frames f0..f1 only (index = frame - f0); status: d detected, c coasted, - none;
        # zone: index into meta.zones
        "tracks_f0": tf0, "tracks_f1": tf1,
        "tracks": {s: {**{k: v[tf0:tf1 + 1] for k, v in per[s].items()},
                       "status": "".join(status[s][tf0:tf1 + 1]), "zone": "".join(zone[s][tf0:tf1 + 1])}
                   for s in SLOTS},
        "shooting": shoot, "fuel": fuel, "alliance_fuel": alliance_fuel_t,
        "overlay": overlay_steps, "launches": launches,
    }
    if pos is not None:   # alliance views in the tracker: ADDED fields only (status and everything else unchanged)
        add, vmeta = views_fields(pos, src, tf0, tf1, max(0, ms), me, fps, warnings, fm, bspec)
        for s in SLOTS:
            frames["tracks"][s].update(add[s])
        meta["alliance_views"] = vmeta
    if src.get(TG.FILE) is not None:
        meta["hidden_places"] = {"robot_frames": len(src[TG.FILE].rows)}      # check_event: an event is made with it or without it
    from .identity_certainty import enabled as certainty_enabled

    if certainty_enabled():   # experiment 71, on by default: ADDED per-frame identity certainty (identity_certainty.py)
        from .identity_certainty import export_fields

        add, cmeta = certainty or export_fields(match_id, SLOTS, tf0, tf1, fps, OUT_DIR / match_id)
        for s in SLOTS:
            frames["tracks"][s].update(add[s])
        meta["identity_certainty"] = cmeta
    from . import headings as HEAD

    if HEAD.enabled():   # experiment 95, on unless FRC_HEADINGS=0: ADDED key "headings" (docs/headings.md); nothing else changes
        h = HEAD.export_fields(SLOTS, OUT_DIR / match_id)
        if h is not None:
            frames["headings"] = h
    return meta, frames


# ============================================================================ alliance views in the tracker
VIEW_CODE = {"red": "r", "blue": "b"}


def views_fields(pos: dict, src: dict, tf0: int, tf1: int, ms: int, me: int, fps: float,
                 warnings: list[str], fm=None, spec=None) -> tuple[dict, dict]:
    """The export's alliance-view fields (tracks.csv has pos_state: the tracker ran with FRC_VIEWS_TRACKER on).
    Per slot, added to frames.json tracks[slot]:
      pos_state  one character per frame f0..f1 (index = frame - tracks_f0, exactly as status): d field detection,
                 v seen in an alliance view only, c estimated, - no row. status is unchanged (a v frame stays "c").
      pos_view   one character per v frame of pos_state, in frame order: r red view, b blue view.
      pos_vbox   one [x0, y0, x1, y1] per v frame, in the same order: the robot's box in that alliance view, in video
                 pixels of the published 1920x1080 frame (track_views.view_boxes: the used view observation, or
                 interpolated between two at most 3 frames apart). The k-th "v" of pos_state is pos_view[k] /
                 pos_vbox[k]. Both are left out when view_positions.csv is missing (a warning says so).
    meta.json alliance_views: {"setting", "fits" {view: own | borrowed | refused | none}, "borrowed_from" {view:
    match}, "view_seen_s" {slot: seconds of v in the match window}, "vbox_frame" [w, h]}; with the tracker's strict
    mode also "used" {view: true when any observation of that view is in the final tracks} and "all_views_left_out"
    (the match was tracked with no view observation in the end). "refused": the view had no fit of its own and the
    borrowed fit (borrowed_from names it) failed the check against this match's field detections, so the view gave
    nothing."""
    from . import track_views as TV
    from .layout import STANDARD, view_box_as_broadcast
    from .side_views import base as view_base

    vp = src.get("view_positions.csv")
    obs: dict[str, list] = {s: [] for s in SLOTS}
    if vp is not None:
        for f, s, v, a, b, c2, d in zip(vp.col("frame"), vp.col("slot"), vp.col("view"), vp.col("x0"), vp.col("y0"),
                                        vp.col("x1"), vp.col("y1")):
            if s in obs and num(a) is not None and num(d) is not None:
                obs[s].append((int(float(f)), v.strip(), *view_box_as_broadcast((num(a), num(b), num(c2), num(d)), spec or STANDARD)))
    else:
        warnings.append("tracks.csv has pos_state but view_positions.csv is missing: no alliance-view boxes")
    if fm is not None and not fm.empty:   # broadcast stalls: a cut frame holds the box of the frame before the cut
        for s in SLOTS:
            last = {o[0]: o for o in obs[s]}
            for a, b in fm.cuts:
                o = last.get(a - 1)
                if o is not None:
                    obs[s] += [(f,) + o[1:] for f in range(a, b)]
            obs[s].sort(key=lambda o: o[0])
    add, seen = {}, {}
    for s in SLOTS:
        ps = "".join(pos[s][tf0:tf1 + 1])
        add[s] = {"pos_state": ps}
        vf = [tf0 + k for k, ch in enumerate(ps) if ch == "v"]
        seen[s] = round(sum(1 for f in vf if ms <= f < me and not (fm is not None and fm.in_cut(f))) / fps, 2)
        if vp is None:
            continue
        bx = TV.view_boxes(vf, obs[s])
        if any(b is None for b in bx):
            warnings.append(f"{s}: {sum(b is None for b in bx)} alliance-view frames without a view box")
        add[s]["pos_view"] = "".join(VIEW_CODE.get(b[0], "-") if b else "-" for b in bx)
        add[s]["pos_vbox"] = [[int(round(x)) for x in b[1:]] if b else None for b in bx]
    vt = ((src.get("track_report.json") or {}).get("pipeline_log") or {}).get("views_tracker") or {}
    ob = vt.get("observations") or {}
    fits, borrowed = {}, {v: (b[0] if isinstance(b, list) and b else b) for v, b in (ob.get("borrowed") or {}).items()}
    refused = set(vt.get("borrowed_fit_refused") or [])
    for n, fit in (ob.get("fits") or {}).items():
        v = view_base(n)   # "blue2" = the blue view after its camera moved (side_views.py): one entry per view
        if fits.get(v) != "own":
            fits[v] = "own" if (isinstance(fit, list) and fit and fit[0]) else (
                "refused" if v in refused else ("borrowed" if v in borrowed else "none"))
    rec = {"setting": "on", "fits": fits, "borrowed_from": borrowed, "view_seen_s": seen, "vbox_frame": [1920, 1080]}
    if "passes" in vt:   # strict mode (experiment 76 part 4): what the final tracks actually used, per view
        used = {v for s in SLOTS for o in obs[s] for v in [o[1]]}
        rec["used"] = {v: v in used for v in fits}
        last = (vt.get("passes") or [{}])[-1]
        rec["all_views_left_out"] = bool(last.get("all_views_left_out"))
    if not fits:
        rec["note"] = vt.get("skipped") or ob.get("skipped") or "no view camera fits recorded"
    return add, rec


# ============================================================================ how the fuel ranges and grades were made
def fuel_methods(tables: dict) -> dict:
    """{"range": ..., "grade": ...} as named by the fuel stage's own files (scouting_summary fuel_range_method /
    fuel_grade_method, else robot_fuel range_method / grade_method); a key is left out when no row names it, so
    matches made before these columns existed give {}."""
    out = {}
    for key, cols in (("range", (("scouting_summary", "fuel_range_method"), ("robot_fuel", "range_method"))),
                      ("grade", (("scouting_summary", "fuel_grade_method"), ("robot_fuel", "grade_method")))):
        for name, col in cols:
            v = next((r.get(col) for r in tables.get(name) or [] if isinstance(r.get(col), str) and r.get(col)), None)
            if v:
                out[key] = v
                break
    return out


# ============================================================================ possible no-shows
DOUBT_KEEP = ("slot", "team", "alliance", "period")   # keys a withheld row keeps (the rest is left out)


def doubt_slots(ids: dict, idj: dict) -> dict:
    """{slot: {"note", "reason"}} for robots that may not have played (the no-show rule's possible_no_show flag,
    track_noshow.py). identities.json "doubtful" (tracker since 14 Dec 2026) decides; for older outputs whose
    identity.json flags an alliance (alliances.<colour>.no_show.possible) without per-slot marks, the doubtful teams
    are derived the same way: every team of that alliance without a bumper read (evidence.teams_without_reads)."""
    from .track_noshow import doubt_note, doubtful_teams

    out = {}
    for s in SLOTS:
        v = ids.get(s) if isinstance(ids, dict) else None
        if isinstance(v, dict) and v.get("doubtful") and not v.get("absent"):
            al = v.get("alliance") or ("red" if s[0] == "R" else "blue")
            out[s] = {"note": v.get("doubt_note") or doubt_note(al, 1), "reason": v.get("doubt_reason") or ""}
        elif isinstance(v, dict) and v.get("absent_basis") == HIDDEN:      # on the field out of sight: no track, and not a no-show
            out[s] = {"note": v.get("absent_note") or "", "reason": v.get("note") or ""}
    for al, a in ((idj or {}).get("alliances") or {}).items():
        ns = (a or {}).get("no_show") or {}
        al_slots = [s for s in SLOTS if s[0] == al[0].upper()]
        if not ns.get("possible") or any(isinstance(ids.get(s), dict) and "doubtful" in ids[s] for s in al_slots):
            continue
        teams = ns.get("doubtful_teams") or doubtful_teams((ns.get("evidence") or {}).get("teams_without_reads") or [])
        reason = next((r for r in a.get("reasons") or [] if str(r).startswith("possible_no_show")), "")
        for s in al_slots:
            v = ids.get(s) if isinstance(ids.get(s), dict) else {}
            if v.get("absent"):
                continue
            t = v.get("team")
            if t is None or (num(str(t)) is not None and int(float(t)) in set(teams)):
                out[s] = {"note": ns.get("note") or doubt_note(al, len(teams)), "reason": reason}
    return out


def hidden_slots(doubt: dict, robots: dict, od: Path) -> list[str]:
    """Doubtful slots whose entry in no_show_checks.json says "hidden": true: the robot stood on the field unseen all match."""
    from .track_noshow import LIST_FILE, checked_doubtful

    teams = {str(e["team"]) for es in checked_doubtful(od / LIST_FILE).values() for e in es if e.get("hidden") is True}
    return [s for s in doubt if str(robots[s].get("team")) in teams]


def withhold_doubtful(tables: dict, doubt: dict) -> dict:
    """the match tables with the numbers of doubtful slots left out: their rows keep only slot, team, alliance (and
    period) plus "withheld": true. alliance_fuel gets "robots_in_doubt" per alliance and period: the part of
    robots_est credited to robots that may not have played (not handed to the others: if the robot played, they would
    be overstated)."""
    out = dict(tables)
    in_doubt: Counter = Counter()
    for r in tables.get("robot_fuel") or []:
        if r.get("slot") in doubt and isinstance(r.get("fuel_est"), (int, float)):
            in_doubt[(r.get("alliance"), r.get("period"))] += r["fuel_est"]
    for name in ("robot_summary", "scouting_summary", "robot_fuel", "shots_summary", "robot_launches"):
        if name in tables:
            out[name] = [({k: r[k] for k in DOUBT_KEEP if k in r} | {"withheld": True})
                         if r.get("slot") in doubt else r for r in tables[name]]
    if "alliance_fuel" in tables:
        als = {("red" if s[0] == "R" else "blue") for s in doubt}
        out["alliance_fuel"] = [(r | {"robots_in_doubt": in_doubt.get((r.get("alliance"), r.get("period")), 0)})
                                if r.get("alliance") in als else r for r in tables["alliance_fuel"]]
    return out


def without_fuel(tables: dict, fell: dict) -> dict:
    """The match tables without the fuel of the alliances whose score bar was lost for good during the match (fuel_report.json bar_fell_back):
    {alliance: {"frame", "had", "auto_ok"}}. The auto numbers stay when it happened later. Attempts, distance and the like stay."""
    keep = ("fuel_range_method",)

    def bare(r: dict, name: str) -> dict:
        x = fell.get(r.get("alliance"))
        if not x or r.get("absent") or r.get("withheld") or (r.get("period") == "auto" and x["auto_ok"]):
            return r
        gone = [k for k in r if k not in keep and ("fuel" in k or k.startswith("share") or k in ("confidence", "confidence_reason", "counter_balls", "alliance_counted",
                                                   "robots_est", "robots_in_doubt") or k.startswith(("human_player", "unattributed")))]
        if name == "scouting_summary" and x["auto_ok"]:
            gone = [k for k in gone if not k.startswith("auto_")]
        return {**r, **{k: None for k in gone}, "fuel_not_known": True}

    return {**tables, **{t: [bare(r, t) for r in tables[t]] for t in ("robot_fuel", "scouting_summary", "alliance_fuel") if t in tables}}


# ============================================================================ autonomous period
START_SEEN_S = 0.5     # a robot's starting place is given when the field is shown by then: it has hardly moved
AUTO_MIN_STEP_S = 0.5      # zone visits / shooting gaps shorter than this are merged into their neighbours
SPEED_DEADBAND = 0.15      # m/s, as track_report.SPEED_DEADBAND (robot_summary.csv distance definition)


def own_xy(x: float, y: float, alliance: str) -> tuple[float, float]:
    """Field (blue-origin) metres -> the "own alliance" frame. The REBUILT field is point-symmetric (180 degree
    rotation about the field centre: red/blue towers, depots, outposts and AprilTags map onto each other under
    (x, y) -> (L - x, W - y), not under a mirror), so a blue robot's position is rotated into the red frame.
    In this frame the robot's own alliance wall is at x = L, its outpost on the near side (y ~ 7.4 m) and its
    depot on the far side (y ~ 2.1 m)."""
    if alliance == "blue":
        return G.FIELD_LENGTH - x, G.FIELD_WIDTH - y
    return x, y


def lane_of(y_own: float) -> str:
    """Lateral lane in the own frame: which field element the robot is in line with."""
    hub_half = G.HUB_SIZE / 2
    if y_own > G.FIELD_WIDTH - G.TRENCH_INNER_Y:
        return "outpost_trench"
    if y_own > G.CENTER_Y + hub_half:
        return "outpost_bump"
    if y_own >= G.CENTER_Y - hub_half:
        return "hub"
    if y_own >= G.TRENCH_INNER_Y:
        return "depot_bump"
    return "depot_trench"


def own_zone(zone_name: str, alliance: str) -> str:
    if zone_name in ("neutral_zone", "outside"):
        return {"neutral_zone": "neutral", "outside": "outside"}[zone_name]
    own = zone_name.startswith(alliance)
    return ("own_" if own else "opp_") + ("az" if zone_name.endswith("alliance_zone") else "band")


def _merge_short(runs: list[list], min_len: int) -> list[list]:
    """runs [[start, end, key], ...] (contiguous): drop runs shorter than min_len, extending their neighbours."""
    if not runs:
        return runs
    keep = [r[:] for r in runs if r[1] - r[0] >= min_len] or [max(runs, key=lambda r: r[1] - r[0])[:]]
    out = []
    for r in keep:
        if out and out[-1][2] == r[2]:
            out[-1][1] = r[1]
        else:
            out.append(r)
    out[0][0] = runs[0][0]
    for a, b in zip(out, out[1:]):      # close the gaps left by dropped runs (split in the middle)
        mid = (a[1] + b[0]) // 2
        a[1], b[0] = mid, mid
    out[-1][1] = runs[-1][1]
    return out


def auto_section(per, status, zone, alliance, team_of, shoot, launches, tables, ovd, ev, fps, n,
                 false_slots, cut=None) -> dict | None:
    """Facts about each robot's autonomous routine (all in metres / seconds; the dashboard words and converts
    them). The auto window is the overlay's 'auto' phase (frames a0 .. a1 - 1)."""
    phase = ovd.get("phase") or []
    auto_frames = [f for f, p in enumerate(phase) if p == "auto"]
    if auto_frames:
        a0 = auto_frames[0]
        a1 = a0
        while a1 < n and phase[a1] == "auto":
            a1 += 1
        source = "overlay.csv phase == 'auto'"
    elif ev.get("match_start") is not None and ev.get("auto_end") is not None:
        a0, a1, source = max(0, ev["match_start"]), ev["auto_end"], "overlay_summary.json match_start .. auto_end"
    else:
        return None
    if (ev.get("match_start") or 0) < 0:   # the video starts during auto: the start of auto is not on video
        source += f"; the video starts {-ev['match_start']} frames after the match start (auto seen in part)"
    tele = ev.get("teleop_start")
    step = max(1, round(fps / PATH_HZ))
    min_len = max(1, round(AUTO_MIN_STEP_S * fps))
    rf = {(r.get("slot"), r.get("period")): r for r in tables.get("robot_fuel", [])}
    hub = {"red": G.HUB_RED, "blue": G.HUB_BLUE}
    L = G.FIELD_LENGTH
    zb = G.zone_bounds()
    la_rows = []
    if launches:
        F = launches["fields"]
        la_rows = [dict(zip(F, r)) for r in launches["rows"]]
    # the first frame with a picture of the field, against the match start: the video may begin later, or the broadcast may still show something
    # else (stalls.no_picture and the like). Nobody saw where a robot stood then, and the first place seen later is not its start
    ms = ev.get("match_start")
    ms = a0 if ms is None else ms
    shown = max(ms, 0)
    for a, b in (cut.unseen if cut is not None else ()):
        shown = b if a <= shown < b else shown
    not_shown = (min(shown, a1) - ms) / fps
    robots = {}
    for s in SLOTS:
        d, al = per[s], alliance[s]
        frames = [f for f in range(a0, min(a1, n)) if d["x"][f] is not None and d["y"][f] is not None]
        if cut is not None and not cut.empty:   # broadcast stalls: cut frames are not match time
            frames = [f for f in frames if not cut.in_cut(f)]
        if not frames:
            robots[s] = {"slot": s, "team": team_of[s], "alliance": al, "has_track": False}
            continue
        st = [status[s][f] for f in frames]
        det = [c == "d" for c in st]
        nfr = len(frames)
        # 10 Hz path (field frame; the page rotates blue robots into the own frame)
        px, py, pc = [], [], []
        for f in range(a0, a1, step):
            if f < n and d["x"][f] is not None:
                px.append(round(d["x"][f], 2)), py.append(round(d["y"][f], 2)), pc.append(status[s][f])
            else:
                px.append(None), py.append(None), pc.append("-")
        # coasted runs (seconds from auto start)
        coast_runs, cur = [], None
        for f, c in zip(frames, st):
            if c != "d":
                if cur and cur[1] == f:
                    cur[1] = f + 1
                else:
                    cur = [f, f + 1]
                    coast_runs.append(cur)
        longest = max((b - a for a, b in coast_runs), default=0)
        first_det = next((f for f, c in zip(frames, st) if c == "d"), None)
        # distance (robot_summary.csv definition: smoothed speed integrated above the deadband)
        dist = sum(d["sp"][f] for f in frames if d["sp"][f] is not None and d["sp"][f] > SPEED_DEADBAND) / fps
        # own-frame positions, depth from own wall, lanes
        own = [own_xy(d["x"][f], d["y"][f], al) for f in frames]
        depth = [L - x for x, _ in own]
        kmax = max(range(nfr), key=lambda k: depth[k])
        # zone sequence (own-relative), short visits merged
        zr = []
        for k, f in enumerate(frames):
            z = own_zone(ZONES[int(zone[s][f])] if zone[s][f] != "-" else "outside", al)
            if zr and zr[-1][2] == z and zr[-1][1] == k:
                zr[-1][1] = k + 1
            else:
                zr.append([k, k + 1, z])
        zr = _merge_short(zr, min_len)
        zones_out = []
        for k0, k1, z in zr:
            ys = sorted(y for _, y in own[k0:k1])
            zones_out.append({"zone": z, "t0": round((frames[k0] - a0) / fps, 2), "t1": round((frames[k1 - 1] + 1 - a0) / fps, 2),
                              "lane": lane_of(ys[len(ys) // 2]),
                              "det": round(sum(det[k0:k1]) / (k1 - k0), 2)})
        # shooting bursts inside auto (shooting.csv flags), short gaps merged
        bursts = []
        if shoot is not None:
            sh = shoot[s]
            runs_, cur = [], None
            for f in range(a0, min(a1, n)):
                if sh[f] == "1":
                    if cur and f - cur[1] <= min_len:
                        cur[1] = f + 1
                    else:
                        cur = [f, f + 1]
                        runs_.append(cur)
            hx, hy = hub[al]
            for b0, b1 in runs_:
                pts = [(d["x"][f], d["y"][f], status[s][f]) for f in range(b0, b1) if d["x"][f] is not None]
                if not pts:
                    continue
                mx = sum(p[0] for p in pts) / len(pts)
                my = sum(p[1] for p in pts) / len(pts)
                ox, oy = own_xy(mx, my, al)
                zname = next((k for k, (lo, hi) in zb.items() if lo <= mx < hi), "outside")
                mine = [r for r in la_rows if r.get("slot") == s and r.get("launch_frame") is not None
                        and b0 - min_len <= r["launch_frame"] < b1 + min_len]
                bursts.append({"t0": round((b0 - a0) / fps, 2), "t1": round((b1 - a0) / fps, 2),
                               "x": round(mx, 2), "y": round(my, 2), "lane": lane_of(oy),
                               "zone": own_zone(zname, al), "depth_m": round(L - ox, 2),
                               "hub_dist_m": round(math.hypot(mx - hx, my - hy), 2),
                               "det": round(sum(p[2] == "d" for p in pts) / len(pts), 2),
                               "launches": len(mine),
                               "hub_launches": sum(1 for r in mine if r.get("target") == "own_hub")})
        # launches attributed to this robot in auto, at the robot's tracked position at the launch frame
        lpts = []
        for r in la_rows:
            lf = r.get("launch_frame")
            if r.get("slot") == s and lf is not None and a0 <= lf < a1 and d["x"][lf] is not None:
                lpts.append([round((lf - a0) / fps, 2), round(d["x"][lf], 2), round(d["y"][lf], 2),
                             r.get("target") or "unknown", status[s][lf]])
        fr = rf.get((s, "auto")) or {}
        sx, sy = own[0]
        no_start = {"x": None, "y": None, "status": "-", "lane": None, "depth_m": None, "zone": None}
        ex, ey = own[-1]
        robots[s] = {
            "slot": s, "team": team_of[s], "alliance": al, "has_track": True,
            "path": {"f0": a0, "step": step, "x": px, "y": py, "status": "".join(pc)},
            "detected_frac": round(sum(det) / nfr, 3),
            "first_detected_s": None if first_det is None else round((first_det - a0) / fps, 2),
            "longest_gap_s": round(longest / fps, 2),
            "coasted_s": [[round((a - a0) / fps, 2), round((b - a0) / fps, 2)] for a, b in coast_runs],
            "start": {"x": d["x"][frames[0]], "y": d["y"][frames[0]], "status": st[0], "lane": lane_of(sy),
                      "depth_m": round(L - sx, 2), "zone": zones_out[0]["zone"] if zones_out else None} if not_shown <= START_SEEN_S and L - sx <= L / 2
            # every robot starts on its own side: the other half is a guess, or another robot taken for this one
            else no_start | ({"not_shown_s": round(not_shown, 2)} if not_shown > START_SEEN_S else {"other_half": True}),
            "end": {"x": d["x"][frames[-1]], "y": d["y"][frames[-1]], "status": st[-1], "lane": lane_of(ey),
                    "depth_m": round(L - ex, 2), "zone": zones_out[-1]["zone"] if zones_out else None},
            "furthest": {"depth_m": round(depth[kmax], 2), "t": round((frames[kmax] - a0) / fps, 2),
                         "status": st[kmax], "lane": lane_of(own[kmax][1])},
            "distance_m": round(dist, 2),
            "zones": zones_out, "bursts": bursts, "launches": lpts,
            "launches_false": s in false_slots,
            "fuel": ({k: fr.get(k) for k in ("fuel_est", "fuel_low", "fuel_high", "confidence", "confidence_reason",
                                              "seconds_shooting", "hub_launches_detected", "start_frame", "end_frame")}
                     if fr else None),
        }
    return {
        "a0": a0, "a1": a1, "teleop_start": tele, "fps": fps, "duration_s": round((a1 - a0) / fps, 2),
        "source": source,
        "own_frame": "blue positions rotated 180 degrees about the field centre into the red frame "
                     "(point-symmetric field): own wall at x = length, outpost on the near side",
        "lanes_m": {"trench_inner_y": round(G.TRENCH_INNER_Y, 3), "hub_half": round(G.HUB_SIZE / 2, 3),
                    "starting_line_depth": round(G.ALLIANCE_ZONE_DEPTH, 3)},
        "fuel_note": "auto fuel = robot_fuel.csv period 'auto' (launch time in auto or the disabled transition)",
        "robots": robots,
    }


def write_json(path: Path, obj) -> int:
    data = json.dumps(clean_json(obj), separators=(",", ":"), allow_nan=False).encode()
    path.write_bytes(data)
    return len(data)


def swap_in(tmp: Path, final: Path) -> None:
    old = final.with_name(f".{final.name}.old-{os.getpid()}")
    if final.exists():
        final.rename(old)
    tmp.rename(final)
    if old.exists():
        shutil.rmtree(old)


@TM.part("reading the match's files")
def export_match(match_id: str, retries: int, wait: float, tba_events: dict | None = None,
                 yt: YouTubeTitles | None = None) -> dict:
    t0 = time.time()
    for attempt in range(retries + 1):
        src, sig = load_sources(match_id, retries, wait)
        changed = signatures_unchanged(match_id, sig)
        if not changed:
            break
        if attempt == retries:
            raise Unstable(f"{match_id}: {', '.join(changed)} kept changing while reading")
        print(f"  {match_id}: {', '.join(changed)} changed during the export; re-reading in {wait:.0f} s", flush=True)
        time.sleep(wait)
    TM.mark("putting the match together")
    meta, frames = build(match_id, src, sig, tba_events, yt)
    del src
    # records cover the match only (match_window.py: start of autonomous to the buzzer); the same function trims
    # already-published matches in place, so both come out the same
    from .match_window import match_trim, not_applied
    meta, frames, win = match_trim(meta, frames)
    if not win["applied"]:
        meta = not_applied(meta, win["reason"])
    from . import not_shown as NS      # a part of the match the broadcast did not show at all: not known, not 0

    meta, frames, _ = NS.apply(meta, frames)
    TM.mark("writing the site's files")
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DASH_DIR / f".{match_id}.tmp-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    nb = write_json(tmp / "frames.json", frames) + write_json(tmp / "meta.json", meta)
    swap_in(tmp, DASH_DIR / match_id)
    return {"match": match_id, "bytes": nb, "seconds": round(time.time() - t0, 1), "warnings": meta["warnings"],
            "tba_status": meta.get("tba_status"), "youtube": meta.get("youtube")}


def fetch_tba(match_ids: list[str], client) -> dict:
    """For every event named by the matches' match.json: fetch (or read from the cache) the TBA data, write
    data/dashboard/tba/<event>.json and return {event_key: {"raw", "status", "fetched_at"}}. Never raises for TBA
    problems: an event without data gets a file saying why."""
    eks = set()
    for m in match_ids:
        try:
            info = load_match_info(m)
        except (OSError, json.JSONDecodeError):
            continue
        mk = TBA.match_key_for(m, info)
        ek = info.get("event_key") if isinstance(info.get("event_key"), str) else (mk.split("_")[0] if mk else None)
        if ek and TBA.EVENT_KEY_RE.match(ek):
            eks.add(ek)
    out = {}
    if not eks:
        return out
    TBA_DASH_DIR.mkdir(parents=True, exist_ok=True)
    for ek in sorted(eks):
        n0 = len(client.log) if client else 0
        raw = TBA.fetch_event(client, ek)
        log = client.log[n0:] if client else []
        view = TBA.event_view(raw, ek, log, client.key_problem if client else "TBA disabled (--no-tba)")
        tmp = TBA_DASH_DIR / f".{ek}.json.tmp-{os.getpid()}"
        write_json(tmp, view)
        tmp.replace(TBA_DASH_DIR / f"{ek}.json")
        out[ek] = {"raw": raw, "status": view["status"], "fetched_at": view["fetched_at"]}
        for e in log:
            print(f"  TBA {e['path']}: {e['source']}" + (f" ({e['error']})" if e["error"] else ""), flush=True)
        print(f"TBA {ek}: {view['status']}", flush=True)
    return out


def not_shown(match_id: str, table: dict) -> list[str]:
    """Alliances of a match whose human player's throws no camera shows, from throws_not_shown.json: for matches exported before meta.json said so itself."""
    ev, _, m = match_id.partition("_")
    return [al for al in ("red", "blue") if (x := table.get(ev, {}).get(al)) and (x["matches"] == "all" or m in x["matches"])]


def offseason_keys(ek: str, matches: list[dict]) -> dict:
    """index.json events[<event>] of an off-season event: "offseason", and "unofficial_teams", the demo numbers among its teams. Nothing for any other event."""
    from .offseason import not_official

    if not after_season(ek):
        return {}
    return {"offseason": True, "unofficial_teams": sorted({int(t) for m in matches if m["event_key"] == ek for t in m["teams"].values() if not_official(t)})}


def write_index() -> dict:
    dark = json.loads((Path(__file__).parent / "throws_not_shown.json").read_text())["events"]
    matches, team_index, eks = [], {}, set()
    for d in sorted(DASH_DIR.iterdir()) if DASH_DIR.exists() else []:
        mp = d / "meta.json"
        if d.name.startswith(".") or not mp.exists():
            continue
        try:
            m = json.loads(mp.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if event_excluded(m.get("event_key")):   # offseason event (config.event_excluded): not listed
            continue
        robots = m.get("robots", {})
        tba = m.get("tba") or {}
        matches.append({"id": m["id"], **({"offseason": True} if after_season(m.get("event_key")) else {}), **({"partial": m["partial"]["reason"]} if m.get("partial") else {}), "fps": m.get("fps"), "frames": m.get("frames"),
                        "exported_at": m.get("exported_at"), "has_video": bool(m.get("video")),
                        "youtube_id": (m.get("youtube") or {}).get("id"),
                        "warnings": len(m.get("warnings", [])),
                        "teams": {s: r.get("team") for s, r in robots.items()},
                        "event_key": m.get("event_key"), "tba_match_key": m.get("tba_match_key"),
                        "tba_label": tba.get("label"),
                        # the match's own word, else the table's (not for an alliance whose throws the match says are shown in part); the sentence stands once, in "notes"
                        **({"human_throws_not_shown": t} if (t := list(m.get("human_throws_not_shown") or [x for x in not_shown(m["id"], dark) if x not in m.get("human_throws_partly_shown", {})])) else {})})
        if m.get("event_key"):
            eks.add(m["event_key"])
        for s, r in robots.items():
            if r.get("team"):
                team_index.setdefault(r["team"], []).append({"match": m["id"], "slot": s, "alliance": r.get("alliance")})
    events = {}
    for ek in sorted(eks):     # TBA event summaries (the page loads the full file tba/<event>.json)
        try:
            v = json.loads((TBA_DASH_DIR / f"{ek}.json").read_text())
        except (OSError, json.JSONDecodeError):
            v = {}
        e = v.get("event") or {}
        events[ek] = {"file": f"tba/{ek}.json" if v else None, "ok": bool(v.get("ok")), "status": v.get("status"),
                      "name": e.get("name"), "short_name": e.get("short_name"), "year": e.get("year") or TBA.year_of(ek),
                      "start_date": e.get("start_date"), "end_date": e.get("end_date"), **offseason_keys(ek, matches)}
    idx = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "matches": matches,
           "teams": dict(sorted(team_index.items(), key=lambda kv: (-len(kv[1]), int(kv[0]) if kv[0].isdigit() else 0))),
           "events": events}
    if any("human_throws_not_shown" in x for x in matches):
        idx["notes"] = {"human_throws_not_shown": THROWS_NOTE_INDEX}
    try:  # home page aggregate (dashboard_season.py), written before the index that names its version; optional
        from .dashboard_season import write_season
        s = write_season(DASH_DIR)
        idx["season"] = {"file": s["file"], "version": s["version"]}
        if s.get("matches_file"):   # per-match figures for the event / team pages (added key)
            idx["season_matches"] = {"file": s["matches_file"]["file"], "version": s["matches_file"]["version"]}
    except Exception as e:  # noqa: BLE001 - never let it stop the index
        print(f"season.json not written ({type(e).__name__}: {e}); the index is written without it", flush=True)
    # robot photo library for the "Training data" page (written by dashboard_library.py; optional, added key): the
    # page asks for library/index.json?v=<its content hash>, so a new library export is a new URL
    lib = DASH_DIR / "library" / "index.json"
    if lib.is_file():
        try:
            lv = json.loads(lib.read_text()).get("version")
            if lv:
                idx["library"] = {"file": "library/index.json", "version": lv}
        except (OSError, json.JSONDecodeError) as e:
            print(f"library/index.json unreadable ({e}); the index is written without it", flush=True)
    # season robot types for the match page's 3D field view (written by dashboard_replay3d.py; optional, added key):
    # the page asks for replay3d/team_types.json?v=<its content hash>
    try:
        from .dashboard_replay3d import index_entry
        tt = index_entry(DASH_DIR)
        if tt:
            idx["team_types"] = tt
    except Exception as e:  # noqa: BLE001 - never let it stop the index
        print(f"replay3d/team_types.json not listed ({type(e).__name__}: {e}); the index is written without it", flush=True)
    tmp = DASH_DIR / f".index.json.tmp-{os.getpid()}"
    write_json(tmp, idx)
    tmp.replace(DASH_DIR / "index.json")
    return idx


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--match", action="append", help="match id (repeatable); default: every match in data/out")
    ap.add_argument("--retries", type=int, default=6, help="retries when a source file looks half-written")
    ap.add_argument("--wait", type=float, default=10.0, help="seconds between retries")
    TBA.add_client_args(ap)
    g = ap.add_argument_group("YouTube (the page's video player)")
    g.add_argument("--youtube-offline", action="store_true",
                   help="use only cached YouTube titles (data/youtube/oembed.json); no title lookups")
    g.add_argument("--no-youtube", action="store_true", help="do not pick a YouTube video (the page then uses the "
                   "local file or a virtual clock)")
    a = ap.parse_args(argv)
    if not a.match:
        for mid, missing in incomplete_matches().items():
            print(f"{mid}: skipped, not analysed far enough for the dashboard (no {missing} yet)", flush=True)
    matches = a.match or discover_matches()
    off = [m for m in matches if match_excluded(m)]   # offseason events (config.event_excluded)
    if off:
        print(f"skipped {len(off)} matches of offseason events (config.OFFSEASON_EVENTS names the ones that are used): "
              + " ".join(off), flush=True)
        matches = [m for m in matches if m not in off]
    if not matches:
        print("no matches with tracks.csv and overlay.csv under data/out")
        return 1
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DASH_DIR / f".field.json.tmp-{os.getpid()}"
    write_json(tmp, field_json())
    tmp.replace(DASH_DIR / "field.json")
    incomplete = incomplete_matches()
    skip = [m for m in matches if m in incomplete]
    for m in skip:
        print(f"{m}: NOT exported, no {incomplete[m]} yet (needed by every view); the previous export, if any, is kept",
              flush=True)
    matches = [m for m in matches if m not in incomplete]
    tba_events = fetch_tba(matches, TBA.client_from_args(a))
    yt = None if a.no_youtube else YouTubeTitles(offline=a.youtube_offline)
    failed = list(skip)
    for m in matches:
        print(f"{m}: exporting", flush=True)
        try:
            r = export_match(m, a.retries, a.wait, tba_events, yt)
            y = r.get("youtube")
            print(f"{m}: {r['bytes'] / 1e6:.2f} MB in {r['seconds']} s; TBA: {r['tba_status']}; YouTube: "
                  + (f"{y['id']} ({y['rule']})" if y else "none"), flush=True)
            for w in r["warnings"]:
                print(f"  warning: {w}", flush=True)
        except (Unstable, FileNotFoundError) as e:
            failed.append(m)
            print(f"{m}: NOT exported ({e}); the previous export, if any, is kept", flush=True)
    if yt:
        for line in yt.log:
            print(f"  {line}", flush=True)
        yt.save()
    idx = write_index()
    print(f"index: {len(idx['matches'])} matches, {len(idx['teams'])} teams -> {DASH_DIR / 'index.json'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
