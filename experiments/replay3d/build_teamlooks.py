"""Write js/teamlooks.js: what each team's robot looks like in the 3D replay, one short row per team.

    python3 experiments/replay3d/build_teamlooks.py

Reads the robot descriptions of the Blender work (experiments/synthetic/robot_profiles*.json: written by Claude from
match video, one file per event) and keeps only what the replay's kit of parts (js/robots.js) can draw: the kind of
shooter, the hopper's walls, the intake's kind and the main colours. No evidence, no notes, no pictures. A team
described at several events gets its latest event's description (ORDER below).

Every other team gets one of six generic types (their rows: GENERIC in js/sim.js), from two optional files here:
team_types_seen.json (read off pictures) and team_types_pipeline.json (from the match pipeline), both
    {"<team>": {"type": one of TYPES, "fires": "front|back|unknown", "frame": "#rrggbb"|null, "accent": "#rrggbb"|null,
                "confidence": "high|medium|low", "by": "claude|owner|pipeline", ...}}
or, for a robot that changed during the season, {"<team>": {"default": {...}, "events": {"<event_key>": {...}}}}.
Who is believed, per team and event: the owner's entry in either file (the event's own before a default), the description,
the entries for that event, then the defaults, then "plain" (not known; such teams are not listed). Among entries of the
same reach the pipeline's high ones (right for 14 of 15 teams in its blind test) come before team_types_seen; the
pipeline's medium ones come after all of these.
The owner's entries always count. Any other counts as not there at low confidence. At medium, Claude's "turret" and "twin"
do not count (its false calls in the test were turrets), and the pipeline's count only for a turret whose launch angles
show that it turns ("turns": true; right for 47 of 48 described teams), or where team_types_seen gives the same kind of
shooter by itself, medium or better (alone they were right for 2 of 5). A pipeline entry that says another robot was
seen at an event makes the team plain there. The pipeline's firing side is used at high confidence only. Colours are used
only at high confidence, greyed. Standard library only.
"""
from __future__ import annotations

import ast
import colorsys
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SYN = HERE.parent / "synthetic"
# season order, earliest first (district events, the provincials' fields and finals, Houston): a later file wins
ORDER = ["2026onwel", "2026onnob", "2026onosh", "2026onbar", "2026ontor", "2026onham", "2026onwin", "2026onwat",
         "2026oncmp1", "", "2026oncmp", "2026dal", "2026cmptx"]
TYPES = ["wide_clear", "wide_net", "single", "turret", "twin", "plain"]
TYPE_FILES = ["team_types_seen.json", "team_types_pipeline.json"]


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


def kind(e: dict) -> str:
    return e["type"].split("_")[0]           # the two wide types differ only in the hopper's walls


def usable(e, seen: dict | None = None) -> bool:
    """Whether an entry counts; seen: what team_types_seen says of the team, for the pipeline's medium entries."""
    if not isinstance(e, dict) or e.get("type") not in TYPES:
        return False
    sure, by = e.get("confidence"), e.get("by")
    if by == "owner" or sure == "high" or elsewhere(e):
        return True
    if sure != "medium":
        return False
    if by == "pipeline":
        return e.get("turns") is True and e["type"] in ("turret", "twin") or bool(seen) and seen.get("type") in TYPES and seen.get("confidence") in ("high", "medium") and kind(seen) == kind(e)
    return not (by == "claude" and e["type"] in ("turret", "twin"))


def elsewhere(e: dict) -> bool:
    """The pipeline saw a robot at this event that is not the team's usual one, and cannot tell its type."""
    return e.get("by") == "pipeline" and e.get("type") == "plain" and "another robot" in (e.get("note") or "")


def type_files(folder: Path = HERE) -> list[dict]:
    """The generic type files as {team: {event key, or "" for the default: usable entry}}."""
    files, seen = [], {}
    for name in TYPE_FILES:
        f, out, unused = folder / name, {}, 0
        for team, v in (json.loads(f.read_text()) if f.exists() else {}).items():
            v = v if isinstance(v, dict) else {}
            every = {"": v.get("default"), **(v.get("events") or {})} if "default" in v or "events" in v else {"": v}
            if name == TYPE_FILES[0]:
                seen[team] = every.get("") or {}
            good = {ev: e for ev, e in every.items() if usable(e, seen.get(team))} if team.isdigit() else {}
            unused += len([e for e in every.values() if e]) - len(good)
            if good:
                out[team] = good
        print(f"{name}: " + (f"{sum(map(len, out.values()))} entries can be used, {unused} not (unsure, or no known type)" if f.exists() else "not there, skipped"))
        files.append(out)
    return files


def choose(team: str, ev: str, files: list[dict], described: bool) -> list | None:
    """What team is drawn as at event ev ("": anywhere else): [type, over the back, frame, trim], or None for its description."""
    mine = [f.get(team, {}) for f in files]
    order = [m.get(k) for k in (ev, "") for m in mine if (m.get(k) or {}).get("by") == "owner"]
    if not order and described:
        return None
    def rank(e: dict) -> int:
        return 1 if e.get("by") != "pipeline" else 0 if e.get("confidence") == "high" or elsewhere(e) else 2
    found = [(rank(m[k]) == 2, k != ev, rank(m[k]), i) for i, m in enumerate(mine) for k in dict.fromkeys((ev, "")) if m.get(k)]
    order += [mine[i][ev if not far else ""] for _, far, _, i in sorted(found)]      # the pipeline's medium entries come last
    e = order[0] if order else {"type": "plain"}
    sure = e.get("confidence") == "high"
    back = e.get("fires") == "back" and e["type"] not in ("turret", "twin") and (sure or e.get("by") != "pipeline")
    return [e["type"], back,
            greyed(e.get("frame")) if sure else "", greyed(e.get("accent")) if sure else ""]


def greyed(c) -> str:
    """A colour toned down so that a generic robot does not pass for the team's own ("" if there is none)."""
    if not (isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)):
        return ""
    h, s, v = colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return "".join(f"{round(255 * x):02x}" for x in colorsys.hsv_to_rgb(h, min(0.45, s * 0.55), min(0.75, max(0.14, v))))


def main() -> None:
    looks, src = {}, {}
    for ev in ORDER:
        f = SYN / (f"robot_profiles_{ev}.json" if ev else "robot_profiles.json")
        for team, p in json.loads(f.read_text()).items():
            looks[team], src[team] = row(p), ev or "2026oncmp2"
    files = type_files()
    groups, colours, at_event = {k: [] for k in TYPES}, {}, {}
    for team in sorted({t for f in files for t in f}, key=int):
        base = choose(team, "", files, team in looks)
        if base:
            looks.pop(team, None)
            if base[0] != "plain" or any(base[1:]):
                groups[base[0]].append(-int(team) if base[1] else int(team))
            if any(base[2:]):
                colours[team] = base[2:]
        for ev in sorted({ev for f in files for ev in f.get(team, {})} - {""}):
            here = choose(team, ev, files, base is None)
            if here and here != base:            # only where it differs from the team's default
                at_event.setdefault(ev, {})[team] = [here[0], int(here[1]), *(here[2:] if any(here[2:]) else [])]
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
    out += ["};",
            "// The other teams whose kind of robot is known: generic type (their rows: GENERIC in sim.js): teams, negative when the",
            "// shooter fires over the back. A team listed nowhere is \"plain\".",
            "export const TEAM_TYPES = {"]
    out += [f"  {k}: {json.dumps(v, separators=(',', ':'))}," for k, v in groups.items() if v]
    out += ["};", "// team: its colours, toned down, on a generic robot's frame and trim (empty: the type's own grey)",
            f"export const TYPE_COLOURS = {json.dumps(colours, separators=(',', ':'))};",
            "// where a robot was another type at one event: event: { team: [type, 1 when it fires over the back, frame, trim] }",
            "export const EVENT_TYPES = {"]
    out += [f"  {json.dumps(ev)}: {json.dumps(v, separators=(',', ':'))}," for ev, v in sorted(at_event.items())]
    out.append("};\n")
    (HERE / "js" / "teamlooks.js").write_text("\n".join(out))
    print(f"{len(looks)} described teams, generic: " + ", ".join(f"{len(v)} {k}" for k, v in groups.items()))
    print(f"{len(colours)} with colours, {sum(map(len, at_event.values()))} differing at one event, {(HERE / 'js' / 'teamlooks.js').stat().st_size} bytes")


if __name__ == "__main__":
    main()
