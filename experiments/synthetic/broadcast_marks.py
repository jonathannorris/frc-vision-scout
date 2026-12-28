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


def words(video,folder,job,shots=48):
    """Add the event's title and the match's label to a folder of marks, as the broadcast set them.

    Each is the middle value of many frames spread over the match, so what moves behind the slightly clear title box
    drops out. load() lays them over the drawn ones; a folder without them keeps the drawn type.
    """
    import cv2
    import numpy as np
    houston = bool(job.get("layout"))
    rects = {"label":(630,16,1290,60) if houston else (630,917,1290,959)}
    if job["overlay"].get("title_bounds") and not houston:
        x,y,r,b = job["overlay"]["title_bounds"]
        rects["title"] = (x,y,r+1,b)
    clip = cv2.VideoCapture(str(video))
    step = 2 if clip.get(cv2.CAP_PROP_FPS) > 45 else 1       # job frames count 30 a second
    ev = job["overlay"]["events"]
    seen = []
    for f in np.linspace(ev["match_start"]+90,ev["match_end"]-90,shots).astype(int):
        clip.set(cv2.CAP_PROP_POS_FRAMES,int(f)*step)
        ok,im = clip.read()
        if ok:
            im = im if im.shape[:2] == (1080,1920) else cv2.resize(im,(1920,1080),interpolation=cv2.INTER_CUBIC)
            seen.append({k:im[b:d,a:c] for k,(a,b,c,d) in rects.items()})
    m = json.loads((folder/"index.json").read_bytes())
    m["words"] = {k:list(v) for k,v in rects.items()}
    for k in rects:
        cv2.imwrite(str(folder/(k+".png")),np.median([s[k] for s in seen],0).astype("uint8"))
    (folder/"index.json").write_text(json.dumps(m,indent=1))
    print(job["match"],"words from",len(seen),"frames",m["words"])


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
    for name,(x,y,r,b) in (m.get("words") or {}).items():
        with Image.open(folder/(name+".png")) as text:
            art.append(((x,y),text.convert("RGB")))
    # Optional border on the local team tile. Never cover the number or icon.
    if m.get('outlined_team') == 188 and job['match']=='2026onbar_qm60' and teams['red'][2]==188:
        for x,y,w,h in [(674,975,102,3),(674,1017,102,3),(674,978,3,39),(773,978,3,39)]:
            art.append(((x,y), Image.new('RGB',(w,h),(255,224,44))))
    return m,art


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--still",type=Path)
    ap.add_argument("--match")
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--bar-style",choices=("large_top",))
    ap.add_argument("--words",nargs=2,type=Path,metavar=("VIDEO","JOB"),help="add the title and label to an existing --out")
    a=ap.parse_args()
    if a.words:
        words(a.words[0],a.out,json.loads((a.words[1]/"job.json").read_bytes()))
        raise SystemExit
    if not (a.still and a.match):
        ap.error("give --still and --match, or --words")
    prepare(a.still,a.match,a.out,a.bar_style)
