"""join96.py: my blind picture readings (readings/*.txt) + the angle at launch -> one answer per team (RUBRIC.md). join(pic, sure, S, bursts) is the frozen rule."""
import json, glob, re, os, sys, pandas as pd, numpy as np
CONF = {"h": "high", "m": "medium", "l": "low"}; WIDE = ("wide",); FIXED = ("wide", "single")
COL = dict(black="#1d191f", silver="#adadb1", grey="#77777b", white="#e6e4ea", red="#c23232", blue="#2a50b4", green="#3f9a4a", yellow="#e6c83c", orange="#e07a2a", purple="#6f3fa0", pink="#dd6fa0", teal="#2f9c9c", gold="#c9a13b", brown="#6e4b32", lime="#8fd23a", cyan="#4fc3e0")
def readings(E, pre):
    key = json.load(open(f"{E}/tables/{pre}_key.json")); R = {}
    for f in sorted(glob.glob(f"{E}/readings/{pre}*.txt")):
        for l in open(f):
            p = l.split("#")[0].split()
            if len(p) < 3 or not p[0].isdigit(): continue
            n, ty, su, *r = p; R[key[n]["team"]] = dict(no=int(n), pic=ty, sure=su, hopper=(r + ["u"])[0], frame=(r + ["-"] * 3)[1], accent=(r + ["-"] * 3)[2], fires=next((x[2:] for x in r if x.startswith("f:")), None), note=l.split("#", 1)[1].strip() if "#" in l else "", periods=key[n]["periods"])
    return R
def angle(S, n):
    if n >= 8 and S >= .65: return "fixed"
    if n >= 10 and S <= .45: return "turret"
    return "silent"
def join(pic, sure, S, n):
    a = angle(S, n) if n else "silent"
    if pic in ("plain",) + FIXED and ((sure == "l" or pic == "plain") and S <= .42 and n >= 15 or sure == "m" and S <= .35 and n >= 20): return "turret", "medium"      # v2
    if pic in FIXED: c = {"fixed": {"h": "high", "m": "high", "l": "low"}, "silent": {"h": "high", "m": "medium", "l": "low"}, "turret": {"h": "medium", "m": "low", "l": "low"}}[a][sure]; return pic, c
    if pic in ("turret", "twin"):
        c = {"turret": {"h": "high", "m": "high", "l": "medium"}, "silent": {"h": "high", "m": "medium", "l": "low"}, "fixed": {"h": "medium", "m": "low", "l": "low"}}[a][sure]
        return pic, c
    return "plain", "low"
def fires(f):
    if f is None or f.bursts < 6: return None
    a, b = f.front, f.back; m = max(a, b)
    return None if m < .45 or m < 2 * min(a, b) else ("front" if a > b else "back")
def sixtype(pic, hopper): return ("wide_net" if hopper == "n" else "wide_clear") if pic == "wide" else pic
