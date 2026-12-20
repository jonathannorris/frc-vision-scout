"""Compare matched, hand-marked regions in three broadcast views.

Regions are polygons in the 1920 by 1080 programme frame. They belong to a
camera setup. Do not reuse on other events without checking alignment.
The measures include movement behind glass, players, balls and occluders.
They cannot isolate specular reflections or count individual spectators.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def read(path):
    img = cv2.imread(str(path))
    if img is None or img.shape != (1080,1920,3):
        raise ValueError(f"Expected a full broadcast frame at {path}")
    return img


def window(poly):
    uv = np.array(poly,np.int32)
    x, y, w, h = cv2.boundingRect(uv)
    if min(x,y) < 0 or len(uv) < 3 or x+w > 1921 or y+h > 1081:
        raise ValueError(f"Bad region {poly}")
    m = np.zeros((min(h,1080-y),min(w,1920-x)), np.uint8)
    cv2.fillPoly(m, [uv-np.array([x,y],np.int32)], 1)
    return (slice(y,y+h),slice(x,x+w)), m.astype(bool)


def measure(images, box, mask):
    records, levels = [], []
    for image in images:
        bgr = image[box]
        grey = cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY).astype('f')
        base = cv2.GaussianBlur(grey,(7,7),1.25)
        diff = cv2.Sobel(base,cv2.CV_32F,1,0)**2+cv2.Sobel(base,cv2.CV_32F,0,1)**2
        hsv = cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV)
        pix = grey[mask]
        red, green, blue = bgr[mask,::-1].mean(axis=0)
        records.append(dict(light=pix.mean(),contrast=pix.std(),highlight=np.percentile(pix,95),
                            white_pct=100*np.mean(pix>222),shadow=np.percentile(pix,5),
                            red=red,green=green,blue=blue,saturation=hsv[:,:,1][mask].mean(),
                            edge=np.sqrt(diff[mask]).mean()/8,grain=np.abs(grey-base)[mask].mean()))
        levels.append(pix)
    stats = {k:round(float(np.mean([r[k] for r in records])),3) for k in records[0]}
    stats["time_sd"] = round(float(np.mean(np.std(levels,axis=0))),3)
    return stats


def sheet(rows, title, names, file):
    tiles = []
    for frame, images in rows:
        caption = np.full((23,sum(v.shape[1] for v in images),3),17,np.uint8)
        for j, text in enumerate(names):
            cv2.putText(caption,f"{text}   f{frame}",(images[j].shape[1]*j+4,16),0,.48,(240,240,240),1,cv2.LINE_AA)
        tiles.extend((caption,np.hstack(images)))
    if not cv2.imwrite(str(file),np.vstack(tiles),[cv2.IMWRITE_JPEG_QUALITY,96]):
        raise OSError(file)


def compare(real, before, after, indices, regions, out, label, examples, names, first):
    zones = {k:window(poly) for k,poly in regions.items()}
    samples = {k:[[],[],[]] for k in zones}
    previews = {k:[] for k in zones}
    for i in indices:
        images = [read(real/f"real_f{i+first}.png"), read(before/f"full_{i:05d}.png"), read(after/f"full_{i:05d}.png")]
        for k, ((sy,sx),mask) in zones.items():
            for source, im in zip(samples[k],images):
                source.append(im[sy,sx].copy())
            if i not in examples:
                continue
            x0,x1 = max(0,sx.start-48),min(1920,sx.stop+48)
            y0,y1 = max(0,sy.start-52),min(1080,sy.stop+52)
            if x1-x0 < 274:
                x0 = np.clip((x1+x0)//2-137,0,1920-274)
                x1 = x0+274
            previews[k].append((i+first,[im[y0:y1,x0:x1].copy() for im in images]))
    summary = {}
    for k, (_,mask) in zones.items():
        results = [measure(a,np.s_[:,:],mask) for a in samples[k]]
        summary[k] = {key:[row[key] for row in results] for key in results[0]}
        rgb = np.array([summary[k][c] for c in ("red","green","blue")])
        summary[k]["colour_gap"] = np.linalg.norm(rgb-rgb[:,:1],axis=0).round(2).tolist()
        print(k,*[summary[k][t] for t in ("light","contrast","edge","colour_gap")])
        if previews[k]:
            sheet(previews[k],k,names,out/f"{label}_{k}.jpg")
    (out/f"{label}_regions.json").write_text(json.dumps(
        dict(indices=indices, regions=regions, names=names, values=summary),indent=1)+"\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for flag in ("real","before","after","regions","out"):
        ap.add_argument("--"+flag,type=Path,required=True)
    ap.add_argument("--indices",required=True)
    ap.add_argument("--label",required=True)
    ap.add_argument("--names",nargs=3,default=["Broadcast","Before","After"])
    ap.add_argument("--examples",default="")
    ap.add_argument("--select",nargs="+")
    ap.add_argument("--first",type=int,default=248)
    args = ap.parse_args()
    regions = json.loads(args.regions.read_bytes())
    if args.select:
        regions = {k:regions[k] for k in args.select}
    indices = [int(i) for i in args.indices.split(",")]
    args.out.mkdir(exist_ok=True)
    compare(args.real,args.before,args.after,indices,regions,args.out,args.label,
            {int(i) for i in args.examples.split(",") if i},args.names,args.first)
