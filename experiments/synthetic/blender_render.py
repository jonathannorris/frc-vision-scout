"""Render a job written by build_job.py. Runs inside Blender (written for 4.5 LTS), headless:

    blender -b --factory-startup -P blender_render.py -- --job <dir> [--engine CYCLES|EEVEE] [--samples 16]
        [--device CPU|GPU] [--lens pinhole|polynomial] [--mode full|composite] [--no-blur] [--no-id]
        [--frames 0,5,9] [--scale 1.0] [--threads 8] [--exposure 0]

Writes <dir>/render_<tag>/beauty_<i>.png (and id_<i>.png: a flat-colour picture where each robot and the balls have
their own colour and everything else is black) plus timing.json. <i> indexes job["blender_frames"].

Knows nothing about the game: it draws the boxes, quads, balls, texts, lights and camera the job lists.
--lens pinhole renders an ordinary perspective picture that finish.py warps to the fitted broadcast lens;
--lens polynomial uses Cycles' fisheye polynomial camera directly (Cycles only).
--mode composite makes the field and venue invisible but still hiding what is behind them (holdouts) and keeps a
transparent background, so robots and balls can be laid over a real empty-field picture.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Matrix


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--engine", default="CYCLES")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--lens", default="pinhole")
    ap.add_argument("--mode", default="full")
    ap.add_argument("--no-blur", action="store_true")
    ap.add_argument("--no-id", action="store_true")
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--frames", default=None)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--tag", default=None)
    return ap.parse_args(argv)


A = parse()
JOB_DIR = Path(A.job)
JOB = json.loads((JOB_DIR / "job.json").read_text())
TAG = A.tag or f"{A.engine.lower()}_{A.lens}_{A.mode}_s{A.samples}"
OUT = JOB_DIR / f"render_{TAG}"
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()

# ---------------------------------------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection
try:
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
except Exception as e:  # noqa: BLE001
    print("interpolation preference not set:", e)

# ---------------------------------------------------------------------------------------------- materials
MATS, ID_MATS = {}, {}


def make_material(name, spec):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*spec["color"], 1.0)
    b.inputs["Roughness"].default_value = spec.get("rough", 0.5)
    b.inputs["Metallic"].default_value = spec.get("metallic", 0.0)
    if spec.get("alpha", 1.0) < 1.0:
        b.inputs["Alpha"].default_value = spec["alpha"]
        for attr, val in (("blend_method", "BLEND"), ("surface_render_method", "BLENDED")):
            try:
                setattr(m, attr, val)
            except Exception:  # noqa: BLE001
                pass
    if spec.get("emission"):
        b.inputs["Emission Color"].default_value = (*spec["color"], 1.0)
        b.inputs["Emission Strength"].default_value = spec["emission"]
    if spec.get("crowd"):          # blotchy coloured cells standing in for spectators
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 3.0
        mix = nt.nodes.new("ShaderNodeMixRGB") if hasattr(bpy.types, "ShaderNodeMixRGB") else None
        if mix is not None:
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1.0
            mix.inputs[1].default_value = (0.35, 0.35, 0.35, 1)
            nt.links.new(vor.outputs["Color"], mix.inputs[2])
            nt.links.new(mix.outputs[0], b.inputs["Base Color"])
        else:
            nt.links.new(vor.outputs["Color"], b.inputs["Base Color"])
    return m


def image_material(name, path):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path))
    tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6
    return m


def flat_material(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*rgb, 1.0)
    e.inputs["Strength"].default_value = 1.0
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs["Surface"])
    return m


for n, s in JOB["materials"].items():
    MATS[n] = make_material(n, s)
for n, c in JOB["id_colors"].items():
    ID_MATS[n] = flat_material("id_" + n, c)
ID_MATS["none"] = flat_material("id_none", (0, 0, 0))

# ---------------------------------------------------------------------------------------------- meshes
cube = bpy.data.meshes.new("unit_cube")
cube.from_pydata([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)], [],
                 [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
cube.update()
cube.materials.append(None)


def sphere_mesh(seg=12, rings=8):
    v, f = [(0, 0, 1)], []
    for i in range(1, rings):
        t = math.pi * i / rings
        for j in range(seg):
            p = 2 * math.pi * j / seg
            v.append((math.sin(t) * math.cos(p), math.sin(t) * math.sin(p), math.cos(t)))
    v.append((0, 0, -1))
    for j in range(seg):
        f.append((0, 1 + j, 1 + (j + 1) % seg))
    for i in range(rings - 2):
        for j in range(seg):
            a, b = 1 + i * seg + j, 1 + i * seg + (j + 1) % seg
            f.append((a, a + seg, b + seg, b))
    last = len(v) - 1
    base = 1 + (rings - 2) * seg
    for j in range(seg):
        f.append((last, base + (j + 1) % seg, base + j))
    m = bpy.data.meshes.new("unit_sphere")
    m.from_pydata(v, [], f)
    m.update()
    for p in m.polygons:
        p.use_smooth = True
    m.materials.append(None)
    return m


sphere = sphere_mesh()
OBJS = []      # (object, role, id key or None, real material)


def register(ob, role, idkey, mat):
    slot = ob.material_slots[0]
    slot.link = "OBJECT"
    slot.material = mat
    OBJS.append((ob, role, idkey, mat))


def add_box(name, loc, size, yaw, mat, role, idkey=None, parent=None):
    ob = bpy.data.objects.new(name, cube)
    col.objects.link(ob)
    M = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Diagonal((*size, 1.0))
    if parent is not None:
        ob.parent = parent
        ob.matrix_local = M
    else:
        ob.matrix_world = M
    register(ob, role, idkey, MATS[mat])
    return ob


def add_ball(name, loc, r, mat, role, idkey="ball", parent=None):
    ob = bpy.data.objects.new(name, sphere)
    col.objects.link(ob)
    M = Matrix.Translation(loc) @ Matrix.Diagonal((r, r, r, 1.0))
    if parent is not None:
        ob.parent = parent
        ob.matrix_local = M
    else:
        ob.matrix_world = M
    register(ob, role, idkey, MATS[mat])
    return ob


def add_quad(name, corners, mat, role):
    m = bpy.data.meshes.new(name)
    m.from_pydata([tuple(c) for c in corners], [], [(3, 2, 1, 0)])    # bl, br, tr, tl: counter-clockwise from the front
    m.update()
    uv = m.uv_layers.new(name="uv")
    for loop, t in zip(m.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[loop.index].uv = t
    m.materials.append(None)
    ob = bpy.data.objects.new(name, m)
    col.objects.link(ob)
    register(ob, role, None, mat)
    return ob


def add_text(name, body, height, matrix, mat, role, idkey, parent):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    cu.size = height / 0.7                      # capital height of the built-in font is about 0.7 of its size
    cu.materials.append(None)
    ob = bpy.data.objects.new(name, cu)
    col.objects.link(ob)
    ob.parent = parent
    ob.matrix_local = Matrix(matrix)
    register(ob, role, idkey, MATS[mat])
    return ob


# ---------------------------------------------------------------------------------------------- build
for s in JOB["static"]:
    if s["kind"] == "box":
        add_box(s["name"], s["loc"], s["size"], s.get("yaw", 0.0), s["mat"], s["role"])
    elif s["kind"] == "quad":
        mat = image_material(s["name"], JOB_DIR / "tags" / s["image"]) if s.get("image") else MATS[s["mat"]]
        add_quad(s["name"], s["corners"], mat, s["role"])
fb = JOB["floor_balls"]
for i, p in enumerate(fb["points"]):
    add_ball(f"fuel_{i}", p, fb["r"], fb["mat"], "ball")
DYN = {}
for r in JOB["robots"]:
    root = bpy.data.objects.new(r["name"], None)
    col.objects.link(root)
    DYN[r["name"]] = root
    for i, p in enumerate(r["parts"]):
        nm = f"{r['name']}_{i}"
        if p["kind"] == "box":
            add_box(nm, p["loc"], p["size"], 0.0, p["mat"], "robot", r["name"], root)
        elif p["kind"] == "ball":
            add_ball(nm, p["loc"], p["r"], p["mat"], "robot", r["name"], root)
        elif p["kind"] == "text":
            add_text(nm, p["body"], p["height"], p["matrix"], p["mat"], "robot", r["name"], root)
for b in JOB["flight_balls"]:
    DYN[b["name"]] = add_ball(b["name"], (0, 0, -5), b["r"], b["mat"], "ball")

for i, l in enumerate(JOB["lights"]):
    ld = bpy.data.lights.new(f"light_{i}", "AREA")
    ld.size, ld.energy, ld.color = l["size"], l["power"], l["color"]
    lo = bpy.data.objects.new(f"light_{i}", ld)
    lo.location = l["loc"]
    col.objects.link(lo)
world = bpy.data.worlds.new("world")
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (*JOB["world"]["color"], 1.0)
bg.inputs["Strength"].default_value = JOB["world"]["strength"]
scene.world = world

# ---------------------------------------------------------------------------------------------- animation
for name, ks in JOB["keys"].items():
    ob = DYN[name]
    ob.rotation_mode = "XYZ"
    for bf, x, y, z, yaw, *_tilt in ks:      # tilt over the bumps is not applied by this renderer
        ob.location = (x, y, z)
        ob.rotation_euler = (0.0, 0.0, yaw)
        ob.keyframe_insert("location", frame=bf)
        ob.keyframe_insert("rotation_euler", frame=bf)
VISIBLE = {n: set(v) for n, v in JOB["visible"].items()}

# ---------------------------------------------------------------------------------------------- camera
C = JOB["camera"]
cd = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cd)
col.objects.link(cam)
cam.matrix_world = Matrix(C["matrix_world"])
scene.camera = cam
cd.clip_start, cd.clip_end = 0.5, 300.0
cd.sensor_fit = "HORIZONTAL"
CROP = None
if A.lens == "pinhole":
    p = C["pinhole"]
    cd.type = "PERSP"
    cd.sensor_width = p["sensor_width_mm"]
    cd.lens = p["lens_mm"]
    RES = (p["width"], p["height"])
else:
    p = C["cycles_polynomial"]
    cd.type = "PANO"
    cd.sensor_width = p["sensor_width_mm"]
    pc = getattr(cd, "cycles", cd)
    for holder in (cd, pc):
        try:
            holder.panorama_type = "FISHEYE_LENS_POLYNOMIAL"
            holder.fisheye_fov = p["fisheye_fov_rad"]
            for i, k in enumerate(p["fisheye_polynomial"]):
                setattr(holder, f"fisheye_polynomial_k{i}", k)
            print("polynomial lens set on", holder)
            break
        except Exception as e:  # noqa: BLE001
            print("polynomial lens not on", holder, e)
    RES = tuple(p["render_size"])
    scene.render.pixel_aspect_x, scene.render.pixel_aspect_y = p["pixel_aspect"]
    CROP = p["crop"]

r = scene.render
r.resolution_x, r.resolution_y = RES
r.resolution_percentage = int(round(100 * A.scale))
r.image_settings.file_format = "PNG"
r.image_settings.compression = 15
r.use_motion_blur = not A.no_blur
r.motion_blur_shutter = 0.5
r.fps = int(round(JOB["fps"]))
if A.threads:
    r.threads_mode, r.threads = "FIXED", A.threads
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = A.exposure
r.dither_intensity = 0.0

ENGINE = "CYCLES" if A.engine.upper() == "CYCLES" else None
if ENGINE is None:
    names = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    ENGINE = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in names else "BLENDER_EEVEE"
DEVICE_NOTE = "cpu"


def setup_engine(samples, beauty=True):
    r.engine = ENGINE
    if ENGINE == "CYCLES":
        cy = scene.cycles
        cy.samples = samples
        cy.use_adaptive_sampling = False
        cy.use_denoising = beauty and not A.no_denoise
        cy.max_bounces = 4 if beauty else 0
        cy.pixel_filter_type = "BLACKMAN_HARRIS" if beauty else "BOX"
        cy.filter_width = 1.5 if beauty else 0.01
        if A.device.upper() == "GPU":
            global DEVICE_NOTE
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for t in ("OPTIX", "CUDA", "HIPRT", "HIP", "METAL", "ONEAPI"):
                try:
                    prefs.compute_device_type = t
                    prefs.get_devices()
                    devs = [d for d in prefs.devices if d.type == t]
                    if devs:
                        for d in prefs.devices:
                            d.use = d.type == t
                        cy.device = "GPU"
                        DEVICE_NOTE = f"gpu {t}: " + ", ".join(d.name for d in devs)
                        break
                except Exception:  # noqa: BLE001
                    continue
            else:
                DEVICE_NOTE = "cpu (no GPU device found by Cycles)"
        else:
            cy.device = "CPU"
    else:
        scene.eevee.taa_render_samples = samples
        for attr, val in (("use_raytracing", False),):
            try:
                setattr(scene.eevee, attr, val)
            except Exception:  # noqa: BLE001
                pass


def set_pass(id_pass):
    composite = A.mode == "composite"
    r.film_transparent = composite and not id_pass
    r.image_settings.color_mode = "RGBA" if r.film_transparent else "RGB"
    r.use_motion_blur = (not A.no_blur) and not id_pass
    for ob, role, idkey, mat in OBJS:
        slot = ob.material_slots[0]
        slot.material = ID_MATS.get(idkey or "none", ID_MATS["none"]) if id_pass else mat
        ob.is_holdout = composite and not id_pass and role in ("field", "venue")
    bg.inputs["Strength"].default_value = 0.0 if id_pass else JOB["world"]["strength"]
    for o in bpy.data.objects:
        if o.type == "LIGHT":
            o.hide_render = id_pass


frames = JOB["blender_frames"]
todo = [int(i) for i in A.frames.split(",")] if A.frames else list(range(len(frames)))
times = []
build_s = time.time() - T0
print(f"scene built in {build_s:.1f} s: {len(OBJS)} objects; engine {ENGINE}; render {RES} x {A.scale}", flush=True)
for i in todo:
    bf = frames[i]
    scene.frame_set(bf)
    for name, ob in DYN.items():
        if name in VISIBLE or name.startswith("flight_"):
            ob.hide_render = bf not in VISIBLE.get(name, ())
    rec = dict(index=i, blender_frame=bf)
    for kind in (("beauty",) if A.no_id else ("beauty", "id")):
        set_pass(kind == "id")
        setup_engine(A.samples if kind == "beauty" else 1, beauty=kind == "beauty")
        r.filepath = str(OUT / f"{kind}_{i:05d}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        rec[kind + "_s"] = round(time.time() - t, 3)
    times.append(rec)
    print("frame", rec, flush=True)

info = dict(tag=TAG, engine=ENGINE, device=DEVICE_NOTE, samples=A.samples, lens=A.lens, mode=A.mode,
            motion_blur=not A.no_blur, denoise=not A.no_denoise, resolution=[int(RES[0] * A.scale), int(RES[1] * A.scale)],
            crop=CROP, scale=A.scale, threads=A.threads or "auto", blender=bpy.app.version_string,
            scene_build_s=round(build_s, 2), frames=times, total_s=round(time.time() - T0, 2))
(OUT / "timing.json").write_text(json.dumps(info, indent=1))
print("done", OUT, flush=True)
