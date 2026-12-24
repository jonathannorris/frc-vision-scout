"""trial_table.py: on the PC, in ~/frc-rematch. One line per setting of beside_trials.sh: seconds a match without the pauses, seconds a match of each stage, card, processor, temperatures, the lowest available memory (twice a second) while the
queue was working, and which other units ran beside it. Samples during a pause (another job's turn on the card, a game) are left out. Reads only."""
import collections, csv, datetime as D, re, statistics as S
from pathlib import Path
L = Path.home() / "frc-rematch/logs"; T = lambda s: D.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
log = (L / "trials.log").read_text(); day = log[:10]; runs = [(int(m[2]), T(m[1])) for m in re.finditer(r"^(\S+ \S+) setting (\d+) runs", log, re.M)]; ends = re.search(r"^(\S+ \S+) the log ends", log, re.M)
pause, on = [], None
for m in re.finditer(r"^(\S+ \S+) (paused|resumed)", (L / "queue.log").read_text(), re.M):
    if m[2] == "paused": on = on or T(m[1])
    elif on: pause.append((on, T(m[1]))); on = None
if on: pause.append((on, D.datetime.now()))
R = list(csv.DictReader(open(L / "trials.csv"))); M = [l.strip().split(",") for l in open(L / "trials_mem.csv")]; at = lambda s: T(f"{day} {s}"); inside = lambda t: any(a <= t <= b for a, b in pause)
fin = re.findall(r"^(\d\d:\d\d:\d\d) \S+: (\w+) (?:\([^)]*\) )?finished -> (.*)$", (L / "steps.log").read_text()[-3_000_000:], re.M)
for i, (n, a) in enumerate(runs):
    b = runs[i + 1][1] if i + 1 < len(runs) else T(ends[1]) if ends else D.datetime.now(); held = sum((min(b, y) - max(a, x)).total_seconds() for x, y in pause if x < b and y > a)
    r = [x for x in R if a <= at(x["time"]) < b and not inside(at(x["time"]))]; me = [int(x[1]) for x in M if len(x) == 2 and x[1].isdigit() and a <= at(x[0]) < b and not inside(at(x[0]))]
    if not r: continue
    f = lambda k: [float(x[k]) for x in r if x[k]]; st = collections.defaultdict(list)
    for t, s, x in fin:
        if a <= at(t) < b:
            for k, v in re.findall(r"(\w+) ok (\d+\.?\d*)s", x): st[k].append(float(v))
    wall = (b - a).total_seconds(); note = "" if i + 1 < len(runs) or ends else " (still running)"
    print(f"setting {n}{note}: {wall:.0f} s, {held:.0f} s of it paused, {int(r[-1]['staged'])} staged at its end; {(wall - held) / 10:.0f} s a match for a group of 10")
    print("   stages, median s:", {k: round(S.median(v), 1) for k, v in st.items()}, "matches", max(map(len, st.values()), default=0))
    print(f"   card busy {S.mean(f('card')):.0f} %, processor {S.mean(f('cpu')):.0f} %, junction to {max(f('junction')):.0f} C, card memory to {max(f('cardmem_c')):.0f} C, load to {max(f('load')):.1f}, lowest available {min(me, default=0)} MB, under 1500 MB {sum(x < 1500 for x in me)} times")
    print("   beside:", dict(collections.Counter(x["beside"].strip() or "nothing" for x in r).most_common(4)))
