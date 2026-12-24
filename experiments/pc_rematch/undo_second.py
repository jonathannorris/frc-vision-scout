"""undo_second.py <run> [match ...]: takes a second pass (first_matches.py) back. That pass keeps only the first version's export (first/before), so data/out and data/work are worked out again
with the queue's normal rule (photos of earlier matches only) and put in place ONLY when the new export equals the saved one; the saved export goes back byte for byte.
The second pass's export stays in first/second/<run>/<match>. On the PC, in ~/frc-rematch/tools."""
import json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path.home() / "frc-rematch"; sys.path.insert(0, str(R / "code_first/experiments/vast_rematch")); sys.path.insert(0, str(R / "code_first/src"))
import first_matches as F
run = sys.argv[1]; q = json.loads((R / "queue.json").read_text()); q["env"]["PYTHONPATH"] = str(R / "code_first/src"); entry = next(e for e in q["events"] if (e.get("run") or e["event"]) == run); ev = entry["event"]; data = R / "data"
ms = sys.argv[2:] or sorted(p.name for p in (R / "first/before" / run).iterdir())


def strip(o):
    return {k: strip(v) for k, v in o.items() if k not in ("exported_at", "made_at", "written_at", "sources")} if isinstance(o, dict) else [strip(v) for v in o] if isinstance(o, list) else o


def one(m):
    t, old, sec = R / "first/undo" / m, R / "first/before" / run / m, R / "first/second" / run / m
    shutil.rmtree(t, ignore_errors=True); (t / "tmp").mkdir(parents=True)
    for d in ("out", "work"): shutil.copytree(data / d / m, t / d / m)
    (t / "work/models").symlink_to((data / "work/models").resolve()); shutil.copytree(data / "work/library_match" / ev, t / "library" / ev)
    env = F.env_for(q, entry, t, ev, None, False); env.pop("FRC_MATCHER_WHOLE_EVENT"); env.setdefault("FRC_VIEWS_CAMERA_POOL", str(data / "out"))
    for step in (["--from", "match_decide", "--until", "match_decide"], ["--from", "track"]):
        with open(t / "log.txt", "a") as fh: r = subprocess.run(["nice", "-n", "10", q["python"], "-m", "frc_vision_scout.batch", "run", "--identity", *step, "--workers", "1", "--threads-per-worker", "2", "--matches", m], env=env, cwd=t, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if r.returncode: return m, f"NOT CHANGED: exit {r.returncode}"
    new = t / "dash" / m
    if not (new / "meta.json").exists(): return m, "NOT CHANGED: no export"
    text = "".join((t / "out" / m / f).read_text() for f in ("identity.json", "track_report.json")); paths = text.count(str(t))
    size = {f: json.loads((new / "meta.json").read_text())["sources"][f]["bytes"] - json.loads((old / "meta.json").read_text())["sources"][f]["bytes"] for f in json.loads((old / "meta.json").read_text())["sources"]}; size = {k: v for k, v in size.items() if v and k not in ("identity.json", "track_report.json")}      # those two name the folder they were made in
    if size: return m, f"NOT CHANGED: files of another size {size}"
    a, b = ([strip(json.loads((d / f).read_text())) for f in ("frames.json", "meta.json")] for d in (old, new))
    if a != b: return m, "NOT CHANGED: differs in " + ", ".join(["frames"] * (a[0] != b[0]) + [f"meta.{k}" for k in a[1] if a[1][k] != b[1].get(k)]) + f"; grades {F.grades(old / 'frames.json')} / {F.grades(new / 'frames.json')}"
    if not sec.exists(): shutil.copytree(R / "staged" / run / m, sec)
    for s, d in ((t / "out" / m, data / "out" / m), (t / "work" / m, data / "work" / m), (old, R / "staged" / run / m)):
        tmp = d.with_name(f".{m}.new"); shutil.rmtree(tmp, ignore_errors=True); shutil.copytree(s, tmp, symlinks=True); shutil.rmtree(d); os.replace(tmp, d)
    shutil.rmtree(t); return m, f"first version back, the same as saved ({paths} folder names in the two reports)"


with ThreadPoolExecutor(4) as ex:
    for r in ex.map(one, ms): print(*r, flush=True)
