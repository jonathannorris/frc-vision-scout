"""A failed Statbotics fetch must not replace a good file (statbotics._keeps_good_copy)."""
import json

from frc_vision_scout import statbotics as SB


def test_failed_fetch_keeps_a_good_file(tmp_path):
    p = tmp_path / "2026onosh.json"
    p.write_text(json.dumps({"ok": True, "teams": {"610": {}}}))
    assert SB._keeps_good_copy(p, failed=True)
    assert not SB._keeps_good_copy(p, failed=False)


def test_failed_fetch_may_replace_a_bad_or_missing_file(tmp_path):
    p = tmp_path / "2026onosh.json"
    assert not SB._keeps_good_copy(p, failed=True)
    p.write_text(json.dumps({"ok": False, "teams": {}}))
    assert not SB._keeps_good_copy(p, failed=True)
    p.write_text("")
    assert not SB._keeps_good_copy(p, failed=True)


def test_each_run_looks_up_teams_the_earlier_ones_did_not_reach(tmp_path, monkeypatch):
    dash, asked = tmp_path / "dash", []
    (dash / "tba").mkdir(parents=True)

    class Client(SB.Client):
        def __init__(self, force=False):
            super().__init__(force, tmp_path / "cache")

        def get(self, path):
            if not path.startswith("/team_year/"):
                return [], "ok", "2026-12-24T00:00:00+00:00"
            asked.append(int(path.split("/")[2]))
            d = {"team": asked[-1]}
            SB._write_json(self._cache_path(path), {"data": d, "fetched_at": "2020-01-01T00:00:00+00:00"})
            return d, "ok", "2026-12-24T00:00:00+00:00"

    monkeypatch.setattr(SB, "Client", Client)
    monkeypatch.setattr(SB, "MAX_TEAM_YEARS", 2)
    views = []
    monkeypatch.setattr(SB, "season_view", lambda y, recs, wanted, st, fa: views.append((sorted(recs), st)) or {"ok": True, "teams": {}, "status": ""})
    monkeypatch.setattr(SB, "event_view", lambda *a, **k: {"ok": True, "teams": {t: {} for t in "12345"}, "status": ""})
    for _ in range(3):
        SB.fetch(["2026aa"], dash_dir=dash)
    assert set(asked) == {1, 2, 3, 4, 5}
    assert [len(v[0]) for v in views] == [2, 4, 5] and "3 teams not looked up" in views[0][1] and "not looked up" not in views[2][1]


def test_the_events_leave_requests_for_the_teams(tmp_path, monkeypatch):
    import io

    asked = []

    def urlopen(req, timeout):
        path = req.full_url[len(SB.API):]
        asked.append(path)
        ek = path.split("event=")[1].split("&")[0] if "event=" in path else ""
        return io.BytesIO(json.dumps({"name": "x"} if path.startswith("/event/") else [{"event": ek, "team": 7, "epa": {"total_points": 1}}] if ek else [] if path.startswith("/team_years") else {"team": 7}).encode())

    class Client(SB.Client):
        def __init__(self, force=False):
            super().__init__(force, tmp_path / "cache")
    monkeypatch.setattr(SB, "Client", Client)
    monkeypatch.setattr(SB, "MIN_INTERVAL_S", 0)
    monkeypatch.setattr(SB.urllib.request, "urlopen", urlopen)
    SB.fetch([f"2026e{i}" for i in range(44)], dash_dir=tmp_path / "dash")
    assert len(asked) == 2 * 44 + 2 and asked[-1] == "/team_year/7/2026"
