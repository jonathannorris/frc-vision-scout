"""Write dashboard/sitemap.xml, the list of the site's public pages (https://www.sitemaps.org/protocol.html).

    python3 dashboard/sitemap.py [--data path/or/url/of/the/data/folder]

landing_bake.py writes it too, so it is made anew with the homepage after every event. It lists the homepage, the Events, Teams, Compare
(without teams), Data and Queue pages, every season of the first two and official event, and the events, teams and matches of the published index.json.
The addresses are the ones js/route.js uses.

Not in it: a number that is no official team wherever it played, as it has no page (offseason.py), the robot photos page (a page for checking training data) and pages that are not linked from the site; this file is
public, so nothing in it may name those. There is no <lastmod>: exported_at in index.json is when a match's files were made, and
later steps can change them without touching it. The same index.json always gives the same bytes. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from offseason import is_offseason, is_unofficial_team  # noqa: E402

OUT = Path(__file__).resolve().parent / "sitemap.xml"
SITE = "https://frcscout.app"
LEFT_OUT = {"2026isde1", "2026isde3", "2026isde4"}  # never played, or without videos; js/eventnames.js has the same list
FIXED = ["/", "/events", "/teams", "/compare", "/data", "/queue"]
MAX_URLS, MAX_BYTES = 50_000, 50_000_000  # the protocol's limits for one file


def natural(s: str) -> list:
    """Sort key with numbers in number order: qm2 before qm10, team 610 before 1114."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.findall(r"\d+|\D+", s)]


def paths(index: dict, calendars: dict | None = None) -> list[str]:
    """Every public page's address, without the host."""
    years = calendars or {}
    events = set(index["events"]).union(*years.values()) - LEFT_OUT
    at = lambda p: index["events"].get(p["match"].split("_")[0])  # noqa: E731
    teams = [t for t, played in index["teams"].items() if not played or not all(is_unofficial_team(t, at(p)) for p in played)]
    newest = max((m["id"][:4] for m in index["matches"] if not is_offseason(index["events"].get(m["id"].split("_")[0]))), default="")  # its teams are at /teams
    groups = (("events", map(str, years)), ("teams", [y for y in map(str, years) if y != newest]), ("event", events), ("team", teams), ("match", [m["id"] for m in index["matches"]]))
    return FIXED + [f"/{page}/{quote(key, safe='')}" for page, keys in groups for key in sorted(set(keys), key=natural)]


def sitemap(index: dict, calendars: dict | None = None) -> str:
    urls = paths(index, calendars)
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{escape(SITE + p)}</loc></url>\n" for p in urls) + "</urlset>\n")
    if len(urls) > MAX_URLS or len(text.encode()) > MAX_BYTES:
        raise SystemExit(f"{len(urls)} pages are too many for one sitemap: split it and list the parts in a sitemap index")
    return text


def write(index: dict, calendars: dict | None = None) -> int:
    """Write the file; how many pages it lists."""
    text = sitemap(index, calendars)
    OUT.write_text(text, encoding="utf-8")
    return text.count("<loc>")


def main() -> None:
    import seasons

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(OUT.parent.parent / "data/dashboard"))
    src = f"{ap.parse_args().data}/index.json"
    if src.startswith("http"):
        with urllib.request.urlopen(src) as r:  # noqa: S310 (the local preview server)
            index = json.load(r)
    else:
        index = json.loads(Path(src).read_text(encoding="utf-8"))
    root = seasons.DATA if src.startswith("http") else Path(src).parent.parent
    print("wrote", write(index, seasons.needed(root)), "pages into", OUT.name)


if __name__ == "__main__":
    main()
