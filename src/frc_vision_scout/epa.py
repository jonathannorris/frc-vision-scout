"""EPA ratings (expected points added) worked out here from the official results, the way Statbotics does it.

    uv run python -m frc_vision_scout.epa fetch                 # official results of this season and the four before (The Blue Alliance)
    uv run python -m frc_vision_scout.epa fetch --year 2026 --refresh   # ask again for one season
    uv run python -m frc_vision_scout.epa rate                  # rate every team, write data/dashboard/epa/ (no network)
    uv run python -m frc_vision_scout.epa compare               # against the Statbotics files we hold (no network)

Why: statbotics.io has answered HTTP 500 for most events since 14 Dec 2026, so most events had no ratings.

The method is Statbotics' own, rewritten from its public code (github.com/avgupta456/statbotics, backend/src/models/epa and
backend/src/data, read 24 Dec 2026). That code is under the MIT License, Copyright (c) 2020 Abhijit Gupta (THIRD_PARTY.md).
In short: a rating is the points a team adds to its alliance's score, without the opponents' fouls. It starts from the
team's two last seasons (70% and 30%, then 40% of the way back to just below the average), on the scale of the season's
first week. After each match every robot of an alliance gets a third of the difference between the alliance's points and the
three ratings' sum, times a step that falls from 1/3 to 1/5 over the first 12 qualification matches; a playoff match counts a third.
Every part of the score (fuel in auto, fuel in teleop, ...) is rated the same way.

What differs from Statbotics: the seasons start in 2022, theirs in 2002 (a rating forgets most of a season in one year); and
the 2023 model leaves out its limit for a full grid. Both only touch the starting values of this season.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import tba
from .config import DATA_DIR

RESULTS_DIR = DATA_DIR / "epa_results"   # one small file per event: only what the ratings need
DASH_SUBDIR = "epa"
FIRST_YEAR = 2022                        # the first full season after the gap of 2020 and 2021
MAX_REQUESTS = 1500                      # per run: five seasons have about 1,000 events
SKIP_EVENTS = {"2022zhha", "2024nywz", "2025mnsp", "2025miwrc"}   # Statbotics leaves these out as incomplete
OFFICIAL_ANYWAY = {"2026isrtp"}          # listed as an off-season event, counted by Statbotics as a district event
PLACEHOLDERS = range(9970, 10000)

NORM_MEAN, NORM_SD, INIT_PENALTY = 1500, 250, 0.2
YEAR_ONE_WEIGHT, MEAN_REVERSION, ELIM_WEIGHT = 0.7, 0.4, 1 / 3
# the parts of the score that are rated, by season; the first is all points without fouls
PARTS = {2025: ("total", "processor_algae"), 2026: ("total", "auto_fuel", "teleop_fuel")}


# ============================================================================ the official results, reduced
def week_of(ev: dict) -> int | None:
    """competition week, 1 for the first; the championship is 8 (Statbotics' numbering)"""
    if ev.get("event_type") in (3, 4, 6):
        return 8
    return None if ev.get("week") is None else ev["week"] + 1


def rated_event(ev: dict) -> bool:
    k = ev["key"]
    if "tempclone" in k or k in SKIP_EVENTS or week_of(ev) is None:
        return False
    return k in OFFICIAL_ANYWAY or ev.get("event_type") in (0, 1, 2, 3, 4, 5, 6)


def slim_side(m: dict, al: str, year: int) -> dict:
    a, b = m["alliances"][al], ((m.get("score_breakdown") or {}).get(al) or {})
    score = a.get("score")
    foul = (b.get("foulPoints") or 0) + (b.get("adjustPoints") or 0)
    out = {"teams": [int(t[3:]) for t in a["team_keys"][:3] if t[3:].isdigit()], "dq": len(a.get("dq_team_keys") or []),
           "score": score, "foul": foul}
    if year == 2026:
        h = b.get("hubScore") or {}
        g = lambda *ks: sum(h.get(k) or 0 for k in ks)  # noqa: E731
        out["auto_fuel"] = g("autoPoints")
        out["teleop_fuel"] = g("transitionPoints", "shift1Points", "shift2Points", "shift3Points", "shift4Points", "endgamePoints")
    if year == 2025:
        out["processor_algae"] = b.get("wallAlgaeCount") or 0
    return out


def slim_matches(matches: list, ev: dict) -> list[dict]:
    """played matches with three robots a side: key, time, playoff or not, and each alliance's numbers"""
    out, year = [], int(ev["key"][:4])
    day = datetime.fromisoformat(ev["start_date"]).replace(tzinfo=timezone.utc).timestamp()
    level = {"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}
    for m in matches or []:
        r, b = slim_side(m, "red", year), slim_side(m, "blue", year)
        if len(set(r["teams"])) < 3 or len(set(b["teams"])) < 3 or set(r["teams"]) & set(b["teams"]):
            continue
        if r["score"] is None or b["score"] is None or r["score"] < 0 or b["score"] < 0:
            continue
        lv = level.get(m["comp_level"], 0)
        t = m.get("time") or day + lv * 86400 + (m.get("match_number") or 0) * 600 + (m.get("set_number") or 0) * 60
        out.append({"key": m["key"], "time": int(t), "elim": lv > 0, "red": r, "blue": b})
    return out


def whole(p: Path, ev: dict) -> bool:
    """Were these results fetched after the event's last day? What was fetched while it was played lacks the rest of its matches. fetched_at is in UTC and end_date a day at the
    event, whose evening is the next day in UTC: only what was fetched a whole day later counts."""
    try:
        return date.fromisoformat(json.loads(p.read_text())["fetched_at"][:10]) - date.fromisoformat(ev["end_date"]) > timedelta(days=1)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def fetch(years: list[int], results_dir: Path = RESULTS_DIR, key_file: Path = tba.KEY_FILE, refresh: bool = False) -> int:
    c = tba.Client(key_file=key_file)
    if not c.has_key:
        print(f"cannot fetch: {c.key_problem}", file=sys.stderr)
        return 2

    def ask(path: str):
        if c.requests >= MAX_REQUESTS:
            raise tba._Fail("request limit reached for this run")
        return json.loads(c._request(path, None)[1])

    failed = 0
    for year in years:
        d = results_dir / str(year)
        d.mkdir(parents=True, exist_ok=True)
        try:
            events = [e for e in ask(f"/events/{year}") if rated_event(e)]
        except tba._Fail as e:
            print(f"{year}: {e}", file=sys.stderr)
            return 1
        new = 0
        for ev in events:
            p = d / f"{ev['key']}.json"
            if p.exists() and not refresh and whole(p, ev):
                continue
            try:
                ms = slim_matches(ask(f"/event/{ev['key']}/matches"), ev)
            except (tba._Fail, json.JSONDecodeError) as e:
                failed += 1
                print(f"  {ev['key']}: {e}", file=sys.stderr)
                continue
            if not ms:
                continue   # not played, or no results yet: asked again next time
            dist = (ev.get("district") or {}).get("abbreviation")
            write_json(p, {"key": ev["key"], "name": ev.get("name"), "week": week_of(ev), "district": dist,
                           "fetched_at": now(), "matches": ms})
            new += 1
        print(f"{year}: {len(events)} official events, {new} fetched, {len(list(d.glob('*.json')))} held", flush=True)
    print(f"{c.requests} requests, {failed} failed")
    return 1 if failed else 0


# ============================================================================ the ratings
def step(n: int) -> float:
    """how far a match moves a rating, after n qualification matches"""
    return 2 / 3 * min(0.5, max(0.3, 0.5 - 0.2 / 6 * (n - 6)))


def side_values(s: dict, year: int) -> list[float]:
    """the rated parts of one alliance's match. A score of 0 has no breakdown (Statbotics counts it as all zeros)."""
    if not s["score"]:
        return [0.0] * len(PARTS.get(year, ("total",)))
    return [float(s["score"] - s["foul"]), *(float(s.get(k) or 0) for k in PARTS.get(year, ("total",))[1:])]


def week_one(events: list[dict], year: int) -> tuple[list[float], float]:
    """(average of every part, spread of the score) over the alliances of the first week: the season's scale"""
    sides = [m[a] for e in events if e["week"] == 1 for m in e["matches"] for a in ("red", "blue")]
    vals = [side_values(s, year) for s in sides]
    mean = [round(statistics.mean(v), 2) for v in zip(*vals)]
    if year == 2025:
        mean[0] -= 3 * mean[1]   # an algae in the processor is rated as 3 points, not 6
    return mean, round(statistics.stdev([s["score"] for s in sides]), 2)


def start_values(prev: list[float], mean: list[float], sd: float, reversion: float = MEAN_REVERSION) -> list[float]:
    """a team's ratings before its first match, from the normed ratings of its last seasons (the latest first)"""
    base = NORM_MEAN - INIT_PENALTY * NORM_SD
    p = [*prev[:2], base, base][:2]
    n = (1 - reversion) * (YEAR_ONE_WEIGHT * p[0] + (1 - YEAR_ONE_WEIGHT) * p[1]) + reversion * base
    z = max(-mean[0] / 3 / sd, (n - NORM_MEAN) / NORM_SD)
    return [m / 3 + m * sd / mean[0] * z for m in mean]


def rate_season(year: int, events: list[dict], history: dict[int, dict[int, float]], *, keep_matches: bool = True) -> dict:
    """Final ratings by team and event, plus each match's six ratings in the order they were worked out.
    history: {year: {team: normed rating}} of the seasons before."""
    mean, sd = week_one(events, year)
    playing = {t for e in events for m in e["matches"] for a in ("red", "blue") for t in m[a]["teams"]}
    israel = {t for e in events if e["district"] == "isr" for m in e["matches"] for a in ("red", "blue") for t in m[a]["teams"]}
    R: dict[int, list[float]] = {}
    for t in playing:
        prev = [history[y][t] for y in range(year - 1, year - 5, -1) if t in history.get(y, {})]
        R[t] = start_values(prev, mean, sd, 0.0 if year == 2026 and t in israel else MEAN_REVERSION)
    quals: dict[int, int] = defaultdict(int)
    n: dict[int, int] = defaultdict(int)
    at: dict[str, dict[int, list[float]]] = defaultdict(dict)
    at_n: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    matches: dict[str, dict] = defaultdict(dict)
    for e, m in sorted(((e["key"], m) for e in events for m in e["matches"]), key=lambda x: x[1]["time"]):
        sides = [m["red"], m["blue"]]
        got = [side_values(s, year) for s in sides]
        want = [[sum(R[t][i] for t in s["teams"]) for i in range(len(mean))] for s in sides]
        if year == 2025:   # 6 points for the alliance and about 3 for the opponents: see Statbotics' post_process_breakdown
            both = 3 * (want[0][1] + want[1][1])
            for w in want:
                w[0] += both
        skip = any(t in PLACEHOLDERS for s in sides for t in s["teams"]) or (m["elim"] and any(s["dq"] >= 3 for s in sides)) \
            or all(s["score"] and s["score"] == s["foul"] and s["foul"] > 0 for s in sides)
        for s, g, w in zip(sides, got, want):
            err = [(a - b) / 3 for a, b in zip(g, w)]
            if year == 2025:
                err[0] -= 3 * err[1]
            for t in s["teams"]:
                if not skip:
                    k = step(quals[t]) * (ELIM_WEIGHT if m["elim"] else 1)
                    R[t] = [r + k * x for r, x in zip(R[t], err)]
                    quals[t] += not m["elim"]
                n[t] += 1
                at_n[e][t] += 1
                at[e][t] = R[t]
        if keep_matches:
            # As for at[e], later updates replace R[t]. A skipped match keeps the previous rating.
            matches[e][m["key"]] = {t: R[t] for s in sides for t in s["teams"]}
    return {"teams": R, "events": dict(at), "n": dict(n), "event_n": at_n, "matches": dict(matches)}


def normed(ratings: dict[int, float]) -> dict[int, float]:
    """a season's ratings on the scale that is the same every year (average 1500), from each team's place among all"""
    from scipy.stats import expon, exponnorm
    target, down = exponnorm(1.6, -0.3, 0.2), sorted(ratings.values(), reverse=True)
    N, top, up = len(down), len(down) // 10, down[::-1]
    whole, best = exponnorm(*exponnorm.fit(down)), expon(*expon.fit(down[:top]))

    def one(v: float) -> float:
        i, p = N - bisect_left(up, v), whole.cdf(v)
        if i < top:   # the best tenth has its own curve, blended in
            f = min(1, 2 * (top - i) / top)
            p = f * (1 - top / N * (1 - best.cdf(v))) + (1 - f) * p
        return NORM_MEAN + NORM_SD * float(target.ppf(p))

    q = [up[(N - 1) * i // 100] for i in range(101)]
    qn = [one(v) for v in q]

    def norm(v: float) -> float:
        i = bisect_left(q, v)
        if i == 0:
            return qn[0]
        return qn[i - 1] + (qn[i] - qn[i - 1]) * (v - q[i - 1]) / (q[i] - q[i - 1])
    return {t: round(norm(v)) for t, v in ratings.items()}


def load_results(year: int, results_dir: Path = RESULTS_DIR) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((results_dir / str(year)).glob("*.json"))]


def rate(year: int, results_dir: Path = RESULTS_DIR) -> tuple[dict, list[dict]]:
    """this season's ratings, after running through the seasons before it for the starting values"""
    history: dict[int, dict[int, float]] = {}
    for y in range(FIRST_YEAR, year):
        ev = load_results(y, results_dir)
        if ev:
            history[y] = normed({t: v[0] for t, v in rate_season(y, ev, history, keep_matches=False)["teams"].items()})
    events = load_results(year, results_dir)
    if not events:
        raise SystemExit(f"no results of {year} in {results_dir}: run `fetch` first")
    return rate_season(year, events, history), events


# ============================================================================ files for the site (the same shape as statbotics/)
def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))
    tmp.replace(p)


def row(v: list[float]) -> dict:
    if len(v) != len(PARTS[2026]):                    # another season's parts are no fuel
        return {"epa": round(v[0], 2), "auto": None, "tele": None, "fuel": None}
    return {"epa": round(v[0], 2), "auto": round(v[1], 2), "tele": round(v[2], 2), "fuel": round(v[1] + v[2], 2)}


def match_row(v: list[float]) -> dict:
    r = row(v)
    return {"fuel": r["fuel"], "epa": r["epa"]}


def views(year: int, S: dict, events: list[dict], keys: list[str]) -> tuple[dict[str, dict], dict]:
    """(one view per event of `keys`, the season's view of the teams in them)"""
    def ranked(ratings):
        return sorted((t for t in ratings if t not in PLACEHOLDERS), key=lambda t: (-ratings[t][0], t))

    meta = {e["key"]: e for e in events}
    stamp = max(e["fetched_at"] for e in events)
    out, wanted = {}, set()
    for ek in keys:
        T = S["events"].get(ek, {})
        order = ranked(T)
        wanted |= set(order)
        out[ek] = {"source": "computed", "event": ek, "ok": bool(order), "status": f"{len(order)} teams" if T else "no official results held", "fetched_at": stamp,
                   "name": (meta.get(ek) or {}).get("name"),
                   "teams": {str(t): {**row(T[t]), "n": S["event_n"][ek][t], "rank": order.index(t) + 1, "of": len(order)} for t in sorted(order)},
                   "matches": {key: {str(t): match_row(v) for t, v in teams.items()} for key, teams in S["matches"].get(ek, {}).items()}}
    world = ranked(S["teams"])
    home: dict[int, str] = {}
    for e in events:
        if e["district"]:
            for m in e["matches"]:
                for a in ("red", "blue"):
                    for t in m[a]["teams"]:
                        home.setdefault(t, e["district"])
    by_d: dict[str, list[int]] = defaultdict(list)
    for t in world:
        if t in home:
            by_d[home[t]].append(t)
    place = {t: i + 1 for i, t in enumerate(world)}
    teams = {}
    for t in sorted(wanted):
        d = home.get(t)
        teams[str(t)] = {**row(S["teams"][t]), "rank_w": place[t], "of_w": len(world), "rank_d": by_d[d].index(t) + 1 if d else None,
                         "of_d": len(by_d[d]) if d else None, "district": d, "n": S["n"][t]}
    return out, {"source": "computed", "year": year, "ok": bool(teams), "status": f"{len(teams)} teams", "fetched_at": stamp, "teams": teams}


def compare(ours: tuple[dict[str, dict], dict], sb_dir: Path, year: int) -> list[dict]:
    """how far our ratings are from the Statbotics files held: one line per file"""
    out = []
    for name, mine in [*ours[0].items(), (f"season_{year}", ours[1])]:
        p = sb_dir / f"{name}.json"
        theirs = json.loads(p.read_text()) if p.exists() else {}
        both = [(t, mine["teams"][t], r) for t, r in (theirs.get("teams") or {}).items() if t in mine["teams"]]
        if not theirs.get("ok") or not both:
            continue
        d = [a["epa"] - b["epa"] for _, a, b in both]
        worst = max(both, key=lambda x: abs(x[1]["epa"] - x[2]["epa"]))
        rk = "rank_w" if name.startswith("season") else "rank"
        out.append({"file": name, "teams": len(both), "mean_abs": round(sum(map(abs, d)) / len(d), 3), "bias": round(sum(d) / len(d), 3),
                    "fuel_abs": round(sum(abs(a["fuel"] - b["fuel"]) for _, a, b in both) / len(d), 3),
                    "worst": (worst[0], worst[1]["epa"], worst[2]["epa"]), "same_rank": sum(a[rk] == b[rk] for _, a, b in both)})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="EPA ratings from the official results, Statbotics' method")
    ap.add_argument("cmd", choices=("fetch", "rate", "compare"))
    ap.add_argument("--year", type=int, help="fetch: only this season; rate, compare: this season (default: the latest)")
    ap.add_argument("--refresh", action="store_true", help="fetch: ask again for events already held")
    ap.add_argument("--results", type=Path, default=RESULTS_DIR)
    ap.add_argument("--tba-key", type=Path, default=tba.KEY_FILE)
    ap.add_argument("--dash", type=Path, default=DATA_DIR / "dashboard")
    ap.add_argument("--out", type=Path, help="rate: write here instead of <dash>/epa")
    a = ap.parse_args(argv)
    year = a.year or date.today().year
    if a.cmd != "fetch" and not a.year:               # the latest season with results, not a new year's empty one
        year = max((int(d.name) for d in a.results.glob("[0-9]*") if d.name.isdigit() and any(d.glob("*.json"))), default=year)
    if a.cmd == "fetch":
        return fetch([a.year] if a.year else list(range(FIRST_YEAR, year + 1)), a.results, a.tba_key, a.refresh)
    S, events = rate(year, a.results)
    keys = sorted(k for k in json.loads((a.dash / "index.json").read_text())["events"] if k.startswith(str(year)))
    V = views(year, S, events, keys)
    if a.cmd == "compare":
        for r in compare(V, a.dash / "statbotics", year):
            print(f"{r['file']:14} {r['teams']:4} teams  off by {r['mean_abs']:.3f} on average (bias {r['bias']:+.3f}, fuel {r['fuel_abs']:.3f}), "
                  f"most {r['worst'][0]}: {r['worst'][1]} for {r['worst'][2]}; same place {r['same_rank']}")
        return 0
    out = a.out or a.dash / DASH_SUBDIR
    for ek, v in V[0].items():
        write_json(out / f"{ek}.json", v)
    write_json(out / f"season_{year}.json", V[1])
    print(f"{len(V[0])} events and {len(V[1]['teams'])} teams rated -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
