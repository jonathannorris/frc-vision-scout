"""code_test.py <match> [step]: on the PC. A finished match again from a step on (default track_noreads; no video, no card) with the code in code/ and with that in code_test/, each from the same
kept files, in codetest/<old|new|new_python>; what differs in the results, and the times. Touches nothing of the run. new_python: code_test with FRC_NATIVE=off."""
import csv, json, os, shutil, subprocess, sys, time
from pathlib import Path
R = Path.home() / "frc-rematch"; sys.path.insert(0, str(R / "code_first/experiments/vast_rematch")); import first_matches as F  # noqa: E401,E402,E702
m = sys.argv[1]; step = sys.argv[2] if len(sys.argv) > 2 else "track"; ev = m.split("_")[0]; q = json.loads((R / "queue.json").read_text()); data = R / "data"; entry = next(e for e in q["events"] if e["event"] == ev); T = {}
for arm, code, extra in (("old", "code", {}), ("new", "code_test", {}), ("new_python", "code_test", {"FRC_NATIVE": "off"})):
    t = R / "codetest" / arm / m; shutil.rmtree(t, ignore_errors=True); (t / "tmp").mkdir(parents=True)
    for d in ("out", "work"): shutil.copytree(data / d / m, t / d / m, symlinks=True)
    (t / "work/models").symlink_to((data / "work/models").resolve()); shutil.copytree(data / "work/library_match" / ev, t / "library" / ev)
    q["env"]["PYTHONPATH"] = str(R / code / "src"); env = F.env_for(q, entry, t, ev, None, False); env.pop("FRC_MATCHER_WHOLE_EVENT"); env.update(extra)
    while next(int(x.split()[1]) for x in open("/proc/meminfo") if x.startswith("MemAvailable")) < 4 << 20: time.sleep(10)
    a = time.time()
    with open(t / "log.txt", "w") as fh: r = subprocess.run([q["python"], "-m", "frc_vision_scout.batch", "run", "--identity", "--from", step, "--workers", "1", "--threads-per-worker", "2", "--matches", m], env=env, cwd=t, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    s = json.loads((t / "out" / m / "status.json").read_text())["stages"]; T[arm] = t
    print(f"{arm:10} exit {r.returncode} {time.time() - a:.0f} s", {k: round(v.get("seconds") or 0, 1) for k, v in s.items() if v.get("at", "") > time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(a))}, [f"{k}: {v.get('error')}" for k, v in s.items() if v["status"] not in ("ok", "adopted", "skipped")], F.grades(t / "dash" / m / "frames.json"), flush=True)
for a, b in (("old", "new"), ("new", "new_python")):
    A, B = T[a] / "out" / m, T[b] / "out" / m; same, diff = [], []
    for f in sorted({p.name for p in A.iterdir()} | {p.name for p in B.iterdir()}):
        if f.endswith((".csv", ".json")): ((same if (A / f).exists() and (B / f).exists() and (A / f).read_bytes() == (B / f).read_bytes() else diff)).append(f)
    print(f"{a} against {b}: {len(same)} files the same; different:", diff)
    tot = lambda p: {r["team"]: r["fuel_est"] if "fuel_est" in r else list(r.values())[6] for r in csv.DictReader(open(p / "robot_fuel.csv")) if "total" in r.values()}  # noqa: E731
    print("   fuel", tot(A), tot(B))
