"""Reads what timing.py put into the matches' status.json and says where the time went (docs/pipeline.md, "Where the time goes").

    python -m frc_vision_scout.timing 2026onham                          # an event: stages, their parts, and its real time
    python -m frc_vision_scout.timing 2026onham_qm5 2026onham_qm6        # some matches
    python -m frc_vision_scout.timing --root ~/some-run                  # everything in another folder (with <match>/status.json, or out/ or data/out/ in it)
    python -m frc_vision_scout.timing 2026onham --compare ~/some-run     # the same matches there: another folder, event, match, or a saved timing .json
    ... --json | --csv | --all (every small part)

Without --root: the pipeline's own folder (FRC_OUT_DIR). With a season queue's folder as --root its own work around the matches is shown too, and events whose
folders are packed already come from the summary the queue kept. Reads only; needs no video, no card and no network.

Files written before 27 Dec 2026 have no `timing`: their stages show the seconds they have, the few parts that were noted, and a start reckoned from the end.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

from . import timing as TM
from .seasons import AFTER_TRACK

ORDER = ("precheck", "overlay", "calibration_measure", "calibration", "detect", "track_noreads", "match", "match_decide", "track_matched", "identify", "track", *AFTER_TRACK)
LAST = "export" if AFTER_TRACK else "track"      # a match with this stage is finished
LABEL = {"shots": "attempts (shots)"}      # as people read them; --json and --csv keep the keys of status.json
MEASURE = "calibration_measure"            # kept in info, not among the stages
GAP_S, LONG_S = 60.0, 600.0                # a pause that is named; one that somebody made, not the pipeline
FINISHED = ("ok", "adopted")


# ============================================================================ one match
def old_parts(stage: str, rec: dict) -> dict:
    """The parts of a record without `timing`, from the seconds some stages noted before."""
    r = rec.get("result") if isinstance(rec.get("result"), dict) else {}
    num = lambda d, k: d.get(k) if isinstance(d.get(k), (int, float)) else 0.0      # noqa: E731
    if stage == "detect" and (s := r.get("seconds_split")):
        got = {"waiting for the next picture": num(s, "decoder_wait"), "network on the field picture": num(s, "network_field"), "handing batches to the helpers": num(s, "hand_on"),
               "writing the detections": num(s, "table"), "alliance views and bumper pictures, frame by frame, with their network": num(s, "add"),
               "end of the pass": num(s.get("finish") or {}, "all")}
    elif stage == "match" and "embed" in r:
        got = {"loading the matcher": num(r, "model_load_s"), "choosing the pictures": num(r, "load") + num(r, "plan"), "network": num(r, "embed"),
               "waiting for pictures": max(0.0, num(r, "pipe_wall") - num(r, "embed")), "judging and writing the numbers": num(r, "gate") + num(r, "stretches")}
    elif stage == "identify" and (t := r.get("timing_s")):
        got = {"loading the reader": num(t, "model_load_s"), "bumper pictures (kept ones, else from the video)": num(t, "decode_and_crop"), "reading the numbers": num(t, "model_calls_s"),
               "end views": num(t, "end_view_s")}
    else:
        return {}
    return {k: round(v, 2) for k, v in got.items() if v >= 0.005}


def _run(what: str, kind: str, doc: dict, status: str | None) -> dict | None:
    """A stretch of work: {"what", "kind" (stage, task, earlier), "status", "wall", "doc", "spans": [(start, end)], "rough"}."""
    wall, end, start = doc.get("wall_s"), TM.seconds(doc.get("end")), TM.seconds(doc.get("start"))
    if wall is None:
        return None
    rough = start is None
    if rough and end is not None:
        start = end - wall
    spans = [(TM.seconds(a), TM.seconds(b)) for a, b in doc.get("pieces") or ()] or ([(start, end)] if end is not None else [])
    return {"what": what, "kind": kind, "status": status, "wall": float(wall), "doc": doc, "spans": spans, "rough": rough}


def runs(st: dict, since: float | None = None) -> tuple[list[dict], list[str]]:
    """Everything that was run for this match, and the stages taken over from an earlier run (their time is not this run's)."""
    tm, out, before = st.get("timing") or {}, [], []
    recs = list((st.get("stages") or {}).items())
    if isinstance(m := (st.get("info") or {}).get(MEASURE), dict):
        recs.append((MEASURE, m))
    for what, rec in recs:
        if not isinstance(rec, dict) or rec.get("timing") is None and not isinstance(rec.get("seconds"), (int, float)):
            continue
        out.append(_run(what, "stage", rec.get("timing") or {"end": rec.get("at"), "wall_s": rec["seconds"], "parts": old_parts(what, rec)}, rec.get("status")))
    out += [_run(e.get("stage"), "earlier", e, e.get("status")) for e in tm.get("earlier") or ()]
    out += [_run(t.get("what"), "task", t, None) for t in tm.get("tasks") or ()]
    out = [r for r in out if r]
    first = max(TM.seconds(st.get("seeded_at")) or 0.0, (since or 0.0) - 1.0)
    if first > 0:
        before = [r["what"] for r in out if r["spans"] and r["spans"][-1][1] < first]
        out = [r for r in out if not (r["spans"] and r["spans"][-1][1] < first)]
    return out, before


def line(st: dict, since: float | None = None) -> str:
    """A match in one line."""
    got, _ = runs(st, since)
    if not got:
        return "no times"
    spans = [s for r in got for s in r["spans"]]
    by: dict = {}
    for r in got:
        by[r["what"]] = by.get(r["what"], 0.0) + r["wall"]
    big = sorted(by.items(), key=lambda x: -x[1])
    waited = sum((r["doc"].get("waited_s") or 0) + (r["doc"].get("begin_s") or 0) for r in got if r["kind"] != "earlier")
    lost = sum(r["wall"] for r in got if r["kind"] == "earlier")
    return (f"{sum(by.values()):.0f} s of work in {max(b for _, b in spans) - min(a for a, _ in spans) if spans else 0:.0f} s: " + ", ".join(f"{LABEL.get(k, k)} {v:.1f}" for k, v in big[:6])
            + (f", the rest {sum(v for _, v in big[6:]):.1f}" if len(big) > 6 else "") + f"; waited {waited:.0f} s for its turn and for processes to begin"
            + (f"; {lost:.0f} s of it in earlier tries" if lost else ""))


# ============================================================================ many matches
def _stats(at: dict) -> dict:
    """{match: seconds} -> mean, median, slowest."""
    m = max(at, key=at.get)
    return {"mean_s": round(statistics.fmean(at.values()), 2), "median_s": round(statistics.median(at.values()), 2), "slowest_s": round(at[m], 2), "slowest_match": m,
            "total_s": round(sum(at.values()), 1)}


def union(spans: list) -> list:
    """Spans of time joined where they touch."""
    out: list = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def several(spans: list) -> float:
    """Seconds in which two or more of the spans ran."""
    n, since, s = 0, 0.0, 0.0
    for t, d in sorted([(a, 1) for a, _ in spans] + [(b, -1) for _, b in spans]):
        if n >= 2:
            s += t - since
        n, since = n + d, t
    return s


def event_time(spans: list, finished: int) -> dict:
    """The real time of an event: from its first start to its last end, how much of it something ran, and the pauses."""
    if not spans:
        return {}
    u, work = union(spans), sum(b - a for a, b in spans)
    start, end, busy = u[0][0], u[-1][1], sum(b - a for a, b in u)
    gaps = [(b[0] - a[1], a[1]) for a, b in zip(u, u[1:]) if b[0] - a[1] > GAP_S]
    long = sum(g for g, _ in gaps if g > LONG_S)
    rate = lambda s: round(finished * 3600 / s, 1) if s > 0 else None      # noqa: E731
    return {"start": TM.iso(start), "end": TM.iso(end), "elapsed_s": round(end - start, 1), "busy_s": round(busy, 1), "idle_s": round(end - start - busy, 1), "work_s": round(work, 1),
            "at_once": round(work / busy, 2) if busy else None, "several_at_once_s": round(several(spans), 1), "matches_per_hour": rate(end - start),
            "without_long_pauses": {"elapsed_s": round(end - start - long, 1), "matches_per_hour": rate(end - start - long)},
            "pauses": [{"from": TM.iso(at), "seconds": round(g, 1)} for g, at in sorted(gaps, reverse=True)[:10]], "pauses_over_a_minute": len(gaps)}


def made_with(sts: list[dict]) -> dict:
    """Code, networks and settings, each with every value that was met."""
    got: dict = {}

    def note(k, v):
        if v not in (None, "", []) and v not in got.setdefault(k, []):
            got[k].append(v)

    for st in sts:
        S = st.get("stages") or {}
        det, mat, red = ((S.get(k) or {}).get("result") or {} for k in ("detect", "match", "identify"))
        s = det.get("settings") or (st.get("info") or {}).get("detector") or {}
        if s:
            note("card", s.get("gpu_name") or s.get("device"))
            note("torch", s.get("torch"))
            note("detector", Path(str(s.get("weights"))).name if s.get("weights") else None)
            note("compiled detector", "on" if det.get("compiled_sizes") else "off")
            if use := det.get("neural_engine"):
                note("finder on the Neural Engine", f"refused: {use['refused']}" if use.get("refused") else "on")
            if det.get("compiled_refused"):
                note("compiled detector refused", det["compiled_refused"])
        note("matcher", mat.get("model_id"))
        note("reader windows", (red.get("settings") or {}).get("windows"))
        for x in (st.get("timing") or {}).get("setups") or ():
            for k, v in x.items():
                if k != "settings":
                    note(k, v)
            for k, v in (x.get("settings") or {}).items():
                note(k, v)
    return {k: v for k, v in got.items() if v}


def _rows(rs: list[tuple[str, dict]], total: float) -> dict:
    """The numbers of one stage (or task) over the matches: rs = [(match, run)]."""
    wall: dict = {}
    for m, r in rs:
        wall[m] = wall.get(m, 0.0) + r["wall"]
    out = {"matches": len(wall), **_stats(wall), "share": round(sum(wall.values()) / total, 4) if total else 0.0}
    for k, how in (("cpu_s", statistics.fmean), ("waited_s", statistics.fmean), ("begin_s", statistics.fmean), ("peak_mb", max)):
        if v := [r["doc"][k] for _, r in rs if r["doc"].get(k) is not None]:
            out[k] = round(how(v), 2)
    known = [(m, r) for m, r in rs if r["doc"].get("parts")]
    out["parts_known"] = len({m for m, _ in known})
    for k in ("parts", "beside", "passes"):
        names = {n for _, r in known for n in r["doc"].get(k) or ()}
        got = {}
        for n in names:
            at = {m: 0.0 for m, _ in known}
            for m, r in known:
                at[m] += (r["doc"].get(k) or {}).get(n, 0.0)
            got[n] = _stats(at)
        if got:
            out[k] = dict(sorted(got.items(), key=lambda x: -x[1]["total_s"]))
    if known:
        rest = {m: 0.0 for m, _ in known}
        for m, r in known:
            rest[m] += max(0.0, r["wall"] - sum(r["doc"]["parts"].values()))
        out["other"] = _stats(rest)
        out["other"]["share"] = round(sum(rest.values()) / max(1e-9, sum(r["wall"] for _, r in known)), 4)
    return out


def summary(sts: list[dict], title: str | None = None, since: float | None = None) -> dict:
    """The whole answer as plain numbers (--json; saved by the batch and the season queue). since: only what ended after this moment."""
    every, taken = [], {}
    for st in sts:
        got, before = runs(st, since)
        every += [(st.get("match") or "?", r) for r in got]
        for w in before:
            taken[w] = taken.get(w, 0) + 1
    total = sum(r["wall"] for _, r in every)
    pick = lambda kind: [(m, r) for m, r in every if r["kind"] == kind]      # noqa: E731
    names = {r["what"] for _, r in pick("stage")}
    stages = {s: _rows([(m, r) for m, r in pick("stage") if r["what"] == s], total) for s in [*[s for s in ORDER if s in names], *sorted(names - set(ORDER))]}
    tasks = {w: _rows([(m, r) for m, r in pick("task") if r["what"] == w], total) for w in sorted({r["what"] for _, r in pick("task")})}
    early = pick("earlier")
    done = {st.get("match") for st in sts if ((st.get("stages") or {}).get(LAST) or {}).get("status") in FINISHED}
    done &= {m for m, _ in every}
    per = {}
    for m, r in every:
        d = per.setdefault(m, {})
        key = r["what"] if r["kind"] != "earlier" else "earlier tries"
        d[key] = round(d.get(key, 0.0) + r["wall"], 2)
    book = [b for st in sts if (b := (st.get("timing") or {}).get("bookkeeping_s"))]
    return {"title": title, "made_at": TM.iso(time.time()), "matches": len(sts), "with_times": len(per), "finished": len(done), "work_s": round(total, 1),
            "work_per_match_s": round(total / len(per), 1) if per else None, "stages": stages, "tasks": tasks,
            "earlier": {"tries": len(early), "total_s": round(sum(r["wall"] for _, r in early), 1),
                        "by": {f"{r['what']} {r['status']}": sum(1 for _, x in early if (x["what"], x["status"]) == (r["what"], r["status"])) for _, r in early}},
            "event": event_time([s for _, r in every for s in r["spans"]], len(done)), "bookkeeping_s": round(sum(book), 1) if book else None,
            "without_timing": sum(1 for st in sts if not (st.get("timing") or {}).get("setups")), "starts_reckoned": sum(r["rough"] for _, r in every),
            "taken_over": taken, "made_with": made_with(sts), "per_match": per}


# ============================================================================ as text
def clock(s: float | None) -> str:
    if s is None:
        return "-"
    return f"{s:.1f} s" if s < 100 else f"{s / 60:.1f} min" if s < 7200 else f"{s / 3600:.1f} h"


def short(m: str) -> str:
    return m.split("_", 1)[-1]


def _head(w: int) -> str:
    return f"{'seconds a match':<46}{'mean':>8}{'median':>8}{'slowest':>9} {'match':<{w}}{'share':>6}{'waited':>8}{'cpu':>8}{'MB':>7}"


def _row(name: str, r: dict, w: int, share: float | None = None) -> str:
    """w: the width of the match's name; under 12 it stands without its event."""
    n = lambda k, c, f=".1f": f"{r[k]:>{c}{f}}" if r.get(k) is not None else " " * c      # noqa: E731
    return (f"{name:<46.46}{r['mean_s']:>8.1f}{r['median_s']:>8.1f}{r['slowest_s']:>9.1f} {(short(r['slowest_match']) if w < 12 else r['slowest_match']):<{w}}"
            f"{r['share'] if share is None else share:>6.0%}{n('waited_s', 8)}{n('cpu_s', 8)}{n('peak_mb', 7, '.0f')}").rstrip()


def table(d: dict, every: bool = False) -> str:
    """summary() for people."""
    e, out = d.get("event") or {}, []
    out.append(f"{d.get('title') or 'times'}: {d['matches']} matches, {d['finished']} finished; {clock(d['work_s'])} of work, {clock(d['work_per_match_s'])} a match")
    if e:
        w = e["without_long_pauses"]
        out.append(f"real time {clock(e['elapsed_s'])}, from {e['start'][:19].replace('T', ' ')} to {e['end'][:19].replace('T', ' ')} UTC: {e['matches_per_hour']} matches an hour"
                   + (f" ({w['matches_per_hour']} without the pauses over {LONG_S / 60:.0f} minutes, {clock(w['elapsed_s'])})" if w["elapsed_s"] != e["elapsed_s"] else ""))
        out.append(f"a stage ran for {clock(e['busy_s'])} of it, {e['at_once']} at once on average, two or more for {clock(e['several_at_once_s'])}; none ran for {clock(e['idle_s'])}")
        if e["pauses"]:
            out.append(f"pauses over a minute: {e['pauses_over_a_minute']}, the longest " + ", ".join(f"{clock(p['seconds'])} from {p['from'][5:16].replace('T', ' ')}" for p in e["pauses"][:4]))
    w = 8 if len({m.split("_")[0] for m in d["per_match"]}) < 2 else 1 + max(map(len, d["per_match"]))
    out += ["", _head(w)]
    for name, r in [*d["stages"].items(), *((f"+ {k}", v) for k, v in d["tasks"].items())]:
        out.append(_row(LABEL.get(name, name), r, w))
        small, n = 0.0, 0
        for k, p in (r.get("parts") or {}).items():
            s = p["mean_s"] / max(1e-9, r["mean_s"])
            if not every and (s < 0.03 or p["mean_s"] < 0.1):
                small, n = small + p["mean_s"], n + 1
                continue
            out.append(_row(f"    {k}", p, w, s))
        if n:
            out.append(f"    {f'{n} smaller part' + 's' * (n > 1):<42}{small:>8.1f}")
        if (o := r.get("other")) and (every or o["mean_s"] >= 0.05):
            out.append(_row("    other", o, w, o["share"]))
        elif not r["parts_known"] and r["mean_s"] >= 2:
            out.append("    (no parts noted)")
        for k, title in (("passes", "of these"), ("beside", "beside it")):
            if r.get(k):
                out.append(f"    {title}: " + ", ".join(f"{n_} {p['mean_s']:.1f}" for n_, p in r[k].items() if every or p["mean_s"] >= 0.1))
                if out[-1].endswith(": "):
                    out.pop()
    if d["tasks"]:
        out.append("+ work for a match that is no stage of its own, or runs beside one")
    if (x := d["earlier"])["tries"]:
        out.append(f"earlier tries (failed, stopped, or done again): {x['tries']}, {clock(x['total_s'])}: " + ", ".join(f"{k} {n}x" for k, n in x["by"].items()))
    if d.get("bookkeeping_s"):
        out.append(f"status files, written by the main process between the stages: {clock(d['bookkeeping_s'])}")
    if q := d.get("queue"):
        out.append(f"the season queue around the matches ({clock(q.get('whole_s'))} in all): " + ", ".join(f"{k} {clock(v[0])} ({v[1]}x)" for k, v in sorted(q["spent"].items(), key=lambda x: -x[1][0])))
    if d["taken_over"]:
        out.append("taken over from an earlier run, not counted: " + ", ".join(f"{k} {n}" for k, n in d["taken_over"].items()))
    if d["without_timing"]:
        out.append(f"{d['without_timing']} of {d['matches']} matches were made before the times were kept: few parts, no waiting, no processor time, starts reckoned from the ends")
    if made := d.get("made_with"):
        out.append("made with: " + "; ".join(f"{k} {', '.join(map(str, v))}" for k, v in made.items() if every or not k.startswith("FRC_")))
        if not every and (n := sum(k.startswith("FRC_") for k in made)):
            out[-1] += f"; {n} settings (--all or --json shows them)"
    return "\n".join(out)


def rows(d: dict) -> list[dict]:
    """--csv: a line per stage, part and task, and one per number of the event."""
    out, keys = [], ("mean_s", "median_s", "slowest_s", "slowest_match", "total_s")
    for kind, group in (("stage", d["stages"]), ("task", d["tasks"])):
        for name, r in group.items():
            out.append({"kind": kind, "stage": name, "part": "", "matches": r["matches"], **{k: r.get(k) for k in (*keys, "share", "waited_s", "begin_s", "cpu_s", "peak_mb")}})
            for k in ("parts", "beside", "passes"):
                out += [{"kind": k, "stage": name, "part": n, "matches": r["parts_known"], **{x: p[x] for x in keys}} for n, p in (r.get(k) or {}).items()]
            if o := r.get("other"):
                out.append({"kind": "parts", "stage": name, "part": "other", "matches": r["parts_known"], **{x: o[x] for x in keys}})
    out += [{"kind": "event", "stage": k, "total_s": v} for k, v in (d.get("event") or {}).items() if isinstance(v, (int, float))]
    return out


# ============================================================================ two runs side by side
def compare(a: dict, b: dict) -> dict:
    """b against a: stages, tasks, parts and the event's numbers. A stage only one of them has shows None for the other."""
    def two(x, y):
        x, y = (None if v is None else v["mean_s"] for v in (x, y))
        return {"a_s": x, "b_s": y, "more_s": round((y or 0) - (x or 0), 2), "ratio": round(y / x, 3) if x and y is not None else None}

    out = {"a": a.get("title"), "b": b.get("title"), "matches": [a["with_times"], b["with_times"]], "work_per_match_s": [a["work_per_match_s"], b["work_per_match_s"]],
           "event": {k: [(d.get("event") or {}).get(k) for d in (a, b)] for k in ("elapsed_s", "busy_s", "idle_s", "at_once", "matches_per_hour")}, "stages": {}, "made_with": {}}
    for group in ("stages", "tasks"):
        for s in dict.fromkeys([*a[group], *b[group]]):
            x, y = a[group].get(s), b[group].get(s)
            r = two(x, y)
            p, q = ((v or {}).get("parts") or {} for v in (x, y))
            if p and q:
                r["parts"] = {n: two(p.get(n) or {"mean_s": 0.0}, q.get(n) or {"mean_s": 0.0}) for n in dict.fromkeys([*p, *q])}
            out["stages"][s if group == "stages" else f"+ {s}"] = r
    p, q = a.get("made_with") or {}, b.get("made_with") or {}
    out["made_with"] = {k: [p.get(k), q.get(k)] for k in dict.fromkeys([*p, *q]) if p.get(k) != q.get(k)}
    return out


def compare_table(c: dict, every: bool = False) -> str:
    n = lambda v: "-" if v is None else f"{v:.1f}"      # noqa: E731

    def row(name, r):
        return f"{name:<46.46}{n(r['a_s']):>9}{n(r['b_s']):>9}{r['more_s']:>+9.1f}" + (f"{r['ratio'] - 1:>+8.0%}" if r["ratio"] is not None else "")

    out = [f"A: {c['a']} ({c['matches'][0]} matches)", f"B: {c['b']} ({c['matches'][1]} matches)", "", f"{'mean seconds a match':<46}{'A':>9}{'B':>9}{'B - A':>9}"]
    w = c["work_per_match_s"]
    out.append(row("all work", {"a_s": w[0], "b_s": w[1], "more_s": (w[1] or 0) - (w[0] or 0), "ratio": w[1] / w[0] if w[0] and w[1] else None}))
    for s, r in c["stages"].items():
        out.append(row(LABEL.get(s, s), r))
        out += [row(f"    {k}", p) for k, p in (r.get("parts") or {}).items() if every or abs(p["more_s"]) >= 0.2]
    out.append("")
    for k, (x, y) in c["event"].items():
        t = clock if k.endswith("_s") else str
        out.append(f"{ {'elapsed_s': 'real time', 'busy_s': 'a stage ran', 'idle_s': 'none ran', 'at_once': 'stages at once', 'matches_per_hour': 'matches an hour'}[k]:<46}{t(x):>12}{t(y):>12}")
    show = lambda v: ", ".join(map(str, v)) if v else "not noted"      # noqa: E731
    if c["made_with"]:
        out += ["", "made with something else:"] + [f"    {k}: {show(x)} | {show(y)}" for k, (x, y) in c["made_with"].items()]
    return "\n".join(out)


# ============================================================================ files
def read(p: Path):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def out_folder(root: Path) -> Path:
    """The folder with the matches' folders: root itself, or out/ or data/out/ in it."""
    return next((d for d in (root / "data" / "out", root / "out") if d.is_dir()), root)


def order(m: str) -> tuple:
    from .batch import match_order_key

    return match_order_key(m)


def statuses(folder: Path, targets: list[str]) -> list[dict]:
    """The status.json files of matches (whole keys) and events (every match of it); no targets: all there are."""
    names = {p.parent.name for p in folder.glob("*/status.json")}
    pick = {m for m in names if not targets or m in targets or m.split("_")[0] in targets}
    return [{**st, "match": m} for m in sorted(pick, key=order) if isinstance(st := read(folder / m / "status.json"), dict)]


def kept(root: Path, folder: Path, name: str) -> dict | None:
    """The summary that was kept of an event (or an entry of the season queue): its folders may be packed and gone."""
    from .config import WORK_DIR, OUT_DIR

    work = [WORK_DIR] if folder == Path(OUT_DIR) else []
    for p in (root / "timing" / f"{name}.json", *(w / "batch" / "events" / name / "timing.json" for w in [folder.parent / "work", *work])):
        d = read(p)
        if d and (s := d.get("summary", d)).get("stages") is not None:
            return s
    return None


def queue_part(root: Path, name: str) -> dict | None:
    """What the season queue itself did for an entry that is being run."""
    return ((read(root / "state.json") or {}).get("timing") or {}).get(name)


def gather(root: Path | None, targets: list[str], only: set | None = None) -> tuple[dict | None, list[dict]]:
    """(summary, the status files it is from). only: these matches."""
    from .config import OUT_DIR

    files = [t for t in targets if t.endswith(".json")]
    if files:
        d = read(Path(files[0]).expanduser()) or {}
        return (d.get("summary", d) if (d.get("summary", d)).get("stages") is not None else None), []
    base = Path(root).expanduser() if root else Path(OUT_DIR)
    folder = out_folder(base)
    sts = [st for st in statuses(folder, targets) if only is None or st["match"] in only]
    title = " ".join(targets) or str(base)
    if not sts:
        return (kept(base, folder, targets[0]) if len(targets) == 1 else None), []
    d = summary(sts, title if not root or not targets else f"{title} in {base}")
    if len(targets) == 1:
        q = queue_part(base, targets[0]) or (read(base / "timing" / f"{targets[0]}.json") or {}).get("queue")
        d.update({"queue": q} if q else {})
    return d, sts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="frc_vision_scout.timing", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="*", help="events (2026onham), matches (2026onham_qm5), an entry of the season queue, or one saved timing .json; none: all in the folder")
    ap.add_argument("--root", type=Path, default=None, help="folder of the run (default: FRC_OUT_DIR, else the pipeline's data/out)")
    ap.add_argument("--compare", metavar="WHAT", default=None, help="a second run: another folder with the same matches, or an event, a match or a saved .json")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--csv", action="store_true")
    ap.add_argument("--all", action="store_true", help="also the small parts and the settings")
    a = ap.parse_args(argv)
    d, sts = gather(a.root, a.what)
    if d is None:
        print(f"no status.json of {' '.join(a.what) or 'any match'} under {out_folder(Path(a.root).expanduser()) if a.root else 'data/out'}, and no summary kept of it", file=sys.stderr)
        return 1
    if a.compare:
        there = Path(a.compare).expanduser()
        other, sts2 = gather(there, a.what) if there.is_dir() else gather(a.root, [a.compare])
        if other is None:
            print(f"nothing to compare with in {a.compare}", file=sys.stderr)
            return 1
        both = {st["match"] for st in sts} & {st["match"] for st in sts2}
        if there.is_dir() and both and (len(both) < len(sts) or len(both) < len(sts2)):      # the same matches on both sides
            print(f"only the {len(both)} matches both have ({len(sts)} and {len(sts2)})", file=sys.stderr)
            d, other = gather(a.root, a.what, both)[0], gather(there, a.what, both)[0]
        d, show = compare(d, other), compare_table
        if a.csv:
            w = csv.writer(sys.stdout)
            w.writerow(["stage", "part", "a_s", "b_s", "more_s", "ratio"])
            for s, r in d["stages"].items():
                w.writerows([[s, n, *(p[k] for k in ("a_s", "b_s", "more_s", "ratio"))] for n, p in [("", r), *(r.get("parts") or {}).items()]])
            return 0
    else:
        show = table
        if a.csv:
            got = rows(d)
            w = csv.DictWriter(sys.stdout, fieldnames=["kind", "stage", "part", "matches", "mean_s", "median_s", "slowest_s", "slowest_match", "total_s", "share", "waited_s", "begin_s", "cpu_s", "peak_mb"])
            w.writeheader()
            w.writerows(got)
            return 0
    print(json.dumps(d, indent=1) if a.json else show(d, a.all))
    return 0


if __name__ == "__main__":
    sys.exit(main())
