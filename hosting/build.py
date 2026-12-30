"""Copy the dashboard's static files into hosting/public for `wrangler deploy` (run by wrangler: build.command).

Only the files named here are published: the landing page (index.html, landing.css), the app (app.html, style.css),
robots.txt and sitemap.xml (the list of public pages, written by landing_bake.py),
the scripts, js/*.js and the folders under js/, the 3D field view as js/replay3d/*.js (from the git submodule replay3d/,
see replay_scripts()), and the landing page's
files under img/landing/ (.json, .svg, .jpg, .mp4 only): its short broadcast clip, the clip's data and pictures, the
team list. That clip is the only video published. Also the Teams page's two icon files, by name (TEAM_ICONS). Not
server.py, landing_bake.py, landing_clip.py or any other Python file, not README.md, no match data (that lives in R2).
The security headers go into public/_headers; the
Content-Security-Policy is taken from dashboard/server.py so the hosted site and the local server send the same one.
The app's plain addresses (/events, /match/<id>/play, ...) go into public/_redirects: see redirects().

The unlisted review page, /review/, comes from experiments/synthetic/review/ (its .html, .js, .json and .css files at
the top of that folder, nothing else) once REVIEW_PAGE_LIVE is True; until then /review/ is a one-line placeholder.
/review/* gets the site's policy with one addition, the public clips bucket in media-src, so the page can play its
videos; every other path keeps the site's policy exactly. /review/* is also the only part of public/ with a noindex
header: search engines may list the other pages (the owner's decision, 27 Dec 2026). See headers().

    python3 build.py        # standard library only
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "dashboard"
OUT = HERE / "public"
REPLAY = HERE.parent / "replay3d" / "js"    # the 3D replay: the submodule frc-match-3d-replay
# import / export ... from "<url>" and import("<url>") with an outside address
URL_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)["'](https?://[^"']+)["']""")
TOP_FILES = ["index.html", "landing.css", "app.html", "style.css", "robots.txt", "sitemap.xml"]
# the landing page's own files: its short broadcast clip (the only video published), the clip's data and pictures, the
# team list and the mark
LANDING_DIR = "img/landing"
LANDING_TYPES = {".json", ".svg", ".jpg", ".mp4"}
# the Teams page's icons: the teams' own FIRST avatars in one picture, and where each one is in it. Only these two files
# of that folder; the page works without them
TEAM_ICONS = ["img/teams/avatars.png", "img/teams/avatars.json"]

# the review page (README.md, "Review page and comments API"); False serves a placeholder at /review/
REVIEW_PAGE_LIVE = True
REVIEW_SRC = HERE.parent / "experiments" / "synthetic" / "review"
REVIEW_TYPES = {".html", ".js", ".json", ".css"}
# the one host added to the review page's policy, in media-src only: the public bucket of finished clips
CLIPS_HOST = "https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev"
REVIEW_PLACEHOLDER = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                      "<title>Review</title></head><body><p>Nothing to review yet.</p></body></html>\n")


def review_csp(csp: str) -> str:
    """The site's policy with CLIPS_HOST added to media-src, and nothing else changed."""
    old = "media-src 'self' blob:;"
    if csp.count(old) != 1:
        raise SystemExit(f"build: the site policy no longer has exactly one {old!r}; update review_csp()")
    return csp.replace(old, f"media-src 'self' blob: {CLIPS_HOST};")


def team_icons(app: Path) -> list[Path]:
    """TEAM_ICONS, or nothing while neither is there. One without the other would show wrong or no icons: stop."""
    found = [app / n for n in TEAM_ICONS if (app / n).is_file() and not (app / n).is_symlink()]
    if found and len(found) != len(TEAM_ICONS):
        raise SystemExit(f"build: only {found[0].name} of {', '.join(TEAM_ICONS)} is there; both or neither")
    return found


def replay_scripts(folder: Path, csp: str) -> list[Path]:
    """The 3D replay's scripts, all but main.js (its stand-alone page's). Stops when they are not there (an empty submodule
    folder would publish a site without its 3D view) or when one imports an outside file the policy does not allow."""
    found = sorted(f for f in folder.glob("*.js") if f.is_file() and not f.is_symlink() and f.name != "main.js")
    if "replay.js" not in {f.name for f in found}:
        raise SystemExit(f"build: the 3D replay is not in {folder}; run: git submodule update --init")
    allowed = next(part.split()[1:] for part in csp.split(";") if part.split()[:1] == ["script-src"])
    for f in found:
        for url in URL_IMPORT.findall(f.read_text(encoding="utf-8")):
            if url not in allowed and not any(s.endswith("/") and url.startswith(s) for s in allowed):
                raise SystemExit(f"build: {f.name} imports {url}, which script-src in dashboard/server.py does not allow")
    return found


def redirects(pages, exact=()) -> str:
    """public/_redirects: every address whose first part is a page of the app is answered with the app, at the same
    address. 200 means a rewrite, not a redirect. The target is /app, not /app.html, which Cloudflare answers with a 307.
    /<page>/* does not cover /<page> itself, so each page has two lines; /eventsx matches neither.
    exact: pages at one address only, one line each. /data is the Data page, but /data/* are the data files, which the
    Worker serves, so there must be no line for /data/*."""
    return ("".join(f"/{p} /app 200\n/{p}/* /app 200\n" for p in sorted(pages))
            + "".join(f"/{p} /app 200\n" for p in sorted(exact)))


def vary(pages, exact=()) -> str:
    """The part of public/_headers for the pages that also have a markdown version (src/markdown.js): Vary: Accept, so no
    cache gives one version to a request for the other. The same addresses as redirects(), and the landing page."""
    paths = ["/"] + [p for name in sorted(pages) for p in (f"/{name}", f"/{name}/*")] + [f"/{name}" for name in sorted(exact)]
    return "".join(f"\n{p}\n  Vary: Accept\n" for p in paths)


def headers(csp: str) -> str:
    """public/_headers. Search engines may list every page but the unlisted review page, which alone sends noindex. (The
    Worker sends its own noindex with /data/* and /review/api/*; _headers does not reach its answers.)"""
    return (
        "/*\n"
        f"  Content-Security-Policy: {csp}\n"
        "  X-Content-Type-Options: nosniff\n"
        # YouTube's embedded player needs to be told which site it is on; this is the browsers' default, stated.
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
        # the review page: "!" drops the site policy set above for these paths, then the review policy replaces it
        "\n/review/*\n"
        "  ! Content-Security-Policy\n"
        f"  Content-Security-Policy: {review_csp(csp)}\n"
        "  X-Robots-Tag: noindex\n"
    )


def main() -> int:
    sys.path.insert(0, str(APP))
    sys.dont_write_bytecode = True
    from server import APP_PAGES, CSP, EXACT_PAGES, REPLAY_URL  # dashboard/server.py: only defines things on import

    # every script under js/, sub-folders included; nothing whose name or folder starts with "." or "_"
    scripts = sorted(f for f in (APP / "js").rglob("*.js")
                     if f.is_file() and not f.is_symlink()
                     and not any(part.startswith((".", "_")) for part in f.relative_to(APP).parts))
    landing = sorted(f for f in (APP / LANDING_DIR).glob("*")
                     if f.is_file() and not f.is_symlink() and f.suffix.lower() in LANDING_TYPES
                     and not f.name.startswith((".", "_")))
    files = [APP / n for n in TOP_FILES] + scripts + landing + team_icons(APP)
    missing = [str(f) for f in files[: len(TOP_FILES)] if not f.is_file()]
    if missing or not scripts or not landing:
        print(f"build: dashboard files missing: {missing or ('js/*.js' if not scripts else LANDING_DIR)}",
              file=sys.stderr)
        return 1

    review = []
    if REVIEW_PAGE_LIVE:
        review = sorted(f for f in REVIEW_SRC.glob("*")
                        if f.is_file() and not f.is_symlink() and f.suffix.lower() in REVIEW_TYPES
                        and not f.name.startswith((".", "_")))
        if not (REVIEW_SRC / "index.html").is_file():
            print(f"build: {REVIEW_SRC / 'index.html'} missing", file=sys.stderr)
            return 1

    replay = replay_scripts(REPLAY, CSP)
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "js").mkdir(parents=True)
    for f in files:
        dst = OUT / f.relative_to(APP)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dst)
    (OUT / REPLAY_URL).mkdir(parents=True)
    for f in replay:
        shutil.copyfile(f, OUT / REPLAY_URL / f.name)
    (OUT / "review").mkdir()
    for f in review:
        shutil.copyfile(f, OUT / "review" / f.name)
    if not review:
        (OUT / "review" / "index.html").write_text(REVIEW_PLACEHOLDER, encoding="utf-8")

    (OUT / "_redirects").write_text(redirects(APP_PAGES, EXACT_PAGES), encoding="utf-8")
    (OUT / "_headers").write_text(headers(CSP) + vary(APP_PAGES, EXACT_PAGES), encoding="utf-8")
    total = sum(f.stat().st_size for f in files + replay + review)
    page = f"review page {len(review)} files" if review else "review placeholder"
    print(f"build: {len(files) + len(replay)} files + {page}, {total / 1024:.0f} KB -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
