"""A small bumper reader (FRC_IDENTITY_SMALL=<weights file>; experiment 106, 25 Dec 2026). The batch runner and
the single-match command use it wherever work/models/small_bumper_reader.pt lies, unless FRC_IDENTITY_SMALL=off (identity.apply_pipeline_defaults).

In place of the big text model (identity.Reader, four overlapping slices a crop, a decoder that spells every team number) one small network looks
once at the whole bumper strip of a crop (48 x 192 pixels) and gives the digits along its width. The score of a team number is the exact probability
of its digits in that order, with anything between them (CTC), so a team it has never seen is compared like any other, and a number split around a gap
or a corner needs no rules of its own.

It was trained on strips of finished matches with the names the pipeline gave the robots, and on the same strips with a random number painted on: the
second half is what makes it read digits. Without it, it knew the training robots by their looks and guessed on others.

What follows is as with the big reader (margins, doubts, the tie of the end views, weak reads), but for one thing: no medians are taken off the scores.
They are probabilities of a closed set already. The median of a one-digit number is far below that of a long one, so taking it off made a clear "8" out of a
small logo (2026cancmp_qm114: 701 confirmed as 8 for 11 s). `cut` in the weights file is
the margin that counts as a read; scores are scaled so that it lands on 10, the margin the rest of the pipeline knows. The network needs torch only."""
from __future__ import annotations

import time

import numpy as np

H, W, BLANK, DIGITS = 48, 192, 10, 5
WINDOW = "strip"         # the window's name in the score files; identity_short.medians knows it
BATCH = 256
FLOOR = -9.0             # look-and-read only: a winner less likely than e^-9 (before the scaling by 10 / cut) is no read


def _net(w: int, d: int, layers: int):
    import torch
    from torch import nn

    class Res(nn.Module):
        def __init__(self, a, b, st=(1, 1)):
            super().__init__()
            self.c1, self.b1 = nn.Conv2d(a, b, 3, st, 1, bias=False), nn.BatchNorm2d(b)
            self.c2, self.b2 = nn.Conv2d(b, b, 3, 1, 1, bias=False), nn.BatchNorm2d(b)
            self.k = nn.Sequential(nn.Conv2d(a, b, 1, st, bias=False), nn.BatchNorm2d(b)) if a != b or st != (1, 1) else nn.Identity()

        def forward(self, x):
            return torch.relu(self.k(x) + self.b2(self.c2(torch.relu(self.b1(self.c1(x))))))

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.f = nn.Sequential(nn.Conv2d(3, w, 3, 1, 1, bias=False), nn.BatchNorm2d(w), nn.ReLU(), Res(w, w, (2, 2)), Res(w, w),
                                   Res(w, 2 * w, (2, 2)), Res(2 * w, 2 * w), Res(2 * w, 4 * w, (2, 1)), Res(4 * w, 4 * w), Res(4 * w, d, (2, 1)), Res(d, d))
            self.p = nn.Parameter(torch.zeros(1, W // 4, d))
            self.t = nn.TransformerEncoder(nn.TransformerEncoderLayer(d, 8, 2 * d, .1, batch_first=True, norm_first=True), layers,
                                           enable_nested_tensor=False)
            self.o = nn.Linear(d, 11)

        def forward(self, x):
            return self.o(self.t(self.f(x).mean(2).transpose(1, 2) + self.p)).float().log_softmax(-1)

    return Net()


def _look(w: int, d: int, layers: int):
    """The look-and-read network (weights files of kind "look"): DIGITS slots choose where to look with the whole strip in view, but what they say comes
    only from the features at that place, which see 45 of the strip's 192 px. Out: (n, DIGITS, 11), log probability of 0..9 and of the end for each slot."""
    import torch
    from torch import nn

    class Res(nn.Module):
        def __init__(self, a, b, st=(1, 1), k=(3, 3)):
            super().__init__()
            p = (k[0] // 2, k[1] // 2)
            self.c1, self.b1 = nn.Conv2d(a, b, k, st, p, bias=False), nn.BatchNorm2d(b)
            self.c2, self.b2 = nn.Conv2d(b, b, k, 1, p, bias=False), nn.BatchNorm2d(b)
            self.k = nn.Sequential(nn.AvgPool2d(st) if st != (1, 1) else nn.Identity(), nn.Conv2d(a, b, 1, bias=False), nn.BatchNorm2d(b)) \
                if a != b or st != (1, 1) else nn.Identity()

        def forward(self, x):
            return torch.relu(self.k(x) + self.b2(self.c2(torch.relu(self.b1(self.c1(x))))))

    class Look(nn.Module):
        def __init__(self):
            super().__init__()
            v = (3, 1)
            self.f = nn.Sequential(nn.Conv2d(3, w, 3, 1, 1, bias=False), nn.BatchNorm2d(w), nn.ReLU(), Res(w, w, (2, 2)), Res(w, w), Res(w, 2 * w, (2, 2)),
                                   Res(2 * w, 2 * w), Res(2 * w, 4 * w, (2, 1), v), Res(4 * w, 4 * w, (1, 1), v), Res(4 * w, d, (1, 1), v))
            self.p, self.col = nn.Parameter(torch.zeros(1, H // 8 * W // 4, d)), nn.Parameter(torch.zeros(1, W // 4, d))
            self.t = nn.TransformerEncoder(nn.TransformerEncoderLayer(d, 6, 2 * d, .1, batch_first=True, norm_first=True), layers, enable_nested_tensor=False)
            self.q, self.endk = nn.Parameter(torch.zeros(1, DIGITS, d)), nn.Parameter(torch.zeros(1, 1, d))
            self.dec = nn.TransformerDecoderLayer(d, 6, 2 * d, .1, batch_first=True, norm_first=True)
            self.key, self.qk, self.n, self.o, self.scale = nn.Linear(d, d), nn.Linear(d, d), nn.LayerNorm(d), nn.Linear(d, 10), d ** -.5

        def forward(self, x):
            f = self.f(x)
            loc, c = f.flatten(2).transpose(1, 2), self.t(f.mean(2).transpose(1, 2) + self.col)
            q = self.qk(self.dec(self.q.expand(len(x), -1, -1), c))
            k = self.key(loc + self.p + c.repeat(1, H // 8, 1))
            a = (torch.cat([q @ k.transpose(1, 2), q @ self.endk.expand(len(x), -1, -1).transpose(1, 2)], 2) * self.scale).float().log_softmax(-1)
            digit = self.o(self.n(loc)).float().log_softmax(-1)
            return torch.cat([torch.logsumexp(a[:, :, :-1, None] + digit[:, None], 2), a[:, :, -1:]], 2)

    return Look()


def _fold(net) -> None:
    """Every batch norm into the convolution before it: the same sums in one step. MIOpen cannot build its batch norm kernels on SteamOS."""
    from torch import nn
    from torch.nn.utils.fusion import fuse_conv_bn_eval as fuse

    f, one = net.f, nn.Identity()
    f[0], f[1] = fuse(f[0], f[1]), one
    for b in f[3:]:
        b.c1, b.b1 = fuse(b.c1, b.b1), one
        b.c2, b.b2 = fuse(b.c2, b.b2), one
        if isinstance(b.k, nn.Sequential):
            b.k = fuse(b.k[0], b.k[1]) if len(b.k) == 2 else nn.Sequential(b.k[0], fuse(b.k[1], b.k[2]))


def lattice(teams: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """Team numbers -> their digits with blanks around each (n, 2 * DIGITS + 1), and how much of the row is used."""
    a, n = np.full((len(teams), 2 * DIGITS + 1), BLANK), np.zeros(len(teams), int)
    for i, t in enumerate(teams):
        s = str(int(t))
        a[i, 1:2 * len(s):2], n[i] = [int(c) for c in s], 2 * len(s) + 1
    return a, n


def number_scores(lp: np.ndarray, teams: list[int]) -> np.ndarray:
    """log probability of each number: lp (strips, places, 11) -> (strips, numbers). The forward sum of CTC; for the look-and-read network, whose
    places are the digits in order, the sum over the digits and the end."""
    if lp.shape[1] == DIGITS:
        out = np.zeros((len(lp), len(teams)))
        for i, t in enumerate(teams):
            s = [int(c) for c in str(int(t))]
            out[:, i] = lp[:, range(len(s)), s].sum(1) + (lp[:, len(s), BLANK] if len(s) < DIGITS else 0)
        return out
    lat, n = lattice(teams)
    e = lp.astype(np.float64)[:, :, lat]                                  # strips, places, numbers, states
    skip = np.zeros(lat.shape, bool)                                      # from a digit straight to the next, if they differ
    skip[:, 3::2] = lat[:, 3::2] != lat[:, 1:-2:2]
    a = np.full((len(lp), *lat.shape), -np.inf)
    a[..., :2] = e[:, 0, :, :2]
    for t in range(1, lp.shape[1]):
        b = a.copy()
        b[..., 1:] = np.logaddexp(b[..., 1:], a[..., :-1])
        b[..., 2:] = np.logaddexp(b[..., 2:], np.where(skip[:, 2:], a[..., :-2], -np.inf))
        a = b + e[:, t]
    r = np.arange(len(teams))
    return np.logaddexp(a[:, r, n - 1], a[:, r, n - 2])


def strip(c: np.ndarray, r) -> np.ndarray | None:
    """The bumper strip of one crop (the band of identity.window_images, whole width) in the network's size, BGR. None: too small."""
    import cv2

    bx0, by0, bx1, by1 = int(r.x0 - r.cx0), int(r.y0 - r.cy0), int(r.x1 - r.cx0), int(r.y1 - r.cy0)
    h, w = by1 - by0, bx1 - bx0
    b = c[max(0, by0 + int(.45 * h)):min(c.shape[0], by1 + int(.08 * h)), max(0, bx0 - int(.05 * w)):bx1 + int(.05 * w)]
    if b.shape[0] < 4 or b.shape[1] < 8:
        return None
    return cv2.resize(b, (W, H), interpolation=cv2.INTER_AREA if b.shape[0] > H else cv2.INTER_CUBIC)


class SmallReader:
    """Stands where identity.Reader does: get_reader() gives it out, score_windows() hands it the crops."""

    fast, merged, adapter, splits = False, False, "", "own"
    want_free, free = False, None      # off-season matches (offseason.py): also the number each strip says by itself

    def __init__(self, path: str, device: str = "auto"):
        import torch

        t = time.time()
        self.torch, self.path = torch, path
        self.device = ("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu") if device == "auto" else device
        self.dtype = torch.float32
        q = torch.load(path, map_location="cpu", weights_only=True)
        self.model_name, self.cut = f"small reader, step {q['step']}", float(q["cut"])
        self.net = (_look if q.get("kind") == "look" else _net)(*q["arch"]).eval()
        self.net.load_state_dict(q["net"])
        # on the scale of the scores this reader hands out; None: no floor (CTC files, whose log probabilities are on another scale)
        self.floor = float(q.get("floor", FLOOR)) * 10 / self.cut if q.get("kind") == "look" else None
        _fold(self.net)
        self.net.to(self.device)
        self.adapter_info = {"file": str(path), "step": int(q["step"]), "cut": self.cut}
        self.candidates, self.load_s = [], round(time.time() - t, 1)

    def set_candidates(self, teams: list[int], splits: str = "own") -> None:
        self.candidates = [int(t) for t in teams]

    def digits(self, x: np.ndarray) -> np.ndarray:
        """Strips (n, H, W, 3) BGR -> log probabilities (n, places, 11)."""
        torch = self.torch
        with torch.inference_mode():
            v = torch.from_numpy(x).to(self.device).permute(0, 3, 1, 2).float()
            return self.net((v / 255 - .5) / .25).cpu().numpy()

    def score_strips(self, d, crops: list) -> tuple[np.ndarray, list, dict]:
        """As identity.score_windows: (scores (n, 6), [(crop row, window)], timing)."""
        t0, X, items = time.time(), [], []
        for j, r in enumerate(d.itertuples()):
            s = strip(crops[j], r)
            if s is not None:
                X.append(s)
                items.append((j, WINDOW))
        t1 = time.time()
        lp = [self.digits(np.stack(X[i:i + BATCH])) for i in range(0, len(X), BATCH)]
        t2 = time.time()
        S = number_scores(np.concatenate(lp), self.candidates) * (10 / self.cut) if lp else np.zeros((0, len(self.candidates)))
        self.free = None
        if self.want_free and lp:
            from .offseason import free_numbers, free_scores

            n = free_numbers(np.concatenate(lp), DIGITS, BLANK)
            self.free = (np.array([j for j, _ in items], int), n, free_scores(np.concatenate(lp), n, number_scores) * (10 / self.cut))
        return S, items, {"score_wall_s": round(time.time() - t0, 1), "model_calls_s": round(t2 - t1, 1), "preprocess_cpu_s": round(t1 - t0, 1)}


_READER: SmallReader | None = None


def get(path: str, device: str = "auto") -> SmallReader:
    """One model per process."""
    global _READER
    if _READER is None or _READER.path != path:
        _READER = SmallReader(path, device)
    return _READER
