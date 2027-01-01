"""Shared constants and paths. Every module imports from here; do not duplicate these.

Broadcast layout of the 1920x1080 "Full Field" match video:
  - top half:    one fixed wide-angle camera on the whole field
  - bottom half: a close-up camera on each alliance's hub (red left, blue right)
  - overlay:     score bar, timer, team numbers, fuel counters drawn over the bottom views
Rects are (x0, y0, x1, y1) in full-frame pixels, x1/y1 exclusive.
"""
import json
import os
from fractions import Fraction
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"          # symlink to data.nosync (kept out of iCloud sync)
# Opt-in staging overrides (unset = the defaults below, unchanged): FRC_OUT_DIR / FRC_WORK_DIR redirect the
# per-match output and work folders (e.g. to trial a new detector without touching data/out). Keep them inside the
# project tree (some reports store paths relative to PROJECT_ROOT). FRC_VIDEO_DIR redirects the local video folder.
# FRC_NAS_DIR (read at call time): a read-only tree "<root>/<event_key> - <name>/<tba_match_key>.<ext>" (the NAS match
# video archive) searched by video_path() when the local video folder has no file for a full TBA match key.
# FRC_SHARE_DIR: the NAS share that holds it as "FRC <year> Match Videos" (default ~/nas/Backup); only the batch looks there when FRC_NAS_DIR is unset.
VIDEO_DIR = Path(os.environ.get("FRC_VIDEO_DIR") or DATA_DIR / "videos")
OUT_DIR = Path(os.environ.get("FRC_OUT_DIR") or DATA_DIR / "out")     # final per-match outputs:  out/<match_id>/...
WORK_DIR = Path(os.environ.get("FRC_WORK_DIR") or DATA_DIR / "work")  # scratch: frames, debug images, training sets, weights

FRAME_W, FRAME_H = 1920, 1080
# Frame rate of the match being processed. Broadcast videos differ (qm31 is 30/1, qm27 is 30000/1001), so this
# is set per match by use_match(match_id) at the start of every stage (cli.run_stage and each module's run()).
# Modules read it at call time as `cfg.FPS` (from . import config as cfg), never copy it at import time.
# Frame-count constants elsewhere (windows of N frames) are left in frames: a 0.1% rate difference is immaterial.
FPS = 30.0
_FPS_CACHE: dict[str, Fraction] = {}

FIELD_VIEW = (0, 0, 1920, 540)            # wide-angle full-field camera
RED_HUB_VIEW = (0, 545, 955, 1080)        # approximate; refine if you need it exactly
BLUE_HUB_VIEW = (965, 545, 1920, 1080)

DEFAULT_MATCH_ID = "qm31"


VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".mov")   # first existing one wins
ANALYSIS_FPS_MAX = 45.0   # videos faster than this are read at every k-th frame (see video_frame_step)
_STEP_CACHE: dict[str, int] = {}


def video_path(match_id: str = DEFAULT_MATCH_ID) -> Path:
    """data/videos/<match>.webm, or .mp4/.mkv/.mov when that exists instead; else the NAS archive file when
    FRC_NAS_DIR is set (nas_video_path); else the .webm path, so error messages name the expected file."""
    for ext in VIDEO_EXTS:
        p = VIDEO_DIR / f"{match_id}{ext}"
        if p.exists():
            return p
    nas = nas_video_path(match_id)
    if nas is not None:
        return nas
    return VIDEO_DIR / f"{match_id}.webm"


_NAS_CACHE: dict[tuple[str, str], Path] = {}


def nas_video_path(match_id: str, root: str | Path | None = None) -> Path | None:
    """The match's video in the NAS archive (FRC_NAS_DIR, or `root`), found by its full TBA match key
    (<event_key>_<short key>) as <root>/<event_key> - */<match key>.<ext> (or <root>/<event_key>/...). None when no root
    is set, the id is not a full match key, or no file exists. Only reads (directory listing, stat)."""
    root = root if root is not None else os.environ.get("FRC_NAS_DIR")
    if not root or "_" not in match_id:
        return None
    key = (str(root), match_id)
    if key in _NAS_CACHE and _NAS_CACHE[key].exists():
        return _NAS_CACHE[key]
    ek = match_id.split("_", 1)[0]
    r = Path(root)
    try:
        folders = [d for d in r.iterdir() if d.is_dir() and (d.name == ek or d.name.startswith(ek + " - "))]
    except OSError:
        return None
    for d in sorted(folders):
        for ext in VIDEO_EXTS:
            p = d / f"{match_id}{ext}"
            if p.exists():
                _NAS_CACHE[key] = p
                return p
    return None


def out_dir(match_id: str = DEFAULT_MATCH_ID) -> Path:
    d = OUT_DIR / match_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def work_dir(match_id: str = DEFAULT_MATCH_ID, name: str = "") -> Path:
    d = WORK_DIR / match_id / name if name else WORK_DIR / match_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_atomic(path: Path, text: str) -> None:
    """The file with this text, whole or not at all: other matches' processes read it meanwhile, and one that exists counts as finished."""
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text(text)
    os.replace(tmp, path)


def native_fps_fraction(match_id: str) -> Fraction:
    """Exact frame rate of the video file (e.g. 30/1, 30000/1001, 60/1), from the container via OpenCV. When the video is gone:
    the rate the batch noted in the match's status.json."""
    key = "native:" + match_id
    if key not in _FPS_CACHE:
        import cv2

        noted = None if video_path(match_id).exists() else _noted_fps(match_id)
        if noted:
            usual = [Fraction(n, d) for n, d in ((24, 1), (25, 1), (30, 1), (50, 1), (60, 1))] + [Fraction(n * 1000, 1001) for n in (24, 30, 60)]
            near = min(usual, key=lambda x: abs(float(x) - noted))         # noted with four decimals: 29.97 is 30000/1001
            _FPS_CACHE[key] = near if abs(float(near) - noted) < 2e-4 else Fraction(noted).limit_denominator(1001)
            return _FPS_CACHE[key]
        from .video import open_video

        cap = open_video(video_path(match_id))
        r = cap.get(cv2.CAP_PROP_FPS)
        cap.release()
        if not r or r <= 0:
            raise RuntimeError(f"cannot read the frame rate of {video_path(match_id)}")
        _FPS_CACHE[key] = Fraction(r).limit_denominator(1001)
    return _FPS_CACHE[key]


def _noted_fps(match_id: str) -> float | None:
    try:
        return json.loads((OUT_DIR / match_id / "status.json").read_text())["info"]["video"]["native_fps"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def video_frame_step(match_id: str) -> int:
    """Read every k-th frame of the file (the ONE place that decides it; video.py applies it, every stage sees only
    the kept frames). Recorded per match as "video_frame_step" in match.json; when absent it is derived from the
    file: 1 up to ANALYSIS_FPS_MAX (30 / 29.97 / 29.75 fps), else round(native fps / 30) (60 fps -> 2). Nothing in
    the analysis needs more than 30 fps. Frame numbers in every output are analysis frames: native frame = frame * k,
    time = frame / FPS with FPS = native fps / k."""
    if match_id not in _STEP_CACHE:
        k = load_match_info(match_id).get("video_frame_step")
        if k is None:
            r = float(native_fps_fraction(match_id))
            k = 1 if r <= ANALYSIS_FPS_MAX else max(1, round(r / 30.0))
        k = int(k)
        if k < 1:
            raise ValueError(f"video_frame_step must be >= 1 (match {match_id})")
        _STEP_CACHE[match_id] = k
    return _STEP_CACHE[match_id]


def match_fps_fraction(match_id: str) -> Fraction:
    """Analysis frame rate of the match: the video's frame rate (e.g. 30/1 or 30000/1001) divided by
    video_frame_step (60/1 read at every 2nd frame -> 30/1)."""
    if match_id not in _FPS_CACHE:
        _FPS_CACHE[match_id] = native_fps_fraction(match_id) / video_frame_step(match_id)
    return _FPS_CACHE[match_id]


def use_match(match_id: str) -> float:
    """Set FPS to this match's video frame rate (see FPS above) and return it."""
    global FPS
    from .seasons import check_match

    check_match(match_id)
    FPS = float(match_fps_fraction(match_id))
    return FPS


def rule_fps(fps: float) -> float:
    """The rate for a rule given in seconds: 30 for the usual videos (29.6 to 30), on which the rules were measured in frames, else the rate itself (25)."""
    return 30.0 if abs(fps - 30.0) < 1.0 else float(fps)


def match_info_path(match_id: str) -> Path:
    return OUT_DIR / match_id / "match.json"


def load_match_info(match_id: str) -> dict:
    """Per-match hand-made input data/out/<match>/match.json (optional; {} when missing). Keys:
      teams           {"red": [t1, t2, t3], "blue": [...]} in score-bar station order, from the match schedule.
                      Checked against the score-bar read; used when given.
      official        {"red": {"auto": n, "teleop": n}, "blue": {...}}: FUEL from the results screen (optional).
      calibration_from  match id whose calibration.json is reused (same fixed camera); checked automatically.
      slot_teams      {"R1": team, ...} (optional): pins which slot name each team gets (track.py); needed when
                      slot-keyed hand inputs (shots/truth.json, fuel/eye_checks.json) exist.
      event_key       TBA event key, e.g. "2026onham2" (optional; read only by dashboard_export / tba.py): TBA
                      links and official results. The TBA match key is <event_key>_<match id> unless
                      tba_match_key gives it. `python -m frc_vision_scout.tba match-input <event> <match>` writes
                      teams / official / event_key from TBA.
    """
    p = match_info_path(match_id)
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    return {k: v for k, v in d.items() if not k.startswith("_")}


# ---------------------------------------------------------------------------- which events are used (2026-12-08)
# Offseason (and preseason) events are left out of batch runs, the dashboard index / season files and data sets:
# bumper colours and team numbers only hold at official in-season events. The event type comes from the cached TBA
# files in data/tba (event__<event>.json, else events__<year>__simple.json); nothing is fetched. An event whose type
# is not cached counts as in-season. FRC_INCLUDE_OFFSEASON=1 includes them again (archived site files and data:
# data/archive_offseason_20261208/).
# Since 1 Jan 2027 the events of OFFSEASON_EVENTS are used all the same, by name and no others: they are read with the looser rules of
# offseason.py. They and anything FRC_INCLUDE_OFFSEASON lets in carry "offseason" in what is written about them and stay out of every season
# total, ranking and rating (after_season).
EXCLUDED_EVENT_TYPES = {99: "Offseason", 100: "Preseason"}   # TBA event_type codes
OFFSEASON_EVENTS = ("2026cc", "2026iri", "2026onham1", "2026onham2", "2026onsca", "2026onsca1")


def include_offseason() -> bool:
    return os.environ.get("FRC_INCLUDE_OFFSEASON", "").strip().lower() in ("1", "true", "yes", "on")


_EVENT_TYPES: dict[str, int | None] = {}


def event_type(event_key: str) -> int | None:
    """TBA event_type of an event from the on-disk TBA cache; None when no cached file has it."""
    if event_key not in _EVENT_TYPES:
        _EVENT_TYPES[event_key] = None
        for name in (f"event__{event_key}.json", f"events__{event_key[:4]}__simple.json"):
            try:
                d = json.loads((DATA_DIR / "tba" / name).read_text())
            except (OSError, ValueError):
                continue
            d = d.get("data", d) if isinstance(d, dict) else d
            hit = [e for e in (d if isinstance(d, list) else [d]) if isinstance(e, dict) and e.get("key") == event_key]
            if hit and isinstance(hit[0].get("event_type"), int):
                _EVENT_TYPES[event_key] = hit[0]["event_type"]
                break
    return _EVENT_TYPES[event_key]


def event_excluded(event_key: str | None) -> bool:
    """True for an offseason / preseason event (see EXCLUDED_EVENT_TYPES) that is not one of OFFSEASON_EVENTS, unless FRC_INCLUDE_OFFSEASON is set."""
    return bool(event_key) and event_key not in OFFSEASON_EVENTS and not include_offseason() and event_type(event_key) in EXCLUDED_EVENT_TYPES


def event_of_match(match_id: str) -> str | None:
    """The TBA key prefix of a match id (2026onsca_qm21), or match.json "event_key" for a short local id (qm27)."""
    if "_" in match_id:
        return match_id.split("_", 1)[0] or None
    try:
        ek = load_match_info(match_id).get("event_key")
    except (OSError, ValueError):
        return None
    return ek if isinstance(ek, str) else None


def match_excluded(match_id: str) -> bool:
    """event_excluded() for a match id."""
    return event_excluded(event_of_match(match_id))


def offseason_event(event_key: str | None) -> bool:
    """One of the off-season events that are used (OFFSEASON_EVENTS). Goes by the name alone, so that no missing file in the TBA cache turns it off."""
    return event_key in OFFSEASON_EVENTS


def offseason_match(match_id: str) -> bool:
    """offseason_event() for a match id: the looser rules of offseason.py count for it."""
    return offseason_event(event_of_match(match_id))


def after_season(event_key: str | None) -> bool:
    """Not one of the season's events: OFFSEASON_EVENTS, and whatever FRC_INCLUDE_OFFSEASON lets in. Such an event is in no total of the season."""
    return bool(event_key) and (offseason_event(event_key) or event_type(event_key) in EXCLUDED_EVENT_TYPES)
