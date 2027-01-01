"""all_starts.py <event or folder with videos> <out.jpg> [seconds]: one small frame of every match (90 s into the video unless told otherwise), to find where the camera changes.

An event key is looked up as "<event> - <name>" in FRC_NAS_DIR, then in the two archives of the batch PC. A video shorter than that gives a black tile. Reads only."""
import os
import re
import sys
from pathlib import Path

import cv2
import numpy as np

HOME = Path.home() / "nas/Backup"
PLACES = [Path(p) for p in (os.environ.get("FRC_NAS_DIR"), HOME / "FRC Match Tracker Data/videos_r2_2026", HOME / "FRC 2026 Match Videos") if p]


def folder(event: str) -> Path:
    if Path(event).is_dir():
        return Path(event)
    for x in PLACES:
        for d in x.glob(event + " -*"):
            return d
    raise SystemExit(f"no folder '{event} - ...' in {', '.join(map(str, PLACES))}: set FRC_NAS_DIR or name the folder")


def videos(d: Path) -> list[Path]:
    """Qualification matches first, then the playoffs, the finals last; each by number."""
    return sorted((p for p in d.iterdir() if p.suffix in (".mp4", ".webm", ".mkv") and "_" in p.stem and p.name[0] != "."),
                  key=lambda p: ("_qm" not in p.name, "_f" in p.name, *map(int, re.findall(r"\d+", p.stem.split("_")[1]))))


def tile(p: Path, t: float) -> np.ndarray:
    v = cv2.VideoCapture(str(p))
    v.set(cv2.CAP_PROP_POS_FRAMES, int(t * (v.get(cv2.CAP_PROP_FPS) or 30)))
    ok, im = v.read()
    im = cv2.resize(im, (320, 180), interpolation=cv2.INTER_AREA) if ok else np.zeros((180, 320, 3), np.uint8)
    return cv2.putText(im, p.stem.split("_", 1)[1], (6, 170), 0, .7, (0, 255, 255), 2)


def main(event: str, out: str, t: str = "90") -> None:
    T = [tile(p, float(t)) for p in videos(folder(event))]
    if not T:
        raise SystemExit("no videos there")
    n = len(T)
    T += [np.zeros_like(T[0])] * (-n % 8)
    cv2.imwrite(out, np.vstack([np.hstack(T[i:i + 8]) for i in range(0, len(T), 8)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    print(f"{n} matches at {t} s: {out}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:4])
