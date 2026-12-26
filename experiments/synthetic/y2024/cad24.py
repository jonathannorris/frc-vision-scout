"""FIRST's 2024 field CAD (converted by step_to_glb.py --product-names) made ready for the renderer.

    python y2024/cad24.py <converted.glb> <out.glb>

As y2025/cad25.py does it: every part gets a name that starts with its surface ("mat~<surface>~<part>"). The CAD comes without
colours, so every part needs a rule; what matches none becomes bare aluminium and is listed. Fasteners, the note counter hidden
inside the speaker, the floor's notes and what the scene draws itself are left out. Neither the CAD nor the result belongs in
the repository.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from y2025.cad25 import ZUP, Glb  # noqa: E402

CX, CY = 8.2705, 4.1055
MATRIX = [[-1, 0, 0, CX], [0, 0, 1, CY], [0, 1, 0, 0], [0, 0, 0, 1]]        # Blender's import of the file -> WPILib blue-origin metres

DROP = re.compile(
    r"rivet|[Bb]olt|nylock|[Nn]ut\b|_nut|[Nn]ut_|TeeNut|hexnut|pem_|PEM|phil|hex_|_hex|SHCS|shcs|Shim|[Ss]pacer|Bearing|Gear|\.STEP|Belt|42SMR|Pulley|Collar|"
    r"REV-21|Compliant|Grip_Wheel|am-|98320A143|Standoff|pin_|Pin$|Carabiner|link|S-4478|Scoring Table|CenterSpike|Hook_|FE-2024-01|"
    r"GE-243[5-9]\d|lowEffort|lightTrack|GE-24344|GE-2434[35]|Vinyl|FE-00004-0[146]|FE-00012|Alliance Area|Coaches|Boost Area|RRZ|Retrieval|Actual Starting|"
    r"Note Staging|FE-00015|FE-00050|FE-00004-10|nut_chassis")
CLEAR = r"FE-00008|FE-00009|FE-00010|FE-00044|GE-24006|GE-24007|GE-24016|GE-24018|GE-24403|GE-24204|GE-24209|GE-24222|GE-24232|GE-2424[123]|GE-24201|GE-2431[234]"
RULES = [                                                                    # {al}: the alliance at that end of the field
    (r"GE-24500|GE-24501", "note"),
    (CLEAR, "polycarb"),
    (r"GE-2431[567]", "hood_white"),
    (r"GE-2433[34]_?(Red|Blue)?$|GE-24320", "panel_{al}"),
    (r"GE-24122|GE-24120", "chute_{al}"),
    (r"GE-24207|GE-24114|GE-24115|GE-24121", "panel_{al}"),
    (r"GE-24322|GE-24303|GE-24306|GE-24307|GE-24308|GE-24309|GE-24332|GE-24394", "board_black"),
    (r"GE-24335|GE-24338|GE-24339|GE-24340|GE-24336|GE-24337|GE-24331|GE-24012|GE-24111|GE-24112|GE-2412[3456]|FE-01020-02|FE-00015", "hdpe_black"),
    (r"GE-24203", "sign_black"),
    (r"GE-24205", "chain"),
    (r"FE-00082", "tag_plate"),
    (r"FE-01020-01", "base_plate"),
    (r"Endgame|Launch Line|Cache Zone", "tape_{al}"),
    (r"Mid Line", "tape_white"),
    (r"GE-24402", "pipe_white"),
    (r"default red|Amp_Button_Red", "lamp_red"), (r"default blue|Amp_Button_Blue", "lamp_blue"), (r"yellow|Yellow", "lamp_yellow"),
    (r"855t|40378", "hdpe_black"),
    (r"FE-01003|FE-01002|FE-01012|FE-01016|FE-0101|Connection Plate|GE-24211|GE-24213|GE-2425|GE-2422|GE-2423|GE-24244", "truss_alu"),
    (r"GE-24127|GE-24108|GE-2431[189]", "sheet_alu"),
    (r"FE-000|GE-2400|GE-2401|GE-2410|GE-2411|GE-2413|GE-2430|GE-24321|GE-24341", "rail_alu"),
]


def field_frame(M):
    return np.array(MATRIX, float) @ ZUP @ M


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    a = ap.parse_args()
    G = Glb(a.src)
    nodes, seen, bare = [], {}, {}
    for path, M, mesh in G.uses():
        name = path[-1]
        acc = [G.g["accessors"][p["attributes"]["POSITION"]] for p in G.g["meshes"][mesh]["primitives"]]
        lo, hi = np.min([q["min"] for q in acc], 0), np.max([q["max"] for q in acc], 0)
        mid = field_frame(M) @ np.r_[(lo + hi) / 2, 1]
        on_floor = "GE-24500" in name and mid[2] < .06 and .5 < mid[1] < 7.8
        if DROP.search(name) or on_floor:
            seen["(left out)"] = seen.get("(left out)", 0) + 1
            continue
        mat = next((m for rx, m in RULES if re.search(rx, name)), None)
        if mat is None:
            bare[name] = bare.get(name, 0) + 1
            mat = "rail_alu"
        mat = mat.format(al="blue" if mid[0] < CX else "red")
        if name == "GE-24334":
            mat = "panel_white"
        nodes.append(dict(name=f"mat~{mat}~{name}", mesh=mesh, matrix=np.round(M.T, 9).ravel().tolist()))
        seen[mat] = seen.get(mat, 0) + 1
    g = dict(G.g, nodes=nodes, scenes=[dict(nodes=list(range(len(nodes))))], scene=0)
    keep = sorted({n["mesh"] for n in nodes})                                 # only the meshes and bytes still used
    new = {m: i for i, m in enumerate(keep)}
    for n in nodes:
        n["mesh"] = new[n["mesh"]]
    blob, views, accs, amap = bytearray(), [], [], {}

    def move(i):
        if i not in amap:
            q, arr = dict(G.g["accessors"][i]), G.array(i)
            while len(blob) % 4:
                blob.append(0)
            views.append(dict(buffer=0, byteOffset=len(blob), byteLength=arr.nbytes))
            blob.extend(arr.tobytes())
            q.update(bufferView=len(views) - 1)
            q.pop("byteOffset", None)
            amap[i] = len(accs)
            accs.append(q)
        return amap[i]
    g["meshes"] = [dict(name=f"m{k}", primitives=[dict(attributes={"POSITION": move(p["attributes"]["POSITION"])}, indices=move(p["indices"]), mode=p.get("mode", 4), material=0)
                                                  for p in G.g["meshes"][m]["primitives"]]) for k, m in enumerate(keep)]
    while len(blob) % 4:
        blob.append(0)
    g["materials"] = [dict(name="cad", pbrMetallicRoughness=dict(baseColorFactor=[.6, .6, .62, 1]))]      # a slot for the renderer to fill
    g.update(accessors=accs, bufferViews=views, buffers=[dict(byteLength=len(blob))])
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    Path(a.out).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js
                            + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
    print(len(nodes), "parts kept,", Path(a.out).stat().st_size // 1000, "kB")
    for k, v in sorted(seen.items(), key=lambda q: -q[1]):
        print(f"  {v:5d}  {k}")
    print("without a rule:", bare)


if __name__ == "__main__":
    main()
