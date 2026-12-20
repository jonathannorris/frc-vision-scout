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


def boxes(teams):
    yield "game_left", (451,917,629,959)
    yield "game_right", (1291,917,1469,959)
    for side, starts in (("red",[457,568,678]),("blue",[1148,1258,1368])):
        if len(teams[side]) != 3:
            raise ValueError("The Ontario bar expects three teams on each side")
        for team,x in zip(teams[side],starts):
            yield f"icon_{int(team)}",(x,980,x+33,1014)


def prepare(still,match,dst):
    meta = json.loads((ROOT/"data/dashboard"/match/"meta.json").read_bytes())
    teams = meta["teams_schedule"]
    with Image.open(still) as photo:
        if photo.size != (1920,1080):
            raise ValueError("Expected a native 1080p frame with the Ontario bar")
        dst.mkdir(parents=True,exist_ok=False)
        for name,rect in boxes(teams):
            photo.crop(rect).convert("RGB").save(dst/(name+".png"))
    (dst/"index.json").write_text(json.dumps(dict(match=match,source=still.name,teams=teams,
                        boxes=dict(boxes(teams)),note="Small static Ontario marks only. Local use."),indent=1))
    print(match,teams,dst)


def load(folder,job):
    m = json.loads((folder/"index.json").read_bytes())
    teams = job["overlay"]["teams"]
    if job.get("layout") or m["match"] != job["match"] or m["teams"] != teams:
        raise ValueError("Wrong event, match, broadcast layout or lineup for these graphics")
    art = []
    for name,(x,y,r,b) in boxes(teams):
        with Image.open(folder/(name+".png")) as icon:
            if icon.size != (r-x,b-y):
                raise ValueError(f"Unexpected dimensions for {name}")
            art.append(((x,y),icon.convert("RGB")))
    return m,art


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--still",required=True,type=Path)
    ap.add_argument("--match",required=True)
    ap.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    prepare(a.still,a.match,a.out)
