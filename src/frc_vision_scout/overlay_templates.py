"""Build glyph templates for the overlay reader from hand-labelled frames (qm31, plus team numbers of qm27).

Each entry gives a frame index and the strings visible in each overlay element (read by eye
from crops). qm31's team numbers contain no digit 9, so the team classifier had no '9' and silently
read 2935/1229/2609 (qm27) as 2035/1220/2603; qm27's team plates (read by eye) add it. build() prints the
digits each kind still lacks. Glyphs are segmented with the same code the reader uses; an element is used only
when the number of segmented glyphs equals the label length, so a bad label or a segmentation
problem is skipped and reported instead of poisoning the templates.

Run:  uv run python -m frc_vision_scout.overlay_templates
"""
from __future__ import annotations

import numpy as np

from .overlay import REGIONS, TEAM_SLOTS, TEMPLATE_PATH, glyph_feature, segment, text_mask
from .video import iter_frames

# frame: (red_fuel, red_score, timer, blue_score, blue_fuel, shift)   shift None = not shown
LABELS: dict[int, tuple] = {
    540: ("35/240", "35", "0:08", "62", "62/240", None),
    600: ("36/240", "36", "0:06", "63", "63/240", None),
    900: ("58/240", "63", "2:19", "118", "113/240", "1/6:09"),
    1500: ("101/240", "106", "1:59", "159", "154/240", "2/6:14"),
    1740: ("152/240", "162", "1:51", "159", "154/240", "2/6:06"),
    1860: ("181/240", "191", "1:47", "159", "154/240", "2/6:02"),
    2280: ("196/240", "206", "1:33", "244", "239/240", "3/6:13"),
    2880: ("241/360", "251", "1:13", "316", "311/360", "4/6:18"),
    3000: ("296/360", "306", "1:09", "316", "311/360", "4/6:14"),
    3480: ("322/360", "337", "0:53", "339", "334/360", "5/6:23"),
    3600: ("322/360", "337", "0:49", "384", "379/360", "5/6:19"),
    3720: ("322/360", "337", "0:45", "397", "392/360", "5/6:15"),
    4260: ("324/360", "339", "0:27", "466", "461/360", "6/6:27"),
    4560: ("381/360", "396", "0:17", "504", "499/360", "6/6:17"),
    4740: ("436/360", "451", "0:11", "507", "502/360", "6/6:11"),
    4980: ("461/360", "476", "0:03", "536", "531/360", "6/6:03"),
}
# extra single-element labels (frame, region, text) added after reviewing misreads
EXTRA: list[tuple[int, str, str]] = [
    (714, "red_fuel", "38/240"),
    (1433, "red_fuel", "68/240"),
    (1479, "red_fuel", "89/240"),
    (2966, "red_fuel", "282/360"),
    (2976, "red_fuel", "287/360"),
    (522, "blue_fuel", "58/240"),
    (734, "blue_fuel", "80/240"),
    (750, "blue_fuel", "84/240"),
    (755, "blue_fuel", "88/240"),
    (2301, "blue_fuel", "248/360"),
    (2596, "blue_fuel", "284/360"),
]
TEAM_LABEL_FRAMES = [1500, 3000]
TEAMS = {"red": ["11428", "1114", "610"], "blue": ["10015", "4678", "340"]}
# further matches: team plates only (frame list, teams in station order); appended after qm31's glyphs
TEAM_SOURCES = {"qm27": ([1500, 3000], {"red": ["340", "6135", "2935"], "blue": ["4678", "1229", "2609"]})}
ORDER = ["red_fuel", "red_score", "timer", "blue_score", "blue_fuel", "shift"]


def build():
    data: dict[str, tuple[list, list]] = {}
    problems = []
    frames = sorted(set(LABELS) | set(TEAM_LABEL_FRAMES) | {e[0] for e in EXTRA})

    def add(kind, img, mode, label, where):
        m = text_mask(img, mode)
        gl = segment(m)
        if len(gl) != len(label):
            problems.append(f"{where}: label {label!r} but {len(gl)} glyphs")
            return
        X, y = data.setdefault(kind, ([], []))
        for g, ch in zip(gl, label):
            X.append(glyph_feature(g, m.shape[0]))
            y.append(ch)

    for i, frame in iter_frames("qm31", stop=max(frames) + 1):
        if i in LABELS:
            for name, lab in zip(ORDER, LABELS[i]):
                if lab is None:
                    continue
                (x0, y0, x1, y1), mode, kind = REGIONS[name]
                add(kind, frame[y0:y1, x0:x1], mode, lab, f"frame {i} {name}")
        for fi, name, lab in EXTRA:
            if fi == i:
                (x0, y0, x1, y1), mode, kind = REGIONS[name]
                add(kind, frame[y0:y1, x0:x1], mode, lab, f"frame {i} {name}")
        if i in TEAM_LABEL_FRAMES:
            for side, slots in TEAM_SLOTS.items():
                for (x0, y0, x1, y1), lab in zip(slots, TEAMS[side]):
                    add("team", frame[y0:y1, x0:x1], "w", lab, f"frame {i} team {lab}")
    for m, (tfr, teams) in TEAM_SOURCES.items():
        for i, frame in iter_frames(m, stop=max(tfr) + 1):
            if i in tfr:
                for side, slots in TEAM_SLOTS.items():
                    for (x0, y0, x1, y1), lab in zip(slots, teams[side]):
                        add("team", frame[y0:y1, x0:x1], "w", lab, f"{m} frame {i} team {lab}")
    arrays = {}
    for kind, (X, y) in data.items():
        arrays[kind + "_X"] = np.stack(X).astype(np.float32)
        arrays[kind + "_y"] = np.array(y)
        missing = sorted(set("0123456789") - set(y))
        print(kind, len(y), "glyphs, classes:", "".join(sorted(set(y))), "MISSING DIGITS: " + "".join(missing) if missing else "")
    np.savez_compressed(TEMPLATE_PATH, **arrays)
    for p in problems:
        print("SKIPPED", p)
    return arrays


if __name__ == "__main__":
    build()
