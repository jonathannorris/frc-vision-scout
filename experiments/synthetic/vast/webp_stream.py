"""Remote half of realism_pull.py --webp. Stream only the requested RGB images.

Run in /root/blender with a Python that already has Pillow and lossless WebP.
The tar entries are in-memory transfer records, never files to extract.
"""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import io
from itertools import islice
from pathlib import Path
import re
import struct
import sys
import tarfile

from PIL import Image, ImageChops


def requests(lines):
    """On each connection start afresh, then difference adjacent frames of each pass."""
    last = {}
    root = Path('jobs').resolve()
    for line in lines:
        path = Path(line.rstrip('\n'))
        match = re.fullmatch(r'jobs/\w+/render_\w+/(beauty|id|id_view_(?:red|blue)|view_(?:red|blue)(?:_id)?)(?:_b|/frame_)(\d{4,6})\.png', str(path))
        if not match or not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError(path)
        kind, frame = match[1], int(match[2])
        prior, prev = last.get(kind, (None,None))
        last[kind] = path, frame
        yield path, prior if prev == frame-1 else None


def pack(pair):
    path, prior = pair
    data = io.BytesIO()
    with Image.open(path, formats=['PNG']) as im:
        if im.mode != 'RGB' or im.width * im.height > 12_000_000:
            raise ValueError(f'Use the ordinary PNG pull for {path}')
        # A digest of pixel values, independent of file headers and filters.
        digest = hashlib.sha256(im.tobytes()).digest()
        data.write(struct.pack('>IHH32sB', path.stat().st_size, im.width, im.height, digest, int(prior is not None)))
        if prior is not None:
            with Image.open(prior, formats=['PNG']) as before:
                im = ImageChops.subtract_modulo(im, before)
        im.save(data, 'WEBP', lossless=True, method=1, quality=60, exact=True)
    entry = tarfile.TarInfo(str(path))
    entry.size = data.tell()
    data.seek(0)
    return entry, data


if __name__ == '__main__':
    with ProcessPoolExecutor(16) as pool, tarfile.open(fileobj=sys.stdout.buffer, mode='w|') as archive:
        # Bound the number of compressed frames queued behind a slow link.
        frames = requests(sys.stdin)
        while group := list(islice(frames, 64)):
            for member, stream in pool.map(pack, group):
                archive.addfile(member, stream)
