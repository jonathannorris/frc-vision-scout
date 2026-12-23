"""The PNG files of dashboard/screenshots.mjs as the README's pictures: python3 dashboard/screenshots_pack.py <folder with them> [docs/images]
(needs Pillow). Phone pictures 585 px wide, the 3D ones 960, and frames/ as one animation: the clip above, the live replay below."""
import sys
from pathlib import Path

from PIL import Image

src, out = Path(sys.argv[1]), Path(sys.argv[2] if len(sys.argv) > 2 else "docs/images")
for p in sorted(src.glob("site-*-phone.png")) + sorted(src.glob("3d-*.png")):
    im = Image.open(p).convert("RGB")
    w = 585 if p.name.startswith("site-") else 960
    im.resize((w, round(w * im.height / im.width)), Image.LANCZOS).save(out / f"{p.stem}.jpg", quality=84, optimize=True)
frames = []
for a in sorted((src / "frames").glob("a*.png")):
    top, low = (Image.open(q).convert("RGB") for q in (a, a.with_name("b" + a.name[1:])))
    w, h = 640, round(640 * top.height / top.width)
    im = Image.new("RGB", (w, 2 * h + 4), (18, 19, 22))
    im.paste(top.resize((w, h), Image.LANCZOS), (0, 0))
    im.paste(low.resize((w, h), Image.LANCZOS), (0, h + 4))
    frames.append(im)
if frames:  # ten pictures a second, as taken
    frames[0].save(out / "clip-and-replay.webp", save_all=True, append_images=frames[1:], duration=100, loop=0, quality=55, method=4)
