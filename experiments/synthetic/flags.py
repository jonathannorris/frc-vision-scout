"""Flags of a hall as real flags: Canada and Ontario, drawn from their construction, hung flat with light folds.

An event's look lists them (detail.arena.flags): which, x and y of the middle, z of the foot, width, height, and how bright the hall makes
white cloth (light). They hang on the wall behind the scoring table and face the field, so the left edge is at the larger x.
No downloaded picture: the maple leaf is the national flag's own outline, the rest is drawn here.
"""
import re
from pathlib import Path

import cv2
import numpy as np

RED, WHITE, BLUE, GOLD, GREEN = (194, 22, 34), (246, 245, 243), (12, 35, 100), (240, 190, 50), (0, 110, 60)
LEAF = ("m4890 4430-45-863a95 95 0 0 1 111-98l859 151-116-320a65 65 0 0 1 20-73l941-762-212-99a65 65 0 0 1-34-79l186-572-542 115a65 65 0 0 1-73-38"
        "l-105-247-423 454a65 65 0 0 1-111-57l204-1052-327 189a65 65 0 0 1-91-27l-332-652-332 652a65 65 0 0 1-91 27l-327-189 204 1052"
        "a65 65 0 0 1-111 57l-423-454-105 247a65 65 0 0 1-73 38l-542-115 186 572a65 65 0 0 1-34 79l-212 99 941 762a65 65 0 0 1 20 73"
        "l-116 320 859-151a95 95 0 0 1 111 98l-45 863z")


def leaf():
    """The outline on the flag's 9600 x 4800 grid. The small arcs only round the corners between straight runs."""
    p, out = np.zeros(2), []
    for op, body in re.findall(r"([mlahvz])([^mlahvz]*)", LEAF):
        n = [float(v) for v in re.findall(r"-?\d+", body)]
        if op == "a":
            chord = np.array(n[5:7])
            for t in np.linspace(0, 1, 7)[1:]:
                bow = np.array([chord[1], -chord[0]]) * (.35 if n[4] else -.35) * 4 * t * (1 - t) * .5
                out.append(p + chord * t + bow)
            p = p + chord
        else:
            for x, y in zip(n[::2], n[1::2]):
                p = p + (x, y)
                out.append(p.copy())
    return np.array(out)


def fill(img, pts, color):
    cv2.fillPoly(img, [np.int32(np.rint(np.asarray(pts) * 16))], color, cv2.LINE_AA, 4)


def canada(w=1200):
    h, s = w // 2, w / 9600
    img = np.full((h, w, 3), RED, np.uint8)
    img[:, w // 4:w - w // 4] = WHITE
    fill(img, leaf() * s, RED)
    return img


def union(h):
    """The Union Flag, twice as long as it is high, with the red saltire set off as it should be."""
    w = 2 * h
    img, u = np.full((h, w, 3), BLUE, np.uint8), h / 30
    c, corner = np.array([w, h]) / 2, np.array([[0, 0], [w, 0], [w, h], [0, h]], float)

    def arm(a, off, color):                 # from corner a to the middle, moved sideways, clockwise first
        d = (c - a) / np.linalg.norm(c - a)
        n = np.array([-d[1], d[0]])
        b = a - d * h * .2
        fill(img, [b + n * off[0] * u, c + n * off[0] * u, c + n * off[1] * u, b + n * off[1] * u], color)
    for a in corner:
        arm(a, (-3, 3), WHITE)
    for a in corner:                               # red two units wide, on one side of the middle line, turning like a windmill
        arm(a, (0, 2), RED)
    for half, color in ((5, WHITE), (3, RED)):
        cv2.rectangle(img, (0, round(h / 2 - half * u)), (w, round(h / 2 + half * u) - 1), color, -1)
        cv2.rectangle(img, (round(w / 2 - half * u), 0), (round(w / 2 + half * u) - 1, h), color, -1)
    return img


def ontario(w=1200):
    """The red ensign with the province's shield: Saint George's cross over three gold maple leaves on green."""
    h = w // 2
    img = np.full((h, w, 3), RED, np.uint8)
    img[:h // 2, :w // 2] = union(h // 2)
    cx, top, sw, sh = .755 * w, .27 * h, .155 * w, .47 * h
    t = np.linspace(0, 1, 30)
    side = np.stack([sw / 2 * (1 - np.clip((t - .45) / .55, 0, 1) ** 2.1), top + sh * t], 1)
    shield = np.r_[np.c_[cx + side[:, 0], side[:, 1]], np.c_[cx - side[::-1, 0], side[::-1, 1]]]
    grown = (shield - (cx, top + sh / 2)) * 1.045 + (cx, top + sh / 2)
    fill(img, grown, WHITE)
    fill(img, shield, GREEN)
    chief = top + .30 * sh
    cv2.rectangle(img, (round(cx - sw / 2), round(top)), (round(cx + sw / 2), round(chief)), WHITE, -1)
    b = .036 * sh
    cv2.rectangle(img, (round(cx - sw / 2), round((top + chief) / 2 - b)), (round(cx + sw / 2), round((top + chief) / 2 + b)), RED, -1)
    cv2.rectangle(img, (round(cx - b), round(top)), (round(cx + b), round(chief)), RED, -1)
    shape = leaf() - (4800, 2415)
    for x, y, k in ((-.235, .46, .40), (.235, .46, .40), (0, .74, .44)):
        fill(img, shape * (k * sw / 4000) + (cx + x * sw, top + y * sh), GOLD)
    return img


def texture(which):
    img = {"canada": canada, "ontario": ontario}[which]().astype(np.float32)
    h, w = img.shape[:2]
    x, y = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    fold = np.sin(x * 23 + 1.4 * np.sin(y * 3) + 2) * .5 + np.sin(x * 11 - 1.7 * y) * .5      # cloth hanging from its top edge
    img *= (1 - .055 + .055 * fold * (.35 + .65 * y))[:, :, None]
    return np.clip(img, 0, 255).astype(np.uint8)


def put(job, rows, dst):
    """Add the flags to the job, their pictures to its tags/ folder. The first two corners are the top."""
    for i, r in enumerate(rows):
        name = f"flag_{r['which']}.png"
        cv2.imwrite(str(Path(dst) / "tags" / name), texture(r["which"])[:, :, ::-1])
        x, y, z, w, h = (r[k] for k in ("x", "y", "z", "w", "h"))
        job["static"].append(dict(kind="quad", name=f"flag_{i}_{r['which']}", image=name, role="venue", light=r["light"], camera_only=True, views_only=True,
                                  corners=[[x + w / 2, y, z + h], [x - w / 2, y, z + h], [x - w / 2, y, z], [x + w / 2, y, z]]))
