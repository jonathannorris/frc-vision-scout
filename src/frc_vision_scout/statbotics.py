"""Statbotics (statbotics.io) EPA ratings for the dashboard's home page: fetched on this Mac, shipped as data files.

    uv run python -m frc_vision_scout.statbotics fetch                  # every event in data/dashboard/index.json
    uv run python -m frc_vision_scout.statbotics fetch 2026onham2       # just these events (the season file is rebuilt
                                                                        # for the teams of every event already fetched)
    uv run python -m frc_vision_scout.statbotics fetch --force          # ignore the one-day cache
    uv run python -m frc_vision_scout.statbotics show 2026onwel         # print a stored event file's teams, no network

Run it explicitly (never by the exporter): the page cannot fetch from statbotics.io (the site's Content-Security-Policy
allows only its own files), and write_index() / build_season() must never touch the network. After a fetch, rebuild
the index (write_index(), i.e. any dashboard_export run) so season.json picks the ratings up and gets a new version.

EPA ("Expected Points Added") is Statbotics' rating: a team's estimated contribution to its alliance's official score,
updated after every match from official match results (not from this project's video tracking). Public API v3, no
key: https://api.statbotics.io/v3 (docs https://www.statbotics.io/docs/rest).

Requests (one at a time, MIN_INTERVAL_S apart, TIMEOUT_S, a generic User-Agent, nothing else sent):
  per event  GET /v3/event/<key>                      (does Statbotics know the event?)
             GET /v3/team_events?event=<key>&limit=1000   (one record per team at the event)
  season     GET /v3/team_years?year=<year>&district=ont&limit=1000   (every Ontario team, one request)
             GET /v3/team_year/<team>/<year>           (only for event teams outside that list, at most MAX_TEAM_YEARS)
Raw responses are cached in data/statbotics/ (not published) for CACHE_MAX_AGE_S (one day); --force refetches.

Written (published with the site, so public rating data only: no paths, headers or machine details):
  data/dashboard/statbotics/<event>.json
     {source, event, ok, status, fetched_at, name, event_status, teams: {team: T}}   (ok false + status when missing)
     T = {epa, auto, tele, fuel, rank, of, n}
       epa   epa.total_points: EPA at the end of the event (points per match the team adds to its alliance's score;
             includes tower / climb points, which this project does not show separately)
       auto  epa.breakdown.auto_fuel      (auto fuel points = balls; no tower)
       tele  epa.breakdown.teleop_fuel    (fuel points after auto: transition, shifts and the endgame period)
       fuel  epa.breakdown.total_fuel     (auto + tele)
       rank  position by epa among the event's teams in Statbotics (1 = highest), of = how many; computed here
       n     matches counted by Statbotics at the event (record.total.count)
  data/dashboard/statbotics/season_<year>.json
     {source, year, ok, status, fetched_at, teams: {team: S}}   for the teams of every fetched event
     S = T's epa / auto / tele / fuel from the team's season record (team_year: Statbotics' current EPA, i.e. after
         its last match of the year) plus rank_w / of_w (world), rank_d / of_d / district (its district; null for
         a team in no district), n (matches)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR

API = "https://api.statbotics.io/v3"
SITE = "https://www.statbotics.io"
USER_AGENT = "frc-scouting-dashboard/0.1 (Python urllib)"
CACHE_DIR = DATA_DIR / "statbotics"
DASH_SUBDIR = "statbotics"
CACHE_MAX_AGE_S = 24 * 3600
MIN_INTERVAL_S = 1.0
TIMEOUT_S = 20
MAX_REQUESTS = 600           # per process: a safety stop. Two for every event of the site, then MAX_TEAM_YEARS a season
MAX_TEAM_YEARS = 25          # per-team season lookups for teams outside the district list
DISTRICT = "ont"

EVENT_KEY_RE = re.compile(r"^(\d{4})[a-z0-9]{1,24}$")


def default_dash_dir() -> Path:
    from .config import PROJECT_ROOT
    return Path(os.environ.get("FRC_DASH_DIR") or PROJECT_ROOT / "data" / "dashboard")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _age_s(iso: str | None) -> float | None:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    except (TypeError, ValueError):
        return None


def _num(v, nd=2):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return round(float(v), nd) if v == v and abs(v) != float("inf") else None


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))
    tmp.replace(path)


def _keeps_good_copy(path: Path, failed: bool) -> bool:
    """True when this fetch failed and `path` already holds a good file (ok true): the good file is left as it is.
    A failed fetch used to replace it with an empty one (Statbotics answering HTTP 500, 14 Dec 2026)."""
    if not failed:
        return False
    try:
        return bool(json.loads(path.read_text()).get("ok"))
    except (OSError, json.JSONDecodeError, AttributeError):
        return False


class Client:
    """GET with a disk cache; returns (data or None, status text, fetched_at). Never raises for network trouble."""

    def __init__(self, force: bool = False, cache_dir: Path = CACHE_DIR):
        self.force, self.cache_dir = force, cache_dir
        self.requests, self.cached, self._last = 0, 0, 0.0

    def _cache_path(self, path: str) -> Path:
        return self.cache_dir / (re.sub(r"[^A-Za-z0-9_.=-]+", "__", path.strip("/")) + ".json")

    def held(self, path: str) -> dict:
        """The last answer kept, however old ({"data", "fetched_at", ...}); {} when there is none."""
        try:
            return dict(json.loads(self._cache_path(path).read_text()))
        except (OSError, ValueError, TypeError):
            return {}

    def get(self, path: str):
        cp = self._cache_path(path)
        cached = None
        try:
            cached = json.loads(cp.read_text())
        except (OSError, json.JSONDecodeError):
            pass
        age = _age_s((cached or {}).get("fetched_at"))
        if cached and not self.force and age is not None and age < CACHE_MAX_AGE_S:
            self.cached += 1
            return cached.get("data"), cached.get("status") or "ok (cached)", cached.get("fetched_at")
        if self.requests >= MAX_REQUESTS:
            return (cached or {}).get("data"), "request limit reached for this run", (cached or {}).get("fetched_at")
        wait = self._last + MIN_INTERVAL_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.requests += 1
        req = urllib.request.Request(API + path, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        data, status = None, "ok"
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            status = f"HTTP {e.code}" + (" (not found on Statbotics)" if e.code == 404 else "")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            status = f"network error ({type(getattr(e, 'reason', e)).__name__})"
        except (json.JSONDecodeError, UnicodeDecodeError):
            status = "unreadable response"
        finally:
            self._last = time.monotonic()
        print(f"  GET {path}: {status}", flush=True)
        if status.startswith("network") and cached:      # keep the last good copy when offline
            return cached.get("data"), f"stale cache ({status})", cached.get("fetched_at")
        if status == "ok" or status.startswith("HTTP 404"):  # a 404 is an answer too: cache it for the day
            _write_json(cp, {"path": path, "fetched_at": _now(), "status": status, "data": data})
        return data, status, _now()


# ============================================================================ reduction
def _ratings(epa: dict | None) -> dict:
    epa = epa if isinstance(epa, dict) else {}
    b = epa.get("breakdown") if isinstance(epa.get("breakdown"), dict) else {}
    return {"epa": _num(epa.get("total_points")), "auto": _num(b.get("auto_fuel")),
            "tele": _num(b.get("teleop_fuel")), "fuel": _num(b.get("total_fuel"))}


def event_view(ek: str, ev, ev_status: str, tes, te_status: str, fetched_at: str | None) -> dict:
    out = {"source": "statbotics.io", "event": ek, "ok": False, "status": None,
           "fetched_at": fetched_at, "name": None, "event_status": None, "teams": {}}
    if not isinstance(ev, dict):
        out["status"] = f"event not available: {ev_status}"
        return out
    out["name"], out["event_status"] = ev.get("name"), ev.get("status")
    if not isinstance(tes, list):
        out["status"] = f"team ratings not available: {te_status}"
        return out
    teams = {}
    for r in tes:
        if not isinstance(r, dict) or r.get("event") != ek or not str(r.get("team", "")).isdigit():
            continue
        t = _ratings(r.get("epa"))
        if t["epa"] is None:
            continue
        rec = ((r.get("record") or {}).get("total") or {}) if isinstance(r.get("record"), dict) else {}
        t["n"] = rec.get("count") if isinstance(rec.get("count"), int) else None
        teams[str(r["team"])] = t
    order = sorted(teams, key=lambda k: (-teams[k]["epa"], int(k)))
    for i, k in enumerate(order):
        teams[k]["rank"], teams[k]["of"] = i + 1, len(order)
    out["teams"] = {k: teams[k] for k in sorted(teams, key=int)}
    out["ok"] = bool(teams)
    out["status"] = f"{len(teams)} teams" if teams else "Statbotics lists no team ratings for this event yet"
    return out


def season_view(year: int, records: dict[str, dict], wanted: set[str], status: str, fetched_at: str | None) -> dict:
    teams = {}
    for t in sorted(wanted, key=int):
        r = records.get(t)
        if not isinstance(r, dict):
            continue
        epa = r.get("epa") if isinstance(r.get("epa"), dict) else {}
        s = _ratings(epa)
        if s["epa"] is None:
            continue
        ranks = epa.get("ranks") if isinstance(epa.get("ranks"), dict) else {}
        w = ranks.get("total") or {}
        d = (ranks.get("district") or {}) if r.get("district") else {}   # teams outside a district: no such rank
        s.update({"rank_w": w.get("rank"), "of_w": w.get("team_count"),
                  "rank_d": d.get("rank"), "of_d": d.get("team_count"), "district": r.get("district"),
                  "n": (r.get("record") or {}).get("count") if isinstance(r.get("record"), dict) else None})
        teams[t] = s
    return {"source": "statbotics.io", "year": year, "ok": bool(teams),
            "status": f"{len(teams)} of {len(wanted)} teams; {status}", "fetched_at": fetched_at, "teams": teams}


# ============================================================================ fetch
def index_events(dash_dir: Path) -> list[str]:
    try:
        idx = json.loads((dash_dir / "index.json").read_text())
    except (OSError, json.JSONDecodeError):
        return []
    return sorted(k for k in (idx.get("events") or {}) if EVENT_KEY_RE.match(k))


def fetch(event_keys: list[str], force: bool = False, dash_dir: Path | None = None) -> int:
    dash_dir = Path(dash_dir) if dash_dir else default_dash_dir()
    out_dir = dash_dir / DASH_SUBDIR
    c = Client(force=force)
    bad = [k for k in event_keys if not EVENT_KEY_RE.match(k)]
    if bad:
        print(f"not event keys: {', '.join(bad)}", file=sys.stderr)
        return 2
    years = set()
    for ek in event_keys:
        years.add(int(ek[:4]))
        ev, ev_st, fa = c.get(f"/event/{ek}")
        tes, te_st = None, "not asked (event missing)"
        if isinstance(ev, dict):
            tes, te_st, fa = c.get(f"/team_events?{urllib.parse.urlencode({'event': ek, 'limit': 1000})}")
        v = event_view(ek, ev, ev_st, tes, te_st, fa)
        if _keeps_good_copy(out_dir / f"{ek}.json", not v["ok"]):
            print(f"{ek}: NOT OK - {v['status']}; the earlier good file is kept", flush=True)
            continue
        _write_json(out_dir / f"{ek}.json", v)
        print(f"{ek}: {'ok' if v['ok'] else 'NOT OK'} - {v['status']}", flush=True)
    # season ratings for the teams of every event file present (so a one-event fetch keeps the others' teams)
    for year in sorted(years):
        wanted: set[str] = set()
        for p in sorted(out_dir.glob(f"{year}*.json")):
            try:
                wanted |= set((json.loads(p.read_text()).get("teams") or {}).keys())
            except (OSError, json.JSONDecodeError):
                pass
        try:
            season = json.loads((dash_dir / "season.json").read_text())
            wanted |= {t for t in (season.get("teams") or {}) if t.isdigit()}
        except (OSError, json.JSONDecodeError):
            pass
        recs: dict[str, dict] = {}
        lst, st, fa = c.get(f"/team_years?{urllib.parse.urlencode({'year': year, 'district': DISTRICT, 'limit': 1000})}")
        for r in lst if isinstance(lst, list) else []:
            if isinstance(r, dict) and str(r.get("team", "")).isdigit():
                recs[str(r["team"])] = r
        missing = sorted((t for t in wanted if t not in recs), key=int)
        had = {t: d for t in missing if (d := c.held(f"/team_year/{int(t)}/{year}"))}
        recs |= {t: d["data"] for t, d in had.items() if isinstance(d.get("data"), dict)}
        for t in sorted(missing, key=lambda t: (had.get(t) or {}).get("fetched_at") or "")[:MAX_TEAM_YEARS]:      # never asked first, then the oldest answers: each run gets further
            r, _st, _fa = c.get(f"/team_year/{int(t)}/{year}")
            if isinstance(r, dict):
                recs[t] = r
        left = max(0, len(missing) - len(had) - MAX_TEAM_YEARS)
        v = season_view(year, recs, wanted, f"district list: {st}" + (f"; {left} teams not looked up (limit)" if left
                                                                      else ""), fa)
        if _keeps_good_copy(out_dir / f"season_{year}.json", not v["ok"] or not isinstance(lst, list)):
            print(f"season {year}: NOT OK - {v['status']}; the earlier good file is kept", flush=True)
            continue
        _write_json(out_dir / f"season_{year}.json", v)
        print(f"season {year}: {v['status']}", flush=True)
    print(f"{c.requests} requests, {c.cached} answered from the cache ({CACHE_DIR}). Rebuild the index "
          "(dashboard_export) so season.json picks the ratings up.", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Statbotics EPA ratings -> data/dashboard/statbotics/ (run explicitly)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="fetch (or reuse the one-day cache) and write the dashboard files")
    f.add_argument("events", nargs="*", help="event keys; default: every event in data/dashboard/index.json")
    f.add_argument("--force", action="store_true", help="ignore the cache and ask Statbotics again")
    s = sub.add_parser("show", help="print a stored event file (no network)")
    s.add_argument("event")
    a = ap.parse_args(argv)
    dash = default_dash_dir()
    if a.cmd == "show":
        p = dash / DASH_SUBDIR / f"{a.event}.json"
        v = json.loads(p.read_text())
        print(f"{v['event']}: ok={v['ok']} {v['status']} (fetched {v['fetched_at']})")
        for t, r in sorted(v["teams"].items(), key=lambda kv: kv[1]["rank"]):
            print(f"  {r['rank']:>3}/{r['of']} {t:>6}  EPA {r['epa']:7.2f}  fuel {r['fuel']}  auto {r['auto']}  "
                  f"tele {r['tele']}  n {r['n']}")
        return 0
    eks = a.events or index_events(dash)
    if not eks:
        print("no events given and none in index.json", file=sys.stderr)
        return 2
    return fetch(eks, force=a.force, dash_dir=dash)


if __name__ == "__main__":
    sys.exit(main())
