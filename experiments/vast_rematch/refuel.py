"""refuel.py <queue folder> --code SRC [--count] [--events a,b] [--all] [--at-once 2] [--videos DIR] [--python PATH] [--dry-run]: only the fuel stage and the export once more, for finished matches.

Needs no video and no graphics card: the attempts counted before are kept (view_launches.csv), as are tracks and names. Without --all only the matches whose
fitted delay between launch and score bar was narrower than fuel.MIN_SPREAD_S: the others come out the same (2026onwin_qm9, fixed 23 Dec 2026).

--matches: only these. Which finished matches the wider range for unseen scoring changes says `python -m frc_vision_scout.fuel_range <match> ...`.
--count: the scoring attempts are counted again first, for every finished match (it includes --all), from the sightings kept beside the match's work files
(FRC_KEEP_SIGHTINGS=1 when it was made). Still no video. A match without kept sightings keeps what it had. Tracks and names stay byte for byte.
--videos: a folder with <match>.mp4 (or .webm, .mkv): the fuel stage finds the balls in them again where it cannot use the kept sightings (processor only). A match
whose video is missing there or has another size than the one it was made from keeps what it had.

--screens: a folder <match>.json with the results screens read from the videos beforehand (frc_vision_scout.results_screen). Each is put beside the match's score
bar first, and only the matches are done whose screen can be used and shows more fuel than the bar did (with --matches: all of those named).

<queue folder> is a season queue's folder (a lane on a rented machine, or the home PC's); matches whose data/ folders are packed away are named and left alone.
--python: the interpreter, when the queue's own is that of another machine (an event brought home from a rented one).
--models: the folder of the models (default: the queue's data/work/models, else data/work/models beside the code). It holds which side of a team's robot is the
front (headings/team_fronts.json); a match that would lose all its known fronts keeps what it had.
--code: the src folder of the version to use. It must lie in a full checkout, as the queue's own does (the export reads the cached official data beside it).
A match is worked on in <queue folder>/refuel/work; its folders are replaced only when all went well, staged/ last. The export before stays in refuel/before.
Do not run it on an event the queue is still working on. Run again: done matches are skipped (they are no longer below the limit; with --all: refuel/done.txt,
written as each match ends).
While a game runs on this machine, or <queue folder>/PAUSE exists, everything stops at once: the matches in work are ended (nothing of theirs was replaced yet) and begun
anew afterwards. With less than MEM_FREE_GB of memory available no further match starts until one of those running has ended.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from first_matches import env_for, keep_before, replace_folders  # noqa: E402


MEM_FREE_GB = 2.5      # a match needs about 1 GB
POLL_S = 2.0
VIDEOS = (".mp4", ".webm", ".mkv")


class GiveWay(Exception):
    """A match was ended for a game or the PAUSE file."""


class Guard:
    """Ends the running steps for a game or <root>/PAUSE, holds new ones until it is over, and while memory is short. Processor jobs disturb a game as the card's do."""

    def __init__(self, root: Path, game=None, memory=None):
        from frc_vision_scout import season_queue as SQ

        self.root, self.game, self.memory = root, game or (lambda: SQ.game_running(SQ.GAME_PATTERN)), memory or SQ.mem_available_gb
        self.lock, self.busy, self.said = threading.Lock(), 0, None

    def blocked(self) -> str | None:
        return "a PAUSE file" if (self.root / "PAUSE").exists() else "a game is running" if self.game() else None

    def enter(self) -> None:
        """Returns when a match may start."""
        while True:
            with self.lock:      # one at a time: each start sees the memory the others left
                why = self.blocked() or (f"only {self.memory():.1f} GB of memory available" if self.busy and self.memory() < MEM_FREE_GB else None)
                if why != self.said and not (why and self.said and why[:4] == self.said[:4]):
                    print(f"waiting: {why}" if why else "going on", flush=True)
                    self.said = why
                if why is None:
                    self.busy += 1
                    return
            time.sleep(POLL_S)

    def leave(self) -> None:
        with self.lock:
            self.busy -= 1

    def run(self, cmd: list, **k) -> int:
        p = subprocess.Popen(cmd, start_new_session=True, **k)
        try:
            while True:
                try:
                    return p.wait(POLL_S)
                except subprocess.TimeoutExpired:
                    if self.blocked():
                        raise GiveWay from None
        finally:
            if p.poll() is None:
                for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, 30)):
                    try:
                        os.killpg(p.pid, sig)
                        p.wait(wait)
                        break
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        pass


def plain_run(cmd: list, **k) -> int:
    return subprocess.run(cmd, **k).returncode


def named_by_reader(out: Path) -> bool:
    """The match has no records of the matcher's steps: made before them, or set aside by a later run with the bumper reader alone (the season's events redone on
    23 Dec 2026). The batch's usual mode would make tracks and names anew for it, whatever step it starts from."""
    try:
        return not any(k in json.loads((out / "status.json").read_text())["stages"] for k in ("track_noreads", "match", "match_decide", "track_matched"))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def video_of(videos: Path, m: str, out: Path) -> Path | None:
    """The match's video in the folder, when it is the one the match was made from (its size)."""
    try:
        size = json.loads((out / "status.json").read_text())["info"]["video"]["bytes"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return next((p for x in VIDEOS if (p := videos / f"{m}{x}").exists() and p.stat().st_size == size), None)


def spread_s(report: Path, fps: float) -> tuple[float | None, bool]:
    """(standard deviation of the fitted delay in s, fitted at the limit already); None when the report has none."""
    try:
        k = json.loads(report.read_text())["kernel"]["fit"]
        return k["shape"] ** 0.5 * k["scale_frames"] / fps, "refitted_from_spread_s" in k
    except (OSError, ValueError, KeyError, TypeError):
        return None, False


def fronts(folder: Path) -> int:
    """Looks in an export whose front is known."""
    h = json.loads((folder / "frames.json").read_text()).get("headings") or {}
    return sum(r["sure"].count("f") for r in (h.get("robots") or {}).values())


def models_of(root: Path, code: Path, given: Path | None) -> Path | None:
    for p in (given, root / "data" / "work" / "models", code.resolve().parent / "data" / "work" / "models"):
        if p and (p / "headings" / "team_fronts.json").exists():
            return p.resolve()
    return None


def screen_adds(screens: Path, m: str, out: Path) -> int | None:
    """Fuel the match's results screen shows beyond the bar, both alliances; None when there is no screen or it is not this match's."""
    try:
        s, b = json.loads((screens / f"{m}.json").read_text()), json.loads((out / "fuel_report.json").read_text())
        bar = {al: x["bar_total"] for al, x in (b.get("bar_vs_official") or {}).items() if al in ("red", "blue")} or {al: x["counted_balls"] for al, x in b["range"]["alliances"].items()}
        return sum(max(0, s[al]["auto_fuel"] + s[al]["teleop_fuel"] - bar[al]) for al in ("red", "blue")) if s.get("named") else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def again(root: Path, q: dict, entry: dict, m: str, count: bool = False, models: Path | None = None, screens: Path | None = None, videos: Path | None = None,
          run_step=plain_run) -> str:
    t0, ev, data, t = time.time(), m.split("_")[0], root / "data", root / "refuel" / "work" / m
    run = entry.get("run") or entry["event"]
    old = root / "staged" / run / m
    if videos and not video_of(videos, m, data / "out" / m):
        return f"{m}: KEPT AS IT WAS, its video is not in {videos} or not the one it was made from"
    shutil.rmtree(t, ignore_errors=True)
    (t / "tmp").mkdir(parents=True)
    for d in ("out", "work"):
        shutil.copytree(data / d / m, t / d / m)
    if models:
        (t / "work" / "models").symlink_to(models)
    if screens and (screens / f"{m}.json").exists():
        shutil.copy(screens / f"{m}.json", t / "out" / m / "results_screen.json")
    env = env_for(q, entry, t, ev, None, False)
    env.pop("FRC_MATCHER_WHOLE_EVENT")
    if videos:
        env["FRC_VIDEO_DIR"] = str(videos)
    if count and not videos and (t / "out" / m / "view_launches.csv").exists() and not any((t / "work" / m / "shots").glob("*_ball_sightings.npz")):
        return f"{m}: KEPT AS IT WAS, no kept sightings to count from"
    kept = {f: (t / "out" / m / f).read_bytes() for f in ("tracks.csv", "view_launches.csv")[:1 if count else 2] if (t / "out" / m / f).exists()}
    counted = (t / "out" / m / "view_launches.csv").exists()
    env["FRC_KEEP_SIGHTINGS"] = "1"
    env["FRC_MATCHER_OPTIONAL"] = "1"      # no robot is named here (the tracks must stay byte for byte): an event from another machine lacks the matcher's files
    nice = ["nice", "-n", "10", q["python"], "-m"]
    batch = ["frc_vision_scout.batch", "run", "--identity", "--workers", "1", "--threads-per-worker", "2", "--matches", m,
             *(["--identity-mode", "reader"] if named_by_reader(t / "out" / m) else []), "--from"]
    for step in ([batch + ["fuel"]] if count else [["frc_vision_scout.cli", "fuel", m, "--force"], batch + ["figures"]]):      # the batch's fuel stage counts anew
        with open(t / "log.txt", "a") as fh:
            code = run_step([*nice, *step], env=env, cwd=t, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if code:
            return f"{m}: KEPT AS IT WAS, {step[0]} ended with {code}, see {t / 'log.txt'}"
    new, st = t / "dash" / m, json.loads((t / "out" / m / "status.json").read_text())["stages"]
    bad = [f"{k}: {v.get('error') or v['status']}"[:200] for k, v in st.items() if v["status"] not in ("ok", "adopted", "skipped")]
    if any(not (t / "out" / m / f).exists() or (t / "out" / m / f).read_bytes() != b for f, b in kept.items()):
        bad.append("the tracks or the counted attempts changed")
    if counted and not (t / "out" / m / "view_launches.csv").exists():
        bad.append("the attempts could not be counted again")
    if (new / "frames.json").exists() and fronts(old) and not fronts(new):
        bad.append("the known fronts of the robots would be lost (--models)")
    if bad or not all((new / f).exists() for f in ("meta.json", "frames.json")):
        return f"{m}: KEPT AS IT WAS, {'; '.join(bad) or 'no export'}, see {t / 'log.txt'}"
    was = [json.loads((d / "meta.json").read_text())["tables"]["alliance_fuel"] for d in (old, new)]
    none = [sum(r["unattributed"] or 0 for r in x if r["period"] == "total") for x in was]
    keep_before(root / "refuel" / "before" / run / m, **{".": old})
    replace_folders([(t / "out" / m, data / "out" / m), (t / "work" / m, data / "work" / m), (new, old)])      # each folder is replaced whole, the export last
    shutil.rmtree(t)
    return f"{m}: ok, fuel without a source {none[0]} > {none[1]}, {time.time() - t0:.0f} s"


def giving_way(guard: Guard, job) -> str:
    """job(run_step) until it came to its end; after a game it begins anew."""
    while True:
        guard.enter()
        try:
            return job(guard.run)
        except GiveWay:
            pass
        finally:
            guard.leave()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--code", type=Path, required=True)
    ap.add_argument("--events", default="", help="only these, with commas")
    ap.add_argument("--matches", default="", help="only these, with commas (done again whatever their delay)")
    ap.add_argument("--all", action="store_true", help="every finished match, not only those below the limit")
    ap.add_argument("--count", action="store_true", help="count the scoring attempts again first (every finished match)")
    ap.add_argument("--models", type=Path, help="folder with headings/team_fronts.json")
    ap.add_argument("--screens", type=Path, help="folder with <match>.json, the results screens")
    ap.add_argument("--videos", type=Path, help="folder with <match>.mp4, for the matches whose balls have to be found again")
    ap.add_argument("--python", help="interpreter to use instead of the queue's")
    ap.add_argument("--at-once", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true", help="only name the matches")
    a = ap.parse_args()
    root, named = a.root.resolve(), set(filter(None, a.matches.split(",")))
    a.all = a.all or a.count or bool(named) or bool(a.screens)
    sys.path.insert(0, str(a.code.resolve()))
    from frc_vision_scout.fuel import MIN_SPREAD_S

    q, only, jobs = json.loads((root / "queue.json").read_text()), set(filter(None, a.events.split(","))), []
    q["env"]["PYTHONPATH"], q["python"] = str(a.code.resolve()), a.python or q["python"]
    note = root / "refuel" / "done.txt"
    done = set(note.read_text().split()) if note.exists() else set()
    for e in q["events"]:
        if only and e["event"] not in only:
            continue
        for d in sorted((root / "staged" / (e.get("run") or e["event"])).glob("2026*")):
            m, out = d.name, root / "data" / "out" / d.name
            if not (d / "frames.json").exists() or (m not in named if named else a.all and m in done):
                continue
            if a.screens and not named and not screen_adds(a.screens, m, out):
                continue
            s, fixed = spread_s(out / "fuel_report.json", float(json.loads((d / "meta.json").read_text())["fps"]))
            if s is None:
                print(f"{m}: left alone, no {out / 'fuel_report.json'} (packed away?)")
            elif a.all or s < MIN_SPREAD_S and not fixed:
                print(f"{m}: spread of the delay {s:.2f} s")
                jobs.append((e, m))
    if a.dry_run or not jobs:
        print(len(jobs), "matches to do")
        return 0
    said, models = [], models_of(root, a.code, a.models)
    if models is None:
        print("no headings/team_fronts.json found (--models): matches with a known front will be kept as they are")
    guard, videos = Guard(root), a.videos.resolve() if a.videos else None
    note.parent.mkdir(exist_ok=True)
    with ThreadPoolExecutor(a.at_once) as ex:
        for f in as_completed([ex.submit(giving_way, guard, lambda run, j=j: again(root, q, *j, a.count, models, a.screens, videos, run)) for j in jobs]):
            x = f.result()
            print(x, flush=True)
            said.append(x)
            if ": ok" in x and (m := x.split(":")[0]) not in done:
                done.add(m)
                with open(note, "a") as fh:
                    fh.write(m + "\n")
    return int(any(": ok" not in x for x in said))


if __name__ == "__main__":
    raise SystemExit(main())
