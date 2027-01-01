"""The Blue Alliance (TBA) API v3: fetch, cache on disk, and reduce to what the dashboard shows.

Used at export time only (dashboard_export.py); the browser never talks to TBA and never sees the key.

    uv run python -m frc_vision_scout.tba fetch 2026onham2              # fill / revalidate the cache for an event
    uv run python -m frc_vision_scout.tba fetch 2026onham2 --refresh    # revalidate everything now
    uv run python -m frc_vision_scout.tba match-input 2026onham2 qm27   # write data/out/qm27/match.json from TBA
                                                                        # (an existing file is compared, never overwritten)

Key: the read key is read from .tba_key in the project root (git-ignored, mode 600), or --tba-key PATH. It is sent
only in the X-TBA-Auth-Key header of HTTPS requests to www.thebluealliance.com (never on a redirect: redirects are
refused), and is never written to the cache, printed, or put into an error message.

Cache: data/tba/<endpoint path, "/" -> "__">.json, one file per endpoint: {"path", "fetched_at", "checked_at",
"etag", "last_modified", "data"} (response body and validators only; no request headers). A cached response younger
than --tba-max-age (default 6 h) is used without a request; an older one is revalidated with If-None-Match (TBA
answers 304 when nothing changed); --tba-refresh revalidates every endpoint now; --tba-offline uses the cache only.
If the key is missing or the network fails, the last cached copy is used when there is one (marked stale), otherwise
the data is simply absent: callers must work without it.

Requests per event: 5 (event, teams, matches with score breakdowns and videos, rankings, OPRs), whatever the number
of matches; one at a time, at least MIN_INTERVAL_S apart, gzip, a generic User-Agent.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR, OUT_DIR, PROJECT_ROOT

API = "https://www.thebluealliance.com/api/v3"
SITE = "https://www.thebluealliance.com"
KEY_FILE = PROJECT_ROOT / ".tba_key"
CACHE_DIR = DATA_DIR / "tba"
USER_AGENT = "frc-vision-scout/0.1 (local scouting tool; Python urllib)"
DEFAULT_MAX_AGE_S = 6 * 3600
MIN_INTERVAL_S = 0.6
MAX_REQUESTS = 60            # per process: a safety stop, far above the 5 per event used
TIMEOUT_S = 20

EVENT_KEY_RE = re.compile(r"^(\d{4})[a-z0-9]{1,24}$")
LOCAL_MATCH_RE = re.compile(r"^(?:qm\d{1,3}|(?:ef|qf|sf|f)\d{1,2}m\d{1,2})$")
MATCH_KEY_RE = re.compile(r"^(\d{4}[a-z0-9]{1,24})_((?:qm\d{1,3}|(?:ef|qf|sf|f)\d{1,2}m\d{1,2}))$")
KEY_RE = re.compile(r"^[A-Za-z0-9]{16,128}$")


# ============================================================================ keys and urls
def year_of(event_key: str | None) -> int | None:
    m = EVENT_KEY_RE.match(event_key or "")
    return int(m.group(1)) if m else None


def match_key_for(match_id: str, info: dict) -> str | None:
    """TBA match key of a local match: match.json "tba_match_key" if given, else <event_key>_<match id> when the
    match id is a TBA-style short key (qm27, sf1m1, f1m2), else the match id itself if it is a full TBA key."""
    k = info.get("tba_match_key")
    if isinstance(k, str) and MATCH_KEY_RE.match(k):
        return k
    ek = info.get("event_key")
    if isinstance(ek, str) and EVENT_KEY_RE.match(ek) and LOCAL_MATCH_RE.match(match_id):
        return f"{ek}_{match_id}"
    return match_id if MATCH_KEY_RE.match(match_id) else None


def event_url(ek: str) -> str:
    return f"{SITE}/event/{ek}"


def match_url(mk: str) -> str:
    return f"{SITE}/match/{mk}"


def team_url(team: int | str, year: int | None) -> str:
    return f"{SITE}/team/{int(str(team).rstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZ'))}" + (f"/{year}" if year else "")


# ============================================================================ client
class Client:
    """GET with an on-disk cache. get() returns the response data or None, and records what happened in self.log
    ({"path", "source", "fetched_at", "error"}); it never raises for network or HTTP problems."""

    def __init__(self, key_file: Path | None = KEY_FILE, cache_dir: Path = CACHE_DIR,
                 max_age_s: float = DEFAULT_MAX_AGE_S, refresh: bool = False, offline: bool = False):
        self.cache_dir, self.max_age_s, self.refresh, self.offline = cache_dir, max_age_s, refresh, offline
        self.log: list[dict] = []
        self.requests = 0
        self._last = 0.0
        self._key, self.key_problem = None, None
        if offline:
            self.key_problem = "offline mode (cache only)"
        elif key_file is None:
            self.key_problem = "TBA disabled"
        else:
            try:
                k = Path(key_file).read_text().strip()
            except FileNotFoundError:
                self.key_problem = f"no TBA key file ({_rel(key_file)})"
            except OSError as e:
                self.key_problem = f"TBA key file not readable ({type(e).__name__})"
            else:
                if KEY_RE.match(k):
                    self._key = k
                else:
                    self.key_problem = "TBA key file does not hold a valid key"
        self._opener = urllib.request.build_opener(_NoRedirect)

    @property
    def has_key(self) -> bool:
        return self._key is not None

    def _cache_path(self, path: str) -> Path:
        return self.cache_dir / (path.strip("/").replace("/", "__") + ".json")

    def _load(self, path: str) -> dict | None:
        p = self._cache_path(path)
        try:
            c = json.loads(p.read_text())
            return c if isinstance(c, dict) and "data" in c else None
        except (OSError, json.JSONDecodeError):
            return None

    def _save(self, path: str, c: dict) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        p = self._cache_path(path)
        tmp = p.with_name(f".{p.name}.tmp-{os.getpid()}")
        tmp.write_text(json.dumps(c, separators=(",", ":")))
        tmp.replace(p)

    def get(self, path: str):
        if not path.startswith("/") or ".." in path or "?" in path:
            raise ValueError(f"bad TBA path {path!r}")
        cached = self._load(path)
        entry = {"path": path, "source": None, "fetched_at": cached.get("fetched_at") if cached else None,
                 "error": None}
        self.log.append(entry)
        age = _age_s(cached.get("checked_at")) if cached else None
        if cached and not self.refresh and age is not None and age < self.max_age_s:
            entry["source"] = "cache"
            return cached["data"]
        if not self._key or self.requests >= MAX_REQUESTS:
            why = self.key_problem or "request limit reached"
            entry["source"] = "stale cache" if cached else "none"
            entry["error"] = why
            return cached["data"] if cached else None
        try:
            status, body, hdr = self._request(path, cached)
        except _Fail as e:
            entry["error"] = str(e)
            entry["source"] = "stale cache" if cached else "none"
            return cached["data"] if cached else None
        now = _now()
        if status == 304 and cached:
            cached["checked_at"] = now
            self._save(path, cached)
            entry["source"] = "revalidated (not modified)"
            return cached["data"]
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            entry["error"] = "TBA returned something that is not JSON"
            entry["source"] = "stale cache" if cached else "none"
            return cached["data"] if cached else None
        self._save(path, {"path": path, "fetched_at": now, "checked_at": now, "etag": hdr.get("ETag"),
                          "last_modified": hdr.get("Last-Modified"), "data": data})
        entry["source"], entry["fetched_at"] = "network", now
        return data

    def _request(self, path: str, cached: dict | None):
        wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(API + path, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                          "Accept-Encoding": "gzip"})
        # unredirected: urllib does not copy this header onto a redirected request (redirects are refused anyway)
        req.add_unredirected_header("X-TBA-Auth-Key", self._key)
        if cached and cached.get("etag"):
            req.add_header("If-None-Match", cached["etag"])
        self.requests += 1
        try:
            with self._opener.open(req, timeout=TIMEOUT_S) as r:
                body = r.read()
                hdr = r.headers
                status = r.status
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return 304, b"", e.headers
            msg = {401: "TBA refused the key (HTTP 401)", 404: "not found on TBA (HTTP 404)"}.get(
                e.code, f"TBA answered HTTP {e.code}")
            raise _Fail(msg) from None
        except urllib.error.URLError as e:
            raise _Fail(f"network error: {_safe_reason(e.reason)}") from None
        except (TimeoutError, OSError) as e:
            raise _Fail(f"network error: {type(e).__name__}") from None
        finally:
            self._last = time.monotonic()
        if hdr.get("Content-Encoding", "").lower() == "gzip":
            try:
                body = gzip.decompress(body)
            except OSError:
                raise _Fail("TBA sent a broken gzip body") from None
        return status, body, hdr


class _Fail(Exception):
    """A request failed; the message is safe to show (no key, no headers)."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise _Fail(f"TBA answered with a redirect (HTTP {code}); not followed")


def _safe_reason(reason) -> str:
    s = reason if isinstance(reason, str) else type(reason).__name__ + (f": {reason}" if str(reason) else "")
    return s[:160]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _age_s(iso: str | None) -> float | None:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    except (TypeError, ValueError):
        return None


def _rel(p) -> str:
    try:
        return str(Path(p).resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return Path(p).name


# ============================================================================ fetch an event
# endpoint suffix -> name; /matches holds every match with its score breakdown and video ids, so the request count
# does not grow with the number of matches; /coprs holds OPR per score component (incl. fuel counts and total points)
ENDPOINTS = {"": "event", "/teams/simple": "teams", "/matches": "matches", "/rankings": "rankings",
             "/coprs": "coprs"}


def fetch_event(client: Client | None, ek: str) -> dict:
    """Raw TBA responses for one event (None where unavailable; all None when client is None)."""
    if not EVENT_KEY_RE.match(ek):
        raise ValueError(f"not a TBA event key: {ek!r}")
    return {name: (client.get(f"/event/{ek}{suf}") if client else None) for suf, name in ENDPOINTS.items()}


# ============================================================================ reduce to what the dashboard shows
# REBUILT (2026) hub counts in TBA's score_breakdown[alliance]["hubScore"], in match order, and the score-bar period
# they correspond to. The broadcast's teleop "shift N/6" are: 1 = the 10 s transition, 2-5 = TBA's shifts 1-4 (25 s
# each), 6 = the 30 s endgame (checked on qm27 and qm31: durations, and the bar's counter at the shift boundaries).
HUB_PERIODS = (("auto", "autoCount", "Auto"), ("shift1", "transitionCount", "Transition"),
               ("shift2", "shift1Count", "Shift 1"), ("shift3", "shift2Count", "Shift 2"),
               ("shift4", "shift3Count", "Shift 3"), ("shift5", "shift4Count", "Shift 4"),
               ("shift6", "endgameCount", "Endgame"))
BAR_SHIFT_S = (10.0, 25.0, 25.0, 25.0, 25.0, 30.0)   # expected durations of the bar's shifts 1..6


def team_num(team_key: str) -> int | str | None:
    """The number of a team key. A team's second robot at an off-season event (frc1114B) stays apart from its first one: "1114B"."""
    m = re.match(r"^frc(\d+)([A-Z]?)$", team_key or "")
    return None if not m else m.group(1) + m.group(2) if m.group(2) else int(m.group(1))


def short_key(match_key: str) -> str:
    return match_key.split("_", 1)[1] if "_" in match_key else match_key


def match_label(m: dict) -> str:
    lvl, s, n = m.get("comp_level"), m.get("set_number"), m.get("match_number")
    if lvl == "qm":
        return f"Qual {n}"
    if lvl == "f":
        return f"Final {n}"
    if lvl == "sf":
        return f"Playoff {s}" + (f"-{n}" if n and n > 1 else "")
    return f"{(lvl or '').upper()} {s}-{n}"


def compact_event(ev: dict | None, ek: str) -> dict:
    ev = ev or {}
    return {"key": ek, "name": ev.get("name"), "short_name": ev.get("short_name") or ev.get("name"),
            "year": ev.get("year") or year_of(ek), "start_date": ev.get("start_date"), "end_date": ev.get("end_date"),
            "city": ev.get("city"), "state_prov": ev.get("state_prov"), "country": ev.get("country"),
            "type": ev.get("event_type_string"), "url": event_url(ek)}


def compact_teams(teams: list | None, year: int | None) -> dict:
    out = {}
    for t in teams or []:
        n = t.get("team_number")
        if isinstance(x := team_num(t.get("key")), str):      # a second robot has a line of its own
            n = x
        if n:
            out[str(n)] = {"nickname": t.get("nickname"), "city": t.get("city"), "state_prov": t.get("state_prov"),
                           "country": t.get("country"), "url": team_url(n, year)}
    return out


def _alliance(m: dict, al: str) -> dict:
    a = (m.get("alliances") or {}).get(al) or {}
    bd = ((m.get("score_breakdown") or {}).get(al)) or {}
    score = a.get("score")
    return {"teams": [team_num(k) for k in a.get("team_keys", [])],
            "surrogates": [team_num(k) for k in a.get("surrogate_team_keys") or []],
            "dqs": [team_num(k) for k in a.get("dq_team_keys") or []],
            "score": score if isinstance(score, int) and score >= 0 else None,
            "rp": bd.get("rp") if m.get("comp_level") == "qm" else None}


def compact_match(m: dict) -> dict:
    """One match for lists (every match of the event)."""
    t = m.get("actual_time") or m.get("time") or m.get("predicted_time")
    return {"key": m["key"], "short": short_key(m["key"]), "comp_level": m.get("comp_level"),
            "set": m.get("set_number"), "number": m.get("match_number"), "label": match_label(m), "time": t,
            "played": bool(m.get("actual_time")) or (((m.get("alliances") or {}).get("red") or {}).get("score", -1)
                                                     not in (None, -1)),
            "red": _alliance(m, "red"), "blue": _alliance(m, "blue"),
            "winner": m.get("winning_alliance") or None, "url": match_url(m["key"]),
            "videos": [{"type": v.get("type"), "key": v.get("key")} for v in m.get("videos") or []
                       if isinstance(v, dict) and v.get("key")]}


def match_detail(m: dict) -> dict:
    """compact_match plus the parts of the score breakdown the match views show."""
    d = compact_match(m)
    for al in ("red", "blue"):
        bd = ((m.get("score_breakdown") or {}).get(al)) or {}
        hub = bd.get("hubScore") or {}
        d[al].update({
            "hub": {k: hub.get(k) for _, k, _ in HUB_PERIODS} | {k: hub.get(k) for k in
                                                                 ("teleopCount", "totalCount", "uncounted")},
            "auto_points": bd.get("totalAutoPoints"), "teleop_points": bd.get("totalTeleopPoints"),
            "tower_points": bd.get("totalTowerPoints"),
            "fouls": {"minor": bd.get("minorFoulCount"), "major": bd.get("majorFoulCount")},
            "foul_points": bd.get("foulPoints"), "adjust_points": bd.get("adjustPoints"),
            "bonus_rp": [k[:-len("Achieved")].capitalize() for k, v in bd.items()
                         if k.endswith("Achieved") and v is True],
        })
    d["has_breakdown"] = bool(m.get("score_breakdown"))
    return d


def compact_rankings(r: dict | None) -> dict | None:
    if not r or not r.get("rankings"):
        return None
    names = [s.get("name") for s in r.get("sort_order_info") or []]
    prec = [s.get("precision", 2) for s in r.get("sort_order_info") or []]
    extra = [s.get("name") for s in r.get("extra_stats_info") or []]
    teams = {}
    for x in r["rankings"]:
        n = team_num(x.get("team_key"))
        if n is None:
            continue
        rec = x.get("record") or {}
        teams[str(n)] = {"rank": x.get("rank"), "wins": rec.get("wins"), "losses": rec.get("losses"),
                         "ties": rec.get("ties"), "played": x.get("matches_played"), "dq": x.get("dq"),
                         "sort": (x.get("sort_orders") or [])[:len(names)], "extra": (x.get("extra_stats") or [])}
    return {"sort_names": names, "sort_precision": prec, "extra_names": extra, "count": len(teams), "teams": teams}


COPR_KEEP = {"Hub Total Fuel Count": "fuel_total", "Hub Auto Fuel Count": "fuel_auto",
             "Hub Teleop Fuel Count": "fuel_teleop", "totalPoints": "points"}


def compact_coprs(c: dict | None) -> dict | None:
    if not c:
        return None
    out: dict[str, dict] = {}
    for comp, short in COPR_KEEP.items():
        for tk, v in (c.get(comp) or {}).items():
            n = team_num(tk)
            if n is not None and isinstance(v, (int, float)):
                out.setdefault(str(n), {})[short] = round(float(v), 1)
    return out or None


def event_view(raw: dict, ek: str, log: list[dict], key_problem: str | None) -> dict:
    """The dashboard's per-event file (data/dashboard/tba/<event>.json)."""
    ev = compact_event(raw.get("event"), ek)
    ms = sorted((compact_match(m) for m in raw.get("matches") or [] if m.get("key")),
                key=lambda m: ({"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}.get(m["comp_level"], 5),
                               m["set"] or 0, m["number"] or 0))
    got = [k for k in ("event", "teams", "matches", "rankings", "coprs") if raw.get(k)]
    errs = sorted({e["error"] for e in log if e.get("error") and e["path"].startswith(f"/event/{ek}")})
    stale = any(e["source"] == "stale cache" for e in log if e["path"].startswith(f"/event/{ek}"))
    fetched = sorted(e["fetched_at"] for e in log if e.get("fetched_at") and e["path"].startswith(f"/event/{ek}"))
    if not got:
        msg = "TBA data unavailable" + (f": {'; '.join(errs)}" if errs else (f": {key_problem}" if key_problem else ""))
    else:
        msg = (f"TBA data fetched {fetched[0][:16].replace('T', ' ')} UTC" if fetched else "TBA data") + \
              (f" (cached copy; {'; '.join(errs)})" if stale and errs else "")
    return {"event_key": ek, "generated_at": _now(), "ok": bool(raw.get("event") or raw.get("matches")),
            "status": msg, "fetched_at": fetched[0] if fetched else None, "event": ev,
            "teams": compact_teams(raw.get("teams"), ev["year"]), "matches": ms,
            "rankings": compact_rankings(raw.get("rankings")), "coprs": compact_coprs(raw.get("coprs"))}


def find_match(raw: dict, mk: str) -> dict | None:
    return next((m for m in raw.get("matches") or [] if m.get("key") == mk), None)


def period_comparison(detail: dict, bar_counts: dict | None, launch_counts: dict | None) -> list[dict] | None:
    """Rows of official (TBA) vs pipeline fuel per period. bar_counts / launch_counts: {alliance: {period: n}} with
    periods auto, shift1..shift6 (score-bar counter split at the bar's shift boundaries / the fuel stage's split by
    estimated launch time, alliance_fuel.csv)."""
    if not detail.get("has_breakdown"):
        return None
    rows = []
    for per, field, label in HUB_PERIODS:
        r = {"period": per, "label": label, "tba_field": field}
        for al in ("red", "blue"):
            r[al] = {"official": detail[al]["hub"].get(field),
                     "bar": (bar_counts or {}).get(al, {}).get(per),
                     "launch": (launch_counts or {}).get(al, {}).get(per)}
        rows.append(r)
    tot = {"period": "total", "label": "Total", "tba_field": "totalCount"}
    for al in ("red", "blue"):
        tot[al] = {"official": detail[al]["hub"].get("totalCount"),
                   "bar": (bar_counts or {}).get(al, {}).get("total"),
                   "launch": (launch_counts or {}).get(al, {}).get("total")}
    rows.append(tot)
    return rows


# ============================================================================ command line
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="fill / revalidate the cache for an event")
    f.add_argument("event_key")
    mi = sub.add_parser("match-input", help="write data/out/<match>/match.json from TBA (compare if it exists)")
    mi.add_argument("event_key")
    mi.add_argument("match", help="TBA short match key, e.g. qm27 or sf1m1")
    mi.add_argument("--match-id", help="local match folder name (default: the short match key)")
    mi.add_argument("--dry-run", action="store_true", help="print, do not write")
    for p in (f, mi):
        add_client_args(p)
    a = ap.parse_args(argv)
    client = client_from_args(a)
    if a.cmd == "fetch":
        raw = fetch_event(client, a.event_key)
        print_log(client)
        ev = raw.get("event") or {}
        print(f"{a.event_key}: {ev.get('name', '?')} · {len(raw.get('teams') or [])} teams · "
              f"{len(raw.get('matches') or [])} matches")
        return 0 if raw.get("event") else 1
    return match_input(client, a.event_key, a.match, a.match_id, a.dry_run)


def add_client_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("The Blue Alliance")
    g.add_argument("--no-tba", action="store_true", help="do not use TBA at all (no requests, no cache)")
    g.add_argument("--tba-key", type=Path, default=KEY_FILE, help="file holding the TBA read key (default .tba_key)")
    g.add_argument("--tba-refresh", action="store_true", help="revalidate every cached TBA response now")
    g.add_argument("--tba-offline", action="store_true", help="use the TBA cache only, no requests")
    g.add_argument("--tba-max-age", type=float, default=DEFAULT_MAX_AGE_S / 3600,
                   help="hours a cached TBA response is used without asking TBA (default %(default)s)")
    g.add_argument("--tba-cache", type=Path, default=CACHE_DIR, help="TBA cache folder (default data/tba)")


def client_from_args(a) -> Client | None:
    if getattr(a, "no_tba", False):
        return None
    return Client(key_file=a.tba_key, cache_dir=a.tba_cache, max_age_s=a.tba_max_age * 3600, refresh=a.tba_refresh,
                  offline=a.tba_offline)


def print_log(client: Client) -> None:
    for e in client.log:
        print(f"  TBA {e['path']}: {e['source']}" + (f" ({e['error']})" if e["error"] else "")
              + (f", fetched {e['fetched_at']}" if e["fetched_at"] and e["source"] != "network" else ""), flush=True)


MATCH_JSON_DOC = ("Per-match input (see README 'Running a new match'). Written from The Blue Alliance by "
                  "`python -m frc_vision_scout.tba match-input`. teams: station order from TBA. official: hub fuel counts "
                  "(TBA score_breakdown hubScore autoCount / teleopCount). event_key: TBA event; the TBA match key is "
                  "<event_key>_<this folder name>. Add calibration_from (and slot_teams if needed) by hand.")
EVENT_KEY_DOC = ("TBA event key (thebluealliance.com); the TBA match key is <event_key>_<match folder name> unless "
                 "tba_match_key is given. Read only by the dashboard export (links, official results).")


def dump_match_json(d: dict) -> str:
    """The hand-written match.json layout: one top-level key per line, values compact."""
    return "{\n" + ",\n".join(f" {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}"
                              for k, v in d.items()) + "\n}\n"


def tba_match_input(m: dict) -> dict:
    """teams and official fuel of one TBA match, in match.json form. The pipeline knows robots by whole numbers, so a second robot (1114B) is refused here:
    as 1114 it would be one robot with the first."""
    out = {"teams": {al: [team_num(k) for k in m["alliances"][al]["team_keys"]] for al in ("red", "blue")}}
    if two := [t for al in out["teams"].values() for t in al if isinstance(t, str)]:
        raise ValueError(f"{m.get('key')}: {', '.join(two)}: a team's second robot, which the pipeline cannot tell from the first; give it a number of its own "
                         "in match.json")
    bd = m.get("score_breakdown") or {}
    if all((bd.get(al) or {}).get("hubScore") for al in ("red", "blue")):
        out["official"] = {al: {"auto": bd[al]["hubScore"].get("autoCount"),
                                "teleop": bd[al]["hubScore"].get("teleopCount")} for al in ("red", "blue")}
    return out


def match_input(client: Client | None, ek: str, short: str, match_id: str | None, dry: bool) -> int:
    """Write data/out/<match>/match.json from TBA, or compare an existing one with TBA (existing values are never
    changed; keys it lacks - event_key, teams, official - are added)."""
    mk = f"{ek}_{short}"
    if not EVENT_KEY_RE.match(ek) or not LOCAL_MATCH_RE.match(short):
        print(f"not a TBA event key + match: {ek} {short}")
        return 2
    if client is None:
        print("TBA is disabled (--no-tba)")
        return 2
    m = find_match({"matches": client.get(f"/event/{ek}/matches")}, mk)
    if m is None or not m.get("score_breakdown"):      # not in the (possibly older) cached list: ask for this match
        m = client.get(f"/match/{mk}") or m
    print_log(client)
    if not m:
        print(f"{mk}: not available from TBA")
        return 1
    new = tba_match_input(m)
    mid = match_id or short
    if match_key_for(mid, {"event_key": ek}) != mk:      # a folder with a name of its own: without this the results of another match, or none, would be looked up
        new = {"tba_match_key": mk, **new}
    path = OUT_DIR / mid / "match.json"
    src = f"TBA {mk}, fetched {next((e['fetched_at'] for e in client.log if e.get('fetched_at')), '?')}"
    if not path.exists():
        d = {"_doc": MATCH_JSON_DOC, "event_key": ek, **new,
             "_official_source": src + (" (hubScore autoCount / teleopCount)" if "official" in new
                                        else "; no score breakdown yet (match not played?): add official later")}
        print(dump_match_json(d), end="")
        if dry:
            print(f"(dry run: {path} not written)")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(dump_match_json(d))
            print(f"wrote {path.relative_to(PROJECT_ROOT)}")
        return 0
    have = json.loads(path.read_text())
    diffs = []
    for k in ("teams", "official"):
        if k in have and k in new and have[k] != new[k]:
            diffs.append(f"  {k}: match.json {json.dumps(have[k])}\n  {'':{len(k)}}  TBA        {json.dumps(new[k])}")
    if have.get("tba_match_key") not in (None, mk):
        diffs.append(f"  tba_match_key: match.json {have['tba_match_key']!r}, asked for {mk!r}")
    if have.get("event_key") not in (None, ek):
        diffs.append(f"  event_key: match.json {have['event_key']!r}, asked for {ek!r}")
    print(f"{path.relative_to(PROJECT_ROOT)} vs TBA {mk}: " + ("no differences" if not diffs else "DIFFERENT"))
    for line in diffs:
        print(line)
    add = {k: v for k, v in ({"event_key": ek, **new}).items() if k not in have}
    if add:
        print(f"  missing here, {'would add' if dry else 'adding'}: {', '.join(add)} (existing values left as they are)")
        if not dry:
            out = {}
            for k, v in have.items():          # event_key right after _doc, the rest at the end
                out[k] = v
                if k == "_doc" and "event_key" in add:
                    out["event_key"] = ek
                    out["_event_key_doc"] = EVENT_KEY_DOC
            out.update({k: v for k, v in add.items() if k not in out})
            path.write_text(dump_match_json(out))
    return 0 if not diffs else 3


if __name__ == "__main__":
    sys.exit(main())
