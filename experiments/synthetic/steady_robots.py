"""Centred temporal filtering on quiet patches of the same visible robot.

Input images are never replaced in the window. No motion is extrapolated.
The first and last frames and those at a gap have no two-sided support.
"""
from collections import deque

import cv2
import numpy as np


def smooth(image, labels, pairs):
    out = image.copy()
    for code in range(1, 7):
        mask = labels == code
        x, y, w, h = cv2.boundingRect(mask.view(np.uint8))
        if not w or not h:
            continue
        box = np.s_[y:y+h, x:x+w]
        current = image[box].astype(np.float32)
        total = current.copy()
        mass = np.ones((h, w, 1), np.float32)
        ok = mask[box].copy()
        for (before, left), (after, right) in pairs:
            ok &= (left[box] == code) & (right[box] == code)
            a = before[box].astype(np.float32)
            b = after[box].astype(np.float32)
            # Ball movement, reflections and internal joints may keep the
            # same label. Require agreement both locally and per pixel.
            delta = np.maximum(np.abs(a-current), np.abs(b-current)).max(axis=2)
            ok &= (delta < 40) & (cv2.blur(delta, (5, 5)) < 19)
            weight = (ok * np.clip((40-delta)/20, 0, 1))[:, :, None]
            total += weight*(a+b)
            mass += 2*weight
        out[box] = np.where(mass>1, np.rint(total/mass), out[box]).astype(np.uint8)
    return out


def centred(frames, radius=2):
    """Process ordered (index, image, labels, payload) rows with bounded lookahead."""
    buf = deque([None]*radius)
    def emit():
        i, img, labels, extra = buf[radius]
        pairs = []
        for j in range(1, radius+1):
            a, b = buf[radius-j], buf[radius+j]
            if a is None or b is None or a[0] != i-j or b[0] != i+j:
                break
            pairs.append((a[1:3], b[1:3]))
        return i, smooth(img, labels, pairs) if pairs else img, extra
    for frame in frames:
        buf.append(frame)
        if len(buf) == 2*radius+1:
            yield emit()
            buf.popleft()
    for _ in range(radius):
        buf.append(None)
        if len(buf) == 2*radius+1 and buf[radius] is not None:
            yield emit()
            buf.popleft()


def quiet_labels(labels, poses, i):
    """Do not accumulate moving bodies, even on their low-contrast interiors."""
    clear = []
    for code, pose in poses[i].items():
        for j in (i-1, i+1):
            if j not in poses or code not in poses[j]:
                clear.append(code)
                break
            x, y, yaw = poses[j][code]
            if (pose[0]-x)**2 + (pose[1]-y)**2 > .5**2 or abs(pose[2]-yaw) > .006:
                clear.append(code)
                break
    for code in clear:
        labels[labels == code] = 0
    return labels
