"""Test sparse versus range output and MP4 registration at selected stills.

Use only exact file paths and one-frame seeks. Check neighbouring samples
at worker boundaries in addition to the first and last frame. The checks
are done against each range's own uncompressed picture. An earlier render
may differ in noise, cover, and board text, so report those separately.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from matcher_crops import frame, probe
from realism_refs import caption, crop, grid
from realism_score import color_dist, edge, gray, lines, read, write


def diff(a, b):
    if a.shape != b.shape:
        raise ValueError("Comparison windows differ")
    return round(float(cv2.norm(a,b,cv2.NORM_L1)/a.size),5)


def indexed(folder):
    info = json.loads((folder/'truth.json').read_bytes())
    return info, {r["job_index"]:r for r in info["frames"]}


def check_views(folder,indices,earlier):
    truth, records = indexed(folder)
    fps = truth["fps"]
    start = truth["frames"][0]["job_index"]
    n = len(records)
    if n != len(truth["frames"]):
        raise ValueError("Repeated frame")
    for j,r in enumerate(truth["frames"]):
        if (r["job_index"] != start+j or r["video_frame"] != j or
                r["source_frame"] != truth["frames"][0]["source_frame"]+j):
            raise ValueError(("Timeline drift",j))
    info = dict(folder=str(folder), fps=fps, count=n, start=start, streams={},samples=[],comparisons=[])
    y0 = truth["render"]["full_frame"].get("window_y0",0)
    # The Ontario heading covering rows 15..67 of the saved broadcast
    # still is absent from the field encoder input. Use a common window.
    field = slice(y0+84, y0+540)
    info["broadcast_field_rows"] = [field.start,field.stop]
    paths = {name:folder/truth["video"][name] for name in ("field","broadcast")}
    for name,movie in paths.items():
        info["streams"][name] = probe(movie,n,fps,(1920,540 if name=="field" else 1080))
    selected = set(indices)
    if not {start,start+n-1} <= selected or not selected <= records.keys():
        raise ValueError("Need at least the first and last frame as uncompressed stills")
    for i in sorted(selected):
        pic = read(folder/f"full_{i:05d}.png")
        row = dict(index=i,video_frame=i-start,source_frame=records[i]["source_frame"])
        for name,movie in paths.items():
            encoded = frame(movie,i-start,fps)
            if name == "field":
                encoded = encoded[84:540]
                rows = field
            else:
                rows = slice(None)
            error = diff(encoded,pic[rows])
            neighbours = []
            for k in (i-1,i+1):
                if k in selected:
                    neighbour = read(folder/f"full_{k:05d}.png")[rows]
                    neighbours.append([k,diff(encoded,neighbour)])
            row[name] = dict(error=error,neighbours=neighbours,
                             closest=all(error<d for _,d in neighbours) if neighbours else None)
        info["samples"].append(row)
    for ref in earlier:
        meta, old = indexed(ref)
        if meta["match"] != truth["match"] or meta["teams"] != truth["teams"]:
            raise ValueError("Different match or teams")
        shared = sorted(set(old)&records.keys())
        tests = []
        for i in shared:
            a,b = old[i],records[i]
            if any(a[k]!=b[k] for k in ("job_index","source_frame","blender_frame","flight_balls")):
                raise ValueError(("Different clocks or flight",i))
            slots = {r["slot"]:r for r in a["robots"]}
            moved = []
            for r in b["robots"]:
                x = slots[r["slot"]]
                if any(x.get(k)!=r.get(k) for k in ("team","x","y","z","yaw","pitch","roll","box_amodal",
                                                  "bumper_uv","held_fuel")):
                    raise ValueError(("Different pose",r["slot"],i))
                if x["box_visible"]!=r["box_visible"]:
                    moved.append(r["slot"])
            def mask(base):
                path = base/'masks'/f"robot_{i:05d}.png"
                m = cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
                if m is None or m.shape!=(540,1920):
                    raise ValueError(path)
                return m
            m0,m1 = mask(ref),mask(folder)
            result = dict(index=i,mask_disagreement=int(np.count_nonzero(m0!=m1)),box_differences=moved)
            if i in selected and (ref/f"full_{i:05d}.png").is_file():
                x,y = (read(z/f"full_{i:05d}.png") for z in (ref,folder))
                result["field_delta"] = diff(x[field],y[field])
                result["full_delta"] = diff(x,y)
            tests.append(result)
        info["comparisons"].append(dict(folder=str(ref),count=len(shared),samples=tests,
                                  pixels=sum(t["mask_disagreement"] for t in tests),
                                  boxes=sum(len(t["box_differences"]) for t in tests)))
    return info, records, paths


def paired(info, records, paths, real, scores, out):
    stats = json.loads(scores.read_bytes())
    before, trial = map(Path, stats["final"])
    rows, tiles = [], []
    for fr in stats["moments"]:
        i = fr["index"]
        if i not in records:
            continue
        source = records[i]["source_frame"]
        if source != fr["source"]:
            raise ValueError((i,source))
        paths_i = [real/f"real_f{source}.png",before/f"field_{i:05d}.png", trial/f"field_{i:05d}.png"]
        y = info["broadcast_field_rows"][1]-540
        images = [read(paths_i[0])[y:y+540],read(paths_i[1]),read(paths_i[2])]
        encoded = frame(paths["field"],records[i]["video_frame"],info["fps"])
        images.append(encoded)
        for r in fr["robots"]:
            centres = r["centres"]+[r["centres"][-1]]
            cuts = [crop(p,c,tuple(r["size"])) for p,c in zip(images,centres)]
            h,w = cuts[0].shape[:2]
            top = np.s_[:round(.62*h),round(.08*w):round(.92*w)]
            robot = next(z for z in records[i]["robots"] if str(z["team"])==r["team"])
            rows.append(dict(index=i,team=r["team"],speed_ft_s=round(robot["speed"]/.3048,3),
                             colour=[color_dist(cuts[0],a) for a in cuts[1:]],
                             upper=[color_dist(cuts[0][top],a[top]) for a in cuts[1:]],
                             edge=[edge(gray(a)) for a in cuts],
                             lines=[lines(gray(a)) for a in cuts]))
            names = [f"REAL {r['team']}    source {source}",f"BEFORE   job {i}","FINAL   still",
                     f"FINAL   movie  {robot['speed']/.3048:.1f} ft/s"]
            if len(tiles)<24 or robot["speed"]>1.524:
                tiles.append(grid([caption(cv2.resize(crop(p,c,(172,106)),(344,212)),label)
                                   for p,c,label in zip(images,centres,names)],4))
    info["pairs"] = rows
    for k in ("colour","upper","edge","lines"):
        for g,rr in [("all",rows),("fast",[r for r in rows if r["speed_ft_s"]>5.])]:
            if rr:
                info.setdefault(g,dict(n=len(rr)))[k] = np.round(np.median([r[k] for r in rr],0),4).tolist()
    for j in range(0,len(tiles),6):
        write(out.with_name(out.stem+f"_encoded_{j//6+1}.jpg"),np.vstack(tiles[j:j+6]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--final",required=True,type=Path)
    p.add_argument("--indices",required=True)
    p.add_argument("--compare",type=Path,action="append",default=[])
    p.add_argument("--scores",type=Path,help="scores for the same stills before and after")
    p.add_argument("--real",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    cv2.setNumThreads(1)
    info,records,paths=check_views(a.final,list(map(int,a.indices.split(','))),a.compare)
    if a.scores:
        if not a.real:
            p.error("Need local --real folder for paired measurements")
        paired(info,records,paths,a.real,a.scores,a.out)
    a.out.write_text(json.dumps(info,indent=1,allow_nan=False))
    print(info.get('all'),info.get('fast'))
    for r in info["comparisons"]:
        print(r['folder'],r['count'],'overlap, changed mask pixels',r['pixels'],'changed boxes',r['boxes'])
    for movie in paths:
        print(movie,"median absolute difference",np.median([r[movie]["error"] for r in info["samples"]]),
              "seek checks by closest picture",
              [r["index"] for r in info["samples"] if r[movie]["closest"] is False])


if __name__=="__main__":
    main()
