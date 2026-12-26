"""A render job of the 2025 game: a list of moments (robots, joints, pieces) through the fitted cameras of one broadcast.

    python y2025/build25.py --scenes y2025/stills_2025oncmp_f1m1.json --cameras <cameras.json> --cages <cages.json> \
        --cad <field glb as the render machine sees it> --people <kit folder> --out <job folder>

Stills: each scene is held still around its own frame, so nothing blurs. clip25.py makes moving pictures with the same parts. The renderer (baku_render.js) is the one
the 2026 matches use, unchanged: coral, algae and the hanging cages go in as "movers".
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
sys.path[:0] = [str(HERE), str(HERE.parent)]
import field25 as F25  # noqa: E402
import robots25 as R25  # noqa: E402
import venue25 as V25  # noqa: E402
import field_model as FM  # noqa: E402
import people_kit  # noqa: E402
import robot_kit as RK  # noqa: E402
import synth_camera as SC  # noqa: E402
import venue as VN  # noqa: E402

GAP, HOLD = 12, 4                                                    # blender frames between two stills, and how long each stands
AWAY = [0., 0., -40.]
FIELD = dict(size=[1920, 634], window_y0=90)
VIEWS = {"red": dict(place=[0, 646], size=[955, 434]), "blue": dict(place=[970, 646], size=[950, 434])}
LOOK = dict(exposure=-4.2, view_exposure={}, clear_ids=True, acrylic=dict(opacity=1.0, tint=[.72, .76, .83]), tag_gain=4.2)
LENS = None                                                         # "polynomial": the field camera drawn through its own fisheye
SCREENS = {                                                         # another broadcast: its field picture, end views, hall module and robots
    "einstein2025": dict(field=dict(size=[1920, 725], window_y0=0), hall="venue25_einstein", lens="polynomial",
                         views={"blue": dict(place=[0, 735], size=[953, 345]), "red": dict(place=[964, 735], size=[956, 345]), "blue_late": dict(place=[0, 735], size=[565, 345]),
                                "red_late": dict(place=[1360, 735], size=[560, 345]), "mid_late": dict(place=[576, 735], size=[773, 345])}),
}


def screen(name):
    """Turn this module to another broadcast's screen and hall (the Ontario final's is the one it starts with)."""
    global FIELD, VIEWS, V25, LOOK, LENS
    s = SCREENS.get(name)
    if s:
        FIELD, VIEWS, V25 = s["field"], s["views"], importlib.import_module(s["hall"])
        LOOK = {**LOOK, **getattr(V25, "LOOK", {})}
        LENS = s.get("lens")


def robots(name):
    """Another match's machines: a module beside robots25.py with the same interface."""
    global R25
    if name:
        R25 = importlib.import_module(name)
    return R25


def shifted(cam, dx, dy):
    return dict(cam, cx=cam["cx"] - dx, cy=cam["cy"] - dy)


def camera_blocks(cams):
    full = cams["field"]
    window = shifted(full, 0, FIELD["window_y0"])
    plan = SC.pinhole_plan(full, supersample=1.3, out_size=tuple(FIELD["size"]))
    cam = dict(matrix_world=SC.blender_matrix_world(full).tolist(), pinhole=plan.to_dict(), cycles_polynomial=SC.cycles_polynomial(window, tuple(FIELD["size"])), fitted=window,
               fitted_from="tags, reefs and barge of the broadcast's median picture", screen=dict(FIELD, fitted=full))
    if LENS:
        cam["lens"] = LENS
    views = []
    for name in ("red", "blue", "red_late", "blue_late", "mid_late"):
        c = cams.get(name)
        if c is None:
            continue
        box = VIEWS.get(name) or VIEWS[name.split("_")[0]]
        (x0, y0), (w, h) = box["place"], box["size"]
        sq = c["fx"] / c["fy"]                                         # drawn with square pixels, then pressed to the view's own height
        c = shifted(c, x0, y0)
        c = dict(c, fy=c["fx"], cy=(c["cy"] + .5) * sq - .5)
        tall = round(h * sq)
        views.append(dict(name="view_" + name, place=[x0, y0], size=[w, h], matrix_world=SC.blender_matrix_world(c).tolist(), fitted=c, clip_start=.95 if name.endswith("_late") else .62, hide="^barge_(back|rail)",
                          drawn=[w, tall], lens=SC.cycles_polynomial(c, (w, tall))))
    return cam, views


class Pieces:
    """Rigid things with a place per scene: coral, algae, cages. Every thing exists in every scene, out of sight when not used."""

    def __init__(self, n):
        self.n, self.items = n, {}

    def add(self, kind, scene, loc, quat):
        rows = self.items.setdefault(kind, [[] for _ in range(self.n)])
        rows[scene].append((np.round(np.asarray(loc, float), 4).tolist(), np.round(np.asarray(quat, float), 5).tolist()))

    def movers(self, shapes, frames):
        out = []
        for kind, rows in self.items.items():
            s = shapes[kind]
            for i in range(max(map(len, rows))):
                bf, loc, qu = [], [], []
                for k, f in enumerate(frames):
                    p, q = rows[k][i] if i < len(rows[k]) else (AWAY, [1, 0, 0, 0])
                    for d in (-HOLD, HOLD):
                        bf.append(f + d)
                        loc.append(p)
                        qu.append(q)
                out.append(dict(name=f"{kind}_{i}", verts=s["verts"], faces=s["faces"], fmat=s["fmat"], mats=s["mats"], flat=[], role="piece",
                                frames=bf, loc=loc, quat=qu, size=1.0, **({"uv": s["uv"]} if "uv" in s else {})))
        return out


def shapes(cages):
    v, f, m = F25.tube_mesh()
    bv, bf, uv = F25.ball_mesh()
    out = dict(coral=dict(verts=v, faces=f, fmat=m, mats=["coral", "coral_in"]), algae=dict(verts=bv, faces=bf, fmat=[0] * len(bf), mats=["algae"], uv=uv))
    for i, c in enumerate(cages):
        reach = 1.60 - c["drop_top"]                                    # the anchor under the truss; the cage's own top hangs below it
        cv, cf = F25.chain_mesh(reach - .01)
        V = cv + (np.array(c["verts"]) - [0, 0, reach]).round(4).tolist()
        n = len(cv)
        F = cf + [[n + q for q in t] for t in c["faces"]]
        out[f"cage{i}"] = dict(verts=V, faces=F, fmat=[0] * len(cf) + [1] * len(c["faces"]), mats=["chain", f"cage_{c['alliance']}"])
    return out


def place_scene(P, k, sc, cages, rng):
    for al in ("red", "blue"):
        for level in (2, 3, 4):
            for n in sc["reef"][al].get(f"L{level}", []):
                p, ax = F25.node(al, n, level)
                P.add("coral", k, p, F25.quat([1, 0, 0], ax))
        for n in range(sc["reef"][al].get("L1", 0)):                    # lying in the trough
            a = rng.uniform(0, 2 * np.pi)
            c = F25.REEF[al] + .69 * np.array([np.cos(a), np.sin(a)])
            P.add("coral", k, [*c, .565], F25.quat([1, 0, 0], [-np.sin(a), np.cos(a), .05]))
        for i in sc["reef"][al].get("algae", []):
            P.add("algae", k, F25.reef_algae(al)[i], turned(rng))
    for i in sc.get("staged", []):
        x, y = F25.staged()[i]
        P.add("coral", k, [x, y, F25.CORAL_L / 2], F25.quat([1, 0, 0], [0, 0, 1]))
        P.add("algae", k, [x, y, F25.CORAL_L + F25.ALGAE_R - .012], turned(rng))
    for x, y, yaw in sc.get("coral", []):
        a = np.radians(yaw)
        P.add("coral", k, [x, y, F25.CORAL_R], F25.quat([1, 0, 0], [np.cos(a), np.sin(a), 0]))
    for x, y in sc.get("algae", []):
        P.add("algae", k, [x, y, F25.ALGAE_R], turned(rng))
    for x, y, z in sc.get("net", []):
        P.add("algae", k, [x, y, z], turned(rng))
    for i, c in enumerate(cages):                                       # cages hang from their anchors; swing: degrees along x and y
        sx, sy = np.radians(sc.get("swing", {}).get(str(i), [0, 0]))
        q1, q2 = np.array([np.cos(sy / 2), np.sin(sy / 2), 0, 0]), np.array([np.cos(sx / 2), 0, -np.sin(sx / 2), 0])
        a, b = q1, q2
        P.add(f"cage{i}", k, [*c["at"], 1.60], [a[0] * b[0] - a[1:] @ b[1:], *(a[0] * b[1:] + b[0] * a[1:] + np.cross(a[1:], b[1:]))])
    for y0 in (.02, F25.W + .0):                                        # what the feeders have put on the chutes
        for x0 in (.55, F25.L - .55):
            for j in range(3):
                s = 1 if y0 < 1 else -1
                t = 1 if x0 < 2 else -1
                at = np.array([x0 + t * (.05 - .23 * j + rng.uniform(-.04, .04)), y0 + s * (.52 + .32 * j * 0 + .17 * j), 1.055])
                P.add("coral", k, at, F25.quat([1, 0, 0], [-t * .81, s * .59, 0]))


def turned(rng):
    q = rng.normal(size=4)
    q[1:3] *= .45
    return q / np.linalg.norm(q)


def held(P, k, team, xyyaw, z, joints, kind):
    """A piece in a robot's claw."""
    j, at, ax = R25.HOLD[team]
    px, py, pz, _, ry, _ = joints[j]
    c, s = np.cos(ry), np.sin(ry)
    R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    p, d = R @ at + [px, py, pz], R @ np.asarray(ax, float)
    a = np.radians(xyyaw[2])
    Z = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    if kind == "algae":
        p = p + d * (F25.ALGAE_R - .05)
    P.add(kind, k, Z @ p + [xyyaw[0], xyyaw[1], z], F25.quat([1, 0, 0], Z @ d))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenes", required=True)
    ap.add_argument("--cameras", required=True)
    ap.add_argument("--cages", required=True)
    ap.add_argument("--cad", required=True, help="the field file's path on the machine that renders")
    ap.add_argument("--people", help="the folder of modelled people (people_kit.py)")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    spec = json.loads(Path(a.scenes).read_text())
    cams = json.loads(Path(a.cameras).read_text())
    screen(spec["layout"])
    robots(spec.get("robots_from"))
    a.out.mkdir(parents=True, exist_ok=True)
    if a.people:
        people_kit.use(a.people)
    teams, scenes = spec["teams"], spec["scenes"]
    frames = [GAP * (i + 1) for i in range(len(scenes))]
    cages = json.loads(Path(a.cages).read_text())
    for c, top in zip(cages, spec["cage_tops"]):
        c["drop_top"] = top
    rng = np.random.default_rng(spec.get("seed", 1))
    P = Pieces(len(scenes))
    bots = {f"{al[0].upper()}{i + 1}": R25.build(t) for al in ("red", "blue") for i, t in enumerate(spec["bar"][al])}
    slot = {b["team"]: s for s, b in bots.items()}
    loc = {t: {j["name"]: j["loc"] for j in bots[s]["joints"]} for t, s in slot.items()}
    keys, truth, texts = {}, [], {}
    for k, sc in enumerate(scenes):
        place_scene(P, k, sc, cages, rng)
        row = []
        for t, r in sc["robots"].items():
            x, y, yaw = r["at"]
            z, pitch, roll = r.get("z", 0.), r.get("pitch", 0.), r.get("roll", 0.)
            J = R25.pose(t, r.get("lift", 0.), r.get("arm", 0.), r.get("intake", 0.), loc[t])
            if r.get("holds"):
                held(P, k, t, r["at"], z, J, r["holds"])
            name = "robot_" + slot[t]
            for d in (-HOLD, HOLD):
                keys.setdefault(name, []).append([frames[k] + d, x, y, z, np.radians(yaw), np.radians(pitch), np.radians(roll)])
                for j, q in J.items():
                    keys.setdefault(f"{name}_{j}", []).append([frames[k] + d, *q])
            c, s = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))
            V = np.vstack([np.asarray(p["verts"]) for p in R25.posed(bots[slot[t]], J) if p["kind"] == "mesh"]) @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) + [x, y, z]
            uv = SC.project(shifted(cams["field"], 0, FIELD["window_y0"]), V)
            row.append(dict(slot=slot[t], team=t, alliance=bots[slot[t]]["alliance"], x=x, y=y, yaw=float(np.radians(yaw)), lift_m=r.get("lift", 0.), arm_deg=r.get("arm", 0.),
                            intake_deg=r.get("intake", 0.), holds=r.get("holds"), bumper_uv=SC.project(shifted(cams["field"], 0, FIELD["window_y0"]), [[x, y, z + .10]])[0].tolist(),
                            box_amodal=[float(v) for v in (*np.nanmin(uv, 0), *np.nanmax(uv, 0))]))
        truth.append(dict(index=k, video_time=sc["t"], robots=row))
        for al in ("red", "blue"):
            for side in (1, -1):
                texts.setdefault(f"{al}_timer_{side}", {})[str(frames[k])] = sc["wall_clock"]
    write_job(a, spec, cams, bots, keys, P.movers(shapes(cages), frames), frames, [round(sc["t"] * 30) for sc in scenes], truth, texts,
              [dict(sc["bar"], t=sc["t"]) for sc in scenes])


def write_job(a, spec, cams, bots, keys, moving, frames, source, truth, texts, bar, clock=None):
    """job.json and truth3d.json: the hall, the field and its cameras round the given robots and pieces."""
    teams = spec["teams"]
    F25.plate_map(a.out / "tags" / "plate.png")
    static = F25.scene(a.out / "tags", teams) + V25.scene(teams, spec.get("seed", 1), clock)
    movers = [s for s in static if s["kind"] == "mover"] + moving
    static = [s for s in static if s["kind"] != "mover"]
    cam, views = camera_blocks(cams)
    mats = copy.deepcopy({**FM.MATERIALS, **RK.MATERIALS, **VN.MATERIALS, **V25.MATERIALS, **R25.MATERIALS, **F25.MATERIALS})
    mats["floor25"].update(weave_map=F25.carpet_map(a.out / "surfaces" / "floor.png"), pile=.17, depth=.0016, sheen=.02, occlusion=[.12, .55])
    F25.algae_map(a.out / "surfaces" / "algae.png")
    mats.update(V25.field_materials(a.out, static, spec.get("seed", 1)) if hasattr(V25, "field_materials") else getattr(V25, "FIELD_MATERIALS", {}))
    for m, q in spec.get("materials", {}).items():
        mats[m] = {**mats.get(m, {}), **q}
    order = ["R1", "R2", "R3", "B1", "B2", "B3"]
    ids = {f"robot_{s}": [round(v, 4) for v in c] for s, c in zip(order, ([1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]))}
    job = dict(match=spec["match"], simulated=True, year=2025, fps=30, layout=spec["layout"], blender_frames=frames, source_frames=source,
               camera=cam, views=views, materials=mats, lights=V25.LIGHTS, world=dict(color=[.02, .02, .025], strength=.6), event_look={**LOOK, **spec.get("look", {})},
               cad=dict(path=a.cad, matrix=[[1, 0, 0, 8.774], [0, 0, -1, 4.026], [0, 1, 0, 0], [0, 0, 0, 1]], split_x=8.774, recolor=[],
                        rules=[["^mat~barge_net~", None], ["^mat~polycarb~GE-25306", "reef_clear"], ["^mat~diamond_plate~", None], *([f"^mat~{m}~", m] for m in sorted(CAD_SURFACES))]),   # surfaces of cad25.py
               static=static, movers=movers, floor_balls=dict(r=.075, mat="fuel", points=[[0, 0, -30.]], gone_at=[None], tracks={}), flight_balls=[], visible={},
               robots=[dict(name=f"robot_{s}", team=bots[s]["team"], alliance=bots[s]["alliance"], parts=bots[s]["parts"], joints=bots[s]["joints"], slot=s, id=i + 1)
                       for i, s in enumerate(order)],
               keys=keys, id_colors=ids, dynamic_text=texts, overlay=dict(bar=bar, teams=spec["bar"], title=spec["title"], names=spec["names"]))
    if a.people:
        print("people", people_kit.finish(job, a.out, dict(gain=getattr(V25, "GAIN", .95), dim=getattr(V25, "DIM", .30))))
        if hasattr(V25, "people_light"):
            V25.people_light(job)
    (a.out / "job.json").write_text(json.dumps(job))
    (a.out / "truth3d.json").write_text(json.dumps(dict(match=spec["match"], simulated=True, frames=truth), indent=1))
    print(f"{len(static)} still objects, {len(movers)} moving pieces, field plan {cam['pinhole']['width']} x {cam['pinhole']['height']},",
          "views", [(v['name'], v['lens']['render_size'], round(v['lens']['polynomial_max_error_px'], 2)) for v in views], (a.out / "job.json").stat().st_size // 1000000, "MB")


CAD_SURFACES = {"barge_clear", "barge_vinyl", "barge_face", "polycarb", "barge_blue", "barge_red", "barge_net", "rib_blue", "rib_red", "reef_purple", "reef_red", "reef_blue",
                "hdpe_black", "cable_cover", "diamond_plate", "fence_black", "seam_tape", "tape_blue", "tape_red", "truss_alu", "rail_alu"}

if __name__ == "__main__":
    main()
