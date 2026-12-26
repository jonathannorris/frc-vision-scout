"""flicker.py VIDEO... : does a drawn video flash? Finds patches far apart in the picture that jump in brightness at exactly the same moments, which moving
robots do not and a drawing fault does. A camera change, the hub's lights and the end cameras' change are reported too: look at the pictures it names."""
import os
import sys

import cv2
import numpy as np
import scipy.sparse as sp

for path in sys.argv[1:]:
    video, S = cv2.VideoCapture(path), []
    while True:
        ok, f = video.read()
        if not ok:
            break
        S.append(cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA))
    S = np.array(S)
    n = len(S)
    if n < 50:
        print(os.path.basename(path), "unreadable:", n, "pictures")
        continue
    whole = np.flatnonzero(np.abs(np.diff(S.mean((1, 2)))) > 6)
    J = (np.abs(np.diff(S.astype(np.int16), axis=0)) > 9).reshape(n - 1, -1)
    c = J.sum(0)
    k = np.flatnonzero((c >= 2) & (c < n * .35))
    k = k[np.random.default_rng(0).permutation(len(k))[:2500]]       # a sample keeps the table small
    A = sp.csr_matrix(J[:, k].astype(np.float32))
    both = (A.T @ A).toarray()
    same = both / (c[k][:, None] + c[k][None] - both)
    y, x = k // 240, k % 240
    far = (np.abs(x[:, None] - x[None]) + np.abs(y[:, None] - y[None])) > 30
    m = ((same > .6) & far).sum(1)
    print(os.path.basename(path), n, "pictures; whole-picture jumps", len(whole), whole[:8].tolist(), "; patches in step", int((m >= 6).sum()), end="")
    if (m >= 6).any():
        b = int(m.argmax())
        g, t = np.flatnonzero(same[b] > .6), np.flatnonzero(J[:, k[b]])
        print("; jumps", len(t), "first at", t[:12].tolist(), "where", [(int(x[i]) * 8, int(y[i]) * 8) for i in g[::max(1, len(g) // 8)]], end="")
    print(flush=True)
