"""Build a render job for a simulated match: scene, camera, robot and ball motion, and the 3D truth.

    uv run python experiments/synthetic/build_job.py --match 2026onwat_qm22 --stills 24 --out data/work/synth_20261212/spike1
    uv run python experiments/synthetic/build_job.py --match 2026onwat_qm22 --clip 1500:1800 --out .../clip1

Everything game-specific is here, taken from frc_vision_scout.field_geometry (REBUILT); the Blender script
(blender_render.py) only draws what job.json lists and knows nothing about the game. A new game needs a new
`field_scene()` and nothing else in the render path.

Reads (never writes) data/out/<match>/calibration.json (the fitted broadcast camera; --calibration reads one kept
elsewhere) and
data/dashboard/<match>/{frames,meta}.json (tracked robot positions and detected launches of the real match), so the
simulated robots drive real paths. Headings are invented (robots face the way they drive), as are robot shapes and
floor balls; whatever is rendered is written as the truth.

Writes into --out: job.json (for Blender), truth3d.json, tags/tag<ID>.png.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import bar_clean  # noqa: E402
import field_model as FM  # noqa: E402
import contact_sim as CS  # noqa: E402
import fuel_sim as FS
import ride_sim as RS  # noqa: E402
import robot_kit as RK
import shot_plan as SP  # noqa: E402
import shot_sim as SS  # noqa: E402
import field_art as FA  # noqa: E402
import venue as VN  # noqa: E402
import hub_cams as HC  # noqa: E402
import broadcast as BC  # noqa: E402

# hand-built parts that stay when the field structures come from the CAD: the floor and its lines, the tag pictures
# (the CAD's tags are blank plates), the alliance wall's signs and lights and the fuel waiting in the outposts
CAD_KEEP = re.compile(r"carpet|centre_line|start_line|human_line|fuel_guide|tag\d+|hub_sign|outpost_fuel")
# The CAD carries flat colours only. Part name -> one of this job's materials ({al}: the alliance whose half of the
# field the part stands in), chosen by Claude against the Waterloo picture: the hub's top is lit in alliance colour,
# its net and funnel are close to invisible.
CAD_RULES = [[r"Hub Net \(Aesthetic\)", None],                    # drawn by field_model.hub_net_panels instead
             [r"Driver Station Acrylic", "station_clear"],
             [r"Hub Funnel Side", "polycarb"],
             [r"Hub (Side|Rear|Front) Diffuser", "{al}_glow"],          # the hub's lights: on while that hub is active
             [r"Hub Roof Panel", "{al}_lit"],
             [r"Hub Ramp, (Large|Small)|Hub Internal Wall|Hub Funnel Base", "{al}_inner"]]   # seen down the funnel
# CAD colour -> this job's material: the CAD's pure red and blue become the reds and blues matched to the picture
CAD_RECOLOR = [[[1.0, 0.0, 0.0], "red"], [[0.0, 0.0, 1.0], "blue"]]
import synth_camera as SC  # noqa: E402
from frc_vision_scout import field_geometry as G  # noqa: E402

IN = G.IN
L, W = G.FIELD_LENGTH, G.FIELD_WIDTH
BALL_R = 5.91 * IN / 2          # FUEL diameter 5.91 in (game manual)
BUMPER_H = 0.10                 # height the pipeline maps bumper points at (track.BUMPER_H)
G_ACC = 9.81

# name -> colour (linear RGB), roughness, metallic, alpha, emission strength
MATERIALS = {
    "carpet": dict(color=(0.045, 0.045, 0.05), rough=0.95),
    "tape_white": dict(color=(0.8, 0.8, 0.8), rough=0.6),
    "tape_red": dict(color=(0.6, 0.02, 0.02), rough=0.6),
    "tape_blue": dict(color=(0.02, 0.06, 0.6), rough=0.6),
    "aluminium": dict(color=(0.6, 0.6, 0.62), rough=0.35, metallic=0.9),
    "polycarb": dict(color=(0.75, 0.8, 0.85), rough=0.1, alpha=0.18),
    "black": dict(color=(0.01, 0.01, 0.01), rough=0.6),
    "dark": dict(color=(0.03, 0.03, 0.035), rough=0.5),
    "red": dict(color=(0.55, 0.02, 0.02), rough=0.5),
    "blue": dict(color=(0.02, 0.07, 0.55), rough=0.5),
    "red_clear": dict(color=(0.7, 0.05, 0.05), rough=0.2, alpha=0.45),
    "blue_clear": dict(color=(0.05, 0.12, 0.7), rough=0.2, alpha=0.45),
    "bumper_red": dict(color=(0.6, 0.015, 0.02), rough=0.8),
    "bumper_blue": dict(color=(0.015, 0.05, 0.5), rough=0.8),
    "number": dict(color=(0.9, 0.9, 0.9), rough=0.7, emission=0.15),
    "fuel": dict(color=(0.85, 0.6, 0.02), rough=0.7),
    "white_panel": dict(color=(0.85, 0.85, 0.85), rough=0.5),
    "gym_floor": dict(color=(0.42, 0.33, 0.2), rough=0.5),
    "mat": dict(color=(0.02, 0.02, 0.02), rough=0.9),
    "wall": dict(color=(0.02, 0.02, 0.025), rough=0.9),
    "crowd": dict(color=(0.2, 0.2, 0.2), rough=0.9, crowd=True),
    "table": dict(color=(0.01, 0.01, 0.012), rough=0.8),
    "silver": dict(color=(0.5, 0.5, 0.52), rough=0.4, metallic=0.8),
    "poly_grey": dict(color=(0.3, 0.3, 0.32), rough=0.2, alpha=0.5),
    "accent_green": dict(color=(0.05, 0.4, 0.08), rough=0.5),
    "accent_orange": dict(color=(0.7, 0.25, 0.02), rough=0.5),
    "accent_purple": dict(color=(0.25, 0.05, 0.45), rough=0.5),
}


def box(name, cx, cy, z0, sx, sy, sz, mat, yaw=0.0, role="field"):
    return dict(kind="box", name=name, loc=[cx, cy, z0 + sz / 2], size=[sx, sy, sz], yaw=yaw, mat=mat, role=role)


def write_tag_png(tag_id: int, folder: Path, cell: int = 16) -> str:
    """36h11 tag image as printed: 8x8-cell marker with a one-cell white border (8.125 in outside, 6.5 in black)."""
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    m = cv2.aruco.generateImageMarker(d, tag_id, 8 * cell, borderBits=1)
    img = np.full((10 * cell, 10 * cell), 255, np.uint8)
    img[cell:9 * cell, cell:9 * cell] = m
    p = folder / f"tag{tag_id}.png"
    cv2.imwrite(str(p), img)
    return p.name


def field_scene(tag_dir: Path) -> list[dict]:
    """REBUILT field as a list of primitives in the field frame (metres)."""
    o: list[dict] = []
    # ---- floor, lines
    o.append(box("carpet", L / 2, W / 2, -0.02, L + 0.6, W + 0.6, 0.02, "carpet"))
    o.append(box("centre_line", G.CENTER_X, W / 2, 0.0, G.TAPE_W, W, 0.002, "tape_white"))
    a = G.ALLIANCE_ZONE_DEPTH
    o.append(box("start_line_blue", a, W / 2, 0.0, G.TAPE_W, W, 0.002, "tape_blue"))
    o.append(box("start_line_red", L - a, W / 2, 0.0, G.TAPE_W, W, 0.002, "tape_red"))
    # ---- guardrails (y = 0 far, y = W near): bottom extrusion, clear panel, top rail, posts
    for nm, y in (("far", -0.02), ("near", W + 0.02)):
        o.append(box(f"rail_{nm}_bottom", L / 2, y, 0.0, L, 0.04, 0.07, "aluminium"))
        o.append(box(f"rail_{nm}_panel", L / 2, y, 0.07, L, 0.006, G.GUARDRAIL_H - 0.11, "polycarb"))
        o.append(box(f"rail_{nm}_top", L / 2, y, G.GUARDRAIL_H - 0.04, L, 0.04, 0.04, "aluminium"))
        for i, x in enumerate(np.linspace(0, L, 12)):
            o.append(box(f"rail_{nm}_post{i}", x, y, 0.0, 0.04, 0.04, G.GUARDRAIL_H, "aluminium"))
    # ---- alliance walls: diamond plate to 0.9 m... kept simple: frame + clear panels to 1.98 m (6.5 ft)
    for al, x in (("blue", -0.03), ("red", L + 0.03)):
        o.append(box(f"wall_{al}_base", x, W / 2, 0.0, 0.05, W, 0.08, "aluminium"))
        o.append(box(f"wall_{al}_mid", x, W / 2, 0.95, 0.05, W, 0.05, "aluminium"))
        o.append(box(f"wall_{al}_top", x, W / 2, 1.93, 0.05, W, 0.05, "aluminium"))
        o.append(box(f"wall_{al}_panel", x, W / 2, 0.08, 0.008, W, 1.85, "polycarb"))
        for i, y in enumerate(np.linspace(0, W, 7)):
            o.append(box(f"wall_{al}_post{i}", x, y, 0.0, 0.05, 0.05, 1.98, "aluminium"))
    # ---- fixed elements from the geometry file
    for name, e in G.elements().items():
        p = e["poly"]
        cx, cy = p[:, 0].mean(), p[:, 1].mean()
        sx, sy = np.ptp(p[:, 0]), np.ptp(p[:, 1])
        al = e["alliance"]
        if name.endswith("_hub"):
            o.append(box(name, cx, cy, 0.0, sx, sy, e["h"], "black"))
            o.append(box(name + "_band", cx, cy, e["h"] - 0.12, sx + 0.01, sy + 0.01, 0.12, al))
            o.append(box(name + "_funnel", cx, cy, e["h"], sx * 0.95, sy * 0.95, G.HUB_TOP_H - e["h"], al + "_clear"))
        elif "_bump_" in name:
            o.append(box(name, cx, cy, 0.0, sx, sy, e["h"], al))
        elif "_trench_" in name:
            # robots drive under the trench: two end frames and a top slab
            o.append(box(name + "_top", cx, cy, e["h"] - 0.08, 0.30, sy, 0.08, al))
            for j, yy in enumerate((p[:, 1].min() + 0.03, p[:, 1].max() - 0.03)):
                for i, xx in enumerate((p[:, 0].min() + 0.03, p[:, 0].max() - 0.03)):
                    o.append(box(f"{name}_leg{j}{i}", xx, yy, 0.0, 0.05, 0.05, e["h"], "aluminium"))
        elif name.endswith("_tower"):
            o.append(box(name + "_base", cx, cy, 0.0, G.TOWER_BASE_D, G.TOWER_BASE_W, 0.006, "aluminium"))
            ups = G.tower_uprights(al)
            for k, xy in ups.items():
                o.append(box(f"{name}_upright_{k}", xy[0], xy[1], 0.006, G.TOWER_UPRIGHT_DEPTH, G.TOWER_UPRIGHT_T,
                             G.TOWER_UPRIGHT_H, al))
            ux = ups["near"][0]
            for i, z in enumerate((27 * IN, 45 * IN, 63 * IN)):
                o.append(box(f"{name}_rung{i}", ux, cy, z, 0.042, G.TOWER_W, 0.042, al))
        elif name.endswith("_depot"):
            o.append(box(name, cx, cy, 0.0, sx, sy, e["h"], al))
    # ---- AprilTags: panel + printed tag, just proud of their surface
    s, sp = 8.125 * IN / 2, G.TAG_PANEL / 2
    for tid, (x, y, z, yaw) in G.TAGS.items():
        n = np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw)), 0.0])
        left, up, c = np.array([n[1], -n[0], 0.0]), np.array([0, 0, 1.0]), np.array([x, y, z])

        def quad(h, off):
            cc = c + off * n
            return [(cc + h * left + h * up).tolist(), (cc - h * left + h * up).tolist(),
                    (cc - h * left - h * up).tolist(), (cc + h * left - h * up).tolist()]   # tl, tr, br, bl
        o.append(dict(kind="quad", name=f"tag{tid}_panel", corners=quad(sp, 0.002), mat="white_panel", role="field"))
        o.append(dict(kind="quad", name=f"tag{tid}", corners=quad(s, 0.004), image=write_tag_png(tid, tag_dir),
                      role="field", idkey="tag"))
    return o


def venue_scene() -> list[dict]:
    """A plain arena around the field: floors, a scoring table and a noisy 'crowd' wall behind the far side.
    Not modelled on any real venue."""
    o = [box("gym_floor", L / 2, -6.0, -0.04, 60, 16, 0.02, "gym_floor", role="venue"),
         box("near_mats", L / 2, W + 8, -0.04, 60, 16, 0.02, "mat", role="venue"),
         box("side_floor", L / 2, W / 2, -0.06, 60, 40, 0.02, "mat", role="venue"),
         box("scoring_table", L / 2, -2.6, 0.0, 9.0, 0.9, 0.78, "table", role="venue"),
         box("crowd_wall", L / 2, -13.0, 0.0, 60, 0.3, 7.0, "crowd", role="venue"),
         box("stands", L / 2, -11.0, 0.0, 50, 3.0, 2.2, "wall", role="venue")]
    return o


LIGHTS = [dict(loc=[x, y, 11.0], size=5.0, power=9000.0, color=[1.0, 0.97, 0.92])
          for x in (1.5, 8.27, 15.0) for y in (-2.0, 4.0, 10.0)]


# ------------------------------------------------------------------------------------------------ robots
def robot_model(team: str, alliance: str, rng: np.random.Generator, max_top: float | None = None) -> dict:
    """A generic robot in its own frame (x forward, z up, origin on the floor under its centre): bumper ring with the
    team number on four sides, a chassis and a per-team random superstructure."""
    frame = rng.uniform(0.62, 0.72)                 # frame side, m (24.5 to 28.5 in)
    bt = 0.085                                      # bumper thickness
    outer = frame + 2 * bt
    z0, bh = 0.04, 0.127                            # bumper bottom, bumper height (5 in)
    bm = f"bumper_{alliance}"
    parts = []
    for sx, sy, cx, cy in ((outer, bt, 0, (frame + bt) / 2), (outer, bt, 0, -(frame + bt) / 2),
                           (bt, frame, (frame + bt) / 2, 0), (bt, frame, -(frame + bt) / 2, 0)):
        parts.append(dict(kind="box", loc=[cx, cy, z0 + bh / 2], size=[sx, sy, bh], mat=bm))
    parts.append(dict(kind="box", loc=[0, 0, 0.02 + 0.07], size=[frame, frame, 0.14], mat="dark"))
    top = rng.uniform(0.35, 1.05)
    if max_top is not None:                         # a robot that drives under a trench arm has to fit
        top = min(top, max_top)
    body = rng.choice(["black", "silver", "poly_grey", "dark"])
    accent = rng.choice(["accent_green", "accent_orange", "accent_purple", "silver", "black"])
    hw = rng.uniform(0.45, frame - 0.04)
    hd = rng.uniform(0.35, frame - 0.04)
    hx = rng.uniform(-(frame - hd) / 2, (frame - hd) / 2)
    parts.append(dict(kind="box", loc=[hx, 0, 0.16 + (top - 0.16) / 2], size=[hd, hw, top - 0.16], mat=body))
    if rng.random() < 0.8:                          # shooter / intake block
        sh = rng.uniform(0.2, 0.45)
        if max_top is not None:
            sh = min(sh, max_top - 0.16)
        parts.append(dict(kind="box", loc=[rng.choice([-1, 1]) * (frame / 2 - 0.1), 0, 0.16 + sh / 2],
                          size=[0.2, rng.uniform(0.3, frame - 0.05), sh], mat=accent))
    n_fuel = int(rng.integers(0, 10))
    for _ in range(n_fuel):                         # fuel visible in the hopper
        parts.append(dict(kind="ball", loc=[hx + rng.uniform(-hd / 2 + 0.08, hd / 2 - 0.08),
                                            rng.uniform(-hw / 2 + 0.08, hw / 2 - 0.08), top + BALL_R * 0.6],
                          r=BALL_R, mat="fuel"))
    h_num = 0.095
    zc = z0 + bh / 2
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        n = np.array([nx, ny, 0.0])
        right = np.cross(-n, [0, 0, 1.0])
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2] = right, [0, 0, 1], n
        M[:3, 3] = n * (outer / 2 + 0.002) + [0, 0, zc]
        parts.append(dict(kind="text", body=str(team), height=h_num, matrix=M.tolist(), mat="number"))
    # extent for the amodal truth box: corners of the bumper ring and of the body
    corners = [[sx * outer / 2, sy * outer / 2, z] for sx in (-1, 1) for sy in (-1, 1) for z in (z0, z0 + bh)]
    corners += [[hx + sx * hd / 2, sy * hw / 2, z] for sx in (-1, 1) for sy in (-1, 1) for z in (0.16, top + (2 * BALL_R if n_fuel else 0))]
    return dict(team=str(team), alliance=alliance, frame=frame, outer=outer, top=top, parts=parts, corners=corners)


def headings(x, y, fps):
    """Invented heading: the direction of travel when moving faster than 0.3 m/s, held otherwise, smoothed."""
    vx, vy = np.gradient(x) * fps, np.gradient(y) * fps
    sp = np.hypot(vx, vy)
    raw = np.arctan2(vy, vx)
    yaw = np.zeros(len(x))
    cur = raw[np.argmax(sp > 0.3)] if (sp > 0.3).any() else 0.0
    for i in range(len(x)):
        if sp[i] > 0.3:
            d = (raw[i] - cur + np.pi) % (2 * np.pi) - np.pi
            cur = cur + np.clip(d, -0.12, 0.12)          # at most about 200 deg/s
        yaw[i] = cur
    return yaw, sp


# ------------------------------------------------------------------------------------------------ balls
def floor_balls(rng, n_pile=260, n_scatter=120, pile_frac_intact=0.5):
    """Floor fuel: part of the starting pile in the neutral zone, the rest scattered. Invented, static."""
    pts = []
    nx = 12
    for i in range(int(n_pile * pile_frac_intact)):
        pts.append([G.CENTER_X + (i % nx - (nx - 1) / 2) * 2 * BALL_R * 1.02 + rng.normal(0, 0.01),
                    W / 2 + ((i // nx) - 10) * 2 * BALL_R * 1.02 + rng.normal(0, 0.01)])
    n_free = n_scatter + n_pile - len(pts)
    els = G.elements()
    while len(pts) < n_free + int(n_pile * pile_frac_intact):
        p = [rng.uniform(0.3, L - 0.3), rng.uniform(0.3, W - 0.3)]
        if any(e["poly"][:, 0].min() - 0.1 < p[0] < e["poly"][:, 0].max() + 0.1 and
               e["poly"][:, 1].min() - 0.1 < p[1] < e["poly"][:, 1].max() + 0.1 and "trench" not in n
               for n, e in els.items()):
            continue
        pts.append(p)
    return [[float(a), float(b), BALL_R] for a, b in pts]


def flight_fn(row, fields, fps):
    """Ballistic flight for one detected launch of the real match: (f0, f1, pos(frame) -> xyz, info)."""
    r = dict(zip(fields, row))
    f0, f1 = int(r["launch_frame"]), int(r["end_frame"])
    if None in (r["launch_x"], r["launch_y"], r["land_x"], r["land_y"]) or f1 <= f0:
        return None
    T = (f1 - f0) / fps
    p0 = np.array([r["launch_x"], r["launch_y"], 0.6])
    z1 = G.HUB_TOP_H if r["target"] == "own_hub" else BALL_R
    p1 = np.array([r["land_x"], r["land_y"], z1])
    v = (p1 - p0) / T
    v[2] += 0.5 * G_ACC * T

    def pos(f):
        t = (f - f0) / fps
        p = p0 + v * t
        p[2] -= 0.5 * G_ACC * t * t
        return p
    return f0, f1, pos, dict(launch_frame=f0, end_frame=f1, slot=r["slot"], best_slot=r["best_slot"],
                             target=r["target"], alliance=r["alliance"])


def shot_for(row, fields, fps):
    """One detected launch of the real match as a shot for shot_sim: (shot, info) or None.
    A launch the export calls a shot at the alliance's own hub is aimed at the middle of that hub's opening, with an
    aiming error of about 6 in; any other launch is aimed at the spot on the floor where the real one was seen to end.
    Flight time is the real one, made longer where that would need a flatter throw than a ball can score with."""
    r = dict(zip(fields, row))
    f0, f1 = int(r["launch_frame"]), int(r["end_frame"])
    if None in (r["launch_x"], r["launch_y"], r["land_x"], r["land_y"]) or f1 <= f0:
        return None
    who = r["best_slot"] or r["slot"] or ""
    human = who.startswith("HP")
    p0 = (float(r["launch_x"]), float(r["launch_y"]), 1.8 if human else 0.6)
    T = (f1 - f0) / fps
    hub = r["target"] == "own_hub" and r["alliance"] in ("red", "blue")
    if hub:
        hx, hy = G.HUB_RED if r["alliance"] == "red" else G.HUB_BLUE
        off = np.array([p0[0] - hx, p0[1] - hy])
        reach = G.HUB_SIZE / 2 + 0.35                 # a robot's shooter is not inside the hub: start clear of its body
        if np.abs(off).max() < reach:
            off = off * reach / max(np.abs(off).max(), 1e-6)
            p0 = (hx + float(off[0]), hy + float(off[1]), p0[2])
        d = float(np.hypot(*off))
        T = min(max(T, 0.95 + 0.05 * d), 2.2)         # long enough in the air to come down into the funnel over its rim
        target, sigma = (hx, hy, SS.THROAT_Z + 0.15), 0.16
    else:
        if not (0.3 < r["land_x"] < L - 0.3 and 0.3 < r["land_y"] < W - 0.3):
            return None                              # the real track ended outside the field: not a usable throw
        d = float(np.hypot(r["land_x"] - p0[0], r["land_y"] - p0[1]))
        T = max(T, 0.45 + 0.09 * d)                   # a lob, not a line drive: the real track often ends early
        target, sigma = (float(r["land_x"]), float(r["land_y"]), BALL_R), 0.0
    return (dict(frame=f0, p0=p0, target=target, T=T, aim_sigma=sigma),
            dict(launch_frame=f0, real_end_frame=f1, slot=r["slot"], best_slot=r["best_slot"], target=r["target"],
                 alliance=r["alliance"], human_player=human, aimed_at_hub=hub, flight_time_s=round(T, 3),
                 launch_xy=[round(p0[0], 3), round(p0[1], 3)], launch_height_m=p0[2]))


def hub_lit_fn(meta: dict):
    """lit(alliance, source frame): a hub's lights are on while it is active [GM 6.4]; the export lists which hub is
    active in each period."""
    active = meta.get("hub_active_by_period") or {}
    marks = sorted([(meta["events"]["teleop_start"], "teleop")] + [(c["frame"], f"shift{c['shift']}" if c["shift"] else "teleop")
                                                                    for c in meta.get("shift_changes") or []])

    def lit(al, f):
        period = "auto"
        for f0_, name in marks:
            if f >= f0_:
                period = name
        return float(active.get(al, {}).get(period, 1.0)) >= 0.5
    return lit


# ------------------------------------------------------------------------------------------------ main
def people_clock(bfr, src, fps) -> dict:
    """The render frames at which people get keys, with their times. A clip: every third frame (people.py thins them
    further). Stills: each still and the frame either side of it, a real frame apart in time, so that motion blur
    sees how fast a person is going and not the jump to the next still."""
    if len(bfr) > 1 and bfr[1] - bfr[0] == 1:
        return dict(bf=list(bfr), t=[f / fps for f in src], step=3)
    return dict(bf=[b + d for b in bfr for d in (-1, 0, 1)], t=[(f + d) / fps for f in src for d in (-1, 0, 1)], step=1)


def broadcast_overlay(match: str, meta: dict, fr: dict) -> dict:
    """What the broadcast's bars showed during the real match, for finish.py to draw: the event's name, the match's
    label, the teams, and the pipeline's read of the timer, scores, fuel counts, shift and arrows (lists of
    [source frame, value], each value holding until the next)."""
    def cached(name):
        p = ROOT / "data/tba" / name
        return json.loads(p.read_text()).get("data") if p.exists() else None
    ev = meta.get("event_key") or match.split("_")[0]
    info, matches = cached(f"event__{ev}.json") or {}, cached(f"event__{ev}__matches.json") or []
    tba = meta.get("tba") or {}
    level = {"qm": "Qualification", "sf": "Match", "f": "Final"}.get(tba.get("comp_level"), "Match")
    n = tba.get("number") if tba.get("comp_level") != "sf" else tba.get("set")
    total = sum(1 for m in matches if m.get("comp_level") == "qm")
    label = f"{level} {n}" + (f" of {total}" if level == "Qualification" and total else "") if n else match
    return dict(title=info.get("name") or ev, label=label, teams=meta["teams_schedule"], events=meta["events"],
                read=fr.get("overlay"))


# Double-elimination playoff matches (sf set number) as the 2026 Championship broadcast names them: "Lower Bracket -
# Round 2 - Match 5" read on Einstein semifinal 5; the rest follow the bracket's standard order (not each checked).
BRACKET = {1: "Upper Bracket - Round 1", 2: "Upper Bracket - Round 1", 3: "Upper Bracket - Round 1", 4: "Upper Bracket - Round 1",
           5: "Lower Bracket - Round 2", 6: "Lower Bracket - Round 2", 7: "Upper Bracket - Round 2", 8: "Upper Bracket - Round 2",
           9: "Lower Bracket - Round 3", 10: "Lower Bracket - Round 3", 11: "Upper Bracket - Round 4", 12: "Lower Bracket - Round 4",
           13: "Lower Bracket - Round 5"}


def playoff_overlay(match: str, meta: dict, overlay: dict) -> None:
    """For a layout with the playoff bar: each alliance's name (on Einstein the division its teams came from, by the
    divisions' team lists in data/tba) and the bracket label. Left as they are when the names cannot be found."""
    tba = meta.get("tba") or {}
    if tba.get("comp_level") == "sf" and tba.get("set") in BRACKET:
        overlay["label"] = f"{BRACKET[tba['set']]} - Match {tba['set']}"
    elif tba.get("comp_level") == "f":
        overlay["label"] = f"Finals - Match {tba.get('number')}"
    ev = meta.get("event_key") or match.split("_")[0]
    p = ROOT / "data/tba" / f"event__{ev}.json"
    divs = (json.loads(p.read_text()).get("data") or {}).get("division_keys") if p.exists() else None
    names = {}
    for dk in divs or []:
        dp, tp = ROOT / "data/tba" / f"event__{dk}.json", ROOT / "data/tba" / f"event__{dk}__teams__simple.json"
        if not (dp.exists() and tp.exists()):
            continue
        short = (json.loads(dp.read_text()).get("data") or {}).get("short_name")
        teams = {int(t["team_number"]) for t in json.loads(tp.read_text()).get("data") or []}
        for al in ("red", "blue"):
            if short and any(int(t) in teams for t in meta["teams_schedule"][al]):
                names[al] = short.upper()
    if len(names) == 2:
        overlay["alliance_names"] = names


def load_headings(path, match, first, fps, meta, fr):
    """Check the sparse image study before applying any yaw to the physics.

    A missing slot keeps its direction-of-travel fallback. A file belonging to
    a different recording, team or clock must never silently pass.
    """
    result = {}
    if not path:
        return result
    study = json.loads(path.read_bytes())
    if study['match'] != match or first != study['first'] or abs(float(study['fps']) - fps) > 1e-5:
        raise ValueError("Heading study and tracking export have different match or clock")
    for s, row in study['tracks'].items():
        if s not in meta['slots'] or str(row['team']) != str(meta['robots'][s]['team']):
            raise ValueError(f"Heading study team mismatch for {s}")
        yaw = np.asarray(row["yaw"], float)
        if yaw.shape != (len(fr['tracks'][s]['x']),) or not np.isfinite(yaw).all():
            raise ValueError(f"Missing or invalid yaw for {s}")
        if np.any(np.abs(np.diff(yaw)) * fps > np.radians(210.)):
            raise ValueError(f"Impossible turn or wrapped angle at {s}. Pass continuous radians")
        result[s] = yaw
    return result


def apply_position_marks(study, match, first, fps, meta, tracks, observed):
    """Apply measured offsets to the tracked centres before contact resolution.

    The wide camera loses the near bumper behind the rail. A visible upper
    corner can still locate the robot. The file contains sparse corrections
    in field metres, with zero endpoints so other stretches stay untouched.
    A correction measured through the final sample may set through_end.
    All later stages, including intakes and truth, use the corrected path.
    """
    if study['match'] != match or study['first'] != first or study['fps'] != fps:
        raise ValueError("Position marks and tracking export have different match or clock")
    result = tracks.copy()
    for slot, row in study['tracks'].items():
        if slot not in tracks or str(row['team']) != str(meta['robots'][slot]['team']):
            raise ValueError(f"Position marks have the wrong slot or team for {slot}")
        x, y, yaw, _ = tracks[slot]
        marks = np.asarray(row['delta_xy_m'], float)
        if (marks.ndim != 2 or marks.shape[1] != 3 or len(marks) < 3
                or not np.isfinite(marks).all() or np.any(marks[0, 1:] != 0)
                or (np.any(marks[-1, 1:] != 0) and not (
                    row.get("through_end") is True and marks[-1, 0] == first + len(x) - 1))):
            raise ValueError(f"Expected [frame, dx, dy] with zero end offsets for {slot}")
        frames = marks[:, 0] - first
        if (np.any(frames != np.floor(frames)) or np.any(np.diff(frames) <= 0)
                or frames[0] < 0 or frames[-1] >= len(x)):
            raise ValueError(f"Unordered or out-of-range position marks for {slot}")
        x = x + np.interp(np.arange(len(x)), frames, marks[:, 1])
        y = y + np.interp(np.arange(len(y)), frames, marks[:, 2])
        motion, speed = headings(x, y, fps)
        result[slot] = (x, y, yaw if slot in observed else motion, speed)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default="2026onwat_qm22")
    ap.add_argument("--dashboard", type=Path, default=ROOT/"data/dashboard",
                    help="read MATCH/{frames,meta}.json from this export snapshot")
    ap.add_argument("--camera-from", default=None, help="match whose calibration.json gives the camera (default: --match)")
    ap.add_argument("--calibration", default=None, metavar="JSON",
                    help="read the camera from this calibration.json instead of data/out/<--camera-from or --match>/, for "
                         "events whose fits are kept elsewhere (e.g. a run's output folder on the NAS). The venue and hub "
                         "views still go by --camera-from or --match")
    ap.add_argument("--stills", type=int, default=0, help="N frames spread over the match")
    ap.add_argument("--clip", default=None, help="a:b source frames, consecutive")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--field", default="v2", choices=["v1", "v2"],
                    help="v1: the first plain box field; v2: field_model.py, built to the drawings")
    ap.add_argument("--supersample", type=float, default=1.3)
    ap.add_argument("--exclude-slots", default="", help="comma list of slots to leave out, e.g. B2 (a track that is not a robot)")
    ap.add_argument("--robots", default="kit", choices=["kit", "boxes"],
                    help="kit: robot_kit.py, shaped after each team's photos; boxes: the first plain random boxes")
    ap.add_argument("--cad", default=None, metavar="GLB",
                    help="path, on the machine that renders, of FIRST's field CAD converted by step_to_glb.py: the hubs, "
                         "bumps, trenches, towers, outposts, depots and the perimeter then come from it, and the hand-built "
                         "ones are left out (the floor, lines, tags, signs and venue stay)")
    ap.add_argument("--art", default=str(FA.ASSETS), metavar="FOLDER",
                    help="where FIRST's downloads are kept (logo pack, field photos), for the printed graphics; '' for plain stand-ins")
    ap.add_argument("--venue", default="auto", choices=["auto", "plain", *VN.VENUES],
                    help="what stands around the field (venue.py). auto: the venue laid out for the camera's event, else "
                         "the arena; plain: the first bare floor, table and wall")
    ap.add_argument("--views", default="auto", choices=["auto", "none"],
                    help="auto: also list the broadcast's two bottom views (a camera by each alliance wall, hub_cams.py) "
                         "and what its score bar showed, so finish.py can put the whole 1920 x 1080 frame together")
    ap.add_argument("--shots", default="replay", choices=["replay", "scripted"],
                    help="replay: the launches the pipeline detected in the real match. scripted: every robot shoots to its own "
                         "plan (shot_plan.py), so each ball has an owner and a known outcome, and the score bar counts them")
    ap.add_argument("--pickup-log", action="store_true",
                    help="save the scripted run's final floor collections and releases to pickups.json for animated loads")
    ap.add_argument("--hopper-profiles", type=Path, help="team description JSON with physical bin limits. "
                    "Resimulate until pickups fund every scripted launch. Implies --pickup-log")
    ap.add_argument("--intake-fuel", action="store_true", help="collect only through the front roller of profiled "
                    "robots and release from the launcher, including the chassis tilt. Requires --hopper-profiles")
    ap.add_argument("--headings-file", type=Path, help="use heading_study.py estimates for contact, suspension, "
                    "fuel simulation, rendering and truth. Unlisted slots keep their direction of travel")
    ap.add_argument("--position-marks", type=Path,
                    help="sparse measured offsets from a visible body part, before contact resolution (JSON)")
    ap.add_argument("--p-collect", type=float, default=0.45, help="chance a ball met by a robot's leading side is collected")
    ap.add_argument("--aimed-fuel", action="store_true", help="use the per-team shooting direction and burst rate with --intake-fuel")
    ap.add_argument("--team-shooters", action="store_true",
                    help="use the named outlets, independent turret feeds and wide volleys in each profile with --aimed-fuel")
    ap.add_argument("--precise-flight-truth", action="store_true",
                    help="keep team shooter ball positions at motion key precision for later camera refits")
    ap.add_argument("--raw-bar", action="store_true", help="keep the real bar's misread moments in the simulated score")
    ap.add_argument("--sim-targets", action="store_true",
                    help="advance the recorded fuel targets when the simulated fuel reaches each threshold")
    ap.add_argument("--sync-wall-clock", action="store_true",
                    help="use the broadcast clock after filling gaps for both station displays")
    ap.add_argument("--driver-cues", type=Path,
                    help="observed feed pauses and slower rates in source frames (JSON), with --team-shooters")
    ap.add_argument("--rolling-start", action="store_true",
                    help="start the contact solver at measured track velocity if the recording begins in motion")
    ap.add_argument("--fuel-pen", type=Path,
                    help="event settings JSON with the reset pen dimensions and seed for loose rows")
    ap.add_argument("--hub-returns", type=Path,
                    help="event settings JSON with a measured return spread, for the live --team-shooters simulation")
    ap.add_argument("--outpost-cues", type=Path,
                    help="replace detected human paths with observed hand releases from a finite rack of fuel")
    ap.add_argument("--reach-intakes", action="store_true", help="allow pickup under extended scoop rollers with --intake-fuel")
    ap.add_argument("--fuel-seed", type=int, default=None,
                    help="seed of the floor fuel's chances (which balls a robot collects) alone; default --seed. Another "
                         "value re-deals those chances and nothing else: a yardstick for how much the totals move by chance")
    ap.add_argument("--no-contact", action="store_true", help="draw the tracks as they are, even where robots overlap each other or a structure")
    ap.add_argument("--guide-crossings", action="store_true", help="anticipate close passes and line up with the "
                    "nearest free lane before driving through a trench or behind a tower. Needs the surrounding track")
    ap.add_argument("--flat", action="store_true", help="keep robots flat on the floor (no ride over the bumps)")
    ap.add_argument("--fuel-floor", default="field", choices=["field", "bumps", "flat"],
                    help="field (default since the second change of 19 Dec 2026): as bumps, and the balls also stop against the trench bases, "
                         "the tower uprights and the alliance wall's faces, and roll onto or rest against the depots' "
                         "tubes and the tower bases' plates (field_model.FieldSurface, ball_walls, flight_solids). "
                         "bumps (the default from 19 Dec 2026, commit a197189): fuel on the floor and launched fuel stand "
                         "on, roll over and bounce off the bumps as drawn; other parts not met; rebuilds such a job exactly. "
                         "flat: the behaviour before, floor fuel on flat carpet height wherever it lies (sunk into the "
                         "bumps), which rebuilds a job made before 19 Dec 2026 exactly")
    ap.add_argument("--settle-corners",action="store_true",help="With --settle-contacts, spread wall jams through adjacent floor balls")
    ap.add_argument("--settle-contacts",action="store_true",help="Separate compressed floor samples in the field-mode live replay")
    ap.add_argument("--layout", default="auto", choices=["auto", *BC.LAYOUTS],
                    help="the broadcast's screen layout (broadcast.LAYOUTS). auto: by the match's event (the 2026 "
                         "Championship's divisions and Einstein have their own; everything else is Ontario's). A layout "
                         "other than Ontario's also sets the field view's height and the bottom views' cameras and sizes")
    a = ap.parse_args()
    if a.aimed_fuel and not a.intake_fuel:
        ap.error("--aimed-fuel needs --intake-fuel")
    if a.team_shooters and not a.aimed_fuel:
        ap.error("--team-shooters needs --aimed-fuel")
    if a.driver_cues and not a.team_shooters:
        ap.error("--driver-cues needs --team-shooters")
    if a.hub_returns and not a.team_shooters:
        ap.error("--hub-returns needs --team-shooters")
    if a.outpost_cues and not a.team_shooters:
        ap.error("--outpost-cues needs --team-shooters")
    if a.fuel_pen and a.field != "v2":
        ap.error("--fuel-pen needs the v2 field")
    outposts = None
    if a.reach_intakes and not a.intake_fuel:
        ap.error("--reach-intakes needs --intake-fuel")
    if a.intake_fuel and not a.hopper_profiles:
        ap.error("--intake-fuel requires --hopper-profiles")
    if a.guide_crossings and (a.no_contact or a.field != "v2"):
        ap.error("--guide-crossings needs contacts and --field v2")
    if a.hopper_profiles:
        a.pickup_log = True
    if a.pickup_log and (a.shots != "scripted" or a.field != "v2"):
        ap.error("--pickup-log needs --field v2 --shots scripted")

    out = Path(a.out)
    (out / "tags").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    cal = json.loads((Path(a.calibration) if a.calibration else ROOT / "data/out" / (a.camera_from or a.match) / "calibration.json").read_text())
    cam = {k: cal["camera"][k] for k in ("rvec", "tvec", "fx", "fy", "cx", "cy", "k")}
    fr = json.loads((a.dashboard / a.match / "frames.json").read_text())
    meta = json.loads((a.dashboard / a.match / "meta.json").read_text())
    fps, f0t, f1t = float(fr["fps"]), int(fr["tracks_f0"]), int(fr["tracks_f1"])
    # Shift changes missing from the export (the bar's reading stopped, or the bar has no shift counter) are placed
    # where the bar, its clock filled, changes shift (clock_fill.fill_hub_schedule), so that the hubs' lights, the
    # robots' shooting and the bar's arrows agree. A match whose export has shifts 1-6 is left exactly as it is.
    import clock_fill as CF
    hub_fill = CF.fill_hub_schedule(meta, fr.get("overlay"), fps)
    if hub_fill and hub_fill["filled"]:
        meta = hub_fill.pop("meta")
        print("hub schedule: placed " + ", ".join(
            f"shift {g['shift']} at source frame {g['frame']} ({g['placed_by']}; active "
            f"{'+'.join(al for al in ('red', 'blue') if g['active'][al] >= 0.5)}, from {g['active_from']})" for g in hub_fill["filled"])
            + (f"; left {hub_fill['left']}" if hub_fill["left"] else ""))
    else:
        hub_fill = None

    if a.clip:
        c0, c1 = map(int, a.clip.split(":"))
        src = list(range(c0, c1))
        bfr = list(range(1, len(src) + 1))
    else:
        src = [int(v) for v in np.linspace(meta["events"]["match_start"] + 60, meta["events"]["match_end"] - 60,
                                           a.stills)]
        bfr = [3 * i + 2 for i in range(len(src))]       # spaced so each still has its own neighbours for blur

    # ---- robots
    footprints = json.loads(a.hopper_profiles.read_text()) if a.hopper_profiles else {}
    def make_robot(slot, max_top=None):
        m = meta["robots"][slot]
        g = np.random.default_rng([a.seed, int(m["team"])])
        if a.robots == "kit" and a.field == "v2":
            footprint = footprints.get(str(m["team"]), {})
            frame_m = footprint.get("frame_m") if a.team_shooters else None
            robot = RK.build(m["team"], m["alliance"], g, BALL_R, max_top=max_top, frame_m=frame_m)
            width = footprint.get("bumper_width_m")
            if width is not None:
                if not .60 < width < 1.:
                    raise ValueError("Invalid outside bumper width")
                robot.update(frame=width-2*RK.BUMPER_T, outer=width)
            return robot
        return robot_model(m["team"], m["alliance"], g, max_top=max_top)

    robots, tracks = {}, {}
    observed = load_headings(a.headings_file, a.match, f0t, fps, meta, fr)
    skip = {v for v in a.exclude_slots.split(",") if v}
    for slot in meta["slots"]:
        if slot in skip:
            continue
        t = fr["tracks"][slot]
        x, y = np.array(t["x"], float), np.array(t["y"], float)
        ok = np.isfinite(x) & np.isfinite(y)
        idx = np.arange(len(x))
        x, y = np.interp(idx, idx[ok], x[ok]), np.interp(idx, idx[ok], y[ok])
        yaw, sp = headings(x, y, fps)
        if slot in observed:
            yaw = observed[slot]
            print(f"heading {slot}: estimated from the robot's appearance")
        tracks[slot] = (x, y, yaw, sp)
        st = t.get("status") or ""                      # 'd' = detected in that frame, 'c' = coasted by the filter
        if st:
            share = st.count("d") / len(st)
            print(f"track {slot} ({meta['robots'][slot]['team']}): detected in {share:.0%} of frames"
                  + ("  <-- LOW: may not be a robot on the field; look at the video, then --exclude-slots" if share < 0.2 else ""))
        robots[slot] = make_robot(slot)

    # contact: robots pushed out of each other and out of the structures (contact_sim), from the first track frame
    measured = tracks
    if a.position_marks:
        marks = json.loads(a.position_marks.read_bytes())
        tracks = apply_position_marks(marks, a.match, f0t, fps, meta, tracks, observed)
    contact = None
    if a.field == "v2" and not a.no_contact:
        outer = {s_: robots[s_]["outer"] for s_ in robots}
        if a.guide_crossings:
            tracks, guides = CS.guide_crossings(tracks, outer, fps)
        new, contact = CS.resolve(tracks, outer, fps, max(src) - f0t + 2, rolling_start=a.rolling_start)
        if a.rolling_start:
            contact["rolling_start"] = True
        if a.guide_crossings:
            n = contact["frames"]
            delta = {k: np.hypot(x[:n]-measured[k][0][:n], y[:n]-measured[k][1][:n]) for k,(x,y) in new.items()}
            contact.update(guided=guides, guide_offset_m=contact["max_moved_m"],
                           max_moved_m={k: float(v.max()) for k,v in delta.items()},
                           track_error_m_p50_p90_p95_p99_max=np.percentile(np.concatenate(list(delta.values())),
                                                                          [50,90,95,99,100]).tolist(),
                           fraction_over_ft=float(np.mean(np.concatenate(list(delta.values()))>.3048)),
                           note="Overlap counts before contact compare guided paths. Distances use input tracks. "
                                "Heading estimates turn square to pass behind tower posts.")
        for slot, (x, y) in new.items():
            tracks[slot] = (x, y, tracks[slot][2], np.hypot(np.gradient(x), np.gradient(y)) * fps)
        print(f"contact: {contact['pushes']} pushes over {contact['frames']} frames; overlapping frames before "
              f"{contact['overlap_frames_before']}, after {contact['overlap_frames_after']}; "
              f"furthest moved from its track, ft: { {k: round(v * 3.281, 2) for k, v in contact['max_moved_m'].items()} }")
        i_end = max(src) - f0t + 2
        for slot in robots:                          # a robot whose path goes under a trench arm is built low enough
            x, y = tracks[slot][0][:i_end + 1], tracks[slot][1][:i_end + 1]
            if any(((x > x0) & (x < x1) & (y > y0) & (y < y1)).any() for x0, y0, x1, y1 in CS.trench_openings()):
                robots[slot] = make_robot(slot, max_top=FM.TRENCH_OPEN_H - (0.04 if a.robots == "kit" else 0.15))
                print(f"contact: {slot} goes under a trench arm, built {robots[slot]['top'] / 0.0254:.0f} in tall")

    def pose(slot, f):
        x, y, yaw, sp = tracks[slot]
        i = int(np.clip(f - f0t, 0, len(x) - 1))
        return float(x[i]), float(y[i]), float(yaw[i]), float(sp[i])

    # ride over the bumps: height, pitch (nose up) and roll (left side up) from ride_sim, per track frame
    ride = {}
    for slot in robots:
        n = len(tracks[slot][0])
        if a.flat or a.field != "v2":
            ride[slot] = (np.zeros(n), np.zeros(n), np.zeros(n))
        else:
            ride[slot] = RS.ride(*tracks[slot][:3], fps, robots[slot]["frame"], min(src) - f0t - 2, max(src) - f0t + 2)
            z, pt, rl = ride[slot]
            if a.position_marks and 'lift' in marks['tracks'].get(slot, {}):
                RS.apply_lift(ride[slot], marks['tracks'][slot]['lift'], f0t)
            print(f"ride {slot}: highest {z.max() / 0.0254:.1f} in, steepest pitch {np.degrees(np.abs(pt).max()):.1f} deg, "
                  f"roll {np.degrees(np.abs(rl).max()):.1f} deg, frames off the flat floor {(z > 0.01).sum()}")

    def tilt(slot, f):
        z, pt, rl = ride[slot]
        i = int(np.clip(f - f0t, 0, len(z) - 1))
        return float(z[i]), float(pt[i]), float(rl[i])

    keys: dict[str, dict[int, list]] = {}
    vis: dict[str, dict[int, bool]] = {}
    for s, f in zip(bfr, src):
        for slot in robots:
            for d in (-1, 0, 1):
                x, y, yaw, _ = pose(slot, f + d)
                z, pt, rl = tilt(slot, f + d)
                # Blender XYZ angles after the position: about z (heading), about y (nose up is negative), about x
                keys.setdefault(f"robot_{slot}", {})[s + d] = [x, y, z, yaw, -pt, rl]

    # ---- balls
    gone_at, ball_tracks, fuel_truth, scoring = None, None, None, None
    # the floor the fuel stands on: the bumps as drawn (field_model), or the flat carpet of jobs built before 19 Dec 2026
    # (field, from the second change of 19 Dec 2026: the bumps and the field's other parts, the trench bases, depots, towers and wall faces)
    surf = None
    if a.field == "v2" and a.fuel_floor == "bumps":
        surf = FM.BallSurface(BALL_R)
    elif a.field == "v2" and a.fuel_floor == "field":
        surf = FM.FieldSurface(BALL_R)
    fs_kw = dict(surface=surf) if surf is not None else {}
    ss_kw = dict(fs_kw, solids=FM.flight_solids()) if a.fuel_floor == "field" and surf is not None else fs_kw
    fseed = a.seed if a.fuel_seed is None else a.fuel_seed
    if a.field == "v2":
        # Fuel starts as staged, then fuel_sim pushes it around under the robots' real tracks from the start of the
        # match (invented physics: see fuel_sim.py). Collected balls are gone from that frame on.
        fl = FM.starting_fuel(rng)
        if a.fuel_pen:
            pen = json.loads(a.fuel_pen.read_text())[a.match.split('_')[0]]['fuel_pen']
            fl[:int(np.prod(FM.N_NEUTRAL))] = FM.settle_fuel(pen)
        f_end = max(src) + 1
        # Launched fuel first (shot_sim: flight, the hub, out again), from the start of the match so that what was shot
        # before these frames is where it ended up; each ball that comes to roll on the floor joins the floor fuel.
        hub_list = [(G.HUB_BLUE[0], G.HUB_BLUE[1], 1.0), (G.HUB_RED[0], G.HUB_RED[1], -1.0)]
        hubs = [(hx - G.HUB_SIZE / 2, hy - G.HUB_SIZE / 2, hx + G.HUB_SIZE / 2, hy + G.HUB_SIZE / 2) for hx, hy in (G.HUB_BLUE, G.HUB_RED)]
        if a.fuel_floor == "field":                   # what else stops a ball on the floor (field_model.ball_walls)
            hubs = hubs + FM.ball_walls()
        rb = {slot: dict(x=tracks[slot][0], y=tracks[slot][1], yaw=tracks[slot][2], outer=robots[slot]["outer"]) for slot in robots}
        lf = fr["launches"]["fields"]
        real_shots = []                                   # (shot, info) for each usable launch of the real match
        for row in fr["launches"]["rows"]:
            sh = shot_for(row, lf, fps)
            if sh and f0t <= sh[0]["frame"] <= max(src):
                real_shots.append(sh)
        KEEP = ("scored_frame", "hub", "exit_frame", "handoff_frame", "rest_outside_frame", "left_field")

        def fly(pairs):
            shots_, info_ = [p_[0] for p_ in pairs], [dict(p_[1]) for p_ in pairs]
            spos_, sstate_, sev_ = SS.simulate(shots_, hub_list, (L, W), fps, f0t, f_end, BALL_R, seed=a.seed, **ss_kw)
            for info, e in zip(info_, sev_):
                info.update({k: e[k] for k in KEEP if k in e})
            return shots_, info_, spos_, sstate_, sev_, [(e["handoff_frame"], *e["handoff"]) if "handoff" in e else None for e in sev_[:len(shots_)]]

        if a.shots == "scripted":
            # Robots shoot to a plan. What a robot can launch depends on what it has collected, and what lies on the
            # floor depends on what was launched, so the two simulations are run in turn: floor alone, plan, fly,
            # floor with the launched balls, plan again from those collections, fly, floor again.
            slots_meta = {s_: meta["robots"][s_] for s_ in robots}
            limits = None
            outlets = {}
            if a.hopper_profiles:
                desc = json.loads(a.hopper_profiles.read_text())
                limits = {s: int(desc.get(str(r["team"]), {}).get("hopper", {}).get("capacity", SP.CAPACITY))
                          for s, r in slots_meta.items()}
                if a.team_shooters:
                    import shooter_feed as feed
                    limits = {s: feed.hopper(desc[str(r["team"])])["capacity"] for s, r in slots_meta.items()}
                if min(limits.values()) < SP.PRELOAD:
                    raise ValueError("A bin must hold the starting preload")
                print("Load limits:", limits)
                if a.intake_fuel:
                    for slot, r in slots_meta.items():
                        model = desc.get(str(r["team"]))
                        if model is None:
                            continue
                        width = float(model["intake"].get("opening", .62))
                        if not 0 < width < rb[slot]["outer"]:
                            raise ValueError("Intake must fit between the corners")
                        rb[slot]["intake_width"] = width
                        outlets[slot] = model["outlet"]
                    print("Intake and release geometry:", outlets)
                    if a.reach_intakes:
                        from apply_look import tray_reach
                        tray_reach(rb,slots_meta,desc,fps)
            prof = SP.profiles(slots_meta, a.seed)
            tray_reach_by_slot = {s: body.get("tray_reach") for s,body in rb.items()} if a.reach_intakes else {}
            if a.aimed_fuel:
                for s, outlet in outlets.items():
                    if ("feed_clearance_m" in outlet or "trapped_balls" in outlet) and not (
                        isinstance(outlet.get("trapped_balls"),int) and 0 < outlet["trapped_balls"] < limits[s] and
                        0 < outlet.get("feed_clearance_m",0) < desc[str(slots_meta[s]["team"])]["intake"].get("travel",0)):
                        raise ValueError(f'Invalid tray feed geometry for {s}')
                    if ("tail_balls" in outlet or "tail_delay_s" in outlet) and not (
                        0 < outlet.get("tail_balls", 0) < limits[s] and
                        0 <= outlet.get("tail_delay_s", -1.) <= 10.):
                        raise ValueError(f'Invalid hopper feed delay for {s}')
                    for key in ('rate_per_s','scatter_m','range_bias_m','max_range_m'):
                        if key in outlet:
                            prof[s][key] = float(outlet[key])
                    idle = a.team_shooters and desc[str(slots_meta[s]["team"])]["shooter"].get("inactive")
                    rate_ok = prof[s]['rate_per_s'] == 0 if idle else 0 < prof[s]['rate_per_s'] <= fps
                    if not (rate_ok and prof[s]['scatter_m'] >= 0
                            and 0 < outlet.get('min_range_m',1.7) < prof[s]['max_range_m']
                            and np.isfinite(prof[s]['range_bias_m'])
                            and 0 < outlet.get('settle_s',.19) < 5
                            and 0 < outlet.get('arc_deg',38.) <= 180):
                        raise ValueError(f'Invalid shooting parameters for {s}')
            hub_xy = dict(blue=G.HUB_BLUE, red=G.HUB_RED)
            lit = hub_lit_fn(meta)
            humans = [(s_, dict(i_, kind="human_player", team=None)) for s_, i_ in real_shots if i_["human_player"]]
            log: list = []
            rnd, removed = 0, 0
            if a.team_shooters:
                banks = {s: feed.validate(desc[str(r["team"])], 2 * BALL_R, fps) for s, r in slots_meta.items()}
                holds, slow = {}, {}
                if a.driver_cues:
                    cues = json.loads(a.driver_cues.read_text())
                    holds, slow = feed.driver_cues(cues, a.match, fps, slots_meta, banks)
                    for s, cue in cues["robots"].items():
                        if "intake_stop" in cue:
                            stop = cue["intake_stop"]
                            if type(stop) is not int or not f0t <= stop <= max(src):
                                raise ValueError(f"Invalid intake stop in {s}")
                            rb[s]["intake_stop"] = stop
                returns = None
                if a.hub_returns:
                    returns = json.loads(a.hub_returns.read_text())[a.match.split('_')[0]]['hub_returns']
                if a.outpost_cues:
                    import outpost
                    outposts = outpost.Throws(json.loads(a.outpost_cues.read_text()), a.match, fps, hub_xy,
                                                f0t, max(src), a.seed)
                    humans = outposts.pairs
                pairs = feed.schedule(tracks, ride, slots_meta, banks, outlets, prof, hub_xy, meta["events"], lit,
                                      humans, f0t, max(src), fps, a.seed, holds, tray_reach_by_slot, slow)
                print(f"Live feed: {len(pairs)-len(humans)} possible robot releases and {len(humans)} human throws")
                air, ground, log = feed.simulate(pairs, banks, limits, fl, rb, hub_list, hubs, (L, W), f0t, f_end, fps,
                                                 BALL_R, a.seed, fseed, a.p_collect, returns=returns, **ss_kw)
                shots, shot_info, spos, sstate, sev, spawns = air
                xy, present, collected, *zz = ground
                if a.settle_contacts:
                    if a.fuel_floor != 'field':
                        raise ValueError("Contact projection requires field floor")
                    from sample_contacts import project
                    print("Sample contacts:",project(xy,present,zz[0],spos,sstate,BALL_R,(L,W),hubs,surf,corners=a.settle_corners))
                rnd = 1
            else:
                FS.simulate(np.array(fl)[:, :2], rb, f0t, f_end, fps, BALL_R, (L, W), hubs, None, seed=fseed,
                            p_collect=a.p_collect, capacity=10 ** 6, log=log, **fs_kw)
            while not a.team_shooters:
                if rnd < 3:
                    collect = {}
                    for f_, s_, _ in log:
                        collect.setdefault(s_, []).append(f_)
                    ps, pi = SP.plan(tracks, slots_meta, hub_xy, meta["events"], lit, collect, fps, f0t, max(src),
                                     prof, a.seed, (L, W), limits=limits, outlets=outlets if a.aimed_fuel else None,
                                     tray_reach=tray_reach_by_slot)
                    for sh, info in zip(ps,pi):
                        slot = info["slot"]
                        if slot not in outlets:
                            continue
                        frame = sh["frame"]
                        bx, by, yaw, _ = pose(slot,frame)
                        bz, pitch, roll = tilt(slot,frame)
                        origin = SP.release(outlets[slot],(bx,by,bz),yaw,pitch,roll,sh["target"])
                        sh["p0"] = info["release_xyz"] = origin
                    pairs = sorted(list(zip(ps, pi)) + humans, key=lambda p_: p_[0]["frame"])
                shots, shot_info, spos, sstate, sev, spawns = fly(pairs)
                by_slot = {}
                for i_ in shot_info:
                    if not i_["human_player"]:
                        by_slot.setdefault(i_["slot"], []).append(i_["launch_frame"])
                log = []
                xy, present, collected, *zz = FS.simulate(np.array(fl)[:, :2], rb, f0t, f_end, fps, BALL_R, (L, W), hubs,
                                                          {k: sorted(v) for k, v in by_slot.items()}, seed=fseed, spawns=spawns,
                                                          p_collect=a.p_collect, log=log, capacity=limits or SP.CAPACITY, **fs_kw)
                rnd += 1
                print(f"plan round {rnd}: {len(pairs)-len(humans)} robot launches, collected {collected}")
                if rnd < 3:
                    continue
                if not limits or not (drop := SP.unfunded(shot_info, log, limits)):
                    break
                # Strictly shrinking list, so this terminates even for a pathological plan.
                pairs = [pair for j, pair in enumerate(pairs) if j not in drop]
                removed += len(drop)
                print(f"Load check: resimulating without {len(drop)} empty launches ({removed} removed so far)")
            cutoff = dict(through=max(src), states=sstate, fps=fps) if a.team_shooters else {}
            SP.classify(shot_info, spos, f0t, hub_xy, {0: "blue", 1: "red"}, lit, **cutoff)
            if a.pickup_log:
                # Use the actual final floor run, not the preceding planner's estimate.
                # Keep events before a clip starts, so the opening load is well defined.
                (out / "pickups.json").write_text(json.dumps(dict(
                    **(dict(shooters=banks, live_feed=True, feed_holds=holds) if a.team_shooters else {}),
                    **(dict(feed_slow=slow) if a.team_shooters and slow else {}),
                    **(dict(hub_returns=returns) if a.hub_returns else {}),
                    **(dict(fuel_pen=pen) if a.fuel_pen else {}),
                    **(dict(intake_width={s: r.get("intake_width") for s,r in rb.items()},
                            outlets=outlets,p_collect=a.p_collect,aimed_fuel=a.aimed_fuel,
                            reach_intakes=a.reach_intakes) if a.intake_fuel else {}),
                    match=a.match, first=f0t, last=max(src), preload=SP.PRELOAD, capacity=limits or SP.CAPACITY,
                    balanced=bool(limits), launches_removed=removed, passes=rnd,
                    staged=len(fl), teams={k: str(v["team"]) for k, v in slots_meta.items()},
                    pickups=log, launches=[[v["launch_frame"], v["slot"], j] for j, v in enumerate(shot_info)
                                            if not v["human_player"]],
                    note="Rows are [source frame, slot, ball index]. Pickup indices start at zero for staged balls "
                         "then staged + flight. Release indices are flights. Pickups precede releases on a frame.")))
            scoring = SP.summary(shot_info, slots_meta, prof)
            # fuel on board at the end, from the last floor run: preload + collected - launched (never below zero in the plan,
            # but the last floor run can differ a little from the one the plan was made from)
            for s_ in robots:
                scoring["robots"][s_]["collected"] = int(collected[s_])
                scoring["robots"][s_]["launched_more_than_held"] = max(0, scoring["robots"][s_]["launches"] - SP.PRELOAD - int(collected[s_]))
            for s_, r_ in scoring["robots"].items():
                print(f"  {s_} {r_['team']:>5}: {r_['shots']:3d} shots, {r_['scored']:3d} in, {r_['missed']:3d} missed {r_['missed_by_kind']}, "
                      f"{r_['passes']} passes, collected {r_['collected']}, scatter {r_['shooter']['scatter_m']} m")
            print(f"  hubs: {scoring['alliances']}; human players: {scoring['human_players']}")
        else:
            shots, shot_info, spos, sstate, sev, spawns = fly(real_shots)
            by_slot: dict[str, list[int]] = {}
            for row in fr["launches"]["rows"]:
                r_ = dict(zip(lf, row))
                by_slot.setdefault(r_["best_slot"] or r_["slot"], []).append(int(r_["launch_frame"]))
            xy, present, collected, *zz = FS.simulate(np.array(fl)[:, :2], rb, f0t, f_end, fps, BALL_R, (L, W), hubs,
                                                      {k: sorted(v) for k, v in by_slot.items()}, seed=fseed, spawns=spawns,
                                                      p_collect=a.p_collect, **fs_kw)
        n_hub = sum(i["aimed_at_hub"] for i in shot_info)
        print(f"shots: {len(shots)} launched by the last frame, {n_hub} at a hub, {sum('scored_frame' in i for i in shot_info)} went in, "
              f"{sum('exit_frame' in i for i in shot_info)} came out again, {sum(s_ is not None for s_ in spawns)} rolling on the floor, "
              f"{sum(i.get('left_field', False) for i in shot_info)} out of the field, stuck in a hub and pushed out: {sev[-1]['stuck_in_hub']}")
        n_fl = len(fl)
        zz = zz[0] if zz else None                       # (F, N) ball centre heights, with the bumps
        STATE = {1: "flight", 2: "in_hub", 3: "floor", 4: "outside"}

        def shot_at(j):
            rack = shot_info[j].get("rack_ball")
            def fn(f):
                if rack and f < shot_info[j]["launch_frame"]:
                    return outposts.before(rack, f)
                i = f - f0t
                if not 0 <= i < len(sstate) or sstate[i, j] == 0:
                    return None
                if sstate[i, j] == 3:
                    if not present[i, n_fl + j]:
                        return None                  # collected by a robot
                    return [float(xy[i, n_fl + j, 0]), float(xy[i, n_fl + j, 1]),
                            BALL_R if zz is None else float(zz[i, n_fl + j])], "floor"
                return [float(v) for v in spos[i, j]], STATE[int(sstate[i, j])]
            return fn
        at = lambda f: int(np.clip(f - f0t, 0, len(xy) - 1))                       # noqa: E731
        gone_at, ball_tracks = [], {}
        # All staged balls use the same key clock. Overlapping neighbours
        # of consecutive frames take the last sample, just as for stills.
        sample = {s+d: at(f+d) for s, f in zip(bfr, src) for d in (-1, 0, 1)}
        fs_ = sorted(sample)
        rows = np.array([sample[s] for s in fs_])
        shown = np.array([at(f) for f in src])
        for n in range(len(fl)):
            gone = np.flatnonzero(~present[shown, n])
            gone_at.append(int(bfr[gone[0]]) if len(gone) else None)
            pts = xy[rows, n]
            if zz is not None:
                pts = np.column_stack((pts, zz[rows, n]))
            fl[n][0], fl[n][1] = float(pts[0, 0]), float(pts[0, 1])                # where it is at the first frame
            if zz is not None:
                fl[n][2] = float(pts[0, 2])
            if np.abs(pts - pts[0]).max() < 1e-3:
                continue
            changed = np.abs(np.diff(pts, axis=0)).max(axis=1) > 2e-4
            keep = np.flatnonzero(np.r_[True, changed] | np.r_[changed, True])
            # keys [frame, x, y] or, with the bumps, [frame, x, y, z] (baku_render.js keys the height too)
            ball_tracks[str(n)] = [[fs_[i]] + [round(float(v), 4) for v in pts[i]] for i in keep]
        fuel_truth = dict(source_frames=np.array(src), xy=xy[shown, :n_fl], present=present[shown, :n_fl])
        if zz is not None:                                # the height of each ball's centre (on a bump: above it)
            fuel_truth["z"] = zz[shown, :n_fl]
        print(f"fuel: {len(fl)} on the floor at the start, {int((~present[at(max(src)), :n_fl]).sum())} collected by the last frame "
              f"({collected}), {len(ball_tracks)} balls move in these frames")
        if zz is not None:
            ii_ = [at(f) for f in src]
            up = (zz[ii_] > BALL_R + 1e-4) & present[ii_]
            print(f"fuel on the bumps: {int(up.any(0).sum())} floor balls ride a bump at some point ({int(up.any(0)[:n_fl].sum())} "
                  f"of the staged ones), {int(up.sum())} ball-frames off the carpet, highest centre "
                  f"{float(zz[ii_].max()) / IN:.2f} in")
            if a.fuel_floor == "field":
                onb = up & FM.near_bump(xy[ii_][..., 0], xy[ii_][..., 1], BALL_R)
                print(f"fuel on the field's other parts: {int((up & ~onb).any(0).sum())} floor balls on or against a depot "
                      f"tube or a tower plate at some point, {int((up & ~onb).sum())} ball-frames")
    else:
        fl = floor_balls(rng)
    fl_at, fl_info = {}, {}                           # per launched ball: frame -> (xyz, state) or None
    if a.field == "v2":
        for j, info in enumerate(shot_info):
            fl_at[j], fl_info[j] = shot_at(j), info
    else:
        fields = fr["launches"]["fields"]
        for j, row in enumerate(fr["launches"]["rows"]):
            ff = flight_fn(row, fields, fps)
            if ff and ff[1] >= min(src) and ff[0] <= max(src):
                fl_at[j] = (lambda f, ff=ff: (ff[2](f).tolist(), "flight") if ff[0] <= f <= ff[1] else None)
                fl_info[j] = ff[3]
    if a.team_shooters:
        # Do not scan every potential flight again at every truth frame.
        on_frame = {f: [] for f in src}
    for j, fn in fl_at.items():
        nm = f"flight_{j}"
        if a.team_shooters:
            mask = sstate[shown, j]
            show = (mask != 0) & ((mask != 3) | present[shown, n_fl+j])
            if fl_info[j].get("rack_ball"):
                show |= np.asarray(src) < fl_info[j]["launch_frame"]
            exposed = np.flatnonzero(show)
            times = ((bfr[i], src[i]) for i in exposed)
        else:
            times = zip(bfr, src)
        for s, f in times:
            cur = fn(f)
            if cur is None:
                continue
            if a.team_shooters:
                on_frame[f].append(j)
            for d in (-1, 0, 1):
                keys.setdefault(nm, {})[s + d] = list((fn(f + d) or cur)[0]) + [0.0]
            vis.setdefault(nm, {})[s] = True
    flights = [j for j in fl_at if f"flight_{j}" in keys]

    layout = BC.layout_for(a.match) if a.layout == "auto" else a.layout
    screen = None
    if layout != "ontario":
        # The layout's field picture is taller than the pipeline's 540-row window (the championship's fills rows 0-702,
        # the window being rows 160-699 of it): the render covers the whole picture, the same camera with its principal
        # point moved down by the window's first row; the truth stays in the window's pixels.
        lay = BC.LAYOUTS[layout]
        y0, fh = lay["field"]["window_y0"], lay["field"]["rows"][1] - lay["field"]["rows"][0]
        scam = dict(cam, cy=cam["cy"] + y0)
        screen = dict(layout=layout, fitted=scam, size=[SC.OUT_W, fh], window_y0=y0,
                      note="the field picture the render covers; 'fitted' (the window's camera) is the truth's")
        plan = SC.pinhole_plan(scam, supersample=a.supersample, out_size=(SC.OUT_W, fh))
        if cal.get("source_ranges"):
            import timed_field
            plan=timed_field.include(plan,screen,cal['source_ranges'])
        print(f"layout: {layout}; field picture {SC.OUT_W} x {fh}, the 540-row window from row {y0}")
    else:
        plan = SC.pinhole_plan(cam, supersample=a.supersample)
    venue = a.venue if a.venue != "auto" else VN.pick(a.camera_from or a.match)
    seating = dict(outpost=True) if outposts and venue == "arena" else None
    static = (FM.field_scene(out / "tags") + (VN.build(venue, a.seed, out / "tags", meta.get("teams_schedule"), people_clock(bfr, src, fps), seating) if venue != "plain" else FM.venue_waterloo())) \
        if a.field == "v2" else None
    movers = [o for o in static or [] if o["kind"] == "mover"]      # people's moving pieces, each with its own keys
    if static:
        static = [o for o in static if o["kind"] != "mover"]
        print(f"people: {len(movers)} moving pieces, {sum(len(m['frames']) for m in movers):,} keys, {sum(len(m['faces']) for m in movers):,} faces")
        print(f"venue: {venue}, {sum(1 for o in static if o['role'] == 'venue')} still objects, "
              f"{sum(len(o['faces']) for o in static if o['role'] == 'venue' and o['kind'] == 'mesh'):,} faces")
        if screen:
            # The taller field picture looks above the far floor seats, where only the hall (venue.hall: ceiling,
            # tiered seats, walls) stands; it is drawn in the bottom views only, so the field view showed black there.
            # Shown in every view for these layouts (Ontario's 540 rows never reach it).
            hall = [o for o in static if o.get("views_only")]
            for o in hall:
                o["views_only"] = False
            if hall:
                print(f"venue: the hall's {len(hall)} parts shown in the field view too (its picture reaches above the far seats)")
    cad = None
    if a.cad and a.field == "v2":
        n0 = len(static)
        static = [o for o in static if o["role"] == "venue" or CAD_KEEP.search(o["name"])]
        # The CAD's origin is the centre of the field with red toward -x; this frame has blue at x = 0. Half a turn.
        cad = dict(path=a.cad, matrix=[[-1, 0, 0, FM.L / 2], [0, -1, 0, FM.W / 2], [0, 0, 1, 0], [0, 0, 0, 1]],
                   rules=CAD_RULES, recolor=CAD_RECOLOR, split_x=FM.L / 2)
        for o in static:                                             # clear of the CAD's vinyl, which is on the face itself
            if "hub_sign" in o["name"]:
                for c in o["corners"]:
                    c[1] += 0.004 * (1 if c[1] > FM.CY else -1)
        print(f"cad: field structures from {a.cad}; {n0 - len(static)} hand-built parts left out, {len(static)} kept")
    hub_lights, dynamic_text = None, {}
    if a.field == "v2":
        # Printed graphics from FIRST's own files where they are at hand (field_art), else the plain stand-ins.
        art = FA.write(out / "tags", Path(a.art)) if a.art else None
        if art:
            static = [o for o in static if "hub_sign" not in o["name"]]
            static += FM.field_graphics(art, 0.012 if cad else 0.006)
        else:
            static += FM.hub_sign_text(0.010 if cad else 0.006) + FM.tower_graphic(0.012 if cad else 0.004)
        print("graphics: " + ("FIRST's logo files and sponsor band photo" if art else "plain stand-ins (FIRST's files not found)"))
        static += FM.team_signs(meta["teams_schedule"])
        clock = {s: FM.timer_text(f, meta["events"], fps) for s, f in zip(bfr, src)}
        dynamic_text = {f"match_timer_{al}_digits": clock for al in ("red", "blue")}
        if cad:
            static += FM.hub_net_panels()
        # A hub's lights are on while it is active [GM 6.4]: the export lists which hub is active in each period.
        lit = hub_lit_fn(meta)
        hub_lights = dict(mats={al: [f"{al}_glow", f"{al}_lit", f"{al}_inner"] for al in ("red", "blue")},
                          off={al: [s for s, f in zip(bfr, src) if not lit(al, f)] for al in ("red", "blue")},
                          off_color=[0.70, 0.70, 0.72])
        print("hub lights: frames with a hub dark: " + ", ".join(f"{al} {len(v)}" for al, v in hub_lights["off"].items()))
    views, overlay = [], None
    if a.views == "auto" and a.field == "v2":
        views = HC.views(a.camera_from or a.match) if layout == "ontario" else HC.views_for_layout(BC.LAYOUTS[layout])
        overlay = broadcast_overlay(a.match, meta, fr)
        if layout != "ontario" and BC.LAYOUTS[layout]["bar"].get("style") == "playoff":
            playoff_overlay(a.match, meta, overlay)
        if scoring is not None:                      # the bars count the simulated balls, not the real match's
            overlay["read"] = SP.bar_read(overlay.get("read"), shot_info)
            if not a.raw_bar:                        # digits misread for a moment would show as jumps of the score
                overlay["read"], left_out = bar_clean.clean(overlay["read"], overlay["events"]["match_end"])
                print("score bar: misread moments left out:", left_out)
            overlay["fuel_from"] = "simulated"
            if a.sim_targets:
                for al in ("red", "blue"):
                    key = f"{al}_fuel_target"
                    targets = list(dict.fromkeys(t for _, t in overlay["read"].get(key, []) if t))
                    if targets and targets == sorted(targets):
                        steps = [[0, targets[0]]]
                        for f, count in overlay["read"][f"{al}_fuel"]:
                            if len(steps) < len(targets) and count >= steps[-1][1]:
                                steps.append([f, targets[len(steps)]])
                        overlay["read"][key] = steps
        print(f"views: {', '.join(v['name'] for v in views)} (cameras fitted from {views[0]['fitted_from']}); "
              f"score bar: {'fuel and scores from the simulated balls' if scoring is not None else 'the real match as the pipeline read it' if overlay['read'] else 'no read of the real one, timer only'}")
    job = dict(
        match=a.match, fps=fps, source_frames=src, blender_frames=bfr, views=views, overlay=overlay, movers=movers,
        camera=dict(matrix_world=SC.blender_matrix_world(cam).tolist(), pinhole=plan.to_dict(),
                    cycles_polynomial=SC.cycles_polynomial(cam), fitted=cam),
        materials={**FM.MATERIALS, **RK.MATERIALS, **VN.MATERIALS} if a.field == "v2" else MATERIALS,
        lights=LIGHTS + (VN.lights(venue) if a.field == "v2" and venue != "plain" else []),
        world=dict(color=[0.02, 0.02, 0.025], strength=1.0),
        cad=cad, hub_lights=hub_lights, dynamic_text=dynamic_text, static=static if a.field == "v2"
        else (field_scene(out / "tags") + venue_scene()),
        floor_balls=dict(r=BALL_R, mat="fuel", points=fl, gone_at=gone_at, tracks=ball_tracks),
        robots=[dict(name=f"robot_{slot}", slot=slot, id=i + 1, **{k: robots[slot][k] for k in ("team", "alliance", "parts")})
                for i, slot in enumerate(robots)],
        flight_balls=[dict(name=f"flight_{j}", r=BALL_R, mat="fuel") for j in flights],
        keys={n: [[b] + v for b, v in sorted(k.items())] for n, k in keys.items()},
        visible={n: sorted(v) for n, v in vis.items()},
        id_colors={"robot_" + slot: c for slot, c in zip(robots, ([1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]))}
                  | {"ball": [1, 1, 1], "tag": [0.5, 0.5, 0.5]},     # tags: so finish.py can redraw them where they show
    )
    if outposts:
        outposts.stage(job)
    if surf is not None:                  # fuel on the bumps as drawn (absent: a job of the flat-floor fuel)
        job["fuel_floor"] = a.fuel_floor
    if overlay and overlay.get("read"):   # fill the gaps in the real bar's clock (clock_fill.py); gap-free jobs unchanged
        if (cf := CF.fill(job)) and cf.get("gaps"):
            overlay["clock_fill"] = cf
    if overlay and hub_fill:              # which shift changes the export lacked and where they were placed
        overlay["hub_schedule_fill"] = hub_fill
    if a.sync_wall_clock and overlay and dynamic_text:
        for s, f in zip(bfr, src):
            seconds = BC.state(job, f)["timer_s"]
            if seconds is not None:
                clock[s] = f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"
    if screen:                            # only for a layout other than Ontario's: Ontario jobs stay as they were
        job["layout"] = layout
        job["camera"]["screen"] = screen
        job["camera"]["cycles_polynomial"] = SC.cycles_polynomial(screen["fitted"], out_size=tuple(screen["size"]))
    timed=cal.get('source_ranges',[])
    if timed:
        job['camera']['source_ranges']=timed
    (out / "job.json").write_text(json.dumps(job))

    # ---- 3D truth (the 2D truth is added by finish.py from the fitted camera and the rendered ID pass)
    frames = []
    base_cam=cam
    for s, f in zip(bfr, src):
        if timed:
            cam=timed_field.select(base_cam,timed,f)
        rs = []
        for slot, m in robots.items():
            x, y, yaw, sp = pose(slot, f)
            z, pt, rl = tilt(slot, f)
            R = RS.rotation(yaw, pt, rl)
            P = np.array(m["corners"]) @ R.T + [x, y, z]
            uv = SC.project(cam, P)
            b = SC.project(cam, [R @ [0, 0, BUMPER_H] + [x, y, z]])[0]      # the bumper's real centre, tilted and raised
            rs.append(dict(slot=slot, team=m["team"], alliance=m["alliance"], x=x, y=y, z=z, yaw=yaw, pitch=pt, roll=rl, speed=sp,
                           outer=m["outer"], top=m["top"], bumper_uv=b.tolist(),
                           box_amodal=[float(uv[:, 0].min()), float(uv[:, 1].min()), float(uv[:, 0].max()), float(uv[:, 1].max())]))
        bs = []
        if a.team_shooters and on_frame[f]:
            now = [fl_at[j](f) for j in on_frame[f]]
            uv = SC.project(cam, [p for p, _ in now])
            bs = [dict(flight=j, xyz=list(coords) if a.precise_flight_truth else [round(v, 4) for v in coords], state=state,
                       uv=point.tolist() if a.precise_flight_truth else [round(float(v), 2) for v in point], slot=fl_info[j].get("slot"))
                  for j, (coords, state), point in zip(on_frame[f], now, uv)]
        active = [] if a.team_shooters else [(j, cur) for j in flights if (cur := fl_at[j](f))]
        if active:
            pixels = SC.project(cam, [cur[0] for _, cur in active], pointwise=True)
            for (j, cur), pixel in zip(active, pixels):
                if scoring is not None:               # the ball's own record is in 'launches', under the same flight number
                    bs.append(dict(flight=j, xyz=[round(v, 4) for v in cur[0]], state=cur[1],
                                   uv=[round(float(v), 2) for v in pixel], slot=fl_info[j].get("slot")))
                else:
                    bs.append(dict(flight=j, xyz=cur[0], state=cur[1], uv=pixel.tolist(), **fl_info[j]))
        frames.append(dict(source_frame=f, blender_frame=s, t=(f - meta["events"]["match_start"]) / fps, robots=rs, flight_balls=bs))
    cam=base_cam
    truth = dict(match=a.match, fps=fps, camera=cam, teams={s: robots[s]["team"] for s in robots}, contact=contact,
                 note="positions from the real match's tracks, moved where needed so robots touch but do not overlap each other "
                      "or the structures; ride over the bumps simulated; headings, robot shapes and floor fuel invented; "
                      "launched fuel is simulated from each detected launch (shot_sim.py): flight with drag, the hub's funnel, "
                      "through the hub and out, then rolling on the floor; state says which",
                 floor_balls=fl, frames=frames,
                 launches=[dict(flight=j, **fl_info[j]) for j in flights],
                 score_events=dict(alliance_fuel=fr.get("alliance_fuel"), final=meta.get("final"),
                                   note="the REAL match's fuel counts; with scripted shots they do not describe this video" if scoring else None),
                 scoring=scoring)
    if surf is not None:
        truth["fuel_floor"] = ("bumps: floor fuel and launched fuel stand on and roll over the bumps as drawn; a ball's "
                               "xyz is its centre (on a bump, above the bump's surface, not the carpet)")
        if a.fuel_floor == "field":
            truth["fuel_floor"] = ("field: floor fuel and launched fuel stand on and roll over the bumps, the depots' tubes "
                                   "and the tower bases' plates as drawn, and stop against the trench bases, the tower "
                                   "uprights and the wall faces; a ball's xyz is its centre (above whatever it rests on)")
    if scoring is not None:
        truth["note"] = ("robot positions from the real match's tracks, moved where needed so robots touch but do not overlap each other "
                         "or the structures; ride over the bumps simulated; headings, robot shapes and floor fuel invented. "
                         "Launches are scripted (shot_plan.py): every robot launch has its robot, and its outcome is what the "
                         "physics did (shot_sim.py). 'scoring' has the totals per robot; 'launches' has every ball. Human "
                         "players' throws are the real match's detected ones, replayed.")
    if outposts:
        truth["note"] = truth["note"].replace("the real match's detected ones, replayed.",
            "simulated from timed hand releases. A rack_ball follows one ID through chute, lift, hand and flight.")
    if observed:
        truth["appearance_headings"] = sorted(set(observed) & set(robots))
        truth["note"] = truth["note"].replace("headings, robot shapes", "headings estimated for "
                          + ", ".join(truth["appearance_headings"]) + " and inferred from motion for the others; robot shapes")
    if a.position_marks:
        truth["position_marks"] = marks
        truth["note"] += " Position marks adjust the indicated tracks before resolving contacts."
    if a.guide_crossings:
        truth["note"] += " Narrow passages and close passes use the surrounding track to plan a way through."
    if a.team_shooters:
        truth["note"] += (" Each release gives the outlet name, volley_id and actual volley_size. turret_angle_rad "
                          "is relative to the intake in the chassis plane, positive to the left. axis_bearing_rad "
                          "is the field azimuth before scatter. velocity_xyz_mps is the initial world velocity.")
    if timed:
        truth["source_ranges"]=timed
    (out / "truth3d.json").write_text(json.dumps(truth))
    if scoring is not None:                   # the scoring truth alone, small enough to hand around
        (out / "scoring_truth.json").write_text(json.dumps(dict(
            match=a.match, simulated=True, fps=fps, events=meta["events"], teams=truth["teams"],
            note="Simulated match. Every robot launch is listed with its robot and what became of it. 'scored' means the ball "
                 "dropped through the hub's throat; 'counted' is false when that hub was dark at that moment. Frames are the "
                 "video's source frames: video frame 0 is source frame %d." % src[0],
            first_source_frame=src[0], scoring=scoring, launches=truth["launches"],
            **({"hub_schedule_fill": hub_fill} if hub_fill else {}),
            bar=dict(fuel_from="simulated", **{k: (overlay or {}).get("read", {}).get(k) for k in
                                               ("red_fuel", "blue_fuel", "red_score", "blue_score")})), indent=1))
    if fuel_truth is not None:                # exact floor fuel per frame: xy in metres, present = still on the floor
        np.savez_compressed(out / "floor_fuel.npz", **fuel_truth)
    n_obj = len(job["static"]) + len(fl) + sum(len(r["parts"]) for r in job["robots"]) + len(flights)
    print(f"job: {len(src)} frames (source {src[0]}..{src[-1]}), {n_obj} objects, {len(flights)} flights, "
          f"pinhole render {plan.width}x{plan.height} ({plan.width * plan.height / 1e6:.1f} MP) -> {out}/job.json "
          f"({(out / 'job.json').stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
