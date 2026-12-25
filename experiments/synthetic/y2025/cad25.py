"""FIRST's 2025 field CAD (converted by step_to_glb.py --product-names) made ready for the renderer.

    python y2025/cad25.py <converted.glb> <out.glb> [--cages <cages.json>]

Every part is given a name that starts with the surface it should have ("mat~<surface>~<part>"), because the CAD has flat
colours only and several parts (the barge's lamps) serve both alliances under one name. Fasteners, game pieces and what the
scene draws itself are left out. The cages swing, so their triangles go to a small file of their own. Neither the CAD nor
these files belong in the repository.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path

import numpy as np

CT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
ZUP = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])          # what Blender's importer does
MATRIX = [[1, 0, 0, 8.774], [0, 0, -1, 4.026], [0, 1, 0, 0], [0, 0, 0, 1]]          # its result -> WPILib blue-origin metres
CX, CY = 8.774, 4.026

DROP = re.compile(r"rivet|bolt|_bolt|Bolt|nut_|nut$|nylock|washer|pem_|Mirrorpem|pin_quick|98320A143|flat_phil|round_hex|shoulder_|hex_|"
                  r"Hook_|FE-00083-Vinyl|FE-2024-01|GE-2550[01]$|GE-2520[12]-|Carabiner|eyebolt|Scoring Table")
CLEAR = r"FE-00008|FE-00009|FE-00010|FE-00044|Extra Wall|GE-25007|GE-25008|GE-25009|GE-25017|GE-25020|GE-25021|GE-25105|GE-25108|" \
        r"GE-25111|GE-25115|GE-25121|GE-25122|GE-25306|GE-25022"
RULES = [                                                                          # {side}: the alliance whose half of the barge it is
    (r"GE-25207|GE-25208|GE-25210", "barge_clear"),
    (r"GE-25211_Vinyl", "barge_vinyl"), (r"GE-25209-Vinyl", "barge_face"),
    (CLEAR, "polycarb"),
    (r"GE-2522[1-47]", "barge_{side}"),
    (r"GE-25228", "barge_net"), (r"GE-25216", "barge_net"),        # both drawn by field25.py
    (r"GE-25213$", "rib_blue"), (r"GE-25214$", "rib_red"),
    (r"GE-25301-", "reef_purple"),
    (r"GE-25307", "reef_red"), (r"GE-25308", "reef_blue"),
    (r"GE-25014|GE-25110|GE-25119|GE-2530[24]|GE-2531[1356]|GE-2541|GE-25312|GE-25314", "hdpe_black"),
    (r"FE-00015", "cable_cover"),
    (r"FE-00004-01$", "diamond_plate"),
    (r"^fence", "fence_black"),
    (r"tape_AutoLine|tape_goal|tape_startingLine|HP Tape|Game Piece Tape", "seam_tape"),
    (r"tape_Truss\d_Blue|tape_AllianceStationSmall_Blue", "tape_blue"), (r"tape_Truss\d_Red|tape_AllianceStationSmall_Red", "tape_red"),
    (r"Processor Tape", "tape_{far}"), (r"Processor Trip Tape", "tape_{far}"),
    (r"FE-01003|FE-01002|FE-0101|Connection Plate|FE-01020|FE-01016|GE-25204|GE-25203", "truss_alu"),
    (r"FE-000|GE-2500|GE-2501|GE-251|GE-252", "rail_alu"),
]
GOAL = r"tape_goal"


class Glb:
    def __init__(self, path):
        b = Path(path).read_bytes()
        n = struct.unpack("<I", b[12:16])[0]
        self.g, self.b = json.loads(b[20:20 + n]), b[28 + n:]

    def array(self, i):
        a = self.g["accessors"][i]
        v = self.g["bufferViews"][a["bufferView"]]
        n, t = NC[a["type"]], np.dtype(CT[a["componentType"]])
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or n * t.itemsize
        rows = np.frombuffer(self.b, np.uint8, step * (a["count"] - 1) + n * t.itemsize, at)
        idx = np.arange(a["count"])[:, None] * step + np.arange(n * t.itemsize)
        return np.frombuffer(rows[idx].tobytes(), t).reshape(-1, n)

    @staticmethod
    def local(n):
        if "matrix" in n:
            return np.array(n["matrix"], float).reshape(4, 4).T
        M = np.eye(4)
        if "rotation" in n:
            x, y, z, w = n["rotation"]
            M[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        if "scale" in n:
            M[:3, :3] = M[:3, :3] * np.array(n["scale"])
        if "translation" in n:
            M[:3, 3] = n["translation"]
        return M

    def uses(self):
        """(name path, matrix in the file's own frame, mesh) of every mesh in the scene."""
        g, out = self.g, []
        todo = [(i, np.eye(4), ()) for i in g["scenes"][g.get("scene", 0)]["nodes"]]
        while todo:
            i, M, p = todo.pop()
            n = g["nodes"][i]
            M, p = M @ self.local(n), p + (n.get("name", "?"),)
            if "mesh" in n:
                out.append((p, M, n["mesh"]))
            todo += [(c, M, p) for c in n.get("children", [])]
        return out

    def triangles(self, mesh):
        V, F, n = [], [], 0
        for p in self.g["meshes"][mesh]["primitives"]:
            v = self.array(p["attributes"]["POSITION"]).astype(float)
            V.append(v)
            F.append(self.array(p["indices"]).reshape(-1, 3).astype(int) + n)
            n += len(v)
        return np.vstack(V), np.vstack(F)


def field_frame(M):
    return np.array(MATRIX, float) @ ZUP @ M


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--cages", help="write the swinging cages' triangles here (JSON)")
    ap.add_argument("--list", action="store_true", help="print how many parts got which surface")
    a = ap.parse_args()
    G = Glb(a.src)
    nodes, seen, cages = [], {}, []
    for path, M, mesh in G.uses():
        name = path[-1]
        if re.search(r"GE-2520[12]-", name):
            v, f = G.triangles(mesh)
            v = v @ field_frame(M)[:3, :3].T + field_frame(M)[:3, 3]
            cages.append((v, f, "blue" if "GE-25202" in name else "red"))
            continue
        if DROP.search(name):
            seen["(left out)"] = seen.get("(left out)", 0) + 1
            continue
        acc = [G.g["accessors"][p["attributes"]["POSITION"]] for p in G.g["meshes"][mesh]["primitives"]]
        lo, hi = np.min([q["min"] for q in acc], 0), np.max([q["max"] for q in acc], 0)
        mid = field_frame(M) @ np.r_[(lo + hi) / 2, 1]
        mat = next((m for rx, m in RULES if re.search(rx, name)), None)
        if re.search(GOAL, name):
            mat = "tape_blue" if mid[0] < CX else "tape_red"
        if mat:
            mat = mat.format(side="blue" if mid[1] > CY else "red", end="blue" if mid[0] < CX else "red", far="red" if mid[0] < CX else "blue")
        nodes.append(dict(name=(f"mat~{mat}~" if mat else "cad~") + name, mesh=mesh, matrix=np.round(M.T, 9).ravel().tolist()))
        seen[mat or "(own colour)"] = seen.get(mat or "(own colour)", 0) + 1
    g = dict(G.g, nodes=nodes, scenes=[dict(nodes=list(range(len(nodes))))], scene=0)
    # only the meshes and bytes still used
    keep = sorted({n["mesh"] for n in nodes})
    new = {m: i for i, m in enumerate(keep)}
    for n in nodes:
        n["mesh"] = new[n["mesh"]]
    blob, views, accs, amap = bytearray(), [], [], {}

    def move(i):
        if i not in amap:
            q = dict(G.g["accessors"][i])
            arr = G.array(i)
            while len(blob) % 4:
                blob.append(0)
            views.append(dict(buffer=0, byteOffset=len(blob), byteLength=arr.nbytes))
            blob.extend(arr.tobytes())
            q.update(bufferView=len(views) - 1)
            q.pop("byteOffset", None)
            amap[i] = len(accs)
            accs.append(q)
        return amap[i]
    g["meshes"] = [dict(name=f"m{k}", primitives=[dict(p, attributes={"POSITION": move(p["attributes"]["POSITION"])}, indices=move(p["indices"]))
                                                  for p in G.g["meshes"][m]["primitives"]]) for k, m in enumerate(keep)]
    while len(blob) % 4:
        blob.append(0)
    g.update(accessors=accs, bufferViews=views, buffers=[dict(byteLength=len(blob))])
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    Path(a.out).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js
                            + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
    if a.cages:
        by = {}
        for v, f, al in cages:                                   # one cage per hanging place
            by.setdefault((al, round(float(v[:, 1].mean()) * 1.0, 1)), []).append((v, f))
        spots = sorted({(al, y) for al, y in by}, key=lambda q: q[1])
        groups = []
        for al, y in spots:
            for q in groups:
                if q["al"] == al and abs(q["y"] - y) < .35:
                    q["parts"] += by[al, y]
                    break
            else:
                groups.append(dict(al=al, y=y, parts=list(by[al, y])))
        out = []
        for q in groups:
            n, V, F = 0, [], []
            for v, f in q["parts"]:
                V.append(v); F.append(f + n); n += len(v)
            V, F = np.vstack(V), np.vstack(F)
            c = (V.min(0) + V.max(0)) / 2
            out.append(dict(alliance=q["al"], at=[round(float(c[0]), 4), round(float(c[1]), 4)], bottom=round(float(V[:, 2].min()), 4), top=round(float(V[:, 2].max()), 4),
                            verts=np.round(V - [c[0], c[1], V[:, 2].max()], 4).tolist(), faces=F.tolist()))
            print("cage", q["al"], out[-1]["at"], out[-1]["bottom"], out[-1]["top"], len(F))
        Path(a.cages).write_text(json.dumps(out))
    print(len(nodes), "parts kept,", Path(a.out).stat().st_size // 1000, "kB")
    for k, v in sorted(seen.items(), key=lambda q: -q[1]):
        print(f"  {v:5d}  {k}")


if __name__ == "__main__":
    main()
