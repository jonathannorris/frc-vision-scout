"""hosting/build.py: the app's plain addresses are rewritten to the app, and nothing else is."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build = load("hosting_build", ROOT / "hosting" / "build.py")
server = load("dashboard_server", ROOT / "dashboard" / "server.py")
RULES = [line.split() for line in build.redirects(server.APP_PAGES).splitlines()]


def target(path):
    """What Cloudflare's _redirects answers for a path: the first rule that matches."""
    for source, to, code in RULES:
        if path == source or (source.endswith("/*") and path.startswith(source[:-1])):
            return to, code
    return None


def test_every_page_of_the_app_is_rewritten():
    js = (ROOT / "dashboard" / "js" / "route.js").read_text(encoding="utf-8")
    pages = re.findall(r'"([a-z]+)"', re.search(r"PAGES = \[([^\]]*)\]", js).group(1))
    assert len(pages) >= 6
    for p in pages:
        for path in (f"/{p}", f"/{p}/", f"/{p}/2026oncmp_f1m2/auto"):
            assert target(path) == ("/app", "200"), path  # 200: same address, no redirect


def test_other_addresses_are_left_alone():
    for path in ("/", "/app", "/app.html", "/eventsx", "/matches", "/data/index.json", "/review/", "/js/events.js", "/x/events"):
        assert target(path) is None, path
