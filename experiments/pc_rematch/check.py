"""check.py [root]: on the PC. Is everything there and right for the run in <root> (default ~/frc-rematch)? One line per point; exit code = points that failed."""
import hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

H = Path.home(); R = H / "frc-rematch"; r = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else R; bad = 0


def say(ok, name, text="") -> None:
    global bad
    bad += not ok; print(("ok    " if ok else "WRONG ") + name + (f": {text}" if text else ""), flush=True)


def hashes(listing: Path, base: Path):
    ls = [ln.split(maxsplit=1) for ln in listing.read_text().splitlines()] if listing.exists() else []
    w = [f for h, f in ls if not (base / f.strip()).exists() or hashlib.sha256((base / f.strip()).read_bytes()).hexdigest() != h]
    return bool(ls) and not w, f"{len(ls)} files" + (f", not right: {w[:4]}" if w else "")


q = json.loads((r / "queue.json").read_text()); env = q["env"]; ev = q["events"]; ms = [m for e in ev for m in e["matches"]]
say(*[hashes(R / "code/CODE.sha256", R / "code")[0], "code", f"{(R / 'code/COMMIT').read_text().strip()[:7]}, " + hashes(R / "code/CODE.sha256", R / "code")[1]])
ok, t = hashes(R / "MODELS.sha256", R); say(ok, "models", t)
f = json.loads((R / "data/work/models/headings/team_fronts.json").read_text()); say(f.get("weights") == "headings_r102.pt", "headings", f"fronts {f.get('version')} made for {f.get('weights')}")
ok, t = hashes(R / "SEEDS.sha256", R); say(ok, "starting files", t)
import csv  # noqa: E402
for b in sorted({e.get("env", {}).get("FRC_MATCHER_BASE_LIBRARY") or env["FRC_MATCHER_BASE_LIBRARY"] for e in ev}):      # photos of earlier events: none, or this run's own
    b = Path(b); wait = {e.get("hold") for e in ev if e.get("env", {}).get("FRC_MATCHER_BASE_LIBRARY") == str(b)}
    if not b.exists() and wait == {"GO_after_" + b.name.removeprefix("base_run_")}:
        say(b.name.removeprefix("base_run_") in [e["event"] for e in ev], "photo library", f"{b.name}, made from this run's photos when that event is finished"); continue
    n = sum(1 for _ in csv.DictReader(open(b / "library.csv"))) if (b / "library.csv").exists() else -1; own = b.name.startswith("base_run") and (b / "made_from.json").exists()
    say(n == 0 or (n > 0 and own), "photo library", f"{b.name}, " + ("empty" if n == 0 else f"{n} photos of this run" if own else "MISSING" if n < 0 else f"{n} photos of earlier runs"))
allowed = {"match.json", "calibration.json", "calibration_batch.json", "calibration_reuse_check.json", "landmarks.json", "landmark_picks.json", "no_show_checks.json", "bumper_reads.json", "other_camera.json", "status.json"}
extra = {p.name for e in ev for m in e["matches"] for p in (Path(e["seed_from"]) / m).iterdir()} - allowed
stages = {s for e in ev for m in e["matches"] for s in json.loads((Path(e["seed_from"]) / m / "status.json").read_text())["stages"]}
say(not extra and stages == {"calibration"} and all(e["seed_until"] == "cameras" for e in ev), "no old results in them", " ".join(extra) or "only camera fits and hand entries")
sys.path.insert(0, str(R / "code/src")); os.environ["FRC_NAS_DIR"] = env["FRC_NAS_DIR"]
from frc_vision_scout import config, season_queue as SQ  # noqa: E402
say(SQ.path_there(env["FRC_NAS_DIR"]), "NAS")
gone = [m for m in ms if not (p := config.nas_video_path(m)) or p.stat().st_size < 1e6]; say(not gone, "videos", f"{len(ms) - len(gone)} of {len(ms)} on the NAS {gone[:5] or ''}")
tba = [e["event"] for e in ev if not (R / f"code/data/tba/event__{e['event']}__matches.json").exists()]; say(not tba, "TBA files", " ".join(tba))
free = shutil.disk_usage(r).free / 2 ** 30; say(free > q["min_free_gb"] + 10, "disk", f"{free:.0f} GB free, the run pauses below {q['min_free_gb']:.0f}")
to = Path(q["packs_to"]); there = [e.get("run") or e["event"] for e in ev if e.get("pack") and (to / f"{e.get('run') or e['event']}.tar.gz").exists()]; say(not there, "place for the packs", f"{to}" + (f" has {there} already" if there else ""))
say(not (r / "HALTED").exists(), "no graphics card fault noted")
old = H / "frc-season-queue"; run = subprocess.run(["systemctl", "--user", "-q", "is-active", "frc-season-queue"]).returncode == 0; say(not run or (old / "PAUSE").exists(), "old queue", "paused" if (old / "PAUSE").exists() else ("stopped" if not run else "RUNNING"))
c = subprocess.run([q["python"], "-c", "import torch;print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"], capture_output=True, text=True, env={**os.environ, **{k: str(v) for k, v in env.items()}}); say(c.stdout.startswith("True"), "graphics card", c.stdout.strip() or c.stderr[-200:])
want = {"FRC_KEEP_SIGHTINGS": 1, "FRC_STAGE_LIMIT": 4}; off = [k for k in ("FRC_FUEL_FROM_VIEWS", "FRC_VIEWS_TRACKER", "FRC_HEADINGS") if str(env.get(k, 1)) in ("0", "off", "false")]
say(all(env.get(k) == v for k, v in want.items()) and not off, "settings", f"switched off: {off}" if off else "new defaults on, sightings kept, stage limit 4")
o = Path(q.get("lock", SQ.DEFAULTS["lock"])) / "owner"; print("note  card lock:", (o.read_text().strip()[:90] if o.exists() else "held, no name" if o.parent.exists() else "free"))
print("all right" if not bad else f"{bad} points to put right"); raise SystemExit(bad)
