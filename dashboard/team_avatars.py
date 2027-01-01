"""The team icons of the site: every team's own FIRST avatar as a small PNG, data/dashboard/icons/<team>.png, and icons/index.json:
{"icons": {team: start of the file's SHA-1}, "light": [teams whose drawing is too dark for a dark ground]}.

    PYTHONPATH=src .venv/bin/python dashboard/team_avatars.py                       # make the icons from the saved answers, offline (needs Pillow)
    PYTHONPATH=src .venv/bin/python dashboard/team_avatars.py --fetch 2027onwat     # first ask The Blue Alliance for these events' avatars

The saved answers are one file, {year: {team: base64 picture}}, by default data/team_icons_raw.json; --fetch adds to it with the project's read
key, one request per event (/event/<event>/team_media). A team gets its newest picture that is not one flat colour. hosting/sync.py
uploads the icons to the public bucket, new and changed ones only. A team without one gets a drawn robot on the page (js/teamicons.js).
The pictures under thebluealliance.com/avatar/ are not for scripts: they refuse most requests, which looks like "no avatar"."""
import argparse, base64, hashlib, io, json  # noqa: E401
from pathlib import Path

from PIL import Image

DATA = Path(__file__).resolve().parent.parent / "data"
SIZE = 40
PLACEHOLDERS = range(9970, 10000)


def pixels(im: Image.Image) -> list[tuple[int, ...]]:
    return list(zip(*[iter(im.tobytes())] * 4))


def dark(im: Image.Image) -> bool:
    """Dark drawing on a see-through ground: it would vanish on the page's own dark grey."""
    px = [(0.3 * r + 0.59 * g + 0.11 * b, a) for r, g, b, a in pixels(im)]
    seen = [y for y, a in px if a > 128]
    return bool(seen) and len(seen) < 0.8 * len(px) and sum(y < 70 for y in seen) > 0.75 * len(seen)


def picture(code: str) -> Image.Image | None:
    """The avatar, or None for a picture of one flat colour (a few teams sent that)."""
    im = Image.open(io.BytesIO(base64.b64decode(code))).convert("RGBA")
    if im.size != (SIZE, SIZE):
        im = im.resize((SIZE, SIZE))
    im = Image.frombytes("RGBA", im.size, im.tobytes())         # the pixels alone: Pillow would save a colour profile again
    return im if len(set(pixels(im))) >= 2 else None


def newest(raw: dict) -> dict[str, tuple[str, Image.Image]]:
    """{team: (year, picture)}, in the order of the numbers"""
    out = {}
    for year in sorted(raw, reverse=True):
        for team, code in raw[year].items():
            if team.isdigit() and team not in out and int(team) not in PLACEHOLDERS and (im := picture(code)):
                out[team] = (year, im)
    return dict(sorted(out.items(), key=lambda x: int(x[0])))


def png(im: Image.Image) -> bytes:
    """The smallest plain PNG with exactly these pixels: a palette where the colours fit in one, else full colour."""
    px = pixels(im)
    forms = [im if any(p[3] < 255 for p in px) else im.convert("RGB")]
    colours = sorted(set(px), key=lambda c: (c[3], c))          # the see-through ones first, so their list stays short
    if len(colours) <= 256:
        at = {c: i for i, c in enumerate(colours)}
        p = Image.frombytes("P", im.size, bytes(at[c] for c in px))
        p.putpalette([v for c in colours for v in c[:3]])
        if colours[0][3] < 255:
            p.info["transparency"] = bytes(c[3] for c in colours if c[3] < 255)
        forms.append(p)
    made = []
    for form in forms:
        out = io.BytesIO()
        form.save(out, "PNG", optimize=True)
        made.append(out.getvalue())
    body = min(made, key=len)
    if Image.open(io.BytesIO(body)).convert("RGBA").tobytes() != im.tobytes():
        raise ValueError("the packed icon does not have the same pixels")
    return body


def make(raw: dict, out: Path) -> dict[str, str]:
    """Write the icons that are new or changed, and the list; take away those of teams that no longer have one. {team: year of its picture}"""
    out.mkdir(parents=True, exist_ok=True)
    icons, light, years = {}, [], {}
    pictures = newest(raw)
    gone = [f for f in out.glob("*.png") if f.stem not in pictures]
    if len(gone) > 10:                                          # an incomplete file of saved answers, not teams that took theirs back
        raise SystemExit(f"{len(gone)} icons would disappear, such as {gone[0].stem}: is the file of saved answers complete? Nothing changed")
    for team, (year, im) in pictures.items():
        body, file = png(im), out / f"{team}.png"
        if not file.is_file() or file.read_bytes() != body:
            file.write_bytes(body)
        icons[team], years[team] = hashlib.sha1(body).hexdigest()[:8], year
        if dark(im):
            light.append(int(team))
    if not icons:
        raise SystemExit("no icons in the saved answers: nothing changed")
    for file in gone:
        file.unlink()
    (out / "index.json").write_text(json.dumps({"icons": icons, "light": light}, separators=(",", ":")))
    return years


def fetch(events: list[str], raw: dict, key_file: Path | None, cache: Path | None) -> None:
    from frc_vision_scout import tba

    client = tba.Client(key_file=key_file or tba.KEY_FILE, cache_dir=cache or tba.CACHE_DIR)
    for ek in events:
        for m in client.get(f"/event/{ek}/team_media") or []:
            code = (m.get("details") or {}).get("base64Image")
            if m.get("type") == "avatar" and code:
                raw.setdefault(ek[:4], {}).update({k.removeprefix("frc"): code for k in m.get("team_keys") or []})
    failed = [e["path"] for e in client.log if e["error"]]
    if failed:
        raise SystemExit(f"nothing written: {len(failed)} requests failed, first {failed[0]}: {client.log[-1]['error']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, default=DATA / "team_icons_raw.json")
    ap.add_argument("--out", type=Path, default=DATA / "dashboard/icons")
    ap.add_argument("--fetch", nargs="+", default=[], metavar="EVENT")
    ap.add_argument("--tba-key", type=Path)
    ap.add_argument("--cache", type=Path)
    a = ap.parse_args()
    if not a.raw.is_file():
        raise SystemExit(f"{a.raw} is missing: new answers are added to it, never started without it")
    raw = json.loads(a.raw.read_bytes())
    if a.fetch:
        fetch(a.fetch, raw, a.tba_key, a.cache)
        tmp = a.raw.with_name(f".{a.raw.name}.tmp")
        tmp.write_text(json.dumps(raw))
        tmp.replace(a.raw)
    years = list(make(raw, a.out).values())
    size = sum(f.stat().st_size for f in a.out.glob("*.png"))
    print(f"{len(years)} icons, {size / 1e6:.1f} MB, by the year of the picture: " + ", ".join(f"{y} {years.count(y)}" for y in sorted(set(years), reverse=True)))


if __name__ == "__main__":
    main()
