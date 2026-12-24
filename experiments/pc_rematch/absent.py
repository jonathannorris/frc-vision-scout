"""absent.py <lane folder> <entries.json>: enters robots that did not play and runs those matches again from the tracker on, with the queue's own settings (docs/pipeline.md, "Checking a possible no-show on stills", steps 5 and 6).
entries.json: {match: one entry, or a list of them}; "list" in an entry says which list of no_show_checks.json it goes to: "absent" (when left out), "doubtful" or "played" (track_noshow.py). Works in <lane>/absent/work/<match>; the version before stays whole in <lane>/absent/before/<match>. No video, no graphics card. A match that fails keeps what it had."""
import csv, json, os, shutil, subprocess, sys, time
from pathlib import Path
CODE = Path.home() / "frc-rematch" / os.environ.get("FVS_CODE", "code_first")      # the code of the second pass (first.sh)
sys.path.insert(0, str(CODE / "experiments/vast_rematch")); import first_matches as F  # noqa: E401,E402,E702
TRY = "--try" in sys.argv; sys.argv = [a for a in sys.argv if a != "--try"]
root = Path(sys.argv[1]).resolve(); E = json.loads(Path(sys.argv[2]).read_text()); q = json.loads((root / "queue.json").read_text())
q["env"]["PYTHONPATH"] = str(CODE / "src")


def enter(c: dict, x: list) -> dict:
    """The entries x put into their lists; a team stands in one list only, "played" holds one entry an alliance."""
    for e in x:
        e = dict(e); k = e.pop("list", "absent"); assert k in ("absent", "doubtful", "played"), k
        for z in ("absent", "doubtful"):
            if z in c: c[z] = [a for a in c[z] if a.get("team") != e.get("team")]
        if k == "played": c[k] = [a for a in c.get(k, []) if a["alliance"] != e["alliance"]]
        c.setdefault(k, []).append(e)
    return {k: v for k, v in c.items() if v or k == "absent"}


def room():
    """A start waits until 4 GB of memory are available: the queue goes on beside it."""
    while next(int(x.split()[1]) for x in open("/proc/meminfo") if x.startswith("MemAvailable")) < 4 << 20: time.sleep(15)


DOC = "Teams that did not play in this match (docs/pipeline.md, 'Checking a possible no-show on stills'). Checked by Claude agents; NOT confirmed by the owner or any person."
for m, x in E.items():
    ev = m.split("_")[0]; entry = next(e for e in q["events"] if e["event"] == ev); run = entry.get("run") or ev; data, t, old = root / "data", root / "absent/work" / m, root / "staged" / run / m
    shutil.rmtree(t, ignore_errors=True); (t / "tmp").mkdir(parents=True)
    for d in ("out", "work"): shutil.copytree(data / d / m, t / d / m, symlinks=True)
    (t / "work/models").symlink_to((data / "work/models").resolve()); shutil.copytree(data / "work/library_match" / ev, t / "library" / ev)
    f = t / "out" / m / "no_show_checks.json"; c = json.loads(f.read_text()) if f.exists() else {"_doc": DOC}; x = x if isinstance(x, list) else [x]; c = enter(c, x); f.write_text(json.dumps(c, indent=1) + "\n")
    env = F.env_for(q, entry, t, ev, None, False); env.pop("FRC_MATCHER_WHOLE_EVENT")
    room()
    with open(t / "log.txt", "w") as fh: r = subprocess.run([q["python"], "-m", "frc_vision_scout.batch", "run", "--identity", "--from", "track", "--workers", "1", "--threads-per-worker", "2", "--matches", m], env=env, cwd=t, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    st = json.loads((t / "out" / m / "status.json").read_text())["stages"]; bad = [f"{k}: {v.get('error') or v['status']}" for k, v in st.items() if v["status"] not in ("ok", "adopted", "skipped")]; new = t / "dash" / m
    if r.returncode or bad or not (new / "frames.json").exists(): print(m, "KEPT AS IT WAS", r.returncode, bad); continue
    b = root / "absent/before" / m
    if TRY: b = t / "none"      # works the result out in absent/work and replaces nothing
    if not TRY and not b.exists():
        for n, s in (("out", data / "out" / m), ("work", data / "work" / m), ("staged", old)): shutil.copytree(s, b / n, symlinks=True)
    for s, d in () if TRY else ((t / "out" / m, data / "out" / m), (t / "work" / m, data / "work" / m), (new, old)):
        tmp = d.with_name(f".{m}.new"); shutil.rmtree(tmp, ignore_errors=True); shutil.copytree(s, tmp, symlinks=True); shutil.rmtree(d); os.replace(tmp, d)
    if TRY: print(m, "tried", F.grades(old / "frames.json"), ">", F.grades(new / "frames.json")); continue
    print(m, "ok", {k: v for k, v in F.grades(b / "staged/frames.json").items()}, ">", F.grades(old / "frames.json"))
    for w, z in (("before", b / "out"), ("after", data / "out" / m)): print("  ", w, [(s["slot"], s["team"], s.get("detected_frac"), "absent" if s.get("absent") in ("1", "True", "true") else "") for s in csv.DictReader(open(z / "robot_summary.csv"))]); print("     fuel", [list(s.values())[:7] for s in csv.DictReader(open(z / "robot_fuel.csv"))])
