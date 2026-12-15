"""Rewrite the video list in explainer.html from VIDEOS.md.

VIDEOS.md is the list of record. This turns each of its tables into a table on the explainer page, between the two
`videos:start` / `videos:end` comment lines, so the page never has to be edited by hand when a video is added.

    uv run python experiments/synthetic/videos_html.py          # rewrite explainer.html in place
    uv run python experiments/synthetic/videos_html.py --check  # exit 1 if the page is out of date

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
        o.append(f"  <h3>{text(head)}</h3>")
        if intro:
            o.append(f"  <p>{text(intro)}</p>")
        o.append('  <div class="card scroll">\n    <table>')
        ix = {c: i for i, c in enumerate(cols)}
        if "Match" in ix:                       # overlays: one row a match and kind, a link per size
            groups: dict = {}
            for r in rows:
                groups.setdefault((r[ix["Match"]], r[ix["What"]], r[ix["Date"]]), []).append(r)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    page = HERE / "explainer.html"
    s = page.read_text()
    i, j = s.index(START) + len(START), s.index(END)
    new = s[:i] + "\n" + render((HERE / "VIDEOS.md").read_text()) + "\n" + s[j:]
    if a.check:
        sys.exit(0 if new == s else 1)
    page.write_text(new)
    print("video list rewritten" if new != s else "video list already up to date")


if __name__ == "__main__":
    main()
