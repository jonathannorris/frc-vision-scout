"""Shared pieces of the simulated-truth scoring (experiment 86, 21 Dec 2026).

The twelve simulated matches (events13 packages) are run under keys of their own (2026sim<event>_<match>) in a
folder of their own; X is that folder (out in X/data/out, truth in X/truth/<sim key>/). Nothing here reads a real
match's files. Truth frame i = video frame i; source frames (scoring truth) minus first_source_frame = video frames.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

X = Path(os.environ.get("X86", Path.home() / "exp86_sim_truth_eval"))
OUT = Path(os.environ.get("X86_OUT", X / "data/out"))
DASH = Path(os.environ.get("X86_DASH", X / "data/dash"))
TRUTH = X / "truth"
TABLES = Path(os.environ.get("X86_TABLES", X / "tables"))
FT = 3.28084
FPS = 30.0
FIELD_L, FIELD_W = 16.541, 8.069

# sim key -> (package key, event name, layout group, who rendered it)
MATCHES = {
    "2026simham_qm47": ("2026onham_qm47", "McMaster Q47", "district", "a1"),
    "2026simnob_qm2": ("2026onnob_qm2", "North Bay Q2", "district", "a1"),
    "2026simtor_qm48": ("2026ontor_qm48", "Humber Q48", "district", "a1"),
    "2026simosh_qm55": ("2026onosh_qm55", "Durham Q55", "district", "a1"),
    "2026simwat_qm10": ("2026onwat_qm10", "Waterloo Q10", "district", "a2"),
    "2026simwin_qm61": ("2026onwin_qm61", "Windsor Q61", "district", "a2"),
    "2026simbar_qm46": ("2026onbar_qm46", "Georgian Q46", "district", "a2"),
    "2026simwel_qm7": ("2026onwel_qm7", "Niagara Q7", "district", "a2"),
    "2026simcmp1_qm60": ("2026oncmp1_qm60", "Provincials Science Q60", "provincials", "a3"),
    "2026simcmp_f1m1": ("2026oncmp_f1m1", "Provincials Final 1", "provincials", "a3"),
    "2026simdal_qm45": ("2026dal_qm45", "Houston Daly Q45", "houston", "a3"),
    "2026simcmptx_sf5m1": ("2026cmptx_sf5m1", "Houston Einstein SF5", "houston", "a3"),
}
SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]


def matches(argv=None):
    a = [m for m in (argv if argv is not None else sys.argv[1:]) if m in MATCHES]
    return a or list(MATCHES)


def jload(p):
    return json.loads(Path(p).read_text())


def positions(m):
    return jload(TRUTH / m / "positions_truth.json")


def scoring(m):
    return jload(TRUTH / m / "scoring_truth.json")


def truth_events(sc):
    """Match start / auto end / teleop start / match end in VIDEO frames."""
    s0 = int(sc["first_source_frame"])
    return {k: int(v) - s0 for k, v in sc["events"].items()}


def steps_to_series(steps, n, s0=0):
    """[[source_frame, value], ...] change list -> per-video-frame array of length n (None -> nan)."""
    out = np.full(n, np.nan)
    st = sorted((int(f) - s0, v) for f, v in steps)
    for i, (f, v) in enumerate(st):
        f1 = st[i + 1][0] if i + 1 < len(st) else n
        a, b = max(f, 0), min(f1, n)
        if b > a:
            out[a:b] = np.nan if v is None else float(v)
    return out


def q(x, p):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(np.percentile(x, p)) if len(x) else float("nan")


def camera_from(d):
    from frc_vision_scout import field as F

    return F.Camera(np.array(d["rvec"], float), np.array(d["tvec"], float), float(d["fx"]), float(d["fy"]),
                    float(d["cx"]), float(d["cy"]), np.array(d["k"], float))
