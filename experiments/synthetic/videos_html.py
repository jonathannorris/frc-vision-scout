"""Rewrite the video list in explainer.html from VIDEOS.md.

VIDEOS.md is the list of record. This turns each of its tables into a table on the explainer page, between the two
`videos:start` / `videos:end` comment lines, and its overlay tables (a Match and an Event column) into one table
an event on the overlay page (overlay_page.html, between `overlays:start` / `overlays:end`), so neither page is
edited by hand when a video is added. The bumper-against-visual comparison table (the one with a Stretches column) goes to its own place on the
overlay page, between `compare:start` / `compare:end`, one table an event. The same comparison on simulated matches
with truth known (the table with a "V wrong" column) goes between `simcompare:start` / `simcompare:end`. The
field-view-only against alliance-camera comparison (the table with an "A only" column, 20 December) goes between
`viewscompare:start` / `viewscompare:end` on the overlay page only, one table an event; it is left out of the
explainer's list.

    uv run python experiments/synthetic/videos_html.py          # rewrite both pages in place
    uv run python experiments/synthetic/videos_html.py --check  # exit 1 if either page is out of date

Overlay videos (a table with a Match column) become one row a match with a link per size; the other tables keep one
row a video. Everything after "## Not uploaded" is left out.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
START, END = "<!-- videos:start -->", "<!-- videos:end -->"
LINK = re.compile(r"\[([^\]]+)\]\((https://[^)]+)\)")


def sections(md: str):
    """[(heading, intro paragraphs, header cells, rows)] for every section with a table, in file order."""
    out = []
    for part in re.split(r"^## ", md, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        if head.startswith("Not uploaded"):
            break
        lines = body.splitlines()
        table = [l for l in lines if l.startswith("|")]
        if len(table) < 3:
            continue
        cells = lambda l: [c.strip() for c in l.strip().strip("|").split("|")]
        intro = " ".join(l.strip() for l in lines[: lines.index(table[0])] if l.strip())
        out.append((head.strip(), intro, cells(table[0]), [cells(l) for l in table[2:]]))
    return out


def text(s: str) -> str:
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(s, quote=False))


def render(md: str) -> str:
    o, n = [], 0
    for head, intro, cols, rows in sections(md):
        if "A only" in cols:                    # the views comparison: on the overlay page only
            continue
        o.append(f"  <h3>{text(head)}</h3>")
        if intro:
            o.append(f"  <p>{text(intro)}</p>")
        o.append('  <div class="card scroll">\n    <table>')
        ix = {c: i for i, c in enumerate(cols)}
        if "Match" in ix:                       # overlays: one row a match and kind, a link per size
            groups: dict = {}
            for r in rows:
                label = f'{r[ix["Event"]]}, {r[ix["Match"]].lower()}' if "Event" in ix else r[ix["Match"]]
                groups.setdefault((label, r[ix["What"]], r[ix["Date"]]), []).append(r)
            o.append("      <thead><tr><th>Match</th><th>Drawn</th><th>Watch</th></tr></thead>\n      <tbody>")
            for (match, what, date), rs in groups.items():
                links = []
                for r in rs:
                    m = LINK.search(r[ix["File"]])
                    size = r[ix["Size"]].split(" x ")[-1] + "p"
                    links.append(f'<a href="{m.group(2)}">{size}</a> ({r[ix["MB"]]} MB)')
                    n += 1
                o.append(f"        <tr><td>{text(match)}</td><td>{text(what)} ({date})</td><td>{'<br>'.join(links)}</td></tr>")
        else:
            o.append('      <thead><tr><th>Video</th><th>Size</th><th class="n">MB</th></tr></thead>\n      <tbody>')
            for r in rows:
                m = LINK.search(r[ix["File"]])
                o.append(f'        <tr><td><a href="{m.group(2)}">{text(r[ix["What"]])}</a> ({r[ix["Date"]]})</td>'
                         f'<td>{r[ix["Size"]]}</td><td class="n">{r[ix["MB"]]}</td></tr>')
                n += 1
        o.append("      </tbody>\n    </table>\n  </div>")
    return f"  <p>{n} videos, all on a public bucket: anyone with a link can watch that file.</p>\n" + "\n".join(o)


def match_order(label: str):
    """Qualification matches by number, then playoff matches by name."""
    m = re.search(r"(\d+)$", label)
    return (0, int(m.group(1)), label) if label.startswith("Qualification") and m else (1, 0, label)


def render_overlays(md: str) -> str:
    """The overlay page's tables: one an event (the table's Event column), one row a match and kind, in match order.
    The "Drawn" column is left out when every row would say the same thing; a row with one video gets a plain
    "Watch" link, one with several a link a size."""
    events: dict = {}
    for head, _, cols, rows in sections(md):
        if "Match" not in cols or "Event" not in cols or "Stretches" in cols or "A only" in cols:
            continue
        ix = {c: i for i, c in enumerate(cols)}
        groups: dict = {}
        for r in rows:
            events.setdefault(r[ix["Event"]], [])        # events in the order the list names them
            groups.setdefault((r[ix["Event"]], r[ix["Match"]], r[ix["What"]]), []).append(r)
        for (event, match, what), rs in sorted(groups.items(), key=lambda g: (match_order(g[0][1]), "Tracks only" in g[0][2])):
            links = []
            for r in sorted(rs, key=lambda r: int(r[ix["Size"]].split(" x ")[0])):
                m = LINK.search(r[ix["File"]])
                word = "Watch" if len(rs) == 1 else r[ix["Size"]].split(" x ")[-1] + "p"
                links.append(f'<a href="{m.group(2)}">{word}</a> <small>{float(r[ix["MB"]]):.0f} MB</small>')
            events.setdefault(event, []).append((match, what.split(",")[0], " &nbsp; ".join(links)))
    kinds = len({d for out in events.values() for _, d, _ in out}) > 1
    o = []
    for event, out in events.items():
        o.append(f"    <h3>{text(event)} ({len(out)} matches)</h3>")
        o.append('    <div class="card scroll">\n    <table>\n      <thead><tr><th>Match</th>' + ("<th>Drawn</th>" if kinds else "")
                 + "<th>Video</th></tr></thead>\n      <tbody>")
        for match, drawn, links in out:
            o.append(f"        <tr><td>{text(match)}</td>" + (f"<td>{text(drawn)}</td>" if kinds else "") + f"<td>{links}</td></tr>")
        o.append("      </tbody>\n    </table>\n    </div>")
    return "\n".join(o)


def render_compare(md: str) -> str:
    """The overlay page's comparison tables: one an event, matches in order, one "Watch" link each, with the
    stretch count, the robot-seconds named differently and the Claude agent's judged counts."""
    o = []
    for head, _, cols, rows in sections(md):
        if "Stretches" not in cols:
            continue
        ix = {c: i for i, c in enumerate(cols)}
        events: dict = {}
        for r in rows:
            events.setdefault(r[ix["Event"]], []).append(r)
        for event, rs in events.items():
            o.append(f"    <h3>{text(event)}</h3>")
            o.append('    <div class="card scroll">\n    <table>\n      <thead><tr><th>Match</th><th>Video</th>'
                     '<th class="n">Stretches</th><th>Named differently</th><th class="n">Visual right</th>'
                     '<th class="n">Bumper right</th><th class="n">Could not tell</th></tr></thead>\n      <tbody>')
            for r in sorted(rs, key=lambda r: match_order(r[ix["Match"]])):
                m = LINK.search(r[ix["File"]])
                o.append(f'        <tr><td>{text(r[ix["Match"]])}</td><td><a href="{m.group(2)}">Watch</a> '
                         f'<small>{float(r[ix["MB"]]):.0f} MB</small></td><td class="n">{r[ix["Stretches"]]}</td>'
                         f'<td>{text(r[ix["Named differently"]])}</td><td class="n">{r[ix["Visual right"]]}</td>'
                         f'<td class="n">{r[ix["Bumper right"]]}</td><td class="n">{r[ix["Could not tell"]]}</td></tr>')
            o.append("      </tbody>\n    </table>\n    </div>")
    return "\n".join(o)


def render_sim(md: str) -> str:
    """The overlay page's table of simulated comparisons (truth known): one row a match, one "Watch" link each, with
    each side's robot-seconds wrong by truth and the listed stretches."""
    o = []
    for head, _, cols, rows in sections(md):
        if "V wrong" not in cols:
            continue
        ix = {c: i for i, c in enumerate(cols)}
        o.append('    <div class="card scroll">\n    <table>\n      <thead><tr><th>Simulated match</th><th>Video</th>'
                 '<th class="n">B wrong</th><th class="n">V wrong</th><th class="n">Stretches</th></tr></thead>\n'
                 '      <tbody>')
        for r in rows:
            m = LINK.search(r[ix["File"]])
            o.append(f'        <tr><td>{text(r[ix["Simulated match"]])}</td><td><a href="{m.group(2)}">Watch</a> '
                     f'<small>{float(r[ix["MB"]]):.0f} MB</small></td><td class="n">{text(r[ix["B wrong"]])}</td>'
                     f'<td class="n">{text(r[ix["V wrong"]])}</td><td class="n">{r[ix["Listed stretches"]]}</td></tr>')
        o.append("      </tbody>\n    </table>\n    </div>")
    return "\n".join(o)


VIEWS_COLS = ("Named differently", "A only", "A only in a camera", "F only", "A named F unknown", "F named A unknown")


def render_views(md: str) -> str:
    """The overlay page's tables of the field-view-only against alliance-camera comparison (a table with an "A only"
    column): one table an event, one row a match in match order, one "Watch" link each, with the robot-seconds of
    each counter."""
    events: dict = {}
    for head, _, cols, rows in sections(md):
        if "A only" not in cols:
            continue
        ix = {c: i for i, c in enumerate(cols)}
        for r in rows:
            events.setdefault(r[ix["Event"]], []).append((ix, r))
    o = []
    for event, rs in events.items():
        o.append(f"    <h3>{text(event)} ({len(rs)} matches)</h3>")
        o.append('    <div class="card scroll">\n    <table>\n      <thead><tr><th>Match</th><th>Video</th>'
                 + "".join(f'<th class="n">{text(c)}</th>' for c in VIEWS_COLS) + "</tr></thead>\n      <tbody>")
        for ix, r in sorted(rs, key=lambda x: match_order(x[1][x[0]["Match"]])):
            m = LINK.search(r[ix["File"]])
            o.append(f'        <tr><td>{text(r[ix["Match"]])}</td><td><a href="{m.group(2)}">Watch</a> '
                     f'<small>{float(r[ix["MB"]]):.0f} MB</small></td>'
                     + "".join(f'<td class="n">{text(r[ix[c]])}</td>' for c in VIEWS_COLS) + "</tr>")
        o.append("      </tbody>\n    </table>\n    </div>")
    return "\n".join(o)


PAGES = (("explainer.html", START, END, render), ("overlay_page.html", "<!-- overlays:start -->", "<!-- overlays:end -->", render_overlays),
         ("overlay_page.html", "<!-- compare:start -->", "<!-- compare:end -->", render_compare),
         ("overlay_page.html", "<!-- simcompare:start -->", "<!-- simcompare:end -->", render_sim),
         ("overlay_page.html", "<!-- viewscompare:start -->", "<!-- viewscompare:end -->", render_views))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    md = (HERE / "VIDEOS.md").read_text()
    stale = 0
    for name, start, end, fn in PAGES:
        page = HERE / name
        s = page.read_text()
        i, j = s.index(start) + len(start), s.index(end)
        new = s[:i] + "\n" + fn(md) + "\n" + s[j:]
        stale += new != s
        if not a.check:
            page.write_text(new)
            print(name, "list rewritten" if new != s else "list already up to date")
    # links written by hand outside the lists (the short tables at the top) must name a video the lists link to, not a replaced one
    linked = {m[0] for m in LINK.findall(md)}
    for name in sorted({p[0] for p in PAGES}):
        old = sorted(set(re.findall(r"sim_\w+\.mp4", (HERE / name).read_text())) - linked)
        if old:
            stale += 1
            print(name, "links to videos that VIDEOS.md does not link to:", ", ".join(old))
    if a.check:
        sys.exit(1 if stale else 0)


if __name__ == "__main__":
    main()
