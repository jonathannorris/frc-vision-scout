"""hosting/compare_exports.py and live_files.py: corrected matches against the site, and the built pages against the live ones."""
import copy
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).parents[1] / "hosting"


def load(name):
    mod = importlib.util.module_from_spec(s := importlib.util.spec_from_file_location("hc_" + name, HERE / f"{name}.py"))
    s.loader.exec_module(mod)
    return mod


exports, live = load("compare_exports"), load("live_files")
OLD = {"id": "2026xx_qm1", "exported_at": "2026-12-30T10:00:00+00:00", "official": {"red": {"auto": 1}}, "final": {"red_fuel": 5}, "robots": {"R1": {"team": 610}},
       "tables": {"alliance_fuel": [{"alliance": "red", "period": "total", "counter_balls": 5}], "scouting_summary": [{"slot": "R1", "total_fuel_est": 5, "distance_m": 9}]}}


def put(folder, meta):
    d = folder / meta["id"]
    d.mkdir(parents=True)
    d.joinpath("meta.json").write_text(json.dumps(meta))
    d.joinpath("frames.json").write_text("{}")


def run(tmp_path, capsys, **change):
    new = copy.deepcopy(OLD) | {"exported_at": "2026-12-31T10:00:00+00:00"} | change
    put(tmp_path / "site", OLD)
    put(tmp_path / "new", new)
    return exports.main([str(tmp_path / "new"), "--site", str(tmp_path / "site"), "--robots"]), capsys.readouterr().out


def test_a_wanted_change(tmp_path, capsys):
    tables = copy.deepcopy(OLD["tables"])
    tables["scouting_summary"][0]["total_fuel_est"] = 3
    code, out = run(tmp_path, capsys, tables=tables)
    assert code == 0 and "R1 610: total_fuel_est 5 -> 3" in out and "meta/tables/scouting_summary/[]/total_fuel_est" in out and "end score differ: none" in out


def test_what_must_not_go_out(tmp_path, capsys):
    code, out = run(tmp_path, capsys, robots={"R1": {"team": 1114}}, official={}, exported_at=OLD["exported_at"])
    assert code == 1 and out.count("FAULT") == 3


def test_a_match_that_is_not_live_is_no_correction(tmp_path, capsys):
    put(tmp_path / "new", OLD)
    (tmp_path / "site").mkdir()
    assert exports.main([str(tmp_path / "new"), "--site", str(tmp_path / "site")]) == 1 and "not on the site yet: ['2026xx_qm1']" in capsys.readouterr().out


def test_addresses_of_built_files():
    assert [live.address(f) for f in ("index.html", "app.html", "review/index.html", "js/app.js", "_headers", "_redirects")] == ["/", "/app", "/review/", "/js/app.js", None, None]


def test_cloudflares_tags_do_not_count():
    page = b'<head><meta name="agent:method" content="GET"><meta name="agent:endpoint" content="https://x/?q={q}"></head>'
    assert live.plain("app.html", page) == b"<head></head>" and live.plain("js/a.js", page) == page
