"""throws_shown.py <out folder> [match ...]: before an event runs, from its camera fits alone: for how many frames in a row the field picture shows a typical throw of each alliance's human player (view_launches.throw_shown).
Under about 12 (FIELD_ENOUGH) hardly any throw is found, and that fuel goes to the robots. PYTHONPATH = the queue's code. Reads only."""
import os, statistics as S, sys
from pathlib import Path
O = Path(sys.argv[1]).resolve(); os.environ["FRC_OUT_DIR"] = str(O)
from frc_vision_scout import view_launches as V  # noqa: E402
from frc_vision_scout.field import load_calibration  # noqa: E402
from frc_vision_scout.layout import match_spec  # noqa: E402
M = sys.argv[2:] or sorted(p.parent.name for p in O.glob("2026*/calibration.json")); R = []
for m in M:
    try:
        spec = match_spec(m); one = V.one_camera(spec); pane = V.field_pane(spec, m) if one else V.Pane(left=3, right=1917, bottom=538, low=535)
        cam = V.field_camera(m) if one else V.FieldViewCamera(load_calibration(m).camera); R.append((m, one, *(V.throw_shown(cam, pane, a) for a in (0, 1))))
    except Exception as e: print(m, type(e).__name__, str(e)[:120])
if R:
    for a, k in (("red", 2), ("blue", 3)): x = [r[k] for r in R]; print(f"{O.parent.name} {a}: median {S.median(x):.1f} frames, {min(x):.1f} to {max(x):.1f}, {sum(v < V.FIELD_ENOUGH for v in x)} of {len(x)} matches under {V.FIELD_ENOUGH:.0f}; counted in the field camera alone: {sum(bool(r[1]) for r in R)}")
