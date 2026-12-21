"""zoom86.py <image> <x0> <y0> <w> <h> <zoom> <out>: cut a region, enlarge it (cubic) and draw a labelled pixel grid,
for hand-picking landmarks on a reference picture (experiment 86, Durham camera)."""
import sys, cv2, numpy as np
img = cv2.imread(sys.argv[1]); x0, y0, w, h, z = map(int, sys.argv[2:7])
c = img[y0:y0 + h, x0:x0 + w]
big = cv2.resize(c, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC)
pad = 28
out = np.full((big.shape[0] + pad, big.shape[1] + pad, 3), 255, np.uint8); out[pad:, pad:] = big
step = 2 if z >= 10 else 5
for x in range(x0, x0 + w + 1):
    if x % step == 0:
        X = pad + (x - x0) * z
        cv2.line(out, (X, pad), (X, out.shape[0]), (0, 255, 255) if x % 10 else (0, 128, 255), 1)
        if x % (step * 2 if z < 16 else step) == 0: cv2.putText(out, str(x), (X - 12, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 1)
for y in range(y0, y0 + h + 1):
    if y % step == 0:
        Y = pad + (y - y0) * z
        cv2.line(out, (pad, Y), (out.shape[1], Y), (0, 255, 255) if y % 10 else (0, 128, 255), 1)
        cv2.putText(out, str(y), (0, Y + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 1)
cv2.imwrite(sys.argv[7], out)
