"""A render job of the 2024 game: a list of moments (robots, joints, notes) through the fitted cameras of one broadcast.

    python y2024/build24.py --scenes y2024/stills_2024oncmp_f1m1.json --cameras y2024/cameras_2024oncmp_f1m1.json \
        --cad <field glb as the render machine sees it> --people <kit folder> --out <job folder>

Made like y2025/build25.py and drawn by the same renderer (baku_render.js). Notes go in as "movers".
"""
from __future__ import annotations

import argparse
import copy
import importlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "y2025")]
import field_model as FM  # noqa: E402
import people_kit  # noqa: E402
import robot_kit as RK  # noqa: E402
import synth_camera as SC  # noqa: E402
import venue as VN  # noqa: E402
import y2024.field24 as F24  # noqa: E402
from y2024.cad24 import MATRIX, RULES  # noqa: E402
from y2025.build25 import AWAY, GAP, HOLD, shifted  # noqa: E402
from y2025.robots25_parts import MATERIALS as PARTS  # noqa: E402

try:
    import y2024.robots24 as R24
except ImportError:                                                   # the field alone can be drawn before the robots exist
    R24 = None

LOOK = dict(exposure=-4.2, view_exposure={}, clear_ids=True, acrylic=dict(opacity=1.0, tint=[.72, .76, .83]), tag_gain=3.2)
# one entry a broadcast: the field picture's size, the end views' boxes, the hall's module (scene, LIGHTS, MATERIALS, and what it changes of LOOK), how bright the people are
SCREENS = {
    "oncmp2024": dict(field=dict(size=[1920, 540], window_y0=0), views={"red": dict(place=[5, 549], size=[950, 526]), "blue": dict(place=[965, 549], size=[950, 526])},
                      hall="venue24", dim=.32),
    "einstein2024": dict(field=dict(size=[1920, 520], window_y0=0), views={"red": dict(place=[956, 526], size=[956, 541]), "blue": dict(place=[17, 526], size=[930, 541])},
                         hall="venue24_einstein", dim=.32, lens="polynomial"),
}
SURFACES = sorted({m.format(al=al) for _, m in RULES for al in ("red", "blue")} | {"panel_white"})


# The three hall surfaces both seasons began with. Not venue25's own list: that one follows the 2025 Ontario hall and names pictures this season has not got.
HALL = {
    "hall_beige": dict(color=(0.33, 0.315, 0.255), rough=0.9, emission=7.0),
    "dark_floor": dict(color=(0.075, 0.075, 0.08), rough=0.45),
    "ramp_yellow": dict(color=(0.62, 0.44, 0.03), rough=0.55),
}


def camera_blocks(cams, screen="oncmp2024"):
    FIELD, VIEWS = SCREENS[screen]["field"], SCREENS[screen]["views"]
    full = cams["field"]
    plan = SC.pinhole_plan(full, supersample=1.3, out_size=tuple(FIELD["size"]))
    cam = dict(matrix_world=SC.blender_matrix_world(full).tolist(), pinhole=plan.to_dict(), cycles_polynomial=SC.cycles_polynomial(full, tuple(FIELD["size"])), fitted=full,
               fitted_from="the pipeline's calibration of this match", screen=dict(FIELD, fitted=full))
    if SCREENS[screen].get("lens"):                                  # drawn through the fitted fisheye itself: straight lines would need five times the pixels
        cam["lens"] = SCREENS[screen]["lens"]
    views = []
    for name, box in VIEWS.items():
        c = cams[name]
        (x0, y0), (w, h) = box["place"], box["size"]
        sq = c["fx"] / c["fy"]                                         # drawn with square pixels, then pressed to the view's own height
        c = shifted(c, x0, y0)
        c = dict(c, fy=c["fx"], cy=(c["cy"] + .5) * sq - .5)
        tall = round(h * sq)
        views.append(dict(name="view_" + name, place=[x0, y0], size=[w, h], matrix_world=SC.blender_matrix_world(c).tolist(), fitted=c, clip_start=.12,
                          drawn=[w, tall], lens=SC.cycles_polynomial(c, (w, tall))))
    return cam, views


def note_movers(tracks):
    """tracks: name -> (frames, places, quaternions)."""
    v, f = F24.note_mesh()
    return [dict(name=n, verts=v, faces=f, fmat=[0] * len(f), mats=["note"], flat=[], role="piece", frames=list(fr), loc=np.round(p, 4).tolist(), quat=np.round(q, 5).tolist(), size=1.0)
            for n, (fr, p, q) in tracks.items()]


def lying(rng, x, y, tilt=0.):
    a = rng.uniform(0, 2 * np.pi)
    return [x, y, F24.NOTE_T + tilt * F24.NOTE_R], F24.quat([0, 0, 1], [np.sin(tilt) * np.cos(a), np.sin(tilt) * np.sin(a), np.cos(tilt)])


def held(team, xyyaw, z, joints):
    """Place and turn of a note inside a robot."""
    j, at, ax = R24.HOLD[team]
    p, d = np.asarray(at, float), np.asarray(ax, float)
    if j:
        px, py, pz, _, ry, _ = joints[j]
        c, s = np.cos(ry), np.sin(ry)
        R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        p, d = R @ p + [px, py, pz], R @ d
    a = np.radians(xyyaw[2])
    Z = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    return Z @ p + [xyyaw[0], xyyaw[1], z], F24.quat([0, 0, 1], Z @ d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--cad", required=True, help="the field file's path on the machine that renders")
    ap.add_argument("--people", help="the folder of modelled people (people_kit.py)")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    spec, cams = json.loads(Path(a.scenes).read_text()), json.loads(Path(a.cameras).read_text())
    a.out.mkdir(parents=True, exist_ok=True)
    if a.people:
        people_kit.use(a.people)
    scenes = spec["scenes"]
    frames = [GAP * (i + 1) for i in range(len(scenes))]
    rng = np.random.default_rng(spec.get("seed", 1))
    bots = {f"{al[0].upper()}{i + 1}": R24.build(t) for al in ("red", "blue") for i, t in enumerate(spec["bar"][al])} if R24 else {}
    slot = {b["team"]: s for s, b in bots.items()}
    loc = {t: {j["name"]: j["loc"] for j in bots[s]["joints"]} for t, s in slot.items()}
    keys, truth, texts, notes = {}, [], {}, [[] for _ in scenes]
    for k, sc in enumerate(scenes):
        row = []
        for x, y, *t in sc.get("notes", []):
            notes[k].append(lying(rng, x, y, *t))
        for q in sc.get("flying", []):
            notes[k].append((q[:3], F24.quat([0, 0, 1], q[3:6])))
        for t, r in sc["robots"].items() if R24 else ():
            x, y, yaw = r["at"]
            z, pitch, roll = r.get("z", 0.), r.get("pitch", 0.), r.get("roll", 0.)
            J = R24.pose(t, r.get("lift", 0.), r.get("arm", 0.), r.get("intake", 0.), loc[t])
            if r.get("holds"):
                notes[k].append(held(t, r["at"], z, J))
            name = "robot_" + slot[t]
            for d in (-HOLD, HOLD):
                keys.setdefault(name, []).append([frames[k] + d, x, y, z, np.radians(yaw), np.radians(pitch), np.radians(roll)])
                for j, q in J.items():
                    keys.setdefault(f"{name}_{j}", []).append([frames[k] + d, *q])
            c, s = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))
            V = np.vstack([np.asarray(p["verts"]) for p in R24.posed(bots[slot[t]], J) if p["kind"] == "mesh"]) @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) + [x, y, z]
            uv = SC.project(cams["field"], V)
            row.append(dict(slot=slot[t], team=t, alliance=bots[slot[t]]["alliance"], x=x, y=y, yaw=float(np.radians(yaw)), lift_m=r.get("lift", 0.), arm_deg=r.get("arm", 0.),
                            intake_deg=r.get("intake", 0.), holds=r.get("holds"), bumper_uv=SC.project(cams["field"], [[x, y, z + .10]])[0].tolist(),
                            box_amodal=[float(v) for v in (*np.nanmin(uv, 0), *np.nanmax(uv, 0))]))
        truth.append(dict(index=k, video_time=sc["t"], robots=row))
        for al in ("red", "blue"):
            for side in (1, -1):
                texts.setdefault(f"{al}_timer_{side}", {})[str(frames[k])] = sc["wall_clock"]
    tracks = {}
    for i in range(max(map(len, notes), default=0)):
        fr, p, q = [], [], []
        for k, f in enumerate(frames):
            at, turn = notes[k][i] if i < len(notes[k]) else (AWAY, [1, 0, 0, 0])
            for d in (-HOLD, HOLD):
                fr.append(f + d)
                p.append(at)
                q.append(turn)
        tracks[f"note_{i}"] = (fr, p, q)
    write_job(a, spec, cams, bots, keys, note_movers(tracks), frames, [round(sc["t"] * 30) for sc in scenes], truth, texts, [dict(sc["bar"], t=sc["t"]) for sc in scenes])


def write_job(a, spec, cams, bots, keys, moving, frames, source, truth, texts, bar, clock=None):
    """job.json and truth3d.json: the hall, the field and its cameras round the given robots and pieces."""
    teams = spec["teams"]
    screen = SCREENS[spec["layout"]]
    V24 = importlib.import_module(f"y2024.{screen['hall']}")
    if spec["layout"] == "oncmp2024" and clock and bots:
        from y2024.action24 import sightlines
        clock = sightlines(clock, truth, bar)
    static = F24.scene(a.out, teams) + V24.scene(teams, spec.get("seed", 1), clock)
    movers = [s for s in static if s["kind"] == "mover"] + moving
    static = [s for s in static if s["kind"] != "mover"]
    cam, views = camera_blocks(cams, spec["layout"])
    mats = copy.deepcopy({**FM.MATERIALS, **RK.MATERIALS, **VN.MATERIALS, **HALL, **PARTS, **F24.MATERIALS, **V24.MATERIALS, **(R24.MATERIALS if R24 else {})})
    mats["floor24"].update(weave_map=F24.carpet_map(a.out / "surfaces" / "floor.png"), pile=.29, depth=.0024, sheen=.014, occlusion=[.12, .55])
    mats.update(V24.field_materials(a.out, static, spec.get("seed", 1)) if hasattr(V24, "field_materials") else getattr(V24, "FIELD_MATERIALS", {}))
    if spec["layout"] == "oncmp2024" and R24:
        V24.robot_surfaces(mats)
        # Keep the shaded chassis legible under pools of overhead light.
        for name in ("rb_silver", "rb_bright", "rb_brushed", "rb_satin"):
            mats[name]["emission"] = mats[name].get("emission", 0.) + .94
        for name in ("rb_pad_red", "rb_pad_fold", "rb_pad_claret", "rb_pad_blue", "rb_pad_navy"):
            mats[name]["emission"] = .95
    for m, q in spec.get("materials", {}).items():
        mats[m] = {**mats.get(m, {}), **q}
    order = ["R1", "R2", "R3", "B1", "B2", "B3"] if bots else []
    ids = {f"robot_{s}": [round(v, 4) for v in c] for s, c in zip(order, ([1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]))}
    job = dict(match=spec["match"], simulated=True, year=2024, fps=30, layout=spec["layout"], blender_frames=frames, source_frames=source,
               camera=cam, views=views, materials=mats, lights=V24.LIGHTS, world=dict(color=[.02, .02, .025], strength=.5), event_look={**LOOK, **getattr(V24, "LOOK", {}), **spec.get("look", {})},
               cad=dict(path=a.cad, matrix=MATRIX, split_x=F24.CX, recolor=[], rules=[[f"^mat~{m}~", None if m == "tape_white" and getattr(V24, "OMIT_MID_LINE", False) else m] for m in SURFACES]),          # surfaces of cad24.py
               static=static, movers=movers, floor_balls=dict(r=.075, mat="fuel", points=[[0, 0, -30.]], gone_at=[None], tracks={}), flight_balls=[], visible={},
               robots=[dict(name=f"robot_{s}", team=bots[s]["team"], alliance=bots[s]["alliance"], parts=bots[s]["parts"], joints=bots[s]["joints"], slot=s, id=i + 1)
                       for i, s in enumerate(order)],
               keys=keys, id_colors=ids, dynamic_text=texts, overlay=dict(bar=bar, teams=spec["bar"], names=spec["names"]))
    if a.people:
        print("people", people_kit.finish(job, a.out, dict(gain=getattr(V24, "GAIN", .95), dim=getattr(V24, "DIM", screen["dim"]))))
        if hasattr(V24, "people_light"):
            V24.people_light(job)
    (a.out / "job.json").write_text(json.dumps(job))
    (a.out / "truth3d.json").write_text(json.dumps(dict(match=spec["match"], simulated=True, frames=truth), indent=1))
    print(f"{len(static)} still objects, {len(movers)} moving pieces, field plan {cam['pinhole']['width']} x {cam['pinhole']['height']},",
          "views", [(v['name'], v['lens']['render_size'], round(v['lens']['polynomial_max_error_px'], 2)) for v in views], (a.out / "job.json").stat().st_size // 1000000, "MB")


if __name__ == "__main__":
    main()
