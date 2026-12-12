"""Compare overlay.csv against hand-read ground truth (data/work/<match>/overlay/ground_truth.json).

Run:  uv run python -m frc_vision_scout.overlay_eval --match qm31
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from .config import DEFAULT_MATCH_ID, work_dir
from .overlay import VALUE_COLS, load_overlay

FIELDS = VALUE_COLS + ["red_arrow", "blue_arrow"]


def evaluate(match_id: str = DEFAULT_MATCH_ID, verbose: bool = True) -> dict:
    gt = json.load(open(work_dir(match_id, "overlay") / "ground_truth.json"))["frames"]
    df = load_overlay(match_id).set_index("frame")
    res = {}
    for variant in ("clean", "raw"):
        acc = {}
        errors = []
        for field in FIELDS:
            col = field if variant == "clean" else field + "_raw"
            ok = n = 0
            for f, g in gt.items():
                f = int(f)
                if f not in df.index:
                    continue
                want = g[field]
                got = df.at[f, col]
                if field.endswith("_arrow"):
                    got = bool(got) if not (isinstance(got, float) and np.isnan(got)) else False
                    match = got == bool(want)
                elif want is None:
                    match = got is None or (isinstance(got, float) and np.isnan(got))
                else:
                    match = (not np.isnan(got)) and int(got) == int(want)
                n += 1
                ok += match
                if not match:
                    errors.append((f, field, want, None if (isinstance(got, float) and np.isnan(got)) else got))
            acc[field] = {"correct": ok, "n": n, "accuracy": round(ok / n, 4) if n else None}
        res[variant] = {"per_field": acc, "errors": errors}
        if verbose:
            print(f"== {variant}")
            for k, v in acc.items():
                print(f"  {k:18s} {v['correct']}/{v['n']}")
            for e in errors:
                print("  ERROR frame %d %s: truth=%s read=%s" % e)
    out = work_dir(match_id, "overlay") / "eval_result.json"
    json.dump(res, open(out, "w"), indent=1, default=str)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    evaluate(ap.parse_args().match)
