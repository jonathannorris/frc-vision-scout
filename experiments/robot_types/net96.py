"""net96.py <in dir> <out dir>: exp 95's field network on the heading crops cut on the Mac (PC, CPU, one thread)"""
import sys, os, glob, pickle, numpy as np, cv2, torch
X95 = os.path.expanduser("~/exp95_orientation"); sys.path.insert(0, X95 + "/scripts"); import net95 as N
torch.set_num_threads(1); cv2.setNumThreads(1); net = N.get(X95 + "/nets/" + (sys.argv[3] if len(sys.argv) > 3 else "d4a") + "_field.pt"); os.makedirs(sys.argv[2], exist_ok=True)
for p in sorted(glob.glob(sys.argv[1] + "/*.pkl")):
    o = f"{sys.argv[2]}/{os.path.basename(p)}"
    if os.path.exists(o): continue
    c = pickle.load(open(p, "rb")); g = [i for i, b in enumerate(c["hc"]) if b]; A = np.full((len(c["hc"]), 4), np.nan, np.float32)
    if g:
        x = np.stack([cv2.imdecode(np.frombuffer(c["hc"][i], np.uint8), 1) for i in g]); q = N.predict(net, x, np.c_[np.zeros(len(g)), c["dep"][g], np.log(c["ppm"][g] / 100)].astype(np.float32)); a90, c90, a360, c4 = N.angles(q); A[g] = np.c_[(a90 + c["az"][g]) % 90, c90, (a360 + c["az"][g]) % 360, c4]
    pickle.dump(np.c_[A, np.full(len(A), np.nan)] if False else A, open(o, "wb"))
print("DONE", len(glob.glob(sys.argv[2] + "/*.pkl")))
