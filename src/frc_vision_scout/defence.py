"""Close defence per robot and match, from the site's exported files: seconds a robot spends within 5 ft of an opponent on
the opponents' side of the field; and the same seconds seen from that opponent, the time a robot was defended.

    uv run python -m frc_vision_scout.defence            # work out what the cache lacks and print a summary

The rule (that of data/work/dead_defence_20261206, defence_v3, its zone clause only). A frame of teleop counts for a robot when
  - an opposing robot's centre is within CLOSE_FT of its own,
  - both are past the neutral zone on that opponent's side (contact in the neutral zone is not counted),
  - both positions are usable: detected, seen in an alliance camera, or inside a gap of at most GAP_S,
  - the video runs: frames where the match clock stands still for more than STALL_S, and the cuts of a broadcast stall
    (meta broadcast_stalls / match_window), are left out; the robots' positions are held over a cut, so its frames are taken out before
    gaps and standing robots are looked for,
  - the robot has not stopped: not inside STOPPED_S seconds spent within STOPPED_FT (a dead or stuck robot beside an opponent is
    not defending).
Checked against video on 22 Dec 2026, judged blind from pictures by a Claude agent, no person, before the last point was added: of 24
random stretches, half from Houston, 22 were defence (7 of them with doubt), 1 was collecting balls beside an opponent, 1 a stopped
robot; no wrong team number among the 16 that could be read. Of 6 robots with none, 5 rightly; the sixth blocked opponents in the
neutral zone. The last point was first 1.5 ft in 10 s. Of 10 stretches that took out, 5 were defence by a robot holding its place, so
it is 1 ft in 15 s now: chosen on those cases, it leaves out all 6 stopped or stuck robots seen (78 to 100 % of their time) and keeps
3 of the 5 defenders whole; the other 2, both doubtful (perhaps hooked on an opponent, perhaps hung up on a bump), it still takes out.
It takes out 1.6 % of the seconds and has had no check on other cases.
Defended (`defd_s`, since rule 4): seconds in which at least one opponent does the above to the robot. Two defenders at once count once.
It follows from the same frames, but these seconds have had no check against video of their own.
A robot is counted in a match (its number is not None) when its position is usable for at least MIN_USABLE of teleop: with less,
a small number would say "no defence" where it was only not seen. On 22 Dec 2026 that left out 119 of 12,109 robots that played (1.0 %;
the median robot is usable for 95 %). No-shows and withheld robots are left out by dashboard_season.

dashboard_season joins `match_defence` into season_matches.json ("def_s" and "defd_s" per slot) and season.json (see its docstring). Results are
kept in data/analysis/defence_cache.json, keyed by match and by the export they were made from (exported_at, size of frames.json) and
RULE, so a season build reads the frames.json of new or changed matches only. numpy is imported when a match is worked out.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RULE = 6                 # raise it when the rule changes: every cached result is then worked out again
CLOSE_FT, GAP_S, STALL_S = 5.0, 2.0, 1.3
STOPPED_S, STOPPED_FT = 15.0, 1.0
MIN_USABLE = 0.6         # of teleop
PLAYED_S = 10.0          # a robot "played defence" in a match with this much of it (the page's word for it)
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
FT_M = 0.3048


def _runs(mask):
    import numpy as np
    d = np.diff(np.concatenate([[0], np.asarray(mask, np.int8), [0]]))
    return zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1))


def cut_frames(meta, f):
    """per frame of f: in a cut of a broadcast stall"""
    import numpy as np
    out = np.zeros(len(f), bool)
    for a, b, *_ in (meta.get("broadcast_stalls") or {}).get("cuts") or (meta.get("match_window") or {}).get("cuts") or []:
        out |= (f >= a) & (f < b)
    return out


def _stopped(x, y, use, fps):
    """frames inside STOPPED_S seconds in which the robot stays within STOPPED_FT (looked at five times a second or more)"""
    import numpy as np
    step = max(1, int(fps // 6))
    xs, ys = np.where(use, x, np.nan)[::step], np.where(use, y, np.nan)[::step]
    k = int(round(STOPPED_S * fps / step))
    out = np.zeros(len(xs), bool)
    if len(xs) < k:
        return np.zeros(len(x), bool)
    a, b = np.lib.stride_tricks.sliding_window_view(xs, k), np.lib.stride_tricks.sliding_window_view(ys, k)
    seen = np.isfinite(a).mean(1) >= MIN_USABLE
    size = np.full(len(a), np.inf)
    size[seen] = np.hypot(np.nanmax(a[seen], 1) - np.nanmin(a[seen], 1), np.nanmax(b[seen], 1) - np.nanmin(b[seen], 1))
    for i in np.flatnonzero(size <= STOPPED_FT * FT_M):
        out[i:i + k] = True
    return np.repeat(out, step)[:len(x)]


def close_defence(meta: dict, frames: dict, neutral: tuple[float, float]) -> dict[str, dict]:
    """{slot: {"def_s", "defd_s", "usable"}}: seconds of close defence, seconds it was defended itself, and the share of teleop (while the video ran) its position was usable for. `neutral` is
    the neutral zone's (low, high) x in metres; the blue alliance's side is below it, the red one's above."""
    import numpy as np
    fps, f0, ev = float(meta["fps"]), int(frames["tracks_f0"]), meta["events"]
    tracks = frames.get("tracks") or {}
    n = max((len((tracks.get(s) or {}).get("status") or "") for s in SLOTS), default=0)
    if not n or ev.get("teleop_start") is None or ev.get("match_end") is None:
        return {}
    f = np.arange(f0, f0 + n)
    teleop = (f >= ev["teleop_start"]) & (f < ev["match_end"])
    keep = ~cut_frames(meta, f)
    teleop &= keep                      # a cut is not match time at all
    clock = np.full(n, np.nan)
    steps = (frames.get("overlay") or {}).get("timer_s") or []
    for i, (a, v) in enumerate(steps):
        b = steps[i + 1][0] if i + 1 < len(steps) else f0 + n
        if v is not None and b > f0:
            clock[max(0, a - f0):b - f0] = v
    clock[~teleop] = np.nan             # each phase and each side of a cut by itself: 2:20 stands before teleop too, and a cut holds the clock
    live = teleop.copy()
    edge = np.flatnonzero(np.concatenate([[True], ~(clock[1:] == clock[:-1]), [True]]))
    for a, b in zip(edge[:-1], edge[1:]):
        if (b - a) / fps > STALL_S:   # a run of one value; an unread clock (nan) never makes a run
            live[a:b] = False
    whole_n, live, n = n, live[keep], int(keep.sum())       # from here on without the frames of a cut
    x, y = np.full((6, n), np.nan), np.full((6, n), np.nan)
    use = np.zeros((6, n), bool)
    for k, s in enumerate(SLOTS):
        t = tracks.get(s) or {}
        st = t.get("status") or ""
        if len(st) != whole_n:
            continue
        x[k], y[k] = np.array(t["x"], float)[keep], np.array(t["y"], float)[keep]
        pos = t.get("pos_state")
        c = np.frombuffer((pos if isinstance(pos, str) and len(pos) == whole_n else st).encode(), "S1")[keep]
        use[k] = (c == b"d") | (c == b"v")
        for a, b in _runs(c == b"c"):
            if (b - a) / fps <= GAP_S and a > 0 and b < n:
                use[k, a:b] = True
        use[k] &= np.isfinite(x[k]) & np.isfinite(y[k])
    out, whole, got = {}, max(1, int(live.sum())), np.zeros((6, n), bool)      # got: an opponent defends it
    with np.errstate(invalid="ignore"):
        for k, s in enumerate(SLOTS):
            theirs = (x < neutral[0]) if k < 3 else (x > neutral[1])
            here = use[k] & live & theirs[k]
            pair = {j: here & use[j] & theirs[j] & (np.hypot(x[k] - x[j], y[k] - y[j]) <= CLOSE_FT * FT_M)
                    for j in (range(3, 6) if k < 3 else range(3))}
            near = np.any(list(pair.values()), axis=0)
            if near.any():
                moving = ~_stopped(x[k], y[k], use[k], fps)
                near &= moving
                for j, p in pair.items():
                    got[j] |= p & moving
            out[s] = {"def_s": round(float(near.sum()) / fps, 1), "usable": round(float((use[k] & live).sum()) / whole, 3)}
    for k, s in enumerate(SLOTS):
        out[s]["defd_s"] = round(float(got[k].sum()) / fps, 1)
    return out


def cache_path(env: str = "FRC_DEFENCE_CACHE", name: str = "defence_cache.json") -> Path:
    """the environment variable overrides"""
    if os.environ.get(env):
        return Path(os.environ[env])
    from .config import PROJECT_ROOT
    return PROJECT_ROOT / "data" / "analysis" / name


class DefenceCache:
    """close_defence of exported matches, kept between season builds (dead_time.py does the same with its own rule)"""
    RULE, NAME, ENV, WHAT, VALUES = RULE, "defence_cache.json", "FRC_DEFENCE_CACHE", "defence", ("def_s", "defd_s")

    def __init__(self, path: Path | None = None):
        self.path, self.new, self.kept = Path(path) if path else cache_path(self.ENV, self.NAME), 0, 0
        try:
            d = json.loads(self.path.read_text())
            self.d = d["matches"] if d.get("rule") == self.RULE else {}
        except (OSError, ValueError, KeyError, AttributeError):
            self.d = {}
        self.neutral = None

    def work_out(self, meta: dict, frames: dict) -> dict[str, dict]:
        if self.neutral is None:
            from .field_geometry import zone_bounds
            self.neutral = tuple(zone_bounds()["neutral_zone"])
        return close_defence(meta, frames, self.neutral)

    def match(self, folder: Path, meta: dict) -> dict[str, float | None]:
        """{slot: seconds (the first of VALUES) or None (not counted)} for one exported match folder; {} when it cannot be worked out"""
        return {s: None if v is None else v[self.VALUES[0]] for s, v in self.numbers(folder, meta).items()}

    def numbers(self, folder: Path, meta: dict) -> dict[str, dict | None]:
        """match() with every one of VALUES: {slot: {name: seconds} or None}"""
        fp = Path(folder) / "frames.json"
        try:
            key = f"{meta.get('exported_at')}|{fp.stat().st_size}"
        except OSError:
            return {}
        mid = meta.get("id") or Path(folder).name
        hit = self.d.get(mid)
        if not hit or hit.get("of") != key:
            try:
                r = self.work_out(meta, json.loads(fp.read_bytes()))
            except (OSError, ValueError, KeyError, TypeError) as e:
                print(f"{self.WHAT}: {mid} left out ({type(e).__name__}: {e})", file=sys.stderr)
                return {}
            hit = self.d[mid] = {"of": key, "s": {s: [*(v[k] for k in self.VALUES), v["usable"]] for s, v in r.items()}}
            self.new += 1
        else:
            self.kept += 1
        return {s: dict(zip(self.VALUES, v)) if v[-1] >= MIN_USABLE else None for s, v in hit["s"].items()}

    def save(self) -> None:
        if not self.new:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.tmp-{os.getpid()}")
        tmp.write_text(json.dumps({"rule": self.RULE, "matches": self.d}, separators=(",", ":")))
        tmp.replace(self.path)


def main() -> int:
    from .config import event_excluded
    from .dashboard_season import default_dash_dir
    cache, vals, out = DefenceCache(), [], 0
    for mp in sorted(default_dash_dir().glob("[!.]*/meta.json")):
        meta = json.loads(mp.read_text())
        if event_excluded(meta.get("event_key") or ""):
            continue
        v = list(cache.match(mp.parent, meta).values())
        out += sum(x is None for x in v)
        vals += [x for x in v if x is not None]
    cache.save()
    print(f"defence: {cache.new} matches worked out, {cache.kept} from {cache.path}; {len(vals)} robots counted, {out} seen too little; "
          f"{sum(x >= PLAYED_S for x in vals) / max(1, len(vals)):.1%} played {PLAYED_S:.0f} s or more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
