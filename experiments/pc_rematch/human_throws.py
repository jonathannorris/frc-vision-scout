"""human_throws.py <launches folder> <event folder of matches>[=name] ...: how much of a human player's throw each camera shows. No video.
Typical throws are the own-hub flights that the launch finder gave to human players at an event whose camera shows them (<launches folder>/<match>/launches.csv, confidence over 0.5); each is put into every
match's camera (<match>/calibration.json) from the hand to the hub. Printed per event, qualifications and playoffs apart: the median over the matches of the mean share of the flight that lies in the picture,
the share of throws with at least 8 frames in it (fewer cannot be fitted), and the share of the MIDDLE THIRD of the flight in the picture: without it a throw falls into two pieces that the finder
does not join (the provincials' Technology division: 60 / 34 % of the flight, but 17 / 0 % of the middle). Rows that the score bar covers count as not seen. With <match>/../../staged beside data/out: the fuel given to human players and to nobody."""
import csv, json, re, statistics as S, sys
from pathlib import Path
import numpy as np
from frc_vision_scout import field

HUB = {"blue": (4.63, 4.03), "red": (11.92, 4.03)}; DARK = {"small_top": 8, "large_top": 150}; MIN = 8


def paths(folder: Path, each: int = 120) -> dict:
    """alliance -> [points of one flight, 30 a second, up to the hub]; at most `each` throws an alliance, spread over all."""
    F = {"red": [], "blue": []}
    for p in sorted(folder.glob("2026*/launches.csv")):
        for r in csv.DictReader(open(p)):
            if r["unassigned_reason"] == "human_player" and r["target"] == "own_hub" and float(r["conf"]) > .5 and r["best_slot"][:3] == "HP_": F[r["best_slot"][3:]].append([float(r[k]) for k in ("launch_x", "launch_y", "launch_z", "vx", "vy", "vz")])
    out, t = {}, np.arange(0, 2.5, 1 / 30)
    for al, L in F.items():
        out[al] = []
        for x, y, z, a, b, c in [L[int(i)] for i in np.linspace(0, len(L) - 1, min(each, len(L)))]:
            X = np.stack([x + a * t, y + b * t, z + c * t - 4.905 * t * t], 1); out[al].append(X[:int(np.argmin(np.hypot(*(X[:, :2] - HUB[al]).T))) + 1])
    return out


def seen(cam, flights: list, top: int) -> tuple[float, float, float]:
    n = [len(f) for f in flights]; q = cam.project(np.vstack(flights)); ok = (q[:, 0] >= 0) & (q[:, 0] < 1920) & (q[:, 1] >= top) & (q[:, 1] < 540); v = np.split(ok, np.cumsum(n)[:-1]); k = [x.sum() for x in v]
    return float(np.mean([a / b for a, b in zip(k, n)])), float(np.mean([a >= MIN for a in k])), float(np.mean([np.array_split(x, 3)[1].mean() for x in v]))


def main() -> None:
    P = paths(Path(sys.argv[1])); print({a: len(v) for a, v in P.items()}, "typical throws")
    for arg in sys.argv[2:]:
        d, _, name = arg.partition("="); R = {"quals": [], "playoffs": []}
        for m in sorted(Path(d).glob("2026*")):
            if not (m / "calibration.json").exists(): continue
            b = (json.loads((m / "match.json").read_text()).get("broadcast") or {}).get("bar"); c = field.Camera.from_dict(json.loads((m / "calibration.json").read_text())["camera"]); v = {a: seen(c, f, DARK.get(b, 0)) for a, f in P.items()}
            h = n = None; s = list((Path(d).parent.parent / "staged").glob(f"*/{m.name}/meta.json"))
            if s: t = [r for r in json.loads(s[0].read_text())["tables"]["alliance_fuel"] if r["period"] != "total"]; h, n = (sum(r[k] or 0 for r in t) for k in ("human_player", "unattributed"))
            R["quals" if re.search(r"_qm\d", m.name) else "playoffs"].append((v["red"][0], v["blue"][0], v["red"][1], v["blue"][1], h, n, v["red"][2], v["blue"][2]))
        for k, L in R.items():
            if L: g = lambda i: S.median(x[i] for x in L); print(f"{name or Path(d).name:16} {k:9} {len(L):4}  flight seen red {g(0):4.0%} blue {g(1):4.0%}  throws that can be fitted red {g(2):4.0%} blue {g(3):4.0%}  middle third red {g(6):4.0%} blue {g(7):4.0%}", "" if L[0][4] is None else f" human {S.mean(x[4] for x in L):5.1f}  nobody {S.mean(x[5] for x in L):5.1f} a match", f" | matches with less than a fifth seen: red {sum(x[0] < .2 for x in L)}, blue {sum(x[1] < .2 for x in L)}")


if __name__ == "__main__":
    main()
