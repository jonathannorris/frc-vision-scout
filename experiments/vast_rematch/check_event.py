"""check_event.py <new matches> --site DIR [--data DIR] [--other DIR] [--out DIR]: is a re-matched event fit to publish? One line a match, then what needs a look.

  <new matches>  folders with meta.json and frames.json (staged/<event>)
  --site         the site's folders of the same matches (data/dashboard; read only)
  --data         the pipeline's own out folder (data/out): stages and camera checks
  --other        a second run of some of the same matches, for example the rehearsal
Checks: every stage ok; nothing the site has is lacking; match length; no piece of the match missing from the recording; names against the site; time unseen; every ball of the score bar given to somebody or marked as
without a source, and no unusual share of a match without one; the delay between launch and score bar not at a limit (--data); attempts not below the fuel in any period (but for alliances marked attempts_low); people's throws counted one way in the whole event (--data); robot angles there; dead time and defence worked out for the
robots seen enough; the video shows the play the official result is of; a bumper number read with a high margin sits on a robot of that name; the season files build from the new folders. FAULT = do not publish, look = a person or Claude looks at it. Exit code 1 when there is a FAULT.
"""
import argparse
import csv
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
GAP_S = 10          # s of the match missing from the recording: more is a fault


def fuel(meta: dict) -> dict:
    return {str(r["team"]): r["fuel_est"] or 0 for r in meta["tables"]["robot_fuel"] if r["period"] == "total" and r.get("team") and not r.get("withheld")}


def periods(meta: dict) -> tuple[list[str], list[str]]:
    """(faults, looks) of the balls' bookkeeping, period by period."""
    bad, look, T = [], [], meta["tables"]
    for r in T["alliance_fuel"]:
        s = (r["robots_est"] or 0) + (r["human_player"] or 0) + (r["unattributed"] or 0)
        if r["counter_balls"] is not None and abs(s - r["counter_balls"]) > 1:
            bad.append(f"{r['alliance']} {r['period']}: {s} balls given out, the bar has {r['counter_balls']}")
        if r["period"] == "total" and (r["counter_balls"] or 0) >= 40 and (r["unattributed"] or 0) > 0.1 * r["counter_balls"]:
            look.append(f"{r['alliance']}: {r['unattributed']} of {r['counter_balls']} balls without a source")
    shots = {(r["slot"], r["period"]): r for r in T.get("robot_launches") or [] if not r.get("withheld")}      # withheld: perhaps absent, a row without numbers
    if not shots:
        bad.append("no table of attempts")
    for al in ("red", "blue"):
        if all(r["source"] == "none" for r in shots.values() if r["alliance"] == al):
            look.append(f"{al}: attempts not counted (source none)")
    for r in (r for r in T["robot_fuel"] if not r.get("withheld")):
        c = shots.get((r["slot"], r["period"]))
        if c and c["shots"] is not None and not c.get("attempts_low") and (r["fuel_est"] or 0) > c["shots"] + 1:
            bad.append(f"{r['team']} {r['period']}: {r['fuel_est']} fuel from {c['shots']} attempts")
    return bad, look


def walls(d: Path) -> list[str]:
    """Is the match's camera fit proven at both alliance walls (field.check_walls)? Fits made before that check have no answer and say nothing."""
    f = d / "calibration.json"
    c = json.loads(f.read_text()) if f.exists() else {}
    w = ((c.get("camera_check") or {}).get("walls") or {}).get("walls_to_look_at") or {}
    return [f"look camera fit{' of ' + c['reused_from'] if c.get('reused_from') else ''} not proven at the {side} wall: {why}" for side, why in w.items()]


def per_fuel(meta: dict) -> dict:
    """{alliance: attempts per fuel its robots scored}, where the attempts of all three were counted and they scored more than 30."""
    f, T = fuel(meta), [r for r in meta["tables"].get("robot_launches") or [] if r["period"] == "total"]
    out = {}
    for al in ("red", "blue"):
        rows = [r for r in T if r["alliance"] == al]
        got = sum(f.get(str(r["team"]), 0) for r in rows)
        if len(rows) == 3 and all(r.get("shots") is not None for r in rows) and got > 30:
            out[al] = sum(r["shots"] for r in rows) / got
    return out


def attempts_odd(ratios: list[dict]) -> str | None:
    """A counter that counts something else shows in the event's middle: 25 events lie between 1.07 and 1.63 attempts per fuel, Utah had 3.4 (24 Dec 2026: caught only
    before the upload; one robot with 775 attempts for 8 fuel)."""
    v = sorted(x for r in ratios for x in r.values())
    if len(v) >= 6 and not 0.95 <= (mid := v[len(v) // 2]) <= 2.0:
        return f"{mid:.2f} attempts per fuel in the middle of {len(v)} alliances, other events have 1.07 to 1.63: the counter is wrong here"
    return None


def without_source(meta: dict, fit: dict | None = None, fps: float = 30) -> tuple[float | None, list[str]]:
    """(share of the match's fuel without a source, looks). fit: fuel_report.json kernel.fit, the delay between launch and score bar. On real matches with a clear
    fit it spreads by 0.43 to 2.7 s round a middle of 2.4 to 3.7 s; 2026onwin_qm9 had 0.06 s, a wrong fit, and 19.5 % of its fuel without a source."""
    T, look = [r for r in meta["tables"]["alliance_fuel"] if r["period"] == "total"], []
    bar, none = sum(r["counter_balls"] or 0 for r in T), sum(r["unattributed"] or 0 for r in T)
    share = round(none / bar, 3) if bar else None
    if bar >= 100 and none > 0.08 * bar:
        look.append(f"{none} of {bar} fuel without a source")
    if fit and fit.get("scale_frames"):
        spread, middle = fit["shape"] ** 0.5 * fit["scale_frames"] / fps, fit["mean_s"]
        if fit.get("refitted_from_spread_s") is not None:
            look.append(f"delay to the score bar fitted again, first spread {fit['refitted_from_spread_s']} s, now {spread:.2f} s")
        elif spread < 0.4 or spread > 2.7:
            look.append(f"delay to the score bar spreads by {spread:.2f} s")
        if bar >= 100 and not 2.3 <= middle <= 3.7:
            look.append(f"delay to the score bar {middle:.1f} s")
    return share, look


def gaps(meta: dict, frames: dict) -> list[str]:
    """[] or a line for every piece of the match that is missing from the recording (frc_vision_scout.clock_gap, read from the clock itself, so it also finds those of
    matches made before that rule). Over GAP_S in the middle of the match is a fault: decide whether the match stays. At the buzzer it is a look: the last seconds
    of a recording are missing at whole events (Windsor 2026)."""
    import pandas as pd

    from frc_vision_scout import stalls as ST
    from frc_vision_scout.seasons.y2026 import clock_gap as CG

    fps, n = float(meta["fps"]), int(frames.get("frames") or meta["frames"])
    v, S = [None] * n, (frames.get("overlay") or {}).get("timer_s") or []
    for (a, x), b in zip(S, [y[0] for y in S[1:]] + [n]):
        v[a:b] = [x] * (min(b, n) - a)
    T, ev = pd.DataFrame({"frame": range(n), "timer_s": pd.Series(v, dtype=float)}), dict(meta["events"])
    fm = ST.frame_map_of(meta.get("broadcast_stalls"))
    if not fm.empty:
        T, ev = fm.to_match_rows(T, keep_unseen=True), {k: int(fm.to_m(x)) if isinstance(x, int) else x for k, x in ev.items()}
    out = []
    for g in CG.find(T.set_index("frame")["timer_s"], ev, fps):
        end = g["frame"] >= ev["match_end"] - fps
        out.append(f"{'FAULT' if g['missing_s'] > GAP_S and not end else 'look'} {g['missing_s']:.0f} s missing from the recording{' at the buzzer' if end else ''}, "
                   f"clock {CG.clock(g['clock'][0])} to {CG.clock(g['clock'][1])}")
    return out


def other_play(meta: dict, frames: dict) -> list[str]:
    """[] or one look: the bar does not fit the official result, so the video may show a play that was replayed (frc_vision_scout.right_play)."""
    from frc_vision_scout import right_play as RP
    from frc_vision_scout.match_window import value_at

    hub = {al: ((meta.get("tba") or {}).get(al) or {}).get("hub") or {} for al in ("red", "blue")}
    if not any(hub.values()):
        return []
    if meta.get("video_of_replayed_play"):
        return ["look the video shows a play that was replayed (known): the official result is another play's"]
    at = (meta.get("events") or {}).get("teleop_start")
    T = {r["alliance"]: r.get("counter_balls") for r in meta["tables"]["alliance_fuel"] if r["period"] == "total"}
    bar = {al: (None if at is None else value_at((frames.get("overlay") or {}).get(f"{al}_fuel"), at + round(float(meta["fps"]))) or 0, T.get(al)) for al in hub}
    off = {al: (h.get("autoCount"), h.get("totalCount")) for al, h in hub.items()}
    return [f"look the video may show a play that was replayed: {al} auto {bar[al][0]}, official {off[al][0]}; total {bar[al][1]}, official {off[al][1]}" for al in RP.off(bar, off)]


AUTO_LOOK = 5      # fuel; 1,500 published matches, 2 Jan 2027: 16 of 3,000 alliances were further from the official count, 2,452 met it exactly


def autos_off(meta: dict) -> list[str]:
    """Autonomous fuel of an alliance far from the official count: the bar stood still or could not be read around the start of teleop, so its fuel was filed by the launches."""
    off = meta.get("official") or {}
    return [f"look {r['alliance']}: autonomous fuel {r['counter_balls']}, official {a}" for r in meta["tables"]["alliance_fuel"] if r["period"] == "auto" and r.get("counter_balls") is not None
            and (a := (off.get(r["alliance"]) or {}).get("auto")) is not None and abs(r["counter_balls"] - a) > AUTO_LOOK]


def reads_against_names(reads: list[dict], meta: dict, frames: dict, least: float = 12) -> tuple[int, int]:
    """(right, wrong): bumper numbers read with a margin of at least `least`, against the sure name of the tracked robot they were read on. The names are made with
    these reads, so this finds contradictions; it proves nothing. Boxes of some layouts are shifted down between the two files: the shift that fits most is used."""
    def iou(a, b):
        w = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
        return w / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w + 1e-9)

    f0, team, R = frames["tracks_f0"], {s: x.get("team") for s, x in meta["robots"].items()}, []
    for q in reads:
        if q.get("box") and (q.get("margin") or 0) >= least and q.get("source") == "automatic":
            i = q["frame"] - f0
            R.append((q, i, {s: [t[k][i] for k in ("b0", "b1", "b2", "b3")] for s, t in frames["tracks"].items() if 0 <= i < len(t["x"]) and t["b0"][i] is not None}))
    moved = lambda b, dy: [b[0], b[1] + dy, b[2], b[3] + dy]      # noqa: E731
    fits = lambda dy: sum(any(iou(moved(q["box"], dy), c) > 0.5 for c in B.values()) for q, _, B in R[:40])      # noqa: E731
    dy, right, wrong = max(range(-420, 421, 6), key=lambda d: (fits(d), -abs(d))) if R else 0, 0, 0
    for q, i, B in R:
        s = max(B, key=lambda s: iou(moved(q["box"], dy), B[s]), default=None)
        if s is None or iou(moved(q["box"], dy), B[s]) < 0.5 or (frames["tracks"][s].get("id_state") or "")[i:i + 1] != "C":
            continue
        right, wrong = (right + 1, wrong) if str(team.get(s)) == str(q["team"]) else (right, wrong + 1)
    return right, wrong


def mac_way(use: dict | None, refused: list[str], device) -> str | None:
    """How a Mac ran a network: "neural", or "graphics" after a refusal or with Core ML off (then there is no record of use). None elsewhere."""
    return ("graphics" if refused else "neural") if use else "graphics" if str(device) == "mps" else None


# Events that keep another finder than their screen's: event -> (the finder they were made with, why). For these whole events and this one file only.
_LIKE = "2 Jan 2027: eight matches run with both finders, no name changed, places 0.2 ft apart, robots not seen 14.4 s a match with it and 15.7 s with the screen's own"
ACCEPTED_FINDERS = {e: ("robot_pose.pt", _LIKE) for e in ("2026mosl", "2026tuak", "2026tuhc", "2026tuis5")}


def wrong_finder(event: str, broadcast: dict | None, weights: str | None) -> str | None:
    """Some screens have a robot finder of their own (layout.LAYOUT_WEIGHTS). weights: the file the match was made with, None when not recorded."""
    from frc_vision_scout import layout as L

    want = L.LAYOUT_WEIGHTS.get(L.composite_name(L.spec_from(broadcast)) or "")
    if want and not weights:
        return f"look its screen needs the finder {want}, and the record does not say which one made it"
    if not want or Path(weights).name == want:
        return None
    file, why = ACCEPTED_FINDERS.get(event, (None, None))
    if Path(weights).name == file:
        return f"accepted: made with the finder {file}, not {want} ({why})"
    return f"FAULT its screen needs the finder {want}, it was made with {Path(weights).name}"


def accepted_once(notes: dict) -> tuple[dict, list[str]]:
    """(notes without the accepted exceptions, each exception once with the number of its matches)"""
    n = Counter(x for v in notes.values() for x in v if x.startswith("accepted"))
    return {m: [x for x in v if not x.startswith("accepted")] for m, v in notes.items()}, [f"{k} matches {x}" for x, k in n.items()]


def finders_mixed(rows: list[dict], what: str = "finder") -> str | None:
    """A Mac's finder and photo matcher give slightly other numbers on the Neural Engine than on the graphics part: one event, one way."""
    n = Counter(r[what] for r in rows if r.get(what))
    return f"the {what} ran on {' and '.join(f'{k} in {v} matches' for k, v in sorted(n.items()))}" if len(n) > 1 else None


def places_mixed(metas: dict) -> str | None:
    """Places of robots out of sight come from the smoother or from hidden_places.csv (FRC_TRACK_GAPS): one event, one way. metas: match -> does its meta.json have hidden_places?"""
    with_, without = (sorted(m for m, x in metas.items() if x is y) for y in (True, False))
    few = min(with_, without, key=len)
    return f"places of robots out of sight made in two ways: {len(with_)} matches with hidden_places, {len(without)} without ({', '.join(few[:5])})" if few else None


def versions_mixed(made: dict) -> list[str]:
    """One event, one version of the results (version.py), step by step. made: (match, step) -> version, None without a mark. A step made two ways is a fault, but for single matches
    made again from an earlier step on: where fuel and export have one version in the whole event, the detections and tracks of some may have that version too beside one
    older one. That, and steps of different versions that are the same in every match (a later rerun of the event from that step on), is a look."""
    by = {}
    for (m, step), v in sorted(made.items()):
        by.setdefault(step, {}).setdefault(v or "no mark", []).append(m)
    last = {v for step in ("fuel", "export") for v in by.get(step, ())}
    out = []
    for step, vs in sorted(by.items()):
        if len(vs) < 2:
            continue
        if step in ("detections", "tracks") and len(last) == 1 and len(vs) == 2 and last <= set(vs):
            new = vs[next(iter(last))]
            out.append(f"look {step}: {len(new)} matches made again from an earlier step on ({', '.join(new[:5])}{', ...' if len(new) > 5 else ''}), the others older ones")
        else:
            out.append(f"FAULT {step} made with more than one version: " + "; ".join(f"{v} in {len(x)} matches ({', '.join(x[:3])}{', ...' if len(x) > 3 else ''})" for v, x in sorted(vs.items())))
    if not out and len({v for vs in by.values() for v in vs}) > 1:
        out = ["look the steps are of different versions: " + ", ".join(f"{step} {next(iter(vs))}" for step, vs in sorted(by.items()))]
    return out


def throws_mixed(reports: dict) -> str | None:
    """People's throws come from the newer counter alone or from both counters (FRC_THROWS_BOTH; by default it goes by the screen): one screen of an event, one way.
    reports: match -> its view_launches_report.json; matches not counted in the field camera say nothing."""
    kinds = {m: any(t.get("counts") == "both_counters" for t in (x.get("throws") or {}).values()) for m, x in reports.items() if x.get("source") == "field_camera_v3"}
    both, one = (sorted(m for m, x in kinds.items() if x is y) for y in (True, False))
    few = min(both, one, key=len)
    return f"people's throws counted in two ways: {len(both)} matches with both counters, {len(one)} without ({', '.join(few[:5])})" if few else None


def main() -> int:
    import quality_check as Q
    import together as T

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("new", type=Path)
    ap.add_argument("--site", type=Path, required=True)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--other", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--expect", type=int, help="so many matches must be there")
    a = ap.parse_args()
    ms = sorted((d.name for d in a.new.iterdir() if (d / "frames.json").exists()), key=lambda m: (len(m), m))
    with tempfile.TemporaryDirectory() as t:
        os.environ.update(FRC_DEFENCE_CACHE=f"{t}/defence.json", FRC_DEAD_TIME_CACHE=f"{t}/dead.json", FRC_DASH_EXTRAS="")
        from frc_vision_scout import dashboard_season as S

        (Path(t) / "dash").mkdir()
        for m in ms:
            (Path(t) / "dash" / m).symlink_to((a.new / m).resolve())
        figures: dict = {}
        season, extra = S.build_season(Path(t) / "dash", figures=figures), {}
        for m in ms:
            meta = json.loads((a.new / m / "meta.json").read_text())
            extra[m] = (S.DeadTimeCache().match(a.new / m, meta), S.DefenceCache().match(a.new / m, meta))
    lim, rows, ratios, notes = json.loads((HERE / "quality_limits.json").read_text()), [], [], defaultdict(list)
    if a.expect and len(ms) != a.expect:
        notes["event"].append(f"FAULT {len(ms)} matches, {a.expect} expected")
    if set(figures) != set(ms):
        notes["event"].append(f"FAULT the season files leave out {sorted(set(ms) - set(figures))}")
    for m in ms:
        d, n = a.new / m, notes[m]
        meta, fr, q = json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_text()), Q.measure(d)
        r = {"match": m, "match_s": q["match_s"], "seen": q["seen"], "confirmed": q.get("confirmed"), "unknown": q.get("unknown"), "balls": q["balls"],
             "attempts": sum(x.get("shots") or 0 for x in meta["tables"].get("robot_launches") or [] if x["period"] == "total")}
        if a.data and (a.data / m / "status.json").exists():
            status = json.loads((a.data / m / "status.json").read_text())
            st, det = status["stages"], (status.get("info") or {}).get("detector") or {}       # the detect stage's settings; none where the detections were there before the batch
            n += [x] if (x := wrong_finder(m.split("_")[0], meta.get("broadcast"), det.get("weights"))) else []
            n += [f"FAULT stage {k} {v['status']}: {str(v.get('error'))[:100]}" for k, v in st.items() if v["status"] not in ("ok", "adopted", "skipped")]
            Q.measure_data(q, a.data / m, meta["events"])
            done = {k: (st.get(k) or {}).get("result") or {} for k in ("detect", "match")}
            for what, use, parts, device in (("finder", done["detect"].get("neural_engine"), [done["detect"].get("neural_engine") or {}], det.get("device")),
                                             ("matcher", done["match"].get("neural_matcher"), (done["match"].get("neural_matcher") or {}).values(), done["match"].get("gpu"))):
                why = [v["refused"] for v in parts if v.get("refused")]
                if way := mac_way(use, why, device):
                    r[what] = way
                n += [f"look the {what}'s Neural Engine was refused: {w[:100]}" for w in why]
            r["seconds"] = round(sum(v.get("seconds") or 0 for k, v in st.items() if k != "calibration"))
            if (a.data / m / "auto_reads.json").exists():
                r["reads_right"], r["reads_wrong"] = reads_against_names(json.loads((a.data / m / "auto_reads.json").read_text())["reads"], meta, fr)
                if r["reads_wrong"] > 0.05 * (r["reads_right"] + r["reads_wrong"]):
                    n.append(f"look {r['reads_wrong']} of {r['reads_right'] + r['reads_wrong']} clear bumper reads lie on a robot with another sure name")
        elif a.data:
            n.append("FAULT no status.json")
        n += walls(a.data / m) if a.data else []
        n += [f"look {x['why']}" for x in Q.suspicious([dict(q)], lim)]
        rep = a.data / m / "fuel_report.json" if a.data else None
        rep = json.loads(rep.read_text()) if rep and rep.exists() else {}
        ratios.append(per_fuel(meta))
        n += [f"look {al}: {x:.1f} attempts per fuel" for al, x in ratios[-1].items() if x > 3]
        r["no_source"], odd = without_source(meta, (rep.get("kernel") or {}).get("fit"), float(meta["fps"]))
        n += [f"look {x}" for x in odd]
        bad, look = periods(meta)
        n += [f"FAULT {x}" for x in bad] + [f"look {x}" for x in look] + other_play(meta, fr) + autos_off(meta) + gaps(meta, fr)
        gone = {s for s, x in meta["robots"].items() if x.get("absent") or x.get("identity_method") == "absent" or x.get("doubtful")}
        h = (fr.get("headings") or {}).get("robots") or {}
        r["angle"] = round(sum(c in "fa" for t in h.values() for c in t["sure"]) / max(1, sum(len(t["sure"]) for t in h.values())), 3)
        if [s for s in fr["tracks"] if s not in gone and s not in h]:
            n.append("FAULT robot angles missing")
        for name, v in zip(("dead time", "defence"), extra[m]):
            none = [s for s in fr["tracks"] if s not in gone and v.get(s) is None]
            r[name.replace(" ", "_")] = round(sum(x or 0 for s, x in v.items() if s not in gone), 1)
            if len(none) > 2:
                n.append(f"look {name} not worked out for {len(none)} robots")
        for other, p in (("site", a.site), ("other", a.other)):
            if not p or not (p / m / "frames.json").exists():
                if other == "site":
                    n.append("look not on the site")
                continue
            om, oq = json.loads((p / m / "meta.json").read_text()), Q.measure(p / m)
            if {str(x.get("team")) for x in om["robots"].values()} != {str(x.get("team")) for x in meta["robots"].values()}:
                n.append(f"FAULT other teams than {other}")
            miss = [x for x in T.lacking(p / m, d) if x.rsplit(".", 1)[-1] not in ("withheld", "doubtful", "robots_in_doubt")]      # marks of a robot that may be absent: gone when it is settled
            if meta.get("human_throws_partly_shown"):      # another sentence in place of the old one
                miss = [x for x in miss if not x.startswith("meta.json: human_throws_not_shown")]
            n += [f"FAULT lacks {x}" for x in miss[:5]]
            if abs(oq["match_s"] - q["match_s"]) > 1.5:
                n.append(f"look match length {q['match_s']} s, {other} {oq['match_s']}")
            away = T.renamed(m, p / m, d)
            r[f"renamed_s_{other}"] = round(sum(x["seconds"] for x in away), 1)
            sure = sum(x["seconds"] for x in away if x["grade_a"] == x["grade_b"] == "C")
            if sure >= 3:
                n.append(f"look {sure:.0f} s under another sure name than {other}")
            if q["seen"] < oq["seen"] - 0.05:
                n.append(f"look seen {100 * q['seen']:.0f} % of the time, {other} {100 * oq['seen']:.0f}")
            fa, fb = fuel(om), fuel(meta)
            r[f"fuel_moved_{other}"] = round(sum(abs(fa.get(k, 0) - fb.get(k, 0)) for k in set(fa) | set(fb)) / 2)
            n += [f"look {k}: fuel {fa.get(k)} > {fb.get(k)} ({other})" for k in sorted(set(fa) & set(fb)) if abs(fa[k] - fb[k]) > 50]
            r[f"bar_same_{other}"] = om["final"] == meta["final"]
            if om["final"] != meta["final"]:
                n.append(f"look the final score bar reads otherwise than {other}")
        rows.append(r)
    for what in ("finder", "matcher"):
        if mixed := finders_mixed(rows, what):
            notes["event"].append(f"FAULT {mixed}")
    if mixed := places_mixed({m: "hidden_places" in json.loads((a.new / m / "meta.json").read_text()) for m in ms}):
        notes["event"].append(f"FAULT {mixed}")
    counted = {m: a.data / m / "view_launches_report.json" for m in ms} if a.data else {}
    screens = {}
    for m, p in counted.items():
        if p.exists():
            b = json.loads((a.new / m / "meta.json").read_text()).get("broadcast") or {}
            screens.setdefault((b.get("bar"), b.get("field_y0")), {})[m] = json.loads(p.read_text())
    notes["event"] += [f"FAULT {mixed}" for reports in screens.values() if (mixed := throws_mixed(reports))]
    made, events = {}, {m.split("_")[0] for m in ms}
    for d in [a.new / m for m in ms] + sorted(d for e in events for d in a.site.glob(f"{e}_*") if d.name not in ms and (d / "meta.json").exists()):
        has = json.loads((d / "meta.json").read_text()).get("made_with") or {}
        made.update({(d.name, step): has.get(step) for step in ("detections", "tracks", "fuel", "export")})
    notes["event"] += versions_mixed(made)
    if odd := attempts_odd(ratios):
        notes["event"].append(f"FAULT {odd}")
    cols = list(dict.fromkeys(k for r in rows for k in r))
    print(" ".join(f"{c[:12]:>12}" for c in cols))
    for r in rows:
        print(" ".join(f"{str(r.get(c, '')).split('_', 1)[-1] if c == 'match' else r.get(c, '')!s:>12}" for c in cols))
    mean = lambda c: (lambda v: round(sum(v) / len(v), 3) if v else "")([r[c] for r in rows if isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool)])      # noqa: E731
    print(" ".join(f"{('mean' if c == 'match' else mean(c))!s:>12}" for c in cols))
    notes, accepted = accepted_once(notes)
    for m, n in notes.items():
        for x in n:
            print(f"{m}: {x}")
    for x in accepted:
        print(x)
    faults = sum(x.startswith("FAULT") for n in notes.values() for x in n)
    print(f"{len(ms)} matches, {len(season['teams'])} teams in the season files, {faults} faults, {sum(map(len, notes.values())) - faults} to look at")
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        with open(a.out / "check.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, cols)
            w.writeheader()
            w.writerows(rows)
        (a.out / "notes.txt").write_text("".join(f"{m}: {x}\n" for m, n in notes.items() for x in n) + "".join(f"{x}\n" for x in accepted))
    return int(faults > 0)


if __name__ == "__main__":
    raise SystemExit(main())
