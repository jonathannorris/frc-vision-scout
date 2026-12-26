"""Deterministic projector and tread artwork in texture pixels."""
import cv2
import numpy as np


def screen(path):
    """A coarse live feed for the projector. The illustration uses no camera images."""
    rng = np.random.default_rng(464)
    a = np.full((240, 440, 3), (39, 29, 35), np.uint8)

    def audience(y, size, bright):
        for x in range(0, 450, size):
            x += int(rng.integers(-2, 3))
            z = y + int(rng.integers(-size // 2, size // 2))
            c = rng.choice([(58, 42, 37), (160, 43, 64), (52, 28, 42), (44, 71, 165), (170, 142, 84)])
            cv2.ellipse(a, (x, z + size), (size // 2, size), 0, 0, 360, tuple((c * bright).tolist()), -1)
            cv2.circle(a, (x, z - size // 3), size // 4, (58, 41, 49), -1)

    for y in (15, 26, 33):
        audience(y, 10, 1.)
    cv2.rectangle(a, (0, 48), (439, 198), (218, 219, 214), -1)
    for y in (47, 151, 181):
        cv2.line(a, (0, y), (440, y), (99, 85, 127), 3)
        for x in range(5, 440, 34):
            cv2.line(a, (x, y), (x, y + 21), (115, 105, 105), 2)
    for x, c in ((96, (205, 42, 55)), (300, (53, 66, 205))):
        for q in (x, x + 32):
            cv2.rectangle(a, (q, 33), (q + 12, 116), (132, 126, 136), 3)
        cv2.rectangle(a, (x - 5, 33), (x + 45, 51), (62, 103, 65), -1)
        cv2.line(a, (x + 25, 103), (x - 27, 154), c, 2)
        for k in range(3):
            u, v = x + int(rng.integers(-65, 84)), 95 + k * 23
            cv2.rectangle(a, (u, v - 22), (u + 32, v), (69, 55, 66), -1)
            cv2.rectangle(a, (u - 4, v - 8), (u + 36, v), c, -1)
            cv2.line(a, (u + 3, v - 17), (u + 29, v - 29), (253, 249, 237), 3)
    audience(175, 34, .56)
    audience(206, 24, .48)
    for x, c in ((0, (196, 52, 53)), (220, (73, 84, 171))):
        cv2.rectangle(a, (x, 221), (x + 219, 239), c, -1)
    for j in range(145):
        u, v = rng.integers(440), rng.integers(62, 154)
        c = [(247, 250, 251), (239, 105, 40), (255, 255, 255), (77, 62, 58)][j % 4]
        cv2.circle(a, (u, v), 3 if j % 4 == 1 else 1, c, 1)
    for x in range(20, 420, 32):
        cv2.line(a, (x, 145), (x + 30, 145), (175, 178, 178), 2)
    cv2.imwrite(str(path), cv2.GaussianBlur(a[42:], (5, 5), 1.05)[:, :, ::-1])


def tread(folder):
    """Alternating stamped diamonds. The shading is on the metal behind the cover."""
    h, w = 768, 1536
    y, x = np.mgrid[:h, :w].astype('f')
    u, v = (x + y) / 43, (x - y) / 43
    flip = (np.floor(u) + np.floor(v)) % 2
    u, v = u % 1 - .5, v % 1 - .5
    s, t = np.where(flip, u, v), np.where(flip, v, u)
    bevel = np.maximum(0, 1 - np.abs(s) * 1.9 - np.abs(t) * 4.8)
    a = 108 + 335 * bevel**.6 - 74 * np.maximum(0, 1 - np.abs(s) * 2.4 - np.abs(t - .19) * 7)
    rng = np.random.default_rng(131)
    a += rng.normal(0, 5, a.shape)
    a += cv2.resize(rng.normal(0, 6, (36, 7)), (w, h), interpolation=cv2.INTER_CUBIC)
    # Perforations between raised lugs open onto the drivers' feet.
    cover = np.clip(7 * (np.abs(s) * 2.5 + np.abs(t - .29) * 5 - .94), 0, 1)
    metal = np.clip(a, 0, 255)
    # One metre wide, on a steeper slope than the panels at the ends.
    gate = np.clip(116 + .93 * (metal[:319, :876] - 116), 0, 255)
    cv2.imwrite(str(folder / "gate.png"), gate.astype("uint8"))
    for end, contrast in (("red", .98), ("blue", .53)):
        etched = 116 + (metal - 116) * contrast
        out = np.dstack((etched, etched, etched, cover * 255))
        cv2.imwrite(str(folder / f"tread_{end}.png"), np.clip(out, 0, 255).astype("uint8"))

