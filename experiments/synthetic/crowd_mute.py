"""Mute the shirts of a built job's crowd, as in Houston's dark halls.

    python experiments/synthetic/crowd_mute.py <job folder> [...]

The people kit's dyes suit a lit gym. In a hall where only the field is lit the stands read as near black with a few
pale shirts, so each shirt keeps 40 % of its colour and 55 % of its light. A job is only muted once."""
import json
import sys
from pathlib import Path

KEEP, LIGHT = 0.40, 0.55


def mute(c):
    grey = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return [round(LIGHT * (grey + KEEP * (v - grey)), 5) for v in c]


def main():
    for folder in sys.argv[1:]:
        path = Path(folder) / "job.json"
        job = json.loads(path.read_text())
        if job.get("crowd_muted"):
            print(Path(folder).name, "already muted")
            continue
        n = 0
        for name, m in job["materials"].items():
            if "shirt_" not in name:
                continue
            if "person" in m:
                m["person"]["dye"] = mute(m["person"]["dye"])
            else:
                m["color"] = mute(m["color"])
            n += 1
        job["crowd_muted"] = True
        new = path.with_suffix(".new")
        new.write_text(json.dumps(job, separators=(",", ":")))
        new.replace(path)
        print(Path(folder).name, n, "shirts muted")


if __name__ == "__main__":
    main()
