"""Write the parts of dashboard/index.html, the landing page, that are drawn from data, so the page is complete before any script runs.

    python3 dashboard/landing_bake.py [--data path/or/url/of/the/data/folder]

Run it after an event is published or re-run, and commit what changed. When 2026onnob_sf7m1 itself has new data, run
landing_clip.py first: the figures of that match come from clip.json, not from the data folder. Reads the site's data (data/dashboard, or
--data), img/landing/clip.json (made by landing_clip.py: ten seconds of 2026onnob_sf7m1, robot 610 in slot R3) and field.json,
and replaces what sits between the `<!--bake:NAME-->` and `<!--/bake:NAME-->` marks in index.html:

  field     the field seen from above (centimetres, red end on the left, far side on top, as this camera sees it)
  marks     the steadied boxes (box_smooth) of the clip's first frame, and the line from 610's box down to the table
  tags      the team numbers on those boxes
  mini      the six robots of that frame on the field plan;  plantags  their numbers (placed by the script)
  rows      the five lines of the table: clock, position, speed and the red alliance's fuel, one every two seconds. Not the shots
            seen: the software caught 17 of about 40 that 610 fires in this clip (an agent's count from the video
            frames), and a viewer can tell
  path      where the followed robot drove in the whole match (averaged over a second; thin where it was hidden)
  shotmap   its shots, each with a line to its hub;  passmap  its passes, each with a line to where it came down.
            Launches that cannot be told apart are in neither
  facts     its whole-match record
  events    the ten latest events: a bar for each match (index.json and tba/<event>.json), and who won it;
            teams.json: team number to name, for the search field
  counts    the matches and teams so far, in the opening lines

It also writes sitemap.xml, the list of every public page, from the same index.json (sitemap.py).

Coordinates: clip.json is already turned to the picture (x = metres from the left, red, wall; y = metres from the
far side). field.json has x from the blue wall, so its geometry becomes length - x, y.
Every figure is read from the two files and rounded for display. Standard library only. Run it again if clip.json is
rebuilt, then check the sentences in index.html that name the match.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import urllib.request
from html import escape
from pathlib import Path

import sitemap  # dashboard/sitemap.py
import seasons
from offseason import LABEL, is_offseason, is_unofficial_team

DASH = Path(__file__).resolve().parent
HERE = DASH / "img/landing"
PAGE = DASH / "index.html"
FT = 3.28084
FOLLOW = "R3"
STEP = 60  # frames between two lines of the table (two seconds)


def load(src: str):
    if src.startswith("http"):
        with urllib.request.urlopen(src) as r:  # noqa: S310 (the local preview server)
            return json.load(r)
    return json.loads(Path(src).read_text())


def boxes_of(robot):
    """The steadied boxes that come with the clip (null where the robot is out of sight); the raw ones if absent."""
    return robot.get("box_smooth") or robot["box"]


def clock(s: int) -> str:
    return f"{s // 60}:{s % 60:02d}"


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
HOUSTON = "cmptx arc cur dal gal hop joh mil new".split()
RAW = DASH.parent / "data/tba"  # The Blue Alliance's own files: the week of the season is only there
TOP = 970  # the score that fills a skyline: one scale for every event, so they can be compared


PROVINCIALS = {"oncmp1": "Provincials, Science", "oncmp2": "Provincials, Technology", "oncmp": "Ontario Provincial Championship"}
RECENT = 10  # events on the page: the latest of the season by date; the rest are on the Events page
LAST_WEEK = 8  # the weeks of the season, as in js/eventnames.js. Israel's championship was moved to July 2026, long after Houston


def latest(index):
    """Only official matches of the newest tracked year contribute to the homepage. Its off-season events are apart, for the list of events:
    they are in no count."""
    off = {k for k, e in index["events"].items() if is_offseason(e)}
    official = [m for m in index["matches"] if m["event_key"] not in off]
    year = max(m["event_key"][:4] for m in official)
    matches = [m for m in official if m["event_key"].startswith(year)]
    keys = {m["event_key"] for m in matches}
    later = {m["event_key"] for m in index["matches"] if m["event_key"] in off and m["event_key"].startswith(year)}
    return {"matches": matches, "events": {k: v for k, v in index["events"].items() if k in keys},
            "offseason": {k: v for k, v in index["events"].items() if k in later},
            "teams": {t for t, rows in index["teams"].items() if any(r["match"].split("_")[0] in keys for r in rows)}}


def recent_events(index, calendar=None):
    """[(key, name)], latest first; events that began on the same day keep Houston's own order, then go by name. Events moved out
    of the season's weeks are left out: they stand on the Events page with their date. Off-season events are in, by their full name."""
    ev = {k: v for k, v in index["events"].items() if k[4:] in HOUSTON or
          (k != "2026iscmp" and (season_week(k, calendar) or 0) <= LAST_WEEK)}
    ev.update({k: {**e, "short_name": (e.get("name") or e["short_name"]).strip()} for k, e in (index.get("offseason") or {}).items()})
    rank = lambda k: HOUSTON.index(k[4:]) if k[4:] in HOUSTON else 99  # noqa: E731
    keys = sorted(ev, key=lambda k: (rank(k), ev[k]["short_name"]))
    keys.sort(key=lambda k: ev[k]["start_date"], reverse=True)
    return [(k, PROVINCIALS.get(k[4:], ev[k]["short_name"])) for k in keys[:RECENT]]


def season_week(key, calendar=None) -> int | None:
    """The week of the season as teams count it (The Blue Alliance counts from 0)."""
    if (calendar or {}).get(key, {}).get("week") is not None:
        return calendar[key]["week"] + 1
    for f in (RAW / f"event__{key}.json", RAW / f"district__{key[:4]}ont__events.json"):
        if f.exists():
            d = json.loads(f.read_text())
            stack = [d]
            while stack:
                o = stack.pop()
                if isinstance(o, dict):
                    if o.get("key") == key and o.get("week") is not None:
                        return o["week"] + 1
                    stack.extend(o.values())
                elif isinstance(o, list):
                    stack.extend(o)
    return None


def event_card(key, name, index, tba, calendar=None) -> str:
    ids = {m["id"] for m in index["matches"] if m["event_key"] == key}
    order = {"qm": 0, "sf": 1, "f": 2}
    ms = sorted((m for m in tba["matches"] if m["key"] in ids and m["played"]), key=lambda m: (order.get(m["comp_level"], 1), m["set"], m["number"]))
    n = max(len(ms), 24)
    d = {}
    for i, m in enumerate(ms):
        top = max(m["red"]["score"], m["blue"]["score"])
        cls = (m["winner"] or "tie") + ("" if m["comp_level"] == "qm" else " po")
        d.setdefault(cls, []).append(f"M{i} 100V{100 - min(top, TOP) / TOP * 100:.0f}h.72V100")
    bars = "".join(f'<path class="{c}" d="{"".join(v)}"/>' for c, v in sorted(d.items()))
    finals = [m for m in tba["matches"] if m["comp_level"] == "f" and m["played"] and m["winner"]]
    wins = {c: [m for m in finals if m["winner"] == c] for c in ("red", "blue")}
    best = max(wins, key=lambda c: len(wins[c]))
    won = ""
    if len(wins[best]) >= 2:
        won = f'<span class="won {best}">Won by <b>{" ".join(str(t) for t in wins[best][-1][best]["teams"])}</b></span>'
    if is_offseason((index.get("events") or {}).get(key)):
        when = f'<span class="week">{LABEL}</span>, '
    elif key[4:] in HOUSTON:
        when = "Houston, "
    else:  # a district's event goes by its week
        week = season_week(key, calendar)
        if week is None:
            raise SystemExit(f"no week of the season for {key} in {RAW}")
        when = f'<span class="week">Week {week}</span>, '
    return (f'<li><a href="/event/{key}" data-event="{key}"><b>{escape(name)}</b>'
            f'<svg viewBox="0 0 {n} 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">{bars}</svg>'
            f'<span class="when">{when}<span class="count">{len(ids)} matches</span></span>{won}</a></li>')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DASH.parent / "data/dashboard"))
    args = ap.parse_args()
    clip = json.loads((HERE / "clip.json").read_text())
    if clip.get("left_wall") != "red":
        raise SystemExit("this page draws red on the left; clip.json says otherwise")
    cx0, cy0, cw, ch = clip["close_crop"]
    field = load(f"{args.data}/field.json")
    W = field["width"]
    cm = lambda v: round(v * 100, 1)  # noqa: E731
    out: dict[str, str] = {}

    # ---- field (field.json geometry, turned: x becomes length - x, y stays)
    zb, L = field["zone_bounds"], field["length"]
    f = [f'<rect class="f-carpet" x="0" y="0" width="{cm(L)}" height="{cm(W)}"/>',
         f'<rect class="f-zone-red" x="0" y="0" width="{cm(L - zb["red_alliance_zone"][0])}" height="{cm(W)}"/>',
         f'<rect class="f-zone-blue" x="{cm(L - zb["blue_alliance_zone"][1])}" y="0" width="{cm(zb["blue_alliance_zone"][1])}" height="{cm(W)}"/>',
         f'<path class="f-mid" d="M{cm(field["center_x"])} 0V{cm(W)}"/>']
    for e in field["elements"]:
        pts = " ".join(f"{cm(L - x)},{cm(y)}" for x, y in e["poly"])
        f.append(f'<polygon class="f-{e["kind"]} f-{e["alliance"]}" points="{pts}"/>')
    f.append(f'<rect class="f-edge" x="0" y="0" width="{cm(L)}" height="{cm(W)}"/>')
    f.append(f'<path class="f-wall f-red" d="M0 0V{cm(W)}"/><path class="f-wall f-blue" d="M{cm(L)} 0V{cm(W)}"/>')
    out["field"] = "\n".join("    " + s for s in f)

    # ---- first frame: boxes, the line down to the table, the team numbers, the small field
    robots = clip["robots"]
    me = robots[FOLLOW]
    b = boxes_of(me)[0]
    mid, bottom = (b[0] + b[2]) / 2, cy0 + ch
    pct = lambda box: f'left:{(box[0] - cx0) / cw * 100:.2f}%;top:{(box[1] - cy0) / ch * 100:.2f}%'  # noqa: E731
    # a number sits on the top left corner of its box; rough sizes in picture pixels, only to keep the written
    # page free of overlaps (the script measures the real ones)
    taken = [(b[0], b[1] - 60, b[0] + 100, b[1])]
    marks, tags, mini = [], [], []
    for slot, r in robots.items():
        if slot == FOLLOW:
            continue
        ob = boxes_of(r)[0]
        geo = (f'x="{ob[0]:.0f}" y="{ob[1]:.0f}" width="{ob[2] - ob[0]:.0f}" height="{ob[3] - ob[1]:.0f}"' if ob else 'x="0" y="0" width="0" height="0" visibility="hidden"')
        marks.append(f'<rect class="other {r["alliance"]}" id="box{slot}" {geo}/>')
        mini.append(f'<path class="dot other {r["alliance"]}" id="dot{slot}" d="M{cm(r["x"][0])} {cm(r["y"][0])}h.01"/>')
        rect = (ob[0], ob[1] - 44, ob[0] + 84, ob[1]) if ob else None
        ok = bool(rect) and rect[0] >= cx0 and rect[2] <= cx0 + cw - 90 and rect[1] >= cy0 + 30 and all(
            rect[2] < t[0] or rect[0] > t[2] or rect[3] < t[1] or rect[1] > t[3] for t in taken)
        if ok:
            taken.append(rect)
        tags.append(f'<span class="tag {r["alliance"]}" id="tag{slot}" aria-hidden="true" style="{pct(ob) if ok else "visibility:hidden"}">{r["team"]}</span>')
    geo = f'x="{b[0]:.0f}" y="{b[1]:.0f}" width="{b[2] - b[0]:.0f}" height="{b[3] - b[1]:.0f}"'
    marks.append(f'<path class="thread-under" id="threadUnder" d="M{mid:.0f} {b[3]:.0f}V{bottom}"/><path class="thread" id="thread" d="M{mid:.0f} {b[3]:.0f}V{bottom}"/>')
    marks.append(f'<rect class="me-under" id="boxUnder" {geo}/><rect class="me" id="box" {geo}/>')
    out["marks"] = "\n".join("          " + s for s in marks)
    tags.append(f'<span class="tag me" id="tag{FOLLOW}" aria-hidden="true" style="{pct(b)}">{me["team"]}</span>')
    out["tags"] = "\n".join("        " + s for s in tags)
    mini.append('<polyline class="trail" id="trail" points=""/>')
    mini.append(f'<path class="dot me-ring" id="dotRing" d="M{cm(me["x"][0])} {cm(me["y"][0])}h.01"/><path class="dot me" id="dot" d="M{cm(me["x"][0])} {cm(me["y"][0])}h.01"/>')
    out["plantags"] = "\n".join(f'        <span class="tag {"me" if s == FOLLOW else r["alliance"]}" id="plan{s}" aria-hidden="true" style="visibility:hidden">{r["team"]}</span>' for s, r in robots.items())
    out["mini"] = "\n".join("          " + s for s in mini)

    # ---- the five lines
    bar = {s["frame"]: s for s in clip["score_bar"]}
    fuel = clip["red_fuel"]
    rows = []
    for k, f0 in enumerate(range(0, clip["frames"], STEP)):
        n = fuel[min(f0 + STEP, clip["frames"] - 1)] - fuel[f0]
        rows.append(
            f'<tr data-f="{f0}"{" class=\"now\"" if k == 0 else ""}><td>{clock(bar[f0]["clock_s"])}</td>'
            f'<td>{me["x"][f0] * FT:.1f}, {me["y"][f0] * FT:.1f}</td><td>{me["speed_ftps"][f0]:.1f} <span class="u">ft/s</span></td>'
            f'<td>{fuel[f0]} <span class="n">+{n}</span></td></tr>')
    out["rows"] = "\n".join("          " + s for s in rows)

    # ---- the whole match, as three small maps: where it drove, its shots, its passes
    p = me["match_path_5hz"]
    n_auto = round(clip["auto_end_s"] * 5)  # samples are 5 a second from the start of the match
    # the path averaged over about a second, so that it shows the way and not the jitter
    def even(v, sig=2.0):
        o = []
        for i in range(len(v)):
            a = b = 0.0
            for k in range(max(0, i - 6), min(len(v), i + 7)):
                if v[k] is not None:
                    w = math.exp(-((k - i) ** 2) / (2 * sig * sig))
                    a, b = a + w * v[k], b + w
            o.append(a / b if b else None)
        return o
    xs, ys = even(p["x"]), even(p["y"])
    runs: list[tuple[str, list[str]]] = []
    for i in range(len(xs) - 1):
        if xs[i] is None or xs[i + 1] is None:
            continue
        cls = "est" if "0" in (p["seen"][i], p["seen"][i + 1]) else "auto" if i < n_auto else "tele"
        a, bb = f"{cm(xs[i]):.0f},{cm(ys[i]):.0f}", f"{cm(xs[i + 1]):.0f},{cm(ys[i + 1]):.0f}"
        if runs and runs[-1][0] == cls and runs[-1][1][-1] == a:
            runs[-1][1].append(bb)
        else:
            runs.append((cls, [a, bb]))
    path = [f'<path class="p {want}" d="{"".join("M" + " ".join(pts) for cls, pts in runs if cls == want)}"/>' for want in ("est", "tele", "auto")]
    first = next(i for i, v in enumerate(xs) if v is not None)
    path.append(f'<circle class="start" cx="{cm(xs[first]):.0f}" cy="{cm(ys[first]):.0f}" r="17"/>')
    out["path"] = "\n".join("        " + s for s in path)

    # a launch or landing placed a little outside the walls (it is a measurement) is drawn at the wall
    at = lambda x, y: f"{cm(min(max(x, 0.1), L - 0.1)):.0f} {cm(min(max(y, 0.1), W - 0.1)):.0f}"  # noqa: E731
    hub = next(e for e in field["elements"] if e["kind"] == "hub" and e["alliance"] == me["alliance"])["poly"]
    hx, hy = L - sum(q[0] for q in hub) / len(hub), sum(q[1] for q in hub) / len(hub)
    made = me["match_launches"]
    for name, want in (("shotmap", "shot"), ("passmap", "pass")):
        rows = [r for r in made if r[3] == want]
        lines = "".join(f"M{at(r[1], r[2])}L{at(hx, hy) if want == 'shot' else at(r[4], r[5])}" for r in rows if want == "shot" or r[4] is not None)
        out[name] = f'        <path class="fly" d="{lines}"/><path class="from" d="{"".join(f"M{at(r[1], r[2])}h.01" for r in rows)}"/>'

    # ---- the record
    m = me["match_record"]
    total = clip["counted"][me["alliance"]]
    zones = [("own", "Own zone", m["own_zone_s"]), ("mid", "Middle", m["middle_s"]), ("opp", "Opponent's", m["opponent_zone_s"])]
    zbar = "".join(f'<span class="z z-{k}" style="flex-grow:{s}"></span>' for k, _, s in zones if s > 0)
    zkey = "".join(f'<li><span class="z z-{k}"></span>{name} <b>{int(s + 0.5)} s</b></li>' for k, name, s in zones)
    row = lambda name, value, unit="", cls="": f'<div class="fact{cls}"><dt>{name}</dt><dd>{value}{f" <span class=\"u\">{unit}</span>" if unit else ""}</dd></div>'  # noqa: E731
    kept = [
        row("Fuel scored, an estimate", m["fuel_est"], f'{m["fuel_low"]} to {m["fuel_high"]}', cls=" fuel"),
        f'<div class="fact wide bar"><dd><svg class="range" viewBox="0 0 {total} 12" preserveAspectRatio="none" role="img" aria-label="The estimate of {m["fuel_est"]} fuel and its range, {m["fuel_low"]} to {m["fuel_high"]}, drawn against the {total} scored by the whole {me["alliance"]} alliance.">'
        f'<path class="r-track" d="M0 6H{total}"/><path class="r-span" d="M{m["fuel_low"]} 6H{m["fuel_high"]}"/><path class="r-est" d="M{m["fuel_est"]} 0V12"/></svg>'
        f'<span class="ends"><span>0</span><span>{total} scored by the whole {me["alliance"]} alliance</span></span></dd></div>',
        row("Of it, in autonomous", m["auto_fuel_est"], f'{m["auto_fuel_low"]} to {m["auto_fuel_high"]}', cls=" fuel"),
        *([row("Scoring attempts, an estimate", m["shots"][0], f'{m["shots"][1]} to {m["shots"][2]}', cls=" fuel")] if m.get("shots") else []),
        f'<div class="fact"><dt>Distance, and top speed</dt><dd>{m["distance_ft"]:,} <span class="u">ft</span>&ensp;{m["top_speed_ftps"]} <span class="u">ft/s</span></dd></div>',
        f'<div class="fact wide"><dt>Time in each part of the field</dt><dd><span class="zbar" aria-hidden="true">{zbar}</span><ul class="zkey">{zkey}</ul></dd></div>',
    ]
    facts = [f'<dl class="group">{"".join(kept)}</dl>']
    out["facts"] = "\n".join("      " + s for s in facts)

    # ---- the events
    full = load(f"{args.data}/index.json")
    index = latest(full)
    calendars = seasons.needed(seasons.DATA if args.data.startswith("http") else Path(args.data).parent)
    calendar = calendars.get(int(index["matches"][0]["event_key"][:4]))
    names, tba = {}, {key: load(f"{args.data}/tba/{key}.json") for key in {**index["events"], **index["offseason"]}}
    for key, t in tba.items():  # the names are for the search, which finds the teams of off-season events too
        names.update({n: v["nickname"] for n, v in t["teams"].items() if v.get("nickname") and (n in index["teams"] if key in index["events"]
                      else n not in names and not is_unofficial_team(n, full["events"][key]) and any(p["match"].startswith(f"{key}_") for p in full["teams"].get(n, [])))})
    ev = ['<ul class="events">'] + ["  " + event_card(key, name, full, tba[key], calendar) for key, name in recent_events(index, calendar)] + ["</ul>"]
    out["events"] = "\n".join("    " + s for s in ev)

    # the names behind the team numbers, for the search field
    (HERE / "teams.json").write_text(json.dumps(dict(sorted(names.items(), key=lambda t: int(t[0]) if t[0].isdigit() else 0)), ensure_ascii=False, separators=(",", ":")))

    html = PAGE.read_text()
    for name, body in out.items():
        pat = re.compile(rf"(<!--bake:{name}-->).*?(<!--/bake:{name}-->)", re.S)
        if not pat.search(html):
            raise SystemExit(f"no mark for {name} in {PAGE.name}")
        html = pat.sub(lambda mo: f"{mo.group(1)}\n{body}\n{mo.group(2)}", html)
    # how much there is so far, in the opening lines (landing.js puts the same two numbers there once index.json is in)
    for mark, n in (("nMatches", len(index["matches"])), ("nTeams", len(index["teams"]))):
        html, k = re.subn(rf'(<b id="{mark}">)[\d,]*(</b>)', rf"\g<1>{n:,}\g<2>", html)
        if k != 1:
            raise SystemExit(f"no {mark} in {PAGE.name}")
    PAGE.write_text(html)
    print("wrote", ", ".join(out), "into", PAGE.name)
    print("wrote", sitemap.write(full, calendars), "pages into", sitemap.OUT.name)


if __name__ == "__main__":
    main()
