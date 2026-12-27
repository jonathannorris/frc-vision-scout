"""Export the robot photo library to the dashboard's "Training data: robot photos" page (#/training).

    uv run python -m frc_vision_scout.dashboard_library LIBRARY [--approvals CSV] [--exclude CSV --exclude-map CSV]
                                                    [--coverage CSV] [--out DIR] [--check]

    # experiment 16's library, as published on 2026-12-11 (converted on the PC, which has every PNG):
    uv run python -m frc_vision_scout.dashboard_library data/work/exp16_library_20261211/library \\
        --exclude data/work/exp16_library_20261211/tables/audit_claude.csv \\
        --exclude-map data/work/exp16_library_20261211/tables/audit_teams.csv \\
        --coverage data/work/exp16_library_20261211/tables/lib_coverage.csv
    # then rebuild the index so the page asks for the new version: write_index() (or any full export)
    uv run python -c "from frc_vision_scout.dashboard_export import write_index; write_index()"

The library (LIBRARY, a folder) is the reference a vision model compares against when the tracker may have swapped
two robots: up to 12 clear field-view crops of each team at each event. Its photos were chosen by the software's
bumper reads; nobody has approved them unless an approvals file says a Claude agent did.

Reads (read only):
  LIBRARY/index.csv       one row per photo: event, team, match, frame, time_s, bumper, ..., file, ..., cut, and in
                          library v2 a `source` column (reader = chosen by the software's bumper reads, vision_check =
                          read by a vision model; missing = reader). Rows whose `cut` is not "ok" are left out.
  LIBRARY/<file>          the PNG crops (<event>/<team>/<match>_f<frame>.png)
  --approvals CSV         optional; columns file,status,rule,ref_file,checked_by,checked_on,note (APPROVAL_COLUMNS)
                            file        the photo, as index.csv `file` (e.g. 2026onbar/188/2026onbar_qm1_f1597.png)
                            status      approved | rejected | unchecked
                            rule        number_visible | matches_photo | (empty)   (approved rows need one)
                            ref_file    for matches_photo: the approved photo it was matched to (same form as file)
                            checked_by  who checked it, a model name such as "Claude Sonnet agent"
                            checked_on  date, YYYY-MM-DD
                            note        short free text
                          Without the file every photo is "unchecked". Bad rows are reported and count as unchecked.
  --exclude CSV           optional, repeatable: photos to leave out. Either a `file` column, or sheet,event,team,photo
                          (an audit-sheet finding, e.g. tables/audit_claude.csv) resolved through --exclude-map
                          (sheet,event,team,n,file, e.g. tables/audit_teams.csv). `finding` / `reason` = the reason.
  --coverage CSV          optional: event,team,photos for every team at every event, so teams with no photo get an
                          empty row on the page (tables/lib_coverage.csv).

Writes OUT (default data/dashboard/library/; built in a temporary folder beside it and swapped in, so the page never
sees half an export; the previous export is replaced, or moved into --backup DIR, kept outside data/dashboard):
  index.json              generated_at, version (hash of the content), counts (photos, bytes, events, teams, teams
                          with no photo, photos left out and why, missing PNGs), status and source counts, and per
                          event {file, version, photos, teams, teams_4plus, teams_1_3, teams_0, status, source}
  <event>.json            event, version, teams [{team, photos [{file, img, v, w, h, match, frame, t, bumper, slot,
                          speed_mps, other_m, det_conf, margin, source, status, rule, ref, by, on, note}]}], sorted by
                          team number; teams with no photo have an empty list
  <event>/<team>/<match>_f<frame>.jpg
                          JPEG copies (quality --quality, default 85; never upscaled; --max-px N scales larger crops
                          down to N px). `v` in the JSON is a hash of the JPEG's bytes: the page asks for
                          <img>?v=<v>, so a cached copy of an unchanged photo stays valid.
  Metres and m/s, like every exported file; the page converts to feet and ft/s.

Re-running: an existing JPEG in OUT is reused when its PNG is missing or not newer than it (so the approvals can be
re-applied on a machine that has only some of the PNGs); --force converts every photo again. A photo with neither a
PNG nor an earlier JPEG stops the export (listed), unless --allow-missing (then it is left out and counted).
--check reads and validates everything and prints the summary, writing nothing.

index.json of the dashboard names this export's version (write_index(): "library": {"file", "version"}), so rebuild
the index after an export (any full dashboard_export run does it too). No private details are written: no paths
outside the library, no machine or person names. Standard library, plus Pillow for the conversion only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

try:
    from .config import PROJECT_ROOT
except ImportError:  # run as a plain script (e.g. a copy on the batch PC)
    PROJECT_ROOT = Path(__file__).resolve().parents[2]

DASH_DIR = Path(os.environ.get("FRC_DASH_DIR") or PROJECT_ROOT / "data" / "dashboard")
OUT_NAME = "library"
APPROVAL_COLUMNS = ("file", "status", "rule", "ref_file", "checked_by", "checked_on", "note")
STATUSES = ("approved", "rejected", "unchecked")
RULES = ("number_visible", "matches_photo", "")
SOURCES = ("reader", "vision_check")
EVENT_RE = re.compile(r"^\d{4}[a-z0-9]{1,24}$")
TEAM_RE = re.compile(r"^\d{1,5}$")
FILE_RE = re.compile(r"^(\d{4}[a-z0-9]{1,24})/(\d{1,5})/([A-Za-z0-9_]+_f\d{1,6})\.png$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
NOTE_MAX = 300


class LibraryError(Exception):
    pass


def _f(s: str | None, nd: int) -> float | None:
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return round(v, nd) if v == v and abs(v) != float("inf") else None


def _i(s: str | None) -> int | None:
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def norm_file(s: str | None) -> str:
    return (s or "").strip().replace("\\", "/").lstrip("./") if s else ""


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def content_hash(obj) -> str:
    body = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha1(body.encode()).hexdigest()[:12]


def write_json(path: Path, obj) -> int:
    data = json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()
    path.write_bytes(data)
    return len(data)


# ------------------------------------------------------------------------------------------------ inputs
def read_library(lib: Path, log: list[str]) -> list[dict]:
    rows = read_csv(lib / "index.csv")
    if not rows:
        raise LibraryError(f"{lib / 'index.csv'}: no rows")
    need = ("event", "team", "match", "frame", "file")
    miss = [c for c in need if c not in rows[0]]
    if miss:
        raise LibraryError(f"{lib / 'index.csv'}: missing columns {miss}")
    photos, seen, bad = [], set(), 0
    for r in rows:
        if (r.get("cut") or "ok") != "ok":
            continue
        f = norm_file(r["file"])
        m = FILE_RE.match(f)
        if not m or m.group(1) != r["event"] or m.group(2) != str(r["team"]).strip() or not EVENT_RE.match(r["event"]):
            bad += 1
            continue
        if f in seen:
            log.append(f"index.csv: {f} listed twice; the first row is used")
            continue
        seen.add(f)
        src = (r.get("source") or "reader").strip() or "reader"
        if src not in SOURCES:
            log.append(f"index.csv: {f}: unknown source {src!r}, shown as reader")
            src = "reader"
        bumper = (r.get("bumper") or "").strip().lower()
        photos.append({
            "file": f, "event": r["event"], "team": str(r["team"]).strip(),
            "img": f"{m.group(1)}/{m.group(2)}/{m.group(3)}.jpg",
            "match": r["match"].strip(), "frame": _i(r["frame"]), "t": _f(r.get("time_s"), 2),
            "bumper": bumper if bumper in ("red", "blue") else None, "slot": (r.get("slot") or "").strip() or None,
            "speed_mps": _f(r.get("speed_mps"), 3), "other_m": _f(r.get("min_other_m"), 2),
            "det_conf": _f(r.get("det_conf"), 3), "margin": _f(r.get("margin"), 2), "source": src,
        })
    if bad:
        log.append(f"index.csv: {bad} rows with a malformed event / team / file were left out")
    return photos


def read_excludes(paths: list[Path], map_path: Path | None, log: list[str]) -> dict[str, str]:
    """file -> reason"""
    out: dict[str, str] = {}
    amap = {}
    if map_path:
        for r in read_csv(map_path):
            key = (r.get("sheet", ""), r.get("event", ""), str(r.get("team", "")).strip(), str(r.get("n", "")).strip())
            if r.get("file"):
                amap[key] = norm_file(r["file"])
    for p in paths:
        rows = read_csv(p)
        for r in rows:
            reason = (r.get("finding") or r.get("reason") or "excluded").strip() or "excluded"
            if r.get("file"):
                out[norm_file(r["file"])] = reason
                continue
            key = (r.get("sheet", ""), r.get("event", ""), str(r.get("team", "")).strip(), str(r.get("photo", "")).strip())
            f = amap.get(key)
            if not f:
                raise LibraryError(f"{p.name}: cannot resolve {key} to a file (give --exclude-map with sheet,event,team,n,file)")
            out[f] = reason
    return out


def read_approvals(path: Path, log: list[str]) -> tuple[dict[str, dict], dict]:
    rows = read_csv(path)
    stat = {"file": path.name, "rows": len(rows), "invalid": 0, "unknown_file": 0, "duplicates": 0}
    if rows and not {"file", "status"} <= set(rows[0]):
        raise LibraryError(f"{path}: needs at least the columns file,status (expected {','.join(APPROVAL_COLUMNS)})")
    out: dict[str, dict] = {}
    for k, r in enumerate(rows, start=2):
        f = norm_file(r.get("file"))
        st = (r.get("status") or "").strip().lower()
        rule = (r.get("rule") or "").strip().lower()
        ref = norm_file(r.get("ref_file"))
        by = (r.get("checked_by") or "").strip()[:80]
        on = (r.get("checked_on") or "").strip()[:25]
        note = re.sub(r"\s+", " ", (r.get("note") or "").strip())[:NOTE_MAX]
        why = None
        if not FILE_RE.match(f):
            why = f"file {f!r} is not <event>/<team>/<match>_f<frame>.png"
        elif st not in STATUSES:
            why = f"status {st!r} not in {'|'.join(STATUSES)}"
        elif rule not in RULES:
            why = f"rule {rule!r} not in number_visible|matches_photo|(empty)"
        elif st == "approved" and not rule:
            why = "approved without a rule (number_visible or matches_photo)"
        elif rule == "matches_photo" and not FILE_RE.match(ref):
            why = "matches_photo without a valid ref_file"
        elif on and not DATE_RE.match(on):
            why = f"checked_on {on!r} is not a date (YYYY-MM-DD)"
        if why:
            stat["invalid"] += 1
            log.append(f"approvals line {k}: {why}; counted as unchecked")
            continue
        if f in out:
            stat["duplicates"] += 1
            log.append(f"approvals line {k}: {f} appears again; this later row is used")
        out[f] = {"status": st, "rule": rule or None, "ref": ref or None, "by": by or None, "on": on or None,
                  "note": note or None}
    return out, stat


# ------------------------------------------------------------------------------------------------ images
def _convert(job: tuple[str, str, int, int]) -> tuple[str, int, int, str, int]:
    """PNG -> JPEG; returns (dst, w, h, hash, bytes). Runs in a worker process."""
    from PIL import Image
    src, dst, quality, max_px = job
    with Image.open(src) as im:
        im = im.convert("RGB")
        w, h = im.size
        if max_px and max(w, h) > max_px:   # only ever smaller, never upscaled
            s = max_px / max(w, h)
            im = im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "JPEG", quality=quality, optimize=True)
        w, h = im.size
    data = Path(dst).read_bytes()
    return dst, w, h, hashlib.sha1(data).hexdigest()[:10], len(data)


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """width, height from a JPEG's SOF marker (no decoding)"""
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        mk = data[i + 1]
        ln = int.from_bytes(data[i + 2:i + 4], "big")
        if mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + ln
    return None


# ------------------------------------------------------------------------------------------------ export
def check_out(lib: Path, out: Path, backup: Path | None = None) -> None:
    """The folder at `out` is replaced as a whole and what was there is deleted: so it must be an earlier export (or nothing), and never lie in, on or
    around the library, whose PNGs exist only once."""
    a, b = lib.resolve(), out.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise LibraryError(f"--out {out} and the library {lib} are the same folder or lie in one another: the export would replace the photos themselves")
    if backup and (b == backup.resolve() or b in backup.resolve().parents):
        raise LibraryError(f"--backup {backup} lies in {out}, which is replaced")
    if not out.exists() or (out.is_dir() and not any(x.name != ".DS_Store" for x in out.iterdir())):
        return
    try:
        old = json.loads((out / "index.json").read_text())
        ours = {"library", "counts", "events", "jpeg"} <= set(old)
    except (OSError, ValueError, TypeError):
        ours = False
    if not ours or (out / "index.csv").exists():
        raise LibraryError(f"{out} is there and is no earlier export of this program: it would be deleted; give another --out")


def build(lib: Path, approvals: Path | None, excludes: list[Path], exclude_map: Path | None, coverage: Path | None,
          out: Path, quality: int, max_px: int, workers: int, force: bool, allow_missing: bool, check: bool,
          backup: Path | None = None) -> dict:
    t0 = time.time()
    check_out(lib, out, backup)
    log: list[str] = []
    photos = read_library(lib, log)
    excl = read_excludes(excludes, exclude_map, log)
    lib_files = {p["file"] for p in photos}
    for f in sorted(set(excl) - lib_files):
        log.append(f"exclude: {f} is not in this library (nothing to leave out)")
    reasons: dict[str, int] = {}
    kept = []
    for p in photos:
        if p["file"] in excl:
            reasons[excl[p["file"]]] = reasons.get(excl[p["file"]], 0) + 1
        else:
            kept.append(p)
    n_excluded = len(photos) - len(kept)

    appr, astat = ({}, None)
    if approvals:
        appr, astat = read_approvals(approvals, log)
    kept_files = {p["file"] for p in kept}
    for f in appr:
        if f not in kept_files:
            astat["unknown_file"] += 1
            log.append(f"approvals: {f} is not an exported photo ({'left out' if f in excl else 'not in the library'}); ignored")
    approved = {f for f, a in appr.items() if a["status"] == "approved" and f in kept_files}
    for p in kept:
        a = appr.get(p["file"])
        p.update(a if a else {"status": "unchecked", "rule": None, "ref": None, "by": None, "on": None, "note": None})
        if p["rule"] == "matches_photo" and p["status"] == "approved" and p["ref"] not in approved:
            log.append(f"approvals: {p['file']} is matched to {p['ref']}, which is not an approved exported photo")

    # ---- images: reuse or convert
    old_out = out
    jobs, reuse, missing = [], [], []
    for p in kept:
        png, old = lib / p["file"], old_out / p["img"]
        png_ok = png.is_file()
        if not force and old.is_file() and (not png_ok or png.stat().st_mtime <= old.stat().st_mtime):
            reuse.append(p)
        elif png_ok:
            jobs.append(p)
        else:
            missing.append(p)
    if missing and not allow_missing:
        raise LibraryError(f"{len(missing)} photos have no PNG in {lib} and no earlier JPEG in {out}, e.g. "
                           + ", ".join(p["file"] for p in missing[:5]) + " (convert where the PNGs are, or --allow-missing)")
    if missing:
        log.append(f"{len(missing)} photos left out: no PNG and no earlier JPEG (--allow-missing)")
        gone = {p["file"] for p in missing}
        kept = [p for p in kept if p["file"] not in gone]

    summary = {"photos": len(kept), "excluded": n_excluded, "convert": len(jobs), "reuse": len(reuse),
               "missing": len(missing)}
    if check:
        return {"check": True, "summary": summary, "log": log, "approvals": astat, "excluded_reasons": reasons}

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.parent / f".{out.name}.tmp-{os.getpid()}"
    if tmp.exists():
        raise LibraryError(f"{tmp} exists (an interrupted run?); move it away first")
    tmp.mkdir()
    nbytes = 0
    for p in reuse:
        dst = tmp / p["img"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old_out / p["img"], dst)
        data = dst.read_bytes()
        wh = _jpeg_size(data) or (None, None)
        p["w"], p["h"], p["v"] = wh[0], wh[1], hashlib.sha1(data).hexdigest()[:10]
        nbytes += len(data)
    if jobs:
        args = [(str(lib / p["file"]), str(tmp / p["img"]), quality, max_px) for p in jobs]
        by_dst = {str(tmp / p["img"]): p for p in jobs}
        with ProcessPoolExecutor(max_workers=max(1, workers)) as ex:
            for k, (dst, w, h, hv, nb) in enumerate(ex.map(_convert, args, chunksize=16), start=1):
                p = by_dst[dst]
                p["w"], p["h"], p["v"] = w, h, hv
                nbytes += nb
                if k % 500 == 0:
                    print(f"  converted {k}/{len(jobs)}", flush=True)

    # ---- JSON: one file per event, plus the library index
    teams_by_event: dict[str, dict[str, list]] = {}
    for p in kept:
        teams_by_event.setdefault(p["event"], {}).setdefault(p["team"], []).append(p)
    if coverage:
        for r in read_csv(coverage):
            ev, tm = (r.get("event") or "").strip(), str(r.get("team") or "").strip()
            if EVENT_RE.match(ev) and TEAM_RE.match(tm):
                teams_by_event.setdefault(ev, {}).setdefault(tm, [])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    keys = ("file", "img", "v", "w", "h", "match", "frame", "t", "bumper", "slot", "speed_mps", "other_m", "det_conf",
            "margin", "source", "status", "rule", "ref", "by", "on", "note")
    events = {}
    tot_status: dict[str, int] = {}
    tot_source: dict[str, int] = {}
    for ev in sorted(teams_by_event):
        tl = []
        for tm in sorted(teams_by_event[ev], key=int):
            ph = sorted(teams_by_event[ev][tm], key=lambda p: (p["match"], p["frame"] or 0))
            tl.append({"team": tm, "photos": [{k: p.get(k) for k in keys} for p in ph]})
        body = {"event": ev, "teams": tl}
        ver = content_hash(body)
        doc = {"event": ev, "generated_at": now, "version": ver, "teams": tl}
        nb = write_json(tmp / f"{ev}.json", doc)
        st: dict[str, int] = {}
        so: dict[str, int] = {}
        for t in tl:
            for p in t["photos"]:
                s = p["status"] if p["status"] != "approved" else f"approved_{p['rule'] or 'other'}"
                st[s] = st.get(s, 0) + 1
                so[p["source"]] = so.get(p["source"], 0) + 1
        for k, v in st.items():
            tot_status[k] = tot_status.get(k, 0) + v
        for k, v in so.items():
            tot_source[k] = tot_source.get(k, 0) + v
        n = [len(t["photos"]) for t in tl]
        events[ev] = {"file": f"{ev}.json", "version": ver, "bytes": nb, "photos": sum(n), "teams": len(tl),
                      "teams_4plus": sum(x >= 4 for x in n), "teams_1_3": sum(1 <= x <= 3 for x in n),
                      "teams_0": sum(x == 0 for x in n), "status": st, "source": so}
    counts = {"photos": len(kept), "jpeg_bytes": nbytes, "events": len(events),
              "teams": sum(e["teams"] for e in events.values()),
              "teams_0": sum(e["teams_0"] for e in events.values()),
              "excluded": n_excluded, "excluded_reasons": reasons, "missing": len(missing)}
    body = {"library": lib.parent.name if lib.name == "library" else lib.name, "counts": counts,
            "status": tot_status, "source": tot_source, "events": events,
            "approvals": {k: v for k, v in astat.items()} if astat else None,
            "jpeg": {"quality": quality, "max_px": max_px or None}}
    idx = {"generated_at": now, "version": content_hash(body), **body}
    write_json(tmp / "index.json", idx)
    # swap in (as dashboard_export.swap_in): the previous export is replaced as a whole; with --backup it is moved
    # there (<backup>/<name>_<UTC time>) instead of deleted
    old = out.with_name(f".{out.name}.old-{os.getpid()}")
    if out.exists():
        out.rename(old)
    tmp.rename(out)
    if old.exists():
        if backup:
            backup.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old), str(backup / f"{out.name}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"))
        else:
            shutil.rmtree(old)
    return {"check": False, "summary": summary, "log": log, "index": idx, "seconds": round(time.time() - t0, 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("library", type=Path, help="library folder with index.csv and <event>/<team>/*.png")
    ap.add_argument("--approvals", type=Path, help="approvals CSV (" + ",".join(APPROVAL_COLUMNS) + ")")
    ap.add_argument("--exclude", type=Path, action="append", default=[],
                    help="CSV of photos to leave out (file column, or sheet,event,team,photo with --exclude-map)")
    ap.add_argument("--exclude-map", type=Path, help="sheet,event,team,n,file table for --exclude rows given by sheet")
    ap.add_argument("--coverage", type=Path, help="event,team,photos table: teams with no photo still get a row")
    ap.add_argument("--out", type=Path, default=DASH_DIR / OUT_NAME, help="output folder (default data/dashboard/library)")
    ap.add_argument("--quality", type=int, default=85, help="JPEG quality (default 85)")
    ap.add_argument("--max-px", type=int, default=0, help="scale crops larger than this down (default 0 = keep size)")
    ap.add_argument("--workers", type=int, default=3, help="conversion processes (default 3)")
    ap.add_argument("--force", action="store_true", help="convert every photo again (no reuse of earlier JPEGs)")
    ap.add_argument("--allow-missing", action="store_true", help="leave out photos with no PNG and no earlier JPEG")
    ap.add_argument("--check", action="store_true", help="read and validate, print the summary, write nothing")
    ap.add_argument("--backup", type=Path, help="move the previous export into this folder instead of deleting it "
                    "(keep it outside data/dashboard)")
    a = ap.parse_args(argv)
    if not (a.library / "index.csv").is_file():
        print(f"no index.csv in {a.library}", file=sys.stderr)
        return 2
    if not a.exclude:
        print("note: no --exclude given: every photo in index.csv is exported", flush=True)
    try:
        r = build(a.library, a.approvals, a.exclude, a.exclude_map, a.coverage, a.out, a.quality, a.max_px,
                  a.workers, a.force, a.allow_missing, a.check, a.backup)
    except LibraryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for line in r["log"]:
        print(f"  {line}", flush=True)
    s = r["summary"]
    print(f"photos {s['photos']} (left out {s['excluded']}; convert {s['convert']}, reuse {s['reuse']}, "
          f"missing {s['missing']})", flush=True)
    if r["check"]:
        print(f"check only, nothing written; left out: {r['excluded_reasons']}; approvals: {r['approvals']}")
        return 0
    c = r["index"]["counts"]
    print(f"{c['events']} events, {c['teams']} event-teams ({c['teams_0']} with no photo), "
          f"{c['jpeg_bytes'] / 1e6:.1f} MB of JPEG, status {r['index']['status']}, source {r['index']['source']}, "
          f"version {r['index']['version']}, {r['seconds']} s -> {a.out}")
    print("next: rebuild the dashboard index so the page asks for this version (dashboard_export.write_index())")
    return 0


if __name__ == "__main__":
    sys.exit(main())
