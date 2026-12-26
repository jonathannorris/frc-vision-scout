"""clear_gap.py IN.glb OUT.glb [millimetres]: draw every clear sheet of a field file in by half a millimetre.

FIRST's CAD has clear sheets lying exactly on metal. The renderer passes through the sheet and then misses the metal at the same depth, or meets the metal
first, as its search structure happens to be built that picture: black slabs that come and go (2024 provincials final 1, 105 times). With a gap the metal is always met."""
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "y2025"))
import cad25 as C  # noqa: E402

CLEAR = re.compile(r"^mat~(polycarb|\w*clear)~")


def main():
    src, out, gap = sys.argv[1], sys.argv[2], float(sys.argv[3]) / 1000 if len(sys.argv) > 3 else .0005
    G = C.Glb(src)
    blob = bytearray(G.b)
    size, solid = {}, set()
    for path, M, mesh in G.uses():
        if CLEAR.match(path[-1]):
            size[mesh] = np.cbrt(abs(np.linalg.det(M[:3, :3])))
        else:
            solid.add(mesh)
    if set(size) & solid:
        raise SystemExit("a mesh is used both clear and solid")
    done, flat = 0, 0
    for mesh, scale in size.items():
        V, F = G.triangles(mesh)
        t = V[F]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        if (t[:, 0] * n).sum() < 0:                                  # wound inside out
            n = -n
        k = 0
        for p in G.g["meshes"][mesh]["primitives"]:
            i = p["attributes"]["POSITION"]
            a = G.g["accessors"][i]
            v = G.g["bufferViews"][a["bufferView"]]
            m = a["count"]
            # one way out per corner and face: a corner shared by faces moves in from all of them
            N = np.zeros((m, 3))
            for c in range(3):
                own = (F[:, c] >= k) & (F[:, c] < k + m)
                np.add.at(N, F[own, c] - k, n[own])
            l = np.linalg.norm(N, axis=1)
            flat += int((l < 1e-12).sum())
            X = V[k:k + m] - N / np.maximum(l, 1e-12)[:, None] * gap / scale
            step = v.get("byteStride") or 12
            at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
            for j, row in enumerate(X.astype(np.float32)):
                blob[at + j * step:at + j * step + 12] = row.tobytes()
            a["min"], a["max"] = X.min(0).astype(np.float32).tolist(), X.max(0).astype(np.float32).tolist()
            k += m
        done += 1
    js = json.dumps(G.g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob += b"\0" * (-len(blob) % 4)
    Path(out).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
    print(done, "clear shapes drawn in by", gap * 1000, "mm;", flat, "corners without a way out")


if __name__ == "__main__":
    main()
