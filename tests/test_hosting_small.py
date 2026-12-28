"""Small tools around the site: importing exports, reading the review comments, the local server."""
import importlib.util
import json
import sys
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("change", [{"id": "2026aa_qm2"}, {"fps": 25.0}, {"frames": 99}])
def test_the_paths_of_another_match_or_run_are_not_imported(tmp_path, change):
    A = load("add_event_2", "hosting/add_event.py")
    src, dash = tmp_path / "src", tmp_path / "dash"
    (src / "2026aa_qm1").mkdir(parents=True)
    dash.mkdir()
    both = {"id": "2026aa_qm1", "fps": 30.0, "frames": 100}
    (src / "2026aa_qm1" / "meta.json").write_text(json.dumps({**both, "event_key": "2026aa"}))
    (src / "2026aa_qm1" / "frames.json").write_text(json.dumps({**both, **change}))
    with pytest.raises(SystemExit):
        A.copy_from_dirs(["2026aa"], dash, [str(src)])
    assert not list(dash.iterdir())
    with pytest.raises(SystemExit, match="frames.json has"):
        A.check_folders(["2026aa"], src)
    (src / "2026aa_qm1" / "frames.json").write_text(json.dumps(both))
    assert A.check_folders(["2026aa"], src) == {"2026aa": 1}


def test_a_match_asked_for_by_name_has_to_be_on_the_pc(tmp_path, monkeypatch):
    A, ran = load("add_event_3", "hosting/add_event.py"), []
    monkeypatch.setattr(A, "pc_awake", lambda: True)
    monkeypatch.setattr(A.subprocess, "run", lambda cmd, **k: ran.append(cmd) or type("R", (), {"returncode": 2 if "qm9" in cmd[-1] else 0}))
    with pytest.raises(SystemExit, match="not on the PC"):
        A.copy_events(["2026aa"], tmp_path, only=["2026aa_qm1", "2026aa_qm9"])
    assert [c[0] for c in ran] == ["ssh"]
    A.copy_events(["2026aa"], tmp_path, only=["2026aa_qm1"])
    assert ran[-1][0] == "rsync"


def test_the_review_key_does_not_follow_a_redirect():
    R, got = load("review_comments", "hosting/review_comments.py"), []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            got.append((self.path, self.headers.get("Authorization")))
            self.send_response(302 if self.path.startswith("/review") else 200)
            self.send_header("Location", "/elsewhere")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        with pytest.raises(SystemExit, match="answered 302"):
            R.fetch(f"http://127.0.0.1:{s.server_port}", "k" * 32, False)
    finally:
        s.shutdown()
    assert [p for p, _ in got] == ["/review/api/notes"]


def test_the_local_server_gives_no_program_text(monkeypatch):
    S = load("dash_server", "dashboard/server.py")
    for path in ("/server.py", "/SERVER.PY", "/server.Py"):
        assert S.Handler.target(type("H", (), {"path": path})()) is None


def test_the_local_server_answers_a_request_without_a_path():
    S = load("dash_server_2", "dashboard/server.py")
    assert S.Handler.target(type("H", (), {"path": "*"})()) is None


def test_names_on_the_landing_page_are_text_not_markup(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "dashboard"))      # it imports sitemap.py beside it, as when it is run
    L = load("landing_bake", "dashboard/landing_bake.py")
    card = L.event_card("2026cmptx", "Science & <Technology>", {"matches": []}, {"matches": []})
    assert "Science &amp; &lt;Technology&gt;" in card and L.RAW == ROOT / "data" / "tba"
