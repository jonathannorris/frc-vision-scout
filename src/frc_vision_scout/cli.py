"""frc-vision-scout: command-line entry point for the match-video pipeline.

    uv run frc-vision-scout run qm31                  # overlay -> detect -> track -> shots -> fuel -> render, skipping done stages
    uv run frc-vision-scout run qm31 --force          # re-run every stage (detect runs the neural network!)
    uv run frc-vision-scout overlay qm31 [--force]    # one stage
    uv run frc-vision-scout detect qm31 [--force] [--method yolo|classical]
    uv run frc-vision-scout track qm31 [--force]
    uv run frc-vision-scout shots qm31 [--force]      # shot detection (~150 s, streams the video once)
    uv run frc-vision-scout fuel qm31 [--force]       # per-robot fuel estimates from shots + score bar (~3 s)
    uv run frc-vision-scout render qm31 [--force] [--no-video] [--preview N] [--start F] [--end F] [--tracks CSV]
    uv run frc-vision-scout batch {prepare,run,status,...} ...   # many matches unattended (batch.py; README "Running a whole event")
    uv run frc-vision-scout identify qm31 [--force]  # OPT-IN automatic team reads -> auto_reads.json (identity.py; needs
                                                     # the optional `transformers`, a GPU in practice)
    FRC_IDENTITY_AUTO=1 uv run frc-vision-scout run qm31   # (or run/track --auto-identity) identify runs before track and
                                                     # track uses the automatic reads; unset = everything as before

Each stage calls its module's own entry function and writes into data/out/<match_id>/. A stage is
skipped when all of its outputs exist, unless --force is given. In `run`, once a stage has been
executed every later stage is executed too (its outputs would otherwise be stale).

Calibration is a per-camera-position step. Fitting it is NOT part of `run`:
    uv run python -m frc_vision_scout.field --match <id>    (needs data/out/<id>/landmarks.json)
For another match with the same fixed camera, data/out/<id>/match.json {"calibration_from": "<match>"} makes
`run` (and track/shots) reuse that calibration after checking it on this video (hub AprilTags, image shift);
or explicitly: uv run python -m frc_vision_scout.field --match <id> --reuse-from <match>.
`run` and `track` stop with a message when there is no calibration.
`render` with --preview, --start, --end or --tracks always runs (no skip check).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .config import DEFAULT_MATCH_ID, OUT_DIR, WORK_DIR, video_path
from .seasons import game

STAGES = ["overlay", "detect", "track", *("render" if s == "figures" else s for s in game.STAGES if s != "export")]


def _od(match_id: str) -> Path:
    return OUT_DIR / match_id


def stage_outputs(stage: str, match_id: str, video: bool = True) -> list[Path]:
    od = _od(match_id)
    if stage == "overlay":
        return [od / "overlay.csv", od / "overlay_summary.json"]
    if stage == "detect":
        return [od / "detections.csv"]
    if stage == "track":
        return [od / n for n in ("tracks.csv", "identities.json", "robot_summary.csv", "track_report.json")]
    if stage == "identify":
        from .identity import OUTPUTS

        return [od / n for n in OUTPUTS]
    if stage == "shots":
        return [od / n for n in ("launches.csv", "shooting.csv", "shots_summary.csv", "shots_report.json")]
    if stage == "fuel":
        from .seasons.y2026.fuel import OUTPUTS

        return [od / n for n in OUTPUTS]
    if stage == "render":
        return [od / n for n in ("paths.png", "heatmaps.png", "zones.png")] + ([od / "review.mp4"] if video else [])
    raise ValueError(stage)


def stage_inputs(stage: str, match_id: str) -> list[tuple[Path, str]]:
    """(path, how to make it) the stage needs before it can run."""
    od = _od(match_id)
    vid = (video_path(match_id), f"put the match video at {video_path(match_id)}")
    cal = (od / "calibration.json", f"calibrate this camera position first: uv run python -m frc_vision_scout.field "
                                    f"--match {match_id} (needs {od / 'landmarks.json'}; see README)")
    if stage == "overlay":
        return [vid]
    if stage == "detect":
        from .detect import DEFAULT_WEIGHTS

        return [vid, (DEFAULT_WEIGHTS, "train the detector first (see detect_train.py and README)")]
    if stage == "track":
        return [vid, cal, (od / "overlay_summary.json", f"frc-vision-scout overlay {match_id}"),
                (od / "detections.csv", f"frc-vision-scout detect {match_id}")]
    if stage == "shots":
        return [vid, cal, (od / "overlay_summary.json", f"frc-vision-scout overlay {match_id}"),
                (od / "tracks.csv", f"frc-vision-scout track {match_id}")]
    if stage == "fuel":
        return [(od / "overlay.csv", f"frc-vision-scout overlay {match_id}"),
                (od / "overlay_summary.json", f"frc-vision-scout overlay {match_id}"),
                (od / "tracks.csv", f"frc-vision-scout track {match_id}"),
                (od / "robot_summary.csv", f"frc-vision-scout track {match_id}"),
                (od / "launches.csv", f"frc-vision-scout shots {match_id}"),
                (od / "shooting.csv", f"frc-vision-scout shots {match_id}")]
    if stage == "render":
        return [vid, (od / "overlay.csv", f"frc-vision-scout overlay {match_id}"),
                (od / "overlay_summary.json", f"frc-vision-scout overlay {match_id}")]
    if stage == "identify":
        return [vid, (od / "overlay_summary.json", f"frc-vision-scout overlay {match_id}"),
                (od / "detections.csv", f"frc-vision-scout detect {match_id}")]
    raise ValueError(stage)


def check_inputs(stage: str, match_id: str, tracks: Path | None = None, video: bool = True) -> None:
    """Stops with what is missing. video=False: render writes its pictures only, which need no video."""
    if stage in ("track", "shots") and video_path(match_id).exists():
        from .field import ensure_calibration

        ensure_calibration(match_id)
    need = list(stage_inputs(stage, match_id))
    if stage in ("track", "shots") and not video_path(match_id).exists():      # the kept results stand in for a video that is gone
        from .seasons.y2026.shots_detect import KEPT_FILE

        kept = WORK_DIR / match_id / {"track": "track/appearance.npz", "shots": f"shots/{KEPT_FILE}"}[stage]
        if kept.exists():
            need = [x for x in need if x[0] != video_path(match_id)]
    if stage == "render":
        if not video:
            need = [x for x in need if x[0] != video_path(match_id)]
        need.append((Path(tracks) if tracks else _od(match_id) / "tracks.csv", f"frc-vision-scout track {match_id}"))
    missing = [(p, how) for p, how in need if not Path(p).exists()]
    if missing:
        lines = "\n".join(f"  missing {p}\n    -> {how}" for p, how in missing)
        sys.exit(f"frc-vision-scout {stage} {match_id}: cannot run.\n{lines}")
    if stage in ("track", "shots", "fuel", "identify"):
        from .overlay import MissingMatchEvents, require_events

        try:
            require_events(match_id)
        except MissingMatchEvents as e:
            sys.exit(f"frc-vision-scout {stage} {match_id}: cannot run.\n  {e}")


def run_stage(stage: str, match_id: str, force: bool = False, **kw) -> bool:
    """Run one stage unless its outputs exist (and not force). Returns True if it was executed."""
    video = not kw.get("no_video", False) and kw.get("preview") is None
    outs = stage_outputs(stage, match_id, video=video)
    explicit = any(kw.get(k) is not None for k in ("preview", "start", "end", "tracks"))
    there = all(p.exists() for p in outs)
    if stage == "identify" and there:
        from .identity import read_whole

        there = read_whole(match_id)
    if not force and not explicit and there:
        print(f"[{stage}] skipped: outputs exist ({', '.join(p.name for p in outs)}); use --force to re-run",
              flush=True)
        return False
    check_inputs(stage, match_id, kw.get("tracks"), video=not kw.get("no_video", False))
    print(f"[{stage}] running for {match_id} ...", flush=True)
    t0 = time.time()
    if stage == "overlay":
        from . import overlay

        overlay.run(match_id)
    elif stage == "detect":
        from . import detect

        detect.run(match_id, method=kw.get("method") or "yolo")
    elif stage == "track":
        from . import identity_weak, track

        identity_weak.before_track(match_id)
        track.run(match_id)
    elif stage == "identify":
        from . import identity

        identity.run(match_id, force=True)
        (_od(match_id) / "track_report.json").unlink(missing_ok=True)      # tracks from before these reads, perhaps those of the tracker pass inside the reading: `track` makes its own
    elif stage == "shots":
        from .seasons.y2026 import shots

        shots.run(match_id)
    elif stage == "fuel":
        from .seasons.y2026 import fuel, fuel_views

        if fuel_views.enabled() and not fuel_views.counts_current(match_id):   # the batch always counts anew
            fuel_views.count_launches(match_id)
        fuel.run(match_id)
    elif stage == "render":
        from . import render

        render.run(match_id, tracks=kw.get("tracks"), start=kw.get("start"), end=kw.get("end"),
                   video=video, preview=kw.get("preview"))
    print(f"[{stage}] done in {time.time() - t0:.0f}s", flush=True)
    return True


def cmd_run(a) -> None:
    od = _od(a.match_id)
    if video_path(a.match_id).exists():
        from .field import ensure_calibration

        ensure_calibration(a.match_id)  # reuse + check calibration_from of match.json when calibration.json is missing
    if not (od / "calibration.json").exists():
        sys.exit(f"frc-vision-scout run {a.match_id}: {od / 'calibration.json'} is missing.\n"
                 f"Same fixed camera as a calibrated match: put \"calibration_from\": \"<match>\" in "
                 f"{od / 'match.json'} (checked automatically).\nNew camera position: pick landmarks and run\n"
                 f"  uv run python -m frc_vision_scout.field --match {a.match_id}\n(see README).")
    if not video_path(a.match_id).exists():
        sys.exit(f"frc-vision-scout run {a.match_id}: video {video_path(a.match_id)} not found.")
    t0, ran = time.time(), False
    from .identity import enabled

    stages = STAGES if not enabled() else STAGES[:2] + ["identify"] + STAGES[2:]   # opt-in (FRC_IDENTITY_AUTO)
    for st in stages:
        ran = run_stage(st, a.match_id, force=a.force or ran, no_video=a.no_video) or ran
    print(f"run {a.match_id}: finished in {time.time() - t0:.0f}s; outputs in {od}", flush=True)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="frc-vision-scout", description=__doc__.split("\n")[0],
                                 epilog=__doc__.split("\n", 2)[2], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True,
                            metavar="{run,overlay,detect,identify,track,shots,fuel,render,batch}")

    def add(name, help_):
        p = sub.add_parser(name, help=help_, description=help_)
        p.add_argument("match_id", nargs="?", default=DEFAULT_MATCH_ID, help=f"match id (default {DEFAULT_MATCH_ID}); "
                       "the video is data/videos/<match_id>.webm or .mp4")
        p.add_argument("--force", action="store_true", help="re-run even if the outputs exist")
        return p

    p = add("run", "run overlay, detect, track, shots, fuel and render in order, skipping stages whose outputs exist")
    p.add_argument("--no-video", action="store_true", help="render the figures but not review.mp4")
    p.add_argument("--auto-identity", action="store_true", help="opt-in automatic team identification (same as "
                   "FRC_IDENTITY_AUTO=1): runs identify before track and track uses its reads")
    add("overlay", "read the broadcast score bar -> overlay.csv, overlay_summary.json (~20 s)")
    p = add("detect", "detect robots in every frame -> detections.csv (neural network over the whole video)")
    p.add_argument("--method", choices=["yolo", "classical"], default="yolo")
    p = add("track", "detections -> six robot tracks in field metres -> tracks.csv and reports (~20 s)")
    p.add_argument("--auto-identity", action="store_true", help="also use automatic team reads (auto_reads.json; "
                   "same as FRC_IDENTITY_AUTO=1)")
    add("identify", "OPT-IN automatic team reads from bumper numbers -> auto_reads.json, auto_read_scores.csv "
                    "(pretrained text recogniser; needs `transformers`; ~1-3 min per match on a GPU)")
    add("shots", "detect ball flights and attribute them to robots -> launches.csv, shooting.csv (~150 s)")
    add("fuel", "split each alliance's counted fuel among its robots -> robot_fuel.csv, scouting_summary (~3 s; "
                "1 to 2.5 min more when the scoring attempts are not counted yet)")
    p = add("render", "review.mp4 (with shooting markers and running fuel estimates when available), paths.png, "
                      "heatmaps.png, zones.png")
    p.add_argument("--tracks", type=Path, default=None, help="tracks CSV (default data/out/<match>/tracks.csv)")
    p.add_argument("--start", type=int, default=None, help="first video frame (default: match start - 2 s)")
    p.add_argument("--end", type=int, default=None, help="last video frame, inclusive (default: last tracked frame)")
    p.add_argument("--no-video", action="store_true", help="write only the figures")
    p.add_argument("--preview", type=float, default=None, metavar="N",
                   help="render N seconds of video to review_preview.mp4 only (always runs)")
    sub.add_parser("batch", help="run whole events unattended (prepare / run / status ...); "
                                 "see: frc-vision-scout batch --help", add_help=False)
    return ap


def _identity_on() -> bool:
    from .identity import enabled

    return enabled()


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "batch":   # many matches unattended: see batch.py (its own options)
        from .batch import main as batch_main

        sys.exit(batch_main(argv[1:]))
    a = build_parser().parse_args(argv)
    if getattr(a, "auto_identity", False):
        import os

        os.environ["FRC_IDENTITY_AUTO"] = "1"   # read by track.run and cmd_run (identity.enabled)
    if a.cmd == "identify" or (a.cmd in ("run", "track") and _identity_on()):
        from .identity import apply_pipeline_defaults

        apply_pipeline_defaults()   # reader defaults where not set (identity.PIPELINE_DEFAULTS), as in the batch
    if a.cmd == "run":
        cmd_run(a)
        return
    kw = {k: getattr(a, k) for k in ("method", "tracks", "start", "end", "no_video", "preview") if hasattr(a, k)}
    run_stage(a.cmd, a.match_id, force=a.force, **kw)


if __name__ == "__main__":
    main()
