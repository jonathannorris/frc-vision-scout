"""noshow_list.py <run>: on the PC, in ~/frc-rematch: robots to look at for absence: seen under 35 % without a read of their own, marked doubtful, or absent by the software's rule only. Prints also the matches named without photos."""
import csv, json, sys
from pathlib import Path
run = sys.argv[1]
for d in sorted((Path("staged") / run).glob("2026*"), key=lambda p: (len(p.name), p.name)):
    j = json.load(open(d / "meta.json")); i = json.load(open(f"data/out/{d.name}/identity.json")); hand = Path(f"data/out/{d.name}/no_show_checks.json").exists()
    for r in csv.DictReader(open(f"data/out/{d.name}/robot_summary.csv")):
        x = j["robots"][r["slot"]]; f = float(r["detected_frac"] or 0); w = "absent by the rule" if x.get("absent") and not hand else "doubtful" if x.get("doubtful") else "seen little" if f < .35 and x.get("identity_method") != "auto_read" and not x.get("absent") else None
        if w: print(d.name, x["alliance"], r["team"], w, round(f, 3), x.get("identity_method"), "| partners", [(y["team"], y.get("identity_method")) for s, y in j["robots"].items() if y["alliance"] == x["alliance"] and s != r["slot"]])
    if (i.get("combined") or {}).get("fallback_code"): print(d.name, "named without photos:", i["combined"]["fallback_code"])
