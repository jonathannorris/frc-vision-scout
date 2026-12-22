"""net95: a small network on 104 x 72 pictures of one robot -> 120 headings (3 deg) relative to the line of sight. Folding the four quarter turns gives the chassis angle modulo a quarter turn.
train: net95.py train <field|view> <out.pt> <minutes> <crops.pkl>...   (CPU, 2 threads)"""
import sys, time, pickle, math; from calm95 import calm; import numpy as np, cv2, torch, torch.nn as nn, torch.nn.functional as FN
torch.set_num_threads(2); cv2.setNumThreads(1); W, H = 104, 72; NB = 120


class Net(nn.Module):
    def __init__(s, c=(24, 40, 72, 112), extra=2):
        super().__init__(); L = []; i = 3
        for k, o in enumerate(c):
            L += [nn.Conv2d(i, o, 5 if k == 0 else 3, 2 if k == 0 else 1, 2 if k == 0 else 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True)]
            if k: L += [nn.Conv2d(o, o, 3, 1, 1, groups=o, bias=False), nn.Conv2d(o, o, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True)]
            if k < 3: L += [nn.MaxPool2d(2)] if k else []
            i = o
        L += [nn.MaxPool2d(2)]; s.f = nn.Sequential(*L); s.sq = nn.Conv2d(i, 32, 1); s.h = nn.Sequential(nn.Dropout(.3), nn.Linear(32 * 4 * 6 + extra, 160), nn.ReLU(True), nn.Dropout(.3), nn.Linear(160, NB))

    def forward(s, x, e): return s.h(torch.cat([FN.relu(s.sq(s.f(x))).flatten(1), e], 1))


def decode(J): return np.stack([cv2.imdecode(np.frombuffer(j, np.uint8), 1) for j in J])


def load(files, cam):
    X, A, M = [], [], []
    for f in files:
        d = pickle.load(open(f, "rb")); T = d["table"]; g = ((T.cam == "field") == (cam == "field")) & (T.ti >= 0) & (T.px >= (350 if cam == "field" else 300)) & (T.hid < .5) & (T.iou > .4); i = np.where(g)[0]
        if not len(i): continue
        X.append(decode([d["jpg"][k] for k in i])); T = T.iloc[i]
        A.append(np.c_[T.t_yaw - T.az, T.dep, np.log(T.ppm / 100)]); M.append(np.full(len(i), len(M)))
    return np.concatenate(X), np.concatenate(A).astype(np.float32), np.concatenate(M)


def tensor(x): return torch.from_numpy(np.ascontiguousarray(x)).permute(0, 3, 1, 2).float().div_(255).sub_(.42).div_(.25)


def extra(a): return torch.from_numpy(np.c_[(a[:, 1] - 12) / 8, a[:, 2]].astype(np.float32))


def target(rel):
    b = np.arange(NB) * 3.; d = (rel[:, None] - b + 180) % 360 - 180; t = np.exp(-.5 * (d / 4.) ** 2); return torch.from_numpy((t / t.sum(1, keepdims=True)).astype(np.float32))


def augment(x, a, rng):
    n = len(x); out = np.empty((n, H, W, 3), np.float32); rel = a[:, 0].copy()
    for i in range(n):
        y = x[i]; s = math.exp(rng.normal(0, .07)); th = rng.normal(0, 2.); M = cv2.getRotationMatrix2D((60, 58), th, s); M[0, 2] += rng.normal(0, 4.5) - 8; M[1, 2] += rng.normal(0, 3.) - 9; y = cv2.warpAffine(y, M, (W, H), borderMode=cv2.BORDER_REPLICATE)
        if rng.random() < .5: y = y[:, ::-1]; rel[i] = -rel[i]
        q = rng.random()
        if q < .25: y = cv2.GaussianBlur(y, (0, 0), rng.uniform(.4, 1.6))
        elif q < .4: k = int(rng.integers(3, 8)); y = cv2.blur(y, (k, 1))
        y = y.astype(np.float32)
        if rng.random() < .3: y = y[..., ::-1]
        g = y.mean(-1, keepdims=True); y = (g + (y - g) * rng.uniform(.4, 1.5)) * np.exp(rng.normal(0, .10, 3)) ; y = (y - 107) * rng.uniform(.65, 1.4) + 107 + rng.normal(0, 18); y = y + rng.normal(0, rng.uniform(0, 9), y.shape)
        for _ in range(rng.integers(0, 3)):                      # people, rails, balls in front
            w, h = int(rng.integers(4, 34)), int(rng.integers(4, 40)); u, v = int(rng.integers(0, W)), int(rng.integers(0, H)); y[v:v + h, u:u + w] = rng.uniform(0, 255, 3)
        out[i] = y
    return np.clip(out, 0, 255), rel


def centre(x): return x[:, 9:9 + H, 8:8 + W]


def predict(net, x, a, bs=256):
    net.eval(); L = []
    with torch.inference_mode():
        for s in range(0, len(x), bs):
            calm()
            c = centre(x[s:s + bs]); e = a[s:s + bs]; p = torch.softmax(net(tensor(c), extra(e)), 1); q = torch.softmax(net(tensor(c[:, :, ::-1]), extra(e)), 1); L.append(.5 * p + .5 * q[:, (-torch.arange(NB)) % NB])     # mirrored picture = mirrored angle
    return torch.cat(L).numpy() if L else np.zeros((0, NB), np.float32)


def angles(p):
    """-> mod-90 angle, its share of the probability (within 9 deg), full angle, share of the best quarter turn"""
    q = p.reshape(len(p), 4, 30).sum(1); ph = np.exp(2j * np.pi * np.arange(30) / 30); k = q.argmax(1); i = np.arange(len(p)); w = np.stack([q[i, (k + j) % 30] for j in range(-3, 4)], 1); a = (3 * (k + (w * np.arange(-3, 4)).sum(1) / w.sum(1))) % 90
    s = np.stack([sum(p[i, (k + 30 * z + j) % 120] for j in range(-3, 4)) for z in range(4)], 1); z = s.argmax(1); return a, w.sum(1), (a + 90 * ((k + 30 * z) // 30) + np.where((k - a / 3) > 15, 90, 0) - np.where((a / 3 - k) > 15, 90, 0)) % 360, s.max(1) / s.sum(1)


def train(cam, out, minutes, files, seed=0, val=None):
    rng = np.random.default_rng(seed); torch.manual_seed(seed); X, A, M = load(files, cam); print(cam, X.shape, "matches", len(files), flush=True); net = Net(); print("weights", sum(p.numel() for p in net.parameters())); bs = 96
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=.03); t0 = time.process_time(); T = minutes * 60 * 1.9; step = 0; run = None          # processor time of two threads, so pauses do not cost training
    while (el := time.process_time() - t0) < T:
        for g in opt.param_groups: g["lr"] = 2.5e-3 * min(1, step / 100) * (.5 + .5 * math.cos(math.pi * min(1, el / T)))
        i = rng.integers(0, len(X), bs); x, r = augment(X[i], A[i], rng); net.train(); z = net(tensor(x), extra(A[i])); t = target(r); lp = FN.log_softmax(z, 1); t9 = t.view(-1, 4, 30).sum(1); l9 = torch.logsumexp(lp.view(-1, 4, 30), 1)
        loss = -(t9 * l9).sum(1).mean() - .3 * (t * lp).sum(1).mean(); opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 2.); opt.step(); step += 1; calm(); run = loss.item() if run is None else .98 * run + .02 * loss.item()
        if step % 200 == 0: print(step, round(el), "s loss", round(run, 3), flush=True)
    torch.save(dict(state=net.state_dict(), cam=cam, files=[str(f) for f in files], steps=step), out); return net


def get(path):
    d = torch.load(path, map_location="cpu", weights_only=False); n = Net(); n.load_state_dict(d["state"]); return n.eval()


if __name__ == "__main__" and sys.argv[1] == "train":
    train(sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5:])
