"""Kept transfer records: sequential reads, seeks, repairs and the guard's use of them.
Run: .venv/bin/python -I experiments/synthetic/vast/test_records.py"""
import hashlib
import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2 as cv
import numpy as np
from vast.field_records import FieldRecords
from vast.fuel_guard import measure, scan
from vast.realism_pull import save_received

cv.setNumThreads(1)
with tempfile.TemporaryDirectory() as f:
    folder = Path(f)
    rng = np.random.default_rng(16)
    imgs = [rng.integers(0, 256, (48, 96, 3), 'uint8') for _ in range(15)]
    hashes, pack, prev = {}, {}, {}
    for i, img in enumerate(imgs):
        delta = int(i % 7 != 0)
        src = (img - imgs[i-1]) if delta else img
        digest = hashlib.sha256(img[:, :, ::-1].tobytes()).digest()
        data = (struct.pack('>IHH32sB', 4096, 96, 48, digest, delta) +
                cv.imencode('.webp', src, [cv.IMWRITE_WEBP_QUALITY, 101])[1].tobytes())
        save_received(folder/f'beauty_{i:05d}.wpr', data, hashes, pack, prev, 'beauty')
    records = FieldRecords(folder)
    for i in [*range(15), 5, 9, 10, 4, 2, 12, 13, 14]:
        assert np.array_equal(records.image(i), imgs[i])
    assert cv.imwrite(str(folder/'beauty_00010.png'), imgs[3])
    for i in range(9, 15):
        assert np.array_equal(records.image(i), imgs[3 if i == 10 else i])
    (folder/'beauty_00010.png').unlink()
    ids = np.full_like(imgs[0], 255)
    for i in range(15):
        assert cv.imwrite(str(folder/f'id_{i:05d}.png'), ids)
    retry = folder/'retry'
    retry.mkdir()
    assert cv.imwrite(str(retry/'beauty_00010.png'), imgs[3])
    os.link(folder/'id_00010.png', retry/'id_00010.png')
    timing = dict(packed_beauty=True, frames=[dict(index=i) for i in range(15)])
    got = list(scan(folder, timing, {10: retry}, folder))
    assert got == [dict(index=i, **measure(imgs[3 if i == 10 else i], ids)) for i in range(15)]
    bad = bytearray((folder/'beauty_00000.wpr').read_bytes())
    bad[8] ^= 1
    (folder/'beauty_00000.wpr').write_bytes(bad)
    try:
        FieldRecords(folder).image(0)
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted a damaged record')
print('Record reads, seeks, repairs, guard scan and damage check passed')
