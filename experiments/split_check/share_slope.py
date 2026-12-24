"""Is the split of an alliance's fuel between its robots too spread out or too even? Judged without the tracker, from official fuel counts.

    python experiments/split_check/share_slope.py 2026joh 2026new --new "<folder>/{ev}_*" [--old "<other version>/{ev}_*"]

Each qualification match says how much fuel an alliance scored (The Blue Alliance's hub count, cached in data/tba, nothing is fetched). Least
squares turns that into fuel per team. Such a rating is noisy (about 30 fuel a team at a Houston division), and noise in the rating makes a RIGHT
split look too even: a plain slope of the tracker on the rating is 0.45 to 1.0 for a perfect tracker. So the slope is taken with the teams' other
events as instrument:   slope = sum(tracker x others) / sum(rating x others)   over the robots of an alliance, each less the alliance's mean.
The luck of the other events is independent of this event's, so it cancels. The match itself is left out of its rating.
1 = right, above 1 = too spread out (strong robots too high, weak ones too low), below 1 = too even.

Read it with care: it is an average over an event, it needs all three teams to have another event in data/tba, and official totals cannot tell a
robot that feeds its partners from one that scores. Where strong partners get in each other's way a perfect split shows about 1.1 (Ontario 2026).
Good for comparing two versions, not for judging a match or a team, and not a target to tune to. Experiment 107, Dec 2026."""
from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
# matches kept for tests: never read here
LEAVE_OUT = frozenset("2026oncmp1_sf1m1 2026onwel_sf11m1 2026onham_qm59 2026oncmp2_qm13 2026oncmp2_qm8 2026oncmp2_qm71 2026onosh_qm20 2026onwel_qm1 "
                      "2026onwel_sf1m1 2026oncmp1_qm49 2026oncmp1_qm67 2026onwat_sf1m1".split())
RIDGE = 0.05             # pull to the event's mean robot, in matches: only against teams that cannot be told apart
MIN_ALLIANCES = 40       # an event with fewer gives no rating
MIN_FUEL = 40            # an alliance with less has no meaningful split


def official(tba: Path, ev: str) -> list[tuple[str, str, tuple, float]]:
    """[(match, alliance, teams, fuel)] of the event's qualification matches"""
    p = tba / f"event__{ev}__matches.json"
    q = json.loads(p.read_text()) if p.exists() else []
    out = []
    for m in q.get("data", q) if isinstance(q, dict) else q:
        if not isinstance(m, dict) or m["key"] in LEAVE_OUT or m["comp_level"] != "qm" or not m.get("score_breakdown"):
            continue
        for al in ("red", "blue"):
            x, n = m["alliances"][al], ((m["score_breakdown"].get(al) or {}).get("hubScore") or {}).get("totalCount")
            if n is not None and len(x["team_keys"]) == 3 and not x.get("dq_team_keys"):
                out.append((m["key"], al, tuple(k[3:] for k in x["team_keys"]), float(n)))
    return out


def design(rows: list) -> tuple[dict, np.ndarray, np.ndarray]:
    ix = {t: i for i, t in enumerate(sorted({t for r in rows for t in r[2]}))}
    X = np.zeros((len(rows), len(ix)))
    for i, r in enumerate(rows):
        X[i, [ix[t] for t in r[2]]] = 1
    return ix, X, np.array([r[3] for r in rows])


def solve(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.solve(X.T @ X + RIDGE * np.eye(X.shape[1]), X.T @ y + RIDGE * y.mean() / 3)


def others(rows_of: dict[str, list], ev: str) -> dict[str, float]:
    """a team's mean rating at its other events"""
    P: dict[str, list] = {}
    for e, rows in rows_of.items():
        if e != ev and len(rows) >= MIN_ALLIANCES:
            ix, X, y = design(rows)
            for t, v in zip(ix, solve(X, y)):
                P.setdefault(t, []).append(v)
    return {t: float(np.mean(v)) for t, v in P.items()}


def parts(rows: list, split: dict, other: dict[str, float]) -> dict:
    """{(match, alliance): (tracker x others, rating x others, tracker x rating, rating x rating)}. split: {(match, alliance): {team: fuel}},
    fuel in any unit: it is scaled to the official count."""
    ix, X, y = design(rows)
    out = {}
    for i, (m, al, ts, n) in enumerate(rows):
        s = split.get((m, al))
        if s is None or set(s) != set(ts) or not all(t in other for t in ts) or sum(s.values()) <= 0 or n < MIN_FUEL:
            continue
        k = np.arange(len(rows)) != i
        z, f, o = np.array([s[t] for t in ts], float) * n / sum(s.values()), solve(X[k], y[k])[[ix[t] for t in ts]], np.array([other[t] for t in ts])
        z, f, o = z - z.mean(), f - f.mean(), o - o.mean()
        out[m, al] = (z @ o, f @ o, z @ f, f @ f)
    return out


def slope(P: list) -> float:
    a = np.sum(P, axis=0)
    return a[0] / a[1]


def interval(P: list, Q: list | None = None, n: int = 1000) -> tuple[float, float]:
    """95 % by drawing alliances again: of the slope, or with Q (the same alliances of another version) of the difference"""
    g, P = np.random.default_rng(1), np.array(P)
    d = [g.integers(0, len(P), len(P)) for _ in range(n)]
    v = [slope(P[i]) - (slope(np.array(Q)[i]) if Q is not None else 0) for i in d]
    return tuple(np.percentile(v, [2.5, 97.5]))


def read_split(pattern: str) -> dict:
    """{(match, alliance): {team: fuel}} from exported matches; the human players' part of the bar is taken out of the total by the caller"""
    out = {}
    for p in glob.glob(pattern):
        m = os.path.basename(p)
        if m in LEAVE_OUT or not os.path.exists(p + "/meta.json"):
            continue
        with open(p + "/meta.json") as fh:
            T = json.load(fh)["tables"]
        hp = {r["alliance"]: (r.get("human_player") or 0) / max(r.get("counter_balls") or 0, 1) for r in T["alliance_fuel"] if r["period"] == "total"}
        for al in ("red", "blue"):
            R = [r for r in T["robot_fuel"] if r["period"] == "total" and r["alliance"] == al and r.get("team") and r.get("fuel_est") is not None]
            if len(R) == 3 and sum(r["fuel_est"] for r in R) >= MIN_FUEL:
                out[m, al] = ({str(r["team"]): float(r["fuel_est"]) for r in R}, min(hp.get(al, 0), 0.5))
    return out


def event(rows: list, version: dict, other: dict) -> dict:
    """parts() with the human players' share taken out of each official count, for the split only (the rating keeps the count)"""
    P = parts(rows, {k: v[0] for k, v in version.items()}, other)
    return {k: (a * (1 - version[k][1]), b, c * (1 - version[k][1]), d) for k, (a, b, c, d) in P.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("events", nargs="+")
    ap.add_argument("--new", required=True, help="exported matches (<match>/meta.json); {ev} stands for the event")
    ap.add_argument("--old", help="another version of the same matches, to compare")
    ap.add_argument("--tba", type=Path, default=ROOT / "data" / "tba")
    a = ap.parse_args()
    rows_of = {p.name.split("__")[1]: official(a.tba, p.name.split("__")[1]) for p in sorted(a.tba.glob(f"event__{a.events[0][:4]}*__matches.json"))}
    total: dict[str, list] = {"new": [], "old": []}

    def show(name: str, N: list, O: list) -> None:
        if len(N) < 20:
            print(f"{name}: {len(N)} alliances with other events for all three teams: too few")
            return
        lo, hi = interval(N)
        s = f"{name}: {len(N)} alliances, slope {slope(N):.2f} ({lo:.2f} to {hi:.2f}); without the correction for noise {np.sum(N, 0)[2] / np.sum(N, 0)[3]:.2f}"
        if O:
            lo, hi = interval(N, O)
            s += f" | old {slope(O):.2f}, change {slope(N) - slope(O):+.2f} ({lo:+.2f} to {hi:+.2f})"
        print(s, flush=True)

    for ev in a.events:
        if len(rows_of.get(ev, [])) < MIN_ALLIANCES:
            print(f"{ev}: no official counts in {a.tba}")
            continue
        o = others(rows_of, ev)
        N = event(rows_of[ev], read_split(a.new.format(ev=ev)), o)
        O = event(rows_of[ev], read_split(a.old.format(ev=ev)), o) if a.old else {}
        both = sorted(set(N) & set(O)) if a.old else sorted(N)
        n, q = [N[k] for k in both], [O[k] for k in both] if a.old else []
        total["new"] += n
        total["old"] += q
        show(ev, n, q)
    if len(a.events) > 1:
        show("all", total["new"], total["old"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
