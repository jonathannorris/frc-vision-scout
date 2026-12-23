"""train_real95.py: heading networks on a rented card (experiment 95, part 3). Self-contained: pictures, labels and this file.
train_real95.py train <out prefix> <hold,.. or -> <kind:width:seconds[:seed]>...     train_real95.py pred <field.pt> <view.pt> <out dir>"""
import sys, time, math; from pathlib import Path; from concurrent.futures import ThreadPoolExecutor; import numpy as np, cv2, torch, torch.nn as nn, torch.nn.functional as F
dev = "cuda"; NB = 120; BS = 1024; torch.backends.cudnn.benchmark = True; WID = dict(base=(24, 40, 72, 112), wide=(40, 72, 128, 192), big=(64, 112, 192, 288)); cv2.setNumThreads(1)
class Net(nn.Module):
    def __init__(s, c):
        super().__init__(); L, i = [], 3
        for k, o in enumerate(c):
            L += [nn.Conv2d(i, o, 5 if k == 0 else 3, 2 if k == 0 else 1, 2 if k == 0 else 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True)]
            if k: L += [nn.Conv2d(o, o, 3, 1, 1, groups=o, bias=False), nn.Conv2d(o, o, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True)]
            if 0 < k < 3: L += [nn.MaxPool2d(2)]
            i = o
        s.f = nn.Sequential(*L, nn.MaxPool2d(2)); s.sq = nn.Conv2d(i, 32, 1); s.h = nn.Sequential(nn.Dropout(.3), nn.Linear(32 * 24 + 2, 160), nn.ReLU(True), nn.Dropout(.3), nn.Linear(160, NB))
    def forward(s, x, e): return s.h(torch.cat([F.relu(s.sq(s.f(x))).flatten(1), e], 1))
def dec(z):
    b, o = z["jpg"], z["off"]
    with ThreadPoolExecutor(8) as ex: return np.stack(list(ex.map(lambda i: cv2.imdecode(b[o[i]:o[i + 1]], 1), range(len(o) - 1), chunksize=64)))
def load(k, hold):
    X, L, sim, tm = [], [], [], []
    for p in sorted(Path(__import__("os").environ.get("PACK", "pack3")).glob(f"*_{k}.npz")):
        n = p.name[:-len(k) - 5]
        if any(n.startswith(h) for h in hold): continue
        z = np.load(p); X.append(torch.from_numpy(dec(z)).to(dev)); L.append(np.stack([z[c] for c in ("rel", "dep", "lppm", "wa", "wq", "sw")], 1)); sim.append(np.full(len(z["rel"]), "sim" in n)); tm.append(z["team"].astype(str))
    X, L, sim, tm = torch.cat(X), np.concatenate(L), np.concatenate(sim), np.concatenate(tm); u, inv, cnt = np.unique(tm, return_inverse=True, return_counts=True); s = np.bincount(inv, L[:, 5]); w = L[:, 5] / s[inv] * np.sqrt(np.minimum(cnt[inv], 3000)); w[sim] *= 1 / w[sim].sum(); w[~sim] *= 2 / w[~sim].sum()
    print(k, tuple(X.shape), "sim", int(sim.sum()), "real", int((~sim).sum()), "teams", len(set(tm[~sim])), flush=True); return X, torch.from_numpy(L.astype(np.float32)).to(dev), torch.from_numpy(np.cumsum(w / w.sum())).to(dev)
gy, gx = torch.meshgrid(torch.arange(72, device=dev).float(), torch.arange(104, device=dev).float(), indexing="ij")
def gk(s): x = torch.arange(-3, 4).float(); g = torch.exp(-.5 * (x / s) ** 2); g /= g.sum(); return (g[:, None] * g[None]).to(dev)
_m = torch.zeros(7, 7, device=dev); _m[3] = 1 / 7; BL = torch.stack([gk(.6), gk(1.), gk(1.6), _m])
def aug(x, rel):
    B = len(x); r = lambda *s: torch.randn(*s, device=dev); U = lambda *s: torch.rand(*s, device=dev); x = x.permute(0, 3, 1, 2).float(); s, th = torch.exp(.08 * r(B)), torch.deg2rad(2.5 * r(B)); cx, cy = 52 + 4.5 * r(B), 49 + 3. * r(B); dx, dy = gx[None] - cx[:, None, None], gy[None] - cy[:, None, None]; c, q = (torch.cos(th) / s)[:, None, None], (torch.sin(th) / s)[:, None, None]
    y = F.grid_sample(x, torch.stack([(c * dx - q * dy + 60.5) / 60 - 1, (q * dx + c * dy + 58.5) / 42 - 1], -1), padding_mode="border", align_corners=False); f = U(B) < .5; y = torch.where(f[:, None, None, None], y.flip(-1), y); rel = torch.where(f, -rel, rel)
    j = torch.randint(0, 4, (B,), device=dev); bl = F.conv2d(F.pad(y, (3, 3, 3, 3), mode="replicate").reshape(B * 3, 1, 78, 110), BL[:, None]).reshape(B, 3, 4, 72, 104)[torch.arange(B, device=dev), :, j]; y = torch.where((U(B) < .4)[:, None, None, None], bl, y); y = torch.where((U(B) < .3)[:, None, None, None], y.flip(1), y)
    g = y.mean(1, keepdim=True); y = (g + (y - g) * (.4 + 1.1 * U(B, 1, 1, 1))) * torch.exp(.1 * r(B, 3, 1, 1)); y = (y - 107) * (.65 + .75 * U(B, 1, 1, 1)) + 107 + 18 * r(B, 1, 1, 1); y = y + r(*y.shape) * 9 * U(B, 1, 1, 1)
    for _ in range(2): u0, v0, w, h = 104 * U(B), 72 * U(B), 4 + 30 * U(B), 4 + 36 * U(B); m = (gx[None] >= u0[:, None, None]) & (gx[None] < (u0 + w)[:, None, None]) & (gy[None] >= v0[:, None, None]) & (gy[None] < (v0 + h)[:, None, None]) & (U(B) < .4)[:, None, None]; y = torch.where(m[:, None], 255 * U(B, 3, 1, 1), y)
    return y.clamp(0, 255).div(255).sub(.42).div(.25), rel
bins = torch.arange(NB, device=dev).float() * 3
def train(k, width, secs, data, out, seed):
    torch.manual_seed(seed); X, L, cum = data; n = Net(WID[width]).to(dev); opt = torch.optim.AdamW(n.parameters(), 3e-3, weight_decay=.05); t0 = time.time(); st = 0
    while (el := time.time() - t0) < secs:
        for g in opt.param_groups: g["lr"] = 4e-3 * min(1, st / 400) * (.5 + .5 * math.cos(math.pi * min(1, el / secs)))
        i = torch.searchsorted(cum, torch.rand(BS, device=dev, dtype=cum.dtype)).clamp(max=len(X) - 1); l = L[i]; x, rel = aug(X[i], l[:, 0]); n.train()
        with torch.autocast("cuda", torch.bfloat16): z = n(x, torch.stack([(l[:, 1] - 12) / 8, l[:, 2]], 1))
        z = z.float(); d = (rel[:, None] - bins + 180) % 360 - 180; t = torch.exp(-.5 * (d / 4.) ** 2); t = t / t.sum(1, keepdim=True); lp = F.log_softmax(z, 1); l9 = torch.logsumexp(lp.view(-1, 4, 30), 1); t9 = t.view(-1, 4, 30).sum(1); la = -(t9 * l9).sum(1); lq = -(t * lp).sum(1) - la      # angle to a quarter turn; which quarter, given the angle
        a = (l[:, 3] * la).mean(); q = (l[:, 4] * torch.clamp(lq, max=6)).sum() / l[:, 4].sum(); loss = a + .4 * q; opt.zero_grad(set_to_none=True); loss.backward(); nn.utils.clip_grad_norm_(n.parameters(), 2.); opt.step(); st += 1
        if st % 2000 == 0: print(k, width, st, round(el), "s angle", round(a.item(), 3), "quarter", round(q.item(), 3), flush=True)
    n.eval(); torch.save(dict(width=width, state={a: b.cpu() for a, b in n.state_dict().items()}), out); print("saved", out, st, "steps", flush=True)
def get(p): d = torch.load(p, map_location="cpu", weights_only=True); n = Net(WID[d["width"]]); n.load_state_dict(d["state"]); return n.eval().to(dev)
if sys.argv[1] == "train":
    pre, hold, last = sys.argv[2], [h for h in sys.argv[3].split(",") if h != "-"], None
    for a in sys.argv[4:]:
        k, w, s, *sd = a.split(":"); sd = int(sd[0]) if sd else 0
        if last is None or last[0] != k: last = None; torch.cuda.empty_cache(); last = (k, load(k, hold))
        train(k, w, float(s), last[1], f"{pre}_{k}_{w}{sd or ''}.pt", sd)
else:
    nets = {0: get(sys.argv[2]), 1: get(sys.argv[3])}; out = Path(sys.argv[4]); out.mkdir(parents=True, exist_ok=True); fl = (-torch.arange(NB, device=dev)) % NB
    for p in sorted(q for q in Path(__import__("os").environ.get("EP", "evalpack")).glob("*.npz") if q.name.startswith(tuple(__import__("os").environ.get("ONLY", "20").split(",")))):
        z = np.load(p); X = dec(z); e = np.c_[(z["dep"] - 12) / 8, z["lppm"]].astype(np.float32); P = np.zeros((len(X), NB), np.uint8)
        with torch.inference_mode():
            for c in (0, 1):
                g = np.where(z["cam"] == c)[0]
                for s in range(0, len(g), 1024): j = g[s:s + 1024]; x = torch.from_numpy(X[j][:, 9:81, 8:112]).to(dev).permute(0, 3, 1, 2).float().div_(255).sub_(.42).div_(.25); ee = torch.from_numpy(e[j]).to(dev); P[j] = torch.sqrt((torch.softmax(nets[c](x, ee), 1) + torch.softmax(nets[c](x.flip(-1), ee), 1)[:, fl]) / 2).mul_(255).round_().to(torch.uint8).cpu().numpy()
        np.save(out / f"{p.stem}.npy", P)
    print("PRED DONE", out)
