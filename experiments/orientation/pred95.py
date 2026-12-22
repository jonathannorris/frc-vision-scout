"""pred95.py <tag> <crops.pkl> <out.pkl>: angle profiles of every crop with <tag>'s field net and view net"""
import sys, pickle; import numpy as np; import net95 as N
tag, src, out = sys.argv[1:4]; d = pickle.load(open(src, "rb")); T = d["table"]; P = np.zeros((len(T), 120), np.float16); a = np.c_[np.zeros(len(T)), T.dep, np.log(T.ppm / 100)].astype(np.float32)
for c in ("field", "view"):
    i = np.where((T.cam == "field") == (c == "field"))[0]; net = N.get(f"nets/{tag}_{c}.pt")
    for s in range(0, len(i), 2048): j = i[s:s + 2048]; P[j] = N.predict(net, N.decode([d["jpg"][k] for k in j]), a[j])
pickle.dump(dict(match=d["match"], table=T, p=P, start=d["start"], end=d["end"], tag=tag), open(out, "wb")); print(d["match"], tag, len(T), flush=True)
