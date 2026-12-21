"""Read the lossless WebP transfer records kept by realism_pull.py --keep-records, short seeks included."""
from pathlib import Path

import cv2

if __package__:
    from .realism_pull import decode_record
else:
    from realism_pull import decode_record


class FieldRecords:
    def __init__(self, root):
        self.root = Path(root)
        self.previous = {}
        self.last = -2

    def path(self, i):
        return self.root / f'beauty_{i:05d}.wpr'

    def image(self, i):
        if i != self.last + 1:
            start = i  # back up to the nearest record that does not build on the one before
            while start > 0:
                with self.path(start).open('rb') as f:
                    f.seek(40)
                    if f.read(1) == b'\0':
                        break
                start -= 1
            self.previous.clear()
            for j in range(start, i):
                decode_record(self.path(j).read_bytes(), self.previous, 'beauty')
        raw, _ = decode_record(self.path(i).read_bytes(), self.previous, 'beauty')
        self.last = i
        # A repaired frame lies beside its record as a PNG. The record is still
        # decoded first, because the next one may build on it.
        replacement = self.root / f'beauty_{i:05d}.png'
        return cv2.imread(str(replacement)) if replacement.exists() else raw
