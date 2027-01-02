"""Local server for the match dashboard: static app + exported data + match videos, with HTTP Range support.

    python3 dashboard/server.py              # http://127.0.0.1:8765/
    python3 dashboard/server.py --port 9000 --verbose

Standard library only (any Python >= 3.9). Binds to 127.0.0.1 only.
  /                 dashboard/index.html (and the other files in dashboard/)
  /js/replay3d/<f>  replay3d/js/<f>            (the 3D replay, a git submodule: git submodule update --init)
  /data/<path>      data/dashboard/<path>      (written by: uv run python -m frc_vision_scout.dashboard_export)
  /video/<file>     data/videos/<file>         (served in place, never copied; Range requests -> 206)
Every response is "Cache-Control: no-cache", so a re-export shows up on reload. A Content-Security-Policy
header limits the page to this origin, plus YouTube's player API script and its embedded player (host
www.youtube.com), the one pinned three.js file the 3D field view imports from cdn.jsdelivr.net, and Cloudflare's
visitor counter, which only the hosted site has.
"""
from __future__ import annotations

import argparse
import email.utils
import json
import mimetypes
import os
import re
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_lists  # noqa: E402
import seasons  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "dashboard"
REPLAY_DIR = ROOT / "replay3d" / "js"      # the submodule frc-match-3d-replay, served as /js/replay3d/ (hosting/build.py does the same)
REPLAY_URL = "js/replay3d/"
DATA_DIR = (ROOT / "data" / "dashboard")
VIDEO_DIR = (ROOT / "data" / "videos")
CHUNK = 256 * 1024
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json", ".webm": "video/webm",
         ".mp4": "video/mp4", ".mkv": "video/x-matroska", ".mov": "video/quicktime", ".svg": "image/svg+xml",
         ".png": "image/png", ".ico": "image/x-icon", ".md": "text/plain; charset=utf-8", ".zip": "application/zip",
         ".xml": "application/xml; charset=utf-8"}
# YouTube's embedded player: its API script (www.youtube.com/iframe_api, which loads
# www.youtube.com/s/player/<version>/www-widgetapi...js) and its iframe on the privacy-enhanced host. Nothing else
# outside this origin; the page itself still talks only to this server.
YT_SCRIPTS = "https://www.youtube.com/iframe_api https://www.youtube.com/s/player/"
YT_FRAME = "https://www.youtube.com"
# The match page's 3D field view (js/field3d.js -> js/replay3d/three.js): this one pinned three.js file, imported as
# a module only when the 3D view is shown. The exact file, not the host (hosting/build.py checks that the
# replay imports nothing else from outside).
THREE_JS = "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js"
# Cloudflare Web Analytics, the hosted site's visitor numbers (the owner's choice, 2 Jan 2027; hosting/README.md, "Visitor numbers").
# Cloudflare itself adds the script to each page, as beacon.min.js/<version>: the "/" at the end allows every version of this one
# script and nothing else on that host. It reports to the page's own address (/cdn-cgi/rum), which connect-src 'self' covers.
ANALYTICS = "https://static.cloudflareinsights.com/beacon.min.js/"
# the hosted site's data files and team icons, on their own address (js/datahome.js, js/teamicons.js); library/ stays on this one
DATA_HOST = "https://data.frcscout.app"
CSP = (f"default-src 'self'; img-src 'self' data: blob: {DATA_HOST}; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
       f"script-src 'self' {YT_SCRIPTS} {THREE_JS} {ANALYTICS}; frame-src {YT_FRAME}; connect-src 'self' {DATA_HOST}; font-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
# the first word of every address that is a page of the app (js/route.js has the same list, and so must hosting/)
APP_PAGES = {"events", "event", "match", "teams", "team", "compare", "training"}
# pages at one address only: /data is the Data page, /data/... are the data files; /queue is the processing queue (EXACT_PAGES in js/route.js)
EXACT_PAGES = {"data", "queue"}
RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def resolve(base: Path, rel: str) -> Path | None:
    """base/rel if it stays inside base (after resolving symlinks such as data -> data.nosync)."""
    base = base.resolve()
    p = (base / rel).resolve()
    try:
        p.relative_to(base)
    except ValueError:
        return None
    return p if p.is_file() else None


_lists: dict = {"of": None, "files": {}}
_lists_lock = threading.Lock()


def site_list(name: str) -> bytes | None:
    index, figures = DATA_DIR / "index.json", DATA_DIR / "season_matches.json"
    with _lists_lock:
        try:
            # rate replaces files by rename, which updates the epa directory even if the index stays the same.
            paths = (index, figures, DATA_DIR / "epa", DATA_DIR / "tba", DATA_DIR / "season.json",
                     *(DATA_DIR.parent / n for n in (seasons.MANIFEST, *map(seasons.teams_filename, seasons.TEAM_YEARS))))
            now = [p.stat().st_mtime_ns if p.exists() else 0 for p in paths]
            if _lists["of"] != now:
                data = json.loads(index.read_bytes())
                numbers = json.loads(figures.read_bytes()) if now[1] else None
                _lists.update(files=site_lists.build(data, numbers, site_lists.load_ratings(DATA_DIR, data), root=DATA_DIR.parent, read=lambda key: (DATA_DIR / key).read_bytes()), of=now)
        except (OSError, ValueError) as e:  # the pages then read index.json
            print(f"no lists: {e}", file=sys.stderr)
            return None
        return _lists["files"].get(name)


class Handler(BaseHTTPRequestHandler):
    server_version = "frc-dashboard/1"
    protocol_version = "HTTP/1.1"  # keep-alive; every response carries Content-Length
    verbose = False

    def log_message(self, fmt, *args):
        if self.verbose:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ------------------------------------------------------------------ routing
    def target(self) -> Path | None:
        path = unquote(urlsplit(self.path).path)
        if "\x00" in path or (path and not path.startswith("/")):      # GET *
            return None
        if path in ("", "/"):
            return resolve(APP_DIR, "index.html")
        if path.split("/")[1] in APP_PAGES or path[1:] in EXACT_PAGES:  # a page of the app: js/app.js reads the address
            return resolve(APP_DIR, "app.html")
        if path.startswith("/data/"):
            return resolve(DATA_DIR, path[len("/data/"):])
        if path.startswith("/video/"):
            name = path[len("/video/"):]
            if "/" in name or name.startswith("."):
                return None
            return resolve(VIDEO_DIR, name)
        rel = path.lstrip("/")
        if rel.lower().endswith(".py") or any(part.startswith(".") for part in rel.split("/")):
            return None
        if rel.startswith(REPLAY_URL):
            return resolve(REPLAY_DIR, rel[len(REPLAY_URL):])
        return resolve(APP_DIR, rel)

    def do_HEAD(self):
        self.serve(head=True)

    def do_GET(self):
        self.serve(head=False)

    # ------------------------------------------------------------------ response
    def common_headers(self, p: Path, st: os.stat_result):
        self.send_header("Content-Type", TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0]
                         or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Last-Modified", email.utils.formatdate(st.st_mtime, usegmt=True))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)

    def serve_list(self, name: str, head: bool):
        """the site's small lists, made from index.json when it or the season's numbers have changed (site_lists.py)"""
        body = site_list(name)
        if body is None:
            self.send_error(HTTPStatus.NOT_FOUND, "not found")
            return
        self.send_response(HTTPStatus.OK)
        for k, v in (("Content-Type", TYPES[".json"]), ("Cache-Control", "no-cache"), ("X-Content-Type-Options", "nosniff"), ("Content-Length", str(len(body)))):
            self.send_header(k, v)
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def serve(self, head: bool):
        name = unquote(urlsplit(self.path).path)
        if name.startswith("/data/lists/"):
            self.serve_list(name[len("/data/"):], head)
            return
        p = self.target()
        if p is None:
            self.send_error(HTTPStatus.NOT_FOUND, "not found")
            return
        try:
            f = open(p, "rb")
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "not found")
            return
        with f:
            st = os.fstat(f.fileno())
            size = st.st_size
            start, end, status = 0, size - 1, HTTPStatus.OK
            rng = self.headers.get("Range")
            if rng:
                m = RANGE_RE.match(rng.strip())
                ok = False
                if m and (m.group(1) or m.group(2)):  # single range only; multi-range -> 416 below
                    a, b = m.group(1), m.group(2)
                    if a:
                        start = int(a)
                        end = min(int(b), size - 1) if b else size - 1
                        ok = start < size and start <= end
                    else:  # suffix: last N bytes
                        nlast = int(b)
                        ok = nlast > 0 and size > 0
                        start, end = max(0, size - nlast), size - 1
                if not ok:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = HTTPStatus.PARTIAL_CONTENT
            length = end - start + 1 if size else 0
            self.send_response(status)
            self.common_headers(p, st)
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(length))
            self.end_headers()
            if head or length == 0:
                return
            f.seek(start)
            left = length
            try:
                while left > 0:
                    buf = f.read(min(CHUNK, left))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    left -= len(buf)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # the browser cancels range requests whenever the video seeks


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self):
        # HTTPServer.server_bind() calls socket.getfqdn(), a reverse DNS lookup that can hang for
        # minutes on macOS (mDNS). The name is never used here, so bind without it.
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="FRC match dashboard server (127.0.0.1 only)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8765)))
    ap.add_argument("--verbose", action="store_true", help="log every request")
    a = ap.parse_args(argv)
    Handler.verbose = a.verbose
    if not (DATA_DIR / "index.json").exists():
        print(f"note: {DATA_DIR / 'index.json'} missing; run: uv run python -m frc_vision_scout.dashboard_export",
              flush=True)
    if not (REPLAY_DIR / "replay.js").exists():
        print("note: the 3D replay is missing, matches show the 2D map; run: git submodule update --init", flush=True)
    httpd = Server(("127.0.0.1", a.port), Handler)
    print(f"FRC match dashboard on http://127.0.0.1:{a.port}/  (Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
