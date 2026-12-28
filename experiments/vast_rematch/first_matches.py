"""first_matches.py <queue folder> [--first 12] [--only-first] [--matches a,b] [--base DIR [--any-event]] [--at-once 5]: matches of finished events that were named with too few photos, named once
more with this run's own photos.

An event starts without photos to compare its robots with, so its first matches have fewer sure names. When the event is finished, its photo store is full. This
runs the naming decision, the tracker, shots, fuel and export again for the first matches in playing order (batch --from track), from the kept results: no video,
no graphics card. The match is compared with the photos of every other match of the event (FRC_MATCHER_WHOLE_EVENT=1) and, with --base (make_base.py), with those of
earlier events; --any-event takes later events' photos too.

Besides the first N, every match whose robots were named WITHOUT any photo gets this pass: when one team of a match has no photo yet, the photo matcher is dropped for the whole
match (identity.json: "fallback_code": "no_reference"), mostly in the matches after the twelfth. --only-first leaves them out, --matches takes only the ones named.
A team that has no photo in the whole event leaves its match as it was. The first version of a match's export stays in <queue folder>/first/before. A match that fails keeps what
it had. Run again: done matches are skipped.

<queue folder> is a season queue's folder (a lane on a rented machine, or the home PC's). It may run beside the queue, but only for events that are finished and whose
data/ folders are still there. --code: the src folder to run with, when the queue itself works with an older version that lacks FRC_MATCHER_WHOLE_EVENT.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def grades(frames: Path) -> dict:
    """Share of robot time with a confirmed, probable and unknown name, percent."""
    s = "".join(t.get("id_state") or "" for t in json.loads(frames.read_text())["tracks"].values())
    return {c: round(100 * s.count(c) / len(s), 1) if s else None for c in "CPU"}


def without_photos(out: Path) -> bool:
    """Did a team of this match (out/<match>) have no photo to compare with, or only photos of other events?"""
    f = out / "identity.json"
    c = (json.loads(f.read_text()).get("combined") or {}) if f.exists() else {}
    return c.get("fallback_code") == "no_reference" or "missing" in c or "other_events" in c


def match_key(m: str) -> str:
    """m, when it is a match and not a path: folders named after it are removed and replaced."""
    if not re.fullmatch(r"\d{4}[a-z0-9]+_[a-z0-9]+", m):
        raise SystemExit(f"not a match: {m}")
    return m


def keep_before(before: Path, **folders) -> None:
    """The version before (its folders, by name) is kept once. It has its name only when it is whole: a copy that was cut off is made again, before anything is replaced."""
    if before.exists():
        return
    part = before.with_name(f".{before.name}.part")
    shutil.rmtree(part, ignore_errors=True)
    for name, src in folders.items():
        shutil.copytree(src, part / name, symlinks=True)
    os.replace(part, before)


def replace_folders(pairs: list) -> None:
    """[(new, old)]: every new folder is copied beside the old one first and only then takes its place, so that at any moment each match has a whole folder there or beside it
    (.<match>.old when this was cut off: it goes back, nothing is copied over it)."""
    aside = lambda dst, x: dst.with_name(f".{dst.name}.{x}")      # noqa: E731
    for src, dst in pairs:
        if not src.is_dir():
            raise RuntimeError(f"nothing to put in place: {src}")
        if aside(dst, "old").exists() and not dst.exists():
            os.replace(aside(dst, "old"), dst)
        shutil.rmtree(aside(dst, "new"), ignore_errors=True)
        shutil.copytree(src, aside(dst, "new"), symlinks=True)
    for _, dst in pairs:
        shutil.rmtree(aside(dst, "old"), ignore_errors=True)
        if dst.exists():
            os.replace(dst, aside(dst, "old"))
        os.replace(aside(dst, "new"), dst)
    for _, dst in pairs:
        shutil.rmtree(aside(dst, "old"), ignore_errors=True)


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
    env.setdefault("FRC_VIEWS_CAMERA_POOL", str(data / "out"))      # an alliance view without a camera fit of its own borrows one from the event's other matches: they are not in t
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
    row["no_photos"] = {True: "still", False: ""}[without_photos(t / "out" / m)]
    keep_before(root / "first" / "before" / run / m, **{".": old})
    replace_folders([(t / "out" / m, data / "out" / m), (t / "work" / m, data / "work" / m), (new, old)])      # each folder is replaced whole, the export last
    shutil.rmtree(t)
    return {**row, "result": "ok", "seconds": round(time.time() - t0)}


def main() -> None:
    from frc_vision_scout.batch import match_order_key

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--first", type=int, default=12)
    ap.add_argument("--only-first", action="store_true", help="not the other matches that were named without photos")
    ap.add_argument("--matches", default="", help="only these, with commas")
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
    done, only, named, jobs = {r["match"] for r in rows if r["result"] == "ok"}, set(filter(None, a.events.split(","))), set(filter(None, a.matches.split(","))), []
    for e in q["events"]:
        run = e.get("run") or e["event"]
        if run not in state.get("events_done", {}) or only and e["event"] not in only:
            continue
        ms = sorted((p.name for p in (root / "staged" / run).glob("2026*") if (p / "frames.json").exists()), key=match_order_key)
        ms = [m for i, m in enumerate(ms) if (m in named if named else i < a.first or not a.only_first and without_photos(root / "data" / "out" / m))]
        jobs += [(e, m) for m in ms if m not in done and (root / "data" / "out" / m / "status.json").exists()]
    with ThreadPoolExecutor(a.at_once) as ex:
        new = list(ex.map(lambda j: again(root, q, *j, a.base and a.base.resolve(), a.any_event), jobs))
    rows = [r for r in rows if r["match"] not in {n["match"] for n in new}] + new
    if new:
        table.parent.mkdir(exist_ok=True)
        with open(table, "w", newline="") as fh:
            w = csv.DictWriter(fh, ["match", *(f"{g}_{x}" for x in ("before", "after") for g in "CPU"), "seconds", "no_photos", "result"])
            w.writeheader()
            w.writerows(rows)
    for r in new:
        print(r["match"], "confirmed", r["C_before"], ">", r.get("C_after"), "unknown", r["U_before"], ">", r.get("U_after"), f"{r['seconds']} s", r["result"], "(still a team without any photo)" if r.get("no_photos") else "")
    print(len(new), "matches,", sum(r["result"] != "ok" for r in new), "kept as they were")


if __name__ == "__main__":
    main()
