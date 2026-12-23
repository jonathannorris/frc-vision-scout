"""The team icons of the Teams page: every team's FIRST avatar in one picture, img/teams/avatars.png, and avatars.json
({"size", "cols", "teams": [numbers in the order of the picture]}).

Run by hand when teams are added: python3 dashboard/team_avatars.py [--cache DIR]. Needs Pillow. The avatars are the teams' own
40 x 40 pictures, as The Blue Alliance shows them (www.thebluealliance.com/avatar/<year>/frc<team>.png, no key needed); the page
itself never asks another site for them. Each is asked for once and kept in the cache; a team without one is left out."""
import argparse, concurrent.futures, io, json, math, time, urllib.error, urllib.request  # noqa: E401
from pathlib import Path

from PIL import Image

APP = Path(__file__).resolve().parent
SIZE, YEAR = 40, 2026


def fetch(team: str, cache: Path) -> bytes | None:
    f, none = cache / f"{team}.png", cache / f"{team}.none"
    if f.exists():
        return f.read_bytes()
    if none.exists():
        return None
    for wait in (2, 8, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://www.thebluealliance.com/avatar/{YEAR}/frc{team}.png", headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                data, kind = r.read(), r.headers.get("Content-Type", "")
            time.sleep(0.25)
            if kind.startswith("image/"):
                f.write_bytes(data)
                return data
            break
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):  # no avatar
                break
            if wait is None:
                raise
            time.sleep(wait)
    none.touch()
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--index", type=Path, default=APP.parent / "data/dashboard/index.json")
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    teams = sorted((t for t in json.loads(a.index.read_text())["teams"] if t.isdigit()), key=int)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        got = [(t, d) for t, d in zip(teams, pool.map(lambda t: fetch(t, a.cache), teams)) if d]
    cols = math.ceil(math.sqrt(len(got)))
    sheet = Image.new("RGBA", (cols * SIZE, math.ceil(len(got) / cols) * SIZE))
    for i, (_, d) in enumerate(got):
        im = Image.open(io.BytesIO(d)).convert("RGBA")
        sheet.paste(im if im.size == (SIZE, SIZE) else im.resize((SIZE, SIZE)), (i % cols * SIZE, i // cols * SIZE))
    out = APP / "img/teams"
    out.mkdir(parents=True, exist_ok=True)
    sheet.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(out / "avatars.png", optimize=True)
    (out / "avatars.json").write_text(json.dumps({"size": SIZE, "cols": cols, "teams": [int(t) for t, _ in got]}, separators=(",", ":")))
    print(f"{len(got)} of {len(teams)} teams have an avatar; {(out / 'avatars.png').stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
