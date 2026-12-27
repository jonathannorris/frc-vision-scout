"""complete.py <run> <match> [--from STEP] [--put]: on the PC. A match the queue left out, finished with the code in code_test/ from a step on (default track; no video, no card), in complete/<match>.
--put: into data/ and staged/<run>, once the run is finished."""
import json, shutil, subprocess, sys, time
from pathlib import Path
R = Path.home() / "frc-rematch"; sys.path.insert(0, str(R / "code_first/experiments/vast_rematch")); import first_matches as F  # noqa: E401,E402,E702
run, m = sys.argv[1], F.match_key(sys.argv[2]); step = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else "track"; ev = m.split("_")[0]; t = R / "complete" / m; data = R / "data"
q = json.loads((R / "queue.json").read_text()); entry = next(e for e in q["events"] if (e.get("run") or e["event"]) == run); q["env"]["PYTHONPATH"] = str(R / "code_test/src")
if entry["event"] != ev: raise SystemExit(f"{m} is not a match of {run}")
if "--put" not in sys.argv:
    shutil.rmtree(t, ignore_errors=True); (t / "tmp").mkdir(parents=True)
    for d in ("out", "work"): shutil.copytree(data / d / m, t / d / m, symlinks=True)
    (t / "work/models").symlink_to((data / "work/models").resolve()); shutil.copytree(data / "work/library_match" / ev, t / "library" / ev)
    env = F.env_for(q, entry, t, ev, None, False); env.pop("FRC_MATCHER_WHOLE_EVENT"); env.setdefault("FRC_VIEWS_CAMERA_POOL", str(data / "out"))
    while next(int(x.split()[1]) for x in open("/proc/meminfo") if x.startswith("MemAvailable")) < 4 << 20: time.sleep(10)
    with open(t / "log.txt", "w") as fh: r = subprocess.run([q["python"], "-m", "frc_vision_scout.batch", "run", "--identity", "--from", step, "--workers", "1", "--threads-per-worker", "2", "--matches", m], env=env, cwd=t, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    st = json.loads((t / "out" / m / "status.json").read_text())["stages"]; bad = [f"{k}: {v.get('error') or v['status']}" for k, v in st.items() if v["status"] not in ("ok", "adopted", "skipped")]
    print(m, "exit", r.returncode, bad, F.grades(t / "dash" / m / "frames.json") if (t / "dash" / m / "frames.json").exists() else "no export")
else:
    if run not in json.loads((R / "state.json").read_text())["events_done"]: raise SystemExit(f"{run} is not finished")
    if not all((t / "dash" / m / f).exists() for f in ("meta.json", "frames.json")): raise SystemExit(f"{m}: no whole export in {t}")
    F.replace_folders([(t / "out" / m, data / "out" / m), (t / "work" / m, data / "work" / m), (t / "dash" / m, R / "staged" / run / m)])
    print(m, "put into", run)
