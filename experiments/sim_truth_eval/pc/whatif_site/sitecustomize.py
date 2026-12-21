"""Experiment 86, WHAT-IF only. Put on PYTHONPATH with X86_TRUE_END_POSE=1 and the identify stage's two end-camera
poses (identity_endview.detect_and_pose) are replaced by the package's TRUE view cameras, taken from the run folder's
view_cameras.json as written by trueviews86.py ("source": "truth"). Only for matches whose alliance views sit at the
split layout's rectangles (the only ones the identify stage reads). Truth goes INTO the pipeline here: every result
of such a run is labelled what-if. Never on the path of the main run."""
import os

if os.environ.get("X86_TRUE_END_POSE") == "1":
    try:
        import json

        from frc_vision_scout import config as _cfg
        from frc_vision_scout import identity_endview as _EV

        _orig = _EV.detect_and_pose

        def _patched(match_id, *a, **k):
            out = list(_orig(match_id, *a, **k))
            p = _cfg.out_dir(match_id) / "view_cameras.json"
            if p.exists():
                vc = json.loads(p.read_text())
                if {v: tuple(r) for v, r in (vc.get("views") or {}).items()} == dict(_EV.VIEWS):
                    for v in _EV.VIEWS:
                        c = (vc.get("cameras") or {}).get(v) or {}
                        if c.get("ok") and c.get("source") == "truth":
                            was = out[2].get(v) or {}
                            out[2][v] = {"ok": True, "rms_px": c.get("rms_px"), "K": c["K"], "dist": c["dist"], "rvec": c["rvec"],
                                         "tvec": c["tvec"], "camera_xyz_m": c.get("camera_xyz_m"), "focal_px": c.get("focal_px"),
                                         "tags": [], "n_points": 0, "tags_seen": was.get("tags_seen"), "source": "truth (what-if)",
                                         "pipeline_fit": {kk: was.get(kk) for kk in ("ok", "why", "rms_px", "camera_xyz_m")}}
            return tuple(out)

        _EV.detect_and_pose = _patched
    except Exception as e:   # never break a run silently: say so
        import sys
        print(f"exp86 what-if sitecustomize failed: {e!r}", file=sys.stderr)
