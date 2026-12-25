"""Convert a STEP CAD file (FIRST's field model) to a binary glTF with its part names and colours.

Blender cannot read STEP. This reads the file with OpenCascade (the `cadquery-ocp` package, installed in its own
environment at data/work/synth_tools/cadenv, not in the project's), turns every surface into triangles and writes
one .glb, then takes the small hardware out of it (--drop). The CAD is in metres with z up and its origin at the
centre of the field; the .glb is written y up as glTF asks, and Blender's importer turns that back to z up.

    data/work/synth_tools/cadenv/bin/python -I experiments/synthetic/step_to_glb.py <in.step> <out.glb> [--deflection-mm 1.5]

Run it from outside the folder that holds the STEP file. Prints the top-level parts it found and the triangle count.
The CAD is FIRST's (no licence shown, drawings marked proprietary): keep the output private, like the download.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import time

from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.collections import IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString as StringMap
from OCP.collections import Sequence_TDF_Label
from OCP.IFSelect import IFSelect_RetDone
from OCP.Message import Message_ProgressRange
from OCP.RWGltf import RWGltf_CafWriter
from OCP.RWMesh import RWMesh_CoordinateSystem, RWMesh_NameFormat
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.XCAFDoc import XCAFDoc_DocumentTool


def label_name(label):
    name = TDataStd_Name()
    if label.FindAttribute(TDataStd_Name.GetID_s(), name):
        return name.Get().ToExtString()
    return "?"


# Left out by default: fasteners and ties (3 million of the 5 million triangles, none of it visible from the stands),
# tape and carpet (the scene lays its own floor and lines), the staged fuel (fuel is simulated) and the block that
# stands in for the scoring table.
DROP = (r"rivet|\bPEM\b|bolt|screw|\bnut\b|washer|cable tie|quick release pin|bushing|shoulder_|"
        r"GE-26900: Fuel|BLOCK CAD|gaffer tape|gaff tape|hook tape|carpet")


def drop_parts(path, pattern):
    """Unhook every part whose name matches from the .glb's scene tree (its mesh data stays in the file, unused)."""
    rx = re.compile(pattern, re.I)
    b = open(path, "rb").read()
    jl = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + jl])
    nodes = g["nodes"]
    gone = {i for i, n in enumerate(nodes) if "mesh" in n and rx.search(n.get("name", ""))}
    acc = g["accessors"]
    tris = lambda n: sum(acc[p["indices"]]["count"] // 3 for p in g["meshes"][n["mesh"]]["primitives"])   # noqa: E731
    kept_t = sum(tris(n) for i, n in enumerate(nodes) if "mesh" in n and i not in gone)
    gone_t = sum(tris(nodes[i]) for i in gone)
    for n in nodes:
        if "children" in n:
            n["children"] = [c for c in n["children"] if c not in gone]
    j = json.dumps(g, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    rest = b[20 + jl:]
    out = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(j) + len(rest)) + struct.pack("<I", len(j)) + b"JSON" + j + rest
    open(path, "wb").write(out)
    n_mesh = sum(1 for n in nodes if "mesh" in n)
    print(f"left out {len(gone):,} of {n_mesh:,} part uses ({gone_t:,} triangles); kept {n_mesh - len(gone):,} ({kept_t:,} triangles)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("glb")
    ap.add_argument("--deflection-mm", type=float, default=1.5, help="how far a triangle may stray from the true surface")
    ap.add_argument("--drop", default=DROP, help="regular expression of part names to leave out; '' keeps everything")
    ap.add_argument("--angle", type=float, default=0.5, help="largest turn between neighbouring triangles on a curve, radians")
    ap.add_argument("--product-names", action="store_true",
                    help="name the parts after their product, not their place in the assembly (2025's file has only numbers there)")
    a = ap.parse_args()

    t0 = time.time()
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    reader = STEPCAFControl_Reader()
    reader.SetColorMode(True)
    reader.SetNameMode(True)
    reader.SetLayerMode(True)
    if reader.ReadFile(a.step) != IFSelect_RetDone:
        raise SystemExit("could not read the STEP file")
    reader.Transfer(doc)
    print(f"read and transferred in {time.time() - t0:.0f} s")

    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    free = Sequence_TDF_Label()
    tool.GetFreeShapes(free)
    tris = 0
    for i in range(1, free.Length() + 1):
        lab = free.Value(i)
        kids = Sequence_TDF_Label()
        tool.GetComponents_s(lab, kids, False)
        print(f"top-level shape {i}: {label_name(lab)!r}, {kids.Length()} parts")
        for k in range(1, kids.Length() + 1):
            ref = kids.Value(k)
            target = TDF_Label()
            nm = label_name(ref)
            if tool.GetReferredShape_s(ref, target):
                nm = f"{nm} -> {label_name(target)}"
            print("   ", nm)
        shape = tool.GetShape_s(lab)
        BRepMesh_IncrementalMesh(shape, a.deflection_mm, False, a.angle, True)
        ex = TopExp_Explorer(shape, TopAbs_FACE)
        while ex.More():
            tri = (BRep_Tool.Triangulation_s if hasattr(BRep_Tool, 'Triangulation_s') else BRep_Tool.Triangulation)((TopoDS.Face_s if hasattr(TopoDS, 'Face_s') else TopoDS.Face)(ex.Current()), TopLoc_Location())
            if tri is not None:
                tris += tri.NbTriangles()
            ex.Next()
    print(f"meshed in {time.time() - t0:.0f} s: {tris:,} triangles (counting each use of a repeated part)")

    writer = RWGltf_CafWriter(TCollection_AsciiString(a.glb), True)
    writer.SetMergeFaces(True)            # one mesh per part and colour instead of one per surface
    writer.SetSplitIndices16(False)
    if a.product_names:
        writer.SetNodeNameFormat(RWMesh_NameFormat.RWMesh_NameFormat_Product)
    writer.ChangeCoordinateSystemConverter().SetInputCoordinateSystem(RWMesh_CoordinateSystem.RWMesh_CoordinateSystem_Zup)
    if not writer.Perform(doc, StringMap(), Message_ProgressRange()):
        raise SystemExit("could not write the glTF file")
    print(f"wrote {a.glb} in {time.time() - t0:.0f} s")
    if a.drop:
        drop_parts(a.glb, a.drop)


if __name__ == "__main__":
    main()
