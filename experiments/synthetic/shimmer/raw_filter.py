"""Optional, centred temporal antialiasing on the raw field colour.

Use only nearby frames with the same visible robot code and small local
colour changes on both sides of the exposure. Never feed filtered images
back into the window. A cut or missing neighbour shortens both sides.
"""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np


class SteadyRobots:
    def __init__(self, folder, indices, colours, radius=2):
        self.folder = Path(folder)
        self.indices = set(indices)
        self.radius = radius
        self.codes = [tuple(map(int, col)) for name, col in colours.items() if name.startswith("robot_")]
        self.read = lru_cache(maxsize=2*radius+1)(self._read)

    def _read(self, i):
        raw = cv2.imread(str(self.folder / f"beauty_{i:05d}.png"), cv2.IMREAD_UNCHANGED)
        ids = cv2.imread(str(self.folder / f"id_{i:05d}.png"))
        if raw is None or ids is None or raw.shape != ids.shape or raw.dtype != np.uint8:
            raise ValueError(f"Steady robots needs matching RGB field and ID images at {i}")
        return raw, ids

    def frame(self, i):
        centre, ids = self.read(i)
        pairs = []
        for step in range(1, self.radius+1):
            if i-step not in self.indices or i+step not in self.indices:
                break
            pairs.append((self.read(i-step), self.read(i+step)))
        if not pairs:
            return centre, ids
        result = centre.copy()
        for code in self.codes:
            active = cv2.inRange(ids, code, code)
            x,y,w,h = cv2.boundingRect(active)
            if not w or not h:
                continue
            region = np.s_[y:y+h, x:x+w]
            current = centre[region].astype(np.float32)
            total = current.copy()
            mass = np.ones((h,w,1),np.float32)
            allowed = active[region] > 0
            for (before, left), (after, right) in pairs:
                allowed &= (cv2.inRange(left[region],code,code)>0) & (cv2.inRange(right[region],code,code)>0)
                a,b = before[region].astype(np.float32), after[region].astype(np.float32)
                # A ball or a moving edge can remain inside the same ID.
                # Reject large changes both at the pixel and across its local patch.
                delta = np.maximum(np.abs(a-current), np.abs(b-current)).max(axis=2)
                allowed &= (delta < 40) & (cv2.blur(delta,(5,5)) < 19)
                weight = (allowed * np.clip((40-delta)/20,0,1))[:,:,None]
                total += weight*(a+b)
                mass += 2*weight
            result[region] = np.where((mass>1),np.rint(total/mass),result[region]).astype(np.uint8)
        return result, ids
