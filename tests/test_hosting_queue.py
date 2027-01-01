"""hosting/put_queue.py (the hourly upload of queue.json) and hosting/queue_events.py (results files of the queued events)."""
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "hosting"), str(ROOT / "src")]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "hosting" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pq, qe = load("put_queue"), load("queue_events")
SECRET = "0123456789abcdefSECRET"
T0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)


def queue(n, hours=0, on_site=51, **more):
    return {"format": 1, "updated": (T0 + timedelta(hours=hours)).isoformat(), "on_site": {"matches": 1, "events": on_site, "teams": 1},
            "queue": [{"event": f"2026a{i:03}", "name": "An event", "stage": "waiting", "teams": [610]} for i in range(n)], **more}


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """puts one queue file; (exit code, the line printed)"""
    (tmp_path / "key").write_text(SECRET)
    monkeypatch.setattr(pq.sync, "KEY_FILE", tmp_path / "key")
    monkeypatch.setattr(pq.sync.pack, "packed", lambda b, out: b"BR" + b)
    monkeypatch.setattr(pq.sync, "unpacked", lambda b: b[2:])
    purges = []
    monkeypatch.setattr(pq.sync, "purge", lambda keys: not purges.append(keys))
    bucket = {"index.json": b"other"}
    monkeypatch.setattr(pq.sync, "r2_get", lambda b, k: bucket.get(k))
    monkeypatch.setattr(pq.sync, "r2_put", lambda b, k, v: bucket.__setitem__(k, v))
    monkeypatch.setattr(pq.sync, "r2_delete", lambda *a: pytest.fail("deleted something"))

    def go(d, *args):
        f = tmp_path / "q.json"
        f.write_bytes(d if isinstance(d, bytes) else json.dumps(d).encode())
        code = pq.main([str(f), *args])
        out = capsys.readouterr().out
        assert out.count("\n") == 1 and SECRET not in out
        assert set(bucket) <= {"index.json", "queue.json", "br/queue.json"} and bucket["index.json"] == b"other"
        return code, out
    go.bucket = bucket
    go.purges = purges
    return go


def test_it_goes_up_once_and_the_same_file_not_again(run):
    d = queue(164)
    assert run(d, "--dry-run")[0] == 0 and "queue.json" not in run.bucket
    assert "uploaded" in run(d)[1] and json.loads(run.bucket["queue.json"]) == d
    assert "already online" in run(d)[1]


def test_an_older_file_is_refused(run):
    run(queue(164, 1))
    assert run(queue(163, 0))[0] == 2 and len(json.loads(run.bucket["queue.json"])["queue"]) == 164


@pytest.mark.parametrize("failed", ["queue.json", "br/queue.json"])
def test_retry_after_either_write_repairs_the_pair_then_clears_both(run, monkeypatch, failed):
    assert run(queue(164))[0] == 0
    run.purges.clear()
    new = queue(163, 1)
    writes = []

    def write(bucket, key, data):
        writes.append(key)
        run.bucket[key] = data
        if key == failed:
            sys.exit("stopped after write")

    monkeypatch.setattr(pq.sync, "r2_put", write)
    assert run(new)[0] == 1 and not run.purges
    before = dict(run.bucket)
    assert run(queue(164))[0] == 2 and run.bucket == before
    assert run(new, "--dry-run")[0] == 0 and run.bucket == before and not run.purges
    assert run(new)[0] == 0
    assert writes == ["queue.json", "br/queue.json"]
    assert run.bucket["br/queue.json"] == b"BR" + run.bucket["queue.json"] == b"BR" + json.dumps(new).encode()
    assert run.purges == [["queue.json", "br/queue.json"]]


@pytest.mark.parametrize("missing", ["queue.json", "br/queue.json"])
def test_each_copy_guards_against_rollback_and_a_broken_run(run, missing):
    new = queue(164, 1)
    assert run(new)[0] == 0
    saved = dict(run.bucket)
    del run.bucket[missing]
    assert run(queue(164))[0] == 2 and run(queue(1, 2))[0] == 2 and missing not in run.bucket
    assert "uploaded" in run(new)[1] and run.bucket == saved
    older = queue(164)
    run.bucket[missing] = (b"BR" if missing.startswith("br/") else b"") + json.dumps(older).encode()
    assert run(older)[0] == 2
    assert "uploaded" in run(new)[1] and run.bucket == saved


def test_failed_purge_is_retried_even_with_two_matching_copies(run, monkeypatch):
    d = queue(164)
    with monkeypatch.context() as m:
        m.setattr(pq.sync, "purge", lambda keys: False)
        code, out = run(d)
        assert code == 1 and "run again" in out
    monkeypatch.setattr(pq.sync, "r2_put", lambda *a: pytest.fail("already uploaded"))
    assert run(d, "--dry-run")[0] == 0 and not run.purges
    assert run(d)[0] == 0 and run.purges == [["queue.json", "br/queue.json"]]


def test_packing_failure_leaves_both_copies_alone(run, monkeypatch):
    def failed(*args):
        raise subprocess.CalledProcessError(1, "brotli")

    monkeypatch.setattr(pq.sync.pack, "packed", failed)
    code, out = run(queue(1))
    assert code == 1 and "brotli" in out and "queue.json" not in run.bucket and not run.purges


def test_short_key_stops_before_reading_the_bucket(run, monkeypatch):
    pq.sync.KEY_FILE.write_text("  too-short-12345\n")
    monkeypatch.setattr(pq.sync, "r2_get", lambda *a: pytest.fail("read the bucket"))
    code, out = run(queue(1))
    assert code == 2 and "privacy check" in out and "too-short" not in out


def test_a_broken_run_is_refused_but_a_queue_that_empties_is_not(run):
    run(queue(164))
    assert run(queue(20, 1))[0] == 2 and run(queue(0, 1))[0] == 2      # gone, and not on the site
    assert run(queue(99, 1, on_site=116))[0] == 0                      # 65 events went live
    assert run(queue(98, 2, on_site=116))[0] == 0                      # one on its way
    assert run(queue(0, 3, on_site=214))[0] == 0


@pytest.mark.parametrize("bad", [
    b"", b"[]", b"{", queue(1, format=2), queue(1, updated="yesterday"), queue(1, updated="2026-12-28T09:42"), queue(1, 48), queue(1, on_site={}),
    queue(1, queue=[{"event": "2026aa"}]), queue(1, queue=queue(1)["queue"] * 2), queue(1, queue=[{**queue(1)["queue"][0], "event": "../x"}]),
    queue(1, note="/Users/someone/x"), queue(1, note="someone@example.org"), queue(1, note=SECRET), queue(1, format=SECRET),
    queue(1, note="192.168.1.4"), queue(1, note="fd00::1")])
def test_a_file_that_is_not_right_stays_off(run, bad):
    assert run(bad)[0] == 2 and "queue.json" not in run.bucket


def test_without_the_key_file_or_the_queue_file_nothing_goes_up(run, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pq.sync, "KEY_FILE", tmp_path / "none")
    assert run(queue(164))[0] == 2
    assert pq.main([str(tmp_path / "missing.json")]) == 2 and "nothing uploaded" in capsys.readouterr().out


def test_a_failed_upload_is_one_line_and_exit_1(run, monkeypatch):
    monkeypatch.setattr(pq.sync, "r2_put", lambda *a: sys.exit("error: upload failed:\nmore\nlines"))
    assert run(queue(164))[0] == 1

    def no_wrangler(*a):
        raise FileNotFoundError(2, "No such file or directory", "npx")
    monkeypatch.setattr(pq.sync, "r2_get", no_wrangler)
    code, out = run(queue(164))
    assert code == 1 and "PATH" in out


def test_results_files_for_queued_events(tmp_path):
    cache, dash = tmp_path / "cache", tmp_path / "dash"
    cache.mkdir()
    dash.mkdir()
    (dash / "index.json").write_text(json.dumps({"events": {"2026live": {}}}))

    def put(ek, matches):
        for suffix, data in (("", {"name": "Two", "year": 2026}), ("__teams__simple", [{"team_number": 610, "nickname": "Coyotes"}]),
                             ("__matches", matches), ("__rankings", None), ("__coprs", None)):
            (cache / f"event__{ek}{suffix}.json").write_text(json.dumps({"fetched_at": T0.isoformat(), "checked_at": T0.isoformat(), "data": data}))
    al = {"team_keys": ["frc610"], "score": 5}
    put("2026two", [{"key": "2026two_qm1", "comp_level": "qm", "set_number": 1, "match_number": 1, "alliances": {"red": al, "blue": al}}])
    put("2026none", [])
    client = lambda: qe.TBA.Client(cache_dir=cache, max_age_s=float("inf"), offline=True)  # noqa: E731
    events = ["2026two", "2026none", "2026live", "2026gone"]
    r = qe.write(events, dash, client)
    assert r["written"] == ["2026two"] and r["live"] == ["2026live"] and set(r["none"]) == {"2026none", "2026gone"} and r["requests"] == 0
    d = json.loads((dash / "tba" / "2026two.json").read_text())
    assert d["ok"] and d["teams"]["610"]["nickname"] == "Coyotes" and d["matches"][0]["label"] == "Qual 1"
    before = (dash / "tba" / "2026two.json").read_bytes()
    assert qe.write(events, dash, client)["same"] == ["2026two"] and (dash / "tba" / "2026two.json").read_bytes() == before
    assert [p.name for p in (dash / "tba").iterdir()] == ["2026two.json"]
