#!/usr/bin/env python3
"""Bring finished events from the batch PC into data/dashboard/ on this Mac, ready for sync.py.

    .venv/bin/python hosting/add_event.py 2026onwel 2026oncmp      # copy, event files, index
    .venv/bin/python hosting/add_event.py --no-copy 2026onwel      # event files and index only
    .venv/bin/python hosting/add_event.py 2026onham --skip 2026onham_qm15   # leave one match folder uncopied
    .venv/bin/python hosting/add_event.py 2026onosh --from-dir "<NAS share>/.../runs/durham/dashboard" \
        --only 2026onosh_qm54 2026onosh_sf1m1                      # named matches from a folder on this Mac or the NAS
    python3 dashboard/event_zips.py && python3 hosting/sync.py --verify    # then publish (separate step)

For each event key it:
  1. copies that event's match folders (<event>_<match>/frames.json and meta.json, nothing else) from the PC's
     data/dashboard with rsync over ssh. Read only on the PC. FVS_PC is its name in the ssh
     settings; FVS_PC_WAKE a script that wakes it, run if it does not answer. With --from-dir the folders come from one or more folders on this Mac
     (a NAS share, an experiment's output) instead, also read only; --only limits either source to the named
     matches, so an export folder that also holds matches not ready to publish can be used as it is.
  2. writes data/dashboard/tba/<event>.json from The Blue Alliance with the project's own client
     (frc_vision_scout.tba.Client: the key stays in .tba_key on this Mac and is sent only to TBA, never printed).
     The PC has no key, so its copy of that file lacks teams, rankings and component ratings.
  3. works out every event's EPA ratings (frc_vision_scout.epa) into data/dashboard/epa/, after asking The Blue
     Alliance for the season's official results not held yet in data/epa_results/.
  4. rebuilds data/dashboard/index.json (and season.json) with the project's write_index().

Nothing is uploaded here. An event key matches only its own folders: 2026oncmp does not pick up 2026oncmp1_*.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

PC = os.environ.get("FVS_PC") or "frc-pc"
PC_DASH = "frc-match-tracker/data/dashboard/"      # in the home folder there
WAKE = os.environ.get("FVS_PC_WAKE")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8"]
EVENT_RE = re.compile(r"^\d{4}[a-z0-9]{2,12}$")


def pc_awake() -> bool:
    return subprocess.run(SSH + [PC, "true"], capture_output=True).returncode == 0


def copy_events(eks: list[str], dash: Path, skip: list[str] = (), only: list[str] = ()) -> None:
    if not pc_awake():
        if not WAKE:
            sys.exit(f"error: the PC ({PC}) does not answer (FVS_PC: its ssh name, FVS_PC_WAKE: a script that wakes it); nothing copied")
        print("PC does not answer; sending Wake-on-LAN", flush=True)
        wake = Path(WAKE).expanduser()
        if not wake.exists() or subprocess.run([str(wake)]).returncode != 0 or not pc_awake():
            sys.exit("error: the PC did not wake; nothing copied")
    # rsync says nothing of a name it does not find
    if only and subprocess.run(SSH + [PC, "ls " + " ".join(f"{PC_DASH}{mid}/{f}" for mid in only for f in ("meta.json", "frames.json"))], stdout=subprocess.DEVNULL).returncode != 0:
        sys.exit("error: a match named with --only is not on the PC (see above); nothing copied")
    cmd = ["rsync", "-a", "-z", "-e", " ".join(SSH)]
    cmd += [f"--exclude={mid}/" for mid in skip]  # first matching rule wins, so these go before the includes
    for pat in (only or [f"{ek}_*" for ek in eks]):
        cmd += [f"--include={pat}/", f"--include={pat}/frames.json", f"--include={pat}/meta.json"]
    cmd += ["--exclude=*", f"{PC}:{PC_DASH}", str(dash) + "/"]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"error: rsync failed (exit {r.returncode}); nothing else done")


def frames_problem(frames: dict, meta: dict) -> str | None:
    """why these two files are not one export: the page takes the teams from the one and the paths from the other"""
    for k in ("id", "fps", "frames"):
        if frames.get(k) != meta.get(k):
            return f"frames.json has {k} {frames.get(k)!r}, meta.json {meta.get(k)!r}"
    return None


def copy_from_dirs(eks: list[str], dash: Path, dirs: list[str], skip: list[str] = (), only: list[str] = (),
                   replace: bool = False) -> list[str]:
    """Copy match folders (frames.json and meta.json only) from folders on this Mac. Nothing is written to the
    source. Everything is checked before the first file is copied: each wanted match must be in exactly one source
    folder, both files must parse, meta.json must name the folder and its event, and a match folder that is already
    in data/dashboard with different contents stops the run unless --replace is given."""
    found: dict[str, Path] = {}
    problems: list[str] = []
    for d in dirs:
        src = Path(d).expanduser()
        if not src.is_dir():
            sys.exit(f"error: --from-dir {d!r} is not a folder (is the NAS share mounted?); nothing copied")
        for ek in eks:
            for f in sorted(x for x in src.glob(f"{ek}_*") if x.is_dir()):
                if f.name in skip or (only and f.name not in only):
                    continue
                if f.name in found:
                    problems.append(f"{f.name} is in both {found[f.name].parent} and {src}")
                found[f.name] = f
    problems += [f"{mid}: not found in the --from-dir folders" for mid in only if mid not in found]
    if not found and not problems:
        problems.append("no match folders for these events in the --from-dir folders")
    same: list[str] = []
    for mid, f in sorted(found.items()):
        ek, both = mid.split("_", 1)[0], {}
        for name in ("frames.json", "meta.json"):
            try:
                obj = both[name] = json.loads((f / name).read_text())
                if name == "meta.json" and (obj.get("id") != mid or obj.get("event_key") != ek):
                    problems.append(f"{mid}/meta.json says id {obj.get('id')!r}, event {obj.get('event_key')!r}")
            except (OSError, json.JSONDecodeError) as e:
                problems.append(f"{mid}/{name}: {type(e).__name__}")
        if len(both) == 2 and (why := frames_problem(both["frames.json"], both["meta.json"])):
            problems.append(f"{mid}: {why}")
        have = dash / mid
        if have.is_dir():
            try:
                identical = all((have / n).read_bytes() == (f / n).read_bytes() for n in ("frames.json", "meta.json"))
            except OSError:
                identical = False
            if identical:
                same.append(mid)
            elif not replace:
                problems.append(f"{mid} is already in {dash} with different contents (give --replace to overwrite)")
    if problems:
        sys.exit("error: nothing copied:\n  " + "\n  ".join(problems[:30]))
    copied = []
    for mid, f in sorted(found.items()):
        if mid in same:
            continue
        tmp = dash / f".{mid}.tmp-{os.getpid()}"
        tmp.mkdir()
        for name in ("frames.json", "meta.json"):
            shutil.copyfile(f / name, tmp / name)
        if (dash / mid).is_dir():  # only with --replace
            for name in ("frames.json", "meta.json"):
                (tmp / name).replace(dash / mid / name)
            tmp.rmdir()
        else:
            tmp.rename(dash / mid)
        copied.append(mid)
    print(f"copied {len(copied)} match folders from {len(dirs)} folder(s)"
          + (f"; {len(same)} already here and identical" if same else ""))
    return copied


def check_folders(eks: list[str], dash: Path) -> dict[str, int]:
    counts, bad = {}, []
    for ek in eks:
        folders = sorted(d for d in dash.glob(f"{ek}_*") if d.is_dir())
        counts[ek] = len(folders)
        for d in folders:
            both = {}
            for name in ("frames.json", "meta.json"):
                try:
                    obj = both[name] = json.loads((d / name).read_text())
                    if name == "meta.json" and (obj.get("id") != d.name or obj.get("event_key") != ek):
                        bad.append(f"{d.name}/meta.json says id {obj.get('id')!r}, event {obj.get('event_key')!r}")
                except (OSError, json.JSONDecodeError) as e:
                    bad.append(f"{d.name}/{name}: {type(e).__name__}")
            if len(both) == 2 and (why := frames_problem(both["frames.json"], both["meta.json"])):
                bad.append(f"{d.name}: {why}")
    if bad:
        sys.exit("error: these copied files are not usable; index not rebuilt:\n  " + "\n  ".join(bad[:20]))
    return counts


def write_event_files(eks: list[str], offline: bool) -> None:
    from frc_vision_scout import tba as TBA
    from frc_vision_scout.dashboard_export import TBA_DASH_DIR, write_json

    client = TBA.Client(offline=offline)
    TBA_DASH_DIR.mkdir(parents=True, exist_ok=True)
    for ek in eks:
        n0 = len(client.log)
        raw = TBA.fetch_event(client, ek)
        log = client.log[n0:]
        view = TBA.event_view(raw, ek, log, client.key_problem)
        target = TBA_DASH_DIR / f"{ek}.json"
        have = [k for k in ("event", "teams", "matches", "rankings", "coprs") if view.get(k)]
        if not view["ok"] and target.exists():
            print(f"TBA {ek}: {view['status']}; keeping the existing {target.name}")
            continue
        tmp = TBA_DASH_DIR / f".{ek}.json.tmp-{os.getpid()}"
        write_json(tmp, view)
        tmp.replace(target)
        for e in log:
            print(f"  TBA {e['path']}: {e['source']}" + (f" ({e['error']})" if e.get("error") else ""))
        print(f"TBA {ek}: {view['status']}; has {', '.join(have) or 'nothing'}")


def write_ratings(eks: list[str], dash: Path, offline: bool) -> None:
    """data/dashboard/epa/ for the events in the index and for `eks`, which are not in it yet on their first run"""
    from frc_vision_scout import epa

    index = dash / "index.json"
    have = set(json.loads(index.read_text()).get("events") or {}) if index.is_file() else set()
    for year in sorted({int(ek[:4]) for ek in eks}):
        if not offline and (rc := epa.fetch([year])):
            print(f"official results of {year}: the fetch reported problems (exit {rc}); rating with the ones held")
        season, events = epa.rate(year)
        keys = sorted(k for k in have | set(eks) if k.startswith(str(year)))
        per_event, whole = epa.views(year, season, events, keys)
        for name, view in [*per_event.items(), (f"season_{year}", whole)]:
            epa.write_json(dash / epa.DASH_SUBDIR / f"{name}.json", view)
        none = [k for k, v in per_event.items() if not v["ok"]]
        print(f"EPA ratings {year}: {len(per_event)} events, {len(whole['teams'])} teams"
              + (f"; no official results held for {', '.join(none)}" if none else ""))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Copy finished events from the batch PC and rebuild the dashboard index")
    ap.add_argument("events", nargs="+", help="TBA event keys, e.g. 2026onwel")
    ap.add_argument("--no-copy", action="store_true", help="do not contact the PC; use the folders already here")
    ap.add_argument("--tba-offline", action="store_true", help="use the TBA cache in data/tba only, no requests")
    ap.add_argument("--skip", nargs="+", default=[], metavar="MATCH_ID",
                    help="match folders not to copy from the PC (e.g. 2026onham_qm15). A folder already here is "
                         "kept as it is and stays in the index; one that is not here stays out")
    ap.add_argument("--no-epa", "--no-statbotics", dest="no_epa", action="store_true",
                    help="leave the EPA ratings in data/dashboard/epa/ as they are")
    ap.add_argument("--from-dir", nargs="+", default=[], metavar="DIR",
                    help="take the match folders from these folders on this Mac (for example an export folder on "
                         "the NAS) instead of the PC. Read only there")
    ap.add_argument("--only", nargs="+", default=[], metavar="MATCH_ID",
                    help="copy only these match folders; every one must be found. Folders already here are kept")
    ap.add_argument("--replace", action="store_true",
                    help="with --from-dir: overwrite a match folder that is already here with different contents")
    a = ap.parse_args(argv)
    for ek in a.events:
        if not EVENT_RE.match(ek):
            sys.exit(f"error: not an event key: {ek!r}")
    for mid in a.skip + a.only:
        if not re.match(r"^\d{4}[a-z0-9]{2,12}_[a-z0-9]+$", mid):
            sys.exit(f"error: not a match id: {mid!r}")
    for mid in a.only:
        if mid.split("_", 1)[0] not in a.events:
            sys.exit(f"error: --only {mid} is not in the events given ({', '.join(a.events)})")
    if a.no_copy and (a.from_dir or a.only or a.replace):
        sys.exit("error: --no-copy copies nothing, so --from-dir, --only and --replace make no sense with it")
    if a.replace and not a.from_dir:
        sys.exit("error: --replace is only for --from-dir")

    from frc_vision_scout.dashboard_export import DASH_DIR, write_index

    if a.from_dir:
        copy_from_dirs(a.events, DASH_DIR, a.from_dir, a.skip, a.only, a.replace)
    elif not a.no_copy:
        copy_events(a.events, DASH_DIR, a.skip, a.only)
    counts = check_folders(a.events, DASH_DIR)
    for ek, n in counts.items():
        print(f"{ek}: {n} match folders in {DASH_DIR}")
    if not all(counts.values()):
        sys.exit("error: an event has no match folders here; index not rebuilt")
    write_event_files(a.events, a.tba_offline)
    if not a.no_epa:
        # a failure is not fatal: the season build reads whatever files exist and the pages show a dash without ratings
        try:
            write_ratings(a.events, DASH_DIR, a.tba_offline)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"EPA ratings failed ({type(e).__name__}: {e}); carrying on with the ones already here")
    idx = write_index()
    per = {}
    for m in idx["matches"]:
        per[m.get("event_key")] = per.get(m.get("event_key"), 0) + 1
    print(f"index: {len(idx['matches'])} matches, {len(idx['teams'])} teams, events: "
          + ", ".join(f"{k} {v}" for k, v in sorted(per.items(), key=lambda kv: str(kv[0]))))
    print("next: python3 dashboard/event_zips.py, python3 hosting/sync.py --dry-run, then python3 hosting/sync.py --verify")
    return 0


if __name__ == "__main__":
    sys.exit(main())
