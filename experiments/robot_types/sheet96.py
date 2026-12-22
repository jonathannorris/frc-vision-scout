"""sheet96.py <cuts dir> <sheet list json> <out dir>: contact sheets, one row per team, labelled by a number only. list: [[label, [[match, index], ...]], ...] per sheet"""
import sys, json, pickle, os, numpy as np, cv2
D, L, O = sys.argv[1:4]; os.makedirs(O, exist_ok=True); CW, CH, COL = 232, 176, int(sys.argv[4]) if len(sys.argv) > 4 else 8; cache = {}
def get(m):
    if m not in cache:
        if len(cache) > 40: cache.clear()
        cache[m] = pickle.load(open(next(q for q in (f"{D}/{m}.pkl", f"{D}H/{m}.pkl", f"{D}D/{m}.pkl") if os.path.exists(q)), "rb"))["jpg"]
    return cache[m]
for name, rows in json.load(open(L)).items():
    S = np.full((len(rows) * (CH + 4), 40 + COL * (CW + 4), 3), 30, np.uint8)
    for r, (lab, pics) in enumerate(rows):
        y = r * (CH + 4); cv2.putText(S, str(lab), (2, y + 110), 0, .62, (255, 255, 255), 2)
        for c, (m, i, ev) in enumerate(pics[:COL]):
            b = cv2.imdecode(np.frombuffer(get(m)[i], np.uint8), 1); z = min(CW / b.shape[1], CH / b.shape[0]); b = cv2.resize(b, None, fx=z, fy=z, interpolation=cv2.INTER_AREA if z < 1 else cv2.INTER_CUBIC)[:CH, :CW]; x = 40 + c * (CW + 4); S[y:y + b.shape[0], x:x + b.shape[1]] = b; cv2.putText(S, ev, (x + 3, y + 15), 0, .55, (0, 0, 0), 4); cv2.putText(S, ev, (x + 3, y + 15), 0, .55, (255, 255, 0), 1)
    cv2.imwrite(f"{O}/{name}.jpg", S, [1, 88]); print(name, S.shape)
