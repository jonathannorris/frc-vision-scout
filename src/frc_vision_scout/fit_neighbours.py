"""Every camera fit of an event beside the fits of the matches played before and after it.

A fit can be wrong by 30 to 40 px and still have a small error of its own: its tags were taken for others, and lens and aim gave way until they
fitted (three matches of one event, 28 Dec 2026, 0.6 to 0.8 px each). Nothing inside one match shows that. Its neighbours do: a broadcast camera
stands on its mount, so the floor lies where it lay in the match before and in the match after.

compare() draws the same floor points with every match's camera. A match is "alone" when it lies more than LIMIT_PX from the matches before it and
from those after it while these two agree with each other. A camera that was turned and stays turned is a step, not alone. One that was turned for a
single match is alone although its fit is right: that is why the answer is "needs a look" and never "refused".

Reads calibration.json only, no video."""
from __future__ import annotations

import json
import re
from pathlib import Path

LIMIT_PX = 4.0       # good fits of a standing camera lie within about 1.5 px of each other, the wrong ones lay 23 to 43 px off
AGREE = 0.6          # the two sides must lie closer together than this share of the match's distance to the nearer of them
WINDOW = 3           # matches on each side: two wrong fits in a row (the second made from the first) do not vouch for each other
LEVELS = {"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}


def play_order(match_id: str) -> tuple:
    q = match_id.split("_", 1)[-1]
    level = re.match(r"[a-z]*", q).group()
    return (LEVELS.get(level, 9), [int(x) for x in re.findall(r"\d+", q)], q)


def floor_points():
    import numpy as np

    from . import field_geometry as G

    return np.array([[x, y, 0.0] for x in np.linspace(0, G.FIELD_LENGTH, 7) for y in np.linspace(0, G.FIELD_WIDTH, 5)])


def compare(cameras: dict, limit_px: float = LIMIT_PX, size: tuple[int, int] = (1920, 1080)) -> dict[str, dict]:
    """{match: camera} of one event -> {match: {"before_px", "after_px", "apart_px"}} for the matches that lie alone. apart_px: how far the two
    sides lie from each other. At either end of the event the two nearest matches stand for the two sides."""
    import numpy as np

    order = sorted(cameras, key=play_order)
    if len(order) < 3:
        return {}
    P = floor_points()
    at = {m: np.asarray(cameras[m].project(P), dtype=float).reshape(-1, 2) for m in order}
    mid = np.nanmedian(np.stack([at[m] for m in order]), axis=0)
    seen = (mid[:, 0] > 0) & (mid[:, 0] < size[0]) & (mid[:, 1] > 0) & (mid[:, 1] < size[1])      # NaN compares False
    if seen.sum() < 4:
        return {}

    def far(a, b) -> float:
        d = np.linalg.norm(a[seen] - b[seen], axis=1)
        return float(np.median(np.nan_to_num(d, nan=1e4, posinf=1e4)))

    def middle(ms: list[str]):
        return np.median(np.stack([at[m] for m in ms]), axis=0)

    out = {}
    for i, m in enumerate(order):
        if i == 0:
            sides = [(order[1:2], order[2:3])]
        elif i == len(order) - 1:
            sides = [(order[-2:-1], order[-3:-2])]
        else:
            sides = [(order[i - 1:i], order[i + 1:i + 2])]
            if WINDOW <= i < len(order) - WINDOW:
                sides.append((order[i - WINDOW:i], order[i + 1:i + 1 + WINDOW]))
        for before, after in sides:
            a, b = middle(before), middle(after)
            da, db, ab = far(at[m], a), far(at[m], b), far(a, b)
            if min(da, db) > limit_px and ab < AGREE * min(da, db):
                out[m] = {"before_px": round(da, 1), "after_px": round(db, 1), "apart_px": round(ab, 1)}
                break
    return out


def of_event(event_key: str, out_dir: Path, limit_px: float = LIMIT_PX) -> dict[str, dict]:
    """compare() over the fits an event has in out_dir, own and taken over."""
    from . import field

    cams = {}
    for p in Path(out_dir).glob(f"{event_key}_*/calibration.json"):
        try:
            cams[p.parent.name] = field.Camera.from_dict(json.loads(p.read_text())["camera"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"{p.parent.name}: calibration.json not read ({e!r}), left out of the comparison with its neighbours", flush=True)
    return compare(cams, limit_px)


def reason(rec: dict) -> str:
    return (f"the floor lies {rec['before_px']} px from where it lay in the match before and {rec['after_px']} px from where it lies in the match "
            f"after, and these two agree ({rec['apart_px']} px): a wrong fit, or a camera that was turned for this match only")
