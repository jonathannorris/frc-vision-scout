"""Season robot types for the match page's 3D field view -> data/dashboard/replay3d/team_types.json.

    uv run python -m frc_vision_scout.dashboard_replay3d            # check, write the file, then rebuild index.json
    uv run python -m frc_vision_scout.dashboard_replay3d --check    # check and print; write nothing
    uv run python -m frc_vision_scout.dashboard_replay3d --no-index # write the file only (index.json keeps its old entry)

The 3D replay (experiments/replay3d/, copied into dashboard/js/replay3d/ by dashboard/copy_replay3d.py) draws each
robot as "tall" or "low" (fits under the trench). Which teams are low is inferred over the whole season by the
replay's own build script, which reads data/dashboard read-only and writes experiments/replay3d/data/team_types.json:

    python3 experiments/replay3d/build_data.py --team-types   # rescan, 2 minutes for 4,375 matches

This module publishes that file with the site: it checks it (an object with "teams": {team: {"type": "tall" | "low",
...}}), adds "version" (a hash of the content, the first 12 hex digits of SHA-1 over the sorted, compact JSON, as for
season.json) and "generated_at", and writes data/dashboard/replay3d/team_types.json (temporary file + rename). Every
other key is copied unchanged. write_index() (dashboard_export.py) then adds
"team_types": {"file": "replay3d/team_types.json", "version"} to index.json, and the page asks for
data/replay3d/team_types.json?v=<version>; an unchanged source keeps its version and URL. Without the file the 3D view
still works and draws every robot as tall.

Run both after every added event: a team that is not in the file is drawn tall.

Standard library only (write_index() is imported only when the index is rebuilt). About 103 kB for 1,470 teams.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import PROJECT_ROOT

DASH_DIR = Path(os.environ.get("FRC_DASH_DIR") or PROJECT_ROOT / "data" / "dashboard")  # as dashboard_export.py
SRC = PROJECT_ROOT / "experiments" / "replay3d" / "data" / "team_types.json"
OUT_NAME = "replay3d/team_types.json"
TYPES = ("tall", "low")


def check(body: object) -> list[str]:
    """problems with a team_types object (empty list = fine)"""
    if not isinstance(body, dict):
        return ["not a JSON object"]
    teams = body.get("teams")
    if not isinstance(teams, dict) or not teams:
        return ['no "teams" object, or it is empty']
    bad = [str(t) for t, v in teams.items() if not (isinstance(v, dict) and v.get("type") in TYPES)]
    if bad:
        return [f'{len(bad)} team(s) without a type "tall" or "low": {", ".join(bad[:10])}']
    return []


def version_of(body: dict) -> str:
    core = {k: v for k, v in body.items() if k not in ("generated_at", "version")}
    return hashlib.sha1(json.dumps(core, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12]


def build(src: Path = SRC) -> dict:
    body = json.loads(Path(src).read_text())
    problems = check(body)
    if problems:
        raise ValueError(f"{src}: " + "; ".join(problems))
    core = {k: v for k, v in body.items() if k not in ("generated_at", "version")}
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "version": version_of(core),
            **core}


def write_team_types(src: Path = SRC, dash_dir: Path = DASH_DIR) -> dict:
    """write <dash_dir>/replay3d/team_types.json; returns {"file", "version", "bytes", "teams", "unchanged"}"""
    out = build(src)
    final = dash_dir / OUT_NAME
    try:
        unchanged = json.loads(final.read_text()).get("version") == out["version"]
    except (OSError, json.JSONDecodeError):
        unchanged = False
    final.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(out, separators=(",", ":"), allow_nan=False).encode()
    tmp = final.with_name(f".{final.name}.tmp-{os.getpid()}")
    tmp.write_bytes(data)
    tmp.replace(final)
    return {"file": OUT_NAME, "version": out["version"], "bytes": len(data), "teams": len(out["teams"]),
            "unchanged": unchanged}


def index_entry(dash_dir: Path = DASH_DIR) -> dict | None:
    """{"file", "version"} for index.json, or None when the file is missing or unreadable (used by write_index)"""
    p = dash_dir / OUT_NAME
    if not p.is_file():
        return None
    try:
        v = json.loads(p.read_text()).get("version")
    except (OSError, json.JSONDecodeError) as e:
        print(f"{OUT_NAME} unreadable ({e}); the index is written without it", flush=True)
        return None
    return {"file": OUT_NAME, "version": v} if v else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", type=Path, default=SRC, help=f"team_types.json to publish (default: {SRC})")
    ap.add_argument("--check", action="store_true", help="check the source and print; write nothing")
    ap.add_argument("--no-index", action="store_true", help="do not rebuild index.json afterwards")
    a = ap.parse_args(argv)
    if not a.src.is_file():
        print(f"no {a.src}; build it with: python3 experiments/replay3d/build_data.py --team-types",
              file=sys.stderr)
        return 1
    try:
        out = build(a.src)
    except (ValueError, json.JSONDecodeError) as e:
        print(f"not published: {e}", file=sys.stderr)
        return 1
    kinds = {t: sum(1 for v in out["teams"].values() if v["type"] == t) for t in TYPES}
    print(f"{a.src}: {len(out['teams'])} teams ({kinds['low']} low, {kinds['tall']} tall), version {out['version']}")
    if a.check:
        return 0
    r = write_team_types(a.src)
    print(f"{'unchanged' if r['unchanged'] else 'written'}: {DASH_DIR / r['file']} ({r['bytes']} B, version {r['version']})")
    if not a.no_index:
        from .dashboard_export import write_index  # loads field_geometry (numpy)

        idx = write_index()
        print(f"index.json rebuilt: team_types {idx.get('team_types')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
