"""score_teams95.py [counted]: the second fresh test. `counted` (no key needed): which teams have no counted picture yet -> pc/r7/next.txt. Without it: the verdict (all keys)."""
import json, sys, os, collections; from math import comb
E = os.environ.get("E7", "./"); LET = [l for l in "bcd" if os.path.exists(f"{E}pc/r7/teams_{l}.json")]; TRAIN = set(json.load(open(E + "vast/teams_train.json")))
def rd(p):
    A = {}
    for l in open(p) if os.path.exists(p) else []:
        w = l.replace("?", " ? ").split()
        if len(w) >= 2 and w[0].isdigit() and w[1] in "0123": A[int(w[0])] = (int(w[1]), "?" in w)
    return A
R1 = {l: rd(f"{E}pc/r7/answers1_{l}.txt") for l in LET}; R2 = {l: rd(f"{E}reader2/fresh2/answers{'' if l == 'b' else '_' + l}.txt") for l in LET}; TM = {l: json.load(open(f"{E}pc/r7/teams_{l}.json")) for l in LET}
cnt = lambda l, n, q=False: n in R1[l] and n in R2[l] and R1[l][n][0] == R2[l][n][0] and (q or not (R1[l][n][1] or R2[l][n][1]))
allt = {t for l in LET for t in TM[l].values() if t != "check"}; got = {TM[l][str(n)] for l in LET for n in R1[l] if TM[l].get(str(n), "check") != "check" and cnt(l, n)}
for h in ("Ontario", "Houston"): a = {t for t in allt if t.startswith(h)}; print(h, "teams drawn", len(a), "counted so far", len(a & got), "not yet", len(a - got))
if sys.argv[1:] == ["counted"]: open(E + "pc/r7/next.txt", "w").write("\n".join(sorted(allt - got))); sys.exit()
K = {(l, int(n)): v for l in LET for n, v in json.load(open(f"{E}pc/r7/key_{l}.json")).items()}
def cp(k, n):
    def s(f):
        a, b = 0., 1.
        for _ in range(60): p = (a + b) / 2; a, b = (p, b) if f(p) else (a, p)
        return a
    t = lambda p, i0, i1: sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(i0, i1 + 1)); return (0. if k == 0 else s(lambda p: t(p, k, n) < .025)), (1. if k == n else s(lambda p: t(p, 0, k) > .025))
def line(nm, S, side):
    g = collections.defaultdict(list); [g[K[x]["team"]].append(side(x) == K[x]["front"]) for x in S]; n, k = len(S), sum(map(sum, g.values())); r = sum(all(v) for v in g.values()); lo, hi = cp(r, len(g)) if g else (0, 0); print(f"  {nm:52s} pictures {k:3d} of {n:3d} = {k / max(n, 1):.3f}; robots {r:3d} of {len(g):3d}, interval {lo:.3f}-{hi:.3f}; wrong: {', '.join(f'{t} {sum(v)}/{len(v)}' for t, v in g.items() if not all(v)) or '-'}"); return k / max(n, 1), len(g), lo
a = lambda R: (lambda x: R[x[0]][x[1]][0]); s1, s2 = a(R1), a(R2)
for h in ("Ontario", "Houston"):
    M = [x for x in K if K[x]["half"] == h and K[x]["kind"] == "main"]; both = [x for x in M if cnt(*x)]; print("\n== " + h); sh, nr, lo = line("MAIN: both the same side, no ?", both, s1); ok = sh >= .95 and nr >= 60 and lo >= .90; print(f"  >>> {'PASSED' if ok else 'NOT PASSED'}: share {sh:.3f} (.95), robots {nr} (60), lower end {lo:.3f} (.90)")
    line("round 1 alone", [x for x in both if x[0] == "b"], s1); line("with the ? answers", [x for x in M if cnt(*x, True)], s1); line("reader 1 alone", [x for x in M if x[1] in R1[x[0]]], s1); line("reader 1 alone, no ?", [x for x in M if x[1] in R1[x[0]] and not R1[x[0]][x[1]][1]], s1); line("reader 2 alone", [x for x in M if x[1] in R2[x[0]]], s2); line("reader 2 alone, no ?", [x for x in M if x[1] in R2[x[0]] and not R2[x[0]][x[1]][1]], s2)
    line("only reader 1 could read", [x for x in M if x[1] in R1[x[0]] and x[1] not in R2[x[0]]], s1); line("only reader 2 could read", [x for x in M if x[1] in R2[x[0]] and x[1] not in R1[x[0]]], s2); line("teams with pictures in the training", [x for x in both if K[x]["team"] in TRAIN], s1); line("teams without", [x for x in both if K[x]["team"] not in TRAIN], s1)
    t = {K[x]["team"] for x in M}; print("  teams never counted:", len(t - {K[x]["team"] for x in both}), "of", len(t))
C = [x for x in K if K[x]["kind"] == "check"]; print("\n== check pictures, .80-.94 (not in the verdict)"); line("both the same side, no ?", [x for x in C if cnt(*x)], s1)
B = [x for x in K if x[1] in R1[x[0]] and x[1] in R2[x[0]]]; Q = [x for x in B if not (R1[x[0]][x[1]][1] or R2[x[0]][x[1]][1])]; print(f"\nreaders against each other: {sum(s1(x) == s2(x) for x in B)} of {len(B)}; without ? {sum(s1(x) == s2(x) for x in Q)} of {len(Q)}"); print("\nevery picture where a reader differs from the network:")
for x in sorted(K):
    d = [(R[x[0]][x[1]][0] - K[x]["front"]) % 4 * 90 if x[1] in R[x[0]] else None for R in (R1, R2)]
    if any(d): print(" ", x[0], x[1], K[x]["half"], K[x]["kind"], K[x]["team"], K[x]["m"][4:], round(K[x]["p"], 3), "r1", d[0], "?" if d[0] is not None and R1[x[0]][x[1]][1] else "", "r2", d[1], "?" if d[1] is not None and R2[x[0]][x[1]][1] else "")
