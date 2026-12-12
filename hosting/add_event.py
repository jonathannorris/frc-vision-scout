#!/usr/bin/env python3
"""Bring finished events from the batch PC into data/dashboard/ on this Mac, ready for sync.py.

    .venv/bin/python hosting/add_event.py 2026onwel 2026oncmp      # copy, event files, index
    .venv/bin/python hosting/add_event.py --no-copy 2026onwel      # event files and index only
    .venv/bin/python hosting/add_event.py 2026onham --skip 2026onham_qm15   # leave one match folder uncopied
    python3 hosting/sync.py --verify                               # then publish (separate step)

For each event key it:
  1. copies that event's match folders (<event>_<match>/frames.json and meta.json, nothing else) from the PC's
     data/dashboard with rsync over ssh. Read only on the PC. The PC is woken with the steammachine skill's
     `wake` script if it does not answer.
  2. writes data/dashboard/tba/<event>.json from The Blue Alliance with the project's own client
     (frc_vision_scout.tba.Client: the key stays in .tba_key on this Mac and is sent only to TBA, never printed).
     The PC has no key, so its copy of that file lacks teams, rankings and component ratings.
  3. fetches the events' public Statbotics ratings (frc_vision_scout.statbotics fetch) into data/dashboard/statbotics/.
  4. rebuilds data/dashboard/index.json (and season.json) with the project's write_index().

Nothing is uploaded here. An event key matches only its own folders: 2026oncmp does not pick up 2026oncmp1_*.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

PC = "steammachine"
PC_DASH = "/home/deck/frc-match-tracker/data/dashboard/"
WAKE = Path.home() / ".claude/skills/steammachine/wake"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8"]
EVENT_RE = re.compile(r"^\d{4}[a-z0-9]{2,12}$")


def pc_awake() -> bool:
    return subprocess.run(SSH + [PC, "true"], capture_output=True).returncode == 0


def copy_events(eks: list[str], dash: Path, skip: list[str] = ()) -> None:
    if not pc_awake():
        print("PC does not answer; sending Wake-on-LAN", flush=True)
        if not WAKE.exists() or subprocess.run([str(WAKE)]).returncode != 0 or not pc_awake():
            sys.exit("error: the PC did not wake; nothing copied")
    cmd = ["rsync", "-a", "-z", "-e", " ".join(SSH)]
    cmd += [f"--exclude={mid}/" for mid in skip]  # first matching rule wins, so these go before the includes
    for ek in eks:
        cmd += [f"--include={ek}_*/", f"--include={ek}_*/frames.json", f"--include={ek}_*/meta.json"]
    cmd += ["--exclude=*", f"{PC}:{PC_DASH}", str(dash) + "/"]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"error: rsync failed (exit {r.returncode}); nothing else done")


def check_folders(eks: list[str], dash: Path) -> dict[str, int]:
    counts, bad = {}, []
    for ek in eks:
        folders = sorted(d for d in dash.glob(f"{ek}_*") if d.is_dir())
        counts[ek] = len(folders)
        for d in folders:
            for name in ("frames.json", "meta.json"):
                try:
                    obj = json.loads((d / name).read_text())
                    if name == "meta.json" and (obj.get("id") != d.name or obj.get("event_key") != ek):
                        bad.append(f"{d.name}/meta.json says id {obj.get('id')!r}, event {obj.get('event_key')!r}")
                except (OSError, json.JSONDecodeError) as e:
                    bad.append(f"{d.name}/{name}: {type(e).__name__}")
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Copy finished events from the batch PC and rebuild the dashboard index")
    ap.add_argument("events", nargs="+", help="TBA event keys, e.g. 2026onwel")
    ap.add_argument("--no-copy", action="store_true", help="do not contact the PC; use the folders already here")
    ap.add_argument("--tba-offline", action="store_true", help="use the TBA cache in data/tba only, no requests")
    ap.add_argument("--skip", nargs="+", default=[], metavar="MATCH_ID",
                    help="match folders not to copy from the PC (e.g. 2026onham_qm15). A folder already here is "
                         "kept as it is and stays in the index; one that is not here stays out")
    ap.add_argument("--no-statbotics", action="store_true", help="do not fetch Statbotics ratings for these events")
    a = ap.parse_args(argv)
    for ek in a.events:
        if not EVENT_RE.match(ek):
            sys.exit(f"error: not an event key: {ek!r}")
    for mid in a.skip:
        if not re.match(r"^\d{4}[a-z0-9]{2,12}_[a-z0-9]+$", mid):
            sys.exit(f"error: not a match id: {mid!r}")

    from frc_vision_scout.dashboard_export import DASH_DIR, write_index

    if not a.no_copy:
        copy_events(a.events, DASH_DIR, a.skip)
    counts = check_folders(a.events, DASH_DIR)
    for ek, n in counts.items():
        print(f"{ek}: {n} match folders in {DASH_DIR}")
    if not all(counts.values()):
        sys.exit("error: an event has no match folders here; index not rebuilt")
    write_event_files(a.events, a.tba_offline)
    if not a.no_statbotics:
        # public ratings for the home page (no key; cached a day in data/statbotics/). A failure is not fatal: the
        # season build reads whatever files exist and the page shows a dash for teams without ratings.
        try:
            from frc_vision_scout import statbotics
            rc = statbotics.fetch(list(a.events))
            if rc:
                print(f"Statbotics fetch reported problems (exit {rc}); carrying on without the missing ratings")
        except Exception as e:  # noqa: BLE001
            print(f"Statbotics fetch failed ({type(e).__name__}: {e}); carrying on without it")
    idx = write_index()
    per = {}
    for m in idx["matches"]:
        per[m.get("event_key")] = per.get(m.get("event_key"), 0) + 1
    print(f"index: {len(idx['matches'])} matches, {len(idx['teams'])} teams, events: "
          + ", ".join(f"{k} {v}" for k, v in sorted(per.items(), key=lambda kv: str(kv[0]))))
    print("next: python3 hosting/sync.py --dry-run, then python3 hosting/sync.py --verify")
    return 0


if __name__ == "__main__":
    sys.exit(main())
