"""Copy the dashboard's static files into hosting/public for `wrangler deploy` (run by wrangler: build.command).

Only the files named here are published: the landing page (index.html, landing.css), the app (app.html, style.css),
the scripts, js/*.js and the folders under js/ (js/replay3d/*.js, the 3D field view), and the landing page's
pictures and hero match under img/landing/ (.json, .svg, .jpg only). Not server.py, landing_hero.py or any other
Python file, not README.md, no match data (that lives in R2), no video. The security headers go into public/_headers; the Content-Security-Policy is taken
from dashboard/server.py so the hosted site and the local server send the same one.

    python3 build.py        # standard library only
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "dashboard"
OUT = HERE / "public"
TOP_FILES = ["index.html", "landing.css", "app.html", "style.css"]
# the landing page's own files: its hero match (a small export of one match), its mark and its screenshots
LANDING_DIR = "img/landing"
LANDING_TYPES = {".json", ".svg", ".jpg"}


def main() -> int:
    sys.path.insert(0, str(APP))
    sys.dont_write_bytecode = True
    from server import CSP  # dashboard/server.py: only defines things on import

    # every script under js/, sub-folders included; nothing whose name or folder starts with "." or "_"
    scripts = sorted(f for f in (APP / "js").rglob("*.js")
                     if f.is_file() and not f.is_symlink()
                     and not any(part.startswith((".", "_")) for part in f.relative_to(APP).parts))
    landing = sorted(f for f in (APP / LANDING_DIR).glob("*")
                     if f.is_file() and not f.is_symlink() and f.suffix.lower() in LANDING_TYPES
                     and not f.name.startswith((".", "_")))
    files = [APP / n for n in TOP_FILES] + scripts + landing
    missing = [str(f) for f in files[: len(TOP_FILES)] if not f.is_file()]
    if missing or not scripts or not landing:
        print(f"build: dashboard files missing: {missing or ('js/*.js' if not scripts else LANDING_DIR)}",
              file=sys.stderr)
        return 1

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "js").mkdir(parents=True)
    for f in files:
        dst = OUT / f.relative_to(APP)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dst)

    (OUT / "_headers").write_text(
        "/*\n"
        f"  Content-Security-Policy: {CSP}\n"
        "  X-Content-Type-Options: nosniff\n"
        # YouTube's embedded player needs to be told which site it is on; this is the browsers' default, stated.
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
        # keeps the site out of search results; delete this line to let search engines index it
        "  X-Robots-Tag: noindex\n",
        encoding="utf-8",
    )
    total = sum(f.stat().st_size for f in files)
    print(f"build: {len(files)} files, {total / 1024:.0f} KB -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
