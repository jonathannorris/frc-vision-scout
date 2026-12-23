"""The team icons of the Teams page: every team's FIRST avatar in one picture, img/teams/avatars.png, and avatars.json
({"size", "cols", "teams": [numbers in the order of the picture], "light": [those too dark for a dark ground]}).

Run by hand when teams are added: python3 dashboard/team_avatars.py [--cache DIR]. Needs Pillow. The avatars are the teams' own
40 x 40 pictures, as The Blue Alliance shows them (www.thebluealliance.com/avatar/<year>/frc<team>.png, no key needed); the page
itself never asks another site for them. Teams send one in some years only, so the newest since 2018 is taken. Each is asked for
once and kept in the cache; a team without one is left out."""
import argparse, concurrent.futures, io, json, math, time, urllib.error, urllib.request  # noqa: E401
from pathlib import Path

from PIL import Image

APP = Path(__file__).resolve().parent
SIZE, YEARS = 40, range(2026, 2017, -1)


def get(team: str, year: int) -> bytes | None:
    for wait in (2, 8, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://www.thebluealliance.com/avatar/{year}/frc{team}.png", headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                data, kind = r.read(), r.headers.get("Content-Type", "")
            return data if kind.startswith("image/") else None
        except (urllib.error.URLError, TimeoutError) as e:
            if getattr(e, "code", 0) in (403, 404):  # none that year
                return None
            if wait is None:
                raise
            time.sleep(wait)
    return None


def fetch(team: str, cache: Path) -> bytes | None:
    f, none = cache / f"{team}.png", cache / f"{team}.none"
    if f.exists():
        return f.read_bytes()
    if none.exists():
        return None
    for year in YEARS:
        time.sleep(0.05)
        if data := get(team, year):
            f.write_bytes(data)
            return data
    none.touch()
    return None


def pixels(im: Image.Image) -> list[tuple[int, ...]]:
    return list(zip(*[iter(im.tobytes())] * 4))


def blank(d: bytes) -> bool:
    """One flat colour (a few teams sent that): as good as none."""
    return len(set(pixels(Image.open(io.BytesIO(d)).convert("RGBA")))) < 3


def dark(im: Image.Image) -> bool:
    """Dark drawing on a see-through ground: it would vanish on the page's own dark grey."""
    px = [(0.3 * r + 0.59 * g + 0.11 * b, a) for r, g, b, a in pixels(im)]
    seen = [y for y, a in px if a > 128]
    return bool(seen) and len(seen) < 0.8 * len(px) and sum(y < 70 for y in seen) > 0.75 * len(seen)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--index", type=Path, default=APP.parent / "data/dashboard/index.json")
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    teams = sorted((t for t in json.loads(a.index.read_text())["teams"] if t.isdigit()), key=int)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        got = [(t, d) for t, d in zip(teams, pool.map(lambda t: fetch(t, a.cache), teams)) if d and not blank(d)]
    cols = math.ceil(math.sqrt(len(got)))
    sheet = Image.new("RGBA", (cols * SIZE, math.ceil(len(got) / cols) * SIZE))
    light = []
    for i, (t, d) in enumerate(got):
        im = Image.open(io.BytesIO(d)).convert("RGBA")
        if dark(im):
            light.append(int(t))
        sheet.paste(im if im.size == (SIZE, SIZE) else im.resize((SIZE, SIZE)), (i % cols * SIZE, i // cols * SIZE))
    out = APP / "img/teams"
    out.mkdir(parents=True, exist_ok=True)
    sheet.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(out / "avatars.png", optimize=True)
    (out / "avatars.json").write_text(json.dumps({"size": SIZE, "cols": cols, "teams": [int(t) for t, _ in got], "light": light}, separators=(",", ":")))
    print(f"{len(got)} of {len(teams)} teams have an avatar; {(out / 'avatars.png').stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
