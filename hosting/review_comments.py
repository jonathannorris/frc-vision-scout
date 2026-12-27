"""Read back the comments and verdicts saved on the review page (/review/), through the site's comments API.

The key is read from ../.review_key (the project root, git-ignored, mode 600) inside this script and sent only in the
Authorization header; it is never printed. Read only: this script cannot save or delete anything.

    python3 hosting/review_comments.py list                 # live records, as text, grouped by match
    python3 hosting/review_comments.py list --match 2026oncmp2_qm8
    python3 hosting/review_comments.py list --all           # deleted ones too, with the server's own times
    python3 hosting/review_comments.py list --json          # the records as JSON
    python3 hosting/review_comments.py list --base http://127.0.0.1:8787 --key-file <file>   # wrangler dev

Standard library only.
"""
from __future__ import annotations

import argparse
import json
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY_FILE = ROOT / ".review_key"
BASE = "https://frcscout.app"
PATH = "/review/api/notes"


def read_key(path: Path) -> str:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        raise SystemExit(f"error: {path} missing (see hosting/README.md, 'Review page and comments API')")
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SystemExit(f"error: {path} is readable by others; run: chmod 600 {path}")
    key = path.read_text(encoding="utf-8").strip()
    if len(key) < 32:
        raise SystemExit(f"error: {path} does not hold a key")
    return key


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key goes to the address asked for and to no other: urllib would send it along."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None      # answered as the error it is


def fetch(base: str, key: str, include_deleted: bool) -> list[dict]:
    url = base.rstrip("/") + PATH + ("?all=1" if include_deleted else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                                               "User-Agent": "frc-review-readback"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        # the API's own error text only; the request (and so the key) is never echoed
        detail = e.read(300).decode("utf-8", "replace").strip()
        raise SystemExit(f"error: {url} answered {e.code}: {detail}")
    return body.get("records", [])


def as_text(records: list[dict]) -> str:
    out = []
    by_match: dict[str, list[dict]] = {}
    for r in records:
        by_match.setdefault(r.get("match_key", "?"), []).append(r)
    for match in sorted(by_match):
        out.append(match)
        for r in sorted(by_match[match], key=lambda x: (x.get("time_s") is None, x.get("time_s") or 0, x.get("id", ""))):
            t = r.get("time_s")
            when = f"{int(t // 60)}:{t % 60:04.1f} f{r.get('frame')}" if t is not None else "whole match"
            where = f" stretch {r['stretch']} ({r.get('stretch_robot') or ''})" if r.get("stretch") is not None else ""
            what = f"verdict {r.get('verdict')}" if r.get("kind") == "verdict" else "comment"
            gone = r.get("_server", {}).get("deleted_at")
            flag = f" [deleted {gone}]" if gone else ""
            text = (r.get("text") or "").replace("\n", " / ")
            out.append(f"  {when}{where}: {what}{flag}{': ' + text if text else ''}")
    n_c = sum(r.get("kind") == "comment" for r in records)
    out.append(f"{n_c} comments, {len(records) - n_c} verdicts, {len(by_match)} matches")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list", help="print the saved comments and verdicts")
    ls.add_argument("--match", help="only this match key")
    ls.add_argument("--all", action="store_true", help="include deleted records")
    ls.add_argument("--json", action="store_true", help="print JSON instead of text")
    ls.add_argument("--base", default=BASE, help=f"site address (default {BASE})")
    ls.add_argument("--key-file", type=Path, default=KEY_FILE, help="file holding the key (default: ../.review_key)")
    a = ap.parse_args()

    records = fetch(a.base, read_key(a.key_file), a.all)
    if a.match:
        records = [r for r in records if r.get("match_key") == a.match]
    print(json.dumps(records, indent=1, ensure_ascii=False) if a.json else as_text(records))
    return 0


if __name__ == "__main__":
    sys.exit(main())
