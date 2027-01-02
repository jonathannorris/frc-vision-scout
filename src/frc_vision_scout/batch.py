"""Batch runner: the whole pipeline over many matches, unattended, resumable.

    uv run python -m frc_vision_scout.batch prepare 2026onham --quals-only     # match.json for every NAS video of the event
    uv run python -m frc_vision_scout.batch run 2026onham --quals-only         # all stages, no review videos
    uv run python -m frc_vision_scout.batch run --matches 2026onham_qm5 2026onham_qm6 --until calibration
    uv run python -m frc_vision_scout.batch status 2026onham                   # verdicts and timings
    uv run python -m frc_vision_scout.batch approve-calibration 2026onham_qm40 # a person looked at a new camera position
    (same as: uv run frc-vision-scout batch ...)
Offseason events (TBA event type in the cache data/tba) are skipped by prepare and run, but for those named in config.OFFSEASON_EVENTS, which run with
the looser rules of offseason.py.

Videos are read in place from the NAS archive (--nas, FRC_NAS_DIR, or "FRC <year> Match Videos" in FRC_SHARE_DIR):
<nas>/<event_key> - <name>/<tba_match_key>.<ext>, listed with its TBA match key and YouTube id in
<nas>/manifest_all.csv. Nothing is ever written there. Match ids are full TBA match keys (2026onham_qm22). Teams and
official fuel come from the TBA cache in data/tba/ (event__<event>__matches.json); no network, no TBA key.

Stages per match (status in data/out/<match>/status.json, one record per stage, with its times: timing.py):
  precheck     layout check on ~10 frames: 1920x1080 (another 16:9 size from 700 rows on is enlarged to it, video.py), split view (field camera on top, seam at row ~540) and the
               score bar -> verdict layout_unsupported / no_bar instead of garbage
  overlay      score bar (overlay.py); no match start/end -> verdict no_bar
  calibration  reuse a calibrated match of the same event (nearest in match order whose check passes: hub AprilTags
               within 2 px, image shift under 1 px; field.reuse_check), else a fresh automatic calibration
               (field_landmarks.build_auto + field.run) marked as a NEW CAMERA POSITION that a person must look at
               (verdict needs_calibration_review until `approve-calibration`); later matches can reuse it. A fit
               that is not pinned must put the camera where the event's other fits do (field.check_event_camera),
               else it is refused (needs_calibration; --allow-camera-move switches this off)
  detect       robot detector in ONE long-lived process (model loaded once, matches queued); band from match.json
               detect_band, else from the calibration (detect.band_rows). Right after it the robots check
               (field.check_robots_on_field, calibration_robot_check.json): the camera fit must put the places
               robots were detected on the carpet, off the walls and across the field; if not the match stops here
               with verdict needs_calibration (nothing tracked or exported) until the camera is fitted again or
               `approve-calibration <match> --accept-robot-check`
  (the matcher's steps with --identity in the default mode, combined, and in matcher_first / matcher_only;
   batch_matcher.py: track_noreads, match, match_decide, track_matched; combined runs identify on every match and the
   final track uses both, matcher_first calls identify only when its rule says so. In combined, a match the matcher
   cannot serve is named by the reader alone and the reason recorded: identity_combine.fallback_reason)
  identify     OPT-IN (--identity or FRC_IDENTITY_AUTO=1): automatic team reads (identity.py) in the same GPU process
               right after the match's detect; reader defaults where unset from identity.PIPELINE_DEFAULTS (few4,
               FAST 1, merged adapter, main view every 20th frame, tied end-view crops only, and on a match without
               tracks the tracker runs inside the stage so end views are read: END_PRETRACK auto); track then uses the reads
               (identity.json). Needs `transformers` and the TrOCR model in the Hugging Face cache (HF_HOME; offline)
  track, shots, fuel   as `frc-vision-scout run`
  figures      render.py figures only (no review.mp4)
  export       dashboard JSON (dashboard_export.export_match; TBA cache and YouTube title cache only, offline)
  trim         shrink files a batch does not need (--trim; appearance.npz is always kept)
CPU stages run in a pool of --workers processes (default 3; track needs up to ~1 GB each); detection runs in one
separate process. Re-running skips stages recorded ok (or whose outputs already existed: "adopted"), retries failed
ones, and re-runs everything downstream of a re-run stage. --force / --from STAGE re-run on purpose.

Per event (data/work/batch/events/<event>/): status.jsonl and status.csv (one row per match), cameras.json (which
matches share a camera position), timing.json (where the time went, timing_report.py), videos.csv (from prepare), batch.log.
Verdicts: ok_no_identity (all stages done; no bumper reads, so slots R1..B3 have no team), ok (with identities),
with --identity: ok_auto_identity (identity.json needs no check) or needs_identity_check (flags = its reasons),
needs_calibration_review, needs_calibration (reuse refused and automatic calibration off / failed limit / refused,
or the fit refused by the robots check after detection),
layout_unsupported, no_bar, failed:<stage>, interrupted:<stage> (the batch was stopped during it),
incomplete:<stage> (stopped by --until or not reached yet).
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import fcntl
import json
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from . import config as cfg
from . import gpu_share, stage_limit
from . import timing as TM
from .batch_matcher import IDENTIFY_OVER, MatcherFirstMixin, task_match, task_track_pass
from .config import OUT_DIR, WORK_DIR
from .seasons import AFTER_TRACK, YEAR
from .version import RESULTS

# the NAS share: FRC_SHARE_DIR, else ~/nas/Backup
NAS_CANDIDATES = (Path(os.environ.get("FRC_SHARE_DIR") or Path.home() / "nas/Backup") / f"FRC {YEAR} Match Videos",)
STAGES = ("precheck", "overlay", "calibration", "detect", "track", *AFTER_TRACK)      # after the tracker: the season's own (seasons/)
# with automatic team identification on (--identity / FRC_IDENTITY_AUTO=1): "identify" between detect and track
STAGES_ID = STAGES[:4] + ("identify",) + STAGES[4:]
# matcher first (FRC_IDENTITY_MODE=matcher_first with identity on; identity_match.py, batch_matcher.py): the matcher's
# stages between detect and identify; identify may end "skipped" (the rule did not call the reader)
MATCHER_STAGES = ("track_noreads", "match", "match_decide", "track_matched")
STAGES_MF = STAGES[:4] + MATCHER_STAGES + ("identify",) + STAGES[4:]
PRE_STAGES = ("precheck", "overlay", "calibration")
POST_STAGES = ("track", *AFTER_TRACK)
WATCH_S = 10.0   # with FRC_STAGE_LIMIT: seconds between two looks at the stages' times
GPU_KINDS = ("detect", "identify", "identify_end", "match")   # tasks of the long-lived GPU process(es)
# speed switches (experiments 29 and 37; off by default = the batch as before, outputs identical either way):
#   FRC_BATCH_GPU_PROCS=N     N GPU processes sharing the card (default 1); each loads its own detector and reader
#   FRC_BATCH_PRETRACK_CPU=1  identify's in-stage tracker pass (END_PRETRACK) runs on a CPU worker between the
#                             main-view reads and the end views, so the GPU process can take other work meanwhile
#   FRC_READ_AHEAD=N          combined naming with FRC_BATCH_PRETRACK_CPU: the card reads the main view of up to N matches that still wait for
#                             the matcher's decision (batch_matcher.read_ahead), instead of standing idle in this match's tracker passes
#   FRC_GPU_SHARED=1          other batches use the card too: give memory back, wait when it is full (gpu_share.py)
#   FRC_SHARE_BLOBS=1         the score-bar stage's video pass also finds the shots stage's blobs (shots_detect.py)
# a stage re-runs when one of these ran (or re-ran) in this batch invocation
DEPENDS = {"precheck": (), "overlay": (), "calibration": (), "detect": ("calibration",),
           "identify": ("overlay", "detect"),
           "track": ("overlay", "calibration", "detect", "identify"), "shots": ("overlay", "calibration", "track"),
           "fuel": ("overlay", "track", "shots"), "figures": ("overlay", "track", "shots", "fuel"),
           "export": ("overlay", "track", "shots", "fuel"), "trim": ("track", "export"),
           # matcher first (track and identify are decided by its rule there, batch_matcher.py)
           "track_noreads": ("overlay", "calibration", "detect"), "match": ("track_noreads",),
           "match_decide": ("match", "track_noreads"), "track_matched": ("match_decide",)}
OUTDATED = "outdated"   # finished, but a stage it was made from was done again later: runs again, like one that never ran
DONE = ("ok", "adopted", "skipped")   # skipped: matcher first's identify / track_matched when not needed (terminal)
LEVEL_ORDER = {"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}
SHORT_RE = re.compile(r"^(qm|ef|qf|sf|f)(\d+)(?:m(\d+))?$")
SEAM_MIN = 3.0          # precheck: row-difference peak at the split (rows 535-549) / median row difference
BAR_SHARE_MIN = 0.3     # precheck: share of sampled mid-video frames showing the score bar
TRACEBACK_LINES = 15


def identity_enabled() -> bool:
    """Automatic team identification for this batch (identity.enabled(): FRC_IDENTITY_AUTO=1; `run --identity`
    sets it). Off: no identify stage and every output as without it."""
    return os.environ.get("FRC_IDENTITY_AUTO", "").strip().lower() in ("1", "true", "yes", "on")


def after(stage: str) -> set:
    """Every stage made from this one's results, directly or through others."""
    out, look = set(), [stage]
    while look:
        d = look.pop()
        new = {s for s, needs in DEPENDS.items() if d in needs and s not in out} | ({"track"} if d in MATCHER_STAGES else set()) - out      # its rule names the robots of the final track
        out |= new
        look += new
    return out


def stages_of(st: dict) -> tuple:
    """The stage list of a match's status: with identify when that stage was ever recorded for it, with the matcher's
    stages when one of them was."""
    if any(s in st.get("stages", {}) for s in MATCHER_STAGES):
        return STAGES_MF
    return STAGES_ID if "identify" in st.get("stages", {}) else STAGES


def matcher_first_enabled() -> bool:
    """The matcher's steps for this batch: identity on and FRC_IDENTITY_MODE combined (the default), matcher_first or
    matcher_only (identity_match.identity_mode; `run --identity-mode` sets it). False in combined when the batch
    found the matcher unusable at the start (identity_combine.FALLBACK_ENV): every match is then named by the
    reader alone, the reason recorded per match."""
    from .identity_combine import FALLBACK_ENV
    from .identity_match import combined_mode, matcher_chain

    if combined_mode() and os.environ.get(FALLBACK_ENV, "").strip():
        return False
    return identity_enabled() and matcher_chain()


OPTIONAL_ENV = "FRC_MATCHER_OPTIONAL"


def matcher_optional() -> bool:
    """May combined naming go on with the bumper reader alone when the matcher cannot run (FRC_MATCHER_OPTIONAL=1)? Not by
    default since 23 Dec 2026: a repeat "from the tracker on" on a machine without the DINOv2 files dropped the matcher's
    names of a finished match and ended with "ok" (experiment 101)."""
    return os.environ.get(OPTIONAL_ENV, "").strip().lower() in ("1", "true", "yes", "on")


def names_robots(from_stage: str | None, until: str | None) -> bool:
    """Does a run over these stages name robots (the matcher's steps up to the final track)? Detection alone does not, nor do shots,
    fuel and export of a tracked match."""
    at = STAGES_MF.index
    return at(from_stage or STAGES_MF[0]) <= at("track") and at(until or STAGES_MF[-1]) >= at(MATCHER_STAGES[0])


def combined_setup_problem() -> str | None:
    """Combined mode: why the matcher cannot run in this batch (None when it can). The model files and DINOv2 cache
    (identity_match.check_setup) and torch being installed; checked in the main process without importing torch.
    Whether the GPU is there is checked by the match step itself (batch_matcher.task_match)."""
    import importlib.util

    from .identity_match import check_setup

    if importlib.util.find_spec("torch") is None:
        return "torch is not installed"
    try:
        check_setup()
    except RuntimeError as e:
        return str(e)
    return None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def event_dir(ek: str) -> Path:
    return WORK_DIR / "batch" / "events" / ek


def match_batch_dir(m: str) -> Path:
    d = WORK_DIR / m / "batch"
    d.mkdir(parents=True, exist_ok=True)
    return d


def event_of(m: str) -> str:
    return m.split("_", 1)[0]


def match_order_key(m: str) -> tuple:
    short = m.split("_", 1)[1] if "_" in m else m
    g = SHORT_RE.match(short)
    if not g:
        return (event_of(m), 9, 0, 0, short)
    lvl, a, b = g.group(1), int(g.group(2)), int(g.group(3) or 0)
    return (event_of(m), LEVEL_ORDER[lvl], a if lvl != "qm" else 0, b if lvl != "qm" else a, short)


def write_json_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text(json.dumps(obj, indent=1, default=_json_default))
    tmp.replace(path)


def _json_default(o):
    try:
        import numpy as np

        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
    except ImportError:
        pass
    return str(o)


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return default


# ============================================================================ NAS manifest and match.json
def nas_root(arg: str | None = None) -> Path | None:
    for c in (arg, os.environ.get("FRC_NAS_DIR")):
        if c:
            return Path(c)
    return next((c for c in NAS_CANDIDATES if (c / "manifest_all.csv").exists()), None)


def read_manifest(root: Path) -> list[dict]:
    with open(root / "manifest_all.csv", newline="") as fh:
        return list(csv.DictReader(fh))


def event_rows(root: Path, ek: str, quals_only: bool) -> list[dict]:
    rows = [r for r in read_manifest(root) if r["event_key"] == ek and r.get("status", "").startswith("done")
            and (not quals_only or r["comp_level"] == "qm")]
    return sorted(rows, key=lambda r: match_order_key(r["match_key"]))


def tba_event_matches(ek: str) -> dict[str, dict]:
    """TBA match records of the event from the on-disk cache (tba.py writes it; never fetched here)."""
    from .tba import CACHE_DIR

    c = read_json(CACHE_DIR / f"event__{ek}__matches.json", {}) or {}
    return {m["key"]: m for m in (c.get("data") or []) if isinstance(m, dict) and m.get("key")}


BATCH_DOC = ("Per-match input written by frc_vision_scout.batch prepare: teams (station order) and official (TBA hubScore "
             "autoCount / teleopCount) from the TBA cache data/tba/event__<event>__matches.json; youtube_id and "
             "source_video from the NAS manifest_all.csv. Existing values are never changed by prepare. "
             "calibration_from is set by the batch run after each calibration decision to the match whose "
             "calibration was reused (removed when the match gets its own fit; a different earlier value is kept as "
             "calibration_from_before).")


def match_json_from(row: dict, tm: dict | None) -> dict:
    from .tba import tba_match_input

    d = {"_doc": BATCH_DOC, "event_key": row["event_key"], "tba_match_key": row["match_key"]}
    if tm:
        d.update(tba_match_input(tm))
        d["_official_source"] = ("TBA cache " + f"event__{row['event_key']}__matches.json score_breakdown.<alliance>."
                                 "hubScore autoCount / teleopCount" if "official" in d else
                                 "TBA cache has no score breakdown for this match: no official")
    yid = row.get("youtube_id") or ""
    if re.match(r"^[A-Za-z0-9_-]{11}$", yid):
        d["youtube_id"] = yid
    d["source_video"] = row.get("file_name")
    return d


def fill_match_json(m: str, new: dict) -> tuple[str, list[str]]:
    """Write OUT_DIR/<m>/match.json, or add only the keys an existing one lacks. Returns (action, differences)."""
    from .tba import dump_match_json

    p = OUT_DIR / m / "match.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(dump_match_json(new))
        return "written", []
    have = json.loads(p.read_text())
    diffs = [f"{k}: match.json {json.dumps(have[k])} vs generated {json.dumps(new[k])}"
             for k in ("event_key", "tba_match_key", "teams", "official", "youtube_id")
             if k in have and k in new and have[k] != new[k]]
    add = {k: v for k, v in new.items() if k not in have and not k.startswith("_doc")}
    if add:
        p.write_text(dump_match_json({**have, **add}))
        return "filled " + ",".join(sorted(add)), diffs
    return "unchanged", diffs


def prepare(ek: str, root: Path, quals_only: bool, only: list[str] | None = None, log=print) -> list[str]:
    rows = event_rows(root, ek, quals_only)
    if only:
        rows = [r for r in rows if r["match_key"] in only]
    tba = tba_event_matches(ek)
    if not tba:
        log(f"{ek}: WARNING no TBA cache data/tba/event__{ek}__matches.json: match.json without teams/official")
    out, vids = [], []
    for r in rows:
        m = r["match_key"]
        vp = cfg.nas_video_path(m, root)
        action, diffs = fill_match_json(m, match_json_from(r, tba.get(m)))
        if m not in tba:
            diffs.append("not in the TBA cache")
        log(f"  {m}: match.json {action}; video {vp if vp else 'NOT FOUND on the NAS'}"
            + "".join(f"\n    DIFFERENT {d}" for d in diffs))
        vids.append({"match": m, "video": str(vp) if vp else "", "bytes": vp.stat().st_size if vp else "",
                     "manifest_fps": r.get("fps"), "manifest_duration_s": r.get("duration_s"),
                     "youtube_id": r.get("youtube_id"), "teams_from_tba": m in tba})
        out.append(m)
    ed = event_dir(ek)
    ed.mkdir(parents=True, exist_ok=True)
    if vids:
        with open(ed / "videos.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(vids[0]))
            w.writeheader()
            w.writerows(vids)
    log(f"{ek}: {len(out)} matches prepared ({'qualifications only' if quals_only else 'all levels'}); "
        f"video list {ed / 'videos.csv'}")
    return out


# ============================================================================ status
def status_path(m: str) -> Path:
    return OUT_DIR / m / "status.json"


def load_status(m: str) -> dict:
    st = read_json(status_path(m)) or {}
    st.setdefault("match", m)
    st.setdefault("event_key", event_of(m))
    st.setdefault("info", {})
    TM.records(st)
    return st


def save_status(st: dict) -> None:
    st["updated_at"] = now()
    write_json_atomic(status_path(st["match"]), st)


def status_lock(m: str):
    """Held while a match's status.json is read, changed and written: two processes may note something about the same match (the season queue's
    score bars beside its detections)."""
    return folder_lock(status_path(m).parent)


@contextlib.contextmanager
def folder_lock(d: Path):
    """A lock on the folder itself, so that no file is added to it."""
    d.mkdir(parents=True, exist_ok=True)
    fd = os.open(d, os.O_RDONLY)
    try:
        with contextlib.suppress(OSError):      # a file system without locks: as before there were any
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def plain(st: dict) -> dict:
    """A status as its file has it."""
    return json.loads(json.dumps(st, default=_json_default))


def take_over(st: dict, base: dict, disk: dict) -> set:
    """Into st, in place, what another process has written to the match's status.json (disk) since this one last read or wrote it (base). What this process
    changed itself stays: each stage and each entry of "info" is one piece. Returns the stages taken over."""
    mine, taken = plain(st), set()
    for part in ("stages", "info"):
        old, own, there = (x.get(part) or {} for x in (base, mine, disk))
        for k in {*old, *own, *there}:
            if own.get(k) != old.get(k) or there.get(k) == old.get(k):
                continue
            if part == "stages":
                taken.add(k)
            if k in there:
                dict.__setitem__(st[part], k, there[k])      # not a stage done again: nothing goes into "earlier"
            else:
                dict.pop(st[part], k, None)
    tm = st.setdefault("timing", {})
    old, own, there = (x.get("timing") or {} for x in (base, mine, disk))
    for k in {*own, *there}:
        if there.get(k) == old.get(k):
            continue
        if isinstance(there.get(k), list):                   # both add to these: theirs, then what is new here
            have = tm.setdefault(k, [])
            have[:] = [*there[k], *(x for x, y in zip(have, own.get(k) or []) if y not in (old.get(k) or []) and y not in there[k])]
        elif isinstance(there.get(k), (int, float)):
            tm[k] = round(there[k] + (own.get(k) or 0) - (old.get(k) or 0), 3)
        elif own.get(k) == old.get(k) and k in there:
            tm[k] = there[k]
    for k in {*mine, *disk} - {"stages", "info", "timing", "verdict", "flags", "updated_at"}:
        if mine.get(k) == base.get(k) and k in disk:
            st[k] = disk[k]
    return taken


def stage_outputs(m: str, stage: str) -> list[Path]:
    from . import cli

    if stage in ("overlay", "detect", "identify", "track", "shots", "fuel"):
        return cli.stage_outputs(stage, m)
    if stage == "calibration":
        return [OUT_DIR / m / "calibration.json"]
    if stage == "figures":
        return cli.stage_outputs("render", m, video=False)
    if stage == "export":
        from .dashboard_export import DASH_DIR

        return [DASH_DIR / m / "meta.json", DASH_DIR / m / "frames.json"]
    if stage in MATCHER_STAGES:
        from .identity_match import matcher_path

        return {"track_noreads": [matcher_path(m, "track_noreads", "tracks.csv")],
                "match": [matcher_path(m, f) for f in ("crops.csv.gz", "emb.npz", "stretch_frames.csv.gz", "timing.json")],
                "match_decide": [matcher_path(m, f) for f in ("decide.csv.gz", "decision.json", "stretch_labels.json")]
                + [OUT_DIR / m / "match_reads.json"],
                "track_matched": [matcher_path(m, "track_matched", "tracks.csv")]}[stage]
    return []


def stage_done(st: dict, stage: str) -> bool:
    rec = st["stages"].get(stage)
    if rec and rec.get("status") == "skipped":
        return True   # matcher first: a decided skip has no outputs
    outs = stage_outputs(st["match"], stage)
    have = bool(outs) and all(p.exists() for p in outs)
    if rec is None and have and stage == "identify":
        from .identity import read_whole

        have = read_whole(st["match"])
    if rec and rec.get("status") in DONE:
        if (rec.get("result") or {}).get("partial"):
            return False   # --detect-stop debug run: never counts as done
        return have or not outs
    if rec is None and have and stage not in ("precheck", "trim"):
        st["stages"][stage] = {"status": "adopted", "at": now(), "note": "outputs existed before the batch ran it"}
        return True
    return False


def stage_rec(status: str, t0: float, clock: TM.Clock | None = None, **kw) -> dict:
    """clock: the stage's own; its record then says where the time went ("timing", timing.py)."""
    return {"status": status, "seconds": round(time.time() - t0, 1), "at": now(), "version": RESULTS, **kw, **({"timing": clock.doc()} if clock else {})}


def failure_rec(t0: float, e: BaseException, clock: TM.Clock | None = None) -> dict:
    tb = traceback.format_exception(type(e), e, e.__traceback__)
    tail = "".join(tb).rstrip().splitlines()[-TRACEBACK_LINES:]
    msg = str(e) if not isinstance(e, SystemExit) else str(e.code)
    return stage_rec("failed", t0, clock, error=f"{type(e).__name__}: {msg}"[:1500], traceback_tail=tail)


@contextlib.contextmanager
def match_log(m: str, what: str):
    """Send this task's stdout/stderr to data/work/<m>/batch/log.txt (parallel workers would interleave)."""
    path = match_batch_dir(m) / "log.txt"
    with open(path, "a", buffering=1) as fh:
        fh.write(f"\n===== {now()} {what} (pid {os.getpid()})\n")
        with contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh), stage_limit.noting(stage_note(m)):
            yield fh


def stage_note(m: str) -> Path:
    return match_batch_dir(m) / "stage_now.json"      # only with FRC_STAGE_LIMIT


def run_stage_fn(name: str, fn, results: dict) -> bool:
    """Run one stage function; record ok / failed (with traceback tail) in results[name]. True if ok."""
    t0 = time.time()
    print(f"--- {name} {now()}", flush=True)
    stage_limit.started(name, results)
    with TM.stage() as clock:
        try:
            r = fn()
            results[name] = stage_rec("ok", t0, clock, **({"result": r} if r is not None else {}))
            return True
        except KeyboardInterrupt:
            raise
        except BaseException as e:   # noqa: BLE001 - SystemExit from cli.check_inputs, anything from a stage
            traceback.print_exc()
            results[name] = failure_rec(t0, e, clock)
            return False


# ============================================================================ precheck (layout)
def layout_check(m: str, n: int = 10) -> dict:
    """Read n frames spread over the middle of the video: resolution, the split between the field camera (top) and
    the hub close-ups (bottom) at row ~540 (a sharp seam: peak of the mean row-to-row difference in rows 535-549
    against its median over the frame), and the score bar (overlay.bar_visible).

    Other broadcast layouts (layout.py): a match.json "broadcast" layout is checked as given (seam only for a split
    layout, the bar on normalised frames). Without one, when the standard layout fails, recognise_layout() tries the
    known others (a full-frame camera, the large bar at the bottom or top) and, when one fits, writes it to match.json
    "broadcast" so every stage reads the match through layout.normalise. The standard path's result is unchanged."""
    with TM.part(TM.LOADING):
        import cv2
        import numpy as np

        from . import layout as LAYOUT
        from .overlay import bar_visible
        from .video import open_video

    TM.mark("reading pictures from the video")
    vp = cfg.video_path(m)
    if not vp.exists():
        raise FileNotFoundError(f"no video for {m}: {vp} (local video folder, or FRC_NAS_DIR / --nas)")
    given = cfg.load_match_info(m).get("broadcast")
    spec = LAYOUT.spec_from(given) if given else LAYOUT.STANDARD
    cap = open_video(vp)
    fps, nfr = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    look = min(nfr, int(OWN_SCREEN_S * fps)) if LAYOUT.event_layout(event_of(m)) else nfr
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    seams, bars, raw = [], [], []
    if (w, h) == (1920, 1080) and nfr > 0:
        for frac in np.linspace(0.2, 0.8, n):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(look * frac))
            ok, f = cap.read()
            if not ok:
                continue
            g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
            d = np.abs(np.diff(g, axis=0)).mean(1)
            seams.append(float(d[535:550].max() / (np.median(d) + 1e-6)))
            bars.append(bool(bar_visible(f if spec.standard else LAYOUT.normalise(f, spec))))
            raw.append(f)
    cap.release()
    info = {"video": str(vp), "bytes": vp.stat().st_size, "native_fps": round(fps, 4), "native_frames": nfr,
            "width": w, "height": h, **({"native_size": list(cap.native)} if hasattr(cap, "native") else {}), "frame_step": cfg.video_frame_step(m),
            "seam_ratio_median": round(float(np.median(seams)), 2) if seams else None,
            "bar_share": round(float(np.mean(bars)), 2) if bars else None, "frames_sampled": len(seams)}
    if given:
        info["broadcast"] = spec.as_dict()
    split_ok = bool(seams) and info["seam_ratio_median"] >= SEAM_MIN
    if (w, h) != (1920, 1080):
        info.update(layout="layout_unsupported", reason=f"resolution {w}x{h}, not 1920x1080")
    elif not seams:
        info.update(layout="layout_unsupported", reason="no frame could be read")
    elif not split_ok and spec.field_y0 == 0 and not (spec.field_tall or spec.field_rows):
        info.update(layout="layout_unsupported", reason=f"no split field view (seam ratio {info['seam_ratio_median']}"
                                                        f" < {SEAM_MIN}): one camera over the whole frame?")
    elif info["bar_share"] < BAR_SHARE_MIN:
        info.update(layout="no_bar", reason=f"score bar in {info['bar_share']:.0%} of sampled frames (< "
                                            f"{BAR_SHARE_MIN:.0%}): another broadcast graphic or layout")
    else:
        info.update(layout="ok", reason=None)
    if info["layout"] != "ok" and not given and raw:
        with TM.part("recognising the layout"):
            found, evidence = recognise_layout(m, raw, split_ok)
        info["layout_search"] = evidence
        if found is not None:
            add_match_json_key(m, "broadcast", found.as_dict())
            info.update(layout="ok", reason=None, broadcast=found.as_dict(),
                        standard_check={"layout": info["layout"], "reason": info["reason"]})
            info["reason"] = None
    return info


OWN_SCREEN_S = 150.0        # an event with a screen of its own (layout.event_layout): looked at in the video's first seconds, for Chezy Champs' go on for minutes after the match
FIELD_NCC_MIN = 0.45        # full-frame camera: median frame's field window against an event reference_field.png
FIELD_FRAME_NCC_MIN = 0.35  # ... and each sampled frame's window (lower: robots and balls differ from the reference)
FIELD_FRAME_SHARE_MIN = 0.8 # share of sampled frames that must show the field camera (the feed may cut to end cameras)


def recognise_layout(m: str, raw: list, split_ok: bool):
    """The known broadcast layout these sampled raw frames are drawn in (layout.py), or None, with the evidence:
    recognise_window_layout() first (the layouts of experiment 35), then, for a video without the split seam that it
    did not place, the fixed composites of layout.COMPOSITES (recognise_composite: the 2026 Championship layout). The
    composites are recognised by their score bar alone, so the first match of such an event needs no calibrated
    match to place its field window."""
    if own := event_screen(m, raw):
        return own
    spec, ev = recognise_window_layout(m, raw, split_ok)
    if spec is not None and not split_ok:      # the window search knows no "field_rows": a fixed layout with the same bar that shows its strip wins
        comp, cev = recognise_composite(raw)
        if comp is not None and comp.field_rows and (comp.bar, comp.bar_swap) == (spec.bar, spec.bar_swap):
            return comp, {**ev, "composites": cev, "chosen": comp.as_dict()}
    if split_ok or (spec is not None and spec.bar != "large_top"):
        return spec, ev
    comp, cev = recognise_composite(raw)
    if spec is not None:
        # the half-height bar's colour patches also fall on the same colours of the bar at full size (2026nccab, where
        # every match after the first calibrated one was taken for it); the reverse does not happen, so full size wins
        if comp is None or comp.bar != "large_full_top":
            return spec, ev
        ev["reason"] = "the half-height bar's patches lie on the full-size bar"
    ev["composites"] = cev
    if comp is None:
        return None, ev
    ev["window_search_reason"] = ev.pop("reason", None)
    ev["chosen"] = comp.as_dict()
    return comp, ev


def event_screen(m: str, raw: list):
    """(spec, evidence) of the screen only this match's event shows (layout.event_layout), or None."""
    import numpy as np

    from . import layout as LAYOUT
    from .overlay import bar_visible

    name = LAYOUT.event_layout(event_of(m))
    if name is None:
        return None
    sh = float(np.mean([bar_visible(LAYOUT.normalise(f, LAYOUT.COMPOSITES[name])) for f in raw]))
    return (LAYOUT.COMPOSITES[name], {name: round(sh, 2), "chosen": name}) if sh >= BAR_SHARE_MIN else None


def recognise_composite(raw: list):
    """(spec, evidence): the first layout.COMPOSITES entry whose score bar shows on at least BAR_SHARE_MIN of the
    sampled raw frames once normalised, or None."""
    import numpy as np

    from . import layout as LAYOUT
    from .overlay import bar_visible

    ev: dict = {}
    for name, spec in LAYOUT.COMPOSITES.items():
        if name in getattr(LAYOUT.game, "EVENT_LAYOUTS", {}).values():      # one event's own screen (event_screen)
            continue
        if name.startswith("cmp2026") and name.endswith("_full"):            # the bar of the one before it; told apart below
            continue
        sh = float(np.mean([bar_visible(LAYOUT.normalise(f, spec)) for f in raw]))
        ev[name] = round(sh, 2)
        if sh >= BAR_SHARE_MIN and np.mean([LAYOUT.strip_shown(f, name) for f in raw]) < BAR_SHARE_MIN:
            ev[f"{name}_strip"] = False       # its bar, but beside another picture
            continue
        if sh >= BAR_SHARE_MIN:
            if name.startswith("cmp2026"):
                shown = float(np.mean([LAYOUT.side_views_shown(f) for f in raw]))
                ev["side_views_share"] = round(shown, 2)
                if shown < 0.5:
                    name, spec = name + "_full", LAYOUT.COMPOSITES[name + "_full"]
            ev["chosen"] = name
            return spec, ev
    return None, ev


def recognise_window_layout(m: str, raw: list, split_ok: bool):
    """The layout of experiment 35 (a split frame or a full-frame camera window placed by an event reference, with one
    of the known bars) these sampled raw frames are drawn in, or None, with the evidence.

    Field: the split layout when the seam is there, else a full-frame camera whose 540-row field window is found by
    matching the median frame against the reference_field.png of the event's calibrated matches (OUT_DIR); refused when
    no reference matches or when the feed shows another camera in more than 20% of the sampled frames. Bar: the first
    of layout.bar_candidates() whose bar shows in at least BAR_SHARE_MIN of the frames (bar_visible on normalised
    frames), the best share winning."""
    import cv2
    import numpy as np

    from . import layout as LAYOUT
    from .overlay import bar_visible

    ev: dict = {"field": "split" if split_ok else "full_frame"}
    y0 = 0
    if not split_ok:
        grays = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in raw]
        med = np.median(np.stack(grays), axis=0).astype(np.uint8)
        refs = []
        roots = [r for r in event_roots(event_of(m)) if r != m]
        order = {x: i for i, x in enumerate(sorted(roots + [m], key=match_order_key))}
        for r in order_candidates(m, roots, order, cfg.load_match_info(m).get("calibration_from"), 8)[:8]:
            img = cv2.imread(str(OUT_DIR / r / "reference_field.png"), cv2.IMREAD_GRAYSCALE)
            if img is not None and img.shape == (LAYOUT.FIELD_ROWS, 1920):
                yy, c = LAYOUT.best_field_y0(med.astype(np.float32), img.astype(np.float32))
                refs.append((c, yy, r, img))
        if not refs:
            ev["reason"] = "full-frame camera: no calibrated match of the event to place the field window"
            return None, ev
        c, y0, r, img = max(refs, key=lambda t: t[0])
        per = [LAYOUT.field_window_ncc(g.astype(np.float32), img.astype(np.float32), y0) for g in grays]
        share = float(np.mean([p >= FIELD_FRAME_NCC_MIN for p in per]))
        ev.update(field_y0=int(y0), reference=r, ncc_median_frame=round(c, 3),
                  ncc_frames=[round(p, 2) for p in per], field_camera_share=round(share, 2))
        if c < FIELD_NCC_MIN:
            ev["reason"] = (f"full-frame view does not match the event's field camera (best window ncc {c:.2f} < "
                            f"{FIELD_NCC_MIN} against {r})")
            return None, ev
        if share < FIELD_FRAME_SHARE_MIN:
            ev["reason"] = (f"the feed shows the field camera in only {share:.0%} of sampled frames (cuts to other "
                            f"cameras): not trackable")
            return None, ev
    shares = []
    for cand in LAYOUT.bar_candidates(y0, end_views=split_ok):
        sh = float(np.mean([bar_visible(LAYOUT.normalise(f, cand)) for f in raw]))
        shares.append((sh, cand))
    ev["bar_shares"] = {f"{c.bar}{'_swap' if c.bar_swap else ''}": round(sh, 2) for sh, c in shares}
    best = max(shares, key=lambda t: t[0])
    if best[0] < BAR_SHARE_MIN:
        ev["reason"] = f"no known score bar in {BAR_SHARE_MIN:.0%} of sampled frames"
        return None, ev
    spec = best[1]
    if spec.standard:   # cannot happen (the standard check failed), kept for safety
        return None, ev
    ev["chosen"] = spec.as_dict()
    return spec, ev


def _shots_fast_label() -> str:
    """The shots stage's fast paths this run uses (shots_fastfit.enabled: FRC_SHOTS_FAST, unset = its DEFAULT)."""
    from .seasons.y2026 import shots_fastfit as FAST
    on = [o for o in FAST._OPTS if FAST.enabled(o)]
    v = os.environ.get("FRC_SHOTS_FAST", "")
    return f"{','.join(on) or 'off'} (FRC_SHOTS_FAST={v!r})" + (f", device {FAST._device()}" if FAST._device() else "")


def _overlay_fast_label() -> str:
    """The score-bar stage's speed settings (overlay.fast_enabled / cv_threads: FRC_OVERLAY_FAST unset = on)."""
    from . import overlay

    return overlay.speed_label()


# ============================================================================ worker tasks (run in pool processes)
def _worker_init(env: dict) -> None:
    os.environ.update({k: str(v) for k, v in env.items() if v is not None})


def _gpu_worker_init(env: dict) -> None:
    _worker_init(env)
    if str(env.get("FRC_DETECT_DEVICE") or "").startswith("cuda"):
        gpu_share.prepare()


def task_pre(m: str, todo: list[str], measure: bool) -> dict:
    """precheck / overlay / calibration measurement (the video pass of the reuse check) for one match."""
    res: dict = {}
    info: dict = {}
    with match_log(m, f"pre {todo} measure={measure}"):
        if "precheck" in todo:
            def pre():
                r = layout_check(m)
                info["video"] = r
                return {"layout": r["layout"], "reason": r["reason"]}
            if not run_stage_fn("precheck", pre, res) or res["precheck"]["result"]["layout"] != "ok":
                return {"stages": res, "info": info}
        if "overlay" in todo:
            def ov():
                with TM.part(TM.LOADING):
                    from . import overlay

                overlay.run(m)
                ev = overlay.load_summary(m)["events"]
                return {"events": ev}
            if not run_stage_fn("overlay", ov, res):
                return {"stages": res, "info": info}
        if measure:
            (match_batch_dir(m) / "reuse_measure.npz").unlink(missing_ok=True)      # an earlier one (another video?) must not stand in for one that fails now

            def meas():
                with TM.part(TM.LOADING):
                    import numpy as np

                    from . import field

                t = field.reuse_measure(m)
                TM.mark("writing the measurement")
                np.savez_compressed(match_batch_dir(m) / "reuse_measure.npz", early_median=t["early_median"],
                                    frames_sampled=t["frames_sampled"], step=t["step"], shift_frames=t["shift_frames"],
                                    **{f"tag_{k}": v for k, v in t["tag_centres"].items()})
                return {"tags_seen": {str(k): len(v) for k, v in t["tag_centres"].items()},
                        "frames_sampled": t["frames_sampled"], "shift_frames": t["shift_frames"]}
            run_stage_fn("calibration_measure", meas, res)
    return {"stages": res, "info": info}


def load_measure(m: str) -> dict | None:
    import numpy as np

    p = match_batch_dir(m) / "reuse_measure.npz"
    if not p.exists():
        return None
    z = np.load(p)
    return dict(match_id=m, step=int(z["step"]), frames_sampled=int(z["frames_sampled"]),
                early_median=z["early_median"],
                shift_frames=(str(z["shift_frames"]) if "shift_frames" in z.files
                              else "video start: first 12 sampled frames"),
                tag_centres={int(k[4:]): z[k] for k in z.files if k.startswith("tag_")})


NOFOLD_TRY = "first fit, lens kept from folding back (composite layout)"


def task_autocal(m: str, pin: str | None = None, peers: list[str] | None = None) -> dict:
    """Fresh automatic calibration: field_landmarks.build_auto (AprilTags + automatic line traces; landmark_picks.json if
    present) unless landmarks.json already exists, then field.run. Marked for review.

    pin: a trusted fit of the same event (hand fit or approved automatic fit). The new fit then holds that camera's
    centre, lens distortion, aspect and principal point and solves only aim and focal length (the broadcast camera
    stays on its mount; re-aimed / re-zoomed views). If the pinned fit is refused (field.check_camera: e.g. the residual
    is too large because the camera did move), a first fit (camera position search) is tried instead and the record
    says how far its camera is from the pinned position. Lines the pinned fit only compared stay out of every try. Without pin: a first fit. A refused fit leaves no
    calibration.json: stage status needs_calibration (verdict needs_calibration) with the reasons.

    peers: other matches of the event with their own fit (the trusted ones when there are any). A fit that is not
    pinned must put the camera where they do (field.check_event_camera: a broadcast camera stays on its mount);
    otherwise it is refused like a fit that fails field.check_camera. None / empty: no such check (the first fit of
    an event, or `run --allow-camera-move`)."""
    res: dict = {}
    t0 = time.time()
    with match_log(m, "automatic calibration" + (f" pinned to {pin}" if pin else "")), TM.stage() as clock:
        with TM.part(TM.LOADING):
            from . import field, field_landmarks
            from . import layout as LAYOUT

        od = cfg.out_dir(m)
        lm = od / "landmarks.json"
        attempts = []
        try:
            compared = field.compared_lines(pin) if pin else ()
            if lm.exists():
                tries = [("existing landmarks.json", None)]
                if compared:
                    d = json.loads(lm.read_text())
                    if again := [x["line"] for x in d["lines"] if x["line"] in compared and not x.get("check_only")]:
                        for x in d["lines"]:
                            x["check_only"] = bool(x.get("check_only")) or x["line"] in compared
                        write_json_atomic(lm, d)
                        print(f"only compared, as in {pin}: {', '.join(again)}", flush=True)
            else:
                tries = ([("pinned to " + pin, pin)] if pin else []) + [("first fit (camera position search)", None)]
                if LAYOUT.is_composite(LAYOUT.match_spec(m)):
                    # composite layouts (the 2026 Championship, experiment 48): zoomed playoff framings can fit a lens
                    # that folds back inside the field; a refused first fit is tried once more with that ruled out
                    tries.append((NOFOLD_TRY, None))
            c = None
            for label, src in tries:
                try:
                    if label != "existing landmarks.json":
                        trusted = field.load_calibration(src).camera if src else None
                        field_landmarks.build_auto(m, trusted=trusted, trusted_source=src,
                                                   fit_prior="rectilinear_nofold" if label == NOFOLD_TRY else
                                                   "rectilinear", compared=compared)
                    # before calibration.json: a run stopped before the whole record is written below leaves no fit without one, which would pass for a hand fit
                    write_json_atomic(od / "calibration_batch.json", {"method": f"batch automatic calibration ({label}), stopped before its checks", "needs_review": True,
                                                                      "approved": False, "at": now()})
                    c = field.run(m)
                    if peers and not c.get("pinned_to"):
                        ev_probs, ev_num = field.check_event_camera(
                            field.Camera.from_dict(c["camera"]),
                            {r: field.load_calibration(r).camera for r in peers if r != m})
                        c["event_camera_check"] = dict(problems=ev_probs, **ev_num)
                        if ev_probs:   # as field.run does for check_camera: no calibration.json, the fit kept apart
                            write_json_atomic(od / "calibration_refused.json", c)
                            (od / "calibration.json").unlink(missing_ok=True)
                            c = None
                            raise field.CalibrationRefused(f"{m}: calibration refused: " + "; ".join(ev_probs) +
                                                           f" (fit kept in {od / 'calibration_refused.json'}, look at "
                                                           f"calibration_overlay.png; `run --allow-camera-move` if "
                                                           f"the camera really was moved)")
                    attempts.append({"fit": label, "result": "ok"})
                    break
                except field.CalibrationRefused as e:
                    attempts.append({"fit": label, "result": "refused", "reason": str(e)})
                    rf = od / "calibration_refused.json"
                    if src and rf.exists():   # keep the refused pinned fit apart from a later first fit's
                        rf.replace(od / "calibration_refused_pinned.json")
                    print(f"refused: {e}", flush=True)
            if c is None:
                (od / "calibration_batch.json").unlink(missing_ok=True)
                if lm.exists() and tries[0][0] != "existing landmarks.json":   # a re-run starts afresh
                    lm.replace(od / "landmarks_refused.json")
                res["calibration"] = stage_rec("needs_calibration", t0, clock, attempts=attempts,
                                               error="automatic calibration refused: " + " | ".join(
                                                   a["reason"] for a in attempts if a.get("reason")))
                return {"stages": res}
            fs = c["fit_summary"]["all"]
            pinned = c.get("pinned_to")
            rec = {"method": f"batch automatic calibration ({attempts[-1]['fit']})",
                   "needs_review": True, "approved": False, "at": now(),
                   "camera_position_m": c["camera"]["camera_position_m"], "fx": c["camera"]["fx"],
                   "pinned_to": pinned.get("source") if pinned else None,
                   "residual_px": fs.get("residual_px"), "heldout_px": fs.get("heldout_px"),
                   "camera_check": c.get("camera_check"), "event_camera_check": c.get("event_camera_check"),
                   "attempts": attempts,
                   "look_at": [str(od / "calibration_overlay.png"), str(od / "calibration_topdown.png")]}
            if pin and not pinned:
                import numpy as np
                pc = field.load_calibration(pin).camera.center
                rec["moved_from_pinned_m"] = round(float(np.linalg.norm(np.asarray(c["camera"]["camera_position_m"]) - pc)), 3)
            try:            # a fit holds for the match only while the broadcast keeps its layout: looked at once per fit
                from . import layout_change

                with TM.part("does the picture change during the match"):
                    rec["layout_change"] = layout_change.look(m)
            except Exception as e:  # noqa: BLE001 - a warning less, never a failed stage
                print(f"layout change not looked at: {e!r}", flush=True)
            write_json_atomic(od / "calibration_batch.json", rec)
            res["calibration"] = stage_rec("ok", t0, clock, result={
                "source": "auto_fit", "root": m, "pinned_to": rec["pinned_to"],
                **{k: rec[k] for k in ("method", "camera_position_m", "residual_px", "heldout_px")}})
        except KeyboardInterrupt:
            raise
        except BaseException as e:  # noqa: BLE001
            traceback.print_exc()
            res["calibration"] = failure_rec(t0, e, clock)
    return {"stages": res}


def fit_rule_applies(m: str) -> bool:
    from . import fit_rule

    return fit_rule.applies(m)


def task_fit_rule(ek: str, matches: list[str]) -> dict:
    """In a CPU worker: the fit acceptance rule (fit_rule.apply) over the fits these matches use; re-fits included.
    Returns {"fit_rule": {root: outcome}} or {"error": ...}; the main process records it per match."""
    from . import fit_rule

    lines = []
    try:
        ed = event_dir(ek)
        ed.mkdir(parents=True, exist_ok=True)
        with TM.stage() as clock:
            out = fit_rule.apply(ek, matches, log=lines.append)
        with open(ed / "fit_rule.log", "a") as fh:
            fh.write(f"{now()} {fit_rule.setting()} over {len(matches)} matches\n" + "\n".join(lines) + "\n")
        return {"fit_rule": out, "timing": clock.doc()}
    except Exception as e:  # noqa: BLE001 - the fits are then left for review, as without the rule
        traceback.print_exc()
        return {"error": f"{type(e).__name__}: {e}", "log": lines[-20:]}


_DET: dict = {}   # weights path -> detect.YoloRobotDetector (the detection process's detectors)


_LOOK: list = []


def cpu_only(detect_device: str | None) -> dict:
    """For the CPU workers, which look for headings where the detector's pass did not: --detect-device cpu keeps them off a Mac's graphics as well."""
    return {"FRC_DETECT_DEVICE": "cpu"} if (detect_device or "").strip().lower() == "cpu" else {}


def _looker():
    """The headings' networks for the detection process, loaded once (None with FRC_HEADINGS=0 or without their file)."""
    from . import headings as H

    if not _LOOK:
        with TM.part("loading the headings' networks"):
            _LOOK.append(H.looker_or_none())
    return _LOOK[0]


def task_detect(m: str, stop: int | None) -> dict:
    """In the single detection process: the detector is built at the first task and reused for every match."""
    res: dict = {}
    with match_log(m, "detect"):
        def det():
            with TM.part(TM.LOADING):
                from . import detect, one_pass

            w = detect.weights_for(m)
            if w not in _DET:   # one detector per weights file (a composite layout may have its own), loaded once
                with TM.part("loading the detector"):
                    _DET[w] = detect.YoloRobotDetector(w)
                print("detector:", _DET[w].settings, flush=True)
            det_ = _DET[w]
            band, pictures = detect.detect_band(m), detect.neural_pictures(det_)
            t = time.time()
            with TM.part("setting up the pass"):
                taps = one_pass.Taps(m, det_, _looker()) if one_pass.enabled() and stop is None else None
            try:
                detect.run(m, det=det_, stop=stop, taps=taps)
                shared = taps.finish() if taps else {}
            finally:
                if taps:
                    taps.drop()
            with TM.part("counting the detections"):
                n = detection_stats(m)
            lr = detect.LAST_RUN if detect.LAST_RUN.get("match") == m else {}
            ev = detect.match_events(m)
            return {"band": list(band), "band_source": band_source(m), "settings": det_.settings, "match_frames": {k: ev.get(k) for k in ("match_start", "match_end")},
                    **({"partial": f"frames < {stop} only (--detect-stop)"} if stop else {}),
                    **({"one_pass": shared} if shared else {}),
                    "seconds_network_and_decode": round(time.time() - t, 1),
                    "seconds_split": {**lr.get("spent", {}), **(taps.split if taps else {})},      # docs/pipeline.md, "Where the pass spends its time"
                    "frames_read": lr.get("frames"), "ms_per_frame": lr.get("ms_per_frame"),
                    **({"compiled_sizes": lr["compiled"]} if "compiled" in lr else {}),
                    **({"compiled_refused": lr["compiled_refused"]} if lr.get("compiled_refused") else {}),
                    **({"neural_engine": use} if (use := detect.neural_use(det_, pictures)) else {}),
                    "batches_twice": lr.get("batches_twice"), "batches_again": lr.get("batches_again"), **n}
        run_stage_fn("detect", lambda: gpu_share.call(det), res)
    return {"stages": res}


ROBOT_CHECK_FILE = "calibration_robot_check.json"


def camera_robot_check(m: str) -> dict | None:
    """field.check_robots_on_field for m: its calibration against its own detections (match time, from the overlay
    stage's match start/end). Writes data/out/<m>/calibration_robot_check.json and returns it; None when there is no
    calibration or no detections. `passed` False = the camera puts the robots where robots cannot be: the batch stops
    the match before tracking (verdict needs_calibration). An acceptance recorded by
    `approve-calibration --accept-robot-check` (accepted_by) is kept while the camera is the same one."""
    import numpy as np
    import pandas as pd

    from . import field

    od = OUT_DIR / m
    cp, dp, out = od / "calibration.json", od / "detections.csv", od / ROBOT_CHECK_FILE
    if not cp.exists() or not dp.exists():
        return None
    cal = read_json(cp) or {}
    cam = field.Camera.from_dict(cal["camera"])
    d = pd.read_csv(dp)
    summ = read_json(od / "overlay_summary.json", {}) or {}
    ev, end_s = summ.get("events") or {}, (summ.get("events_t") or {}).get("match_end")
    a, b = ev.get("match_start"), ev.get("match_end")
    if a is not None and b is not None:
        d = d[(d.frame >= a) & (d.frame < b)]
    probs, num = field.check_robots_on_field(cam, d[["bx", "by"]].to_numpy(float), d.conf.to_numpy(float),
                                             (d.alliance == "red").to_numpy(), d.frame.to_numpy(float), fps=round(b / end_s) if b and end_s else 30.0)
    camera_id = [round(float(v), 4) for v in np.r_[cam.center, cam.fx, cam.rvec]]
    rec = {"match": m, "at": now(), "calibration_root": cal.get("reused_from") or m, "camera_id": camera_id,
           "passed": not probs, "problems": probs, **num}
    old = read_json(out) or {}
    if old.get("accepted_by") and old.get("camera_id") == camera_id:
        rec.update({k: old[k] for k in ("accepted_by", "accepted_at") if k in old})
    write_json_atomic(out, rec)
    return rec


def robot_check_stops(rc: dict | None) -> bool:
    """True when the robots check failed and nobody accepted it."""
    return bool(rc) and rc.get("passed") is False and not rc.get("accepted_by")


def task_identify(m: str, over: dict | None = None) -> dict:
    """In the same GPU process, after detect: automatic team reads (identity.run; the reader model stays loaded
    across matches next to the detector). Outputs auto_reads.json + auto_read_scores.csv; track reads them.
    over: reader settings for this call (matcher first: end_pretrack "always", batch_matcher.IDENTIFY_OVER)."""
    res: dict = {}
    with match_log(m, "identify"):
        def ident():
            with TM.part(TM.LOADING):
                from . import cli, identity

            cli.check_inputs("identify", m)
            doc = identity.run(m, force=True, split=identity.split_enabled(), **(over or {}))
            if doc.get("pending_end_view"):   # tracker pass on a CPU worker next, then task_identify_end
                return doc
            tm = doc.get("timing_s") or {}
            out = {k: doc.get(k) for k in ("crops", "windows_scored", "n_reads", "reads_per_team", "device", "dtype",
                                            "peak_vram_gib")}
            out["settings"] = doc.get("settings")
            if "colours" in doc:      # an off-season match
                out["colours"] = {k: doc["colours"][k] for k in ("boxes", "changed", "now")}
            out["timing_s"] = {k: tm.get(k) for k in ("total", "model_calls_s", "decode_and_crop",
                                                      "model_load_s", "end_view_s", "pretrack_s") if k in tm}
            try:   # whole process (detector + reader), as the driver sees it
                import torch

                if torch.cuda.is_available():
                    out["process_peak_reserved_gib"] = round(torch.cuda.max_memory_reserved() / 2 ** 30, 2)
            except Exception:  # noqa: BLE001
                pass
            return out
        run_stage_fn("identify", lambda: gpu_share.call(ident), res)
    return {"stages": res}


def gpu_procs_setting() -> int:
    """FRC_BATCH_GPU_PROCS: how many long-lived GPU processes share the card (default 1; not a number -> 1)."""
    try:
        return max(1, int(os.environ.get("FRC_BATCH_GPU_PROCS") or 1))
    except ValueError:
        return 1


def task_pretrack(m: str) -> dict:
    """FRC_BATCH_PRETRACK_CPU: identify's in-stage tracker pass on a CPU worker."""
    res: dict = {}
    with match_log(m, "identify: tracker pass (CPU worker)"):
        def pre():
            with TM.part(TM.LOADING):
                from . import identity, track  # noqa: F401 - what the pass will ask for

            return identity.pretrack_cpu(m)
        run_stage_fn("pretrack", pre, res)
    return {"stages": res}


def task_identify_end(m: str) -> dict:
    """FRC_BATCH_PRETRACK_CPU: the end-view part of identify (GPU process), after task_pretrack."""
    res: dict = {}
    with match_log(m, "identify: end views"):
        def end():
            from . import identity

            doc = identity.run_end(m)
            tm = doc.get("timing_s") or {}
            out = {k: doc.get(k) for k in ("crops", "windows_scored", "n_reads", "reads_per_team", "device", "dtype",
                                            "peak_vram_gib")}
            out["settings"] = doc.get("settings")
            if "colours" in doc:      # an off-season match
                out["colours"] = {k: doc["colours"][k] for k in ("boxes", "changed", "now")}
            out["timing_s"] = {k: tm.get(k) for k in ("total", "model_calls_s", "decode_and_crop",
                                                      "model_load_s", "end_view_s", "pretrack_s") if k in tm}
            return out
        run_stage_fn("identify", lambda: gpu_share.call(end), res)
    return {"stages": res}


def balls_early(m: str, workers: int) -> bool:
    """Find the shot counter's balls while the card reads the match (task_balls)? Only where they are kept (FRC_KEEP_SIGHTINGS), or the fuel stage
    would not find them, and with a worker to spare. In a layout the counter does not count in yet as well: kept for a later one, so that no video
    has to be read twice. FRC_BALLS_EARLY=0: never."""
    from .seasons.y2026 import fuel_views, shots_detect
    from .seasons.y2026 import view_launches as VL

    if not (workers > 1 and os.environ.get("FRC_BALLS_EARLY", "").strip().lower() not in ("0", "off", "false", "no")
            and shots_detect.keep_enabled() and (fuel_views.enabled() or VL.enabled())):
        return False
    try:
        return not VL.balls_kept(m)              # the detector's pass has mostly found them (one_pass.Fuel)
    except Exception:  # noqa: BLE001 - whoever looks for them says what is missing
        return True


def task_balls(m: str) -> dict:
    """CPU worker, beside the match's own tasks (so without their stage note): view_launches.find_balls, read again by the fuel stage. A failure
    only means that the fuel stage looks for the balls itself."""
    from .seasons.y2026 import view_launches as VL

    t = time.time()
    with open(match_batch_dir(m) / "balls.log", "w", buffering=1) as fh, contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh), TM.stage() as clock:
        cfg.use_match(m)
        VL.find_balls(m)
    return {"seconds": round(time.time() - t, 1), "timing": clock.doc()}


def band_source(m: str) -> str:
    from .detect import band_from_env

    if cfg.load_match_info(m).get("detect_band") is not None:
        return "match.json detect_band"
    if band_from_env() and (OUT_DIR / m / "calibration.json").exists():
        return "calibration (detect.band_rows)"
    return "default rows 176-496"


def task_post(m: str, todo: list[str], trim: str, export_ok: bool, track_by_batch: bool) -> dict:
    res: dict = {}
    with match_log(m, f"post {todo}"):
        from . import cli

        def track():
            with TM.part(TM.LOADING):
                from . import identity_weak, track as T

            cli.check_inputs("track", m)
            with TM.part("bumper numbers read weakly"):
                identity_weak.before_track(m)
            T.run(m)
            with TM.part("counting the tracks"):
                return track_stats(m)

        def shots():
            with TM.part(TM.LOADING):
                from .seasons.y2026 import shots as S

            cli.check_inputs("shots", m)
            S.run(m)
            return shots_stats(m)

        def fuel():
            with TM.part(TM.LOADING):
                from .seasons.y2026 import fuel as F
                from .seasons.y2026 import fuel_views as FV

            cli.check_inputs("fuel", m)
            if FV.enabled():   # unless FRC_FUEL_FROM_VIEWS=0: the split rests on the launches the alliance views show
                FV.count_launches(m)
                F.run(m)
            else:
                F.run(m)
                view_launches_extra(m)
            return fuel_stats(m)

        def figures():
            with TM.part(TM.LOADING):
                from . import render

            cli.check_inputs("render", m, video=False)
            render.run(m, video=False)

        def export():
            with TM.part(TM.LOADING):
                from . import dashboard_export as D
                from . import headings as H
                from . import tba as TBA

            with TM.part("headings"):
                H.run_extra(m)   # robot headings (nothing with FRC_HEADINGS=0)
            client = TBA.Client(key_file=None, offline=True)   # cache only: never reads .tba_key, no requests
            with TM.part("schedule and official results"):
                ev = D.fetch_tba([m], client)
            r = D.export_match(m, retries=3, wait=5.0, tba_events=ev, yt=D.YouTubeTitles(offline=True))
            return {"bytes": r["bytes"], "warnings": r["warnings"][:10], "tba_status": r["tba_status"],
                    "youtube": (r.get("youtube") or {}).get("id")}

        fns = {"track": track, "shots": shots, "fuel": fuel, "figures": figures, "export": export,
               "trim": lambda: trim_match(m, trim, ran_track=track_by_batch)}
        for st in POST_STAGES:
            if st not in todo or (st == "export" and not export_ok):
                continue
            if not run_stage_fn(st, fns[st], res):
                break
    return {"stages": res}


def view_launches_extra(m: str) -> bool:
    """FRC_VIEW_LAUNCHES=1: launches per robot from the alliance views, after the fuel stage (view_launches.py). Files of
    its own, read by no stage, so a failure here is printed and the match goes on. False when the option is off."""
    from .seasons.y2026 import view_launches as VL

    if not VL.enabled():
        return False
    try:
        VL.run(m)
    except Exception as e:  # noqa: BLE001 - an optional extra must not stop a match
        print(f"  view launches: skipped ({type(e).__name__}: {e})", flush=True)
    return True


# ============================================================================ per-stage numbers for status.json
def detection_stats(m: str) -> dict:
    import pandas as pd

    d = pd.read_csv(OUT_DIR / m / "detections.csv")
    ev = (read_json(OUT_DIR / m / "overlay_summary.json", {}) or {}).get("events", {})
    a, b = ev.get("match_start"), ev.get("match_end")
    inm = d[(d.frame >= a) & (d.frame < b)] if a is not None and b is not None else d
    nfr = (b - a) if a is not None and b is not None else max(1, d.frame.nunique())
    return {"detections": int(len(d)), "detections_conf_ge_0.3": int((d.conf >= 0.3).sum()),
            "frames_with_detections": int(d.frame.nunique()),
            "per_match_frame_conf_ge_0.3": round(float((inm.conf >= 0.3).sum()) / max(1, nfr), 2),
            "red_blue_conf_ge_0.3": [int(((inm.conf >= 0.3) & (inm.alliance == al)).sum()) for al in ("red", "blue")]}


def track_stats(m: str) -> dict:
    import pandas as pd

    rep = read_json(OUT_DIR / m / "track_report.json", {}) or {}
    pl = rep.get("pipeline_log", {})
    cov = (rep.get("coverage") or {}).get("per_slot", {})
    t = pd.read_csv(OUT_DIR / m / "tracks.csv", usecols=["frame", "slot", "status"])
    ev = (read_json(OUT_DIR / m / "overlay_summary.json", {}) or {}).get("events", {})
    fps = float(cfg.match_fps_fraction(m))
    if ev.get("match_start") is not None and ev.get("match_end") is not None:
        t = t[(t.frame >= ev["match_start"]) & (t.frame < ev["match_end"])]
    from . import stalls as ST
    fm = ST.frame_map_of((pl.get("broadcast_stalls") or {}))   # broadcast stalls: held rows are not match time
    if fm.cuts:
        t = t[~fm.in_cut(t.frame.to_numpy())]
    slots = {}
    for s, g in t.groupby("slot", sort=False):
        slots[s] = _slot_tracking(g.sort_values("frame").status.to_numpy(), fps, (cov.get(s) or {}).get("n_gaps"))
    comb = ((pl.get("auto_reads") or {}).get("combine") or {})
    fb = ({"identity_fallback": {"code": comb.get("fallback_code") or "not_run", "reason": comb["fallback"]}}
          if comb.get("fallback") else {})   # combined naming fell back to the reader's reads (identity_combine)
    return {"solver_status": pl.get("milp_status"), "tracklets": pl.get("tracklets"), "slots": slots,
            "bumper_reads": (pl.get("bumper_reads") or {}).get("n_reads", 0), **_tracking_extremes(slots), **fb,
            **({"hidden_places": pl["hidden_places"]} if pl.get("hidden_places") else {})}


def _slot_tracking(status, fps: float, n_gaps=None) -> dict:
    """One slot's detection numbers from its tracks.csv status column, in frame order. A robot recorded as not
    playing (every row "absent") has no detected share and no gap: it was not there to be detected."""
    import numpy as np

    status = np.asarray(status, dtype=object)
    if len(status) and (status == "absent").all():
        return {"detected_share_match": None, "longest_gap_s": None, "n_gaps": n_gaps, "absent": True}
    co = status != "detected"
    longest = cur = 0
    for c in co:
        cur = cur + 1 if c else 0
        longest = max(longest, cur)
    return {"detected_share_match": round(float(1 - co.mean()), 3) if len(co) else None,
            "longest_gap_s": round(longest / fps, 1), "n_gaps": n_gaps}


def _tracking_extremes(slots: dict) -> dict:
    """The lowest detected share and the longest gap over the robots that played (absent robots left out)."""
    return {"min_detected_share": min((v["detected_share_match"] for v in slots.values()
                                       if v["detected_share_match"] is not None), default=None),
            "max_gap_s": max((v["longest_gap_s"] for v in slots.values()
                              if v["longest_gap_s"] is not None), default=None)}


def shots_stats(m: str) -> dict:
    rep = read_json(OUT_DIR / m / "shots_report.json", {}) or {}
    la = rep.get("launches", {})
    return {"launches": la.get("total"), "by_target": la.get("by_target"), "attributed": la.get("attributed"),
            "by_slot": la.get("by_slot")}


def fuel_stats(m: str) -> dict:
    rep = read_json(OUT_DIR / m / "fuel_report.json", {}) or {}
    bvo = rep.get("bar_vs_official") or {}
    return {al: {k: (bvo.get(al) or {}).get(k) for k in ("bar_total", "official_total", "gap", "bar_auto_at_teleop_start",
                                                          "official_auto")} for al in ("red", "blue")}


# ============================================================================ trim
def trim_match(m: str, mode: str, ran_track: bool) -> dict:
    """off: nothing. light: identity_sheet.png -> identity_sheet.jpg (quality 80), drop the tracker scratch
    (data/work/<m>/track/detections_prepared.csv, tracklets.csv, end_frame_change.csv), the calibration measurement.
    max: also no identity sheet at all, calibration_topdown.png and field_diagram.png of reused calibrations,
    data/work/<m>/identity/window_scores.npz.
    Never touched: appearance.npz (cross-match identity later), auto_reads.json and auto_read_scores.csv (track
    reads both), every file a stage reads. Files written before the
    batch (track stage 'adopted') are left alone."""
    if mode == "off":
        return {"mode": mode}
    done, saved = [], 0
    od, wd = OUT_DIR / m, WORK_DIR / m

    def rm(p: Path):
        nonlocal saved
        if p.exists():
            saved += p.stat().st_size
            p.unlink()
            done.append(str(p.name))

    rm(wd / "batch" / "reuse_measure.npz")
    if ran_track:
        for f in ("detections_prepared.csv", "tracklets.csv", "end_frame_change.csv"):
            rm(wd / "track" / f)
        sheet = od / "identity_sheet.png"
        if sheet.exists():
            if mode == "max":
                rm(sheet)
            else:
                import cv2

                img = cv2.imread(str(sheet))
                if img is not None and cv2.imwrite(str(od / "identity_sheet.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 80]):
                    saved -= (od / "identity_sheet.jpg").stat().st_size
                    rm(sheet)
    if mode == "max" and (read_json(od / "calibration.json", {}) or {}).get("reused_from"):
        for f in ("calibration_topdown.png", "field_diagram.png"):
            rm(od / f)
    if mode == "max":   # identify's raw window scores (studies only); auto_reads.json / auto_read_scores.csv stay
        rm(wd / "identity" / "window_scores.npz")
    return {"mode": mode, "removed": done, "bytes_saved": saved}


# ============================================================================ calibration policy (main process)
def calibration_meta(m: str) -> dict | None:
    """What calibration.json of m is: {"root", "reused_from", "auto", "approved"} or None when there is none."""
    p = OUT_DIR / m / "calibration.json"
    if not p.exists():
        return None
    import re as _re

    head = p.read_text()
    mm = _re.search(r'"reused_from":\s*"([^"]+)"', head)
    src = mm.group(1) if mm else None
    root = src or m
    cb = read_json(OUT_DIR / root / "calibration_batch.json", {}) or {}
    auto, approved = bool(cb.get("needs_review")), bool(cb.get("approved"))
    # trusted = a hand fit (own fit, no batch record) or an automatic fit a person approved
    # approved_by: who looked at it (approve-calibration --by; "person" when not given / older approvals)
    return {"root": root, "reused_from": src, "auto": auto, "approved": approved, "trusted": not auto,
            "approved_by": (cb.get("approved_by") or "person") if cb.get("approved") else None}


def event_roots(ek: str) -> list[str]:
    """Matches of the event with their own calibration (not a reuse) and a reference image: reuse sources."""
    out = []
    if not OUT_DIR.exists():
        return out
    for d in OUT_DIR.iterdir():
        if not d.is_dir() or not (d / "calibration.json").exists() or not (d / "reference_field.png").exists():
            continue
        if not (d.name.startswith(ek + "_") or (read_json(d / "match.json", {}) or {}).get("event_key") == ek):
            continue
        meta = calibration_meta(d.name)
        if meta and meta["reused_from"] is None:
            out.append(d.name)
    return out


def nearest(m: str, roots: list[str], order: dict[str, int]) -> list[str]:
    """roots, the nearest to m in match order first. order: Runner.order. A calibrated match it does not hold (made meanwhile, or under a name of its own) counts at
    its place too."""
    known = {m, *roots}
    if not known <= set(order):
        order = {x: i for i, x in enumerate(sorted(known | set(order), key=match_order_key))}
    return sorted(roots, key=lambda r: (abs(order[m] - order[r]), order[r]))


def trusted_roots(roots: list[str]) -> list[str]:
    """Roots whose fit is trusted: hand fits and approved automatic fits (calibration_meta "trusted")."""
    return [r for r in roots if (calibration_meta(r) or {}).get("trusted")]


def order_candidates(m: str, roots: list[str], order: dict[str, int], hint: str | None, max_n: int) -> list[str]:
    """Reuse candidates for m, in preference order: trusted roots first (match.json calibration_from first among them,
    then nearest in match order), then the untrusted (unapproved automatic) roots (calibration_from first, then
    nearest). Every trusted root is a candidate; untrusted ones only up to max_n candidates in all. Until 2026-12-05 the
    nearest passing root won whatever its kind, so 2026onwat qm7-14 took qm6's unapproved automatic fit although the
    hand fit qm22 passed too, and went to calibration review for nothing."""
    roots = [r for r in roots if r != m]
    trusted = set(trusted_roots(roots))

    def ranked(rs):
        rs = nearest(m, rs, order)
        return ([hint] if hint in rs else []) + [r for r in rs if r != hint]
    t = ranked([r for r in roots if r in trusted])
    u = ranked([r for r in roots if r not in trusted])
    return t + u[:max(0, max_n - len(t))]


def pin_source(m: str, roots: list[str], order: dict[str, int]) -> str | None:
    """Trusted fit an automatic calibration of m is pinned to (field_landmarks.build_auto trusted=): a hand fit of the
    event if there is one (nearest in match order), else the nearest approved automatic fit; None = first fit.
    A fit approved by the fit rule (fit_rule.py, composite layouts) is never a pin source: a pinned fit holds the
    source's lens, which changes with the zoom, and the rule's consensus needs free fits."""
    t = [r for r in roots if r != m and (calibration_meta(r) or {}).get("trusted")
         and not (read_json(OUT_DIR / r / "calibration_batch.json") or {}).get("approved_by_rule")]
    hand = [r for r in t if not (read_json(OUT_DIR / r / "calibration_batch.json") or {})]
    for group in (hand, t):
        if group:
            return nearest(m, group, order)[0]
    return None


def summarise_check(c: dict) -> dict:
    sh = c.get("image_shift_vs_source_reference") or {}
    shift = (sh.get("dx_px") ** 2 + sh.get("dy_px") ** 2) ** 0.5 if sh else None
    return {"from": c["from_match"], "worst_tag_px": None if c["worst_tag_error_px"] is None else
            round(c["worst_tag_error_px"], 2), "shift_px": None if shift is None else round(shift, 3),
            "n_tags": len(c["hub_tags"]), "passed": c["passed"], **({"places_moved_px": c["without_tags"]["worst_moved_px"]} if "without_tags" in c else {})}


# ============================================================================ the runner
def first_stage(kind: str, args: tuple) -> str:
    """The stage a task starts with, as long as it has not said so itself (stage_note)."""
    if kind == "trk":
        return args[1]
    if kind == "post":
        return (args[1] or ["track"])[0]
    if kind == "pre" and args:
        return (args[1] or ["calibration"])[0]      # nothing but the measurement for the camera
    return {"pre": "precheck", "autocal": "calibration", "fitrule": "fit_rule", "identify_end": "identify", "balls": "fuel"}.get(kind, kind)


class Runner(MatcherFirstMixin):
    def __init__(self, matches: list[str], a):
        self.a = a
        self.matches = sorted(matches, key=match_order_key)
        self.events = sorted({event_of(m) for m in self.matches})
        # places in the events' order of play: of every match there is, not only of this run's, so that the nearest calibrated match is the same in every run
        there = {d.name for ek in self.events for d in OUT_DIR.glob(f"{ek}_*") if d.is_dir()}
        self.order = {m: i for i, m in enumerate(sorted({*self.matches, *there}, key=match_order_key))}
        self.st = {m: load_status(m) for m in self.matches}
        self.seen = {m: plain(st) for m, st in self.st.items()}      # what this process last read or wrote of each status.json: see save()
        self.others: dict[str, set] = {}                             # stages of a match that another process has written meanwhile
        self.id_on = identity_enabled()
        self.mf = matcher_first_enabled()   # matcher first (batch_matcher.py); False = the batch as before
        self.stages = STAGES_MF if self.mf else (STAGES_ID if self.id_on else STAGES)
        if self.mf:
            self.mf_init()
        from .identity_match import combined_mode, reader_allowed
        self.mo = self.mf and not reader_allowed()   # matcher_only (experiment 56): the reader is never called
        self.cb = self.mf and combined_mode()   # combined (experiment 71): the reader always runs, the track uses both
        if a.until and a.until not in self.stages:
            raise SystemExit(f"--until {a.until}: that stage only exists with --identity"
                             + (" --identity-mode matcher_first" if a.until in MATCHER_STAGES else ""))
        self.until = self.stages.index(a.until) if a.until else len(self.stages) - 1
        self.ran: dict[str, set] = {m: set() for m in self.matches}
        self.phase: dict[str, str] = {}
        self.measures: dict[str, dict] = {}
        self.checks: dict[tuple[str, str], dict] = {}
        self.autocal_pending: dict[str, set] = {e: set() for e in self.events}
        self.autocals_started: dict[str, int] = {e: 0 for e in self.events}
        # fit acceptance rule for composite layouts (fit_rule.py; off unless FRC_FIT_RULE / run --fit-rule)
        from . import fit_rule as _FR

        self.fit_rule = _FR.setting()
        self.rule_done: set = set()          # matches the rule has judged in this run
        self.rule_pending: set = set()       # events whose rule task is queued or running
        self.rule_waiting: dict = {}         # event -> the matches its running rule task decides for
        self.cpu_q: list[tuple[int, int, str, tuple]] = []   # (priority, seq, kind, args)
        self.seq = 0
        self.log_fh = None
        # where the time goes besides the stages (timing.py): what waits since when, and what runs since when, by (kind, match)
        self.ready: dict[tuple, float] = {}
        self.begun: dict[tuple, tuple[float, float, list]] = {}      # (start, seconds waited before it, its stages)
        self.told: set = set()               # matches whose line of times is in the log
        self.setup: dict | None = None       # what this run works with (timing.setup), noted in every match it touches
        self.t_start = time.time()
        self.split_main: dict[str, dict] = {}      # FRC_BATCH_PRETRACK_CPU: the record of identify's main view until its end views are read

    # ----------------------------------------------------------------- logging and status files
    def log(self, msg: str) -> None:
        line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        if self.log_fh:
            self.log_fh.write(line + "\n")
            self.log_fh.flush()

    def wanted(self, stage: str) -> bool:
        return stage in self.stages and self.stages.index(stage) <= self.until

    def forced(self, m: str, stage: str) -> bool:
        if self.a.force:
            return True
        return (bool(self.a.from_stage) and self.a.from_stage in self.stages
                and self.stages.index(stage) >= self.stages.index(self.a.from_stage))

    def needs(self, m: str, stage: str, planned=()) -> bool:
        """Must this stage run now? (not done, forced, or a dependency ran in this invocation or is in `planned`:
        stages already chosen to run before it in the same task, see post_todo)"""
        if not self.wanted(stage):
            return False
        st = self.st[m]
        if stage == "export" and self.a.no_export:
            return False
        if stage == "calibration":
            # an existing calibration.json is kept (own fits always; reused ones unless --redo-calibration); a
            # new camera position fitted automatically is replaced only by deleting its calibration.json by hand
            meta = calibration_meta(m)
            if meta is None:
                return True
            if meta["reused_from"] and self.a.redo_calibration:
                return True
            rec = st["stages"].get("calibration")
            if not rec or rec.get("status") not in DONE:
                st["stages"]["calibration"] = {"status": "adopted", "at": now(), "note": "calibration.json existed"}
            return False
        if self.forced(m, stage):
            return True
        if any(d in self.ran[m] or d in planned for d in DEPENDS[stage]):
            return True
        return not stage_done(st, stage)

    def names_stand(self, m: str) -> bool:
        """A run from a stage after the tracker on (--from fuel) leaves a tracked match's names and tracks alone, also where the files of the steps before them are
        gone (packed away or trimmed: 2026cahal_qm31, whose folder had come back without data/work). Not when one of those steps failed, or is out of date."""
        if self.a.force or self.a.from_stage not in AFTER_TRACK or self.ran[m] & {"overlay", "calibration", "detect"}:
            return False
        S = self.st[m]["stages"]
        return stage_done(self.st[m], "track") and all((S.get(k) or {"status": "ok"}).get("status") in (*DONE, "skipped") for k in (*MATCHER_STAGES, "identify"))

    def post_todo(self, m: str) -> list[str]:
        """The post stages to run for m, in order. A stage is in the list when needs() says so counting the stages
        already put in the list as run: they all run in one task (task_post) before any of them is recorded in
        self.ran. Until 2026-12-05 each stage was asked on its own, so after a re-decided calibration of a complete
        match (track and shots re-run through `calibration`), fuel, figures, export and trim were skipped as done
        although their inputs changed (worked around with a second `--from fuel` run)."""
        todo: list[str] = []
        for s in POST_STAGES:
            if self.needs(m, s, planned=todo):
                todo.append(s)
        return todo

    def did(self, m: str, stage: str) -> None:
        """The stage was done in this run. What was made from its earlier results no longer counts, also for a later run: this one may end before it gets there (--until,
        a stop, a power cut)."""
        self.ran[m].add(stage)
        S = self.st[m]["stages"]
        for k in after(stage) - self.ran[m]:
            if (S.get(k) or {}).get("status") in ("ok", "adopted") or k not in S and any(p.exists() for p in stage_outputs(m, k)):      # files without a record, made by hand
                S[k] = {"status": OUTDATED, "at": now(), "note": f"{stage} was done again after it"}

    def window_moved(self, m: str) -> None:
        """The score bar was read again: a detection that looked at the frames around another match time is done again when it lacks some of the match."""
        rec = self.st[m]["stages"].get("detect") or {}
        res = rec.get("result") or {}
        old = res.get("match_frames") or ((self.st[m]["info"].get("overlay") or {}).get("events") or {})      # a detection older than "match_frames": the bar as it was read last
        new = (read_json(OUT_DIR / m / "overlay_summary.json", {}) or {}).get("events") or {}
        a, b, c, d = (x.get(k) for x in (old, new) for k in ("match_start", "match_end"))
        if None in (a, b, c, d) or rec.get("status") not in ("ok", "adopted"):
            return
        from .detect import AROUND, ENDS_EARLY

        views = (res.get("one_pass") or {}).get("views") == "ok"      # the same pass saw the alliance views, and those only up to the buzzer (views.window)
        if c < a - AROUND or d > b + (ENDS_EARLY if views else AROUND):
            self.st[m]["stages"]["detect"] = {"status": OUTDATED, "at": now(), "note": f"looked at the frames around {a} to {b}, the match is {c} to {d}"}

    def update(self, m: str, result: dict) -> None:
        st = self.st[m]
        for k, rec in (result.get("stages") or {}).items():
            if k == "calibration_measure":
                st["info"]["calibration_measure"] = rec
                continue
            st["stages"][k] = rec
        done = [k for k, rec in (result.get("stages") or {}).items() if rec.get("status") == "ok" and k != "calibration_measure"]
        if "overlay" in done:
            self.window_moved(m)
        self.ran[m].update(done)      # all of them first: what the same task did after a stage was made from its new results
        for k in done:
            self.did(m, k)
        for k, v in (result.get("info") or {}).items():
            st["info"][k] = v
        self.refresh(m)

    def catch_up(self, m: str) -> None:
        """What another process wrote into the match's status.json since this one last did is taken over; under status_lock()."""
        st, base, disk = self.st[m], self.seen[m], read_json(status_path(m))
        own = plain(st)["stages"]
        self.others[m] = {k for k in self.others.get(m, ()) if own.get(k) == base["stages"].get(k)}
        if disk and disk != base:
            self.others[m] |= take_over(st, base, disk)

    def save(self, m: str, numbers: bool = False) -> None:
        """The match's status.json, with what others have put into it since. Until 27 Dec 2026 each process wrote its own copy, read at its start: the score bars read
        beside the detector took the records of 18 finished detections of 2026cascmp back at their end."""
        st = self.st[m]
        with status_lock(m):
            self.catch_up(m)
            if numbers:
                try:
                    collect_info(m, st)
                except Exception as e:  # noqa: BLE001 - status numbers must never stop the batch
                    st["info"]["collect_error"] = f"{type(e).__name__}: {e}"
                st["verdict"], st["flags"] = verdict(st, self.a.until)
            save_status(st)
            self.seen[m] = plain(st)

    def refresh(self, m: str) -> None:
        st, t = self.st[m], time.perf_counter()
        self.save(m, numbers=True)
        write_event_files(event_of(m))
        tm = st.setdefault("timing", {})       # in the main process, which starts nothing meanwhile; the last time is noted by the next
        tm["bookkeeping_s"] = round(tm.get("bookkeeping_s", 0) + time.perf_counter() - t, 3)

    # ----------------------------------------------------------------- times (timing.py)
    def note_waiting(self) -> None:
        """What waits for a free worker, for the card or for another match, and since when: looked at in every turn of the loop."""
        t = time.time()
        for key in ([(q[2], q[3][0]) for q in self.cpu_q] + list(self.det_q)
                    + [(p, m) for m, p in self.phase.items() if p in ("await_cal", "await_decide")]):
            self.ready.setdefault(tuple(key), t)

    def waited(self, kind: str, m: str) -> float:
        t = time.time()
        return round(max(0.0, t - self.ready.pop((kind, m), t)), 2)

    def timed(self, kind: str, m: str, result: dict) -> None:
        """A task ended: how long it had waited and how long its process took to begin go into its first stage's record; a stage that could not say
        anything itself (its worker died or was ended) gets the time since the task, or the stage before it, began."""
        at, waited, _ = self.begun.pop((kind, m), (None, 0.0, []))
        if at is None:
            return
        if kind == "fitrule":      # m is the event: noted in the first match it was for
            if result.get("timing") and (ms := self.rule_waiting.get(m)):
                TM.task(self.st[ms[0]], "rule for the event's camera fits", {**result["timing"], "waited_s": waited})
            return
        st = self.st[m]
        had = st.setdefault("timing", {}).setdefault("setups", [])
        if self.setup and self.setup not in had:
            had.append(self.setup)
        recs = [r for r in (result.get("stages") or {}).values() if isinstance(r, dict)]
        docs = [r["timing"] for r in recs if r.get("timing")] or ([result["timing"]] if result.get("timing") else [])
        for r in recs:
            if not r.get("timing") and r.get("status") == "failed":
                r["timing"] = TM.cut(max([at] + [TM.seconds(d["end"]) or at for d in docs]), "the worker could not say more")
                docs = docs or [r["timing"]]
        if docs:
            docs[0].update(waited_s=waited, begin_s=round(max(0.0, (TM.seconds(docs[0]["start"]) or at) - at), 2))
        if kind == "balls":
            TM.task(st, "fuel search ahead", result.get("timing"))
        elif kind == "pretrack" and docs:
            TM.task(st, "tracker pass for the end views", docs[0])

    def say_times(self) -> None:
        """One line per match when nothing more is to be done for it."""
        for m, p in self.phase.items():
            if p in ("done", "stopped") and m not in self.told and self.setup and self.setup in ((self.st[m].get("timing") or {}).get("setups") or []):
                self.told.add(m)
                try:
                    from . import timing_report as TR

                    self.log(f"{m}: {TR.line(self.st[m], self.t_start)}")
                except Exception as e:  # noqa: BLE001 - numbers about the run must never stop it
                    self.log(f"{m}: times not summed up: {type(e).__name__}: {e}")

    def event_times(self) -> None:
        """The table of this run's matches, and each event's summary beside its other files (it stays when the matches' folders are packed)."""
        try:
            from . import timing_report as TR

            touched = [self.st[m] for m in self.matches if m in self.told]
            if touched:
                self.log("where the time went in this run\n" + TR.table(TR.summary(touched, since=self.t_start)))
                for ek in sorted({event_of(st["match"]) for st in touched}):
                    write_json_atomic(event_dir(ek) / "timing.json", TR.summary(event_statuses(ek), title=ek))
        except Exception as e:  # noqa: BLE001
            self.log(f"times not summed up: {type(e).__name__}: {e}")

    # ----------------------------------------------------------------- planning
    def mark_interrupted(self, m: str) -> None:
        """Stages left "running" (this run stopped, or an earlier one was killed) become "interrupted": not done."""
        st = self.st.get(m)
        running = [k for k, r in (st or {"stages": {}})["stages"].items() if r.get("status") == "running" and k not in self.others.get(m, ())]      # not another process's
        if not running:
            return
        cut = {"identify": t} if (t := (self.split_main.get(m) or {}).get("timing")) else {}
        for key in [k for k in self.begun if k[1] == m]:      # the first stage of a task stands for the task: it says what it finished only at its end
            at, _, stages = self.begun.pop(key)
            k = next((s for s in stages if (st["stages"].get(s) or {}).get("status") == "running"), None)
            doc = TM.cut(at, "stopped with the batch")
            if k is None:
                TM.task(st, f"{key[0]}, stopped with the batch", doc)
            else:
                cut[k] = TM.joined([cut.get(k), doc])
        for k in running:
            st["stages"][k] = {**st["stages"][k], "status": "interrupted", "interrupted_at": now(), **({"timing": cut[k]} if k in cut else {})}
        try:
            self.refresh(m)
        except Exception as e:  # noqa: BLE001 - best effort while stopping
            self.log(f"{m}: status not saved while stopping: {type(e).__name__}: {e}")

    def start(self, m: str) -> None:
        st = self.st[m]
        for k, rec in list(st["stages"].items()):   # interrupted earlier: not done
            if rec.get("status") == "running":
                st["stages"][k] = {**rec, "status": "interrupted"}
        if self.id_on and not self.mf and any(s in st["stages"] for s in MATCHER_STAGES):
            # run with the reader after matcher first: its records are set aside and a skipped identify runs now
            st["info"]["matcher_first_before"] = {"stages": {s: st["stages"].pop(s) for s in MATCHER_STAGES
                                                             if s in st["stages"]},
                                                  "info": st["info"].pop("matcher_first", None), "at": now()}
            if (st["stages"].get("identify") or {}).get("status") == "skipped":
                st["stages"].pop("identify")
            self.log(f"{m}: matcher-first records set aside (identity mode reader now)")
        layout = ((st["stages"].get("precheck") or {}).get("result") or {}).get("layout")
        if layout not in (None, "ok") and not self.needs(m, "precheck"):
            self.phase[m] = "stopped"   # layout_unsupported / no_bar found earlier
            self.refresh(m)
            return
        if not self.needs(m, "overlay") and (self.needs(m, "detect") or self.needs(m, "track") or not stage_done(st, "track")):
            # a score bar stored before the rules: the match's start and end are brought to them before anything is detected or tracked. A finished match, also one
            # that only gets its fuel again, stays as it is
            from .overlay import recheck_end, recheck_start

            c = recheck_end(OUT_DIR / m)
            if c:
                self.log(f"{m}: match end {c['from']} -> {c['to']}: {c['note']}")
                collect_info(m, st)
            c = recheck_start(OUT_DIR / m) if cfg.video_path(m).exists() else None      # a moved start needs the detector's pass again
            if c:
                self.log(f"{m}: match start {c['from']} -> {c['to']}: {c['note']}")
                collect_info(m, st)
                if (st["stages"].get("detect") or {}).get("status") in DONE:
                    st["stages"]["detect"] = {"status": OUTDATED, "at": now(), "note": f"made with the match start {c['from']}, it is {c['to']}"}
                self.save(m)      # at once: the score bar on disk has the new start already, a run that ends here must not leave "ok" beside it
        ov = (st.get("info") or {}).get("overlay") or {}
        ev = ov.get("events") or {}
        if ov and not self.needs(m, "overlay") and (ev.get("match_start") is None or ev.get("match_end") is None):
            self.phase[m] = "stopped"   # no_bar from an earlier overlay run: no match period, nothing more to do
            self.refresh(m)
            return
        todo = [s for s in ("precheck", "overlay") if self.needs(m, s)]
        measure = self.needs(m, "calibration")
        if measure:
            meta = calibration_meta(m)
            if meta and meta["reused_from"]:   # --redo-calibration: the copy goes, the source keeps its own
                (OUT_DIR / m / "calibration.json").unlink()
            st["stages"].pop("calibration", None)
            (OUT_DIR / m / ROBOT_CHECK_FILE).unlink(missing_ok=True)   # judged again after detection
        if todo or measure:
            self.phase[m] = "pre"
            self.push(-1 if self.a.pre_first else 2, "pre", (m, todo, measure))
        else:
            self.after_pre(m)

    def push(self, prio: int, kind: str, args: tuple) -> None:
        self.seq += 1
        self.cpu_q.append((prio, self.seq, kind, args))
        self.cpu_q.sort()

    def after_pre(self, m: str) -> None:
        st = self.st[m]
        pre = st["stages"].get("precheck") or {}
        if pre.get("status") == "failed" or (pre.get("result") or {}).get("layout") not in (None, "ok"):
            self.phase[m] = "stopped"
            return
        ov = st["stages"].get("overlay") or {}
        if ov.get("status") == "failed":
            self.phase[m] = "stopped"
            return
        if not self.wanted("calibration"):
            self.phase[m] = "done"
            return
        ev = (read_json(OUT_DIR / m / "overlay_summary.json", {}) or {}).get("events", {})
        if (OUT_DIR / m / "overlay_summary.json").exists() and (ev.get("match_start") is None or ev.get("match_end") is None):
            self.phase[m] = "stopped"   # no_bar
            return
        if self.needs(m, "calibration"):
            meas = load_measure(m)
            if meas is None:
                st["stages"]["calibration"] = {"status": "failed", "at": now(),
                                               "error": "no calibration measurement (see data/work/<m>/batch/log.txt)"}
                self.phase[m] = "stopped"
                return
            self.measures[m] = meas
            self.phase[m] = "await_cal"
            return
        self.after_cal(m)

    def decide_calibrations(self) -> None:
        """Every match waiting for a calibration decision: reuse the nearest passing root of its event; if none passes
        and an automatic calibration of the event is under way, wait for it; else start one (or give up)."""
        from . import field

        for m in [x for x in self.matches if self.phase.get(x) == "await_cal"]:
            ek = event_of(m)
            st = self.st[m]
            roots = event_roots(ek)
            hint = cfg.load_match_info(m).get("calibration_from")
            roots = [r for r in roots if r != m]
            cands = order_candidates(m, roots, self.order, hint, self.a.max_reuse_candidates)
            meas = self.measures[m]
            chosen, summ = None, []
            t0, clock = time.time(), TM.Clock()
            for r in cands:
                if (m, r) not in self.checks:
                    try:
                        self.checks[(m, r)] = field.reuse_check(meas, r)
                    except Exception as e:  # noqa: BLE001
                        self.checks[(m, r)] = {"from_match": r, "worst_tag_error_px": None, "hub_tags": {},
                                               "image_shift_vs_source_reference": None, "passed": False,
                                               "error": f"{type(e).__name__}: {e}"}
                c = self.checks[(m, r)]
                summ.append(summarise_check(c))
                if c["passed"] and chosen is None:
                    chosen = c
            if chosen:
                try:
                    with match_log(m, f"calibration reuse from {chosen['from_match']}"):
                        field.reuse_apply(m, meas, chosen)
                    set_calibration_from(m, chosen["from_match"])
                    st["stages"]["calibration"] = stage_rec("ok", t0, clock, result={
                        "source": "reused", "root": chosen["from_match"], "check": summarise_check(chosen),
                        "candidates": summ})
                    st["stages"]["calibration"]["timing"]["waited_s"] = self.waited("await_cal", m)
                    self.did(m, "calibration")
                    self.log(f"{m}: calibration reused from {chosen['from_match']} "
                             f"(worst tag {summarise_check(chosen)['worst_tag_px']} px, shift "
                             f"{summarise_check(chosen)['shift_px']} px)")
                except Exception as e:  # noqa: BLE001
                    st["stages"]["calibration"] = failure_rec(t0, e, clock)
                    self.phase[m] = "stopped"
                    self.refresh(m)
                    continue
                self.measures.pop(m, None)
                self.refresh(m)
                self.after_cal(m)
                continue
            if self.autocal_pending[ek]:
                if (st["stages"].get("calibration") or {}).get("status") != "waiting":
                    st["stages"]["calibration"] = {"status": "waiting", "at": now(), "candidates": summ,
                                                   "note": "reuse refused; waiting for the event's automatic "
                                                           f"calibration of {sorted(self.autocal_pending[ek])}"}
                    self.refresh(m)
                continue
            if summ:   # same record as field.reuse_calibration writes on refusal, for the first candidate
                write_json_atomic(OUT_DIR / m / "calibration_reuse_check.json",
                                  {**self.checks[(m, cands[0])], "batch_candidates": summ})
            if self.a.no_auto_calibration or self.autocals_started[ek] >= self.a.max_auto_calibrations:
                why = ("--no-auto-calibration" if self.a.no_auto_calibration else
                       f"--max-auto-calibrations {self.a.max_auto_calibrations} reached for {ek}")
                st["stages"]["calibration"] = {"status": "needs_calibration", "at": now(), "candidates": summ,
                                               "error": f"no calibrated match of {ek} fits ({why})"}
                self.log(f"{m}: no reusable calibration ({summ}); {why}")
                self.phase[m] = "stopped"
                self.measures.pop(m, None)
                self.refresh(m)
                continue
            self.autocal_pending[ek].add(m)
            self.autocals_started[ek] += 1
            pin = pin_source(m, roots, self.order)
            st["stages"]["calibration"] = {"status": "running", "at": now(), "candidates": summ,
                                           "note": "reuse refused by every candidate: automatic calibration" +
                                                   (f" pinned to the trusted fit {pin}" if pin else " (first fit)")}
            self.phase[m] = "autocal"
            self.log(f"{m}: no reusable calibration ({summ or 'no calibrated match in ' + ek}); automatic calibration "
                     + (f"pinned to the camera position of {pin} (re-aimed / re-zoomed view, needs a look)" if pin else
                        "(first fit of the event, NEW CAMERA POSITION, needs a look)"))
            self.refresh(m)
            # fits the new one must agree with on where the camera is: the trusted ones, else every other own fit
            peers = [] if getattr(self.a, "allow_camera_move", False) else (trusted_roots(roots) or list(roots))
            self.push(-2 if self.a.pre_first else 1, "autocal", (m, pin, peers))

    def after_cal(self, m: str) -> None:
        if self.fit_rule and m not in self.rule_done:
            from . import fit_rule as FR

            if FR.applies(m):   # composite layout: wait until every calibration of the event in this run is decided
                self.phase[m] = "await_rule"
                return
        self.after_cal_go(m)

    def decide_fit_rules(self) -> None:
        """--fit-rule: once no match of an event in this run is still before its calibration decision, judge the
        event's automatic fits with the rule (one CPU task per event: fit_rule.apply, re-fits included)."""
        before = ("pre", "await_cal", "autocal")
        for ek in self.events:
            if ek in self.rule_pending:
                continue
            ms = [m for m in self.matches if event_of(m) == ek]
            waiting = [m for m in ms if self.phase.get(m) == "await_rule"]
            if not waiting or any(self.phase.get(m) in before for m in ms):
                continue
            self.rule_pending.add(ek)
            self.push(-3, "fitrule", (ek, waiting))
            self.log(f"{ek}: fit rule {self.fit_rule} on the fits of {len(waiting)} matches")

    def finish_fit_rule(self, ek: str, waiting: list[str], result: dict) -> None:
        self.rule_pending.discard(ek)
        out = result.get("fit_rule") or {}
        if "fit_rule" not in result:
            err = result.get("error") or str(result.get("stages"))[:300]
            self.log(f"{ek}: fit rule failed, the fits are left for review: {err}")
        for m in waiting:
            self.rule_done.add(m)
            st = self.st[m]
            c = read_json(OUT_DIR / m / "calibration.json") or {}
            root = c.get("reused_from") or m
            rec = out.get(root)
            cal = st["stages"].get("calibration") or {}
            if rec:
                cal["fit_rule"] = {k: rec.get(k) for k in ("decision", "reasons", "group", "from_consensus_m")
                                   if k in rec}
                cal["fit_rule"]["root"] = root
                if rec.get("decision") == "accept_refit" and root == m:
                    cal.update(status="ok", at=now(), error=None)
                    self.did(m, "calibration")
                    try:
                        set_calibration_from(m, None)
                    except Exception as e:  # noqa: BLE001
                        self.log(f"{m}: match.json calibration_from not updated: {type(e).__name__}: {e}")
                st["stages"]["calibration"] = cal
            self.refresh(m)
            if (st["stages"].get("calibration") or {}).get("status") in DONE:
                self.after_cal_go(m)
            else:
                self.phase[m] = "stopped"

    def after_cal_go(self, m: str) -> None:
        if self.wanted("detect") and self.needs(m, "detect"):
            self.phase[m] = "detect"
            self.st[m]["stages"]["detect"] = {"status": "queued", "at": now()}
            self.det_q.append(("detect", m))
        else:
            self.after_detect(m)

    def after_detect(self, m: str) -> None:
        rec = self.st[m]["stages"].get("detect") or {}
        if self.wanted("detect") and rec.get("status") not in DONE:
            self.phase[m] = "stopped"
            return
        if rec.get("status") in DONE and not (rec.get("result") or {}).get("partial"):
            clock = TM.Clock()
            try:   # the robots themselves judge the camera fit (cheap: one read of detections.csv)
                rc = camera_robot_check(m)
            except Exception as e:  # noqa: BLE001 - a check that cannot run must not stop the batch
                rc = None
                self.log(f"{m}: robots check of the camera fit did not run: {type(e).__name__}: {e}")
            TM.task(self.st[m], "robots check of the camera fit", clock.doc())
            if robot_check_stops(rc):
                self.log(f"{m}: camera fit REFUSED by the robots check, match stopped before tracking: "
                         + "; ".join(rc["problems"]))
                self.phase[m] = "stopped"
                self.refresh(m)
                return
        if self.names_stand(m):
            if self.mf:
                self.mf_settle(m)
            return self.to_post(m)
        if self.mf:
            return self.mf_after_detect(m)
        if self.id_on and self.needs(m, "identify"):
            # next on the GPU (ahead of other matches' detection) so this match's CPU stages can start
            self.phase[m] = "identify"
            self.st[m]["stages"]["identify"] = {"status": "queued", "at": now()}
            self.det_q.insert(0, ("identify", m))
            return
        self.after_identify(m)

    def after_identify(self, m: str) -> None:
        if self.mf:
            return self.mf_after_identify(m)
        rec = self.st[m]["stages"].get("identify") or {}
        if self.id_on and self.wanted("identify") and rec.get("status") not in DONE:
            self.phase[m] = "stopped"   # failed:identify (track would otherwise run on hand reads only)
            return
        self.to_post(m)

    def to_post(self, m: str) -> None:
        todo = self.post_todo(m)
        if todo:
            self.phase[m] = "post"
            track_by_batch = "track" in todo or (self.st[m]["stages"].get("track") or {}).get("status") == "ok"
            self.push(0, "post", (m, todo, self.a.trim, not self.a.no_export, track_by_batch))
        else:
            self.phase[m] = "done"

    # ----------------------------------------------------------------- main loop
    def finish(self, kind: str, m: str, result: dict) -> None:
        """A task ended (or died): record it and move the match on."""
        self.timed(kind, m, result or {})
        if kind == "fitrule":   # m is the event key here
            return self.finish_fit_rule(m, self.rule_waiting.pop(m, []), result or {})
        if self.mf and self.mf_finish(kind, m, result):
            return
        if self._finish_split(kind, m, result):
            return
        for s_, rec in list(self.st[m]["stages"].items()):   # marked running but not reported: stopped earlier
            if rec.get("status") == "running" and s_ not in (result.get("stages") or {}):
                self.st[m]["stages"][s_] = {"status": "not_run", "at": now(),
                                            "note": "an earlier stage of this task failed or stopped it"}
        self.update(m, result)
        self.log(f"{m}: {kind} finished -> " + ", ".join(
            f"{k} {v.get('status')} {v.get('seconds', '')}s" for k, v in (result.get("stages") or {}).items())
                 + f"; verdict {self.st[m].get('verdict')}")
        if kind == "pre":
            self.after_pre(m)
        elif kind == "autocal":
            self.autocal_pending[event_of(m)].discard(m)
            if (self.st[m]["stages"].get("calibration") or {}).get("status") == "ok":
                self.did(m, "calibration")
                try:   # own fit now: a calibration_from naming another match would mislead
                    set_calibration_from(m, None)
                except Exception as e:  # noqa: BLE001 - a match.json note must not stop the batch
                    self.log(f"{m}: match.json calibration_from not updated: {type(e).__name__}: {e}")
                self.after_cal(m)
            elif self.fit_rule and m not in self.rule_done and fit_rule_applies(m):
                self.phase[m] = "await_rule"   # a refused free fit: the rule may fit it at the consensus position
            else:
                self.phase[m] = "stopped"
        elif kind == "detect":
            self.after_detect(m)
        elif kind == "identify":
            self.after_identify(m)
        else:
            self.phase[m] = "done"
        self.refresh(m)

    def _finish_split(self, kind: str, m: str, result: dict) -> bool:
        """FRC_BATCH_PRETRACK_CPU: identify in three tasks. True when handled here."""
        stg = result.get("stages") or {}
        if kind == "identify":
            rec = stg.get("identify") or {}
            if rec.get("status") == "ok" and (rec.get("result") or {}).get("pending_end_view"):
                self.split_main[m] = rec
                self.st[m]["stages"]["identify"] = {"status": "running", "at": now(), "note": "main view read; "
                                                    "tracker pass on a CPU worker, then end views"}
                self.save(m)
                if getattr(self, "ahead", {}).get(m) and self.phase.get(m) == "await_decide":      # read ahead: the tracker pass uses the decision
                    self.ahead[m] = "read"
                    self.log(f"{m}: identify main view ok {rec.get('seconds')}s, ahead of the decision")
                    return True
                self.phase[m] = "pretrack"
                self.log(f"{m}: identify main view ok {rec.get('seconds')}s; tracker pass queued (CPU)")
                self.push(-3, "pretrack", (m,))
                return True
            return False
        if kind == "pretrack":
            rec = stg.get("pretrack") or {"status": "failed", "error": "no result"}
            self.split_pre[m] = rec
            self.log(f"{m}: pretrack finished -> {rec.get('status')} {rec.get('seconds', '')}s")
            if rec.get("status") == "ok":
                self.phase[m] = "identify_end"
                self.st[m]["stages"]["identify"]["note"] = "tracker pass done; end views queued (GPU)"
                self.save(m)
                self.det_q.insert(0, ("identify_end", m))
                return True
            fail = dict(rec, error="identify tracker pass (CPU worker) failed: " + str(rec.get("error")))
            if tm := (self.split_main.get(m) or {}).get("timing"):
                fail["timing"] = tm        # the main view's reading; the tracker pass is among the match's tasks
            result = {"stages": {"identify": fail}}
            self.update(m, result)
            self.after_identify(m)
            self.refresh(m)
            return True
        if kind == "identify_end":
            rec = stg.get("identify") or {}
            main, pre = self.split_main.pop(m, {}), self.split_pre.pop(m, {})
            if rec:
                rec["split"] = {"main_s": main.get("seconds"), "end_s": rec.get("seconds"),
                                "pretrack_s": pre.get("seconds")}
                if tm := TM.joined([main.get("timing"), rec.get("timing")]):
                    if pre.get("seconds") is not None:
                        tm["beside"] = {**tm.get("beside", {}), "tracker pass on a processor worker": pre["seconds"]}
                    rec["timing"] = tm
                rec["seconds"] = round((main.get("seconds") or 0) + (rec.get("seconds") or 0), 1)
            self.update(m, result)
            self.log(f"{m}: identify finished -> identify {rec.get('status')} {rec.get('seconds', '')}s "
                     f"(split {rec.get('split')}); verdict {self.st[m].get('verdict')}")
            self.after_identify(m)
            self.refresh(m)
            return True
        return False

    def end_overdue(self, pool, gpu: bool, running: dict, queued: dict, watch) -> bool:
        """FRC_STAGE_LIMIT: tasks whose stage is over its time limit are ended and recorded as failed there. Ending a worker ends its
        whole pool, so the pool's other CPU tasks go back into the queue. True = the pool is gone."""
        mine = [f for f, (k, _) in running.items() if (k in GPU_KINDS) == gpu and not f.done()]
        over = {}
        for f in mine:
            kind, m = running[f]
            note = {} if kind in ("fitrule", "balls") else stage_limit.read(stage_note(m))
            args = queued[f][2] if f in queued else ()
            stage = note.get("stage") or first_stage(kind, args)
            lim = watch.over(f, stage)
            if lim is not None:
                over[f] = (stage, lim, note.get("done") or {})
        if not over:
            return False
        stage_limit.end_pool(pool)
        watch.forget(mine)
        lost = [(f, *running.pop(f)) for f in mine]
        for f, kind, m in lost:
            if f in over:
                continue
            if gpu:       # only with FRC_BATCH_GPU_PROCS; not again here: a cut-off reader leaves tracks it would take for its own
                self.finish(kind, m, {"stages": {("identify" if kind == "identify_end" else kind): dict(
                    stage_rec("failed", time.time()), error="stopped together with a stage over its time limit; re-run the batch")}})
                continue
            self.log(f"{m}: {kind} starts again (it shared the workers with a stage that was stopped)")
            if kind != "fitrule" and (kind, m) in self.begun:
                TM.task(self.st[m], f"{kind}, lost with a stage that was stopped", TM.cut(self.begun.pop((kind, m))[0], "started again"))
            self.push(*queued[f])
        for f, kind, m in lost:
            if f not in over:
                continue
            stage, lim, before = over[f]
            why = f"stopped: over its time limit of {lim:.0f} s"
            self.log(f"{m}: {stage} {why}")
            if kind == "fitrule":
                self.finish(kind, m, {"error": f"the fit rule was {why}"})
                continue
            rec = dict(stage_rec("failed", time.time() - lim), error=why)
            # what the task had finished before counts, except the first look at the video: its notes are lost with the worker
            self.finish(kind, m, {"stages": {**({} if kind == "pre" else before), stage: rec}})
        return True

    def run(self) -> int:
        import multiprocessing as mp
        import signal
        from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
        from concurrent.futures.process import BrokenProcessPool

        def _term(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, _term)   # systemd stop: same clean-up as Ctrl-C
        for ek in self.events:
            event_dir(ek).mkdir(parents=True, exist_ok=True)
        self.log_fh = open(event_dir(self.events[0]) / "batch.log", "a") if self.events else None
        cpu_env = {"FRC_NAS_DIR": os.environ.get("FRC_NAS_DIR"), **cpu_only(self.a.detect_device)}
        det_env = dict(cpu_env, FRC_DETECT_BAND="calibration" if self.a.detect_band == "calibration" else "")
        for k, v in (("FRC_DETECT_DEVICE", self.a.detect_device), ("FRC_DETECT_CUDNN", self.a.detect_cudnn),
                     ("FRC_DETECT_HALF", self.a.detect_half), ("FRC_DETECT_BATCH", self.a.detect_batch),
                     ("FRC_DETECT_FAST", self.a.detect_fast), ("FRC_DETECT_PREFETCH", self.a.detect_prefetch)):
            if v is not None:
                det_env[k] = str(v)
        # thread caps, set before the worker imports numpy / OpenCV / torch (OPENCV_FOR_THREADS_NUM: OpenCV's own pool)
        if self.a.threads_per_worker:
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OPENCV_FOR_THREADS_NUM"):
                cpu_env[k] = str(self.a.threads_per_worker)
        if self.a.detect_threads:
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
                det_env[k] = str(self.a.detect_threads)
            det_env["OPENCV_FOR_THREADS_NUM"] = str(min(2, self.a.detect_threads))
        ctx = mp.get_context("spawn")

        def new_cpu():
            return ProcessPoolExecutor(self.a.workers, mp_context=ctx, initializer=_worker_init,
                                       initargs=(cpu_env,), max_tasks_per_child=1)

        gpu_procs = gpu_procs_setting()
        self.split_pre = {}

        def new_det():
            return ProcessPoolExecutor(gpu_procs, mp_context=ctx, initializer=_gpu_worker_init, initargs=(det_env,))

        self.log(f"batch run: {len(self.matches)} matches ({', '.join(self.events)}), workers {self.a.workers}, "
                 f"until {self.stages[self.until]}, NAS {os.environ.get('FRC_NAS_DIR')}, out {OUT_DIR}, detection "
                 + ", ".join(f"{k}={v}" for k, v in det_env.items() if k.startswith("FRC_DETECT"))
                 + ("; identity ON: " + ", ".join(f"{k}={v}" for k, v in sorted(os.environ.items())
                                                  if k.startswith("FRC_IDENTITY") or k in ("HF_HOME", "HF_HUB_OFFLINE"))
                    if self.id_on else "")
                 + f"; shots fast paths {_shots_fast_label()}, threads {self.a.threads_per_worker or 'default'}"
                 + f"; overlay fast {_overlay_fast_label()}"
                 + f"; speed switches: GPU processes {gpu_procs}, " + ", ".join(
                     f"{k}={os.environ.get(k, '')}" for k in ("FRC_BATCH_PRETRACK_CPU", "FRC_SHARE_BLOBS"))
                 + (self.mf_log_line() if self.mf else ""))
        cpu, det = new_cpu(), None
        self.det_q = []
        running: dict = {}          # future -> (kind, match)
        queued: dict = {}           # future -> its cpu_q entry, to run it again
        watch = stage_limit.Watch() if stage_limit.factor() else None
        det_deaths = 0
        self.setup = TM.setup(workers=self.a.workers, threads=self.a.threads_per_worker, gpu_processes=gpu_procs)
        t_start = self.t_start = time.time()
        for m in self.matches:
            self.start(m)
        try:
            while True:
                self.decide_calibrations()
                if self.fit_rule:
                    self.decide_fit_rules()
                if self.mf:
                    self.mf_decide_ready()
                self.note_waiting()
                self.say_times()
                n_cpu = sum(1 for k, _ in running.values() if k not in GPU_KINDS)
                while self.cpu_q and n_cpu < self.a.workers:
                    prio, _, kind, args = self.cpu_q.pop(0)
                    m = args[0]
                    if watch and kind not in ("fitrule", "balls"):
                        stage_note(m).unlink(missing_ok=True)
                    if kind == "fitrule":
                        self.rule_waiting[m] = list(args[1])
                    fn = {"pre": task_pre, "autocal": task_autocal, "post": task_post, "pretrack": task_pretrack,
                          "fitrule": task_fit_rule, "balls": task_balls,
                          "trk": task_track_pass}[kind]
                    marks = (["calibration"] if kind == "autocal" else [] if kind in ("pretrack", "fitrule", "balls") else
                             [args[1]] if kind == "trk" else list(args[1]))
                    for s_ in marks:
                        self.st[m]["stages"][s_] = {"status": "running", "at": now()}
                    if kind != "fitrule":
                        self.save(m)
                    fut = cpu.submit(fn, *args)
                    running[fut], queued[fut] = (kind, m), (prio, kind, args)
                    self.begun[(kind, m)] = (time.time(), self.waited(kind, m), ["identify"] if kind == "pretrack" else marks)
                    self.log(f"{m}: {kind} started {marks + (['calibration measurement'] if kind == 'pre' and args[2] else [])}")
                    n_cpu += 1
                while self.det_q and sum(1 for k, _ in running.values() if k in GPU_KINDS) < gpu_procs:
                    det = det or new_det()
                    gk, m = self.det_q.pop(0)
                    if gk != "identify_end":
                        self.st[m]["stages"][gk] = {"status": "running", "at": now()}
                    self.save(m)
                    if watch:
                        stage_note(m).unlink(missing_ok=True)
                    fut = (det.submit(task_detect, m, self.a.detect_stop) if gk == "detect" else
                           det.submit(task_identify_end, m) if gk == "identify_end" else
                           det.submit(task_match, m) if gk == "match" else
                           det.submit(task_identify, m, IDENTIFY_OVER) if self.mf and not self.cb else
                           det.submit(task_identify, m))
                    running[fut] = (gk, m)
                    self.begun[(gk, m)] = (time.time(), self.waited(gk, m), ["identify" if gk == "identify_end" else gk])
                    self.log(f"{m}: {gk} started")
                if not running:
                    if self.cpu_q or self.det_q or any(self.phase.get(x) in ("await_cal", "await_rule")
                                                       for x in self.matches):
                        continue
                    if self.mf and any(self.phase.get(x) == "await_decide" for x in self.matches):
                        self.mf_unstick()
                        continue
                    break
                done, _ = wait(list(running), timeout=WATCH_S if watch else 60, return_when=FIRST_COMPLETED)
                for f in done:
                    if f not in running:
                        continue
                    kind, m = running.pop(f)
                    try:
                        result = f.result()
                    except BrokenProcessPool as e:
                        if kind in GPU_KINDS:
                            # the pool is broken: every GPU task in flight is lost (several with FRC_BATCH_GPU_PROCS)
                            lost = [(kind, m)] + [running.pop(g) for g, (k2, _) in list(running.items())
                                                  if k2 in GPU_KINDS]
                            if det is not None:
                                det.shutdown(wait=False, cancel_futures=True)
                            det = None
                            det_deaths += 1
                            for k2, m2 in lost:
                                rec = failure_rec(time.time(), e)
                                rec["error"] = (f"the GPU process died during {k2} (GPU or driver error?); re-run "
                                                f"the batch to retry")
                                self.finish(k2, m2, {"stages": {("identify" if k2 == "identify_end" else k2): rec}})
                            if det_deaths > self.a.detect_restarts:
                                for gk, x in self.det_q:
                                    self.st[x]["stages"]["identify" if gk == "identify_end" else gk] = {
                                        "status": "failed", "at": now(),
                                        "error": "not run: the GPU process died earlier in this batch"}
                                    self.phase[x] = "stopped"
                                    self.refresh(x)
                                self.det_q.clear()
                            continue
                        # a CPU worker died (killed, out of memory?): every CPU task in flight is lost
                        lost = [(f, kind, m)] + [(g, *running.pop(g)) for g, (k2, _) in list(running.items()) if k2 not in GPU_KINDS]
                        cpu.shutdown(wait=False, cancel_futures=True)
                        cpu = new_cpu()
                        for f2, k2, m2 in lost:
                            if k2 == "fitrule":
                                self.finish(k2, m2, {"error": "a CPU worker process died during the fit rule"})
                                continue
                            st_name = first_stage(k2, queued[f2][2])      # what was finished before in this task is not known here
                            rec = failure_rec(time.time(), e)
                            rec["error"] = "a CPU worker process died (out of memory?); re-run the batch to retry"
                            self.finish(k2, m2, {"stages": {st_name: rec}})
                        continue
                    except Exception as e:  # noqa: BLE001
                        result = {"stages": {{"identify_end": "identify"}.get(kind, kind): failure_rec(time.time(), e)}}
                    self.finish(kind, m, result)
                if watch:
                    watch.tick()
                    for gpu in (False, True):
                        if self.end_overdue(det if gpu else cpu, gpu, running, queued, watch):
                            cpu, det = (cpu, None) if gpu else (new_cpu(), det)
                    queued = {f: q for f, q in queued.items() if f in running}
        except (KeyboardInterrupt, Exception) as e:  # noqa: BLE001 - a runner bug must not leave stages "running"
            if isinstance(e, KeyboardInterrupt):
                self.log("interrupted: stopping; stages in progress are recorded as interrupted (re-run to resume)")
            else:
                self.log(f"batch runner error, stopping: {type(e).__name__}: {e}\n"
                         + "".join(traceback.format_exception(e))[-2000:])
            cpu.shutdown(wait=False, cancel_futures=True)
            if det:
                det.shutdown(wait=False, cancel_futures=True)
            for m in self.matches:
                self.mark_interrupted(m)
            return 130 if isinstance(e, KeyboardInterrupt) else 1
        cpu.shutdown()
        if det:
            det.shutdown()
        if not self.a.no_export and self.wanted("export"):
            try:
                from . import dashboard_export as D

                D.DASH_DIR.mkdir(parents=True, exist_ok=True)
                tmp = D.DASH_DIR / f".field.json.tmp-{os.getpid()}"
                D.write_json(tmp, D.field_json())
                tmp.replace(D.DASH_DIR / "field.json")
                idx = D.write_index()
                self.log(f"dashboard index: {len(idx['matches'])} matches in {D.DASH_DIR}")
            except Exception as e:  # noqa: BLE001
                self.log(f"dashboard index not written: {type(e).__name__}: {e}")
        for ek in sorted({event_of(m) for m in self.matches}):
            note_neighbours(ek, self.log)
        for m in self.matches:
            self.refresh(m)
        self.say_times()
        self.event_times()
        counts: dict[str, int] = {}
        for m in self.matches:
            counts[self.st[m]["verdict"]] = counts.get(self.st[m]["verdict"], 0) + 1
        self.log(f"batch finished in {time.time() - t_start:.0f} s: "
                 + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        if self.log_fh:
            self.log_fh.close()
        return 0


def add_match_json_key(m: str, key: str, value) -> None:
    from .tba import dump_match_json

    p = OUT_DIR / m / "match.json"
    have = read_json(p, {}) or {}
    if key not in have:
        p.write_text(dump_match_json({**have, key: value}))


def set_calibration_from(m: str, src: str | None) -> None:
    """After a calibration decision, match.json `calibration_from` names the match whose calibration m now uses
    (src; the same as calibration.json `reused_from`), and is absent when m got its own fit (src None). A different
    earlier value (a hand-written hint or an older decision) moves to `calibration_from_before`, so nothing is lost.
    Until 2026-12-05 the key was only added when missing, so after a re-decision it could name an old root; it is also
    the first reuse candidate on a later --redo-calibration and the source `frc-vision-scout run` reuses when
    calibration.json is missing (field.ensure_calibration), so a stale value misled both."""
    from .tba import dump_match_json

    p = OUT_DIR / m / "match.json"
    have = read_json(p, {}) or {}
    old = have.get("calibration_from")
    if old == src:
        return
    new = {k: v for k, v in have.items() if k != "calibration_from"}
    if src:
        new["calibration_from"] = src
    if old is not None:
        new["calibration_from_before"] = old
    p.write_text(dump_match_json(new))


# ============================================================================ status numbers and verdicts
def collect_info(m: str, st: dict) -> None:
    """Fill st["info"] from the match's files (cheap reads; heavy numbers come from the workers)."""
    info, od = st["info"], OUT_DIR / m
    mi = cfg.load_match_info(m)
    info["teams_schedule"] = mi.get("teams")
    osum = read_json(od / "overlay_summary.json")
    if osum:
        fin = osum.get("final") or {}
        info["overlay"] = {"events": osum.get("events"), "teams_check": osum.get("teams_check"),
                           "teams_read_from_bar": osum.get("teams_read_from_bar"),
                           "frames_with_bar": osum.get("frames_with_bar"), "frames_total": osum.get("frames_total"),
                           "video_gaps": len(osum.get("video_gaps") or []),
                           "bar_final_fuel": {"red": fin.get("red_fuel"), "blue": fin.get("blue_fuel")}}
        off = mi.get("official")
        if off:
            info["fuel_vs_official"] = {
                al: {"bar_final": fin.get(f"{al}_fuel"),
                     "official": (off[al].get("auto") or 0) + (off[al].get("teleop") or 0),
                     "gap": None if fin.get(f"{al}_fuel") is None else
                     (off[al].get("auto") or 0) + (off[al].get("teleop") or 0) - fin.get(f"{al}_fuel")}
                for al in ("red", "blue")}
    rc = read_json(od / ROBOT_CHECK_FILE)
    if rc:
        info["calibration_robot_check"] = {k: rc.get(k) for k in (
            "passed", "judged", "problems", "cells", "wall_share", "span_x_m", "span_y_m", "start_median_x_m",
            "accepted_by") if k in rc}
    else:
        info.pop("calibration_robot_check", None)
    meta = calibration_meta(m)
    if meta:
        cal = {"root": meta["root"], "source": "reused" if meta["reused_from"] else
               ("batch automatic fit" if meta["auto"] else "own fit (existing landmarks)"),
               "root_needs_review": meta["auto"] and not meta["approved"], "root_approved": meta["approved"],
               "root_approved_by": meta["approved_by"]}
        walls = ((read_json(od / "calibration.json", {}) or {}).get("camera_check") or {}).get("walls") or {}
        if walls.get("walls_to_look_at"):      # field.check_walls, made with the fit itself: a match that reuses a fit carries its answer
            cal["walls_to_look_at"] = walls["walls_to_look_at"]
        if walls.get("tags_elsewhere"):        # wall tags left out by name at this event, with the reason
            cal["wall_tags_elsewhere"] = walls["tags_elsewhere"]
        if meta["reused_from"]:
            c = (read_json(od / "calibration.json", {}) or {}).get("reuse_check")
            if c:
                cal["reuse_check"] = summarise_check(c)
        rec = (st["stages"].get("calibration") or {}).get("result") or {}
        if rec.get("candidates"):
            cal["candidates"] = rec["candidates"]
        if meta["auto"]:
            cb = read_json(OUT_DIR / meta["root"] / "calibration_batch.json", {}) or {}
            cal["auto_fit"] = {k: cb.get(k) for k in ("camera_position_m", "residual_px", "heldout_px")}
            if (cb.get("layout_change") or {}).get("warning"):
                cal["layout_change"] = cb["layout_change"]["warning"]
            if meta["root"] == m and cb.get("neighbours") and not cb["neighbours"].get("accepted_by"):
                cal["neighbours"] = cb["neighbours"]["reason"]
        info["calibration"] = cal
    else:
        rc = read_json(od / "calibration_reuse_check.json")
        if rc:
            info["calibration"] = {"root": None, "refused": summarise_check(rc),
                                   "candidates": rc.get("batch_candidates")}
    for stage, key, fn in (("detect", "detection", detection_stats), ("track", "tracking", track_stats),
                           ("shots", "shots", shots_stats), ("fuel", "fuel", fuel_stats)):
        rec = st["stages"].get(stage) or {}
        if rec.get("status") == "ok" and rec.get("result"):
            res = dict(rec["result"])
            if stage == "detect":
                info["detect_band"] = {"rows": res.pop("band", None), "source": res.pop("band_source", None)}
                info["detector"] = res.pop("settings", None)
            info[key] = res
        elif rec.get("status") == "adopted" and key not in info:
            try:
                info[key] = fn(m)
            except Exception as e:  # noqa: BLE001
                info[key] = {"error": f"{type(e).__name__}: {e}"}
    if "detect_band" not in info and (od / "detections.csv").exists():
        from .detect import CROP_Y0, CROP_Y1

        b = mi.get("detect_band")
        info["detect_band"] = {"rows": b or [CROP_Y0, CROP_Y1],
                               "source": "match.json detect_band" if b else "default rows (adopted detections)"}
    info["bumper_reads"] = (od / "bumper_reads.json").exists()
    if "identify" in st["stages"]:   # automatic identity was on for this match at some point
        info["identity"] = identity_info(m)
    if any(x in st["stages"] for x in MATCHER_STAGES):   # matcher first (batch_matcher.py)
        idn = info.get("identity") or {}
        if (st["stages"].get("identify") or {}).get("status") == "skipped":
            idn.pop("auto_reads", None)   # an auto_reads.json there is from an earlier reader run, not used now
        mfi = info.get("matcher_first") or {}
        mr = read_json(od / "match_reads.json") or {}
        # combined (experiment 71) keeps the reader's verdict: its mode is not "matcher_first"
        idn["mode"] = "combined" if mfi.get("mode") == "combined" else "matcher_first"
        idn["matcher_mode"] = mfi.get("mode", "matcher_first")   # matcher_first | matcher_only (exp. 56) | combined
        idn["matcher_reads"] = mr.get("n_reads")
        for k in ("rule", "library", "seed_index", "library_update"):
            if k in mfi:
                idn[k] = mfi[k]
        idn["pass_seconds"] = {x: (st["stages"].get(x) or {}).get("seconds")
                               for x in MATCHER_STAGES + ("identify", "track")}
        info["identity"] = idn


def identity_info(m: str) -> dict | None:
    """status numbers of automatic identification: auto_reads.json (identify) and identity.json (track); None when
    track has not written identity.json (yet)."""
    od = OUT_DIR / m
    ar = read_json(od / "auto_reads.json") or {}
    ij = read_json(od / "identity.json")
    out: dict = {}
    if ar:
        tm = ar.get("timing_s") or {}
        out["auto_reads"] = {"crops": ar.get("crops"), "windows_scored": ar.get("windows_scored"),
                             "n_reads": ar.get("n_reads"), "reads_per_team": ar.get("reads_per_team"),
                             "windows": (ar.get("settings") or {}).get("windows"),
                             "model_calls_s": tm.get("model_calls_s"), "total_s": tm.get("total"),
                             "peak_vram_gib": ar.get("peak_vram_gib")}
    if ij:
        slots = ij.get("slots") or {}
        out["slots"] = {s: {"team": v.get("team"), "named_by": v.get("named_by"),
                            "confident_reads": v.get("confident_reads")} for s, v in slots.items()}
        out["alliances"] = {al: {"needs_check": v.get("needs_check"), "reasons": v.get("reasons") or []}
                            for al, v in (ij.get("alliances") or {}).items()}
        out["needs_check"] = ij.get("needs_check")
    return out or None


def verdict(st: dict, until: str | None) -> tuple[str, list[str]]:
    s, info = st["stages"], st["info"]
    flags = []
    pre = (s.get("precheck") or {}).get("result") or {}
    if pre.get("layout") in ("layout_unsupported", "no_bar"):
        return pre["layout"], [pre.get("reason") or ""]
    ev = (info.get("overlay") or {}).get("events") or {}
    if info.get("overlay") and (ev.get("match_start") is None or ev.get("match_end") is None):
        return "no_bar", ["the score bar gave no match start/end"]
    names = stages_of(st)
    soft_failed = []   # matcher first: a failed matcher step sends the match to the reader; a flag, never failed:
    for name in names:
        r = s.get(name) or {}
        if r.get("status") == "failed" and name in MATCHER_STAGES:
            soft_failed.append(name)
            continue
        if r.get("status") == "failed":
            return f"failed:{name}", [r.get("error", "")[:200]]
        if r.get("status") == "needs_calibration":
            return "needs_calibration", [r.get("error", "")]
        if r.get("status") == "interrupted":
            return f"interrupted:{name}", ["the batch was stopped during this stage; re-run to resume"]
    cal = info.get("calibration") or {}
    rc = info.get("calibration_robot_check") or {}
    if robot_check_stops(rc):
        # the camera fit maps this match's robots where robots cannot be (field.check_robots_on_field): nothing after
        # detection runs and nothing is exported until the camera is fitted again or a person accepts it
        return "needs_calibration", [f"camera fit ({cal.get('root')}) refused by the robots check: "
                                     + "; ".join(rc.get("problems") or [])
                                     + ". Fit this camera position again (hand-picked landmarks), or after looking: "
                                       "approve-calibration <match> --accept-robot-check --by <who>"]
    for name in names:
        r = s.get(name) or {}
        if name == "export" and not r:
            continue   # export switched off
        if name in soft_failed:
            continue
        if r.get("status") not in DONE:
            # e.g. --until calibration: say whether the camera fit still needs a person's look
            return f"incomplete:{name}", ([f"calibration root {cal.get('root')} needs review (automatic fit)"]
                                          if cal.get("root_needs_review") else [])
    tr = info.get("tracking") or {}
    tc = (info.get("overlay") or {}).get("teams_check") or ""
    if "DISAGREES" in tc:
        flags.append("score-bar teams disagree with the schedule")
    for al, v in (info.get("fuel_vs_official") or {}).items():
        if v.get("gap") is not None and v.get("official") and abs(v["gap"]) > max(10, 0.1 * v["official"]):
            flags.append(f"{al} bar fuel {v['bar_final']} vs official {v['official']}")
    if tr.get("solver_status") and "Optimal" not in str(tr.get("solver_status")):
        flags.append(f"tracker solver: {tr['solver_status']}")
    if tr.get("min_detected_share") is not None and tr["min_detected_share"] < 0.6:
        flags.append(f"a robot detected in only {tr['min_detected_share']:.0%} of match frames")
    if (info.get("overlay") or {}).get("video_gaps"):
        flags.append("the video skips match time")
    for side, why in (cal.get("walls_to_look_at") or {}).items():
        flags.append(f"camera fit ({cal.get('root')}) not proven at the {side} alliance wall: {why}")
    if cal.get("layout_change"):
        flags.append(f"the broadcast changes during the match ({cal.get('root')}): {cal['layout_change']}; see docs/seasons.md, \"later\"")
    if cal.get("neighbours"):
        flags.append(f"camera fit ({cal.get('root')}) lies apart from its neighbours': {cal['neighbours']}")
    idn = info.get("identity") or {} if "identify" in s else {}
    id_reasons = [f"{al}: {r}" for al, a in (idn.get("alliances") or {}).items() for r in a.get("reasons") or []]
    if cal.get("root_needs_review"):
        return "needs_calibration_review", [f"new camera position calibrated automatically ({cal.get('root')}): look "
                                            f"at its calibration_overlay.png, then approve-calibration"] + flags + (
            ["identity needs a check too: " + "; ".join(id_reasons)] if idn.get("needs_check") else [])
    if idn.get("mode") == "matcher_first" and idn.get("slots"):
        return verdict_matcher_first(idn, soft_failed, id_reasons, flags)
    if idn.get("slots"):   # automatic identity (identify ran; identity.json from track)
        named = [v.get("named_by") for v in idn["slots"].values()]
        if info.get("bumper_reads") and named and all(n == "hand_read" for n in named):
            return "ok", flags
        if idn.get("needs_check"):
            return "needs_identity_check", id_reasons + flags
        return "ok_auto_identity", flags
    return ("ok" if info.get("bumper_reads") else "ok_no_identity"), flags


def verdict_matcher_first(idn: dict, soft_failed: list, id_reasons: list, flags: list) -> tuple[str, list[str]]:
    """Matcher first (INTEGRATION.md section 7): ok_matcher_identity when the rule did not call the reader, else the
    reader's verdict with why it was called."""
    rule = idn.get("rule") or {}
    if not rule.get("fire"):
        low = {}
        for sl, v in (rule.get("slots") or {}).items():
            if v.get("cover") is not None:
                al = "red" if sl[0] == "R" else "blue"
                if al not in low or v["cover"] < low[al][0]:
                    low[al] = (v["cover"], sl)
        return "ok_matcher_identity", [f"matcher: lowest cover {c:.2f} ({sl})" for al, (c, sl) in sorted(low.items(),
                                                                                                        reverse=True)] + flags
    why = []
    for r in rule.get("reasons") or []:
        if r in ("weak", "disagree", "unnamed"):
            why += [f"{r} {sl}" for sl, v in sorted((rule.get("slots") or {}).items()) if r in (v.get("why") or [])]
        elif r == "short":
            why += [f"short {al}" for al, v in sorted((rule.get("short") or {}).items())
                    if isinstance(v, dict) and v.get("short")] or ["short"]
        elif r == "failed":
            why += [f"{x} failed" for x in soft_failed] or ["failed"]
        else:
            why.append(r)
    if idn.get("matcher_mode") == "matcher_only":   # the rule fired but the reader is not allowed
        note = ["matcher only, the rule would call the reader: " + ", ".join(why)]
        return ("needs_identity_check" if idn.get("needs_check") else "ok_matcher_identity"), note + flags
    called = ["reader called: " + ", ".join(why)]
    if idn.get("needs_check"):
        return "needs_identity_check", id_reasons + called + flags
    return "ok_auto_identity", called + flags


def compact_row(st: dict) -> dict:
    info, s = st["info"], st["stages"]
    cal = info.get("calibration") or {}
    chk = cal.get("reuse_check") or cal.get("refused") or {}
    tr = info.get("tracking") or {}
    fv = info.get("fuel_vs_official") or {}
    det = info.get("detection") or {}
    row = {"match": st["match"], "verdict": st.get("verdict"), "flags": " | ".join(st.get("flags") or []),
           "calibration_source": cal.get("source"), "calibration_root": cal.get("root"),
           "worst_tag_px": chk.get("worst_tag_px"), "shift_px": chk.get("shift_px"),
           "detect_band": "-".join(map(str, (info.get("detect_band") or {}).get("rows") or [])),
           "detections_conf_ge_0.3": det.get("detections_conf_ge_0.3"),
           "solver": "optimal" if "Optimal" in str(tr.get("solver_status")) else tr.get("solver_status"),
           "min_detected_share": tr.get("min_detected_share"), "max_gap_s": tr.get("max_gap_s"),
           "launches": (info.get("shots") or {}).get("launches"),
           "red_bar_vs_official": f"{fv['red']['bar_final']}/{fv['red']['official']}" if fv.get("red") else None,
           "blue_bar_vs_official": f"{fv['blue']['bar_final']}/{fv['blue']['official']}" if fv.get("blue") else None}
    tot = 0.0
    for name in stages_of(st):
        sec = (s.get(name) or {}).get("seconds")
        row[f"s_{name}"] = sec
        tot += sec or 0
    row["s_total"] = round(tot, 1)
    row["updated_at"] = st.get("updated_at")
    if "identify" in s:   # columns only for matches that ran with automatic identity (write_event_files pads)
        idn = info.get("identity") or {}
        ar = idn.get("auto_reads") or {}
        sl = idn.get("slots") or {}
        nb = {"hand_read": "H", "auto_read": "A", "elimination": "E", "fill": "F", "override": "O", "unassigned": "-",
              "absent": "X", "matcher": "M"}   # X: did not play (no-show rule); M: matcher first's matcher reads
        row.update(identity_verdict=("needs_check" if idn.get("needs_check") else "ok") if sl else None,
                   auto_reads=ar.get("n_reads"),
                   min_slot_reads=min((v.get("confident_reads") or 0 for v in sl.values() if not v.get("absent")),
                                      default=None),
                   named_by="".join(nb.get(sl[k].get("named_by"), "?") for k in ("R1", "R2", "R3", "B1", "B2", "B3")
                                    if k in sl) or None,
                   identify_s=(s.get("identify") or {}).get("seconds"))
        if idn.get("mode") == "matcher_first":   # columns only for matcher-first matches
            rule = idn.get("rule") or {}
            only = idn.get("matcher_mode") == "matcher_only"
            row.update(identity_mode=idn.get("matcher_mode") or "matcher_first",
                       reader_called=(bool(rule.get("fire")) and not only) if rule else None,
                       reader_reasons=" ".join(rule.get("reasons") or []), seed_index=idn.get("seed_index"),
                       matcher_reads=idn.get("matcher_reads"),
                       library_hash=(idn.get("library") or {}).get("hash"),
                       library_own_photos=(idn.get("library") or {}).get("own_photos"))
    return row


def event_statuses(ek: str) -> list[dict]:
    out = []
    if OUT_DIR.exists():
        for d in OUT_DIR.iterdir():
            if d.is_dir() and d.name.startswith(ek + "_") and (d / "status.json").exists():
                st = read_json(d / "status.json")
                if st:
                    out.append(st)
    return sorted(out, key=lambda st: match_order_key(st["match"]))


def write_event_files(ek: str) -> None:
    sts = event_statuses(ek)
    ed = event_dir(ek)
    ed.mkdir(parents=True, exist_ok=True)
    tmp = ed / f".status.jsonl.tmp-{os.getpid()}"
    with open(tmp, "w") as fh:
        for st in sts:
            fh.write(json.dumps({"match": st["match"], "verdict": st.get("verdict"), "flags": st.get("flags"),
                                 "stages": {k: {kk: v.get(kk) for kk in ("status", "seconds", "error")}
                                            for k, v in st["stages"].items()},
                                 "info": st["info"], "updated_at": st.get("updated_at")}, default=_json_default) + "\n")
    tmp.replace(ed / "status.jsonl")
    rows = [compact_row(st) for st in sts]
    if rows:
        fields = list(rows[0])
        for r in rows[1:]:   # identity columns appear only when some match ran identify (others: empty cells)
            fields += [k for k in r if k not in fields]
        for k in [f"s_{x}" for x in MATCHER_STAGES + ("identify",)]:   # keep the stage-time columns in stage order
            if k in fields:
                fields.remove(k)
                fields.insert(fields.index("s_track"), k)
        tmp = ed / f".status.csv.tmp-{os.getpid()}"
        with open(tmp, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, restval="")
            w.writeheader()
            w.writerows(rows)
        tmp.replace(ed / "status.csv")
    cams: dict[str, dict] = {}
    for st in sts:
        cal = st["info"].get("calibration") or {}
        r = cal.get("root")
        if not r:
            continue
        c = cams.setdefault(r, {"root": r, "kind": None, "needs_review": False, "approved": False,
                                "approved_by": None, "matches": []})
        c["matches"].append(st["match"])
        meta = calibration_meta(r) or {}
        c["kind"] = "batch automatic fit" if meta.get("auto") else "own fit (existing landmarks)"
        c["needs_review"] = bool(meta.get("auto") and not meta.get("approved"))
        c["approved"] = bool(meta.get("approved"))
        c["approved_by"] = meta.get("approved_by")
    write_json_atomic(ed / "cameras.json", {"event_key": ek, "updated_at": now(), "camera_positions": list(cams.values()),
                                            "note": "matches sharing a calibration root share a camera position "
                                                    "(reuse check passed against that root)"})


# ============================================================================ commands
def print_status(ek: str, long: bool = False) -> int:
    sts = event_statuses(ek)
    if not sts:
        print(f"{ek}: no status.json under {OUT_DIR}/{ek}_*")
        return 1
    cols = [("match", 16), ("verdict", 26), ("calib", 16), ("tag/shift px", 12), ("band", 8), ("min det", 7),
            ("gap s", 6), ("launch", 6), ("red bar/off", 11), ("blue bar/off", 12), ("pre s", 6), ("det s", 6),
            ("post s", 7)]
    print("  ".join(n.ljust(w) for n, w in cols))
    counts: dict[str, int] = {}
    for st in sts:
        r = compact_row(st)
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        cs = r["calibration_root"] or "-"
        if r["calibration_source"] == "reused":
            cs = "<" + cs.split("_", 1)[-1]
        elif r["calibration_source"]:
            cs = "own:" + cs.split("_", 1)[-1] + ("!" if (st["info"].get("calibration") or {}).get("root_needs_review") else "")
        pre = sum((r.get(f"s_{x}") or 0) for x in PRE_STAGES)
        post = sum((r.get(f"s_{x}") or 0) for x in POST_STAGES)
        vals = [r["match"], r["verdict"], cs,
                f"{r['worst_tag_px'] if r['worst_tag_px'] is not None else '-'}/{r['shift_px'] if r['shift_px'] is not None else '-'}",
                r["detect_band"] or "-", "-" if r["min_detected_share"] is None else f"{r['min_detected_share']:.2f}",
                r["max_gap_s"] if r["max_gap_s"] is not None else "-", r["launches"] if r["launches"] is not None else "-",
                r["red_bar_vs_official"] or "-", r["blue_bar_vs_official"] or "-", f"{pre:.0f}",
                f"{r.get('s_detect') or 0:.0f}", f"{post:.0f}"]
        print("  ".join(str(v)[:w].ljust(w) for v, (_, w) in zip(vals, cols)))
        if long and r["flags"]:
            print("      " + r["flags"])
    print("verdicts: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    mfl = reader_calls(sts)
    if mfl:
        print(mfl)
    cams = read_json(event_dir(ek) / "cameras.json", {}) or {}
    for c in cams.get("camera_positions", []):
        print(f"camera position {c['root']} ({c['kind']}{', NEEDS REVIEW' if c['needs_review'] else ''}): "
              f"{len(c['matches'])} matches")
    print(f"files: {event_dir(ek)}/status.csv, status.jsonl, cameras.json; per match {OUT_DIR}/<match>/status.json")
    return 0


def reader_calls(sts: list[dict]) -> str | None:
    """Matcher first: "reader called on K of N (after the first ten: k of n)" over the event's matcher-first matches
    whose rule was made (the number to watch, INTEGRATION.md section 7)."""
    rows = []
    for st in sts:
        idn = (st.get("info") or {}).get("identity") or {}
        rule = idn.get("rule")
        if idn.get("mode") == "matcher_first" and rule:
            rows.append((bool(rule.get("fire")), "seed" in (rule.get("reasons") or [])))
    if not rows:
        return None
    k = sum(f for f, _ in rows)
    after = [f for f, seed in rows if not seed]
    return (f"matcher first: reader called on {k} of {len(rows)} matches (after the seed matches: {sum(after)} of "
            f"{len(after)})")


def accept_robot_check(matches: list[str], by: str = "person") -> int:
    """Record that someone looked at a camera fit the robots check refused and accepts it for these matches
    (calibration_robot_check.json accepted_by; kept while the match's camera stays the same). The verdict is
    recomputed; re-run the batch to carry the match on from tracking."""
    rc = 0
    for m in matches:
        p = OUT_DIR / m / ROBOT_CHECK_FILE
        rec = read_json(p)
        if not rec:
            print(f"{m}: no {ROBOT_CHECK_FILE} (the robots check has not run for this match)")
            rc = 1
            continue
        rec.update(accepted_by=by, accepted_at=now())
        write_json_atomic(p, rec)
        print(f"{m}: robots check of the camera fit accepted by {by}")
        with status_lock(m):
            st = load_status(m)
            collect_info(m, st)
            st["verdict"], st["flags"] = verdict(st, None)
            save_status(st)
        write_event_files(event_of(m))
    return rc


def note_neighbours(ek: str, log=print) -> dict[str, dict]:
    """Every automatic fit of the event nobody has approved yet, beside the fits of the matches before and after it (fit_neighbours): one that lies
    alone gets the reason into its calibration_batch.json ("neighbours") and waits for a look. An approved fit is never touched."""
    waiting = {}
    for p in sorted(OUT_DIR.glob(f"{ek}_*/calibration_batch.json")):
        cb = read_json(p) or {}
        if cb.get("needs_review") and not cb.get("approved"):
            waiting[p.parent.name] = cb
    if not waiting:
        return {}
    from . import fit_neighbours as FN

    alone = {m: r for m, r in FN.of_event(ek, OUT_DIR).items() if m in waiting}
    for m, cb in waiting.items():
        if m in alone:
            cb["neighbours"] = {**alone[m], "reason": FN.reason(alone[m]), "limit_px": FN.LIMIT_PX}
            log(f"{m}: NEEDS A LOOK: {cb['neighbours']['reason']}")
        elif "neighbours" not in cb:
            continue
        else:
            del cb["neighbours"]
        write_json_atomic(OUT_DIR / m / "calibration_batch.json", cb)
    return alone


def approve_calibration(matches: list[str], by: str = "person", alone_too: bool = False) -> int:
    """Mark batch automatic fits as looked at. A fit that lies apart from the fits of the matches before and after it (fit_neighbours) is left
    out and named: a list of matches approved by their own errors must not carry it through. alone_too (--accept-alone): it was looked at by itself. `by` (--by) says who checked them (calibration_batch.json
    approved_by; carried into cameras.json and status.json info.calibration.root_approved_by), e.g. "Claude (main
    session, delegated by the owner)" when an agent did the review, so a report can tell an owner's check from an
    agent's."""
    rc = 0
    alone = {m: r for ek in sorted({event_of(m) for m in matches}) for m, r in note_neighbours(ek, lambda _: None).items()}
    for m in matches:
        p = OUT_DIR / m / "calibration_batch.json"
        cb = read_json(p)
        if not cb:
            print(f"{m}: no calibration_batch.json (not a batch automatic calibration)")
            rc = 1
            continue
        if m in alone and not alone_too:
            print(f"{m}: NOT approved: {cb['neighbours']['reason']}. Look at its calibration_overlay.png beside a neighbour's; when it is right: "
                  f"approve-calibration {m} --accept-alone --by <who>")
            rc = 1
            continue
        if m in alone:
            cb["neighbours"].update(accepted_by=by, accepted_at=now())
        cb.pop("approved_by_rule", None)      # somebody has looked now; what the rule found stays under "fit_rule"
        cb.update(approved=True, needs_review=False, approved_at=now(), approved_by=by)
        write_json_atomic(p, cb)
        print(f"{m}: calibration approved by {by}; matches reusing it are no longer needs_calibration_review")
        for x in [st["match"] for st in event_statuses(event_of(m)) if (st["info"].get("calibration") or {}).get("root") == m]:
            with status_lock(x):
                st = load_status(x)
                collect_info(x, st)
                st["verdict"], st["flags"] = verdict(st, None)
                save_status(st)
        write_event_files(event_of(m))
    return rc


def run_fit_rule(ek: str, matches: list[str] | None = None, refit: bool = True, dry_run: bool = False) -> int:
    """`batch fit-rule`: fit_rule.apply over the event's existing fits, then the verdicts of every match whose
    calibration root was judged are recomputed."""
    from . import fit_rule

    out = fit_rule.apply(ek, matches, refit=refit, dry_run=dry_run)
    if dry_run:
        return 0
    for m in [st["match"] for st in event_statuses(ek)]:
        c = read_json(OUT_DIR / m / "calibration.json") or {}
        root = c.get("reused_from") or m
        rec = out.get(root)
        if not rec:
            continue
        with status_lock(m):
            st = load_status(m)
            cal = st["stages"].get("calibration") or {}
            cal["fit_rule"] = {k: rec.get(k) for k in ("decision", "reasons", "group", "from_consensus_m") if k in rec}
            cal["fit_rule"]["root"] = root
            if rec.get("decision") == "accept_refit" and root == m and cal.get("status") != "ok":
                cal.update(status="ok", at=now(), error=None)   # a refused free fit, fitted again at the consensus
            st["stages"]["calibration"] = cal
            collect_info(m, st)
            st["verdict"], st["flags"] = verdict(st, None)
            save_status(st)
    write_event_files(ek)
    n = {}
    for r in out.values():
        n[r["decision"]] = n.get(r["decision"], 0) + 1
    print(f"{ek}: " + ", ".join(f"{k} {v}" for k, v in sorted(n.items())))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="frc_vision_scout.batch", description=__doc__.split("\n")[0],
                                 epilog=__doc__.split("\n", 2)[2], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("event_key", nargs="?", help="TBA event key, e.g. 2026onham")
        p.add_argument("--matches", nargs="+", default=None, metavar="MATCH", help="these TBA match keys only")
        p.add_argument("--quals-only", action="store_true", help="qualification matches only")
        p.add_argument("--nas", default=None, help="NAS video tree (default FRC_NAS_DIR, else the first existing of "
                       + ", ".join(map(str, NAS_CANDIDATES)) + ")")

    p = sub.add_parser("prepare", help="write match.json (fill missing keys only) for every NAS video of the event")
    common(p)
    p = sub.add_parser("run", help="run the pipeline over the event's matches (resumable)")
    common(p)
    p.add_argument("--workers", type=int, default=3, help="CPU worker processes (default 3; 1 on a laptop)")
    p.add_argument("--threads-per-worker", type=int, default=None, help="OMP/BLAS/OpenCV threads per CPU worker")
    p.add_argument("--until", choices=STAGES_MF, default=None, help="stop after this stage")
    p.add_argument("--force", action="store_true", help="re-run every stage (own-fit calibrations are kept; "
                   "reused/automatic ones too unless --redo-calibration)")
    p.add_argument("--from", dest="from_stage", choices=STAGES_MF, default=None, help="re-run from this stage on")
    p.add_argument("--identity", action="store_true",
                   help="OPT-IN automatic team identification (same as FRC_IDENTITY_AUTO=1): an identify stage on the "
                        "GPU after detect (identity.py; needs `transformers` and the model in the HF cache; "
                        "reader defaults identity.PIPELINE_DEFAULTS), track uses its reads, verdict ok_auto_identity / "
                        "needs_identity_check from identity.json")
    p.add_argument("--identity-mode", choices=["reader", "matcher_first", "matcher_only", "combined"], default=None,
                   help="with --identity: combined (the default; FRC_IDENTITY_MODE) = reader and matcher on every "
                        "match, named by identity_combine.py's rule (experiment 71); a matcher whose files are missing stops "
                        "the run (FRC_MATCHER_OPTIONAL=1: the reader alone then, reason recorded); reader = the bumper-number reader alone, as before; "
                        "matcher_first = name robots with the same-robot matcher against the event's photo library "
                        "and call the reader only when a fixed rule says so (identity_match.py); matcher_only")
    p.add_argument("--seed-matches", type=int, default=None,
                   help="matcher first: the reader always runs on the event's first N qualification matches "
                        "(FRC_MATCHER_SEED, default 10)")
    p.add_argument("--redo-calibration", action="store_true", help="re-decide reused / automatic calibrations")
    p.add_argument("--allow-camera-move", action="store_true",
                   help="a new automatic fit may put the camera somewhere else than the event's other fits (default: "
                        "such a fit is refused, verdict needs_calibration)")
    p.add_argument("--no-auto-calibration", action="store_true", help="when no calibration can be reused, stop the "
                   "match (verdict needs_calibration) instead of calibrating automatically")
    p.add_argument("--max-auto-calibrations", type=int, default=6, help="per event and run (default 6)")
    p.add_argument("--fit-rule", choices=["cmp_consensus_v1"], default=None,
                   help="OPT-IN (same as FRC_FIT_RULE): judge composite-layout (2026 Championship) automatic fits with "
                        "this acceptance rule once the event's calibrations are decided (fit_rule.py); other layouts "
                        "are never affected")
    p.add_argument("--max-reuse-candidates", type=int, default=4, help="calibrated matches tried, nearest first")
    p.add_argument("--trim", choices=["off", "light", "max"], default="light", help="see trim_match (default light)")
    p.add_argument("--no-export", action="store_true", help="no dashboard export")
    g = p.add_argument_group("detection (one process; see detect.py)")
    g.add_argument("--detect-device", default="auto", help="auto (default: CUDA/ROCm GPU, else MPS, else CPU), "
                   "0, cuda:0, mps, cpu")
    g.add_argument("--detect-fast", choices=["on", "off"], default=None, help="CUDA/ROCm fast path (default on)")
    g.add_argument("--detect-cudnn", choices=["on", "off"], default=None, help="cuDNN / MIOpen (default on)")
    g.add_argument("--detect-half", choices=["on", "off"], default=None, help="FP16 (default on with the fast path)")
    g.add_argument("--detect-batch", type=int, default=None, help="default 16 fast path, 8 otherwise")
    g.add_argument("--detect-prefetch", choices=["on", "off"], default=None)
    g.add_argument("--detect-band", choices=["calibration", "default"], default="calibration",
                   help="band for matches without match.json detect_band (default: from the calibration)")
    g.add_argument("--detect-restarts", type=int, default=0, help="restart the detection process this many times "
                   "after it dies (default 0: the remaining matches fail detect; re-run to retry)")
    g.add_argument("--detect-threads", type=int, default=None,
                   help="CPU threads for the detection process (torch / BLAS; mainly for --detect-device cpu)")
    g.add_argument("--detect-stop", type=int, default=None, help="debug: detect frames < N only")
    p.add_argument("--pre-first", action="store_true",
                   help="CPU workers do every match's precheck/overlay/calibration before any tracking or shots, so "
                        "detection (which needs them) finishes early and frees the GPU sooner")
    p.add_argument("--dry-run", action="store_true", help="print what would run, run nothing")
    p = sub.add_parser("status", help="table of verdicts and timings")
    p.add_argument("event_key")
    p.add_argument("--long", action="store_true", help="also print flags")
    p = sub.add_parser("fit-rule", help="judge an event's composite-layout automatic fits with an acceptance rule "
                       "(fit_rule.py): accept, re-fit at the consensus camera position, or leave for review")
    p.add_argument("event_key")
    p.add_argument("--rule", choices=["cmp_consensus_v1"], default="cmp_consensus_v1")
    p.add_argument("--matches", nargs="+", default=None, help="only the fits these matches use (default: every "
                   "unapproved own fit of the event)")
    p.add_argument("--no-refit", action="store_true", help="never re-fit; a fit that would need it is left for review")
    p.add_argument("--dry-run", action="store_true", help="print the decisions, change nothing")
    p = sub.add_parser("approve-calibration", help="mark a batch automatic calibration as looked at")
    p.add_argument("matches", nargs="+")
    p.add_argument("--by", default="person", help='who looked at the fit (stored as approved_by; default "person"), '
                   'e.g. --by "Claude (main session, delegated by the owner)"')
    p.add_argument("--accept-robot-check", action="store_true",
                   help="instead: accept, for these matches, a camera fit that the robots check refused (verdict "
                        "needs_calibration after detection); then re-run the batch")
    p.add_argument("--accept-alone", action="store_true",
                   help="also approve a fit that lies apart from the fits of the matches before and after it (fit_neighbours.py), after a look at "
                        "it: the camera was turned for this match only")
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if a.cmd == "status":
        return print_status(a.event_key, a.long)
    if a.cmd == "fit-rule":
        return run_fit_rule(a.event_key, a.matches, refit=not a.no_refit, dry_run=a.dry_run)
    if a.cmd == "run" and getattr(a, "fit_rule", None):
        os.environ["FRC_FIT_RULE"] = a.fit_rule
    if a.cmd == "approve-calibration":
        if a.accept_robot_check:
            return accept_robot_check(a.matches, a.by)
        return approve_calibration(a.matches, a.by, a.accept_alone)
    if not a.event_key and not a.matches:
        print("give an event key or --matches")
        return 2
    root = nas_root(a.nas)
    if root is not None:
        os.environ["FRC_NAS_DIR"] = str(root)
    if getattr(a, "identity", False):   # inherited by the GPU process (identify) and the CPU workers (track)
        os.environ["FRC_IDENTITY_AUTO"] = "1"
    if getattr(a, "identity_mode", None):
        os.environ["FRC_IDENTITY_MODE"] = a.identity_mode
    if getattr(a, "seed_matches", None) is not None:
        os.environ["FRC_MATCHER_SEED"] = str(a.seed_matches)
    if a.cmd == "run" and matcher_first_enabled():
        from .identity_combine import FALLBACK_ENV
        from .identity_match import check_setup, combined_mode

        if combined_mode():
            why = combined_setup_problem()
            if why and matcher_optional():
                os.environ[FALLBACK_ENV] = why   # inherited by the workers: the final track's reason (fallback "setup")
                print(f"combined naming: the matcher cannot run ({why}); every match is named by the bumper reader "
                      f"alone and the reason recorded per match", flush=True)
            elif why and names_robots(getattr(a, "from_stage", None), getattr(a, "until", None)):
                print(f"combined naming: the matcher cannot run ({why}). Nothing was started: without it robots would be named by the bumper reader "
                      f"alone, and names from the matcher that are already there would be lost. Put the files in place, or say what you want: "
                      f"{OPTIONAL_ENV}=1 goes on without it, --identity-mode reader names by the bumper reader.", flush=True)
                return 2
        else:
            try:
                check_setup()   # model, gate, base library and the DINOv2 cache: fail before any work starts
            except RuntimeError as e:
                print(f"matcher first: {e}")
                return 2
    if a.cmd == "run" and identity_enabled():
        # reader defaults where not set (identity.PIPELINE_DEFAULTS: windows few4, FAST 1, threads 4, merged adapter,
        # main view every 20th frame, tied end-view crops only; experiment 23, 2026-12-13; END_PRETRACK auto,
        # experiment 24, 2026-12-13)
        from .identity import apply_pipeline_defaults

        apply_pipeline_defaults()
        os.environ.setdefault("HF_HUB_OFFLINE", "1")             # model from the local cache only, no downloads
    if a.cmd == "prepare":
        if root is None or not (root / "manifest_all.csv").exists():
            print(f"no NAS manifest (manifest_all.csv) under {root}; use --nas")
            return 2
        evs = [a.event_key] if a.event_key else sorted({event_of(m) for m in a.matches})
        for ek in [e for e in evs if cfg.event_excluded(e)]:
            print(f"{ek}: skipped, offseason event (config.OFFSEASON_EVENTS names the ones that are used)")
        for ek in [e for e in evs if not cfg.event_excluded(e)]:
            prepare(ek, root, a.quals_only, a.matches)
        return 0
    # run
    if a.matches:
        matches = list(a.matches)
        if a.event_key:
            matches = [m for m in matches if event_of(m) == a.event_key]
    else:
        if root is None:
            print("no NAS video tree found; use --nas")
            return 2
        matches = [r["match_key"] for r in event_rows(root, a.event_key, a.quals_only)]
    off = [m for m in matches if cfg.match_excluded(m)]   # offseason events (config.event_excluded)
    if off:
        print(f"skipped {len(off)} matches of offseason events (config.OFFSEASON_EVENTS names the ones that are used)")
        matches = [m for m in matches if m not in off]
    missing = [m for m in matches if not (OUT_DIR / m / "match.json").exists()]
    if missing and root is not None and (root / "manifest_all.csv").exists():
        print(f"{len(missing)} matches have no match.json yet: preparing them")
        for ek in sorted({event_of(m) for m in missing}):
            prepare(ek, root, False, missing)
    if a.dry_run:
        r = Runner(matches, a)
        for m in r.matches:
            planned: list[str] = []   # as the run decides: a stage whose dependency will run re-runs too
            for s in r.stages:
                if r.needs(m, s, planned=planned):
                    planned.append(s)
            print(m, "would run:", planned, "| status:",
                  {k: v.get("status") for k, v in r.st[m]["stages"].items()})
        return 0
    return Runner(matches, a).run()


if __name__ == "__main__":
    sys.exit(main())
