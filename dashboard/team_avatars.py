"""The team icons of the site: every team's FIRST avatar in one picture, img/teams/avatars.png, and avatars.json ({"size", "cols",
"teams": [numbers in the order of the picture], "light": [those too dark for a dark ground]}).

Run by hand when events are added:

    PYTHONPATH=src uv run python dashboard/team_avatars.py [--tba-key PATH]     (needs Pillow)

The avatars are the teams' own 40 x 40 pictures. They come from The Blue Alliance's API with the project's read key, one request
per event (/event/<event>/team_media), then /team/<team>/media/<last year> for teams that sent none this season, as far as the
client's own limit of requests goes; answers are cached as all of the project's TBA data. Teams still without one get a drawn robot on the page (js/teamlist.js).
The pictures under thebluealliance.com/avatar/ are not for scripts: they refuse most requests, which looks like "no avatar"."""
import argparse, base64, io, json, math  # noqa: E401
from pathlib import Path

from PIL import Image

from frc_vision_scout import tba

APP = Path(__file__).resolve().parent
SIZE = 40


def pixels(im: Image.Image) -> list[tuple[int, ...]]:
    return list(zip(*[iter(im.tobytes())] * 4))


def dark(im: Image.Image) -> bool:
    """Dark drawing on a see-through ground: it would vanish on the page's own dark grey."""
    px = [(0.3 * r + 0.59 * g + 0.11 * b, a) for r, g, b, a in pixels(im)]
    seen = [y for y, a in px if a > 128]
    return bool(seen) and len(seen) < 0.8 * len(px) and sum(y < 70 for y in seen) > 0.75 * len(seen)


def avatars(media: list | None) -> dict[str, Image.Image]:
    """{team: picture} of the avatars in a list of TBA media; a picture of one flat colour (a few teams sent that) is left out."""
    out = {}
    for m in media or []:
        code = (m.get("details") or {}).get("base64Image")
        if m.get("type") != "avatar" or not code:
            continue
        im = Image.open(io.BytesIO(base64.b64decode(code))).convert("RGBA")
        if len(set(pixels(im))) >= 3:
            out.update({k.removeprefix("frc"): im for k in m.get("team_keys") or []})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", type=Path, default=APP.parent / "data/dashboard/index.json")
    ap.add_argument("--tba-key", type=Path, default=tba.KEY_FILE)
    ap.add_argument("--cache", type=Path, default=tba.CACHE_DIR)
    a = ap.parse_args()
    client = tba.Client(key_file=a.tba_key, cache_dir=a.cache)
    index = json.loads(a.index.read_text())
    teams, have = sorted((t for t in index["teams"] if t.isdigit()), key=int), {}
    events = sorted({m["event_key"] for m in index["matches"] if m.get("event_key")})
    for ek in events:
        have.update(avatars(client.get(f"/event/{ek}/team_media")))
    now, last = sum(t in have for t in teams), int(events[0][:4]) - 1
    for t in [t for t in teams if t not in have]:
        if client.requests >= tba.MAX_REQUESTS:
            break
        have.update(avatars(client.get(f"/team/frc{t}/media/{last}")))
    failed = [e["path"] for e in client.log if e["error"]]
    if failed:
        raise SystemExit(f"nothing written: {len(failed)} requests failed, first {failed[0]}: {client.log[-1]['error']}")
    got = [t for t in teams if t in have]
    cols, light = math.ceil(math.sqrt(len(got))), []
    sheet = Image.new("RGBA", (cols * SIZE, math.ceil(len(got) / cols) * SIZE))
    for i, t in enumerate(got):
        im = have[t]
        if dark(im):
            light.append(int(t))
        sheet.paste(im if im.size == (SIZE, SIZE) else im.resize((SIZE, SIZE)), (i % cols * SIZE, i // cols * SIZE))
    out = APP / "img/teams"
    out.mkdir(parents=True, exist_ok=True)
    sheet.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(out / "avatars.png", optimize=True)
    (out / "avatars.json").write_text(json.dumps({"size": SIZE, "cols": cols, "teams": [int(t) for t in got], "light": light}, separators=(",", ":")))
    print(f"{len(got)} of {len(teams)} teams have an avatar ({now} of this season); {(out / 'avatars.png').stat().st_size // 1024} kB; {client.requests} requests")


if __name__ == "__main__":
    main()
