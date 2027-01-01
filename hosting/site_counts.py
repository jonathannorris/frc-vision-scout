#!/usr/bin/env python3
"""Count the exported site data, and write the counts into the docs. Standard library only.

    python3 hosting/site_counts.py             # print them (about 10 seconds, changes nothing)
    python3 hosting/site_counts.py --write     # also rewrite the marked parts of docs/status.md and docs/architecture/index.html
                                               # (about 80 seconds: it reads every match's tracks for the "not seen" share)
    ... --data <folder>                        # another export folder than data/dashboard

Matches, teams and events come from index.json, official match counts from tba/<event>.json, "not seen" from frames.json,
the rest from each match's meta.json. What cannot be counted, which detector and bumper scoring made an event, comes from
docs/site_versions.json: one row to change by hand per event.

--write replaces only what stands between a pair of markers, `site-counts:<name>` and `/site-counts:<name>`, and prints what
it changed. It stops, and writes nothing, when an event has no row in site_versions.json or a marker is missing. It counts
the export on this Mac, which is the live site only once it is synced. See docs/keeping-docs-current.md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DETECTORS = {"v3": "Version 3", "v4": "Version 4", "houston": "Houston weights"}
SCORINGS = {"old": "old", "two-way": "two-way"}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------------------ counting
def not_seen(frames: dict, meta: dict) -> tuple[float, float]:
    """(seconds not seen, seconds tracked) over a match's robots, by the site's rule: the whole of every run of estimated
    frames longer than a second. Frames of a broadcast freeze (`cuts`) are left out."""
    fps, f0 = meta["fps"], frames.get("tracks_f0") or 0
    cuts = (meta.get("broadcast_stalls") or {}).get("cuts") or []
    lost = total = 0
    for t in (frames.get("tracks") or {}).values():
        state = (t or {}).get("pos_state") or (t or {}).get("status") or ""
        for s, e in sorted(cuts, reverse=True):
            state = state[:max(0, s - f0)] + state[max(0, e - f0):]
        total += len(state) - state.count("-")
        lost += sum(len(r) for r in re.findall("c+", state) if len(r) > round(fps))
    return lost / fps, total / fps


def count(root: Path, seen: bool = False) -> tuple[dict, dict[str, Counter]]:
    """(index.json, event -> counts). With `seen` the tracks are read too."""
    idx, n = load(root / "index.json"), defaultdict(Counter)
    for m in idx["matches"]:
        if m.get("offseason"):      # not one of the season's events
            continue
        meta, c = load(root / m["id"] / "meta.json"), n[m["event_key"]]
        robots = meta["robots"].values()
        absent, doubt = [r for r in robots if r.get("absent")], sum(bool(r.get("doubtful")) for r in robots)
        cert, views = meta.get("identity_certainty"), (meta.get("alliance_views") or {}).get("used") or {}
        attempts = (meta.get("tables") or {}).get("robot_launches") or []
        c["counted"] += int(any((r.get("source") or "none") != "none" for r in attempts))
        c.update(on=1, flagged=int(any(a["needs_check"] for a in meta["identity_check"].values())), absent=len(absent),
                 absent_m=int(bool(absent)), doubt=doubt, doubt_m=int(doubt > 0), views=int(any(views.values())))
        for r in absent:
            who = "owner" if "owner" in (r.get("absent_note") or "") else \
                "agent" if r.get("absent_basis") == "checked_list" else "software"
            c["absent_" + who] += 1
        if cert:
            c.update(graded=1, both=int(bool(cert.get("matcher_decision"))))
            for r in cert["robots"].values():
                for cls, s in r["by_class_s"].items():
                    c["s_" + cert["class_state"][cls]] += s
        if seen:
            lost, total = not_seen(load(root / m["id"] / "frames.json"), meta)
            c.update(lost_s=lost, track_s=total)
    for ev, c in n.items():
        c["official"] = len(load(root / "tba" / f"{ev}.json")["matches"])
    return idx, dict(n)


def shares(c: Counter) -> str:
    total = c["s_C"] + c["s_P"] + c["s_U"]
    return " / ".join(f"{100 * c['s_' + k] / total:.0f}" for k in "CPU") if total else "-"


def pct(part: float, whole: float) -> float:
    return 100 * part / whole if whole else 0.0


def joined(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else "none yet"


def which(names: list[str], every: list[str]) -> str:
    """The names, or "every event" (but the few that are missing) where that is shorter."""
    rest = [x for x in every if x not in names]
    if len(every) > 1 and not rest:
        return "every event"
    return f"every event but {joined(rest)}" if len(names) > 2 and len(names) > 2 * len(rest) else joined(names)


def merge(rows: list[dict], n: dict[str, Counter]) -> list[tuple[dict, Counter]]:
    """The rows of site_versions.json with their counts; an error when an event is in none or in two of them."""
    listed = [e for r in rows for e in r["events"]]
    wrong = sorted(set(n) - set(listed)) + sorted({e for e in listed if listed.count(e) > 1})
    if wrong:
        sys.exit(f"error: each event needs exactly one row in docs/site_versions.json: {', '.join(wrong)}. Nothing written.")
    for r in rows:
        if r["detector"] not in DETECTORS or r["scoring"] not in SCORINGS:
            sys.exit(f"error: unknown detector or scoring in docs/site_versions.json: {r['name']}. Nothing written.")
    out = [(r, sum((n[e] for e in r["events"] if e in n), Counter())) for r in rows]
    return [(r, c) for r, c in out if c["on"]]


def season_teams(idx: dict) -> set[str]:
    """The teams with a match at an official event; off-season matches (index.json "offseason") are none of the season's."""
    after = {m["id"] for m in idx["matches"] if m.get("offseason")}
    return {t for t, rows in idx["teams"].items() if not after or any(r["match"] not in after for r in rows)}


# ------------------------------------------------------------------------------------------------------- generated text
def blocks(idx: dict, n: dict[str, Counter], rows: list[dict]) -> dict[str, dict[str, str]]:
    """file -> marker name -> the text between the markers."""
    table, t = merge(rows, n), sum(n.values(), Counter())
    teams, day = len(season_teams(idx)), datetime.fromisoformat(idx["generated_at"]).astimezone()
    date = f"{day.day} {day:%b %Y}"
    every = [r["name"] for r, _ in table]
    named = lambda test: which([r["name"] for r, c in table if test(r, c)], every)  # noqa: E731
    v4, two = named(lambda r, c: r["detector"] == "v4"), named(lambda r, c: r["scoring"] == "two-way")
    layout = [r["name"] for r, _ in table if r["detector"] == "houston"]
    made = f"detector version 4: {v4}" + (f"; the weights for Houston's screen layout: {joined(layout)}" if layout else "")
    counted = named(lambda r, c: c["counted"])
    graded, plain = named(lambda r, c: c["graded"]), named(lambda r, c: not c["graded"])

    part = lambda k, c: str(c[k]) if c[k] else "none"  # noqa: E731
    md = [f"As of {date} the site has {t['on']:,} matches, {teams:,} teams and {len(n)} official in-season events:", "",
          "| Event | Matches on the site | Detector | Bumper scoring | Named by reader and matcher together "
          "| Matches with positions from alliance views | Fuel split by counted attempts | Names confirmed / probable / unknown "
          "| Robots not seen |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r, c in table:
        where = f" ({r['region']})" if r["region"] not in ("Ontario", "Houston") else ""
        grades = "not graded" if not c["graded"] else f"{shares(c)}%" + \
            (f" ({c['graded']} matches)" if c["graded"] < c["on"] else "")
        md.append(f"| {r['name']}{where} | {c['on']:,} of {c['official']:,} | {DETECTORS[r['detector']]} | "
                  f"{SCORINGS[r['scoring']]} | {part('both', c)} | {part('views', c)} | {part('counted', c)} | {grades} | "
                  f"{pct(c['lost_s'], c['track_s']):.1f}% |")
    missing = Counter()
    for r, c in table:
        missing[r["region"]] += c["official"] - c["on"]
    gone = ", ".join(f"{k} in {reg}" for reg, k in missing.most_common() if k)
    md += ["", f"- **Newest versions:** made with {made}. Read with the two-way bumper scoring: {two}.",
           f"  Fuel split by counted scoring attempts: {counted}.",
           f"- **Names:** over the {t['graded']:,} matches with grades {shares(t)}% of named time is confirmed, probable and "
           f"unknown.",
           f"  {t['flagged']} matches are flagged for a check of the names.",
           f"- **Robots that did not play:** {t['absent']} in {t['absent_m']} matches have no track or stats (found by the "
           f"software {t['absent_software']}, by Claude",
           f"  agents on the video {t['absent_agent']}, by the owner {t['absent_owner']}). {t['doubt']} more in "
           f"{t['doubt_m']} matches \"may not have played\" and are left out of averages.",
           f"- **Not on the site:** {t['official'] - t['on']} of {t['official']:,} official matches ({gone})."]

    region = defaultdict(Counter)
    for r, c in table:
        region[r["region"]].update(on=c["on"], events=sum(e in n for e in r["events"]))
    order = sorted((k for k in region if k != "Houston"), key=lambda k: (k != "Ontario", -region[k]["on"]))
    bits = [f"{region[k]['on']:,} from {region[k]['events']} event{'s' * (region[k]['events'] > 1)} in {k}"
            + (", the provincials among them" if k == "Ontario" else "") for k in order]
    if "Houston" in region:
        bits.insert(1, f"{region['Houston']['on']:,} from the {region['Houston']['events']} fields of the championship in Houston")
    new = which([r["name"] for r, _ in table if r["detector"] != "v3"], every)
    facts = [["On the site", f"{t['on']:,} matches in {len(n)} events"], ["Teams", f"{teams:,}"],
             ["With graded names", f"{t['graded']:,} matches"], ["Detector version 4, or Houston's weights", new]]
    status = [
        {"state": "done", "title": f"On the site: {t['on']:,} matches, {len(n)} events, {teams:,} teams ({date})",
         "text": "Matches: " + "; ".join(bits) + f". {t['official'] - t['on']} more official matches of these events are not on "
         f"the site. Every robot has a team number, given by software, and no person has confirmed them. {t['flagged']} matches "
         f"carry a flag that asks for a check of the names. {t['absent']} robots that never took the field are marked as absent: "
         f"the software found {t['absent_software']}, Claude agents {t['absent_agent']} on the video, and the project's owner "
         f"{t['absent_owner']}."},
        {"state": "done", "title": "Which versions made them",
         "text": f"A match keeps the versions that made it until it is run again. Made with {made}. Read "
         f"with the two-way bumper scoring: {two}. Fuel split by counted scoring attempts: {counted}. With name grades, and named by the bumper reader and the visual matcher "
         f"together where that was possible: {graded}." + ("" if plain == "none yet" else f" Named by the bumper reader alone, with no grades: {plain}.")}]
    best = sorted((c["s_C"] / (c["s_C"] + c["s_P"] + c["s_U"]), r["name"]) for r, c in table if c["graded"] and c["s_C"] + c["s_P"] + c["s_U"])
    if best:
        a, b, u = (f"{100 * t[k] / (t['s_C'] + t['s_P'] + t['s_U']):.0f}%" for k in ("s_C", "s_P", "s_U"))
        status.append({"state": "open", "title": "Team names", "text":
                       f"Still the weakest part. Over the {t['graded']:,} graded matches {a} of named time is confirmed, {b} probable "
                       f"and {u} unknown, from {100 * best[-1][0]:.0f}% confirmed at {best[-1][1]} to {100 * best[0][0]:.0f}% at "
                       f"{best[0][1]}. A new event starts badly, until its photo library has grown. Per-team statistics still count "
                       f"a robot's whole track under one name."})
    lost = sorted((pct(c["lost_s"], c["track_s"]), r["name"]) for r, c in table)
    status.append({"state": "open", "title": "Robots out of sight", "text":
                   f"A robot goes unseen for more than a second at a time, behind people at the near rail, a hub or another robot: "
                   f"{pct(t['lost_s'], t['track_s']):.0f}% of robot time over the whole site, from {lost[0][0]:.1f}% at {lost[0][1]} "
                   f"to {lost[-1][0]:.1f}% at {lost[-1][1]}. The site shows such a robot as not seen, but distance, zones and season "
                   f"totals still count the estimated stretch."})
    js = lambda items, ind: "\n".join(f"{ind}{json.dumps(i, ensure_ascii=False)}," for i in items)  # noqa: E731
    return {"docs/status.md": {"events": "\n".join(md)},
            "docs/architecture/index.html": {"facts": js(facts, "  "), "status": js(status, "  ")}}


def replace(text: str, name: str, new: str, file: str) -> str:
    """`text` with everything between the lines that hold the two markers of `name` replaced by `new`."""
    pat = re.compile(rf"(^[^\n]*[ *]site-counts:{re.escape(name)}\b[^\n]*\n).*?(^[^\n]*/site-counts:{re.escape(name)}\b)", re.M | re.S)
    if len(pat.findall(text)) != 1:
        sys.exit(f"error: {file} needs exactly one pair of markers site-counts:{name}. Nothing written.")
    return pat.sub(lambda m: m[1] + new + "\n" + m[2], text)


def write(idx: dict, n: dict[str, Counter], root: Path = ROOT) -> list[str]:
    """Rewrite the marked parts under `root`; returns (and prints) one line per part."""
    done, out = [], {}
    for file, parts in blocks(idx, n, load(root / "docs/site_versions.json")["rows"]).items():
        text = (root / file).read_text(encoding="utf-8")
        for name, new in parts.items():
            after = replace(text, name, new, file)
            old, now = text.split("\n"), after.split("\n")
            done.append(f"{file} [{name}]: " + ("unchanged" if after == text else f"{len(set(now) - set(old))} new lines"))
            text = after
        out[root / file] = text
    for p, text in out.items():   # only now: a missing marker above leaves every file as it was
        if text != p.read_text(encoding="utf-8"):
            p.write_text(text, encoding="utf-8")
    print("\n".join(done))
    return done


# ------------------------------------------------------------------------------------------------------------- printing
def show(idx: dict, n: dict[str, Counter], root: Path) -> None:
    t = sum(n.values(), Counter())
    print(f"index.json of {idx['generated_at']}")
    print(f"{t['on']:,} matches of {t['official']:,} official, {len(season_teams(idx)):,} teams, {len(n)} events")
    print(f"{t['graded']} matches with name grades: confirmed / probable / unknown {shares(t)} % of named time; "
          f"{t['both']} of them named by reader and matcher together")
    print(f"{t['flagged']} matches flagged for a check; {t['absent']} absent robots in {t['absent_m']} matches; "
          f"{t['doubt']} that may not have played in {t['doubt_m']}")
    season = load(root / "season.json")["season"]
    old = (season.get("extras") or {}).get("matches", 0)   # files written before "passes" and "dead" were added
    print(f"passes for {(season.get('passes') or {}).get('matches', old)} matches, "
          f"dead time for {(season.get('dead') or {}).get('matches', old)}")
    files = [p for p in root.rglob("*") if p.suffix in (".json", ".jpg") and p.is_file() and p.parent != root / "epa"]  # epa/ is not published
    print(f"{len(files):,} files, {sum(p.stat().st_size for p in files) / 1e6:,.0f} MB\n")
    print(f"{'event':12}{'on site':>10}{'grades':>8}{'C / P / U %':>14}{'both':>6}{'views':>7}{'flagged':>9}{'absent':>8}")
    for ev in sorted(n):
        c = n[ev]
        print(f"{ev:12}{c['on']:>4} of {c['official']:<3}{c['graded']:>7}{shares(c):>14}{c['both']:>6}"
              f"{c['views']:>7}{c['flagged']:>9}{c['absent']:>8}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Count the exported site data; with --write, put the counts into the docs")
    ap.add_argument("--write", action="store_true", help="rewrite the marked parts of docs/status.md and the architecture page")
    ap.add_argument("--data", type=Path, default=ROOT / "data/dashboard", help="the export folder (default data/dashboard)")
    a = ap.parse_args()
    idx, n = count(a.data, seen=a.write)
    show(idx, n, a.data)
    if a.write:
        print()
        write(idx, n)


if __name__ == "__main__":
    main()
