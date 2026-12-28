"""Small private, local-only graphics in the Ontario score strip.

Extract the two static game marks and six avatars from one vetted still.
No scores, digits outside the logos, video, drivers or field pixels. Keep
the directory out of the scene upload. All live type is drawn by broadcast.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def boxes(teams,style=None):
    if style == "large_top":
        yield "game_left", (0,0,300,42)
        yield "game_right", (1620,0,1920,42)
        for side, starts in (("red",[42,252,447]),("blue",[1355,1557,1760])):
            for team,x in zip(teams[side],starts,strict=True):
                yield f"icon_{int(team)}",(x,57,x+38,79)
        return
    yield "game_left", (451,917,629,959)
    yield "game_right", (1291,917,1469,959)
    for side, starts in (("red",[457,568,678]),("blue",[1148,1258,1368])):
        if len(teams[side]) != 3:
            raise ValueError("The Ontario bar expects three teams on each side")
        for team,x in zip(teams[side],starts):
            yield f"icon_{int(team)}",(x,980,x+33,1014)


def prepare(still,match,dst,style=None):
    meta = json.loads((ROOT/"data/dashboard"/match/"meta.json").read_bytes())
    teams = meta["teams_schedule"]
    with Image.open(still) as photo:
        if photo.size != (1920,1080):
            raise ValueError("Expected a native 1080p frame with the Ontario bar")
        dst.mkdir(parents=True,exist_ok=False)
        for name,rect in boxes(teams,style):
            photo.crop(rect).convert("RGB").save(dst/(name+".png"))
    (dst/"index.json").write_text(json.dumps(dict(match=match,source=still.name,teams=teams,
                        boxes=dict(boxes(teams,style)),note="Small static Ontario marks only. Local use."),indent=1))
    print(match,teams,dst)


def championship_boxes(teams,layout):
    """Static art within the existing opaque rectangles, in full-screen coordinates."""
    if layout not in ("cmp2026","cmp2026_einstein"):
        raise ValueError(layout)
    playoff = layout == "cmp2026_einstein"
    yield "left", (450,16,630,60)
    yield "right", (1290,16,1470,60)
    yield "stone", (0,703,1920,746)
    yield "post", (936,746,990,983)
    yield "banner", (511,984,1408,1056)
    if playoff:
        yield "left_badge", (383,61,449,127)
        yield "right_badge", (1471,61,1537,127)
    y = 129 if playoff else 81
    for side,starts in (("blue",[458,568,677]),("red",[1148,1258,1367])):
        for team,x in zip(teams[side],starts,strict=True):
            yield f"icon_{int(team)}",(x,y,x+34,y+32)


def load(folder,job):
    m = json.loads((folder/"index.json").read_bytes())
    teams = job["overlay"]["teams"]
    if m.get("layout") != job.get("layout") or m["match"] != job["match"] or m["teams"] != teams:
        raise ValueError("Wrong event, match, broadcast layout or lineup for these graphics")
    art = []
    rects = championship_boxes(teams,job["layout"]) if job.get("layout") else boxes(teams,job["overlay"].get("bar_style"))
    for name,(x,y,r,b) in rects:
        with Image.open(folder/(name+".png")) as icon:
            if icon.size != (r-x,b-y):
                raise ValueError(f"Unexpected dimensions for {name}")
            art.append(((x,y),icon.convert("RGB")))
    # Optional border on the local team tile. Never cover the number or icon.
    if m.get('outlined_team') == 188 and job['match']=='2026onbar_qm60' and teams['red'][2]==188:
        for x,y,w,h in [(674,975,102,3),(674,1017,102,3),(674,978,3,39),(773,978,3,39)]:
            art.append(((x,y), Image.new('RGB',(w,h),(255,224,44))))
    return m,art


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--still",required=True,type=Path)
    ap.add_argument("--match",required=True)
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--bar-style",choices=("large_top",))
    a=ap.parse_args()
    prepare(a.still,a.match,a.out,a.bar_style)
