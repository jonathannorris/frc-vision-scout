"""hosting/sync.py: the Data page's ZIPs (what may be in one, the order they go up in) and files read one at a time."""
import hashlib
import importlib.util
import io
import json
import re
import zipfile
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sync = load("hosting_sync", ROOT / "hosting" / "sync.py")
ez = load("event_zips", ROOT / "dashboard" / "event_zips.py")
SECRET = "0123456789abcdefSECRET"
INSIDE = [("a/README.txt", b"hello " * 50), ("a/a_qm1/meta.json", b'{"x": 1}' * 50)]


@pytest.fixture
def site(tmp_path, monkeypatch):
    """a small data/dashboard with ZIPs, and a bucket that is a dictionary"""
    data = tmp_path / "dashboard"
    rows = []
    for mid in ("2026aa_qm1", "2026aa_qm2", "2026bb_qm1"):
        (data / mid).mkdir(parents=True)
        when, ek = "2026-12-01T00:00:00+00:00", mid.split("_")[0]
        (data / mid / "meta.json").write_text(json.dumps({"id": mid, "exported_at": when, "robots": {}}))
        (data / mid / "frames.json").write_text(json.dumps({"id": mid}))
        rows.append({"id": mid, "event_key": ek, "exported_at": when})
    (data / "field.json").write_text("{}")
    (data / "index.json").write_text(json.dumps({"matches": rows, "events": {"2026aa": {}, "2026bb": {}}}))
    assert ez.main(["--data", str(data)]) == 0
    (tmp_path / "key").write_text(SECRET)
    monkeypatch.setattr(sync, "DATA_DIR", data)
    monkeypatch.setattr(sync.seasons, "needed", lambda root: {})  # its own test is in test_site_seasons.py
    monkeypatch.setattr(sync.pack, "packed", lambda b, out: b"BR" + b)
    monkeypatch.setattr(sync, "unpacked", lambda b: b[2:])
    monkeypatch.setattr(sync, "KEY_FILE", tmp_path / "key")
    monkeypatch.setattr(sync, "PURGE_TOKEN_FILE", tmp_path / "missing")
    bucket, order = {}, []
    monkeypatch.setattr(sync, "r2_get", lambda b, k: bucket.get(k))
    monkeypatch.setattr(sync, "r2_put", lambda b, k, v: (bucket.__setitem__(k, v), order.append(k)))
    monkeypatch.setattr(sync, "r2_put_many", lambda b, ks, read: [(bucket.__setitem__(k, read(k)), order.append(k)) for k in ks])
    monkeypatch.setattr(sync, "BATCH_SECONDS", 0)
    return data, bucket, order


def uploads(order):
    """without the records, and without the site's own extras (lists/ and br/, which have their own test)"""
    return [k for k in order if not k.startswith(("_", "br/", "lists/"))]


def test_zips_go_up_after_the_matches_and_before_their_list(site):
    data, bucket, order = site
    assert sync.main([]) == 0
    assert uploads(order)[-4:] == ["downloads/2026aa.zip", "downloads/2026bb.zip", "downloads/index.json", "index.json"]
    assert bucket["downloads/2026aa.zip"] == (data / "downloads" / "2026aa.zip").read_bytes()
    assert sync.content_type("downloads/2026aa.zip") == "application/zip"
    order.clear()
    assert sync.main(["--changed-only"]) == 0 and uploads(order) == []


def test_only_the_changed_events_zip_goes_up(site):
    data, bucket, order = site
    assert sync.main([]) == 0
    index = json.loads((data / "index.json").read_text())
    index["matches"][2]["exported_at"] = "2026-12-09T00:00:00+00:00"
    (data / "2026bb_qm1" / "meta.json").write_text(json.dumps({"id": "2026bb_qm1", "exported_at": "2026-12-09T00:00:00+00:00"}))
    (data / "index.json").write_text(json.dumps(index))
    order.clear()
    assert sync.main(["--changed-only"]) == 2 and order == []          # the ZIP was not made again: nothing goes up
    assert ez.main(["--data", str(data)]) == 0
    assert sync.main(["--changed-only"]) == 0
    assert uploads(order) == ["2026bb_qm1/meta.json", "downloads/2026bb.zip", "downloads/index.json", "index.json"]


@pytest.mark.parametrize("args", [[], ["--changed-only"]])
def test_a_match_file_changed_under_the_same_export_time_stops_it(site, args):
    data, bucket, order = site
    assert sync.main([]) == 0
    (data / "2026aa_qm1" / "frames.json").write_text('{"other": 1}')
    order.clear()
    assert sync.main(args) == 2 and order == []


def test_missing_and_unlisted_zips_stop_it(site):
    data, bucket, order = site
    one = data / "downloads" / "2026aa.zip"
    body = one.read_bytes()
    one.unlink()
    assert sync.main([]) == 2
    one.write_bytes(body)
    (data / "downloads" / "2026zz.zip").write_bytes(body)
    assert sync.main([]) == 2
    (data / "downloads" / "2026zz.zip").rename(data / "downloads" / "all-of-it.zip")
    with pytest.raises(SystemExit):
        sync.main([])
    assert order == []


def test_without_zips_it_works_until_the_site_offers_them(site):
    data, bucket, order = site
    (data / "downloads").rename(data.parent / "aside")
    assert sync.main([]) == 0 and not any(k.startswith("downloads/") for k in bucket)
    (data.parent / "aside").rename(data / "downloads")
    assert sync.main([]) == 0
    (data / "downloads").rename(data.parent / "aside")
    with pytest.raises(SystemExit):
        sync.main([])


def test_held_matches_keep_the_zips_back(site):
    data, bucket, order = site
    (data / "2026aa_qm1" / "meta.json").write_text(json.dumps(
        {"id": "2026aa_qm1", "exported_at": "2026-12-01T00:00:00+00:00", "robots": {"R1": {"team": 1, "identity_method": "auto"}}}))
    assert sync.main(["--hold-unchecked"]) == 0
    assert not any(k.startswith(("downloads/", "2026aa_qm1/")) for k in bucket) and "2026aa_qm2/meta.json" in bucket


def test_season_files_of_an_earlier_build_are_held_back_too(site):
    data, bucket, order = site          # the season build failed: the index names none, the last build's files are still there
    assert "season_matches" not in json.loads((data / "index.json").read_text())
    for name in ("season.json", "season_matches.json"):
        (data / name).write_text('{"version": "old"}')
    (data / "2026aa_qm1" / "meta.json").write_text(json.dumps(
        {"id": "2026aa_qm1", "exported_at": "2026-12-01T00:00:00+00:00", "robots": {"R1": {"team": 1, "identity_method": "auto"}}}))
    assert sync.main(["--hold-unchecked"]) == 0
    assert "index.json" in bucket and not {"season.json", "season_matches.json"} & set(bucket)


def test_the_season_files_go_up_right_before_the_index(site):
    data, bucket, order = site
    index = json.loads((data / "index.json").read_text())
    for name in ("season", "season_matches"):
        (data / f"{name}.json").write_text('{"version": "a", "fields": [], "slots": [], "matches": {}}')
        index[name] = {"file": f"{name}.json", "version": "a"}
    (data / "index.json").write_text(json.dumps(index))
    assert sync.main([]) == 0
    assert uploads(order)[-4:] == ["downloads/index.json", "season.json", "season_matches.json", "index.json"]


def test_a_match_folder_the_index_does_not_name_is_held_back_too(site, capsys):
    data, bucket, order = site
    (data / "2026aa_qm3").mkdir()
    for f in ("meta.json", "frames.json"):
        (data / "2026aa_qm3" / f).write_text("{}")
    assert sync.main(["--hold-unchecked"]) == 0
    assert not any("2026aa_qm3" in k for k in bucket) and "2026aa_qm2/meta.json" in bucket and "not in index.json: 2026aa_qm3" in capsys.readouterr().out


def test_what_is_held_back_is_never_pruned(site):
    data, bucket, order = site
    with pytest.raises(SystemExit):
        sync.main(["--hold-unchecked", "--prune", "--yes"])
    assert not bucket and not order


@pytest.mark.parametrize("said,none", [("The specified key does not exist.", True), ("The specified bucket does not exist.", False),
                                       ("Authentication error [code: 10000] (request 4041404)", False), ("404 page not found", False)])
def test_only_a_missing_key_counts_as_missing(monkeypatch, said, none):
    import types
    fresh = load("hosting_sync_2", ROOT / "hosting" / "sync.py")
    monkeypatch.setattr(fresh, "wrangler", lambda *a, **k: types.SimpleNamespace(returncode=1, stderr=said.encode(), stdout=b""))
    if none:
        assert fresh.r2_get("b", "k") is None
    else:
        with pytest.raises(SystemExit, match="could not read"):
            fresh.r2_get("b", "k")


def test_a_file_that_changes_during_the_run_is_not_uploaded(site, monkeypatch):
    data, bucket, order = site
    check = sync.check_zips

    def meanwhile(*a):
        found = check(*a)
        (data / "field.json").write_text('{"later": 1}')
        return found
    monkeypatch.setattr(sync, "check_zips", meanwhile)
    with pytest.raises(SystemExit):
        sync.main([])
    assert "field.json" not in bucket and "index.json" not in bucket


def build(entries, comment=b"", extra=b"", note=b""):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in entries:
            info = zipfile.ZipInfo(name)
            info.compress_type, info.extra, info.comment = zipfile.ZIP_DEFLATED, extra, note
            z.writestr(info, body)
        z.comment = comment
    return out.getvalue()


def test_a_plain_zip_passes():
    assert sync.zip_problem(build(INSIDE), INSIDE) is None


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_nothing_can_hide_in_a_zip():
    good = build(INSIDE)
    second = good.index(b"PK\x03\x04", 4)
    faults = {
        "another file": build(INSIDE + [("a/notes.txt", b"x")]),
        "a file twice": build([("a/README.txt", b"hidden")] + INSIDE),
        "a file missing": build(INSIDE[:1]),
        "other content": build([INSIDE[0], (INSIDE[1][0], b"y")]),
        "longer content": build([INSIDE[0], (INSIDE[1][0], INSIDE[1][1] + b"y")]),
        "a comment": build(INSIDE, comment=b"hidden"),
        "a comment of a file": build(INSIDE, note=b"hidden"),
        "an extra field": build(INSIDE, extra=b"\x99\x99\x04\x00hide"),
        "bytes in front": b"hidden" + good,
        "bytes at the end": good + b"hidden",
        "bytes in between": good[:second] + b"hidden" + good[second:],
        "not a ZIP": b"hidden",
        "cut off": good[:-30],
    }
    for what, data in faults.items():
        assert sync.zip_problem(data, INSIDE), what


def test_files_are_read_when_asked_for(tmp_path):
    p = tmp_path / "x.json"
    p.write_bytes(b"one")
    files = sync.Files({"x.json": p})
    files["y"] = b"held here"
    p.write_bytes(b"three")
    assert files["x.json"] == b"three" and files.size("x.json") == 5 and files.size("y") == 9
    assert list(files.only({"y"})) == ["y"] and "z" not in files


@pytest.mark.parametrize("raw", ['{"a": "x someone@example.org y"}', '{"a": "someone\\u0040example.org"}', '{"someone@example.org": 1}',
                                 '{"a": [{"b": ["' + "A9" * 500 + '", "someone\\u0040example.org"]}]}'])
def test_an_email_address_is_found_wherever_it_is(raw):
    """also written as an escape, which only the decoded text shows, and in a key"""
    assert sync.privacy_hits(raw, json.loads(raw), [], []) == {"email address": ["someone@example.org"]}


@pytest.mark.parametrize("kind,values", [
    ("private IP address", ["fd00::1", "fc00::", "[FDab::123]:80", "fe80::123%en0", "::1", "0:0:0:0:0:0:0:1",
                            "0000:0::0001", "::ffff:10.0.0.1", "fc12:3456:789a:1:2:3:4:5"]),
    ("MAC address", ["aabb.ccdd.eeff", "AABB.CcDd.1234", "aa-bb-cc-dd-ee-ff"]),
    ("home or local path", ["~user/test", r"\\server\share", r"\\lab-1.example\C$\file", "/root/file", "C:/Users/person"]),
    ("email address", ["user@localhost", '"a b"@test.example', "x@é.example", "李@例子.测试"]),
])
def test_privacy_check_reads_escaped_keys_and_values(kind, values):
    for value in values:
        escaped = "".join(f"\\u{ord(c):04x}" for c in value)
        for raw in [f'{{"{escaped}":1}}', f'[{{"note":"{escaped}"}}]', json.dumps([value])]:
            assert kind in sync.privacy_hits(raw, json.loads(raw), [], []), value


def test_custom_paths_are_checked_after_decoding():
    raw = r'["\u002fopt/sample/file"]'
    assert sync.privacy_hits(raw, json.loads(raw), [], ["/opt/sample"]) == {"home or local path": ["/opt/sample"]}


def test_public_addresses_and_ordinary_text_pass():
    values = ["2001:db8::1", "[2606:4700:4700::1111]", "2001:db8:fd00::1", "fd00:12", "::1234",
              "12:34:56", "2026-12-01T00:00:00+00:00", "aabb.ccdd", "xaabb.ccdd.eeff", r"\server\share",
              "/rooted/file", "https://example.org/~user/test", "https://example.org/root/file",
              "@localhost", "A @ B", "name@localhosted", {"label": "@localhost"}]
    for value in values:
        assert not sync.privacy_hits(json.dumps([value]), [value], [], []), value


@pytest.mark.parametrize("key", [None, b"", b"  too-short-12345\n", b"\xff" * 16])
def test_unusable_key_stops_before_the_bucket(site, key, capsys, monkeypatch):
    if key is None:
        sync.KEY_FILE.unlink()
    else:
        sync.KEY_FILE.write_bytes(key)
    monkeypatch.setattr(sync, "r2_get", lambda *a: pytest.fail("read the bucket"))
    assert sync.main(["--changed-only"]) == 2 and not site[2]
    out = capsys.readouterr().out
    assert "privacy check" in out and "key" in out and "too-short" not in out


def test_show_matches_never_prints_a_key_inside_another_match(site, capsys):
    (site[0] / "field.json").write_text(json.dumps([SECRET + "@example.org"]))
    assert sync.main(["--show-matches"]) == 2 and not site[2]
    out = capsys.readouterr().out
    assert "Blue Alliance key" in out and SECRET not in out


def test_jpeg_ends_at_the_first_end_marker_in_picture_data():
    photo = b"\xff\xd8\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00image\xff\x00\xd9\xff\xd9"
    assert sync.jpeg_problem(photo, []) is None
    for extra in [b"hidden", b"hidden\xff\xd9", b"\xff\xd9", photo]:
        assert sync.jpeg_problem(photo + extra, [])


def test_each_pattern_finds_what_a_plain_search_finds():
    texts = ["", "@", "a@b", "a@b.c", "x@y.z, q.r@s-t.u.v", "A9" * 500, "A9" * 50 + "@example.org", "10.1.2.3 aa:bb:cc:dd:ee:ff",
             "/Users/someone", "192.168.1.4 me@home.local"]
    for kind, pattern in sync.PATTERNS.items():
        assert [sync.matches(kind, t) for t in texts] == [pattern.findall(t) for t in texts]
    assert "@" in sync.PATTERNS["email address"].pattern   # what the short cut rests on


def test_an_email_address_stops_the_upload(site):
    data, bucket, order = site
    (data / "2026aa_qm1" / "frames.json").write_text('{"id": "2026aa_qm1", "note": "someone\\u0040example.org"}')
    assert ez.main(["--data", str(data)]) == 0
    assert sync.main(["--changed-only"]) == 2 and order == []


def test_nothing_of_the_downloaders_is_ever_deleted(site, monkeypatch, capsys):
    """--prune deletes what the manifest knows and data/dashboard lacks: never under any season's frc-<year>/, even if it were in there"""
    data, bucket, order = site
    assert sync.main([]) == 0
    manifest = json.loads(bucket[sync.PUBLIC_MANIFEST_KEY])
    theirs = [f"frc-{year}/{name}" for year in (2024, 2025, 2026, 2027) for name in ("season/jobs.json", f"{year}aa/x.mp4")]
    for key in (*theirs, "2026zz_qm1/meta.json"):
        manifest["files"][key] = {"sha256": "0", "bytes": 1 if key[0] == "2" else 50_000_000_000}
        bucket[key] = b"{}"
    bucket[sync.PUBLIC_MANIFEST_KEY] = bucket[sync.MANIFEST_KEY] = json.dumps(manifest).encode()
    calls = []
    monkeypatch.setattr(sync, "wrangler", lambda *a, **k: calls.append(a) or sync.subprocess.CompletedProcess(a, 0, b"", b""))
    capsys.readouterr()
    assert sync.main(["--prune", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "will take 0.00 GB" in out and "1 no longer in data/dashboard" in out   # theirs are in neither figure
    assert [a[3] for a in calls if a[2] == "delete"] == [f"{sync.public_bucket()}/2026zz_qm1/meta.json"]


@pytest.mark.parametrize("year", [2024, 2025, 2026, 2027])
def test_nothing_is_written_or_deleted_under_the_downloaders_prefix(monkeypatch, year):
    monkeypatch.setattr(sync, "wrangler", lambda *a, **k: pytest.fail("reached the bucket"))
    for call in (lambda: sync.r2_put("b", f"frc-{year}/season/jobs.json", b"{}"), lambda: sync.r2_delete("b", f"frc-{year}/{year}aa/x.mp4"),
                 lambda: sync.r2_put_many("b", ["2026aa_qm1/meta.json", f"frc-{year}/season/jobs.json"], lambda k: b"{}")):
        with pytest.raises(SystemExit):
            call()


def test_match_files_go_up_in_batches_that_are_recorded_one_by_one(site, monkeypatch):
    """a batch that fails stops the run before the lists go up; the next run leaves out what was recorded"""
    data, bucket, order = site
    put, sizes = sync.r2_put_many, []

    def fails_second(b, ks, read):
        sizes.append(len(ks))
        if len(sizes) == 2:
            raise SystemExit("failed")
        put(b, ks, read)
    monkeypatch.setattr(sync, "BATCH", 4)
    monkeypatch.setattr(sync, "r2_put_many", fails_second)
    with pytest.raises(SystemExit):
        sync.main([])
    assert sizes == [4, 4] and len(uploads(order)) == 4 and "index.json" not in bucket
    order.clear()
    assert sync.main([]) == 0
    assert sizes == [4, 4, 4, 4, 4] and len([k for k in uploads(order) if "_qm" in k]) == 2 and uploads(order)[-1] == "index.json"


def test_a_batch_is_one_call_with_every_file(monkeypatch):
    seen = []

    def wrangler(*a, **k):
        pairs = json.loads(Path(a[a.index("--filename") + 1]).read_text())
        seen.append((a[:4], a[a.index("--content-type") + 1], {p["key"]: Path(p["file"]).read_bytes() for p in pairs}))
        return sync.subprocess.CompletedProcess(a, 0, b"", b"")
    monkeypatch.setattr(sync, "wrangler", wrangler)
    files = {"2026aa_qm1/meta.json": b"1", "2026aa_qm1/frames.json": b"2"}
    sync.r2_put_many("b", list(files), files.__getitem__)
    assert seen == [(("r2", "bulk", "put", "b"), "application/json", files)]


def answer(text=b"", code=1):
    return sync.subprocess.CompletedProcess((), code, b"", text)


BAD_GATEWAY = (b"\xe2\x9c\x98 [ERROR] Failed to fetch /accounts/x/r2/buckets/b/objects/downloads/2026gal.zip - 502: Bad Gateway;\n\n"
               b"<!DOCTYPE html><title>api.cloudflare.com | 502: Bad gateway</title><span>Error code 502</span>" + b"<div class='w-1/3 md:py-8 400'></div>" * 200
               + b"\nIf you think this is a bug, please open an issue\n")


@pytest.fixture
def cloud(monkeypatch):
    """wrangler gives these answers one after the other, then all is well; the waits are only written down"""
    answers, calls, waits = [], [], []
    monkeypatch.setattr(sync, "wrangler", lambda *a, **k: calls.append(a) or (answers.pop(0) if answers else answer(code=0)))
    monkeypatch.setattr(sync.time, "sleep", waits.append)
    monkeypatch.setitem(sync.outage, "seconds", 0.0)
    return answers, calls, waits


@pytest.mark.parametrize("said, theirs", [
    (BAD_GATEWAY, True), (b"APIError: Failed to fetch /x - 503: Service Unavailable;", True), (b"/x - 504: Gateway Timeout;", True),
    (b"/x - 500: Internal Server Error;", True), (b"We encountered an internal error. Please try again. [code: 10001]", True),
    (b"/x - 403: Forbidden;", False), (b"/x - 429: Too Many Requests;", False), (b"/x - 404: Not Found; internal error", False),
    (b"You are not logged in", False), (b"501: Not Implemented", False), (b"", False)])
def test_only_errors_of_cloudflares_own_are_tried_again(cloud, said, theirs):
    answers, calls, waits = cloud
    answers.append(answer(said))
    if theirs:
        sync.r2_put("b", "field.json", b"{}")
        assert len(calls) == 2 and waits == [10]
    else:
        with pytest.raises(SystemExit):
            sync.r2_put("b", "field.json", b"{}")
        assert len(calls) == 1 and waits == []


def test_a_file_gets_six_tries_and_a_readable_error(cloud):
    answers, calls, waits = cloud
    answers += [answer(BAD_GATEWAY)] * 6
    with pytest.raises(SystemExit) as e:
        sync.r2_put("b", "downloads/2026gal.zip", b"x")
    assert len(calls) == 6 and waits == [10, 30, 60, 120, 240]
    assert "502: Bad Gateway" in str(e.value) and "<div" not in str(e.value)


def test_an_hour_of_failures_ends_the_run(cloud, monkeypatch):
    answers, calls, waits = cloud
    monkeypatch.setitem(sync.outage, "seconds", sync.OUTAGE_LIMIT + 1.0)
    answers += [answer(BAD_GATEWAY)] * 6
    with pytest.raises(SystemExit, match="more than 60 minutes"):
        sync.r2_put("b", "field.json", b"{}")
    assert len(calls) == 1


def test_a_failed_batch_goes_up_file_by_file(cloud):
    answers, calls, waits = cloud
    answers += [answer(BAD_GATEWAY), answer(code=0), answer(BAD_GATEWAY)]
    sync.r2_put_many("b", ["2026aa_qm1/meta.json", "2026aa_qm1/frames.json"], lambda k: b"{}")
    assert [c[1] for c in calls] == ["bulk", "object", "object", "object"]
    assert calls[2][3] == calls[3][3] == "b/2026aa_qm1/frames.json"


def test_a_batch_that_is_refused_stops_at_once(cloud):
    answers, calls, waits = cloud
    answers.append(answer(b"/x - 403: Forbidden;"))
    with pytest.raises(SystemExit):
        sync.r2_put_many("b", ["2026aa_qm1/meta.json", "2026aa_qm1/frames.json"], lambda k: b"{}")
    assert len(calls) == 1


@pytest.mark.parametrize("wrong", [None, "2026aa_qm1/meta.json", "downloads/2026bb.zip"])
def test_the_index_goes_up_only_after_the_others_are_the_same_on_the_site(site, monkeypatch, wrong):
    data, bucket, order = site
    asked = []

    def live(url):
        assert url.startswith(sync.PUBLIC_ORIGIN + "/")
        key = url[len(sync.PUBLIC_ORIGIN) + 1:].split("?")[0]
        asked.append((key, "index.json" in bucket))
        body = bucket[key][2:] if key.startswith("br/") else bucket[key]      # Cloudflare unpacks it for who does not ask for Brotli
        return (b"old" if key == wrong else body), "test"
    monkeypatch.setattr(sync, "site_origin", lambda: "https://site.test")
    monkeypatch.setattr(sync, "fetch_live", live)
    assert sync.main(["--verify", "--changed-only"]) == (3 if wrong else 0)
    assert ("index.json" in bucket) == (wrong is None)
    heads = {"index.json", "br/index.json", "lists/start.json", "br/lists/start.json"}
    others = [k for k in order if not k.startswith("_") and k not in heads]
    assert [k for k, up in asked if not up] == sorted(others)
    assert {k for k, up in asked if up} == (set() if wrong else heads)


def test_one_lost_connection_is_not_a_difference(monkeypatch):
    tries = []

    def live(url):
        tries.append(url)
        if len(tries) < 3:
            raise sync.urllib.error.URLError("lost")
        return b"x", "test"
    monkeypatch.setattr(sync, "fetch_live", live)
    monkeypatch.setattr(sync.time, "sleep", lambda s: None)
    assert sync.fetch_again("u") == (b"x", "test") and len(tries) == 3


def test_a_file_the_site_does_not_serve_stops_it(site):
    data, bucket, order = site
    (data / "frc-2026" / "season").mkdir(parents=True)
    (data / "frc-2026" / "season" / "jobs.json").write_text("{}")
    with pytest.raises(SystemExit):
        sync.main([])
    assert order == []


def test_our_own_ratings_stay_on_the_mac(site):
    data, bucket, order = site
    (data / "epa").mkdir()
    for name in ("2026aa.json", "season_2026.json"):
        (data / "epa" / name).write_text("{}")
    assert not [k for k in sync.collect(False)[0] if k.startswith("epa/")]
    (data / "epa" / "notes.json").write_text("{}")   # only those two kinds of file are passed over
    with pytest.raises(SystemExit):
        sync.collect(False)


def test_the_queue_file_is_left_to_put_queue(site, capsys):
    """a normal sync does not upload a local copy, and does not count or delete the one online, also with --prune"""
    data, bucket, order = site
    (data / "queue.json").write_text('{"old": true}')
    bucket["queue.json"] = b"{}"
    assert sync.main([]) == 0
    manifest = json.loads(bucket[sync.PUBLIC_MANIFEST_KEY])
    assert "queue.json" not in order and "queue.json" not in manifest["files"]
    manifest["files"]["queue.json"] = {"sha256": "0", "bytes": 1}   # even if it were recorded
    bucket[sync.PUBLIC_MANIFEST_KEY] = json.dumps(manifest).encode()
    capsys.readouterr()
    assert sync.main(["--prune", "--yes"]) == 0
    assert "no longer in data/dashboard" not in capsys.readouterr().out and bucket["queue.json"] == b"{}"


def test_the_worker_serves_the_same_names():
    js = (ROOT / "hosting" / "src" / "worker.js").read_text()
    line = next(ln for ln in js.splitlines() if ln.startswith("const KEY_RE = /"))
    assert line[len("const KEY_RE = /"):-2].replace("\\/", "/") == sync.KEY_RE.pattern


# ---- two buckets, and Cloudflare's copies
@pytest.mark.parametrize("key", ["library/index.json", "library/2026aa/1/x.jpg", "statbotics/2026aa.json", "_sync/manifest.json",
                                 "_history/index.x.json", "frc-2026/2026aa/x.mp4"])
def test_private_files_never_go_to_the_public_bucket(monkeypatch, key):
    monkeypatch.setattr(sync, "wrangler", lambda *a, **k: pytest.fail("reached the bucket"))
    assert sync.bucket_of(key) == sync.bucket_name() != sync.public_bucket()
    for call in (lambda: sync.r2_put(sync.public_bucket(), key, b"{}"), lambda: sync.r2_put_many(sync.public_bucket(), [key], lambda k: b"{}")):
        with pytest.raises(SystemExit):
            call()


def test_each_file_goes_to_its_bucket_and_the_old_record_keeps_its_lines(site, monkeypatch):
    data, bucket, order = site
    (data / "statbotics").mkdir()
    (data / "statbotics" / "2026aa.json").write_text("{}")
    bucket[sync.MANIFEST_KEY] = json.dumps({"files": {"2026zz_qm1/meta.json": {"sha256": "0", "bytes": 1}}}).encode()
    where, put, many = {}, sync.r2_put, sync.r2_put_many
    monkeypatch.setattr(sync, "r2_put", lambda b, k, v: (where.__setitem__(k, b), put(b, k, v)))
    monkeypatch.setattr(sync, "r2_put_many", lambda b, ks, read: (where.update(dict.fromkeys(ks, b)), many(b, ks, read)))
    assert sync.main([]) == 0
    private = {k for k, b in where.items() if b == sync.bucket_name()}
    assert private == {"statbotics/2026aa.json", sync.MANIFEST_KEY, sync.PUBLIC_MANIFEST_KEY}
    assert set(json.loads(bucket[sync.MANIFEST_KEY])["files"]) == {"2026zz_qm1/meta.json", "statbotics/2026aa.json"}
    assert "statbotics/2026aa.json" not in json.loads(bucket[sync.PUBLIC_MANIFEST_KEY])["files"]
    order.clear()
    assert sync.main([]) == 0 and order == []


def test_lifetimes_are_short_until_the_cache_can_be_cleared(tmp_path, monkeypatch):
    b = sync.public_bucket()
    monkeypatch.setattr(sync, "PURGE_TOKEN_FILE", tmp_path / "token")
    assert sync.cache_control(b, "index.json") == "public, max-age=60, s-maxage=60"
    assert sync.cache_control(b, "queue.json") == sync.cache_control(b, "2026aa_qm1/meta.json") == "public, max-age=300, s-maxage=300"
    assert sync.cache_control(b, "field.json") == "public, max-age=86400, s-maxage=300"
    assert sync.cache_control(sync.bucket_name(), "library/index.json") is None
    (tmp_path / "token").write_text("t")
    assert sync.cache_control(b, "index.json") == "public, max-age=60, s-maxage=3600"


def test_old_copies_are_cleared_before_the_index_and_the_index_last(site, monkeypatch):
    data, bucket, order = site
    cleared = []
    monkeypatch.setattr(sync, "purge", lambda keys: not cleared.append((list(keys), "index.json" in bucket)))
    assert sync.main([]) == 0
    assert [up for _, up in cleared] == [False, True] and cleared[1][0] == ["br/index.json", "br/lists/start.json", "index.json", "lists/start.json"]
    assert "2026aa_qm1/meta.json" in cleared[0][0] and "index.json" not in cleared[0][0]
    assert json.loads(bucket[sync.PUBLIC_MANIFEST_KEY])["unpurged"] == []


def test_a_failed_purge_stops_before_the_index_and_is_done_by_the_next_run(site, monkeypatch):
    data, bucket, order = site
    monkeypatch.setattr(sync, "purge", lambda keys: False)
    with pytest.raises(SystemExit):
        sync.main([])
    assert "index.json" not in bucket
    cleared = []
    monkeypatch.setattr(sync, "purge", lambda keys: not cleared.extend(keys))
    assert sync.main([]) == 0
    assert {"2026aa_qm1/meta.json", "downloads/2026aa.zip", "index.json"} <= set(cleared)


def test_a_purge_clears_every_websites_copy_and_never_prints_the_token(tmp_path, monkeypatch, capsys):
    (tmp_path / "token").write_text("SECRETTOKEN\n")
    monkeypatch.setattr(sync, "PURGE_TOKEN_FILE", tmp_path / "token")
    monkeypatch.setattr(sync.time, "sleep", lambda s: None)
    sent = []

    def opened(req, timeout):
        sent.append(json.loads(req.data))
        return io.BytesIO(b'{"success": true}')
    monkeypatch.setattr(sync.urllib.request, "urlopen", opened)
    assert sync.purge([f"2026aa_qm{n}/{f}.json" for n in range(150) for f in ("meta", "frames")] + ["downloads/2026aa.zip"])
    assert [len(x["prefixes"]) for x in sent] == [100, 51]
    assert {"data.frcscout.app/2026aa_qm0", "data.frcscout.app/downloads/2026aa.zip"} <= {p for x in sent for p in x["prefixes"]}
    sent.clear()
    assert sync.purge([f"2026aa_qm{n}/meta.json" for n in range(2001)])
    assert sent == [{"hosts": ["data.frcscout.app"]}, {"prefixes": ["frcscout.app/data/v2"]}]

    def refused(req, timeout):
        raise sync.urllib.error.HTTPError(req.full_url, 403, "no", {}, None)
    monkeypatch.setattr(sync.urllib.request, "urlopen", refused)
    assert not sync.purge(["index.json"])
    assert "SECRETTOKEN" not in capsys.readouterr().out


def test_a_purge_also_clears_the_workers_own_copies(tmp_path, monkeypatch):
    """/data/queue.json kept the old file for 5 minutes after every upload: only data.frcscout.app was cleared"""
    (tmp_path / "token").write_text("T")
    monkeypatch.setattr(sync, "PURGE_TOKEN_FILE", tmp_path / "token")
    sent = []
    monkeypatch.setattr(sync.urllib.request, "urlopen", lambda req, timeout: sent.append(json.loads(req.data)) or io.BytesIO(b'{"success": true}'))
    served = ["downloads/index.json", "field.json", "index.json", "lists/season-2026.json", "lists/seasons.json", "lists/teams-2025.json",
              "queue.json", "replay3d/team_types.json", "season.json", "season_matches.json", "tba/2026aa.json"]
    other = ["br/index.json", "lists/start.json", "2026aa_qm1/meta.json", "icons/610.png"]   # not served by the Worker, or left to expire
    assert sync.purge(served + other)
    names = [p for x in sent for p in x["prefixes"]]
    assert [p for p in names if not p.startswith("data.frcscout.app/")] == ["frcscout.app/data/v2/" + k for k in served]
    worker = (Path(sync.__file__).parent / "src" / "worker.js").read_text(encoding="utf-8")
    assert "${url.origin}${PREFIX}v2/${key}" in worker and 'const PREFIX = "/data/";' in worker   # the Worker's address for them
    key_re = re.compile(re.search(r"^const KEY_RE = /(.+)/;$", worker, re.M).group(1))
    assert all(key_re.match(k) for k in served)


# ---- the team icons
def chunk(kind, body=b""):
    return len(body).to_bytes(4, "big") + kind + body + zlib.crc32(kind + body).to_bytes(4, "big")


def png(size=40, extra=b"", rows=None, colour=6):
    head = size.to_bytes(4, "big") * 2 + bytes([8, colour, 0, 0, 0])
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + extra + chunk(b"IDAT", zlib.compress(rows or (b"\0" + b"\x10\x20\x30\xff" * size) * size)) + chunk(b"IEND")


def test_an_icon_is_a_small_plain_png_and_nothing_else():
    good, rows = png(), (b"\0" + b"\x10\x20\x30\xff" * 40) * 40
    assert sync.png_problem(good, [SECRET]) is None
    text = chunk(b"tEXt", b"Author\0somebody")
    for bad, why in ((b"GIF89a", "not a PNG"), (png(extra=text), "not picture data"), (png(extra=chunk(b"iCCP", b"x")), "not picture data"), (good + b"x", "after the end"),
                     (good[:-4] + b"abcd", "well-formed"), (good[:-12], "well-formed"), (png(64), "40 x 40"), (png(rows=rows + b"hidden"), "more or less data"), (png(rows=rows[:-1]), "more or less data"),
                     (good[:-12] + text + good[-12:], "not picture data"), (good.replace(zlib.compress(rows), b"nonsense"), "well-formed"), (good + b"\0" * 9000, "larger than")):
        assert why in (sync.png_problem(bad, [SECRET]) or ""), why
    assert "key" in sync.png_problem(good + SECRET.encode(), [SECRET])
    one, table = (b"\0" + b"\0" * 40) * 40, chunk(b"PLTE", b"\1\2\3" * 2)
    assert sync.png_problem(png(colour=3, rows=one, extra=table + chunk(b"tRNS", b"\0")), []) is None
    for extra, how in ((chunk(b"PLTE", b"hidden" * 200), {"colour": 3, "rows": one}), (b"", {"colour": 3, "rows": one}), (table, {}), (chunk(b"tRNS", b"hidden"), {}), (table + chunk(b"tRNS", b"abc"), {"colour": 3, "rows": one})):
        assert "colour table" in sync.png_problem(png(extra=extra, **how), [])


def add_icons(data, teams, **more):
    (data / "icons").mkdir(exist_ok=True)
    for t in teams:
        (data / "icons" / f"{t}.png").write_bytes(png())
    list_ = {"icons": {t: hashlib.sha1(png()).hexdigest()[:8] for t in teams} | more, "light": []}
    (data / "icons" / "index.json").write_text(json.dumps(list_))


def test_icons_go_up_before_their_list_without_packed_copies_and_only_when_new(site, monkeypatch):
    data, bucket, order = site
    monkeypatch.setattr(sync, "BATCH", 2)
    sizes = []
    put = sync.r2_put_many
    monkeypatch.setattr(sync, "r2_put_many", lambda b, ks, read: (sizes.append([b, *ks]), put(b, ks, read)))
    add_icons(data, ["1", "254", "610"])
    assert sync.main([]) == 0
    batches = [s for s in sizes if s[1].endswith(".png")]
    assert batches == [[sync.public_bucket(), "icons/1.png", "icons/254.png"], [sync.public_bucket(), "icons/610.png"]]
    assert order.index("icons/610.png") < order.index("icons/index.json") < order.index("index.json")
    assert "br/icons/index.json" in bucket and not any(k.startswith("br/") and k.endswith(".png") for k in bucket)
    assert sync.content_type("icons/610.png") == "image/png"
    order.clear()
    add_icons(data, ["1", "254", "610", "1114"])
    assert sync.main(["--changed-only"]) == 0
    assert [k for k in order if "icons" in k] == ["icons/1114.png", "br/icons/index.json", "icons/index.json"]


def test_icons_that_are_not_those_of_the_list_stop_it(site):
    data, bucket, order = site
    add_icons(data, ["610"], **{"254": "00000000"})
    with pytest.raises(SystemExit, match="does not name the icons"):
        sync.main([])
    add_icons(data, ["610"], **{"610": "00000000"})
    with pytest.raises(SystemExit, match="icons/610.png is not the icon"):
        sync.main([])
    add_icons(data, ["610"])
    (data / "icons" / "610.png").write_bytes(png(extra=chunk(b"tEXt", b"a\0b")))
    (data / "icons" / "index.json").write_text(json.dumps({"icons": {"610": hashlib.sha1((data / "icons" / "610.png").read_bytes()).hexdigest()[:8]}, "light": []}))
    assert sync.main([]) == 2 and order == []
    add_icons(data, ["610"])
    assert sync.main([]) == 0
    for p in (data / "icons").iterdir():
        p.unlink()
    with pytest.raises(SystemExit, match="run dashboard/team_avatars.py"):
        sync.main([])


def test_the_first_upload_of_all_icons_is_cleared_as_one(tmp_path, monkeypatch):
    (tmp_path / "token").write_text("T")
    monkeypatch.setattr(sync, "PURGE_TOKEN_FILE", tmp_path / "token")
    sent = []
    monkeypatch.setattr(sync.urllib.request, "urlopen", lambda req, timeout: sent.append(json.loads(req.data)) or io.BytesIO(b'{"success": true}'))
    assert sync.purge([f"icons/{n}.png" for n in range(1, 3000)] + ["icons/index.json"])
    assert sync.purge(["icons/610.png"])
    assert sent == [{"prefixes": ["data.frcscout.app/icons", "data.frcscout.app/icons/index.json"]}, {"prefixes": ["data.frcscout.app/icons/610.png"]}]


# ---- the site's own extras: lists/ and br/
def test_calendars_are_packed_from_the_published_index_and_precede_the_manifest(site):
    data, _, _ = site
    stage = data.parent / "lists"
    stage.mkdir()
    (stage / "seasons.json").write_text("{}")
    for year in range(2024, 2028):
        (stage / f"season-{year}.json").write_text(json.dumps({f"{year}aa": {"name": "Aa", "tracked": year == 2027}}))
    files = sync.Files({"index.json": data / "index.json"})
    sync.add_site_files(files)
    assert json.loads(files["lists/seasons.json"])["default"] == 2026
    for year in range(2024, 2028):
        name = f"lists/season-{year}.json"
        assert json.loads(files[name])[f"{year}aa"]["tracked"] == (year == 2026)
        assert sync.KEY_RE.fullmatch(name)
        assert sync.rank(name) < sync.rank("lists/seasons.json")
    for key in ["lists/seasons.json", "lists/season-2027.json", "lists/event-search.json"]:
        assert files["br/" + key] == b"BR" + files[key]
        assert sync.bucket_of(key) == sync.public_bucket()
    assert sync.KEY_RE.fullmatch("lists/seasons.json")
    assert sync.KEY_RE.fullmatch("lists/teams-2025.json") and sync.rank("lists/teams-2025.json") < sync.rank("lists/seasons.json")
    for key in ["lists/season-2028.json", "lists/season-2026/a.json", "lists/seasons.old.json", "lists/event-search.json", "lists/teams-2026.json"]:
        assert not sync.KEY_RE.fullmatch(key)


def test_lists_and_packed_copies_go_up_in_order_and_only_when_they_change(site):
    data, bucket, order = site
    assert sync.main([]) == 0
    public = {k for k in bucket if not k.startswith("_")}
    assert {"lists/start.json", "lists/2026aa.json", "lists/2026bb.json"} <= public
    assert {k[3:] for k in public if k.startswith("br/")} == {k for k in public if k.endswith(".json") and not k.startswith("br/")}
    assert all(bucket[k] == b"BR" + bucket[k[3:]] for k in public if k.startswith("br/"))
    up = [k for k in order if not k.startswith("_")]
    assert up[-4:] == ["br/index.json", "index.json", "br/lists/start.json", "lists/start.json"]
    assert max(up.index(k) for k in up if "_qm" in k or "lists/2026" in k) < up.index("downloads/2026aa.zip")
    start = json.loads(bucket["lists/start.json"])
    assert start["events"]["2026aa"]["list"]["version"] == json.loads(bucket["lists/2026aa.json"])["version"]
    order.clear()
    assert sync.main([]) == 0 and order == []


def test_match_ratings_go_into_the_event_list_and_nowhere_else(site):
    data, bucket, order = site
    assert sync.main([]) == 0
    order.clear()
    (data / "epa").mkdir(exist_ok=True)
    rated = {"event": "2026aa", "teams": {}, "matches": {"2026aa_qm1": {"610": {"fuel": 41.5, "epa": 60.0}}}}
    (data / "epa" / "2026aa.json").write_text(json.dumps(rated))
    assert sync.main([]) == 0
    assert {k for k in order if not k.startswith("_")} == {"lists/2026aa.json", "br/lists/2026aa.json", "lists/start.json", "br/lists/start.json"}
    assert json.loads(bucket["lists/2026aa.json"])["fuel_epa"] == {"2026aa_qm1": {"610": 41.5}}
    assert not any(k.startswith(("epa/", "br/epa/")) for k in bucket)


def test_a_packed_copy_that_is_not_its_file_stops_it(site, monkeypatch):
    data, bucket, order = site
    monkeypatch.setattr(sync, "unpacked", lambda b: b"other")
    with pytest.raises(SystemExit):
        sync.main([])
    assert not any(k.startswith("br/") for k in bucket) and "index.json" not in bucket


def test_a_packed_copy_says_so_and_lives_as_long_as_its_file(tmp_path, monkeypatch):
    b = sync.public_bucket()
    monkeypatch.setattr(sync, "PURGE_TOKEN_FILE", tmp_path / "token")
    assert sync.cache_args(b, "br/2026aa_qm1/meta.json") == [*sync.cache_args(b, "2026aa_qm1/meta.json"), "--content-encoding", "br"]
    for key in ("index.json", "lists/start.json"):
        assert sync.cache_control(b, key) == sync.cache_control(b, "br/" + key) == "public, max-age=60, s-maxage=60"
    assert sync.bucket_of("br/library/2026aa.json") == sync.bucket_name()


def test_official_summaries_are_public_packed_and_precede_start(site):
    data, _, _ = site
    index = json.loads((data / "index.json").read_bytes())
    index["events"]["2026aa"]["file"] = "tba/2026aa.json"
    index["season"] = {"file": "season.json", "version": "s"}
    index["season_matches"] = {"file": "season_matches.json", "version": "v"}
    files = sync.Files({"index.json": json.dumps(index).encode(), "tba/2026aa.json": b'{"event":{"name":"A"}}',
                        "season.json": b'{"version":"s","teams":{}}',
                        "season_matches.json": b'{"version":"v","fields":[],"slots":[],"matches":{}}'})
    sync.add_site_files(files)
    assert json.loads(files["lists/teams.json"])["data"]["2026aa"]["event"]["name"] == "A"
    for name in ("teams", "scores", "data"):
        key = f"lists/{name}.json"
        assert files["br/" + key] == b"BR" + files[key]
        for k in (key, "br/" + key):
            assert sync.bucket_of(k) == sync.public_bucket()
            assert sync.rank(k) < sync.rank(sync.START)
            assert not sync.KEY_RE.fullmatch(k)
