"""Centred temporal filtering on quiet patches of the same visible robot.

Input images are never replaced in the window. No motion is extrapolated.
The first and last frames and those at a gap have no two-sided support.

follow() does the same for robots on the move. Thin rails and spokes crawl when a robot creeps across the pixel grid,
and a filter that waits for it to stand still leaves that in. Each neighbouring picture of the robot is first moved
onto the current one by its own optical flow, then averaged where the two agree. Labels and truth are not touched.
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


FLOW = None


def follow(image, labels, pairs, hard=60, soft=26, pad=6):
    """Average each robot with its neighbours in time, moved into place. pairs as in smooth(), nearest first."""
    global FLOW
    if FLOW is None:
        FLOW = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        FLOW.setFinestScale(0)
    out = image.copy()
    H, W = labels.shape
    for code in range(1, 7):
        x, y, w, h = cv2.boundingRect((labels == code).view(np.uint8))
        if w < 12 or h < 12:
            continue
        box = np.s_[max(y-pad, 0):min(y+h+pad, H), max(x-pad, 0):min(x+w+pad, W)]
        mask = labels[box] == code
        current = image[box].astype(np.float32)
        grey = cv2.cvtColor(image[box], cv2.COLOR_BGR2GRAY)
        gy, gx = np.mgrid[:mask.shape[0], :mask.shape[1]].astype(np.float32)
        total, mass = current.copy(), np.ones((*mask.shape, 1), np.float32)
        for pair in pairs:
            for other, marks in pair:
                near = other[box]
                if not (marks[box] == code).any():
                    continue
                flow = FLOW.calc(grey, cv2.cvtColor(near, cv2.COLOR_BGR2GRAY), None)
                mx, my = gx+flow[..., 0], gy+flow[..., 1]
                moved = cv2.remap(near, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
                same = cv2.remap((marks[box] == code).astype(np.uint8), mx, my, cv2.INTER_NEAREST) > 0
                delta = np.abs(moved-current).max(axis=2)
                ok = mask & same & (cv2.blur(delta, (5, 5)) < soft)
                weight = (ok*np.clip((hard-delta)/(hard*.5), 0, 1))[:, :, None]
                total += weight*moved
                mass += weight
        out[box] = np.where(mass > 1, np.rint(np.clip(total/mass, 0, 255)), out[box]).astype(np.uint8)
    return out


def centred(frames, radius=2, moving=False):
    """Process ordered (index, image, labels, payload) rows with bounded lookahead. With moving, image and labels are
    lists of pictures (field, end cameras) and every robot is followed (see follow())."""
    buf = deque([None]*radius)
    def emit():
        i, img, labels, extra = buf[radius]
        pairs = []
        for j in range(1, radius+1):
            a, b = buf[radius-j], buf[radius+j]
            if a is None or b is None or a[0] != i-j or b[0] != i+j:
                break
            pairs.append((a[1:3], b[1:3]))
        if moving:
            return i, [follow(p, lab, [((a[0][k], a[1][k]), (b[0][k], b[1][k])) for a, b in pairs]) if pairs and lab is not None else p
                       for k, (p, lab) in enumerate(zip(img, labels, strict=True))], extra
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
