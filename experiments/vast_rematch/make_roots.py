"""make_roots.py <lanes.json> <folder for the lanes>: one season-queue folder per lane, ready for run_lanes.py. On the rented machine.

A lane is one season queue (frc_vision_scout.season_queue) with its own data, state and lock: several lanes share the card and the
processor. The matches of an event stay in one lane, in schedule order, because a match is compared with the photos of the matches
before it. Run again after a change of lanes.json: finished matches stay finished.

lanes.json: {"common": {queue settings}, "env": {...}, "lanes": [{"name": "ontor", "detector": "robot_pose.pt" (default),
  "events": [queue entries, docs/season-queue.md], "queue": {settings of this lane}, "code": folder in the kit, default "code"}]}. {kit} and {base} are replaced in every text.
"""
import json
import os
import sys
from pathlib import Path

BASE = Path(os.environ.get("FVS_BASE", "/root/fvs"))
KIT = BASE / "kit"
VENV = BASE / "venv"

# the PC's queue.json, with this machine's places
# FRC_VIEWS_TRACKER and FRC_HEADINGS are the code's defaults since 22 Dec 2026, and so is FRC_FUEL_FROM_VIEWS; the first two stay
# named here for kits with older code
ENV = {"PATH": f"{VENV}/bin:/usr/local/bin:/usr/bin:/bin", "VIRTUAL_ENV": f"{VENV}", "PYTHONPATH": f"{KIT}/code/src",
       "OMP_NUM_THREADS": 2, "MKL_NUM_THREADS": 2, "OPENBLAS_NUM_THREADS": 2, "YOLO_OFFLINE": 1, "HF_HOME": f"{BASE}/hf",
       "HF_HUB_OFFLINE": 1, "TRANSFORMERS_OFFLINE": 1, "USE_HUB_KERNELS": "NO", "FRC_NAS_DIR": f"{BASE}/videos",
       "FRC_VIEWS_TRACKER": 1, "FRC_MATCHER_MODEL": f"{KIT}/models/v2_a", "FRC_MATCHER_CKPT": "ckpt_step001000_raw.pt",
       "FRC_MATCHER_GATE": f"{KIT}/models/gate_model.npz", "FRC_MATCHER_BASE_LIBRARY": f"{KIT}/models/base_library",
       "FRC_IDENTITY_ADAPTER": f"{KIT}/models/ft_legible_r8_ckpt_step003200.pt", "FRC_IDENTITY_ENDVIEW": 1,
       "FRC_IDENTITY_MARGIN": 10, "FRC_HEADINGS": 1,      # weights and fronts: the code's own names, in the lane's models folder
       "FRC_GPU_SHARED": 1,       # several lanes on one card (gpu_share.py)
       "FRC_STAGE_LIMIT": 4,      # a stage that hangs is stopped at four times its usual time, at least ten minutes (stage_limit.py)
       "FRC_KEEP_SIGHTINGS": 1,   # ball sightings stay with the results (shots_detect.KEPT_FILE)
       "FRC_IDENTITY_SMALL": f"{KIT}/models/small_reader.pt", "FRC_IDENTITY_WEAK": "0", "FRC_IDENTITY_LONE_READ": 1,      # the number reader and its rules, as on the PC
       "FRC_DETECT_LAYOUT_WEIGHTS": "require", "FRC_KEEP_CROPS": 1, "FRC_BALLS_EARLY": 1,
       "FRC_READ_AHEAD": 2,       # the card reads the next match while this one is in the tracker
       "MALLOC_ARENA_MAX": 2, "MALLOC_MMAP_THRESHOLD_": 4 << 20, "MALLOC_TRIM_THRESHOLD_": 64 << 20}      # freed memory goes back to the machine, as on the home PC
# nobody else uses the machine: no games, no kernel log in a container, a load average that is the whole host's, no rests
QUEUE = {"python": f"{VENV}/bin/python", "game_pattern": "[n]o-games-on-this-machine", "kernel_log": False, "min_free_gb": 3.0,
         "load_max": 1e6, "load_resume": 1e6, "min_mem_gb": 1.5, "max_temp_c": 200.0, "hold_max_s": 3600, "gpu_pause_s": 0,
         "overlap": True, "overlap_group": 12, "workers": 2, "threads_per_worker": 2, "wait_poll_s": 5}


def fill(x):
    if isinstance(x, str):
        return x.replace("{kit}", str(KIT)).replace("{base}", str(BASE))
    if isinstance(x, list):
        return [fill(v) for v in x]
    return {k: fill(v) for k, v in x.items()} if isinstance(x, dict) else x


def main(spec: str, to: str) -> None:
    s = fill(json.loads(Path(spec).read_text()))
    for lane in s["lanes"]:
        root = Path(to) / lane["name"]
        (root / "data" / "work" / "models").mkdir(parents=True, exist_ok=True)
        # the pipeline reads robot_pose.pt and, for its layouts, robot_pose_cmp2026.pt from the lane's own models folder
        for name, src in (("robot_pose.pt", lane.get("detector", "robot_pose.pt")), ("robot_pose_cmp2026.pt", "robot_pose_cmp2026.pt"), ("headings", "headings")):
            p = root / "data" / "work" / "models" / name
            p.unlink(missing_ok=True)
            p.symlink_to(KIT / "models" / src)
        q = {**QUEUE, **s.get("common", {}), **lane.get("queue", {}), "lock": str(root / "gpu-lock"),
             "env": {**ENV, "PYTHONPATH": f"{KIT}/{lane.get('code', 'code')}/src", **s.get("env", {}), **lane.get("env", {})}, "events": lane["events"]}
        (root / "queue.json").write_text(json.dumps(q, indent=1))
        print(lane["name"], sum(len(e["matches"]) for e in lane["events"]), "matches")


if __name__ == "__main__":
    main(*sys.argv[1:3])
