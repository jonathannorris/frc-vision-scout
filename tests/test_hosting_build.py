"""hosting/build.py: the app's plain addresses are rewritten to the app, and nothing else is."""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build = load("hosting_build", ROOT / "hosting" / "build.py")
server = load("dashboard_server", ROOT / "dashboard" / "server.py")
RULES = [line.split() for line in build.redirects(server.APP_PAGES, server.EXACT_PAGES).splitlines()]


def target(path):
    """What Cloudflare's _redirects answers for a path: the first rule that matches."""
    for source, to, code in RULES:
        if path == source or (source.endswith("/*") and path.startswith(source[:-1])):
            return to, code
    return None


def test_every_page_of_the_app_is_rewritten():
    js = (ROOT / "dashboard" / "js" / "route.js").read_text(encoding="utf-8")
    pages = re.findall(r'"([a-z]+)"', re.search(r"const PAGES = \[([^\]]*)\]", js).group(1))
    assert len(pages) >= 6
    for p in pages:
        for path in (f"/{p}", f"/{p}/", f"/{p}/2026oncmp_f1m2/auto"):
            assert target(path) == ("/app", "200"), path  # 200: same address, no redirect


def test_exact_pages_have_one_address_and_nothing_under_it():
    js = (ROOT / "dashboard" / "js" / "route.js").read_text(encoding="utf-8")
    pages = re.findall(r'"([a-z]+)"', re.search(r"EXACT_PAGES = \[([^\]]*)\]", js).group(1))
    assert set(pages) == server.EXACT_PAGES and {"data", "queue"} <= set(pages)
    for p in pages:
        assert target(f"/{p}") == ("/app", "200"), p
        for path in (f"/{p}/", f"/{p}/index.json", f"/{p}/2026oncmp_f1m2/meta.json", f"/{p}x"):  # the Worker's
            assert target(path) is None, path


def test_other_addresses_are_left_alone():
    for path in ("/", "/app", "/app.html", "/eventsx", "/matches", "/data/index.json", "/review/", "/js/events.js", "/x/events"):
        assert target(path) is None, path


def test_pages_with_a_markdown_version_vary_by_accept_and_nothing_else_does():
    text = build.vary(server.APP_PAGES, server.EXACT_PAGES)
    paths = re.findall(r"^(/\S*)\n  Vary: Accept$", text, re.M)
    assert text.count("Vary") == len(paths) == len(set(paths)) < 90  # Cloudflare takes 100 rules in _headers
    assert {"/", "/events", "/event/*", "/team/*", "/match/*", "/data", "/queue"} <= set(paths)
    assert "/data/*" not in paths and "/*" not in paths and not any("review" in p for p in paths)


def test_only_the_review_page_is_kept_out_of_search():
    blocks = {b.splitlines()[0]: b for b in build.headers(server.CSP).strip().split("\n\n")}
    assert set(blocks) == {"/*", "/review/*"}
    assert "X-Robots-Tag: noindex" in blocks["/review/*"]
    assert "robots" not in blocks["/*"].lower()
    assert f"  Content-Security-Policy: {server.CSP}\n" in blocks["/*"] + "\n"  # the site's policy, unchanged


def test_pictures_may_come_from_the_data_address_and_nothing_else_is_wider():
    policy = {name: rest for name, *rest in (part.split() for part in server.CSP.split(";"))}
    icons = (ROOT / "dashboard" / "js" / "teamicons.js").read_text(encoding="utf-8")
    assert 'ICON_BASE = dataUrl("icons/")' in icons
    assert policy["img-src"] == ["'self'", "data:", "blob:", "https://data.frcscout.app"]
    assert policy["connect-src"] == ["'self'", "https://data.frcscout.app"]
    assert policy["default-src"] == policy["font-src"] == ["'self'"] and policy["media-src"] == ["'self'", "blob:"]
    assert policy["object-src"] == policy["base-uri"] == policy["form-action"] == ["'none'"]


def test_scripts_may_come_from_these_addresses_only():
    policy = {name: rest for name, *rest in (part.split() for part in server.CSP.split(";"))}
    counter = "https://static.cloudflareinsights.com/beacon.min.js/"     # ends with "/": Cloudflare adds the script's version
    assert policy["script-src"] == ["'self'", "https://www.youtube.com/iframe_api", "https://www.youtube.com/s/player/",
                                    "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js", counter]
    assert server.CSP.count("cloudflareinsights") == 1      # its report goes to the site's own address, not to that host
    assert server.ANALYTICS == build.ANALYTICS == counter


def test_the_review_page_has_the_clips_and_is_not_counted():
    site, review = ({name: rest for name, *rest in (part.split() for part in p.split(";"))} for p in (server.CSP, build.review_csp(server.CSP)))
    assert "cloudflareinsights" not in build.review_csp(server.CSP)
    assert review.pop("media-src") == [*site.pop("media-src"), build.CLIPS_HOST]
    assert review.pop("script-src") == site.pop("script-src")[:-1]
    assert review == site
    for other in ("", server.ANALYTICS + "v1", f"{server.ANALYTICS} {server.ANALYTICS}"):     # a policy it does not know stops the build
        with pytest.raises(SystemExit, match="update review_csp"):
            build.review_csp(server.CSP.replace(server.ANALYTICS, other))


def test_the_live_check_takes_the_policies_from_the_build():
    live = load("hosting_live_files", ROOT / "hosting" / "live_files.py")
    text = build.headers(server.CSP) + build.vary(server.APP_PAGES, server.EXACT_PAGES)
    assert live.policies(text) == {"/*": server.CSP, "/review/*": build.review_csp(server.CSP)}
    assert "/review/" in live.PAGES and "/" in live.PAGES


def test_robots_and_sitemap_are_published():
    assert {"robots.txt", "sitemap.xml"} <= set(build.TOP_FILES)
    # the file is public: it must not give the unlisted page's address away
    for name in ("robots.txt", "sitemap.xml"):
        assert "/review" not in (ROOT / "dashboard" / name).read_text(encoding="utf-8")


def test_the_replay_must_be_there_and_import_only_what_the_policy_allows(tmp_path):
    with pytest.raises(SystemExit, match="git submodule update --init"):       # an empty submodule folder
        build.replay_scripts(tmp_path, server.CSP)
    (tmp_path / "replay.js").write_text('import "./three.js";')
    (tmp_path / "three.js").write_text(f'export * from "{server.THREE_JS}";')
    (tmp_path / "main.js").write_text("")
    assert [f.name for f in build.replay_scripts(tmp_path, server.CSP)] == ["replay.js", "three.js"]
    (tmp_path / "three.js").write_text('export * from "https://cdn.jsdelivr.net/npm/three@0.171.0/build/three.module.min.js";')
    with pytest.raises(SystemExit, match="does not allow"):
        build.replay_scripts(tmp_path, server.CSP)


def test_the_replay_in_use_is_allowed():
    assert len(build.replay_scripts(build.REPLAY, server.CSP)) >= 13
