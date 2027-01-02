"""live_files.py [hosting/public] [--site https://frcscout.app] [--times 2]: is the page code online what was built? Fetches every built file and its headers. Reads only.

Cloudflare's Search for Agents puts four "agent:" meta tags into each HTML page; they are left out of the comparison. Files are asked for more than once, because two data centres can
answer differently in the first minute after a deploy. Exit code 1 when a file or a security header differs."""
import argparse
import hashlib
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = re.compile(rb'(<meta name="agent:(?:instructions|endpoint|method|documentation)" content="[^"]*">)+')
HEAD = {"User-Agent": "frc-vision-scout-check", "Accept": "*/*"}       # without "*/*" Cloudflare adds its analytics script to the pages
SECURITY = ("content-security-policy", "x-content-type-options", "referrer-policy")
PAGES = ("/", "/app", "/events", "/js/app.js", "/style.css", "/review/")


def address(file: str) -> str | None:
    """The path at which a built file is served; None for the two that only steer Cloudflare."""
    if file in ("_headers", "_redirects"):
        return None
    if file.endswith("index.html"):
        return "/" + file[:-len("index.html")]
    return "/" + (file[:-5] if file.endswith(".html") else file)


def plain(file: str, body: bytes) -> bytes:
    return AGENT.sub(b"", body) if file.endswith(".html") else body


def get(url: str) -> tuple[int, bytes, dict]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEAD), timeout=30) as r:
            return r.status, r.read(), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, b"", {}


def policies(headers: str) -> dict[str, str]:
    """{"/*": the site's policy, "/review/*": the review page's}, from a build's own _headers: an older build is compared with its own."""
    blocks = (b.strip().splitlines() for b in headers.split("\n\n"))
    return {b[0].strip(): m.group(1).strip() for b in blocks if b and (m := re.search(r"^  Content-Security-Policy: (.+)$", "\n".join(b), re.M))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("public", type=Path, nargs="?", default=ROOT / "hosting/public")
    ap.add_argument("--site", default="https://frcscout.app")
    ap.add_argument("--times", type=int, default=2)
    a = ap.parse_args(argv)
    files = sorted(str(p.relative_to(a.public)) for p in a.public.rglob("*") if p.is_file())
    if "app.html" not in files:
        raise SystemExit(f"{a.public} is no built site: run hosting/build.py")
    policy = policies((a.public / "_headers").read_text(encoding="utf-8"))
    bad, asked = set(), 0
    for k in range(a.times):
        for f in files:
            if address(f) is None:
                continue
            code, body, _ = get(a.site + address(f))
            asked += 1
            if code != 200 or hashlib.sha256(plain(f, body)).digest() != hashlib.sha256(plain(f, (a.public / f).read_bytes())).digest():
                bad.add(f"{address(f)} ({code})")
        if k + 1 < a.times:
            time.sleep(5)
    for p in PAGES:
        code, _, h = get(a.site + p)
        if h.get("content-security-policy") != policy["/review/*" if p.startswith("/review/") else "/*"]:
            bad.add(f"{p}: the policy is not the one in the build's _headers")
        bad |= {f"{p}: no {x}" for x in SECURITY if x not in h}
    print(f"{len(files)} files built, {asked} requests, {len(bad)} differences", *(f"DIFFERENT {x}" for x in sorted(bad)), sep="\n")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
