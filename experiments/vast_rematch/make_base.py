"""make_base.py <photo stores> <out folder> [--per 12] [--events a,b]: the photos of finished events as the matcher's "earlier events" library.

The stores (<lane>/data/work/library_match/<event>/<model>/matches) hold up to ten photos a team and match, already embedded. A match uses its own event's
store and, for events that ended before, FRC_MATCHER_BASE_LIBRARY (library.csv + library.npz). This writes that folder: per event, team and colour of
bumpers up to --per photos, spread over the event. The code picks the events that are earlier by their dates, so one folder serves every later event.
"make_base.py none <out>" writes an empty library, for the first events of a re-match that uses no photos of earlier runs.
Several folders of stores may be given with commas. All stores must come from one matcher model.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def spread(n: int, k: int) -> list[int]:
    return list(range(n)) if n <= k else np.linspace(0, n - 1, k).round().astype(int).tolist()


def build(roots: list[Path], per: int = 12, events=None) -> tuple[pd.DataFrame, np.ndarray, str]:
    from frc_vision_scout.identity_library import order_key

    rows, emb, models = [], [], {}
    for root in roots:
        for d in sorted(root.glob("2026*/*/matches")):
            ev, model = d.parts[-3], d.parts[-2]
            if events and ev not in events:
                continue
            if ev in models:
                raise SystemExit(f"{ev} is in two of the folders")
            models[ev] = model
            P, E = [], []
            for f in sorted(d.glob("[!.]*.json"), key=lambda f: order_key(f.stem)):
                p = pd.read_csv(d / f"{f.stem}.csv.gz").assign(match=f.stem)
                if len(p):
                    P.append(p)
                    E.append(np.load(d / f"{f.stem}.npy"))
            if not P:
                continue
            P, E = pd.concat(P, ignore_index=True), np.concatenate(E)
            P["alliance"] = P.slot0.str[0].map({"R": "red", "B": "blue"})
            for (team, al), g in P.groupby(["team", "alliance"]):
                i = g.index[spread(len(g), per)]
                rows += [{"file": f"{ev}/{team}/{P.match[j]}_f{P.frame[j]}", "team": int(team), "event": ev, "match": P.match[j], "alliance": al} for j in i]
                emb.append(E[i])
    if len(set(models.values())) != 1:
        raise SystemExit(f"photos of one matcher model are needed, found {sorted(set(models.values())) or 'none'}")
    return pd.DataFrame(rows), np.concatenate(emb).astype(np.float32), next(iter(models.values()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stores")
    ap.add_argument("out", type=Path)
    ap.add_argument("--per", type=int, default=12)
    ap.add_argument("--events", default="")
    a = ap.parse_args()
    if a.stores == "none":
        d, e, model = pd.DataFrame(columns=["file", "team", "event", "match", "alliance"]), np.zeros((0, 256), np.float32), None
    else:
        d, e, model = build([Path(x) for x in a.stores.split(",")], a.per, set(filter(None, a.events.split(","))))
    a.out.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out / "library.csv", index=False)
    np.savez_compressed(a.out / "library.npz", e=e)
    (a.out / "made_from.json").write_text(json.dumps({"model_id": model, "per": a.per, "photos": d.groupby("event").size().to_dict()}, indent=1))
    print(len(d), "photos,", d.team.nunique(), "teams,", d.groupby("event").size().to_dict())


if __name__ == "__main__":
    main()
