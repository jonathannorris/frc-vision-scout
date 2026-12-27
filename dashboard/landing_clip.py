"""The homepage clip: ten seconds of one real match (the broadcast's field camera) with the tracking data for the same frames.

    python3 dashboard/landing_clip.py [--video] [--data FOLDER]     then run landing_bake.py
    FRC_SHARE_DIR: the NAS share with the match videos (default ~/nas/Backup)

Playoff 7 at North Bay, following team 610 (slot R3): it collects fuel at midfield, drives over the bump and shoots."""
import json, math, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; K = ROOT / "dashboard/img/landing"; D = Path(sys.argv[sys.argv.index("--data") + 1]) if "--data" in sys.argv else ROOT / "data/dashboard"; MID = "2026onnob_sf7m1"
SRC = str(Path(os.environ.get("FRC_SHARE_DIR") or Path.home() / "nas/Backup") / "FRC 2026 Match Videos/2026onnob - North Bay/2026onnob_sf7m1.mp4")
# 8884 drives behind the blue hub at frame 134, and its recorded box stays over the empty bump until frame 159: not drawn
LEAVE_OUT = {"B1": range(134, 160)}
START, SECS, STILL = 4604, 10, 105   # STILL: a frame in which 610 is shooting (js/landing.js has the same number)
CROP = [416, 100, 924, 440]   # x, y, width, height of the clip in the 1920x1080 broadcast frame; every pixel figure in clip.json is in that frame
# Red is on the left of this picture. x and y in clip.json are turned to match it:
# x = metres from the wall on the LEFT of the picture (red), y = metres from the FAR side of the field.
L_M = 16.541; fx = lambda v: None if v is None else round(L_M - v, 2); fy = lambda v: None if v is None else round(v, 2)
f = json.load(open(D / MID / "frames.json")); m = json.load(open(D / MID / "meta.json")); fps = f["fps"]; f0 = f["tracks_f0"]; N = SECS * 30
r = lambda v, n=1: None if v is None else round(v, n)
robots = {}
def gauss(v, sig):
    """Gaussian average over neighbours, None left out."""
    R = round(3 * sig); w = [math.exp(-(i * i) / (2 * sig * sig)) for i in range(-R, R + 1)]; o = []
    for k in range(len(v)):
        a = b = 0.0
        for i, wi in enumerate(w):
            q = k + i - R
            if 0 <= q < len(v) and v[q] is not None: a += wi * v[q]; b += wi
        o.append(a / b if b else None)
    return o
def smooth(boxes, gap=12):
    """Steady boxes for display: gaps up to 12 frames bridged, the place averaged over about a third of a second, the size over about a second."""
    c = [None if b is None else [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2, b[2] - b[0], b[3] - b[1]] for b in boxes]; n = len(c); k = 0; seen = [x is not None for x in c]
    while k < n:
        if c[k] is None:
            e = k
            while e < n and c[e] is None: e += 1
            if k and e < n and e - k <= gap:
                for i in range(k, e): f = (i - k + 1) / (e - k + 1); c[i] = [p + (q - p) * f for p, q in zip(c[k - 1], c[e])]; seen[i] = True
            k = e
        else: k += 1
    cols = [gauss([None if x is None else x[i] for x in c], s) for i, s in ((0, 3.2), (1, 3.2), (2, 9), (3, 9))]
    return [None if not seen[k] else [round(cols[0][k] - cols[2][k] / 2, 1), round(cols[1][k] - cols[3][k] / 2, 1), round(cols[0][k] + cols[2][k] / 2, 1), round(cols[1][k] + cols[3][k] / 2, 1)] for k in range(n)]
for s, t in f["tracks"].items():
    a = START - f0; sl = slice(a, a + N); R = m["robots"][s]
    box = [None if None in q else [round(q[0]), round(q[1]), round(q[2]), round(q[3])] for q in zip(t["b0"][sl], t["b1"][sl], t["b2"][sl], t["b3"][sl])]
    box = [None if k in LEAVE_OUT.get(s, ()) else q for k, q in enumerate(box)]
    robots[s] = {"team": R["team"], "alliance": R["alliance"], "box": box, "box_smooth": smooth(box), "x": [fx(v) for v in t["x"][sl]], "y": [fy(v) for v in t["y"][sl]],
                 "speed_ftps": [r(v and v * 3.28084) for v in t["sp"][sl]], "seen": "".join("1" if c == "d" else "0" for c in t["status"][sl]),
                 "match_path_5hz": {"x": [fx(v) for v in t["x"][::round(fps / 5)]], "y": [fy(v) for v in t["y"][::round(fps / 5)]], "seen": "".join("1" if c == "d" else "0" for c in t["status"][::round(fps / 5)])}}
def kind(d, alliance):
    """"shot", "pass" or None (cannot be told): the same rule as launchKind in js/data.js. Scores come only from the alliance zone."""
    own = lambda v: None if v is None else L_M - v if alliance == "red" else v  # noqa: E731  (metres from its own wall)
    a, b, t = own(d["launch_x"]), own(d["land_x"]), {"own_hub": "shot", "pass": "pass"}.get(d["target"])
    if a is None or 4.43 < a <= 5.63:
        return t
    if a <= 4.43:
        return "shot"
    return "pass" if t or (b is not None and a - b >= 3.048) else None

F = f["launches"]["fields"]; L = []; whole = {s: [] for s in robots}
for row in f["launches"]["rows"]:
    d = dict(zip(F, row)); 
    if d["slot"] in whole: whole[d["slot"]].append([round((d["launch_frame"] - f0) / fps, 1), fx(d["launch_x"]), fy(d["launch_y"]), kind(d, robots[d["slot"]]["alliance"]), fx(d["land_x"]), fy(d["land_y"])])
    k = d["launch_frame"] - START
    if 0 <= k < N and d["slot"]: L.append({"frame": k, "end_frame": d["end_frame"] - START, "slot": d["slot"], "at_hub": d["target"] == "own_hub", "from_px": [r(d["u0"]), r(d["v0"])], "to_px": [r(d["u1"]), r(d["v1"])]})
for s in robots: robots[s]["match_launches"] = whole[s]
FT = 3.28084
for row in m["tables"]["scouting_summary"]:
    q = row["slot"]; rs = next(x for x in m["tables"]["robot_summary"] if x["slot"] == q); A = robots[q]["alliance"]; O = "blue" if A == "red" else "red"
    robots[q]["match_record"] = {"distance_ft": round(row["distance_m"] * FT), "top_speed_ftps": round(rs["p95_speed_mps"] * FT, 1), "fuel_est": row["total_fuel_est"], "fuel_low": row["total_fuel_low"], "fuel_high": row["total_fuel_high"],
        "auto_fuel_est": row["auto_fuel_est"], "auto_fuel_low": row["auto_fuel_low"], "auto_fuel_high": row["auto_fuel_high"], "launches_seen": len(whole[q]), "shooting_s": row["seconds_shooting"],
        "own_zone_s": row[f"s_{A}_alliance_zone"], "middle_s": round(row["s_neutral_zone"] + row["s_red_hub_bump_trench"] + row["s_blue_hub_bump_trench"], 1), "opponent_zone_s": row[f"s_{O}_alliance_zone"], "seen_share": round(row["detected_frac"], 2)}
# shots counted from the video (matches run since 22 Dec 2026): [estimate, low, high]; the table's own "total" row, as it also has subtotals
for x in m["tables"].get("robot_launches") or []:
    if x["period"] == "total" and x["source"] != "none" and x["shots"] is not None: robots[x["slot"]]["match_record"]["shots"] = [x["shots"], x["shots_low"], x["shots_high"]]
def at(key, k):
    v = None
    for a, b in f["overlay"][key]:
        if a <= k: v = b
    return v
score = [{"frame": k, "clock_s": at("timer_s", START + k), "red": at("red_score", START + k), "blue": at("blue_score", START + k), "red_fuel": at("red_fuel", START + k), "blue_fuel": at("blue_fuel", START + k)} for k in range(0, N, 10)]
fuel = [at("red_fuel", START + k) for k in range(N)]   # the red alliance's fuel on the score bar, every frame
def counted(al):
    """An alliance's fuel, as js/fuelcount.js ourCount reads it: from the result screen in the video (it has the fuel after the buzzer), else the score bar's last number."""
    x = (m.get("results_screen") or {}).get(al) or {}
    return x["auto"] + x["teleop"] if not x.get("why") and None not in (x.get("auto"), x.get("teleop")) else m["final"][f"{al}_fuel"]
out = {"match": MID, "label": m["tba"]["label"], "event": "North Bay", "left_wall": "red", "fps": 30, "frames": N, "start_frame": START, "close_crop": CROP, "field_m": [16.541, 8.069], "robots": robots, "launches": L, "score_bar": score, "red_fuel": fuel, "auto_end_s": round((m["events"]["auto_end"] - f0) / fps, 1), "final": m["final"], "counted": {al: counted(al) for al in ("red", "blue")}}
json.dump(out, open(K / "clip.json", "w"), separators=(",", ":"))
if "--video" in sys.argv:
    # the upload has two video frames per data frame (60 and 30 a second): keep the first of each pair, play at 30
    x, y, w, h = CROP
    vf = f"select=not(mod(n\\,2)),setpts=N/30/TB,crop={w}:{h}:{x}:{y}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{(START - 0.25) / fps:.4f}", "-i", SRC, "-an", "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "slower",
                    "-movflags", "+faststart", "-r", "30", "-frames:v", str(N), "-g", "15", "-crf", "22", str(K / "clip.mp4")], check=True)
    for name, k in (("clip-first", 0), ("clip-still", STILL)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(K / "clip.mp4"), "-vf", f"select=eq(n\\,{k})", "-frames:v", "1", "-q:v", "3", str(K / f"{name}.jpg")], check=True)
print(fps, N, len(L), {s: (v["team"], v["seen"].count("1"), sum(1 for q in L if q["slot"] == s)) for s, v in robots.items()})
