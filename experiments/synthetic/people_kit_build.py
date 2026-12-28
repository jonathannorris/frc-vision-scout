"""Read the Rocketbox people (Microsoft, MIT licence) into small packs that people_kit.py can pose.

    people_kit_build.py --src FOLDER_OF_PEOPLE --out KIT_FOLDER [--only Male_Adult_09] [--size 1024]

Each person folder holds one .fbx (mesh in several levels of detail, skinned to a biped) and its colour pictures.
A pack (<name>.npz) holds for a near and a far level: vertices in metres, standing in the bind pose, x forward, y left,
z up, triangles, texture coordinates, a picture per triangle, and four joint weights per vertex, plus the joints' places.
The pictures become PNGs; the body's alpha marks the shirt, whose cloth is stored grey so that it can take any colour.
No Blender needed: the few parts of binary FBX used here are read directly.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import zlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import people_sleeves


# ------------------------------------------------------------------------------------------------ binary FBX
def fbx(path):
    b = Path(path).read_bytes()
    if b[:18] != b"Kaydara FBX Binary":
        raise ValueError(f"{path} is not a binary FBX")
    version = struct.unpack_from("<I", b, 23)[0]
    head, wide = ("<QQQB", 25) if version >= 7500 else ("<IIIB", 13)

    def prop(o):
        t, o = chr(b[o]), o + 1
        if t in "YCIFDL":
            f = dict(Y="<h", C="<?", I="<i", F="<f", D="<d", L="<q")[t]
            return struct.unpack_from(f, b, o)[0], o + struct.calcsize(f)
        if t in "SR":
            n = struct.unpack_from("<I", b, o)[0]
            s = b[o+4:o+4+n]
            return (s.decode("utf8", "replace") if t == "S" else s), o + 4 + n
        n, enc, size = struct.unpack_from("<III", b, o)
        raw = b[o+12:o+12+size]
        kind = dict(f="<f4", d="<f8", l="<i8", i="<i4", b="?")[t]
        return np.frombuffer(zlib.decompress(raw) if enc else raw, kind, n), o + 12 + size

    def node(o):
        end, count, _, name = struct.unpack_from(head, b, o)
        if not end:
            return None, o + wide
        key = b[o+wide:o+wide+name].decode()
        o += wide + name
        props = []
        for _ in range(count):
            p, o = prop(o)
            props.append(p)
        kids = []
        while o < end:
            k, o = node(o)
            if k is None:
                break
            kids.append(k)
        return (key, props, kids), end

    o, top = 27, {}
    while o < len(b) - 200:
        n, o = node(o)
        if n is None:
            break
        top[n[0]] = n
    return top


def kid(n, *names):
    for name in names:
        n = next((k for k in n[2] if k[0] == name), None)
        if n is None:
            return None
    return n


def value(n, *names):
    k = kid(n, *names)
    return None if k is None else k[1][0]


def mat4(v):
    return np.asarray(v, float).reshape(4, 4).T


def name_of(n):
    return n[1][1].split("\x00")[0]


# ------------------------------------------------------------------------------------------------ one person
def read(path):
    top = fbx(path)
    objects = {n[1][0]: n for n in top["Objects"][2]}
    down, up = {}, {}
    for c in top["Connections"][2]:
        a, z = c[1][1], c[1][2]
        down.setdefault(z, []).append(a)
        up.setdefault(a, []).append(z)
    meshes = []
    for gid, g in objects.items():
        if g[0] != "Geometry" or kid(g, "Vertices") is None:
            continue
        model = next(objects[u] for u in up[gid] if u in objects and objects[u][0] == "Model")
        V = np.asarray(value(g, "Vertices"), float).reshape(-1, 3)
        props = {k[1][0]: k[1][4:] for k in (kid(model, "Properties70") or ("", [], []))[2]}
        for name in props:
            if name.startswith("Geometric") and name != "GeometricTranslation" and any(abs(q-(name == "GeometricScaling")) > 1e-6 for q in props[name]):
                raise ValueError(f"{path}: {name} {props[name]}")
        V = V+np.asarray(props.get("GeometricTranslation", [0, 0, 0]), float)
        loops = np.asarray(value(g, "PolygonVertexIndex"))
        uvn = kid(g, "LayerElementUV")
        uv = np.asarray(value(uvn, "UV"), float).reshape(-1, 2)
        ix = value(uvn, "UVIndex")
        ix = np.arange(len(loops)) if ix is None else np.asarray(ix)
        if value(uvn, "MappingInformationType") != "ByPolygonVertex":
            raise ValueError("Unexpected texture mapping")
        mn = kid(g, "LayerElementMaterial")
        pm = np.asarray(value(mn, "Materials")) if mn else np.zeros(1, int)
        mats = [name_of(objects[m]) for m in down.get(up[gid][0], []) if m in objects and objects[m][0] == "Material"]
        tri, tuv, tm, start, poly = [], [], [], 0, 0
        for e in np.flatnonzero(loops < 0):
            c = [int(q) if q >= 0 else int(-q-1) for q in loops[start:e+1]]
            for i in range(1, len(c)-1):
                tri.append([c[0], c[i], c[i+1]])
                tuv.append([ix[start], ix[start+i], ix[start+i+1]])
                tm.append(int(pm[poly] if len(pm) > 1 else pm[0]))
            start, poly = e+1, poly+1
        W, bones, world = {}, {}, None
        for s in down.get(gid, []):
            if s not in objects or objects[s][0] != "Deformer":
                continue
            for cl in down.get(s, []):
                c = objects.get(cl)
                if c is None or c[0] != "Deformer":
                    continue
                bone = next((name_of(objects[m]) for m in down.get(cl, []) if m in objects and objects[m][0] == "Model"), None)
                link = mat4(value(c, "TransformLink"))
                bones[bone] = link
                if kid(c, "Indexes") is not None:
                    W[bone] = (np.asarray(value(c, "Indexes")), np.asarray(value(c, "Weights"), float))
                    world = link @ mat4(value(c, "Transform"))
        meshes.append(dict(name=name_of(model), V=V, tri=np.array(tri), tuv=np.array(tuv), uv=uv, tm=np.array(tm), mats=mats,
                           W=W, bones=bones, world=world))
    return meshes


GROUPS = ("pelvis", "torso", "head", "uarm1", "farm1", "uarm-1", "farm-1", "thigh1", "shin1", "foot1", "thigh-1", "shin-1", "foot-1")


def group(bone):
    """The rigid part of people.Figure a biped joint belongs to (1: left, -1: right)."""
    b = re.sub(r"^Bip\d+ ?", "", bone)
    side = "1" if b.startswith("L ") else "-1"
    for key, part in (("UpperArm", "uarm"), ("Forearm", "farm"), ("Hand", "farm"), ("Finger", "farm"), ("Thigh", "thigh"),
                      ("Calf", "shin"), ("Foot", "foot"), ("Toe", "foot")):
        if re.match(rf"[LR] {key}", b):
            return part + side
    if b == "Pelvis" or not b:
        return "pelvis"
    if b.startswith("Spine") or "Clavicle" in b:
        return "torso"
    return "head"


def picture(path):
    """BGR or BGRA. OpenCV does not read TGA."""
    im = np.asarray(Image.open(path))
    return np.ascontiguousarray(im[:, :, [2, 1, 0, 3][:im.shape[2]]])


def linear(c):
    c = np.asarray(c, np.float32) / 255
    return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)


def encode(c):
    c = np.clip(c, 0, 1)
    return np.rint(255*np.where(c <= .0031308, c*12.92, 1.055*c**(1/2.4)-.055)).astype(np.uint8)


def raster(uv, attr, size):
    """Attributes of the skin at every texel: the texture sheet drawn from its own triangles."""
    out = np.full((size, size, attr.shape[-1]), np.nan, np.float32)
    P = np.column_stack([uv[..., 0].ravel()*size-.5, (1-uv[..., 1].ravel())*size-.5]).reshape(-1, 3, 2)
    for p, a in zip(P, attr):
        x0, y0 = np.maximum(np.floor(p.min(0)).astype(int)-1, 0)
        x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int)+2, size)
        if x0 >= x1 or y0 >= y1:
            continue
        det = (p[1, 0]-p[0, 0])*(p[2, 1]-p[0, 1])-(p[2, 0]-p[0, 0])*(p[1, 1]-p[0, 1])
        if abs(det) < 1e-9:
            continue
        gy, gx = np.mgrid[y0:y1, x0:x1]
        u = ((gx-p[0, 0])*(p[2, 1]-p[0, 1])-(p[2, 0]-p[0, 0])*(gy-p[0, 1]))/det
        v = ((p[1, 0]-p[0, 0])*(gy-p[0, 1])-(gx-p[0, 0])*(p[1, 1]-p[0, 1]))/det
        w = 1-u-v
        slack = -1.2/max(np.sqrt(abs(det)), 1)          # a texel of margin, so filtering finds colour at the seams
        ok = (u >= slack) & (v >= slack) & (w >= slack)
        out[y0:y1, x0:x1][ok] = (w[..., None]*a[0]+u[..., None]*a[1]+v[..., None]*a[2])[ok]
    return out


def split(x, near_a, lo, hi, steps=60):
    """The place on x that best parts two colours: a below it, not a above."""
    best = min(np.linspace(lo, hi, steps), key=lambda c: np.count_nonzero(near_a[x < c] == 0)+np.count_nonzero(near_a[x >= c]))
    return float(best)


# Where the measured hem, cuff or collar is wrong (seen on the check sheet). Heights as a share of the person's own.
FIX: dict[str, dict] = {"Female_Child_02": dict(hem=.21, cuff=1.06), "Sports_Female_02": dict(hem=.53), "Male_Adult_17": dict(hem=.47, cuff=.98)}
SHORTS = ("Female_Adult_12", "Male_Adult_01", "Male_Child_02")
FAIR = ("Female_Adult_01", "Female_Adult_13", "Female_Child_01", "Male_Adult_08", "Male_Adult_11", "Male_Adult_14", "Male_Adult_16")
REFEREES = ("Male_Adult_09", "Male_Adult_11", "Male_Adult_16", "Male_Adult_20", "Female_Adult_01")


def pack(folder, out, size, note):
    f = next(iter(sorted(folder.glob("*.fbx"))))
    m = max(read(f), key=lambda q: len(q["tri"]))
    axes = np.array([[0, 0, .01, 0], [.01, 0, 0, 0], [0, .01, 0, 0], [0, 0, 0, 1.]])        # to metres, x forward, y left, z up
    V = (np.column_stack([m["V"], np.ones(len(m["V"]))]) @ (axes @ m["world"]).T)[:, :3]
    J = {re.sub(r"^Bip\d+ ?", "", b): (axes @ np.append(M[:3, 3], 1))[:3] for b, M in m["bones"].items()}
    W = np.zeros((len(V), len(GROUPS)))
    for b, (i, w) in m["W"].items():
        np.add.at(W[:, GROUPS.index(group(b))], i, w)
    W /= W.sum(1, keepdims=True)
    key = np.sort(m["tri"], axis=1)
    _, first = np.unique(key, axis=0, return_index=True)          # no face twice: Blender would drop one and shift the rest
    keep = np.sort(first)
    keep = keep[[len(set(t)) == 3 for t in m["tri"][keep]]]
    tri, uv, tm = m["tri"][keep], m["uv"][m["tuv"][keep]], m["tm"][keep]
    uv = uv-np.floor(uv.reshape(-1, 2).min(0)+1e-6)*(uv.reshape(-1, 2).min(0) < -1e-3)
    parts = [re.sub(r"^.*_", "", n) for n in m["mats"]]
    pics = {p: next(iter(folder.glob(f"*_{p}_color.tga")), None) for p in parts}
    H = float(V[:, 2].max())
    joint = {k: J[b] for k, b in dict(neck="Neck", head="Head", S1="L UpperArm", E1="L Forearm", Wr1="L Hand", H1="L Thigh",
             K1="L Calf", A1="L Foot", **{"S-1": "R UpperArm", "E-1": "R Forearm", "Wr-1": "R Hand", "H-1": "R Thigh", "K-1": "R Calf",
             "A-1": "R Foot"}).items()}
    # -- the body sheet: which texels are shirt
    b = parts.index("body")
    img = picture(pics["body"])[:, :, :3]
    img = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
    lab = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2LAB), (0, 0), 2.0).astype(np.float32)
    dom = W.argmax(1)
    t = tri[tm == b]
    arm = np.zeros(len(V))
    for s in (1, -1):
        S, Wr = joint[f"S{s}"], joint[f"Wr{s}"]
        on = np.isin(dom, [GROUPS.index(f"uarm{s}"), GROUPS.index(f"farm{s}")])
        arm[on] = ((V[on]-S) @ (Wr-S))/((Wr-S) @ (Wr-S))
    near = np.array([W[:, [GROUPS.index(g) for g in gs]].sum(1) for gs in
                     (("torso",), ("uarm1", "farm1", "uarm-1", "farm-1"), ("thigh1", "thigh-1", "shin1", "shin-1"), ("pelvis",))]).T
    A = raster(uv[tm == b], np.concatenate([V, arm[:, None], near], 1)[t], size)
    z, y, arms = A[..., 2]/H, A[..., 1], A[..., 5] > .5
    have = np.isfinite(z)
    med = lambda q: np.median(lab[q], 0) if q.sum() > 20 else np.full(3, np.nan)           # noqa: E731
    shirt = med(have & ~arms & (z > .62) & (z < .76))
    legs = med(have & ~arms & (z > .30) & (z < .42))
    skin = med(have & arms & (A[..., 3] > 1.02))
    away = lambda c: np.linalg.norm((lab-c)*[.6, 1, 1], axis=2)                            # noqa: E731
    q = have & ~arms & (z > .44) & (z < .64)
    fix = FIX.get(folder.name, {})
    hem = fix.get("hem") or split(z[q], (away(legs) < away(shirt))[q], .44, .64)
    q = have & arms & (A[..., 3] > .05) & (A[..., 3] < 1.1)
    cuff = fix.get("cuff") or split(A[..., 3][q], (away(shirt) < away(skin))[q], .1, 1.08)
    mask = have & np.where(arms, A[..., 3] < cuff, z > hem)
    bare = away(skin) < np.minimum(away(shirt)*.8, 24)
    mask &= ~(bare & (z > fix.get("collar", .74)))
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    lin = linear(img)
    grey = lin @ np.float32([.0722, .7152, .2126])
    # Folds and shading stay, prints and dye go: divide by the cloth's own local level.
    soft = np.float32(mask)
    local = cv2.GaussianBlur(grey*soft, (0, 0), size/50)/np.maximum(cv2.GaussianBlur(soft, (0, 0), size/50), .02)
    rel = np.clip(grey/np.maximum(local, .004), .45, 1.6)
    level = np.clip(local/np.median(local[mask > 0]), .6, 1.3)**.5 if mask.any() else 1
    cloth = .4*rel**.8*level
    def save(name, colour, alpha):
        cv2.imwrite(str(out/name), np.dstack([encode(colour), np.rint(255*alpha).astype(np.uint8)]), [cv2.IMWRITE_PNG_COMPRESSION, 7])
    a8 = cv2.GaussianBlur(np.float32(mask), (0, 0), .8)
    save(f"{folder.name}_body.png", np.where(mask[..., None] > 0, cloth[..., None], lin), a8)
    if f"{folder.name}_body.png" == people_sleeves.NAME:          # a pale vest top no dye reached: a T-shirt instead
        people_sleeves.dress(out)
    if folder.name in REFEREES:
        # An official's shirt: black and white bands down the body, along the sleeve's own lines.
        band = np.where(arms, np.floor(A[..., 3]/.085), np.floor((y+10)/.027))
        ink = np.where(np.nan_to_num(band) % 2 == 0, .012, .62)*rel*level
        save(f"{folder.name}_ref.png", np.where(mask[..., None] > 0, ink[..., None], lin), np.zeros_like(a8))
    for p in parts:
        if p == "body":
            continue
        im = picture(pics[p])
        im = cv2.resize(im, (size//2, size//2), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(out/f"{folder.name}_{p.replace('opacity', 'hair')}.png"), im, [cv2.IMWRITE_PNG_COMPRESSION, 7])
    np.savez_compressed(out/f"{folder.name}.npz", V=np.float32(V), tri=np.int32(tri), uv=np.float32(uv), part=np.int8(tm),
                        W=np.float32(W), joints=json.dumps({k: v.round(5).tolist() for k, v in joint.items()}))
    if "opacity" in parts:
        parts[parts.index("opacity")] = "hair"
    info = dict(height=round(H, 4), woman="Female" in folder.name, child="Child" in folder.name, parts=parts, hem=round(hem, 3), cuff=round(cuff, 3),
                referee=folder.name in REFEREES, shorts=folder.name in SHORTS, fair=folder.name in FAIR)
    print(folder.name, info, flush=True)
    note[folder.name] = info


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", action="append")
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--size", type=int, default=1024)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    index = a.out/"kit.json"
    note = json.loads(index.read_text())["people"] if index.exists() else {}
    for d in sorted(a.src.iterdir()):
        if d.is_dir() and any(d.glob("*.fbx")) and (not a.only or d.name in a.only) and d.name not in a.skip:
            pack(d, a.out, a.size, note)
    index.write_text(json.dumps(dict(source="Microsoft Rocketbox avatar library, MIT licence, github.com/microsoft/Microsoft-Rocketbox",
                                     groups=GROUPS, people=dict(sorted(note.items()))), indent=1))


if __name__ == "__main__":
    main()
