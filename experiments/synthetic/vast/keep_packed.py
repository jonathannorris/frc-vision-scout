"""Keep a render's pictures as packed lossless records on a slow or shared disk (a NAS), and hand them to another machine
for finishing, without ever unpacking a whole match.

    python keep_packed.py save    --store DIR --host <alias> --job JOB --tag TAG --span 0:N --parts K --webp --view-ids
    python keep_packed.py prepare --store DIR --host none    --job JOB --tag TAG --span 0:N --parts K --webp --view-ids

Everything after --store goes to realism_pull.py. save copies the records of realism_pull.py --webp from the rented machine
into DIR/<job>_<tag>.wpr/ (batch_NNN.tar, index.json, complete); run it again after an interruption and it goes on where it
stopped. Destroy the machine only when `check` is happy as well. prepare writes just timing.json and feed.json into the
render folder: with those, feed_packed.py and finish.py --stream make the videos wherever DIR can be read.

    python keep_packed.py check   --store DIR/<job>_<tag>.wpr        (reads every file once and compares its checksum)
"""
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import realism_pull as R

BATCH = 480                                   # pictures a file; the differences between frames start afresh in each


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while block := f.read(1 << 22):
            h.update(block)
    return h.hexdigest()


def check(folder):
    index = json.loads((folder / "index.json").read_text())
    bad = [k for k, v in sorted(index.items()) if (folder / k).stat().st_size != v["bytes"] or md5(folder / k) != v["md5"]]
    print(len(index), "files,", sum(len(v["names"]) for v in index.values()), "pictures, different:", bad or "none")
    return not bad and (folder / "complete").exists()


def fetch(host, names):
    """One batch from the machine, every record's name, length and header looked at."""
    with subprocess.Popen(["ssh", "-o", "ServerAliveInterval=25", host, "cd /root/blender && python3 -I -B webp_stream.py"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        p.stdin.write(("\n".join(names) + "\n").encode())
        p.stdin.close()
        data = p.stdout.read()
    if p.returncode:
        raise OSError("the machine stopped sending")
    seen = []
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for m in tar:
            d = tar.extractfile(m).read()
            _, w, h, _, _ = struct.unpack_from(">IHH32sB", d)
            if d[41:45] != b"RIFF" or int.from_bytes(d[45:49], "little") + 8 != len(d) - 41 or not w or not h:
                raise ValueError(f"cut short: {m.name}")
            seen.append(m.name)
    if seen != names:
        raise ValueError("not the pictures asked for")
    return data


def saver(folder):
    def save(todo, hashes, hs, host, nbytes=0, chunk=BATCH, packed=None, streams=2):
        folder.mkdir(exist_ok=True)
        books = folder / "index.json"
        index = json.loads(books.read_text()) if books.exists() else {}
        names, disk = list(todo), threading.Lock()

        def one(start):
            part = names[start:start + BATCH]
            key = f"batch_{start // BATCH:03d}.tar"
            f = folder / key
            if key in index and index[key]["names"] == part and f.exists() and f.stat().st_size == index[key]["bytes"]:
                return
            for left in (2, 1, 0):
                try:
                    data = fetch(host, part)
                    break
                except (OSError, ValueError, tarfile.TarError) as e:
                    print("again", key, e, flush=True)
                    if not left:
                        raise
                    time.sleep(5)
            with disk:                          # one writer at a time
                with open(f, "wb") as g:
                    g.write(data)
                    g.flush()
                    os.fsync(g.fileno())
                index[key] = dict(names=part, bytes=len(data), md5=hashlib.md5(data).hexdigest())
                (folder / "index.partial").write_text(json.dumps(index))
                (folder / "index.partial").replace(books)
                print(time.strftime("%T"), key, len(part), round(len(data) / 1e6), "MB", flush=True)

        with ThreadPoolExecutor(streams) as pool:
            list(pool.map(one, range(0, len(names), BATCH)))
        if [n for _, v in sorted(index.items()) for n in v["names"]] != names:
            raise ValueError("the books do not hold every picture")
        (folder / "complete").write_text(f"{len(names)} pictures\n")
        print("SAVED", len(names), "pictures")
        sys.exit(0)                             # no timing.json: nothing was unpacked here
    return save


def preparer(folder):
    def prepare(todo, hashes, hs, host, nbytes=0, chunk=BATCH, packed=None, streams=1):
        index = json.loads((folder / "index.json").read_text())
        if not (folder / "complete").exists() or {n for v in index.values() for n in v["names"]} != set(todo):
            raise ValueError("the saved pictures are not this render's")
        (hs.parent / "feed.json").write_text(json.dumps({k: [[n, todo[n].name] for n in v["names"]] for k, v in index.items()}))
        packed.update({f.name: [0, 0, 0, 0] for f in todo.values()})
        return 0
    return prepare


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("save", "prepare", "check") or sys.argv[2] != "--store":
        raise SystemExit(__doc__)
    mode, store = sys.argv[1], Path(sys.argv[3])
    if mode == "check":
        sys.exit(0 if check(store) else 1)
    a = sys.argv = [sys.argv[0], *sys.argv[4:]]
    if "--webp" not in a:
        raise SystemExit("needs --webp")
    folder = store / f"{Path(a[a.index('--job') + 1]).name}_{a[a.index('--tag') + 1]}.wpr"
    if mode == "save":
        R.batches = saver(folder)
    else:
        R.batches = preparer(folder)
        transfer = R.transfer

        def small(requests, hashes, host, packed=None):       # the workers' records came with save
            if missing := [f for f in requests.values() if not f.exists()]:
                raise FileNotFoundError(f"{missing[0]}: run save into this job folder first")
            hashes.update({f.name: R.digest(f) for f in requests.values()})
        R.transfer = small if a[a.index("--host") + 1] == "none" else transfer
    R.main()


if __name__ == "__main__":
    main()
