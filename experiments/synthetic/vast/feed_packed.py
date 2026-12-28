"""Unpack a render's packed lossless pictures (realism_pull.py --webp records, kept as tar files) just ahead of finish.py
--stream, so a whole match never has to lie unpacked on the disk.

    python feed_packed.py --records <folder with batch_NNN.tar> --feed <keep_packed.py's feed.json> --out <render folder>

feed.json: {"batch_000.tar": [[name in the tar, name for finish.py], ...], ...} in frame order. Every picture's pixels are
checked against the checksum the rendering machine made. At most --ahead frames of colour wait in the folder: finish.py
deletes them once used, the robot masks stay for the checks after it.
"""
import argparse
import json
import os
import re
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2

from realism_pull import decode_record


def save(bgr, path):
    ok, data = cv2.imencode(".png", bgr, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    if not ok:
        raise OSError(path)
    part = path.with_suffix(".part")
    part.write_bytes(data)
    os.replace(part, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--feed", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ahead", type=int, default=120)
    ap.add_argument("--start", type=int, default=0, help="leave out frames before this one (to try a stretch)")
    a = ap.parse_args()
    cv2.setNumThreads(1)
    feed = json.loads(a.feed.read_text())
    total, t0 = 0, time.time()
    with ThreadPoolExecutor(2) as pool:
        for batch, names in sorted(feed.items()):
            if max(int(n[-9:-4]) for _, n in names) < a.start:
                continue
            last, jobs, seen = {}, [], []
            name_of = dict(names)
            with open(a.records / batch, "rb", buffering=1 << 22) as f, tarfile.open(fileobj=f, mode="r|") as tar:
                for m in tar:
                    name = name_of[m.name]
                    kind, index = re.fullmatch(r"(\w+)_(\d{5})\.png", name).groups()
                    bgr, _ = decode_record(tar.extractfile(m).read(), last, kind)
                    seen.append(m.name)
                    i = int(index)
                    if i < a.start:
                        continue
                    if kind == "beauty":
                        while (a.out / f"beauty_{i - a.ahead:05d}.png").exists():
                            time.sleep(.1)
                    jobs.append(pool.submit(save, bgr, a.out / name))
                    while len(jobs) > 8:
                        jobs.pop(0).result()
            for j in jobs:
                j.result()
            if seen != [n for n, _ in names]:
                raise ValueError(f"{batch}: not the expected pictures")
            total += len(seen)
            print(time.strftime("%T"), batch, total, "pictures", round(total / (time.time() - t0)), "a second", flush=True)
    print("FED", total)


if __name__ == "__main__":
    main()
