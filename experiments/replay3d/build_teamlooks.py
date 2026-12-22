"""Write js/teamlooks.js: what each team's robot looks like in the 3D replay, one short row per team.

    python3 experiments/replay3d/build_teamlooks.py

Reads the robot descriptions of the Blender work (experiments/synthetic/robot_profiles*.json: written by Claude from
match video, one file per event) and keeps only what the replay's kit of parts (js/robots.js) can draw: the kind of
shooter, the hopper's walls, the intake's kind and the main colours. No evidence, no notes, no pictures. A team
described at several events gets its latest event's description (ORDER below). Standard library only.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SYN = HERE.parent / "synthetic"
# season order, earliest first (district events, the provincials' fields and finals, Houston): a later file wins
ORDER = ["2026onwel", "2026onnob", "2026onosh", "2026onbar", "2026ontor", "2026onham", "2026onwin", "2026onwat",
         "2026oncmp1", "", "2026oncmp", "2026dal", "2026cmptx"]


def table(path: str, name: str) -> dict:
    """A module's {name: dict(color=...)} table, read without importing the module."""
    for node in ast.parse((SYN / path).read_text()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return eval(compile(ast.Expression(node.value), path, "eval"), {"__builtins__": {}, "dict": dict})  # noqa: S307
    raise SystemExit(f"{name} not found in {path}")


BASE = {**table("field_model.py", "MATERIALS"), **table("robot_kit.py", "MATERIALS"), **table("competition_kit.py", "SURFACES")}


def srgb(v: float) -> int:
    v = min(1.0, max(0.0, v))
    return round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))


def row(p: dict) -> list:
    fin = p.get("finishes", {})

    def col(*names):
        for n in names:
            if isinstance(n, str) and n in BASE:
                c = (fin.get(n) or {}).get("color") or BASE[n]["color"]
                return "".join(f"{srgb(v):02x}" for v in c)
        return ""
    sh, hp, it = p["shooter"], p["hopper"], p["intake"]
    r, c, m = p.get("rack") or {}, p.get("cradle") or {}, p.get("mount") or {}
    ys = [o[1] for o in sh["outlets"].values()]
    kind = {"turret": "t", "wide": "w", "fixed": "f"}.get(sh["kind"], "n")
    if kind == "t" and len(ys) > 1:
        kind = "2"
    spread = round(100 * (max(ys) if ys else 0))
    half = r["span"] / 2 if "span" in r else c.get("half_width", m.get("half_width", {"hood": .25, "salmon": .27, "crossbar": .29}.get(p["launcher"], .24)))
    # what covers the back of the mechanism: a curved belt or sheet, printed side panels, thick cross rollers, nothing
    back = "h" if p["launcher"] == "hood" or c.get("belt") or c.get("cover") or r.get("cover") else \
        "p" if p["launcher"] == "placard" or r.get("placard") or (r.get("basket") or {}).get("panel") in ("tinted", "rose") else \
        "x" if p["launcher"] in ("crossbar", "salmon") or m.get("steps") or c.get("wheel_rows") or r.get("rear_rows") else "o"
    side = {"truss": "t", "lean": "l", "shield": "p", "radial": "r"}.get(m.get("side")) or \
        ({"truss": "t", "hoop": "r"}.get(r.get("drive"), "l") if r else "p" if c.get("plate") else "l")
    lamp = m.get("edge_light") or m.get("head_light") or m.get("brace_light") or (r.get("top_strip") or {}).get("mat") \
        or (r.get("basket") or {}).get("led") or c.get("halo") or ("lamp_ice" if "edge_led" in p.get("details", ()) else None)
    lamp = lamp if isinstance(lamp, str) and lamp.startswith("lamp") else None
    trim = sh.get("trim") or m.get("trim") or c.get("trim") or r.get("accent") or p["drive_accent"]
    drum = (m.get("drum") or [None])[0] or r.get("drum") or p["launcher"]
    return [kind, spread, round(100 * half), side, back,
            {"clear": "c", "mesh": "m", "sling": "s", "black": "b", "rose": "r"}.get(hp.get("wall"), "b"),
            round(100 * min(1.0, hp.get("rim", .5) / .5)),
            {"apron": "a", "open": "o", "internal": "i", "channel": "h", "comb": "c", "bow": "w", "fold": "a", "roller": "a"}.get(it.get("style"), "i"),
            col(m.get("rail"), c.get("rail"), r.get("frame"), (p.get("basket_frame") or {}).get("rail"), trim, "brushed"),
            col(trim, "brushed"), col(it.get("arm"), "brushed"), col(it.get("roller"), "tyre"), col(p["drive_accent"], "gearbox"),
            col(drum, trim), col(lamp), *feed(sh, kind)]


def feed(sh: dict, kind: str) -> list:
    """How it shoots: the lanes (or heads) across the robot, how often 1, 2, 3.. balls leave together, and which way."""
    lanes = [round(100 * o[1], 1) for o in sh["outlets"].values()] or [0]
    share = [round(100 * w) for w in sh.get("volley_weights") or [1.0]]
    while len(share) > 1 and not share[-1]:
        share.pop()
    return [lanes, share, round(1000 * (sh.get("stagger_s") or 0)), sh.get("rate_per_s") or 0,
            0 if kind in "t2" else round(sh.get("bearing_deg") or 0)]


def main() -> None:
    looks, src = {}, {}
    for ev in ORDER:
        f = SYN / (f"robot_profiles_{ev}.json" if ev else "robot_profiles.json")
        for team, p in json.loads(f.read_text()).items():
            looks[team], src[team] = row(p), ev or "2026oncmp2"
    out = ["// What each team's robot looks like, for the kit of parts in robots.js. Written by build_teamlooks.py from the project's",
           "// own robot descriptions (experiments/synthetic/robot_profiles*.json): do not edit by hand. Resemblance, not exact models.",
           "// team: [shooter: w wide roller, f single, t turret, 2 two turrets, n none seen; outlet spread and half width (cm);",
           "//   sides: t truss, l braces, p plates, r ring; back: h curved cover, p printed panels, x cross rollers, o open;",
           "//   hopper walls: c clear, m net, s hanging net, b black sheet, r rose sheet; rim height (%); intake: a apron, o open,",
           "//   i inside the bumper, h channel, c comb, w bowed arms; colours: frame, trim, intake arm, intake roller, drive, drum,",
           "//   light strip (none: empty); lanes or heads across the robot (cm, + left), share of 1, 2, 3.. balls at once (%), how far",
           "//   apart such a group leaves (ms), balls a second, side the shooter fires from (0 front, 180 back; a turret turns)]",
           "export const TEAM_LOOKS = {"]
    for t in sorted(looks, key=int):
        out.append(f"  {t}: {json.dumps(looks[t], separators=(',', ':'))},")
    out.append("};\n")
    (HERE / "js" / "teamlooks.js").write_text("\n".join(out))
    print(f"{len(looks)} teams, {(HERE / 'js' / 'teamlooks.js').stat().st_size} bytes")


if __name__ == "__main__":
    main()
