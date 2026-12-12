"""Review outputs from the tracks: an annotated review video plus top-down path, heatmap and zone figures.

    uv run python -m frc_vision_scout.render --match qm31                 # video + figures
    uv run python -m frc_vision_scout.render --match qm31 --no-video      # figures only
    uv run python -m frc_vision_scout.render --match qm31 --preview 10    # first 10 s of the video only
    uv run python -m frc_vision_scout.render --match qm31 --start 2000 --end 2600

Inputs:  data/out/<match>/tracks.csv (override with --tracks), overlay.csv / overlay_summary.json,
         the match video. (The calibration is not needed: tracks already carry u_px, v_px.)
Outputs (data/out/<match>/):
  review.mp4    H.264 yuv420p 1920x1080 at the source video's frame rate, from match start - 2 s to the last tracked frame.
                Top: the field camera with per-robot box (when matched to a detection), marker at
                (u_px, v_px), team label and a fading 2 s trail. Bottom: a top-down minimap in the same
                orientation as the camera (red end left, far side top) and an info panel with the
                overlay values (clock, phase, shift and countdown, scores, fuel, which hub counts).
                Robots whose status is "coasted" (position estimated across a detection gap) are drawn
                hollow with a dashed ring, dashed label and dashed trail; detected robots are filled.
                Marker shape per robot number: 1 circle, 2 square, 3 triangle.
                When shooting.csv exists (shots stage), a robot inside a detected launch burst gets eight
                yellow rays around its marker on the camera view and the minimap (grey rays for robots
                whose detected hub launches the fuel stage treats as false, R2/B3 in qm31). When
                fuel_timeline.csv exists (fuel stage), the panel legend shows each robot's running fuel
                estimate with its range, and each alliance box the human-player and unattributed balls.
  paths.png     one top-down panel per robot (2 x 3: red top row, blue bottom row); path coloured by
                video time (auto: magenta-yellow scale, transition + teleop: viridis), coasted
                segments dashed and faint, start (circle) and end (X) marked; title gives team,
                distance driven in feet (smoothed speed integrated above 0.15 m/s = 0.5 ft/s, the
                robot_summary.csv definition) and the share of frames with a matched detection.
  heatmaps.png  per-robot position density (seconds per 0.25 m cell, Gaussian-smoothed).
  zones.png     per-robot stacked bars of seconds in each zone, for auto and each teleop shift
                (shift numbers from the overlay); the hub counting fuel in each period is noted
                under the bar label.
Figures cover the match period (match_start .. match_end from the overlay), clipped to --start/--end.
--preview N writes review_preview.mp4 (N seconds from the start frame) and no figures.

The minimap background is drawn once with matplotlib (field.draw_field); robots are drawn per frame
with OpenCV; frames are streamed one at a time from the video and piped to ffmpeg (libx264, preset
"fast", CRF 23, 4 threads). Labels are placed greedily so they overlap neither each other nor any
robot marker; a label pushed away from its robot gets a leader line. Frames before match start
(the 2 s pre-roll) have no robots: tracks begin at match start.
qm31 full render (5160 frames): ~53 s on an M4, peak RSS ~440 MB, review.mp4 ~67 MB.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from .config import DEFAULT_MATCH_ID, FIELD_VIEW, out_dir
from . import config as cfg
from .field import FIELD_LENGTH, FIELD_WIDTH, draw_field
from .overlay import load_overlay, load_summary
from .track_report import SPEED_DEADBAND
from .units import fmt_ft, fmt_ftps
from .video import iter_frames

L, W = FIELD_LENGTH, FIELD_WIDTH
SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
SHAPES = {"1": "circle", "2": "square", "3": "triangle"}
# per-robot shade (BGR): red alliance red / orange / pink, blue alliance blue / cyan / purple
SHADE = {
    "R1": (40, 40, 225), "R2": (0, 145, 255), "R3": (175, 70, 255),
    "B1": (225, 105, 25), "B2": (215, 205, 0), "B3": (190, 60, 125),
}
ALLIANCE_BGR = {"red": (40, 40, 225), "blue": (225, 105, 25)}
LIGHT_SHADES = {"R2", "B2"}  # dark text on these
SHOOT_BGR = (0, 225, 255)    # fuel yellow: shooting rays
SHOOT_FALSE_BGR = (150, 150, 150)  # rays for robots whose detected launches the fuel stage treats as false
FONT = cv2.FONT_HERSHEY_DUPLEX
TRAIL_S = 2.0
PRE_ROLL_S = 2.0
FFMPEG_PRESET, FFMPEG_THREADS = "fast", 4  # keep the encoder from saturating the machine

OUT_W, OUT_H = 1920, 1080
TOP_H = FIELD_VIEW[3] - FIELD_VIEW[1]  # 540
# minimap geometry (pixels in the output frame)
MM_PPM = 58.0
MM_MARGIN_M = 0.5
MM_W = int(round((L + 2 * MM_MARGIN_M) * MM_PPM))
MM_H = int(round((W + 2 * MM_MARGIN_M) * MM_PPM))
MM_X0, MM_Y0 = 8, TOP_H + (OUT_H - TOP_H - MM_H) // 2
PANEL_X0 = MM_X0 + MM_W + 20
BG = (34, 34, 34)

ZONES = ["red_alliance_zone", "red_hub_bump_trench", "neutral_zone", "blue_hub_bump_trench",
         "blue_alliance_zone", "outside"]
ZONE_LABEL = {
    "red_alliance_zone": "Red alliance zone", "red_hub_bump_trench": "Red hub/bump/trench band",
    "neutral_zone": "Neutral zone", "blue_hub_bump_trench": "Blue hub/bump/trench band",
    "blue_alliance_zone": "Blue alliance zone", "outside": "Outside / off carpet",
}
ZONE_SHORT = {"red_alliance_zone": "red AZ", "red_hub_bump_trench": "red band", "neutral_zone": "neutral",
              "blue_hub_bump_trench": "blue band", "blue_alliance_zone": "blue AZ", "outside": "outside"}
ZONE_COLOR = {
    "red_alliance_zone": "#d62728", "red_hub_bump_trench": "#f4a3a3", "neutral_zone": "#b5b5b5",
    "blue_hub_bump_trench": "#9fbcf2", "blue_alliance_zone": "#1f5fd6", "outside": "#333333",
}


# ============================================================================ data
def default_tracks_path(match_id: str) -> Path:
    return out_dir(match_id) / "tracks.csv"


def load_tracks(path: Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} missing; run the tracker first (uv run python -m frc_vision_scout.track --match <id>)"
                                " or pass --tracks")
    df = pd.read_csv(path)
    df["status"] = df["status"].fillna("coasted")
    df["zone"] = df["zone"].fillna("outside")
    return df


def team_label(team, slot: str) -> str:
    try:
        if team is None or pd.isna(team) or str(team).strip() == "":
            return slot
        return str(int(float(team)))
    except (TypeError, ValueError):
        return slot


def slot_teams(tr: pd.DataFrame) -> dict[str, str]:
    """Most common non-empty team per slot (label = slot name when unknown)."""
    out = {}
    for s in SLOTS:
        t = tr.loc[tr["slot"] == s, "team"].dropna()
        out[s] = team_label(t.mode().iloc[0], s) if len(t) else s
    return out


class SlotArrays:
    """Per-slot numpy arrays indexed by (frame - f0) for fast per-frame lookup."""

    def __init__(self, tr: pd.DataFrame, f0: int, f1: int):
        self.f0, self.n = f0, f1 - f0 + 1
        idx = np.arange(f0, f1 + 1)
        self.d: dict[str, dict[str, np.ndarray]] = {}
        for s in SLOTS:
            g = tr[tr["slot"] == s].drop_duplicates("frame").set_index("frame").reindex(idx)
            a = {c: g[c].to_numpy(float) for c in ("x_m", "y_m", "u_px", "v_px", "x0", "y0", "x1", "y1", "speed_mps")}
            a["present"] = g["slot"].notna().to_numpy() & np.isfinite(a["x_m"])
            a["coasted"] = (g["status"] != "detected").to_numpy() & a["present"]
            a["zone"] = g["zone"].fillna("").to_numpy(object)
            self.d[s] = a

    def i(self, frame: int) -> int:
        return frame - self.f0


class FuelArrays:
    """Optional per-frame shooting flags (shots stage) and fuel estimates (fuel stage); empty when missing."""

    def __init__(self, match_id: str, f0: int, f1: int):
        import json

        od = out_dir(match_id)
        self.f0, self.n = f0, f1 - f0 + 1
        idx = np.arange(f0, f1 + 1)
        self.shoot, self.fuel, self.al = {}, {}, {}
        self.false_slots: set[str] = set()
        if (od / "shooting.csv").exists():
            sh = pd.read_csv(od / "shooting.csv", usecols=["frame", "slot", "shooting"])
            for s in SLOTS:
                g = sh[sh.slot == s].drop_duplicates("frame").set_index("frame").reindex(idx)
                self.shoot[s] = g["shooting"].map(lambda v: str(v).strip().lower() in ("true", "1")).to_numpy(bool)
        if (od / "fuel_timeline.csv").exists() and (od / "fuel_alliance_timeline.csv").exists():
            ft = pd.read_csv(od / "fuel_timeline.csv", usecols=["frame", "slot", "fuel_est", "fuel_low", "fuel_high"])
            for s in SLOTS:
                g = ft[ft.slot == s].drop_duplicates("frame").set_index("frame").reindex(idx)
                self.fuel[s] = g[["fuel_est", "fuel_low", "fuel_high"]].to_numpy(float)
            at = pd.read_csv(od / "fuel_alliance_timeline.csv")
            for al in ("red", "blue"):
                g = at[at.alliance == al].drop_duplicates("frame").set_index("frame").reindex(idx)
                self.al[al] = g[["robots_est", "human_player", "unattributed"]].to_numpy(float)
            rp = od / "fuel_report.json"
            if rp.exists():
                rep = json.loads(rp.read_text())
                if "lowprec=false" in rep.get("estimate_config", ""):
                    self.false_slots = set(rep.get("low_precision_slots", []))

    def i(self, frame: int) -> int:
        return frame - self.f0

    def shooting(self, s: str, f: int) -> bool:
        i = self.i(f)
        return bool(s in self.shoot and 0 <= i < self.n and self.shoot[s][i])

    def fuel_of(self, s: str, f: int):
        i = self.i(f)
        if s not in self.fuel or not (0 <= i < self.n) or not np.isfinite(self.fuel[s][i]).all():
            return None
        return tuple(int(v) for v in self.fuel[s][i])

    def alliance_of(self, al: str, f: int):
        i = self.i(f)
        if al not in self.al or not (0 <= i < self.n) or not np.isfinite(self.al[al][i]).all():
            return None
        return tuple(int(v) for v in self.al[al][i])


# ============================================================================ drawing primitives
def _pt(p):
    return int(round(float(p[0]))), int(round(float(p[1])))


def dashed_line(img, p0, p1, color, thick=2, dash=8, gap=6):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = float(np.linalg.norm(p1 - p0))
    if d < 1e-6:
        return
    v = (p1 - p0) / d
    s = 0.0
    while s < d:
        e = min(s + dash, d)
        cv2.line(img, _pt(p0 + v * s), _pt(p0 + v * e), color, thick, cv2.LINE_AA)
        s = e + gap


def dashed_rect(img, a, b, color, thick=2):
    (x0, y0), (x1, y1) = a, b
    for p, q in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        dashed_line(img, p, q, color, thick)


def dashed_circle(img, c, r, color, thick=2, n=10):
    for k in range(n):
        a0 = 360.0 * k / n
        cv2.ellipse(img, _pt(c), (int(r), int(r)), 0, a0, a0 + 360.0 / n * 0.55, color, thick, cv2.LINE_AA)


def marker(img, c, shape, color, size, filled=True, outline=(255, 255, 255), thick=2):
    x, y = float(c[0]), float(c[1])
    if shape == "circle":
        if filled:
            cv2.circle(img, _pt(c), int(size), color, -1, cv2.LINE_AA)
            cv2.circle(img, _pt(c), int(size), outline, 2, cv2.LINE_AA)
        else:
            cv2.circle(img, _pt(c), int(size), color, thick + 1, cv2.LINE_AA)
        return
    if shape == "square":
        s = size * 0.85
        pts = np.array([[x - s, y - s], [x + s, y - s], [x + s, y + s], [x - s, y + s]])
    else:
        s = size * 1.2
        pts = np.array([[x, y - s], [x + s * 0.95, y + s * 0.65], [x - s * 0.95, y + s * 0.65]])
    p = np.round(pts).astype(np.int32)
    if filled:
        cv2.fillPoly(img, [p], color, cv2.LINE_AA)
        cv2.polylines(img, [p], True, outline, 2, cv2.LINE_AA)
    else:
        cv2.polylines(img, [p], True, color, thick + 1, cv2.LINE_AA)


def shoot_rays(img, c, r0, r1, color, thick=3):
    """Eight rays around a marker (dark outline first so they read on any background)."""
    x, y = float(c[0]), float(c[1])
    for k in range(8):
        a = np.pi / 8 + k * np.pi / 4
        p, q = (x + r0 * np.cos(a), y + r0 * np.sin(a)), (x + r1 * np.cos(a), y + r1 * np.sin(a))
        cv2.line(img, _pt(p), _pt(q), (20, 20, 20), thick + 2, cv2.LINE_AA)
        cv2.line(img, _pt(p), _pt(q), color, thick, cv2.LINE_AA)


def text(img, s, org, scale=0.8, color=(235, 235, 235), thick=2, font=FONT):
    cv2.putText(img, s, _pt(org), font, scale, color, thick, cv2.LINE_AA)


def text_size(s, scale, thick, font=FONT):
    (w, h), base = cv2.getTextSize(s, font, scale, thick)
    return w, h, base


def draw_trail(img, pts: np.ndarray, coasted: np.ndarray, color, thick, roi):
    """pts (n,2) oldest..newest in output-frame pixels (NaN allowed). Fades by alpha-blending three
    age buckets inside roi = (x0, y0, x1, y1). Coasted segments are dashed."""
    n = len(pts)
    if n < 2:
        return
    ok = np.isfinite(pts).all(1)
    if ok.sum() < 2:
        return
    # blend only inside the trail's bounding box (clipped to roi), not the whole roi
    q = pts[ok]
    x0, y0, x1, y1 = roi
    x0, y0 = max(x0, int(q[:, 0].min()) - 8), max(y0, int(q[:, 1].min()) - 8)
    x1, y1 = min(x1, int(q[:, 0].max()) + 9), min(y1, int(q[:, 1].max()) + 9)
    if x1 <= x0 or y1 <= y0:
        return
    sub = img[y0:y1, x0:x1]
    off = np.array([x0, y0], float)
    for lo, hi, alpha in ((0.0, 1 / 3, 0.22), (1 / 3, 2 / 3, 0.5), (2 / 3, 1.01, 1.0)):
        segs = [k for k in range(1, n) if ok[k] and ok[k - 1] and lo <= k / (n - 1) < hi]
        if not segs:
            continue
        layer = sub.copy() if alpha < 1 else sub
        for k in segs:
            p, q = pts[k - 1] - off, pts[k] - off
            if np.hypot(*(q - p)) > 150:  # jump (identity swap / re-acquire): no long chord
                continue
            if coasted[k] or coasted[k - 1]:
                dashed_line(layer, p, q, color, max(1, thick - 1), dash=4, gap=4)
            else:
                cv2.line(layer, _pt(p), _pt(q), color, thick, cv2.LINE_AA)
        if alpha < 1:
            cv2.addWeighted(layer, alpha, sub, 1 - alpha, 0, dst=sub)


def _free(r, rects) -> bool:
    x, y, w, h = r
    return all(x + w <= px or px + pw <= x or y + h <= py or py + ph <= y for px, py, pw, ph in rects)


def place_labels(rects, bounds, obstacles=(), anchors=None):
    """Greedy de-overlap of label rects (x, y_top, w, h). Candidate spots are the preferred one, spots
    shifted up/sideways/down, and one just below the robot's own marker (anchors[i]), tried nearest
    first; the first that intersects neither an already placed label nor any obstacle (robot markers,
    so a label never hides another robot) is kept."""
    bx0, by0, bx1, by1 = bounds
    placed, out = [], []
    for i, (x, y, w, h) in enumerate(rects):
        st = h + 2
        offs = [(dx, k * st) for k in range(-4, 6) for dx in (0, -0.6 * w - 6, 0.6 * w + 6)
                if not (k > 0 and dx == 0 and k < 2)]
        if anchors is not None:
            offs.append((0, anchors[i][1] + 20 - y))
        offs.sort(key=lambda o: np.hypot(o[0], o[1] * (1.5 if o[1] > 0 else 1.0)))
        best = None
        for dx, dy in offs:
            r = (float(np.clip(x + dx, bx0, bx1 - w)), float(np.clip(y + dy, by0, by1 - h)), w, h)
            if _free(r, placed) and _free(r, obstacles):
                best = r
                break
        if best is None:  # crowded: avoid other labels at least
            for dx, dy in offs:
                r = (float(np.clip(x + dx, bx0, bx1 - w)), float(np.clip(y + dy, by0, by1 - h)), w, h)
                if _free(r, placed):
                    best = r
                    break
        if best is None:
            best = (float(np.clip(x, bx0, bx1 - w)), float(np.clip(y, by0, by1 - h)), w, h)
        placed.append(best)
        out.append(best[:2])
    return out


LABEL_PAD = 4


def label_box(s, scale, thick=2):
    w, h, base = text_size(s, scale, thick)
    return w + 2 * LABEL_PAD, h + base + 2 * LABEL_PAD


def draw_label(img, s, tl, slot, coasted, scale, thick=2):
    w, h, base = text_size(s, scale, thick)
    x, y = tl
    shade = SHADE[slot]
    a, b = (int(x), int(y)), (int(x + w + 2 * LABEL_PAD), int(y + h + base + 2 * LABEL_PAD))
    if coasted:
        cv2.rectangle(img, a, b, (45, 45, 45), -1)
        dashed_rect(img, a, b, shade, 2)
        col = tuple(int(c + 0.45 * (255 - c)) for c in shade)  # lightened shade: legible on dark grey
    else:
        cv2.rectangle(img, a, b, shade, -1)
        cv2.rectangle(img, a, b, (255, 255, 255), 1)
        col = (20, 20, 20) if slot in LIGHT_SHADES else (255, 255, 255)
    text(img, s, (x + LABEL_PAD, y + LABEL_PAD + h), scale, col, thick)


# ============================================================================ minimap
def field_to_minimap(xy) -> np.ndarray:
    """Field metres (N,2) -> output-frame pixels (N,2). Red end (x = L) on the left, y = 0 (far side) on top,
    i.e. the same orientation as the camera view and field.draw_field."""
    xy = np.atleast_2d(np.asarray(xy, float))
    px = MM_X0 + (L + MM_MARGIN_M - xy[:, 0]) * MM_PPM
    py = MM_Y0 + (xy[:, 1] + MM_MARGIN_M) * MM_PPM
    return np.c_[px, py]


def minimap_background() -> np.ndarray:
    """Top-down field diagram rendered once by matplotlib at exactly MM_W x MM_H pixels (BGR)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dpi = 130
    fig = plt.figure(figsize=(MM_W / dpi, MM_H / dpi), dpi=dpi, facecolor="#d8d8d8")
    ax = fig.add_axes([0, 0, 1, 1])
    draw_field(ax, show_labels=True)
    ax.set_xlim(L + MM_MARGIN_M, -MM_MARGIN_M)
    ax.set_ylim(W + MM_MARGIN_M, -MM_MARGIN_M)
    ax.set_aspect("auto")
    ax.set_facecolor("#d8d8d8")
    ax.axis("off")
    fig.canvas.draw()
    rgba = np.asarray(fig.canvas.buffer_rgba())
    plt.close(fig)
    img = cv2.cvtColor(np.ascontiguousarray(rgba[:, :, :3]), cv2.COLOR_RGB2BGR)
    if img.shape[:2] != (MM_H, MM_W):
        img = cv2.resize(img, (MM_W, MM_H), interpolation=cv2.INTER_AREA)
    return img


# ============================================================================ info panel
def _fmt_clock(s) -> str:
    try:
        s = float(s)
    except (TypeError, ValueError):
        return "-:--"
    if not np.isfinite(s):
        return "-:--"
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


def _num(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "-"
    return str(int(v)) if np.isfinite(v) else "-"


def _f(ov, k):
    try:
        return float(ov.get(k, np.nan))
    except (TypeError, ValueError):
        return np.nan


PHASE_LABEL = {"pre": "PRE-MATCH", "auto": "AUTO", "transition": "AUTO > TELEOP", "teleop": "TELEOP",
               "post": "MATCH OVER"}


def draw_panel(img, ov: dict | None, frame: int, legend, fa: FuelArrays | None = None):
    x0, x1, y = PANEL_X0, OUT_W - 16, TOP_H
    ov = ov or {}
    phase = ov.get("phase") if isinstance(ov.get("phase"), str) else "pre"
    # --- clock, phase, shift
    text(img, _fmt_clock(ov.get("timer_s")), (x0, y + 86), 2.5, (255, 255, 255), 5)
    text(img, PHASE_LABEL.get(phase, phase.upper()), (x0 + 255, y + 44), 1.05, (0, 215, 255), 2)
    sn, st = _f(ov, "shift_num"), _f(ov, "shift_total")
    if phase == "teleop" and np.isfinite(sn) and sn >= 1:
        stxt = f"SHIFT {int(sn)}/{int(st) if np.isfinite(st) else 6}  {_fmt_clock(ov.get('shift_timer_s'))}"
    else:
        stxt = "SHIFT -"
    text(img, stxt, (x0 + 255, y + 88), 1.05, (235, 235, 235), 2)
    # --- scores, fuel, hub-counting indicator
    bw = (x1 - x0 - 20) // 2
    for k, (al, lab) in enumerate((("red", "RED"), ("blue", "BLUE"))):
        bx, by = x0 + k * (bw + 20), y + 110
        cv2.rectangle(img, (bx, by), (bx + bw, by + 70), ALLIANCE_BGR[al], -1)
        text(img, lab, (bx + 12, by + 30), 0.8, (255, 255, 255), 2)
        sc = _num(ov.get(f"{al}_score"))
        w, _, _ = text_size(sc, 1.8, 4)
        text(img, sc, (bx + bw - w - 14, by + 58), 1.8, (255, 255, 255), 4)
        text(img, f"Fuel {_num(ov.get(f'{al}_fuel'))} / {_num(ov.get(f'{al}_fuel_target'))}",
             (bx + 4, by + 102), 0.85, (235, 235, 235), 2)
        live = phase in ("auto", "transition", "teleop")
        on = bool(ov.get(f"{al}_arrow", False)) and live
        alf = fa.alliance_of(al, frame) if fa is not None else None
        if alf is not None:
            text(img, f"est: robots {alf[0]}  human pl. {alf[1]}  unattrib. {alf[2]}", (bx + 4, by + 176), 0.6,
                 (200, 200, 200), 1)
        cy = by + 140
        if on:
            cv2.rectangle(img, (bx, cy - 24), (bx + bw, cy + 10), (0, 215, 255), -1)
            text(img, f"{lab} HUB COUNTING", (bx + 10, cy), 0.75, (20, 20, 20), 2)
        else:
            cv2.rectangle(img, (bx, cy - 24), (bx + bw, cy + 10), (95, 95, 95), 1)
            text(img, f"{lab} hub not counting" if live else f"{lab} hub: match not running", (bx + 10, cy),
                 0.7, (135, 135, 135), 1)
    # --- legend: marker, slot, team, zone, speed
    ly = y + 300
    colw = (x1 - x0) // 2
    for slot, lab, zone, coasted, spd in legend:
        col, row = (0 if slot[0] == "R" else 1), int(slot[1]) - 1
        lx, yy = x0 + col * colw, ly + row * 42
        c = (lx + 14, yy + 12)
        if fa is not None and fa.shooting(slot, frame):
            shoot_rays(img, c, 13, 20, SHOOT_FALSE_BGR if slot in fa.false_slots else SHOOT_BGR, 2)
        marker(img, c, SHAPES[slot[1]], SHADE[slot], 11, filled=not coasted)
        if coasted:
            dashed_circle(img, c, 17, SHADE[slot], 2)
        fu = fa.fuel_of(slot, frame) if fa is not None else None
        if fu is not None:
            text(img, f"fuel {fu[0]}", (lx + 300, yy + 13), 0.6, (0, 225, 255), 1)
            text(img, f"({fu[1]}-{fu[2]})", (lx + 300, yy + 31), 0.55, (185, 185, 185), 1)
        text(img, f"{slot} {lab}", (lx + 38, yy + 21), 0.8, (240, 240, 240), 2)
        if not zone and not spd:
            zone = "no track yet" if phase == "pre" else "no track"
        text(img, zone, (lx + 205, yy + 13), 0.55, (185, 185, 185), 1)
        text(img, spd, (lx + 205, yy + 31), 0.55, (185, 185, 185), 1)
    ky = ly + 146
    marker(img, (x0 + 12, ky), "circle", (200, 200, 200), 8, filled=True)
    text(img, "detected", (x0 + 28, ky + 7), 0.6, (200, 200, 200), 1)
    marker(img, (x0 + 140, ky), "circle", (200, 200, 200), 8, filled=False)
    dashed_circle(img, (x0 + 140, ky), 14, (200, 200, 200), 2)
    text(img, "estimated (coasted): hollow, dashed trail", (x0 + 162, ky + 7), 0.6, (200, 200, 200), 1)
    if fa is not None and fa.shoot:
        shoot_rays(img, (x0 + 12, ky + 34), 10, 16, SHOOT_BGR, 2)
        marker(img, (x0 + 12, ky + 34), "circle", (200, 200, 200), 7, filled=True)
        txt = "shooting (detected launches)"
        if fa.false_slots:
            txt += "; grey rays: launches treated as false (" + "/".join(sorted(fa.false_slots)) + ")"
        text(img, txt, (x0 + 34, ky + 41), 0.55, (200, 200, 200), 1)
        if fa.fuel:
            text(img, "fuel = est. balls scored so far (range); counted ~2.7 s after launch", (x0, ky + 66), 0.55,
                 (200, 200, 200), 1)
        text(img, "minimap as camera", (x0 + 600, ky + 66), 0.55, (150, 150, 150), 1)
    else:
        text(img, "minimap: red end left, far side on top (as camera)", (x0, ky + 34), 0.6, (150, 150, 150), 1)
    s = f"frame {frame}  t {frame / cfg.FPS:.2f}s"
    w, _, _ = text_size(s, 0.6, 1)
    text(img, s, (OUT_W - w - 10, OUT_H - 10), 0.6, (160, 160, 160), 1)


# ============================================================================ frame composition
def compose_frame(frame_bgr, f: int, sa: SlotArrays, teams: dict, mm_bg, ov: dict | None,
                  fa: FuelArrays | None = None) -> np.ndarray:
    out = np.empty((OUT_H, OUT_W, 3), np.uint8)
    out[:TOP_H] = frame_bgr[FIELD_VIEW[1]:FIELD_VIEW[3], FIELD_VIEW[0]:FIELD_VIEW[2]]
    out[TOP_H:] = BG
    out[MM_Y0:MM_Y0 + MM_H, MM_X0:MM_X0 + MM_W] = mm_bg
    ntrail = int(round(TRAIL_S * cfg.FPS))
    i = sa.i(f)
    top_roi = (0, 0, OUT_W, TOP_H)
    mm_roi = (MM_X0, MM_Y0, MM_X0 + MM_W, MM_Y0 + MM_H)
    legend, cam_labels, mm_labels, cam_marks, mm_marks = [], [], [], [], []
    for s in SLOTS:
        a, lab = sa.d[s], teams[s]
        if not (0 <= i < sa.n) or not a["present"][i]:
            legend.append((s, lab, "", False, ""))
            continue
        sl = slice(max(0, i - ntrail), i + 1)
        pres, coast = a["present"][sl], a["coasted"][sl]
        uv = np.c_[a["u_px"][sl], a["v_px"][sl]]
        uv[~pres] = np.nan
        xy = np.c_[a["x_m"][sl], a["y_m"][sl]]
        xy[~pres] = np.nan
        draw_trail(out, uv, coast, SHADE[s], 3, top_roi)
        draw_trail(out, field_to_minimap(xy), coast, SHADE[s], 3, mm_roi)
        c = bool(a["coasted"][i])
        spd = a["speed_mps"][i]
        legend.append((s, lab, ZONE_SHORT.get(a["zone"][i], str(a["zone"][i])), c,
                       fmt_ftps(spd) if np.isfinite(spd) else ""))
        box = np.array([a["x0"][i], a["y0"][i], a["x1"][i], a["y1"][i]])
        p = np.array([a["u_px"][i], a["v_px"][i]])
        top = None
        if np.isfinite(box).all():
            cv2.rectangle(out, _pt(box[:2]), _pt(box[2:]), ALLIANCE_BGR["red" if s[0] == "R" else "blue"], 2,
                          cv2.LINE_AA)
            top = box[1]
        if np.isfinite(p).all():
            cam_marks.append((s, p, c))
            w, h = label_box(lab, 0.75)
            # above the box, but never far above the marker (merged detections give tall boxes)
            ty = (max(top, p[1] - 60) if top is not None else p[1] - 18) - h - 3
            cam_labels.append((s, lab, c, (p[0] - w / 2, ty, w, h)))
        q = field_to_minimap([[a["x_m"][i], a["y_m"][i]]])[0]
        q = np.clip(q, [MM_X0, MM_Y0], [MM_X0 + MM_W - 1, MM_Y0 + MM_H - 1])
        mm_marks.append((s, q, c))
        w, h = label_box(lab, 0.65)
        mm_labels.append((s, lab, c, (q[0] - w / 2, q[1] - 20 - h, w, h)))
    for marks, size, ring, outline in ((cam_marks, 8, 15, (255, 255, 255)), (mm_marks, 11, 18, (0, 0, 0))):
        for s, p, c in marks:
            if fa is not None and fa.shooting(s, f):
                shoot_rays(out, p, ring + 2, ring + 11, SHOOT_FALSE_BGR if s in fa.false_slots else SHOOT_BGR, 3)
            marker(out, p, SHAPES[s[1]], SHADE[s], size, filled=not c, outline=outline)
            if c:
                dashed_circle(out, p, ring, SHADE[s], 2)
    for labels, marks, bounds, scale, rad in ((cam_labels, cam_marks, top_roi, 0.75, 16),
                                              (mm_labels, mm_marks, mm_roi, 0.65, 19)):
        obst = [(p[0] - rad, p[1] - rad, 2 * rad, 2 * rad) for _, p, _ in marks]
        anchor = {s: p for s, p, _ in marks}
        placed = place_labels([r for *_, r in labels], bounds, obst, [anchor[s] for s, *_ in labels])
        for (s, lab, c, r), tl in zip(labels, placed):
            if abs(tl[0] - r[0]) > 4 or abs(tl[1] - r[1]) > 4:  # moved away: leader line to its robot
                p = anchor[s]
                q = (tl[0] + r[2] / 2, tl[1] + (r[3] if tl[1] + r[3] < p[1] else 0))
                cv2.line(out, _pt(q), _pt(p), (20, 20, 20), 4, cv2.LINE_AA)
                cv2.line(out, _pt(q), _pt(p), SHADE[s], 2, cv2.LINE_AA)
        for (s, lab, c, r), tl in zip(labels, placed):
            draw_label(out, lab, tl, s, c, scale)
    draw_panel(out, ov, f, legend, fa)
    return out


# ============================================================================ video
def overlay_rows(match_id: str) -> dict[int, dict]:
    ov = load_overlay(match_id)
    cols = ["timer_s", "red_score", "blue_score", "red_fuel", "red_fuel_target", "blue_fuel", "blue_fuel_target",
            "shift_num", "shift_total", "shift_timer_s", "red_arrow", "blue_arrow", "phase"]
    ov = ov[["frame"] + cols].copy()
    for c in ("red_arrow", "blue_arrow"):
        ov[c] = ov[c].map(lambda v: str(v).strip().lower() in ("true", "1", "1.0"))
    return {int(r["frame"]): r for r in ov.to_dict("records")}


def render_video(match_id: str, tr: pd.DataFrame, path: Path, start: int, end: int) -> dict:
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    sa = SlotArrays(tr, start, end)
    teams = slot_teams(tr)
    mm_bg = minimap_background()
    ovr = overlay_rows(match_id)
    fa = FuelArrays(match_id, start, end)
    tmp = path.with_name(path.stem + ".partial.mp4")
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}",
           "-r", str(cfg.match_fps_fraction(match_id)), "-i", "-", "-c:v", "libx264", "-preset", FFMPEG_PRESET, "-crf", "23",
           "-threads", str(FFMPEG_THREADS), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0, n = time.time(), 0
    try:
        for f, fr in iter_frames(match_id, start=start, stop=end + 1):
            proc.stdin.write(compose_frame(fr, f, sa, teams, mm_bg, ovr.get(f), fa).tobytes())
            n += 1
            if n % 600 == 0:
                print(f"  frame {f}  ({n}/{end - start + 1})  {time.time() - t0:.0f}s", flush=True)
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")
    tmp.replace(path)
    return dict(path=str(path), frames=n, first=start, last=start + n - 1, seconds=round(time.time() - t0, 1))


# ============================================================================ figures
def _rgb(slot):
    b, g, r = SHADE[slot]
    return (r / 255, g / 255, b / 255)


def match_window(tr: pd.DataFrame, ev: dict, start: int | None, end: int | None) -> pd.DataFrame:
    lo = ev.get("match_start") if ev.get("match_start") is not None else int(tr["frame"].min())
    hi = ev.get("match_end") if ev.get("match_end") is not None else int(tr["frame"].max()) + 1
    if start is not None:
        lo = max(lo, start)
    if end is not None:
        hi = min(hi, end + 1)
    return tr[(tr["frame"] >= lo) & (tr["frame"] < hi)]


def robot_stats(g: pd.DataFrame) -> dict:
    """Distance = smoothed speed integrated above SPEED_DEADBAND (the same definition as robot_summary.csv,
    so the numbers agree over the same frames); detected % = share of frames with a matched detection."""
    sp = g["speed_mps"].to_numpy(float)
    dist = float(np.where(np.isfinite(sp) & (sp > SPEED_DEADBAND), sp, 0).sum() / cfg.FPS)
    det = float((g["status"] == "detected").mean()) if len(g) else 0.0
    return dict(distance_m=dist, detected_pct=100.0 * det, n=len(g))


def _path_segments(g: pd.DataFrame):
    g = g.sort_values("frame")
    xy = g[["x_m", "y_m"]].to_numpy(float)
    fr = g["frame"].to_numpy()
    seg = np.stack([xy[:-1], xy[1:]], axis=1)
    ok = (np.diff(fr) == 1) & np.isfinite(seg).all(axis=(1, 2))
    stt = g["status"].to_numpy()
    coast = (stt[1:] != "detected") | (stt[:-1] != "detected")
    return seg, fr[1:], ok, coast


def plot_paths(tr: pd.DataFrame, ev: dict, teams: dict, path: Path, title: str):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.cm import ScalarMappable
    from matplotlib.collections import LineCollection
    from matplotlib.colors import Normalize

    a0 = ev.get("match_start") or int(tr.frame.min())
    a1 = ev.get("auto_end") or a0
    t1 = ev.get("match_end") or int(tr.frame.max())
    norm_a, norm_t = Normalize(a0 / cfg.FPS, a1 / cfg.FPS), Normalize(a1 / cfg.FPS, t1 / cfg.FPS)
    cm_a, cm_t = plt.get_cmap("spring"), plt.get_cmap("viridis")

    fig = plt.figure(figsize=(21, 9.4), dpi=110)
    gs = fig.add_gridspec(3, 3, height_ratios=[1, 1, 0.28], hspace=0.3, wspace=0.08)
    axes = {s: fig.add_subplot(gs[k // 3, k % 3]) for k, s in enumerate(SLOTS)}

    def draw(ax, g, slot, lw=1.8):
        seg, fr, ok, coast = _path_segments(g)
        t = fr / cfg.FPS
        auto = fr < a1
        for sel, ls, alpha, lwk in ((ok & ~coast, "solid", 0.95, lw), (ok & coast, (0, (2, 2)), 0.4, lw * 0.8)):
            for m, cm, nm in ((sel & auto, cm_a, norm_a), (sel & ~auto, cm_t, norm_t)):
                if m.any():
                    ax.add_collection(LineCollection(seg[m], colors=cm(nm(t[m])), linewidths=lwk, linestyles=ls,
                                                     alpha=alpha, zorder=9))
        gg = g.sort_values("frame")
        s0, s1 = gg.iloc[0], gg.iloc[-1]
        ax.plot(s0.x_m, s0.y_m, "o", ms=12, mfc=_rgb(slot), mec="k", mew=1.8, zorder=12)
        ax.plot(s1.x_m, s1.y_m, "X", ms=13, mfc=_rgb(slot), mec="k", mew=1.5, zorder=12)

    for s in SLOTS:
        ax = axes[s]
        draw_field(ax, show_labels=False, alpha=0.7)
        g = tr[tr["slot"] == s]
        if len(g):
            draw(ax, g, s)
            st = robot_stats(g)
            ax.set_title(f"{s}  team {teams[s]}:  {fmt_ft(st['distance_m'])} driven,  {st['detected_pct']:.0f}% detected",
                         fontsize=14, color=_rgb(s), fontweight="bold")
        else:
            ax.set_title(f"{s}  team {teams[s]}: no track", fontsize=14)
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.tick_params(labelsize=9)
    for k, (cm, nm, lab) in enumerate(((cm_a, norm_a, "AUTO: video time (s)"),
                                       (cm_t, norm_t, "TRANSITION + TELEOP: video time (s)"))):
        cax = fig.add_subplot(gs[2, k])
        pos = cax.get_position()
        cax.set_position([pos.x0 + 0.02, pos.y0 + pos.height * 0.45, pos.width - 0.04, pos.height * 0.3])
        fig.colorbar(ScalarMappable(norm=nm, cmap=cm), cax=cax, orientation="horizontal").set_label(lab, fontsize=12)
    ax_t = fig.add_subplot(gs[2, 2])
    ax_t.axis("off")
    ax_t.text(0.0, 0.5,
              "Solid = detected; dashed/faint = coasted (position estimated across a detection gap).\n"
              "o = start, X = end of the plotted period. Field drawn as the camera sees it (red end left).\n"
              f"Distance = smoothed speed integrated above {fmt_ftps(SPEED_DEADBAND)} ({SPEED_DEADBAND} m/s, as robot_summary.csv).\n"
              "% detected = share of frames with a matched detection.",
              transform=ax_t.transAxes, fontsize=10.5, va="center")
    fig.suptitle(title, fontsize=16, y=0.995)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def plot_heatmaps(tr: pd.DataFrame, teams: dict, path: Path, title: str, cell: float = 0.25):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.ndimage import gaussian_filter

    fig, axs = plt.subplots(2, 3, figsize=(21, 7.6), dpi=110, gridspec_kw=dict(hspace=0.28, wspace=0.08))
    xe, ye = np.arange(0, L + cell, cell), np.arange(0, W + cell, cell)
    hs = {}
    for s in SLOTS:
        g = tr[tr["slot"] == s].dropna(subset=["x_m", "y_m"])
        h, _, _ = np.histogram2d(g["x_m"], g["y_m"], bins=[xe, ye])
        hs[s] = gaussian_filter(h / cfg.FPS, 1.2)
    pos = [np.percentile(h[h > 0.01], 99) for h in hs.values() if (h > 0.01).any()]
    vmax = max(pos) if pos else 1.0
    im = None
    for k, s in enumerate(SLOTS):
        ax = axs[k // 3, k % 3]
        draw_field(ax, show_labels=False, alpha=0.5)
        im = ax.imshow(np.ma.masked_less(hs[s].T, 0.01), extent=(0, xe[-1], ye[-1], 0), cmap="inferno_r",
                       vmin=0, vmax=vmax, alpha=0.85, zorder=8, interpolation="bilinear")
        draw_field(ax, show_labels=False, carpet=False)  # outlines over the density
        g = tr[tr["slot"] == s]
        det = 100.0 * float((g["status"] == "detected").mean()) if len(g) else 0.0
        ax.set_title(f"{s}  team {teams[s]}  ({len(g) / cfg.FPS:.0f} s, {det:.0f}% detected)", fontsize=13,
                     color=_rgb(s), fontweight="bold")
        ax.set_xlabel("")
        ax.set_ylabel("")
    cb = fig.colorbar(im, ax=axs, shrink=0.8, pad=0.01)
    cb.set_label(f"seconds per {cell:g} m cell (smoothed;\ncolour scale clipped at the 99th percentile)")
    fig.suptitle(title, fontsize=16)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def period_of(frames: pd.Series, ov: pd.DataFrame) -> np.ndarray:
    """'Auto' for auto frames, 'S<k>' for teleop frames in overlay shift k, '' otherwise."""
    o = ov.drop_duplicates("frame").set_index("frame")
    ph = o["phase"].reindex(frames).to_numpy(object)
    sh = o["shift_num"].reindex(frames).to_numpy(float)
    per = np.full(len(frames), "", dtype=object)
    per[ph == "auto"] = "Auto"
    tele = (ph == "teleop") & np.isfinite(sh) & (sh >= 1)
    per[tele] = ["S" + str(int(v)) for v in sh[tele]]
    return per


def plot_zones(tr: pd.DataFrame, ov: pd.DataFrame, teams: dict, path: Path, title: str):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    periods = ["Auto"] + [f"S{k}" for k in range(1, 7)]
    tr = tr.assign(period=period_of(tr["frame"], ov))
    tr = tr[tr["period"] != ""]
    o = ov.assign(period=period_of(ov["frame"], ov))
    hub = {}
    for p in periods:
        q = o[o["period"] == p]
        r = q["red_arrow"].astype(str).str.lower().eq("true").mean() > 0.5 if len(q) else False
        b = q["blue_arrow"].astype(str).str.lower().eq("true").mean() > 0.5 if len(q) else False
        hub[p] = "both hubs" if r and b else "red hub" if r else "blue hub" if b else "no hub"
        hub[p] += f"\n{len(q) / cfg.FPS:.0f} s"
    fig, axs = plt.subplots(2, 3, figsize=(20, 10.5), dpi=100, sharey=True)
    for k, s in enumerate(SLOTS):
        ax = axs[k // 3, k % 3]
        g = tr[tr["slot"] == s]
        sec = (g.groupby(["period", "zone"]).size().unstack(fill_value=0)
               .reindex(index=periods, fill_value=0) / cfg.FPS)
        bottom = np.zeros(len(periods))
        for z in ZONES:
            v = sec[z].to_numpy() if z in sec.columns else np.zeros(len(periods))
            ax.bar(range(len(periods)), v, bottom=bottom, color=ZONE_COLOR[z], edgecolor="w", lw=0.5,
                   label=ZONE_LABEL[z])
            bottom += v
        ax.set_ylim(0, max(ax.get_ylim()[1], bottom.max() * 1.06))
        ax.set_xticks(range(len(periods)), [f"{p}\n{hub[p]}" for p in periods], fontsize=10)
        ax.set_title(f"{s}  team {teams[s]}", fontsize=13, color=_rgb(s), fontweight="bold")
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
        if k % 3 == 0:
            ax.set_ylabel("seconds")
    h, lab = axs[0, 0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=6, fontsize=12, frameon=False)
    fig.suptitle(title + "\nseconds in each zone during auto and each teleop shift (under each bar: hub whose "
                 "arrow the overlay shows, period length; the auto-to-teleop transition is not included)",
                 fontsize=14)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    fig.savefig(path)
    plt.close(fig)


# ============================================================================ entry
def outputs(match_id: str, video: bool = True) -> list[Path]:
    od = out_dir(match_id)
    names = ["paths.png", "heatmaps.png", "zones.png"] + (["review.mp4"] if video else [])
    return [od / n for n in names]


def run(match_id: str = DEFAULT_MATCH_ID, tracks: Path | None = None, start: int | None = None,
        end: int | None = None, video: bool = True, preview: float | None = None) -> dict:
    cfg.use_match(match_id)
    t0 = time.time()
    od = out_dir(match_id)
    tpath = Path(tracks) if tracks else default_tracks_path(match_id)
    tr = load_tracks(tpath)
    ev = load_summary(match_id)["events"]
    teams = slot_teams(tr)
    res: dict = {"tracks": str(tpath)}
    print(f"tracks: {tpath}  ({len(tr)} rows, frames {tr.frame.min()}-{tr.frame.max()})", flush=True)
    if preview is None:
        ov = load_overlay(match_id)
        win = match_window(tr, ev, start, end)
        title = f"{match_id}: frames {win.frame.min()}-{win.frame.max()}   (tracks: {tpath.name})"
        plot_paths(win, ev, teams, od / "paths.png", title)
        plot_heatmaps(win, teams, od / "heatmaps.png", title)
        plot_zones(win, ov, teams, od / "zones.png", title)
        res["figures"] = [str(p) for p in outputs(match_id, video=False)]
        print(f"figures written in {time.time() - t0:.0f}s: paths.png heatmaps.png zones.png", flush=True)
    if video or preview is not None:
        ms = ev.get("match_start") if ev.get("match_start") is not None else int(tr.frame.min())
        s = start if start is not None else max(0, ms - int(PRE_ROLL_S * cfg.FPS))
        e = end if end is not None else int(tr["frame"].max())
        if preview is not None:
            e = min(e, s + int(round(preview * cfg.FPS)) - 1)
        name = "review.mp4" if preview is None else "review_preview.mp4"
        print(f"rendering video frames {s}-{e} -> {od / name}", flush=True)
        res["video"] = render_video(match_id, tr, od / name, s, e)
        print(f"video: {res['video']}", flush=True)
    res["seconds"] = round(time.time() - t0, 1)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--tracks", type=Path, default=None, help="tracks CSV (default data/out/<match>/tracks.csv)")
    ap.add_argument("--start", type=int, default=None, help="first frame (default: match start - 2 s)")
    ap.add_argument("--end", type=int, default=None, help="last frame, inclusive (default: last tracked frame)")
    ap.add_argument("--no-video", action="store_true", help="write only the figures")
    ap.add_argument("--preview", type=float, default=None, metavar="N",
                    help="render only N seconds of video to review_preview.mp4 (no figures)")
    a = ap.parse_args(argv)
    run(a.match, a.tracks, a.start, a.end, video=not a.no_video, preview=a.preview)


if __name__ == "__main__":
    main()
