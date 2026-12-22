"""show_pairs.py <tag> <match> <n> <seed> <out.jpg> [all|gate|bad] : robot crops with the measured outline, field picture above, alliance picture below (yellow = this camera's own angle, white dashes = the other camera's)"""
import cv2; from pairs95 import *
tag, m, n, seed, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]; mode = sys.argv[6] if len(sys.argv) > 6 else "all"; d = load(m, corners=False); q = pairs(tag, m)
fr = {int(x[:5]) for x in os.listdir(f"{E}/pc/frames/{m}")}; q = q[q.frame.isin(fr)]
if mode != "all": g = (q.q_f >= .7) & (q.q_v >= .7); q = q[g] if mode == "gate" else q[g & (q.D > 15)]
q = q.sample(min(n, len(q)), random_state=seed).sort_values("frame"); tiles = []
def quad(C, x, y, th, z): a = np.radians(th) + CORN; return C.project(np.c_[x + SIDE / 2 ** .5 * np.cos(a), y + SIDE / 2 ** .5 * np.sin(a), np.full(4, z)])
def tile(im, C, x, y, th, other, txt, lim, S=300):
    p = C.project(np.array([x, y, .25])); pp = np.linalg.norm(C.project(np.array([x + .5, y, .1])) - C.project(np.array([x - .5, y, .1]))); pp = max(pp, np.linalg.norm(C.project(np.array([x, y + .5, .1])) - C.project(np.array([x, y - .5, .1])))); k = S / (1.75 * pp)
    M = np.array([[k, 0, S / 2 - k * p[0]], [0, k, S * .45 - k * p[1]]]); src = im.copy(); src[:lim[1]] = 40; src[lim[3]:] = 40; src[:, :lim[0]] = 40; src[:, lim[2]:] = 40; a = cv2.warpAffine(src, M, (S, int(S * .85)), flags=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA, borderValue=(40, 40, 40)); b = a.copy(); t = lambda u: np.round((u * k + M[:, 2]) * 8).astype(int)
    for z in (Z_TOP, Z_BOT): cv2.polylines(b, [t(quad(C, x, y, th, z))], True, (0, 255, 255), 2 if z == Z_TOP else 1, cv2.LINE_AA, 3)
    if other is not None:
        u = quad(C, x, y, other, Z_TOP)
        for i in range(4):
            for s in np.arange(0, 1, .2): r = t(np.array([u[i] + (u[(i + 1) % 4] - u[i]) * s, u[i] + (u[(i + 1) % 4] - u[i]) * (s + .1)])); cv2.line(b, tuple(map(int, r[0])), tuple(map(int, r[1])), (255, 255, 255), 1, cv2.LINE_AA, 3)
    cv2.rectangle(b, (0, 0), (S, 20), (0, 0, 0), -1); cv2.putText(b, txt, (5, 15), 0, .45, (255, 255, 255), 1, cv2.LINE_AA); return np.hstack([a, b])
for _, r in q.iterrows():
    im = cv2.imread(f"{E}/pc/frames/{m}/{int(r.frame):05d}.jpg"); C = d["cams"]; lim = (0, 542, 956, 1080) if r["view"] == "red" else (964, 542, 1920, 1080)
    A = tile(im, C["field"], r.x_f, r.y_f, r.a90_f, r.a90_v, f"field camera {r.a90_f:.0f} deg", (0, 0, 1920, 540)); B = tile(im, C[r["view"]], r.x_v, r.y_v, r.a90_v, r.a90_f, f"alliance camera {r.a90_v:.0f} deg, apart {r.D:.0f}", lim); tiles.append(np.vstack([A, B, np.zeros((6, A.shape[1], 3), np.uint8)]))
w = 3; 
while len(tiles) % w: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.vstack([np.hstack([np.hstack([t, np.zeros((len(t), 6, 3), np.uint8)]) for t in tiles[i:i + w]]) for i in range(0, len(tiles), w)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
