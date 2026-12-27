"""The owner's progress page for the season queue: one short markdown file, rewritten by the queue (season_queue.py).

<root>/queue_page.json holds what the queue cannot know; without that file there is no page. The queue only reads it:
  path          the file to write (the only file ever written there)
  names         {event key: name shown}
  site          {event key: "new" | "older"}; not listed = not on the site. "new" is set by hand once an event is published
  download_now  events to fetch now, in order: {"key", "name", "matches", "with_video"}
  later         events to fetch when few are left, ranked, same fields
  notes         extra lines under the table
  skip          {event key: [match key, ...]}: videos of an event to download that are already on the NAS elsewhere
  singles       {"folder": name, "why": one line, "files": [{"file": name without extension, "id": YouTube id, "name": what it is}, ...]}: single videos to fetch into
                a folder of their own, such as a second video of a match that was replayed; a list of its own under the events
  downloads     false: a page about progress only, for a run whose videos are all here (no download lists, nothing about folders)
  title         the page's heading, default "Match video queue"
An event leaves both lists once it is in queue.json, and only then.

render() is a pure function. put() copies the finished text with a child process and a short limit: a NAS that is away or
hangs costs the queue at most WAIT_S, and never an error.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path

WAIT_S = 10.0
FEW = 3                      # this many events waiting, or fewer: time to download (the wait must cover the download)
SITE = {"new": "New tracker", "older": "Older version"}
END = """
## How a finished download should look

Same as Half Moon Bay and Cabarrus:

- One folder per event, named `<key> - <name>`, for example `2026capin - Pinnacles`.
- One video per match, named by match key: `2026capin_qm1.mp4`, `2026capin_sf1m1.mp4`, `2026capin_f1m1.mp4`.
- `manifest.csv`, and `verification.txt` written last. That file is the sign that the event is complete.

This folder is checked about once an hour. A complete event is compared with The Blue Alliance's match list, taken off
the list above and added to the queue.

## Deleting videos

No videos are deleted for now: every match will be processed once more with the finished tracker. Don't download an event
again because its folder is gone: only the "Download now" list counts.
"""


def match_name(m: str) -> str:
    k = m.split("_", 1)[-1]
    g = re.fullmatch(r"(qm|sf|f)(\d+)(?:m(\d+))?", k)
    if not g:
        return k
    if g[1] == "f":
        return f"final {g[3] or g[2]}"
    return f"{'qualification' if g[1] == 'qm' else 'semifinal'} {g[2]}"


def lists(page: dict, queued: set, waiting: int, moved: list) -> tuple[list, list, list]:
    """(download now, later, moved): the page's two lists without what is in queue.json. `moved` are the keys the queue has
    taken from "later" so far; it only grows, so nothing goes back because of the count. The top of "later" moves up
    until the events waiting and the events being downloaded are more than FEW together."""
    now, seen = [], set(queued)
    first = list(page.get("download_now") or [])
    first += [d for k in moved for d in page.get("later") or [] if d["key"] == k]
    for d in first:
        if d["key"] not in seen:
            seen.add(d["key"])
            now.append(d)
    later = []
    for d in page.get("later") or []:
        if d["key"] not in seen:
            seen.add(d["key"])
            later.append(d)
    moved = list(moved)
    while later and waiting + len(now) <= FEW:
        moved.append(later[0]["key"])
        now.append(later.pop(0))
    return now, later, moved


def line(d: dict) -> str:
    return (f"- `{d['key']}` | {d['name']} | {d['matches']} matches, {d['with_video']} with a video | "
            f"https://www.thebluealliance.com/event/{d['key']}")


def skip_lines(page: dict, now: list) -> list[str]:
    """Videos of the events to download that are on the NAS already. A section of its own: another program reads the
    lines above it, and may download whole events; that does no harm."""
    skip = {d["key"]: (page.get("skip") or {}).get(d["key"]) for d in now}
    if not any(skip.values()):
        return []
    order = {"qm": 0, "sf": 1, "f": 2}

    def key(k: str):
        g = re.fullmatch(r"([a-z]+)(\d+)(?:m(\d+))?", k)
        return (order.get(g[1], 9), int(g[2]), int(g[3] or 0)) if g else (9, 0, 0)
    out = ["## Already here (these videos can be skipped)", "",
           "For these events only the other matches are needed. Downloading the whole event is fine too.", ""]
    for k, ms in skip.items():
        if ms:
            short = sorted((m.split("_", 1)[-1] for m in ms), key=key)
            out.append(f"- `{k}`, {len(short)} videos: {', '.join(short)}")
    return out + [""]


def single_lines(page: dict) -> list[str]:
    """Single videos to download, in a section of its own (see skip_lines for why)."""
    g = page.get("singles") or {}
    if not g.get("files"):
        return []
    return ["## Single videos to download", "", *([g["why"], ""] if g.get("why") else []),
            f"Put them in a new folder named `{g['folder']}`, with exactly these names. Never replace, rename or delete the present video of the match. "
            "Write `verification.txt` in that folder last, as the sign that all are there; name in it any video that could not be downloaded.", "",
            *(f"- `{f['file']}` | {f['name']} | https://www.youtube.com/watch?v={f['id']}" for f in g["files"]), ""]


def render(events: list[dict], page: dict, now: list, later: list, stopped: str | None = None,
           at: datetime | None = None) -> str:
    """events, in queue order: {"key", "total", "done", "set_aside": [match, ...], "finished": bool, "now": bool (being
    run), "cameras": bool (its camera fits are not all looked at)}; now, later: lists().
    stopped: one plain sentence when the queue stopped with an error. Another program reads the first two sections: one
    line per event, exactly as line() writes it, or "None"."""
    at = at or datetime.now()
    names, site = page.get("names") or {}, page.get("site") or {}
    next_ = next((e for e in events if not (e["finished"] or e["now"] or e["cameras"])), None)
    fetch = page.get("downloads", True)
    out = [f"# {page.get('title') or 'Match video queue'}", "", f"Last updated: {at.day} {at:%B %Y}, {at.hour % 12 or 12}:{at:%M %p}", ""]
    out += ["## Download now", "",
           'Download every event in this list, top to bottom. If the list says "None", there is nothing to download.', "",
           *([line(d) for d in now] or ["None"]), "",
           "## Later (don't download yet)", "",
           'These move up to "Download now" when they are needed.', "",
           *([line(d) for d in later] or ["None"]), "",
           *skip_lines(page, now), *single_lines(page),
           "## Progress", ""] if fetch else [
        f"**{sum(e['done'] for e in events):,} of {sum(e['total'] for e in events):,} matches done.**", ""]
    if fetch and page.get("progress") is False:       # the table is on another page: only the notes here
        return "\n".join(out + [f"- {x}" for x in page.get("notes") or []]) + "\n" + END
    if stopped:
        out += [f"**{stopped}**", ""]
    out += ["| Event | Key | Matches done | Status | On the site |", "|---|---|---|---|---|"]
    for e in events:
        k = e["key"]
        if e["finished"]:
            s = "Finished" if site.get(e.get("run") if e.get("run") in names else k) == "new" else "Finished, being checked"
        elif e["now"]:
            s = "Stopped" if stopped else "Running now"
        else:
            s = "Next" if e is next_ else "Waiting"
            if e["cameras"]:
                s += ", cameras being set up"
        r = e.get("run") if e.get("run") in names else None       # a run of its own with a name of its own: further matches of an event
        name = names[r] if r else names.get(k, k) + (", second pass" if e.get("second") else "")
        out.append(f"| {name} | `{k}` | {e['done']} of {e['total']} | {s} | {SITE.get(site.get(r or k), 'No')} |")
    out.append("")
    if any(site.get(e["key"]) == "older" for e in events):
        out.append('- "Older version" means the event is on the site from an earlier tracker and is being run again.')
    out.append("- Each finished event is checked before it goes on the site.")
    for e in events:
        if e["set_aside"]:
            n = [match_name(m) for m in e["set_aside"]]
            what = ", ".join(n[:6]) + (f" and {len(n) - 6} more" if len(n) > 6 else "")
            out.append(f"- {names.get(e['key'], e['key'])}: {what} could not be processed and "
                       f"{'is' if len(n) == 1 else 'are'} set aside.")
    out += [f"- {x}" for x in page.get("notes") or []]
    out.append("- The queue pauses for games and other jobs on the PC, so times are rough.")
    return "\n".join(out) + "\n" + (END if fetch else "")


def put(src: Path, dst: str, wait_s: float = WAIT_S) -> str | None:
    """Replace dst with a copy of src, whole or not at all; None, or why not. Never waits longer than wait_s, even for a child that a dead
    network mount holds."""
    part = os.path.join(os.path.dirname(dst), f".{os.path.basename(dst)}.new")
    try:
        c = subprocess.Popen(["timeout", "-k", "2", str(wait_s), "sh", "-c", 'cp -- "$1" "$2" && mv -f -- "$2" "$3"', "sh", str(src), part, dst], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return f"{type(e).__name__}"
    end = time.time() + wait_s
    while time.time() < end:
        code = c.poll()
        if code is not None:
            return None if code == 0 else f"copy failed ({code})"
        time.sleep(0.05)
    try:
        os.killpg(c.pid, signal.SIGKILL)              # the copy too, not only the one that watches it
        c.wait(0.5)
    except (OSError, subprocess.TimeoutExpired):      # held by the mount: it goes when that answers
        pass
    return f"no answer within {wait_s:.0f} s"
