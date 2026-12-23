"""first_matches.py <queue folder> [--first 12] [--base DIR [--any-event]] [--at-once 5]: the first matches of every finished event named once more, with this run's own photos.

An event starts without photos to compare its robots with, so its first matches have fewer sure names. When the event is finished, its photo store is full. This
runs the naming decision, the tracker, shots, fuel and export again for the first matches in playing order (batch --from track), from the kept results: no video,
no graphics card. The match is compared with the photos of every other match of the event (FRC_MATCHER_WHOLE_EVENT=1) and, with --base (make_base.py), with those of
earlier events; --any-event takes later events' photos too. The first version of a match's export stays in <queue folder>/first/before. A match that fails keeps what
it had. Run again: done matches are skipped.

<queue folder> is a season queue's folder (a lane on a rented machine, or the home PC's). It may run beside the queue, but only for events that are finished and whose
data/ folders are still there. --code: the src folder to run with, when the queue itself works with an older version that lacks FRC_MATCHER_WHOLE_EVENT.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def grades(frames: Path) -> dict:
    """Share of robot time with a confirmed, probable and unknown name, percent."""
    s = "".join(t.get("id_state") or "" for t in json.loads(frames.read_text())["tracks"].values())
    return {c: round(100 * s.count(c) / len(s), 1) if s else None for c in "CPU"}


def env_for(q: dict, entry: dict, t: Path, ev: str, base: Path | None, any_event: bool) -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith("FRC_")}
    e.update({k: str(v) for k, v in {**q["env"], **(entry.get("env") or {})}.items()})      # as the queue does: an event's own settings last
    e["PYTHONPATH"] = str(q["env"]["PYTHONPATH"])
    e.update(FRC_NAS_DIR=str(t / "no_videos"), FRC_OUT_DIR=str(t / "out"), FRC_WORK_DIR=str(t / "work"), FRC_DASH_DIR=str(t / "dash"), FRC_MATCHER_LIBRARY=str(t / "library"),
             FRC_MATCHER_WHOLE_EVENT="1", FRC_DETECT_LAYOUT_WEIGHTS="require", CUDA_VISIBLE_DEVICES="", HIP_VISIBLE_DEVICES="", TMPDIR=str(t / "tmp"), MPLCONFIGDIR=str(t / "tmp"),
             PYTHONDONTWRITEBYTECODE="1")
    if base:
        e["FRC_MATCHER_BASE_LIBRARY"] = str(base)
        if any_event:
            with open(base / "library.csv", newline="") as fh:
                e["FRC_MATCHER_EARLIER_EVENTS"] = ",".join(sorted({r["event"] for r in csv.DictReader(fh)} - {ev})) or "none"
    return e


def again(root: Path, q: dict, entry: dict, m: str, base: Path | None = None, any_event: bool = False) -> dict:
    t0, ev, data, t = time.time(), m.split("_")[0], root / "data", root / "first" / "work" / m
    run = entry.get("run") or entry["event"]
    old = root / "staged" / run / m
    shutil.rmtree(t, ignore_errors=True)
    (t / "tmp").mkdir(parents=True)
    for d in ("out", "work"):
        shutil.copytree(data / d / m, t / d / m)
    (t / "work" / "models").symlink_to((data / "work" / "models").resolve())
    shutil.copytree(data / "work" / "library_match" / ev, t / "library" / ev)
    row = {"match": m, **{f"{k}_before": v for k, v in grades(old / "frames.json").items()}}
    env = env_for(q, entry, t, ev, base, any_event)
    for step in (["--from", "match_decide", "--until", "match_decide"], ["--from", "track"]):
        with open(t / "log.txt", "a") as fh:
            r = subprocess.run(["nice", "-n", "10", q["python"], "-m", "frc_vision_scout.batch", "run", "--identity", *step, "--workers", "1", "--threads-per-worker", "2",
                                "--matches", m], env=env, cwd=t, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if r.returncode:
            break
    new, st = t / "dash" / m, json.loads((t / "out" / m / "status.json").read_text())["stages"]
    bad = [f"{k}: {v.get('error') or v['status']}"[:200] for k, v in st.items() if v["status"] not in ("ok", "adopted", "skipped")]
    if r.returncode or bad or not all((new / f).exists() for f in ("meta.json", "frames.json")):
        return {**row, "result": "kept as it was: " + ("; ".join(bad) or f"exit {r.returncode}, see {t / 'log.txt'}"), "seconds": round(time.time() - t0)}
    row.update({f"{k}_after": v for k, v in grades(new / "frames.json").items()})
    before = root / "first" / "before" / run / m
    if not before.exists():
        shutil.copytree(old, before)
    for src, dst in ((t / "out" / m, data / "out" / m), (t / "work" / m, data / "work" / m), (new, old)):      # each folder is replaced whole, the export last
        tmp = dst.with_name(f".{m}.new")
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp)
        shutil.rmtree(dst)
        os.replace(tmp, dst)
    shutil.rmtree(t)
    return {**row, "result": "ok", "seconds": round(time.time() - t0)}


def main() -> None:
    from frc_vision_scout.batch import match_order_key

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--first", type=int, default=12)
    ap.add_argument("--base", type=Path)
    ap.add_argument("--any-event", action="store_true")
    ap.add_argument("--events", default="", help="only these, with commas")
    ap.add_argument("--at-once", type=int, default=5)
    ap.add_argument("--code", type=Path, help="src folder of the version to use (default: the queue's own)")
    a = ap.parse_args()
    root = a.root.resolve()
    q, state, table = json.loads((root / "queue.json").read_text()), json.loads((root / "state.json").read_text()), root / "first" / "matches.csv"
    if a.code:
        q["env"]["PYTHONPATH"] = str(a.code.resolve())
    if "FRC_MATCHER_WHOLE_EVENT" not in (Path(q["env"]["PYTHONPATH"]) / "frc_vision_scout" / "identity_library.py").read_text():
        raise SystemExit(f"{q['env']['PYTHONPATH']} is older than this pass: give --code")
    rows = list(csv.DictReader(open(table))) if table.exists() else []
    done, only, jobs = {r["match"] for r in rows if r["result"] == "ok"}, set(filter(None, a.events.split(","))), []
    for e in q["events"]:
        run = e.get("run") or e["event"]
        if run not in state.get("events_done", {}) or only and e["event"] not in only:
            continue
        ms = sorted((p.name for p in (root / "staged" / run).glob("2026*") if (p / "frames.json").exists()), key=match_order_key)[:a.first]
        jobs += [(e, m) for m in ms if m not in done and (root / "data" / "out" / m / "status.json").exists()]
    with ThreadPoolExecutor(a.at_once) as ex:
        new = list(ex.map(lambda j: again(root, q, *j, a.base and a.base.resolve(), a.any_event), jobs))
    rows = [r for r in rows if r["match"] not in {n["match"] for n in new}] + new
    if new:
        table.parent.mkdir(exist_ok=True)
        with open(table, "w", newline="") as fh:
            w = csv.DictWriter(fh, ["match", *(f"{g}_{x}" for x in ("before", "after") for g in "CPU"), "seconds", "result"])
            w.writeheader()
            w.writerows(rows)
    for r in new:
        print(r["match"], "confirmed", r["C_before"], ">", r.get("C_after"), "unknown", r["U_before"], ">", r.get("U_after"), f"{r['seconds']} s", r["result"])
    print(len(new), "matches,", sum(r["result"] != "ok" for r in new), "kept as they were")


if __name__ == "__main__":
    main()
