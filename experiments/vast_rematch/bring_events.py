"""bring_events.py --work DIR LABEL <lanes folder there> <home folder> [--watch]: every finished event of a rented machine comes home once, whole, compared file by file.

home folder/<event>/: staged/<event>/<match> (what the site needs), data/out/<match> and data/work/<match> (the kept results: detections, tracks, sightings, launches ...;
no pictures), data/work/library_match/<event> (the photo store), queue.json, state.json, daemon.out, SHA256. Written as .<event>.part and renamed when every file has the
hash it has on the machine, so a folder with an event's name is complete. A lane's events come when the lane has ended (run_lanes.py: ENDED), the pass over the first matches included. An event that is home is never touched again. --watch: until every lane has ended and all its
events are home. --snap: until then a safety copy of every lane, renewed every so many minutes, in home folder/.snap/<label>/<lane>: enough to go on with the lane on
another machine (copy it into the lane's folder there). It goes when the lane's events are home. On the Mac. State and keys as remote.py; nothing is sent to the machine.
"""
import argparse
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote  # noqa: E402

LIST = r'''
import json, sys
from pathlib import Path
L = Path(sys.argv[1])
o = {"done": (L / "DONE").exists() and all((q.parent / "ENDED").exists() for q in L.glob("*/queue.json")), "lanes": {}}      # lanes added later (add_lanes.py) count too
for q in sorted(L.glob("*/queue.json")):
    r, Q = q.parent, json.loads(q.read_text())
    s = json.loads((r / "state.json").read_text()) if (r / "state.json").exists() else {}
    o["lanes"][r.name] = {"events": {(e.get("run") or e["event"]): {"event": e["event"], "matches": len(e.get("matches") or []), "names": e.get("matches") or []} for e in Q["events"]},
                          "done": list(s.get("events_done") or {}) if (r / "ENDED").exists() else [], "left_out": s.get("left_out") or {}, "halted": (r / "HALTED").exists(),
                          "stops": [[y["at"], y["why"]] for y in s.get("yields") or [] if y["why"].startswith("only ")],
                          "full": sum(f.read_text(errors="replace").count("the card is full") for f in r.glob("data/work/2026*/batch/log.txt"))}
print(json.dumps(o))
'''


def state(b, lanes: str) -> dict:
    r = b.run(f"python3 - {shlex.quote(lanes)} <<'EOF'\n{LIST}\nEOF")
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    return json.loads(r.stdout)


def warnings(d: dict, seen: dict) -> list[str]:
    """What goes wrong without a failure: steps stopped for want of memory or disk (their work is lost each time), a full card (the step waits and starts again)."""
    out, n = [], len(d["stops"])
    if n > seen.get("stops", 0):
        t = [datetime.fromisoformat(at) for at, _ in d["stops"]]
        k = sum((t[-1] - x).total_seconds() < 3600 for x in t)
        out.append(f"{'WARNING ' if k > 2 else ''}stopped to give way {n} times, {k} in the last hour: {d['stops'][-1][1]}")
    if d["full"] >= seen.get("full", 0) + 20:
        out.append(f"WARNING the card was full {d['full']} times")
        seen["full"] = d["full"]
    seen["stops"] = n
    return out


def at_home(d: Path, run: str, e: dict, left_out) -> bool | None:
    """Is the event home? None: a folder of its name is there and lacks one of its matches, so it is another run's (a lane knows further matches of an event by the event's own name)."""
    return False if not d.exists() else True if all((d / "staged" / run / m / "frames.json").exists() for m in e["names"] if m not in left_out) else None


def bring(b, lanes: str, lane: str, run: str, ev: str, home: Path, copy: Path | None = None, matches=()) -> int:
    """One event; returns the number of files. What the safety copy already has with the same hash is taken from there, only the rest crosses the line.
    Raises when a file is not the same, or when one of the matches has no whole export or no record there: the machine's copy may be gone soon."""
    part = home / f".{run}.part"
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    root, e, r = f"{lanes}/{lane}", shlex.quote(ev), shlex.quote(run)
    find = (f"cd {shlex.quote(root)} && {{ find staged/{r} -type f && find data/out/{e}_* data/work/{e}_* -type f ! -name '*.png' ! -name '*.jpg' ! -path '*/tmp/*' && "
            f"{{ [ ! -d data/work/library_match/{e} ] || find data/work/library_match/{e} -type f; }} && printf '%s\\n' queue.json state.json daemon.out; }}")
    s = b.run("bash -c " + shlex.quote(f"set -o pipefail; {find} | xargs -d '\\n' sha256sum"))      # a folder that cannot be listed is an error, not a shorter list
    want = {x[66:]: x[:64] for x in s.stdout.splitlines()}
    if s.returncode or len(want) < 10:
        raise RuntimeError(f"no list of files: {s.stderr[-300:]}")
    there = {*want, *("/".join(f.split("/")[:3]) for f in want if f.startswith("data/work/"))}
    lacks = [m for m in matches if not {f"staged/{run}/{m}/meta.json", f"staged/{run}/{m}/frames.json", f"data/out/{m}/status.json", f"data/work/{m}"} <= there]
    if lacks:
        raise RuntimeError(f"{run} is not whole there: {len(lacks)} of {len(matches)} matches without export, record or work files, {lacks[:5]}")
    for f, h in want.items():
        c = copy / f if copy else None
        if c and c.is_file() and hashlib.sha256(c.read_bytes()).hexdigest() == h:
            (part / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(c, part / f)
    rest = [f for f in want if not (part / f).exists()]
    if rest:                                          # tar refuses to pack nothing
        p = subprocess.Popen([*b.ssh(), f"cd {shlex.quote(root)} && tar -czf - -T -"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        t = subprocess.Popen(["tar", "-xzf", "-", "-C", str(part)], stdin=p.stdout)
        p.stdin.write(("\n".join(rest) + "\n").encode())
        p.stdin.close()
        if t.wait() or p.wait():
            raise RuntimeError("the transfer broke off")
    keep = {f: h for f, h in want.items() if f not in ("state.json", "daemon.out")}      # these two go on changing
    (part / "SHA256").write_text("".join(f"{h}  {f}\n" for f, h in keep.items()))
    c = subprocess.run(["shasum", "-a", "256", "-c", "--quiet", "SHA256"], cwd=part, capture_output=True, text=True)
    if c.returncode:
        raise RuntimeError(f"not the same: {(c.stdout + c.stderr)[:400]}")
    part.rename(home / run)
    return len(keep)


def snap(b, lanes: str, lane: str, to: Path) -> None:
    """What the lane has so far, only what is new since the last copy. Not compared; bring() does that for finished events."""
    to.mkdir(parents=True, exist_ok=True)
    *ssh, host = b.ssh()
    r = subprocess.run(["rsync", "-az", "--timeout=120", "--exclude=*.png", "--exclude=*.jpg", "--exclude=tmp/", "--exclude=models/", "--exclude=.*", "-e", shlex.join(ssh),
                        f"{host}:{lanes}/{lane}/", f"{to}/"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode not in (0, 23, 24):      # files that vanish or change while the lane works are normal
        raise RuntimeError(f"safety copy of {lane}: {r.stderr[-200:]}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("label")
    ap.add_argument("lanes")
    ap.add_argument("home", type=Path)
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--every", type=float, default=120)
    ap.add_argument("--snap", type=float, default=0, metavar="MINUTES")
    ap.add_argument("--least-gb", type=float, default=20, help="stop when the home disk has less room than this")
    a = ap.parse_args()
    b, told, seen = remote.Box(a.work, a.label), set(), {}
    a.home.mkdir(parents=True, exist_ok=True)
    kept, last = a.home / ".snap" / a.label, time.time()
    say = lambda x: print(f"{time.strftime('%H:%M:%S')} {x}", flush=True)      # noqa: E731
    while True:
        try:
            s, still = state(b, a.lanes), 0
            if not s["lanes"]:
                raise RuntimeError(f"no lane in {a.lanes} there")
            for lane, d in s["lanes"].items():
                for m, why in d["left_out"].items():
                    if m not in told:
                        told.add(m)
                        say(f"LEFT OUT {m}: {why[:200]}")
                if d["halted"] and lane not in told:
                    told.add(lane)
                    say(f"HALTED {lane}")
                for x in warnings(d, seen.setdefault(lane, {})):
                    say(f"{x} ({lane})")
                home = {run: at_home(a.home / run, run, e, d["left_out"]) for run, e in d["events"].items()}
                for run, e in d["events"].items():
                    if home[run]:
                        continue
                    if home[run] is None and run not in told:
                        told.add(run)
                        say(f"NOT HOME {run}: {a.home / run} is there without some of this lane's matches, another run's? Bring this one into another home folder")
                    if home[run] is None or run not in d["done"]:
                        still += 1
                        continue
                    if shutil.disk_usage(a.home).free < a.least_gb * 1e9:
                        say(f"STOP: less than {a.least_gb:.0f} GB free at home")
                        return 1
                    t = time.time()
                    n = bring(b, a.lanes, lane, run, e["event"], a.home, kept / lane, [m for m in e["names"] if m not in d["left_out"]])
                    home[run] = True
                    k = len(list((a.home / run / "staged" / run).glob("*/frames.json")))
                    say(f"HOME {run}: {k} of {e['matches']} matches, {n} files compared, {time.time() - t:.0f} s")
                if all(home.values()):
                    shutil.rmtree(kept / lane, ignore_errors=True)
            if a.snap and time.time() - last > a.snap * 60:
                t, last = time.time(), time.time()
                for lane, d in s["lanes"].items():
                    if not all(at_home(a.home / run, run, e, d["left_out"]) for run, e in d["events"].items()):
                        snap(b, a.lanes, lane, kept / lane)
                say(f"safety copy of the unfinished lanes, {time.time() - t:.0f} s")
            if not still:
                say("every event is home")
                return 0
            if not a.watch or s["done"]:
                say(f"{still} events not finished" + (", and the lanes have ended" if s["done"] else ""))
                return 1
        except (RuntimeError, ValueError, OSError) as x:      # the line or the machine: tried again; what came is thrown away
            say(f"not now: {x}")
            if not a.watch:
                return 1
        time.sleep(a.every)


if __name__ == "__main__":
    raise SystemExit(main())
